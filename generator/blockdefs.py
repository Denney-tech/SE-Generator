"""Block definitions: the installed game's, and the mods' a blueprint uses, as the game itself holds them (the owner,
2026-10-09: the generator expects Space Engineers to be installed and reads its definitions directly).

Two Space Engineers Offline commands, cached until the game or a mod changes (seoffline.run), give one dict a block:
dump-blocks-ext (the loaded definition: BlockDump.cs) and dump-block-facts (what a live block answers: BlockFacts.cs).

  game()                 {key: definition} for the installed game
  mod(mod_id)            {key: definition} for the blocks one mod defines
  mod_index()            {key: [mod ids]}: which downloaded mods define each block (a blueprint names no mods)
  blueprint_mods(path, keys)   a blueprint's mods: mods.json beside it (a save's mod list, written by the
                         converter), else the downloaded mods defining the blocks the game doesn't
  mirrors()              {symmetry kind: {"X" | "Y" | "Z": {"Fwd,Up": "Fwd,Up"}}}: symmetry mode's poses
  mount(key)             {Front | Back | Left | Right | Top | Bottom: share of the face its mount points cover}
  meshes()               {key: {model_offset, source, tris}}: every block's lowest-detail triangles (model space, metres)
  orientation()          per-face use, seats, flames (lib/orientation.py's profile of each block)
  definition = {cube_size, size, center, mass, public, model, model_offset, dlcs, dummies, stats, airtight (the
                definition's IsAirTight), pressurized {"i,j,k": {always, closed}}, conveyor_ports [{cell, dir, small}],
                display_name, mount {dir: share}, mount_sides [dirs], components [[name, count]],
                seals {"i,j,k": [dirs]} (the faces that hold air, a door closed), sealed (True: every one; False: none),
                upgrades [{cell, dir}], mirror (its symmetry kind), mirror_block, live (its source)}
"""
import glob
import hashlib
import json
import os
import xml.etree.ElementTree as ET

from . import paths, seoffline

CACHE = os.path.join(paths.BUILD, "cache", "blockdefs")
FACES = {"Forward": "Front", "Backward": "Back", "Left": "Left", "Right": "Right", "Up": "Top", "Down": "Bottom"}
VERSION = 5                                       # the reader's own version: a change to it re-reads every cache


class NoGame(RuntimeError):
    """The game's answers can't be had: Space Engineers or Space Engineers Offline is missing (doctor says which)."""


def _ask(command, mods=()):
    got = seoffline.run(command, mods)
    if got is None:
        raise NoGame("%s: %s. The generator reads every block from the installed game: run `python -m generator doctor`"
                     % (command, seoffline.last_error))
    return got


def _merge(ext, facts, source):
    out = {}
    for key, d in ext.items():
        f = facts.get(key) or {}
        seals = f.get("seals") or {}
        whole = d["size"][0] * d["size"][1] * d["size"][2]
        out[key] = dict(d, key=key, display_name=f.get("name"), mount=f.get("mount") or {}, mount_sides=sorted(f.get("mount") or {}),
                        components=f.get("components") or [], seals=seals, upgrades=f.get("upgrades") or [],
                        sealed=False if not seals else True if len(seals) == whole and all(len(x) == 6 for x in seals.values()) else None,
                        mirror=f.get("mirror"), mirror_block=f.get("mirror_block"), live=source)
    return out


_MERGED = {}                                      # source -> (the two answers it was made of, the definitions)
_MIRRORS = {}                                     # every symmetry kind met so far, the mods' too


def _defs(source, mods=(), only=lambda d: True):
    ext, facts = _ask("dump-blocks-ext", mods), _ask("dump-block-facts", mods)
    had = _MERGED.get(source)
    if had is None or had[0] is not ext or had[1] is not facts:
        had = _MERGED[source] = (ext, facts, _merge({k: d for k, d in ext.items() if only(d)}, facts["blocks"], source))
        _MIRRORS.update(facts["mirrors"])
    return had[2]


def game():
    """The installed game's blocks (another dict once the game's files changed since it was last asked)."""
    return _defs("game")


def mod(mod_id):
    from . import mods
    d = mods.folder(mod_id) or os.path.join(paths.WORKSHOP, str(mod_id))
    return _defs("mod %s" % os.path.basename(os.path.normpath(d)), (d,), lambda x: x.get("mod")) \
        if os.path.isdir(os.path.join(d, "Data")) else {}


def mirrors():
    game()
    return _MIRRORS


def mount(key):
    got = (game().get(key) or {}).get("mount")
    return {n: got.get(d, 0.0) for d, n in FACES.items()} if got is not None else {}


def meshes():
    return _ask("dump-meshes")


def _kept(name, stamp, make):
    """Something worked out of the game's answers, kept on disk while they're the same."""
    cf = os.path.join(CACHE, name + ".json")
    try:
        c = json.load(open(cf, encoding="utf-8"))
        if c.get("fingerprint") == stamp:
            return c["data"]
    except (OSError, ValueError, KeyError):
        pass
    data = make()
    os.makedirs(CACHE, exist_ok=True)
    with open(cf + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"fingerprint": stamp, "data": data}, fh)
    os.replace(cf + ".tmp", cf)
    return data


_ORIENT = None


def orientation():
    global _ORIENT
    if _ORIENT is None:
        from .lib import orientation as reader
        stamp = "%d|%s" % (VERSION, seoffline._fingerprint("dump-meshes", ()))
        _ORIENT = _kept("orientation", stamp, lambda: reader.profiles(game(), meshes(), mount))
    return _ORIENT


def _files(root):
    return sorted(glob.glob(os.path.join(root, "**", "*.sbc"), recursive=True))


def _fingerprint(files):
    h = hashlib.sha1(("blockdefs %d|" % VERSION).encode("utf-8"))
    for f in files:
        try:
            st = os.stat(f)
        except OSError:
            continue
        h.update(("%s|%d|%d\n" % (f, st.st_size, st.st_mtime_ns)).encode("utf-8"))
    return h.hexdigest()


def _has_blocks(f):
    try:
        with open(f, encoding="utf-8", errors="ignore") as fh:
            return "<CubeBlocks" in fh.read()
    except OSError:
        return False


def _ids(root):
    """The ids of the blocks a mod's files define (which mod a block is from: the definitions are the game's to read)."""
    files = [f for f in _files(root) if "cubeblock" in os.path.basename(f).lower() or _has_blocks(f)]

    def read():
        out = set()
        for f in files:
            try:
                top = ET.parse(f).getroot()
            except (ET.ParseError, OSError):
                continue
            for el in top.iter("Definition"):
                i = el.find("Id")
                if el.find("CubeSize") is not None and i is not None:
                    out.add("%s/%s" % ((i.get("Type") or i.findtext("TypeId") or "").strip().replace("MyObjectBuilder_", ""),
                                       (i.get("Subtype") or i.findtext("SubtypeId") or "").strip()))
        return sorted(out)
    return _kept("ids-" + os.path.basename(os.path.dirname(root)), _fingerprint(files), read)


def mod_index():
    """{key: [mod ids]} over every downloaded Workshop mod with block definitions, then every local mod (the game's
    Mods folder; named by folder), each cached by its files. A block both define resolves to the Workshop's."""
    out = {}
    for root in (paths.WORKSHOP, paths.LOCAL_MODS):
        if not os.path.isdir(root):
            continue
        for item in sorted(os.listdir(root)):
            data = os.path.join(root, item, "Data")
            if os.path.isdir(data):
                for key in _ids(data):
                    out.setdefault(key, []).append(item)
    return out


def blueprint_mods(path, keys):
    """The mods a blueprint uses: mods.json beside it ([workshop ids], a save's list), else the downloaded mods that
    define its blocks the game doesn't. Blueprints don't record their mods themselves."""
    side = os.path.join(os.path.dirname(path or ""), "mods.json")
    if path and os.path.exists(side):
        try:
            return [str(x) for x in json.load(open(side, encoding="utf-8"))]
        except (OSError, ValueError):
            pass
    g = game()
    missing = {k for k in keys if k not in g}
    if not missing:
        return []
    idx = mod_index()
    return sorted({m for k in missing for m in idx.get(k, ())[:1]})
