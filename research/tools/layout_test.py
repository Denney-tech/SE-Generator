"""Layout rules as knobs (generator/layout.py): made-up reports, then a two-deck Workshop ship with a zone painted
against its layout. python research/tools/layout_test.py [corpus id]   (run from the repository's root)"""
import sys
sys.path.insert(0, ".")
from generator import analyze, edit, layout

fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    if not ok:
        fails.append(name)


base = {"plan": {"decks": [{"deck": 1, "kinds": {"engineering": 2, "cargo hold": 1}},
                           {"deck": 2, "kinds": {"bridge": 1, "quarters": 2, "cargo hold": 1}}]}}
r = layout.rules(base)
check("rules read off the design", r["bridge"]["decks"] == [2] and r["cargo hold"]["decks"] == [1, 2] and r["engineering"]["from"] == "the design", r)
ship = {"plan": {"rooms": [{"id": "room 0", "kind": "quarters", "deck": 2}, {"id": "room 1", "kind": "quarters", "deck": 1},
                           {"id": "room 2", "kind": "lab", "deck": 1}],
                 "zones": [{"id": "bridge 2", "kind": "bridge", "deck": 1, "painted": True},
                           {"id": "cargo hold 1", "kind": "cargo hold", "deck": 1}]}}
w = layout.check(ship, r)
check("two against the layout: quarters on deck 1, the painted bridge on deck 1; a kind with no rule passes",
      [(x["kind"], x["deck"], x["painted"]) for x in w] == [("bridge", 1, True), ("quarters", 1, False)], [x["text"] for x in w])
check("each warning offers its knobs", w[0]["fixes"][0]["allow"] == "bridge=1" and w[0]["fixes"][1]["allow"] == "bridge=any")
w2 = layout.check(ship, layout.rules(base, ["bridge=1", "quarters=any"]))
check("the knobs allow them", w2 == [], w2)
check("a knob only widens a rule", layout.rules(base, ["bridge=1"])["bridge"]["decks"] == [1, 2]
      and layout.rules(base, ["bridge=1"])["bridge"]["from"] == "the design and your knob")

SRC = "corpus:" + (sys.argv[1] if len(sys.argv) > 1 else "3574379110")
rep = analyze.analyse(SRC, keep_overlay=True)
rl = layout.rules(rep)
print("the ship's rules:", {k: v["decks"] for k, v in rl.items()})
check("the ship as it is fits its own layout", layout.check(rep, rl) == [], layout.check(rep, rl))
decks = {d["deck"] for d in rep["plan"]["decks"]}
kind = next((k for k, v in rl.items() if len(v["decks"]) == 1 and len(decks) > 1), None)
check("a kind kept to one deck of several", kind is not None, rl)
if kind:
    other = next(d for d in sorted(decks) if d not in rl[kind]["decks"])
    S = edit.blocks(SRC)["grids"][0]["size"]
    room = next((x for x in rep["overlay"]["rooms"] if x.get("deck") == other and x.get("grid") is None and len(x["cells"]) >= 3), None)
    check("a room on the other deck to paint in", room is not None, [(x.get("deck"), len(x["cells"])) for x in rep["overlay"]["rooms"]][:12])
    if room:
        cells = [[int(round(v / S)) for v in c] for c in room["cells"][:6]]
        path, notes, _ = edit.apply(SRC, [{"op": "zone", "grid": 0, "cells": cells, "label": kind}])
        rep2 = analyze.analyse("file:" + path)
        w = layout.check(rep2, rl)
        check("painted %s on deck %d: the warning, with the painted area named" % (kind, other),
              any(x["kind"] == kind and x["deck"] == other and x["painted"] for x in w), [x["text"] for x in w] or notes)
        check("the knob allows it", not [x for x in layout.check(rep2, layout.rules(rep, ["%s=%d" % (kind, other)])) if x["kind"] == kind])
print("FAILED: %s" % fails if fails else "all passed")
