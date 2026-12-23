"""Pathing: where a character can walk, by the walk model (lib/walkmodel.py) on the blocks' real shapes.

The walk model steps a 1 m footprint over 0.25 m columns with a floor under them and clear body
height above, per deck; doors are open. Decks are the grid's Y levels, so it runs on large-grid
designs; a design whose up isn't the grid's +Y is walked turned upright (upright()).

From every way a character arrives (the seats that fly the design, the doors to space or to a leaky room,
and the spawn points: medical rooms and survival kits, entered from their use side), it reports:
  reached    cells a character stands in
  rooms      share of each room's cells a character reaches (the room graph from air.py)
  usable     blocks used in person (seats, beds, cryo, medical, button panels, galley, desks,
             lockers ...: IN_PERSON) with a reached footprint on their use side (interior.access_dirs:
             the owner's findings, the model's interaction detectors, else the faces left open), and
             the ones without
Ladders join the decks they span (the walk model itself only climbs stairs): every footprint beside a
ladder column, on each deck from one below its foot to one above its top, links to the others; a wall
between the ladder and the cell beside it, or a floor over its top or under its foot, stops it.
The one hard placement rule (plan): an entrance never obstructs pathing. `blocked` lists
interactive blocks no footprint reaches, the cases that rule catches.
"""
import numpy as np

from ..lib import interior, walkmodel
from . import air
from .model import DIRS, Grid

# used in person (not through a terminal or a conveyor): the III's interactive blocks, generalised by
# the block library's families
IN_PERSON = {"cockpits and seats", "beds and cryo", "medical", "survival kits", "button panels", "food processors",
             "kitchen", "food dispensers", "desks", "couches", "bathrooms", "entertainment", "inset storage",
             "command furniture", "control and access panels", "farms", "planters"}
# decor with no function (a chairless desk, a console module) and blocks that work unattended (oxygen farms)
# are in those families but aren't used in person; the III's interactive blocks always are
NOT_IN_PERSON = {"CubeBlock", "OxygenFarm"}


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
        self.large = g.large
        self.occ = {}
        for b in self.blocks:
            for c in b.cells():
                self.occ[c] = b


def upright(g, fr):
    """The grid turned so the design's up is +Y (the walk model's decks): (grid, Q) where Q maps a cell
    of g to the turned grid's cell. A proper rotation, so every block keeps its shape and handedness."""
    Q = np.array([DIRS[fr["right"]], DIRS[fr["up"]], [-v for v in DIRS[fr["forward"]]]], int)
    if (Q == np.eye(3, dtype=int)).all() or fr["up"] == "Up":
        return g, None
    names = {tuple(v): k for k, v in DIRS.items()}
    raw = {"name": g.name, "size": g.size, "static": g.static, "R": g.R, "pos": g.pos, "blocks": []}
    for b in g.blocks:
        cells = np.array(b.cells()) @ Q.T
        d = {k: v for k, v in b.__dict__.items() if k in ("key", "type", "subtype", "colour", "name", "skin", "eid",
                                                          "top", "enabled", "items", "actions")}
        d["min"] = tuple(int(v) for v in cells.min(0))
        d["fwd"] = names[tuple(int(v) for v in Q @ np.array(DIRS[b.fwd]))]
        d["up"] = names[tuple(int(v) for v in Q @ np.array(DIRS[b.up]))]
        raw["blocks"].append(d)
    return Grid(raw, g.index), Q


def _near(w, y, cells):
    """The footprints on deck y that stand on any of these cells."""
    v = w.valid.get(y)
    if v is None:
        return []
    out = []
    for c in cells:
        b = w.cellv((c[0], y, c[2]))
        for x in range(max(b[0] - walkmodel.FOOT + 1, 0), min(b[0] + walkmodel.N, v.shape[0])):
            for z in range(max(b[2] - walkmodel.FOOT + 1, 0), min(b[2] + walkmodel.N, v.shape[1])):
                k = int(v[x, z])
                if k and x + k > b[0] and z + k > b[2]:
                    out.append((y, x, z))
    return out


def _open(g, a, b):
    """Whether a character passes between two cells side by side: no block's face seals between them (air.seals: a
    wall, a floor), doors taken as open (as the walk does)."""
    v = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    ba, bb = g.occ.get(a), g.occ.get(b)
    if ba is not None and ba is bb:
        return True
    return not any(x is not None and x.type not in air.DOOR_TYPES and air.seals(x, c, d)
                   for x, c, d in ((ba, a, v), (bb, b, (-v[0], -v[1], -v[2]))))


def _ladder_links(w, g):
    """Link the decks a ladder column spans: footprints on the ladder's cell or beside it where the face between is
    open, from the deck below its foot (where that's open) to the deck above its top (where nothing covers it)."""
    cells = {tuple(int(v) for v in c) for b in g.blocks if b.type == "Ladder2" or "Ladder" in b.subtype
             for c in b.cells()}
    done, columns = set(), 0
    for c in sorted(cells):
        if c in done:
            continue
        col = [c]
        while (c[0], col[-1][1] + 1, c[2]) in cells:
            col.append((c[0], col[-1][1] + 1, c[2]))
        done |= set(col)
        rungs = list(col)
        over = (c[0], col[-1][1] + 1, c[2])
        if _open(g, col[-1], over):
            rungs.append(over)
        under = (c[0], c[1] - 1, c[2])                    # a ladder overhead is taken from the cell below its foot (the
        if _open(g, c, under):                            # game: a ladder is used from up to 5 m, MyUseObjectLadder)
            rungs.insert(0, under)
        decks = [_near(w, r[1], [r] + [n for n in ((r[0] + dx, r[1], r[2] + dz)
                                                   for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))) if _open(g, r, n)])
                 for r in rungs]
        decks = [d for d in decks if d]
        if len(decks) < 2:
            continue
        columns += 1
        # every footprint by the column on each deck reaches every other's, through each deck's first footprint (a
        # walk arriving by any of them climbs: before 2026-11-21 only the first footprint of the upper decks led down)
        for d in decks:
            for fa in d[1:]:
                w.links.setdefault(fa, []).append(d[0])
                w.links.setdefault(d[0], []).append(fa)
        for i, a in enumerate(decks):
            for bdeck in decks[i + 1:]:
                w.links.setdefault(a[0], []).append(bdeck[0])
                w.links.setdefault(bdeck[0], []).append(a[0])
    return columns


def analyse(model, fr, airres):
    g = model.main
    if not g.large:
        return {"skipped": "small grid (a character spans several cells; walked from phase 6)"}
    g0 = g
    g, Q = upright(g0, fr)

    def turn(c):
        return tuple(int(v) for v in (Q @ np.array(c))) if Q is not None else tuple(int(v) for v in c)

    same = {id(a): b for a, b in zip(g0.blocks, g.blocks)}                  # original block -> turned block
    helms = [b for b in g.blocks if b.type == "Cockpit" and b.d and b.d.get("stats", {}).get("EnableShipControl", True)]
    entrances = [same[id(d["block"])] for d in airres["doors"]
                 if any(s == "space" or not airres["sealed"][s] for s in d["sides"])]
    spawns = [b for b in g.blocks if b.type in ("MedicalRoom", "SurvivalKit")]
    starts = [tuple(int(v) for v in c) for b in helms + entrances for c in b.cells()]
    for b in spawns:                                   # a spawn point is left from its use side
        for c in b.cells():
            for d in interior.access_dirs(b):
                starts.append((int(c[0]) + d[0], int(c[1]), int(c[2]) + d[2]))
    if not starts:
        return {"skipped": "no seat, entrance or spawn point to start from"}
    defs_ = walkmodel.sebp.DEFS                   # a mod's blocks, as the model read them (mods.library), for the walk
    for b in g0.blocks:                           # (the original grid's: the turned copy is built without the mods)
        if b.d and b.key not in defs_:
            defs_[b.key] = b.d
    for a_, b in zip(g0.blocks, g.blocks):
        if b.d is None and a_.d is not None:
            b.d = a_.d
    w = walkmodel.Walk(_View(g) if model.unknown else g)

    ladders = _ladder_links(w, g)
    w.flood(starts)
    reached = w.reached_cells()
    rooms = []
    for r in airres["rooms"]:
        rc = {turn(c) for c in r}
        rooms.append(round(len(rc & reached) / len(rc), 2))
    usable, blocked = 0, []
    for b in g.blocks:
        if not (interior.interactive(b) or b.lib.get("family") in IN_PERSON):
            continue
        if not interior.interactive(b) and b.type in NOT_IN_PERSON:
            continue
        if "AlgaeFarm" in (b.subtype or ""):
            continue                                      # a sun block working unattended, as the oxygen farm (its type,
                                                          # FunctionalBlock, is the farm plot's too)
        if b.type in interior.REACH_BESIDE:
            dirs = [(1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1)]
        else:
            dirs = interior.access_dirs(b)
        if w.usable(b, dirs):
            usable += 1
        else:
            blocked.append({"key": b.key, "at": [int(v) for v in b.min]})
    back = (lambda c: tuple(int(v) for v in (Q.T @ np.array(c)))) if Q is not None else (lambda c: tuple(int(v) for v in c))
    return {"_cells": sorted(back(c) for c in reached),          # the design's walk space (analyze.overlay; not reported)
            "reached_cells": len(reached), "rooms_reached": rooms, "usable": usable, "blocked": blocked,
            "turned": fr["up"] if Q is not None else None,
            "starts": {"helms": len(helms), "entrances": len(entrances), "spawns": len(spawns)}, "ladder_columns": ladders}
