"""Rooms that move, the first slice (walls.py, edit.py op "wall"): a two-room box, its dividing wall moved.
python research/tools/wall_test.py WORKDIR   (run from the repository's root)"""
import os
import sys
sys.path.insert(0, ".")
from generator import edit
from generator.lib import sebp
from generator.sketch import _defs

work = sys.argv[1]
A, W = "CubeBlock/LargeBlockArmorBlock", "CubeBlock/LargeBlockInteriorWall"
DOOR, LCD, BAT = "AirtightSlideDoor/LargeBlockSlideDoor", "TextPanel/LargeLCDPanel", "BatteryBlock/LargeBlockBatteryBlock"
for k in (A, W, DOOR, LCD, BAT):
    _defs(k)
bp = sebp.Blueprint("Wall Test"); g = bp.grid("Wall Test")
for x in range(0, 13):                                     # the hull: a shell 13 x 5 x 7, air inside
    for y in range(0, 5):
        for z in range(0, 7):
            if x in (0, 12) or y in (0, 4) or z in (0, 6):
                g.place(A, (x, y, z), "Forward", "Up")
for y in range(1, 4):                                      # the dividing wall at x = 5, a door in it
    for z in range(1, 6):
        if (y, z) != (1, 3):
            g.place(W, (5, y, z), "Forward", "Up")
g.place(DOOR, (5, 1, 3), "Right", "Up", name="Door")
g.place(LCD, (4, 2, 2), "Left", "Up", name="Screen")      # on the wall's room A face
g.place(BAT, (6, 1, 1), "Forward", "Up", name="Battery")  # in room B, against the wall
for z in range(1, 6):                                      # a low partition in room B: B is narrower past x = 9
    g.place(W, (9, 3, z), "Forward", "Up")
os.makedirs(work, exist_ok=True)
src = os.path.join(work, "bp.sbc")
open(src, "w", encoding="utf-8").write(bp.to_xml("Wall Test", "Wall Test"))
SRC = "file:" + src
fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    if not ok:
        fails.append(name)


def at(path):
    return {tuple(b["min"]): b for b in edit.blocks("file:" + path)["grids"][0]["blocks"]}


def run(by, room=(4, 2, 4), wall=(5, 2, 4), mirror=None):
    ed = {"op": "wall", "grid": 0, "room": list(room), "at": list(wall), "by": by}
    if mirror:
        ed["mirror"] = mirror
    path, notes, manual = edit.apply(SRC, [ed])
    return at(path), notes, manual


b, notes, manual = run(1)
check("+1: the wall is at x = 6", all((6, y, z) in b and ((5, y, z) not in b or (y, z) == (2, 2)) for y in range(1, 4) for z in range(1, 6)), notes)
check("+1: the door went with it", b.get((6, 1, 3), {}).get("key") == DOOR)
check("+1: the screen on the wall went with it", b.get((5, 2, 2), {}).get("name") == "Screen" and (4, 2, 2) not in b)
check("+1: the battery was shifted along", b.get((7, 1, 1), {}).get("name") == "Battery", [k for k, v in b.items() if v["name"] == "Battery"])
check("+1: the wall's blocks are anchors", sum(1 for m in manual if m["how"] == "wall moved") >= 15, len(manual))
b, notes, _ = run(-2)
check("-2: the wall is at x = 3, the screen at x = 2", all((3, y, z) in b for y in range(1, 4) for z in range(1, 6))
      and b.get((2, 2, 2), {}).get("name") == "Screen" and b.get((6, 1, 1), {}).get("name") == "Battery", notes)
b, notes, _ = run(-4)
check("-4: refused, it would fill the whole room", any("whole room" in n for n in notes) and (5, 2, 4) in b, notes)
b, notes, _ = run(-5)
check("-5: refused, the wall would land in the hull's skin", any("skin" in n for n in notes) and (5, 2, 4) in b, notes)
b, notes, _ = run(1, mirror={"z": 3})
check("+1 mirrored across the wall's own middle: one move, no complaint", (6, 2, 4) in b and not any(n.startswith("edit") for n in notes), notes)
b, notes, _ = run(7)
check("+7: refused (the battery has nowhere to go, or the skin)", any(n.startswith("edit 1") for n in notes) and (5, 2, 4) in b, notes)
# the partition's own wall, from the far room's side: room cell (10, 3, 3), wall (9, 3, 3), moved toward x = 8
b, notes, _ = run(1, room=(10, 3, 3), wall=(9, 3, 3))
check("the low partition moved a cell (the rooms stay one air: nothing to seal)", (8, 3, 3) in b and (9, 3, 3) not in b, notes)
# the hull's own wall can't move out
b, notes, _ = run(1, room=(1, 2, 3), wall=(0, 2, 3))
check("the hull's wall: refused", any(n.startswith("edit 1") for n in notes) and (0, 2, 3) in b, notes)

# ---- a room slid within a bigger room: a closet (air x 3..4, y 1..2, z 3..4) standing in a hall
CARGO = "CargoContainer/LargeBlockSmallContainer"
_defs(CARGO)
bp = sebp.Blueprint("Slide Test"); g = bp.grid("Slide Test")
for x in range(0, 13):                                     # the hall: a shell 13 x 6 x 9
    for y in range(0, 6):
        for z in range(0, 9):
            if x in (0, 12) or y in (0, 5) or z in (0, 8):
                g.place(A, (x, y, z), "Forward", "Up")
for x in range(2, 6):                                      # the closet: walls round x 3..4, z 3..4, a roof at y = 3
    for z in range(2, 6):
        for y in range(1, 4):
            inside = x in (3, 4) and z in (3, 4) and y < 3
            if inside or (x, y, z) == (5, 1, 3):
                continue
            g.place(W, (x, y, z), "Forward", "Up")
g.place(DOOR, (5, 1, 3), "Right", "Up", name="Closet Door")
g.place(CARGO, (3, 1, 4), "Forward", "Up", name="Chest")
g.place(LCD, (6, 2, 4), "Right", "Up", name="Sign")       # on the closet's outer wall, hall side
g.place(BAT, (8, 1, 6), "Forward", "Up", name="Hall Battery")
src2 = os.path.join(work, "slide", "bp.sbc")
os.makedirs(os.path.dirname(src2), exist_ok=True)
open(src2, "w", encoding="utf-8").write(bp.to_xml("Slide Test", "Slide Test"))
SRC2 = "file:" + src2


def slide(by, room=(3, 1, 3), mirror=None):
    ed = {"op": "slide", "grid": 0, "room": list(room), "by": list(by)}
    if mirror:
        ed["mirror"] = mirror
    path, notes, manual = edit.apply(SRC2, [ed])
    return at(path), notes, path


n0 = len(at(src2))
b, notes, path = slide((3, 0, 0))
check("slid +3 x: the chest, the door and the sign went with it", b.get((6, 1, 4), {}).get("name") == "Chest"
      and b.get((8, 1, 3), {}).get("name") == "Closet Door" and b.get((9, 2, 4), {}).get("name") == "Sign", notes)
check("slid +3 x: the same number of blocks (the deck stayed, nothing copied or lost)", len(b) == n0, [len(b), n0, notes])
check("slid +3 x: where it was is open hall, on the deck", all((x, y, z) not in b for x in range(2, 5) for y in range(1, 4) for z in range(2, 6))
      and b.get((3, 0, 3), {}).get("key") == A)
from generator import walls as _walls
r = _walls.room(edit._grids(edit._read(path).getroot())[0], (6, 1, 3))
check("slid +3 x: the moved room is the same closed air (7 open cells)", len(r["cells"]) == 7 and r["doors"] and len(r["blocks"]) == 1, [len(r["cells"]), r["blocks"]])
b, notes, _ = slide((0, 0, 1))
check("slid +1 z: fine", b.get((3, 1, 5), {}).get("name") == "Chest" and len(b) == n0, notes)
b, notes, _ = slide((4, 0, 2))
check("diagonally onto the hall's battery: refused, naming it (a shift needs one direction)",
      any("Hall Battery" in n for n in notes) and b.get((3, 1, 4), {}).get("name") == "Chest", notes)
b, notes, _ = slide((0, 0, 2))
b, notes, _ = edit.apply(SRC2, [{"op": "slide", "grid": 0, "room": [3, 1, 3], "by": [0, 0, 2]},
                                {"op": "slide", "grid": 0, "room": [3, 1, 5], "by": [3, 0, 0]}])[0:2] + (None,)
b = at(b)
check("slid onto the hall's battery along x: the battery is shifted on, the room lands",
      b.get((6, 1, 6), {}).get("name") == "Chest" and b.get((9, 1, 6), {}).get("name") == "Hall Battery"
      and any("Hall Battery shifted" in n for n in notes), [notes, [k for k, x in b.items() if x["name"] == "Hall Battery"]])
b, notes, _ = edit.apply(SRC2, [{"op": "slide", "grid": 0, "room": [3, 1, 3], "by": [0, 0, 2]},
                                {"op": "slide", "grid": 0, "room": [3, 1, 5], "by": [6, 0, 0]}])[0:2] + (None,)
b = at(b)
check("slid 6: into the hull's wall: refused, nothing moved",
      any(n.startswith("edit 2") for n in notes) and b.get((8, 1, 6), {}).get("name") == "Hall Battery", notes)
b, notes, _ = slide((-2, 0, 0))
check("-2 x: against the hall's wall, its own wall meets the hull's (dropped), still closed", b.get((1, 1, 4), {}).get("name") == "Chest"
      and not any(n.startswith("edit") for n in notes), notes)
b, notes, _ = slide((-3, 0, 0))
check("-3 x: into the hull's wall: refused", any(n.startswith("edit 1") for n in notes), notes)
b, notes, _ = slide((2, 0, 3))
check("slid so its door faces the hall's battery: moved, and said so", any("Closet Door opens onto Hall Battery" in n for n in notes)
      and b.get((7, 1, 6), {}).get("name") == "Closet Door", notes)
b, notes, _ = slide((0, 1, 0))
check("+1 y: lifted off the deck, it takes a floor of its own (copies of the deck under it)", b.get((3, 2, 4), {}).get("name") == "Chest"
      and (3, 1, 3) in b and len(b) == n0 + 4, [len(b) - n0, notes])
b, notes, _ = slide((1, 0, 0), room=(1, 1, 1))
check("the hall itself: refused (it can't leave the hull)", any(n.startswith("edit 1") for n in notes), notes)

# ---- a zone made a room of its own: 2 x 2 cells of the hall's floor (x 8..9, z 2..3, y 1..2) walled in
zone = [[x, y, z] for x in (8, 9) for y in (1, 2) for z in (2, 3)]
path, notes, manual = edit.apply(SRC2, [{"op": "enclose", "grid": 0, "cells": zone}])
b = at(path)
r = _walls.room(edit._grids(edit._read(path).getroot())[0], (8, 1, 2))
check("enclosed: a closed room of exactly those 8 cells, with one door", len(r["cells"]) == 8 and len(r["doors"]) == 1, [len(r["cells"]), r["doors"], notes])
check("its walls are the hall's interior wall piece, a roof over it", b.get((8, 3, 2), {}).get("key") == W and b.get((7, 2, 2), {}).get("key") == W, notes)
door = r["doors"][0]["min"] if r["doors"] else None
check("the door stands at floor level, a copy of the closet's door, open floor on both sides",
      door is not None and door[1] == 1 and b[tuple(door)]["key"] == DOOR and b[tuple(door)]["name"] == "Closet Door (new room)", door)
path, notes, _ = edit.apply(SRC2, [{"op": "enclose", "grid": 0, "cells": zone}, {"op": "slide", "grid": 0, "room": [8, 1, 2], "by": [0, 0, 2]}])
check("and it slides as a room of its own", not any(n.startswith("edit") for n in notes), notes)
path, notes, _ = edit.apply(SRC2, [{"op": "enclose", "grid": 0, "cells": [[-3, 1, 3]]}])
check("cells outside the hull: refused", any(n.startswith("edit 1") for n in notes), notes)

# ---- a closed room opened up: the closet's own walls and door go, the deck and its chest stay
path, notes, _ = edit.apply(SRC2, [{"op": "open", "grid": 0, "room": [3, 1, 3]}])
b = at(path)
check("opened: its walls, roof and door are gone, the chest and the deck stay",
      not any((x, y, z) in b for x in (2, 5) for y in (1, 2, 3) for z in range(2, 6)) and (3, 3, 3) not in b
      and b.get((3, 1, 4), {}).get("name") == "Chest" and b.get((3, 0, 3), {}).get("key") == A, notes)
check("the count is right (40 pieces away)", len(b) == n0 - 40, [n0 - len(b), notes])
path, notes, _ = edit.apply(SRC2, [{"op": "open", "grid": 0, "room": [1, 1, 1]}])
check("the hall: nothing of its own to take away, refused", any(n.startswith("edit 1") for n in notes), notes)

# ---- landing on a machine (edit.py _displace): it moves to a place of its own
second = {"op": "add", "key": BAT, "min": [8, 1, 1], "fwd": "Forward", "up": "Up", "grid": 0}
path, notes, _ = edit.apply(SRC, [second, {"op": "place", "grid": 0, "ats": [[6, 1, 1]], "by": [2, 0, 0]}])
b = at(path)
check("place onto a battery: the moved one at (8, 1, 1), the other swapped into (6, 1, 1)",
      b.get((8, 1, 1), {}).get("name") == "Battery" and b.get((6, 1, 1), {}).get("key") == BAT
      and any("displaced to [6, 1, 1]" in n for n in notes), notes)
path, notes, _ = edit.apply(SRC, [second, {"op": "paste", "grid": 0, "src": SRC, "from": 0, "ats": [[6, 1, 1]],
                                           "by": [2, 0, 0]}])
b = at(path)
bats = sorted(c for c, v in b.items() if v["key"] == BAT)
check("paste onto a battery: three batteries, the one that was there moved one cell to open floor",
      len(bats) == 3 and (8, 1, 1) in bats and any("displaced" in n and "1 cell away" in n for n in notes), [bats, notes])
print("FAILED: %s" % fails if fails else "all passed")
