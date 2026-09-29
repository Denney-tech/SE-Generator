"""Interior navigation and access: can a character walk the ship and use what is in it?

Walk cells are the cells a character stands in: the open room cells a rule leaves (Ship.air) and
the cells of blocks built to be walked through (catwalks, corridors, stairs, doors, passages,
the shower). An open room cell needs a floor under it: a walkable top (armour, a conveyor
junction, a cargo container ...), never machinery that is not floor (NOT_FLOOR: hydrogen
engines, tanks, reactors, thrusters, farms, generators ...); a catwalk or corridor in the cell is
its own floor.

Access: a block that is used in person (INTERACTIVE) must have an access face on a walk cell. Its
access faces are the faces its model's interaction detectors sit on (reference/block_orientation.json:
a hydrogen engine's Front panel, a food processor's Right), else the side faces its definition leaves
(mostly) open of mount points (reference/mountfaces.json). A block mounted on every side with no
detector is used from any side.

The walk check moves a character through the blocks' real shapes (the owner's in-game review,
2026-09-28, found layouts a whole-cell model passed but a character could not walk): every block's
model (reference/meshes.json) is sampled into 0.25 m voxels; a character stands where there is floor
(the top of what is below, or a grate) and clear body height above it, on a 0.5 m square footprint,
and steps between neighbouring footprints. So a corridor is entered only at its open ends (a T or X
also at its side), a narrow stowage only along its channel, a desk's chair only from its open side,
and half stairs lead up their ramp between their railings. Doors are open and pass along their axis
only; the stern gangway outside the hatch is reached on magboots (whole cells). It reports walk
cells it cannot reach, open cells with no floor, interactive blocks whose use side no reachable
footprint touches, and obstructed stairs.
"""

import json
import os

import numpy as np

import sebp  # noqa: F401
import walkmodel

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))            # the repository root (generator/lib -> ../..)
MOUNT = json.load(open(os.path.join(ROOT, "reference", "mountfaces.json"), encoding="utf-8"))
_ORIENT = os.path.join(ROOT, "reference", "block_orientation.json")
# the faces a character uses a block from, by its model's interaction detectors (tools/orientation.py)
DETECTOR_FACES = {k: e["use_faces"] for k, e in json.load(open(_ORIENT, encoding="utf-8")).items() if e["use_faces"]}     if os.path.exists(_ORIENT) else {}

PASSABLE_SUBTYPES = ("Catwalk", "Corridor", "Stairs", "Shower", "PanelLight")  # CubeBlock subtypes walked through
# (armour panel lights are thin wall panels; the flange passage walls are walls, not walkways)
PASSABLE_TYPES = {"Door", "AirtightSlideDoor", "AirtightHangarDoor", "SensorBlock"}
PASSABLE_KEYS = {"InteriorLight/CorridorLight", "InteriorLight/CorridorNarrowStowage"}
NOT_FLOOR_TYPES = {"HydrogenEngine", "OxygenTank", "Reactor", "Thrust", "FunctionalBlock", "OxygenFarm",
                   "OxygenGenerator", "Refinery", "GravityGenerator", "Gyro", "Assembler"}
# (the Warfare reactors are decorative and need not be reached: the owner, 2026-09-28)
INTERACTIVE_TYPES = {"Cockpit", "CryoChamber", "MedicalRoom"}
# used in person only where exposed to a walk area: a hydrogen engine beside engineering keeps its
# panel reachable; one hidden in the hull needs no access (the owner, 2026-09-28)
EXPOSED_TYPES = {"HydrogenEngine"}
# (terminal-only blocks, like the programmable block, are used through any terminal, not in person)
INTERACTIVE_KEYS = {"Assembler/FoodProcessor", "FunctionalBlock/LargeBlockFarmPlot",
                    "InteriorLight/LargeBlockInsetKitchen", "CargoContainer/LargeBlockLockerRoom",
                    "ButtonPanel/LargeBlockInsetButtonPanel"}
REACH_BESIDE = {"Cockpit", "CryoChamber", "MedicalRoom"}     # sat in or lain on: reached from beside the open face
# where the mount points mislead, the side a block is used from (the owner's in-game review, 2026-09-28)
USE_FACES = {"CubeBlock/LargeBlockBarCounter": ["Back"],       # its body runs along its Front; served from the Back (#3)
             "Cockpit/LargeBlockCaptainDesk": ["Left"]}        # the chair is on its Left, entered from there (#4, #9)
# used in person too: the programmable block's keyboard, a stowage's shelves, the bar counter
INTERACTIVE_KEYS |= {"MyProgrammableBlock/LargeProgrammableBlockReskin", "InteriorLight/CorridorNarrowStowage",
                     "CubeBlock/LargeBlockBarCounter"}
FACE_DIR = {"Front": "Forward", "Back": "Backward", "Left": "Left", "Right": "Right", "Top": "Up", "Bottom": "Down"}
OPEN = 0.6                       # a face mounted less than this is open (usable)


def passable(b):
    if b is None:
        return False
    if b.key in PASSABLE_KEYS or b.type in PASSABLE_TYPES:
        return True
    return b.type == "CubeBlock" and any(p in b.subtype for p in PASSABLE_SUBTYPES)


def floor_ok(b):
    """Whether a block's top is somewhere to stand."""
    return b is not None and b.type not in NOT_FLOOR_TYPES


def ceiled(b):
    """A walk-through block with a solid top standing upright (a corridor): its roof is the floor of the
    cell above (the keel-spine crossing under the keel walkway)."""
    return b is not None and b.type == "CubeBlock" and b.subtype.startswith("Corridor") and b.up == "Up"


def interactive(b):
    return b.type in INTERACTIVE_TYPES or b.key in INTERACTIVE_KEYS


def exposed(b, walk):
    """Whether any face of the block touches a walk cell."""
    cells = {tuple(int(v) for v in c) for c in b.cells()}
    return any((c[0] + d[0], c[1] + d[1], c[2] + d[2]) in walk and (c[0] + d[0], c[1] + d[1], c[2] + d[2]) not in cells
               for c in cells for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)))


def needs_access(b, walk):
    """Whether a character must be able to use the block in person."""
    return interactive(b) or (b.type in EXPOSED_TYPES and exposed(b, walk))


def access_dirs(b):
    """World directions of a block's access faces: USE_FACES (the owner's findings) first, then the
    faces its model's interaction detectors sit on, else the side faces left open of mount points
    (all sides when every side is mounted)."""
    if b.key in USE_FACES:
        return [tuple(int(x) for x in b.vec(FACE_DIR[f])) for f in USE_FACES[b.key]]
    if b.key in DETECTOR_FACES:
        return [tuple(int(x) for x in b.vec(FACE_DIR[f])) for f in DETECTOR_FACES[b.key]]
    cov = MOUNT.get(b.key, {})
    sides = {f: v for f, v in cov.items() if f not in ("Top", "Bottom")}
    open_ = [f for f, v in sides.items() if v < OPEN]
    faces = open_ if open_ else list(sides) or ["Front", "Back", "Left", "Right"]
    return [tuple(int(x) for x in b.vec(FACE_DIR[f])) for f in faces]


def walk_cells(s):
    g = s.g
    cells = set(s.air)
    for b in g.blocks:
        if passable(b):
            cells |= {tuple(int(v) for v in c) for c in b.cells()}
    return cells


def check(s, starts, eva=lambda c: False):
    """(problems, walk cells, reached) for a built ship; starts: cells a character starts in;
    eva(c): walk cells outside the pressurised ship (the stern gangway behind the airlock hatch):
    they must still be reached, but a character moves between decks there on magboots or jetpack."""
    g = s.g
    walk = walk_cells(s)
    problems = []
    for c in sorted(s.air):
        below = g.occ.get((c[0], c[1] - 1, c[2]))
        if not floor_ok(below) or (passable(below) and not ceiled(below)):   # an open cell over another is a hole
            problems.append("open cell %s has no floor (below: %s)" % (c, below.key if below else "nothing"))
    m = walkmodel.Walk(g, eva, {c for c in walk if eva(c)}, s.air)
    m.flood([tuple(st) for st in starts])
    reached = m.reached_cells()
    for c in sorted(walk - reached):
        problems.append("walk cell %s is not reachable from the bridge or the airlock" % (c,))
    problems += stair_problems(g, walk)
    for b in g.blocks:
        if needs_access(b, walk) and not eva(tuple(int(v) for v in b.min)) and not m.usable(b, access_dirs(b)):
            problems.append("%s %s at %s: no reachable place to use it from"
                            % (b.key, b.name or "", tuple(int(v) for v in b.min)))
    s.walk_model = m
    return problems, walk, reached


def _face_open(b, d):
    """Whether the face of block b looking along world direction d is left (mostly) open of mount points."""
    cov = MOUNT.get(b.key, {})
    for f, name in FACE_DIR.items():
        if tuple(int(x) for x in b.vec(name)) == tuple(d):
            return cov.get(f, 1.0) < OPEN
    return False


def stair_problems(g, walk):
    """Stairs are never obstructed: the cell over them is empty but for a half catwalk on the half they
    leave free (the III's pair); their top opens onto a walkway; their foot
    opens onto a walkway or onto a block's open face (the III's freight crate in the corner of the keel
    deck, stepped past on the stair's own free half)."""
    out = []
    for b in g.blocks:
        if "Stairs" not in b.subtype:
            continue
        c = tuple(int(v) for v in b.min)
        f = tuple(int(x) for x in b.vec("Forward"))
        u = tuple(int(x) for x in b.vec("Up"))
        above = tuple(c[i] + u[i] for i in range(3))
        top = tuple(c[i] + f[i] + u[i] for i in range(3))
        foot = tuple(c[i] - f[i] for i in range(3))
        o = g.occ.get(above)
        pair = (o is not None and "Half" in b.subtype and "CatwalkHalf" in o.subtype
                and np.dot(walkmodel.half_side(o), walkmodel.half_side(b)) < 0)
        if o is not None and not pair:
            out.append("stairs %s at %s: the cell over them holds %s (only a half catwalk on their other half may)"
                       % (b.key, c, o.key))
        if top not in walk:
            t = g.occ.get(top)
            out.append("stairs %s at %s: their top %s is not a walkway (%s)" % (b.key, c, top, t.key if t else "nothing"))
        lo = g.occ.get(foot)
        if foot not in walk and not (lo is not None and _face_open(lo, f)):
            out.append("stairs %s at %s: their foot %s is blocked by %s" % (b.key, c, foot, lo.key if lo else "nothing"))
    return out


def _vertical_ok(g, a, b):
    """Characters change deck only by stairs, a catwalk over a stair, a hatch or an open shaft."""
    lo, hi = (a, b) if a[1] < b[1] else (b, a)
    bl, bh = g.occ.get(lo), g.occ.get(hi)
    stairs = lambda x: x is not None and "Stairs" in x.subtype  # noqa: E731
    hatch = lambda x: x is not None and x.type == "Door" and "Hatch" in x.subtype  # noqa: E731
    return stairs(bl) or stairs(bh) or hatch(bl) or hatch(bh)
