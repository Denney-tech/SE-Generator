"""Hand-chosen stretch cuts (stretch.make's "axis" and "mirror"): the III stretched a cell across, along x. On its
mirrored axis the cut is made on both sides by default (the hull grows alike, the plane stays), on one with
mirror=one; along its length, as before. Run from the repository's root: python research/tools/stretch_axis_test.py"""
import sys

sys.path.insert(0, ".")
from generator import stretch  # noqa: E402
from generator.analyze.model import Model  # noqa: E402

SRC = "corpus:3360816659"
fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))
    if not ok:
        fails.append(name)


def span(path, k):
    vs = [c[k] for c in Model("file:" + path if not path.startswith(("file:", "corpus:")) else path).main.occ]
    return min(vs), max(vs)


x0 = span(SRC, 0)
try:                                                       # the plain stretch across the III: no cut keeps it whole
    stretch.make(SRC, {"at": "auto", "by": 1, "axis": "x+"})     # (its flank pistons move out with what they carry; the
    check("across, plain: refused on the III (nothing repairs the gaps)", False)   # gaps they leave aren't repaired)
except ValueError:
    check("across, plain: refused on the III (nothing repairs the gaps)", True)
out, note = stretch.make(SRC, {"at": "3", "by": 1, "moulded": True, "axis": "x+"})
check("across, on the mirrored axis: both sides grow a cell", span(out, 0) == (x0[0] - 1, x0[1] + 1), (x0, span(out, 0)))
check("the note says so, along x", "mirrored across the x plane" in note and "along x+" in note, note)
out, note = stretch.make(SRC, {"at": "3", "by": 1, "moulded": True, "axis": "x+", "mirror": "one"})
check("mirror=one: this side only", span(out, 0) == (x0[0], x0[1] + 1), (x0, span(out, 0)))
out, note = stretch.make(SRC, {"at": "auto", "by": 1, "moulded": True, "axis": "x+"})
check("moulded across: blocks crossing the cut moved aside, both sides grow a cell", span(out, 0) == (x0[0] - 1, x0[1] + 1)
      and note.startswith("moulded"), (x0, span(out, 0), note[:200]))
import json  # noqa: E402
import os  # noqa: E402
side = json.load(open(os.path.join(os.path.dirname(out), "stretch.json"), encoding="utf-8"))
check("both cuts' parted lines are listed to rejoin at build", len(side.get("rejoin") or []) >= 2, side.get("rejoin"))
out, note = stretch.make(SRC, {"at": "3", "by": 1, "moulded": True, "axis": "x+"})
check("moulded at the outer station: the flank piston moved out with what it carries, both sides a cell",
      span(out, 0) == (x0[0] - 1, x0[1] + 1) and "station 3" in note and "station -3" in note
      and stretch._subgrid_clashes(out) <= stretch._subgrid_clashes(Model(SRC).path), note[:300])
z0 = span(SRC, 2)
out, note = stretch.make(SRC, {"at": "4", "by": 2, "moulded": True})
check("along the length, as before: longer by 2, no mirrored cut", z0[1] - z0[0] + 2 == span(out, 2)[1] - span(out, 2)[0]
      and "mirrored" not in note, (z0, span(out, 2), note))
for bad in ("w+", "x", "x*"):
    try:
        stretch.make(SRC, {"at": "auto", "by": 1, "axis": bad})
        check("axis %r refused" % bad, False)
    except ValueError:
        check("axis %r refused" % bad, True)
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
