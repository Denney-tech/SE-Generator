"""The two-deck test ship for Auto-sort: python research/tools/autosort_ship.py OUT_DIR   (run from the repository's
root). A hull 15 x 9 x 11 with a deck between two halls (lower: y 1..3, upper: y 5..7), a well with a ladder in the
deck, and on the upper deck a closet (air x 3..4, y 5..6, z 3..4) with a chest and a door. zones.json beside it paints
a galley on the lower deck, so the design's layout keeps galleys on deck 1."""
import json
import os
import sys
sys.path.insert(0, ".")
from generator.lib import sebp
from generator.sketch import _defs

out = sys.argv[1]
A, W = "CubeBlock/LargeBlockArmorBlock", "CubeBlock/LargeBlockInteriorWall"
DOOR, CARGO, BED = "AirtightSlideDoor/LargeBlockSlideDoor", "CargoContainer/LargeBlockSmallContainer", "CryoChamber/LargeBlockBed"
SEAT, KITCHEN, LADDER = "Cockpit/LargeBlockCockpitSeat", "Kitchen/LargeBlockKitchen", "Ladder2/"
for k in (A, W, DOOR, CARGO, BED, SEAT, KITCHEN, LADDER):
    _defs(k)
bp = sebp.Blueprint("Autosort Test"); g = bp.grid("Autosort Test")
for x in range(0, 15):
    for y in range(0, 9):
        for z in range(0, 11):
            shell = x in (0, 14) or y in (0, 8) or z in (0, 10)
            deck = y == 4 and not (x in (11, 12) and z in (8, 9))       # the deck, with a well at x 11..12, z 8..9
            if shell or deck:
                g.place(A, (x, y, z), "Forward", "Up")
for x in range(2, 6):                                      # the closet on the upper deck
    for z in range(2, 6):
        for y in range(5, 8):
            inside = x in (3, 4) and z in (3, 4) and y < 7
            if inside or (x, y, z) == (5, 5, 3):
                continue
            g.place(W, (x, y, z), "Forward", "Up")
for y in range(1, 6):                                      # up the well, on the hull
    g.place(LADDER, (11, y, 9), "Forward", "Up")
g.place(DOOR, (5, 5, 3), "Right", "Up", name="Closet Door")
g.place(CARGO, (3, 5, 4), "Forward", "Up", name="Chest")
g.place(KITCHEN, (2, 1, 9), "Forward", "Up", name="Kitchen")       # the lower deck's galley corner
g.place(BED, (12, 5, 2), "Forward", "Up", name="Bunk")
g.place(SEAT, (7, 5, 9), "Forward", "Up", name="Helm")
os.makedirs(out, exist_ok=True)
open(os.path.join(out, "bp.sbc"), "w", encoding="utf-8").write(bp.to_xml("Autosort Test", "Autosort Test"))
json.dump({"zones": [{"grid": 0, "label": "galley", "cells": [[x, 1, z] for x in (1, 2, 3) for z in (7, 8, 9) if (x, z) != (2, 9)]}]},
          open(os.path.join(out, "zones.json"), "w", encoding="utf-8"), indent=1)
print(os.path.join(out, "bp.sbc"))
