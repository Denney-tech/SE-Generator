"""Auto-sort layout, the first version (generator/autosort.py) on the two-deck test ship (autosort_ship.py):
python research/tools/autosort_test.py WORKDIR   (run from the repository's root)"""
import os
import subprocess
import sys
sys.path.insert(0, ".")
from generator import analyze, autosort, edit, layout, walls

work = sys.argv[1]
subprocess.run([sys.executable, "research/tools/autosort_ship.py", work], check=True, stdout=subprocess.DEVNULL)
SRC = "file:" + os.path.join(work, "bp.sbc")
fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    if not ok:
        fails.append(name)


ALLOW = ["cargo hold=any"]                                 # (the closet's chest reads as a cargo hold wherever it goes)
r0 = autosort.plan(SRC, allow=ALLOW)
check("the ship as built: nothing against its layout, nothing moved", r0["before"] == 0 and not r0["edits"], r0)
closet = [[x, y, z] for x in (3, 4) for y in (5, 6) for z in (3, 4) if (x, y, z) != (3, 5, 4)]
path, notes, _ = edit.apply(SRC, [{"op": "zone", "grid": 0, "cells": closet, "label": "galley"}])
ED = "file:" + path
rules_ = layout.rules(analyze.analyse(SRC), ALLOW)
w = layout.check(analyze.analyse(ED), rules_)
check("the closet painted galley on deck 2: one warning", len(w) == 1 and w[0]["kind"] == "galley" and w[0]["deck"] == 2, [x["text"] for x in w])
r = autosort.plan(ED, base=SRC, allow=ALLOW)
print("moved:", r["moved"]); print("left:", r["left"])
check("Auto-sort: one slide, the warning gone", len(r["edits"]) == 1 and r["before"] == 1 and r["after"] == 0, r)
if r["edits"]:
    v = r["edits"][0]["by"]
    check("down one deck (4 cells)", v[1] == -4, v)
    path2, notes2, _ = edit.apply(SRC, [{"op": "zone", "grid": 0, "cells": closet, "label": "galley"}] + r["edits"])
    b = {tuple(x["min"]): x for x in edit.blocks("file:" + path2)["grids"][0]["blocks"]}
    chest = next(k for k, x in b.items() if x["name"] == "Chest")
    door = next(k for k, x in b.items() if x["name"] == "Closet Door")
    check("the chest and the door went with it, to the lower deck", chest == (3 + v[0], 1, 4 + v[2]) and door == (5 + v[0], 1, 3 + v[2]), [chest, door, notes2])
    room = walls.room(edit._grids(edit._read(path2).getroot())[0], (4 + v[0], 1, 3 + v[2]))
    check("it is the same closed room there (7 open cells, its door)", len(room["cells"]) == 7 and len(room["doors"]) == 1, [len(room["cells"]), room["doors"]])
    z = [x for x in edit.zones_of(path2) if x["label"] == "galley"]
    cells = {tuple(c) for x in z for c in x["cells"]}
    check("its painted zone travelled with it", (4 + v[0], 1, 3 + v[2]) in cells and (4, 5, 3) not in cells, sorted(cells)[:6])
    check("the upper deck is whole where it stood (the deck stayed)", b.get((3, 4, 3), {}).get("key") == "CubeBlock/LargeBlockArmorBlock" and (3, 5, 3) not in b)
# a zone that is part of a larger room is reported, not moved
path3, _, _ = edit.apply(SRC, [{"op": "zone", "grid": 0, "cells": [[8, 5, 2], [9, 5, 2], [8, 5, 3], [9, 5, 3]], "label": "galley"}])
r3 = autosort.plan("file:" + path3, base=SRC, allow=ALLOW, enclose=False)
check("a galley painted on the open upper deck, walling in off: reported as part of a larger room, not moved",
      not r3["edits"] and r3["before"] == 1 and any("larger room" in t for t in r3["left"]), r3["left"])
# (the new room changes how the analysis reads the rest of the deck: the bunk's corner becomes "quarters" on deck 2,
# where the bare ship's one big room read as quarters on deck 1; allowed here, as the chest's cargo hold is)
r4 = autosort.plan("file:" + path3, base=SRC, allow=ALLOW + ["quarters=any"])
print("moved:", r4["moved"]); print("left:", r4["left"])
check("the same, walling in on: walled in as a room of its own, then moved to the lower deck",
      [e["op"] for e in r4["edits"]] == ["enclose", "slide"] and r4["after"] == 0 and any("walled in" in t for t in r4["moved"]), r4)
if len(r4["edits"]) == 2:
    path4, notes4, _ = edit.apply("file:" + path3, r4["edits"])
    v4 = r4["edits"][1]["by"]
    room4 = walls.room(edit._grids(edit._read(path4).getroot())[0], (8 + v4[0], 1, 2 + v4[2]))
    check("it is a closed room of 4 cells with a door on the lower deck", len(room4["cells"]) == 4 and len(room4["doors"]) == 1, [len(room4["cells"]), room4["doors"], notes4])
# in a build: the painted ship built with --auto layout:sort (the layout is the root design's)
from generator import reproduce
check("the root of the painted ship is the ship", autosort.root_of(ED) == SRC, autosort.root_of(ED))
res = reproduce.build(ED, fidelity=1.0, auto=("layout:sort", "layout:cargo hold=any"), compare=False)
check("built, the move in its log", res["status"] == "built" and res.get("layout", {}).get("after") == 0
      and any("moved from deck 2 to deck 1" in line for _s, line in res["log"]), [res.get("status"), res.get("layout"), res.get("message")])
if res["status"] == "built":
    b = {tuple(x["min"]): x for x in edit.blocks("file:" + res["bp"])["grids"][0]["blocks"]}
    chest = next(k for k, x in b.items() if x["name"] == "Chest")
    check("the built ship has the closet on the lower deck, its zone carried", chest[1] == 1
          and any(tuple(c)[1] == 1 and tuple(c)[0] in (3, 4) for z in edit.zones_of(res["bp"]) for c in z["cells"]), chest)
res = reproduce.build(ED, fidelity=1.0, compare=False)
check("without the option the build leaves it where it is", res["status"] == "built" and "layout" not in res
      and next(k for k, x in {tuple(x["min"]): x for x in edit.blocks("file:" + res["bp"])["grids"][0]["blocks"]}.items() if x["name"] == "Chest")[1] == 5)
res = reproduce.build("file:" + path3, fidelity=1.0, auto=("layout:sort", "layout:cargo hold=any", "layout:no-enclose"), compare=False)
lw = [w for w in res.get("warnings") or [] if w.get("what") == "layout"]
check("a room left where it is: a build warning with its fixes (two knobs, a compartment)",
      res["status"] == "built" and len(lw) == 1 and [f["patch"] for f in lw[0]["fixes"]][:2] == [{"layout_allow": "galley=2"}, {"layout_allow": "galley=any"}]
      and lw[0]["fixes"][2]["patch"]["grow"]["zone"] == "galley" and lw[0]["fixes"][2]["patch"]["grow"]["floor"] == 4,
      [(w["text"][:60], [f["label"] for f in w["fixes"]]) for w in lw])
res = reproduce.build("file:" + path3, fidelity=1.0, auto=("layout:sort", "layout:cargo hold=any", "layout:no-enclose", "layout:galley=2"), compare=False)
check("built again with the knob: no layout warning", res["status"] == "built" and not [w for w in res.get("warnings") or [] if w.get("what") == "layout"])
print("FAILED: %s" % fails if fails else "all passed")
