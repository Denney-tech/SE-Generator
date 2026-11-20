"""The production section's bulge (the owner, 2026-11-18; bulge.py): a width stretch confined to the stations a zone
takes, a cell each side, its end rows kept closed, chamfers at its ends; held to a stretch's terms.
Run from the repository's root: python research/tools/bulge_test.py"""
import json
import os
import sys

sys.path.insert(0, ".")
from generator import bulge, design as dm, reproduce, stretch  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))
    if not ok:
        fails.append(name)


check("--stretch ...:bulge=N, with a zone", reproduce.stretch_arg("4:6:moulded:zone=production:bulge=1").get("bulge") == 1)
try:
    reproduce.stretch_arg("4:6:moulded:bulge=1")
    check("bulge without a zone refused", False)
except SystemExit:
    check("bulge without a zone refused", True)
p, _ = stretch.make("corpus:3360816659", {"at": "4", "by": 6, "moulded": True, "zone": ["production"]})
out, note = bulge.bulge("file:" + p)
print("  ", note)


def zone_width(path):
    comps = json.load(open(os.path.join(os.path.dirname(path), "grow.json"), encoding="utf-8"))["compartments"]
    xs = [c[0] for comp in comps if comp["zone"] == "production" for c in comp["cells"]]
    return max(xs) - min(xs) + 1


w0, w1 = zone_width(p), zone_width(out)
check("the production zone a cell wider each side", w1 == w0 + 2, (w0, w1))
hw0, hw1 = reproduce.hull_dims(dm.cached("file:" + p)[0])[1], reproduce.hull_dims(dm.cached("file:" + out)[0])[1]
check("the hull's widest a cell wider each side (only the section bulges)", hw1 == hw0 + 2, (hw0, hw1))
# (chamfers, or the cells left open in a thruster's flame: the III's side thrusters beside the section's ends)
check("chamfers at its ends", " chamfers at its ends" in note and (not note.split(" chamfers")[0].endswith(" 0")
                                                                   or "left open in a thruster's flame" in note), note)
# smooth (the default 2; the owner, 2026-11-19: the Lormar's practice): the hull's edge moved out with its side, so the
# grown skin has no more seams than the old copies' (seams.py: touching pieces' faces disagree)
from generator import seams  # noqa: E402
from generator.analyze.model import Model  # noqa: E402
out0, _ = bulge.bulge("file:" + p, smooth=0)
s2, s0 = len(seams.seams(Model("file:" + out).main)), len(seams.seams(Model("file:" + out0).main))
check("smooth: the hull's edge moved out with its side", "the hull's edge moved out" in note, note)
check("smooth: no more seams on the skin than without (width)", s2 <= s0, (s2, s0))
# the height bulge (the owner, 2026-11-18: 1 up + 1 down): the hull's height +2, the flanges' walls with the solar
check("--stretch ...:bulgeh=N", reproduce.stretch_arg("4:6:moulded:zone=production:bulgeh=1").get("bulgeh") == 1)
outh, noteh = bulge.bulge("file:" + p, axis="height")
print("  ", noteh)
outh0, _ = bulge.bulge("file:" + p, axis="height", smooth=0)
s2, s0 = len(seams.seams(Model("file:" + outh).main)), len(seams.seams(Model("file:" + outh0).main))
check("smooth: no more seams on the skin than without (height)", s2 <= s0, (s2, s0))
h0, h1 = reproduce.hull_height(dm.cached("file:" + p)[0]), reproduce.hull_height(dm.cached("file:" + outh)[0])
check("the hull a cell taller up and down", h1 == h0 + 2, (h0, h1))
import xml.etree.ElementTree as ET  # noqa: E402


def cells(path, subs):
    out = set()
    for b in ET.parse(path).getroot().iter("MyObjectBuilder_CubeBlock"):
        sub = b.findtext("SubtypeName") or ""
        if sub in subs:
            m = b.find("Min")
            out.add((sub, int(m.get("x")), int(m.get("y")), int(m.get("z"))))
    return out


import re  # noqa: E402
lo, hi = (int(x) for x in re.search(r"stations (-?\d+)\.\.(-?\d+)", noteh).groups())
wing = ("Passage2Wall", "LargeBlockColorableSolarPanel")
before, after = cells(p, wing), cells(outh, wing)
inside = [c for c in before if lo <= c[3] <= hi and c[2] != 0]
moved = [c for c in inside if (c[0], c[1], c[2] + (1 if c[2] > 0 else -1), c[3]) in after]
check("the flanges' walls and solar in the grown section move out together (top up, bottom down)",
      inside and len(moved) == len(inside), (len(inside), len(moved)))
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
