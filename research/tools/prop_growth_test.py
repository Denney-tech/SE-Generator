"""Grow to fit in the source's proportions (the owner, 2026-11-17; plan Phase 4, the IV): --stretch ...:fit:prop grows
length and width alike, the width a cell each side at the best cut across, whichever lags the source's ratio.
Run from the repository's root: python research/tools/prop_growth_test.py"""
import sys

sys.path.insert(0, ".")
from generator import design as dm, reproduce  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))
    if not ok:
        fails.append(name)


check(":prop parsed, and only with :moulded:fit", reproduce.stretch_arg("4:4:moulded:fit:prop").get("prop") is True)
try:
    reproduce.stretch_arg("4:4:prop")
    check("refused without :moulded:fit", False)
except SystemExit:
    check("refused without :moulded:fit", True)
check("the III: 17 cells long, 9 wide, its width along x", reproduce.hull_dims(dm.cached("corpus:3360816659")[0])
      == (17.0, 9.0, "x+"), reproduce.hull_dims(dm.cached("corpus:3360816659")[0]))
r = reproduce.build("corpus:3360816659", auto=("crew:6:standard", "most"),
                    stretch=reproduce.stretch_arg("4:4:moulded:fit=1:prop"), stage_fidelity={"zoning": 0.9, "networks": 0.7})
note = r.get("stretch") or ""
print("  ", note[note.find("grown to fit"):][:300])
check("built, grown in proportion: a lengthened try, then a widened one (a cell each side)", r.get("status") == "built"
      and "grown to fit in the source's proportions" in note and "1 a side wider" in note, note[-300:])
check("the variant keeps what a variant must", (r.get("variant") or {}).get("ok") is True, r.get("variant"))
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
