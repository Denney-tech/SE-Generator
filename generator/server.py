"""The generator's local web UI and API (Flask). Every action here also has a headless command.

  python -m generator serve [--port 8765]        then open http://127.0.0.1:8765/

API
  GET  /api/sources                  loadable sources: the corpus (subscribed Workshop blueprints), local blueprints
  GET  /api/scene?src=...            a source's blocks as instances: {name, grids, keys: {key: {m: [...], c: [...]}}}
  GET  /api/meshes?keys=a,b          packed meshes for those keys: float32 vertices, header JSON in X-Mesh-Index
  GET  /api/schema                   the knob schema (classes, roles, profile knobs) for the knob panel
  GET  /api/analysis?src=...         the phase 1 analysis: {text, report, overlay (rooms, frame)}
  POST /api/upload (file)            load any file with grids: auto-converted to blueprints ({kind, sources})
"""
import json
import os

import numpy as np
from flask import Flask, Response, abort, jsonify, request, send_from_directory

from . import blueprint, meshpack, paths, schema

app = Flask(__name__, static_folder=None)
app.json.sort_keys = False       # keep the schema's stage order (the pipeline order)
_defs = None
_mesh = None


def defs():
    global _defs
    if _defs is None:
        _defs = json.load(open(os.path.join(paths.REFERENCE, "blocks_ext.json"), encoding="utf-8"))
    return _defs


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
    return jsonify(out)


@app.route("/api/scene")
def scene():
    src = request.args.get("src", "")
    try:
        model = blueprint.read(blueprint.find(src))
    except (OSError, StopIteration, ValueError) as e:
        return jsonify({"error": "could not read %s: %s" % (src, e)}), 400
    inst = blueprint.instances(model, defs())
    _, index = mesh_store()
    keys = {}
    for key, rows in inst.items():
        d = defs().get(key)
        keys[key] = {"m": [r[0] for r in rows], "c": [r[1] for r in rows], "cell": rows[0][2],
                     "mesh": key in index, "size": d["size"] if d else [1, 1, 1],
                     "glass": "Window" in key or "Glass" in key}
    return jsonify({"name": model["name"], "author": model["author"], "grids": len(model["grids"]),
                    "blocks": sum(len(g["blocks"]) for g in model["grids"]), "keys": keys})


@app.route("/api/meshes")
def meshes():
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


@app.route("/api/analysis")
def api_analysis():
    from . import analyze, report
    src = request.args.get("src", "")
    try:
        r = analyze.analyse(src, keep_overlay=True)
    except (OSError, StopIteration, ValueError) as e:
        return jsonify({"error": "could not analyse %s: %s" % (src, e)}), 400
    ov = r.pop("overlay", None)
    if r.get("layout"):
        r["layout"].pop("blocks", None)          # per-block rows: the CLI's JSON has them
    body = json.dumps({"text": report.text(r), "overlay": ov, "report": r}, default=report._default)
    return Response(body, mimetype="application/json")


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


@app.route("/api/schema")
def api_schema():
    return jsonify(schema.load())


def serve(port=8765, open_browser=False):
    if open_browser:
        import webbrowser
        webbrowser.open("http://127.0.0.1:%d/" % port)
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
