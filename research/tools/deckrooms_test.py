"""The new deck's rooms (the owner, 2026-11-18, round 8; deckrooms.py, stages/mess.py): the III stretched with a
production room, a deck on top zoned quarters + galley + mess hall, the old beds relocated up into the quarters.
The room is nine stations long: at six, layout B's machines fill it and stand before the foot of every stair, so the
deck can't be reached, and the build's check says so (until 2026-12-23 it passed by a ladder with a panel over it).
Run from the repository's root: python research/tools/deckrooms_test.py"""
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, ".")
from generator import deckrooms, reproduce  # noqa: E402
from generator.stages import upgrades  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))
    if not ok:
        fails.append(name)


DECK = "4:%d:moulded:zone=production:bulge=1:decks=1:deckzones=quarters+galley+mess hall"
s = reproduce.stretch_arg(DECK % 9)
check("--stretch ...:deckzones=", s.get("deckzones") == ["quarters", "galley", "mess hall"], s)
try:
    reproduce.stretch_arg("4:6:moulded:zone=production:deckzones=quarters")
    check("deckzones without a deck refused", False)
except SystemExit:
    check("deckzones without a deck refused", True)
check("the zones' targets", deckrooms.adds(["galley", "mess hall"]) == {"food processors": "+1", "kitchens": "+1",
                                                                         "couches": "+2"})
REQ = dict(auto=("most", "sym:machinery=none", "relocate:beds", "replace:refineries=Refinery/LargeRefineryIndustrial",
                 "replace:assemblers=Assembler/LargeAssemblerIndustrial")
           + upgrades.arg(["refineries=effectiveness+productivity", "assemblers=productivity+energy"]),
           targets={"farm plots": "+2", "irrigation": "+1"},
           stage_fidelity={"placement": 0.8, "zoning": 0.9, "networks": 0.7}, check=True)
r = reproduce.build("corpus:3360816659", stretch=s, **REQ)
notes = [t for _, t in r.get("log") or []]
check("built, the variant keeps what a variant must, check-bp clean", r.get("status") == "built"
      and (r.get("variant") or {}).get("ok") and (r.get("check") or {}).get("ok") is not False,
      [r.get("status"), r.get("message"), (r.get("variant") or {}).get("lines")])
check("the deck zoned, the quarters walled with a door", "the deck zoned" in (r.get("stretch") or "")
      and "1 doors" in (r.get("stretch") or ""), r.get("stretch"))
check("the old beds relocated", any(t.startswith("relocated 2 beds") for t in notes), [t for t in notes if "reloc" in t])
for what, zone in (("beds", "quarters"), ("food processors", "galley"), ("kitchens", "galley"), ("couches", "mess hall")):
    check("%s in the %s" % (what, zone), any(t.startswith("furnished") and what in t and "(%s)" % zone in t
                                              for t in notes), [t for t in notes if what in t])
check("the mess hall laid out", any(t.startswith("the mess hall laid out") for t in notes))
subs = [e.text or "" for e in ET.parse(r["bp"]).getroot().iter("SubtypeName")]
check("each window desk has its window", subs.count("Window1x1Face") == subs.count("LargeBlockDesk"),
      (subs.count("Window1x1Face"), subs.count("LargeBlockDesk")))
check("tables are four corner desks", subs.count("LargeBlockDeskCorner") % 4 == 0, subs.count("LargeBlockDeskCorner"))
short = reproduce.build("corpus:3360816659", stretch=reproduce.stretch_arg(DECK % 6), **REQ)
check("a room too short for the machines and the way up is reported", short.get("status") == "built"
      and not (short.get("variant") or {}).get("ok"), (short.get("variant") or {}).get("lines"))
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
