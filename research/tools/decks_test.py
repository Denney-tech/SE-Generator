"""Whole new decks (the owner's decisions, 2026-11-17; decks.py): a floor layer and a cell of room on top, under the
roof, the way up by stairs (or a ladder shaft), held to a stretch's terms. On the III and the III stretched.
Run from the repository's root: python research/tools/decks_test.py"""
import json
import os
import sys

sys.path.insert(0, ".")
from generator import decks, design as dm, reproduce, stretch  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))
    if not ok:
        fails.append(name)


check("--stretch ...:decks=N and --decks N", reproduce.stretch_arg("4:4:moulded:decks=1").get("decks") == 1
      and reproduce.with_decks(None, 2) == {"at": "auto", "by": 0, "moulded": True, "fit": 0, "decks": 2})
try:
    decks.deck("corpus:3360816659")
    check("the III as it is: no way up keeps it whole (its top deck is a one-cell corridor and its rooms)", False)
except ValueError as e:
    check("the III as it is: no way up keeps it whole (its top deck is a one-cell corridor and its rooms)",
          "no way up" in str(e), str(e)[:200])
p, _ = stretch.make("corpus:3360816659", {"at": "4", "by": 4, "moulded": True})
out, note = decks.deck("file:" + p)
print("  ", note[:220])
side = json.load(open(os.path.join(os.path.dirname(out), "stretch.json"), encoding="utf-8"))
before = reproduce.hull_height(dm.cached("file:" + p)[0])
after = reproduce.hull_height(dm.cached("file:" + out)[0])
check("stretched first: a deck on top, two cells taller, its floor listed as filler", after == before + 2
      and len(side["fill"]) > 20 and side.get("deck_rooms") in (0, 1), (before, after, len(side["fill"])))
check("the way up: stairs", "two stairs" in note, note)
r = reproduce.build("corpus:3360816659", stretch=reproduce.stretch_arg("4:4:moulded:decks=1"), check=True,
                    stage_fidelity={"networks": 0.7})
check("a build with a deck: built, the variant keeps what a variant must, check-bp clean", r.get("status") == "built"
      and (r.get("variant") or {}).get("ok") and (r.get("check") or {}).get("ok") is not False,
      [r.get("status"), r.get("message"), (r.get("variant") or {}).get("lines"), r.get("check")])
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
