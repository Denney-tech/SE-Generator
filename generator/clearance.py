"""Docked craft and their carrier: the way out, and what the carrier may give up to make room (the owner,
2026-11-17; plan Phase 3, "the carrier makes room").

Everything here is judged on the blocks' real shapes (the walk model's surface points of each block's mesh,
lib/walkmodel.points), in the carrier's own frame (its main grid's axes, metres): a carrier saved turned in the world
would otherwise have its blocks' boxes swell, and cell boxes overstate thin blocks (a drone rests in a cradle of
catwalks, half beams 5 cm from its sides).

- **The way out** (exits): a craft slid straight along one of the carrier's six axes, its footprint shrunk by a
  little (SNUG: a cradle that fits snugly isn't in the way), meets nothing; doors and Gates count as open. The owner:
  outside a hangar any straight way works, preferably outward away from the ship (`outward`); a hangar's craft need at
  least one exit they can circulate to, even if others leave first (`leave_order`), and leaving in any order is
  preferred.
- **What the carrier gives up** (give_up): its bay's fittings (catwalks, beams, railings, lights, decor, interior
  walls; walls and decor only where they hold no room's air) at its swap tier; machinery (its main grid's tanks,
  batteries, reactors, containers, refineries, assemblers) moves at its shift tier: the carrier is built again
  without it, a target bringing its capacity back, kept clear of the craft and their ways out (reproduce.make_room);
  hull and airtight armour never; when the hull itself stands in a craft's way, a moulded stretch of the carrier
  through the bay (bay_stretch), at the shift tier of its envelope stage (STRETCH_STAGE).
"""
import collections
import os
import sys

import numpy as np

from .stages.adjust import _pose, tier

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import sebp  # noqa: E402
import walkmodel  # noqa: E402

FITTINGS = {"catwalks", "trusses, pipes and beams", "railings and trim", "interior lights and inset decor", "neon",
            "exterior lights", "walls and pillars"}
AIR_FITTINGS = {"interior lights and inset decor", "walls and pillars", "neon"}   # only where they hold no air
DOORS = ("Door/", "AdvancedDoor/", "AirtightSlideDoor/", "AirtightHangarDoor/")
MOVABLE = ("cargo", "power", "storage", "h2", "o2", "refineries", "assemblers")    # adjust.KINDS placed "inside"
MOVE_TIERS = ("shift", "re-place", "style only")
STRETCH_STAGE = "envelope"     # the carrier's stage whose tier allows its bay stretched for a craft (the hull's shape)
COL = 0.1           # metres: the sweep's columns
SNUG = 1            # columns the craft's footprint is shrunk by
AHEAD = 0.1         # metres: what lies less than this ahead of the craft's trailing face in a column rests on it
NEIGH = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


class Shapes:
    """Blocks' surface points in the carrier's frame (metres along its main grid's axes)."""

    def __init__(self, design):
        self.design = design
        self.poses = {g["index"]: _pose(g["xml"]) for g in design["grids"]}
        self.main = next((g["index"] for g in design["grids"] if g["role"] == "main"), 0)
        self.R0, self.p0, self.s0 = self.poses[self.main]
        self._local = {}
        fr = (design.get("plan") or {}).get("frame") or {}
        try:
            from .analyze.shell import ship_axes
            self.f, self.u, self.r = ship_axes(fr)
        except (KeyError, TypeError):
            self.f = self.u = self.r = None

    def frame(self):
        return self.R0, self.p0

    def points(self, a, pose=None):
        R, p, s = pose or self.poses[a["grid"]]
        k = (a["key"], a["fwd"], a["up"], s)
        if k not in self._local:
            b = sebp.Block(None, a["key"], (0, 0, 0), a["fwd"], a["up"], None, None, None, None, 0)
            pts = walkmodel.points(a["key"])
            if pts is None:                               # no model: the whole box, sampled
                ext = np.array(b.ext, float)
                g = np.stack(np.meshgrid(*[np.linspace(-0.5, e - 0.5, int(e * 4) + 1) for e in ext], indexing="ij"),
                             -1).reshape(-1, 3)
                self._local[k] = g * s
            else:
                self._local[k] = pts @ b.R.T + (b.centre() * s + b.R @ np.array(b.d.get("model_offset", [0, 0, 0]), float))
        w = (R @ (self._local[k] + np.array(a["min"], float) * s).T).T + p
        return (self.R0.T @ (w - self.p0).T).T

    def box(self, a, pose=None):
        P = self.points(a, pose)
        return P.min(axis=0), P.max(axis=0)

    def name(self, ax, sg):
        """A direction in the ship's words (forward, back, up, down, right, left), else the axis."""
        v = np.zeros(3, int)
        v[ax] = sg
        if self.f is not None:
            from .analyze.shell import ship_dir
            n = ship_dir(v, self.f, self.u, self.r)
            if n != "?":
                return n
        return "xyz"[ax] + ("+" if sg > 0 else "-")


def obstacles(shapes, anchors, pose_of=None):
    """[(anchor, points, lo, hi)] for blocks in a craft's way: doors and Gates are open."""
    out = []
    for a in anchors:
        if a["key"].startswith(DOORS):
            continue
        P = shapes.points(a, pose_of(a) if pose_of else None)
        out.append((a, P, P.min(axis=0), P.max(axis=0)))
    return out


def _footprint(P, ax):
    """The craft's columns across `ax`: {(u, v): (min, max) along ax}, filled between its surface (each row from its
    first column to its last) and shrunk by SNUG columns."""
    o = [i for i in range(3) if i != ax]
    q = np.floor(P[:, o] / COL).astype(np.int64)
    cols = {}
    for (u, v), w in zip(map(tuple, q), P[:, ax]):
        c = cols.get((u, v))
        cols[(u, v)] = (w, w) if c is None else (min(c[0], w), max(c[1], w))
    rows = collections.defaultdict(list)
    for (u, v), r in cols.items():
        rows[u].append((v, r))
    full = {}
    for u, lst in rows.items():
        lst.sort()
        for (v0, r0), (v1, r1) in zip(lst, lst[1:]):
            for v in range(v0, v1 + 1):
                c = full.get((u, v))
                lo_, hi_ = min(r0[0], r1[0]), max(r0[1], r1[1])
                full[(u, v)] = (lo_, hi_) if c is None else (min(c[0], lo_), max(c[1], hi_))
        for v, r in lst:
            c = full.get((u, v), r)
            full[(u, v)] = (min(c[0], r[0]), max(c[1], r[1]))
    k = range(-SNUG, SNUG + 1)
    return {c: r for c, r in full.items() if all((c[0] + du, c[1] + dv) in full for du in k for dv in k)}, o


def exits(P, obs):
    """{(axis, sign): [the obstacles' anchors in the way]} for a craft's points P slid along each axis."""
    lo, hi = P.min(axis=0), P.max(axis=0)
    out = {}
    for ax in range(3):
        cols, o = _footprint(P, ax)
        if not cols:
            out[(ax, 1)] = out[(ax, -1)] = []
            continue
        keys = np.array(sorted(cols), np.int64)
        code = keys[:, 0] * 1_000_003 + keys[:, 1]
        order = np.argsort(code)
        code = code[order]
        mins = np.array([cols[tuple(k)][0] for k in keys])[order]
        maxs = np.array([cols[tuple(k)][1] for k in keys])[order]
        flo = np.array([keys[:, 0].min(), keys[:, 1].min()]) * COL
        fhi = (np.array([keys[:, 0].max(), keys[:, 1].max()]) + 1) * COL
        for sg in (1, -1):
            hit = []
            for a, Q, b0, b1 in obs:
                if (b1[o] < flo).any() or (b0[o] > fhi).any():
                    continue
                if (sg > 0 and b1[ax] < lo[ax]) or (sg < 0 and b0[ax] > hi[ax]):
                    continue
                qc = np.floor(Q[:, o] / COL).astype(np.int64)
                qk = qc[:, 0] * 1_000_003 + qc[:, 1]
                i = np.clip(np.searchsorted(code, qk), 0, len(code) - 1)
                inside = code[i] == qk
                if not inside.any():
                    continue
                w = Q[inside, ax]
                ahead = w > mins[i[inside]] + AHEAD if sg > 0 else w < maxs[i[inside]] - AHEAD
                if ahead.any():
                    hit.append(a)
            out[(ax, sg)] = hit
    return out


def outward(d, P, carrier_centre):
    """Whether a way out (axis, sign) leads away from the carrier's middle rather than across it."""
    ax, sg = d
    return (P.mean(axis=0)[ax] - carrier_centre[ax]) * sg >= 0


def leave_order(craft_pts, carrier_obs, shapes=None):
    """The docked craft leaving one after another: each needs a way out clear of the carrier and of the craft still
    docked. (order [(root, (axis, sign))], stuck [roots], any_order {root: bool: clear of every other craft too})."""
    own = {r: [(None, P, P.min(axis=0), P.max(axis=0))] for r, P in craft_pts.items()}
    clear = {r: [d for d, h in exits(P, carrier_obs).items() if not h] for r, P in craft_pts.items()}
    left, order = set(craft_pts), []
    any_order = {}
    for r in craft_pts:
        others = [o for r2, ob in own.items() if r2 != r for o in ob]
        e = exits(craft_pts[r], others) if others else {}
        any_order[r] = any(not e.get(d) for d in clear[r])
    while left:
        moved = False
        for r in sorted(left):
            others = [o for r2 in left if r2 != r for o in own[r2]]
            e = exits(craft_pts[r], others) if others else {}
            ok = [d for d in clear[r] if not e.get(d)]
            if ok:
                order.append((r, ok[0]))
                left.discard(r)
                moved = True
                break
        if not moved:
            break
    return order, sorted(left), any_order, clear


def fid_fn(fidelity, stage_fidelity):
    """The carrier's fidelity for a block's stage on its grid, as engine.run reads it (grid and stage, grid, stage,
    master)."""
    sf = stage_fidelity or {}

    def fid(stage, grid):
        for key in ("grid:%d:%s" % (grid, stage), "grid:%d" % grid):
            if key in sf:
                return float(sf[key])
        return float(sf.get(stage, fidelity))
    return fid


def room_cells(design, shapes):
    """{main-grid cell: room index} from the design's plan (cell centres in the first grid's frame, metres)."""
    poses = shapes.poses
    Rf, pf, _ = poses[min(poses)]
    R0, p0, s0 = poses[shapes.main]
    out = {}
    for i, room in enumerate((design.get("plan") or {}).get("rooms") or []):
        for w in room["cells"]:
            world = Rf @ np.array(w, float) + pf
            out[tuple(int(v) for v in np.rint(R0.T @ (world - p0) / s0))] = i
    return out


def give_up(a, fid, rooms, occupied, main=0):
    """What the carrier may do with one of its blocks in a grown craft's way: "fitting" (given up at its swap tier),
    "machinery" (moved at its shift tier: kind_of names its target) or None (kept: hull, airtight armour, the dock
    itself, machinery on a joint's sub-grid)."""
    from .stages.furnish import lib
    from .stages.skin import cells_of
    fam = lib().get(a["key"], {}).get("family")
    f = fid(a.get("stage") or "placement", a["grid"])
    if fam in FITTINGS and tier(f) != "keep":
        if fam in AIR_FITTINGS and a["grid"] != main:
            return None                      # (on a sub-grid: its cells aren't the rooms', so kept)
        if fam in AIR_FITTINGS:              # a wall or an inset light between two rooms (or a room and space) holds air
            sides = set()
            for c in cells_of(a):
                for n in NEIGH:
                    x = (c[0] + n[0], c[1] + n[1], c[2] + n[2])
                    if x in rooms:
                        sides.add(rooms[x])
                    elif x not in occupied:
                        sides.add("open")
            if len(sides) >= 2:
                return None
        return "fitting"
    if a["grid"] == main and tier(f) in MOVE_TIERS and kind_of(a):
        return "machinery"
    return None


def kind_of(a):
    """The target a machine counts toward (adjust.KINDS: h2, cargo, storage ...), or None."""
    from .stages.adjust import KINDS
    return next((t for t in MOVABLE if KINDS[t]["test"](a)), None)


def bay_stretch(shapes, added, pose_of, kept, craft_pts):
    """The stretch that makes room for a craft's additions (and a thruster's flame) where the carrier's hull (`kept`: [(anchor, lo, hi)] in the
    carrier's frame) stands in their way: along the axis the craft grows into it, cut just before the first kept
    block in the way (the craft's middle stays behind the cut, so it stays put while the hull beyond moves), by the
    depth of the overlap in cells. A stretch spec (stretch.make: {"at": station, "by", "axis", "moulded"}) or None."""
    s0 = shapes.s0
    mid = craft_pts.mean(axis=0)
    from .stages.adjust import flame_cells
    hits = []
    for a in added:
        P = shapes.points(a, pose_of(a))
        parts = [(P.min(axis=0), P.max(axis=0))]
        if a["key"].startswith("Thrust/"):                # its flame's cells too: a flame mustn't blast the hull
            R, p, s_ = pose_of(a)
            for fc in flame_cells(a):
                cs = np.array([[fc[0] + i, fc[1] + j, fc[2] + k] for i in (-0.5, 0.5) for j in (-0.5, 0.5)
                               for k in (-0.5, 0.5)], float) * s_
                w = (R @ cs.T).T + p
                loc = (shapes.R0.T @ (w - shapes.p0).T).T
                parts.append((loc.min(axis=0), loc.max(axis=0)))
        for b0, b1 in parts:
            for x, k0, k1 in kept:
                if (b1 - 0.05 > k0).all() and (b0 + 0.05 < k1).all():
                    hits.append((b0, b1, k0, k1))
    if not hits:
        return None
    centre = np.mean([(k0 + k1) / 2 for _, _, k0, k1 in hits], axis=0) - mid
    ax = int(np.argmax(np.abs(centre)))
    sg = 1 if centre[ax] > 0 else -1
    if sg > 0:
        near = min(k0[ax] for _, _, k0, _ in hits)
        depth = max(b1[ax] for b0, b1, _, _ in hits) - near
        t = int(np.floor(near / s0 + 0.5)) - 1              # the cut between t and t + 1: the kept blocks from t + 1 on
    else:
        near = max(k1[ax] for _, _, _, k1 in hits)
        depth = near - min(b0[ax] for b0, _, _, _ in hits)
        t = int(np.ceil(near / s0 - 0.5)) + 1
    if (mid[ax] / s0 - (t + 0.5 * sg)) * sg > 0:
        return None                                         # (the craft's middle past the cut plane: it would move too)
    return {"at": str(t), "by": max(1, int(np.ceil(depth / s0 - 1e-6))), "axis": "xyz"[ax] + ("+" if sg > 0 else "-"),
            "moulded": True}


def corridor(P, way, bounds, margin=0.25):
    """The box a craft (points P) sweeps leaving along `way` (axis, sign) to the carrier's bounds (lo, hi), a margin
    around it: kept clear when the carrier places anything again."""
    ax, sg = way
    lo, hi = P.min(axis=0) - margin, P.max(axis=0) + margin
    if sg > 0:
        hi[ax] = max(hi[ax], bounds[1][ax] + margin)
    else:
        lo[ax] = min(lo[ax], bounds[0][ax] - margin)
    return lo, hi
