"""The new deck's rooms (the owner, 2026-11-18; research/ofsv-fleet-spec.md, round 8 "The deck's rooms"): a deck
(decks.py) is one open room until its zones are named; `--stretch ...:decks=1:deckzones=quarters+galley+mess hall`
splits it along the ship's length:
  - the deck's largest part (its cells on the deck's room level, the tall rooms' columns left out) is taken from the
    end farthest from the ways up: the walled zones (WALLED: the crew quarters) first, as many stations as their kit
    needs (CELLS_PER), never a station holding a way up's landing or the edge of a tall room's void;
  - the rest of the part is the open zones in order (the galley a station next to the quarters' wall, the mess hall
    the rest: one open room, the owner's card);
  - the walled zones are walled in across the deck (stretch._enclose, mode "across": a wall where they meet the rest,
    a door where the walk crosses).
Each zone is a requested compartment in grow.json, so furnishing puts its kit there first (stages/furnish.py), and
the mess hall's own layout (stages/mess.py) finds it.
"""
import json
import os

import numpy as np

from .analyze import air, frame
from .analyze.model import Model
from .analyze.shell import ship_axes

WALLED = ("quarters",)          # deck zones walled in (the rest open into each other: the galley and the mess hall)
CELLS_PER = {"quarters": 6, "galley": 3, "mess hall": 12}   # least floor cells a zone wants (quarters: beds and the
                                                            # floor beside them: 3 beds or so)
# what each deck zone asks for on top of the design (targets, "+N"): the galley its food processor and a kitchen
# (open onto the mess hall: the owner's card), the mess hall its couches (a lounge: the owner); the mess hall's tables
# and window desks are its own layout (stages/mess.py), the quarters' beds the old ones moved up ("relocate:beds")
ADDS = {"galley": {"food processors": 1, "kitchens": 1}, "mess hall": {"couches": 2}}
ZONES = ("quarters", "galley", "mess hall", "lounge", "cabin", "office", "medbay", "lab", "armory")


def adds(zones):
    """The targets the deck's zones ask for: {target: "+N"}."""
    out = {}
    for z in zones:
        for t, n in ADDS.get(z, {}).items():
            out[t] = "+%d" % (int(out.get(t, "+0")[1:]) + n)
    return out


def _level_cells(m, u, tall):
    """(the deck's room level, its room cells): the highest level with TOP_MIN room cells or more, tall rooms' columns
    left out."""
    from .decks import TOP_MIN
    rooms = air.analyse(m)["rooms"]
    cells = {c for r in rooms for c in r} - tall
    by = {}
    for c in cells:
        by.setdefault(int(np.dot(c, u)), set()).add(c)
    lv = max((L for L, cs in by.items() if len(cs) >= TOP_MIN), default=None)
    return lv, by.get(lv, set())


def _parts(cells, dirs):
    left, out = set(cells), []
    while left:
        s = left.pop()
        part, todo = {s}, [s]
        while todo:
            c = todo.pop()
            for d in dirs:
                n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                if n in left:
                    left.discard(n)
                    part.add(n)
                    todo.append(n)
        out.append(part)
    return sorted(out, key=len, reverse=True)


def zone(path, zones):
    """The deck at `path` (a decks.py output) zoned, in a folder of its own beside it (its side files copied):
    (path, rooms made, note). ValueError when a zone doesn't fit."""
    import shutil
    from . import stretch
    zones = [z for z in zones if z]
    src_dir = os.path.dirname(path)
    dest = os.path.join(src_dir, "zones-" + "+".join(z.replace(" ", "_") for z in zones))
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest)
    for n in os.listdir(src_dir):
        if os.path.isfile(os.path.join(src_dir, n)):
            shutil.copy2(os.path.join(src_dir, n), os.path.join(dest, n))
    path = os.path.join(dest, os.path.basename(path))
    bad = [z for z in zones if z not in ZONES]
    if bad:
        raise ValueError("deck zones not known: %s (known: %s)" % (", ".join(bad), ", ".join(ZONES)))
    m = Model("file:" + path)
    g = m.main
    fr = frame.analyse(m)
    f, u, r = (np.array([int(x) for x in v]) for v in ship_axes(fr))
    k = int(np.argmax(np.abs(f)))
    gpath = os.path.join(os.path.dirname(path), "grow.json")
    info = json.load(open(gpath, encoding="utf-8")) if os.path.exists(gpath) else {"compartments": []}
    from .decks import TALL
    tall = {tuple(c) for comp in info.get("compartments") or [] if comp.get("zone") in TALL for c in comp["cells"]}
    lv, cells = _level_cells(m, u, tall)
    # a tall room's whole footprint is left out: its machines may rise through the deck there (production.layout's
    # refineries, 4 cells tall, take the deck's floor and room layer over the room's columns)
    def col(c):
        return tuple(int(c[i]) for i in range(3) if not u[i])
    foot = {col(c) for c in tall}
    cells = {c for c in cells if col(c) not in foot}
    if lv is None:
        raise ValueError("no deck level with room cells to zone")
    dirs = [d for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)) if np.dot(d, u) == 0]
    # the deck's walk: its largest part people reach (a strip beside a tall room's void, or a nook past it, may be air
    # nobody walks: no room goes there)
    from .analyze import walk as walk_mod
    walk = {tuple(c) for c in (walk_mod.analyse(m, fr, air.analyse(m)).get("_cells") or ())}
    parts = _parts(cells & walk, dirs)
    if not parts:
        raise ValueError("nobody walks the deck's level %d" % lv)
    upv = tuple(int(x) for x in u)

    def below(c, n=1):
        return tuple(c[i] - n * upv[i] for i in range(3))

    def way_up(c):
        """A way up's own column (its top, or what it climbs to) or its landing (the cell beside its top, a level up)."""
        for x in [c, below(c)] + [below((c[0] + d[0], c[1] + d[1], c[2] + d[2])) for d in dirs]:
            b = g.occ.get(x)
            if b is not None and b.lib.get("family") in ("stairs and ramps", "ladders"):
                return True
        return False
    # the part a way up lands in (the one people reach from below), the largest such
    main = next((p_ for p_ in parts if any(way_up(c) for c in p_)), parts[0])

    # cells to keep in the open zones: a way up's landing (beside stairs, a ladder, or open floor down to a tall room),
    # and the edge of a tall room's void
    keep = set()
    for c in main:
        if way_up(c):
            keep.add(c)
        for d in dirs + [(0, 0, 0)]:                      # beside a tall room's void (its half stair lands there)
            n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            if n in tall or below(n) in tall:
                keep.add(c)
    st = sorted({int(np.dot(c, f)) for c in main})
    kept_st = {int(np.dot(c, f)) for c in keep}
    walled = [z for z in zones if z in WALLED]
    opened = [z for z in zones if z not in WALLED]

    def alloc(order):
        """The walled zones from this end: ([(zone, cells)], stations used, floor per station) or None."""
        out, i, floor_n, n_st = [], 0, 0, 0
        for z in walled:                                  # its floor, and a station more: its wall (_enclose walls a
            mine, last, k_ = set(), 0, 0                  # zone in its own cells where they meet the rest)
            while i < len(order) and order[i] not in kept_st and len(mine) - last < CELLS_PER.get(z, 4):
                row = {c for c in main if int(np.dot(c, f)) == order[i]}
                mine |= row
                last = len(row)
                i += 1
                k_ += 1
            if len(mine) - last < CELLS_PER.get(z, 4):
                return None
            out.append((z, mine))
            floor_n += len(mine) - last
            n_st += max(1, k_ - 1)
        return out, i, floor_n / float(max(1, n_st))
    # the walled zones from the end where they come out widest (floor per station: not a tapering bow), and then the
    # one farther from the ways up
    mean_k = np.mean(list(kept_st)) if kept_st else 0.0
    tries = []
    for order in (st, st[::-1]):
        got = alloc(order)
        if got is not None:
            tries.append((got[2], abs(order[0] - mean_k), order, got))
    if walled and not tries:
        raise ValueError("the deck's %s: no end of its walk has %s floor cells free of the ways up"
                         % ("+".join(walled), "+".join(str(CELLS_PER.get(z, 4)) for z in walled)))
    if tries:
        _, _, order, (comps, i, _) = max(tries, key=lambda t: (t[0], t[1]))
    else:
        order, comps, i = st, [], 0
    rest = list(order[i:])                                # the open zones: the stations after
    for j, z in enumerate(opened):
        mine = set()
        if j < len(opened) - 1:
            while rest and len(mine) < CELLS_PER.get(z, 3):
                mine |= {c for c in main if int(np.dot(c, f)) == rest[0]}
                rest = rest[1:]
        else:
            mine = {c for c in main if int(np.dot(c, f)) in set(rest)}
        comps.append((z, mine))
    taken = {c for _, cs in comps for c in cs}
    clash = [z for z, cs in comps if not cs]
    if clash:
        raise ValueError("the deck has no room left for %s" % ", ".join(clash))
    for z, cs in comps:
        info.setdefault("compartments", []).append({"use": "requested", "zone": z, "suggested": False,
                                                    "side": "moulded", "door": None, "deck": True,
                                                    "cells": [list(c) for c in sorted(cs)]})
    json.dump(info, open(gpath, "w", encoding="utf-8"), indent=1)
    made, note = 0, ""
    if walled:
        made, note = stretch._enclose(path, None, k, g.large, only=set(walled), mode="across")
        # (only the deck's own compartments: the earlier ones' walls are theirs)
    side = os.path.join(os.path.dirname(path), "stretch.json")
    s = json.load(open(side, encoding="utf-8")) if os.path.exists(side) else {}
    s["deck_rooms"] = int(s.get("deck_rooms") or 0) + int(made)
    json.dump(s, open(side, "w", encoding="utf-8"), indent=1)
    return path, made, "the deck zoned (level %d, %d cells; %d more beside the tall rooms or apart left open): %s%s" % (
        lv, len(main), len(cells) - len(taken), ", ".join("%s %d cells" % (z, len(cs)) for z, cs in comps), note)
