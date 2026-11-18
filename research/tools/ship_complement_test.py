"""The ship complement (plan Phase 3): the Stellar Horizon's three docked craft read (grid, size, how and where they
dock), and the changes a build makes on its blueprint: fewer ships, one removed by grid, a renamed one.
Run from the repository's root: python research/tools/ship_complement_test.py"""
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, ".")
from generator import analyze, blueprint, design as dm, reproduce  # noqa: E402

SRC = "corpus:3607699942"
fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))
    if not ok:
        fails.append(name)


r = analyze.analyse(SRC)
craft = (r.get("modules") or {}).get("docked", {}).get("craft", [])
check("three docked craft, each with its grid, size and place",
      len(craft) == 3 and all({"index", "length_m", "width_m", "height_m", "at", "method"} <= set(c) for c in craft),
      craft)
d = dm.cached(SRC)[0]
roots = reproduce.docked_roots(d)
check("the design's grid tree finds the same three craft", sorted(roots) == sorted(c["index"] for c in craft),
      [sorted(roots), [c["index"] for c in craft]])
xml = open(blueprint.find(SRC).split("#")[0], "rb").read()
n0 = len(list(ET.fromstring(xml).iter("CubeGrid")))
out, note = reproduce.ship_complement(d, xml, ("ships:keep=2",))
smallest = min(roots, key=lambda g: sum(1 for a in d["anchors"] if a["grid"] in roots[g]))
check("keep 2: the smallest craft goes, with every grid it carries",
      len(list(ET.fromstring(out).iter("CubeGrid"))) == n0 - len(roots[smallest]) and str(smallest) in note, note)
first = sorted(roots)[0]
out, note = reproduce.ship_complement(d, xml, ("ships:remove=%d" % first, "ships:name=%d=Prospector" % sorted(roots)[1]))
names = [g.findtext("DisplayName") for g in ET.fromstring(out).iter("CubeGrid")]
check("one removed by its grid, another renamed", "Prospector" in names and len(names) == n0 - len(roots[first]), note)
out, note = reproduce.ship_complement(d, xml, ("ships:name=0=Nope",))
check("the main grid isn't a docked craft: said so, nothing changed", "not a docked craft" in note
      and len(list(ET.fromstring(out).iter("CubeGrid"))) == n0, note)
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
