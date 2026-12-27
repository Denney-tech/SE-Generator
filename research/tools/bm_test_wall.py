"""The small wall of screens the build-mode and screen tests use: python research/tools/bm_test_wall.py OUT.sbc 1|0
(1: with a charged battery, so its screens are powered). Run from the repository's root."""
import os
import sys
import tempfile
from PIL import Image, ImageDraw
sys.path.insert(0, ".")
from generator.lib import sebp
from generator.sketch import _defs
from generator import lcdart
out, powered = sys.argv[1], sys.argv[2] == "1"
bp = sebp.Blueprint("Screen Test"); g = bp.grid("Screen Test")
A = "CubeBlock/LargeBlockArmorBlock"
for x in range(-1, 9):
    for y in range(0, 4):
        g.place(A, (x, y, 1), "Forward", "Up")
picture = Image.new("RGB", (170, 170), "white")            # a ring round an upright bar
pen = ImageDraw.Draw(picture)
pen.ellipse((15, 15, 155, 155), outline="black", width=14)
pen.rectangle((78, 45, 92, 125), fill="black")
with tempfile.TemporaryDirectory() as tmp:
    picture.save(os.path.join(tmp, "ring.png"))
    art = lcdart.text(os.path.join(tmp, "ring.png"), ink=(150, 28, 32), paper=(92, 94, 98))
for k in ("TextPanel/LargeLCDPanel3x3", "TextPanel/LargeTextPanel", "TextPanel/LargeLCDPanelWide", "TextPanel/LargeLCDPanel",
          "BatteryBlock/LargeBlockBatteryBlock", "Cockpit/LargeBlockConsoleModuleScreens"):
    _defs(k)
# screens on the wall's -z face: the panels' Backward (their mount side) toward +z
g.place("TextPanel/LargeLCDPanel3x3", (0, 0, 0), "Backward", "Up", name="Logo", xml=lcdart.panel_xml(art))
g.place("TextPanel/LargeTextPanel", (4, 2, 0), "Backward", "Up", name="Sign", xml=lcdart.sign_xml("DOCK 1"))
g.place("TextPanel/LargeLCDPanelWide", (4, 0, 0), "Backward", "Up", name="Wide", xml=lcdart.sign_xml("UP IS UP\nline two", font_size=2.0))
g.place("TextPanel/LargeLCDPanel", (7, 2, 0), "Backward", "Up", name="Left", xml=lcdart.sign_xml("TOP LEFT?", font_size=1.5).replace("<Alignment>2", "<Alignment>0"))
g.place("TextPanel/LargeLCDPanel", (7, 0, 0), "Backward", "Up", name="Plain")
if powered:
    g.place("BatteryBlock/LargeBlockBatteryBlock", (-1, 0, 0), "Forward", "Up", props=[("CurrentStoredPower", 1.5)])
open(out, "w", encoding="utf-8").write(bp.to_xml("Screen Test", "Screen Test"))
