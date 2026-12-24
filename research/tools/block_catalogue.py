"""The block catalogue: every block of the game (large and small grid) with its family, themes and
zones. A small-grid block goes on a large ship only on a rotor or hinge sub-grid with a small head (the
owner, 2026-09-28: the game's design, not cheating; never on pistons).

  python research/tools/block_catalogue.py [--check]     writes reference/block_catalogue.json and
      notes/block-catalogue.md; --check only says what would change. Run it from the repository's root.

From the installed game's own data (generator/blockdefs.py); the owner's choices (2026-09-28, round 2 of the in-game review):

- Zones: the III's 11 ship areas (zones.py) plus 16 room zones for areas the III does not have.
- Themes are block palettes: a zone carries themes, a block family carries themes, and a block may
  go where its themes meet a zone's (overlaps tie zones together: a desk is command and domestic,
  so it fits an office and quarters). A ship-wide style sits on top (the III house style: prefer
  the variant families the III uses).
- Excluded from the III series (catalogued for later series): ground-vehicle parts,
  station/economy/debug blocks and every Prototech block. Large block variants still need asking.
- Excluded everywhere: blocks of DLCs the owner does not own (Prosperity, Economy2).
"""

import json
import os
import re
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
REF = os.path.join(ROOT, "reference")
sys.path.insert(0, ROOT)
from generator import blockdefs  # noqa: E402

III_ZONES = ["bridge", "crew", "engineering", "stores", "airlock", "tail", "bow", "flange", "skin", "exterior",
             "interior"]
ROOM_ZONES = ["quarters", "office", "galley", "farm", "medbay", "lounge", "workshop", "armory", "cargo hold",
              "hangar", "lab", "comms", "reactor room", "maintenance", "transit", "hardpoint"]
ZONES = III_ZONES + ROOM_ZONES

THEME_ZONES = {
    "domestic": {"quarters", "lounge", "galley", "crew", "medbay"},
    "command": {"bridge", "office", "comms", "crew"},
    "industrial": {"engineering", "reactor room", "workshop", "cargo hold", "stores", "hangar", "maintenance"},
    "agricultural": {"farm", "galley"},
    "military": {"armory", "hardpoint"},
    "science": {"lab", "medbay"},
    "exterior": {"skin", "exterior", "flange", "hardpoint", "tail", "bow"},
    "structure": None,                      # anywhere its rule puts it
}
# free-space room themes (the owner's list): the room zone each one declares and its palette's themes
FREE_SPACE = {
    "stores": {"zone": "stores", "themes": ["industrial", "domestic"]},
    "lounge": {"zone": "lounge", "themes": ["domestic"]},
    "workshop": {"zone": "workshop", "themes": ["industrial"], "needs": "an assembler whose use side is reachable"},
    "engineering annex": {"zone": "engineering", "themes": ["industrial"]},
}

# ---------------------------------------------------------------------------- families
# (family, themes) by type; CubeBlock and a few types by subtype pattern (first match wins)
CUBE_FAMILIES = [
    ("heavy armour", r"Heavy", ["structure"]),
    ("armour panels", r"ArmorPanel", ["structure"]),
    ("light armour", r"Armor|^LargeHalfSlope|^LargeHalfArmor|ArmorCenter|ArmorCorner|ArmorInvCorner|ArmorSide", ["structure"]),
    ("windows", r"Window", ["structure"]),
    ("catwalks", r"Catwalk", ["structure"]),
    ("corridors and passages", r"Corridor|Passage", ["structure"]),
    ("stairs and ramps", r"Stairs|Ramp", ["structure"]),
    ("air ducts", r"AirDuct", ["structure"]),
    ("freight", r"Freight|Barrel", ["industrial"]),
    ("laboratory decor", r"Lab", ["science"]),
    ("command furniture", r"Desk|Console|Chair", ["command", "domestic"]),
    ("furniture", r"Bar|Couch|Table|Locker|Shelf|Kitchen|Bed|Toilet|Shower|Sink|Planter|Plant|Counter|Cabinet|"
                  r"Statue|Aquarium|Terrarium|Poster|Sign|Neon|Rug|Medical|Inset(?!Wall)", ["domestic"]),
    ("walls and pillars", r"Wall|Pillar|SciFi|Interior", ["structure"]),
    ("trusses, pipes and beams", r"Truss|Frame|Beam|Girder|Scaffold|Pipe", ["structure"]),
    ("floors and structural", r"Floor|Structural|Platform|Bridge|Grate|Ceiling|Deck|BlastDoor", ["structure"]),
    ("railings and trim", r".", ["structure"]),
]
TYPE_FAMILIES = {
    "CryoChamber": ("beds and cryo", ["domestic"]),
    "MedicalRoom": ("medical", ["science", "domestic"]),
    "Kitchen": ("kitchen", ["domestic", "agricultural"]),
    "VendingMachine": ("food dispensers", ["domestic"]),
    "Jukebox": ("entertainment", ["domestic"]),
    "Planter": ("planters", ["domestic", "agricultural"]),
    "InteriorLight": ("interior lights and inset decor", ["domestic", "command", "industrial"]),
    "EmissiveBlock": ("neon", ["domestic"]),
    "TextPanel": ("screens", ["command", "domestic"]),
    "LCDPanelsBlock": ("lab screens and billboards", ["science", "domestic"]),
    "SoundBlock": ("sound", ["command", "domestic"]),
    "ButtonPanel": ("button panels", ["command"]),
    "TerminalBlock": ("control and access panels", ["command", "industrial"]),
    "MyProgrammableBlock": ("programmable blocks", ["command", "industrial"]),
    "TimerBlock": ("automation", ["command"]),
    "EventControllerBlock": ("automation", ["command"]),
    "SensorBlock": ("automation", ["command", "structure"]),
    "Projector": ("projectors", ["command", "industrial"]),
    "RemoteControl": ("remote control", ["command"]),
    "BroadcastController": ("comms control", ["command"]),
    "TransponderBlock": ("comms control", ["command"]),
    "FlightMovementBlock": ("AI automation", ["command"]),
    "PathRecorderBlock": ("AI automation", ["command"]),
    "BasicMissionBlock": ("AI automation", ["command"]),
    "OffensiveCombatBlock": ("AI automation", ["command", "military"]),
    "DefensiveCombatBlock": ("AI automation", ["command", "military"]),
    "EmotionControllerBlock": ("AI automation", ["command"]),
    "TurretControlBlock": ("turret control", ["command", "military"]),
    "Reactor": ("power generation", ["industrial"]),
    "HydrogenEngine": ("power generation", ["industrial"]),
    "BatteryBlock": ("power storage", ["industrial"]),
    "Gyro": ("attitude", ["industrial"]),
    "GravityGenerator": ("gravity", ["industrial"]),
    "GravityGeneratorSphere": ("gravity", ["industrial"]),
    "VirtualMass": ("gravity", ["industrial"]),
    "JumpDrive": ("jump drives", ["industrial"]),
    "Refinery": ("production", ["industrial"]),
    "Assembler": ("production", ["industrial"]),
    "UpgradeModule": ("production", ["industrial"]),
    "OxygenGenerator": ("gas", ["industrial"]),
    "OxygenTank": ("gas", ["industrial"]),
    "AirVent": ("air", ["structure"]),
    "SurvivalKit": ("survival kits", ["industrial", "domestic"]),
    "Collector": ("logistics", ["industrial", "exterior"]),
    "ConveyorSorter": ("logistics", ["industrial"]),
    "CargoContainer": ("cargo", ["industrial"]),
    "Conveyor": ("conveyors", ["structure"]),
    "ConveyorConnector": ("conveyors", ["structure"]),
    "ShipConnector": ("docking", ["industrial", "exterior"]),
    "MergeBlock": ("docking", ["industrial", "exterior"]),
    "LandingGear": ("docking", ["exterior"]),
    "Drill": ("tools", ["exterior", "industrial"]),
    "ShipWelder": ("tools", ["exterior", "industrial"]),
    "ShipGrinder": ("tools", ["exterior", "industrial"]),
    "ExtendedPistonBase": ("mechanisms", ["industrial", "exterior"]),
    "PistonBase": ("mechanisms", ["industrial", "exterior"]),
    "PistonTop": ("mechanisms", ["industrial", "exterior"]),
    "MotorStator": ("mechanisms", ["industrial", "exterior"]),
    "MotorRotor": ("mechanisms", ["industrial", "exterior"]),
    "MotorAdvancedStator": ("mechanisms", ["industrial", "exterior"]),
    "MotorAdvancedRotor": ("mechanisms", ["industrial", "exterior"]),
    "SolarPanel": ("solar", ["exterior"]),
    "WindTurbine": ("wind", ["exterior"]),
    "Thrust": ("thrusters", ["exterior"]),
    "Parachute": ("parachutes", ["exterior"]),
    "ExhaustBlock": ("exhausts", ["exterior"]),
    "HeatVentBlock": ("heat vents", ["exterior"]),
    "RadioAntenna": ("comms", ["exterior", "command"]),
    "LaserAntenna": ("comms", ["exterior", "command"]),
    "Beacon": ("comms", ["exterior", "command"]),
    "OreDetector": ("sensors", ["exterior"]),
    "CameraBlock": ("sensors", ["exterior", "command"]),
    "Searchlight": ("exterior lights", ["exterior"]),
    "ReflectorLight": ("exterior lights", ["exterior"]),
    "LargeGatlingTurret": ("turrets", ["military", "exterior"]),
    "LargeMissileTurret": ("turrets", ["military", "exterior"]),
    "InteriorTurret": ("interior turrets", ["military"]),
    "SmallMissileLauncher": ("launchers", ["military", "exterior"]),
    "SmallGatlingGun": ("fixed guns", ["military", "exterior"]),
    "SmallMissileLauncherReload": ("launchers", ["military", "exterior"]),
    "Warhead": ("explosives", ["military"]),
    "Decoy": ("decoys", ["military", "exterior"]),
    "Door": ("doors", ["structure"]),
    "AirtightSlideDoor": ("doors", ["structure"]),
    "AirtightHangarDoor": ("hangar doors", ["structure"]),
    "Passage": ("passages", ["structure"]),
    "Ladder2": ("ladders", ["structure"]),
    "OxygenFarm": ("farms", ["agricultural", "exterior"]),
}
COCKPIT_FAMILIES = [("bathrooms", r"Bathroom|Toilet|Shower", ["domestic"]),
                    ("couches", r"Couch", ["domestic"]),
                    ("desks", r"Desk", ["command", "domestic"]),
                    ("cockpits and seats", r".", ["command"])]
FUNCTIONAL_FAMILIES = [("farms", r"Farm|Algae", ["agricultural"]), ("damaged conduits", r".", ["structure"])]
# the owner's exclusions for the III series
EXCLUDED_TYPES = {"MotorSuspension": "ground-vehicle part", "Wheel": "ground-vehicle part",
                  "StoreBlock": "station/economy", "ContractBlock": "station/economy", "SafeZoneBlock": "station",
                  "DebugSphere1": "debug", "DebugSphere2": "debug", "DebugSphere3": "debug",
                  "TargetDummyBlock": "debug", "SpaceBall": "debug"}
EXCLUDED_PATTERNS = [(r"Prototech", "Prototech")]
# DLCs the owner does not own (the two newest; the same fact the ofsv-iv-vi branch records): their blocks
# cannot be built, so no rule may use them
UNOWNED_DLC = {"Prosperity", "Economy2"}


def family(key):
    t, sub = key.split("/", 1)
    table = {"CubeBlock": CUBE_FAMILIES, "Cockpit": COCKPIT_FAMILIES, "FunctionalBlock": FUNCTIONAL_FAMILIES}.get(t)
    if table:
        for name, rx, themes in table:
            if re.search(rx, sub):
                return name, themes
    if t == "OxygenGenerator" and "Irrigation" in sub:
        return "irrigation", ["agricultural"]
    if t == "Assembler" and "Food" in sub:
        return "food processors", ["agricultural", "domestic"]
    if t == "CargoContainer" and re.search(r"Inset|Locker|Bookshelf", sub):
        return "inset storage", ["domestic", "industrial"]
    return TYPE_FAMILIES.get(t, ("uncatalogued", []))


# ---------------------------------------------------------------------------- placement roles
# (the owner's notes, 2026-09-28)
# inset blocks: variants that do not fill their cell (an inset button panel in a wall vs a panel on a
# pedestal). An inset block is treated as a wall: it takes a wall cell (substituting for, or set into,
# the wall a rule draws), or stands in a room cell where it blocks no path. Its 1-2 room faces face the
# room it serves, its 1-2 backs are wall to the neighbouring room or wall. Inset lights and sensors may
# be ceiling; any inset block may be floor only with its face used as wall or ceiling, never facing up.
CEILING_INSET = re.compile(r"InsetLight$|Sensor")
# interior walls: walls for interior spaces whose top and bottom also serve as floor and ceiling;
# decorative ones come in sets whose transition pieces must align with each other
INTERIOR_WALL = re.compile(r"InteriorWall|InteriorPillar|SciFiWall|Passage2Wall|PassageSciFiWall|CoverWall|WindowWall|"
                           r"CatwalkWall|LargeBlockInsetWall")
# aligned sets: decorative blocks in several versions that must line up; some align face to face
# (walls, windows, panels, floors), some end to end like conveyors but carry no network
ALIGN_TOKENS = re.compile(r"(Corner|Inverted|Inv|Tjunction|Junction|Transition|Left|Right|Mirrored|Tip|Offset|Straight|"
                          r"Half|Long|Style\d|Double|Round|Center|Cap|End|Pillar|Slope|Base|Gate|Diagonal|Bend(Up|Down)?|"
                          r"Circle|Short|[0-9]+x[0-9]+|[A-C]$|[0-9]+$|_[0-9]+corner|T$|X$)")
CONNECTOR_SETS = re.compile(r"Pipe|AirDuct|CableRun|NeonTube|Truss|Catwalk|Railing|Corridor|Conduit|Beam")
# control blocks: cockpits are exterior pieces a pilot enters from outside (some also have a rear entrance
# reached from inside); the other control blocks (the bridge helm, seats, desks, consoles) are entered
# only from the interior
INTERIOR_CONTROL = re.compile(r"Bridge|Standing|Seat|Console|Desk|Couch|Bathroom|Toilet|Passenger|Suspended|Chair|Bed")


def roles(key, e, orient):
    """The placement roles of a block (the owner's notes)."""
    t, sub = key.split("/", 1)
    o = orient.get(key, {})
    out = {}
    if "Inset" in sub:
        faces = o.get("faces", {})
        room = o.get("use_faces") or [f for f in ("Front", "Back", "Left", "Right", "Top", "Bottom")
                                      if faces.get(f, {}).get("mount") is not None and faces[f]["mount"] < 0.6]
        source = "detectors" if o.get("use_faces") else "open mount faces"
        if not room:        # no detector and full mount points (lights, aquarium, terrarium, planter)
            room, source = ["Front"], "assumed: no detector or open mount face; confirm in game"
        backs = [f for f in ("Front", "Back", "Left", "Right", "Top", "Bottom")
                 if faces.get(f, {}).get("sealed") and f not in room]
        out["inset"] = {"room_faces": room, "room_faces_from": source, "back_faces": backs,
                        "ceiling": bool(CEILING_INSET.search(sub)),
                        "floor": "only with its face as wall or ceiling, never facing up"}
    elif t == "SensorBlock":
        out["inset"] = {"room_faces": ["Front"], "room_faces_from": "the sensor's plate", "back_faces": [], "ceiling": True,
                        "floor": "only with its face as wall or ceiling, never facing up"}
    if INTERIOR_WALL.search(sub):
        out["interior_wall"] = {"floor_ceiling": True}
    fam = e.get("family", "")
    if t in ("CubeBlock", "InteriorLight", "EmissiveBlock") and fam not in ("light armour", "heavy armour"):
        base = ALIGN_TOKENS.sub("", re.sub(r"^(Large|Small)(Block)?", "", sub))
        if base and base != sub:
            out["align_set"] = {"set": base, "kind": "end to end" if CONNECTOR_SETS.search(sub) else "face to face"}
    if t == "Cockpit":
        if INTERIOR_CONTROL.search(sub):
            out["control"] = {"access": "interior only"}
        else:
            rear = "Back" in (o.get("use_faces") or [])
            out["control"] = {"access": "exterior: entered from outside" + ("; rear entrance from inside" if rear else "")}
    return out


def excluded(key, dlcs=()):
    t, sub = key.split("/", 1)
    unowned = sorted(set(dlcs) & UNOWNED_DLC)
    if unowned:
        return "DLC not owned (%s)" % ", ".join(unowned)
    if t in EXCLUDED_TYPES:
        return EXCLUDED_TYPES[t]
    for rx, why in EXCLUDED_PATTERNS:
        if re.search(rx, sub):
            return why
    if t == "StoreBlock":
        return "station/economy"
    return None


def theme_zones(themes):
    """The zones a set of themes reaches (None: anywhere)."""
    out = set()
    for th in themes:
        z = THEME_ZONES[th]
        if z is None:
            return None
        out |= z
    return out


def build():
    ext, orient = blockdefs.game(), blockdefs.orientation()
    out = {}
    for key, d in sorted(ext.items()):
        fam, themes = family(key)
        zones = theme_zones(themes)
        pr = d.get("pressurized") or {}
        stats = d.get("stats") or {}
        cov = blockdefs.mount(key)
        out[key] = {
            "family": fam, "themes": themes, "zones": sorted(zones) if zones is not None else "any",
            "excluded": excluded(key, d.get("dlcs") or []), "size": d["size"], "mass": d["mass"], "dlcs": d.get("dlcs", []),
            "airtight": d.get("airtight"),
            "sealed_faces": sorted(set(f for c in pr.values() for f in c.get("always", []))),
            "inventory": bool(stats.get("InventoryMaxVolume") or any(stats.get("InventorySize", [0]))),
            "conveyor_ports": len(d.get("conveyor_ports") or []),
            "open_faces": sorted(f for f, v in cov.items() if f not in ("Top", "Bottom") and v < 0.6),
            "grid": d.get("cube_size", "Large"),
            # a small-grid block goes on a large ship only on a rotor or hinge sub-grid with a small head
            # (the owner: by design, not cheating; never on pistons)
            "mount_on_large": "rotor/hinge sub-grid" if d.get("cube_size") == "Small" else "direct",
        }
        out[key]["roles"] = roles(key, out[key], orient)
    # an aligned set needs two or more members on the same grid
    members = {}
    for key, e in out.items():
        a = e["roles"].get("align_set")
        if a:
            members.setdefault((e["grid"], a["set"]), []).append(key)
    for (grid, name), keys in members.items():
        for key in keys:
            if len(keys) < 2:
                del out[key]["roles"]["align_set"]
            else:
                out[key]["roles"]["align_set"]["members"] = sorted(k.split("/", 1)[1] for k in keys)
    return out


def markdown(cat, used):
    fams = {}
    for k, e in cat.items():
        fams.setdefault((k.split("/")[0] if k.split("/")[0] != "CubeBlock" else "CubeBlock: " + e["family"]), []).append((k, e))
    lines = ["# Block catalogue (large grid) for zones and themes", "",
             "Generated by `research/tools/block_catalogue.py` from the game's block data. %d blocks. Zones come from each "
             "family's themes (theme -> zones below); the zones the III itself uses stay in `zones.py`'s table "
             "(derived from the III's placements). ✓ marks blocks the III series uses; ✗ marks blocks excluded "
             "from the III series (the owner's choice)." % len(cat), "",
             "## Zones (27)", "", "- The III's: " + ", ".join(III_ZONES), "- Rooms: " + ", ".join(ROOM_ZONES), "",
             "## Themes", "", "| Theme | Zones |", "|---|---|"]
    for th, z in THEME_ZONES.items():
        lines.append("| %s | %s |" % (th, "anywhere its rule puts it" if z is None else ", ".join(sorted(z))))
    lines += ["", "## Free-space room themes", "", "| Theme | Declares zone | Palette themes | Needs |", "|---|---|---|---|"]
    for name, f in FREE_SPACE.items():
        lines.append("| %s | %s | %s | %s |" % (name, f["zone"], ", ".join(f["themes"]), f.get("needs", "")))
    lines += ["", "## Placement roles (the owner's notes)", "",
              "- **Inset blocks** do not fill their cell. They are treated as wall: set into or substituted for a wall "
              "a rule draws, or standing in a room cell where they block no path. Room faces face the room they serve; "
              "back faces are wall to the neighbouring room. Inset lights and sensors may be ceiling. An inset block may "
              "be floor only with its face used as wall or ceiling, never facing up.",
              "- **Interior walls** belong inside; their top and bottom also serve as floor and ceiling. Decorative ones "
              "have transition pieces that must align with each other.",
              "- **Aligned sets**: decorative blocks in several versions that must line up, face to face (walls, "
              "windows, floors, panels) or end to end like conveyors but carrying no network (pipes, ducts, conduits, "
              "catwalks, railings, corridors, beams).",
              "- **Control blocks**: cockpits are exterior pieces entered from outside, some also through a rear "
              "entrance from inside; the other control blocks (the bridge helm, seats, desks, consoles) are entered "
              "only from the interior.", ""]
    live = {k: e for k, e in cat.items() if not e["excluded"]}
    lines += ["### Inset blocks", "", "| Block | Grid | Room faces | Back faces | Ceiling |", "|---|---|---|---|---|"]
    for k, e in sorted(live.items()):
        i = e["roles"].get("inset")
        if i:
            lines.append("| %s | %s | %s%s | %s | %s |" % (k, e["grid"], "/".join(i["room_faces"]),
                         " (%s)" % i["room_faces_from"], "/".join(i["back_faces"]) or "none", "yes" if i["ceiling"] else "no"))
    lines += ["", "### Interior walls", "",
              ", ".join("%s (%s)" % (k.split("/", 1)[1], e["grid"]) for k, e in sorted(live.items()) if "interior_wall" in e["roles"]), ""]
    sets = {}
    for k, e in live.items():
        a = e["roles"].get("align_set")
        if a:
            sets.setdefault((a["kind"], e["grid"], a["set"]), a["members"])
    for kind in ("face to face", "end to end"):
        lines += ["### Aligned sets: %s" % kind, "", "| Set | Grid | Members |", "|---|---|---|"]
        for (kd, grid, name), m in sorted(sets.items()):
            if kd == kind:
                lines.append("| %s | %s | %s |" % (name, grid, ", ".join(m)))
        lines.append("")
    lines += ["### Control blocks", "", "| Block | Grid | Access |", "|---|---|---|"]
    for k, e in sorted(live.items()):
        c = e["roles"].get("control")
        if c:
            lines.append("| %s | %s | %s |" % (k, e["grid"], c["access"]))
    lines += ["", "## Blocks by type and family", ""]
    for grp in sorted(fams):
        items = sorted(fams[grp])
        e0 = items[0][1]
        lines += ["### %s (%d)" % (grp, len(items)), "",
                  "Themes: %s. Zones: %s." % (", ".join(e0["themes"]) or "none",
                                              e0["zones"] if isinstance(e0["zones"], str) else ", ".join(e0["zones"])), ""]
        lines.append(", ".join("%s%s%s" % (k.split("/", 1)[1] or "(default)", " ✓" if k in used else "",
                                          " ✗ (%s)" % e["excluded"] if e["excluded"] else "") for k, e in items))
        odd = [(k, e) for k, e in items if e["family"] != e0["family"] or e["themes"] != e0["themes"]]
        for k, e in odd:
            lines.append("- %s: family %s, themes %s" % (k.split("/", 1)[1], e["family"], ", ".join(e["themes"])))
        lines.append("")
    return "\n".join(lines) + "\n"


def main():
    cat = build()
    path = os.path.join(REF, "block_catalogue.json")
    old = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    new, gone = sorted(set(cat) - set(old)), sorted(set(old) - set(cat))
    changed = [(k, f) for k in sorted(set(cat) & set(old)) for f in cat[k] if cat[k][f] != old[k].get(f)]
    print("%d blocks: %d new, %d gone, %d fields changed" % (len(cat), len(new), len(gone), len(changed)))
    if "--check" in sys.argv[1:]:
        for k in new:
            print("  new: %s (%s)" % (k, cat[k]["family"]))
        for k in gone:
            print("  gone: %s" % k)
        for k, f in changed:
            print("  %s %s: %s -> %s" % (k, f, old[k].get(f), cat[k][f]))
        return
    json.dump(cat, open(path, "w", encoding="utf-8"), indent=0, sort_keys=True)
    note = os.path.join(ROOT, "notes", "block-catalogue.md")
    # the marks of what the III series uses stay as they are: its builder isn't part of this project
    used = set(re.findall(r"([A-Za-z0-9_ .-]+) \u2713", open(note, encoding="utf-8").read())) if os.path.exists(note) else set()
    open(note, "w", encoding="utf-8").write(markdown(cat, {k for k in cat if k.split("/", 1)[1].strip() in {u.strip() for u in used}}))
    unc = [k for k, e in cat.items() if e["family"] == "uncatalogued" and not e["excluded"]]
    print("%d excluded, %d uncatalogued" % (sum(1 for e in cat.values() if e["excluded"]), len(unc)))
    for k in unc:
        print("  uncatalogued:", k, file=sys.stderr)


if __name__ == "__main__":
    main()
