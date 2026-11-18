"""The production room (the owner, 2026-11-18; stages/production.py): the III stretched 6 cells with a production zone,
bulged a cell each side, a deck on top, the old refineries and assemblers replaced by the industrial ones laid out as
the owner's layout B, the module mix on their free ports, 2 farm plots and an irrigation system in the room, guard rails
where the catwalks drop.
Run from the repository's root: python research/tools/production_test.py"""
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, ".")
from generator import reproduce  # noqa: E402
from generator.stages import upgrades  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))
    if not ok:
        fails.append(name)


r = reproduce.build("corpus:3360816659", stretch=reproduce.stretch_arg("4:6:moulded:zone=production:bulge=1:decks=1"),
                    auto=("most", "sym:machinery=none", "replace:refineries=Refinery/LargeRefineryIndustrial",
                          "replace:assemblers=Assembler/LargeAssemblerIndustrial")
                    + upgrades.arg(["refineries=effectiveness+productivity", "assemblers=productivity+energy"]),
                    targets={"farm plots": "+2", "irrigation": "+1"},
                    stage_fidelity={"placement": 0.8, "zoning": 0.9, "networks": 0.7}, check=True)
notes = [t for _, t in r.get("log") or []]
check("built, the variant keeps what a variant must, check-bp clean", r.get("status") == "built"
      and (r.get("variant") or {}).get("ok") and (r.get("check") or {}).get("ok") is not False,
      [r.get("status"), r.get("message"), (r.get("variant") or {}).get("lines")])
check("laid out as layout B", any("laid out (the owner's layout B): 2 refineries and 2 assemblers" in t for t in notes),
      [t for t in notes if "layout" in t])
subs = [e.text or "" for e in ET.parse(r["bp"]).getroot().iter("SubtypeName")]
check("only industrial production blocks: the old ones gone", subs.count("LargeRefineryIndustrial") == 2
      and subs.count("LargeAssemblerIndustrial") == 2 and "LargeRefinery" not in subs and "LargeAssembler" not in subs)
check("upgrade modules on their free ports", sum(1 for s in subs if s.startswith("Large") and "Module" in s) >= 3,
      [s for s in subs if s and "Module" in s])
check("2 farm plots and an irrigation system", subs.count("LargeBlockFarmPlot") >= 2
      and any("Irrigation" in s for s in subs), [s for s in subs if "Farm" in s or "Irrigation" in s])
rails = [t for t in notes if "edge railings where they drop" in t]
check("guard rails where the catwalks drop", rails and "0 catwalk pieces railed and 0 edge railings" not in rails[0]
      and subs.count("RailingStraight") >= 1, rails)
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
