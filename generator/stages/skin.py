"""The skin stage's generator: armour shaped to the hull and styled like the source, when fidelity releases
the skin's anchors (engine.py).

What stays: the hull (the envelope stage keeps it until fidelity 0.25) and every other stage's blocks.
What's regenerated: every armour block of the main grid, in the cells the armour held:

  shape    each armour cell gets the piece that fills its part of the hull best (shapes.py: every
           single-cell armour piece of the grid size, measured from its mesh, in its 24 orientations; an exact
           match when there is one). The hull is the design's envelope while the envelope stage keeps it (the
           source's own surface, N^3 samples per armour cell); without one, the hull's cells smoothed by the
           radius whose armour comes closest to the profile's share of cubes (the envelope stage's job once it
           generates).
  poses    among the pieces that fill a cell the same way (another orientation, another subtype), the one the
           source uses most, in the design's own frame; a shape the source never uses in any of its poses isn't
           allowed (the general form of the owner's rule for the III that tips point only forward or back),
           and a cell no allowed piece fits well enough (FALLBACK) gets a cube
  style    a learned palette layer: colour, texture skin and heavy or light as the source's armour has them for
           the piece's shape class (cube, 1:1, 2:1, tip ...), whether it's on the skin or inside, and its band
           along the design's height, side and length (thirds, in its own frame); a piece takes the most
           specific pattern the source shows at least twice, backing off to broader ones (FEATURES)
"""
import collections
import xml.etree.ElementTree as ET

import numpy as np
from scipy import ndimage

from .. import blueprint
from ..analyze.model import defs
from ..analyze.shell import shape as shape_class, ship_axes, ship_dir
from ..lib import armorfit
from .shapes import shapes

N = armorfit.N
RADII = (0, 2, 3, 4, 6)            # smoothing radii tried without an envelope, in voxels (N per cell)
FALLBACK = 0.25                    # a fit worse than this takes a cube
FEATURES = [(0, 1, 2, 3, 4), (0, 1, 2, 3), (0, 2, 3), (0, 1, 2), (0, 2), (0, 1), (0,), ()]


class NotReleasable(Exception):
    pass


def cells_of(a):
    d = defs().get(a["key"])
    size = np.array(d["size"] if d else (1, 1, 1), int)
    R = blueprint.block_basis(a["fwd"], a["up"])
    ext = np.rint(np.abs(R) @ size).astype(int)
    m = np.array(a["min"], int)
    return [(m[0] + i, m[1] + j, m[2] + k) for i in range(ext[0]) for j in range(ext[1]) for k in range(ext[2])]


def _volume(gi, ctx, armour_cells):
    """The hull volume of grid gi: every placed block's cells and the armour's, and what they enclose."""
    occ = set(armour_cells)
    for blocks in ctx["placed"].values():
        for a in blocks:
            if a["grid"] == gi:
                occ.update(cells_of(a))
    pts = np.array(sorted(occ))
    lo = pts.min(0) - 2
    shape = pts.max(0) + 2 - lo + 1
    solid = np.zeros(shape, bool)
    solid[tuple((pts - lo).T)] = True
    return ndimage.binary_fill_holes(solid), lo


def _features(design, volume, lo):
    """features(cell, subtype) -> (shape class, on the skin, height band, side band, length band)."""
    f, u, r = ship_axes(design["plan"]["frame"])
    occ = np.argwhere(volume) + lo
    s_, h_, w_ = occ @ f, occ @ u, occ @ r
    mid = (w_.min() + w_.max()) / 2.0
    half = max((w_.max() - w_.min()) / 2.0, 1)

    def band(v, a, b):
        t = (v - a) / max(b - a, 1)
        return 0 if t < 1 / 3 else (1 if t < 2 / 3 else 2)

    def features(c, sub):
        c = np.array(c)
        v = c - lo
        skin = any(not (0 <= v[k] + d < volume.shape[k]) or not volume[tuple(v + np.eye(3, dtype=int)[k] * d)]
                   for k in range(3) for d in (-1, 1))
        side = 0 if abs(c @ r - mid) / half < 0.34 else 1
        return (shape_class(sub), skin, band(c @ u, h_.min(), h_.max()), side, band(s_.max() - c @ f, 0, s_.max() - s_.min()))
    return features


def _style(released, features, ss):
    """style(cell, subtype) -> (colour, texture skin, heavy): the source armour's most common look for the most
    specific feature pattern it shows at least twice."""
    tables = [collections.defaultdict(collections.Counter) for _ in FEATURES]
    for a in released:
        e = ET.fromstring(a["xml"])
        c = e.find("ColorMaskHSV")
        sub = a["key"].split("/", 1)[1]
        look = (tuple(c.get(k) for k in "xyz") if c is not None else None, e.findtext("SkinSubtypeId") or "",
                sub in ss.heavy)
        for cell in cells_of(a):
            feat = features(cell, ss.light_of.get(sub, sub))
            for i, keep in enumerate(FEATURES):
                tables[i][tuple(feat[j] for j in keep)][look] += 1

    def style(cell, sub):
        feat = features(cell, sub)
        for i, keep in enumerate(FEATURES):
            t = tables[i].get(tuple(feat[j] for j in keep))
            if t and (sum(t.values()) >= 2 or i == len(FEATURES) - 1):
                return t.most_common(1)[0][0]
        return (None, "", False)
    return style


def generate(design, released, ctx):
    if not released:
        return []
    gi = released[0]["grid"]
    size = "Large" if design["grids"][gi]["size"] == "large" else "Small"
    ss = shapes(size)
    cube = "LargeBlockArmorBlock" if size == "Large" else "SmallBlockArmorBlock"
    cells = sorted({c for a in released for c in cells_of(a)})
    volume, lo = _volume(gi, ctx, cells)
    f, u, r = ship_axes(design["plan"]["frame"])

    def to_ship(fw, up):
        return ship_dir(np.array(armorfit.DIRS[fw]), f, u, r), ship_dir(np.array(armorfit.DIRS[up]), f, u, r)
    # the source's poses, light and heavy alike, in the design's frame
    poses = collections.Counter()
    for a in released:
        sub = a["key"].split("/", 1)[1]
        poses[(ss.light_of.get(sub, sub),) + to_ship(a["fwd"], a["up"])] += 1
    pose_of, allowed = [], []
    for i, (s, fw, up, _) in enumerate(ss.cands):
        if s == cube:
            pose_of.append((cube, "Forward", "Up"))
            allowed.append(True)
            continue
        used = max((poses.get((ss.light_of.get(s2, s2),) + to_ship(f2, u2), 0), (ss.light_of.get(s2, s2), f2, u2))
                   for s2, f2, u2 in ss.equivalents[i])
        pose_of.append(used[1] if used[0] else (s, fw, up))
        allowed.append(used[0] > 0)
    allowed = np.array(allowed)
    cube_i = next(i for i, c in enumerate(ss.cands) if c[0] == cube)

    env = ctx.get("envelope")
    surface = {}
    if env and env.get("grid") == gi:
        for c, h in zip(env["cells"], env["occ"]):
            surface[tuple(c)] = np.unpackbits(np.frombuffer(bytes.fromhex(h), np.uint8))[:N ** 3].astype(bool)
    target_cube = design["profile"]["measures"].get("armour.mix.cube")       # the share of cubes in all the armour
    fine = None if surface else np.repeat(np.repeat(np.repeat(volume, N, 0), N, 1), N, 2).astype(float)

    def run(radius):
        sm = None if surface else (ndimage.uniform_filter(fine, size=2 * radius + 1) if radius else fine)
        out = []
        for c in cells:
            if surface:
                t = surface.get(tuple(c))
                if t is None:
                    continue
            else:
                v = (np.array(c) - lo) * N
                t = (sm[v[0]:v[0] + N, v[1]:v[1] + N, v[2]:v[2] + N] > 0.5).reshape(-1)
            if not t.any():
                continue                                             # nothing of the hull reaches this cell
            i, mism = ss.nearest(t, allowed)
            if mism > FALLBACK:
                i = cube_i
            out.append((c,) + tuple(pose_of[i]))
        return out

    tried = {}
    for rad in ((0,) if surface else RADII):
        placed = run(rad)
        share = sum(1 for x in placed if x[1] == cube) / max(len(placed), 1)
        tried[rad] = (abs(share - target_cube) if target_cube is not None else rad, placed, share)
        if target_cube is None or surface:
            break
    rad = min(tried, key=lambda k: tried[k][0])
    placed = tried[rad][1]
    style = _style(released, _features(design, volume, lo), ss)
    template = ET.fromstring(released[0]["xml"])
    out = []
    for i, (c, s, fw, up) in enumerate(placed):
        colour, tex, heavy = style(c, s)
        sub = ss.heavy_of.get(s, s) if heavy else s
        e = ET.Element(template.tag, template.attrib)
        ET.SubElement(e, "SubtypeName").text = sub
        ET.SubElement(e, "Min", {"x": str(c[0]), "y": str(c[1]), "z": str(c[2])})
        ET.SubElement(e, "BlockOrientation", {"Forward": fw, "Up": up})
        if colour:
            ET.SubElement(e, "ColorMaskHSV", {"x": colour[0], "y": colour[1], "z": colour[2]})
        if tex:
            ET.SubElement(e, "SkinSubtypeId").text = tex
        bb = template.find("BuiltBy")
        if bb is not None:
            ET.SubElement(e, "BuiltBy").text = bb.text
        out.append({"grid": gi, "order": 1_000_000 + i, "stage": "skin", "key": "CubeBlock/" + sub, "min": list(c),
                    "fwd": fw, "up": up, "xml": ET.tostring(e, encoding="unicode")})
    ctx.setdefault("notes", []).append("skin: %s, cube share %.2f (the source's %s), %d pieces" % (
        "fitted to the kept envelope" if surface else "smoothing radius %d voxels" % rad, tried[rad][2],
        "%.2f" % target_cube if target_cube is not None else "-", len(out)))
    return out
