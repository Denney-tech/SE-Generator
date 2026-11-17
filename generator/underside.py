"""The station's underside (the owner, 2026-11-10/11): a ring of hydrogen tank columns under the lower section, one
large main engine at the centre inside the ring, and smaller engines outside it in groups of 8, never buried or hidden
by the tanks. Engines only on the bottom; their exhaust down, so they lift (the game pushes a thruster toward its
Backward face: MyThrust.ThrustForce = -Forward x force).

The owner's review of sketch 17 (2026-11-11): the tanks and engines radially symmetric (no column a cell off), each
inset into the hull a little, the armour curving round it as a shroud to protect it (the engines most), and each
column's industrial tank turned so its base faces the regular tank above it.

A programme's "underside" (radii in cells from the axis; "at_scale": {"2": {...}} replaces keys at that scale):
  centre   {key, shroud}                              the main engine on the axis
  rings    [{r, count, phase, column: [keys top first], small, shroud}]   tank columns round the axis
  engines  [{key, r, count, phase, shroud}]           engine rings outside the tanks
  inset    cells each block's top sits up inside the hull (its socket)
  collar   the shroud's thickness (cells); a ring's or engine's "shroud": how far (cells) the shroud reaches down
           over the block

Positions (positions): every ring's angles in the wedge 0..45 degrees are placed at whole cells (on a mirror line
exactly on it) and copied by the square's 8 symmetries, so the layout is the same from every side. The hull is cut
to match before it is fitted (hull_cuts: a socket over each block's footprint, a round shroud round it); then each
block hangs under its socket's ceiling (build).
"""
import math

import numpy as np

from .lib import sebp

COLLAR = "CubeBlock/LargeBlockArmorBlock"
D8 = [((1, 0), (0, 1)), ((0, -1), (1, 0)), ((-1, 0), (0, -1)), ((0, 1), (-1, 0)),
      ((0, 1), (1, 0)), ((-1, 0), (0, 1)), ((0, -1), (-1, 0)), ((1, 0), (0, -1))]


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


def _centres(r, count, phase):
    """Whole-cell centres for `count` items round the axis at radius r from `phase` degrees, symmetric under the
    square's 8 symmetries: the angles in 0..45 placed (on the 0 and 45 degree lines exactly on them), the rest their
    copies."""
    out = set()
    for k in range(count):
        a = (phase + 360.0 * k / count) % 360.0
        if not -1e-6 <= a <= 45.0 + 1e-6:
            continue
        if abs(a) < 1e-6:
            c = (int(round(r)), 0)
        elif abs(a - 45.0) < 1e-6:
            v = int(round(r / math.sqrt(2.0)))
            c = (v, v)
        else:
            c = (int(round(r * math.cos(math.radians(a)))), int(round(r * math.sin(math.radians(a)))))
        for (p, q), (s, t) in D8:
            out.add((p * c[0] + q * c[1], s * c[0] + t * c[1]))
    return sorted(out, key=lambda c: (math.atan2(c[1], c[0]) % (2 * math.pi), c))


def positions(prog):
    """[{what, keys, cx, cz, ext (x, z), shroud}] of every block group under the station (the docstring)."""
    u = _knobs(prog)
    out = []
    c = u.get("centre")
    if c:
        e = _ext(c["key"], "Down", "Forward")
        out.append({"what": "centre", "keys": [c["key"]], "cx": 0, "cz": 0, "ext": (e[0], e[2]),
                    "shroud": float(c.get("shroud", 2))})
    for ring in u.get("rings", []):
        e = _ext(ring["column"][0], "Forward", "Up")
        for (x, z) in _centres(float(ring["r"]), int(ring["count"]), float(ring.get("phase", 0))):
            out.append({"what": "column", "keys": list(ring["column"]), "cx": x, "cz": z, "ext": (e[0], e[2]),
                        "shroud": float(ring.get("shroud", 1)), "ring": ring})
    for ring in u.get("engines", []):
        e = _ext(ring["key"], "Down", "Forward")
        for (x, z) in _centres(float(ring["r"]), int(ring["count"]), float(ring.get("phase", 0))):
            out.append({"what": "engine", "keys": [ring["key"]], "cx": x, "cz": z, "ext": (e[0], e[2]),
                        "shroud": float(ring.get("shroud", 2))})
    return out


def _bottom(profile, r):
    """The hull's underside height at radius r (the profile's lowest crossing there), or None."""
    p = [tuple(map(float, v)) for v in profile]
    ys = []
    for (r0, y0), (r1, y1) in zip(p, p[1:] + p[:1]):
        if (r0 - r) * (r1 - r) <= 0 and r0 != r1:
            ys.append(y0 + (r - r0) * (y1 - y0) / (r1 - r0))
        elif r0 == r1 == r:
            ys += [y0, y1]
    return min(ys) if ys else None


def _foot(p):
    x0 = int(math.floor(p["cx"] - p["ext"][0] / 2.0 + 0.5))
    z0 = int(math.floor(p["cz"] - p["ext"][1] / 2.0 + 0.5))
    return x0, z0, x0 + p["ext"][0] - 1, z0 + p["ext"][1] - 1


def tops(prog, lathe_spec):
    """{(cx, cz): the top row of the block group there}: inset rows up into the hull from its underside at the
    footprint's innermost cell."""
    u = _knobs(prog)
    inset = int(u.get("inset", 1))
    out = {}
    for p in positions(prog):
        x0, z0, x1, z1 = _foot(p)
        r_in = min(math.hypot(x, z) for x in (x0, x1, p["cx"]) for z in (z0, z1, p["cz"])
                   if x0 <= x <= x1 and z0 <= z <= z1)
        yb = _bottom(lathe_spec["profile"], r_in)
        if yb is None:
            continue
        out[(p["cx"], p["cz"])] = int(math.ceil(yb - 1e-6)) - 1 + inset
    return out


def hull_cuts(prog, lathe_spec):
    """{"sockets": [...], "collars": [...]} for the lathe (sketch.lathe): a socket carved over each block group's
    footprint up to its top row, a round shroud round it from that row down `shroud` cells and up into the hull."""
    u = _knobs(prog)
    t = tops(prog, lathe_spec)
    sockets = list(lathe_spec.get("sockets", []))
    collars = list(lathe_spec.get("collars", []))
    cw = float(u.get("collar", 1.0))
    for p in positions(prog):
        T = t.get((p["cx"], p["cz"]))
        if T is None:
            continue
        x0, z0, x1, z1 = _foot(p)
        sockets.append([x0 - 0.5, -1000.0, z0 - 0.5, x1 + 0.5, T + 1 - 1e-6, z1 + 0.5])
        r_in = math.hypot(p["ext"][0] / 2.0, p["ext"][1] / 2.0) + 0.1
        collars.append([p["cx"], p["cz"], r_in, r_in + cw, T + 1 - p["shroud"], T + 1 + 3])
    return {"sockets": sockets, "collars": collars}


def build(prog, g, hull, put, placed, report, W, lathe_spec=None):
    """Lay the underside (the docstring) into grid g; hull: sketch._Hull (its cells)."""
    u = _knobs(prog)
    if not u:
        return None
    under = {}                                                     # (x, z) -> the lowest hull cell's y
    for (x, y, z) in hull.at:
        if y < under.get((x, z), 10 ** 6):
            under[(x, z)] = y
    rep = {"tanks": 0, "small tanks": 0, "engines": 0, "collar": 0, "lift_mn": 0.0, "power_mw": 0.0, "skipped": []}

    def hang(key, p, fwd, up, top=None, name=None, collar=True):
        """Place key on group p's footprint under the hull (or with its top row at `top`): (min cell, top row)."""
        x0, z0, x1, z1 = _foot(p)
        ext = _ext(key, fwd, up)
        foot = [(x, z) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1)]
        if top is None:
            ys = [under[c] for c in foot if c in under]
            if not ys:
                rep["skipped"].append("%s at (%d, %d): no hull over it" % (key, p["cx"], p["cz"]))
                return None
            top = min(ys) - 1
        mn = (x0, top - ext[1] + 1, z0)
        if not g.fits(key, mn, fwd, up):
            rep["skipped"].append("%s at (%d, %d): its cells are taken" % (key, p["cx"], p["cz"]))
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
    n_col = 0
    col_tops = {}
    for p in positions(prog):
        if p["what"] in ("centre", "engine"):
            name = "Main Engine" if p["what"] == "centre" else "Engine %d" % rep["engines"]
            if hang(p["keys"][0], p, "Down", "Forward", name=name):
                rep["engines"] += 1
                f, pw = lift(p["keys"][0])
                rep["lift_mn"] += f
                rep["power_mw"] += pw
            continue
        n_col += 1
        top = None
        for j, key in enumerate(p["keys"]):
            # the column's last tank (the industrial cap) upside down: its base up against the tank over it (the
            # owner, 2026-11-11)
            fwd, up = ("Forward", "Down") if j and j == len(p["keys"]) - 1 else ("Forward", "Up")
            got = hang(key, p, fwd, up, top=top, collar=(j == 0),
                       name="H2 Tank %d%s" % (n_col, "" if j == 0 else " Cap" if j == len(p["keys"]) - 1 else
                                              " %d" % (j + 1)))
            if not got:
                break
            rep["tanks"] += 1
            if j == 0:
                col_tops.setdefault(id(p["ring"]), []).append(got[1])
            top = got[0][1] - 1
    for ring in u.get("rings", []):                                # the support ring through each ring's columns
        if ring.get("truss") and col_tops.get(id(ring)):
            rep["truss"] = rep.get("truss", 0) + _truss_ring(ring, min(col_tops[id(ring)]), g, hull, put)
    rep["lift_mn"] = round(rep["lift_mn"], 1)
    report["underside"] = rep
    for w in rep["skipped"]:
        report["warnings"].append("underside: " + w)
    return rep


TRUSS = "CubeBlock/Truss"                       # DecorativeBlocks3: a lattice cube
TRUSS_WEDGE = "CubeBlock/TrussSloped"           # its 45-degree wedge: the half y + z <= 0 of its cell (its mesh)


def _truss_ring(ring, top, g, hull, put):
    """A truss ring through a ring's tank columns (the owner, 2026-11-11: structural greebling, not armour, joining
    the tanks into one apparatus; 45-degree pieces before square ones): the annulus `truss.width` cells wide at the
    ring's radius, `truss.rows` rows from the columns' top tank's middle down, each of its cells fitted with the
    lattice cube, the sloped lattice turned to fit (its slope upright, so it runs at 45 degrees in plan) or nothing,
    whichever matches the annulus in that cell best. Cells the hull or a block holds are left as they are."""
    t = dict({"width": 1.0, "rows": 1, "from_top": 1}, **(ring.get("truss") if isinstance(ring.get("truss"), dict)
                                                           else {}))
    R, w = float(ring["r"]), float(t["width"])
    n = 8
    sub = (np.arange(n) + 0.5) / n - 0.5
    SX, SY, SZ = np.meshgrid(sub, sub, sub, indexing="ij")
    P = np.stack([SX, SY, SZ], -1).reshape(-1, 3)
    poses = []
    names = ("Forward", "Backward", "Left", "Right", "Up", "Down")
    for f in names:
        for u_ in names:
            if abs(np.dot(sebp.DIRS[f], sebp.DIRS[u_])) > 0.5:
                continue
            Rm = sebp.basis(f, u_)
            nrm = Rm @ np.array([0.0, 1.0, 1.0])
            if abs(nrm[1]) > 1e-6:                                 # only the wedges whose slope stands upright
                continue
            loc = P @ Rm                                           # world -> local
            poses.append((f, u_, (loc[:, 1] + loc[:, 2]) <= 1e-9))
    placed_ = 0
    reach = int(R + w + 2)
    for x in range(-reach, reach + 1):
        for z in range(-reach, reach + 1):
            d = np.hypot(x + P[:, 0], z + P[:, 2])
            target = (d >= R - w / 2.0) & (d <= R + w / 2.0)
            if not target.any():
                continue
            best = (float(target.mean()), None, None, None)        # nothing: the target's whole volume missed
            m = float((~target).mean())
            if m < best[0]:
                best = (m, TRUSS, "Forward", "Up")
            for f, u_, occ in poses:
                m = float((occ != target).mean())
                if m < best[0] - 1e-9:
                    best = (m, TRUSS_WEDGE, f, u_)
            if best[1] is None:
                continue
            for k in range(int(t["rows"])):
                y = top - int(t["from_top"]) - k
                c = (x, y, z)
                if c in hull.at or g.at(c) is not None:
                    continue
                if put(best[1], c, best[2], best[3], name="H2 Ring Truss"):
                    placed_ += 1
    return placed_
