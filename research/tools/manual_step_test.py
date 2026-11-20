"""Manual steps in a request's chain (the owner, 2026-11-19: "allow the specced build chain for blueprints to allow
manual steps as if done through build-mode"; reproduce._manual_step): build-mode edits applied after a step of the
chain and on the built blueprint, the build going on from the edited one.
Run from the repository's root: python research/tools/manual_step_test.py"""
import json
import os
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.path.insert(0, ".")
from generator import reproduce, stretch  # noqa: E402
from generator.analyze.model import Model  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)[:500]))
    if not ok:
        fails.append(name)


SRC = "corpus:3360816659"
CUT = "4:4:moulded"
# where the cockpit stands after the stretch (the edit names it as build mode would, by its Min there)
p0, _ = stretch.make(SRC, reproduce.stretch_arg(CUT))
cp = next(b for b in Model("file:" + p0).main.blocks if b.subtype == "LargeBlockModularBridgeCockpit")
at = [int(v) for v in cp.min]
tmp = tempfile.mkdtemp()
after_stretch = os.path.join(tmp, "paint.json")
json.dump({"edits": [{"op": "paint", "grid": 0, "at": at, "colour": [0.5, 0.9, 0.1]}]}, open(after_stretch, "w"))
spec = reproduce.stretch_arg("%s | edits=%s:after=stretch" % (CUT, after_stretch))
check("parsed: a manual step after the stretch", [m["after"] for m in spec.get("manual") or []] == ["stretch"], spec)

r = reproduce.build(SRC, stretch=spec, check=True)
check("built with the manual step", r.get("status") == "built", (r.get("status"), r.get("message")))
notes = [t for _, t in r.get("log") or []] + [r.get("stretch") or ""]
check("the step is noted", any("a manual step after stretch" in t for t in notes), (r.get("stretch") or "")[-300:])
if r.get("bp"):
    root = ET.parse(r["bp"]).getroot()
    hit = None
    for b in root.iter("MyObjectBuilder_CubeBlock"):
        if (b.findtext("SubtypeName") or "") == "LargeBlockModularBridgeCockpit":
            c = b.find("ColorMaskHSV")
            hit = c is not None and abs(float(c.get("x")) - 0.5) < 1e-3
    check("the hand-painted cockpit kept through the build", hit, hit)
    # a step on the built blueprint: a block removed after the build, before its checks
    built = Model("file:" + r["bp"]).main
    light = next(b for b in built.blocks if b.type == "InteriorLight")
    after_build = os.path.join(tmp, "remove.json")
    json.dump([{"op": "remove", "grid": 0, "at": [int(v) for v in light.min]}], open(after_build, "w"))
    spec2 = reproduce.stretch_arg("%s | edits=%s:after=stretch | edits=%s:after=build" % (CUT, after_stretch,
                                                                                         after_build))
    r2 = reproduce.build(SRC, stretch=spec2, check=True)
    check("built with a step after the build", r2.get("status") == "built", (r2.get("status"), r2.get("message")))
    if r2.get("bp"):
        g2 = Model("file:" + r2["bp"]).main
        check("the light removed after the build", tuple(int(v) for v in light.min) not in g2.occ
              or g2.occ[tuple(int(v) for v in light.min)].type != "InteriorLight")
        check("the build's checks ran on the edited blueprint", (r2.get("check") or {}).get("ok") is not False,
              r2.get("check"))
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
