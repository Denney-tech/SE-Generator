"""Several stretches in one request (the owner, 2026-11-19; reproduce.stretch_arg "A | B", stretch._zone carrying an
earlier stretch's zones): parsing, and a second cut keeping the first's zoned compartments, moved with the cut.
Run from the repository's root: python research/tools/stretch_multi_test.py"""
import json
import os
import sys

sys.path.insert(0, ".")
from generator import reproduce, stretch  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)[:400]))
    if not ok:
        fails.append(name)


s = reproduce.stretch_arg("4:2:moulded:zone=production:cockpit=5 | 9:3:moulded:zone=galley:decks=1")
check("A | B: the first is the main, the rest in then", s.get("at") == "4" and [t.get("at") for t in s.get("then")]
      == ["9"], s)
check("A | B: whole-ship options gathered on the main", s.get("cockpit") == 5 and s.get("decks") == 1
      and not s["then"][0].get("decks"), s)
check("interior=open parsed", reproduce.stretch_arg("9:9:moulded:zone=galley:interior=open").get("interior") == "open")
for bad in ("9:9:moulded:interior=open", "9:9:moulded:zone=galley:interior=wide"):
    try:
        reproduce.stretch_arg(bad)
        check("refused: " + bad, False)
    except SystemExit:
        check("refused: " + bad, True)
try:
    reproduce.stretch_arg("4:2:moulded:fit=2 | 9:3:moulded")
    check("A | B refuses fit", False)
except SystemExit:
    check("A | B refuses fit", True)

# the second cut keeps the first's zones (cells beyond it moved on), and doesn't re-wall them
info = {}
p1, _ = stretch.make("corpus:3360816659", {"at": "4", "by": 4, "moulded": True, "zone": ["production"]}, info=info)
check("make() tells where it cut", info.get("cuts") and info["cuts"][0][:2] == (4, 4), info)
g1 = json.load(open(os.path.join(os.path.dirname(p1), "grow.json"), encoding="utf-8"))["compartments"]
p2, n2 = stretch.make("file:" + p1, {"at": "9", "by": 2, "moulded": True, "zone": ["galley"]})
g2 = json.load(open(os.path.join(os.path.dirname(p2), "grow.json"), encoding="utf-8"))["compartments"]
check("the second stretch keeps the first's zone", [c["zone"] for c in g2] == ["production", "galley"],
      [c["zone"] for c in g2])
k, sign = info["cuts"][0][2], info["cuts"][0][3]
moved = all((c1[k] - 9) * sign <= 0 or c2[k] == c1[k] + 2 * sign
            for c1, c2 in zip(g1[0]["cells"], g2[0]["cells"]))
check("its cells beyond the second cut moved on with it", moved and g2[0].get("carried"))
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
