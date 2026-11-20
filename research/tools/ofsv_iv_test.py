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
from generator import verify  # noqa: E402

STRETCH = ("4:6:moulded:zone=production:bulge=1:bulgeh=1:cockpit=5:smooth=2"
           " | 9:9:moulded:zone=quarters+galley+mess hall:rooms=quarters:walls=across:interior=open:bulge=1:bulgeh=1:bulge=1@9..12:smooth=2:fair:drop=Searchlight@top+bottom")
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
    # (the owner's second look: the farms "on the neck, pointing outward instead of hugging the hull, and moving the
    # solar panels to the fore and aft flanges"; the card: the neck's flanges, a row of 5 each, 10 of each kind)
    # (round 11, the owner's card, 2026-11-20: the 4 left over at station -5 "same y/x position and orientation as
    # their neighbors" (--sun-edges: over the production section's end chamfer); oxygen on top, algae underneath;
    # the feeds' junctions "as armored conveyor blocks where the network doesn't need the junction's ports")
    + ("relocate:solar panels", "conveyorpieces:reinforced")
    + reproduce.sun_wings_arg(6, None, ["algae=bottom", "oxygen=top"],
                              ["algae=neck", "oxygen=neck", "solar=flanges+not-neck"],
                              ["algae=out", "oxygen=out", "solar=along"], ["algae=take", "oxygen=take"])
    + upgrades.arg(["refineries=effectiveness+productivity", "assemblers=productivity+energy"]),
    targets={"farm plots": "+2", "irrigation": "+1", "algae farms": "=10", "oxygen farms": "=10",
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
    # round 9 (the owner, 2026-11-19): stations 9-12 grown a cell a side (bulge=1@9..12; the owner's second look:
    # "undo the stations 9-12 bulge, that overshot", then the card: width only, through the middle), so "the rear ion
    # thrusters move to the sides with the hydrogen thrusters"; lights and cameras moved out with the skin
    check("round 9: stations 9-12 grown +1 a side, not up and down", re.search(
        r"the stations 9\.\.\d+ section bulged \+1 a side", stretch_note) is not None and re.search(
        r"the stations 9\.\.\d+ section bulged \+1 up and down", stretch_note) is None, stretch_note[-500:])
    g0_ = Model("corpus:3360816659").main

    def rear_x(g, sub):                                   # (the rear bank's thrusters of a subtype: how far out)
        return sorted({abs(int(b.min[0])) for b in g.blocks if b.type == "Thrust" and b.fwd == "Backward"
                       and sub in b.subtype and b.cells()[0][2] >= 9})
    ion0, ion1 = rear_x(g0_, "Modular"), rear_x(g_, "Modular")
    h0, h1 = rear_x(g0_, "Hydrogen"), rear_x(g_, "Hydrogen")
    check("round 9: the rear ion and hydrogen thrusters moved out a cell together", ion1 == [x + 1 for x in ion0 if x]
          and h1 == [x + 1 for x in h0], (ion0, ion1, h0, h1))
    check("round 9: no block joins nothing (every one has a mounted face on a neighbour's)",
          not verify.loose(r["bp"]), verify.loose(r["bp"])[:4])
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
    # round 10 (the owner, 2026-11-19: the farms "on the neck, pointing outward instead of hugging the hull, and moving
    # the solar panels to the fore and aft flanges"; the card: the neck's flanges, 10 of each kind; "the farms placed on
    # the neck should be able to route a conveyor connection to the neck turrets, which shouldn't impede the interior")
    # The neck: 5 stations (z -5..-1, the fifth over the production section's end chamfer, round 11) on 4 flanges: 20
    # farms, mirrored both ways, oxygen on top and algae underneath, each fed onto the turrets' network through the
    # hull, no feed facing a room's air
    import numpy as np
    from generator.analyze import networks as nets_
    NECK = range(-5, 0)
    sol = [b_ for b_ in g_.blocks if b_.type == "SolarPanel"]
    def ext(b_, k):
        return max(c[k] for c in b_.cells()) - min(c[k] for c in b_.cells())
    check("round 10: the solar panels on the fore and aft flanges, lengthwise, none on the neck, mirrored",
          len(sol) == 2 * III_SOLAR and all(ext(b_, 2) > ext(b_, 0) and not any(int(c[2]) in NECK for c in b_.cells())
                                            for b_ in sol)
          and len({(np.sign(b_.cells()[0][0]), np.sign(b_.cells()[0][1])) for b_ in sol}) == 4,
          [(b_.min.tolist(), b_.fwd) for b_ in sol])
    farms = [b_ for b_ in g_.blocks if b_.subtype in ("LargeBlockAlgaeFarm", "LargeBlockOxygenFarm")]
    neck_f = [b_ for b_ in farms if all(int(c[2]) in NECK for c in b_.cells())]
    spots = {(int(np.sign(b_.cells()[0][0])), int(b_.cells()[0][1]), int(b_.cells()[0][2])) for b_ in neck_f}
    check("round 11: 20 farms on the neck's flanges, pointing out, every place filled both sides, top and bottom",
          len(neck_f) == 20 and all(ext(b_, 0) == 2 and abs(int(b_.cells()[0][1])) == 2 for b_ in neck_f)
          and spots == {(sx, sy, z) for sx in (1, -1) for sy in (2, -2) for z in NECK},
          [(b_.subtype, b_.min.tolist(), b_.fwd) for b_ in farms])
    check("round 11: oxygen farms on top, algae farms underneath", all(
        (b_.subtype == "LargeBlockOxygenFarm") == (b_.cells()[0][1] > 0) for b_ in neck_f),
          [(b_.subtype, b_.min.tolist()) for b_ in neck_f])
    m_ = Model("file:" + r["bp"])
    main_ = max(nets_.conveyors(m_)["_nets"], key=len)
    ids_ = {id(b_) for b_ in main_}
    turrets_ = [b_ for b_ in m_.main.blocks if "Turret" in b_.subtype and any(int(c[2]) in NECK for c in b_.cells())]
    check("round 10: every farm and the neck's turrets on one conveyor network", turrets_ and all(
        id(b_) in ids_ for b_ in [b_ for b_ in m_.main.blocks if b_.subtype in ("LargeBlockAlgaeFarm",
                                                                                 "LargeBlockOxygenFarm")] + turrets_),
          [(b_.subtype, b_.min.tolist()) for b_ in m_.main.blocks if ("Farm" in b_.subtype or "Turret" in b_.subtype)
           and id(b_) not in ids_])
    III_LINE = {(-1, 0, -3), (0, 0, -3), (1, 0, -3)}       # (the III's own conveyor line across the neck's rooms)
    inner_ = [(c, b_.subtype) for c, b_ in g_.occ.items() if int(c[2]) in NECK and 0 <= int(c[1]) <= 1
              and "Conveyor" in b_.subtype and tuple(int(v) for v in c) not in III_LINE]
    check("round 11: the neck's feeds in its hull (roof, keel, flanges): none in its rooms' rows (y 0..1) but the "
          "III's own line", not inner_, inner_)
    check("round 11: the feeds' junctions made reinforced conveyor tubes where they can", any(
        "conveyor junctions made reinforced conveyor tubes" in t for t in notes), [t for t in notes if "reinforced" in t])
    check("round 11: no farm off the neck (no --sun-place warning)", not any(
        "as --sun-place asks first" in t for t in notes), [t for t in notes if "sun-place" in t])
    # (the owner, 2026-11-20: "the top/bottom thrusters are sunk into the armor again"): every up and down thruster's
    # nozzle flush with the hull, nothing beside the cell its flame first meets, as on the III
    pits_ = []
    for b_ in g_.blocks:
        if b_.type != "Thrust":
            continue
        fv_ = np.rint(b_.R @ np.array(DIRS["Forward"], float)).astype(int)
        if not fv_[1] or fv_[0] or fv_[2]:
            continue
        noz_ = max((tuple(int(v) for v in c) for c in b_.cells()), key=lambda c: c[1] * fv_[1])
        f1_ = tuple(noz_[i] + fv_[i] for i in range(3))
        if any(tuple(f1_[i] + d[i] for i in range(3)) in g_.occ for d in ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1))):
            pits_.append((noz_, b_.subtype))
    check("round 11: no up or down thruster sunk in a pit (its flame's first cell open on every side)", not pits_, pits_)
    # (the owner, 2026-11-20: "remove the 2 search lights, and get the hull to smooth the area around them better";
    # the armour around the aft camera "use the 1:2 tips and orient like the armor around it"): drop=Searchlight@top+
    # bottom; every piece beside a fitting set in the skin posed like the piece beyond it along that line
    sl_ = [b_.min.tolist() for b_ in g_.blocks if b_.type == "Searchlight" and abs(int(b_.min[1])) >= 3]
    check("round 12: no searchlight on the top or bottom (drop=Searchlight@top+bottom)", not sl_, sl_)
    check("round 12: the fairing's note names the fittings taken out", "2 fittings taken out" in stretch_note,
          stretch_note[-300:])
    cam_ = [b_ for b_ in g_.blocks if b_.type == "CameraBlock" and b_.fwd == "Backward"]
    bad_ = []
    for b_ in cam_:
        c0 = tuple(int(v) for v in b_.min)
        for sx in (1, -1):
            a1, a2 = g_.occ.get((c0[0] + sx, c0[1], c0[2])), g_.occ.get((c0[0] + 2 * sx, c0[1], c0[2]))
            if a1 and a2 and (a1.subtype, a1.fwd, a1.up) != (a2.subtype, a2.fwd, a2.up):
                bad_.append((c0, sx, a1.subtype, a1.fwd, a1.up, a2.subtype, a2.fwd, a2.up))
    check("round 12: the aft camera's side pieces continue the run beyond them", cam_ and not bad_, bad_)
# (the owner, 2026-11-20: more thrust on the IV waits for thruster banks: "bank only", a later pass; the x1.2 build
# put its fifth thruster in the keel's tail tip. Run it again with --thrust once banks exist)
if r.get("bp") and "--quick" not in sys.argv and "--thrust" in sys.argv:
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
