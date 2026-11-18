"""The production room's layout (the owner, 2026-11-18; research/ofsv-fleet-spec.md "The pairing" and "The layout"):
refinery/assembler pairs across a central aisle, refineries inward, the second pair the first turned 180 degrees
(rotated, not mirrored), as the owner picked on the layout plate (research/tools/production_plate.py, variant B):

    [assembler | refinery refinery] aisle [refinery refinery | assembler]

The plate's axes onto the ship's: its x along the ship's width (right), its front (-z) toward the bow, up as up. The
first row along the room's length where every machine's cells are free takes them. A full-width grated catwalk one
cell up (the stairs' landing and the assemblers' platforms) runs across the pairs' fronts and along the aisle (the
walkway's bridge, where it stands already); the backs are left open for the refineries' upgrade modules
(stages/upgrades.py). The machines' own stairs and platforms are the way between the levels.
"""
import numpy as np

from .skin import cells_of

CATWALK = "CubeBlock/Catwalk"
HALF_STAIRS = "CubeBlock/GratedHalfStairs"
CLEARABLE = {"armour panels", "walls and pillars", "catwalks", "railings and trim", "interior lights and inset decor",
             "floors and structural", "light armour", "heavy armour"}   # interior structure a stretch (or a deck's floor)
             # put inside the room: taken out of the layout's way (only what lies wholly inside the room's columns: never its hull)
ZONE = "production"


RAILED = ("CubeBlock/Catwalk", "CubeBlock/CatwalkStraight", "CubeBlock/CatwalkCorner", "CubeBlock/CatwalkRailingEnd")
_RAILS = {}


def rail_sides(key, fwd, up, upv):
    """The sides (grid directions) a catwalk piece's railings stand on at a pose, from its mesh: voxels half a metre up or more
    along an edge."""
    k = (key, fwd, up)
    if k not in _RAILS:
        from .. import clearance  # noqa: F401  (lib/ on the path)
        import walkmodel
        v = walkmodel.shape(key, fwd, up)
        u = np.array(upv)
        out = set()
        if len(v):
            ui = int(np.argmax(np.abs(u)))
            tall = v[(v[:, ui] if u[ui] > 0 else 9 - v[:, ui]) >= 2]   # (railings stand about 1 m: voxel rows 2-3)
            for i in range(3):
                if i == ui:
                    continue
                for s_, edge in ((1, 9), (-1, 0)):
                    if len(tall) and np.sum(tall[:, i] == edge) >= 6:
                        d = [0, 0, 0]
                        d[i] = s_
                        out.add(tuple(d))
        _RAILS[k] = frozenset(out)
    return _RAILS[k]


EDGE_RAIL = "CubeBlock/RailingStraight"   # the vanilla edge railing, the catwalks' own railing style: stands at one edge of
                                         # its cell, so set in the open cell beside a catwalk it rails that catwalk's side


def rail(site, changes, cats, u):
    """Guard rails where the circulation ends instead of connecting (the owner, 2026-11-18): each catwalk piece turned
    into the one whose railings stand where its sides drop into open air (a side meeting walkable floor, a machine or a
    wall needs none), never railing a side that doesn't drop; a drop the grated set can't rail that way (it has no
    piece with one railing) gets an edge railing in the open cell beside it. Returns (pieces changed, railings added)."""
    from ..lib import armorfit
    from . import furnish
    names = _names()
    upv = tuple(int(x) for x in u)
    up_name = names[upv]
    dirs = [d for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)) if np.dot(d, upv) == 0]
    poses = [(f_, u_) for f_, u_, _ in armorfit.orientations() if u_ == up_name]
    changed = added = 0
    drops_of = {}                                        # (all found before anything is added: a railing is no floor)
    for a in cats:
        c = tuple(a["min"])
        drops_of[c] = set()
        for d in dirs:
            n = tuple(c[i] + d[i] for i in range(3))
            below = tuple(n[i] - upv[i] for i in range(3))
            if n not in site.occ and n not in site.others and below not in site.occ:
                drops_of[c].add(d)
    for a in list(cats):
        c = tuple(a["min"])
        drops = drops_of[c]
        best = None
        for key in RAILED:
            for f_, u_ in poses:
                rs = rail_sides(key, f_, u_, upv)
                # a railed side that doesn't drop blocks the way (costly); a drop left open takes an edge railing
                miss = len(rs - drops) * 3 + len(drops - rs)
                if best is None or miss < best[0]:
                    best = (miss, key, f_, u_, rs)
        if best is None:
            continue
        _, key, f_, u_, rs = best
        if not (key == a["key"] and f_ == a["fwd"]):
            site.remove(a, changes)
            b = furnish._place(furnish._template(site, key, a), key, c, f_, u_, site, fresh_id=True)
            b["order"] = a.get("order", 2_600_000)
            site.add(b, changes)
            changed += 1
        for d in sorted(drops - rs):
            n = tuple(c[i] + d[i] for i in range(3))
            back = tuple(-x for x in d)
            pose = next(((pf, pu) for pf, pu in poses if rail_sides(EDGE_RAIL, pf, pu, upv) == {back}), None)
            if pose is None or n in site.occ or n in site.others:
                continue
            r_ = furnish._place(furnish._template(site, EDGE_RAIL, a), EDGE_RAIL, n, pose[0], pose[1], site, fresh_id=True)
            r_["order"] = a.get("order", 2_600_000)
            site.add(r_, changes)
            added += 1
    return changed, added


def _names():
    from ..analyze.model import VEC2DIR
    return VEC2DIR


def layout(site, changes, ref_key, asm_key, pairs=1):
    """Layout B in the production zone: (placed [(kind, anchor)], note). Nothing placed when there's no zone or no row
    fits (the generic placement takes over)."""
    from . import furnish
    grown = furnish.grown_compartments(site.design)
    zone = {tuple(c) for c, comp in grown.items() if comp.get("zone") == ZONE}
    if not zone:
        return [], "no production zone"
    names = _names()
    f, u, r = (np.array([int(x) for x in v]) for v in (site.f, site.u, site.r))
    kl, kw = int(np.argmax(np.abs(f))), int(np.argmax(np.abs(r)))
    up_ = int(np.argmax(np.abs(u)))
    floor = min(int(np.dot(c, u)) for c in zone)
    ws = sorted({int(np.dot(c, r)) for c in zone if int(np.dot(c, u)) == floor})
    aisle = int(round((ws[0] + ws[-1]) / 2.0))
    ls = sorted({int(np.dot(c, f)) for c in zone if int(np.dot(c, u)) == floor})

    def grid(w, h, l):
        """A cell from the room's own terms (across, up, along toward the bow) to the grid's."""
        return tuple(int(v) for v in (w * r + h * u + l * f))

    def pose(fwd_plate):
        """A plate direction (Forward -z: toward the bow; Backward: aft) as the grid's direction names."""
        v = f if fwd_plate == "Forward" else -f
        return names[tuple(int(x) for x in v)], names[tuple(int(x) for x in u)]

    def block(key, w_cells, l_cells, height, fwd_plate):
        """(key, min, fwd, up, cells) for a block over these room columns, its pose checked against its cells."""
        want = {grid(w, floor + h, l) for w in w_cells for l in l_cells for h in range(height)}
        fwd, up = pose(fwd_plate)
        mn = tuple(int(min(c[i] for c in want)) for i in range(3))
        got = set(cells_of({"key": key, "min": list(mn), "fwd": fwd, "up": up}))
        return (key, mn, fwd, up, want) if got == want else None

    cols = {(int(np.dot(c, r)), int(np.dot(c, f))) for c in zone}

    def in_room(c):
        """Within the room: one of its columns, from its floor up four cells (the industrial machines rise through what
        a deck put over the room's columns: its floor and room layer there are taken; deckrooms.py leaves them out)."""
        return (int(np.dot(c, r)), int(np.dot(c, f))) in cols and floor <= int(np.dot(c, u)) <= floor + 3

    def clearable(b):
        from ..analyze.model import lib
        return (lib().get(b["key"], {}).get("family") in CLEARABLE and not b.get("manual")
                and all(in_room(tuple(c)) for c in cells_of(b)))
    placed, note = [], None
    taken = set()
    for l0 in ls:                                         # rows bow to stern: the first that fits
        row = (l0, l0 - 1)                                # two cells along, toward the stern
        plan = [
            ("assemblers", block(asm_key, [aisle - 3], row, 2, "Backward")),
            ("refineries", block(ref_key, [aisle - 2, aisle - 1], row, 4, "Backward")),
            ("refineries", block(ref_key, [aisle + 1, aisle + 2], row, 4, "Forward")),
            ("assemblers", block(asm_key, [aisle + 3], row, 2, "Forward")),
        ][: 4 * pairs]
        if any(p is None for _, p in plan):
            continue
        cells = [c for _, p in plan for c in p[4]]
        if any(c in site.others or c in taken or not in_room(c) for c in cells):
            continue
        in_way = {id(site.occ[c]): site.occ[c] for c in cells if c in site.occ}
        if any(not clearable(b) for b in in_way.values()):
            continue
        for b in in_way.values():
            site.remove(b, changes)
        cleared = len(in_way)
        for kind, (key, mn, fwd, up, cs) in plan:
            like = next((a for a in site.anchors if a["grid"] == site.gi), None)
            a = furnish._place(furnish._template(site, key, like), key, mn, fwd, up, site, fresh_id=True)
            a["order"] = 2_600_000 + len(changes)
            site.add(a, changes)
            placed.append((kind, a))
            taken |= set(cs)
        # the catwalk one cell up: across the pairs' fronts (toward the bow) and along the aisle
        cat = [grid(w, floor + 1, l0 + 1) for w in range(aisle - 3, aisle + 4)] + [
            grid(aisle, floor + 1, l) for l in (l0, l0 - 1)]
        tmpl = furnish._template(site, CATWALK, like)
        n_cat = 0
        cats = []
        for c in cat:
            if c in site.occ or c in site.others or not in_room(c):
                continue
            a = furnish._place(tmpl, CATWALK, c, *pose("Forward"), site, fresh_id=True)
            a["order"] = 2_600_000 + len(changes)
            site.add(a, changes)
            cats.append(a)
            n_cat += 1
        # up to the deck (the owner: half stairs from the refineries' top): a catwalk at their top level from the
        # pairs' front corners along the front row to the aisle, along the aisle to the room's nearer end, and a half
        # stair there climbing onto the deck's floor beyond the room
        top = floor + 2
        l_end = max(ls) if (max(ls) - l0) <= (l0 - min(ls)) else min(ls)
        step = 1 if l_end >= l0 else -1
        path = [grid(w, top, l0 + 1) for w in range(aisle - 3, aisle + 4)]
        path += [grid(aisle, top, l) for l in range(l0 + 1, l_end + step, step) if l != l0 + 1]
        stair_cell = grid(aisle, top, l_end)
        land_floor = grid(aisle, top, l_end + step)
        n_up = 0
        if land_floor in site.occ and stair_cell not in site.others:
            for c in path:
                if c == stair_cell or c in site.occ or c in site.others or not in_room(c):
                    continue
                a = furnish._place(tmpl, CATWALK, c, *pose("Forward"), site, fresh_id=True)
                a["order"] = 2_600_000 + len(changes)
                site.add(a, changes)
                cats.append(a)
                n_cat += 1
            if stair_cell not in site.occ:
                from ..decks import _rises
                v_ = tuple(int(x) for x in (f * step))
                p_ = _rises(HALF_STAIRS, v_, tuple(int(x) for x in u))
                if p_ is not None:
                    a = furnish._place(furnish._template(site, HALF_STAIRS, like), HALF_STAIRS, stair_cell, p_[0], p_[1],
                                       site, fresh_id=True)
                    a["order"] = 2_600_000 + len(changes)
                    site.add(a, changes)
                    n_up = 1
        railed, edge_rails = rail(site, changes, cats, u)
        note = ("the production room laid out (the owner's layout B): %d refineries and %d assemblers across the "
                "aisle at %s %d, rows %d..%d along %s; %d catwalk pieces one cell up; %d copied interior pieces "
                "cleared from their way; %d catwalk pieces railed and %d edge railings where they drop; %s" % (
                    sum(1 for k, _ in placed if k == "refineries"), sum(1 for k, _ in placed if k == "assemblers"),
                    "xyz"[kw], aisle, l0 - 1, l0, "xyz"[kl], n_cat, cleared, railed, edge_rails,
                    "a half stair up to the deck at the room's end" if n_up else "no half stair up to the deck (no deck "
                    "floor beyond the room's end)"))
        break
    return placed, note or "the production room's layout found no free row for the pairs (the generic placement takes over)"
