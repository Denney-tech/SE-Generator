"""The armour shape library the skin fits with: every single-cell armour piece of a grid size, light and heavy,
measured from its real mesh.

  ShapeSet("Large" | "Small")
    occ(sub, fwd, up)     the piece's N^3 occupancy in the grid frame (lib/armorfit's lattice and winding numbers)
    cands                 fitting candidates: (subtype, fwd, up, occupancy), one per distinct occupancy (light
                          pieces first, so a heavy piece is a candidate only when no light one has its shape)
    equivalents[i]        every (subtype, fwd, up) that fills the cell exactly like candidate i (another
                          orientation, another subtype: the style picks among them)
    exact                 occupancy bytes -> candidate index
    heavy_of, light_of    light and heavy twins, paired by identical geometry (not by name)
Occupancies are cached per grid size in build/generator/armour_shapes_<size>.npz (built once from
reference/meshes.json; a few minutes).
"""
import json
import os

import numpy as np

from .. import paths
from ..analyze.model import defs, lib
from ..lib import armorfit

N = armorfit.N
_SETS = {}


def subtypes(size):
    """Single-cell light and heavy armour of a grid size that has a mesh."""
    out = []
    d = defs()
    for key, e in lib().items():
        if e.get("family") in ("light armour", "heavy armour") and e.get("grid") == size and \
                (d.get(key) or {}).get("size") == [1, 1, 1]:
            out.append((key.split("/", 1)[1], e["family"] == "heavy armour"))
    return sorted(out)


def build_cache(size):
    meshes = json.load(open(os.path.join(paths.REFERENCE, "meshes.json"), encoding="utf-8"))
    cell = 2.5 if size == "Large" else 0.5
    pts = armorfit.lattice() * cell
    occ = {}
    for sub, _ in subtypes(size):
        m = meshes.get("CubeBlock/" + sub)
        if not m or not m["tris"]:
            continue
        tris = np.array(m["tris"], float).reshape(-1, 3, 3)
        occ[sub] = np.abs(armorfit.winding(pts, tris)) > 0.5
    path = os.path.join(paths.BUILD, "armour_shapes_%s.npz" % size)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    np.savez_compressed(path, **occ)
    return occ


def load(size):
    path = os.path.join(paths.BUILD, "armour_shapes_%s.npz" % size)
    if os.path.exists(path):
        z = np.load(path)
        return {k: z[k] for k in z.files}
    return build_cache(size)


class ShapeSet:
    def __init__(self, size):
        base = load(size)
        heavy = {s for s, h in subtypes(size) if h}
        pts = armorfit.lattice()
        idx = np.round((pts + 0.5) * N - 0.5).astype(int)
        lookup = {tuple(v): i for i, v in enumerate(idx)}
        self.perm = {}
        for f, u, R in armorfit.orientations():
            q = pts @ R
            qi = np.round((q + 0.5) * N - 0.5).astype(int)
            self.perm[(f, u)] = np.array([lookup[tuple(v)] for v in qi])
        self.base = base
        # twins: a heavy piece with a light piece's exact shape
        by_shape = {}
        for s in sorted(base, key=lambda s: (s in heavy, s)):
            by_shape.setdefault(base[s].tobytes(), []).append(s)
        self.heavy_of, self.light_of = {}, {}
        for group in by_shape.values():
            lights = [s for s in group if s not in heavy]
            heavies = [s for s in group if s in heavy]
            for li in lights:
                if heavies:
                    self.heavy_of[li] = heavies[0]
            for hv in heavies:
                if lights:
                    self.light_of[hv] = lights[0]
        self.heavy = heavy
        # candidates: one per distinct occupancy, light pieces first
        self.cands, self.equivalents, self.exact = [], [], {}
        for s in sorted(base, key=lambda s: (s in heavy, s != "LargeBlockArmorBlock" and s != "SmallBlockArmorBlock", s)):
            for (f, u), p in self.perm.items():
                o = base[s][p]
                k = o.tobytes()
                if k in self.exact:
                    self.equivalents[self.exact[k]].append((s, f, u))
                    continue
                self.exact[k] = len(self.cands)
                self.cands.append((s, f, u, o))
                self.equivalents.append([(s, f, u)])
        self.occ_matrix = np.array([c[3] for c in self.cands])

    def occ(self, sub, fwd, up):
        o = self.base.get(sub)
        return None if o is None else o[self.perm[(fwd, up)]]

    def nearest(self, target, allowed=None):
        """The candidate filling a target occupancy best: exact when one matches, else the least mismatch."""
        i = self.exact.get(target.tobytes())
        if i is not None and (allowed is None or allowed[i]):
            return i, 0.0
        mism = (self.occ_matrix != target[None, :]).mean(1)
        if allowed is not None:
            mism = np.where(allowed, mism, 2.0)
        i = int(np.argmin(mism))
        return i, float(mism[i])


def shapes(size):
    if size not in _SETS:
        _SETS[size] = ShapeSet(size)
    return _SETS[size]
