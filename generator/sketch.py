"""A hull sketched from drawings: the envelope a design starts from when there's no source blueprint (the owner,
2026-11-05: "a sketched shell", the way in for the Action VI and the Lormar).

  shell(spec) -> (fine, scale)   the hull as a voxel field, N samples a cell (lib/armorfit.N), in the grid's axes:
                                 x across (starboard +), y up, z along (bow at z = 0, the stern at +z: forward is -z)
  armour(fine) -> [(cell, subtype, forward, up)]
                                 the hull's skin as light armour: each cell the hull reaches that isn't buried
                                 inside it takes the piece filling its part of the hull best (stages/shapes.py:
                                 every single-cell piece in its 24 orientations; an exact match when one fits),
                                 or stays empty when emptiness fits better
  write(spec, out)               the armour as a blueprint (bp.sbc), for the viewer and the game

A spec (JSON) names orthographic views of the ship, each a box in an image:
  {"name", "grid": "Large", "length_m",
   "colours": [[r, g, b], ...]          the drawing's hull colours (anything else is background, gear, labels)
   "views": {"top":   {"image", "box": [x0, y0, x1, y1], "bow": "left"},       length across, width down
             "side":  {"image", "box", "bow": "left"},                         length across, height up the page
             "front": {"image", "box"}}}                                       width across, height up the page
The hull is the visual hull of the views: a sample is inside when every view sees hull there. The views share one
scale (the top view's hull spans length_m) and one baseline: the side and front views' rows are the same heights
(drawings set them side by side on one ground line). In the top view each column keeps only the run of hull
through the centre line, so parts drawn beside the hull (landing gear arms) don't widen it.
"""
import json
import os

import numpy as np
from scipy import ndimage

from .lib import armorfit
from .stages.shapes import shapes

N = armorfit.N
CELL = {"Large": 2.5, "Small": 0.5}
SMALL_HOLE_PX = 4000           # a hole in a view smaller than this (about 3 x 3 m at 20 px/m) is filled
THIN_PX = 7                    # parts of a view thinner than this (about 0.35 m) are dropped
# a piece's cost on top of its mismatch: plain pieces win where a fussier one fits almost as well, so a
# drawing's pixel steps don't come out as rows of corners and tips
SIMPLE = {"LargeBlockArmorBlock": 0.0, "LargeBlockArmorSlope": 0.0, "LargeHalfArmorBlock": 0.01,
          "LargeHalfSlopeArmorBlock": 0.02, "LargeBlockArmorSlope2Base": 0.01, "LargeBlockArmorSlope2Tip": 0.01}
FUSSY = 0.04                   # every other piece (corners, inverted corners, tips)


def _mask(view, colours, close_px):
    from PIL import Image
    im = np.asarray(Image.open(view["image"]).convert("RGB")).astype(int)
    x0, y0, x1, y1 = view["box"]
    im = im[y0:y1, x0:x1]
    m = np.zeros(im.shape[:2], bool)
    for c in colours:
        m |= (np.abs(im - np.array(c)).sum(-1) <= 12)
    m = ndimage.binary_closing(m, np.ones((close_px, close_px), bool))   # the black outlines between parts
    holes = ndimage.binary_fill_holes(m) & ~m
    lab, n = ndimage.label(holes)
    if n:                                          # small holes are outlines' leftovers; large ones are real
        sizes = ndimage.sum(holes, lab, range(1, n + 1))             # openings (the gap under the handle)
        m |= np.isin(lab, 1 + np.flatnonzero(sizes < SMALL_HOLE_PX))
    m = ndimage.binary_opening(m, np.ones((THIN_PX, THIN_PX), bool))  # antennas, gear struts: thinner than a sample
    lab, n = ndimage.label(m)
    if n:
        sizes = ndimage.sum(m, lab, range(1, n + 1))
        m = np.isin(lab, 1 + np.flatnonzero(sizes >= 0.02 * sizes.max()))   # labels and specks dropped
    return m


def _centre_runs(m):
    """Each column's run of hull through the centre row (the hull's middle), the rest dropped."""
    rows = np.flatnonzero(m.any(1))
    mid = (rows.min() + rows.max()) // 2
    out = np.zeros_like(m)
    for x in np.flatnonzero(m.any(0)):
        col = m[:, x]
        if not col[mid]:
            continue
        a = mid
        while a > 0 and col[a - 1]:
            a -= 1
        b = mid
        while b < len(col) - 1 and col[b + 1]:
            b += 1
        out[a:b + 1, x] = True
    return out


def _extent(a, axis):
    idx = np.flatnonzero(a.any(axis=axis))
    return idx.min(), idx.max() + 1


def _sample(mask, rows_px, cols_px):
    """mask sampled at pixel rows and columns (nearest): a bool array [len(rows), len(cols)]."""
    r = np.clip(np.round(rows_px).astype(int), 0, mask.shape[0] - 1)
    c = np.clip(np.round(cols_px).astype(int), 0, mask.shape[1] - 1)
    inside_r = (rows_px >= 0) & (rows_px < mask.shape[0])
    inside_c = (cols_px >= 0) & (cols_px < mask.shape[1])
    return mask[np.ix_(r, c)] & inside_r[:, None] & inside_c[None, :]


def shell(spec):
    """(fine, info): the visual hull at N samples a cell, axes (x across, y up, z along from the bow)."""
    here = spec.get("_dir", ".")
    views = {k: dict(v, image=os.path.join(here, v["image"])) for k, v in spec["views"].items()}
    colours = spec["colours"]
    top = _centre_runs(_mask(views["top"], colours, 5))
    side = _mask(views["side"], colours, 5)
    front = _mask(views["front"], colours, 5)
    if views["top"].get("bow", "left") == "right":
        top = top[:, ::-1]
    if views["side"].get("bow", "left") == "right":
        side = side[:, ::-1]
    l0, l1 = _extent(top, 0)                       # columns: the length
    px_m = (l1 - l0) / float(spec["length_m"])
    cell = CELL[spec.get("grid", "Large")]
    step = cell / N * px_m                         # pixels a sample
    n_len = int(np.ceil(spec["length_m"] / cell))
    w0, w1 = _extent(top, 1)                       # rows of the top view: the width
    wmid = (w0 + w1) / 2.0
    n_wid = int(np.ceil((w1 - w0) / px_m / cell)) | 1          # odd: a centre column of cells on the mirror plane
    s0, s1 = _extent(side, 0)                      # side view: its own length columns
    h0, h1 = _extent(side, 1)                      # rows: the height (row h1 is the keel or the gear's foot)
    f0, f1 = _extent(front, 0)                     # front view: its width columns
    fmid = (f0 + f1) / 2.0
    n_hgt = int(np.ceil((h1 - h0) / px_m / cell))
    # sample centres, in pixels of each view
    zs = (np.arange(n_len * N) + 0.5) * step
    xs = (np.arange(n_wid * N) + 0.5 - n_wid * N / 2.0) * step
    ys = (np.arange(n_hgt * N) + 0.5) * step
    side_scale = (s1 - s0) / float(l1 - l0)        # the side view's length in its own pixels
    t = _sample(top, wmid + xs, l0 + zs)                               # [x, z]
    s = _sample(side, h1 - ys, s0 + zs * side_scale)                   # [y, z]: rows count down the page
    front_y_off = views["front"]["box"][1] - views["side"]["box"][1]   # the same page rows, offset by the boxes
    f = _sample(front, h1 - ys - front_y_off, fmid + xs)               # [y, x]
    fine = t[:, None, :] & s[None, :, :] & f.T[:, :, None]             # [x, y, z]
    info = {"cells": [n_wid, n_hgt, n_len], "px_per_m": px_m, "fill": float(fine.mean())}
    return fine, info


def armour(fine, size="Large"):
    """[(cell, subtype, forward, up)]: the skin of the hull in light armour; buried cells stay empty."""
    ss = shapes(size)
    cells = np.array(fine.shape) // N
    occ = fine[:cells[0] * N, :cells[1] * N, :cells[2] * N].reshape(cells[0], N, cells[1], N, cells[2], N)
    occ = occ.transpose(0, 2, 4, 1, 3, 5)                      # [cx, cy, cz, sx, sy, sz]
    share = occ.mean((3, 4, 5))
    full = share >= 1.0
    padded = np.pad(full, 1)
    buried = full.copy()
    for k in range(3):
        for d in (-1, 1):
            buried &= np.roll(padded, d, k)[1:-1, 1:-1, 1:-1]
    light = set(armorfit.SHAPES)
    cost = np.array([SIMPLE.get(s, FUSSY) if s in light else 2.0 for s, _, _, _ in ss.cands])
    out = []
    for c in np.argwhere((share > 0) & ~buried):
        t = occ[tuple(c)].reshape(-1)
        mism_all = (ss.occ_matrix != t[None, :]).mean(1)
        i = int(np.argmin(mism_all + cost))
        mism = float(mism_all[i])
        if mism >= share[tuple(c)]:                            # emptiness fits better than any piece
            continue
        sub, fw, up, _ = ss.cands[i]
        out.append((tuple(int(v) for v in c), sub, fw, up))
    return out


def part_cells(part):
    """The cells a placed part takes: its definition's size (the game's, else the mod that defines it) turned by its
    orientation, from its min corner."""
    from . import blockdefs, blueprint, mods
    d = blockdefs.game().get(part["key"])
    if d is None:
        for m in blockdefs.mod_index().get(part["key"], []):
            d = mods.library(m)[0].get(part["key"])
            if d:
                break
    if d is None:
        raise SystemExit("error: no definition for %s (is its mod on this machine?)" % part["key"])
    R = blueprint.block_basis(part["fwd"], part["up"])
    ext = np.rint(np.abs(R) @ np.array(d["size"], int)).astype(int)
    m = part["min"]
    return {(m[0] + i, m[1] + j, m[2] + k) for i in range(ext[0]) for j in range(ext[1]) for k in range(ext[2])}


def blueprint_xml(name, size, pieces):
    """pieces: (cell, subtype, forward, up), or (cell, "Type/Subtype", forward, up) for a block that isn't armour."""
    def one(c, sub, fw, up):
        t = sub.split("/", 1)[0] if "/" in sub else "CubeBlock"
        return ('<MyObjectBuilder_CubeBlock xsi:type="MyObjectBuilder_%s"><SubtypeName>%s</SubtypeName>'
                '<Min x="%d" y="%d" z="%d" /><BlockOrientation Forward="%s" Up="%s" /></MyObjectBuilder_CubeBlock>'
                % (t, sub.split("/", 1)[-1], c[0], c[1], c[2], fw, up))
    blocks = "".join(one(*p) for p in pieces)
    return ('<?xml version="1.0"?><Definitions xmlns:xsd="http://www.w3.org/2001/XMLSchema" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><ShipBlueprints>'
            '<ShipBlueprint xsi:type="MyObjectBuilder_ShipBlueprintDefinition">'
            '<Id Type="MyObjectBuilder_ShipBlueprintDefinition" Subtype="%s" /><DisplayName>%s</DisplayName><CubeGrids>'
            '<CubeGrid><SubtypeName /><EntityId>1</EntityId><PersistentFlags>CastShadows InScene</PersistentFlags>'
            '<PositionAndOrientation><Position x="0" y="0" z="0" /><Forward x="0" y="0" z="-1" /><Up x="0" y="1" z="0" />'
            '<Orientation><X>0</X><Y>0</Y><Z>0</Z><W>1</W></Orientation></PositionAndOrientation>'
            '<GridSizeEnum>%s</GridSizeEnum><CubeBlocks>%s</CubeBlocks><DisplayName>%s</DisplayName>'
            '<DestructibleBlocks>true</DestructibleBlocks><IsStatic>false</IsStatic></CubeGrid></CubeGrids>'
            '<EnvironmentType>None</EnvironmentType><WorkshopId>0</WorkshopId><OwnerSteamId>0</OwnerSteamId>'
            '<Points>0</Points></ShipBlueprint></ShipBlueprints></Definitions>'
            % (name, name, size, blocks, name))


def load(path):
    """A spec; "base": another spec it extends (its keys, with this one's over them)."""
    spec = json.load(open(path, encoding="utf-8"))
    here = os.path.dirname(os.path.abspath(path))
    if "base" in spec:
        base = load(os.path.join(here, spec.pop("base")))
        base.update(spec)
        spec = base
    spec.setdefault("_dir", here)
    return spec


def write(spec, out_dir):
    """The blueprint: the hull's armour, and the spec's "parts" (blocks placed by hand: {key, min, fwd, up}, e.g.
    engines), the armour cleared from the cells they take."""
    fine, info = shell(spec)
    size = spec.get("grid", "Large")
    pieces = armour(fine, size)
    parts = spec.get("parts", [])
    taken = set()
    for p in parts:
        taken |= part_cells(p)
    pieces = [p for p in pieces if p[0] not in taken] + [(tuple(p["min"]), p["key"], p["fwd"], p["up"]) for p in parts]
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "bp.sbc"), "w", encoding="utf-8") as fh:
        fh.write(blueprint_xml(spec["name"], size, pieces))
    info["blocks"] = len(pieces)
    return info
