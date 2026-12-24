"""Mods: where a mod's files are, which mods a blueprint needs, and a mod's blocks as the generator reads them (the
owner, 2026-10-29: load and render blueprints with mods, modded blocks by their real model assets; analysis may
understand them roughly at first, with an "unknown" kind for blocks that do something new).

  folder(mod_id)        the mod's folder: Steam's Workshop content folder, else its kept copy (build/mods/<id>/),
                        else a local mod (the game's Mods folder, named by its folder: what a mod in development is,
                        and what a world lists with PublishedFileId 0); None when it isn't on this machine
  required(item_id)     a Workshop item's required items (its dependencies, as its page lists them), cached
  fetch(item_id)        a Workshop blueprint and the mods it requires, downloaded without subscribing (the
                        steam-workshop MCP's worker, as research/tools/sample.py does), each kept as a copy, since Steam
                        may clean up what isn't subscribed: the blueprint in build/modded/<id>/ (bp.sbc, and mods.json
                        naming its mods, which blockdefs.blueprint_mods reads), the mods in build/mods/<id>/
  library(mod_id)       the mod's blocks as the game loads them (SEOffline dump-blocks-ext --mod: size, mass, ports,
                        dummies, stats) and their library entries (catalogue.suggest: a family from the block's
                        game type)

Unknown kinds: a modded block whose game type says little of what it does (an upgrade module, a terminal block, a
plain cube carrying a script, the way shield and many weapon mods are built: UNKNOWN_TYPES) when its mod carries
scripts, or one of a type no vanilla block has, gets family "unknown (modded)" and keeps the suggestion it would
otherwise have had. The analysis lists them; identifying them is for later (the owner: deferred).
"""
import glob
import hashlib
import json
import os
import shutil
import sys
import time

from . import paths

COPIES = os.path.join(paths.ROOT, "build", "mods")            # kept copies of mods (Steam may clean up downloads)
MODDED = os.path.join(paths.ROOT, "build", "modded")          # blueprints that need mods: <id>/bp.sbc, mods.json
CACHE = os.path.join(paths.BUILD, "cache", "mods")             # what each blueprint requires
UNKNOWN_TYPES = {"UpgradeModule", "TerminalBlock", "CubeBlock", "Decoy", "ConveyorSorter", "Beacon", "Collector",
                 "Projector", "SensorBlock", "VirtualMass", "SpaceBall"}
MCP = os.path.join(os.path.expanduser("~"), "Projects", "Steam-Workshop-MCP")


def folder(mod_id):
    mod_id = str(mod_id)
    if os.path.isdir(mod_id):
        return mod_id
    for root in (paths.WORKSHOP, COPIES, paths.LOCAL_MODS):
        d = os.path.join(root, mod_id)
        if os.path.isdir(os.path.join(d, "Data")):           # (one without holds nothing to load, so it never hides a copy that does)
            return d
    return None


def _worker(req, timeout=400):
    """The steam-workshop MCP's worker (the Steam client): search, dependencies, download."""
    import subprocess
    py = os.path.join(MCP, ".venv", "Scripts", "python.exe")
    if not os.path.exists(py):
        raise RuntimeError("the steam-workshop MCP isn't installed (%s)" % MCP)
    p = subprocess.run([py, "-m", "steam_workshop_mcp.worker", json.dumps(req)], cwd=MCP, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=timeout)
    mark = "@@STEAM_WORKER_RESULT@@"
    for line in p.stdout.splitlines():
        if line.startswith(mark):
            r = json.loads(line[len(mark):])
            if not r.get("ok"):
                raise RuntimeError(r.get("error"))
            return r["result"]
    raise RuntimeError("no worker result: " + (p.stderr or p.stdout)[-400:])


def required(item_id):
    """[mod ids] a Workshop item requires, from its page (cached; [] when it can't be asked)."""
    item_id = str(item_id)
    cf = os.path.join(CACHE, "required.json")
    try:
        known = json.load(open(cf, encoding="utf-8"))
    except (OSError, ValueError):
        known = {}
    if item_id in known:
        return known[item_id]
    try:
        got = _worker({"op": "dependencies", "item_ids": [item_id]}).get(item_id) or []
    except Exception as e:                                   # noqa: BLE001 - no Steam: the blueprint's mods are guessed
        print("mods: required items of %s unknown: %s" % (item_id, e), file=sys.stderr)
        return []
    known[item_id] = [str(x) for x in got]
    os.makedirs(CACHE, exist_ok=True)
    json.dump(known, open(cf, "w", encoding="utf-8"), indent=1)
    return known[item_id]


def _keep(item_id, src, dst):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    return dst


def fetch(item_id):
    """A Workshop blueprint and its required mods, downloaded (no subscription) and kept (see the module docstring).
    Returns {blueprint: path, mods: [ids], missing: [ids]}."""
    from .convert import readable
    item_id = str(item_id)
    out = {"mods": [], "missing": []}
    for mid in [item_id] + required(item_id):
        have = folder(mid)
        if have is None or mid == item_id:
            try:
                st = _worker({"op": "download", "item_ids": [mid], "timeout": 600}, timeout=700)
                print("mods: downloaded %s: %s" % (mid, str(st)[:160]), file=sys.stderr)
            except Exception as e:                           # noqa: BLE001
                print("mods: download of %s failed: %s" % (mid, e), file=sys.stderr)
        src = os.path.join(paths.WORKSHOP, mid)
        if mid == item_id:
            if not os.path.isdir(src):
                raise SystemExit("error: the blueprint %s didn't download" % mid)
            d = os.path.join(MODDED, mid)
            os.makedirs(d, exist_ok=True)
            bp = next((f for f in os.listdir(src) if f.lower() == "bp.sbc"), None)
            if bp is None:
                legacy = next((f for f in os.listdir(src) if f.endswith(".bin")), None)
                if legacy is None:
                    raise SystemExit("error: no blueprint in %s" % src)
                shutil.copy(readable(os.path.join(src, legacy)), os.path.join(d, "bp.sbc"))
            else:
                shutil.copy(os.path.join(src, bp), os.path.join(d, "bp.sbc"))
            out["blueprint"] = os.path.join(d, "bp.sbc")
            continue
        if os.path.isdir(src):
            _keep(mid, src, os.path.join(COPIES, mid))
            out["mods"].append(mid)
        elif have:
            out["mods"].append(mid)
        else:
            out["missing"].append(mid)
    json.dump(out["mods"] + out["missing"], open(os.path.join(MODDED, item_id, "mods.json"), "w", encoding="utf-8"))
    return out


def files(d):
    """A mod's files that change what the generator reads of it: its definitions and its models (a rebuilt model
    changes the drawn mesh and the dummies the game reads, while its definition may stay the same)."""
    return sorted(glob.glob(os.path.join(d, "Data", "**", "*.sbc"), recursive=True)
                  + glob.glob(os.path.join(d, "Models", "**", "*.mwm"), recursive=True))


def _fingerprint(d):
    h = hashlib.sha1()
    # (its scripts too: they say which of its blocks are WeaponCore's weapons)
    scripts = sorted(glob.glob(os.path.join(d, "Data", "Scripts", "**", "*.cs"), recursive=True))
    for f in files(d) + scripts:
        try:
            st = os.stat(f)
        except OSError:
            if f in scripts:                               # (one that can't be read is skipped, as weaponcore_parts does)
                continue
            raise
        h.update(("%s|%d|%d\n" % (os.path.relpath(f, d), st.st_size, st.st_mtime_ns)).encode("utf-8"))
    return h.hexdigest()


def _scripted(d):
    return bool(glob.glob(os.path.join(d, "Data", "Scripts", "**", "*.cs"), recursive=True))


def weaponcore_parts(d):
    """{block subtype: "turrets" or "fixed guns"} from a mod's WeaponCore part definitions (Data/Scripts/**/*.cs: each
    MountPointDef names its block by SubtypeId; a weapon with an AzimuthPartId other than "None" turns: a turret).
    WeaponCore builds its weapons on conveyor sorters run by its scripts, so the block type alone says nothing."""
    import re
    out = {}
    pat = re.compile(r'SubtypeId\s*=\s*"([^"]+)"(?:(?!SubtypeId).){0,600}?AzimuthPartId\s*=\s*"([^"]*)"', re.S)
    for f in glob.glob(os.path.join(d, "Data", "Scripts", "**", "*.cs"), recursive=True):
        try:
            text = open(f, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        if "MountPointDef" not in text:
            continue
        for sub, az in pat.findall(text):
            out[sub] = "turrets" if az and az.lower() != "none" else "fixed guns"
    return out


RETRY = 300                                       # seconds before a mod that couldn't be read is tried again
_LIBRARIES = {}                                   # {mod folder: (its fingerprint, library()'s answer)}, for this run: the game's own
                                                  # answers are what's kept on disk (seoffline.py), where a new version renews them
_failed = {}                                      # {mod id: (its fingerprint, when it couldn't be read)}


def unread(mod_ids):
    """Whether any of these mods' blocks or models couldn't be read the last time they were asked for."""
    from . import meshpack
    ids = {os.path.basename(os.path.normpath(d)) for d in map(folder, mod_ids) if d}
    return any(i in _failed or i in meshpack.unread_mods for i in ids)


def library(mod_id):
    """({key: definition}, {key: library entry}) of the mod's blocks, or ({}, {}) when it can't be read."""
    from . import blockdefs, catalogue
    d = folder(mod_id)
    if d is None:
        return {}, {}
    mod_id = os.path.basename(os.path.normpath(d))
    fp = _fingerprint(d)
    if _failed.get(mod_id, ("", 0))[0] == fp and time.time() - _failed[mod_id][1] < RETRY:
        return {}, {}
    try:
        mine = blockdefs.mod(d)
    except blockdefs.NoGame:                                 # (not read: tried again later, never kept as "no blocks")
        _failed[mod_id] = (fp, time.time())
        return {}, {}
    _failed.pop(mod_id, None)
    had = _LIBRARIES.get(d)
    if had and had[0] == fp and had[1][0] is mine:           # (blockdefs answers anew once the game or SE Offline changed)
        return had[1]
    scripted = _scripted(d)
    wc = weaponcore_parts(d) if scripted else {}
    known = catalogue.load()
    vanilla_types = {k.split("/")[0] for k, e in known.items() if e.get("source") == "vanilla"}
    lib = {}
    for key, v in sorted(mine.items()):
        guess = catalogue.suggest(key, known)
        t = key.split("/")[0]
        entry = {"grid": v.get("cube_size", "Large"), "size": v.get("size"), "mass": v.get("mass"),
                 "dlcs": v.get("dlcs", []), "ports": len(v.get("conveyor_ports") or []), "airtight": v.get("airtight"),
                 "purposes": guess["purposes"], "family": guess["family"], "themes": guess["themes"],
                 "suggested": guess["why"], "mod": mod_id, "source": "mod %s" % mod_id}
        sub = key.split("/", 1)[1]
        if sub in wc:                                          # a WeaponCore weapon: its part definition says which
            entry["family"] = wc[sub]
            entry["themes"] = []
            entry["weapons"] = "WeaponCore"
            entry["suggested"] = "a WeaponCore %s (its part definition in the mod's scripts)" % wc[sub][:-1]
        elif (t in UNKNOWN_TYPES and scripted) or t not in vanilla_types:
            entry["family"] = "unknown (modded)"
            entry["unknown"] = ("a %s carrying the mod's scripts: what it does is the mod's" % t if t in vanilla_types
                                else "a block type no vanilla block has (%s)" % t)
        if not v.get("public", True):
            entry["excluded"] = "not public (the mod hides it from the build menu)"
        lib[key] = entry
    _LIBRARIES[d] = (fp, (mine, lib))
    return mine, lib
