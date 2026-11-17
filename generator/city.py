"""A city deck: one street level under a section's ceiling, with buildings standing on it (the owner, 2026-11-06:
"make the city be a single deck regardless of scale, and instead fill the space with buildings and scale the
buildings in both size and quantity").

  - the streets are the deck's corridors (the cross, the rings, the plaza), open to the ceiling;
  - the plots between them are cut along their frontage like rooms (interior._region_rooms), BUILDING width and
    depth in 1:8 cells grown with the scale to the power size_exponent (0.5: at 1:4 about 1.4 times the footprint
    and twice the number);
  - a building: its walls (shared with its neighbours) round its plot, a door to the street on its ground floor,
    levels LEVEL_PITCH apart, a flat roof with railings, at least CLEARANCE cells clear over the roof to the ceiling
    (a plot too low for one level and its roof stays an open square); a straight 45-degree flight up each level and
    onto the roof where the plot has a run of 5 cells along a wall, else a ladder in a corner; on upper levels a
    balcony over the street outside the front door (catwalk with railings, a door to it);
  - the administration building (the owner's exception): in the middle of the plaza, doors to the four streets,
    rising to the deck above (the command tower) with no clearance, its stair going on up into it.
Railings and catwalks are turned to the edges they must cover, read from their meshes (walkmodel.shape).
"""
import collections

import numpy as np

from .circulation import LADDER, LIGHT, NAME_OF, STAIR

LEVEL_PITCH = 3
CLEARANCE = 2
RAILS = ("CubeBlock/RailingStraight", "CubeBlock/RailingCorner", "CubeBlock/RailingDouble")
CATWALKS = ("CubeBlock/LargeSteelCatwalkPlate", "CubeBlock/LargeSteelCatwalk", "CubeBlock/LargeSteelCatwalkCorner",
            "CubeBlock/LargeSteelCatwalk2Sides")
DIRS4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
FWDS = ("Forward", "Backward", "Left", "Right")
_EDGES = {}


def _edges(key, fwd):
    """The cell edges a railing or catwalk covers turned (fwd, Up): a set of outward directions (dx, dz)."""
    k = (key, fwd)
    if k not in _EDGES:
        from .lib import walkmodel as wm
        v = wm.shape(key, fwd, "Up")
        v = v[(v[:, 1] >= 1) & (v[:, 1] <= 9)] if "Catwalk" not in key else v[v[:, 1] >= 2]
        strips = {(-1, 0): (v[:, 0] <= 1), (1, 0): (v[:, 0] >= 8), (0, -1): (v[:, 2] <= 1), (0, 1): (v[:, 2] >= 8)}
        counts = {d: int(m.sum()) for d, m in strips.items()}
        top = max(counts.values()) if counts else 0
        _EDGES[k] = frozenset(d for d, c in counts.items() if top and c >= 0.5 * top and c >= 8)
    return _EDGES[k]


def _pick(keys, want):
    """(key, fwd) covering exactly the wanted edges, else the closest (most wanted, fewest extra)."""
    best, score = None, None
    for key in keys:
        for f in FWDS:
            e = _edges(key, f)
            s = (len(e & want) - 2 * len(e - want), -len(e))
            if e == want:
                return key, f
            if score is None or s > score:
                best, score = (key, f), s
    return best


def admin_half(prog, s):
    """The administration building's half size (Chebyshev, cells) at this scale; 0: none."""
    a = s.get("admin", {})
    if not a:
        return 0
    k = float(prog.get("scale", 1))
    return max(3, int(round(a.get("half", 4) * k ** float(s.get("buildings", {}).get("size_exponent", 0.5)))))


def size(prog, s):
    """A building's plot width and depth (cells) at this programme's scale."""
    b = s.get("buildings", {})
    k = float(prog.get("scale", 1))
    e = float(b.get("size_exponent", 0.5))
    return (max(2, int(round(b.get("width", 3) * k ** e))), max(2, int(round(b.get("depth", 3) * k ** e))))


def lay(prog, s, f, rooms, walls, corr, interior, floor3, W, circ, admin_half, colour_of, wall_col, report, style=None):
    """Every building on one city deck (the docstring), from the quadrant's plots (rooms) mirrored four ways.
    Returns {block: {cell: (key, fwd, up, colour)}, door: [(cell, fwd, name, kind, facing)], label: {(x, z): what},
    open: cells kept empty, buildings: [...]}."""
    n, H, _ = interior.shape
    G = f + 1
    out = {"block": {}, "door": [], "label": {}, "open": set(), "buildings": [], "skin": {}}
    style = style or {}

    def inside(x, y, z):
        return 0 <= x + W < n and 0 <= y < H and 0 <= z + W < n and bool(interior[x + W, y, z + W])

    def is_floor(x, y, z):
        return 0 <= x + W < n and 0 <= y < H and 0 <= z + W < n and bool(floor3[x + W, y, z + W])

    def ceiling(x, z):
        y = G
        while inside(x, y + 1, z) and not is_floor(x, y + 1, z):
            y += 1
        return y                                                   # the last clear row over the street
    blds = []
    for r in rooms:
        cells = set(r["cells"])
        wl = {(c[0] + dx, c[1] + dz) for c in cells for dx in (-1, 0, 1) for dz in (-1, 0, 1)} & walls
        for sx, sz in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            m = lambda c: (sx * c[0], sz * c[1])
            blds.append({"kind": r["kind"], "inner": {m(c) for c in cells}, "walls": {m(c) for c in wl},
                         "door": m(r["door"]), "facing": (sx * r["facing"][0], sz * r["facing"][1])})
    # the administration building: the plaza's middle, rising to the deck above
    if admin_half:
        A = admin_half
        ring = {(x, z) for x in range(-A, A + 1) for z in range(-A, A + 1) if max(abs(x), abs(z)) == A}
        inner = {(x, z) for x in range(-A + 1, A) for z in range(-A + 1, A)}
        kept = circ["exclude"].get(f, set())
        blds.append({"kind": "administration", "inner": inner - kept, "walls": ring - kept, "admin": True,
                     "doors": [((A, 0), (1, 0)), ((-A, 0), (-1, 0)), ((0, A), (0, 1)), ((0, -A), (0, -1))]})
    # heights first (a roof's railings depend on its neighbours')
    for b in blds:
        foot = b["inner"] | b["walls"]
        top = min(ceiling(x, z) for (x, z) in foot) if foot else G
        if b.get("admin"):
            above = next((y for y in range(G + 1, H) if is_floor(0, y, 0)), None)
            if above is None:
                b["admin"] = False
            else:
                b["roof"] = above                                  # the tower's floor is its roof
                b["levels"] = [G + LEVEL_PITCH * i for i in range(10 ** 3) if G + LEVEL_PITCH * i < above - 1]
                b["top_walk"] = above + 1
                continue
        L = (top - CLEARANCE - (G - 1)) // LEVEL_PITCH
        if L < 1:
            b["skip"] = True
            continue
        b["roof"] = G - 1 + LEVEL_PITCH * L
        b["levels"] = [G + LEVEL_PITCH * i for i in range(L)]
        b["top_walk"] = b["roof"] + 1
    roof_at = {}
    for b in blds:
        if b.get("skip"):
            continue
        for c in b["inner"] | b["walls"]:
            roof_at[c] = max(roof_at.get(c, -1), b["roof"])
    no = collections.Counter()
    for b in blds:
        if b.get("skip"):
            for c in b["inner"] | b["walls"]:
                out["label"][c] = "square"
            continue
        kind = b["kind"]
        no[kind] += 1
        name = "%s %d" % (kind.title(), no[kind])
        # the palette (the owner, 2026-11-06): buildings in the city's greys, a shade apart one from the next; the
        # kind's colour only as an accent, a glowing lintel over the street door
        col = style.get("walls", [wall_col])[no[kind] % len(style.get("walls", [wall_col]))] if style else colour_of.get(kind, wall_col)
        roof = b["roof"]
        for c in b["inner"]:
            out["label"][c] = kind
        for c in b["walls"]:
            out["label"].setdefault(c, "wall")
            for y in range(G, roof_at[c] + 1):                     # walls to the taller roof beside them
                out["block"].setdefault((c[0], y, c[1]), ("CubeBlock/LargeBlockArmorBlock", "Forward", "Up", col))
                if style.get("wall_skin"):
                    out["skin"].setdefault((c[0], y, c[1]), style["wall_skin"])
        for y in b["levels"][1:]:                                  # upper floors and the roof
            for c in b["inner"]:
                out["block"][(c[0], y - 1, c[1])] = ("CubeBlock/LargeBlockArmorBlock", "Forward", "Up", wall_col)
        if not b.get("admin"):
            for c in b["inner"]:
                out["block"][(c[0], roof, c[1])] = ("CubeBlock/LargeBlockArmorBlock", "Forward", "Up", wall_col)
        # doors to the street
        for d, fc in (b.get("doors") or [(b["door"], b["facing"])]):
            cell = (d[0], G, d[1])
            out["block"].pop(cell, None)
            out["door"].append((cell, NAME_OF[fc], name, kind, fc))
            over = (d[0], G + 1, d[1])
            if style and over in out["block"] and over[1] < roof_at.get(d, -1) + 1:
                k_, fw_, up_, _c = out["block"][over]
                out["block"][over] = (k_, fw_, up_, colour_of.get(kind, col))
                if style.get("accent_skin"):
                    out["skin"][over] = style["accent_skin"]
        # the way up: a flight a level along a wall where a run of 5 fits, else a ladder in a corner
        stops = b["levels"] + [b["top_walk"]]
        lane = _admin_lane(b) if b.get("admin") else _lane(b)
        if lane:
            cells_, fwd = lane
            for j, (a, c) in enumerate(zip(stops, stops[1:])):
                r = c - a
                for i in range(1, r + 1):
                    if i < len(cells_):
                        x, z = cells_[min(i, len(cells_) - 1)]
                        out["block"][(x, a + i - 1, z)] = (STAIR, fwd, "Up", None)
                        if i == r - 1:
                            out["block"].pop((x, c - 1, z), None)
                            out["open"].add((x, c - 1, z))
            if b.get("admin"):                                     # its own way out into the tower (2a)
                _tower_exit(prog, b, cells_, out, circ, inside, is_floor, wall_col)
        else:
            corner = _corner(b)
            if corner is None:
                report["warnings"].append("%s: no room inside for a stair or a ladder" % name)
            else:
                face = next(((dx, dz) for dx, dz in DIRS4 if (corner[0] + dx, corner[1] + dz) in b["inner"]), (0, -1))
                for y in range(G, b["top_walk"]):                  # a ladder shaft open toward the room (2e)
                    out["block"][(corner[0], y, corner[1])] = (LADDER, NAME_OF[face], "Up", None)
                if b.get("admin"):
                    circ["exclude"][b["roof"]].add(corner)
        # inset balconies (the owner: inset to the building; the cells over the street are for signage, greebles
        # and lighting): on every upper level the front wall's cells round the door open, a railing on the street
        # edge, the level's floor under them (the city is one atmosphere: no door needed)
        if not b.get("admin") and len(b["levels"]) >= 2:
            d, fc = b["door"], b["facing"]
            along = (fc[1], fc[0])
            spots = [(d[0] + t * along[0], d[1] + t * along[1]) for t in (-1, 0, 1)]
            spots = [p for p in spots if p in b["walls"] and (p[0] + fc[0], p[1] + fc[1]) in corr
                     and (p[0] - fc[0], p[1] - fc[1]) in b["inner"]]
            for y in b["levels"][1:]:
                for p in spots:
                    key, fw = _pick(RAILS, frozenset([fc]))
                    out["block"][(p[0], y, p[1])] = (key, fw, "Up", None)
                    out["block"].pop((p[0], y + 1, p[1]), None) if y + 1 < roof else None
                b.setdefault("balconies", 0)
                b["balconies"] += len(spots)
        # railings round the roof where it drops away
        if not b.get("admin"):
            top = roof + 1
            for c in b["inner"] | b["walls"]:
                if roof_at.get(c) != roof:
                    continue
                want = frozenset(dv for dv in DIRS4 if roof_at.get((c[0] + dv[0], c[1] + dv[1]), -1) < roof)
                if want and (c[0], top, c[1]) not in out["block"]:
                    key, fw = _pick(RAILS, want)
                    out["block"][(c[0], top, c[1])] = (key, fw, "Up", None)
        out["buildings"].append({"name": name, "kind": kind, "levels": len(b["levels"]),
                                 "footprint": len(b["inner"] | b["walls"]), "stairs": bool(lane),
                                 "admin": bool(b.get("admin"))})
    return out


def _admin_lane(b):
    """The administration building's stair: along its inner row next to its +z wall, climbing +x, so that where it
    comes up into the tower it stands clear of the tower's cross corridors (the owner, 2026-11-06, 2a)."""
    A = max(max(abs(x), abs(z)) for x, z in b["walls"])
    run = [(x, A - 1) for x in range(-2, 3)]
    if not all(c in b["inner"] for c in run):
        return _lane(b)
    return run, NAME_OF[(-1, 0)]


def _tower_exit(prog, b, lane, out, circ, inside, is_floor, wall_col):
    """Where the administration building's stair comes up into the tower: walled round, a door from its landing,
    a walled passage from the door to the tower's corridor (through its rooms, which give way), an inset light."""
    T, roof = b["top_walk"], b["roof"]
    s_h = next((s for s in prog["sections"] if s["y"][0] <= T < s["y"][1]), {})
    h = int(s_h.get("cross", 3)) // 2
    xs = [c[0] for c in lane]
    zl = lane[0][1]
    rim = {(x, z) for x in range(min(xs) - 1, max(xs) + 2) for z in (zl - 1, zl, zl + 1)} - set(lane)
    land = lane[-1]
    door = (land[0], zl - 1)
    passage = [(land[0], z) for z in range(h + 1, zl - 1)]
    side = {(land[0] + d, z) for (_, z) in passage for d in (-1, 1)}
    keep = rim | set(lane) | set(passage) | side
    circ["exclude"][roof] |= keep
    walls = (rim - {door}) | side
    for (x, z) in walls:
        y = T
        while inside(x, y, z) and not is_floor(x, y, z):
            out["block"].setdefault((x, y, z), ("CubeBlock/LargeBlockArmorBlock", "Forward", "Up", wall_col))
            y += 1
    out["block"].pop((door[0], T, door[1]), None)
    out["door"].append(((door[0], T, door[1]), NAME_OF[(0, -1)], "Administration Stair, Tower", "administration",
                        (0, -1)))
    lx, lz = min(xs) - 1, zl                                       # the far end wall, lit toward the stair
    ly = T                                                         # at floor level: the inset wall light's handrail
    out["block"][(lx, ly, lz)] = (LIGHT, NAME_OF[(1, 0)], "Up", None)
    for c in keep:
        out.setdefault("tower_label", {})[c] = "stairs"


def _lane(b):
    """A straight run of 5 inner cells along a wall, away from the door: ([cells in climbing order], the stair's
    Forward) or None."""
    inner, walls = b["inner"], b["walls"]
    door = b.get("door") or (0, 0)
    best = None
    for c in sorted(inner):
        for dx, dz in DIRS4:
            run = [(c[0] + i * dx, c[1] + i * dz) for i in range(5)]
            if not all(p in inner for p in run):
                continue
            side = (dz, dx)
            if not all((p[0] + side[0], p[1] + side[1]) in walls or (p[0] - side[0], p[1] - side[1]) in walls
                       for p in run):
                continue
            score = -min(abs(p[0] - door[0]) + abs(p[1] - door[1]) for p in run)
            if best is None or score < best[0]:
                best = (score, run, NAME_OF[(-dx, -dz)])
    return (best[1], best[2]) if best else None


def _corner(b):
    inner, walls = b["inner"], b["walls"]
    door = b.get("door") or (0, 0)
    cands = [c for c in inner if sum((c[0] + dx, c[1] + dz) in walls for dx, dz in DIRS4) >= 2]
    if not cands:
        cands = list(inner)
    if not cands:
        return None
    return max(cands, key=lambda c: (abs(c[0] - door[0]) + abs(c[1] - door[1]), c))
