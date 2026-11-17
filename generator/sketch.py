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
                                best, plain pieces winning near ties); buried cells stay empty for the rooms. With
                                mods (Pieces), their armour joins: single-cell pieces the game lacks a shape for
                                and multi-cell slopes laid over runs of cells they fit better
  write(spec, out)              the blueprint (lib/sebp): the armour, the spec's parts with the hull grown round
                                them, plates, and its wings on rotors (sub-grids), the hull cut back behind them

A spec (JSON; "base": another spec it extends):
  name, grid ("Large"), length_m, colours [[r, g, b] ...]: the drawing's colours (the plan's outline reads them all)
  hull_colours [[r, g, b] ...]                          the colours the side and front views read as hull (the
                                                        owner, 2026-11-05: orange is hull, brown is functional or
                                                        greeble); default: colours
  mods [workshop id ...]                                armour mods the skin may use (the side's runs then may take
                                                        their 1:3, 1:4 and 1:5 slopes; "shallow": false keeps them out)
  lip_weight                                            a piece's volume outside the outline against volume missing
                                                        inside (1: even; 2: no lips)
  side_open [{z: [z0, z1], px}]                         thin upright features (narrower than px) dropped from the
                                                        side view over a length: ribs that would notch a gap's edge
  keel_line [[z, y] ...]                                the keel drawn by hand where the side view can't show it
  views {top: {image, box, bow}, side: {image, box, bow}, front: {image, box}}: orthographic views, one scale (the
        top view's hull spans length_m), the side and front views on one ground line
  limits [{z: [z0, z1], above_gap: true, half_width}]   narrower parts the views can't show (a spine over a gap)
  sections [{z: [z0, z1], front: "view" | "lower" | "none" | "empty" | [[y, half-width] ...], split}]
                                                        each length of hull its own cross-section: the front view,
                                                        its keel chamfers only (below split), none, no hull at all
                                                        (parts standing free: engine nacelles), or one drawn
  widen                                                 each side's skin moved out (0.5: half blocks, the interior
                                                        two cells wider); where a slope crosses it, the full slope;
                                                        or [[z, w] ...] along the length (the plan snapped with it)
  rib_slabs {column, side, top, z, at, cover, top_cover, ceiling}   thin ribs round parts (_rib_slabs)
  paint {default, zones: [{colour, skin, x, y, z}], wings: {armour, panels}}   colours and armour skins by place
  parts [{key, min, fwd, up, protect: true}]           blocks placed by hand; "protect": the hull grows a cell round
                                                        them, open on the face the block points (a nozzle's flame)
  clear [{min, max, mirror}]                            hull removed (a part's face left open)
  ribs {z: [...], side: [y0, y1], top, column}          half-block ribs down both sides (and across the top)
  plates [{outline: [[z, y] ...], x: [x0, x1], mirror}] side-plane outlines filling a band of x (thin walls)
  lathe {profile: [[r, y] ...], boxes, arms, plan, terraces}   instead of views: a round hull turned on a lathe
                                                        (lathe(): the half silhouette revolved round a vertical
                                                        axis onto a 16-sided plan of piece slopes, shallow stretches
                                                        as terraces), kept sparse (Field) for a station's size
  wings [{outline: [[z, y] ...], hub: [z, y], solar}]  a large stator in the hull at the hub, both sides; on its
                                                        small-grid head a plate of small armour, triangular solar
                                                        panels and a decoy where the rotor bolts through (sketch 2)
        with "panels": true, the wing made of colourable solar panels, small armour only where they can't make the
        angle, a decoy in place of the armour block at "tip" ([z, y]) or "tip_cell"; "outline_cells": the outline
        in small cells from the hub ([u aft, v down]), laid out in panel units so the panels fit exactly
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
SHALLOW = (1 / 3.0, -1 / 3.0, 0.25, -0.25, 0.2, -0.2)   # the AQD armour's 3:1, 4:1 and 5:1 slopes (mod 1939935505)
AQD_RUN = 0.02                 # a shallow run's cost a cell: vanilla runs win near ties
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
    hull_c = spec.get("hull_colours", spec["colours"])             # the plan's outline from every colour; the
    top = _mask(views["top"], spec["colours"])                     # side and front views' hull from the hull's
    side, front = (_mask(views[k], hull_c) for k in ("side", "front"))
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
    for op in spec.get("side_open", []):        # thin upright features dropped over a length (ribs between parts)
        c0, c1 = (int(round(s0 + z * px_c * (s1 - s0) / float(l1 - l0))) for z in op["z"])
        part = side[:, max(c0, 0):c1]
        side[:, max(c0, 0):c1] = ndimage.binary_opening(part, np.ones((1, op["px"]), bool))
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
    if spec.get("keel_line"):                   # the keel drawn by hand where the view can't show it (behind a wing)
        kl = np.array(spec["keel_line"], float)
        inz = (zs >= kl[0, 0]) & (zs <= kl[-1, 0])
        c["keel"][inz] = np.interp(zs[inz], kl[:, 0], kl[:, 1])
    return {"z": zs, "y": ys, "front": fy, **c}, {"cells_along": n_len, "cells_up": n_hgt, "px_per_cell": px_c}


# ---- snapping ------------------------------------------------------------------------------------------------------

def snap(xs, target, offset=0.0, smooth=True, shallow=False):
    """A curve sampled N to a cell (NaN outside its domain) as straight runs: {cell: (start, end)} values in cells,
    each run's slope one of SLOPES, values on half cells. offset: the grid flat runs prefer (0 or 0.5).
    shallow: also runs of 1:3, 1:4 and 1:5 (AQD's multi-cell slopes, the owner 2026-11-05: "the modded armor blocks
    from the CR90 to help fill the weird angles"): such a run starts and ends on a cell edge (offset's grid) and so
    lasts a whole number of its pieces."""
    ok = ~np.isnan(target)
    if ok.sum() < N:
        return {}
    cells = sorted({int(np.floor(x)) for x in xs[ok]})
    cells = [k for k in cells if ok[(np.floor(xs) == k)].mean() >= 0.5]
    if not cells:
        return {}
    vals = target[ok]
    unit = 60 if shallow else 2                                    # values in 1/unit cells
    slopes = SLOPES + (SHALLOW if shallow else ())
    S = np.array(slopes)
    dU = np.rint(S * unit).astype(int)
    shal = (S != 0) & (np.abs(S) < 0.5 - 1e-9)
    lo_u = int(np.floor(np.nanmin(vals) * unit)) - 2 * unit
    hi_u = int(np.ceil(np.nanmax(vals) * unit)) + 2 * unit
    U = np.arange(lo_u, hi_u + 1)
    rel = U - int(round(offset * unit))
    edge = rel % unit == 0                                         # on a cell edge (offset's grid)
    # the values a run may start on: half cells; a shallow run's on its own steps (1/3, 1/4, 1/5 of a cell)
    on_grid = np.stack([(rel % int(round(unit * abs(s)))) == 0 if sh else (U % (unit // 2)) == 0
                        for s, sh in zip(S, shal)], 1)
    t = (np.arange(N) + 0.5) / N
    grid_pen = np.where(np.abs((U / float(unit) - offset) - np.round(U / float(unit) - offset)) > 1e-6, OFF_GRID, 0.0)
    INF = 1e18
    ends_ok = ~shal[None, :] | edge[:, None]                       # [u, s]: a run may leave from here
    starts_ok = ~shal[None, :] | edge[:, None]                     # [a, s]: a run may begin here
    cost = None
    back = []
    prev_k = None
    for k in cells:
        tg = np.interp(k + t, xs[ok], vals)                          # the target across the cell
        line = U[:, None, None] / float(unit) + S[None, :, None] * t[None, None, :]
        err = np.abs(line - tg[None, None, :]).mean(-1)              # [start, slope]
        end_u = U[:, None] + dU[None, :]
        valid = (end_u >= lo_u) & (end_u <= hi_u) & on_grid
        err = np.where(valid, err, INF)
        err = err + np.where(S[None, :] == 0, grid_pen[:, None], 0.0) + np.where(shal[None, :], AQD_RUN, 0.0)
        if cost is None or prev_k != k - 1:
            start = np.where(starts_ok, 0.0, INF)
            arg = np.full((len(U), len(S), 2), -1)
            if cost is not None:                                   # a break in the domain: a fresh start,
                ok_cost = np.where(ends_ok, cost, INF)             # linked back to the best end before it
                start = start + ok_cost.min()
                arg[...] = np.unravel_index(ok_cost.argmin(), cost.shape)
        else:
            # into cell k at start value a with slope s, from the previous cell's end (u, sp): the same run going
            # on, a turn at the same value, or a step; a shallow run is entered and left only on a cell edge
            ok_cost = np.where(ends_ok, cost, INF)
            same = cost.copy()
            best_sp = ok_cost.min(1)                               # [u]: any slope that may end at u
            best_sp_i = ok_cost.argmin(1)
            turn = np.where(starts_ok, best_sp[:, None] + TURN, INF)
            best_u_s = ok_cost.min(0)                              # [s]: any end, same slope (a step)
            best_u_s_i = ok_cost.argmin(0)
            all_u, all_s = np.unravel_index(ok_cost.argmin(), cost.shape)
            jump_same = np.where(starts_ok, best_u_s[None, :] + STEP, INF)
            jump_any = np.where(starts_ok, ok_cost.min() + STEP + TURN, INF)
            opts = np.stack([same, turn, jump_same, jump_any])
            pick = opts.argmin(0)
            start = opts.min(0)
            A, Sg = np.meshgrid(np.arange(len(U)), np.arange(len(S)), indexing="ij")
            pu = np.choose(pick, [A, A, np.broadcast_to(best_u_s_i[None, :], A.shape), np.full(A.shape, all_u)])
            ps = np.choose(pick, [Sg, np.broadcast_to(best_sp_i[:, None], A.shape), Sg, np.full(A.shape, all_s)])
            arg = np.stack([pu, ps], -1)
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
    # walk back from the best end a run may stop on
    out = {}
    b, s = np.unravel_index(np.where(ends_ok, cost, INF).argmin(), cost.shape)
    for k, from_a, arg in reversed(back):
        a = from_a[b, s]
        out[k] = (U[a] / float(unit), U[b] / float(unit))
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
    sh = bool(spec.get("mods")) and spec.get("shallow", True)      # the side's runs may take the mods' long slopes
    sn = {"top": snap(zs, curves["top"], shallow=sh), "keel": snap(zs, curves["keel"], shallow=sh),
          "gap_lo": snap(zs, curves["gap_lo"], shallow=sh), "gap_hi": snap(zs, curves["gap_hi"], shallow=sh),
          "half": snap(zs, curves["half"], offset=0.5), "front": snap(ys, curves["front"], offset=0.5)}
    top, keel = evaluate(sn["top"], zs), evaluate(sn["keel"], zs)
    glo, ghi = evaluate(sn["gap_lo"], zs), evaluate(sn["gap_hi"], zs)
    fhalf = evaluate(sn["front"], ys)
    widen = spec.get("widen", 0.0)                 # each side's skin moved out (half a block: half blocks)
    if isinstance(widen, list):                    # along the length ([[z, w] ...]): the plan snapped with it, so
        wp = np.array(widen, float)                # its changes become the plan's own slopes (half slopes)
        wz = np.interp(zs, wp[:, 0], wp[:, 1])
        half = evaluate(snap(zs, curves["half"] + wz, offset=0.5), zs)
    else:
        wz = np.full(len(zs), float(widen))
        half = evaluate(sn["half"], zs) + widen
    W = int(np.ceil(np.nanmax(np.concatenate([half, fhalf + wz.max()])) + 0.5)) + 2   # columns each side of column 0
    xs = (np.arange((2 * W + 1) * N) + 0.5) / N - (W + 0.5)               # cell units, the mirror plane at 0
    Y, Z = ys[:, None], zs[None, :]
    yz = (Y >= keel[None, :]) & (Y <= top[None, :])
    gap = (Y > glo[None, :]) & (Y < ghi[None, :])
    yz &= ~np.where(np.isnan(glo)[None, :], False, gap)
    plan = np.nan_to_num(half, nan=-1.0)[None, :]                  # the plan's half-width, [1, z]
    view = np.where(np.isnan(fhalf)[:, None], -1.0, fhalf[:, None] + wz[None, :])   # the front view's, [y, z]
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
            cross = np.interp(ys, pts[:, 0], pts[:, 1], left=-1.0, right=-1.0)[:, None] + wz[None, :]
        reach = np.where(inz, np.minimum(plan if mode != "custom-only" else np.inf, cross), reach)
    for lim in spec.get("limits", []):
        z0, z1 = lim["z"]
        inz = (Z >= z0) & (Z < z1)
        above = (Y >= np.nan_to_num(ghi, nan=np.inf)[None, :]) if lim.get("above_gap") else np.ones_like(yz)
        reach = np.where(inz & above, np.minimum(reach, lim["half_width"]), reach)
    fine = (np.abs(xs)[:, None, None] <= reach[None, :, :]) & yz[None, :, :]
    # the same hull with a widened side's skin as full cells: where a slope crosses a half-block side no piece is both
    # half-thick and sloped, so such a cell takes the full slope its neighbours have (armour(fallback=))
    info["fine_full"] = (((np.abs(xs)[:, None, None] <= (reach + wz[None, :])[None, :, :]) & yz[None, :, :])
                         if wz.any() else None)
    info.update({"columns": W, "fill": float(fine.mean()), "snapped": {k: len(v) for k, v in sn.items()}})
    return fine, info


def _arm_boxes(arm):
    """An arm spec's boxes: {y: [y0, y1], half_width, reach, start, count (4: along +-x and +-z), pod: [half_width,
    y0, y1, r0, r1]} -> [[x0, y0, z0, x1, y1, z1] ...] (cells from the axis)."""
    y0, y1 = arm["y"]
    hw, r0, r1 = arm["half_width"], arm.get("start", 0.0), arm["reach"]
    out = []
    for ax, sg in ((0, 1), (0, -1), (2, 1), (2, -1))[:arm.get("count", 4)]:
        spans = [((r0, r1), hw, (y0, y1))]
        if arm.get("pod"):
            pw, py0, py1, pr0, pr1 = arm["pod"]
            spans.append(((pr0, pr1), pw, (py0, py1)))
        for (a, b), w, (ya, yb) in spans:
            lo, hi = sorted((sg * a, sg * b))
            box = [-w, ya, -w, w, yb, w]
            box[ax], box[ax + 3] = lo, hi
            out.append(box)
    return out


FAMILY = {(1, 0): "0", (2, 1): "26", (1, 1): "45"}   # a plan face's family (its normal folded into 0..45 degrees)
DROPS = {"0": (5, 4, 3, 2, 1), "26": (3, 2), "45": (3, 2, 1)}   # the chamfer drops each family's pieces make (units
                                                              # of the face's own measure; AQD's 3:1 and shallower)
_RINGS = {}


def _octant_lengths(ps):
    """The face lengths of a ring symmetric about x, z and the diagonals: ps [(unit normal, distance)] for its faces
    from 0 to 45 degrees, in order. None if a face vanishes."""
    vs = []
    for (u, p), (w, q) in zip(ps, ps[1:]):
        A = np.array([u, w], float)
        if abs(np.linalg.det(A)) < 1e-9:
            return None
        vs.append(np.linalg.solve(A, [p, q]))
    last = ps[-1]
    if last[0][0] == last[0][1]:                                   # ends on the diagonal face: its middle there
        end = np.array([last[1] / np.sqrt(2)] * 2)
    else:
        end = None
    first = 2 * vs[0][1] if vs else None
    out = [first] + [float(np.hypot(*(b - a))) for a, b in zip(vs, vs[1:])]
    if end is not None and vs:
        out.append(2 * float(np.hypot(*(end - vs[-1]))))
    if any(v is None or v <= 0.05 for v in out):
        return None
    return out


def _ring(R, fams):
    """{family: c}: a ring's face lines (d = a x + b z <= c, through cell corners) for radius R, the faces' distances
    chosen near R so the ring's faces come out as nearly the same length as the corner lines allow (the owner,
    2026-11-10: the hull symmetric about x, z and the diagonals, its 16 faces of a layer roughly congruent).
    fams: the octant's face normals, (1, 0) first, in angle order."""
    key = (round(float(R), 4), fams)
    if key in _RINGS:
        return _RINGS[key]
    opts = []
    for a, b in fams:
        ln, off = float(np.hypot(a, b)), (a + b) / 2.0
        base = np.round(R * ln - off) + off
        opts.append([base + k for k in (-1, 0, 1)])
    best, best_s = None, None
    import itertools
    for cs in itertools.product(*opts):
        ps = [((a / np.hypot(a, b), b / np.hypot(a, b)), c / np.hypot(a, b)) for (a, b), c in zip(fams, cs)]
        ls = _octant_lengths(ps) if len(fams) > 1 else [1.0]
        if ls is None:
            continue
        rs = [p for _, p in ps]
        s = (max(ls) - min(ls)) + 2.0 * abs(np.mean(rs) - R) + 0.5 * sum(abs(r - R) for r in rs)
        if best_s is None or s < best_s - 1e-9:
            best, best_s = cs, s
    if best is None:                                               # too small to even out: plain rounding
        best = [o[1] for o in opts]
    out = {FAMILY[f]: float(c) for f, c in zip(fams, best)}
    _RINGS[key] = out
    return out


def _chamfers(profile, run=2.0):
    """(points, chamfers): a lathe profile with its sloped stretches as chamfers between flat rings (the owner's
    hand-built edge on the warehouse template's top, 2026-11-10): each chamfer drops one row across `run` units
    of every plan face's own measure (a d = a x + b z face counts its lines through cell corners), so on the axis
    faces it is run cells wide (2: the Slope2 pieces), on the 1:2 faces the Corner2 and InvCorner2 pieces, on the 45
    degree faces the SlopedCorner pieces: one plane a face, no teeth. A stretch of rows takes as many chamfers as
    its radius change holds (one a row at most, spread evenly, centred where the old bevels were), its other rows
    upright and the rest of the radius as flat rings between them.
    chamfers: {edge index (points[i] to points[i + 1]): (narrow radius, narrow y, wide y)}."""
    pts = [tuple(map(float, p)) for p in profile]
    out, ch = [], {}
    for (r0, y0), (r1, y1) in zip(pts, pts[1:] + pts[:1]):
        out.append((r0, y0))
        dr, dy = r1 - r0, y1 - y0
        rows = int(round(abs(dy)))
        n = min(rows, int(abs(dr) / run + 1e-9)) if rows else 0
        if not rows or abs(dr) < 1e-9 or abs(y0 - round(y0)) > 1e-6 or abs(y1 - round(y1)) > 1e-6:
            continue
        if n < 1:                                                  # too little for a chamfer: upright rows with the
            ym = round(y0) + (1 if dy > 0 else -1) * (rows // 2)   # change a flat ring half way (a cone that steep
            out += [(r0, ym), (r1, ym)]                            # crosses cells part-way: teeth)
            continue
        sy, sr = (1 if dy > 0 else -1), (1.0 if dr > 0 else -1.0)
        which = {int((k + 0.5) * rows / n): k for k in range(n)}
        r, y = r0, round(y0)
        for j in range(rows):
            if j in which:
                rc = r0 + dr * (which[j] + 0.5) / n
                a = rc - sr * run / 2.0                            # the chamfer's start, flat ring before it
                if abs(a - r) > 1e-9:
                    out.append((a, y))
                b = a + sr * run
                ch[len(out) - 1] = (min(a, b), y if a < b else y + sy, y + sy if a < b else y)
                r, y = b, y + sy
                out.append((r, y))
            else:                                                  # an upright row
                y += sy
                out.append((r, y))
        if abs(out[-1][0] - r1) < 1e-9 and abs(out[-1][1] - y1) < 1e-9:
            out.pop()                                              # the next stretch starts there
    return out, ch


def _terraces(profile):
    """A lathe profile with its shallow stretches (flatter than 1:1) as terraces: whole-cell steps, each a 45-degree
    bevel one cell wide between flat rings, the steps spread evenly along the stretch. A shallow cone turned smooth
    crosses cells part-way and leaves pyramids along every ring; terraces land on whole pieces."""
    out = []
    pts = [tuple(map(float, p)) for p in profile]
    for (r0, y0), (r1, y1) in zip(pts, pts[1:] + pts[:1]):
        out.append((r0, y0))
        dr, dy = r1 - r0, y1 - y0
        steps = int(round(abs(dy)))
        if abs(dr) <= abs(dy) or steps < 1 or abs(dr) < 2 * steps:
            continue
        ya, yb = round(y0), round(y1)
        sy = 1 if yb > ya else -1
        for k in range(steps):                                   # bevel k from y ya + k*sy to ya + (k+1)*sy
            rc = r0 + dr * (k + 0.5) / steps
            h = 0.5 * np.sign(dr)
            out.append((rc - h, ya + k * sy))
            out.append((rc + h, ya + (k + 1) * sy))
    return out


def lathe(spec):
    """(Field, info): a hull turned on a lathe (a round station: the owner's Lormar, 2026-11-05). spec["lathe"]:
      profile [[r, y] ...]   the right half of the silhouette in cells (r out from the axis, y up from the bottom),
                             revolved round the vertical axis through the middle of column 0 (x) and row 0 (z)
      boxes [[x0, y0, z0, x1, y1, z1] ...]   solids added (cells from the axis)
      arms [{y, half_width, reach, start, count, pod}]   radial arms along +-x and +-z (_arm_boxes)
      plan_zones [{y: [y0, y1], sides: 4 | 8 | 16 | "round"}]   the plan's sides by height (default 16)
      domes [{at: [x, y, z], r}]   spheres added (domes on a section's flat sides)
      webs [{outline: [[r, y] ...], half_width}]   thin radial fins along +-x and +-z (an arm's root)
      cuts [[x0, y0, z0, x1, y1, z1] ...]   boxes carved out (hangar mouths)
      an arm's "pod_tip": the pod's outer end pointed over that many cells
    The field is sparse (Field): samples only in the cells the surface crosses."""
    L = spec["lathe"]
    ch_knob = L.get("chamfer", 2.0)                                # 0: the old one-cell 45-degree bevels
    drop = ({k: float(ch_knob.get(k, 2.0)) for k in ("0", "26", "45")} if isinstance(ch_knob, dict)
            else {k: float(ch_knob) for k in ("0", "26", "45")})  # each face family's drop a chamfer row
    run = drop["0"]                                                # the radius a chamfer crosses (the axis faces)
    chamfers = {}
    if not L.get("terraces", True):
        poly = np.array(L["profile"], float)
    elif run > 0:
        pl, chamfers = _chamfers(L["profile"], run)
        poly = np.array(pl, float)
    else:
        poly = np.array(_terraces(L["profile"]), float)
    boxes = [np.array(b, float) for b in L.get("boxes", [])]
    pods = []
    rboxes = []                                                    # (box, {axis: (round low, round high)}, radius)
    for arm in L.get("arms", []):
        if arm.get("round"):                                       # the owner, 2026-11-10: rounded armour along the
            r_ = float(arm["round"])                                # arms' edges, the pods rounded on every edge
            # the arm a cell into its pod, so their union joins the arm's rounded edges to the pod's end face
            # (the owner, 2026-11-10: the pod's rounded end curved away from the arm; full blocks and inverted
            # corners where they meet); the pod's outer end flat behind its connector ("pod_flat_end")
            reach_in = dict(arm, reach=arm["reach"] + 1) if arm.get("pod") else arm
            for bi, (b, b_in) in enumerate(zip(_arm_boxes(arm), _arm_boxes(reach_in))):
                ax = 0 if b[3] - b[0] > b[5] - b[2] else 2         # the arm's length axis
                pod = bool(arm.get("pod")) and bi % 2 == 1
                if not pod:
                    rboxes.append((np.array(b_in, float), {a: (True, True) for a in (0, 1, 2) if a != ax}, r_))
                    continue
                sides = {a: (True, True) for a in (0, 1, 2)}
                if arm.get("pod_flat_end"):
                    outer_hi = (b[ax] + b[ax + 3]) > 0             # the pod's outer end: its far side from the axis
                    sides[ax] = (outer_hi, not outer_hi)           # (rounded low side, rounded high side)
                rboxes.append((np.array(b, float), sides, r_))
            continue
        boxes += [np.array(b, float) for b in _arm_boxes(dict(arm, pod=None) if arm.get("pod_tip") else arm)]
        if arm.get("pod_tip"):                                     # a pod with a pointed outer end
            pw, py0, py1, pr0, pr1 = arm["pod"]
            for ax, sg in ((0, 1), (0, -1), (2, 1), (2, -1))[:arm.get("count", 4)]:
                pods.append((ax, sg, pr0, pr1, arm["pod_tip"], pw, py0, py1))
    reach = max([poly[:, 0].max()] + [np.abs(b[[0, 2, 3, 5]]).max() for b in boxes + [rb[0] for rb in rboxes]]
                + [p[3] + p[4] for p in pods]
                + [max(abs(d["at"][0]), abs(d["at"][2])) + d["r"] for d in L.get("domes", [])])
    top = max([poly[:, 1].max()] + [b[4] for b in boxes + [rb[0] for rb in rboxes]])
    W = int(np.ceil(reach + 0.5)) + 1
    H = int(np.ceil(top)) + 1
    n = 2 * W + 1
    f = Field((n, H, n))
    xs = (np.arange(n * N) + 0.5) / N - (W + 0.5)                  # cell units, the axis at 0
    X, Z = np.meshgrid(xs, xs, indexing="ij")
    Rr = np.hypot(X, Z)
    edges = list(zip(poly, np.roll(poly, -1, 0)))
    # the round plan as armour builds it ("plan": "facets", the default): a 16-sided outline whose faces run at the
    # slopes pieces make (0, 1:2, 1:1, 2:1), each face on a line through cell corners, so walls are whole slopes
    # rather than a true circle's scatter of corners; "round" keeps the circle
    faceted = L.get("plan", "facets") == "facets"
    face_sets = {16: ((1, 0), (2, 1), (1, 1), (1, 2), (0, 1)), 8: ((1, 0), (1, 1), (0, 1)), 4: ((1, 0), (0, 1))}
    dots = {}

    def faces(sides):                                              # made on first use (a 1:4 hull's are ~400 MB)
        if sides not in dots:
            normals = sorted({(a * sx, b * sz) for a, b in face_sets[sides] for sx in (1, -1) for sz in (1, -1)})
            dots[sides] = [((a * X + b * Z).astype(np.float32), np.hypot(a, b), (abs(a) + abs(b)) / 2.0,
                            FAMILY[(max(abs(a), abs(b)), min(abs(a), abs(b)))]) for a, b in normals]
        return dots[sides]

    def octant(sides):
        return tuple(sorted({(max(a, b), min(a, b)) for a, b in face_sets[sides]}, key=lambda v: np.arctan2(v[1], v[0])))

    def lines(R, sides):
        """{family: c} of a ring of radius R: evened out (chamfered hulls), else each face rounded on its own."""
        if run > 0 and L.get("even", True):
            return _ring(R, octant(sides))
        return {FAMILY[f]: float(np.round(R * np.hypot(*f) - (f[0] + f[1]) / 2.0) + (f[0] + f[1]) / 2.0)
                for f in octant(sides)}
    zones = L.get("plan_zones", [])                                # [{y: [y0, y1], sides: 8 | 16 | 4 | "round"}]

    def sides_at(yv):
        for zn in zones:
            if zn["y"][0] <= yv < zn["y"][1]:
                return zn["sides"]
        return 16 if faceted else "round"

    def inside_plan(R, sides=16):
        """R: a radius, or a chamfer's (edge index, t 0..1 from its wide end to its narrow end)."""
        if sides == "round":
            if isinstance(R, tuple):
                ch = chamfers[R[0]]
                return Rr <= ch[0] - run * R[1]
            return Rr <= R
        if isinstance(R, tuple):                                   # a chamfer: one plane a face between its ends'
            cw, cn = chamfer_lines(R[0], sides)                     # lines
            cs = {k: cw[k] + (cn[k] - cw[k]) * R[1] for k in cw}
        else:
            cs = lines(R, sides)
        m = np.ones(X.shape, bool)
        for d, length, off, fam in faces(sides):
            m &= d <= cs[fam] + 1e-9
        return m

    def outline_at(yv, near):
        """The profile's crossing at height yv nearest radius `near` (a chamfer's neighbour row), or None."""
        rs = [a[0] + (yv - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in edges if (a[1] > yv) != (b[1] > yv)]
        return min(rs, key=lambda r: abs(r - near)) if rs else None
    ch_lines = {}

    def chamfer_lines(ei, sides):
        """({family: c} at the wide end, at the narrow end) of chamfer ei: the wide end on the ring's lines there,
        the narrow end its family's drop in, then held between its neighbour rows on every face (the owner,
        2026-11-10: never past the row beyond its wide end, never inside the row beyond its narrow end, which made
        overhangs at the saucers' rims); a face with no room for its drop takes a smaller one its pieces make, or
        none."""
        k = (ei, sides)
        if k in ch_lines:
            return ch_lines[k]
        r_n, y_n, y_w = chamfers[ei]
        r_w = r_n + run
        sgn = 1 if y_w > y_n else -1                               # from the narrow end to the wide end
        rb = outline_at(y_w + 0.5 * sgn, r_w)                      # the row beyond the wide end
        rn = outline_at(y_n - 0.5 * sgn, r_n)                      # the row beyond the narrow end
        W = lines(rb, sides) if rb is not None and rb >= r_w - 1e-6 else None
        Nn = lines(rn, sides) if rn is not None and rn <= r_n + 1e-6 else None
        cw0 = lines(r_w, sides)
        cw, cn = {}, {}
        for fam in cw0:
            dd = drop[fam]
            hi = W[fam] if W else np.inf
            lo = Nn[fam] if Nn else -np.inf
            c = min(cw0[fam], hi)
            if c - dd < lo:                                        # the narrow end inside the row beyond it
                c = min(lo + dd, hi)
            if c - dd < lo - 1e-9:                                 # no room: a smaller drop, or none
                room = c - lo
                dd = next((v for v in DROPS[fam] if v <= room + 1e-9), 0.0)
            cw[fam], cn[fam] = c, c - dd
        ch_lines[k] = (cw, cn)
        return ch_lines[k]
    domes = [np.array(d["at"] + [d["r"]], float) for d in L.get("domes", [])]   # [x, y, z, radius], cells
    collars = [tuple(float(v) for v in c) for c in L.get("collars", [])]          # [cx, cz, r in, r out, y0, y1]
    sockets = [np.array(b, float) for b in L.get("sockets", [])]                  # boxes carved after everything
    cuts = [np.array(b, float) for b in L.get("cuts", [])]
    webs = []                                                      # (polygon edges in (r, y), half thickness)
    for w in L.get("webs", []):
        wp = np.array(w["outline"], float)
        webs.append((list(zip(wp, np.roll(wp, -1, 0))), w.get("half_width", 0.5)))

    def radial(edges_, hw, yv):
        """A radial plate's slice at height yv, along +-x and +-z: [x, z] mask."""
        cr = sorted(a[0] + (yv - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
                    for a, b in edges_ if (a[1] > yv) != (b[1] > yv))
        m = np.zeros(X.shape, bool)
        for k in range(0, len(cr) - 1, 2):
            r0, r1 = cr[k], cr[k + 1]
            for along, across in ((X, Z), (-X, Z), (Z, X), (-Z, X)):
                m |= (along >= r0) & (along <= r1) & (np.abs(across) <= hw)
        return m
    plans = {}
    for cy in range(H):
        layer = np.zeros((n * N, N, n * N), bool)
        for j in range(N):
            yv = cy + (j + 0.5) / N
            cross = []
            for ei, (a, b) in enumerate(edges):
                if (a[1] > yv) != (b[1] > yv):
                    r = a[0] + (yv - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
                    c = chamfers.get(ei)
                    cross.append((r, (ei, round(abs(yv - c[2]) / abs(c[2] - c[1]), 4)) if c else r))
            cross.sort(key=lambda v: v[0])
            sides = sides_at(yv)
            for k in range(0, len(cross) - 1, 2):                  # inside between pairs of crossings (r_in, r_out)
                (ri, r_in), (ro, r_out) = cross[k], cross[k + 1]
                key = (r_in if isinstance(r_in, tuple) else round(r_in, 3),
                       r_out if isinstance(r_out, tuple) else round(r_out, 3), sides)
                if key not in plans:                               # the last few only (walls repeat them)
                    if len(plans) > 4:
                        plans.clear()
                    plans[key] = inside_plan(r_out, sides) & ~(inside_plan(r_in, sides) if ri > 1e-6
                                                               else np.zeros(X.shape, bool))
                layer[:, j, :] |= plans[key]
            for d in domes:                                        # a sphere's slice at this height
                h = d[3] ** 2 - (yv - d[1]) ** 2
                if h > 0:
                    layer[:, j, :] |= (X - d[0]) ** 2 + (Z - d[2]) ** 2 <= h
            for edges_, hw in webs:
                layer[:, j, :] |= radial(edges_, hw, yv)
            for b in pods:                                         # [axis, sign, r0, r1, tip, half width, y0, y1]
                ax, sg, r0, r1, tip, pw, y0, y1 = b
                if y0 <= yv <= y1:
                    along, across = (X, Z) if ax == 0 else (Z, X)
                    a = along * sg
                    taper = np.clip((r1 + tip - a) / tip, 0, 1) if tip > 0 else 1.0   # pointed outer end
                    yc, hy = (y0 + y1) / 2.0, (y1 - y0) / 2.0
                    w_ = pw * np.where(a > r1, taper, 1.0)
                    layer[:, j, :] |= (a >= r0) & (a <= r1 + tip) & (np.abs(across) <= w_) & \
                        (np.abs(yv - yc) <= hy * np.where(a > r1, taper, 1.0))
            for b in cuts:                                         # recesses carved out (hangar mouths)
                if b[1] <= yv <= b[4]:
                    layer[:, j, :] &= ~((X >= b[0]) & (X <= b[3]) & (Z >= b[2]) & (Z <= b[5]))
            for b, axes, r_ in rboxes:                             # rounded boxes, in their window of the slice
                if not b[1] <= yv <= b[4]:
                    continue
                i0, i1 = (max(0, int(np.floor((b[k] + W + 0.5) * N))) for k in (0, 3))
                i1 = min(n * N, int(np.ceil((b[3] + W + 0.5) * N)))
                k0 = max(0, int(np.floor((b[2] + W + 0.5) * N)))
                k1 = min(n * N, int(np.ceil((b[5] + W + 0.5) * N)))
                Xs, Zs = X[i0:i1, k0:k1], Z[i0:i1, k0:k1]
                d2 = np.zeros(Xs.shape)
                for a_, V in ((0, Xs), (2, Zs)):
                    lo_r, hi_r = axes.get(a_, (False, False))
                    if lo_r or hi_r:
                        d2 = d2 + np.maximum(np.maximum(b[a_] + r_ - V if lo_r else -np.inf,
                                                        V - (b[a_ + 3] - r_) if hi_r else -np.inf), 0) ** 2
                lo_r, hi_r = axes.get(1, (False, False))
                if lo_r or hi_r:
                    d2 = d2 + max(b[1] + r_ - yv if lo_r else -np.inf, yv - (b[4] - r_) if hi_r else -np.inf,
                                  0.0) ** 2
                m_ = (Xs >= b[0]) & (Xs <= b[3]) & (Zs >= b[2]) & (Zs <= b[5]) & (d2 <= r_ * r_ + 1e-9)
                layer[i0:i1, j, k0:k1] |= m_
            for b in boxes:
                if b[1] <= yv <= b[4]:
                    layer[:, j, :] |= (X >= b[0]) & (X <= b[3]) & (Z >= b[2]) & (Z <= b[5])
            for cx_, cz_, r_in, r_out, y0_, y1_ in collars:            # round shrouds (underside.py)
                if y0_ <= yv <= y1_:
                    d_ = np.hypot(X - cx_, Z - cz_)
                    layer[:, j, :] |= (d_ >= r_in) & (d_ <= r_out)
            for b in sockets:                                      # sockets carved last: blocks inset in the hull
                if b[1] <= yv <= b[4]:
                    layer[:, j, :] &= ~((X >= b[0]) & (X <= b[3]) & (Z >= b[2]) & (Z <= b[5]))
        cells = layer.reshape(n, N, N, n, N).transpose(0, 3, 1, 2, 4)  # [cx, cz, sx, sy, sz]
        m = cells.mean((2, 3, 4))
        f.full[:, cy, :] = m >= 1.0
        for cx, cz in np.argwhere((m > 0) & (m < 1)):
            f.part[(int(cx), cy, int(cz))] = cells[cx, cz].copy()
    info = {"columns": W, "z_offset": W, "cells_up": H, "cells_along": n,
            "fill": float(f.share().mean()), "snapped": {}}
    return f, info


def _cells(fine):
    cells = np.array(fine.shape) // N
    occ = fine[:cells[0] * N, :cells[1] * N, :cells[2] * N].reshape(cells[0], N, cells[1], N, cells[2], N)
    return occ.transpose(0, 2, 4, 1, 3, 5)                       # [cx, cy, cz, sx, sy, sz]


class Field:
    """A hull's occupancy kept sparse, for hulls too large for a full sample field: whole cells as a boolean array,
    and the N^3 samples of the cells the surface crosses. Cell indices as _cells' [cx, cy, cz]."""

    def __init__(self, shape):
        self.shape = tuple(shape)
        self.full = np.zeros(self.shape, bool)
        self.part = {}

    def share(self):
        s = self.full.astype(float)
        for c, o in self.part.items():
            s[c] = o.mean()
        return s

    def occ(self, c):
        o = self.part.get(c)
        if o is not None:
            return o
        return np.full((N, N, N), bool(self.full[c]))


# ---- modded armour --------------------------------------------------------------------------------------------------

MOD_PIECE = 0.05               # a modded single-cell piece's cost on top of its mismatch (vanilla wins near ties)
MULTI_CELL = 0.01              # a multi-cell piece's cost a cell
MULTI_GAIN = 0.02              # a multi-cell piece replaces single pieces only when it fits this much better


def _mod_armour(mod_id, size):
    """{subtype: occupancy [N, N, L * N] in the block's frame} of a mod's armour: its CubeBlocks of this grid size
    one cell across and 1..5 long (the long ones along their Z), measured from their meshes like the game's
    (stages/shapes.py). Thin plates (nothing at the lattice's points) and meshes that don't close are left out.
    Cached in build/generator/cache/mod-armour/ while the mod's models are unchanged."""
    from . import meshpack, mods, paths
    store = meshpack.mod_models(mod_id, 0)
    if not store:
        return {}
    defs = mods.library(mod_id)[0]
    verts, inds, index = store
    path = os.path.join(paths.BUILD, "cache", "mod-armour", "%s-%s.npz" % (mod_id, size))
    stamp = "%d|%d" % (index["vertices"], index["indices"])
    try:
        z = np.load(path)
        if str(z["_stamp"]) == stamp:
            return {k: z[k] for k in z.files if k != "_stamp"}
    except (OSError, KeyError, ValueError):
        pass
    cell = CELL[size]
    pts = armorfit.lattice() * cell
    out = {}
    for key, b in sorted(index["blocks"].items()):
        d = defs.get(key)
        if not key.startswith("CubeBlock/") or not d or d.get("cube_size") != size:
            continue
        sz = d.get("size") or [0, 0, 0]
        if sz[0] != 1 or sz[1] != 1 or not 1 <= sz[2] <= 5:
            continue
        v0, nv = b["v"]
        i0, ni = b["i"]
        tris = verts[v0:v0 + nv, :3].astype(float)[inds[i0:i0 + ni].reshape(-1, 3)]
        L = sz[2]
        slices, unsure = [], 0
        for j in range(L):
            p = pts.copy()
            p[:, 2] += (j - (L - 1) / 2.0) * cell
            w = np.abs(armorfit.winding(p, tris))
            unsure += int(((w > 0.2) & (w < 0.8)).sum())
            slices.append((w > 0.5).reshape(N, N, N))
        o = np.concatenate(slices, 2)
        if o.mean() < 0.03 or unsure > 0.03 * o.size:
            continue
        out[key.split("/", 1)[1]] = o
    os.makedirs(os.path.dirname(path), exist_ok=True)
    np.savez_compressed(path, _stamp=np.array(stamp), **out)
    return out


class Pieces:
    """The pieces a skin is fitted with: the game's single-cell armour (stages/shapes.py) and, from mods, more
    single-cell pieces (candidates the game's set lacks a shape for) and multi-cell slopes.
      cands, equivalents, occ_matrix     as ShapeSet's, the mods' new shapes after the game's
      mod                                the modded single-cell subtypes
      multi [(subtype, fwd, up, offsets [L, 3] from its min cell, occupancies [L, N^3] grid frame)]
      occ(sub, fwd, up)                  a single-cell piece's occupancy, grid frame"""

    def __init__(self, size="Large", mods=()):
        ss = shapes(size)
        self.size, self.ss = size, ss
        self.cands = list(ss.cands)
        self.equivalents = [list(e) for e in ss.equivalents]
        exact = dict(ss.exact)
        self.mod, self.multi, self._occ = set(), [], {}
        for m in mods:
            from . import mods as mods_
            mass = {k.split("/", 1)[1]: (d.get("mass") or 0) for k, d in mods_.library(m)[0].items()}
            twins = set()
            for sub, o in sorted(_mod_armour(m, size).items(), key=lambda kv: (mass.get(kv[0], 0), kv[0])):
                if o.tobytes() in twins:                         # a heavier twin of a shape already in (heavy armour:
                    continue                                     # the skin is light armour)
                twins.add(o.tobytes())
                L = o.shape[2] // N
                if L == 1:
                    flat = o.reshape(-1)
                    for (f, u), p in ss.perm.items():
                        g = flat[p]
                        self._occ[(sub, f, u)] = g
                        k = g.tobytes()
                        if k in exact:
                            self.equivalents[exact[k]].append((sub, f, u))
                            continue
                        exact[k] = len(self.cands)
                        self.cands.append((sub, f, u, g))
                        self.equivalents.append([(sub, f, u)])
                    self.mod.add(sub)
                    continue
                seen = set()
                for f, u, R in armorfit.orientations():
                    p = ss.perm[(f, u)]
                    occ = np.array([o[:, :, j * N:(j + 1) * N].reshape(-1)[p] for j in range(L)])
                    step = np.rint(R @ np.array([0.0, 0.0, 1.0])).astype(int)
                    cells = np.array([j * step for j in range(L)])
                    offs = cells - cells.min(0)
                    k = (offs.tobytes(), occ.tobytes())
                    if k in seen:
                        continue
                    seen.add(k)
                    self.multi.append((sub, f, u, offs, occ))
        self.exact = exact
        self.occ_matrix = np.array([c[3] for c in self.cands])

    def occ(self, sub, fwd, up):
        o = self.ss.occ(sub, fwd, up)
        return o if o is not None else self._occ.get((sub, fwd, up))


_PIECES = {}


def pieces(size="Large", mods=()):
    k = (size, tuple(mods))
    if k not in _PIECES:
        _PIECES[k] = Pieces(size, mods)
    return _PIECES[k]


def _mismatch(cands, t, extra):
    """[candidates]: each candidate's mismatch with a target occupancy, a sample it fills outside the target
    counting `extra` (a piece standing out of the hull's outline: a lip) and one it leaves empty inside 1."""
    over = (cands & ~t[None, :]).sum(1)
    under = (~cands & t[None, :]).sum(1)
    return (under + extra * over) / float(t.size)


def armour(fine, size="Large", fallback=None, mods=(), extra=1.0):
    """{min cell: (subtype, forward, up, [cells], [occupancies])}: the skin of the hull in light armour; buried
    cells stay empty. mods: workshop ids whose armour joins the game's (single-cell pieces and multi-cell slopes,
    which take a run of cells where they fit better than the single pieces there). extra: the weight of a piece's
    volume outside the outline against volume missing inside (above 1: no lips).
    fallback: another field the same shape; a cell whose best piece is a fussy one (a corner or tip) takes the piece
    the fallback gives instead, when that one is plain (not with mods: their half-thickness pieces fit there)."""
    ps = pieces(size, mods)
    ss = ps.ss
    if isinstance(fine, Field):                                    # a sparse field (a large hull: lathe())
        share, occ_at = fine.share(), fine.occ
    else:
        occ = _cells(fine)
        share = occ.mean((3, 4, 5))
        occ_at = lambda c: occ[c]
    occ_fb = _cells(fallback) if fallback is not None and not mods else None
    full = share >= 1.0
    padded = np.pad(full, 1)
    buried = full.copy()
    for k in range(3):
        for d in (-1, 1):
            buried &= np.roll(padded, d, k)[1:-1, 1:-1, 1:-1]
    light = {s for s in ss.base if s not in ss.heavy} | ps.mod     # every light piece (the half-thickness slopes a
    simple = SIMPLE if size == "Large" else {_small(s): c for s, c in SIMPLE.items()}   # half-block skin needs too)
    cost = np.array([simple.get(s, MOD_PIECE if s in ps.mod else FUSSY) if s in light else 2.0
                     for s, _, _, _ in ps.cands])
    skin = (share > 0) & ~buried
    best = np.full(share.shape, np.inf)                            # each skin cell's cost as a single piece
    single = {}
    for c in np.argwhere(skin):
        c = tuple(int(v) for v in c)
        t = occ_at(c).reshape(-1)
        mism_all = _mismatch(ps.occ_matrix, t, extra)
        i = int(np.argmin(mism_all + cost))
        if mism_all[i] >= share[c]:                             # emptiness fits better than any piece
            best[c] = share[c]
            continue
        if occ_fb is not None and ps.cands[i][0] not in simple:
            t2 = occ_fb[c].reshape(-1)
            i2 = int(np.argmin(_mismatch(ps.occ_matrix, t2, extra) + cost))
            if ps.cands[i2][0] in simple:
                i = i2
        best[c] = mism_all[i] + cost[i]
        sub, fw, up = min(ps.equivalents[i], key=lambda e: _plain_pose(e, simple, light))   # its most ordinary pose
        single[c] = (sub, fw, up, [c], [ps.cands[i][3]])
    out = dict(single)
    for m, cells in _multi(occ_at, skin, best, ps, extra):
        sub, fw, up, offs, mocc = ps.multi[m]
        for c in cells:
            out.pop(c, None)
        out[cells[_min_index(offs)]] = (sub, fw, up, cells, list(mocc))
    return out


def _min_index(offs):
    """The index of a multi-cell piece's min cell (offset 0, 0, 0)."""
    return int(np.flatnonzero((np.asarray(offs) == 0).all(1))[0])


def _multi(occ_at, skin, best, ps, extra):
    """[(multi piece index, [cells from its min cell])]: multi-cell pieces laid where they fit a run of skin cells
    better than single pieces do, the best first, never overlapping."""
    if not ps.multi:
        return []
    cells = np.argwhere(skin)
    idx = np.full(skin.shape, -1)
    idx[tuple(cells.T)] = np.arange(len(cells))
    T = np.array([occ_at(tuple(int(v) for v in c)).reshape(-1) for c in cells])
    shapes_, sid = {}, []
    for sub, f, u, offs, mocc in ps.multi:
        row = []
        for o in mocc:
            row.append(shapes_.setdefault(o.tobytes(), (len(shapes_), o))[0])
        sid.append(row)
    O = np.array([o for _, o in sorted(shapes_.values(), key=lambda v: v[0])])
    Tf, Of = T.astype(np.float32), O.astype(np.float32)
    M = np.empty((len(T), len(O)), np.float16)                    # in chunks: a large hull has many skin cells
    for a in range(0, len(T), 8192):
        inter = Tf[a:a + 8192] @ Of.T                              # [cell, slice shape]: samples both fill
        over = Of.sum(1)[None, :] - inter
        under = Tf[a:a + 8192].sum(1)[:, None] - inter
        M[a:a + 8192] = (under + extra * over) / float(T.shape[1])
    bcost = best[tuple(cells.T)]
    found = []
    shape = np.array(skin.shape)
    for m, (sub, f, u, offs, mocc) in enumerate(ps.multi):
        pos = cells[:, None, :] + offs[None, :, :]                  # [base, j, 3]
        inside = ((pos >= 0) & (pos < shape)).all((1, 2))
        pos_c = np.clip(pos, 0, shape - 1)
        ix = idx[tuple(pos_c.transpose(2, 0, 1))]                    # [base, j]
        okm = inside & (ix >= 0).all(1)
        if not okm.any():
            continue
        ixs = ix[okm]
        total = M[ixs, np.array(sid[m])[None, :]].sum(1) + MULTI_CELL * len(offs)
        base = bcost[ixs].sum(1)
        gain = base - total
        for g, b in zip(gain[gain > MULTI_GAIN], np.flatnonzero(okm)[gain > MULTI_GAIN]):
            found.append((float(g), m, [tuple(int(v) for v in p) for p in pos[b]]))
    used, out = set(), []
    for g, m, cl in sorted(found, key=lambda x: -x[0]):
        if used.intersection(cl):
            continue
        used.update(cl)
        out.append((m, cl))                                        # cells in the piece's own order (its slices')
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


def _plates(fine, W, plates):
    """The hull with plates added: outlines in the side plane ([[z, y] ...], one span of y at each z, the edges
    snapped like the hull's) filling a band of x (cell units; "mirror": both sides), e.g. thin walls beside
    engines. The field grows along z when a plate reaches past the hull's end."""
    if not plates:
        return fine
    reach = max(int(np.ceil(max(z for z, _ in p["outline"]))) + 1 for p in plates)
    if reach * N > fine.shape[2]:
        fine = np.concatenate([fine, np.zeros(fine.shape[:2] + (reach * N - fine.shape[2],), bool)], 2)
    else:
        fine = fine.copy()
    xs = (np.arange(fine.shape[0]) + 0.5) / N - (W + 0.5)
    for p in plates:
        u0, v0, plane = _plane_curves(p["outline"])                  # [y, z] samples
        x0, x1 = p["x"]
        band = (xs >= x0) & (xs <= x1)
        if p.get("mirror"):
            band |= (-xs >= x0) & (-xs <= x1)
        y0, z0 = v0 * N, u0 * N
        ys = slice(max(y0, 0), min(y0 + plane.shape[0], fine.shape[1]))
        zs = slice(max(z0, 0), min(z0 + plane.shape[1], fine.shape[2]))
        sub = plane[ys.start - y0:ys.stop - y0, zs.start - z0:zs.stop - z0]
        fine[np.flatnonzero(band)[:, None, None], np.arange(ys.start, ys.stop)[None, :, None],
             np.arange(zs.start, zs.stop)[None, None, :]] |= sub[None, :, :]
    return fine


def _poly_field(poly_uv):
    """A polygon (u along, v across; cell units, a cell k spanning [k, k+1]) filled exactly, its edges as given:
    (u0, v0, field [v, u] at N samples a cell)."""
    poly = np.array(poly_uv, float)
    u0, u1 = int(np.floor(poly[:, 0].min())), int(np.ceil(poly[:, 0].max()))
    v0, v1 = int(np.floor(poly[:, 1].min())), int(np.ceil(poly[:, 1].max()))
    us = u0 + (np.arange((u1 - u0) * N) + 0.5) / N
    vs = v0 + (np.arange((v1 - v0) * N) + 0.5) / N
    V, Uu = np.meshgrid(vs, us, indexing="ij")
    inside = np.zeros(V.shape, bool)
    for a, b in zip(poly, np.roll(poly, -1, 0)):                   # even-odd rule
        if a[1] == b[1]:
            continue
        cross = ((a[1] > V) != (b[1] > V)) & (Uu < a[0] + (V - a[1]) * (b[0] - a[0]) / (b[1] - a[1]))
        inside ^= cross
    return u0, v0, inside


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


PANELS = {"full": "SolarPanel/SmallBlockColorableSolarPanel",
          "corner": "SolarPanel/SmallBlockColorableSolarPanelCorner",
          "inverted": "SolarPanel/SmallBlockColorableSolarPanelCornerInverted"}
WING_MARGIN = 1.0              # cells round a wing's footprint the hull is cut back in
PANEL_SLACK = 0.03             # a panel may stand this share of its face outside the wing, or leave as much uncovered


def _panel_options():
    """[(kind, key, fwd, up, (ex, ez), mask [ex * N, ez * N])]: the colourable solar panels lying flat in a small
    grid's X-Z plane (thin along Y), one pose per distinct footprint. Measured from the models: a 5 x 10 panel; the
    corner fills the triangle with its right angle at the model's -X, -Y corner, the inverted corner its mirror
    (+X, -Y); both faces are solar."""
    from .lib import sebp
    out, seen = [], set()
    for kind, key in PANELS.items():
        size = np.array(sebp.DEFS[key]["size"], float)
        for fw, up, R in armorfit.orientations():
            ext = np.rint(np.abs(R) @ size).astype(int)
            if ext[1] != 1 or fw != "Up":            # facing out along the rotor's axis: a panel facing the head
                continue                             # (Forward Down) sits wrong in game (the owner, 2026-11-05)
            ex, ez = int(ext[0]), int(ext[2])
            gx = (np.arange(ex * N) + 0.5) / N - ex / 2.0
            gz = (np.arange(ez * N) + 0.5) / N - ez / 2.0
            P = np.stack(np.meshgrid(gx, [0.0], gz, indexing="ij"), -1).reshape(-1, 3)
            loc = P @ R                                            # rows: R^T p, the model's frame
            u = (loc[:, 0] + size[0] / 2) / size[0]
            v = (loc[:, 1] + size[1] / 2) / size[1]
            m = {"full": np.ones(len(u), bool), "corner": u + v <= 1.0, "inverted": v <= u}[kind]
            m = m.reshape(ex * N, ez * N)
            k = (kind, ex, ez, m.tobytes())
            if k in seen:
                continue
            seen.add(k)
            out.append((kind, key, fw, up, (ex, ez), m))
    return out


def _wing(bp, g, base, name, w, extra=1.0):
    """A wing on a small-grid rotor head (the owner, 2026-11-05: the stator in the hull, the head what the wing
    mounts to; small-grid blocks for detail). The wing is its outline snapped like the hull's, a cell thick, made of
    colourable solar panels (the owner: "solar panels in place of armor ... the matching full-size solar panel as
    filler"): full panels on the lattice that fits the most, triangular ones along the edges they match, small light
    armour only for the angles the panels can't make; a decoy in place of the armour block at the wing's tip.
    Returns (grid, the plate's cells' world centres)."""
    from .lib import sebp
    # the head: sebp's rule (model offset + motor dummy; a small head has no displacement: 0.42 m along Up from
    # the stator's -Up cell, measured on the corpus)
    dummy = next(np.array(x["pos"]) for x in base.d["dummies"] if x.get("name", "").lower().startswith("electric_motor"))
    at = base.centre() * g.gs + base.R @ (np.array(base.d["model_offset"]) + dummy)
    tg = bp.grid("Wing " + name, pos=g.pos + g.R @ at, R=g.R @ base.R, size="Small")
    head = tg.place("MotorRotor/SmallRotor", (0, 0, 0), color=None)
    head.parent, base.top = base, (tg, head)
    R, gs = tg.R, tg.gs

    def local(z, y):                                               # side-view cells to the head grid's (Z, X)
        world = np.array([0.0, (y - 0.5) * g.gs, (z - 0.5) * g.gs])
        loc = R.T @ (world - tg.pos) / gs
        return loc[2] + 0.5, loc[0] + 0.5

    # an outline in small cells from the hub (u aft, v down; the hub's cell spans [0, 1]): the head's X runs down on
    # one side and up on the other, so v is mirrored where it runs up
    flip = (R @ np.array([1.0, 0.0, 0.0]))[1] > 0

    def head_cells(u, v):
        return (u, 1 - v) if flip else (u, v)
    if w.get("outline_cells"):                                     # laid out in small cells (panel units)
        cells_uv = [head_cells(*p) for p in w["outline_cells"]]
        u0, v0, plane = _poly_field(cells_uv)
    else:
        u0, v0, plane = _plane_curves([local(z, y) for z, y in w["outline"]])   # [X samples, Z samples]
    V, U = plane.shape[0] // N, plane.shape[1] // N
    cells_in = plane.reshape(V, N, U, N).mean((1, 3)) > 0
    used = np.zeros((V, U), bool)
    panels = []
    if w.get("panels"):
        opts = _panel_options()
        # an outline laid out in the head's cells is in panel units: panels on the 5-cell lattice through its first
        # corner, fitting exactly
        lattice = [int(c) % 5 for c in cells_uv[0]] if w.get("outline_cells") else None
        slack = 0.005 if lattice else PANEL_SLACK

        def lay(kinds, order):
            """Panels of these kinds wherever their face lies inside the wing and their empty part outside it,
            taking the fullest first, then `order` (cells free)."""
            found = []
            for kind, key, fw, up, (ex, ez), m in opts:
                if kind not in kinds:
                    continue
                for x in range(0, V - ex + 1):
                    for z in range(0, U - ez + 1):
                        if used[x:x + ex, z:z + ez].any():
                            continue
                        if lattice and ((v0 + x - lattice[1]) % 5 or (u0 + z - lattice[0]) % 5):
                            continue
                        F = plane[x * N:(x + ex) * N, z * N:(z + ez) * N]
                        out_ = (m & ~F).sum() / float(m.sum())
                        hole = (~m & F).sum() / float(m.size)
                        if out_ <= slack and hole <= slack:
                            found.append(((m & F).sum(), order(x, z, ex, ez), key, fw, up, x, z, ex, ez))
            for _, _, key, fw, up, x, z, ex, ez in sorted(found, key=lambda f: (-f[0], f[1])):
                if used[x:x + ex, z:z + ez].any():
                    continue
                used[x:x + ex, z:z + ez] = True
                panels.append((key, fw, up, x, z, ex, ez))
        # triangles first, along the edges that run at their diagonal (1:2); then full panels filling the rest,
        # in rows from the front edge back so they line up
        lay(("corner", "inverted"), lambda x, z, ex, ez: abs(x + ex / 2.0 + v0) + abs(z + ez / 2.0 + u0))
        lay(("full",), lambda x, z, ex, ez: (z, x))
    # the rest in small armour
    rest = plane.copy().reshape(V, N, U, N)
    rest[used[:, None, :, None].repeat(N, 1).repeat(N, 3)] = False
    rest = rest.reshape(V * N, U * N)
    fine = np.repeat(rest[:, None, :], N, 1)                       # [X, Y (one cell), Z]
    plate = armour(fine, "Small", extra=extra)
    # the decoy in place of the armour block nearest the tip
    decoy = None
    if (w.get("tip") or w.get("tip_cell")) and plate:
        tu, tv = head_cells(*w["tip_cell"]) if w.get("tip_cell") else local(*w["tip"])
        decoy = min(plate, key=lambda c: (c[0] + 0.5 - (tv - v0)) ** 2 + (c[2] + 0.5 - (tu - u0)) ** 2)
        plate.pop(decoy)
    for i, (key, fw, up, x, z, ex, ez) in enumerate(panels):
        tg.place(key, (v0 + x, 1, u0 + z), fw, up, color=None, name="Wing Solar %s %d" % (name, i + 1))
    for c, (sub, fw, up, cells, occs) in plate.items():
        tg.place("CubeBlock/" + sub, (v0 + c[0], 1, u0 + c[2]), fw, up)
    if decoy is not None:
        tg.place("Decoy/SmallDecoy", (v0 + decoy[0], 1, u0 + decoy[2]), color=None, name="Wing Decoy " + name)
    hub_in = 0 <= -v0 < V and 0 <= -u0 < U and cells_in[-v0, -u0]
    if not hub_in:
        print("warning: wing %s: the hub isn't inside the wing's outline (the head carries nothing)" % name)
    centres = [tg.pos + R @ (np.array([v0 + x, 1, u0 + z], float) * gs)
               for x, z in np.argwhere(cells_in)]
    tg.wing_info = {"panels": len(panels), "armour": len(plate), "decoy": decoy is not None}
    return tg, centres


def _wing_on_plate(bp, g, base, name, w):
    """A wing on a small-grid rotor head (the owner, 2026-11-05: the stator in the hull, the head what the wing
    mounts to; small-grid blocks for detail): a plate of small light armour a cell thick on the head, its outline
    snapped like the hull's; triangular solar panels on it where the plate backs their whole footprint; a decoy
    over the hub, where the rotor bolts through the wing (sketch 2; a spec's wing with "panels" takes _wing).
    Returns (grid, the plate's cells' world centres)."""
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
    for c, (sub, fw, up, _cells, _occ) in armour(fine, "Small").items():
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
    tg.wing_info = {"panels on the plate": placed}
    return tg, [tg.pos + R @ (np.array([c[0], 1, c[1]], float) * gs) for c in plate]


class _Hull:
    """The main grid's armour by cell, pieces one or more cells long: {min cell: (subtype, fwd, up, [cells],
    [occupancies])}. Taking a cell out of a multi-cell piece refits its other cells as single pieces."""

    def __init__(self, refit):
        self.blocks, self.at, self.refit = {}, {}, refit

    def put(self, key, entry):
        for c in entry[3]:
            if c in self.at:
                self.pop(c)
        self.blocks[key] = entry
        for c in entry[3]:
            self.at[c] = key

    def pop(self, cell):
        key = self.at.get(cell)
        if key is None:
            return None
        sub, fw, up, cells, occs = entry = self.blocks.pop(key)
        for c in cells:
            del self.at[c]
        if len(cells) > 1:
            for c, o in zip(cells, occs):
                if c != cell:
                    e = self.refit(c, o)
                    if e:
                        self.put(c, e)
        return entry


def _refitter(ps, size, extra):
    """refit(cell, target occupancy) -> a single piece's hull entry, or None when emptiness fits better."""
    light = {s for s in ps.ss.base if s not in ps.ss.heavy} | ps.mod
    simple = SIMPLE if size == "Large" else {_small(s): c for s, c in SIMPLE.items()}
    cost = np.array([simple.get(s, MOD_PIECE if s in ps.mod else FUSSY) if s in light else 2.0
                     for s, _, _, _ in ps.cands])

    def refit(cell, t):
        t = np.asarray(t).reshape(-1)
        if not t.any():
            return None
        mism = _mismatch(ps.occ_matrix, t, extra)
        i = int(np.argmin(mism + cost))
        if mism[i] >= t.mean():
            return None
        sub, fw, up = min(ps.equivalents[i], key=lambda e: _plain_pose(e, simple, light))
        return (sub, fw, up, [cell], [ps.cands[i][3]])
    return refit


def _clear_wing(hull, refit, side, xp, foot):
    """Hull pieces behind a wing cut back inside the plane the wing's plate lies in (the owner, 2026-11-05, by hand
    on sketch 2: the wings clipped the hull, a physics problem in game): a piece reaching past it is refitted to
    its part inside, or taken out. side: +1 starboard, -1 port; xp: the plane's distance out, cells; foot: the
    (y, z) cells the plate covers. Returns how many pieces changed."""
    n = 0
    for cell in sorted(hull.at):
        if cell[0] * side <= 0 or (cell[1], cell[2]) not in foot or cell not in hull.at:
            continue
        sub, fw, up, cells, occs = hull.blocks[hull.at[cell]]
        o = np.asarray(occs[cells.index(cell)]).reshape(N, N, N)
        xs = cell[0] + (np.arange(N) + 0.5) / N - 0.5
        beyond = xs * side > xp
        if not o[beyond].any():
            continue
        cut = o.copy()
        cut[beyond] = False
        hull.pop(cell)
        e = refit(cell, cut)
        if e and not np.asarray(e[4][0]).reshape(N, N, N)[beyond].any():
            hull.put(cell, e)
        n += 1
    return n


def hsv_mask(rgb):
    """The game's ColorMaskHSV for a display colour (paint.hsv_to_rgb's inverse)."""
    import colorsys
    h, s, v = colorsys.rgb_to_hsv(*(c / 255.0 for c in rgb))
    return (h, s - 0.8, v - 0.45)


def _cut_part(at, cuts):
    """Where a hull block stands to the lathe's cuts (the hangar mouths): "ceiling" (the lining over a cut),
    "lining" (its floor, sides and back), "frame" (the next layer out: the hull round the mouth), or None."""
    x, y, z = at
    best = None
    for b in cuts:
        def gap(v0, v1, lo, hi):
            return max(lo - v1, v0 - hi, 0.0)                      # a cell's distance outside [lo, hi]
        # columns are centred on the axis (a cell x spans x - 0.5 .. x + 0.5); rows start on their index (y .. y + 1)
        d = max(gap(x - 0.5, x + 0.5, b[0], b[3]), gap(y, y + 1, b[1], b[4]), gap(z - 0.5, z + 0.5, b[2], b[5]))
        if d < 0.5:
            if b[0] < x < b[3] and b[2] < z < b[5] and y >= b[4]:
                return "ceiling"
            best = "lining"
        elif d < 1.5 and best is None:
            best = "frame"
    return best


def _paint_at(paint, at, cuts=()):
    """(ColorMaskHSV or None, skin or None) for a hull block centred at `at` (cells: x across, y up, z along):
    the last of paint's zones holding it, else its default. A zone: {colour [r, g, b], skin, x: [a, b] (|x|),
    y: [a, b], z: [a, b], r: [a, b] (from the vertical axis, a lathe's), cut: "ceiling" | "lining" | "frame"
    (_cut_part)}, bounds on cells' indices, inclusive."""
    pick = paint.get("default")
    part = _cut_part(at, cuts) if cuts and any("cut" in zn for zn in paint.get("zones", [])) else None
    for zone in paint.get("zones", []):
        ok = True
        for k, v in (("x", abs(at[0])), ("y", at[1]), ("z", at[2]), ("r", float(np.hypot(at[0], at[2])))):
            if k in zone and not zone[k][0] <= v <= zone[k][1]:
                ok = False
        if "cut" in zone and zone["cut"] != part:
            ok = False
        if ok:
            pick = zone
    if not pick:
        return None, None
    return hsv_mask(pick["colour"]), pick.get("skin")


def _cell_box(lo, hi):
    """An N^3 occupancy filling [lo, hi) of a cell on each axis (fractions of a cell)."""
    t = (np.arange(N) + 0.5) / N
    X, Y, Z = np.meshgrid(t, t, t, indexing="ij")
    return ((X >= lo[0]) & (X < hi[0]) & (Y >= lo[1]) & (Y < hi[1]) & (Z >= lo[2]) & (Z < hi[2])).reshape(-1)


def _rib_slabs(rs, hull, refit, taken):
    """Thin ribs round the containers (the owner, 2026-11-05: the half block slab from a mod makes the ribs
    smaller, placed where the deckplan ribs; the rest of the containers covered with half blocks; the ribs wrapped
    across the top, half a cell high, a visible gap under the handle; the top cell over the corridor between the
    containers its airtight ceiling, offset half troffer lights in line with the ribs and half blocks between).
    rs: {column, side: [y0, y1], top, z: [z0, z1] (the containers' length), at: [z ...] (rib centres, from the
    drawing), cover: [[z0, z1] ...] (sides closed), top_cover: [[z0, z1] ...] (the top closed), ceiling: {x, z:
    [z0, z1], light}}. A rib is half a cell along z on the half cell nearest the drawing's rib and half a cell deep
    (inside the side's half-block skin). Returns the lights to place: [(key, min, fwd, up, name)]."""
    if not rs:
        return []
    col, (y0, y1), top = rs["column"], rs["side"], rs["top"]
    z0, z1 = rs["z"]

    def shaped(cell, lo, hi):
        if cell in taken:
            return
        hull.pop(cell)
        e = refit(cell, _cell_box(lo, hi))
        if e:
            hull.put(cell, e)
    for z in range(z0, z1 + 1):                                    # the sides open over the containers
        for y in range(y0, y1 + 1):
            for x in (col, -col):
                hull.pop((x, y, z))
    for a, b in rs.get("cover", []):
        for z in range(a, b + 1):
            for y in range(y0, y1 + 1):
                shaped((col, y, z), (0, 0, 0), (0.5, 1, 1))
                shaped((-col, y, z), (0.5, 0, 0), (1, 1, 1))
    for a, b in rs.get("top_cover", []):
        for z in range(a, b + 1):
            for x in range(-col + 1, col):
                shaped((x, top, z), (0, 0, 0), (1, 0.5, 1))
    ceil = rs.get("ceiling") or {}
    rib_cells = set()
    for zr in rs["at"]:
        z = int(np.floor(zr))
        lo_z, hi_z = (0.0, 0.5) if zr - z < 0.5 else (0.5, 1.0)
        rib_cells.add(z)
        for y in range(y0, y1 + 1):
            shaped((col, y, z), (0, 0, lo_z), (0.5, 1, hi_z))
            shaped((-col, y, z), (0.5, 0, lo_z), (1, 1, hi_z))
        for x in range(-col + 1, col):
            if ceil and x == ceil["x"]:
                continue
            shaped((x, top, z), (0, 0, lo_z), (1, 0.5, hi_z))
        # the corner: no piece is an eighth of a cell, so the side rib runs on up through the top cell (a post
        # half a cell over the top rib) rather than ending in the nearest corner piece (a spike)
        shaped((col, top, z), (0, 0, lo_z), (0.5, 1, hi_z))
        shaped((-col, top, z), (0.5, 0, lo_z), (1, 1, hi_z))
    lights = []
    if ceil:
        cx = ceil["x"]
        for z in range(ceil["z"][0], ceil["z"][1] + 1):
            cell = (cx, top, z)
            if cell in taken:
                continue
            hull.pop(cell)
            if z in rib_cells and ceil.get("light"):              # its body in the lower half when upside down
                lights.append((ceil["light"], cell, "Forward", "Down", "Corridor Light %d" % (len(lights) + 1)))
            else:
                shaped(cell, (0, 0, 0), (1, 0.5, 1))
    return lights


def write(spec, out_dir):
    from .lib import sebp
    if spec.get("lathe") and (spec.get("interior") or {}).get("underside"):   # the underside's sockets and shrouds
        from . import underside
        spec = dict(spec, lathe=dict(spec["lathe"], **underside.hull_cuts(spec["interior"], spec["lathe"])))
    fine, info = lathe(spec) if spec.get("lathe") else shell(spec)
    W = info["columns"]
    zo = info.get("z_offset", 0)                                   # a lathe's axis at z 0
    size = spec.get("grid", "Large")
    mods = tuple(spec.get("mods", ()))
    extra = spec.get("lip_weight", 1.0)
    parts = spec.get("parts", [])
    if not isinstance(fine, Field):
        fine = _grow(fine, W, parts)
        fine = _plates(fine, W, spec.get("plates", []))
    full = info.pop("fine_full", None)
    fallback = None
    if full is not None and not mods:
        fallback = _grow(full, W, parts)
        if fallback.shape != fine.shape:
            fallback = np.concatenate([fallback, np.zeros(fine.shape[:2] + (fine.shape[2] - fallback.shape[2],), bool)], 2)
    fitted = armour(fine, size, fallback=fallback, mods=mods, extra=extra)
    ps = pieces(size, mods)
    refit = _refitter(ps, size, extra)
    taken = set()
    for p in parts:
        lo, hi = part_box(p)
        taken |= {(x, y, z) for x in range(lo[0], hi[0] + 1) for y in range(lo[1], hi[1] + 1)
                  for z in range(lo[2], hi[2] + 1)}
    bp = sebp.Blueprint(spec["name"])
    g = bp.grid(spec["name"], size=size)
    hull = _Hull(refit)
    for c, (sub, fw, up, cells, occs) in fitted.items():
        cg = [(x - W, y, z - zo) for x, y, z in cells]
        if any(x in taken for x in cg):
            for x, o in zip(cg, occs):                             # a long piece crossing a part: singles beside it
                if x not in taken and len(cg) > 1:
                    e = refit(x, o)
                    if e:
                        hull.put(x, e)
            continue
        hull.put((c[0] - W, c[1], c[2] - zo), (sub, fw, up, cg, occs))

    def single(cell, pose):
        sub, fw, up = pose
        return (sub, fw, up, [cell], [ps.occ(sub, fw, up)])
    # cleared boxes (a part's face left open: the bulk containers' sides between the ribs), mirrored across
    for box in spec.get("clear", []):
        lo, hi = box["min"], box["max"]
        for x in range(lo[0], hi[0] + 1):
            for y in range(lo[1], hi[1] + 1):
                for z in range(lo[2], hi[2] + 1):
                    hull.pop((x, y, z))
                    if box.get("mirror"):
                        hull.pop((-x, y, z))
    # ribs: half blocks down both sides and across the top at each rib (the deckplan's ribs round the containers)
    rb = spec.get("ribs")
    if rb:
        col = rb["column"]
        for z in rb["z"]:
            for y in range(rb["side"][0], rb["side"][1] + 1):
                hull.put((col, y, z), single((col, y, z), half_pose(0, True)))     # the half toward the hull
                hull.put((-col, y, z), single((-col, y, z), half_pose(0, False)))
            if rb.get("top") is None:                               # no arch over the top (the gap stays open)
                continue
            for x in range(-col, col + 1):
                if (x, rb["top"], z) not in taken:
                    hull.put((x, rb["top"], z), single((x, rb["top"], z), half_pose(1, True)))
    lights = _rib_slabs(spec.get("rib_slabs"), hull, refit, taken)
    for p in parts:
        _defs(p["key"])
        g.place(p["key"], p["min"], p["fwd"], p["up"], color=None, name=p.get("name"))
    for key, at, fw, up, name in lights:
        _defs(key)
        g.place(key, at, fw, up, color=None, name=name)
    wings, cleared, winfo = 0, 0, []
    for w in spec.get("wings", []):
        hz, hy = int(np.floor(w["hub"][0])), int(np.floor(w["hub"][1]))
        for side in (1, -1):
            xs = [c[0] for c in hull.at if c[1] == hy and c[2] == hz and c[0] * side > 0]
            if not xs:
                continue
            xo = max(xs, key=lambda x: x * side)                   # the hull's outermost cell at the hub
            # the stator's body and head sit in its box's -Up cell (its model offset), so Up points outward: the
            # body takes the hull's outermost cell when that is a half block (its outer half free), else the cell
            # beyond it, and the wing mounts on the head beyond the hull
            sub_, fw_, up_, cells_, occs_ = hull.blocks[hull.at[(xo, hy, hz)]]
            o_ = np.asarray(occs_[cells_.index((xo, hy, hz))]).reshape(N, N, N)
            outer = o_[N // 2:] if side > 0 else o_[:N // 2]
            body = xo if not outer.any() else xo + side
            out = "Right" if side > 0 else "Left"
            stator_min = (body, hy, hz) if side > 0 else (body - 1, hy, hz)
            if body == xo:
                hull.pop((xo, hy, hz))
            name = "Starboard" if side > 0 else "Port"
            base = g.place("MotorStator/LargeStator", stator_min, "Forward", out, color=None, name="Wing Rotor " + name)
            tg, centres = (_wing if w.get("panels") else _wing_on_plate)(bp, g, base, name, w, **(
                {"extra": extra} if w.get("panels") else {}))
            # the plate's inner face: its layer (Y = 1) starts a quarter metre out from the head's origin
            xp = (abs((tg.pos + tg.R @ np.array([0.0, 0.25 - 0.05, 0.0]))[0])) / g.gs
            # the plate's footprint and a cell round it (the owner's sketch 2 fix: the pieces under the wing and
            # beside its edges; not the whole disc it sweeps, which would cut the roof's edge: the rotor stays put)
            foot = set()
            for p in centres:
                for dy in (-WING_MARGIN, 0.0, WING_MARGIN):
                    for dz in (-WING_MARGIN, 0.0, WING_MARGIN):
                        foot.add((int(round(p[1] / g.gs + dy)), int(round(p[2] / g.gs + dz))))
            cleared += _clear_wing(hull, refit, side, xp, foot)
            winfo.append(tg.wing_info)
            wings += 1
    if spec.get("interior"):                                       # the room programme (interior.py), before the
        from . import interior as inner                            # skin is placed: its doors replace skin blocks
        if not isinstance(fine, Field):
            raise SystemExit("interior: only a lathe hull has one so far")
        inside = fine.full.copy()
        for (x, y, z) in hull.at:
            inside[x + W, y, z + zo] = False
        info["interior"] = inner.fill(spec["interior"], inside, W, hull, g,
                                      recesses=spec["lathe"].get("cuts", []), bp=bp,
                                      arms=spec["lathe"].get("arms"), ghost_arms=spec["lathe"].get("arms_ghost"))
    paint = spec.get("paint") or {}
    for key in sorted(hull.blocks):
        sub, fw, up, cells, occs = hull.blocks[key]
        if all(g.at(c) is None for c in cells):
            _defs("CubeBlock/" + sub)
            colour, skin = _paint_at(paint, np.mean(cells, 0), (spec.get("lathe") or {}).get("cuts", ()))
            g.place("CubeBlock/" + sub, key, fw, up, **({"color": colour} if colour else {}), skin=skin)
    if paint.get("wings"):                                         # the wings' armour and panels
        for gr in bp.grids[1:]:
            for b in gr.blocks:
                part = "panels" if b.type == "SolarPanel" else ("armour" if b.type == "CubeBlock" else None)
                if part and paint["wings"].get(part):
                    b.color = hsv_mask(paint["wings"][part]["colour"])
                    b.skin = paint["wings"][part].get("skin")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "bp.sbc"), "w", encoding="utf-8") as fh:
        fh.write(bp.to_xml(spec["name"], spec["name"]))
    info["blocks"] = sum(len(gr.blocks) for gr in bp.grids)
    info["armour_blocks"] = info["blocks"] - info.get("interior", {}).get("blocks", 0)
    info["cells"] = [2 * W + 1, info["cells_up"], info["cells_along"]]
    info["wings"] = wings
    info["wing_parts"] = winfo
    info["cleared_behind_wings"] = cleared
    used = {}
    for key, (sub, *_rest) in hull.blocks.items():
        used[sub] = used.get(sub, 0) + 1
    info["modded"] = {s: n for s, n in sorted(used.items()) if s in ps.mod or any(s == m[0] for m in ps.multi)}
    return info


def _across(v, k):
    """A horizontal distance from the axis scaled k times, a cell edge kept on a cell edge (the axis runs through
    the middle of a cell, so edges sit at half cells: 1.5 -> 3.5 at k = 2; a cell's middle goes to an edge)."""
    return float(np.sign(v)) * (abs(v) * k + (k - 1) / 2.0) if v else 0.0


def scaled(spec, k):
    """A lathe spec k times larger (the Lormar's 1:4 from its 1:8, the owner 2026-11-05: the two built in
    parallel, small changes made at 1:8 and batched to 1:4). Heights scale by k; distances out from the axis by k
    with cell edges kept on edges (_across), so the 16-sided plan and the boxes stay whole-block."""
    if not spec.get("lathe") or spec.get("views") or spec.get("parts"):
        raise SystemExit("scale: only a lathe spec without parts scales (%s)" % spec.get("name"))
    s = json.loads(json.dumps(spec))
    L = s["lathe"]
    A = lambda v: _across(v, k)
    Y = lambda v: v * k
    L["profile"] = [[A(r), Y(y)] for r, y in L["profile"]]
    L["boxes"] = [[A(b[0]), Y(b[1]), A(b[2]), A(b[3]), Y(b[4]), A(b[5])] for b in L.get("boxes", [])]
    L["cuts"] = [[A(b[0]), Y(b[1]), A(b[2]), A(b[3]), Y(b[4]), A(b[5])] for b in L.get("cuts", [])]
    for arm in L.get("arms", []):
        own = (arm.get("at_scale") or {}).get(str(k))
        if own:                                                    # its own sizes at this scale (the owner,
            arm.update(own)                                        # 2026-11-10: the arms wider than tall at 1:4,
            continue                                               # not doubled), in this scale's cells
        arm["y"] = [Y(v) for v in arm["y"]]
        arm["half_width"] = A(arm["half_width"])
        arm["reach"] = A(arm["reach"])
        if "start" in arm:
            arm["start"] = A(arm["start"])
        if arm.get("pod"):
            pw, py0, py1, pr0, pr1 = arm["pod"]
            arm["pod"] = [A(pw), Y(py0), Y(py1), A(pr0), A(pr1)]
        if arm.get("pod_tip"):
            arm["pod_tip"] = arm["pod_tip"] * k
    for z in L.get("plan_zones", []):
        z["y"] = [Y(v) for v in z["y"]]
    for d in L.get("domes", []):
        d["at"] = [A(d["at"][0]), Y(d["at"][1]), A(d["at"][2])]
        d["r"] = d["r"] * k
    for w in L.get("webs", []):
        w["outline"] = [[A(r), Y(y)] for r, y in w["outline"]]
        w["half_width"] = A(w.get("half_width", 0.5))
    for zn in (s.get("paint") or {}).get("zones", []):            # paint zones by place scale with the hull
        for key_ in ("x", "z", "r"):
            if key_ in zn:
                zn[key_] = [A(v) for v in zn[key_]]
        if "y" in zn:                                              # inclusive rows: the top row's k rows kept
            zn["y"] = [Y(zn["y"][0]), Y(zn["y"][1]) + k - 1]
    if s.get("length_m"):
        s["length_m"] = s["length_m"] * k
    if s.get("interior"):
        from . import interior
        s["interior"] = interior.scaled(s["interior"], k)
    s["scaled_from"] = {"name": spec.get("name"), "k": k}
    return s


def load(path):
    """A spec; "base": another spec it extends (its keys, with this one's over them; "lathe_merge": keys merged
    into the base's lathe, for variants of one turned hull; "scale": the base's lathe that many times larger
    first, so a 1:4 build follows its 1:8 base and a rebuild batches the 1:8's changes; "interior": a room
    programme or its file (interior.py), "interior_merge": per-section overrides over the base's)."""
    spec = json.load(open(path, encoding="utf-8"))
    here = os.path.dirname(os.path.abspath(path))
    if "base" in spec:
        base = load(os.path.join(here, spec.pop("base")))
        if spec.get("scale"):                                      # the base scaled first; this spec's keys over it
            base = scaled(base, spec.pop("scale"))
        merge = spec.pop("lathe_merge", None)
        imerge = spec.pop("interior_merge", None)
        if isinstance(spec.get("interior"), str):
            spec["interior"] = _interior_file(os.path.join(here, spec["interior"]))
        base.update(spec)
        if merge:
            base["lathe"] = dict(base["lathe"], **merge)
        if imerge:
            from . import interior
            base["interior"] = interior.merged(base["interior"], imerge)
        spec = base
    elif isinstance(spec.get("interior"), str):
        spec["interior"] = _interior_file(os.path.join(here, spec["interior"]))
    if spec.get("interior_only") and spec.get("interior"):         # a template: one part of a station's programme
        from . import interior
        spec["interior"] = interior.resolve(spec["interior"], here, only=spec.pop("interior_only"))
    spec.setdefault("_dir", here)
    return spec


def _interior_file(path):
    """A room programme from its file, its halls' templates read (interior.resolve)."""
    from . import interior
    return interior.resolve(json.load(open(path, encoding="utf-8")), os.path.dirname(os.path.abspath(path)))
