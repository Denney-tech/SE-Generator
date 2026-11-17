"""Exterior fittings on the hull's level platforms, placed with the station's radial symmetry (the owner, 2026-11-11):
every placement is made in one eighth of the plan (the wedge 0 <= z < x) and copied by the 8 symmetries of the
square (the x and z planes and the diagonals), turned with it, so the station reads the same from every side.

A platform cell is a column whose top hull cell (within a height range) is a full armour block with open space over
it: the level rings of a terraced top, never a slope (the owner, 2026-11-11: nothing overhangs the angled armour).
Rings are the platforms' distinct heights, the highest (innermost) first.

  topside      the drum's top between the docking arms: turrets on the outer ring's corners by the diagonals, then
               farms (oxygen and algae, Apex reskins) and lab oxygen tanks packed onto the platforms, turned to fit:
               the outer ring leans to farms, the inner ring to tanks, and cells near an arm (its shadow) to tanks;
               nothing under or hard by an arm
  saucer_top   laser antennas (greebles) on the saucer's top
  mast         the tower's antenna array: a dish on the mast's top, compact antennas round the mast's foot

Knobs in the programme ("drum_top", "saucer_top", "mast"; radii and heights in 1:8 cells unless "at_scale" gives a
scale's own, `y` the rows the surface lies in).
"""
import math

import numpy as np

from .lib import sebp

D8 = [((1, 0), (0, 1)), ((0, -1), (1, 0)), ((-1, 0), (0, -1)), ((0, 1), (-1, 0)),     # rotations (x, z) -> M(x, z)
      ((0, 1), (1, 0)), ((-1, 0), (0, 1)), ((0, -1), (-1, 0)), ((1, 0), (0, -1))]     # and reflections
D4_ROT = D8[:4]


def _knobs(prog, name):
    u = dict(prog.get(name) or {})
    over = (u.pop("at_scale", None) or {}).get(str(int(prog.get("scale", 1))))
    if over:
        u.update(over)
    return u


def _m(M, v):
    (a, b), (c, d) = M
    return (a * v[0] + b * v[2], v[1], c * v[0] + d * v[2])


def _cells(key, mn, fwd, up):
    from .sketch import _defs
    _defs(key)
    return sebp.Block(None, key, mn, fwd, up, None, None, None, None, 0).cells()


def images(key, mn, fwd, up, group=D8):
    """[(min, fwd, up)]: the block's copies under the symmetries (each turned with its cells; a copy whose turned
    pose doesn't take the turned cells is left out)."""
    cs = _cells(key, mn, fwd, up)
    out, seen = [], set()
    for M in group:
        tc = sorted(tuple(int(v) for v in _m(M, c)) for c in cs)
        f2 = sebp.VEC2DIR[tuple(int(v) for v in _m(M, sebp.DIRS[fwd]))]
        u2 = sebp.VEC2DIR[tuple(int(v) for v in _m(M, sebp.DIRS[up]))]
        m2 = tuple(int(min(c[i] for c in tc)) for i in range(3))
        if sorted(tuple(int(v) for v in c) for c in _cells(key, m2, f2, u2)) != tc or tuple(tc) in seen:
            continue
        seen.add(tuple(tc))
        out.append((m2, f2, u2))
    return out


def platforms(hull, y_lo, y_hi):
    """{(x, z): top row}: the level platform cells (the docstring) whose top hull cell lies in rows y_lo..y_hi."""
    top = {}
    for (x, y, z) in hull.at:
        if y_lo <= y <= y_hi and y > top.get((x, z), -10 ** 6):
            top[(x, z)] = y
    out = {}
    for (x, z), y in top.items():
        sub = hull.blocks[hull.at[(x, y, z)]][0]
        if "BlockArmorBlock" in sub and (x, y + 1, z) not in hull.at:
            out[(x, z)] = y
    return out


def _arm_bands(arms, plat):
    """[(axis, half width, y0)] of the docking arms lying on these platforms (0: along x, 2: along z)."""
    if not arms or not plat:
        return []
    ys = sorted(set(plat.values()))
    out = []
    for a in arms:
        if a["y"][0] - max(ys) <= 3 and a["y"][1] > min(ys):
            out += [(0, float(a["half_width"]), a["y"][0]), (2, float(a["half_width"]), a["y"][0])]
    return out


class Placer:
    """Placements copied by the symmetries, each copy clear of every other by a cell (`gap`)."""

    def __init__(self, g, put, gap=1, group=D8):
        self.g, self.put, self.gap, self.group = g, put, gap, group
        self.taken = set()

    def free(self, cells):
        for (x, y, z) in cells:
            for dx in range(-self.gap, self.gap + 1):
                for dz in range(-self.gap, self.gap + 1):
                    if (x + dx, y, z + dz) in self.taken:
                        return False
            if self.g.at((x, y, z)) is not None:
                return False
        return True

    def place(self, key, mn, fwd, up, name=None, props=None):
        ims = images(key, mn, fwd, up, self.group)
        cells = [_cells(key, m, f, u) for m, f, u in ims]
        if len(ims) < len(self.group) and self.group is D8:
            pass                                                   # a self-symmetric copy (on a mirror line)
        if not all(self.free(cs) for cs in cells):
            return 0
        allc = [c for cs in cells for c in cs]
        if len(set(allc)) != len(allc):                            # copies overlapping each other
            return 0
        n = 0
        for (m, f, u), cs in zip(ims, cells):
            if self.put(key, m, f, u, name=name, props=props):
                self.taken.update(cs)
                n += 1
        return n


def topside(prog, g, hull, put, placed, report, arms=None):
    """The drum's top (the module docstring; the owner's review of template 9, 2026-11-12). Its level rings, top down:
    the neck's disc (inside neck_r: nothing, the neck stands on it), the inner ring (O2 tanks), the outer ring (farms;
    tanks within arm_shade cells of an arm, in its shadow; a dome turret on each diagonal), the lip (the single
    turbolasers, pointing outward; no tanks or farms). Tanks and farms in clustered groups (`cluster` blocks, open
    deck `cluster_gap` cells between groups), clear of the docking arms, radially symmetric; never every free cell."""
    u = _knobs(prog, "drum_top")
    if not u:
        return None
    plat = platforms(hull, *u["y"])
    bands = _arm_bands(arms, plat)
    margin = float(u.get("arm_margin", 1))
    shade = float(u.get("arm_shade", 3))
    neck_r = float(u.get("neck_r", 0))

    def arm_dist(x, z):
        """Cells clear of the nearest arm's side (<= 0: under it or hard by it)."""
        d = 10 ** 6
        for axis, hw, _y in bands:
            across = abs(z) if axis == 0 else abs(x)
            d = min(d, across - hw - margin)
        return d
    deck = {c: y for c, y in plat.items() if math.hypot(*c) > neck_r}           # off the neck's disc
    rep = {"platform cells": len(plat), "turrets": 0, "domes": 0, "farms": 0, "tanks": 0, "clusters": 0}
    wedge = {c: y for c, y in deck.items() if 0 <= c[1] < c[0] and arm_dist(*c) > 0}
    levels = sorted(set(wedge.values()), reverse=True)             # inner ring, outer ring, lip (top down), between
    if len(levels) < 2:                                            # the arms (their own tops aren't rings)
        report["warnings"].append("drum top: fewer than two level rings off the neck's disc")
        report["drum_top"] = rep
        return rep
    name_of = {levels[0]: "inner", levels[1]: "outer"}
    for y in levels[2:]:
        name_of[y] = "lip"
    ring = {c: name_of.get(y) for c, y in deck.items()}
    pl = Placer(g, put, gap=0)
    # turrets on the lip: the outer corners either side of the diagonal (33.75 degrees in the wedge), pointing out
    tk = u.get("turret")
    if tk:
        lip = [c for c in wedge if ring[c] == "lip"]
        a0 = math.radians(float(u.get("turret_angle", 33.75)))
        best = max(lip, key=lambda c: (-round(abs(math.atan2(c[1], c[0]) - a0), 1), math.hypot(*c)), default=None)
        if best:
            n = pl.place(tk, (best[0], wedge[best] + 1, best[1]), "Right", "Up", name="Drum Top Turret")   # +x: out
            rep["turrets"] += n
            if not n:
                report["warnings"].append("drum top: no room for the turret at %s" % (best,))
    # the dome turrets: one on each diagonal of the outer ring, its 2 x 2 straddling the diagonal (self-symmetric)
    dome = u.get("dome")
    if dome:
        from .sketch import _defs
        _defs(dome)
        diag = sorted((k for k in range(1, 200) if all(deck.get((k + i, k + j)) is not None and
                                                        ring.get((k + i, k + j)) == "outer" and
                                                        deck[(k + i, k + j)] == deck[(k, k)]
                                                        for i in (0, 1) for j in (0, 1))),
                      key=lambda k: -k)                            # the outermost spot on the ring
        for k in diag:
            n = pl.place(dome, (k, deck[(k, k)] + 1, k), "Right", "Up", name="Drum Top Dome Turret")
            if n:
                rep["domes"] += n
                break
        else:
            report["warnings"].append("drum top: no room for the dome turrets on the diagonals")
    # tanks and farms in clusters: along each ring from the arm toward the diagonal, a group of `cluster` blocks side
    # by side, then open deck before the next group
    farms = u.get("farms", ["OxygenFarm/LargeBlockOxygenFarmReskin", "FunctionalBlock/LargeBlockAlgaeFarmReskin"])
    tank = u.get("tank", "OxygenTank/LargeBlockOxygenTankLab")
    poses = {"farm": [("Up", "Backward"), ("Up", "Right")], "tank": [("Forward", "Up"), ("Right", "Up")]}
    c_lo, c_hi = (int(v) for v in u.get("cluster", [3, 4]))
    gap = int(u.get("cluster_gap", 2))

    def kind_at(c):
        if ring[c] == "inner":
            return "tank"
        if ring[c] == "outer":
            return "tank" if arm_dist(*c) <= shade else "farm"     # the arm's shadow
        return None

    def cands(r_name):
        out = []
        for (x, z), y in wedge.items():
            if ring[(x, z)] != r_name:
                continue
            kind = kind_at((x, z))
            keys = farms if kind == "farm" else [tank]
            key = keys[(x * 7 + z * 3) % len(keys)]
            for f, up in poses[kind]:
                cs = _cells(key, (x, y + 1, z), f, up)
                foot = [(c[0], c[2]) for c in cs]
                if not all(fc in wedge and wedge[fc] == y and kind_at(fc) == kind for fc in foot) or \
                        any(c[1] != y + 1 for c in cs):
                    continue
                if any(fc[1] >= fc[0] - 1 for fc in foot):         # off the diagonal (its mirror would join it)
                    continue
                out.append((math.atan2(z, x), -math.hypot(x, z), x, z, kind, key, f, up, y, cs))
        return sorted(out)
    for r_name in ("inner", "outer"):
        cl = cands(r_name)
        blocked, used = set(), set()                               # wedge cells: kept open / taken by a group
        for i0 in range(len(cl)):
            seed = cl[i0]
            if {(c[0], c[2]) for c in seed[-1]} & (blocked | used):
                continue
            group = [seed]                                         # plan the group: touching blocks, the ring's way
            gcells = {(c[0], c[2]) for c in seed[-1]}
            for cand in cl[i0 + 1:]:
                if len(group) >= c_hi:
                    break
                foot = {(c[0], c[2]) for c in cand[-1]}
                if foot & (gcells | blocked | used):
                    continue
                if any(abs(fx - gx) + abs(fz - gz) == 1 for fx, fz in foot for gx, gz in gcells):
                    group.append(cand)
                    gcells |= foot
            if len(group) < c_lo:
                blocked |= {(c[0], c[2]) for c in seed[-1]}
                continue
            n_ok = 0
            for _a, _r, x, z, kind, key, f, up, y, cs in group:
                n = pl.place(key, (x, y + 1, z), f, up,
                             name="Drum Top %s" % ("Oxygen Tank" if kind == "tank" else
                                                   "Algae Farm" if "Algae" in key else "Oxygen Farm"))
                if n:
                    rep["farms" if kind == "farm" else "tanks"] += n
                    n_ok += 1
            used |= gcells
            if n_ok:
                rep["clusters"] += 1
            for (x, z) in gcells:                                  # open deck round the group
                for dx in range(-gap, gap + 1):
                    for dz in range(-gap, gap + 1):
                        if (x + dx, z + dz) not in gcells:
                            blocked.add((x + dx, z + dz))
    rep["rings"] = len(levels)
    report["drum_top"] = rep
    return rep


def saucer_top(prog, g, hull, put, placed, report):
    """Laser antennas (greebles) on the saucer's top: on its outermost level ring, 8 by the symmetries."""
    u = _knobs(prog, "saucer_top")
    if not u:
        return None
    plat = platforms(hull, *u["y"])
    wedge = {c: y for c, y in plat.items() if 0 <= c[1] < c[0]}
    rep = {"laser antennas": 0}
    if not wedge:
        report["warnings"].append("saucer top: no level platform")
        report["saucer_top"] = rep
        return rep
    lowest = min(wedge.values())
    outer = [c for c, y in wedge.items() if y == lowest]
    a0 = math.radians(float(u.get("angle", 22.5)))
    best = max(outer, key=lambda c: (-round(abs(math.atan2(c[1], c[0]) - a0), 1), math.hypot(*c)), default=None)
    if best:
        pl = Placer(g, put, gap=1)
        rep["laser antennas"] = pl.place(u.get("key", "LaserAntenna/LargeBlockLaserAntenna"),
                                         (best[0], wedge[best] + 1, best[1]), "Forward", "Up", name="Laser Antenna")
    report["saucer_top"] = rep
    return rep


def mast(prog, g, hull, put, placed, report):
    """The tower's antenna array: the dish on the mast's top, compact antennas round the mast's foot (on the level
    platform there), turned four ways."""
    u = _knobs(prog, "mast")
    if not u:
        return None
    rep = {"dish": 0, "antennas": 0}
    col = [y for (x, y, z) in hull.at if (x, z) == (0, 0)]
    if not col:
        report["warnings"].append("mast: no hull on the axis")
        report["mast"] = rep
        return rep
    ytop = max(col)
    dish = u.get("dish", "RadioAntenna/LargeBlockRadioAntennaDish")
    from .sketch import _defs
    d = _defs(dish)
    mn = (-(d["size"][0] // 2), ytop + 1, -(d["size"][2] // 2))
    if g.fits(dish, mn, "Forward", "Up") and put(dish, mn, "Forward", "Up", name="Lormar Comms Dish",
                                                   props=[("BroadcastRadius", u.get("radius", 50000)),
                                                          ("EnableBroadcasting", "true"),
                                                          ("HudText", u.get("hud", "Lormar"))]):
        rep["dish"] = 1
    else:
        report["warnings"].append("mast: no room for the dish on its top")
    plat = platforms(hull, *u["y"])
    if plat:
        r0 = float(u.get("r", 4))
        cand = sorted((c for c in plat if c[1] == 0 and c[0] > 0), key=lambda c: abs(c[0] - r0))
        if cand:
            c = cand[0]
            pl = Placer(g, put, gap=0, group=D4_ROT)
            rep["antennas"] = pl.place(u.get("key", "RadioAntenna/LargeBlockCompactRadioAntenna"),
                                       (c[0], plat[c] + 1, c[1]), "Forward", "Up", name="Lormar Antenna",
                                       props=[("BroadcastRadius", u.get("antenna_radius", 10000)),
                                              ("EnableBroadcasting", "false")])
    report["mast"] = rep
    return rep
