"""The OFSV IV batch (the owner, 2026-11-18: "spec all of the todo items at once, and fix until they all pass";
research/ofsv-fleet-spec.md, "The IV batch"): one request from the III, every item's checks in one test.
Run from the repository's root: python research/tools/ofsv_iv_test.py [--show]
(--show puts the build on the shared viewer.)"""
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, ".")
from generator import reproduce  # noqa: E402
from generator.stages import production, upgrades  # noqa: E402
from generator import verify  # noqa: E402

STRETCH = ("4:6:moulded:zone=production:bulge=1:bulgeh=1:cockpit=5:smooth=2"
           " | 9:9:moulded:zone=quarters+galley+mess hall:rooms=quarters:walls=across:interior=open:bulge=1:bulgeh=1:bulge=1@9..12:smooth=2:fair:drop=Searchlight@top+bottom+sides"
           # round 17 (the owner, 2026-11-21): the cargo room as manual steps (research/tools/ofsv_iv_cargo_spec.py):
           # the containers once the hull is shaped (the build routes them), the aisle, tunnel and ladder on the built
           # ship (the source's machines under the neck move to the production room in the build)
           " | edits=research/specs/ofsv-iv-cargo-edits.json:after=decks"
           " | edits=research/specs/ofsv-iv-cargo-room-edits.json:after=build")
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
    # (round 14, the owner, 2026-11-20: "For the OFSV IV-VI, I would like to use Industrial conveyor pipes wherever the
    # armored and base conveyor junction are not needed": the reinforced tubes in the hull, the pipes inside and outside)
    + ("relocate:solar panels",)
    + reproduce.conveyor_pieces_arg(["hull=reinforced", "inside=industrial", "outside=industrial"])
    + reproduce.sun_wings_arg(6, None, ["algae=bottom", "oxygen=top"],
                              ["algae=neck", "oxygen=neck", "solar=flanges+not-neck"],
                              ["algae=out", "oxygen=out", "solar=along"], ["algae=take", "oxygen=take"])
    + upgrades.arg(["refineries=effectiveness+productivity", "assemblers=productivity+energy"])
    + reproduce.irrigation_arg("visible")                 # round 17: in the production room, the farm plots on it
    # round 17 (the owner): "The port side assembler should be at stations -7..-8, and the port side refinery should
    # be at station -10..-11"
    + production.rows_arg(["port.assembler=-8..-7", "port.refinery=-11..-10"]),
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
check("round 15: every block that needs the conveyors on the main network (the network check)",
      (r.get("networks") or {}).get("ok"), [(r.get("networks") or {}).get("cut_off"),
                                            [w.get("fixes") for w in r.get("warnings") or [] if w.get("what") == "conveyor networks"]])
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
    # (the owner, 2026-11-20: only the ones that show count: a piece facing a room's open air; one buried in a wall
    # cell, every face on a block, is in the hull as the roof's and keel's are)
    from generator.analyze import air as air11
    air11_ = air11.analyse(m_)
    room11 = {tuple(int(v) for v in c) for rr in air11_["rooms"] for c in rr}
    occ11 = {tuple(int(v) for v in c) for c in m_.main.occ}

    def shows(c):
        c = tuple(int(v) for v in c)
        return any(n in room11 and n not in occ11 for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1),
                                                            (0, 0, -1)) for n in [tuple(c[i] + d[i] for i in range(3))])
    inner_ = [(c, b_.subtype) for c, b_ in g_.occ.items() if int(c[2]) in NECK and 0 <= int(c[1]) <= 1
              and "Conveyor" in b_.subtype and tuple(int(v) for v in c) not in III_LINE and shows(c)]
    check("round 11: the neck's feeds in its hull (roof, keel, flanges): none showing in its rooms' rows (y 0..1) "
          "but the III's own line", not inner_, inner_)
    check("round 11: the feeds' junctions made reinforced conveyor tubes where they can", any(
        "--conveyor-pieces hull=reinforced" in t and " hull" in t.split("):", 1)[-1] for t in notes),
          [t for t in notes if "conveyor pieces" in t])
    # round 14 (the owner, 2026-11-20): conveyor pieces by where they run: "prefer armored conveyors when they run
    # through hull/armor unless it would cause an air leak regardless of orientation (then use junction ...)"; the
    # industrial pipes "useful as exposed conveyor blocks that run through open spaces in interiors or along the hull's
    # exterior", "not suitable for hull/skin/wall/floor/ceiling"
    from generator.analyze import air as air_
    from generator.analyze.model import defs as defs_
    air14 = air_.analyse(m_)
    room14 = {tuple(int(v) for v in c) for rr in air14["rooms"] for c in rr}
    pipes_ = [b_ for b_ in g_.blocks if "ConveyorPipe" in b_.subtype]
    check("round 14: industrial pipes where routes run inside or outside the hull", len(pipes_) >= 4 and any(
        "industrial" in t and " outside" in t.split("):", 1)[-1] for t in notes),
          (len(pipes_), [t for t in notes if "conveyor pieces" in t]))
    occ14 = {tuple(int(v) for v in c): b_ for c, b_ in g_.occ.items()}
    beside_air, loose_port = [], []
    for b_ in pipes_:
        c_ = tuple(int(v) for v in b_.cells()[0])
        for d_ in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            n_ = (c_[0] + d_[0], c_[1] + d_[1], c_[2] + d_[2])
            if n_ in room14 and n_ not in occ14:         # (open air: a cell holding another piece shows no face)
                beside_air.append((b_.subtype, c_, n_))
        joined_, loose_ = [], []
        for q in defs_()[b_.key].get("conveyor_ports") or []:
            v_ = tuple(int(x) for x in np.rint(b_.R @ np.array(DIRS[q["dir"]], float)))
            n_ = (c_[0] + v_[0], c_[1] + v_[1], c_[2] + v_[2])
            o_ = occ14.get(n_)
            if o_ is None or not any(
                    tuple(int(x) for x in np.rint(o_.R @ np.array(DIRS[q2["dir"]], float))) == (-v_[0], -v_[1], -v_[2])
                    for q2 in defs_()[o_.key].get("conveyor_ports") or []):
                loose_.append((b_.subtype, c_, v_))
            else:
                joined_.append(v_)
        # (a junction is the set's shape for ports on three axes: no straight, bend, T or cross takes them)
        axes_ = {tuple(abs(x) for x in v_) for v_ in joined_}
        if not ("Junction" in b_.subtype and len(axes_) == 3):
            loose_port.extend(loose_)
    check("round 14: no pipe bounds a room's air (never a wall, floor or ceiling)", not beside_air, beside_air)
    check("round 14: every pipe's ports joined (each one's shape for the ports it uses)", not loose_port, loose_port)
    check("round 14: the reinforced tubes still in the hull", sum(
        1 for b_ in g_.blocks if b_.subtype.startswith("ConveyorTubeDuct")) >= 20,
          collections.Counter(b_.subtype for b_ in g_.blocks if "Conveyor" in b_.subtype))
    check("round 11: no farm off the neck (no --sun-place warning)", not any(
        "as --sun-place asks first" in t for t in notes), [t for t in notes if "sun-place" in t])
    # round 17 (the owner, 2026-11-21): the production room's port pair, the side searchlights, the cargo room, the
    # irrigation (research/tools/ofsv_iv_cargo_spec.py writes the cargo room's manual step)
    from generator.analyze import walk as walk17, frame as frame17
    def zs17(b_):
        return sorted({int(c[2]) for c in b_.cells()})
    def xs17(b_):
        return sorted({int(c[0]) for c in b_.cells()})
    asm_p = [b_ for b_ in g_.blocks if b_.subtype == "LargeAssemblerIndustrial" and max(xs17(b_)) < 0]
    ref_p = [b_ for b_ in g_.blocks if b_.subtype == "LargeRefineryIndustrial" and max(xs17(b_)) < 0]
    check("round 17: the port assembler at stations -8..-7, the port refinery at -11..-10",
          len(asm_p) == 1 and zs17(asm_p[0]) == [-8, -7] and len(ref_p) == 1 and zs17(ref_p[0]) == [-11, -10],
          ([(b_.subtype, xs17(b_), zs17(b_)) for b_ in asm_p + ref_p]))
    mods_p = [b_ for b_ in g_.blocks if "Module" in b_.subtype and asm_p
              and set(zs17(b_)) <= set(zs17(asm_p[0])) and max(xs17(b_)) < 0
              and {int(c[1]) for c in b_.cells()} <= {-1, 0}]
    check("round 17: the port assembler's two modules outboard (buttock -3), none on buttock -1",
          len(mods_p) == 2 and all(xs17(b_) == [-3] for b_ in mods_p), [(b_.subtype, xs17(b_), zs17(b_)) for b_ in mods_p])
    check("round 17: no searchlight on the sides at station -12", not any(
        b_.type == "Searchlight" and -12 in zs17(b_) for b_ in g_.blocks),
          [(b_.subtype, b_.min.tolist()) for b_ in g_.blocks if b_.type == "Searchlight"])
    bulk_ = [b_ for b_ in g_.blocks if b_.subtype.startswith("LargeBlockBulkContainer")]
    check("round 17: no small cargo container, two bulk ones at stations 1..6, waterlines -3..-1, buttocks -3..-1 and "
          "1..3", not any(b_.subtype == "LargeBlockSmallContainer" for b_ in g_.blocks) and sorted(
              (xs17(b_), sorted({int(c[1]) for c in b_.cells()}), zs17(b_)) for b_ in bulk_) == [
              ([-3, -2, -1], [-3, -2, -1], list(range(1, 7))), ([1, 2, 3], [-3, -2, -1], list(range(1, 7)))],
          [(b_.subtype, xs17(b_), zs17(b_)) for b_ in bulk_])
    walk17_ = set(walk17.analyse(m_, frame17.analyse(m_), air14).get("_cells") or ())
    aisle_ = [(0, -2, z) for z in range(1, 7)]
    sealed_of = {}
    for rr, sl in zip(air14["rooms"], air14["sealed"]):
        for c in rr:
            sealed_of[tuple(int(v) for v in c)] = sl
    check("round 17: the cargo room's aisle (buttock 0, waterline -2) walked to and sealed", all(
        c in walk17_ and sealed_of.get(c) for c in aisle_), [(c, c in walk17_, sealed_of.get(c)) for c in aisle_])
    tunnel_ = [b_ for b_ in g_.blocks if b_.subtype.startswith("Corridor") and {int(c[1]) for c in b_.cells()} == {-2}]
    check("round 17: the tunnel through the neck in square corridor blocks (none round)", len(tunnel_) >= 8 and not any(
        b_.subtype.startswith("CorridorRound") for b_ in g_.blocks), [(b_.subtype, b_.min.tolist()) for b_ in tunnel_])
    irr_ = [b_ for b_ in g_.blocks if b_.subtype == "IrrigationSystem"]
    occ17 = {tuple(int(v) for v in c): b_ for c, b_ in g_.occ.items()}
    def shows17(b_):
        return any(n in room14 and n not in occ17 for c in b_.cells() for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0),
                   (0, -1, 0), (0, 0, 1), (0, 0, -1)) for n in [tuple(int(c[i]) + d[i] for i in range(3))])
    on_top = [occ17.get((int(c[0]), int(c[1]) + 1, int(c[2]))) for b_ in irr_ for c in b_.cells()]
    check("round 17: the irrigation in the production room, in view, the 2 farm plots directly on top of it",
          len(irr_) == 1 and max(zs17(irr_[0])) <= -6 and shows17(irr_[0])
          and len({id(x) for x in on_top if x is not None and x.subtype == "LargeBlockFarmPlot"}) == 2,
          ([(b_.min.tolist(), zs17(b_)) for b_ in irr_], [x.subtype if x is not None else None for x in on_top]))
    gone_ = [(3, 0, -13), (-3, 0, -13), (2, 0, 9), (-2, 0, 9), (0, 0, -14), (0, 0, -13)]
    stubs_ = []
    for c0 in gone_:
        for d_ in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1), (0, 0, 0)):
            b_ = occ17.get(tuple(c0[i] + d_[i] for i in range(3)))
            if b_ is None or b_.type not in ("Conveyor", "ConveyorConnector") or len(b_.cells()) != 1:
                continue
            c_ = tuple(int(v) for v in b_.cells()[0])
            joined_ = 0
            for q in defs_()[b_.key].get("conveyor_ports") or []:
                v_ = tuple(int(x) for x in np.rint(b_.R @ np.array(DIRS[q["dir"]], float)))
                o_ = occ17.get(tuple(c_[i] + v_[i] for i in range(3)))
                if o_ is not None and any(tuple(int(x) for x in np.rint(o_.R @ np.array(DIRS[q2["dir"]], float)))
                                          == tuple(-x for x in v_) for q2 in defs_()[o_.key].get("conveyor_ports") or []):
                    joined_ += 1
            if joined_ <= 1:
                stubs_.append((b_.subtype, c_))
    check("round 17: no conveyor branch left dead-ended where the small containers stood", not stubs_, stubs_)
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
    # (round 17: the side lights at station -12 too, behind their thrusters: 4)
    check("round 12: the fairing's note names the fittings taken out", "4 fittings taken out" in stretch_note,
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
if r.get("bp") and "--quick" not in sys.argv:
    # round 9, item 3 (the owner, 2026-11-19: "increasing thruster count can reclaim old positions from growth movement
    # so long as they aren't in the way or sunk into hull"), every flame clear. Round 13, thruster banks (the owner's
    # cards, 2026-11-20): the rear as 4 banks by type, mirrored; "add 6 ion thrusters so there's a 2x3 rect of ion
    # thrusters on each ion bank. add 4 h2 thrusters so that there's a 1x3 rect of h2 thruster banks just past the 2x3
    # ion thruster banks. Grow the hull if needed to keep the thrusters protected similarly to the OFSV III's original
    # configuration"; outboard
    REQ2 = dict(REQ, auto=REQ["auto"] + reproduce.bank_arg(["forward.ion:size=2x3:grow=out",
                                                            "forward.hydrogen:size=1x3:beside=ion@out",
                                                            "forward:cover:mirror=yes"]),
                targets=dict(REQ["targets"], **{"thrusters.forward.ion": "+6", "thrusters.forward.hydrogen": "+4"}))
    r2 = reproduce.build("corpus:3360816659", **REQ2)
    if r2.get("bp"):
        print("    built", r2["bp"])
        g2 = Model("file:" + r2["bp"]).main
        notes2 = [t for _, t in r2.get("log") or []]
        rear_ = [b for b in g2.blocks if b.type == "Thrust" and b.fwd == "Backward" and b.cells()[0][2] >= 9]
        ion_ = {tuple(int(v) for v in c) for b in rear_ if "Hydrogen" not in b.subtype for c in b.cells()}
        h2_ = {tuple(int(v) for v in c) for b in rear_ if "Hydrogen" in b.subtype for c in b.cells()}
        want_ion = {(sx * x, y, z) for sx in (1, -1) for x in (2, 3) for y in (-1, 0, 1) for z in (10, 11)}
        want_h2 = {(sx * 4, y, 10) for sx in (1, -1) for y in (-1, 0, 1)}
        check("round 13: a 2x3 ion bank a side (x 2..3, y -1..1, the nozzles at station 11 as before)",
              ion_ == want_ion, (sorted(ion_ - want_ion), sorted(want_ion - ion_)))
        check("round 13: a 1x3 hydrogen bank a side just past it (x 4, y -1..1, its own nozzle plane)",
              h2_ == want_h2, (sorted(h2_ - want_h2), sorted(want_h2 - h2_)))
        check("round 13: the rear's hydrogen thrusters keep their style", all(
            b.subtype == "LargeBlockSmallHydrogenThrustIndustrial" for b in rear_ if "Hydrogen" in b.subtype),
              sorted({b.subtype for b in rear_}))
        fl_ = set()
        for b in rear_:
            for c in b.cells():
                for k in (1, 2, 3):
                    n = (int(c[0]), int(c[1]), int(c[2]) + k)
                    if n not in {tuple(int(v) for v in cc) for cc in b.cells()}:
                        fl_.add(n)
        open_ = sorted({(c[0] + dx, c[1] + dy, c[2]) for c in (ion_ | h2_ | {f for f in fl_ if f[2] <= 11})
                        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))} - ion_ - h2_ - fl_ - set(
                            tuple(int(v) for v in c) for c in g2.occ))
        check("round 13: the banks set in the hull (no open cell beside a thruster or its flame up to the outer "
              "nozzle plane)", not open_, open_)
        check("round 13: the cover noted, its shroud faired into the hull's shapes (the owner: refine the shroud)",
              any("--bank forward:cover" in t and "faired into the hull's shapes" in t for t in notes2),
              [t for t in notes2 if "bank" in t])
        t2 = collections.Counter(clear_thrusters("file:" + r2["bp"]))
        check("round 9: more thrust forward: every flame clear", sum(t2.values()) >= sum(t1.values()) + 10,
              (dict(t1), dict(t2)))
        from generator.analyze import air as air2_, networks as nets2_
        m1_, m2_ = Model("file:" + r["bp"]), Model("file:" + r2["bp"])
        a1_, a2_ = air2_.analyse(m1_), air2_.analyse(m2_)
        check("round 13: the banks build: no block joins nothing", not verify.loose(r2["bp"]), verify.loose(r2["bp"])[:4])
        # (a room's air may lose cells only where a block stands in both builds: the floor's ducts, branched for the
        # new feeds, no longer pass the room's air)
        s1_ = {c for x, y in zip(a1_["rooms"], a1_["sealed"]) if y for c in x}
        s2_ = {c for x, y in zip(a2_["rooms"], a2_["sealed"]) if y for c in x}
        lost_ = [c for c in s1_ - s2_ if not (c in m1_.main.occ and c in m2_.main.occ)]
        check("round 13: the banks build: the rooms as sealed as the build without them (no air lost)",
              (sum(a2_["sealed"]), len(a2_["rooms"])) == (sum(a1_["sealed"]), len(a1_["rooms"])) and not lost_,
              (sum(a2_["sealed"]), len(a2_["rooms"]), sum(a1_["sealed"]), len(a1_["rooms"]), sorted(lost_)[:8]))
        check("round 13: the banks build: every thruster on a network as before (no network more)",
              len(nets2_.conveyors(m2_)["_nets"]) == len(nets2_.conveyors(m1_)["_nets"]),
              (len(nets2_.conveyors(m2_)["_nets"]), len(nets2_.conveyors(m1_)["_nets"])))
        # (the owner, 2026-11-20: the H2 thrusters' armoured conveyors "appear to be the same orientation instead of
        # mirrored ... Preference is armor facing out"): no conveyor piece at the stern turns its supports (a face
        # neither a port nor airtight) toward open space or a hull piece that doesn't cover it
        from generator.stages.routing import _seals_face
        from generator.analyze.model import defs as defs_
        from generator import blueprint as bp_
        env2_ = air2_.envelope(g2)
        opn2_, skin2_ = set(env2_["open"]), set(env2_["skin"])
        shows_ = []
        for b in g2.blocks:
            if b.key.split("/")[0] not in ("Conveyor", "ConveyorConnector") or len(b.cells()) != 1 or b.min[2] < 7:
                continue
            c = tuple(int(v) for v in b.min)
            R_ = bp_.block_basis(b.fwd, b.up)
            pts_ = {tuple(int(x) for x in np.rint(R_ @ np.array(DIRS[q["dir"]], float)))
                    for q in defs_()[b.key].get("conveyor_ports") or []}
            for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
                n = tuple(c[i] + d[i] for i in range(3))
                if d in pts_ or _seals_face(b.key, b.fwd, b.up, d):
                    continue
                nb = g2.occ.get(n)
                if (nb is None and n in opn2_) or (nb is not None and n in skin2_ and len(nb.cells()) == 1 and not
                                                    _seals_face(nb.key, nb.fwd, nb.up, tuple(-x for x in d))):
                    shows_.append((c, b.subtype, d))
        check("round 13: the stern's conveyor pieces face their armour out (no supports toward open space or an "
              "uncovering hull piece)", not shows_, shows_)
        print("    bank notes:", [t[:300] for t in notes2 if "bank" in t or "pushing forward" in t])
    else:
        check("round 13: the banks build", False, [r2.get("status"), r2.get("message")])
if r.get("bp") and "--quick" not in sys.argv:
    # round 14: the pipes need Heavy Industry; a DLC filter without it leaves the routing style's pieces and warns
    from generator import blockstyle as bs_
    REQ3 = dict(REQ, blocks=reproduce.blocks_arg(",".join(d["id"] for d in bs_.dlcs() if d["id"] != "HeavyIndustry")))
    REQ3["auto"] = tuple(x for x in REQ["auto"] if not x.startswith("replace:"))
    r3 = reproduce.build("corpus:3360816659", **REQ3)
    if r3.get("bp"):
        g3 = Model("file:" + r3["bp"]).main
        notes3 = [t for _, t in r3.get("log") or []]
        check("round 14: without Heavy Industry no pipe, and a warning naming it", not any(
            "ConveyorPipe" in b_.subtype for b_ in g3.blocks) and any(
            "industrial set needs HeavyIndustry" in t for t in notes3), [t for t in notes3 if "conveyor pieces" in t])
    else:
        check("round 14: the build without Heavy Industry", False, [r3.get("status"), r3.get("message")])

if "--show" in sys.argv and r.get("bp"):
    import os
    import subprocess
    subprocess.run([sys.executable, "-m", "generator", "shared", "show", "file:" + os.path.abspath(r["bp"])])
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
