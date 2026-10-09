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
    exterior walkway   outside the hull's envelope (a weather deck, the walkways round the top)
    corridor       in a circulation room (a hall or passage) and narrow: no more than CORRIDOR cells across
    hall           in a circulation room and wider: a hub, a lobby
    route          in a room of another use, on a way between its doors (the way through the engineering bay to the
                   airlock's inner door; an airlock's own way between its doors)
    walkway        inside the hull but in no room: open-frame decks, an unsealed hangar's floor, gaps between rooms
    doorway        the cell of a door (counted; part of whichever way it joins)
    room floor     in a room of another use, off its routes: walkable, but where you go to use the room
Routes are the circulation reached only through a room: they're why an airlock exit counts as circulation though it
stands in no hall.

  out = {cells {tag: count}, horizontal, vertical, zones: [{id, kind "circulation", tag, at [cells], rooms, axis}],
         summary: what the grid's circulation says of it (how much is vertical, how much outside, how much is routes
         through rooms)}
"""
import collections

import numpy as np

from .. import layout as L
from ..model import DIRS, NEIGH
from ..networks import DOOR_TYPES

CORRIDOR = 2                       # cells across: a circulation room's cell this narrow is a corridor
VERTICAL = ("ladder", "trunk", "stairs")
CIRCULATION_ROOMS = ("hall", "passage")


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
    outside = a["env"]["open"]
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
    # circulation rooms: corridor or hall by width
    in_circ = {c for c in walk if c not in tags and label.get(room_of.get(c)) in CIRCULATION_ROOMS}
    width = _across(in_circ, up)
    for c in in_circ:
        tags[c] = "corridor" if width[c] <= CORRIDOR else "hall"
    # rooms of other uses: the routes between their doors, and their floor
    flat = [n for n in NEIGH if np.dot(n, up) == 0]
    steps = list(NEIGH) + [tuple(np.add(n, up)) for n in flat] + [tuple(np.subtract(n, up)) for n in flat]
    doors_of = collections.defaultdict(list)
    for d in a["doors"]:
        for s_ in d["sides"]:
            if s_ != "space":
                doors_of[s_].append(d["block"])
    by_room = collections.defaultdict(set)
    for c in walk:
        if c not in tags and room_of.get(c) is not None:
            by_room[room_of[c]].add(c)
    route = set()
    for i, cells in by_room.items():
        ends = []
        for b in doors_of.get(i, ()):                       # the room's walked cells beside each of its doors
            near = {c for bc in b.cells() for d in steps for c in [(bc[0] + d[0], bc[1] + d[1], bc[2] + d[2])] if c in cells}
            near |= {tuple(bc) for bc in b.cells() if tuple(bc) in cells}
            if near:
                ends.append(near)
        for x in range(len(ends)):
            for y in range(x + 1, len(ends)):
                route |= _path(ends[x], ends[y], cells, steps)
    for c in walk:
        if c in tags:
            continue
        tags[c] = "route" if c in route else "room floor" if room_of.get(c) is not None else "exterior walkway" \
            if c in outside else "walkway"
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
                      "axis": "vertical" if t in VERTICAL else "horizontal", "rooms": ["room %d" % r for r in rs],
                      "at": [list(map(int, x)) for x in sorted(part)], "cells": len(part)})
    counts = collections.Counter(tags.values())
    total = sum(counts.values())
    vert = sum(counts[t] for t in VERTICAL)
    circ = total - counts["room floor"]
    summary = {"walkable": total, "circulation": circ, "vertical": vert, "horizontal": circ - vert,
               "exterior": counts["exterior walkway"], "routes": counts["route"],
               "vertical_share": round(vert / max(1, circ), 3), "exterior_share": round(counts["exterior walkway"] / max(1, total), 3),
               "route_share": round(counts["route"] / max(1, circ), 3)}
    return {"cells": dict(counts.most_common()), "zones": zones, "summary": summary, "_tags": tags}


def _path(src, dst, cells, steps):
    """The cells of one shortest walk from any cell of src to any of dst, within cells (empty when none)."""
    prev = {c: None for c in src}
    todo = collections.deque(src)
    while todo:
        x = todo.popleft()
        if x in dst:
            out = set()
            while x is not None:
                out.add(x)
                x = prev[x]
            return out
        for d in steps:
            n = (x[0] + d[0], x[1] + d[1], x[2] + d[2])
            if n in cells and n not in prev:
                prev[n] = x
                todo.append(n)
    return set()
