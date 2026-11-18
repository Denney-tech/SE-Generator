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
check("chamfers at its ends", " chamfers at its ends" in note and not note.split(" chamfers")[0].endswith(" 0"), note)
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
