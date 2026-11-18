"""Production-room layouts for the owner to judge in the viewer (2026-11-18): two refinery/assembler pairs, the owner's
pairing (research/pairing: the assembler Forward on the refinery's right, x + 2), across a central aisle, the second
pair the first turned 180 degrees (rotated, not mirrored); a full-width grated catwalk at the landing level (one cell
up) along the aisle and across the pairs' fronts. Variant A: the assemblers face each other across the aisle;
variant B: the refineries do. python research/tools/production_plate.py OUT.sbc  (from the repository's root)"""
import sys

sys.path.insert(0, ".")
from generator import lcdart  # noqa: E402
from generator.lib import sebp  # noqa: E402
from generator.sketch import _defs  # noqa: E402

out = sys.argv[1]
REF, ASM = "Refinery/LargeRefineryIndustrial", "Assembler/LargeAssemblerIndustrial"
FLOOR, SIGN, CAT = "CubeBlock/LargeBlockArmorBlock", "TextPanel/LargeTextPanel", "CubeBlock/Catwalk"
for k in (REF, ASM, FLOOR, SIGN, CAT):
    _defs(k)
bp = sebp.Blueprint("Production Layout")
g = bp.grid("Production Layout")


def pair(at, turned):
    """The owner's pair (refinery 2 x 2, the assembler on its right) at `at` (its min corner), or turned 180 degrees:
    the assembler on its left, both facing Backward."""
    x, y, z = at
    if not turned:
        g.place(REF, (x, y, z), "Forward", "Up")
        g.place(ASM, (x + 2, y, z), "Forward", "Up")
        return {"ref": (x, x + 1), "asm": x + 2}
    g.place(ASM, (x, y, z), "Backward", "Up")
    g.place(REF, (x + 1, y, z), "Backward", "Up")
    return {"ref": (x + 1, x + 2), "asm": x}


def plate(ox, name, assemblers_inward):
    for x in range(ox - 1, ox + 9):
        for z in range(-3, 4):
            g.place(FLOOR, (x, -1, z), "Forward", "Up")
    if assemblers_inward:                        # [ref ref asm] aisle [asm ref ref]
        a = pair((ox, 0, 0), False)
        b = pair((ox + 4, 0, 0), True)
        aisle = ox + 3
    else:                                        # [asm ref ref] aisle [ref ref asm]: the first pair turned, the second not
        a = pair((ox, 0, 0), True)
        b = pair((ox + 4, 0, 0), False)
        aisle = ox + 3
    # the central path one cell up: along the aisle, and across the pairs' fronts and backs (z -1 and 2)
    cells = {(aisle, 1, z) for z in range(-1, 3)} | {(x, 1, z) for x in range(ox, ox + 7) for z in (-1, 2)}
    for c in sorted(cells):
        g.place(CAT, c, "Forward", "Up")
    g.place(SIGN, (ox, 0, -3), "Forward", "Up", name=name, xml=lcdart.sign_xml(name, font_size=1.6))


plate(0, "A: assemblers inward", True)
plate(12, "B: refineries inward", False)
open(out, "w", encoding="utf-8").write(bp.to_xml("Production Layout", "Production Layout"))
print("wrote", out)
