"""Targets on the selected grid (plan Phase 3): a request's "grid:G:..." parts split by grid, a docked craft built on
its own and spliced back, kept clear of its carrier, and the grids that can't take targets yet. On the Stellar
Horizon (three docked craft: 15 with its sub-grid 16, 17, and 25 with 26 and 27).
Run from the repository's root: python research/tools/grid_targets_test.py"""
import os
import sys
import xml.etree.ElementTree as ET

import numpy as np

sys.path.insert(0, ".")
from generator import design as dm, engine, reproduce  # noqa: E402
from generator.stages import furnish  # noqa: E402
from generator.stages.adjust import _pose  # noqa: E402

SRC = "corpus:3607699942"
fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))
    if not ok:
        fails.append(name)


d, out_dir = dm.cached(SRC)
roots = reproduce.docked_roots(d)
check("the craft: 15 (with 16), 17, 25 (with 26, 27)", roots == {15: [15, 16], 17: [17], 25: [25, 26, 27]}, roots)

# the request split by grid
t, a, st, crafts, bad = reproduce.grid_split(
    d, {"grid:17:cargo": "+1", "grid:0:power": "x2", "beds": "+1"}, ("grid:15:crew:2:standard", "most"),
    {"grid:16:placement": 0.8, "grid:25": 1.0, "placement": 0.9, "grid:0:finish": 0.9})
check("the main grid's targets lose their prefix", t == {"power": "x2", "beds": "+1"} and a == ("most",), (t, a))
check("a craft named by a target or an entry is built on its own", sorted(crafts) == [15, 17], sorted(crafts))
check("its tree's stage keys go with it, numbered as its own build numbers its grids; the stage overrides too",
      crafts[15]["stages"] == {"grid:1:placement": 0.8, "placement": 0.9}, crafts[15]["stages"])
check("a craft named only at fidelity 1 stays with the carrier's build",
      st == {"grid:25": 1.0, "placement": 0.9, "grid:0:finish": 0.9}, st)
check("nothing refused", not bad, bad)
_, _, _, crafts2, _ = reproduce.grid_split(d, {}, (), {"grid:26:skin": 0.5})
check("a fidelity below 1 on a craft's sub-grid builds that craft", list(crafts2) == [25]
      and crafts2[25]["stages"] == {"grid:1:skin": 0.5}, crafts2)
bad = reproduce.grid_split(d, {"grid:16:cargo": "+1", "grid:99:cargo": "+1"})[4]
check("a joint's sub-grid and a grid the design hasn't: refused, said why",
      len(bad) == 2 and "joint" in bad[0] and "no grid 99" in bad[1], bad)
check("--crew grid:G=N[:TIER]", reproduce.complement_arg(["grid:15=2:cabins", "3"], None)
      == ("grid:15:crew:2:cabins", "crew:3:standard"), reproduce.complement_arg(["grid:15=2:cabins", "3"], None))

# a small grid's fallback blocks are small-grid ones (or none: the target says so)
check("a small craft's fallbacks: its own size", furnish._fallback("solar panels", "Small")
      == "SolarPanel/SmallBlockColorableSolarPanel" and furnish._fallback("farm plots", "Small") is None
      and furnish._fallback("beds", "Large") == furnish.FALLBACK_KEYS["beds"])

# the carrier kept clear: its blocks as boxes in its own frame (the Stellar Horizon sits turned in the world, where
# world-aligned boxes swell); nothing the drone's build adds reaches into one
from generator import clearance  # noqa: E402
reproduce.build(SRC, targets={"grid:17:accel.forward": "x1.3"}, auto=("most",), compare=False)   # (writes craft-17)
dg, _ = dm.cached("file:" + os.path.join(out_dir, "craft-17", "bp.sbc"))
sh = clearance.Shapes(d)
carrier = [x for x in d["anchors"] if x["grid"] != 17]
tight = [sh.box(x) for x in carrier]
poses = {g["index"]: _pose(g["xml"]) for g in d["grids"]}
loose = [reproduce._box(x, poses[x["grid"]]) for x in carrier]
vol = lambda bs: sum(float(np.prod(np.maximum(b[1] - b[0], 0))) for b in bs)   # noqa: E731
check("the keep-out's boxes in the carrier's frame: far tighter than world-aligned ones", vol(tight) < 0.5 * vol(loose),
      (round(vol(tight)), round(vol(loose))))
was = {(x["key"], tuple(x["min"])) for x in dg["anchors"]}
cp = {g["index"]: _pose(g["xml"]) for g in dg["grids"]}
placed, _, _ = engine.run(dg, 1.0, 1, {"placement": 0.8}, {"accel.forward": "x1.3"}, True, ("most",),
                          keep_out={"frame": sh.frame(), "boxes": tight})
new = [x for b in placed.values() for x in b if (x["key"], tuple(x["min"])) not in was]
into = [x for x in new for b in [sh.box(x, cp[x["grid"]])] for k in tight
        if (b[1] - 0.05 > k[0]).all() and (b[0] + 0.05 < k[1]).all()]
check("kept clear of the carrier: thrust added, none of it in the carrier's blocks", new and not into,
      (len(new), len(into)))
placed, _, ctx = engine.run(dg, 1.0, 1, {"placement": 0.8}, {"accel.forward": "x1.3"}, True, ("most",))
src_xml = open(dm.source_blueprint(SRC, os.path.join(out_dir, "source")), "rb").read()
spliced = list(next(ET.fromstring(reproduce.splice(src_xml, [17], engine.export(dg, placed, ctx.get("grid_xml"))))
                    .iter("CubeGrids")))
before = list(next(ET.fromstring(src_xml).iter("CubeGrids")))
check("the splice: the craft's build in its slot, every other grid as it was",
      len(spliced) == len(before) and len(list(spliced[17].find("CubeBlocks"))) == sum(len(b) for b in placed.values())
      and all(ET.tostring(spliced[i]) == ET.tostring(before[i]) for i in range(len(before)) if i != 17),
      (len(spliced), len(before)))

# a whole build: two craft built on their own and spliced back
r = reproduce.build(SRC, targets={"grid:25:accel.forward": "x1.2"}, auto=("most", "grid:17:crew:1:cryo"),
                    compare=False)
check("built", r.get("status") == "built", r.get("message") or r.get("report"))
if r.get("status") == "built":
    own = [x for x in r.get("crafts") or [] if "built on its own" in x]
    check("both craft built on their own, every craft's way out said", len(own) == 2 and "grid 17" in own[0]
          and "grid 25" in own[1] and sum("way out" in x for x in r["crafts"]) == 3, r.get("crafts"))
    rows = {x["target"]: x for x in r.get("targets") or []}
    check("their targets reported by grid", "grid:25:accel.forward" in rows and "grid:17:cryo pods" in rows, sorted(rows))
    out = list(next(ET.parse(r["bp"]).getroot().iter("CubeGrids")))
    src = list(next(ET.parse(dm.source_blueprint(SRC, os.path.join(out_dir, "source"))).getroot().iter("CubeGrids")))
    check("every grid in its place", [g.findtext("DisplayName") for g in out] == [g.findtext("DisplayName") for g in src])
    n = lambda g: len(list(g.find("CubeBlocks")))   # noqa: E731
    check("the carrier and the craft no target named: as they were",
          all(n(out[i]) == n(src[i]) for i in range(len(src)) if i not in (17, 25, 26, 27)))
    print("  ", "; ".join(r["crafts"]), "|", ", ".join("%s %s->%s" % (k, v["source"], v["built"]) for k, v in rows.items()))
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
