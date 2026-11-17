"""The complement's facility targets (reproduce.complement_targets, the owner's berthing tiers) and the berthing pass's
reading, on the OFSV III (a crew of 2, standard: 2 beds, 2 cryo pods, a bathroom, a medbay).
Run from the repository's root: python research/tools/complement_test.py"""
import sys

sys.path.insert(0, ".")
from generator import analyze, design as dm, reproduce  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))
    if not ok:
        fails.append(name)


d = dm.cached("corpus:3360816659")[0]


def t(*auto):
    return reproduce.complement_targets(d, auto)


r = analyze.analyse("corpus:3360816659")
comp = {h["subject"]: h["value"] for h in r["hypotheses"] if h["kind"] == "complement" and h.get("by") != "owner"}
check("the III reads a crew of 2, standard, no passengers",
      comp["crew"]["count"] == 2 and comp["crew"]["tier"] == "standard" and comp["passengers"]["tier"] == "none", comp)
check("a crew of 4, standard: a bed and a pod each, a galley", t("crew:4:standard")[0] ==
      {"beds": "=4", "cryo pods": "=4", "food processors": "=1"}, t("crew:4:standard"))
check("a crew of 1 in a cockpit: nothing to add", t("crew:1:cockpit only")[0] == {}, t("crew:1:cockpit only"))
lux, notes = t("passengers:4:luxury")
check("4 luxury passengers on top of the crew's: 6 beds, 4 en-suite bathrooms more, a lounge, a kitchen and dispenser "
      "(the medbay shared)", lux == {"beds": "=6", "bathrooms": "=5", "couches": "=1", "entertainment": "=1",
                                     "kitchens": "=1", "food dispensers": "=1"}, lux)
st, note = reproduce.with_cabins({"at": "4", "by": 4, "moulded": True, "zone": ["lounge"]}, ("passengers:4:luxury",))
check("their cabins: 4 cabin zones walled in a moulded stretch, the lounge left open",
      st["zone"] == ["lounge"] + ["cabin"] * 4 and st["enclose"] == ["cabin"] and st["rooms"] == "enclosed", [st, note])
check("without a moulded stretch the cabins are noted", "moulded stretch" in (reproduce.with_cabins(None, ("passengers:4:luxury",))[1] or ""))
cryo, _ = t("crew:3:standard", "passengers:6:cryo transport")
check("cryo transport: a pod each on top of the crew's, a toilet per 10 with the crew's per 4",
      cryo == {"beds": "=3", "cryo pods": "=9", "bathrooms": "=2", "food processors": "=1"}, cryo)
check("the request's own target wins", "beds" not in reproduce.complement_targets(d, ("crew:4:standard",),
                                                                                    {"beds": "+1"})[0])
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
