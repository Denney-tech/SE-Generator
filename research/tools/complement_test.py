"""The complement's facility targets (reproduce.complement_targets, the owner's berthing tiers) and the berthing pass's
reading, on the OFSV III (a crew of 2, standard: 2 beds, 2 cryo pods, a bathroom, a medbay).
Run from the repository's root: python research/tools/complement_test.py"""
import sys

sys.path.insert(0, ".")
from generator.analyze.passes import berthing  # noqa: E402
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
check("a crew of 4, standard: a bed and a pod each, a galley; the captain's cabin its own bathroom (its desk: the "
      "III's)", t("crew:4:standard")[0] == {"beds": "=4", "cryo pods": "=4", "bathrooms": "=2", "food processors": "=1"},
      t("crew:4:standard"))
check("the cabins by rank: crew 6, standard: a captain's and an officer's; the cabins tier: crew cabins too; the "
      "design's own cabins serve the captain first", berthing.cabin_zones(6) == ["captain cabin", "officer cabin"]
      and berthing.cabin_zones(8, "cabins") == ["captain cabin", "officer cabin"] + ["cabin"] * 6
      and berthing.cabin_zones(6, "standard", 1) == ["officer cabin"], berthing.cabin_zones(8, "cabins"))
check("an officer's cabin adds a desk and a bathroom, crew cabins a locker each", t("crew:8:cabins")[0].get("lockers")
      == "=6" and t("crew:6:standard")[0].get("desks") == "=2", [t("crew:8:cabins")[0], t("crew:6:standard")[0]])
check("a crew of 1 in a cockpit: nothing to add", t("crew:1:cockpit only")[0] == {}, t("crew:1:cockpit only"))
lux, notes = t("passengers:4:luxury")
check("4 luxury passengers on top of the crew's: 6 beds, 4 en-suite bathrooms more, a lounge, a kitchen and dispenser "
      "(the medbay shared)", lux == {"beds": "=6", "bathrooms": "=5", "couches": "=1", "entertainment": "=1",
                                     "kitchens": "=1", "food dispensers": "=1"}, lux)
st, note = reproduce.with_cabins({"at": "4", "by": 4, "moulded": True, "zone": ["lounge"]}, ("passengers:4:luxury",))
check("their cabins: 4 guest cabins walled in a moulded stretch, the lounge left open",
      st["zone"] == ["lounge"] + ["guest cabin"] * 4 and st["enclose"] == ["guest cabin"] and st["rooms"] == "enclosed",
      [st, note])
check("without a moulded stretch the cabins are noted", "moulded stretch" in (reproduce.with_cabins(None, ("passengers:4:luxury",))[1] or ""))
cryo, _ = t("crew:3:standard", "passengers:6:cryo transport")
check("cryo transport: a pod each on top of the crew's, a toilet per 10 with the crew's per 4",
      cryo == {"beds": "=3", "cryo pods": "=9", "bathrooms": "=3", "food processors": "=1"}, cryo)
check("the request's own target wins", "beds" not in reproduce.complement_targets(d, ("crew:4:standard",),
                                                                                    {"beds": "+1"})[0])
# a crew of 6 on the III, stretched to fit: the III's quarters serve the captain, so one officer's cabin is walled in,
# and it holds its kit: a bed, a desk and its own bathroom (the owner, 2026-11-17)
import os  # noqa: E402
import json  # noqa: E402
from generator import design as dm  # noqa: E402
from generator.stages import furnish  # noqa: E402
from generator.stages.skin import cells_of  # noqa: E402
r = reproduce.build("corpus:3360816659", auto=("crew:6:standard", "most"), compare=False,
                    stretch=reproduce.stretch_arg("4:4:moulded:fit"), stage_fidelity={"zoning": 0.9, "networks": 0.7})
src = json.load(open(os.path.join(os.path.dirname(r["bp"]), "source.json"), encoding="utf-8"))["from"]
ds, _ = dm.cached(src)
grown = furnish.grown_compartments(ds)
built, _ = dm.cached("file:" + r["bp"])
was = {(a["key"], tuple(a["min"])) for a in ds["anchors"]}
kit = {}
for a in built["anchors"]:
    if a["grid"] == 0 and (a["key"], tuple(a["min"])) not in was:
        z = {(grown.get(tuple(c)) or {}).get("zone") for c in cells_of(a)}
        if "officer cabin" in z:
            fam = next((t for t, _ in furnish.ZONE_KITS["officer cabin"] if furnish.counts_as(a, t)), a["key"])
            kit[fam] = kit.get(fam, 0) + 1
check("an officer's cabin walled in, holding its kit: a bed, a desk, its own bathroom",
      "officer cabin" in (r.get("complement") or "") and kit == {"beds": 1, "desks": 1, "bathrooms": 1},
      [r.get("complement"), kit])
# the crew's cryo pods in a cryo room of their own, their styles mixed (the owner, 2026-11-18)
check("a cryo room when the crew keeps more pods than the design has", reproduce.cryo_room(("crew:6:standard",), 2)
      == ["cryo room"] and reproduce.cryo_room(("crew:2:standard",), 2) == [], reproduce.cryo_room(("crew:6:standard",), 2))
mix = furnish.mix_cycle(("mix:cryo pods=CryoChamber/LargeBlockCryoChamber+CryoChamber/LargeBlockCryoRoom",), "cryo pods",
                        "CryoChamber/LargeBlockCryoRoom")
check("the mix knob deals the styles in turn", [next(mix) for _ in range(4)] == [
    "CryoChamber/LargeBlockCryoChamber", "CryoChamber/LargeBlockCryoRoom"] * 2)
r = reproduce.build("corpus:3360816659", auto=("crew:6:standard", "most",
                                               "mix:cryo pods=CryoChamber/LargeBlockCryoChamber+CryoChamber/LargeBlockCryoRoom"),
                    compare=False, stretch=reproduce.stretch_arg("4:4:moulded:fit"),
                    stage_fidelity={"zoning": 0.9, "networks": 0.7})
src = json.load(open(os.path.join(os.path.dirname(r["bp"]), "source.json"), encoding="utf-8"))["from"]
ds, _ = dm.cached(src)
grown = furnish.grown_compartments(ds)
built, _ = dm.cached("file:" + r["bp"])
was = {(a["key"], tuple(a["min"])) for a in ds["anchors"]}
pods = [a for a in built["anchors"] if a["grid"] == 0 and (a["key"], tuple(a["min"])) not in was
        and furnish.counts_as(a, "cryo pods")]
in_room = [a for a in pods if any((grown.get(tuple(c)) or {}).get("zone") == "cryo room" for c in cells_of(a))]
check("the new pods in the cryo room, both styles", pods and len(in_room) == len(pods)
      and len({a["key"] for a in pods}) == 2, [(a["key"], a["min"]) for a in pods])
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
