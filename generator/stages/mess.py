"""The mess hall's layout (the owner, 2026-11-18; research/ofsv-fleet-spec.md, round 8 "The deck's rooms"): SE has no
dining table, so four corner desks with chairs (LargeBlockDeskCorner), each turned with its quarter of tabletop toward a
shared centre, make a 2x2 table seating 4, in the middle of the room; the regular desks with chairs (LargeBlockDesk)
stand against the hull's wall, facing out through a window set in it (in place of the wall's armour cube) for the
view: a flat pane (the owner, 2026-11-19: the corner face panes don't suit a straight wall), the design's own flat
window when it has one, else WINDOW; couches come from the zone's kit (furnish.ZONE_KITS "mess hall"), placed after these.

Every piece keeps the room's free floor in one piece (the galley's and the mess hall's together, as they're one open
room) and stays off a way up's landing and the edge of a tall room's void. Knobs (auto): "mess:tables=N" (default
TABLES), "mess:desks=N" (default DESKS), "mess:windows=no" (desks against the plain wall), "mess:window=SUBTYPE"
(the window block, e.g. Window1x1FlatInv).
"""
import numpy as np

ZONE = "mess hall"
OPEN_WITH = ("galley",)                       # zones open into the mess hall: one room's floor
TABLE = "Cockpit/LargeBlockDeskCorner"
DESK = "Cockpit/LargeBlockDesk"
WINDOW = "CubeBlock/Window1x1Flat"
FLAT = ("Window1x1Flat", "Window1x1FlatInv")       # flat panes for a straight wall (Face and Slope are corner pieces)
TABLES = 2
DESKS = 4
PLAIN = ("LargeBlockArmorBlock", "LargeHeavyBlockArmorBlock")
_POSE = {}


def window_key(site, auto=()):
    """The window block the desks look out through: the knob's, else the design's own flat pane, else WINDOW."""
    from ..analyze.model import lib
    v = _knob(auto, "window", None)
    if v:
        key = v if "/" in str(v) else "CubeBlock/%s" % v
        if key not in lib():
            raise ValueError("mess:window=%s isn't a block the game has" % v)
        return key
    own = sorted({a["key"] for a in site.anchors if a.get("grid") == site.gi and a["key"].split("/")[-1] in FLAT})
    return own[0] if own else WINDOW


def _knob(auto, name, default):
    for x in auto or ():
        if x.startswith("mess:%s=" % name):
            v = x.split("=", 1)[1]
            return v if not v.isdigit() else int(v)
    return default


def _centroid_dir(key, f, u):
    """The direction (grid) a piece's mass leans to from its cell's centre, per axis (-1, 0, 1)."""
    k = (key, f, u)
    if k not in _POSE:
        from .. import clearance  # noqa: F401  (lib/ on the path)
        import walkmodel
        v = walkmodel.shape(key, f, u)
        n = walkmodel.N
        m = v.mean(axis=0) - (n - 1) / 2.0 if len(v) else np.zeros(3)
        _POSE[k] = tuple(int(np.sign(x)) if abs(x) > 0.75 else 0 for x in m)
    return _POSE[k]


def _pane_side(key, f, u):
    """The face a window's pane lies on (grid direction), from its mesh: the outermost layer holding the most voxels."""
    k = ("pane", key, f, u)
    if k not in _POSE:
        from .. import clearance  # noqa: F401
        import walkmodel
        v = walkmodel.shape(key, f, u)
        n = walkmodel.N
        best = None
        for i in range(3):
            for s_, edge in ((1, n - 1), (-1, 0)):
                cnt = int(np.sum(v[:, i] == edge)) if len(v) else 0
                if best is None or cnt > best[0]:
                    d = [0, 0, 0]
                    d[i] = s_
                    best = (cnt, tuple(d))
        _POSE[k] = best[1]
    return _POSE[k]


def _parts(cells, dirs):
    left, n = set(cells), 0
    while left:
        n += 1
        todo = [left.pop()]
        while todo:
            c = todo.pop()
            for d in dirs:
                x = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                if x in left:
                    left.discard(x)
                    todo.append(x)
    return n


def layout(site, changes, auto=()):
    """The mess hall's tables and window desks: a note, or None with no mess hall zone."""
    from ..lib import armorfit
    from . import furnish
    from ..analyze.model import VEC2DIR, lib
    grown = furnish.grown_compartments(site.design)
    zone = {tuple(c) for c, comp in grown.items() if comp.get("zone") == ZONE}
    if not zone:
        return None
    room = zone | {tuple(c) for c, comp in grown.items() if comp.get("zone") in OPEN_WITH}
    u = np.array([int(x) for x in site.u])
    upv = tuple(int(x) for x in u)
    up_name = VEC2DIR[upv]
    dirs = [d for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)) if np.dot(d, upv) == 0]
    poses = [(f_, u_) for f_, u_, _ in armorfit.orientations() if u_ == up_name]
    tall = {tuple(c) for c, comp in grown.items() if comp.get("zone") in ("production",)}

    def add(c, d, n=1):
        return tuple(c[i] + n * d[i] for i in range(3))

    def below(c):
        return add(c, upv, -1)

    def fam(c):
        b = site.occ.get(c)
        return lib().get(b["key"], {}).get("family") if b is not None else None

    def free(c):
        return c in room and c not in site.occ and c not in site.others and below(c) in site.occ

    # kept clear: a way up's column (its top, what it climbs to) and the edge of a tall room's void
    kept = set()
    for c in room:
        # (and its landing: the cell beside its top, a level up)
        if any(fam(x) in ("stairs and ramps", "ladders") for x in [c, below(c)] + [below(add(c, d)) for d in dirs]):
            kept.add(c)
        if any(add(c, d) in tall or below(add(c, d)) in tall for d in dirs + [(0, 0, 0)]):
            kept.add(c)
    floor = {c for c in room if free(c)}
    parts0 = _parts(floor, dirs)
    taken = set()

    def keeps_walk(cells):
        return _parts(floor - taken - set(cells), dirs) <= parts0

    def place(key, cell, f_, u_, like=None):
        a = furnish._place(furnish._template(site, key, like), key, cell, f_, u_, site, fresh_id=True)
        a["order"] = 2_650_000 + len(changes)
        site.add(a, changes)
        taken.add(cell)
        return a

    # tables: 2x2 squares of free floor, all four with a free side outward (their chairs), the walk kept whole; the
    # room's middle first, then the most free sides
    n_tables = int(_knob(auto, "tables", TABLES))
    mid = np.mean(np.array(sorted(zone), float), axis=0)
    a_, b_ = [d for d in dirs if sum(d) > 0][:2]
    cands = []
    for c in zone:
        sq = [c, add(c, a_), add(c, b_), add(add(c, a_), b_)]
        if not all(free(x) and x in zone and x not in kept for x in sq):
            continue
        ring = {add(x, d) for x in sq for d in dirs} - set(sq)
        out_free = [any(add(x, d) in floor and add(x, d) not in sq for d in dirs) for x in sq]
        if not all(out_free):
            continue
        centre = np.mean(np.array(sq, float), axis=0)
        cands.append((float(np.sum((centre - mid) ** 2)) - 2 * sum(1 for x in ring if x in floor), sq, ring))
    tables, ring_all = [], set()
    for _, sq, ring in sorted(cands, key=lambda t: t[0]):
        if len(tables) >= n_tables:
            break
        if any(x in taken or x in ring_all for x in sq) or not keeps_walk(sq):
            continue
        centre = np.mean(np.array(sq, float), axis=0)
        for x in sq:
            want = tuple(int(np.sign(round(centre[i] - x[i], 3))) for i in range(3))
            pose = next(((f_, u_) for f_, u_ in poses if tuple(
                0 if upv[i] else v for i, v in enumerate(_centroid_dir(TABLE, f_, u_))) == want), None)
            if pose is None:
                break
            place(TABLE, x, *pose)
        tables.append(sq)
        ring_all |= ring
    # window desks: a free floor cell beside the hull's wall (a plain armour cube with open space beyond it), off the
    # tables' rings, its chair side free; the desk faces the wall, the cube becomes a window
    n_desks = int(_knob(auto, "desks", DESKS))
    windows = _knob(auto, "windows", "yes") != "no"
    win_key = window_key(site, auto)
    desks = wins = 0
    spots = []
    for c in sorted(zone, key=lambda c: tuple(c)):
        if not free(c) or c in taken or c in ring_all or c in kept:
            continue
        for d in dirs:
            w = add(c, d)
            b = site.occ.get(w)
            if b is None or b["key"].split("/")[1] not in PLAIN or add(w, d) in site.occ or add(w, d) in room:
                continue
            back = add(c, tuple(-x for x in d))
            if back not in floor or back in taken:
                continue
            spots.append((c, d, w, b))
            break
    for c, d, w, b in spots:
        if desks >= n_desks:
            break
        if c in taken or not keeps_walk([c]):
            continue
        f_ = VEC2DIR[tuple(int(x) for x in d)]
        place(DESK, c, f_, up_name)
        desks += 1
        if windows:
            pose = next(((pf, pu) for pf, pu, _ in armorfit.orientations() if _pane_side(win_key, pf, pu) == tuple(d)),
                        None)
            if pose is not None:
                site.remove(b, changes)
                a = furnish._place(furnish._template(site, win_key, b), win_key, w, pose[0], pose[1], site,
                                   fresh_id=True)
                a["order"] = b.get("order", 2_650_000)
                site.add(a, changes)
                wins += 1
    return ("the mess hall laid out (the owner's: corner-desk tables in the middle, desks at the windows): %d table%s "
            "of 4 corner desks, %d desk%s against the hull's wall, %d window%s set in it" % (
                len(tables), "" if len(tables) == 1 else "s", desks, "" if desks == 1 else "s", wins,
                "" if wins == 1 else "s"))
