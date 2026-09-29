"""Pathing: where a character can walk, by the walk model (lib/walkmodel.py) on the blocks' real shapes.

The walk model steps a 1 m footprint over 0.25 m columns with a floor under them and clear body
height above, per deck; doors are open. Decks are the grid's Y levels, so it runs on large-grid
designs whose up is the grid's +Y (nearly every blueprint); others report why they weren't walked.

From the seats that fly the design (else any door), it reports:
  reached    cells a character stands in
  rooms      share of each room's cells a character reaches (the room graph from air.py)
  usable     blocks used in person (seats, beds, cryo, medical, button panels, galley, desks,
             lockers ...: IN_PERSON) with a reached footprint on their use side (interior.access_dirs:
             the owner's findings, the model's interaction detectors, else the faces left open), and
             the ones without
The one hard placement rule (plan): an entrance never obstructs pathing. `blocked` lists
interactive blocks no footprint reaches, the cases that rule catches.
"""
from ..lib import interior, walkmodel

# used in person (not through a terminal or a conveyor): the III's interactive blocks, generalised by
# the block library's families
IN_PERSON = {"cockpits and seats", "beds and cryo", "medical", "survival kits", "button panels", "food processors",
             "kitchen", "food dispensers", "desks", "couches", "bathrooms", "entertainment", "inset storage",
             "command furniture", "control and access panels", "farms", "planters"}


class _Solid:
    """A block the library doesn't know (modded), walked as a full armour cube: nobody walks through it."""
    def __init__(self, b, key):
        self.__dict__.update(b.__dict__)
        self.key, self.type, self.subtype = key, "CubeBlock", key.split("/")[1]
        self.fwd, self.up = "Forward", "Up"
        self.cells = b.cells
        self.vec = b.vec


class _View:
    """The main grid as the walk model sees it: unknown blocks swapped for solid cubes."""
    def __init__(self, g):
        cube = "CubeBlock/LargeBlockArmorBlock" if g.large else "CubeBlock/SmallBlockArmorBlock"
        self.blocks = [b if b.d else _Solid(b, cube) for b in g.blocks]
        self.occ = {}
        for b in self.blocks:
            for c in b.cells():
                self.occ[c] = b


def analyse(model, fr, airres):
    g = model.main
    if not g.large:
        return {"skipped": "small grid (a character spans several cells; walked from phase 6)"}
    if fr["up"] != "Up":
        return {"skipped": "up is the grid's %s, not +Y" % fr["up"]}
    helms = [b for b in g.blocks if b.type == "Cockpit"]
    doors = [b for b in g.blocks if walkmodel.is_door(b)]
    starts = [tuple(int(v) for v in c) for b in (helms or doors) for c in b.cells()]
    if not starts:
        return {"skipped": "no seat or door to start from"}
    w = walkmodel.Walk(_View(g) if model.unknown else g)
    w.flood(starts)
    reached = w.reached_cells()
    rooms = []
    for r in airres["rooms"]:
        rooms.append(round(len(r & reached) / len(r), 2))
    usable, blocked = 0, []
    for b in g.blocks:
        if not (interior.interactive(b) or b.lib.get("family") in IN_PERSON):
            continue
        if b.type in interior.REACH_BESIDE:
            dirs = [(1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1)]
        else:
            dirs = interior.access_dirs(b)
        if w.usable(b, dirs):
            usable += 1
        else:
            blocked.append({"key": b.key, "at": [int(v) for v in b.min]})
    return {"reached_cells": len(reached), "rooms_reached": rooms, "usable": usable,
            "blocked": blocked, "starts": "helm" if helms else "doors"}
