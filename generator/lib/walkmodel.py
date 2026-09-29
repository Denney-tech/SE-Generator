"""The walk model: where a character can stand and step, from the blocks' real shapes.

Every block's model (reference/meshes.json, dumped from the game) is sampled into 0.25 m voxels.
Per deck (cell level y) a 0.25 m column is somewhere to stand when there is floor under it (the top
of what is below, or a grate at the bottom of its own cell) and nothing at body height above it
(0.5 to 1.75 m). A character's footprint is 0.5 m square; it steps between neighbouring footprints.
So a corridor is entered only at its open ends (a T or X also at its side), a narrow stowage only
along its channel, a desk's chair only from its open side. Half stairs are a ramp between their
railings, joining the deck above at their top edge. Doors are open and pass along their axis only.
The stern gangway outside the airlock hatch is walked on magboots: whole cells, entered through the
hatch.
"""

import json
import os

import numpy as np

import sebp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))            # the repository root (generator/lib -> ../..)
N = 10                          # voxels per cell edge
VOX = 2.5 / N                   # 0.25 m
BODY = (2, 7)                   # voxel rows above a floor a standing character fills (0.5 .. 1.75 m)
FOOT = 4                        # a character's footprint, in voxels: 1.0 m square, the game's player collision
                                # (MyObjectBuilder_CharacterDefinition: CharacterCollisionWidth 1, height 1.8)
LANE = 2                        # in a passage the owner has walked (corridor channels, doorways, stair ramps):
                                # a 0.5 m lane is enough (the render meshes run narrower than the game's collision)
PASSAGE = ("Corridor", "Passage")   # CubeBlock and InteriorLight subtypes that are walked-through passages
_MESH = None
_PTS = {}
_SHAPES = {}
NEIGH = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
# blocks sat in: their free space (the chair's side) is where they are used from, but a character
# cannot walk through it (the owner's in-game review, 2026-09-28, #4: the desk's chair blocked the way
# to the programmable block although its model leaves a strip beside the chair)
SEATS = {"Cockpit/LargeBlockCaptainDesk"}


def points(key):
    """Sampled surface points of a block's model (metres, model frame), a few centimetres apart."""
    global _MESH
    if key in _PTS:
        return _PTS[key]
    if _MESH is None:
        _MESH = json.load(open(os.path.join(ROOT, "reference", "meshes.json"), encoding="utf-8"))
    m = _MESH.get(key)
    if not m or not m["tris"]:
        _PTS[key] = None
        return None
    t = np.array(m["tris"], float).reshape(-1, 3, 3)
    a, b, c = t[:, 0], t[:, 1], t[:, 2]
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    n = np.maximum(3, np.ceil(area / 0.004)).astype(int)
    idx = np.repeat(np.arange(len(t)), n)
    r = np.random.default_rng(0).random((len(idx), 2))
    flip = r.sum(1) > 1
    r[flip] = 1 - r[flip]
    p = a[idx] + r[:, :1] * (b[idx] - a[idx]) + r[:, 1:] * (c[idx] - a[idx])
    _PTS[key] = np.concatenate([p, t.reshape(-1, 3)])
    return _PTS[key]


def shape(key, fwd, up):
    """A block's occupied voxels, turned (fwd, up): int array (k, 3) of voxel offsets from the min
    corner of its min cell (a railing or overhang may reach past its own cells)."""
    k = (key, fwd, up)
    if k in _SHAPES:
        return _SHAPES[k]
    b = sebp.Block(None, key, (0, 0, 0), fwd, up, None, None, None, None, 0)
    p = points(key)
    hi = b.ext * 2.5 - 1.25
    if p is None:                                   # no model: the whole box
        v = np.argwhere(np.ones(b.ext * N, bool))
    else:
        w = p @ b.R.T + (b.centre() * 2.5 + b.R @ np.array(b.d.get("model_offset", [0, 0, 0]), float))
        w = np.where(np.abs(w - hi) < 0.02, hi - 1e-4, w)          # a face on the box belongs to the block
        w = np.where(np.abs(w + 1.25) < 0.02, -1.25 + 1e-4, w)
        v = np.unique(np.floor((w + 1.25) / VOX).astype(int), axis=0)
    _SHAPES[k] = v
    return v


def half_side(b):
    """World direction (across its cell) of the half a half-width block fills, read from its model."""
    p = points(b.key)
    lx = float(np.mean(p[:, 0])) if p is not None else 0.0
    return np.array(b.vec("Right"), float) * np.sign(lx)


def is_stairs(b):
    return b is not None and "Stairs" in b.subtype


def is_hatch(b):
    return b is not None and b.type == "Door" and "Hatch" in b.subtype


def is_door(b):
    return b is not None and b.type in ("Door", "AirtightSlideDoor", "AirtightHangarDoor") and not is_hatch(b)


class Walk:
    """The ship's walkable footprints: per deck (cell level y) a grid of 0.25 m columns."""

    def __init__(self, g, eva=lambda c: False, eva_walk=(), air=(), closed=()):
        """air: the open room cells; each gets a floor (the walkway floor rule lays one where the
        cell below is not somewhere to stand, and the floor check reports any it could not)."""
        self.g, self.eva, self.eva_walk, self.air = g, eva, set(eva_walk), set(air)
        closed = {tuple(int(v) for v in c) for c in closed}     # doors taken as shut: walls
        cells = np.array(list(g.occ), int)
        self.lo = cells.min(0) - 2
        self.hi = cells.max(0) + 2
        dims = (self.hi - self.lo + 1) * N
        occ = np.zeros(dims, bool)
        self.doors, self.stairs, self.rails = {}, [], {}
        self.passages = set()
        self.seats = [b for b in g.blocks if b.key in SEATS]
        for b in g.blocks:
            c0 = tuple(int(v) for v in b.min)
            if is_door(b) and not any(tuple(int(v) for v in c) in closed for c in b.cells()):
                for c in b.cells():
                    self.doors[tuple(int(v) for v in c)] = tuple(abs(x) for x in b.vec("Forward"))
                    self.passages.add(tuple(int(v) for v in c))
                continue
            if b.type in ("CubeBlock", "InteriorLight") and any(p in b.subtype for p in PASSAGE):
                self.passages |= {tuple(int(v) for v in c) for c in b.cells()}
            if is_door(b):
                for c in b.cells():
                    v0 = (np.array(c, int) - self.lo) * N
                    occ[v0[0]:v0[0] + N, v0[1]:v0[1] + N, v0[2]:v0[2] + N] = True
                continue
            if is_hatch(b) or eva(c0):
                continue
            v = shape(b.key, b.fwd, b.up) + (b.min - self.lo) * N
            v = v[np.all((v >= 0) & (v < dims), axis=1)]
            if is_stairs(b):
                self.stairs.append(b)
                self.passages |= {tuple(int(q) for q in c) for c in b.cells()}   # the stair's cell is walked through
                up = b.vec("Up")                    # and its stairwell above: a character steps off between the rails
                self.passages |= {(int(c[0]) + up[0], int(c[1]) + up[1], int(c[2]) + up[2]) for c in b.cells()}
                v = self._stair_solid(b, v)
            occ[v[:, 0], v[:, 1], v[:, 2]] = True
        self.occ = occ
        self.links = {}
        self.valid = {y: self._layer(y) for y in range(int(self.lo[1]) + 1, int(self.hi[1]))}
        self._stair_links()
        self.seen, self.eva_seen = set(), set()

    def cellv(self, c):
        return (np.array(c, int) - self.lo) * N

    def _axes(self, b):
        f = np.array(b.vec("Forward"))
        side = np.array([1, 0, 1]) - np.abs(f)
        return f, side

    def _stair_solid(self, b, v):
        """A stair's obstacles: its railings (tall at the ramp's low end) and anything above its own
        cell; the treads between the railings are the ramp, walked by _layer and _stair_links."""
        f, side = self._axes(b)
        rel = v - self.cellv(b.min)
        h = rel[:, 1]
        along = rel @ np.abs(f)
        low = (along >= N - 3) if f.sum() < 0 else (along <= 2)     # the ramp's low end (away from Forward)
        across = rel @ side
        rails = sorted(set(int(a) for a in across[low & (h >= 5) & (h < N) & (across >= 0) & (across < N)]))
        self.rails[id(b)] = rails
        keep = np.isin(across, rails) | (h >= N) | (h < 0)
        return v[keep]

    def _cols(self, b, alongs, acrosses):
        base = self.cellv(b.min)
        f, side = self._axes(b)
        for a in acrosses:
            for t in alongs:
                yield (base[0] + (a if side[0] else t), base[2] + (a if side[2] else t))

    def _ramp(self, b):
        rails = self.rails.get(id(b), [])
        if len(rails) >= 2:
            return [a for a in range(rails[0] + 1, rails[-1]) if a not in rails]
        return [a for a in range(N) if a not in rails]

    def _layer(self, y):
        """valid[x, z]: a footprint (columns x..x+1, z..z+1) a character fits on deck y."""
        r0 = (y - int(self.lo[1])) * N
        floor = self.occ[:, r0, :] | self.occ[:, r0 - 1, :]
        clear = ~self.occ[:, r0 + BODY[0]:r0 + BODY[1], :].any(axis=1)
        for c in self.air:
            if c[1] == y and not self.eva(c):
                b = self.cellv(c)
                floor[b[0]:b[0] + N, b[2]:b[2] + N] = True
        for c, axis in self.doors.items():                              # an open doorway, its frame at the sides
            if c[1] == y:
                b = self.cellv(c)
                floor[b[0]:b[0] + N, b[2]:b[2] + N] = True
                clear[b[0]:b[0] + N, b[2]:b[2] + N] = False
                if axis[0]:
                    clear[b[0]:b[0] + N, b[2] + 1:b[2] + N - 1] = True
                else:
                    clear[b[0] + 1:b[0] + N - 1, b[2]:b[2] + N] = True
        for b in self.seats:                                            # sat in, not walked through
            for c in b.cells():
                if int(c[1]) == y:
                    v = self.cellv(c)
                    clear[v[0]:v[0] + N, v[2]:v[2] + N] = False
        lane = np.zeros_like(clear)                                     # columns of the passages
        for c in self.passages:
            if c[1] == y:
                b = self.cellv(c)
                lane[b[0]:b[0] + N, b[2]:b[2] + N] = True
        for b in self.stairs:                                           # the ramp between the railings
            if int(b.min[1]) != y:
                continue
            for x, z in self._cols(b, range(N), self._ramp(b)):
                floor[x, z] = clear[x, z] = lane[x, z] = True
            for x, z in self._cols(b, range(N), self.rails.get(id(b), [])):
                clear[x, z] = False
            # the ramp rises out of this deck at its top edge: the cell beyond it is not reached here
            f, side = self._axes(b)
            for x, z in self._cols(b, [N if f.sum() > 0 else -1], range(N)):
                if 0 <= x < clear.shape[0] and 0 <= z < clear.shape[1]:
                    clear[x, z] = False
        return self._fit(floor, clear, lane)

    @staticmethod
    def _fit(floor, clear, lane):
        """size[x, z]: the footprint (columns x.., z..) a character fits: FOOT anywhere its body is
        clear over all of it with floor under half; LANE inside a passage; 0 where it does not fit."""
        def windows(a, k):
            out = np.zeros((a.shape[0], a.shape[1]), int)
            s = np.zeros((a.shape[0] + 1, a.shape[1] + 1), int)
            s[1:, 1:] = np.cumsum(np.cumsum(a.astype(int), 0), 1)
            w = s[k:, k:] - s[:-k, k:] - s[k:, :-k] + s[:-k, :-k]
            out[:w.shape[0], :w.shape[1]] = w
            return out
        size = np.zeros(clear.shape, np.int8)
        wide = (windows(clear, FOOT) == FOOT * FOOT) & (windows(floor, FOOT) * 2 >= FOOT * FOOT)
        # a passage's lane reaches a lane's width out of its mouths, so it meets the open space beside it
        near = np.zeros_like(lane)
        for dx in range(-LANE, LANE + 1):
            for dz in range(-LANE, LANE + 1):
                near |= np.roll(np.roll(lane, dx, 0), dz, 1)
        narrow = ((windows(clear, LANE) == LANE * LANE) & (windows(floor, LANE) * 2 >= LANE * LANE)
                  & (windows(near, LANE) == LANE * LANE))
        size[narrow] = LANE
        size[wide] = FOOT
        return size

    def _stair_links(self):
        """The ramp's top footprints join the deck above across the stair's top edge."""
        for b in self.stairs:
            y = int(b.min[1])
            if y + 1 not in self.valid:
                continue
            base = self.cellv(b.min)
            f, side = self._axes(b)
            lo_v, up_v = self.valid[y], self.valid[y + 1]
            ramp = self._ramp(b)
            for a in ramp[:-1]:
                # the ramp's last lane footprint, and every footprint on the deck above that covers
                # the columns just beyond the top edge at the same place across the stair
                if f[0]:
                    x0 = base[0] + (N - LANE if f[0] > 0 else 0)
                    a_ = (x0, base[2] + a)
                    edge = [(base[0] + (N if f[0] > 0 else -1), base[2] + a)]
                else:
                    z0 = base[2] + (N - LANE if f[2] > 0 else 0)
                    a_ = (base[0] + a, z0)
                    edge = [(base[0] + a, base[2] + (N if f[2] > 0 else -1))]
                if not lo_v[a_]:
                    continue
                for ex, ez in edge:
                    for px in range(ex - FOOT + 1, ex + 1):
                        for pz in range(ez - FOOT + 1, ez + 1):
                            k = int(up_v[px, pz]) if 0 <= px < up_v.shape[0] and 0 <= pz < up_v.shape[1] else 0
                            if k and px + k > ex and pz + k > ez:
                                self.links.setdefault((y,) + a_, []).append((y + 1, px, pz))
                                self.links.setdefault((y + 1, px, pz), []).append((y,) + a_)

    def cell_of(self, y, x, z):
        return (int(x // N + self.lo[0]), y, int(z // N + self.lo[2]))

    def flood(self, starts):
        """Floods the footprints from the start cells (and whole eva cells from the hatch)."""
        seen, eva_seen = set(), set()
        todo, eva_todo = [], []
        for c in starts:
            v = self.valid.get(c[1])
            if v is None:
                continue
            b = self.cellv(c)
            todo += [(c[1], x, z) for x in range(b[0], b[0] + N) for z in range(b[2], b[2] + N) if v[x, z]]
        g = self.g
        while todo or eva_todo:
            while todo:
                n = todo.pop()
                if n in seen:
                    continue
                seen.add(n)
                y, x, z = n
                v = self.valid[y]
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    m = (y, x + dx, z + dz)
                    if 0 <= m[1] < v.shape[0] and 0 <= m[2] < v.shape[1] and v[m[1], m[2]] and m not in seen:
                        todo.append(m)
                # a lane footprint and a full footprint that holds it: the character steps between them
                k = int(v[x, z])
                if k == LANE:
                    span = [(x - a, z - b) for a in range(FOOT - LANE + 1) for b in range(FOOT - LANE + 1)]
                else:
                    span = [(x + a, z + b) for a in range(FOOT - LANE + 1) for b in range(FOOT - LANE + 1)]
                for mx, mz in span:
                    if 0 <= mx < v.shape[0] and 0 <= mz < v.shape[1] and v[mx, mz] and v[mx, mz] != k \
                            and (y, mx, mz) not in seen:
                        todo.append((y, mx, mz))
                todo += [m for m in self.links.get(n, ()) if m not in seen]
                # a hatch in the cell, or in its floor, ceiling or walls, leads outside
                k = int(v[x, z])
                for cx in {x // N, (x + k - 1) // N}:
                    for cz in {z // N, (z + k - 1) // N}:
                        c = (int(cx + self.lo[0]), y, int(cz + self.lo[2]))
                        for d in ((0, 0, 0),) + NEIGH:
                            h = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                            hb = g.occ.get(h)
                            if h not in eva_seen and is_hatch(hb):
                                eva_todo += [tuple(int(v) for v in hc) for hc in hb.cells()]
            while eva_todo:
                c = eva_todo.pop()
                if c in eva_seen:
                    continue
                eva_seen.add(c)
                for d in NEIGH:
                    n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                    if n not in eva_seen and self.eva(n) and (n in self.eva_walk or is_hatch(g.occ.get(n))):
                        eva_todo.append(n)
        self.seen, self.eva_seen = seen, eva_seen

    def reached_cells(self):
        """Cells a character stands in (any reached footprint touching them)."""
        out = set(self.eva_seen)
        for y, x, z in self.seen:
            k = int(self.valid[y][x, z])
            for dx in range(k):
                for dz in range(k):
                    out.add(self.cell_of(y, x + dx, z + dz))
        return out

    def _free(self, c):
        """The columns of cell c with floor and clear body height by the models alone."""
        y = c[1]
        r0 = (y - int(self.lo[1])) * N
        v = self.cellv(c)
        sl = (slice(v[0], v[0] + N), slice(v[2], v[2] + N))
        floor = self.occ[sl[0], r0, sl[1]] | self.occ[sl[0], r0 - 1, sl[1]]
        clear = ~self.occ[sl[0], r0 + BODY[0]:r0 + BODY[1], sl[1]].any(axis=1)
        return {(y, v[0] + i, v[2] + j) for i, j in np.argwhere(floor & clear)}

    def usable(self, b, dirs, within=None):
        """Whether a reached footprint touches the block's use side: the free space inside its own
        cells, or the 0.5 m strip in front of one of its access faces (world directions dirs). A seat
        is used from beside its free space (the chair's side), from outside its cell. within: only
        footprints in these cells count (a block used from a particular room)."""
        own = {tuple(int(v) for v in c) for c in b.cells()}
        zone = set()
        if b.key in SEATS:
            for c in own:
                for y, x, z in self._free(c):
                    zone |= {(y, x + dx, z + dz) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))
                             if self.cell_of(y, x + dx, z + dz) not in own}      # straight out, not round a corner
            dirs = ()
        for c in own if b.key not in SEATS else ():
            base = self.cellv(c)
            zone |= {(c[1], x, z) for x in range(base[0], base[0] + N) for z in range(base[2], base[2] + N)}
        for c in own:
            for d in dirs:
                n = (c[0] + d[0], c[1], c[2] + d[2])
                if d[1] or n in own:
                    continue
                nb = self.cellv(n)
                xs = range(nb[0], nb[0] + N) if not d[0] else (range(nb[0], nb[0] + LANE) if d[0] > 0 else range(nb[0] + N - LANE, nb[0] + N))
                zs = range(nb[2], nb[2] + N) if not d[2] else (range(nb[2], nb[2] + LANE) if d[2] > 0 else range(nb[2] + N - LANE, nb[2] + N))
                zone |= {(c[1], x, z) for x in xs for z in zs}
        for y, x, z in self.seen:
            k = int(self.valid[y][x, z])
            if within is not None and not all(self.cell_of(y, x + dx, z + dz) in within
                                              for dx in range(k) for dz in range(k)):
                continue
            for dx in range(k):
                for dz in range(k):
                    if (y, x + dx, z + dz) in zone:
                        return True
        return False
