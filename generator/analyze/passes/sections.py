"""Spaces, sections, and each section's decks and galleries, named by their role (research/terminology.md; the owner's
description of the OFSV IIIc 2, 2026-10-09).

  space     the walk's cells reachable without opening a door (stairs, ladders and steps between levels included):
            what a person can roam. A floor and the catwalk over it, not joined, are two spaces
  section   a length of the hull, all its levels together, bounded by the walls doors cross (a ship's main vertical
            zone, a building's wing). Spaces that share most of their length (SHARE of the shorter) are one section;
            a small space (under SMALL cells) joins the section its door opens into, else the nearest along the length
  level     within a section: a walk level (the deck reading's merging applies: a level a cell above another is a
            split level of it). A level is
              a gallery  when it stands over another space of the section, isn't joined to it, and either is narrow
                         (no wider than GALLERY_WIDTH cells, or than half the space under it, across most of its
                         length) or hangs over open air (SUSPENDED of its cells stand on catwalk blocks with
                         nothing under them) or barely stands on a floor (under FLOORED of its cells on armour,
                         floor or passage blocks: on catwalks and the machines' tops): a catwalk over a tall space
              a deck     otherwise
  role      from the blocks at a level (those standing from the cell under its floor to head height, in the
            section's length): crew (beds, bathrooms, kitchens, food, farms, couches), command (the helm and its
            consoles), machinery (production, power, gas, thrusters), service (irrigation, gyros, gravity, air,
            vents), cargo (cargo and freight), exterior (open to space). Conveyors, ducts and the hull's thrusters
            run everywhere and tell nothing: they don't count. A section's
            role is its decks' (galleries aside) by weight; a level with nothing telling is named by its section
  names     "crew section", "crew deck", "maintenance deck" (a service deck), "machinery floor", "gallery",
            "command deck", "weather deck" (an exterior level on top) ... the owner's own words may correct them
"""
import collections

import numpy as np

from ..model import DIRS, NEIGH
from ..networks import DOOR_TYPES

SHARE = 0.5
FLOORS = {"light armour", "heavy armour", "armour panels", "floors and structural", "passages", "corridors and passages",
          "stairs and ramps", "windows"}
FLOORED = 0.4                      # a level standing on a floor less than this is no deck (a catwalk, machine tops)
SUSPENDED = 0.4                    # a level this much held up by catwalks over open air is a gallery
SKY = 0.5                          # a deck this much open to the sky (nothing over it) is a weather deck
MIXED = 0.7                        # a second role this strong names a level or section with the first
SMALL = 6
GALLERY_WIDTH = 2
ROLE_FAMILIES = {
    "crew": {"beds and cryo", "bathrooms", "kitchen", "food processors", "food dispensers", "couches", "entertainment",
             "farms", "planters", "medical", "desks"},
    "command": {"command furniture", "turret control", "comms control", "remote control"},
    "machinery": {"production", "power generation", "power storage", "gas", "jump drives"},
    "service": {"irrigation", "attitude", "gravity", "air"},
    "cargo": {"cargo", "freight"},
}
SECTION_NAME = {"crew": "crew section", "command": "command section", "machinery": "machinery section",
                "service": "service section", "cargo": "cargo section", "exterior": "exterior", None: "section"}
DECK_NAME = {"crew": "crew deck", "command": "command deck", "machinery": "machinery floor", "service": "maintenance deck",
             "cargo": "cargo deck", "exterior": "weather deck", None: "deck"}


def spaces(model, fr, walk_cells):
    """[{cells, stations (low, high), levels {level: cells}}]: the walk split at doors."""
    g = model.main
    up = np.array(DIRS[fr["up"]])
    fwd = np.array(DIRS[fr["forward"]])
    cells = set(walk_cells)
    doors = {c for c in cells if g.occ.get(c) is not None and g.occ[c].type in DOOR_TYPES}
    rest = cells - doors
    flat = [n for n in NEIGH if np.dot(n, up) == 0]
    steps = list(NEIGH) + [tuple(np.add(n, up)) for n in flat] + [tuple(np.subtract(n, up)) for n in flat]
    out, seen = [], set()
    for c in sorted(rest):
        if c in seen:
            continue
        part, todo = [], [c]
        seen.add(c)
        while todo:
            x = todo.pop()
            part.append(x)
            for d in steps:
                n = (x[0] + d[0], x[1] + d[1], x[2] + d[2])
                if n in rest and n not in seen:
                    seen.add(n)
                    todo.append(n)
        st = [int(np.dot(x, fwd)) for x in part]
        out.append({"cells": part, "stations": (min(st), max(st)),
                    "levels": dict(collections.Counter(int(np.dot(x, up)) for x in part))})
    # which spaces a door joins: the spaces beside each door's cells
    of = {x: i for i, s in enumerate(out) for x in s["cells"]}
    joins = collections.defaultdict(set)
    for c in doors:
        near = {of[n] for d in steps for n in [(c[0] + d[0], c[1] + d[1], c[2] + d[2])] if n in of}
        for i in near:
            joins[i] |= near - {i}
    return out, joins


def _strips(cells, fwd, right):
    """{station: the widest unbroken strip across there} (two walkways along both sides are each narrow)."""
    across = collections.defaultdict(set)
    for x in cells:
        across[int(np.dot(x, fwd))].add(int(np.dot(x, right)))
    out = {}
    for f_, xs in across.items():
        xs, run, best = sorted(xs), 1, 1
        for a_, b_ in zip(xs, xs[1:]):
            run = run + 1 if b_ == a_ + 1 else 1
            best = max(best, run)
        out[f_] = best
    return out


def _overlap(a, b):
    lo, hi = max(a[0], b[0]), min(a[1], b[1])
    return max(0, hi - lo + 1) / max(1, min(a[1] - a[0] + 1, b[1] - b[0] + 1))


def _role(counts, helms=0):
    """(the role, {role: weight}). Command counts its consoles lightly and a helm seat (one that flies the ship)
    heavily: consoles stand in many rooms, a helm only where the ship is commanded."""
    w = collections.Counter()
    for fam, n in counts.items():
        for role, fams in ROLE_FAMILIES.items():
            if fam in fams:
                w[role] += n * (0.5 if role == "command" else 1)
    if helms:
        w["command"] += 4 * helms
    return (w.most_common(1)[0][0], {k: round(v, 1) for k, v in w.most_common()}) if w else (None, {})


def _name(roles, names):
    """A name from the leading role, or the leading two when the second is nearly as strong ("machinery and cargo")."""
    ranked = [r for r, _ in sorted(roles.items(), key=lambda kv: -kv[1])]
    if not ranked:
        return names[None]
    if len(ranked) > 1 and roles[ranked[1]] >= MIXED * roles[ranked[0]]:
        a, b = names[ranked[0]].split(" ", 1)[0], names[ranked[1]]
        return a + " and " + b
    return names[ranked[0]]


def analyse(model, fr, walk_cells, airres=None):
    """{"spaces": [...], "sections": [{id, name, role, stations, levels: [{level, metres, kind (deck|gallery), name,
    role, roles, cells, spaces}], spaces}]} (see the module's docstring)."""
    if not fr or not walk_cells:
        return {"spaces": [], "sections": []}
    g = model.main
    up, fwd = np.array(DIRS[fr["up"]]), np.array(DIRS[fr["forward"]])
    right = np.cross(fwd, up)
    sp, joins = spaces(model, fr, walk_cells)
    # sections: big spaces sharing most of their length; small ones join the section their door opens into
    big = [i for i, s in enumerate(sp) if len(s["cells"]) >= SMALL]
    sec_of = {}
    sections = []
    for i in sorted(big, key=lambda i: -len(sp[i]["cells"])):
        home = next((k for k, sec in enumerate(sections) if any(_overlap(sp[i]["stations"], sp[j]["stations"]) >= SHARE
                                                                 for j in sec)), None)
        if home is None:
            sections.append([i])
            sec_of[i] = len(sections) - 1
        else:
            sections[home].append(i)
            sec_of[i] = home
    for i, s in enumerate(sp):
        if i in sec_of:
            continue
        via = [sec_of[j] for j in joins.get(i, ()) if j in sec_of]
        if via:
            sec_of[i] = via[0]
        elif sections:
            mid = sum(s["stations"]) / 2
            sec_of[i] = min(range(len(sections)), key=lambda k: min(abs(mid - sum(sp[j]["stations"]) / 2) for j in sections[k]))
        else:
            sections.append([i])
            sec_of[i] = 0
            continue
        sections[sec_of[i]].append(i)
    # each section's levels, galleries and roles
    stood = {x: i for i, s in enumerate(sp) for x in s["cells"]}
    out_sections = []
    for k, members in enumerate(sections):
        st = (min(sp[j]["stations"][0] for j in members), max(sp[j]["stations"][1] for j in members))
        by_level = collections.defaultdict(list)                  # level: [space index], each space at its main level
        for j in members:
            lv = collections.Counter(sp[j]["levels"])
            for level in lv:
                by_level[level].append(j)
        # merge split levels (a level one cell above another of the same space joins it)
        levels = sorted(by_level)
        merged = []
        for lv in levels:
            if merged and lv - merged[-1][0] < 2 and set(by_level[lv]) & set(sum((by_level[x] for x in merged[-1]), [])):
                merged[-1].append(lv)
            else:
                merged.append([lv])
        rows = []
        for grp in merged:
            cells = [x for j in members for x in sp[j]["cells"] if int(np.dot(x, up)) in grp]
            mine = sorted({stood[x] for x in cells})
            lo = grp[0]
            # the blocks standing here: from under the floor to head height, in this section's length
            counts, helms = collections.Counter(), 0
            for b in g.blocks:
                c = np.asarray(b.centre)
                h = float(np.dot(c, up))
                s_ = float(np.dot(c, fwd))
                if lo - 0.5 <= h <= grp[-1] + 0.5 and st[0] - 0.5 <= s_ <= st[1] + 0.5:     # standing on this level
                    counts[b.lib.get("family") or "other"] += 1
                    helms += b.type == "Cockpit" and bool(b.d) and b.d.get("stats", {}).get("EnableShipControl", True) is not False
            role, roles = _role(counts, helms)
            # a gallery: over another space of the section, not joined to it, narrow
            foot = {(int(np.dot(x, fwd)), int(np.dot(x, right))) for x in cells}
            below = [j for j in members if j not in mine and min(sp[j]["levels"]) < lo]
            under = {(int(np.dot(x, fwd)), int(np.dot(x, right))) for j in below for x in sp[j]["cells"]}
            # its width at each station: the widest unbroken strip across (two walkways along both sides are each
            # narrow); the space under it, as wide as it is there
            widths = _strips(cells, fwd, right)
            wide_under = _strips([x for j in below for x in sp[j]["cells"]], fwd, right)
            narrow = sum(1 for f_, w in widths.items() if w <= GALLERY_WIDTH or (wide_under.get(f_) and w <= 0.5 * wide_under[f_]))                >= 0.6 * max(1, len(widths))
            over = len(foot & under) >= 0.3 * max(1, len(foot)) or (under and narrow and _overlap(
                (min(f for f, _ in foot), max(f for f, _ in foot)), (min(f for f, _ in under), max(f for f, _ in under))) >= SHARE)
            # or it's held up over open air: walked cells on a catwalk or grating with empty space under it (a
            # catwalk network over a machinery floor is wide at its crossings, but it hangs over the space)
            def on_catwalk(x):                             # standing in a catwalk's cell, or on one, with air under
                for k in (0, 1):
                    c_ = tuple(np.subtract(x, k * up))
                    b_ = g.occ.get(c_)
                    if b_ is not None and b_.lib.get("family") == "catwalks":
                        return tuple(np.subtract(c_, up)) not in g.occ
                return False
            hung = sum(1 for x in cells if on_catwalk(x))
            # what it stands on: a deck stands on a floor (armour, floor and passage blocks); a catwalk over a
            # machinery floor stands on catwalks and on the machines' tops
            def on_floor(x):                               # a floor under the cell, or a floor tile in it
                return any(g.occ.get(c_) is not None and g.occ[c_].lib.get("family") in FLOORS
                           for c_ in (tuple(np.subtract(x, up)), tuple(x)))
            floored = sum(1 for x in cells if on_floor(x))
            suspended = hung >= SUSPENDED * max(1, len(cells)) or floored < FLOORED * max(1, len(cells))
            under_cells = sum(len(sp[j]["cells"]) for j in below)
            gallery = (bool(below) and (over or suspended) and (narrow or suspended) and not any(j in mine for j in below)
                       and len(cells) <= under_cells)              # a gallery is never bigger than the floor it overlooks
            rows.append({"level": lo, "levels": grp, "metres": round(lo * g.size, 2), "kind": "gallery" if gallery else "deck",
                         "role": role, "roles": roles, "cells": len(cells), "spaces": mine,
                         "_cells": cells})
        decks = [r for r in rows if r["kind"] == "deck"]
        w = collections.Counter()
        for r in decks:
            for role, n in r["roles"].items():
                w[role] += n
        srole = w.most_common(1)[0][0] if w else None
        sname = _name(dict(w), SECTION_NAME)
        if all(_exterior(sp[j], airres) for j in members):
            srole = "exterior"
        for r in rows:
            r["name"] = "gallery" if r["kind"] == "gallery" else _name(r["roles"], DECK_NAME) if r["roles"] else DECK_NAME.get(srole, "deck")
            if r["kind"] == "deck" and (_exterior({"cells": r["_cells"]}, airres) or
                                        len(sky_cells(g, r["_cells"], up)) >= SKY * max(1, len(r["_cells"]))):
                r["name"], r["role"] = "weather deck", "exterior"            # open to space: walkways round the top
            if r["kind"] == "deck" and srole == "exterior":
                r["name"] = "weather deck"
        # two decks of one name in a section: told apart by height ("lower ...", "upper ...")
        names = collections.Counter(r["name"] for r in rows)
        for name, n in names.items():
            if n > 1:
                same = sorted((r for r in rows if r["name"] == name), key=lambda r: r["level"])
                for i, r in enumerate(same):
                    r["name"] = ("lower " if i == 0 else "upper " if i == len(same) - 1 else "middle ") + name
        out_sections.append({"id": "section %d" % (k + 1), "role": srole, "name": "exterior" if srole == "exterior" else sname,
                             "stations": list(st), "spaces": sorted(members), "levels": sorted(rows, key=lambda r: r["level"])})
    # numbered from the bow; the same name twice told apart by place ("forward", "aft")
    out_sections.sort(key=lambda s: -s["stations"][1])
    for n, s in enumerate(out_sections):
        s["id"] = "section %d" % (n + 1)
    counts = collections.Counter(s["name"] for s in out_sections)
    for name, n in counts.items():
        if n > 1:
            same = [s for s in out_sections if s["name"] == name]
            for i, s in enumerate(same):
                s["name"] = ("forward " if i == 0 else "aft " if i == len(same) - 1 else "middle ") + name
    for s in out_sections:
        for r in s["levels"]:
            r["at"] = [list(map(int, c)) for c in sorted(r.pop("_cells"))]
    return {"spaces": [{"id": "space %d" % i, "cells": len(s["cells"]), "stations": list(s["stations"]),
                        "levels": s["levels"], "doors_to": sorted("space %d" % j for j in joins.get(i, ()))}
                       for i, s in enumerate(sp)], "sections": out_sections}


def sky_cells(g, cells, up):
    """The cells with nothing of the grid over them (open to the sky: a weather deck's, a rooftop walkway's). The
    outside flood counts a walkway between rails and a superstructure as inside the envelope; the sky doesn't."""
    up = np.asarray(up)
    ax = int(np.argmax(np.abs(up)))
    sign = int(up[ax])
    top = {}
    for c in g.occ:                                        # each column's highest occupied height along up
        key = c[:ax] + c[ax + 1:]
        h = c[ax] * sign
        if h > top.get(key, -10 ** 9):
            top[key] = h
    return {tuple(c) for c in cells if top.get(tuple(c)[:ax] + tuple(c)[ax + 1:], -10 ** 9) <= tuple(c)[ax] * sign}


def _exterior(space, airres):
    """A space (or a level) mostly outside the hull's envelope: the open space the gas flood from outside reaches.
    Cells merely beside the hull's outside (a deck under a thin roof) are inside it."""
    if not airres:
        return False
    op = airres["env"]["open"]
    out = sum(1 for c in space["cells"] if tuple(c) in op)
    return out >= 0.5 * len(space["cells"])
