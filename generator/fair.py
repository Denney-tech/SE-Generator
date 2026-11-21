"""Fairing a grown hull's skin (the owner, 2026-11-20: "corners/edges of the ship", the IV's item 6 after the
Lormar-inspired smoothing): the seams growth leaves where its copied, swept and chamfered pieces meet (seams.py), each
seam's pieces refitted to the hull's surface smoothed and to their neighbours' faces, in the source's own skin shapes.

  fair(src, orig=None, out_root=None, drop=()) -> (path, note)

A generic pass for any grown hull, a chain step (--stretch ...:fair):
- **Which seams:** those growth made; a seam whose two pieces (shape, pose, direction) form a seam somewhere in the
  chain's source is the design's own (the III's 1:2 bow and stern corners) and stays.
- **The target:** the grid's armour occupancy (lib/armorfit's lattice, N per cell) blurred a cell wide (SIGMA) and cut
  at half: the surface the hull's steps smooth to.
- **The shapes:** the light armour shapes the source's own skin uses (its style), else every fitter shape.
- **A refit is kept** only where it scores better on the target and the faces together (W), seams no more, every face
  toward a block that stays, toward air inside the hull or toward a room as solid as before (rooms stay sealed, nothing
  is exposed), and a mounted face meeting a neighbour's, its neighbours still joined (verify.loose).
- **Fittings in the skin** (FITTINGS: lights, cameras, searchlights): after the seam passes, each piece beside one takes
  the pose of the piece beyond it along that line (seaming no more, still mounted), and the passes run again with those
  pieces held: a fitting doesn't bend the run it sits in.
- **drop** (--stretch ...:fair:drop=TYPE@PLACES): fittings of a type facing out of the named surfaces taken out first;
  each cell takes the run's piece where its two sides along a line agree.
"""
import json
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


FITTINGS = ("InteriorLight", "ReflectorLight", "LightingBlock", "CameraBlock", "Searchlight")   # set into the skin


def _out_toward(g, opn, c, d, reach=3):
    """The open space outside the hull is that way from c: the next cell, or beyond fittings bolted over that face
    (a thruster over a side light), never through armour."""
    for k in range(1, reach + 1):
        n = (c[0] + d[0] * k, c[1] + d[1] * k, c[2] + d[2] * k)
        if n in opn:
            return True
        b = g.occ.get(n)
        if b is None or "Armor" in b.subtype:
            return False
    return False


def _drop(path, m, drop, out):
    """--stretch ...:drop=TYPE@PLACES: the main grid's one-cell blocks of a type (Searchlight, CameraBlock ...) facing
    out of the named surfaces (top, bottom, sides, ends) taken out, a cube of the armour beside them in each cell (the
    fairing then gives it the run's piece). Returns the cells."""
    import copy
    from .analyze import frame
    from .analyze.shell import ship_axes
    g = m.main
    f_, u_, r_ = (tuple(int(x) for x in v) for v in ship_axes(frame.analyse(m)))
    place_of = {u_: "top", tuple(-x for x in u_): "bottom", r_: "sides", tuple(-x for x in r_): "sides",
                f_: "ends", tuple(-x for x in f_): "ends"}
    opn = set(air.envelope(g)["open"])
    cells = set()
    for b in g.blocks:
        if len(b.cells()) != 1:
            continue
        c = tuple(int(v) for v in b.cells()[0])
        places = next((pl for t, pl in drop if t.lower() == b.type.lower()), None)
        if places is None:
            continue
        faces = {place_of.get(d) for d in N6 if _out_toward(g, opn, c, d)}
        if faces & set(places):
            cells.add(c)
    if not cells:
        return set()
    tree = ET.parse(path)
    grid = list(tree.getroot().iter("CubeGrid"))[g.index]
    cbs = grid.find("CubeBlocks")
    elems = list(cbs)
    elem = {id(b): e for b, e in zip(g.blocks, elems)}
    for c in cells:
        like = next((g.occ[n] for n in ((c[0] + d[0], c[1] + d[1], c[2] + d[2]) for d in N6)
                     if n in g.occ and "Armor" in g.occ[n].subtype and len(g.occ[n].cells()) == 1), None)
        if like is None:
            continue
        e2 = copy.deepcopy(elem[id(like)])
        e2.find("SubtypeName").text = "LargeBlockArmorBlock" if g.large else "SmallBlockArmorBlock"
        bo = e2.find("BlockOrientation")
        if bo is not None:
            bo.set("Forward", "Forward")
            bo.set("Up", "Up")
        for a, v in zip("xyz", c):
            e2.find("Min").set(a, str(v))
        cbs.remove(elem[id(g.occ[c])])
        cbs.append(e2)
    tree.write(out, encoding="utf-8", xml_declaration=True)
    return cells


def refit_cells(g, cells, ring=1):
    """Some pieces of a grid's skin faired as the chain step fairs a seam's (a stage's own additions: --bank
    DIR:cover's shroud): each light armour piece in cells, and those within ring cells of them, refitted to the grid's
    armour occupancy blurred a cell wide and to its neighbours' faces, in the skin shapes the grid already uses; faces
    toward a block that stays (a thruster's side) or air inside as solid as before, every piece still mounted, and
    only where the score improves. {cell: (subtype, fwd, up)}."""
    fit = armorfit.Fitter()
    env = air.envelope(g)
    skin, opn = set(env["skin"]), set(env["open"])
    state = {}
    for c, b in g.occ.items():
        c = tuple(int(v) for v in c)
        if len(b.cells()) == 1 and b.subtype in fit.all and c in skin:
            o = next((oo for f, u, oo in fit.all[b.subtype] if f == b.fwd and u == b.up), None)
            if o is not None:
                state[c] = (b.subtype, b.fwd, b.up, o.reshape(N, N, N))
    style = {s_[0] for s_ in state.values()}
    cands = [(s, f, u, o.reshape(N, N, N)) for s, f, u, o in fit.cands if s in style]
    todo = {tuple(int(v) for v in c) for c in cells}
    for _ in range(ring):
        todo |= {(c[0] + d[0], c[1] + d[1], c[2] + d[2]) for c in todo for d in N6}
    todo &= set(state)
    if not todo:
        return {}
    from scipy import ndimage
    cells_ = np.array(list(g.occ.keys()), int)
    lo = cells_.min(0) - 2
    hi = cells_.max(0) + 2
    vol = np.zeros(tuple((hi - lo + 1) * N), np.float32)
    for c, b in g.occ.items():
        c = tuple(int(v) for v in c)
        o_ = state[c][3] if c in state else None
        i = (np.array(c) - lo) * N
        vol[i[0]:i[0] + N, i[1]:i[1] + N, i[2]:i[2] + N] = 1.0 if o_ is None else o_
    blur = ndimage.gaussian_filter(vol, SIGMA)

    def target(c):
        i = (np.array(c) - lo) * N
        return blur[i[0]:i[0] + N, i[1]:i[1] + N, i[2]:i[2] + N] > 0.5

    def cost(c, o):
        mis = 0.0
        for d in N6:
            n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            mine = _face(o, d)
            if n in state:
                mis += float((mine != _face(state[n][3], tuple(-x for x in d))).mean())
            elif n in g.occ or n not in opn:          # a block that stays, or air inside: as solid as before
                if (_face(state[c][3], d) & ~mine).any():
                    return None
        return mis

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
    changed = {}
    for _ in range(PASSES):                           # (each pass decided from one state, then applied together: the
        props = {}                                    # result doesn't hang on the order, so a symmetric hull stays so)
        for c in sorted(todo):
            o0 = state[c][3]
            base = cost(c, o0)
            if base is None:
                continue
            tgt = target(c)
            k0 = float((o0 != tgt).mean()) + W * base / 6.0
            best = None
            for s, f, u, o in cands:
                r = cost(c, o)
                if r is None:
                    continue
                key = float((o != tgt).mean()) + W * r / 6.0
                if key >= k0 - 1e-6 or (best is not None and key >= best[0]):
                    continue
                if not mount_ok(c, s, f, u):
                    continue
                best = (key, s, f, u, o)
            if best and best[1:4] != state[c][:3]:
                props[c] = best[1:]
        if not props:
            break
        old = {c: state[c] for c in props}
        state.update(props)
        for c in props:                               # (two neighbours changed at once: each still mounted, or back)
            if not joined(c, {}) or any(n in g.occ and len(g.occ[n].cells()) == 1 and not joined(n, {})
                                        for n in ((c[0] + d[0], c[1] + d[1], c[2] + d[2]) for d in N6)):
                state[c] = old[c]
        moved = [c for c in props if state[c] is not old[c]]
        for c in moved:
            changed[c] = state[c][:3]
        if not moved:
            break
    return {c: v for c, v in changed.items()}


def fair(src, orig=None, out_root=None, drop=()):
    """src's main grid's skin faired (see the module): (path, note). drop: [(block type, [places])] taken out first."""
    from . import design as design_mod
    from .paths import BUILD
    name = convert.work_name(src)
    work = os.path.join(out_root or os.path.join(BUILD, "designs"), name)
    path = design_mod.source_blueprint(src, os.path.join(work, "source"))
    prev, src_path = os.path.dirname(path), path
    m = Model("file:" + path)
    dest = os.path.join(work, "fair")
    os.makedirs(dest, exist_ok=True)
    dropped = set()
    if drop:
        pre = os.path.join(dest, "dropped.sbc")
        dropped = _drop(path, m, drop, pre)
        if dropped:
            path = pre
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

    # a fitting set into a run of armour (a light, a camera, a searchlight) doesn't bend the run (the owner,
    # 2026-11-20: the armour around the aft camera "use the 1:2 tips and orient like the armor around it instead of
    # facing the base at the camera's sides"): each piece beside one takes the pose of the piece beyond it along that
    # line, and a dropped fitting's cell the run's piece where both sides of it agree
    fits_ = {tuple(int(v) for v in c) for c, b in g.occ.items() if b.type in FITTINGS and len(b.cells()) == 1
             and tuple(int(v) for v in c) in skin}

    def solid_ok(c, o, far):
        """Faces toward air inside as solid as before; toward a block that stays too, unless the piece copied (at
        far) meets a block the same way (the run already shows that face: a 1:2 tip's thin edge)."""
        for d in N6:
            n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            if n in state or n in fits_ or n in dropped:
                continue
            nf = (far[0] + d[0], far[1] + d[1], far[2] + d[2])
            if n in g.occ and nf in g.occ and nf not in state:
                continue
            if (n in g.occ or n not in opn) and (_face(state[c][3], d) & ~_face(o, d)).any():
                return False
        return True

    def seams_at(c, o):                               # (seams with the skin's armour neighbours)
        return sum(float((_face(o, d) != _face(state[n][3], tuple(-x for x in d))).mean()) > seams_mod.SEAM
                   for d in N6 for n in [(c[0] + d[0], c[1] + d[1], c[2] + d[2])] if n in state)

    def take(c, pose_, far):
        s, f, u = pose_
        o = next((oo for ff, uu, oo in fit.all[s] if ff == f and uu == u), None)
        if o is None:
            return False
        o = o.reshape(N, N, N)
        if (s, f, u) == state[c][:3] or not solid_ok(c, o, far) or not mount_ok(c, s, f, u) or (
                c not in dropped and seams_at(c, o) > seams_at(c, state[c][3])):
            return False
        state[c] = (s, f, u, o)
        changed[c] = (s, f, u)
        return True

    def passes(held):                                 # (the seam passes, the pieces in held left)
        for _ in range(PASSES):
            n_ch = 0
            for c in sorted(seam_cells() - own_cells - held):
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

    passes(set())

    # (after the fairing: the run beside a fitting is the faired run)
    runs = 0
    for fc in sorted(fits_ | dropped):
        for d in N6:
            c = (fc[0] + d[0], fc[1] + d[1], fc[2] + d[2])
            far = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            if c in state and c not in dropped and far in state and far not in dropped:
                runs += take(c, state[far][:3], far)
    for c in sorted(dropped):
        if c not in state:
            continue
        for d in N6[::2]:
            a_, b_ = (c[0] + d[0], c[1] + d[1], c[2] + d[2]), (c[0] - d[0], c[1] - d[1], c[2] - d[2])
            if a_ in state and b_ in state and state[a_][:3] == state[b_][:3] and take(c, state[a_][:3], a_):
                runs += 1
                break
    held_ = {c for c in changed if c in dropped or any(
        (c[0] + d[0], c[1] + d[1], c[2] + d[2]) in fits_ | dropped for d in N6)}
    if runs:
        passes(held_)                                 # (the skin around them faired again, those pieces held)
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
    out = os.path.join(dest, "bp.sbc")
    tree.write(out, encoding="utf-8", xml_declaration=True)
    for side in ("grow.json", "stretch.json"):         # (the cells are where they were: carried as they are)
        if os.path.exists(os.path.join(prev, side)):
            shutil.copyfile(os.path.join(prev, side), os.path.join(dest, side))
    # a manual step's hand-placed blocks and painted zones, carried as a build carries them (a dropped fitting's
    # cell is the hull's now: its anchor goes)
    from . import edit as edit_mod
    manual = [m_ for m_ in edit_mod.manual_of(src_path)
              if tuple(int(v) for v in m_["min"]) not in dropped]
    zones = edit_mod.zones_of(src_path)
    for name, key, val in (("manual.json", "manual", manual), ("zones.json", "zones", zones)):
        f_ = os.path.join(dest, name)
        if val:
            json.dump({key: val, "from": "file:" + src_path}, open(f_, "w", encoding="utf-8"),
                      indent=1)
        elif os.path.exists(f_):
            os.remove(f_)
    after = len(seams_mod.seams(Model("file:" + out).main))
    note = (("%d fittings taken out (--stretch ...:drop); " % len(dropped) if dropped else "") +
            "%d pieces beside a fitting continue their run; " % runs +
            "the skin faired: %d pieces refitted to the hull's surface smoothed and their neighbours' faces (%s), "
            "seams %d -> %d (%d the design's own kept)" % (
                len(changed), "the source's skin shapes" if style else "every armour shape", before, after, len(own)))
    return out, note
