"""The carrier makes room (plan Phase 3, the owner's decisions of 2026-11-17): the docked craft's ways out on the blocks'
shapes in the carrier's frame, what the carrier may give up, the craft leaving one after another, and a grown drone's
build at the carrier's swap and keep tiers. On the Stellar Horizon.
Run from the repository's root: python research/tools/clearance_test.py"""
import sys
import xml.etree.ElementTree as ET

import numpy as np

sys.path.insert(0, ".")
from generator import clearance, design as dm, reproduce  # noqa: E402
from generator.stages.skin import cells_of  # noqa: E402

SRC = "corpus:3607699942"
fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))
    if not ok:
        fails.append(name)


d, out_dir = dm.cached(SRC)
roots = reproduce.docked_roots(d)
sh = clearance.Shapes(d)
inc = {i for t in roots.values() for i in t}
carrier = [a for a in d["anchors"] if a["grid"] not in inc]
obs = clearance.obstacles(sh, carrier)
pts = {r: np.concatenate([sh.points(a) for a in d["anchors"] if a["grid"] in t]) for r, t in roots.items()}
clear = {r: sorted(sh.name(*k) for k, h in clearance.exits(P, obs).items() if not h) for r, P in pts.items()}
check("the ways out: drone 17 to port, craft 25 up through the hangar roof's Gates", clear[17] == ["left"]
      and clear[25] == ["up"], clear)
check("drone 15: none straight (the catwalks it rests against)", clear[15] == [], clear[15])
check("doors and Gates count as open", not any(a["key"].startswith(clearance.DOORS) for a, *_ in obs))

# what the carrier may give up
fid8, fid1 = clearance.fid_fn(0.8, {}), clearance.fid_fn(1.0, {})
rooms = clearance.room_cells(d, sh)
occ = {c for a in carrier if a["grid"] == sh.main for c in cells_of(a)}
cat = next(a for a in carrier if a["key"].endswith("/LargeSteelCatwalk"))
arm = next(a for a in carrier if a["key"].endswith("/LargeBlockArmorBlock"))
con = next(a for a in carrier if a["key"].startswith("ShipConnector/"))
check("a catwalk: given up at the swap tier, kept at keep", clearance.give_up(cat, fid8, rooms, occ)
      == "fitting" and clearance.give_up(cat, fid1, rooms, occ) is None)
check("armour and the dock's connector: never", clearance.give_up(arm, fid8, rooms, occ) is None
      and clearance.give_up(con, fid8, rooms, occ) is None)
check("a grid's own fidelity decides for its blocks", clearance.give_up(cat, clearance.fid_fn(1.0, {"grid:0": 0.8}),
                                                                        rooms, occ) == "fitting")


# leaving one after another: two craft in a bay open only at x+, the inner one waits for the outer one
def cube(x0):
    g = np.stack(np.meshgrid(*[np.linspace(0, 1, 11)] * 3, indexing="ij"), -1).reshape(-1, 3)
    return g + np.array([x0, 0, 0])


wall = [({"key": "CubeBlock/Wall%d" % i}, P, P.min(axis=0), P.max(axis=0)) for i, P in enumerate([
    cube(-2) * [1, 3, 3] - [0, 1, 1],                                   # behind
    np.concatenate([cube(x) for x in range(-1, 5)]) * [1, 0.05, 1] - [0, 0.6, 0],   # the bay's sides, floor, roof
    np.concatenate([cube(x) for x in range(-1, 5)]) * [1, 0.05, 1] + [0, 1.6, 0],
    np.concatenate([cube(x) for x in range(-1, 5)]) * [1, 1, 0.05] - [0, 0, 0.6],
    np.concatenate([cube(x) for x in range(-1, 5)]) * [1, 1, 0.05] + [0, 0, 1.6]])]
order, stuck, any_order, cl = clearance.leave_order({1: cube(0), 2: cube(2)}, wall)
check("a high-density bay: the outer craft leaves first, then the inner one", [r for r, _ in order] == [2, 1]
      and not stuck and any_order == {1: False, 2: True}, (order, stuck, any_order))

# a grown drone: double the forward thrust; the carrier at its swap tier gives up fittings, at keep it gives up none
src_bp = dm.source_blueprint(SRC, out_dir + "/source")
n0 = len(list(list(next(ET.parse(src_bp).getroot().iter("CubeGrids")))[0].find("CubeBlocks")))
got = {}
for f in (0.8, 1.0):
    r = reproduce.build(SRC, targets={"grid:17:accel.forward": "x2"}, auto=("most",), compare=False,
                        stage_fidelity={"grid:17:placement": 0.6, "grid:0": f})
    n = len(list(list(next(ET.parse(r["bp"]).getroot().iter("CubeGrids")))[0].find("CubeBlocks")))
    made = next((x for x in r.get("crafts") or [] if x.startswith("the carrier made room")), "")
    got[f] = (r.get("status"), n, made, next(x["built"] for x in r["targets"] if x["target"] == "grid:17:accel.forward"),
              [x for x in r["crafts"] if x.startswith("grid 17") and "way out" in x])
    print("  ", f, got[f])
check("at the swap tier: fittings given up, gone from the carrier, the drone's way out kept",
      got[0.8][0] == "built" and got[0.8][2] and got[0.8][1] < n0 and any("way out left" in x for x in got[0.8][4]), got[0.8])
check("at keep: nothing given up, the carrier whole, less thrust", got[1.0][0] == "built" and not got[1.0][2]
      and got[1.0][1] == n0 and got[1.0][3] < got[0.8][3], (got[1.0], n0))
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
