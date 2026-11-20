"""The OFSV IV batch (the owner, 2026-11-18: "spec all of the todo items at once, and fix until they all pass";
research/ofsv-fleet-spec.md, "The IV batch"): one request from the III, every item's checks in one test.
Run from the repository's root: python research/tools/ofsv_iv_test.py [--show]
(--show puts the build on the shared viewer.)"""
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, ".")
from generator import reproduce  # noqa: E402
from generator.stages import upgrades  # noqa: E402

STRETCH = ("4:6:moulded:zone=production:bulge=1:bulgeh=1:cockpit=5:smooth=2"
           " | 9:9:moulded:zone=quarters+galley+mess hall:rooms=quarters:walls=across:interior=open:bulge=1:bulgeh=1:bulge=1@9..12:bulgeh=1@9..12:smooth=2")
III_SOLAR = 4                                             # the III's colourable solar panels

fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)[:600]))
    if not ok:
        fails.append(name)


REQ = dict(
    stretch=reproduce.stretch_arg(STRETCH),
    auto=("most", "sym:machinery=none", "relocate:beds",
          "replace:refineries=Refinery/LargeRefineryIndustrial",
          "replace:assemblers=Assembler/LargeAssemblerIndustrial")
    # round 9 (the owner, 2026-11-19): the solar panels "on the flanges and spread outward like wings as they increase"
    # (--sun-wings: a row at a time outward from the design's own flange rows, mirrored); the farms "on the side of the
    # hull or in the neck ... all facing outwards" (--sun-place neck first, then the sides; --sun-surfaces sides)
    + reproduce.sun_wings_arg(6, None, ["algae=sides", "oxygen=sides"], ["algae=neck+sides", "oxygen=neck+sides"])
    + upgrades.arg(["refineries=effectiveness+productivity", "assemblers=productivity+energy"]),
    targets={"farm plots": "+2", "irrigation": "+1", "algae farms": "=4", "oxygen farms": "=4",
             "solar panels": "=%d" % (2 * III_SOLAR), "food processors": "+1", "kitchens": "+1", "couches": "+2"},
    stage_fidelity={"placement": 0.8, "zoning": 0.9, "networks": 0.7}, check=True)
r = reproduce.build("corpus:3360816659", **REQ)
notes = [t for _, t in r.get("log") or []]
stretch_note = r.get("stretch") or ""
print("   ", r.get("status"), r.get("message") or "", r.get("bp") or "")
if r.get("bp"):                                           # every note beside the build, for the diagnosis
    import os
    with open(os.path.join(os.path.dirname(r["bp"]), "notes.txt"), "w", encoding="utf-8") as f_:
        f_.write("stretch: %s\n" % stretch_note)
        for t in notes:
            f_.write(t + "\n")
        f_.write("variant: %s\n" % (r.get("variant") or {}).get("lines"))

# 0. the build itself
check("built, the variant keeps what a variant must, check-bp clean", r.get("status") == "built"
      and (r.get("variant") or {}).get("ok") and (r.get("check") or {}).get("ok") is not False,
      [r.get("status"), r.get("message"), (r.get("variant") or {}).get("lines"), r.get("report")])
subs = [e.text or "" for e in ET.parse(r["bp"]).getroot().iter("SubtypeName")] if r.get("bp") else []
# 1. production
check("production: layout B, the refineries facing each other", any("the refineries facing each other" in t
                                                                     for t in notes))
check("production: the bridge, the walk beyond at both ends", any("a bridge, the walk beyond at both ends" in t
                                                                  for t in notes))
check("production: 8 modules at least", sum(1 for s in subs if "Module" in s) >= 8,
      sum(1 for s in subs if "Module" in s))
check("production: 1 up + 1 down", "bulged +1 up and down" in stretch_note)
# 2. the cockpit
m = re.search(r"the cockpit's room widened from (\d+) to (\d+) cells", stretch_note)
check("the cockpit 5 cells wide inside", bool(m) and int(m.group(2)) >= 5, stretch_note[-400:])
# 3. farms, 4. solar
for what, sub, n in (("algae farms", "LargeBlockAlgaeFarm", 4), ("oxygen farms", "LargeBlockOxygenFarm", 4),
                     ("solar panels", "SolarPanel", 2 * III_SOLAR)):
    got = sum(1 for s in subs if sub in s)
    check("%s: %d at least" % (what, n), got >= n, got)
# 5. the rooms
for what, zone in (("beds", "quarters"), ("food processors", "galley"), ("kitchens", "galley"),
                   ("couches", "mess hall")):
    check("%s in the %s" % (what, zone), any(t.startswith("furnished") and what in t and "(%s)" % zone in t
                                              for t in notes), [t for t in notes if what in t][:3])
check("the old beds relocated", any(t.startswith("relocated") and "beds" in t for t in notes))
check("the mess hall laid out with a table", any(t.startswith("the mess hall laid out") and not
                                                 t.split("laid out")[1].count(": 0 tables") for t in notes),
      [t for t in notes if "mess hall" in t][:2])
mw = next((re.search(r"(\d+) desks? against the hull's wall, (\d+) windows?", t) for t in notes
           if t.startswith("the mess hall laid out")), None)
check("the mess hall's desks at windows", bool(mw) and int(mw.group(1)) >= 1 and int(mw.group(2)) >= 1,
      [t for t in notes if t.startswith("the mess hall laid out")][:1])
check("living section 1 up + 1 down", "quarters+galley+mess hall section bulged +1 up and down" in stretch_note)
check("the mess hall's windows flat panes, no corner faces (the owner, 2026-11-19)",
      any(s in ("Window1x1Flat", "Window1x1FlatInv") for s in subs) and "Window1x1Face" not in subs,
      sorted({s for s in subs if "Window" in s}))
check("the helm row widened in helm pieces (the owner, 2026-11-19)", "the helm row went on in" in stretch_note
      and "LargeBlockModularBridgeFloor" in subs, stretch_note[-300:])


def clear_thrusters(src):
    """(direction, min) of each main-grid thruster whose flame (adjust.FLAME cells) is clear."""
    import numpy as np
    from generator.analyze.model import DIRS, Model
    from generator.stages.adjust import FLAME
    g = Model(src).main
    out = []
    for b in g.blocks:
        if b.type != "Thrust":
            continue
        fv = np.rint(b.R @ np.array(DIRS["Forward"], float)).astype(int)
        cs = {tuple(int(v) for v in c) for c in b.cells()}
        if all(tuple(int(v) for v in np.array(c) + fv * k) not in g.occ or tuple(int(v) for v in np.array(c) + fv * k)
               in cs for c in cs for k in range(1, FLAME + 1)):
            out.append(b.fwd)
    return sorted(out)


if r.get("bp"):
    # the nose (the owner, 2026-11-19: "oddly placed full-size blocks in front of the cockpit"): ahead of every helm-row
    # piece (the helm, its straight canopy pieces) the nose's own 1:2 tip, no plain cube
    import numpy as np
    from generator.analyze.model import DIRS, Model
    g_ = Model("file:" + r["bp"]).main
    ahead = []
    for b_ in g_.blocks:
        if b_.subtype in ("LargeBlockModularBridgeCockpit", "LargeBlockModularBridgeFloor"):
            fv = np.rint(b_.R @ np.array(DIRS["Forward"], float)).astype(int)
            n_ = tuple(int(v) for v in np.array(b_.cells()[0]) + fv)
            ahead.append(g_.occ[n_].subtype if n_ in g_.occ else None)
    check("the nose ahead of the helm row its 1:2 tips, no cubes (smooth)", ahead and all(
        a_ == "LargeBlockArmorSlope2Tip" for a_ in ahead), ahead)
    # item 6 (the Lormar's 1:2 practice, smooth growth): the skin's seams (seams.py), the III's own 19 among them
    # (2026-11-19: 129 before the hull's edge moved out with its side; 74 before round 9; round 9: 102, the stern's
    # growth adding its own (its corners and its roof edge past the living section's roof chamfer, z 7..11), and the
    # farms off the production roof leaving its plating armour where their ducts were, 11 of the III's own seams no
    # longer hidden). Fore of the living section's end (z 6 and below): 51, the production roof's 11 among them
    from generator import seams
    sm_ = seams.seams(g_)
    check("the grown skin's seams: 102 at most (the III's own 19 among them)", len(sm_) <= 102, len(sm_))
    check("the seams fore of the stern's growth: 51 at most", sum(1 for c_, _, _ in sm_ if c_[2] <= 6) <= 51,
          sum(1 for c_, _, _ in sm_ if c_[2] <= 6))
    # round 9 (the owner, 2026-11-19): stations 9-12 grown, a station range (bulge=1@9..12, bulgeh=1@9..12), the
    # angled corners pushed out; the stern's thrusters, lights and cameras moved out with the skin
    check("round 9: stations 9-12 grown +1 a side and +1 up and down", re.search(
        r"the stations 9\.\.\d+ section bulged \+1 a side", stretch_note) is not None and re.search(
        r"the stations 9\.\.\d+ section bulged \+1 up and down", stretch_note) is not None, stretch_note[-500:])
    g0_ = Model("corpus:3360816659").main
    def stern(g, k):                                      # (the stern's blocks of a type: their extent along x and y)
        cs = [c for b in g.blocks if b.type == k for c in b.cells() if c[2] >= 9]
        return (max(abs(int(c[0])) for c in cs), max(int(c[1]) for c in cs) - min(int(c[1]) for c in cs)) if cs else None
    t_old, t_new = stern(g0_, "Thrust"), stern(g_, "Thrust")
    check("round 9: the stern's thrusters moved out with the hull (wider and taller)", t_old and t_new and
          t_new[0] > t_old[0] and t_new[1] > t_old[1], (t_old, t_new))
    from generator.analyze import air as air_
    open_ = air_.envelope(g_)["open"]
    N6_ = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
    def outside(g, b):
        return any(tuple(int(v) + d[i] for i, v in enumerate(c)) in open_ for c in b.cells() for d in N6_)
    open0_ = air_.envelope(g0_)["open"]
    n_out0 = sum(1 for b in g0_.blocks if b.type in ("InteriorLight", "ReflectorLight", "CameraBlock") and
                 any(c[2] >= 9 for c in b.cells()) and any(tuple(int(v) + d[i] for i, v in enumerate(c)) in open0_
                                                          for c in b.cells() for d in N6_))
    n_out = sum(1 for b in g_.blocks if b.type in ("InteriorLight", "ReflectorLight", "CameraBlock") and
                any(c[2] >= 9 for c in b.cells()) and outside(g_, b))
    check("round 9: the stern's outside lights and cameras still outside (none buried)", n_out >= n_out0, (n_out0, n_out))
    import collections
    t0, t1 = collections.Counter(clear_thrusters("corpus:3360816659")), collections.Counter(
        clear_thrusters("file:" + r["bp"]))
    check("every thruster's flame as clear as the source's (the owner, 2026-11-19: the side thrusters)",
          all(t1[k] >= v for k, v in t0.items()), (dict(t0), dict(t1)))
if r.get("bp"):
    # round 9: the solar panels as wings outward from the flange rows (the III's own panels: x +-3..4, y +-2), a row at
    # a time, mirrored; the farms facing outward on the sides, the neck first (--sun-place; its sides passage walls
    # here, whose open face holds no sun block: the build warns, and they go on the sides)
    import numpy as np
    sol = [b_ for b_ in g_.blocks if b_.type == "SolarPanel"]
    wing = [b_ for b_ in sol if all(abs(int(c[0])) >= 5 for c in b_.cells())
            and any((int(c[0]) - np.sign(c[0]), int(c[1]), int(c[2])) in g_.occ and
                    g_.occ[(int(c[0]) - np.sign(c[0]), int(c[1]), int(c[2]))].type == "SolarPanel" for c in b_.cells())]
    check("round 9: the added solar panels wings beside the flange rows, mirrored",
          len(wing) == len(sol) - III_SOLAR and len({(np.sign(b_.cells()[0][0]), np.sign(b_.cells()[0][1]))
                                                       for b_ in wing}) == 4, [(b_.min.tolist(), b_.fwd) for b_ in sol])
    farms = [b_ for b_ in g_.blocks if b_.subtype in ("LargeBlockAlgaeFarm", "LargeBlockOxygenFarm")]
    check("round 9: every farm on a side, facing outward", farms and all(
        b_.fwd in ("Left", "Right") and (b_.fwd == "Right") == (b_.cells()[0][0] > 0) for b_ in farms),
          [(b_.subtype, b_.min.tolist(), b_.fwd) for b_ in farms])
    check("round 9: the farms off the neck warned, naming --sun-place", sum(
        1 for t in notes if "as --sun-place asks first" in t) == 2, [t for t in notes if "sun-place" in t])
if r.get("bp") and "--quick" not in sys.argv:
    # round 9, item 3 (the owner, 2026-11-19: "increasing thruster count can reclaim old positions from growth movement
    # so long as they aren't in the way or sunk into hull"): the same request with more thrust forward; the rear bank's
    # new thrusters in its nozzle plane, among the places the stern's growth freed, every flame clear
    REQ2 = dict(REQ, targets=dict(REQ["targets"], **{"accel.forward": "x1.2"}))
    r2 = reproduce.build("corpus:3360816659", **REQ2)
    if r2.get("bp"):
        g2 = Model("file:" + r2["bp"]).main
        def rear(g):
            return {(tuple(int(v) for v in b.min), b.subtype) for b in g.blocks if b.type == "Thrust" and
                    b.fwd == "Backward" and b.cells()[0][2] >= 9}
        new_ = rear(g2) - rear(g_)
        face_ = {max(int(c[2]) for c in b.cells()) for b in g_.blocks if b.type == "Thrust" and b.fwd == "Backward"
                 and b.cells()[0][2] >= 9}
        check("round 9: more thrust forward: the rear bank's new thrusters in its nozzle plane, where the growth freed",
              new_ and all(max(int(c[2]) for c in g2.occ[mn].cells()) in face_
                           for mn, _ in new_) and all(mn not in {m for m, _ in rear(g_)} for mn, _ in new_),
              (sorted(new_), face_))
        t2 = collections.Counter(clear_thrusters("file:" + r2["bp"]))
        check("round 9: more thrust forward: every flame clear (none behind a thruster that moved out)",
              sum(t2.values()) >= sum(t1.values()) + len(new_), (dict(t1), dict(t2), len(new_)))
    else:
        check("round 9: more thrust forward: built", False, [r2.get("status"), r2.get("message")])
if "--show" in sys.argv and r.get("bp"):
    import os
    import subprocess
    subprocess.run([sys.executable, "-m", "generator", "shared", "show", "file:" + os.path.abspath(r["bp"])])
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
