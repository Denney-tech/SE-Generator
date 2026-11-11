"""A blueprint's survey (the owner, 2026-11-10: count the functional blocks and groups, categorised in a table after
every build, to judge whether the fill density makes sense at each scale).

survey(paths) reads one or more blueprints and returns markdown: a summary of the categories side by side, then
each category's block types with their counts, then the terminal groups. Functional blocks are everything that
isn't a plain CubeBlock; CubeBlocks are split into armour, windows, cargo props (shelves, freight, barrels, bins)
and other decor, so the storage picture is complete. With two blueprints the last column is their ratio (a 1:4 hull
holds eight times the 1:8's volume, so its fill keeps pace near 8x).
"""
import collections
import os
import xml.etree.ElementTree as ET

XSI = "{http://www.w3.org/2001/XMLSchema-instance}type"
CATEGORIES = [
    ("Cargo containers", {"CargoContainer"}),
    ("Power", {"Reactor", "BatteryBlock", "SolarPanel", "HydrogenEngine", "WindTurbine"}),
    ("Production", {"Refinery", "Assembler", "SurvivalKit", "UpgradeModule", "Drill", "ShipWelder",
                    "ShipGrinder", "Collector"}),
    ("Life support", {"AirVent", "OxygenGenerator", "OxygenFarm", "MedicalRoom", "CryoChamber"}),
    ("Gas tanks", {"OxygenTank", "HydrogenTank"}),
    ("Doors, gates and fields", {"Door", "AirtightHangarDoor", "AirtightSlideDoor", "AdvancedDoor"}),
    ("Docking", {"ShipConnector", "MergeBlock", "LandingGear", "MagneticPlate"}),
    ("Conveyors", {"Conveyor", "ConveyorConnector", "ConveyorSorter", "ConveyorTubeCurved"}),
    ("Automation and control", {"TimerBlock", "EventControllerBlock", "SensorBlock", "ButtonPanel",
                                "MyProgrammableBlock", "RemoteControl", "Projector", "TurretControlBlock",
                                "AiBlock", "PathRecorderBlock", "BasicMissionBlock", "FlightMovementBlock",
                                "DefensiveCombatBlock", "OffensiveCombatBlock"}),
    ("Seats, desks and beds", {"Cockpit"}),
    ("Lighting", {"InteriorLight", "ReflectorLight", "LightingBlock", "Searchlight"}),
    ("Displays, signs and comms", {"TextPanel", "LCDPanelsBlock", "Beacon", "RadioAntenna", "LaserAntenna",
                                   "Jukebox", "SoundBlock"}),
    ("Mechanical", {"ExtendedPistonBase", "PistonTop", "MotorStator", "MotorRotor", "MotorAdvancedStator",
                    "MotorAdvancedRotor", "MotorSuspension", "Wheel"}),
    ("Thrust and gyros", {"Thrust", "Gyro"}),
    ("Weapons and shields", {"LargeGatlingTurret", "LargeMissileTurret", "InteriorTurret", "SmallGatlingGun",
                             "SmallMissileLauncher", "SmallMissileLauncherReload", "Warhead", "Decoy"}),
]
CARGO_PROPS = ("Shelf", "Freight", "Barrel", "StorageBin", "Crate")
STRUCTURE = ["Armour", "Windows", "Cargo props (decorative)", "Other decor and structure"]


def read(path):
    """{(category, type/subtype): count}, [group names], total blocks, grids."""
    counts = collections.Counter()
    groups, grids, total = [], 0, 0
    by_type = {t: c for c, ts in CATEGORIES for t in ts}
    for ev, e in ET.iterparse(path, events=("end",)):
        if e.tag == "CubeGrid":
            grids += 1
        elif e.tag == "MyObjectBuilder_BlockGroup":
            groups.append((e.findtext("Name") or "", len(e.find("Blocks") or [])))
            e.clear()
        elif e.tag == "MyObjectBuilder_CubeBlock":
            t = e.get(XSI, "MyObjectBuilder_CubeBlock").replace("MyObjectBuilder_", "")
            sub = e.findtext("SubtypeName") or ""
            total += 1
            if t == "CubeBlock" or (t == "TerminalBlock" and any(k in sub for k in CARGO_PROPS)):
                if any(k in sub for k in CARGO_PROPS):
                    cat = "Cargo props (decorative)"
                elif "Window" in sub:
                    cat = "Windows"
                elif "Armor" in sub or "AQD_" in sub:
                    cat = "Armour"
                else:
                    cat = "Other decor and structure"
            else:
                cat = by_type.get(t, "Other functional")
            counts[(cat, "%s/%s" % (t, sub))] += 1
            e.clear()
    return counts, groups, total, grids


def _name(path):
    d = os.path.basename(os.path.dirname(os.path.abspath(path)))
    return d or os.path.basename(path)


def survey(paths, names=None):
    names = names or [_name(p) for p in paths]
    data = [read(p) for p in paths]
    cats = [c for c, _ in CATEGORIES] + ["Other functional"] + STRUCTURE
    ratio = len(paths) == 2
    out = ["# Block survey", ""]
    out.append("| | " + " | ".join(names) + (" | ratio |" if ratio else " |"))
    out.append("|---|" + "---:|" * (len(names) + (1 if ratio else 0)))

    def row(label, vals):
        r = "| %s | " % label + " | ".join("{:,}".format(v) for v in vals)
        if ratio:
            r += " | " + ("%.1fx" % (vals[1] / vals[0]) if vals[0] else "-")
        return r + " |"
    out.append(row("**All blocks**", [d[2] for d in data]))
    out.append(row("Grids", [d[3] for d in data]))
    func = [sum(n for (c, _), n in d[0].items() if c not in STRUCTURE) for d in data]
    out.append(row("**Functional blocks**", func))
    for c in cats:
        vals = [sum(n for (cc, _), n in d[0].items() if cc == c) for d in data]
        if any(vals):
            out.append(row(("*%s*" if c in STRUCTURE else "%s") % c, vals))
    out.append(row("Terminal groups", [len(d[1]) for d in data]))
    for c in cats:
        keys = sorted({k for d in data for (cc, k) in d[0] if cc == c},
                      key=lambda k: -max(d[0].get((c, k), 0) for d in data))
        if not keys or c in ("Armour", "Other decor and structure"):
            continue
        out += ["", "## " + c, "", "| Block | " + " | ".join(names) + (" | ratio |" if ratio else " |"),
                "|---|" + "---:|" * (len(names) + (1 if ratio else 0))]
        for k in keys:
            out.append(row("`%s`" % k, [d[0].get((c, k), 0) for d in data]))
    out += ["", "## Terminal groups", ""]
    for name, d in zip(names, data):
        kinds = collections.Counter()
        for g, n in d[1]:
            base = " ".join(w for w in g.split() if not w.isdigit() and w not in ("+X", "-X", "+Z", "-Z"))
            kinds[base] += 1
        out.append("**%s**: %d groups%s" % (name, len(d[1]), (": " + ", ".join(
            "%s (%d)" % (k, n) for k, n in kinds.most_common(12))) if kinds else ""))
        out.append("")
    return "\n".join(out)


def main(argv):
    import argparse
    from . import blueprint
    ap = argparse.ArgumentParser(prog="python -m generator survey")
    ap.add_argument("sources", nargs="+", help="blueprints: paths, local:<name> or other sources blueprint.find takes")
    ap.add_argument("--out", help="write the markdown here too")
    a = ap.parse_args(argv)
    paths = [blueprint.find(s) if ":" in s and not os.path.exists(s) else s for s in a.sources]
    md = survey(paths, [s.split(":", 1)[1] if s.startswith("local:") else _name(p) for s, p in zip(a.sources, paths)])
    print(md)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(md + "\n")


# ---- audits (the owner, 2026-11-10: measure every step of sketch 17) ------------------------------------------------
THIN_TYPES = {"Door", "AirtightHangarDoor", "AirtightSlideDoor", "AdvancedDoor", "Ladder2", "Passage", "InteriorLight",
              "TextPanel", "LCDPanelsBlock", "ButtonPanel", "SensorBlock", "ReflectorLight"}
THIN_SUBS = ("Catwalk", "Railing", "Stair", "Ramp", "Sign", "HalfArmor", "HalfSlope", "Panel", "Rail")
DENSE_OK = {"TimerBlock", "EventControllerBlock"}                  # the owner's exception: dense packs, some visible
STOCK = {1.0: "full", 0.8: "half stocked", 0.3: "empty"}
STORAGE = {"LargeBlockSmallContainer", "LargeBlockLargeContainer", "LargeBlockLargeIndustrialContainer",
           "LargeBlockBulkContainerA", "LargeBlockBulkContainerB", "LargeBlockBulkContainerC"}


def _cells(b):
    import numpy as np
    from .lib import sebp
    try:
        from .sketch import _defs
        size = _defs(b["key"])["size"]
    except (SystemExit, KeyError, Exception):
        size = [1, 1, 1]
    ext = np.rint(np.abs(sebp.basis(b["fwd"], b["up"])) @ np.array(size, float)).astype(int)
    x0, y0, z0 = b["min"]
    return [(x0 + i, y0 + j, z0 + k) for i in range(ext[0]) for j in range(ext[1]) for k in range(ext[2])]


def audits(path, sections=None):
    """Markdown: the DLC audit (base-game blocks placed that have a DLC variant, variants.py), shelves by stock
    level, storage containers by section (cargo only in the drum), and reachability (functional blocks with no face
    on open space that a walk or a jetpack reaches; doors, ladders, catwalks and thin fittings count as open)."""
    import collections
    from . import blueprint, variants
    bp = blueprint.read(path)
    g0 = max(bp["grids"], key=lambda g: len(g["blocks"]))
    out = ["", "## Audits", ""]
    # DLC
    dl = collections.Counter(b["key"] for g in bp["grids"] for b in g["blocks"]
                             if b["key"] in variants.SWAP or b["key"] in variants.RESIZED)
    out.append("**DLC audit:** %s" % (", ".join("`%s` %d" % kv for kv in dl.most_common()) or
                                       "no base-game block with a DLC variant placed"))
    # shelves
    sh = collections.Counter(STOCK.get(round(b["build"], 2), "build %.2f" % b["build"])
                             for g in bp["grids"] for b in g["blocks"] if b["subtype"].startswith("StorageShelf"))
    if sh:
        tot = sum(sh.values())
        out.append("**Shelves by stock:** " + ", ".join("%s %d (%.0f%%)" % (k, n, 100.0 * n / tot)
                                                        for k, n in sh.most_common()))
    # storage by section
    if sections:
        import math
        st = collections.Counter()
        for b in g0["blocks"]:
            if b["subtype"] not in STORAGE:
                continue
            x, y, z = b["min"]
            r = math.hypot(x, z)
            name = next((s[0] for s in sections if s[1] <= y < s[2] and s[3] <= r < s[4]), "(none)")
            st[name] += 1
        out.append("**Storage by section:** " + ", ".join("%s %d" % kv for kv in st.most_common()))
    # reachability
    solid, owner = set(), {}
    for b in g0["blocks"]:
        thin = b["type"] in THIN_TYPES or (b["type"] == "CubeBlock" and any(k in b["subtype"] for k in THIN_SUBS))
        cs = _cells(b)
        b["_cells"] = cs
        if not thin:
            solid.update(cs)
    xs = [c[0] for c in solid]; ys = [c[1] for c in solid]; zs = [c[2] for c in solid]
    lo = (min(xs) - 1, min(ys) - 1, min(zs) - 1)
    hi = (max(xs) + 1, max(ys) + 1, max(zs) + 1)
    seen = set()
    open_ok = set()
    for start in [lo]:
        pass
    # components of open cells inside the box; the outside one and any of 27+ cells count as reachable space
    from collections import deque
    D6 = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))

    def inbox(c):
        return all(lo[i] <= c[i] <= hi[i] for i in range(3))
    # flood from the box's corner (outside), then from every open cell next to a functional block
    def flood(s):
        comp, q = {s}, deque([s])
        while q:
            c = q.popleft()
            for d in D6:
                n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                if n not in comp and n not in solid and inbox(n):
                    comp.add(n)
                    q.append(n)
        return comp
    outside = flood(lo)
    open_ok |= outside
    seen |= outside
    buried = collections.Counter()
    total = collections.Counter()
    for b in g0["blocks"]:
        if b["type"] in ("CubeBlock",) or b["type"] in THIN_TYPES:
            continue
        total[b["type"]] += 1
        faces = {(c[0] + d[0], c[1] + d[1], c[2] + d[2]) for c in b["_cells"] for d in D6} - set(b["_cells"])
        faces = {f for f in faces if f not in solid}
        ok = False
        for f in faces:
            if f in open_ok:
                ok = True
                break
            if f in seen:
                continue
            comp = flood(f)
            seen |= comp
            if len(comp) >= 27:
                open_ok |= comp
                ok = True
                break
        if not ok:
            buried[b["type"]] += 1
    out.append("**Reachability** (no face on open space a walk or a jetpack reaches): %s" % (
        ", ".join("%s %d of %d%s" % (t, n, total[t], " (dense-pack exception)" if t in DENSE_OK else "")
                  for t, n in buried.most_common()) or "every functional block faces open space"))
    return "\n".join(out)
