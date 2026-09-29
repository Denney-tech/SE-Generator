"""Shell: the hull's shape and its armour, measured in the design's own frame (frame.py).

Profile: the envelope (air.envelope) cut into stations along forward, one cell each. Per station:
width (left-right extent), height (up-down extent) and area (envelope cells). Summaries:
  length, width, height        overall extents in cells
  length_width, length_height  ratios (the III is longer than wide; the owner's rule for its skin)
  fill                         envelope cells / bounding box: how boxy the whole hull is
  section_fill                 mean over stations of area / (width * height): 1 is a box section,
                               about 0.8 an octagon or chamfered box, 0.79 a circle
  bow, stern                   the area of the first and last 15 % of the length against the largest
                               station: how much the ends taper
  profile                      the area per station, bow first (for the UI and for sweeps)

Armour: every armour block of the main grid (catalogue family "armour"), split by shape (cube, 1:1
slopes and corners, 2:1 pieces, tips, panels, round) and heavy or light, for the whole grid and for
the skin. Poses: each armour piece's facing in the design's frame (its Forward and Up named as
forward/back/left/right/up/down of the design), so a style keeps the poses its source uses.
"""
import collections

import numpy as np

from .model import DIRS

SHIP = {"forward": None, "back": None, "left": None, "right": None, "up": None, "down": None}


def shape(sub):
    s = sub.replace("Heavy", "").replace("Large", "").replace("Small", "")
    if "Panel" in s:
        return "panel"
    if "Round" in s:
        return "round"
    if "Tip" in s:
        return "tip"
    if "2Base" in s or "2Tip" in s or ("2" in s and ("Slope" in s or "Corner" in s)):
        return "2:1"
    if "Slope" in s or "Corner" in s:
        return "1:1"
    if "ArmorBlock" in s or s in ("BlockArmorBlock",):
        return "cube"
    return "other"


def is_armour(b):
    return b.lib.get("family") == "armour" or (b.type == "CubeBlock" and "Armor" in b.subtype)


def ship_axes(fr):
    f = np.array(DIRS[fr["forward"]])
    u = np.array(DIRS[fr["up"]])
    r = np.cross(f, u)
    return f, u, r


def ship_dir(v, f, u, r):
    v = np.array(v)
    for name, a in (("forward", f), ("back", -f), ("up", u), ("down", -u), ("right", r), ("left", -r)):
        if (v == a).all():
            return name
    return "?"


def profile(env, fr):
    f, u, r = ship_axes(fr)
    vol = np.array(list(env["volume"]))
    s = vol @ f
    w = vol @ r
    h = vol @ u
    stations = collections.defaultdict(list)
    for i, st in enumerate(s):
        stations[int(st)].append(i)
    rows = []
    for st in sorted(stations, reverse=True):              # bow first
        idx = stations[st]
        ww = int(w[idx].max() - w[idx].min() + 1)
        hh = int(h[idx].max() - h[idx].min() + 1)
        rows.append({"station": st, "width": ww, "height": hh, "area": len(idx)})
    L = len(rows)
    W = int(w.max() - w.min() + 1)
    H = int(h.max() - h.min() + 1)
    amax = max(r_["area"] for r_ in rows)
    k = max(1, int(round(0.15 * L)))
    return {"length": L, "width": W, "height": H,
            "length_width": round(L / W, 2), "length_height": round(L / H, 2),
            "fill": round(len(vol) / (L * W * H), 3),
            "section_fill": round(float(np.mean([r_["area"] / (r_["width"] * r_["height"]) for r_ in rows])), 3),
            "bow": round(float(np.mean([r_["area"] for r_ in rows[:k]])) / amax, 3),
            "stern": round(float(np.mean([r_["area"] for r_ in rows[-k:]])) / amax, 3),
            "profile": [r_["area"] for r_ in rows]}


def armour(g, env, fr):
    f, u, r = ship_axes(fr)
    arm = [b for b in g.blocks if is_armour(b)]
    skin_blocks = {id(g.occ[c]) for c in env["skin"]}
    mix, skin_mix, heavy, poses = collections.Counter(), collections.Counter(), 0, collections.Counter()
    for b in arm:
        sh = shape(b.subtype)
        mix[sh] += 1
        if id(b) in skin_blocks:
            skin_mix[sh] += 1
        heavy += "Heavy" in b.subtype
        if sh not in ("cube",):
            poses[(b.subtype.replace("Heavy", ""), ship_dir(b.vec("Forward"), f, u, r), ship_dir(b.vec("Up"), f, u, r))] += 1
    n = max(len(arm), 1)
    by_shape = collections.defaultdict(set)
    for (sub, fw, up) in poses:
        by_shape[shape(sub)].add((sub, fw, up))
    return {"blocks": len(arm), "share": round(len(arm) / max(len(g.blocks), 1), 3),
            "heavy_share": round(heavy / n, 3),
            "mix": {k: round(v / n, 3) for k, v in mix.most_common()},
            "skin_mix": {k: round(v / max(sum(skin_mix.values()), 1), 3) for k, v in skin_mix.most_common()},
            "poses": len(poses), "poses_by_shape": {k: len(v) for k, v in by_shape.items()},
            "pose_list": [[s_, fw, up, n_] for (s_, fw, up), n_ in poses.most_common()]}


def analyse(model, fr, airres):
    g = model.main
    return {"profile": profile(airres["env"], fr), "armour": armour(g, airres["env"], fr),
            "skin_cells": len(airres["env"]["skin"]), "envelope_cells": len(airres["env"]["volume"])}
