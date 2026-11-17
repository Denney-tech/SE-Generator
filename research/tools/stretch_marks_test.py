"""Marks surviving a stretch (stretch._carry_marks): zones painted at each end of the III and a hand-placed block, the
painted copy stretched; the zone forward of the cut moves on by the stretch's length, the other stays, and both still
lie on open cells. Run from the repository's root: python research/tools/stretch_marks_test.py"""
import json
import os
import sys

sys.path.insert(0, ".")
from generator import edit, stretch  # noqa: E402
from generator.analyze import air  # noqa: E402
from generator.analyze.model import Model  # noqa: E402

SRC = "corpus:3360816659"
BY = 2
fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))
    if not ok:
        fails.append(name)


m = Model(SRC)
rooms = sorted({c for r in air.analyse(m)["rooms"] for c in r})
lo = min(rooms, key=lambda c: (c[2], c))                    # a room cell at each end of the ship's length (z)
hi = max(rooms, key=lambda c: (c[2], c))
gi = m.main.index
path, notes, _ = edit.apply(SRC, [{"op": "zone", "grid": gi, "cells": [list(lo)], "label": "lounge"},
                                  {"op": "zone", "grid": gi, "cells": [list(hi)], "label": "lab"}])
check("painted two zones", len(edit.zones_of(path)) == 2, notes)
out, note = stretch.make("file:" + path, {"at": "4", "by": BY, "moulded": True})
check("the note says the marks were carried", "marks carried through" in note, note)
d = os.path.dirname(out)
z = {x["label"]: [tuple(c) for c in x["cells"]] for x in json.load(open(os.path.join(d, "zones.json")))["zones"]}
moved = [lab for lab, cell in (("lounge", lo), ("lab", hi)) if z[lab][0] != cell]
check("exactly one zone moved on with the cut", len(moved) == 1, z)
lab = moved[0] if moved else "lounge"
was = lo if lab == "lounge" else hi
delta = [a - b for a, b in zip(z[lab][0], was)]
check("it moved by the stretch's length along one axis", sorted(abs(v) for v in delta) == [0, 0, BY], delta)
air2 = {c for r in air.analyse(Model("file:" + out))["rooms"] for c in r}
check("both zones still lie on open room cells", all(c in air2 for cs in z.values() for c in cs), z)
out2, note2 = stretch.make(SRC, {"at": "4", "by": BY, "moulded": True})
check("a stretch of the unpainted source carries none", "marks carried" not in note2
      and not os.path.exists(os.path.join(os.path.dirname(out2), "zones.json")), note2)
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
