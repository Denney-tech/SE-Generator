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
        """Within the room: one of its columns, from its floor up four cells."""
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
        for c in cat:
            if c in site.occ or c in site.others or not in_room(c):
                continue
            a = furnish._place(tmpl, CATWALK, c, *pose("Forward"), site, fresh_id=True)
            a["order"] = 2_600_000 + len(changes)
            site.add(a, changes)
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
        note = ("the production room laid out (the owner's layout B): %d refineries and %d assemblers across the "
                "aisle at %s %d, rows %d..%d along %s; %d catwalk pieces one cell up; %d copied interior pieces "
                "cleared from their way; %s" % (
                    sum(1 for k, _ in placed if k == "refineries"), sum(1 for k, _ in placed if k == "assemblers"),
                    "xyz"[kw], aisle, l0 - 1, l0, "xyz"[kl], n_cat, cleared,
                    "a half stair up to the deck at the room's end" if n_up else "no half stair up to the deck (no deck "
                    "floor beyond the room's end)"))
        break
    return placed, note or "the production room's layout found no free row for the pairs (the generic placement takes over)"
