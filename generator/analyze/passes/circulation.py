"""Circulation: the navigable part of a grid, inside and out, each walkable cell tagged with what kind of circulation
it is (research/terminology.md; the owner, 2026-10-09).

Every cell a character can stand on (the walk) is circulation. Circulation overlaps the other readings: a cell can be
in the engineering use and on the route through it at once. Uses (engineering, quarters ...) then describe what
makes their area their own; the circulation they overlap is told apart, and can shape their walkable area.

Each walked cell gets one tag, the first that fits:
  vertical circulation
    ladder         on a ladder, or in a ladder's column
    trunk          a ladder in a shaft: walled in on every side across
    stairs         on stairs or a ramp (a companionway between decks)
  horizontal circulation
    gallery        on a gallery level (sections.py: a catwalk over a tall space)
    exterior walkway   outside the hull's envelope, or open to the sky (a weather deck, the walkways round the top)
    corridor       in a circulation room (a hall or passage) and narrow: no more than CORRIDOR cells across
    hall           in a circulation room and wider: a hub, a lobby
    route          in a room of another use, on a way between its doors (the way through the engineering bay to the
                   airlock's inner door; an airlock's own way between its doors)
    walkway        inside the hull but in no room: open-frame decks, an unsealed hangar's floor, gaps between rooms
    lift           the path of a lift's platform (lifts.py) where it joins places: vertical or inclined
    horizontal lift   the same, travelling level
    maintenance access   the cells of air ducts a character crawls through (a room of ducts, air.py), the only way to
                   the rooms behind them (the owner, 2026-10-09: the pirate towship's cargo rooms); horizontal or
                   vertical by the run's extent
    doorway        the cell of a door (counted; part of whichever way it joins)
    room floor     in a room of another use, off its routes: walkable, but where you go to use the room
Routes are the circulation reached only through a room: they're why an airlock exit counts as circulation though it
stands in no hall.

A use inside a circulation room keeps its own floor (the owner, 2026-10-09: the other readings focus on what makes
them their own, not claiming circulation unless it's part of them; and circulation doesn't swallow them either): in
a hall the zone split gave part of to a galley or an office (layout.py), that part's walked cells are the galley's
room floor, unless a way between the hall's doors crosses them (then they're the hall's corridor or hall). The ways
are found preferring the hall's own cells (a use's cell costs USE_COST steps), so a way skirts a galley when it can.

  out = {cells {tag: count}, horizontal, vertical, zones: [{id, kind "circulation", tag, at [cells], rooms, axis}],
         summary: what the grid's circulation says of it (how much is vertical, how much outside, how much is routes
         through rooms)}
"""
import collections
import heapq

import numpy as np

from .. import layout as L
from ..model import DIRS, NEIGH
from ..networks import DOOR_TYPES

CORRIDOR = 2                       # cells across: a circulation room's cell this narrow is a corridor
VERTICAL = ("ladder", "trunk", "stairs", "lift")
CIRCULATION_ROOMS = ("hall", "passage", "ladder shaft", "lift shaft")
USE_COST = 3                       # steps a way through a use's floor in a hall costs (it skirts the use when it can)


def _across(cells, up):
    """{cell: the narrower of its two runs across (the walk's width there, in cells)}."""
    flat = [np.array(n) for n in NEIGH if np.dot(n, up) == 0][:4]
    axes = [flat[0], next(a for a in flat if abs(np.dot(a, flat[0])) == 0)]
    out = {}
    for c in cells:
        widths = []
        for ax in axes:
            n = 1
            for sign in (1, -1):
                k = 1
                while tuple(np.add(c, ax * sign * k)) in cells:
                    n += 1
                    k += 1
            widths.append(n)
        out[c] = min(widths)
    return out


def analyse(ctx, rooms, sections):
    """rooms: the plan's room rows (index, kind); sections: sections.py's output (its galleries)."""
    a, fr, g = ctx.fact("air"), ctx.fact("frame"), ctx.model.main
    walk = set((ctx.fact("walk") or {}).get("_cells") or ())
    if not walk or not fr:
        return None
    up = np.array(DIRS[fr["up"]])
    room_of = a.get("room_of") or {}
    label = {r["index"]: r["kind"] for r in rooms}
    gallery = {tuple(c) for s in sections for l in s["levels"] if l["kind"] == "gallery" for c in l.get("at", [])}
    from .sections import sky_cells
    outside = set(a["env"]["open"]) | sky_cells(g, walk, up)          # outside the envelope, or nothing overhead
    use_of = {tuple(c): z["label"] for z in (ctx.fact("layout") or {}).get("_zones") or [] if z.get("room") is not None
              for c in z["cells"]}
    tags = {}

    def fam(c):
        b = g.occ.get(c)
        return b.lib.get("family") if b is not None else None
    for c in walk:
        below = tuple(np.subtract(c, up))
        f0, f1 = fam(c), fam(below)
        if g.occ.get(c) is not None and g.occ[c].type in DOOR_TYPES:
            tags[c] = "doorway"
        elif f0 == "ladders" or f1 == "ladders":
            walled = all(tuple(np.add(c, n)) in g.occ for n in NEIGH if np.dot(n, up) == 0)
            tags[c] = "trunk" if walled else "ladder"
        elif f0 == "stairs and ramps" or f1 == "stairs and ramps":
            tags[c] = "stairs"
        elif c in gallery:
            tags[c] = "gallery"
        elif c in outside:
            tags[c] = "exterior walkway"
    flat = [n for n in NEIGH if np.dot(n, up) == 0]
    steps = list(NEIGH) + [tuple(np.add(n, up)) for n in flat] + [tuple(np.subtract(n, up)) for n in flat]
    doors_of = collections.defaultdict(list)
    for d in a["doors"]:
        for s_ in d["sides"]:
            if s_ != "space":
                doors_of[s_].append(d["block"])

    def ways(i, cells, cost=None):
        """The cells on a way between each two of room i's doors, within cells."""
        ends, out = [], set()
        for b in doors_of.get(i, ()):                       # the room's walked cells beside each of its doors
            near = {c for bc in b.cells() for d in steps for c in [(bc[0] + d[0], bc[1] + d[1], bc[2] + d[2])] if c in cells}
            near |= {tuple(bc) for bc in b.cells() if tuple(bc) in cells}
            if near:
                ends.append(near)
        for x in range(len(ends)):
            for y in range(x + 1, len(ends)):
                out |= _path(ends[x], ends[y], cells, steps, cost)
        return out
    # circulation rooms: corridor or hall by width; a use's part of the hall is its floor, off the hall's ways
    in_circ = {c for c in walk if c not in tags and label.get(room_of.get(c)) in CIRCULATION_ROOMS}
    width = _across(in_circ, up)
    own = {c for c in in_circ if use_of.get(c) is not None and L.parent(use_of[c]) not in CIRCULATION_ROOMS}
    crossed = set()
    if own:
        by_hall = collections.defaultdict(set)
        for c in walk:
            if room_of.get(c) is not None and label.get(room_of[c]) in CIRCULATION_ROOMS:
                by_hall[room_of[c]].add(c)
        for i, cells in by_hall.items():
            if cells & own:
                crossed |= ways(i, cells, lambda c: USE_COST if c in own else 1) & own
    for c in in_circ:
        if c in own and c not in crossed:
            tags[c] = "room floor"
        else:
            tags[c] = "corridor" if width[c] <= CORRIDOR else "hall"
    # rooms of other uses: the routes between their doors, and their floor
    by_room = collections.defaultdict(set)
    for c in walk:
        if c not in tags and room_of.get(c) is not None:
            by_room[room_of[c]].add(c)
    route = set()
    for i, cells in by_room.items():
        route |= ways(i, cells)
    for c in walk:
        if c in tags:
            continue
        tags[c] = "route" if c in route else "room floor" if room_of.get(c) is not None else "exterior walkway" \
            if c in outside else "walkway"
    # maintenance access: the duct rooms' cells, crawled through (not in the walk: the walk model stands, it doesn't crawl)
    for i, r in enumerate(a["rooms"]):
        if label.get(i) == "maintenance access":
            for c in r:
                tags.setdefault(tuple(c), "maintenance access")
    # lifts: the platform's path, where the lift joins places (different rooms or levels at its ends of travel)
    lift_rows = []
    for x in ctx.fact("lifts") or []:
        from .. import lifts as lifts_mod
        j = lifts_mod.joins(x, a, walk, up)
        lift_rows.append({"name": x["name"], "kind": x["kind"], "angle": x["angle"], "travel": x["travel"],
                          "automated": x["automated"], "ends": j["ends"], "levels": j["levels"],
                          "circulation": j["circulation"]})
        if j["circulation"]:
            t = "horizontal lift" if x["kind"] == "horizontal" else "lift"
            for c in x["swept"]:
                c = tuple(c)
                if g.occ.get(c) is None and tags.get(c) != "doorway":
                    tags[c] = t
    # zones: each tag's connected parts
    zones, count = [], collections.Counter()
    seen = set()
    for c in sorted(tags):
        if c in seen:
            continue
        t = tags[c]
        part, todo = [], [c]
        seen.add(c)
        while todo:
            x = todo.pop()
            part.append(x)
            for d in steps:
                n = (x[0] + d[0], x[1] + d[1], x[2] + d[2])
                if n in tags and n not in seen and tags[n] == t:
                    seen.add(n)
                    todo.append(n)
        if t in ("room floor", "doorway"):
            continue                                       # a room's own floor, a door's cell: counted, not zones
        count[t] += 1
        rs = sorted({room_of[x] for x in part if room_of.get(x) is not None})
        zones.append({"id": "%s %d" % (t, count[t]), "kind": "circulation", "tag": t,
                      "axis": "vertical" if t in VERTICAL or (t == "maintenance access" and _upright(part, up))
                              else "horizontal", "rooms": ["room %d" % r for r in rs],
                      "at": [list(map(int, x)) for x in sorted(part)], "cells": len(part)})
    counts = collections.Counter(tags.values())
    total = sum(counts.values())
    vert = sum(counts[t] for t in VERTICAL)
    circ = total - counts["room floor"]
    summary = {"walkable": total, "circulation": circ, "vertical": vert, "horizontal": circ - vert,
               "exterior": counts["exterior walkway"], "routes": counts["route"],
               "vertical_share": round(vert / max(1, circ), 3), "exterior_share": round(counts["exterior walkway"] / max(1, total), 3),
               "route_share": round(counts["route"] / max(1, circ), 3)}
    return {"cells": dict(counts.most_common()), "zones": zones, "summary": summary, "lifts": lift_rows, "_tags": tags}


def _upright(part, up):
    """Whether a run of cells reaches further along up than across (a vertical duct shaft)."""
    hs = [int(np.dot(c, up)) for c in part]
    flat = [tuple(int(v) for v in np.subtract(c, np.multiply(up, np.dot(c, up)))) for c in part]
    span = max(max(x[i] for x in flat) - min(x[i] for x in flat) for i in range(3))
    return max(hs) - min(hs) > span


def _path(src, dst, cells, steps, cost=None):
    """The cells of one cheapest walk from any cell of src to any of dst, within cells (empty when none); cost(cell):
    what stepping onto a cell costs (1 when None)."""
    prev, best = {c: None for c in src}, {c: 0 for c in src}
    todo = [(0, c) for c in sorted(src)]
    heapq.heapify(todo)
    done = set()
    while todo:
        k, x = heapq.heappop(todo)
        if x in done:
            continue
        done.add(x)
        if x in dst:
            out = set()
            while x is not None:
                out.add(x)
                x = prev[x]
            return out
        for d in steps:
            n = (x[0] + d[0], x[1] + d[1], x[2] + d[2])
            if n in cells and n not in done:
                k2 = k + (cost(n) if cost else 1)
                if k2 < best.get(n, float("inf")):
                    best[n], prev[n] = k2, x
                    heapq.heappush(todo, (k2, n))
    return set()
