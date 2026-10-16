"""Networks: conveyors (and how sorters divide them), and the automation that works doors and airlocks.

Conveyors: two blocks connect where a port of one faces a port of the other across a shared face
(ports from blocks_ext, per cell and direction); a joint passes items when its base and its top
both have ports (pistons, hinges, advanced rotors). Networks are the connected sets, over every
grid. A sorter passes items one way only (in at its Back, out at its Front): cut at the sorters,
a network falls into sections, and each sorter is a directed link from one section to another.
Per section: what's on it (cargo, refineries, assemblers, tools, gas, thrusters, weapons ...), so a
design's isolation pattern (ore kept apart from ingots, a tool bay feeding only its refinery, an
H2 section of tanks and thrusters) becomes knobs. Sorters list their filters and drain setting.

Automation: every block with toolbar actions (sensors, timers, event controllers, button panels,
cockpits) and what its actions reach, by entity or by group. Doors a sensor works are one-way door
or auto-door candidates; an airlock (a sealed room with a door to space or to a leaky room, and a
door to another sealed room, from air.py) is manual, or automated by the sources that act on its doors (sensor, timer, event
controller, buttons), with the air vents in it.
"""
import collections

SECTION_KINDS = [
    ("cargo", lambda b: b.type == "CargoContainer"),
    ("refinery", lambda b: b.type == "Refinery"),
    ("assembler", lambda b: b.type in ("Assembler", "SurvivalKit")),
    ("tools", lambda b: b.type in ("Drill", "ShipWelder", "ShipGrinder")),
    ("gas", lambda b: b.type in ("OxygenTank", "OxygenGenerator", "OxygenFarm", "AirVent")),
    ("hydrogen engine", lambda b: b.type == "HydrogenEngine"),
    ("reactor", lambda b: b.type == "Reactor"),
    ("thrust", lambda b: b.type == "Thrust"),
    ("weapons", lambda b: b.lib.get("family") in ("turrets", "fixed guns", "launchers", "interior turrets")),
    ("connector", lambda b: b.type == "ShipConnector"),
    ("crew", lambda b: b.type in ("Cockpit", "CryoChamber", "MedicalRoom")),
    ("food", lambda b: b.lib.get("family") in ("farms", "food processors", "irrigation", "kitchen")),
]
AUTOMATION = {"SensorBlock": "sensor", "TimerBlock": "timer", "EventControllerBlock": "event controller",
              "ButtonPanel": "buttons", "Cockpit": "seat toolbar", "RemoteControl": "remote control",
              "MyProgrammableBlock": "script"}
DOOR_TYPES = {"Door", "AdvancedDoor", "AirtightSlideDoor", "AirtightHangarDoor"}
AIRLOCK_SIDE = 8                   # a room sharing an airlock's air, this size or smaller, is a side space of it


class _UF:
    def __init__(self):
        self.p = {}

    def find(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def _links(model):
    """Conveyor links [(block, block, small)] and sorter port sides {sorter: (in cell, out cell)}."""
    links = []
    for g in model.grids:
        at = {}
        for b in g.blocks:
            for cell, v, small in b.ports():
                at[(cell, v)] = (b, small)
        for (cell, v), (b, small) in at.items():
            n = (cell[0] + v[0], cell[1] + v[1], cell[2] + v[2])
            o = at.get((n, (-v[0], -v[1], -v[2])))
            if o is not None and o[0] is not b and id(b) < id(o[0]):
                links.append((b, o[0], small or o[1]))
    for g in model.grids:
        j = g.joint
        if j is None or not (j.d and j.d.get("conveyor_ports")):
            continue
        top = next((b for b in g.blocks if b.eid == j.top), None)
        if top is not None and top.d and top.d.get("conveyor_ports"):
            links.append((j, top, False))
    return links


def conveyors(model):
    blocks = [b for b in model.blocks() if b.d and b.d.get("conveyor_ports")]
    links = _links(model)
    whole, cut = _UF(), _UF()
    for b in blocks:
        whole.find(id(b))
        cut.find(id(b))
    sorter_links = []
    for a, b, _ in links:
        whole.union(id(a), id(b))
        if a.type == "ConveyorSorter" or b.type == "ConveyorSorter":
            sorter_links.append((a, b))
        else:
            cut.union(id(a), id(b))
    by_id = {id(b): b for b in blocks}
    nets = collections.defaultdict(list)
    for b in blocks:
        nets[whole.find(id(b))].append(b)
    sections = collections.defaultdict(list)
    for b in blocks:
        if b.type != "ConveyorSorter":
            sections[cut.find(id(b))].append(b)

    def contents(bs):
        c = collections.Counter()
        for b in bs:
            for k, t in SECTION_KINDS:
                if t(b):
                    c[k] += 1
        return dict(c.most_common())

    net_rows = sorted(({"blocks": len(bs), "contents": contents(bs)} for bs in nets.values()), key=lambda r: -r["blocks"])
    sec_index = {}
    sec_rows = []
    for i, (k, bs) in enumerate(sorted(sections.items(), key=lambda kv: -len(kv[1]))):
        sec_index[k] = i
        sec_rows.append({"section": i, "blocks": len(bs), "contents": contents(bs)})
    sorters = []
    for s in (b for b in blocks if b.type == "ConveyorSorter"):
        sides = {"in": None, "out": None}
        for a, b in sorter_links:
            if s not in (a, b):
                continue
            o = b if a is s else a
            if o.type == "ConveyorSorter":
                continue
            # which side of the sorter the neighbour touches: its Front is out, its Back in
            d = tuple(int(x) for x in (o.centre - s.centre))
            front = s.vec("Forward")
            side = "out" if sum(x * y for x, y in zip(d, front)) > 0 else "in"
            sides[side] = sec_index.get(cut.find(id(o)))
        f = getattr(s, "sorter", {}) or {}
        sorters.append({"from": sides["in"], "to": sides["out"], "whitelist": f.get("whitelist"),
                        "drain": f.get("drain"), "filters": (f.get("types") or []) + (f.get("ids") or []),
                        "enabled": s.enabled})
    return {"_nets": list(nets.values()),                  # each network's blocks, for the plan pass
            "networks": net_rows, "sections": sec_rows, "sorters": sorters,
            "isolated_sections": sum(1 for r in sec_rows if r["blocks"] > 1) if sorters else 0,
            "small_links": sum(1 for *_, sm in links if sm)}


def targets(model):
    """What the design's automation acts on: ({id(source): (source block, [target blocks])}, {id(target): [source
    blocks]}), for every block with toolbar actions that's an automation source (AUTOMATION)."""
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


def automation(model, airres):
    groups = {}
    for g in model.grids:
        cells = {tuple(int(v) for v in c): b for c, b in g.occ.items()}
        for name, members in g.groups.items():
            groups.setdefault(name, []).extend(b for b in (cells.get(tuple(m)) for m in members) if b is not None)
    sources = []
    acts_on = collections.defaultdict(set)          # target block id -> source kinds
    for b in model.blocks():
        if not b.actions or b.type not in AUTOMATION:
            continue
        targets = collections.Counter()
        for tgt, act in b.actions:
            if tgt and tgt.startswith("group:"):
                tb = groups.get(tgt[6:], [])
            else:
                t = model.by_eid.get(tgt)
                tb = [t] if t is not None else []
            for t in tb:
                targets[t.type] += 1
                acts_on[id(t)].add(AUTOMATION[b.type])
        sources.append({"kind": AUTOMATION[b.type], "actions": len(b.actions), "targets": dict(targets.most_common(6))})
    g = model.main
    doors = [b for b in g.blocks if b.type in DOOR_TYPES]
    sensor_doors = sum(1 for d in doors if "sensor" in acts_on.get(id(d), ()))
    airlocks = []
    room_doors = collections.defaultdict(list)
    for d in airres["doors"]:
        for s in d["sides"]:
            if s != "space":
                room_doors[s].append(d)
    sealed = airres["sealed"]
    comp = airres.get("compartment") or list(range(len(airres["rooms"])))
    for r, ds in room_doors.items():
        if not sealed[r]:
            continue
        # its air must not be the interior's: a room sharing it that has doors of its own into other sealed parts of
        # the ship would vent with it (the Red Team frigate's room 17 shares the halls' air past partial blocks: a
        # hall, not an airlock; the owner, 2026-10-15). Side spaces of AIRLOCK_SIDE cells or fewer don't count: an
        # airlock's own air split into parts nobody can pass between, or a closet or doorway off it, is one airlock
        def interior(i):
            return len(airres["rooms"][i]) > AIRLOCK_SIDE and any(
                s not in ("space", i) and sealed[s] and comp[s] != comp[r] for d in room_doors.get(i, ()) for s in d["sides"])
        if any(i != r and comp[i] == comp[r] and interior(i) for i in range(len(comp))):
            continue
        outer = [d for d in ds if any(s == "space" or (s != r and not sealed[s]) for s in d["sides"])]
        inner = [d for d in ds if any(s not in ("space", r) and sealed[s] for s in d["sides"])]
        # an outer door and a different inner one: a half door whose doorway touches the room, a hall and space at
        # once (the frigate's quarters) is one door, no airlock
        if any(o is not i for o in outer for i in inner):
            kinds = set()
            for d in outer + inner:
                kinds |= acts_on.get(id(d["block"]), set())
            vents = sum(1 for c in airres["rooms"][r] if c in g.occ and g.occ[c].type == "AirVent")
            airlocks.append({"room": r, "cells": len(airres["rooms"][r]), "outer_doors": len(outer),
                             "inner_doors": len(inner), "automation": sorted(kinds) or ["manual"], "vents": vents})
    return {"sources": sources, "doors": len(doors), "sensor_doors": sensor_doors, "airlocks": airlocks,
            "entrances": sum(1 for d in airres["doors"] if any(s == "space" or not airres["sealed"][s] for s in d["sides"]))}


def analyse(model, airres):
    return {"conveyors": conveyors(model), "automation": automation(model, airres)}
