"""The generator's block library: every block it can use, as data. Vanilla blocks come from the game;
modded blocks are added by entry files with the same fields.

  python -m generator catalogue        rebuilds generator/data/blocks/vanilla.json

Sources (vanilla):
  reference/block_catalogue.json   families, themes, zones, placement roles, exclusions (the III branch's catalogue)
  reference/blocks_ext.json        size, conveyor ports, airtight faces, dummies, mass, DLC
  reference/block_orientation.json per-face use (interaction detectors), seats, flames
  game Data/BlockVariantGroups.sbc the game's style sets (e.g. the light-armour shapes)
  game Data/BlockTags.sbc          the game's functional groups (Turrets, Refineries ...)
  game Data/BlockCategories.sbc    the build menu's categories

Entry (one per "Type/Subtype"):
  {grid, size, family, themes, zones, roles, variant_group, tags, categories, purposes, placement,
   use_faces, ports, airtight, sealed_faces, mass, dlcs, excluded, mesh: bool, source: "vanilla" | mod name}

Modded blocks: generator/data/blocks/mods/<mod>.json holds {"Type/Subtype": entry} with the fields above
(any missing field takes a default). An OfflineBaker dump with the mod loaded (`dump-blocks-ext`,
`dump-meshes`) supplies size, ports, dummies and meshes; `suggest()` proposes family and themes from the
type and name, for the user to confirm. Added blocks get every feature vanilla blocks have.
"""
import glob
import json
import os
import re
import xml.etree.ElementTree as ET

from . import paths

BLOCKS = os.path.join(paths.DATA, "blocks")
MODS = os.path.join(BLOCKS, "mods")

# granular palette purposes (the owner's palette layers: block type and purpose)
PURPOSE_RULES = [
    ("hydrogen storage", lambda k, t, s: t == "OxygenTank" and "Hydrogen" in s),
    ("oxygen storage", lambda k, t, s: t == "OxygenTank" and "Hydrogen" not in s),
    ("gas generation", lambda k, t, s: t == "OxygenGenerator"),
    ("power: reactor", lambda k, t, s: t == "Reactor"),
    ("power: hydrogen engine", lambda k, t, s: t == "HydrogenEngine"),
    ("power: battery", lambda k, t, s: t == "BatteryBlock"),
    ("power: solar", lambda k, t, s: t == "SolarPanel"),
    ("power: wind", lambda k, t, s: t == "WindTurbine"),
    ("conveyor: base", lambda k, t, s: t in ("Conveyor", "ConveyorConnector") and "Tube" not in s and "Pipe" not in s),
    ("conveyor: armoured", lambda k, t, s: t in ("Conveyor", "ConveyorConnector") and "Duct" in s),
    ("conveyor: tube", lambda k, t, s: t in ("Conveyor", "ConveyorConnector") and "Tube" in s and "Duct" not in s),
    ("conveyor: pipe", lambda k, t, s: t in ("Conveyor", "ConveyorConnector") and "Pipe" in s),
    ("conveyor: sorter", lambda k, t, s: t == "ConveyorSorter"),
    ("thrust: ion", lambda k, t, s: t == "Thrust" and "Hydrogen" not in s and "Atmospheric" not in s),
    ("thrust: hydrogen", lambda k, t, s: t == "Thrust" and "Hydrogen" in s),
    ("thrust: atmospheric", lambda k, t, s: t == "Thrust" and "Atmospheric" in s),
    ("weapon", lambda k, t, s: t in ("LargeGatlingTurret", "LargeMissileTurret", "InteriorTurret", "SmallGatlingGun",
                                     "SmallMissileLauncher", "SmallMissileLauncherReload", "TurretControlBlock") or "Railgun" in s),
    ("tool", lambda k, t, s: t in ("Drill", "ShipWelder", "ShipGrinder")),
    ("cargo", lambda k, t, s: t == "CargoContainer"),
    ("glass", lambda k, t, s: "Window" in s or "Glass" in s),
    ("light", lambda k, t, s: t in ("InteriorLight", "ReflectorLight", "Searchlight")),
]


def _game(name):
    p = os.path.join(paths.GAME_CONTENT, name)
    return ET.parse(p).getroot() if os.path.exists(p) else None


def game_groups():
    """{key: {variant_group, tags, categories}} from the game's own data."""
    out = {}
    r = _game("BlockVariantGroups.sbc")
    if r is not None:
        for g in r.iter("BlockVariantGroup"):
            gid = g.find("Id").get("Subtype")
            for b in g.iter("Block"):
                key = "%s/%s" % (b.get("Type", "").replace("MyObjectBuilder_", ""), b.get("Subtype", ""))
                out.setdefault(key, {}).setdefault("variant_group", gid)
    r = _game("BlockTags.sbc")
    if r is not None:
        for t in r.iter("BlockTag"):
            tid = t.find("Id").findtext("SubtypeId")
            for b in t.iter("Block"):
                key = "%s/%s" % (b.get("Type", "").replace("MyObjectBuilder_", ""), b.get("Subtype", ""))
                out.setdefault(key, {}).setdefault("tags", []).append(tid)
    r = _game("BlockCategories.sbc")
    if r is not None:
        for c in r.iter("Category"):
            name = re.sub(r"^Section\d+_Position\d+_", "", c.findtext("Name") or "")
            for s in c.iter("string"):
                key = (s.text or "").strip()
                if "/" in key:
                    out.setdefault(key, {}).setdefault("categories", [])
                    if name not in out[key]["categories"]:
                        out[key]["categories"].append(name)
    return out


def purposes(key):
    t, s = key.split("/", 1)
    return [name for name, test in PURPOSE_RULES if test(key, t, s)]


def _as_list(v):
    """The III catalogue writes "any" for a block allowed in every zone; a list everywhere else."""
    return [v] if isinstance(v, str) else list(v)


def build():
    cat = json.load(open(os.path.join(paths.REFERENCE, "block_catalogue.json"), encoding="utf-8"))
    ext = json.load(open(os.path.join(paths.REFERENCE, "blocks_ext.json"), encoding="utf-8"))
    orient = json.load(open(os.path.join(paths.REFERENCE, "block_orientation.json"), encoding="utf-8"))
    meshes = set(json.load(open(os.path.join(paths.BUILD, "meshes.json"), encoding="utf-8"))) \
        if os.path.exists(os.path.join(paths.BUILD, "meshes.json")) else set()
    groups = game_groups()
    out = {}
    for key, d in sorted(ext.items()):
        c, o, gg = cat.get(key, {}), orient.get(key, {}), groups.get(key, {})
        out[key] = {
            "grid": d.get("cube_size", "Large"), "size": d["size"], "mass": d.get("mass"), "dlcs": d.get("dlcs", []),
            "family": c.get("family", "uncatalogued"), "themes": c.get("themes", []), "zones": _as_list(c.get("zones", [])),
            "roles": c.get("roles", {}), "excluded": c.get("excluded"),
            "variant_group": gg.get("variant_group"), "tags": gg.get("tags", []), "categories": gg.get("categories", []),
            "purposes": purposes(key),
            "use_faces": o.get("use_faces", []), "use_inside": o.get("use_inside", []), "seat": o.get("seat"),
            "flame": o.get("flame"),
            "ports": len(d.get("conveyor_ports") or []), "airtight": d.get("airtight"),
            "sealed_faces": c.get("sealed_faces", []),
            "mesh": key in meshes, "source": "vanilla"}
    os.makedirs(BLOCKS, exist_ok=True)
    os.makedirs(MODS, exist_ok=True)
    json.dump(out, open(os.path.join(BLOCKS, "vanilla.json"), "w", encoding="utf-8"), indent=0, sort_keys=True)
    return out


DEFAULT = {"grid": "Large", "size": [1, 1, 1], "mass": None, "dlcs": [], "family": "uncatalogued", "themes": [],
           "zones": [], "roles": {}, "excluded": None, "variant_group": None, "tags": [], "categories": [],
           "purposes": [], "use_faces": [], "use_inside": [], "seat": None, "flame": None, "ports": 0,
           "airtight": None, "sealed_faces": [], "mesh": False}


def load():
    """The library: vanilla plus every mod entry file (mods override vanilla keys they name)."""
    p = os.path.join(BLOCKS, "vanilla.json")
    lib = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else build()
    for f in sorted(glob.glob(os.path.join(MODS, "*.json"))):
        mod = os.path.splitext(os.path.basename(f))[0]
        for key, e in json.load(open(f, encoding="utf-8")).items():
            entry = dict(DEFAULT)
            entry.update(lib.get(key, {}))
            entry.update(e)
            entry["source"] = mod
            if not entry["purposes"]:
                entry["purposes"] = purposes(key)
            lib[key] = entry
    return lib


def suggest(key, ext=None):
    """A first guess at a modded block's family and themes from its type and name, for the user to confirm."""
    t, s = key.split("/", 1)
    lib = load()
    same_type = [e for k, e in lib.items() if k.split("/")[0] == t and e["source"] == "vanilla"]
    if same_type:
        fam = max({e["family"] for e in same_type}, key=lambda f: sum(1 for e in same_type if e["family"] == f))
        themes = sorted({th for e in same_type if e["family"] == fam for th in e["themes"]})
        return {"family": fam, "themes": themes, "purposes": purposes(key), "why": "most %s blocks are %s" % (t, fam)}
    return {"family": "uncatalogued", "themes": [], "purposes": purposes(key), "why": "no vanilla block of type %s" % t}
