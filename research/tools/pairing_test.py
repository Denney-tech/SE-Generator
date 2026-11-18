"""Refinery/assembler pairings for the owner to judge in the viewer (2026-11-18: "the Industrial assemblers pair really
well with refineries if positioned correctly as it has integrated catwalk platform on the upper cell that aligns well
with the refineries' 2nd from the bottom cell catwalk/stairs"): an upright industrial refinery with an industrial
assembler beside it, on its right or in front, the assembler turned each of four ways; a numbered sign at each.
python research/tools/pairing_test.py OUT.sbc   (run from the repository's root)"""
import sys

sys.path.insert(0, ".")
from generator import lcdart  # noqa: E402
from generator.lib import sebp  # noqa: E402
from generator.sketch import _defs  # noqa: E402

out = sys.argv[1]
REF, ASM = "Refinery/LargeRefineryIndustrial", "Assembler/LargeAssemblerIndustrial"
FLOOR, SIGN = "CubeBlock/LargeBlockArmorBlock", "TextPanel/LargeTextPanel"
for k in (REF, ASM, FLOOR, SIGN):
    _defs(k)
bp = sebp.Blueprint("Refinery Assembler Pairing")
g = bp.grid("Refinery Assembler Pairing")
TURNS = ("Forward", "Right", "Backward", "Left")
n = 0
for side in ("right", "front"):
    for turn in TURNS:
        n += 1
        ox = (n - 1) * 6
        for x in range(ox - 1, ox + 5):                    # the floor under the pair (6 wide: the next pair's starts after)
            for z in range(-4, 4):
                g.place(FLOOR, (x, -1, z), "Forward", "Up")
        g.place(REF, (ox, 0, 0), "Forward", "Up")           # 2 x 4 x 2, its catwalk side as the game builds it
        # the assembler (1 x 2 x 2 upright): beside the refinery's right side, or in front of it
        wide = turn in ("Right", "Left")                    # turned sideways it's 2 wide, 1 deep
        if side == "right":
            mn = (ox + 2, 0, 0)
        else:
            mn = (ox, 0, -1 if wide else -2)
        g.place(ASM, mn, turn, "Up")
        g.place(SIGN, (ox, 0, -4), "Forward", "Up", name="Pair %d" % n,
                xml=lcdart.sign_xml("%d: %s, %s" % (n, side, turn.lower()), font_size=1.6))
open(out, "w", encoding="utf-8").write(bp.to_xml("Refinery Assembler Pairing", "Refinery Assembler Pairing"))
print("wrote", out, n, "pairings")
