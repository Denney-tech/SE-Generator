"""Packs the block meshes (reference/meshes.json, from SE Offline dump-meshes) for the browser viewer.

  build/generator/meshes.bin    float32 triangle vertices, block frame, model offset applied (metres)
  build/generator/meshes.json   {key: [first vertex, vertex count]}

Blocks without a mesh are drawn as boxes of their size by the viewer.

Complete models (SE Offline dump-models: full detail, subparts in their default pose, normals, UVs, materials) are
dumped per detail level by dump_models() into build/generator/models-lodN, from the local game install, and packed
by models() into indexed buffers the viewer fetches per block:
  packed.bin    per vertex float32 position (3), normal (3), uv (2); then uint32 triangle indices
  packed.json   {"materials": [...], "blocks": {key: {"v": [first, count], "i": [first, count] (into the index
                 run), "parts": [[material, first index, index count, subpart path], ...], "subparts": [...]}}}
"""
import json
import os
import subprocess
import sys

import numpy as np

from . import paths

LODS = (0, 2, 3)                           # the levels worth keeping: the game's LOD1 is mostly LOD0 again
STRIDE = 8                                 # floats a vertex: position, normal, uv


def pack(force=False):
    os.makedirs(paths.BUILD, exist_ok=True)
    binf = os.path.join(paths.BUILD, "meshes.bin")
    idxf = os.path.join(paths.BUILD, "meshes.json")
    src = os.path.join(paths.REFERENCE, "meshes.json")
    if not force and os.path.exists(binf) and os.path.getmtime(binf) >= os.path.getmtime(src):
        return binf, idxf
    meshes = json.load(open(src, encoding="utf-8"))
    chunks, index, at = [], {}, 0
    for key, m in sorted(meshes.items()):
        t = np.asarray(m["tris"], np.float32).reshape(-1, 3)
        t = t + np.asarray(m.get("model_offset", [0, 0, 0]), np.float32)
        chunks.append(t)
        index[key] = [at, len(t)]
        at += len(t)
    np.concatenate(chunks).astype(np.float32).tofile(binf)
    json.dump(index, open(idxf, "w", encoding="utf-8"))
    return binf, idxf


def models_dir(lod):
    return os.path.join(paths.BUILD, "models-lod%d" % lod)


def dump_models(lods=LODS):
    """Dump complete block models from the game install with SE Offline, one directory a detail level, with each
    armour face tile and edge model on its own ("Model/<path>"), and the armour tables (armor.py)."""
    from .convert import OFFLINE_BAKER
    if not os.path.exists(OFFLINE_BAKER):
        raise SystemExit("error: Space Engineers Offline isn't built (%s; dotnet build -c Release in ~/Projects/SE-Offline, or python -m generator doctor): it reads the game's models" % OFFLINE_BAKER)
    for lod in lods:
        out = models_dir(lod)
        r = subprocess.run([OFFLINE_BAKER, "dump-models", out, "--lod", str(lod)], capture_output=True, text=True)
        sys.stderr.write(r.stderr)
        if r.returncode != 0:
            raise SystemExit("error: dump-models --lod %d failed (%d): %s" % (lod, r.returncode, r.stdout[-400:]))
        print(r.stdout.strip().splitlines()[-1])
        _stores.pop(lod, None)
        models(lod)
    from . import armor
    armor.dump()                                     # where armour tiles and edges go (armor.py)


_stores = {}


def models(lod=0, force=False):
    """The packed models of a detail level: (vertices float32 [n, STRIDE], indices uint32, index) or None when
    that level hasn't been dumped."""
    if lod in _stores and not force:
        return _stores[lod]
    d = models_dir(lod)
    src_bin, src_idx = os.path.join(d, "models.bin"), os.path.join(d, "models.json")
    binf, idxf = os.path.join(d, "packed.bin"), os.path.join(d, "packed.json")
    if os.path.exists(src_bin) and (force or not os.path.exists(binf) or os.path.getmtime(binf) < os.path.getmtime(src_bin)):
        _pack_models(src_bin, src_idx, binf, idxf)
        os.remove(src_bin)                               # the dump's triangle soup: packed, not needed again
        os.remove(src_idx)
    if not os.path.exists(binf):
        return None
    index = json.load(open(idxf, encoding="utf-8"))
    raw = np.memmap(binf, np.uint8, "r")                 # read as blocks are asked for
    nv = index["vertices"]
    verts = raw[:nv * STRIDE * 4].view(np.float32).reshape(-1, STRIDE)
    inds = raw[nv * STRIDE * 4:].view(np.uint32)
    _stores[lod] = (verts, inds, index)
    return _stores[lod]


def _pack_models(src_bin, src_idx, binf, idxf):
    """Triangle soup to indexed buffers: identical vertices of a block shared, the model offset applied."""
    src = json.load(open(src_idx, encoding="utf-8"))
    soup = np.memmap(src_bin, np.float32, "r").reshape(-1, STRIDE)
    vchunks, ichunks, blocks, vat, iat = [], [], {}, 0, 0
    for key, b in sorted(src["blocks"].items()):
        if not b["parts"]:
            continue
        first = b["parts"][0]["first"]
        count = sum(p["count"] for p in b["parts"])
        tri = np.array(soup[first:first + count])
        tri[:, :3] += np.asarray(b["model_offset"], np.float32)
        uniq, inv = np.unique(tri, axis=0, return_inverse=True)
        vchunks.append(uniq.astype(np.float32))
        ichunks.append(inv.reshape(-1).astype(np.uint32))
        parts = [[p["m"], p["first"] - first, p["count"], p.get("sub", "")] for p in b["parts"]]
        blocks[key] = {"v": [vat, len(uniq)], "i": [iat, len(inv)], "parts": parts, "subparts": b["subparts"],
                       "source": b["source"]}
        vat += len(uniq)
        iat += len(inv)
    with open(binf + ".tmp", "wb") as f:
        for c in vchunks:
            f.write(c.tobytes())
        for c in ichunks:
            f.write(c.tobytes())
    json.dump({"vertices": vat, "indices": iat, "materials": src["materials"], "blocks": blocks},
              open(idxf + ".tmp", "w", encoding="utf-8"))
    try:
        os.replace(binf + ".tmp", binf)
        os.replace(idxf + ".tmp", idxf)
    except PermissionError:
        raise SystemExit("error: %s is in use (a running viewer reads it): stop the viewer and run "
                         "'python -m generator models' again" % binf)
