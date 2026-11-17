"""A moved room with a conveyor through its wall (walls.slide "cuts", autosort rejoining them): the two-deck ship with
the closet chest joined to cargo in the hall. python research/tools/autosort_conveyor_test.py WORKDIR (repository root).
On this ship the whole interior is one room, so the router has no dead space to route through: the cut is reported
as not rejoined, which is what the test expects to be said."""
import os
import subprocess
import sys
sys.path.insert(0, ".")
from generator import autosort, edit, walls
from generator.lib import sebp  # noqa: F401

work = sys.argv[1]
src_py = open("research/tools/autosort_ship.py", encoding="utf-8").read()
a = '''g.place(CARGO, (3, 5, 4), "Forward", "Up", name="Chest")'''
assert src_py.count(a) == 1
src_py = src_py.replace(a, a + '''
JUNC = "Conveyor/LargeBlockConveyor"
_defs(JUNC)
g.blocks = [b for b in g.blocks if tuple(b.min) != (3, 5, 5)] if hasattr(g, "blocks") else g.blocks
g.place(JUNC, (3, 5, 5), "Forward", "Up")
g.place(JUNC, (3, 5, 6), "Forward", "Up")
g.place(CARGO, (3, 5, 7), "Forward", "Up", name="Hall Cargo 1")
g.place(CARGO, (3, 5, 8), "Forward", "Up", name="Hall Cargo 2")''')
src_py = src_py.replace('''            if inside or (x, y, z) == (5, 5, 3):''', '''            if inside or (x, y, z) in ((5, 5, 3), (3, 5, 5)):''')
tmp = os.path.join(work, "ship_conv.py")
os.makedirs(work, exist_ok=True)
open(tmp, "w", encoding="utf-8").write(src_py)
subprocess.run([sys.executable, tmp, os.path.join(work, "conv")], check=True, stdout=subprocess.DEVNULL)
SRC = "file:" + os.path.join(work, "conv", "bp.sbc")
b0 = {tuple(x["min"]): x for x in edit.blocks(SRC)["grids"][0]["blocks"]}
print("junction in the closet's wall:", b0.get((3, 5, 5), {}).get("key"), "| hall:", b0.get((3, 5, 6), {}).get("key"))
gx = edit._grids(edit._read(SRC[5:]).getroot())[0]
try:
    pl = walls.slide(gx, (4, 5, 3), (0, -4, 0))
    print("slide plan: walls", pl["walls"], "blocks", pl["blocks"], "cuts", pl["cuts"], pl["notes"])
except ValueError as err:
    print("slide refused:", err)
closet = [[x, y, z] for x in (3, 4) for y in (5, 6) for z in (3, 4) if (x, y, z) != (3, 5, 4)]
path, notes, _ = edit.apply(SRC, [{"op": "zone", "grid": 0, "cells": closet, "label": "galley"}])
r = autosort.plan("file:" + path, base=SRC, allow=["cargo hold=any"])
print("before", r["before"], "after", r["after"], "edits", [(e["op"], e.get("key"), e.get("min") or e.get("by")) for e in r["edits"]])
for t in r["moved"]:
    print("moved:", t)
for t in r["left"]:
    print("left:", t)
ok = (pl["cuts"] == 1 and pl["blocks"] == 2 and r["before"] == 1 and r["after"] == 0 and r["edits"] and r["edits"][0]["op"] == "slide"
      and any("conveyors after the move" in t for t in r["moved"] + r["left"]))
print("all passed" if ok else "FAILED: the cut, the move or the conveyor report")
