"""Packs the block meshes (reference/meshes.json, from OfflineBaker dump-meshes) for the browser viewer.

  build/generator/meshes.bin    float32 triangle vertices, block frame, model offset applied (metres)
  build/generator/meshes.json   {key: [first vertex, vertex count]}

Blocks without a mesh are drawn as boxes of their size by the viewer.
"""
import json
import os

import numpy as np

from . import paths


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
