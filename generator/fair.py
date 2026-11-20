"""Fairing a grown hull's skin (the owner, 2026-11-20: "corners/edges of the ship", the IV's item 6 after the
Lormar-inspired smoothing): the seams growth leaves where its copied, swept and chamfered pieces meet (seams.py), each
seam's pieces refitted to the hull's surface smoothed and to their neighbours' faces, in the source's own skin shapes.

  fair(src, orig=None, out_root=None) -> (path, note)

A generic pass for any grown hull, a chain step (--stretch ...:fair):
- **Which seams:** those growth made; a seam whose two pieces (shape, pose, direction) form a seam somewhere in the
  chain's source is the design's own (the III's 1:2 bow and stern corners) and stays.
- **The target:** the grid's armour occupancy (lib/armorfit's lattice, N per cell) blurred a cell wide (SIGMA) and cut
  at half: the surface the hull's steps smooth to.
- **The shapes:** the light armour shapes the source's own skin uses (its style), else every fitter shape.
- **A refit is kept** only where it scores better on the target and the faces together (W), seams no more, every face
  toward a block that stays, toward air inside the hull or toward a room as solid as before (rooms stay sealed, nothing
  is exposed), and a mounted face meeting a neighbour's, its neighbours still joined (verify.loose).
"""
import os
import shutil
import xml.etree.ElementTree as ET

import numpy as np

from . import blockfaces, blueprint, convert
from . import seams as seams_mod
from .analyze import air
from .analyze.model import Model
from .lib import armorfit

N = armorfit.N
SIGMA = 8.0                  # the blur, voxels (N to a cell: a cell wide)
W = 0.5                      # the faces' mismatch against the target's, in a refit's score
PASSES = 6
N6 = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


def _face(o, d):
    k = int(np.argmax(np.abs(d)))
    return np.take(o, N - 1 if d[k] > 0 else 0, axis=k)


def _mount(key, f, u, d):
    loc = tuple(int(v) for v in np.rint(blueprint.block_basis(f, u).T @ np.array(d, float)))
    return blockfaces.coverage(key).get(loc, 0.0)


def fair(src, orig=None, out_root=None):
    """src's main grid's skin faired (see the module): (path, note)."""
    from . import design as design_mod
    from .paths import BUILD
    name = convert.work_name(src)
    work = os.path.join(out_root or os.path.join(BUILD, "designs"), name)
    path = design_mod.source_blueprint(src, os.path.join(work, "source"))
    prev = os.path.dirname(path)
    m = Model("file:" + path)
    g = m.main
    fit = armorfit.Fitter()
    env = air.envelope(g)
    skin, opn = set(env["skin"]), set(env["open"])

    style, pats = set(), set()
    if orig:                                          # the source's skin shapes and its own seams
        g0 = Model(orig).main
        sk0 = set(air.envelope(g0)["skin"])
        style = {b.subtype for c, b in g0.occ.items() if c in sk0 and b.subtype in fit.all and len(b.cells()) == 1}
        for c0, n0, _ in seams_mod.seams(g0):
            a_, b_ = g0.occ[c0], g0.occ[n0]
            pats.add((a_.subtype, a_.fwd, a_.up, b_.subtype, b_.fwd, b_.up, tuple(int(n0[i] - c0[i]) for i in range(3))))
    cands = [(s, f, u, o.reshape(N, N, N)) for s, f, u, o in fit.cands if not style or s in style]

    state = {}                                        # cell -> (subtype, fwd, up, occupancy): the refittable pieces
    for c, b in g.occ.items():
        c = tuple(int(v) for v in c)
        if len(b.cells()) == 1 and b.subtype in fit.all and c in skin:
            o = next((oo for f, u, oo in fit.all[b.subtype] if f == b.fwd and u == b.up), None)
            if o is not None:
                state[c] = (b.subtype, b.fwd, b.up, o.reshape(N, N, N))
    own = set()
    for c, n, _ in seams_mod.seams(g):
        a_, b_ = g.occ[c], g.occ[n]
        if (a_.subtype, a_.fwd, a_.up, b_.subtype, b_.fwd, b_.up, tuple(int(n[i] - c[i]) for i in range(3))) in pats:
            own.add((tuple(int(v) for v in c), tuple(int(v) for v in n)))

    from scipy import ndimage
    cells_ = np.array(list(g.occ.keys()), int)
    lo = cells_.min(0) - 2
    hi = cells_.max(0) + 2
    vol = np.zeros(tuple((hi - lo + 1) * N), np.float32)
    for c, b in g.occ.items():
        c = tuple(int(v) for v in c)
        o_ = state[c][3] if c in state else None
        if o_ is None and b.subtype in fit.all and len(b.cells()) == 1:
            o_ = next((oo for f, u, oo in fit.all[b.subtype] if f == b.fwd and u == b.up), None)
            o_ = None if o_ is None else o_.reshape(N, N, N)
        i = (np.array(c) - lo) * N
        vol[i[0]:i[0] + N, i[1]:i[1] + N, i[2]:i[2] + N] = 1.0 if o_ is None else o_
    blur = ndimage.gaussian_filter(vol, SIGMA)

    def target(c):
        i = (np.array(c) - lo) * N
        return blur[i[0]:i[0] + N, i[1]:i[1] + N, i[2]:i[2] + N] > 0.5

    def cost(c, o):
        """(seams with the skin's armour neighbours, their faces' mismatch), None where a face that must stay solid
        would open."""
        n_seam, mis = 0, 0.0
        for d in N6:
            n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            mine = _face(o, d)
            if n in state:
                mm = float((mine != _face(state[n][3], tuple(-x for x in d))).mean())
                mis += mm
                n_seam += mm > seams_mod.SEAM
            elif n in g.occ or n not in opn:          # a block that stays, or air inside: as solid as before
                if (_face(state[c][3], d) & ~mine).any():
                    return None
        return n_seam, mis

    def pose(c):
        if c in state:
            return ("CubeBlock/" + state[c][0], state[c][1], state[c][2], 1)
        b = g.occ.get(c)
        return None if b is None else (b.key, b.fwd, b.up, len(b.cells()))

    def joined(c, over):
        pc = over.get(c) or pose(c)
        for d in N6:
            if _mount(pc[0], pc[1], pc[2], d) <= 0:
                continue
            pn = over.get((c[0] + d[0], c[1] + d[1], c[2] + d[2])) or pose((c[0] + d[0], c[1] + d[1], c[2] + d[2]))
            if pn is not None and (pn[3] > 1 or _mount(pn[0], pn[1], pn[2], tuple(-x for x in d)) > 0):
                return True
        return False

    def mount_ok(c, s, f, u):
        over = {c: ("CubeBlock/" + s, f, u, 1)}
        if not joined(c, over):
            return False
        for d in N6:
            n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            if n in g.occ and len(g.occ[n].cells()) == 1 and joined(n, {}) and not joined(n, over):
                return False
        return True

    def seam_cells():
        out_ = set()
        for c in state:
            for d in N6[::2]:
                n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                if (c, n) in own or n not in state:
                    continue
                if float((_face(state[c][3], d) != _face(state[n][3], tuple(-x for x in d))).mean()) > seams_mod.SEAM:
                    out_ |= {c, n}
        return out_
    own_cells = {x for pr in own for x in pr}

    before = len(seams_mod.seams(g))
    changed = {}
    for _ in range(PASSES):
        n_ch = 0
        for c in sorted(seam_cells() - own_cells):
            o0 = state[c][3]
            base = cost(c, o0)
            if base is None:
                continue
            tgt = target(c)
            best = None
            for s, f, u, o in cands:
                r = cost(c, o)
                if r is None or r[0] > base[0]:
                    continue
                key = float((o != tgt).mean()) + W * r[1] / 6.0
                if best is not None and key >= best[0]:
                    continue
                if not mount_ok(c, s, f, u):
                    continue
                best = (key, s, f, u, o)
            if best and best[0] < float((o0 != tgt).mean()) + W * base[1] / 6.0 - 1e-6 and best[1:4] != state[c][:3]:
                state[c] = best[1:]
                changed[c] = best[1:4]
                n_ch += 1
        if not n_ch:
            break

    tree = ET.parse(path)
    grid = list(tree.getroot().iter("CubeGrid"))[g.index]
    for e in grid.find("CubeBlocks"):
        mn = e.find("Min")
        c = tuple(int(mn.get(a, 0)) for a in "xyz") if mn is not None else None
        if c in changed:
            s, f, u = changed[c]
            e.find("SubtypeName").text = s
            bo = e.find("BlockOrientation")
            if bo is None:
                bo = ET.SubElement(e, "BlockOrientation")
            bo.set("Forward", f)
            bo.set("Up", u)
    dest = os.path.join(work, "fair")
    os.makedirs(dest, exist_ok=True)
    out = os.path.join(dest, "bp.sbc")
    tree.write(out, encoding="utf-8", xml_declaration=True)
    for side in ("grow.json", "stretch.json"):         # (the cells are where they were: carried as they are)
        if os.path.exists(os.path.join(prev, side)):
            shutil.copyfile(os.path.join(prev, side), os.path.join(dest, side))
    after = len(seams_mod.seams(Model("file:" + out).main))
    note = ("the skin faired: %d pieces refitted to the hull's surface smoothed and their neighbours' faces (%s), "
            "seams %d -> %d (%d the design's own kept)" % (
                len(changed), "the source's skin shapes" if style else "every armour shape", before, after, len(own)))
    return out, note
