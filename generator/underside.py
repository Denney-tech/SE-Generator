"""The station's underside (the owner, 2026-11-10): a ring of hydrogen tank columns under the lower section, one large
main engine at the centre inside the ring, and smaller engines outside it in groups of 8, never buried or hidden by
the tanks (flush is fine). Engines only on the bottom; their exhaust down, so they lift (the game pushes a thruster
toward its Backward face: MyThrust.ThrustForce = -Forward x force).

A programme's "underside" (radii in cells from the axis at 1:8, scaled with the hull; "at_scale": {"2": {...}}
replaces keys at that scale):
  centre   {key}                                     the main engine on the axis
  rings    [{r, count, phase, column: [keys top first], small, small_layers}]
                                                     tank columns: `count` round the axis at radius r, the first at
                                                     `phase` degrees; each a stack of 3 x 3 x 3 tanks (a regular one
                                                     capped by an industrial one, the owner's choice); `small` tanks
                                                     between neighbouring columns, on each 3-cell layer where one
                                                     fits against both (rounding the ring)
  engines  [{key, r, count, phase}]                   engine rings outside the tanks
  collar   the armour that fills between a block's top and the hull over it (every column of its footprint), so
           nothing hangs in space: the hull's underside slopes (the spindle's cone)

Each block hangs under the hull: its top row one below the lowest hull cell over its footprint; the gap over the
rest of its footprint filled with collar armour up to the hull.
"""
import collections
import math

import numpy as np

from .lib import sebp

COLLAR = "CubeBlock/LargeBlockArmorBlock"


def _knobs(prog):
    u = dict(prog.get("underside") or {})
    over = (u.pop("at_scale", None) or {}).get(str(int(prog.get("scale", 1))))
    if over:
        u.update(over)
    return u


def _ext(key, fwd, up):
    from .sketch import _defs
    d = _defs(key)
    return [int(round(v)) for v in np.abs(sebp.basis(fwd, up)) @ np.array(d["size"], float)]


def build(prog, g, hull, put, placed, report, W):
    """Lay the underside (the docstring) into grid g; hull: sketch._Hull (its cells)."""
    u = _knobs(prog)
    if not u:
        return None
    under = {}                                                     # (x, z) -> the lowest hull cell's y
    for (x, y, z) in hull.at:
        if y < under.get((x, z), 10 ** 6):
            under[(x, z)] = y
    rep = {"tanks": 0, "small tanks": 0, "engines": 0, "collar": 0, "lift_mn": 0.0, "power_mw": 0.0, "skipped": []}

    def hang(key, cx, cz, fwd="Forward", up="Up", top=None, name=None, collar=True):
        """Place key centred on (cx, cz) under the hull (or with its top row at `top`): (min cell, top row) or
        None."""
        ext = _ext(key, fwd, up)
        x0 = int(math.floor(cx - ext[0] / 2.0 + 0.5))
        z0 = int(math.floor(cz - ext[2] / 2.0 + 0.5))
        foot = [(x0 + i, z0 + k) for i in range(ext[0]) for k in range(ext[2])]
        if top is None:
            ys = [under[c] for c in foot if c in under]
            if not ys:
                rep["skipped"].append("%s at (%.1f, %.1f): no hull over it" % (key, cx, cz))
                return None
            top = min(ys) - 1
        mn = (x0, top - ext[1] + 1, z0)
        if not g.fits(key, mn, fwd, up):
            rep["skipped"].append("%s at (%.1f, %.1f): its cells are taken" % (key, cx, cz))
            return None
        put(key, mn, fwd, up, name=name)
        if collar:
            for (x, z) in foot:                                    # flush to the hull over every column
                for y in range(top + 1, under.get((x, z), top + 1)):
                    if g.at((x, y, z)) is None and put(COLLAR, (x, y, z)):
                        rep["collar"] += 1
        return mn, top

    def lift(key):
        from .sketch import _defs
        st = _defs(key).get("stats") or {}
        f = float(st.get("ForceMagnitude") or 0)
        lo, hi = float(st.get("MinPlanetaryInfluence", 0)), float(st.get("MaxPlanetaryInfluence", 1))
        e0 = float(st.get("EffectivenessAtMinInfluence", 1))
        e1 = float(st.get("EffectivenessAtMaxInfluence", 1))
        v = min(1.0, max(0.0, (0.0 - lo) / (hi - lo))) if hi != lo else 0.0   # in space (no air)
        return f * (e0 + (e1 - e0) * v) / 1e6, float(st.get("MaxPowerConsumption") or 0)

    # the main engine, exhaust down
    c = u.get("centre")
    if c and hang(c["key"], 0.0, 0.0, "Down", "Forward", name="Main Engine"):
        rep["engines"] += 1
        f, p = lift(c["key"])
        rep["lift_mn"] += f
        rep["power_mw"] += p
    # the tank columns and the small tanks between them
    for ring in u.get("rings", []):
        n, r, ph = int(ring["count"]), float(ring["r"]), float(ring.get("phase", 0))
        tops = []
        for k in range(n):
            a = math.radians(ph + 360.0 * k / n)
            cx, cz = r * math.cos(a), r * math.sin(a)
            top = first = None
            for j, key in enumerate(ring["column"]):
                got = hang(key, cx, cz, top=top, collar=(j == 0), name="H2 Tank %d%s" % (k + 1, "" if j == 0 else
                                                                                              " Cap"))
                if not got:
                    break
                rep["tanks"] += 1
                first = got[1] if first is None else first
                top = got[0][1] - 1
            tops.append(first)
        small = ring.get("small")
        if small:
            for k in range(n):
                a = math.radians(ph + 360.0 * (k + 0.5) / n)
                cx, cz = r * math.cos(a), r * math.sin(a)
                tang = (-math.sin(a), math.cos(a))
                fwd = "Right" if abs(tang[0]) < abs(tang[1]) else "Forward"   # its 2 cells along the ring
                ys = [t for t in (tops[k], tops[(k + 1) % n]) if t is not None]
                if not ys:
                    continue
                ext = _ext(small, fwd, "Up")
                x0 = int(math.floor(cx - ext[0] / 2.0 + 0.5))
                z0 = int(math.floor(cz - ext[2] / 2.0 + 0.5))
                for layer in range(int(ring.get("small_layers", len(ring["column"])))):
                    y = min(ys) - 1 - 3 * layer                    # the layer's middle row, in both columns
                    mn = (x0, y, z0)
                    cells = [(x0 + i, y, z0 + kk) for i in range(ext[0]) for kk in range(ext[2])]
                    touches = any(g.at((cx_ + dx, y, cz_ + dz)) is not None and (cx_ + dx, y, cz_ + dz) not in cells
                                  for (cx_, _, cz_) in cells for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                    if touches and g.fits(small, mn, fwd, "Up") and put(small, mn, fwd, "Up"):
                        rep["small tanks"] += 1
    # the engines outside the tanks, exhaust down
    for ring in u.get("engines", []):
        n, r, ph = int(ring["count"]), float(ring["r"]), float(ring.get("phase", 0))
        for k in range(n):
            a = math.radians(ph + 360.0 * k / n)
            if hang(ring["key"], r * math.cos(a), r * math.sin(a), "Down", "Forward",
                    name="Engine %d" % (rep["engines"] + 1)):
                rep["engines"] += 1
                f, p = lift(ring["key"])
                rep["lift_mn"] += f
                rep["power_mw"] += p
    rep["lift_mn"] = round(rep["lift_mn"], 1)
    report["underside"] = rep
    for w in rep["skipped"]:
        report["warnings"].append("underside: " + w)
    return rep


def topside(prog, g, hull, put, placed, report):
    """The drum's top between the docking arms (the owner, 2026-11-10): oxygen and algae farms with lab oxygen
    tanks, as greebles, on the four diagonals. The programme's "drum_top": {r (1:8 cells), y: [lo, hi] (the rows
    the drum's top surface lies in), at_scale}. Each plot is mirrored to the four quadrants: rows of farms along x
    (an aisle between rows), their panels up (Forward up: a farm's panel faces its Forward), lab tanks at the rows'
    ends."""
    u = dict(prog.get("drum_top") or {})
    over = (u.pop("at_scale", None) or {}).get(str(int(prog.get("scale", 1))))
    if over:
        u.update(over)
    if not u:
        return None
    lo, hi = u["y"]
    top = {}
    for (x, y, z) in hull.at:
        if lo <= y <= hi and y > top.get((x, z), -10 ** 6):
            top[(x, z)] = y
    farms = u.get("farms", ["OxygenFarm/LargeBlockOxygenFarmReskin", "FunctionalBlock/LargeBlockAlgaeFarmReskin",
                            "OxygenFarm/LargeBlockOxygenFarmReskin"])
    tank = u.get("tank", "OxygenTank/LargeBlockOxygenTankLab")
    rows = int(u.get("rows", len(farms)))
    r = float(u["r"])
    c0 = r / math.sqrt(2.0)
    rep = collections.Counter()

    def sit(key, cells_xz, fwd, up, name):
        ys = [top[c] for c in cells_xz if c in top]
        if len(ys) < len(cells_xz):
            return False
        mn = (min(c[0] for c in cells_xz), max(ys) + 1, min(c[1] for c in cells_xz))
        if not g.fits(key, mn, fwd, up):
            return False
        return put(key, mn, fwd, up, name=name)
    for sx in (1, -1):
        for sz in (1, -1):
            cx, cz = int(round(c0)), int(round(c0))
            for i in range(rows):
                key = farms[i % len(farms)]
                z = cz + 2 * (i - rows // 2)                       # rows two apart: an aisle between
                xs = [cx - 1, cx, cx + 1]
                cells = [(sx * x, sz * z) for x in xs]
                if sit(key, cells, "Up", "Backward", "Drum Top %s" % ("Algae Farm" if "Algae" in key else
                                                                      "Oxygen Farm")):
                    rep["farms"] += 1
                for ex in (cx + 2, cx - 3):                        # a lab tank (2 long) at each end of the row
                    tc = [(sx * ex, sz * z), (sx * (ex + 1), sz * z)]
                    if sit(tank, tc, "Forward", "Up", "Drum Top Oxygen Tank"):
                        rep["tanks"] += 1
    report["drum_top"] = dict(rep)
    return rep
