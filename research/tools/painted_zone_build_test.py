"""The generator acting on painted zones: the III stretched 4 cells (no zones), galley and farm painted on the new
section in that generation (build mode's zone op), and a build from the painted generation asked for a food
processor and a farm plot: both go into the painted farm (the owner, 2026-11-17: the food processor in the farm
plots' room when there's space). With the galley alone painted, the food processor goes there. Three builds.
Run from the repository's root: python research/tools/painted_zone_build_test.py"""
import os
import sys

sys.path.insert(0, ".")
from generator import edit, reproduce  # noqa: E402
from generator.analyze import air  # noqa: E402
from generator.analyze.model import Model  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))
    if not ok:
        fails.append(name)


def notes(res):
    return [w for s, w in res.get("log") or [] if s == "note"]


a = reproduce.build("corpus:3360816659", stretch={"at": "4", "by": 4, "moulded": True})
check("the stretched generation built", a.get("status") == "built", a.get("message"))
path_a = a.get("bp") or ""
check("its blueprint is there", os.path.exists(path_a), sorted(a))
m = Model("file:" + path_a)
cells = sorted({c for r in air.analyse(m)["rooms"] for c in r})
galley = [list(c) for c in cells if c[2] in (2, 3)]        # the new section (the stretch's stations at z 0..3)
farm = [list(c) for c in cells if c[2] in (0, 1)]
check("the new section has room cells to paint", galley and farm, (len(galley), len(farm)))
p, _, _ = edit.apply("file:" + path_a, [{"op": "zone", "grid": m.main.index, "cells": galley, "label": "galley"},
                                        {"op": "zone", "grid": m.main.index, "cells": farm, "label": "farm"}])
b = reproduce.build("file:" + p, targets={"food processors": "+1", "farm plots": "+1"},
                    stage_fidelity={"zoning": 0.9}, auto=("most",))
n = notes(b)
check("the build from the painted generation built", b.get("status") == "built", b.get("message"))
check("the food processor went into the painted farm, by the plot", any("furnished 1 food processors" in x
                                                                        and x.endswith("in farm") for x in n), n)
check("the farm plot went into the painted farm", any("furnished 1 farm plots" in x and x.endswith("in farm") for x in n), n)
p, _, _ = edit.apply("file:" + path_a, [{"op": "zone", "grid": m.main.index, "cells": galley, "label": "galley"}])
c = reproduce.build("file:" + p, targets={"food processors": "+1"}, stage_fidelity={"zoning": 0.9}, auto=("most",))
check("with no farm the food processor went into the painted galley", any(
    "furnished 1 food processors" in x and x.endswith("in galley") for x in notes(c)), notes(c))
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
