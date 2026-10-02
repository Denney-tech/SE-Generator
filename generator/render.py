"""Headless renders: the same instances the web viewer draws, rasterised offline to a PNG (six views).
The rasteriser comes from the III branch's tools/bpview.py (a z-buffer over the real block meshes)."""
import json
import os

import numpy as np

from . import blueprint, meshpack, paths

VIEWS = [("Top (forward = up)", 0, 90), ("Right side (forward = right)", -90, 0), ("Front", 180, 0),
         ("Rear", 0, 0), ("Front 3/4", 215, 25), ("Rear 3/4", 35, 25)]


def rotation(yaw_deg, pitch_deg):
    y, p = np.radians(yaw_deg), np.radians(pitch_deg)
    Ry = np.array([[np.cos(y), 0, np.sin(y)], [0, 1, 0], [-np.sin(y), 0, np.cos(y)]])
    Rx = np.array([[1, 0, 0], [0, np.cos(p), -np.sin(p)], [0, np.sin(p), np.cos(p)]])
    return Rx @ Ry


def rasterise(tris, cols, R, ppm, pad=6):
    v = tris @ R.T
    lo, hi = v.reshape(-1, 3).min(0), v.reshape(-1, 3).max(0)
    W, H = int((hi[0] - lo[0]) * ppm) + 2 * pad, int((hi[1] - lo[1]) * ppm) + 2 * pad
    sx, sy, z = (v[:, :, 0] - lo[0]) * ppm + pad, (hi[1] - v[:, :, 1]) * ppm + pad, v[:, :, 2]
    img = np.full((H, W, 3), 0.1)
    zbuf = np.full((H, W), -np.inf)
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    light = R.T @ np.array([-0.35, 0.55, 0.76])
    shade = 0.32 + 0.68 * np.abs(n @ (light / np.linalg.norm(light)))
    shaded = np.clip(cols * shade[:, None], 0, 1)
    for i in range(len(tris)):
        x0, x1 = int(max(0, np.floor(sx[i].min()))), int(min(W - 1, np.ceil(sx[i].max())))
        y0, y1 = int(max(0, np.floor(sy[i].min()))), int(min(H - 1, np.ceil(sy[i].max())))
        if x1 < x0 or y1 < y0:
            continue
        (ax, bx, cx), (ay, by, cy) = sx[i], sy[i]
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-9:
            continue
        px, py = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        w0 = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / den
        w1 = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / den
        inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (1 - w0 - w1 >= -1e-6)
        if not inside.any():
            continue
        depth = w0 * z[i, 0] + w1 * z[i, 1] + (1 - w0 - w1) * z[i, 2]
        sub = zbuf[y0:y1 + 1, x0:x1 + 1]
        win = inside & (depth > sub)
        sub[win] = depth[win]
        img[y0:y1 + 1, x0:x1 + 1][win] = shaded[i]
    return img


def triangles(model):
    defs = json.load(open(os.path.join(paths.REFERENCE, "blocks_ext.json"), encoding="utf-8"))
    binf, idxf = meshpack.pack()
    verts = np.fromfile(binf, np.float32).reshape(-1, 3)
    index = json.load(open(idxf, encoding="utf-8"))
    tris, cols = [], []
    for key, rows in blueprint.instances(model, defs).items():
        if key in index:
            a, n = index[key]
            mesh = verts[a:a + n].reshape(-1, 3, 3).astype(float)
        else:
            d = defs.get(key)
            h = np.array(d["size"] if d else [1, 1, 1], float) * rows[0][2] / 2
            c = np.array([[x, y, z] for x in (-h[0], h[0]) for y in (-h[1], h[1]) for z in (-h[2], h[2])])
            faces = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
            mesh = np.array([[c[i] for i in f] for f in faces])
        for m, rgb, *_ in rows:
            M = np.array(m, float).reshape(3, 4)
            tris.append(mesh @ M[:, :3].T + M[:, 3])
            cols.append(np.repeat(np.array(rgb)[None, :], len(mesh), axis=0))
    return np.concatenate(tris), np.concatenate(cols)


def render(path, out, ppm=8):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    model = blueprint.read(path)
    tris, cols = triangles(model)
    fig = plt.figure(figsize=(20, 12))
    fig.suptitle("%s  (%d grids, %d blocks)" % (model["name"], len(model["grids"]), sum(len(g["blocks"]) for g in model["grids"])))
    for i, (name, yaw, pitch) in enumerate(VIEWS):
        ax = fig.add_subplot(2, 3, i + 1)
        ax.imshow(rasterise(tris, cols, rotation(yaw, pitch), ppm), interpolation="bilinear")
        ax.set_title(name, fontsize=10)
        ax.axis("off")
    plt.tight_layout()
    fig.savefig(out, dpi=80)
    plt.close(fig)
