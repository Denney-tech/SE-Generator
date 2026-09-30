"""The game's own grids, cached as blueprints: prefabs and the grids in its world starts.

  python -m generator gamedata refresh     re-read the game content: build/game/, research/corpus/game.json and
                                           generator/data/dlcs.json (the DLCs, and which armour skins need one)
  python -m generator gamedata check       which sources changed since the last refresh (after a game update);
                                           exit code 1 when a refresh is due

Sources (under the game's Content folder):
  prefabs   Data/Prefabs/**.sbc (XML, gzip-compressed XML, or binary .sbcB5 with no XML twin: convert.py).
            A prefab's categories are the definition files that name it (CATEGORY: cargo ships, random,
            global and planetary encounters, drones, respawn ships, economy stations, faction ships, drop
            containers, contracts); a prefab nothing names is `unspawned` (scenario pieces, legacy content)
  worlds    every world save (SANDBOX_0_0_0_.sbs) in CustomWorlds, Scenarios (the campaigns), QuickStarts
            and the rest of Content: each group of grids joined by joints is one blueprint, named after the
            world and its main grid. A world saved for PC and Xbox is read once (PC).
Every entry gets a kind:
  design    has thrust, wheels, a seat that flies it, or power (reactor, battery, solar, hydrogen engine,
            wind): a ship, rover, station or base. Designs join the analysis corpus (set `game`).
  prop      the rest: unpowered set pieces, wrecks, debris, decor. Kept as references for decorative
            modules (plan phase 5); not in the knob ranges.
Blueprints go to build/game/<source>/<name>/bp.sbc (the game's content: never committed); the inventory
(research/corpus/game.json) lists every entry with its source, categories, kind, grids and blocks, and each
source file's size and SHA-1, which `check` compares.
"""
import argparse
import collections
import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

from . import convert, paths

CONTENT = os.path.dirname(paths.GAME_DATA)
CATEGORY = {"SpawnGroups_CargoShips": "cargo ship", "SpawnGroups_RandomEncounters": "random encounter",
            "SpawnGroups_GlobalEncounters": "global encounter", "SpawnGroups_PlanetaryEncounters": "planetary encounter",
            "SpawnGroups_Drones": "drone", "SpawnGroups_Contracts": "contract", "SpawnGroups_Misc": "misc spawn",
            "RespawnShips": "respawn ship", "Stations_Economy": "economy station", "FactionTypes": "faction ship",
            "DropContainers": "drop container", "ContractTypes_Economy": "contract"}
WORLD_DIRS = ("CustomWorlds", "Scenarios", "QuickStarts", "InventoryScenes", "Data")
POWER = {"Reactor", "BatteryBlock", "SolarPanel", "HydrogenEngine", "WindTurbine"}
MOVE = {"Thrust", "MotorSuspension"}


def sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def kind_of(bp_path):
    """design or prop, and the grids and blocks, from a converted blueprint."""
    root = ET.parse(bp_path).getroot()
    grids = list(root.iter("CubeGrid"))
    types, blocks, sizes = collections.Counter(), 0, collections.Counter()
    for g in grids:
        cb = g.find("CubeBlocks")
        sizes[g.findtext("GridSizeEnum") or "Large"] += 1
        for b in (cb if cb is not None else []):
            blocks += 1
            types[b.get(convert.XSI, "").replace("MyObjectBuilder_", "")] += 1
    helm = any(t in ("Cockpit", "RemoteControl") for t in types)
    design = bool(set(types) & (POWER | MOVE)) or helm
    return {"kind": "design" if design else "prop", "grids": len(grids), "blocks": blocks,
            "grid_size": sizes.most_common(1)[0][0] if sizes else "Large"}


# ---- prefabs

def prefab_files():
    """{prefab name: (source file, folder under Prefabs)}, and the source files read."""
    base = os.path.join(paths.GAME_DATA, "Prefabs")
    out, sources = {}, []
    for d, _, files in os.walk(base):
        for f in sorted(files):
            p = os.path.join(d, f)
            if f.endswith(".sbc") or (f.endswith(".sbcB5") and not os.path.exists(p[:-2])):
                try:
                    root = ET.parse(convert.xml_file(p)).getroot()
                except (ValueError, ET.ParseError, OSError) as e:
                    print("skipped %s: %s" % (p, e), file=sys.stderr)
                    continue
                sources.append(p)
                for pf in root.iter("Prefab"):
                    name = convert.prefab_id(pf)
                    if name and convert.prefab_grids(pf):
                        out.setdefault(name, (p, os.path.relpath(d, base)))
    return out, sources


def references(names):
    refs = collections.defaultdict(set)
    files = []
    for stem, cat in CATEGORY.items():
        p = os.path.join(paths.GAME_DATA, stem + ".sbc")
        if not os.path.exists(p):
            continue
        files.append(p)
        for e in ET.parse(p).getroot().iter():
            for v in list(e.attrib.values()) + [(e.text or "").strip()]:
                if v in names:
                    refs[v].add(cat)
    return refs, files


# ---- worlds

def world_files():
    """World saves to read: every SANDBOX_0_0_0_.sbs under Content, PC over Xbox where a world has both."""
    found = []
    for top in WORLD_DIRS:
        for d, _, files in os.walk(os.path.join(CONTENT, top)):
            for f in files:
                if f.lower().endswith(".sbs"):
                    found.append(os.path.join(d, f))
    keep = []
    for p in sorted(found):
        parts = p.replace("\\", "/").split("/")
        if "XBox" in parts and os.path.exists(p.replace(os.sep + "XBox" + os.sep, os.sep + "PC" + os.sep)):
            continue
        keep.append(p)
    return keep


def world_name(p):
    """The world's name: its path under the game's Content (without PC, XBox, Worlds), else its folder."""
    if not os.path.abspath(p).lower().startswith(os.path.abspath(CONTENT).lower()):
        return convert.origin_name(p)
    rel = os.path.relpath(p, CONTENT).replace("\\", "/")
    parts = [x for x in rel.split("/")[:-1] if x not in ("PC", "XBox", "Worlds")]
    return " - ".join(parts) or os.path.basename(p)


def world_blueprints(path, out_dir, origin=None):
    """Every group of grids joined by joints in a world save, as a blueprint: [(name, bp.sbc)]."""
    root = ET.parse(convert.xml_file(path)).getroot()
    grids = [e for e in root.iter("MyObjectBuilder_EntityBase") if e.get(convert.XSI) == "MyObjectBuilder_CubeGrid"]
    if not grids:
        return []
    owner = {}
    for i, g in enumerate(grids):
        for b in g.iter("EntityId"):
            owner[b.text] = i
    parent = list(range(len(grids)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for i, g in enumerate(grids):
        for t in g.iter("TopBlockId"):
            j = owner.get(t.text)
            if j is not None:
                parent[find(i)] = find(j)
    groups = collections.defaultdict(list)
    for i in range(len(grids)):
        groups[find(i)].append(i)
    wname = world_name(origin or path)
    out, used = [], collections.Counter()
    for members in groups.values():
        members.sort(key=lambda i: -len(list(grids[i].find("CubeBlocks") if grids[i].find("CubeBlocks") is not None else [])))
        main = grids[members[0]]
        gname = main.findtext("DisplayName") or "grid"
        name = "%s - %s" % (wname, gname)
        used[name] += 1
        if used[name] > 1:
            name += " %d" % used[name]
        defs = ET.Element("Definitions")
        bp = ET.SubElement(ET.SubElement(defs, "ShipBlueprints"), "ShipBlueprint",
                           {convert.XSI: "MyObjectBuilder_ShipBlueprintDefinition"})
        ET.SubElement(bp, "Id", {"Type": "MyObjectBuilder_ShipBlueprintDefinition", "Subtype": name})
        ET.SubElement(bp, "DisplayName").text = "Keen Software House (%s)" % wname
        cg = ET.SubElement(bp, "CubeGrids")
        for i in members:
            g = grids[i]
            g.tag = "CubeGrid"
            g.attrib.pop(convert.XSI, None)
            cg.append(g)
        dest = os.path.join(out_dir, convert.safe(name))
        os.makedirs(dest, exist_ok=True)
        target = os.path.join(dest, "bp.sbc")
        open(target, "wb").write(b'<?xml version="1.0"?>\n' + ET.tostring(defs, encoding="utf-8"))
        out.append((name, target))
    return out


# ---- refresh and check

def refresh():
    from . import blockstyle
    d = blockstyle.refresh()                 # the DLC list and the armour skins' DLCs (generator/data/dlcs.json)
    print("DLCs: %d, armour skins needing one: %d" % (len(d["dlcs"]), len(d["skins"])))
    rows, sources = [], {}
    files, prefab_sources = prefab_files()
    refs, ref_files = references(set(files))
    for name in sorted(files):
        src, folder = files[name]
        try:
            got = convert.to_blueprints(src, os.path.join(paths.GAME_PREFABS, "prefabs"), prefab=name)
        except ValueError as e:
            print("could not convert %s: %s" % (name, e), file=sys.stderr)
            continue
        k = kind_of(got[0][1])
        rows.append({"src": "game:prefabs/" + convert.safe(name), "name": name, "source": "prefab",
                     "categories": sorted(refs.get(name, ())) or ["unspawned (%s)" % folder.replace("\\", "/")],
                     "file": os.path.relpath(src, CONTENT).replace("\\", "/"), **k})
    worlds = world_files()
    for w in worlds:
        for name, target in world_blueprints(w, os.path.join(paths.GAME_PREFABS, "worlds")):
            k = kind_of(target)
            rows.append({"src": "game:worlds/" + convert.safe(name), "name": name, "source": "world",
                         "categories": ["world start: " + world_name(w)],
                         "file": os.path.relpath(w, CONTENT).replace("\\", "/"), **k})
    for p in prefab_sources + ref_files + worlds:
        sources[os.path.relpath(p, CONTENT).replace("\\", "/")] = {"size": os.path.getsize(p), "sha1": sha1(p)}
    out = {"content": CONTENT, "refreshed_sources": len(sources), "entries": len(rows),
           "designs": sum(1 for r in rows if r["kind"] == "design"), "props": sum(1 for r in rows if r["kind"] == "prop"),
           "blueprints": rows, "sources": sources}
    json.dump(out, open(paths.GAME_LIST, "w", encoding="utf-8"), indent=1)
    open(INVENTORY_MD, "w", encoding="utf-8").write(inventory_md(out))
    by = collections.Counter((c.split(":")[0] if c.startswith("world start") else c.split(" (")[0], r["kind"])
                             for r in rows for c in r["categories"])
    print("%d entries (%d designs, %d props) from %d source files" % (len(rows), out["designs"], out["props"], len(sources)))
    for (c, k), n in sorted(by.items()):
        print("  %-22s %-7s %d" % (c, k, n))
    return out


INVENTORY_MD = os.path.join(paths.ROOT, "research", "game-content.md")


def inventory_md(inv):
    """The inventory as a readable page: counts by category and kind, and every prop by world."""
    rows = inv["blueprints"]
    L = ["# The game's own grids", "",
         "Generated by `python -m generator gamedata refresh` from the installed game (%s): %d entries, %d designs "
         "and %d props, from %d source files. Blueprints are cached in `build/game/` (the game's content, not "
         "committed); `research/corpus/game.json` holds the full list. Spawned prefabs that are designs are the "
         "corpus's `game` set; world-start grids and unspawned prefabs are references (props for decorative "
         "modules). `python -m generator gamedata check` says when a game update needs a refresh."
         % (inv["content"], inv["entries"], inv["designs"], inv["props"], inv["refreshed_sources"]), "",
         "| Category | Designs | Props | Blocks (median) |", "|---|---|---|---|"]
    cats = collections.defaultdict(list)
    for r in rows:
        c = r["categories"][0]
        c = "world start" if c.startswith("world start") else ("unspawned prefab" if c.startswith("unspawned") else c)
        cats[c].append(r)
    for c, rs in sorted(cats.items(), key=lambda kv: -len(kv[1])):
        bl = sorted(r["blocks"] for r in rs)
        L.append("| %s | %d | %d | %d |" % (c, sum(r["kind"] == "design" for r in rs), sum(r["kind"] == "prop" for r in rs),
                                           bl[len(bl) // 2] if bl else 0))
    L += ["", "## World starts", "", "| World | Designs | Props |", "|---|---|---|"]
    worlds = collections.defaultdict(list)
    for r in rows:
        if r["source"] == "world":
            worlds[r["categories"][0].split(": ", 1)[1]].append(r)
    for w, rs in sorted(worlds.items()):
        L.append("| %s | %d | %d |" % (w, sum(r["kind"] == "design" for r in rs), sum(r["kind"] == "prop" for r in rs)))
    L += ["", "## Props (references for decorative modules)", "",
          "Unpowered grids with no thrust, wheels or seat that flies them: set pieces, wrecks, debris, decor. "
          "Each is loadable in the viewer (Game world starts / Game prefabs).", ""]
    props = collections.defaultdict(list)
    for r in rows:
        if r["kind"] == "prop":
            props[r["categories"][0].replace("world start: ", "")].append(r)
    for w, rs in sorted(props.items()):
        items = sorted(rs, key=lambda r: -r["blocks"])
        L.append("- **%s** (%d): %s" % (w, len(rs), ", ".join("%s (%d%s)" % (
            r["name"].split(" - ")[-1], r["blocks"], ", small" if r["grid_size"] == "Small" else "") for r in items[:25])
            + (" …" if len(items) > 25 else "")))
    return "\n".join(L) + "\n"


def check():
    if not os.path.exists(paths.GAME_LIST):
        print("no inventory yet: run `python -m generator gamedata refresh`")
        return 1
    inv = json.load(open(paths.GAME_LIST, encoding="utf-8"))
    old = inv["sources"]
    now = {}
    _, prefab_sources = prefab_files()
    _, ref_files = references(set())
    for p in prefab_sources + ref_files + world_files():
        now[os.path.relpath(p, CONTENT).replace("\\", "/")] = p
    changed = [r for r, p in now.items() if r in old and (os.path.getsize(p) != old[r]["size"] or sha1(p) != old[r]["sha1"])]
    added = sorted(set(now) - set(old))
    removed = sorted(set(old) - set(now))
    for label, xs in (("changed", changed), ("new", added), ("gone", removed)):
        for x in xs:
            print("%-8s %s" % (label, x))
    if changed or added or removed:
        print("%d changed, %d new, %d gone: run `python -m generator gamedata refresh`" % (len(changed), len(added), len(removed)))
        return 1
    print("game content unchanged since the last refresh (%d sources)" % len(old))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m generator gamedata")
    ap.add_argument("cmd", choices=["refresh", "check"])
    a = ap.parse_args(argv)
    return refresh() and 0 if a.cmd == "refresh" else check()
