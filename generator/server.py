"""The generator's local web UI and API (Flask). Every action here also has a headless command.

  python -m generator serve [--port 8765]        then open http://127.0.0.1:8765/

API
  GET  /api/sources                  loadable sources: the corpus (subscribed Workshop blueprints), local blueprints
  GET  /api/scene?src=...            a source's blocks as instances: {name, grids, keys: {key: {m: [...], c: [...]}}}
  GET  /api/meshes?keys=a,b[&lod=N]  meshes for those keys. With complete models dumped (meshpack.dump_models):
                                     X-Mesh-Format 2, the keys' vertices (float32 position, normal, uv) then their
                                     uint32 indices, X-Mesh-Index {key: {v, i, parts}}, X-Mesh-Materials {id: {...}};
                                     else the old triangle soup: float32 positions, X-Mesh-Index {key: [at, n]}
  GET  /api/texture?path=...&size=N  a game texture (a material's path under Content) as PNG, from the local game
                                     install, cached (textures.py); 404 when the game has no such file
  GET  /api/sky?face=i&size=N        a face of the game's sky cube map as PNG (the viewer's Space surroundings)
  GET  /api/schema                   the knob schema (classes, roles, profile knobs) for the knob panel
  GET  /api/analysis?src=...         the phase 1 analysis: {text, report, overlay (rooms, frame)}
  POST /api/upload (file)            load any file with grids: auto-converted to blueprints ({kind, sources})
  GET  /api/design?src=...           a source's design: targets with the source's values, stages, fidelity tiers
  GET  /api/shared?rev=N[&wait=1]    the shared instance (shared.py): {shared, rev, sections newer than N}; held
                                     open until something changes with wait. {shared: false} without --shared-instance
  POST /api/shared {client, sections} sections replaced: every page applies them
  POST /api/build {src, fidelity, stages, targets, symmetric, auto, check, blocks {dlcs, style {global, class, size, grid, family, purpose, type, block}},
                   placement {access, visibility: {global, class, size, grid, style, family, purpose, type, block}}}
                                     build it: built (scene_src, targets, verify, check, log), paused (report,
                                     options) or cant (message)
"""
import collections
import json
import os
import sys
import threading
import time
import traceback

import numpy as np
from flask import Flask, Response, abort, jsonify, request, send_file, send_from_directory

from . import blueprint, meshpack, paths, schema
from . import analyze, design, look as look_mod   # noqa: F401 - imported up front: two request threads
#                                                         importing a package at once can deadlock (seen)

app = Flask(__name__, static_folder=None)
app.json.sort_keys = False       # keep the schema's stage order (the pipeline order)
_defs = None
_mesh = None


def defs():
    """The block definitions: the game's, and every added mod's (catalogue.add_mod)."""
    from .analyze.model import defs as model_defs
    return model_defs()


def mesh_store():
    global _mesh
    if _mesh is None:
        binf, idxf = meshpack.pack()
        _mesh = (np.fromfile(binf, np.float32).reshape(-1, 3), json.load(open(idxf, encoding="utf-8")))
    return _mesh


@app.route("/")
def index():
    return send_from_directory(paths.WEB, "index.html")


@app.route("/<path:name>")
def static_file(name):
    if ".." in name:
        abort(404)
    return send_from_directory(paths.WEB, name)


@app.route("/api/sources")
def sources():
    out = []
    if os.path.exists(paths.CORPUS_SURVEY):
        for r in json.load(open(paths.CORPUS_SURVEY, encoding="utf-8"))["blueprints"]:
            out.append({"src": "corpus:" + r["id"], "name": r["name"] or r["id"], "group": "Workshop corpus",
                        "detail": "%s, %s, %d blocks" % (r["class"], r["grid"], r["blocks"])})
    if os.path.exists(paths.SAMPLE_LIST):
        for r in json.load(open(paths.SAMPLE_LIST, encoding="utf-8"))["blueprints"]:
            if os.path.exists(os.path.join(paths.SAMPLE, r["id"], "bp.sbc")):
                out.append({"src": "sample:" + r["id"], "name": r["title"], "group": "Workshop sample (not subscribed)",
                            "detail": r["class_tag"] or ""})
    if os.path.exists(paths.GAME_LIST):
        for r in json.load(open(paths.GAME_LIST, encoding="utf-8"))["blueprints"]:
            cat = r["categories"][0]
            group = ("Game world starts: " + cat.split(": ", 1)[1]) if cat.startswith("world start") else "Game prefabs: " + cat
            out.append({"src": r["src"], "name": r["name"], "group": group,
                        "detail": "%s, %d blocks" % (r["kind"], r["blocks"])})
    if os.path.isdir(paths.UPLOADS):
        for d in sorted(os.listdir(paths.UPLOADS)):
            conv = os.path.join(paths.UPLOADS, d, "converted")
            for name in sorted(os.listdir(conv)) if os.path.isdir(conv) else []:
                bp = os.path.join(conv, name, "bp.sbc")
                if os.path.exists(bp):
                    out.append({"src": "file:" + bp, "name": name, "group": "Loaded files", "detail": d})
    if os.path.isdir(paths.LOCAL_BLUEPRINTS):
        for d in sorted(os.listdir(paths.LOCAL_BLUEPRINTS)):
            if os.path.exists(os.path.join(paths.LOCAL_BLUEPRINTS, d, "bp.sbc")):
                out.append({"src": "local:" + d, "name": d, "group": "Local blueprints", "detail": ""})
    listed = {r["src"] for r in out}
    for item, name in subscribed():                        # every subscribed blueprint, not only the surveyed corpus
        if "corpus:" + item not in listed:
            out.append({"src": "corpus:" + item, "name": name, "group": "Workshop subscriptions", "detail": item})
    return jsonify(out)


_names = {}                                            # (folder, mtime) -> the blueprint's name


def subscribed():
    """[(workshop id, name)]: the Workshop items on this machine that hold a blueprint (bp.sbc, its binary bp.sbcB5,
    or a legacy .bin), named by the blueprint's Id (read from the file's head; its DisplayName is the author), else
    its id."""
    import html
    import re
    out = []
    if not os.path.isdir(paths.WORKSHOP):
        return out
    for item in os.listdir(paths.WORKSHOP):
        d = os.path.join(paths.WORKSHOP, item)
        try:
            files = os.listdir(d)
        except OSError:
            continue
        low = {f.lower(): f for f in files}
        if not ("bp.sbc" in low or "bp.sbcb5" in low or any(f.endswith("_legacy.bin") for f in files)):
            continue
        key = (d, os.path.getmtime(d))
        if key not in _names:
            name = item
            if "bp.sbc" in low:
                try:
                    head = open(os.path.join(d, low["bp.sbc"]), encoding="utf-8", errors="ignore").read(8192)
                    m = re.search(r'<Id Type="MyObjectBuilder_ShipBlueprintDefinition" Subtype="([^"]+)"', head)
                    name = html.unescape(m.group(1)).strip() if m else item
                except OSError:
                    pass
            _names[key] = name
        out.append((item, _names[key]))
    return sorted(out, key=lambda r: r[1].lower())


def _blueprint_file(src):
    """The shown source as a blueprint file (prefabs, binaries and worlds converted): its path, or raises."""
    work = os.path.join(paths.BUILD, "converted", "save")
    return design.source_blueprint(src, work)


def _safe_name(name):
    import re
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", (name or "").strip()).strip(" .")
    return name[:120]


@app.route("/api/save", methods=["POST"])
def api_save():
    """Save as: {src, name, overwrite} -> the blueprint shown (src: the source, a generation, a working copy) written to
    the game's local blueprints as <name>/bp.sbc, its Id named <name> (its DisplayName, the author, kept), the game's
    cached bp.sbcB5 removed (it would shadow the new file) and the thumbnail carried. 409 {exists} when the folder is
    there and overwrite isn't set."""
    import re
    import shutil
    b = request.get_json(force=True) or {}
    name = _safe_name(b.get("name"))
    if not name:
        return jsonify({"error": "a name is needed"}), 400
    try:
        path = _blueprint_file(b.get("src", ""))
    except (OSError, ValueError, KeyError, StopIteration) as e:
        return jsonify({"error": "could not read %s: %s" % (b.get("src"), e)}), 400
    dest = os.path.join(paths.LOCAL_BLUEPRINTS, name)
    if os.path.exists(os.path.join(dest, "bp.sbc")) and not b.get("overwrite"):
        return jsonify({"exists": True, "name": name, "path": dest}), 409
    os.makedirs(dest, exist_ok=True)
    text = open(path, encoding="utf-8").read()
    # the blueprint's own name, as the game's Save As writes it: its Id (its DisplayName is its author's)
    text = re.sub(r'(<Id Type="MyObjectBuilder_ShipBlueprintDefinition" Subtype=")[^"]*(")',
                  lambda m: m.group(1) + su_escape(name, True) + m.group(2), text, count=1)
    with open(os.path.join(dest, "bp.sbc"), "w", encoding="utf-8") as f:
        f.write(text)
    for stale in ("bp.sbcB5",):
        p = os.path.join(dest, stale)
        if os.path.exists(p):
            os.remove(p)
    thumb = os.path.join(os.path.dirname(path), "thumb.png")
    if os.path.exists(thumb):
        shutil.copyfile(thumb, os.path.join(dest, "thumb.png"))
    return jsonify({"ok": True, "name": name, "path": dest, "src": "local:" + name})


def su_escape(s, attr=False):
    import xml.sax.saxutils as su
    return su.escape(s, {'"': "&quot;"} if attr else {})


@app.route("/api/blueprint-file")
def api_blueprint_file():
    """The blueprint shown, as a download (bp.sbc)."""
    src = request.args.get("src", "")
    try:
        path = _blueprint_file(src)
    except (OSError, ValueError, KeyError, StopIteration) as e:
        return jsonify({"error": "could not read %s: %s" % (src, e)}), 400
    name = _safe_name(request.args.get("name")) or "blueprint"
    return send_file(path, as_attachment=True, download_name=name + ".sbc", mimetype="application/xml")


_frames = {}


def scene_frame(src, path, raw):
    """The design's frame for the render (analyze/frame.py frames(): the main grid's up and forward in the first
    grid's frame, and every grid's), kept per file and its modification time."""
    from .analyze import frame, model as model_mod
    key = (path, os.path.getmtime(blueprint.file_of(path)) if os.path.exists(blueprint.file_of(path)) else 0)
    if key not in _frames:
        try:
            _frames[key] = frame.frames(model_mod.Model(src, raw))
        except Exception as e:                       # noqa: BLE001 - a frame we can't read: the grid's own axes
            _frames[key] = {"scene": {"up": [0, 1, 0], "forward": [0, 0, -1]}, "grids": {}, "error": str(e)}
    return _frames[key]


_scenes = {}                                         # (src, path, mtime) -> (the scene, its mods' prints), the last few


def mods_print(ids):
    """The files of the mods a scene used, as they are now (a mod rebuilt while its blueprint stays the same)."""
    from . import mods as mods_mod
    return tuple(mods_mod._fingerprint(mods_mod.folder(m)) if mods_mod.folder(m) else None for m in ids)


def poses(seen, full, key, d, rows):
    """Moving parts as saved (look.py): {subpart path: [3x4 correction as 12 floats, or None, per instance]}, or
    None when none of these instances moves."""
    entry = full[2]["blocks"].get(key) if full else None
    if not seen or not entry or not entry.get("subparts"):
        return None
    per = [seen.corrections(r[5], entry["subparts"], (d or {}).get("model_offset") or [0, 0, 0]) for r in rows]
    if not any(per):
        return None
    out = {}
    for i, c in enumerate(per):
        for path, m in (c or {}).items():
            out.setdefault(path, [None] * len(rows))[i] = [round(float(v), 5) for v in m[:3].reshape(-1)]
    return out


@app.route("/api/scene")
def scene():
    src = request.args.get("src", "")
    try:
        path = blueprint.find(src)
        stamp = (src, path, os.path.getmtime(blueprint.file_of(path)) if os.path.exists(blueprint.file_of(path)) else 0)
        if stamp in _scenes and mods_print(_scenes[stamp][1]) == _scenes[stamp][2]:
            return jsonify(_scenes[stamp][0])        # the same file and mods unchanged: its scene as built before
        model = blueprint.read(path)
    except (OSError, StopIteration, ValueError) as e:
        return jsonify({"error": "could not read %s: %s" % (src, e)}), 400
    fr = scene_frame(src, path, model)
    _, index = mesh_store()
    full = meshpack.models(0)
    sdefs, modded, ids, unread = mod_scene(path, model)       # the blueprint's mods: their definitions and models
    drawn, tiles, look = set(), {}, None
    from . import screens as screens_mod
    pw = screens_mod.powered(model)
    seen = look_mod.of(path, model, ids, pw)            # as the game draws it: armour, stages, moving parts, lights
    if full:
        index = set(index) | set(full[2]["blocks"])
    if full and seen:
        lower = model_keys()
        tiles, drawn = seen.tiles(model, lambda k: lower.get(k.lower()))

        def look(b):                                 # a part-built block: its construction stage's model
            st = seen.stage(b)
            k = lower.get(("Model/" + st[0]).lower()) if st else None
            return (k, st[1], (sdefs.get(b["key"]) or {}).get("model_offset") or [0, 0, 0]) if k else None
    index = set(index) | modded
    inst = blueprint.instances(model, sdefs, skip=drawn, look=look)
    keys = {}

    def lit(b):
        """(auto, on, offline) emissive parts of a block, as the viewer's Screens setting picks them."""
        return seen.lit(b) if seen and isinstance(b, dict) else (None, None, None)

    def group(key, rows, **extra):
        """Instances by model, skin (a skin swaps the model's textures, so it's drawn apart) and emissive state."""
        by = {}
        for r in rows:
            e = lit(r[5]) if len(r) > 5 else (None, None, None)
            by.setdefault((r[4], json.dumps(e, sort_keys=True)), (e, []))[1].append(r)
        n_ = 0
        for (skin, sig), (e, rs) in by.items():
            k_ = key + ("#" + skin if skin else "") + ("~%d" % n_ if any(e) else "")
            n_ += 1 if any(e) else 0
            keys[k_] = dict(
                {"model": key, "skin": skin, "m": [r[0] for r in rs], "c": [r[1] for r in rs], "k": [r[3] for r in rs],
                 "cell": rs[0][2]}, **{k: (v(rs) if callable(v) else v) for k, v in extra.items()})
            if any(e):
                keys[k_]["emit"] = {"auto": e[0], "on": e[1], "offline": e[2]}

    for key, rows in tiles.items():
        group(key, rows, mesh=True, size=[1, 1, 1], glass=False,
              o=lambda rs: [r[5] for r in rs] if rs[0][5] is not None else None)
    for key, rows in inst.items():
        d = sdefs.get(key)
        group(key, rows, mesh=key in index, size=d["size"] if d else [1, 1, 1],
              glass="Window" in key or "Glass" in key, poses=lambda rs, key=key, d=d: poses(seen, full, key, d, rs))
    used = {v["skin"] for v in keys.values() if v["skin"]}
    skins = {}
    if used:
        skins = {k: v for k, v in look_mod.skins().items() if k in used}
    mat_of = {id(r[5]): r[0] for rows in inst.values() for r in rows}
    scr = screens_mod.listing(model, seen, lambda b: mat_of.get(id(b)))
    out = {"name": model["name"], "author": model["author"], "grids": len(model["grids"]), "screens": scr,
           "blocks": sum(len(g["blocks"]) for g in model["grids"]), "keys": keys,
           "types": len({b["key"] for g in model["grids"] for b in g["blocks"]}),
           "frame": fr["scene"], "frames": {str(k): v for k, v in fr["grids"].items()}, "skins": skins}
    if not unread:                                   # (a mod that couldn't be read is drawn as boxes: not kept so)
        if len(_scenes) > 16:
            _scenes.pop(next(iter(_scenes)))
        _scenes[stamp] = (out, ids, mods_print(ids))
    return jsonify(out)


_stations = {}                                       # (path, mtime) -> the stations answer


@app.route("/api/stations")
def stations():
    """The main grid's stations (the owner, 2026-11-19: "I don't know where station 9 sits"): the slices along the
    axis a stretch cuts (stretch._axis: the forward axis), as a stretch spec names them (--stretch 9:...: station 9).
    {axis, bow (the sign toward the bow), size, R, pos (the main grid in the scene: a cell c sits at R c size + pos),
    stations [{t, lo, hi (the slice's cell bounds), cells}], cuts [{station, score, strict, room, fraction}] (the
    moulded stretch's candidates, best first), zones {zone: [first, last station]} (grow.json beside the blueprint)}.
    The other two axes as a shipwright names them (the owner, 2026-11-19: "is there a similar term and way to do the
    same thing for the x and y axis?"): buttocks (the slices across the width, buttock lines) and waterlines (the
    slices up the height), rows as the stations', on axes width_axis and height_axis (their + side: starboard, up)."""
    src = request.args.get("src", "")
    try:
        path = blueprint.find(src)
        key = (path, os.path.getmtime(blueprint.file_of(path)) if os.path.exists(blueprint.file_of(path)) else 0)
        if key in _stations:
            return jsonify(_stations[key])
        from . import stretch
        from .analyze import frame, model as model_mod
        raw = blueprint.read(path)
        m = model_mod.Model(src, raw)
        fr = frame.analyse(m)
        g = m.main
        k, sign = stretch._axis(fr)
        from .analyze.shell import ship_axes
        _f, u_, r_ = ship_axes(fr)
        kw, ku = int(np.argmax(np.abs(r_))), int(np.argmax(np.abs(u_)))
        if len({k, kw, ku}) < 3:                         # (a stretch along another axis: the two left over)
            kw, ku = [i for i in range(3) if i != k]

        def slices(axis_):
            by = collections.defaultdict(list)
            for c in g.occ:
                by[int(c[axis_])].append(c)
            out_ = []
            for t in sorted(by):
                cs = np.array(by[t])
                out_.append({"t": t, "lo": [int(v) for v in cs.min(0)], "hi": [int(v) for v in cs.max(0)],
                             "cells": len(cs)})
            return out_
        rows = slices(k)
        try:
            cands = [{kk: c[kk] for kk in ("station", "score", "strict", "room", "fraction")}
                     for c in stretch._ranked(m, fr, True)[:12]]
        except Exception:                                # noqa: BLE001 - no candidates: the stations alone
            cands = []
        zones = {}
        try:
            comps = json.load(open(os.path.join(os.path.dirname(blueprint.file_of(path)), "grow.json"), encoding="utf-8"))
            for comp in comps.get("compartments") or []:
                ts = [int(c[k]) for c in comp.get("cells") or []]
                if ts and comp.get("zone"):
                    lo_, hi_ = zones.get(comp["zone"], (min(ts), max(ts)))
                    zones[comp["zone"]] = (min(lo_, min(ts)), max(hi_, max(ts)))
        except (OSError, ValueError):
            pass
        gr = raw["grids"][g.index]
        out = {"axis": "xyz"[k], "bow": sign, "size": gr["size"], "R": np.asarray(gr["R"], float).tolist(),
               "pos": [float(v) for v in gr["pos"]], "stations": rows, "cuts": cands,
               "width_axis": "xyz"[kw], "width_sign": int(np.sign(r_[kw])) or 1, "buttocks": slices(kw),
               "height_axis": "xyz"[ku], "height_sign": int(np.sign(u_[ku])) or 1, "waterlines": slices(ku),
               "zones": {z: list(v) for z, v in zones.items()}}
    except (OSError, StopIteration, ValueError) as e:
        return jsonify({"error": "could not read %s: %s" % (src, e)}), 400
    if len(_stations) > 16:
        _stations.pop(next(iter(_stations)))
    _stations[key] = out
    return jsonify(out)


_mod_meshes = {}                                     # mod id -> its packed models (meshpack.mod_models), as scenes load them


def mod_scene(path, raw):
    """A blueprint's mods for its scene (blockdefs.blueprint_mods): the definitions to place its blocks by (the
    game's, with the mods' over them), the mods' model packs, registered for /api/meshes, the mods' ids, and those of
    them that couldn't be read for it."""
    from . import blockdefs, mods as mods_mod
    keys = {b["key"] for g in raw["grids"] for b in g["blocks"]}
    ids = blockdefs.blueprint_mods(blueprint.file_of(path), keys)
    if not ids:
        return defs(), set(), [], []
    d = dict(defs())
    have, unread = set(), []
    for m in ids:
        full, _ = mods_mod.library(m, unread)
        d.update({k: v for k, v in full.items() if k in keys})
        store = meshpack.mod_models(m, 0, unread)
        if store:
            _mod_meshes[str(m)] = store
            have |= set(store[2]["blocks"])
    return d, have, ids, unread


@app.route("/api/meshes")
def meshes():
    store = meshpack.models(request.args.get("lod", 0, type=int)) or meshpack.models(0)
    if store:
        keys = request.args.get("keys", "").split(",")
        stores = [(None, store)] + [(m, s) for m, s in _mod_meshes.items()]
        return models_response(stores, keys)
    verts, index = mesh_store()
    want = [k for k in request.args.get("keys", "").split(",") if k in index]
    parts, head, at = [], {}, 0
    for k in want:
        a, n = index[k]
        parts.append(verts[a:a + n])
        head[k] = [at, n]
        at += n
    body = np.concatenate(parts).astype(np.float32).tobytes() if parts else b""
    return Response(body, mimetype="application/octet-stream", headers={"X-Mesh-Index": json.dumps(head)})


_model_keys = None


def model_keys():
    """The packed models' "Model/<path>" keys by lower case (the game's paths differ in case)."""
    global _model_keys
    if _model_keys is None:
        full = meshpack.models(0)
        _model_keys = {k.lower(): k for k in (full[2]["blocks"] if full else ()) if k.startswith("Model/")}
    return _model_keys


def models_response(stores, keys):
    """Complete models for these keys: their vertices, then their indices (each key's from 0). stores: [(mod id or
    None, packed models)], the game's first; a key comes from the first store that has it, and a mod's material ids
    are named "<mod>:<i>" so they never meet the game's."""
    if not isinstance(stores, list):
        stores = [(None, stores)]
    vparts, iparts, head, mats, vat, iat = [], [], {}, {}, 0, 0
    for k in keys:
        hit = next(((m, s) for m, s in stores if k in s[2]["blocks"]), None)
        if hit is None:
            continue
        mod, (verts, inds, index) = hit
        b = index["blocks"][k]
        (va, vn), (ia, n) = b["v"], b["i"]
        vparts.append(verts[va:va + vn])
        iparts.append(inds[ia:ia + n])
        parts = [[("%s:%d" % (mod, p[0])) if mod else p[0]] + list(p[1:]) for p in b["parts"]]
        head[k] = {"v": [vat, vn], "i": [iat, n], "parts": parts}
        for p, q in zip(b["parts"], parts):
            mats[q[0]] = index["materials"][p[0]]
        vat += vn
        iat += n
    body = (np.concatenate(vparts).astype(np.float32).tobytes() + np.concatenate(iparts).astype(np.uint32).tobytes()
            if vparts else b"")
    return Response(body, mimetype="application/octet-stream", headers={
        "X-Mesh-Format": "2", "X-Mesh-Index": json.dumps(head), "X-Mesh-Materials": json.dumps(mats),
        "X-Mesh-Vertices": str(vat)})


SKY = r"Textures\BackgroundCube\Final\BackgroundCube.dds"     # the game's sky (Environment.sbc EnvironmentTexture)


@app.route("/api/sky")
def sky():
    """A face of the game's sky (0..5: +X, -X, +Y, -Y, +Z, -Z) as PNG, from the game install, cached."""
    from . import textures
    f = textures.cube_face(SKY, request.args.get("face", 0, type=int), request.args.get("size", 1024, type=int))
    if f is None:
        abort(404)
    r = send_from_directory(os.path.dirname(f), os.path.basename(f), mimetype="image/png")
    r.headers["Cache-Control"] = "max-age=86400"
    return r


@app.route("/api/paint-shader")
def paint_shader():
    """The game's paint shader as the browser compiles it (gameshader.py), read from the install."""
    from . import gameshader
    text = gameshader.paint()
    if text is None:
        abort(404)
    return app.response_class(text, mimetype="text/plain")


@app.route("/api/texture")
def texture():
    from . import textures
    try:
        f = textures.png(request.args.get("path", ""), request.args.get("size", 512, type=int))
    except Exception as e:                           # noqa: BLE001 - a texture Pillow can't decode: the viewer goes without
        import sys
        print("texture %s: %s: %s" % (request.args.get("path"), type(e).__name__, e), file=sys.stderr)
        abort(404)
    if f is None:
        abort(404)
    r = send_from_directory(os.path.dirname(f), os.path.basename(f), mimetype="image/png")
    r.headers["Cache-Control"] = "max-age=86400"
    return r


@app.route("/api/screen")
def screen():
    """A screen's texture (screens.py), by the id its scene listed."""
    from . import screens
    try:
        f = screens.image(request.args.get("id", ""))
    except Exception:                                # noqa: BLE001 - a screen that can't be drawn: the viewer goes without
        traceback.print_exc(file=sys.stderr)
        abort(500)
    if f is None:
        abort(404)
    r = send_from_directory(os.path.dirname(f), os.path.basename(f), mimetype="image/png")
    r.headers["Cache-Control"] = "max-age=86400"
    return r


_analyses = {}


@app.route("/api/analysis")
def api_analysis():
    """A source's analysis and overlay, kept per file and its modification time (`fresh=1` redoes it)."""
    from . import report
    src = request.args.get("src", "")
    try:
        path = blueprint.file_of(blueprint.find(src))
        from . import corrections
        cp = corrections.path(src)                         # a correction is a new analysis
        from . import tuning
        key = (src, os.path.getmtime(path) if os.path.exists(path) else 0, os.path.getmtime(cp) if os.path.exists(cp) else 0,
               os.path.getmtime(tuning.FILE) if os.path.exists(tuning.FILE) else 0)      # applied tuning: a new analysis
    except (OSError, StopIteration, ValueError) as e:
        return jsonify({"error": "could not analyse %s: %s" % (src, e)}), 400
    if key not in _analyses or request.args.get("fresh"):
        try:
            r = analyze.analyse(src, keep_overlay=True)
        except (OSError, StopIteration, ValueError) as e:
            return jsonify({"error": "could not analyse %s: %s" % (src, e)}), 400
        ov = r.pop("overlay", None)
        if r.get("layout"):
            r["layout"].pop("blocks", None)          # per-block rows: the CLI's JSON has them
        _analyses[key] = json.dumps({"text": report.text(r), "overlay": ov, "report": r}, default=report._default)
        while len(_analyses) > 24:                    # the oldest go
            _analyses.pop(next(iter(_analyses)))
    return Response(_analyses[key], mimetype="application/json")


@app.route("/api/upload", methods=["POST"])
def api_upload():
    """A file from the viewer (any blueprint, prefab, world save, .sbcB5, .bin or zip), auto-converted to
    blueprints (convert.py) under build/uploads/<file>/converted/<name>/bp.sbc."""
    from . import convert
    f = request.files.get("file")
    if f is None or not f.filename:
        return jsonify({"error": "no file"}), 400
    name = convert.safe(os.path.basename(f.filename))
    base = os.path.join(paths.UPLOADS, name)
    os.makedirs(base, exist_ok=True)
    src = os.path.join(base, name)
    f.save(src)
    try:
        got = convert.to_blueprints(src, os.path.join(base, "converted"))
    except (ValueError, OSError) as e:
        return jsonify({"error": "could not convert %s: %s" % (f.filename, e)}), 400
    return jsonify({"kind": convert.detect(src), "sources": [{"src": "file:" + p, "name": n} for n, p in got]})


@app.route("/api/design")
def api_design():
    """A source's design (extracted once, cached): its class, stages, and the targets it can be built to, with the
    source's values (the Build panel's table)."""
    from . import design as design_mod, engine
    from .stages import adjust, systems
    src = request.args.get("src", "")
    try:
        d, _ = design_mod.cached(src)
    except (OSError, StopIteration, ValueError, KeyError) as e:
        return jsonify({"error": "could not read the design of %s: %s" % (src, e)}), 400
    m = systems.measure(d, d["anchors"])
    body = {"src": src, "name": d["name"], "class": d["class"], "sub_class": d["sub_class"], "grid": d["grid"],
            "stages": d["stages"], "rows": systems.rows(m), "mass_t": m["mass"] / 1000.0,
            "sun_zones": _sun_zones(d),
            "zone_kits": {z: [list(x) for x in kit] for z, kit in _zone_kits().items()},
            "room_labels": sorted({r.get("label") or "room" for r in (d["plan"].get("rooms") or [])}),
            "machine_hosts": list(adjust.MACHINE_HOSTS),
            "thrusters": {dn: {t: m["thrusters.%s.%s" % (dn, t)] for t in systems.THRUST_TYPES} for dn in systems.DIRS6},
            "release": engine.RELEASE, "tiers": adjust.TIERS,
            "stage_order": ["envelope", "zoning", "placement", "networks", "skin", "finish", "modules", "docked"]}
    # the grid tree, for the selected-grid picker and per-grid fidelity: each grid's role, name, size, block count and
    # the grid whose joint carries it (docked craft have none: they hang off the main grid in the picker)
    count = collections.Counter(a["grid"] for a in d["anchors"])
    body["grid_tree"] = [{"index": g["index"], "role": g["role"], "name": g["name"], "size": g["size"],
                          "blocks": count.get(g["index"], 0), "parent": g.get("parent")} for g in d["grids"]]
    # the ship complement: the docked craft (each with the grids its joints carry), largest first
    from . import reproduce as _rp
    roots = _rp.docked_roots(d)
    names = {g["index"]: g["name"] for g in d["grids"]}
    sizes = {g["index"]: g["size"] for g in d["grids"]}
    body["ships"] = sorted(({"index": r, "name": names.get(r), "size": sizes.get(r), "grids": len(t),
                             "blocks": sum(count.get(i, 0) for i in t)} for r, t in roots.items()),
                           key=lambda x: (-x["blocks"], x["index"]))
    body["blocks"] = block_options(d)
    body["placement"] = placement_options(d)
    from . import report
    return Response(json.dumps(body, default=report._default), mimetype="application/json")


def _zone_kits():
    from .stages import furnish
    return furnish.ZONE_KITS


def _sun_zones(d):
    """The design's sun zones for the Build panel: [{name, count}]."""
    from .stages import furnish, systems
    f, u, r = systems._frame(d)
    gi = next(x["index"] for x in d["grids"] if x["role"] == "main")
    return [{"name": z["name"], "count": z["count"]} for z in furnish.sun_zones(d["anchors"], f, u, r, gi)]


def block_options(d):
    """The Build panel's block knobs: every DLC (the source's use of each), the style sets, and each style layer
    (blockstyle.LEVELS) with the names this design has at it: how many blocks that could change style, their
    styles now, and the styles they can take."""
    import collections
    from . import blockstyle
    from .analyze.model import lib
    used = collections.Counter(x for a in d["anchors"] for x in blockstyle.dlcs_of(a["key"]))
    skins = collections.Counter()
    grid_of = {g["index"]: ("Large" if g["size"] == "large" else "Small", g["role"]) for g in d["grids"]}
    layers = {lv: collections.defaultdict(lambda: {"blocks": 0, "now": collections.Counter(), "can": set()})
              for lv in blockstyle.LEVELS if lv != "global"}
    for a in d["anchors"]:
        m = blockstyle.SKIN.search(a["xml"])
        if m and blockstyle.skin_dlc(m.group(1)):
            skins[blockstyle.skin_dlc(m.group(1))] += 1
        sw = blockstyle.swaps(a["key"])
        if not sw:
            continue
        e = lib().get(a["key"]) or {}
        size, role = grid_of.get(a["grid"], ("Large", "main"))
        names = {"class": [d["class"]], "size": [size], "grid": [role], "family": [e.get("family") or "uncatalogued"],
                 "purpose": e.get("purposes") or [], "type": [a["key"].split("/")[0]], "block": [a["key"]]}
        can = {blockstyle.style_of(x) for x in [a["key"]] + sw}
        for lv, ns in names.items():
            for n in ns:
                x = layers[lv][n]
                x["blocks"] += 1
                x["now"][blockstyle.style_of(a["key"])] += 1
                x["can"] |= can
    return {"dlcs": [dict(x, used=used.get(x["id"], 0), skins_used=skins.get(x["id"], 0)) for x in blockstyle.dlcs()],
            "styles": blockstyle.styles(), "levels": [lv for lv in blockstyle.LEVELS if lv != "global"],
            "layers": {lv: [{"name": n, "blocks": x["blocks"], "now": dict(x["now"]), "can": sorted(x["can"])}
                            for n, x in sorted(v.items(), key=lambda kv: (-kv[1]["blocks"], kv[0]))]
                       for lv, v in layers.items()}}


def placement_options(d):
    """The Build panel's placement rules (stages/exposure.py): the defaults, and each layer's names in this design
    with how many of its blocks the walk reaches and how many are seen, as the source placed them."""
    import collections
    from . import blockstyle
    from .analyze.model import lib
    from .stages import exposure
    m = exposure.measure(d)
    main = next(g for g in d["grids"] if g["role"] == "main")
    rows = {lv: collections.defaultdict(lambda: {"n": 0, "pathable": 0, "visible": 0, "face": 0}) for lv in exposure.LEVELS[1:]}
    for key, v in m.items():
        e = lib().get(key) or {}
        names = {"class": [d["class"]], "size": ["Large" if main["size"] == "large" else "Small"], "grid": ["main"],
                 "style": [blockstyle.style_of(key)] + (["dlc"] if blockstyle.dlcs_of(key) else []),
                 "family": [e.get("family") or "uncatalogued"], "purpose": e.get("purposes") or [],
                 "type": [key.split("/")[0]], "block": [key]}
        for lv, ns in names.items():
            for n in ns:
                for k in ("n", "pathable", "visible", "face"):
                    rows[lv][n][k] += v[k]
    dflt = exposure.defaults()
    for knob, layers in dflt.items():                      # a default set at a name this design hasn't still shows
        for lv, entries in layers.items():
            if lv != "global":
                for n in entries:
                    rows[lv].setdefault(n, {"n": 0, "pathable": 0, "visible": 0, "face": 0})
    from .stages import space
    zones = collections.defaultdict(lambda: {"rooms": 0, "walk": 0, "heights": []})
    for r in space.stats(d):
        z = zones[r["label"]]
        z["rooms"] += 1
        z["walk"] += r["walk"]
        z["heights"].append(r["heights"]["max"])
    learned = {}
    for x in json.load(open(os.path.join(paths.DATA, "knobs.json"), encoding="utf-8"))["zoning"]["knobs"]:
        if x["id"] == "ceiling":
            learned = (x.get("learned") or {}).get("by_zone", {})
    return {"levels": list(exposure.LEVELS[1:]), "defaults": dflt,
            "ceiling": {"default": space.ceiling_default(), "learned": learned,
                        "zones": [{"zone": k, "rooms": v["rooms"], "walk": v["walk"], "max": max(v["heights"]),
                                   "heights": sorted(v["heights"])} for k, v in sorted(zones.items(), key=lambda kv: -kv[1]["walk"])]},
            "layers": {lv: [dict(name=n, **v) for n, v in sorted(r.items(), key=lambda kv: (-kv[1]["n"], kv[0]))]
                       for lv, r in rows.items()},
            "names": {"dlc": "any DLC block", **{x["id"]: x["name"] for x in blockstyle.styles()}}}


_cuts = {}


@app.route("/api/grid-rows")
def api_grid_rows():
    """A docked craft's target rows (the Build panel's table with that craft selected): measured on its own design
    (reproduce.craft_design), the way its own build measures it."""
    from . import design as design_mod, reproduce
    from .stages import systems
    src = request.args.get("src", "")
    try:
        g = int(request.args.get("grid", ""))
        d, out_dir = design_mod.cached(src)
    except (OSError, StopIteration, ValueError, KeyError) as e:
        return jsonify({"error": "could not read the design of %s: %s" % (src, e)}), 400
    roots = reproduce.docked_roots(d)
    if g not in roots:
        return jsonify({"error": "grid %d isn't a docked craft (they are %s)" % (
            g, ", ".join(map(str, sorted(roots))) or "none")}), 400
    dg, _ = reproduce.craft_design(src, g, roots[g], out_dir)
    m = systems.measure(dg, dg["anchors"])
    return jsonify({"grid": g, "name": dg["grids"][0]["name"] if len(roots[g]) == 1 else
                    next((x["name"] for x in d["grids"] if x["index"] == g), None),
                    "rows": systems.rows(m), "mass_t": m["mass"] / 1000.0, "class": dg.get("class")})


@app.route("/api/stretch-cuts")
def api_stretch_cuts():
    """The stations a stretch may cut at: ?src=..&moulded=1[&axis=x+] -> stretch.cuts (cached per source, mode and
    axis; axis: the way the hull grows, default its length)."""
    from . import stretch
    src, moulded = request.args.get("src", ""), request.args.get("moulded") == "1"
    purpose = "bay" if request.args.get("purpose") == "bay" else "room"
    axis = request.args.get("axis") or None
    key = (src, moulded, purpose, axis)
    try:
        if key not in _cuts:
            _cuts[key] = stretch.cuts(src, moulded, purpose, axis)
    except (OSError, ValueError, KeyError) as e:
        return jsonify({"error": str(e)}), 400
    return jsonify(_cuts[key])


@app.route("/api/build", methods=["POST"])
def api_build():
    """Build a design: {src, fidelity, seed, stages {stage: fidelity}, targets {target: spec}, symmetric, auto [..], check,
    stretch {at, by, moulded, fit}, grow {floor, side, symmetry, twin}}.
    Returns reproduce.build's result; a built one carries scene_src, the build as a source to view."""
    from . import report, reproduce
    b = request.get_json(force=True) or {}
    key, why = _claim_build(b.get("src", ""))
    if why:
        return jsonify({"status": "error", "busy": True, "message": why}), 409
    try:
        return _build(b, report, reproduce)
    finally:
        _release_build(key)


_building = {}                     # running builds: {key: (who, since)}; one a source, one in all on a shared instance
_build_lock = threading.Lock()


def _claim_build(src):
    """(key, None) when a build of src may start, (None, why) when one is running: two at once write the same files."""
    from . import shared
    key = "*" if shared.ON else src
    with _build_lock:
        other = _building.get(key)
        if other is None and shared.ON:                    # the command line's, marked in the shared state
            b = shared.busy_now()
            other = (b.get("from"), b.get("since", 0) / 1000.0) if b else None
        if other:
            return None, shared.busy_text({"from": other[0], "since": other[1] * 1000})
        _building[key] = ("a page", time.time())
    if shared.ON:
        shared.set_busy(True, src, "a page")
    return key, None


def _release_build(key):
    from . import shared
    with _build_lock:
        _building.pop(key, None)
    if shared.ON:
        shared.set_busy(False)


def _build(b, report, reproduce):
    _log_build(b, None)
    try:
        # every viewer build is traced (level 1, the panel's Build log detail raises it): build/generator/viewer/trace.log
        r = reproduce.build(**reproduce.from_request(b), trace_level=max(1, int(b.get("trace") or 1)),
                            trace_file=os.path.join(VIEWER_LOG, "trace.log"))
    except (OSError, ValueError, KeyError) as e:
        _log_build(b, {"status": "error", "message": str(e)})
        return jsonify({"status": "error", "message": str(e)}), 400
    except Exception as e:                                # noqa: BLE001 (a fault in the generator: said, and logged)
        traceback.print_exc()
        text = "the generator failed: %s: %s (the server's console has the trace)" % (type(e).__name__, e)
        _log_build(b, {"status": "error", "message": text, "trace": traceback.format_exc()[-4000:]})
        return jsonify({"status": "error", "message": text}), 500
    if r.get("status") == "built":
        r["scene_src"] = "file:" + r["bp"]
        ch = b.get("chain")
        if isinstance(ch, dict) and not b.get("live"):     # a generation of a chain (chains.py): kept in the chain
            from . import chains
            try:
                c = chains.record(ch.get("id"), ch.get("parent"), r["bp"], b, ch.get("source") or b.get("src"),
                                  name=r.get("name"), warnings=len(r.get("warnings") or []))
                r["chain"] = c
                r["bp"] = c["gens"][-1]["bp"]
                r["scene_src"] = c["gens"][-1]["src"]
            except (OSError, ValueError) as e:
                r["chain_error"] = str(e)
                print("chain: %s" % e, file=sys.stderr)
    _log_build(b, r)
    return Response(json.dumps(r, default=report._default), mimetype="application/json")


@app.route("/api/chain")
def api_chain():
    """A generation chain (chains.py): {id, source, gens [{n, parent, src, request, time}]}."""
    from . import chains
    try:
        return jsonify(chains.load(request.args.get("id", "")))
    except ValueError as e:
        return jsonify({"error": str(e)}), 404


VIEWER_LOG = os.path.join(paths.BUILD, "viewer")
RECENTS = 10                       # recent builds kept (pinned ones aside: never cleared automatically)


def _recents_file():
    return os.path.join(VIEWER_LOG, "recents.json")


def _recents():
    try:
        return json.load(open(_recents_file(), encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save_recents(rows):
    os.makedirs(VIEWER_LOG, exist_ok=True)
    tmp = _recents_file() + ".part"
    json.dump(rows, open(tmp, "w", encoding="utf-8"), indent=1)
    os.replace(tmp, _recents_file())


def _summary(req):
    """A recent build's one line: the knobs it changed."""
    bits = []
    st = req.get("stretch") or {}
    if st.get("by"):
        bits.append("stretch %s%s%s" % (st["by"], " moulded" if st.get("moulded") else "",
                                        " (%s)" % "+".join(st["zone"]) if st.get("zone") else ""))
    if st.get("bay"):
        bits.append("bay %s" % st["bay"])
    t = req.get("targets") or {}
    if t:
        bits.append("%d target%s" % (len(t), "" if len(t) == 1 else "s"))
    if req.get("stages"):
        bits.append(", ".join("%s %s" % kv for kv in req["stages"].items()))
    if float(req.get("fidelity", 1)) != 1:
        bits.append("fidelity %s" % req["fidelity"])
    return "; ".join(bits) or "as the source"


def _add_recent(req, res):
    """A built build at the top of the recents (the same settings move up; pinned ones are never dropped)."""
    import hashlib
    import time as time_mod
    rid = hashlib.sha1(json.dumps(req, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    rows = _recents()
    old = next((r for r in rows if r["id"] == rid), None)
    rows = [r for r in rows if r["id"] != rid]
    try:                                                  # the source's own name (a stretch renames the copy)
        from . import design as design_mod
        name = design_mod.cached(req.get("src", ""))[0]["name"]
    except Exception:                                     # noqa: BLE001 - a name is cosmetic
        name = res.get("name") or req.get("src", "")
    rows.insert(0, {"id": rid, "time": time_mod.strftime("%Y-%m-%d %H:%M"), "src": req.get("src"), "name": name,
                    "summary": _summary(req), "request": req, "bp": res.get("bp"),
                    "pinned": bool(old and old.get("pinned"))})
    kept, n = [], 0
    for r in rows:
        if r.get("pinned"):
            kept.append(r)
        elif n < RECENTS:
            kept.append(r)
            n += 1
    _save_recents(kept)


@app.route("/api/recents")
def api_recents():
    """The recent builds, newest first: {id, time, src, name, summary, request, bp, pinned}."""
    return jsonify(_recents())


@app.route("/api/recents/pin", methods=["POST"])
def api_recents_pin():
    b = request.get_json(force=True) or {}
    rows = _recents()
    for r in rows:
        if r["id"] == b.get("id"):
            r["pinned"] = bool(b.get("pinned"))
    _save_recents(rows)
    return jsonify({"ok": True})


def _log_build(req, res):
    """The viewer's builds, for review and replay (python -m generator replay): build/generator/viewer/
    last-request.json (the latest request, as Export settings saves it) and builds.jsonl (a line a build: the
    request, then its outcome: status, blueprint, warnings, the paused report or the error, the log)."""
    import time as time_mod
    from . import report
    os.makedirs(VIEWER_LOG, exist_ok=True)
    if res is None:
        with open(os.path.join(VIEWER_LOG, "last-request.json"), "w", encoding="utf-8") as f:
            json.dump(req, f, indent=1)
        return
    row = {"time": time_mod.strftime("%Y-%m-%d %H:%M:%S"), "request": req, "status": res.get("status"),
           "bp": res.get("bp"), "message": res.get("message"), "report": res.get("report"),
           "warnings": [w.get("text") for w in res.get("warnings") or []], "targets": res.get("targets"),
           "variant": res.get("variant"), "check": res.get("check"), "stretch": res.get("stretch"),
           "log": res.get("log")}
    if res.get("chain"):                                   # the chain and the generation this build became
        row["chain"] = {"id": res["chain"]["id"], "generation": res["chain"]["gens"][-1]["n"]}
    if res.get("status") == "built" and not req.get("live"):   # a live step isn't a recent build of its own
        _add_recent(req, res)
    with open(os.path.join(VIEWER_LOG, "builds.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(row, default=report._default) + "\n")


_LABELS = None


def block_labels():
    """{block key: the game's display name} ("Thrust/LargeBlockLargeThrust": "Large Ion Thruster"), read once from the
    game install (CubeBlocks*.sbc name each block's text id; Localization/MyTexts.resx has the English text). Empty
    when the install isn't there: the menu shows subtype names."""
    global _LABELS
    if _LABELS is not None:
        return _LABELS
    import glob
    import re
    from .paths import GAME_DATA
    out = {}
    try:
        texts = dict(re.findall(r'<data name="([^"]+)"[^>]*>\s*<value>([^<]*)</value>',
                                open(os.path.join(GAME_DATA, "Localization", "MyTexts.resx"), encoding="utf-8").read()))
        for f in glob.glob(os.path.join(GAME_DATA, "CubeBlocks", "*.sbc")):
            body = open(f, encoding="utf-8", errors="replace").read()
            for d in re.findall(r"<Definition[\s>][\s\S]*?</Definition>", body):
                t = re.search(r"<TypeId>([^<]*)</TypeId>", d)
                sub = re.search(r"<SubtypeId>([^<]*)</SubtypeId>|<SubtypeId\s*/>", d)
                n = re.search(r"<DisplayName>([^<]*)</DisplayName>", d)
                if not (t and sub and n):
                    continue
                key = "%s/%s" % (t.group(1).replace("MyObjectBuilder_", ""), sub.group(1) or "")
                label = texts.get(n.group(1), "")
                if label:
                    out.setdefault(key, label)
    except OSError as e:
        print("block names: %s (the build menu shows subtype names)" % e, file=sys.stderr)
    _LABELS = out
    return out


@app.route("/api/catalogue")
def api_catalogue():
    """Build mode's build menu: the public blocks of a grid size, {key, name, label, family, size, dlcs}, by family
    (label: the game's display name, block_labels)."""
    from .analyze.model import defs, lib
    size = request.args.get("size", "Large")
    labels = block_labels()
    out = []
    for k, d in defs().items():
        if d.get("cube_size") != size or d.get("public") is False:
            continue
        e = lib().get(k) or {}
        out.append({"key": k, "name": k.split("/", 1)[1], "label": labels.get(k) or "",
                    "family": e.get("family") or "other", "size": d.get("size"), "dlcs": d.get("dlcs") or []})
    out.sort(key=lambda x: (x["family"], x["label"] or x["name"]))
    return jsonify(out)


@app.route("/api/dlcs-owned")
def api_dlcs_owned():
    """The DLCs this computer's Steam user owns (dlcowned.py: cached; refresh=1 asks Steam again)."""
    from . import dlcowned
    try:
        return jsonify(dlcowned.owned(request.args.get("refresh") == "1"))
    except dlcowned.NotAvailable as e:
        return jsonify({"error": str(e)}), 409


@app.route("/api/blocks")
def api_blocks():
    """Build mode: every grid's blocks (cells, settings) and frame (edit.blocks)."""
    from . import edit
    try:
        return jsonify(edit.blocks(request.args.get("src", "")))
    except (OSError, ValueError, KeyError, StopIteration) as e:
        return jsonify({"error": str(e)}), 400


_layout_reports = {}


def _report(src):
    """A source's analysis with its overlay, kept while its file and the edits beside it stand."""
    path = blueprint.file_of(blueprint.find(src))
    d = os.path.dirname(path)
    key = (src, os.path.getmtime(path)) + tuple(os.path.getmtime(os.path.join(d, n)) if os.path.exists(os.path.join(d, n))
                                                else 0 for n in ("edits.json", "zones.json"))
    if key not in _layout_reports:
        _layout_reports[key] = analyze.analyse(src, keep_overlay=True)
        while len(_layout_reports) > 12:
            _layout_reports.pop(next(iter(_layout_reports)))
    return _layout_reports[key]


@app.route("/api/layout")
def api_layout():
    """Build mode's layout check: the ship shown (src, as edited) against the layout rules of the design it came
    from (base: each kind and its decks, widened by the knobs `allow` = kind=deck or kind=any, comma separated)."""
    from . import layout
    report_of = _report
    src = request.args.get("src", "")
    try:
        allow = [x for x in request.args.get("allow", "").split(",") if x]
        base_rep = report_of(request.args.get("base") or src)
        rules_ = layout.rules(base_rep, allow)
        warnings = layout.check(report_of(src), rules_, base_rep)
    except (OSError, StopIteration, ValueError, KeyError) as e:
        return jsonify({"error": "could not check the layout of %s: %s" % (src, e)}), 400
    return jsonify({"rules": rules_, "warnings": warnings, "allow": allow})


@app.route("/api/autosort", methods=["POST"])
def api_autosort():
    """Build mode's Auto-sort layout: {src (the ship as edited), base, allow: [knobs]} -> the slide edits that move
    each room standing against the layout to a deck its rule allows, and what moved and what was left (autosort.py)."""
    from . import autosort
    b = request.get_json(force=True) or {}
    try:
        return jsonify(autosort.plan(b.get("src", ""), b.get("base") or None, b.get("allow") or ()))
    except (OSError, StopIteration, ValueError, KeyError) as e:
        return jsonify({"error": "could not sort the layout: %s" % e}), 400


@app.route("/api/room")
def api_room():
    """Build mode's room select: the room holding an open cell (walls.room), with the zones painted in it."""
    import collections as _c
    from . import edit, walls
    try:
        path = blueprint.find(request.args.get("src", ""))
        gi = request.args.get("grid", 0, type=int)
        cell = [int(v) for v in request.args.get("cell", "").split(",")]
        r = walls.room(edit._grids(edit._read(path).getroot())[gi], cell)
    except (OSError, ValueError, KeyError, IndexError, StopIteration) as e:
        return jsonify({"error": str(e)}), 400
    mine = {tuple(c) for c in r["cells"]}
    zones = _c.Counter()
    for z in edit.zones_of(path):
        if int(z.get("grid", 0)) == gi:
            zones[z["label"]] += sum(1 for c in z["cells"] if tuple(c) in mine)
    r["zones"] = {k: v for k, v in zones.items() if v}
    r["grid"], r["seed"] = gi, cell
    if request.args.get("analysis"):                       # what the analysis reads there: its rooms over these cells
        try:
            rep = _report(request.args.get("src", ""))
            size = edit.blocks(request.args.get("src", ""))["grids"][gi]["size"]
            at = {}
            for x in (rep.get("overlay") or {}).get("rooms") or []:
                if x.get("grid") is None:
                    for c in x["cells"]:
                        at[tuple(int(round(v / size)) for v in c)] = (x.get("label"), x.get("kind"), x.get("room"), x.get("deck"), len(x["cells"]))
            reads = _c.Counter(at[c] for c in mine if c in at)
            r["reads"] = [{"label": k[0], "kind": k[1], "room": k[2], "deck": k[3], "of": k[4], "cells": n}
                          for k, n in reads.most_common()]
            r["unread"] = len(mine) - sum(reads.values())
        except (OSError, StopIteration, ValueError, KeyError) as e:
            r["reads_error"] = str(e)
    return jsonify(r)


@app.route("/api/edit", methods=["POST"])
def api_edit():
    """Build mode: {src, edits} -> {src: the edited blueprint as a source, notes, manual}."""
    from . import edit
    b = request.get_json(force=True) or {}
    try:
        path, notes, manual = edit.apply(b.get("src", ""), b.get("edits") or [])
    except (OSError, ValueError, KeyError, StopIteration) as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"src": "file:" + path, "notes": notes, "manual": manual})


@app.route("/api/validate", methods=["POST"])
def api_validate():
    """Build mode's Validate build: {base, src} -> validate.validate's checks and repairs (as edits)."""
    from . import validate
    b = request.get_json(force=True) or {}
    try:
        r = validate.validate(b.get("base", ""), b.get("src", ""))
        if b.get("source"):                              # live mode: what the ship keeps from its source, reported
            from . import design as design_mod, verify
            _, od = design_mod.cached(b["source"])
            ok, lines = verify.variant_check(blueprint.find(b["src"]),
                                             design_mod.source_blueprint(b["source"], os.path.join(od, "source")),
                                             grow=True, furnished=9999)
            changed = [l.strip() for l in lines if "(source" in l]
            r["checks"].append({"name": "against the source", "ok": ok, "state": "ok" if ok else "problem",
                                "detail": "rooms, walk and conveyor networks hold as in the source (grown where it "
                                          "grew)" if ok else "changed: " + "; ".join(" ".join(c.split()) for c in changed)})
        return jsonify(r)
    except (OSError, ValueError, KeyError, StopIteration) as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/corrections", methods=["GET", "POST"])
def api_corrections():
    """The owner's corrections to a source's analysis (corrections.py). GET ?src=: the list. POST {src, kind: "room
    kind", room: index, value: label | null}: a room's label set or taken back; the next analysis has it."""
    from . import corrections
    if request.method == "GET":
        return jsonify(corrections.load(request.args.get("src", "")))
    b = request.get_json(force=True) or {}
    try:
        kind = b.get("kind")
        if kind in ("room kind", "signage"):
            row = {"kind": kind, "at": corrections.room_cell(b.get("src", ""), int(b.get("room"))), "value": b.get("value")}
        elif kind == "rooms join" and b.get("at") is not None:   # {at, value: null}: a join taken back
            row = {"kind": kind, "at": [int(v) for v in b["at"]], "value": None}
        elif kind == "rooms join":                         # {room, other}: the two rooms are one
            src = b.get("src", "")
            row = {"kind": kind, "at": corrections.room_cell(src, int(b.get("room"))),
                   "value": corrections.room_cell(src, int(b.get("other"))) if b.get("value", True) is not None else None}
        elif kind in ("area", "section", "level"):         # {at: a cell (the plan gives one), value}
            row = {"kind": kind, "at": [int(v) for v in b.get("at")], "value": b.get("value")}
        else:
            row = {"kind": b.get("kind"), "subject": b.get("subject"), "value": b.get("value")}
        return jsonify(corrections.put(b.get("src", ""), row))
    except (OSError, ValueError, KeyError, TypeError, StopIteration) as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/tuning", methods=["GET", "POST"])
def api_tuning():
    """Tuning the analysis from the owner's corrections (tuning.py). GET: the knobs, their values now and the tuned
    ones. POST {action: preview}: what each knob's candidates would do (it runs the analysis: tens of seconds);
    {action: apply, knob, value}; {action: reset, knob?}."""
    from . import tuning
    if request.method == "GET":
        return jsonify({"knobs": {k: {"label": v[0], "candidates": list(v[1])} for k, v in tuning.KNOBS.items()},
                        "now": tuning.current(), "tuned": tuning.load()})
    b = request.get_json(force=True) or {}
    try:
        if b.get("action") == "preview":
            return jsonify(tuning.preview_apart())
        if b.get("action") == "apply":
            return jsonify({"tuned": tuning.apply(b["knob"], b["value"])})
        if b.get("action") == "reset":
            return jsonify({"tuned": tuning.reset(b.get("knob"))})
        return jsonify({"error": "action: preview, apply or reset"}), 400
    except (KeyError, ValueError, TypeError) as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/shared", methods=["GET", "POST"])
def api_shared():
    """The shared instance's state (shared.py): pages and the command line read and post its sections."""
    from . import shared
    if not shared.ON:
        return jsonify({"shared": False})
    if request.method == "POST":
        b = request.get_json(force=True) or {}
        rev, refused = shared.update(str(b.get("client") or "?"), b.get("sections") or {}, b.get("bases"))
        return jsonify({"shared": True, "rev": rev, "refused": refused})
    try:
        rev = int(request.args.get("rev", -1))
    except ValueError:
        rev = -1
    return jsonify(shared.changes(rev, wait=request.args.get("wait") == "1"))


@app.route("/api/schema")
def api_schema():
    from . import blockstyle
    sc = schema.load()
    sc["styles"] = blockstyle.styles()
    sc["dlcs"] = blockstyle.dlcs()
    return jsonify(sc)


def serve(port=8765, open_browser=False, shared_instance=False, host="127.0.0.1"):
    """host: the address served on. 127.0.0.1 (the default) is this computer only; 0.0.0.0 is every network it's on.
    The server has no sign-in: whoever reaches it can load files, build and edit."""
    import socket
    with socket.socket() as s:                            # one server a port: a second would answer some requests
        s.settimeout(0.5)                                 # with old code
        if s.connect_ex(("127.0.0.1", port)) == 0:
            sys.stderr.write("error: something already answers on port %d (an earlier viewer server?): stop it, or "
                             "serve on another port (--port N)\n" % port)
            raise SystemExit(2)
    if shared_instance:
        from . import shared
        shared.start(port)
        print("shared instance: every page on this server shows the same thing (python -m generator shared)")
    if open_browser:
        import webbrowser
        webbrowser.open("http://127.0.0.1:%d/" % port)
    if host != "127.0.0.1":
        print("serving on %s:%d: reachable from other computers, with no sign-in" % (host, port))
    from . import seoffline
    threading.Thread(target=seoffline.warm, daemon=True).start()     # the game's engine up before the first scene asks
    app.run(host=host, port=port, debug=False, threaded=True)
