"""The plan pass: the design as rooms and zones (the layout's first part; the owner, 2026-10-08).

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
Hypotheses: kind "zone", subject the zone's id, for the scheme zones and their controls; the rest carry their own
passes' confidence.
"""
import collections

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


def _ref(b):
    return [b.grid.index, [int(v) for v in b.min], b.key]


def _targets(model):
    """{id(source block): [target blocks]} for every block with actions, and {id(target): [sources]}."""
    groups = {}
    for g in model.grids:
        cells = {tuple(int(v) for v in c): b for c, b in g.occ.items()}
        for name, members in g.groups.items():
            groups.setdefault(name, []).extend(b for b in (cells.get(tuple(m)) for m in members) if b is not None)
    acts, onto = {}, collections.defaultdict(list)
    for b in model.blocks():
        if not b.actions or b.type not in AUTOMATION:
            continue
        ts = []
        for tgt, _ in b.actions:
            if tgt and tgt.startswith("group:"):
                ts += groups.get(tgt[6:], [])
            else:
                t = model.by_eid.get(tgt)
                if t is not None:
                    ts.append(t)
        acts[id(b)] = (b, ts)
        for t in ts:
            onto[id(t)].append(b)
    return acts, onto


def build(ctx):
    m, g, a = ctx.model, ctx.model.main, ctx.fact("air")
    lay, net = ctx.fact("layout") or {}, ctx.fact("networks") or {}
    kinds = {h["subject"]: h for h in ctx.of("room kind")}
    rooms, room_blocks, room_walls = [], {}, {}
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
        label = (lay.get("rooms") or [{}] * (i + 1))[i].get("label") if lay.get("rooms") else None
        rooms.append({"id": "room %d" % i, "index": i, "kind": label or (kinds[i]["value"] if i in kinds else "room"),
                      "cells": len(r), "sealed": bool(a["sealed"][i]), "doors": degree[i],
                      "blocks": [_ref(b) for b in mine.values()]})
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
            if i not in seeded and ((seed.get("transit") and i in transit) or labels[i] in (seed.get("rooms") or ())):
                seeded[i] = sc
    for z in lay.get("_zones") or []:
        sc = seeded.get(z.get("room"))
        if sc is not None and L.parent(z["label"]) in (sc["kind"], labels.get(z.get("room"))):
            continue
        cells = {tuple(c) for c in z["cells"]}
        bs = [g.occ[c] for c in cells if c in g.occ and g.occ[c].lib.get("family") not in L.STRUCTURE]
        add(z["label"], rooms_=[z["room"]] if z.get("room") is not None else [], blocks=bs, cells=len(cells),
            why="a sub-grid's" if z.get("grid") is not None else "machinery outside the rooms" if z.get("machinery")
            else "open to space" if z.get("open") else "the blocks in the room vote for it")

    # scheme zones: the room, what works it from wherever it stands, and its own supply
    acts, onto = _targets(m)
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

    # groups: a kind with two zones or more, or one with controls of its own; the group takes the controls too
    plural = {sc["kind"]: sc.get("plural") for sc in schemes()}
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
               "blocks": [], "cells": sum(z["cells"] for z in zs), "why": "every %s zone%s" % (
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
    return {"rooms": rooms, "zones": zones}, hyps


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
