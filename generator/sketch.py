"""A hull sketched from drawings: the envelope a design starts from when there's no source blueprint (the owner,
2026-11-05: "a sketched shell", the way in for the Action VI and the Lormar).

  profiles(spec) -> curves      the drawings read as profile curves, in cells: along the length z (bow at 0) the
                                hull's top and keel, the edges of an open gap between them (the Action VI's handle)
                                and the plan's half-width; up the height y (keel at 0) the front view's half-width
  snap(curve) -> cells          a curve as straight runs the armour can follow: in each cell a slope of 0, 1:2, 1:1
                                or 2:1 (half-cell steps), breaks only on cell edges. A dynamic programme finds the
                                runs closest to the drawing, charging for each change of slope and each step, so a
                                long face stays one plane and edges stay straight (the owner, 2026-11-05: "the
                                sides and transitions should be mostly smooth with sharp, consistent, aligned edges")
  shell(spec) -> (fine, info)   the hull as a voxel field, N samples a cell (lib/armorfit.N), in the grid's axes:
                                x across (the mirror plane through the centre of column 0), y up, z along (the stern
                                at +z: forward is -z); a sample is inside when every snapped profile has it inside
  armour(fine) -> pieces        the hull's skin as light armour (stages/shapes.py: each cell the piece filling it
                                best, plain pieces winning near ties); buried cells stay empty for the rooms
  write(spec, out)              the blueprint (lib/sebp): the armour, the spec's parts with the hull grown round
                                them, and its wings on rotors (sub-grids)

A spec (JSON; "base": another spec it extends):
  name, grid ("Large"), length_m, colours [[r, g, b] ...]: the drawing's hull colours
  views {top: {image, box, bow}, side: {image, box, bow}, front: {image, box}}: orthographic views, one scale (the
        top view's hull spans length_m), the side and front views on one ground line
  limits [{z: [z0, z1], above_gap: true, half_width}]   narrower parts the views can't show (a spine over a gap)
  sections [{z: [z0, z1], front: "view" | "lower" | "none" | "empty" | [[y, half-width] ...], split}]
                                                        each length of hull its own cross-section: the front view,
                                                        its keel chamfers only (below split), none, no hull at all
                                                        (parts standing free: engine nacelles), or one drawn
  widen                                                 each side's skin moved out (0.5: half blocks, the interior
                                                        two cells wider); where a slope crosses it, the full slope
  parts [{key, min, fwd, up, protect: true}]           blocks placed by hand; "protect": the hull grows a cell round
                                                        them, open on the face the block points (a nozzle's flame)
  clear [{min, max, mirror}]                            hull removed (a part's face left open)
  ribs {z: [...], side: [y0, y1], top, column}          half-block ribs down both sides (and across the top)
  wings [{outline: [[z, y] ...], hub: [z, y], solar}]  a large stator in the hull at the hub, both sides; on its
                                                        small-grid head a plate of small armour, triangular solar
                                                        panels and a decoy where the rotor bolts through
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
GAP_MIN = 0.75                 # cells: a gap between runs of hull narrower than this is a drawing's line
SLOPES = (0.0, 0.5, -0.5, 1.0, -1.0, 2.0, -2.0)
STEP = 1.2                     # a step's cost, in cells of mismatch
TURN = 0.35                    # a change of slope's cost
OFF_GRID = 0.04                # a flat run off the preferred grid (half-block edges) costs this a cell
# a piece's cost on top of its mismatch: plain pieces win where a fussier one fits almost as well
SIMPLE = {"LargeBlockArmorBlock": 0.0, "LargeBlockArmorSlope": 0.0, "LargeHalfArmorBlock": 0.01,
          "LargeHalfSlopeArmorBlock": 0.02, "LargeBlockArmorSlope2Base": 0.01, "LargeBlockArmorSlope2Tip": 0.01}
FUSSY = 0.04


def _small(sub):
    """A large-grid light armour subtype's small-grid twin."""
    return {"LargeHalfArmorBlock": "HalfArmorBlock", "LargeHalfSlopeArmorBlock": "HalfSlopeArmorBlock"}.get(
        sub, sub.replace("LargeBlockArmor", "SmallBlockArmor"))


# ---- reading the drawings ------------------------------------------------------------------------------------------

def _mask(view, colours, close_px=5):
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
    m = ndimage.binary_opening(m, np.ones((THIN_PX, THIN_PX), bool))  # antennas, gear struts
    lab, n = ndimage.label(m)
    if n:
        sizes = ndimage.sum(m, lab, range(1, n + 1))
        m = np.isin(lab, 1 + np.flatnonzero(sizes >= 0.02 * sizes.max()))   # labels and specks dropped
    return m


def _run_through(col, mid):
    """(first, last) of the run of True in col through index mid, or None."""
    if not col[mid]:
        return None
    a = mid
    while a > 0 and col[a - 1]:
        a -= 1
    b = mid
    while b < len(col) - 1 and col[b + 1]:
        b += 1
    return a, b


def _extent(a, axis):
    idx = np.flatnonzero(a.any(axis=axis))
    return idx.min(), idx.max() + 1


def _runs(col):
    """[(first, last)] of the runs of True in col."""
    d = np.diff(np.concatenate([[0], col.astype(int), [0]]))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1) - 1))


def profiles(spec):
    """The drawings as profile curves (NaN where a curve doesn't exist), sampled N to a cell."""
    here = spec.get("_dir", ".")
    views = {k: dict(v, image=os.path.join(here, v["image"])) for k, v in spec["views"].items()}
    top, side, front = (_mask(views[k], spec["colours"]) for k in ("top", "side", "front"))
    if views["top"].get("bow", "left") == "right":
        top = top[:, ::-1]
    if views["side"].get("bow", "left") == "right":
        side = side[:, ::-1]
    cell = CELL[spec.get("grid", "Large")]
    l0, l1 = _extent(top, 0)
    px_c = (l1 - l0) / float(spec["length_m"]) * cell             # pixels a cell
    n_len = int(np.ceil(spec["length_m"] / cell))
    s0, s1 = _extent(side, 0)
    h0, h1 = _extent(side, 1)
    n_hgt = int(np.ceil((h1 - h0) / px_c))
    w0, w1 = _extent(top, 1)
    wmid = (w0 + w1) // 2
    f0, f1 = _extent(front, 0)
    fmid = (f0 + f1) // 2
    front_off = views["front"]["box"][1] - views["side"]["box"][1]
    zs = (np.arange(n_len * N) + 0.5) / N                          # sample positions, cells
    ys = (np.arange(n_hgt * N) + 0.5) / N
    c = {k: np.full(len(zs), np.nan) for k in ("top", "keel", "gap_lo", "gap_hi", "half")}
    for i, z in enumerate(zs):
        tc = int(round(l0 + z * px_c))
        r = _run_through(top[:, tc], wmid) if 0 <= tc < top.shape[1] else None
        if r:
            c["half"][i] = (r[1] - r[0] + 1) / 2.0 / px_c
        sc = int(round(s0 + z * px_c * (s1 - s0) / float(l1 - l0)))
        if not 0 <= sc < side.shape[1]:
            continue
        runs = _runs(side[:, sc])
        if not runs:
            continue
        c["top"][i] = (h1 - runs[0][0]) / px_c
        c["keel"][i] = (h1 - runs[-1][1] - 1) / px_c
        gaps = [(runs[j][1] + 1, runs[j + 1][0]) for j in range(len(runs) - 1)]
        if gaps:
            g = max(gaps, key=lambda ab: ab[1] - ab[0])
            if (g[1] - g[0]) / px_c >= GAP_MIN:
                c["gap_hi"][i] = (h1 - g[0]) / px_c                 # rows count down the page
                c["gap_lo"][i] = (h1 - g[1]) / px_c
    fy = np.full(len(ys), np.nan)
    for i, y in enumerate(ys):
        fr = int(round(h1 - y * px_c - front_off))
        r = _run_through(front[fr, :], fmid) if 0 <= fr < front.shape[0] else None
        if r:
            fy[i] = (r[1] - r[0] + 1) / 2.0 / px_c
    return {"z": zs, "y": ys, "front": fy, **c}, {"cells_along": n_len, "cells_up": n_hgt, "px_per_cell": px_c}


# ---- snapping ------------------------------------------------------------------------------------------------------

def snap(xs, target, offset=0.0, smooth=True):
    """A curve sampled N to a cell (NaN outside its domain) as straight runs: {cell: (start, end)} values in cells,
    each run's slope one of SLOPES, values on half cells. offset: the grid flat runs prefer (0 or 0.5)."""
    ok = ~np.isnan(target)
    if ok.sum() < N:
        return {}
    cells = sorted({int(np.floor(x)) for x in xs[ok]})
    cells = [k for k in cells if ok[(np.floor(xs) == k)].mean() >= 0.5]
    if not cells:
        return {}
    vals = target[ok]
    lo_u = int(np.floor(np.nanmin(vals) * 2)) - 4
    hi_u = int(np.ceil(np.nanmax(vals) * 2)) + 4
    U = np.arange(lo_u, hi_u + 1)                                  # values in half cells
    S = np.array(SLOPES)
    dU = (S * 2).astype(int)
    t = (np.arange(N) + 0.5) / N
    grid_pen = np.where(np.abs((U / 2.0 - offset) - np.round(U / 2.0 - offset)) > 1e-6, OFF_GRID, 0.0)
    INF = 1e18
    cost = None
    back = []
    prev_k = None
    for k in cells:
        tg = np.interp(k + t, xs[ok], vals)                          # the target across the cell
        line = U[:, None, None] / 2.0 + S[None, :, None] * t[None, None, :]
        err = np.abs(line - tg[None, None, :]).mean(-1)              # [start, slope]
        end_u = U[:, None] + dU[None, :]
        valid = (end_u >= lo_u) & (end_u <= hi_u)
        err = np.where(valid, err, INF)
        err = err + np.where(S[None, :] == 0, grid_pen[:, None], 0.0)
        if cost is None or prev_k != k - 1:
            start = np.zeros((len(U), len(S)))
            arg = np.full((len(U), len(S), 2), -1)
            if cost is not None:                                   # a break in the domain: a fresh start,
                start += cost.min()                                # linked back to the best end before it
                arg[...] = np.unravel_index(cost.argmin(), cost.shape)
        else:
            # into cell k at start value a with slope s, from the previous cell's end (u, sp)
            same = cost.copy()                                     # [u == a, sp == s]
            best_sp = cost.min(1)                                  # [u]: any slope at u
            best_sp_i = cost.argmin(1)
            turn = best_sp[:, None] + TURN
            no_jump = np.minimum(same, turn)
            no_jump_arg = np.stack([np.repeat(np.arange(len(U))[:, None], len(S), 1),
                                    np.where(same <= turn, np.arange(len(S))[None, :], best_sp_i[:, None])], -1)
            best_u_s = cost.min(0)                                 # [s]: any start, same slope (a step)
            best_u_s_i = cost.argmin(0)
            flat = cost.argmin()
            all_u, all_s = np.unravel_index(flat, cost.shape)
            jump_same = best_u_s[None, :] + STEP
            jump_any = cost.min() + STEP + TURN
            start = np.minimum(no_jump, np.minimum(jump_same, jump_any))
            arg = np.where((no_jump <= np.minimum(jump_same, jump_any))[..., None], no_jump_arg,
                           np.where((jump_same <= jump_any)[..., None],
                                    np.stack([np.broadcast_to(best_u_s_i[None, :], start.shape),
                                              np.broadcast_to(np.arange(len(S))[None, :], start.shape)], -1),
                                    np.stack([np.full(start.shape, all_u), np.full(start.shape, all_s)], -1)))
        total = start + err                                        # indexed by (start a, slope s)
        new = np.full((len(U), len(S)), INF)                       # indexed by (end b, slope s)
        from_a = np.full((len(U), len(S)), -1)
        for si, d in enumerate(dU):
            a_idx = np.arange(len(U))
            b_idx = a_idx + d
            m = (b_idx >= 0) & (b_idx < len(U))
            new[b_idx[m], si] = total[a_idx[m], si]
            from_a[b_idx[m], si] = a_idx[m]
        back.append((k, from_a, arg))
        cost = new
        prev_k = k
    # walk back
    out = {}
    b, s = np.unravel_index(cost.argmin(), cost.shape)
    for k, from_a, arg in reversed(back):
        a = from_a[b, s]
        out[k] = (U[a] / 2.0, U[b] / 2.0)
        pu, ps = arg[a, s]
        if pu < 0:
            break
        b, s = pu, ps
    return out


def evaluate(runs, xs):
    """The snapped curve at positions xs (NaN outside its cells)."""
    out = np.full(len(xs), np.nan)
    for i, x in enumerate(xs):
        k = int(np.floor(x))
        r = runs.get(k)
        if r:
            out[i] = r[0] + (r[1] - r[0]) * (x - k)
    return out


# ---- the hull ------------------------------------------------------------------------------------------------------

def shell(spec):
    """(fine, info): the hull at N samples a cell, axes [x, y, z]; x index 0 is the left edge of column -W."""
    curves, info = profiles(spec)
    zs, ys = curves["z"], curves["y"]
    sn = {"top": snap(zs, curves["top"]), "keel": snap(zs, curves["keel"]),
          "gap_lo": snap(zs, curves["gap_lo"]), "gap_hi": snap(zs, curves["gap_hi"]),
          "half": snap(zs, curves["half"], offset=0.5), "front": snap(ys, curves["front"], offset=0.5)}
    top, keel = evaluate(sn["top"], zs), evaluate(sn["keel"], zs)
    glo, ghi = evaluate(sn["gap_lo"], zs), evaluate(sn["gap_hi"], zs)
    half, fhalf = evaluate(sn["half"], zs), evaluate(sn["front"], ys)
    widen = spec.get("widen", 0.0)                 # each side's skin moved out (half a block: half blocks)
    half, fhalf = half + widen, fhalf + widen
    W = int(np.ceil(np.nanmax(np.concatenate([half, fhalf])) + 0.5)) + 2   # columns each side of column 0
    xs = (np.arange((2 * W + 1) * N) + 0.5) / N - (W + 0.5)               # cell units, the mirror plane at 0
    Y, Z = ys[:, None], zs[None, :]
    yz = (Y >= keel[None, :]) & (Y <= top[None, :])
    gap = (Y > glo[None, :]) & (Y < ghi[None, :])
    yz &= ~np.where(np.isnan(glo)[None, :], False, gap)
    plan = np.nan_to_num(half, nan=-1.0)[None, :]                  # the plan's half-width, [1, z]
    view = np.nan_to_num(fhalf, nan=-1.0)[:, None]                  # the front view's, [y, 1]
    reach = np.minimum(plan, view)                                  # [y, z]
    for sec in spec.get("sections", []):                            # each length of hull its own cross-section
        inz = (Z >= sec["z"][0]) & (Z < sec["z"][1])
        mode = sec.get("front", "view")
        if mode == "none":                                          # the plan and the profile only
            cross = np.full_like(view, np.inf)
        elif mode == "empty":                                       # no hull: parts stand free (engine nacelles)
            cross = np.full_like(view, -1.0)
        elif mode == "lower":                                       # the front view's keel chamfers only
            cross = np.where(Y < sec.get("split", 6), view, np.inf)
        elif mode == "view":
            cross = view
        else:                                                       # [[y, half-width] ...], straight between
            pts = np.array(mode, float)
            cross = np.interp(ys, pts[:, 0], pts[:, 1] + widen, left=-1.0, right=-1.0)[:, None]
        reach = np.where(inz, np.minimum(plan if mode != "custom-only" else np.inf, cross), reach)
    for lim in spec.get("limits", []):
        z0, z1 = lim["z"]
        inz = (Z >= z0) & (Z < z1)
        above = (Y >= np.nan_to_num(ghi, nan=np.inf)[None, :]) if lim.get("above_gap") else np.ones_like(yz)
        reach = np.where(inz & above, np.minimum(reach, lim["half_width"]), reach)
    fine = (np.abs(xs)[:, None, None] <= reach[None, :, :]) & yz[None, :, :]
    # the same hull with a widened side's skin as full cells: where a slope crosses a half-block side no piece is both
    # half-thick and sloped, so such a cell takes the full slope its neighbours have (armour(fallback=))
    info["fine_full"] = ((np.abs(xs)[:, None, None] <= (reach + widen)[None, :, :]) & yz[None, :, :]) if widen else None
    info.update({"columns": W, "fill": float(fine.mean()), "snapped": {k: len(v) for k, v in sn.items()}})
    return fine, info


def _cells(fine):
    cells = np.array(fine.shape) // N
    occ = fine[:cells[0] * N, :cells[1] * N, :cells[2] * N].reshape(cells[0], N, cells[1], N, cells[2], N)
    return occ.transpose(0, 2, 4, 1, 3, 5)                       # [cx, cy, cz, sx, sy, sz]


def armour(fine, size="Large", fallback=None):
    """[(cell index, subtype, forward, up)]: the skin of the hull in light armour; buried cells stay empty.
    fallback: another field the same shape; a cell whose best piece is a fussy one (a corner or tip) takes the piece
    the fallback gives instead, when that one is plain."""
    ss = shapes(size)
    occ = _cells(fine)
    occ_fb = _cells(fallback) if fallback is not None else None
    share = occ.mean((3, 4, 5))
    full = share >= 1.0
    padded = np.pad(full, 1)
    buried = full.copy()
    for k in range(3):
        for d in (-1, 1):
            buried &= np.roll(padded, d, k)[1:-1, 1:-1, 1:-1]
    light = {s for s in ss.base if s not in ss.heavy}             # every light piece (the half-thickness slopes a
    simple = SIMPLE if size == "Large" else {_small(s): c for s, c in SIMPLE.items()}   # half-block skin needs too)
    cost = np.array([simple.get(s, FUSSY) if s in light else 2.0 for s, _, _, _ in ss.cands])
    out = []
    for c in np.argwhere((share > 0) & ~buried):
        t = occ[tuple(c)].reshape(-1)
        mism_all = (ss.occ_matrix != t[None, :]).mean(1)
        i = int(np.argmin(mism_all + cost))
        if mism_all[i] >= share[tuple(c)]:                      # emptiness fits better than any piece
            continue
        if occ_fb is not None and ss.cands[i][0] not in simple:
            t2 = occ_fb[tuple(c)].reshape(-1)
            i2 = int(np.argmin((ss.occ_matrix != t2[None, :]).mean(1) + cost))
            if ss.cands[i2][0] in simple:
                i = i2
        sub, fw, up = min(ss.equivalents[i], key=lambda e: _plain_pose(e, simple, light))   # its most ordinary pose
        out.append((tuple(int(v) for v in c), sub, fw, up))
    return out


_POSE_RANK = {"Forward": 0, "Up": 1, "Backward": 2, "Down": 3, "Right": 4, "Left": 5}


def _plain_pose(eq, simple=SIMPLE, light=frozenset(armorfit.SHAPES)):
    """Among poses that fill a cell the same way, the ordinary one first (a cube Forward/Up, as the game places it
    and as stages/skin.py writes it): the viewer's armour tiles and the game's patterns read poses as placed."""
    sub, fw, up = eq
    return (sub not in simple and sub not in light, _POSE_RANK[up] if up in ("Up", "Down") else 9 + _POSE_RANK[up],
            _POSE_RANK[fw])


def half_pose(axis, low, size="Large"):
    """(subtype, forward, up) of a half block filling the low (or high) half of its cell along a grid axis."""
    ss = shapes(size)
    t = np.zeros((N, N, N), bool)
    sl = [slice(None)] * 3
    sl[axis] = slice(0, N // 2) if low else slice(N // 2, N)
    t[tuple(sl)] = True
    i, mism = ss.nearest(t.reshape(-1))
    return min(ss.equivalents[i], key=_plain_pose)


# ---- blocks the drawings don't give ---------------------------------------------------------------------------------

def _defs(key):
    """A block's definition (sebp's table; a mod's, registered there on first use)."""
    from .lib import sebp
    if key not in sebp.DEFS:
        from . import blockdefs, mods
        for m in blockdefs.mod_index().get(key, []):
            d = mods.library(m)[0].get(key)
            if d:
                sebp.DEFS[key] = d
                break
    if key not in sebp.DEFS:
        raise SystemExit("error: no definition for %s (is its mod on this machine?)" % key)
    return sebp.DEFS[key]


def part_box(part):
    """(lo, hi) cells a placed part takes, inclusive, grid coordinates."""
    from .lib import sebp
    d = _defs(part["key"])
    ext = np.rint(np.abs(sebp.basis(part["fwd"], part["up"])) @ np.array(d["size"], int)).astype(int)
    lo = np.array(part["min"], int)
    return lo, lo + ext - 1


def _grow(fine, W, parts):
    """The hull grown a cell round each protected part, open on the face the part points (its nozzle)."""
    from .lib import sebp
    fine = fine.copy()
    for p in parts:
        if not p.get("protect"):
            continue
        lo, hi = part_box(p)
        lo, hi = lo - 1, hi + 1
        f = np.array(sebp.DIRS[p["fwd"]], int)
        for k in range(3):                                     # no shell over the face it points out of
            if f[k] > 0:
                hi[k] -= 1
            elif f[k] < 0:
                lo[k] += 1
        x0, x1 = (lo[0] + W) * N, (hi[0] + W + 1) * N
        fine[max(x0, 0):x1, max(lo[1] * N, 0):(hi[1] + 1) * N, max(lo[2] * N, 0):(hi[2] + 1) * N] = True
    return fine


def _plane_curves(poly_uv):
    """A polygon (u along, v across; cell units, a cell k spanning [k, k+1]) with its upper and lower edges snapped:
    (u0, v0, field [v, u] at N samples a cell)."""
    poly = np.array(poly_uv, float)
    u0, u1 = int(np.floor(poly[:, 0].min())), int(np.ceil(poly[:, 0].max()))
    v0, v1 = int(np.floor(poly[:, 1].min())) - 1, int(np.ceil(poly[:, 1].max())) + 1
    us = u0 + (np.arange((u1 - u0) * N) + 0.5) / N
    upper, lower = np.full(len(us), np.nan), np.full(len(us), np.nan)
    for i, u in enumerate(us):
        hits = [a[1] + (b[1] - a[1]) * (u - a[0]) / (b[0] - a[0])
                for a, b in zip(poly, np.roll(poly, -1, 0)) if (a[0] - u) * (b[0] - u) <= 0 and a[0] != b[0]]
        if len(hits) >= 2:
            upper[i], lower[i] = max(hits), min(hits)
    hi, lo = evaluate(snap(us, upper), us), evaluate(snap(us, lower), us)
    vs = v0 + (np.arange((v1 - v0) * N) + 0.5) / N
    return u0, v0, (vs[:, None] >= lo[None, :]) & (vs[:, None] <= hi[None, :])


def _wing(bp, g, base, name, w):
    """A wing on a small-grid rotor head (the owner, 2026-11-05: the stator in the hull, the head what the wing
    mounts to; small-grid blocks for detail): a plate of small light armour a cell thick on the head, its outline
    snapped like the hull's; triangular solar panels on it where the plate backs their whole footprint; a decoy
    over the hub, where the rotor bolts through the wing. Returns the wing's grid."""
    from .lib import sebp
    # the head: sebp's rule (model offset + motor dummy; a small head has no displacement: 0.42 m along Up from
    # the stator's -Up cell, measured on the corpus)
    dummy = next(np.array(x["pos"]) for x in base.d["dummies"] if x.get("name", "").lower().startswith("electric_motor"))
    at = base.centre() * g.gs + base.R @ (np.array(base.d["model_offset"]) + dummy)
    tg = bp.grid("Wing " + name, pos=g.pos + g.R @ at, R=g.R @ base.R, size="Small")
    head = tg.place("MotorRotor/SmallRotor", (0, 0, 0), color=None)
    head.parent, base.top = base, (tg, head)
    R, gs = tg.R, tg.gs
    # the outline in the head's plane: X and Z of its grid (its Up, Y, is the rotor's axis)
    pts = []
    for z, y in w["outline"]:
        world = np.array([0.0, (y - 0.5) * g.gs, (z - 0.5) * g.gs])
        loc = R.T @ (world - tg.pos) / gs
        pts.append((loc[2] + 0.5, loc[0] + 0.5))
    u0, v0, plane = _plane_curves(pts)
    fine = np.repeat(plane[:, None, :], N, 1)                      # [X, Y (one cell), Z]
    plate = set()
    for c, sub, fw, up in armour(fine, "Small"):
        cell = (v0 + c[0], 1, u0 + c[2])
        plate.add((cell[0], cell[2]))
        tg.place("CubeBlock/" + sub, cell, fw, up)
    # the decoy over the hub
    tg.place("Decoy/SmallDecoy", (0, 2, 0), color=None, name="Wing Decoy " + name)
    used = {(0, 0)}
    # triangular solar panels on the plate's outer face, wholly backed by it, nearest the plate's middle first
    placed, want = 0, w.get("solar", 2)
    cx = np.mean([p[0] for p in plate])
    cz = np.mean([p[1] for p in plate])
    xs, zs = [p[0] for p in plate], [p[1] for p in plate]
    options = []
    for key in ("SolarPanel/SmallBlockColorableSolarPanelCorner", "SolarPanel/SmallBlockColorableSolarPanelCornerInverted"):
        size = np.array(sebp.DEFS[key]["size"], int)
        for fw, up, Rb in armorfit.orientations():
            ext = np.rint(np.abs(Rb) @ size).astype(int)
            if ext[1] != 1:
                continue
            for x in range(min(xs), max(xs) - ext[0] + 2):
                for z in range(min(zs), max(zs) - ext[2] + 2):
                    foot = {(x + i, z + k) for i in range(ext[0]) for k in range(ext[2])}
                    if foot <= plate:
                        options.append((abs(x + ext[0] / 2 - cx) + abs(z + ext[2] / 2 - cz), key, fw, up, x, z, foot))
    for _, key, fw, up, x, z, foot in sorted(options, key=lambda o: o[0]):
        if placed >= want:
            break
        if foot & used:
            continue
        tg.place(key, (x, 2, z), fw, up, color=None, name="Wing Solar %s %d" % (name, placed + 1))
        used |= foot
        placed += 1
    return tg


def write(spec, out_dir):
    from .lib import sebp
    fine, info = shell(spec)
    W = info["columns"]
    size = spec.get("grid", "Large")
    parts = spec.get("parts", [])
    fine = _grow(fine, W, parts)
    full = info.pop("fine_full", None)
    pieces = armour(fine, size, fallback=_grow(full, W, parts) if full is not None else None)
    taken = set()
    for p in parts:
        lo, hi = part_box(p)
        taken |= {(x, y, z) for x in range(lo[0], hi[0] + 1) for y in range(lo[1], hi[1] + 1)
                  for z in range(lo[2], hi[2] + 1)}
    bp = sebp.Blueprint(spec["name"])
    g = bp.grid(spec["name"], size=size)
    hull = {}
    for c, sub, fw, up in pieces:
        cell = (c[0] - W, c[1], c[2])
        if cell not in taken:
            hull[cell] = (sub, fw, up)
    # cleared boxes (a part's face left open: the bulk containers' sides between the ribs), mirrored across
    for box in spec.get("clear", []):
        lo, hi = box["min"], box["max"]
        for x in range(lo[0], hi[0] + 1):
            for y in range(lo[1], hi[1] + 1):
                for z in range(lo[2], hi[2] + 1):
                    hull.pop((x, y, z), None)
                    if box.get("mirror"):
                        hull.pop((-x, y, z), None)
    # ribs: half blocks down both sides and across the top at each rib (the deckplan's ribs round the containers)
    rb = spec.get("ribs")
    if rb:
        col = rb["column"]
        for z in rb["z"]:
            for y in range(rb["side"][0], rb["side"][1] + 1):
                hull[(col, y, z)] = half_pose(0, True)              # the half toward the hull, either side
                hull[(-col, y, z)] = half_pose(0, False)
            if rb.get("top") is None:                               # no arch over the top (the gap stays open)
                continue
            for x in range(-col, col + 1):
                if (x, rb["top"], z) not in taken:
                    hull[(x, rb["top"], z)] = half_pose(1, True)
    for p in parts:
        _defs(p["key"])
        g.place(p["key"], p["min"], p["fwd"], p["up"], color=None)
    wings = 0
    for w in spec.get("wings", []):
        hz, hy = int(round(w["hub"][0])), int(round(w["hub"][1]))
        for side in (1, -1):
            xs = [c[0] for c in hull if c[1] == hy and c[2] == hz and c[0] * side > 0]
            if not xs:
                continue
            xo = max(xs, key=lambda x: x * side)                   # the hull's outermost cell at the hub
            # the stator's body and head sit in its box's -Up cell (its model offset), so Up points outward: the
            # body takes the hull's outermost cell and the wing mounts on the head beyond the hull
            out = "Right" if side > 0 else "Left"
            stator_min = (xo, hy, hz) if side > 0 else (xo - 1, hy, hz)
            hull.pop((xo, hy, hz), None)
            name = "Starboard" if side > 0 else "Port"
            base = g.place("MotorStator/LargeStator", stator_min, "Forward", out, color=None, name="Wing Rotor " + name)
            _wing(bp, g, base, name, w)
            wings += 1
    for cell, (sub, fw, up) in hull.items():
        if g.at(cell) is None:
            g.place("CubeBlock/" + sub, cell, fw, up)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "bp.sbc"), "w", encoding="utf-8") as fh:
        fh.write(bp.to_xml(spec["name"], spec["name"]))
    info["blocks"] = sum(len(gr.blocks) for gr in bp.grids)
    info["cells"] = [2 * W + 1, info["cells_up"], info["cells_along"]]
    info["wings"] = wings
    return info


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
