"""The plan pass: the design as compartments and areas (the layout's first part; the owner, 2026-10-08). Each area
has a type (research/terminology.md, 2026-10-09: "zone" retired on screen): use, system or circulation; the code still
calls them zones.

A room and a zone are different things, and the plan labels both:
  room    one air volume, with what stands in it and the doors in its walls. The OFSV III's airlock room is its
          inner and outer door, its vent, its sensor and the weapons locker inset in its wall.
  zone    what serves one purpose, wherever it stands. An airlock zone is the airlock room and the parts that work
          it from outside the room: the timers, event controllers, sensors and button panels that act on its doors
          and vent (and whatever triggers those), and the vent's own conveyor network when it has one apart from the
          ship's (a dedicated oxygen tank and the pipes to it).
Zones overlap: an airlock's timer in the engineering bay is in the airlock zone, in the automation zone and in the
room it stands in. And zones nest: each airlock is a zone, the controls of all the airlocks are a zone (`airlock
controls`), and `airlocks` holds them all.

  plan = {rooms: [{id, index, kind, cells, sealed, doors, blocks [block]}],
          zones: [{id, kind, level ("zone" | "group"), parent (a group's id), rooms [room ids], blocks [block],
                   cells (count), overlaps [zone ids], why}]}
  block = [grid index, [x, y, z], "Type/Subtype"]

Zones made here:
  the old chain's zones (a room's zones, machinery outside rooms, sub-grids, craft spaces), one each, as labelled
  scheme zones       from data/zone_schemes.json: how a zone of a kind gathers its parts. The airlock above is one
                     scheme (seed: a room with a door out and a door in; works: its doors and vent; controls: yes;
                     supply: the vent's own network with an oxygen tank; optional: storage for suits and tools,
                     unless an EVA prep room adjoins). A hangar and a medbay are two more. A new
                     kind of zone on the same pattern is an entry in that file
  <kind> controls    the automation acting on the works of every zone of a kind
  automation         every automation block of the design (timers, event controllers, sensors, button panels,
                     programmable blocks): a control-systems zone that other zones' controls are part of
  groups             a kind with two zones or more gets a group over them, and takes that kind's controls
Decks and neighbours (the layout's relationships):
  decks     the levels people stand on (the walk's cells), measured along the design's up, each a deck numbered from
            the bottom. A level with only a few walked cells (under DECK_SHARE of them) is a stair or a ramp, part of
            the deck below. A deck takes its lowest level and the one above it: stacked decks need a floor between
            them, so a walk level one cell above a deck's floor is a split level of that deck, and the next deck
            starts two cells up (the owner, 2026-10-09, on the Red Team frigate: its levels at 27.5 and 30 m are one
            deck, 32.5 and 35 m another). On a small grid a deck takes the levels within DECK_STEP metres of its
            floor (a step, a raised floor). A room's deck is its lowest walked level (else its
            lowest cell); it spans every deck it has walked cells on (a stairwell, a hall over two decks)
  zones     each zone's deck: the deck most of its walked cells stand on, else its lowest cell's (so the zones of
            one hall over two decks sit on their own decks)
  rooms     each room: its deck, the decks it spans, and its neighbours: the rooms its doors open into, by door
            (a craft door, an airtight door, a door), and space when a door opens out
  rules     read off the design, as the layout rules' defaults: each room kind and the decks it stands on (the
            OFSV III: engineering, production, cargo low; the bridge and quarters high). Knobs later, with these as
            the design's values
Hypotheses: kind "zone", subject the zone's id, for the scheme zones and their controls; the rest carry their own
passes' confidence.
"""
import collections
import math

import numpy as np

from .. import layout as L
from ..networks import AUTOMATION, DOOR_TYPES
from . import analysis_pass, hyp

CONTROL = set(AUTOMATION) - {"Cockpit", "RemoteControl"}   # a seat's toolbar acts on things; a seat isn't a control block
# what's set in a room's wall and is the room's (an inset locker, a wall light, a button panel); a thruster or a
# conveyor in the same wall is the hull's or the network's
FITTINGS = {"inset storage", "interior lights and inset decor", "button panels", "control and access panels", "screens",
            "sensors", "neon", "furniture", "lab screens and billboards", "sound"}
_SCHEMES = None


def schemes():
    """The zone schemes (data/zone_schemes.json: its _about says what each field means)."""
    global _SCHEMES
    if _SCHEMES is None:
        import json
        import os
        from ... import paths
        _SCHEMES = json.load(open(os.path.join(paths.DATA, "zone_schemes.json"), encoding="utf-8"))["schemes"]
    return _SCHEMES


LIFE = ("AirVent", "OxygenGenerator", "OxygenFarm")
OUTSIDE = {"exterior deck", "docking bay", "landing pad", "open hangar"}     # rooms no vent pressurises


def life_support(m, g, a, labels, onto):
    """(the life-support blocks: vents, O2/H2 generators, oxygen tanks, oxygen farms; the design's vents by room).
    Vents serve life support, they don't say what a room is (the owner, 2026-10-09); where they stand is the design's
    vent policy, the generator's default (adjust.vent_policy: as the design):
      policy   none (no vent outside the airlocks), every room, main room (the largest only: the OFSV III), rooms of N
               cells or more (every room that size, none smaller), some rooms (none of those)
    Counted over the rooms a vent can pressurise (not exterior decks, docking bays, landing pads, open hangars), the
    airlocks apart."""
    blocks = [b for b in g.blocks if b.type in LIFE or (b.type == "OxygenTank" and "Hydrogen" not in b.subtype)]
    by_room = {}
    for i, r in enumerate(a["rooms"]):
        by_room[i] = len(L.room_vents(g, r, onto)[0])
    locks = [i for i in by_room if L.parent(labels.get(i, "")) == "airlock"]
    inner = [i for i in by_room if i not in locks and labels.get(i) not in OUTSIDE]
    vented = sorted(i for i in inner if by_room[i])
    size = {i: len(a["rooms"][i]) for i in inner}
    n_min = None
    if not vented:
        policy, text = "none", "none outside the airlocks"
    elif len(vented) == len(inner):
        policy, text = "every", "every room"
    elif vented == [max(inner, key=lambda i: size[i])]:
        policy, text = "main", "the main room only (room %d, %d cells)" % (vented[0], size[vented[0]])
    else:
        n_min = min(size[i] for i in vented)
        if all(by_room[i] for i in inner if size[i] >= n_min):
            policy, text = "min", "every room of %d cells or more" % n_min
        else:
            policy, text = "some", "%d of %d rooms" % (len(vented), len(inner))
    lv = sum(1 for i in locks if by_room[i])
    text += "; %d of %d airlock%s" % (lv, len(locks), "" if len(locks) == 1 else "s") if locks else ""
    return blocks, {"vents": sum(1 for b in g.blocks if b.type == "AirVent"), "policy": policy, "min_cells": n_min,
                    "policy_text": text, "rooms": len(inner), "vented": vented,
                    "airlocks": len(locks), "airlocks_vented": lv,
                    "by_room": {i: n for i, n in by_room.items() if n}}


def _ref(b):
    return [b.grid.index, [int(v) for v in b.min], b.key, b.lib.get("family") or "other"]


def build(ctx):
    m, g, a = ctx.model, ctx.model.main, ctx.fact("air")
    lay, net = ctx.fact("layout") or {}, ctx.fact("networks") or {}
    kinds = {h["subject"]: h for h in ctx.of("room kind")}
    rooms, room_blocks, room_walls, room_extra = [], {}, {}, {}
    degree = collections.Counter()
    for d in a["doors"]:
        for s in d["sides"]:
            if s != "space":
                degree[s] += 1
    doors_of = collections.defaultdict(list)
    for d in a["doors"]:
        for s in d["sides"]:
            if s != "space":
                doors_of[s].append(d["block"])
    for i, r in enumerate(a["rooms"]):
        inside, walls = L._blocks_of(g, r)
        mine = {id(b): b for b in inside.values() if b.lib.get("family") not in L.STRUCTURE}
        for b in doors_of[i]:
            mine[id(b)] = b
        for b in walls.values():                           # set in its walls: an inset locker, a wall light
            if b.lib.get("family") in FITTINGS:
                mine[id(b)] = b
        room_blocks[i], room_walls[i] = mine, walls
        # for its composition: the working blocks in its walls (a refinery's face on the room, a vent) and the
        # structure that makes it (armour, walls, floors, catwalks), counted
        wall_parts = [b for b in walls.values() if id(b) not in mine and b.lib.get("family") not in L.STRUCTURE]
        structure = collections.Counter(b.lib.get("family") or "other" for b in list(inside.values()) + list(walls.values())
                                        if b.lib.get("family") in L.STRUCTURE)
        room_extra[i] = ([_ref(b) for b in wall_parts], dict(structure.most_common()))
        label = (lay.get("rooms") or [{}] * (i + 1))[i].get("label") if lay.get("rooms") else None
        rooms.append({"id": "room %d" % i, "index": i, "kind": label or (kinds[i]["value"] if i in kinds else "room"),
                      "signage": ((lay.get("rooms") or [{}] * (i + 1))[i] or {}).get("signage") if lay.get("rooms") else None,
                      "cells": len(r), "sealed": bool(a["sealed"][i]), "doors": degree[i],
                      "blocks": [_ref(b) for b in mine.values()], "walls": room_extra[i][0], "structure": room_extra[i][1],
                      "compartment": (a.get("compartment") or list(range(len(a["rooms"]))))[i],
                      "shares_air": sorted(j for j, c in enumerate(a.get("compartment") or ())
                                           if j != i and c == (a.get("compartment") or [None] * (i + 1))[i])})
    zones, count = [], collections.Counter()

    def add(kind, level="zone", rooms_=(), blocks=(), cells=0, why="", parent=None):
        count[kind] += 1
        z = {"id": "%s %d" % (kind, count[kind]) if level == "zone" else kind, "kind": kind, "level": level,
             "parent": parent, "rooms": ["room %d" % i for i in sorted(set(rooms_))],
             "blocks": [_ref(b) for b in {id(b): b for b in blocks}.values()], "cells": cells, "why": why,
             "_blocks": {id(b) for b in blocks}}
        zones.append(z)
        return z

    # the old chain's zones, one each (a room a scheme seeds gets its zone from the scheme, with its works)
    transit = {x["room"] for x in (net.get("automation") or {}).get("airlocks", [])}
    labels = {r["index"]: r["kind"] for r in rooms}
    seeded = {}                                            # room index: the scheme that makes its zone
    for sc in schemes():
        seed = sc.get("seed") or {}
        for i in labels:
            if i not in seeded and ((seed.get("transit") and i in transit) or
                                    L.parent(labels[i]) in (seed.get("rooms") or ())):
                seeded[i] = sc
    for z in lay.get("_zones") or []:
        sc = seeded.get(z.get("room"))
        if sc is not None and L.parent(z["label"]) in (sc["kind"], labels.get(z.get("room"))):
            continue
        cells = {tuple(c) for c in z["cells"]}
        bs = [g.occ[c] for c in cells if c in g.occ and g.occ[c].lib.get("family") not in L.STRUCTURE]
        zz = add(z["label"], rooms_=[z["room"]] if z.get("room") is not None else [], blocks=bs, cells=len(cells),
                 why="a sub-grid's" if z.get("grid") is not None else "machinery outside the rooms" if z.get("machinery")
                 else "open to space" if z.get("open") else "the blocks in the room vote for it")
        zz["_cells"] = cells
        zz["cell"] = [int(v) for v in min(cells)] if cells else None    # a cell of it: the owner's area correction names it
        zz["was"] = z.get("was")
        if z.get("painted"):                               # painted in build mode (the zone painter): the owner's
            zz["painted"] = True
            zz["why"] = "painted in build mode"
        zz["_src"] = z                                     # the overlay's zone: it takes the deck read below

    # scheme zones: the room, what works it from wherever it stands, and its own supply
    from ..networks import targets
    acts, onto = targets(m)
    nets = (net.get("conveyors") or {}).get("_nets") or []
    net_of = {id(b): n for n, bs in enumerate(nets) for b in bs}
    biggest = max(range(len(nets)), key=lambda n: len(nets[n])) if nets else None
    hyps, controls_of = [], collections.defaultdict(dict)
    for i in sorted(seeded):
        sc = seeded[i]
        mine = dict(room_blocks[i])
        for b in room_walls[i].values():                   # its working parts set in the walls (a vent that fills its cell)
            if b.type in sc["works"]:
                mine[id(b)] = b
        works = [b for b in mine.values() if b.type in sc["works"]]
        ctrl = {}
        if sc.get("controls"):
            todo = list(works)
            while todo:                                    # what acts on its works, and what triggers that
                t = todo.pop()
                for src in onto.get(id(t), ()):
                    if src.type in CONTROL and id(src) not in ctrl:
                        ctrl[id(src)] = src
                        todo.append(src)
            for b in mine.values():                        # a sensor or button panel standing in the room is its own
                if b.type in CONTROL:
                    ctrl.setdefault(id(b), b)
        supplied, notes = {}, []
        for sup in sc.get("supply") or ():
            got = {}
            for v in (b for b in mine.values() if b.type in sup["from"]):
                n = net_of.get(id(v))
                if n is not None and n != biggest and any(b.type in sup["needs"] for b in nets[n]):
                    got.update({id(b): b for b in nets[n]})
            if got:
                supplied.update(got)
                notes.append("%s: a conveyor network apart from the main one (%d blocks, %d %s)" % (
                    sup["name"], len(got), sum(1 for b in got.values() if b.type in sup["needs"]), "/".join(sup["needs"])))
        for opt in sc.get("optional") or ():               # better with it, fine without
            have = [b for b in mine.values() if b.lib.get("family") in opt["families"]]
            beside = sorted({labels[o] for d in a["doors"] if i in d["sides"] for o in d["sides"]
                             if o not in ("space", i) and labels.get(o) in opt.get("instead", ())})
            notes.append("%s: %s" % (opt["name"], "%d block%s" % (len(have), "" if len(have) == 1 else "s") if have
                                     else "none (not needed: %s adjoins)" % beside[0] if beside else "none (optional)"))
        outside = [b for b in ctrl.values() if id(b) not in mine]
        z = add(sc["kind"], rooms_=[i], blocks=list(mine.values()) + list(ctrl.values()) + list(supplied.values()),
                cells=len(a["rooms"][i]),
                why="; ".join(["room %d" % i, "%d working part%s (%s)" % (
                    len(works), "" if len(works) == 1 else "s",
                    ", ".join("%d %s" % (n, t) for t, n in collections.Counter(b.type for b in works).most_common()) or "none"),
                    "%d control block%s (%d outside the room)" % (len(ctrl), "" if len(ctrl) == 1 else "s", len(outside))]
                    + notes))
        controls_of[sc["kind"]].update(ctrl)
        kh = kinds.get(i)
        agrees = kh and L.parent(kh["value"]) == sc["kind"]
        hyps.append(hyp("zone", z["id"], sc["kind"], kh["confidence"] if agrees else 0.6,
                        [z["why"]] + (["the room itself reads as %s (%.2f)" % (kh["value"], kh["confidence"])]
                                      if kh and not agrees else [])))
    control_kinds = set()
    for kind, ctrl in controls_of.items():
        if not ctrl:
            continue
        control_kinds.add(kind + " controls")
        z = add(kind + " controls", blocks=list(ctrl.values()),
                why="the automation that acts on a %s's working parts, and what triggers it" % kind)
        hyps.append(hyp("zone", z["id"], kind + " controls", 0.9, [z["why"]]))
    auto = [b for b in m.blocks() if b.type in CONTROL and b.grid in _own_tree(m)]
    if auto:
        add("automation", blocks=auto, why="every timer, event controller, sensor, button panel and programmable "
                                           "block of the design: its control systems")
    life, venting = life_support(m, g, a, labels, onto)
    if life:
        add("life support", rooms_=[i for i, n in venting["by_room"].items() if n], blocks=life,
            why="the air: %d vent%s, and the gas generators, oxygen tanks and oxygen farms; vents: %s" % (
                venting["vents"], "" if venting["vents"] == 1 else "s", venting["policy_text"]))

    # groups: a kind with two zones or more, or one with controls of its own; the group takes the controls too
    plural = {sc["kind"]: sc.get("plural") for sc in schemes()}
    scheme_kinds = set(plural)
    by_kind = collections.defaultdict(list)
    for z in zones:
        by_kind[z["kind"]].append(z)
    for kind, zs in list(by_kind.items()):
        extra = by_kind.get(kind + " controls", [])
        if kind in control_kinds or kind == "automation" or (len(zs) < 2 and not extra):
            continue
        name = plural.get(kind) or kind + " (all)"
        grp = {"id": name, "kind": kind, "level": "group", "parent": None,
               "rooms": sorted({r for z in zs + extra for r in z["rooms"]}),
               "blocks": [], "cells": sum(z["cells"] for z in zs), "why": "every %s%s" % (
                   kind, " and the %s controls" % kind if extra else ""),
               "_blocks": set().union(*(z["_blocks"] for z in zs + extra)), "members": [z["id"] for z in zs + extra]}
        for z in zs + extra:
            z["parent"] = name
        zones.append(grp)
    # overlaps: zones (not a group and its own members) that share a block
    flat = [z for z in zones if z["level"] == "zone"]
    for z in flat:
        z["overlaps"] = [o["id"] for o in flat if o is not z and z["_blocks"] & o["_blocks"]]
    for z in zones:
        z.setdefault("overlaps", [])
        z["block_count"] = len(z.pop("_blocks"))
    decks, rules = _decks(ctx, rooms, zones)
    from . import sections as sections_mod
    secs = sections_mod.analyse(ctx.model, ctx.fact("frame"), (ctx.fact("walk") or {}).get("_cells") or (), a)
    from ... import corrections as corrections_mod
    corrections_mod.apply_sections(getattr(ctx, "owner_rows", ()), secs["sections"])    # the owner's names
    role_rules = _role_rules(rooms, a, secs["sections"])
    deck_of_room = {r["index"]: r.get("deck") for r in rooms}
    for z in zones:
        z["_cells_kept"] = z.pop("_cells", None)
        src = z.pop("_src", None)
        if src is not None:
            src["deck"] = z.get("deck")
    for z in lay.get("_zones") or []:                      # a zone the plan made over (an airlock): its room's deck
        if "deck" not in z and z.get("room") is not None:
            z["deck"] = deck_of_room.get(z["room"])
    from . import circulation as circ_mod
    circ = circ_mod.analyse(ctx, rooms, secs["sections"])
    if circ:
        # each use's own area and the circulation it overlaps, told apart (a use claims a walkway only where it's its own)
        tags = circ.pop("_tags")
        for z in zones:
            cells = z.get("_cells_kept") or ()
            on = [tags[c] for c in cells if c in tags and tags[c] != "room floor"]
            if on:
                z["circulation_cells"] = len(on)
        taken = {z["kind"] for z in zones}
        for z in circ["zones"]:
            if z["tag"] in taken:                         # a use of the same name (the hall a room is used as): kept apart
                z["id"] += " (circulation)"
            zones.append({"id": z["id"], "kind": "circulation", "tag": z["tag"], "axis": z["axis"], "level": "zone",
                          "parent": "%s circulation" % z["axis"], "rooms": z["rooms"], "blocks": [], "cells": z["cells"],
                          "at": z["at"], "why": "%s circulation: %s" % (z["axis"], z["tag"]), "overlaps": [], "block_count": 0})
        for axis in ("horizontal", "vertical"):
            members = [z["id"] for z in circ["zones"] if z["axis"] == axis]
            if members:
                zones.append({"id": "%s circulation" % axis, "kind": "circulation", "level": "group", "parent": "circulation",
                              "rooms": sorted({r for z in circ["zones"] if z["axis"] == axis for r in z["rooms"]}),
                              "blocks": [], "cells": sum(z["cells"] for z in circ["zones"] if z["axis"] == axis),
                              "why": "all the %s circulation" % axis, "members": members, "overlaps": [], "block_count": 0})
    for z in zones:
        z.pop("_cells_kept", None)
        # what it is, in the terms of research/terminology.md: circulation (the walkable network), a system (parts
        # serving one purpose wherever they stand: a scheme's airlock with its controls, the controls, automation) or
        # a use (what an area is for); a group takes its members'
        if z.get("kind") == "circulation" or L.parent(z["kind"]) in ("hall", "passage"):
            z["type"] = "circulation"                      # a hall or passage use: a compartment's circulation space
        elif z["kind"] in scheme_kinds or z["kind"] in control_kinds or z["kind"] in ("automation", "life support"):
            z["type"] = "system"
        else:
            z["type"] = "use"
    return {"rooms": rooms, "zones": zones, "decks": decks, "rules": rules, "spaces": secs["spaces"],
            "life_support": venting, "role_rules": role_rules,
            "sections": secs["sections"], "circulation": {k: v for k, v in (circ or {}).items() if k != "zones"}}, hyps


def _role_rules(rooms, a, sections):
    """The layout rules by deck role (Phase 1b): each room kind and the levels it stands on, by the section's role and
    the level's role and name ({kind: {"crew section / crew deck": rooms}}), from the walked cells of its rooms. What
    the generator places by ("quarters on the crew deck, refineries on the machinery floor") where a deck number
    doesn't say it: a stretched or added section keeps the design's habits."""
    level_of = {}
    for sec in sections:
        for lv in sec["levels"]:
            key = "%s / %s" % (sec.get("role") or "section", lv.get("name") or lv.get("role") or "deck")
            for c in lv.get("at", []):
                level_of[tuple(c)] = key
    out = {}
    for row in rooms:
        r = a["rooms"][row["index"]]
        on = collections.Counter(level_of[c] for c in r if c in level_of)
        if not on:
            continue
        where = on.most_common(1)[0][0]
        out.setdefault(row["kind"], collections.Counter())[where] += 1
    return {k: dict(v.most_common()) for k, v in sorted(out.items())}


DECK_STEP = 2.0                    # metres: walk levels closer than this are one deck
DECK_SHARE = 0.03                  # a level with this share of the walked cells (and DECK_MIN or more) is a deck
DECK_MIN = 4


def _decks(ctx, rooms, zones):
    """The decks, each room's deck and span and neighbours, and the kinds by deck (see the module's docstring)."""
    from ..model import DIRS
    a, fr, g = ctx.fact("air"), ctx.fact("frame"), ctx.model.main
    up = np.array(DIRS[fr["up"]] if fr else (0, 1, 0))
    walk = set((ctx.fact("walk") or {}).get("_cells") or ())
    floor, top, stood_on = {}, {}, {}
    for i, r in enumerate(a["rooms"]):
        lv = [int(np.dot(c, up)) for c in r]
        stood = [int(np.dot(c, up)) for c in r if c in walk]
        floor[i] = min(stood) if stood else min(lv)
        top[i] = max(lv)
        stood_on[i] = set(stood) or {floor[i]}
    # a deck is a level many people stand on: a few walked cells at a level are a stair, a ramp, a raised step,
    # and belong to the deck below them (DECK_SHARE)
    count = collections.Counter(int(np.dot(c, up)) for c in walk)
    floors = sorted(lv for lv, n in count.items() if n >= max(DECK_MIN, DECK_SHARE * len(walk))) or sorted(set(floor.values()))
    merged = []                                            # levels closer than DECK_STEP: one deck, at its lowest
    for lv in floors:
        if merged and (lv - merged[-1][0]) < max(2, math.ceil(DECK_STEP / g.size)):
            merged[-1].append(lv)
        else:
            merged.append([lv])
    deck_of_level = {lv: n + 1 for n, grp in enumerate(merged) for lv in grp}
    deck_level = {n + 1: grp[0] for n, grp in enumerate(merged)}
    if not deck_level:                                     # no room and no walk (a rover's frame, a satellite): no decks
        for row in rooms:
            row.update(deck=None, decks=[], floor=None, height=None, neighbours=[])
        return [], {}
    for lv in set(floor.values()) | set(count) | {lv for v in stood_on.values() for lv in v}:
        if lv not in deck_of_level:                        # a stair's level: the deck below it (else the lowest)
            below = [n for n, at in deck_level.items() if at <= lv]
            deck_of_level[lv] = max(below) if below else 1
    sides = collections.defaultdict(list)
    for d in a["doors"]:
        b = d["block"]
        what = "craft door" if L._craft_door(b) else "airtight door" if b.type in ("AirtightSlideDoor", "AirtightHangarDoor") \
            else "door"
        ss = list(d["sides"])
        for s in ss:
            if s == "space":
                continue
            for o in ss:
                if o != s:
                    sides[s].append(("space" if o == "space" else "room %d" % o, what))
    for row in rooms:
        i = row["index"]
        dk = deck_of_level[floor[i]]
        row["deck"], row["decks"] = dk, sorted({deck_of_level[lv] for lv in stood_on[i]} | {dk})
        row["floor"], row["height"] = floor[i], top[i] - floor[i] + 1
        seen, nb = set(), []
        for o, what in sides[i]:
            if (o, what) not in seen:
                seen.add((o, what))
                nb.append({"to": o, "by": what})
        row["neighbours"] = nb
    # each zone's deck: where most of its walked cells stand, else its lowest cell
    by_room = {r["id"]: r for r in rooms}
    for z in zones:
        if z["level"] != "zone":
            continue
        cells = z.get("_cells") or ()
        stood = collections.Counter(deck_of_level.get(int(np.dot(c, up))) for c in cells if c in walk)
        stood.pop(None, None)
        if stood:
            z["deck"] = stood.most_common(1)[0][0]
        elif cells:
            low = min(int(np.dot(c, up)) for c in cells)
            z["deck"] = deck_of_level.get(low) or min(deck_level, key=lambda n: abs(deck_level[n] - low))
        elif z["rooms"] and z["rooms"][0] in by_room:
            z["deck"] = by_room[z["rooms"][0]]["deck"]
    decks = [{"deck": n, "level": lv, "metres": round(float(lv * g.size), 2),
              "rooms": [r["id"] for r in rooms if r["deck"] == n],
              "kinds": dict(collections.Counter(z["kind"] for z in zones if z.get("deck") == n and z["level"] == "zone"
                                                and z["kind"] not in ("automation",) and not z["kind"].endswith(" controls")).most_common())}
             for n, lv in deck_level.items()]
    rules = {}
    for z in zones:
        if z.get("deck") is None or z["kind"] in ("passage", "room", "automation") or z["kind"].endswith(" controls"):
            continue
        rules.setdefault(z["kind"], set()).add(z["deck"])
    rules = {k: sorted(v) for k, v in sorted(rules.items())}
    return decks, rules


def _own_tree(model):
    from ..modules import subtree
    return set(subtree(model.main))


@analysis_pass("plan", reads=("air", "layout", "networks", "room kind"), produces=("zone",))
def plan(ctx):
    if not ctx.fact("air"):
        return []
    out, hyps = build(ctx)
    ctx.plan = out
    return hyps
