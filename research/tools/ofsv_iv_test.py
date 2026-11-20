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
           " | 9:9:moulded:zone=quarters+galley+mess hall:rooms=quarters:walls=across:interior=open:bulge=1:bulgeh=1:smooth=2")
III_SOLAR = 4                                             # the III's colourable solar panels

fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)[:600]))
    if not ok:
        fails.append(name)


r = reproduce.build(
    "corpus:3360816659", stretch=reproduce.stretch_arg(STRETCH),
    auto=("most", "sym:machinery=none", "relocate:beds",
          "replace:refineries=Refinery/LargeRefineryIndustrial",
          "replace:assemblers=Assembler/LargeAssemblerIndustrial")
    + upgrades.arg(["refineries=effectiveness+productivity", "assemblers=productivity+energy"]),
    targets={"farm plots": "+2", "irrigation": "+1", "algae farms": "=4", "oxygen farms": "=4",
             "solar panels": "=%d" % (2 * III_SOLAR), "food processors": "+1", "kitchens": "+1", "couches": "+2"},
    stage_fidelity={"placement": 0.8, "zoning": 0.9, "networks": 0.7}, check=True)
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
    # item 6 (the Lormar's 1:2 practice, smooth growth): the skin's seams (seams.py) no more than this build's 74, the
    # III's own 19 among them (2026-11-19: 129 before the hull's edge moved out with its side)
    from generator import seams
    n_seams = len(seams.seams(g_))
    check("the grown skin's seams: 74 at most (the III's own 19 among them)", n_seams <= 74, n_seams)
    import collections
    t0, t1 = collections.Counter(clear_thrusters("corpus:3360816659")), collections.Counter(
        clear_thrusters("file:" + r["bp"]))
    check("every thruster's flame as clear as the source's (the owner, 2026-11-19: the side thrusters)",
          all(t1[k] >= v for k, v in t0.items()), (dict(t0), dict(t1)))
if "--show" in sys.argv and r.get("bp"):
    import os
    import subprocess
    subprocess.run([sys.executable, "-m", "generator", "shared", "show", "file:" + os.path.abspath(r["bp"])])
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
