"""Auto-convert: any file that holds grids, loaded as a blueprint (bp.sbc).

  python -m generator convert <file or folder> [--out DIR] [--prefab NAME]

Formats (detect()):
  blueprint   a ShipBlueprint definitions file (bp.sbc): used as it is
  prefabs     a Prefab definitions file (the game's cargo ships, encounters, respawn ships, stations ...;
              Content/Data/Prefabs): each prefab becomes a blueprint of its own, named after its Id
  zip         a legacy Workshop .bin (a zip holding bp.sbc): unpacked, then converted
  gzip        gzip-compressed XML under an .sbc name (some legacy prefabs): unpacked, then converted
  world       a world save (SANDBOX_0_0_0_.sbs): each group of grids joined by joints becomes a blueprint
              (gamedata.world_blueprints); read as `file.sbs#Name`, else its largest group
  binary      a protobuf file (.sbcB5, the game's compiled cache of a blueprint or prefab): its XML twin
              beside it (bp.sbc, X.sbc) when there is one, else decoded by SE Offline's pb2xml (the
              game's own serializer, run headless)
  folder      a blueprint or prefab folder: bp.sbc, else bp.sbcB5, else its .sbc / .sbcB5 files
A converted prefab is a normal blueprint: the grids unchanged under a ShipBlueprint, so the game can
load it too. Errors are reported (ValueError), never shown as dialogs.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
import zipfile

from . import paths

XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"
XSD_NS = "http://www.w3.org/2001/XMLSchema"
XSI = "{%s}type" % XSI_NS
OFFLINE_BAKER = paths.SE_OFFLINE           # Space Engineers Offline (formerly OfflineBaker): paths.se_offline
ET.register_namespace("xsi", XSI_NS)
ET.register_namespace("xsd", XSD_NS)


def _head(path, n=512):
    with open(path, "rb") as f:
        return f.read(n)


def detect(path):
    if os.path.isdir(path):
        return "folder"
    if zipfile.is_zipfile(path):
        return "zip"
    raw = _head(path)
    if raw[:2] == b"\x1f\x8b":
        return "gzip"
    head = raw.lstrip(b"\xef\xbb\xbf \t\r\n")
    if not head.startswith(b"<"):
        return "binary"
    text = _head(path, 4096)
    if b"ShipBlueprint" in text:
        return "blueprint"
    if b"<Prefabs>" in text or b"MyObjectBuilder_PrefabDefinition" in text:
        return "prefabs"
    if b"MyObjectBuilder_Sector" in text:
        return "world"
    return "xml"


CACHE = os.path.join(paths.BUILD, "cache", "converted")
KEPT_DAYS = 30                             # a converted copy nothing has read for this long is dropped


def _kept(path, what):
    """A folder for what `path` converts to (what: which part of it), the same one while the file is unchanged: the
    copy is made once and read again, instead of a new temporary folder for every read."""
    st = os.stat(path)
    key = hashlib.sha1(("%s|%d|%d|%s" % (os.path.abspath(path), st.st_size, st.st_mtime_ns, what)).encode("utf-8")).hexdigest()
    d = os.path.join(CACHE, key[:16])
    if not os.path.isdir(d):
        os.makedirs(CACHE, exist_ok=True)
        for old in os.scandir(CACHE):
            if time.time() - old.stat().st_mtime > KEPT_DAYS * 86400:
                shutil.rmtree(old.path, ignore_errors=True)
        os.makedirs(d, exist_ok=True)
    os.utime(d)
    return d


def _put(out, data):
    """data written to out whole or not at all (another request may be reading the same copy)."""
    tmp = "%s.%d-%d.part" % (out, os.getpid(), threading.get_ident())
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, out)


def _xml_of_binary(path):
    """An XML file with the binary file's content: its twin beside it, else SE Offline pb2xml."""
    stem = path[:-2] if path.lower().endswith("b5") else path          # X.sbcB5 -> X.sbc
    if stem != path and os.path.exists(stem) and detect(stem) in ("blueprint", "prefabs"):
        return stem
    if not os.path.exists(OFFLINE_BAKER):
        raise ValueError("%s is a binary (.sbcB5) file with no XML beside it, and Space Engineers Offline isn't built "
                         "(%s) to decode it" % (path, OFFLINE_BAKER))
    out = os.path.join(_kept(path, "decoded"), "decoded.sbc")
    if os.path.exists(out):
        return out
    tmp = os.path.join(os.path.dirname(out), "decoding-%d-%d.sbc" % (os.getpid(), threading.get_ident()))
    p = subprocess.run([OFFLINE_BAKER, "pb2xml", path, tmp], capture_output=True, text=True, timeout=600)
    if p.returncode != 0 or not os.path.exists(tmp):
        raise ValueError("Space Engineers Offline couldn't decode %s: %s" % (path, (p.stderr or p.stdout).strip()[-400:]))
    os.replace(tmp, out)
    return out


def _gunzip(path):
    import gzip
    out = os.path.join(_kept(path, "unzipped"), os.path.basename(path))
    if not os.path.exists(out):
        with gzip.open(path) as z:
            _put(out, z.read())
    return out


def xml_file(path):
    """The file as XML text, whatever it holds: gunzipped or decoded from binary when it has to be."""
    kind = detect(path)
    if kind == "binary":
        return xml_file(_xml_of_binary(path))
    if kind == "gzip":
        return xml_file(_gunzip(path))
    return path


DEVICES = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.I)


def safe(name):
    """A name as a folder's: no character Windows refuses, no "." or ".." (another folder), no dot or space at the end
    (Windows drops it), no device's name."""
    n = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().rstrip(". ")
    return ("_" + n if DEVICES.fullmatch(n) else n) or "unnamed"


def work_name(src):
    """A source's folder name under build/: its name made safe; a long one (a build of a build of a build: live steps,
    generation chains) is cut to its tail with a hash of the whole, so paths stay under Windows' limit."""
    import hashlib
    n = safe(src.replace(":", "_").replace("/", "_"))
    if len(n) <= 60:
        return n
    return n[-36:].lstrip("_") + "-" + hashlib.sha1(src.encode("utf-8")).hexdigest()[:10]


def prefab_id(pf):
    """A prefab's name: its Id's Subtype attribute, or (the oldest format) its SubtypeId element."""
    i = pf.find("Id")
    if i is None:
        return None
    return i.get("Subtype") or (i.findtext("SubtypeId") or "").strip() or None


def prefab_grids(pf):
    """A prefab's grids: its CubeGrids list, or (the oldest format) its single CubeGrid."""
    gs = pf.find("CubeGrids")
    if gs is not None:
        return list(gs)
    return [g for g in pf.findall("CubeGrid")]


def prefab_blueprints(path):
    """[(name, blueprint XML bytes)] for every prefab in a Prefab definitions file."""
    root = ET.parse(path).getroot()
    out = []
    for pf in root.iter("Prefab"):
        name = prefab_id(pf) or os.path.splitext(os.path.basename(path))[0]
        grids = prefab_grids(pf)
        if not grids:
            continue
        defs = ET.Element("Definitions")
        bps = ET.SubElement(defs, "ShipBlueprints")
        bp = ET.SubElement(bps, "ShipBlueprint", {XSI: "MyObjectBuilder_ShipBlueprintDefinition"})
        ET.SubElement(bp, "Id", {"Type": "MyObjectBuilder_ShipBlueprintDefinition", "Subtype": name})
        ET.SubElement(bp, "DisplayName").text = "Keen Software House (game prefab)"
        cg = ET.SubElement(bp, "CubeGrids")
        for g in grids:
            cg.append(g)
        out.append((name, b'<?xml version="1.0"?>\n' + ET.tostring(defs, encoding="utf-8", xml_declaration=False)))
    return out


def origin_name(origin):
    """A name for what a file holds, from the file the user gave: its folder for bp.sbc and world saves
    (SANDBOX_0_0_0_.sbs), else its own name."""
    base = os.path.basename(origin.rstrip("/\\"))
    stem = os.path.splitext(base)[0]
    if stem.lower() in ("bp", "sandbox_0_0_0_", "sandbox"):
        folder = os.path.dirname(os.path.abspath(origin))
        if os.path.basename(folder).lower() in ("pc", "xbox", "worlds"):
            folder = os.path.dirname(folder)
        return os.path.basename(folder)
    return stem


def save_mods(world):
    """The Workshop ids of a world save's mods: its Sandbox.sbc's <Mods> list (beside SANDBOX_0_0_0_.sbs). A
    blueprint names no mods, so a grid taken from a save keeps them in mods.json beside its bp.sbc (blockdefs.py)."""
    folder = world if os.path.isdir(world) else os.path.dirname(world)
    for name in ("Sandbox.sbc", "Sandbox_config.sbc"):
        p = os.path.join(folder, name)
        if not os.path.exists(p):
            continue
        text = open(p, encoding="utf-8", errors="ignore").read()
        block = re.search(r"<Mods>(.*?)</Mods>", text, re.S)
        if block:
            return [m for m in re.findall(r"<PublishedFileId>(\d+)</PublishedFileId>", block.group(1)) if m != "0"]
    return []


def to_blueprints(path, out_dir, prefab=None, origin=None):
    """Convert whatever `path` is into blueprint folders under out_dir: [(name, bp.sbc path)]. `origin` is
    the file the user gave (the path before any unzip or decode), for naming."""
    origin = origin or path
    kind = detect(path)
    if kind == "folder":
        for cand in ("bp.sbc", "bp.sbcB5"):
            p = os.path.join(path, cand)
            if os.path.exists(p):
                return to_blueprints(p, out_dir, prefab, origin)
        files = [f for f in sorted(os.listdir(path)) if f.lower().endswith((".sbc", ".sbcb5", ".bin"))]
        seen, out = set(), []
        for f in files:
            stem = os.path.splitext(f)[0]
            if stem in seen:                      # an .sbc and its .sbcB5 twin are one file
                continue
            seen.add(stem)
            try:
                out += to_blueprints(os.path.join(path, f), out_dir, prefab)
            except ValueError:
                continue
        if not out:
            raise ValueError("no blueprint or prefab in %s" % path)
        return out
    if kind == "zip":
        z = zipfile.ZipFile(path)
        names = [n for n in z.namelist() if n.lower().endswith((".sbc", ".sbcb5"))]
        if not names:
            raise ValueError("%s is a zip with no .sbc in it" % path)
        pick = next((n for n in names if n.lower().endswith("bp.sbc")), names[0])
        p = os.path.join(_kept(path, "zip|" + pick), os.path.basename(pick))
        if not os.path.exists(p):
            _put(p, z.read(pick))
        return to_blueprints(p, out_dir, prefab, origin)
    if kind == "binary":
        return to_blueprints(_xml_of_binary(path), out_dir, prefab, origin)
    if kind == "gzip":
        return to_blueprints(_gunzip(path), out_dir, prefab, origin)
    if kind == "world":
        from .gamedata import world_blueprints
        got = world_blueprints(path, out_dir, origin=origin)
        if prefab:
            got = [g for g in got if g[0] == prefab or g[0].endswith(" - " + prefab)]
        if not got:
            raise ValueError("no grids%s in the world %s" % (" named " + prefab if prefab else "", path))
        mods = save_mods(origin if os.path.exists(str(origin)) else path)
        for _, bp in got:                         # the world's mods beside each grid (blockdefs.blueprint_mods reads them)
            with open(os.path.join(os.path.dirname(bp), "mods.json"), "w", encoding="utf-8") as f:
                json.dump(mods, f)
        return got
    if kind == "blueprint":
        root = ET.parse(path).getroot()
        bp = root.find(".//ShipBlueprint")
        i = bp.find("Id") if bp is not None else None
        name = ((i.get("Subtype") or (i.findtext("SubtypeId") or "").strip()) if i is not None else None) or origin_name(origin)
        dest = os.path.join(out_dir, safe(name))
        os.makedirs(dest, exist_ok=True)
        target = os.path.join(dest, "bp.sbc")
        if os.path.abspath(target) != os.path.abspath(path):
            open(target, "wb").write(open(path, "rb").read())
        return [(name, target)]
    if kind == "prefabs":
        out = []
        for name, data in prefab_blueprints(path):
            if prefab and name != prefab:
                continue
            dest = os.path.join(out_dir, safe(name))
            os.makedirs(dest, exist_ok=True)
            target = os.path.join(dest, "bp.sbc")
            open(target, "wb").write(data)
            out.append((name, target))
        if not out:
            raise ValueError("no prefab%s in %s" % (" named " + prefab if prefab else "", path))
        return out
    raise ValueError("%s holds no blueprint or prefab (an XML file of another kind)" % path)


def readable(path):
    """A path blueprint.read can open for any file: blueprints, zips and prefab files as they are (the
    reader handles them), binary files through their XML (the twin, or decoded)."""
    kind = detect(path)
    if kind == "binary":
        return readable(_xml_of_binary(path))
    if kind == "gzip":
        return readable(_gunzip(path))
    if kind == "world":
        return world_group(path)
    if kind == "folder":
        for cand in ("bp.sbc", "bp.sbcB5"):
            if os.path.exists(os.path.join(path, cand)):
                return readable(os.path.join(path, cand))
        raise ValueError("no bp.sbc or bp.sbcB5 in %s" % path)
    return path


def world_group(path, name=None):
    """One group of grids of a world save as a blueprint file (the named one, else the largest)."""
    d = _kept(path, "world|" + (name or ""))
    done = os.path.join(d, "group.txt")                    # (written last: which of the grids it was)
    if os.path.exists(done):
        p = open(done, encoding="utf-8").read()
        if os.path.exists(p):
            return p
    got = to_blueprints(path, d, name)

    def blocks(bp):
        return open(bp, "rb").read().count(b"<MyObjectBuilder_CubeBlock")
    best = max(got, key=lambda g: blocks(g[1]))[1]
    _put(done, best.encode("utf-8"))
    return best


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m generator convert")
    ap.add_argument("path")
    ap.add_argument("--out", default=os.path.join("build", "converted"))
    ap.add_argument("--prefab")
    a = ap.parse_args(argv)
    for name, p in to_blueprints(a.path, a.out, a.prefab):
        print("%-40s %s" % (name, p))
