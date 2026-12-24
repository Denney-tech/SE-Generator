"""Which blocks a character uses in person, and from which side.

A block that is used in person must have an access face beside a cell someone can stand in. Its access faces are the faces
its model's interaction detectors sit on (lib/orientation.py: a hydrogen engine's Front panel, a food processor's Right),
else the side faces its definition leaves (mostly) open of mount points. A block mounted on every side with no detector is
used from any side. analyze/walk.py does the walking, over the blocks' real shapes (lib/walkmodel.py).
"""

from generator import blockdefs

# (the Warfare reactors are decorative and need not be reached: the owner, 2026-09-28)
INTERACTIVE_TYPES = {"Cockpit", "CryoChamber", "MedicalRoom"}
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


_DETECTOR = None


def detector_faces():
    """{block: the faces a character uses it from, by its model's interaction detectors}."""
    global _DETECTOR
    if _DETECTOR is None:
        _DETECTOR = {k: e["use_faces"] for k, e in blockdefs.orientation().items() if e["use_faces"]}
    return _DETECTOR


def interactive(b):
    return b.type in INTERACTIVE_TYPES or b.key in INTERACTIVE_KEYS


def access_dirs(b):
    """World directions of a block's access faces: USE_FACES (the owner's findings) first, then the
    faces its model's interaction detectors sit on, else the side faces left open of mount points
    (all sides when every side is mounted)."""
    if b.key in USE_FACES:
        return [tuple(int(x) for x in b.vec(FACE_DIR[f])) for f in USE_FACES[b.key]]
    if b.key in detector_faces():
        return [tuple(int(x) for x in b.vec(FACE_DIR[f])) for f in detector_faces()[b.key]]
    cov = blockdefs.mount(b.key)
    sides = {f: v for f, v in cov.items() if f not in ("Top", "Bottom")}
    open_ = [f for f, v in sides.items() if v < OPEN]
    faces = open_ if open_ else list(sides) or ["Front", "Back", "Left", "Right"]
    return [tuple(int(x) for x in b.vec(FACE_DIR[f])) for f in faces]
