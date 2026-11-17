"""The design's mirroring as settings (corrections "mirror": {plane, on}): read by the mirroring pass (the owner's over
the pass's, completed with its plane in metres, the viewer's frame and the skin's score there), kept in the design's
plan, and taken by the generator's site (its left-right plane, pairs on or off), with --mirror over it for one build.
Works on a copy of the III (its own name, so its own corrections); they're removed at the end.
Run from the repository's root: python research/tools/mirror_settings_test.py WORKDIR"""
import os
import shutil
import sys

sys.path.insert(0, ".")
from generator import blueprint, corrections, design as design_mod  # noqa: E402
from generator.stages.adjust import Site  # noqa: E402

work = sys.argv[1]
os.makedirs(work, exist_ok=True)
copy_ = os.path.join(work, "bp.sbc")
shutil.copyfile(blueprint.find("corpus:3360816659").split("#")[0], copy_)
SRC = "file:" + copy_
fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))
    if not ok:
        fails.append(name)


def site_of(d, auto=()):
    placed = {}
    for a in d["anchors"]:
        placed.setdefault(a["stage"], []).append(a)
    return Site(d, placed, {"seed": 1, "placed": placed, "envelope": d.get("envelope"), "auto": auto}, lambda s: 1.0)


corrections.save(SRC, [])
try:
    d = design_mod.extract(SRC)[0]
    mir = d["plan"]["mirror"]
    lr = d["plan"]["frame"]["left_right_axis"]
    check("the plan has each axis's mirroring", set(mir) == {"x", "y", "z"}, mir)
    check("the III mirrors left-right, read by the pass (not the owner)", mir[lr]["on"] and not mir[lr]["owner"], mir[lr])
    s0 = site_of(d)
    p0 = s0.plane
    check("the site mirrors, at the frame's plane", s0.mirror_on, p0)
    corrections.put(SRC, {"kind": "mirror", "subject": lr, "value": {"plane": p0 + 1, "on": False}})
    d = design_mod.extract(SRC)[0]
    m = d["plan"]["mirror"][lr]
    check("the owner's setting wins: off, its plane", m["owner"] and m["on"] is False and m["plane"] == p0 + 1, m)
    hs = [h for h in (d.get("report") or {}).get("hypotheses") or []]
    s1 = site_of(d)
    check("the site follows it: no pairs, the owner's plane", s1.mirror_on is False and s1.plane == p0 + 1,
          (s1.mirror_on, s1.plane))
    s2 = site_of(d, ("mirror:%s=on@%s" % (lr, p0),))
    check("--mirror over it for one build: on, at the plane given", s2.mirror_on and s2.plane == p0, (s2.mirror_on, s2.plane))
    up_ax = "xyz".replace(lr, "")[0] if lr != "y" else "x"
    check("the analysis alone turns no other axis on", s0.extra_mirrors == [], s0.extra_mirrors)
    s3 = site_of(d, ("mirror:%s=on@0" % up_ax,))
    check("--mirror turns another axis on for one build", s3.extra_mirrors == [("xyz".index(up_ax), 0.0)], s3.extra_mirrors)
    corrections.put(SRC, {"kind": "mirror", "subject": up_ax, "value": {"plane": 0, "on": True}})
    d = design_mod.extract(SRC)[0]
    check("the owner's setting turns it on", site_of(d).extra_mirrors == [("xyz".index(up_ax), 0.0)], site_of(d).extra_mirrors)
    from generator.stages.furnish import _reflect_pose
    check("a pose reflected across y: up-facing becomes down-facing, along the ship unchanged",
          _reflect_pose("Up", "Forward", 1) == ("Down", "Forward"), _reflect_pose("Up", "Forward", 1))
    from generator import analyze
    rep = analyze.analyse(SRC)
    own = [h for h in rep["hypotheses"] if h["kind"] == "mirror" and h["subject"] == lr and h["by"] == "owner"]
    check("the report's owner hypothesis is completed (metres, the viewer's plane, the skin there)",
          own and own[0]["value"].get("view") and "skin" in own[0]["value"] and own[0]["value"]["plane"] == p0 + 1,
          own)
    passh = [h for h in rep["hypotheses"] if h["kind"] == "mirror" and h["subject"] == lr and h["by"] != "owner"]
    check("the pass's own reading is kept beside it, marked corrected", passh and passh[0].get("corrected"), passh)
finally:
    p = corrections.path(SRC)
    if os.path.exists(p):
        os.remove(p)
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
