"""Armour shape fitting: pick the armour block and orientation that best fills each hull cell.

Each armour shape's solid volume is measured once from its real mesh (reference/meshes.json,
assembled from the game's topology tiles) on an N x N x N lattice of sample points in its
cell, using the generalised winding number (robust to the small seams between tiles). The
lattice is symmetric, so the 24 block orientations are exact permutations of it.

fit(target) takes a boolean N^3 occupancy of the wanted hull inside one grid cell (grid frame,
axes X right, Y up, Z backward) and returns (subtype, forward, up, mismatch).
"""

import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))            # the repository root (generator/lib -> ../..)
MESHES = os.path.join(ROOT, "reference", "meshes.json")
CACHE = os.path.join(ROOT, "build", "armor_occupancy.npz")

N = 8
DIRS = {"Forward": (0, 0, -1), "Backward": (0, 0, 1), "Left": (-1, 0, 0), "Right": (1, 0, 0),
        "Up": (0, 1, 0), "Down": (0, -1, 0)}

# Light armour shapes the fitter may use (the III uses most of these).
SHAPES = [
    "LargeBlockArmorBlock",
    "LargeBlockArmorSlope",
    "LargeBlockArmorCorner",
    "LargeBlockArmorCornerInv",
    "LargeBlockArmorSlope2Base",
    "LargeBlockArmorSlope2Tip",
    "LargeBlockArmorCorner2Base",
    "LargeBlockArmorCorner2Tip",
    "LargeBlockArmorInvCorner2Base",
    "LargeBlockArmorInvCorner2Tip",
    "LargeBlockArmorSlopedCorner",
    "LargeBlockArmorSlopedCornerBase",
    "LargeBlockArmorSlopedCornerTip",
    "LargeBlockArmorCornerSquare",
    "LargeBlockArmorCornerSquareInverted",
    "LargeHalfArmorBlock",
    "LargeHalfSlopeArmorBlock",
]


def basis(fwd, up):
    f = np.array(DIRS[fwd], float)
    u = np.array(DIRS[up], float)
    return np.column_stack([np.cross(f, u), u, -f])


def orientations():
    out = []
    for f in DIRS:
        for u in DIRS:
            if np.dot(DIRS[f], DIRS[u]) == 0:
                out.append((f, u, basis(f, u)))
    return out


def lattice():
    t = (np.arange(N) + 0.5) / N - 0.5          # cell units, centred
    g = np.stack(np.meshgrid(t, t, t, indexing="ij"), -1).reshape(-1, 3)
    return g


def winding(points, tris):
    """Generalised winding number of each point w.r.t. a triangle soup (Jacobson et al.)."""
    w = np.zeros(len(points))
    for chunk in range(0, len(tris), 4096):
        T = tris[chunk:chunk + 4096]
        a = T[None, :, 0, :] - points[:, None, :]
        b = T[None, :, 1, :] - points[:, None, :]
        c = T[None, :, 2, :] - points[:, None, :]
        la, lb, lc = (np.linalg.norm(v, axis=-1) for v in (a, b, c))
        det = np.einsum("pti,pti->pt", a, np.cross(b, c))
        den = (la * lb * lc + np.einsum("pti,pti->pt", a, b) * lc
               + np.einsum("pti,pti->pt", b, c) * la + np.einsum("pti,pti->pt", c, a) * lb)
        w += 2 * np.arctan2(det, den).sum(1)
    return w / (4 * np.pi)


def build_cache():
    data = json.load(open(MESHES, encoding="utf-8"))
    pts = lattice() * 2.5
    occ = {}
    for s in SHAPES:
        m = data.get("CubeBlock/" + s)
        if not m or not m["tris"]:
            print("armorfit: no mesh for", s)
            continue
        tris = np.array(m["tris"], float).reshape(-1, 3, 3)
        w = winding(pts, tris)
        occ[s] = np.abs(w) > 0.5
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    np.savez_compressed(CACHE, **occ)
    return occ


def load():
    if os.path.exists(CACHE):
        z = np.load(CACHE)
        return {k: z[k] for k in z.files}
    return build_cache()


class Fitter:
    def __init__(self, shapes=None):
        base = load()
        pts = lattice()
        idx = np.round((pts + 0.5) * N - 0.5).astype(int)
        lookup = {tuple(v): i for i, v in enumerate(idx)}
        self.cands = []      # (subtype, fwd, up, occupancy in grid frame)
        self.all = {}        # subtype -> [(fwd, up, occupancy)] for all 24 orientations
        seen = set()
        for s, occ in base.items():
            if shapes and s not in shapes:
                continue
            for f, u, R in orientations():
                # grid point p is inside iff R^T p is inside the shape (block frame)
                q = pts @ R            # rows: R^T p
                qi = np.round((q + 0.5) * N - 0.5).astype(int)
                perm = np.array([lookup[tuple(v)] for v in qi])
                o = occ[perm]
                self.all.setdefault(s, []).append((f, u, o))
                key = (s, o.tobytes())
                if key in seen:
                    continue
                seen.add(key)
                self.cands.append((s, f, u, o))
        self.occ = np.array([c[3] for c in self.cands])
        self.frac = self.occ.mean(1)

    def restrict(self, allowed):
        """Only candidates allowed(subtype, fwd, up) are fitted (the owner's tip rule: tips point only
        forward or backward, see skin.py)."""
        self.mask = np.array([bool(allowed(s, f, u)) for s, f, u, _ in self.cands])

    def fit(self, target, prefer_full=0.0):
        """Best candidate for a boolean target (N^3). Returns (subtype, fwd, up, mismatch fraction)."""
        t = target.reshape(-1)
        mism = (self.occ != t[None, :]).mean(1)
        if getattr(self, "mask", None) is not None:
            mism = np.where(self.mask, mism, 2.0)
        i = int(np.argmin(mism))
        s, f, u, _ = self.cands[i]
        return s, f, u, float(mism[i])


    def equivalents(self, s, occ, tol=0.05):
        """The orientations (fwd, up) of shape s whose occupancy differs from occ in at most a
        fraction tol of the cell: pieces that look the same in place, among which a design rule
        picks one. Listed in the game's direction order (Forward, Backward, Left, Right, Up, Down,
        forward first)."""
        return [(f, u) for f, u, o in self.all[s] if (o != occ).mean() <= tol]


if __name__ == "__main__":
    occ = build_cache()
    for k, v in occ.items():
        print("%-40s solid fraction %.3f" % (k, v.mean()))
