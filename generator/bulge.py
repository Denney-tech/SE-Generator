"""A local bulge (the owner, 2026-11-18: "more of a 'bulge' for the growth than purely straight-extruded hull walls";
the production section widened so layout B's refinery/assembler pairs stand beside the central catwalk): a width
stretch confined to some stations of the hull's length, a cell or more each side, its ends chamfered.

For the stations a zone takes (a stretch's new section: grow.json), on each side the cut runs just beyond the zone's
outermost air column; within those stations everything beyond the cut moves out (the hull's side, the flange, what
they carry), the cut's slice is copied into the cells it leaves (floor, air, roof: the room gets wider), and where
the moved side meets the hull that didn't move, fore and aft, the open cell takes a 45-degree chamfer (the armour
fitter's piece for the wedge between the old side's line and the new), in the moved block's colour. The zone's cells
and the stretch's side files (stretch.json, grow.json) are carried, the zone widened. The variant check holds the
result to a stretch's terms.
"""
import collections
import copy
import json
import os
import random
import xml.etree.ElementTree as ET

import numpy as np

from . import convert
from .analyze import air, frame
from .analyze.model import Model, VEC2DIR
from .analyze.shell import ship_axes


def _add(c, v, n=1):
    return tuple(int(c[i] + n * v[i]) for i in range(3))


def bulge(src, zone="production", by=1, out_root=None):
    """The stations `zone` takes in the source's grow.json bulged out `by` cells each side: (path, note). ValueError
    when there's no such zone, a block crosses the bulge's ends, or the result breaks what a stretch must keep."""
    from . import design as design_mod, stretch, verify
    from .paths import BUILD
    name = convert.work_name(src)
    work = os.path.join(out_root or os.path.join(BUILD, "designs"), name)
    path = design_mod.source_blueprint(src, os.path.join(work, "source"))
    prev = os.path.dirname(path)
    try:
        comps = json.load(open(os.path.join(prev, "grow.json"), encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("no zones to bulge: %s has no grow.json beside it" % src)
    zcells = [tuple(int(v) for v in c) for comp in comps.get("compartments") or [] if comp.get("zone") == zone
              for c in comp.get("cells") or ()]
    if not zcells:
        raise ValueError("no %s zone to bulge in %s" % (zone, src))
    model = Model("file:" + path)
    g = model.main
    fr = frame.analyse(model)
    f, u, r = (np.array([int(x) for x in v]) for v in ship_axes(fr))
    kl, kw = int(np.argmax(np.abs(f))), int(np.argmax(np.abs(r)))
    lo_l, hi_l = min(c[kl] for c in zcells), max(c[kl] for c in zcells)
    span = lambda c: lo_l <= c[kl] <= hi_l               # noqa: E731
    airres = air.analyse(model)
    open_ = set(airres["env"]["open"])
    cuts = {}
    for s in (1, -1):
        cuts[s] = max(c[kw] * s for c in zcells) * s     # the zone's outermost column that side
    mid = (cuts[1] + cuts[-1]) / 2.0

    def side_of(c):
        return 1 if c[kw] > mid else -1

    def beyond(c):
        s = side_of(c)
        return span(c) and (c[kw] - cuts[s]) * s > 0

    for b in g.blocks:
        cs = b.cells()
        inn = [span(c) for c in cs]
        if any(inn) and not all(inn) and any(beyond(c) for c in cs if span(c)):
            raise ValueError("%s crosses the bulge's end (station %d..%d): a bulge there would part it" % (
                b.key, lo_l, hi_l))
        out_ = [beyond(c) for c in cs]
        if any(out_) and not all(out_):
            raise ValueError("%s crosses the bulge's cut (%s %d): a bulge there would part it" % (
                b.key, "xyz"[kw], cuts[side_of(cs[0])]))
    tree = ET.parse(path)
    root = tree.getroot()
    grids = list(root.iter("CubeGrid"))
    main = grids[g.index]
    blocks_x = list(main.find("CubeBlocks"))
    elem = {id(b): e for b, e in zip(g.blocks, blocks_x)}
    rng = random.Random(lo_l * 31 + hi_l)
    used = {e.text for e in root.iter("EntityId") if e.text}

    def new_id():
        while True:
            e = str(rng.randrange(72057594037927936, 144115188075855872))
            if e not in used:
                used.add(e)
                return e

    def put(e0, cell, sub=None, fwd=None, up=None):
        e = copy.deepcopy(e0)
        if sub:
            e.find("SubtypeName").text = sub
            o = e.find("BlockOrientation")
            if o is None:
                o = ET.SubElement(e, "BlockOrientation")
            o.set("Forward", fwd)
            o.set("Up", up)
        m = stretch._min(e)
        for a, v in zip("xyz", cell):
            m.set(a, str(int(v)))
        eid = e.find("EntityId")
        if eid is not None:
            eid.text = new_id()
        return e

    new, moved, copied = [], 0, 0
    for b, e in zip(g.blocks, blocks_x):
        cs = b.cells()
        if all(beyond(c) for c in cs):
            stretch._shift_vec(stretch._min(e), kw, by * side_of(cs[0]))
            moved += 1
    # the cut's slice copied into the cells the side left (single-cell blocks; the rest of the slice stays air)
    for b in g.blocks:
        cs = b.cells()
        if len(cs) != 1 or not span(cs[0]) or cs[0][kw] not in (cuts[1], cuts[-1]):
            continue
        c = cs[0]
        s = 1 if c[kw] == cuts[1] else -1
        for i in range(1, by + 1):
            cell = list(c)
            cell[kw] += i * s
            new.append(put(elem[id(b)], tuple(cell)))
            copied += 1
    # the end rows keep the old side's line closed too (what stood there moved out, but the hull beyond the bulge
    # leans on it: a bow slope doesn't hold air on its inner face): a copy of the block that moved, where nothing
    # was copied into the cell
    copied_cells = set()
    for e in new:
        m = stretch._min(e)
        copied_cells.add(tuple(int(m.get(a_)) for a_ in "xyz"))
    for b in g.blocks:
        cs = b.cells()
        if len(cs) != 1 or not beyond(cs[0]) or cs[0][kl] not in (lo_l, hi_l):
            continue
        if (cs[0][kw] - cuts[side_of(cs[0])]) * side_of(cs[0]) > by:
            continue                                      # (a block further out moved into its cell)
        if cs[0] in copied_cells or b.lib.get("family") not in ("light armour", "heavy armour", "armour panels",
                                                                 "walls and pillars"):
            continue
        new.append(put(elem[id(b)], cs[0]))
        copied += 1
    # the ends: the cell beside the moved side, fore and aft of the span, where the old side goes on: a chamfer
    from .lib import armorfit
    fit = armorfit.Fitter()
    lat = armorfit.lattice()                               # voxel centres of a cell, 0..1 on each axis
    chamfers = 0
    moved_cells = {}
    for b in g.blocks:
        cs = b.cells()
        if all(beyond(c) for c in cs) and len(cs) == 1 and b.lib.get("family") in ("light armour", "heavy armour"):
            moved_cells[cs[0]] = b
    for c, b in moved_cells.items():
        s = side_of(c)
        if not any(_add(c, tuple(int(x) for x in (r * s))) in open_ for _ in (0,)) and \
                _add(c, tuple(int(x) for x in r * s)) in g.occ:
            continue                                      # (not the outer face of the side)
        for end, dl in ((lo_l, -1), (hi_l, 1)):
            if c[kl] != end:
                continue
            new_c = list(c)
            new_c[kw] += by * s
            gap = list(new_c)
            gap[kl] += dl
            gap = tuple(gap)
            old_line = list(c)
            old_line[kl] += dl
            if tuple(gap) in g.occ or tuple(old_line) not in g.occ:
                continue
            # the wedge: full along the up axis, in the length-width plane the half toward the bulge and inward
            pts = np.asarray(lat, float) + 0.5               # 0..1 across the cell
            wv = pts[:, kw] if s > 0 else 1 - pts[:, kw]       # 0 inner face .. 1 outer face, across
            lv = pts[:, kl] if dl < 0 else 1 - pts[:, kl]      # 0 far end .. 1 the bulge's end, along
            target = wv <= lv
            sub, fwd, up, miss = fit.fit(target)
            new.append(put(elem[id(b)], gap, sub=sub, fwd=fwd, up=up))
            chamfers += 1
    cb = main.find("CubeBlocks")
    for e in new:
        cb.append(e)
    for v in main.iter("Vector3I"):                      # group cells
        cell = [int(v.findtext(a) or 0) for a in "XYZ"]
        if beyond(cell):
            v.find("XYZ"[kw]).text = str(cell[kw] + by * side_of(cell))
    for tag in ("ConveyorLines", "OxygenRooms", "Skeleton", "XMirroxPlane", "YMirroxPlane", "ZMirroxPlane"):
        x = main.find(tag)
        if x is not None:
            main.remove(x)
    # the grids a moved block carries move with it
    from .analyze.modules import subtree
    Rw = np.asarray(g.R, float)
    base = grids[0].find("PositionAndOrientation")
    f0 = np.array([float(base.find("Forward").get(a)) for a in "xyz"])
    u0 = np.array([float(base.find("Up").get(a)) for a in "xyz"])
    f0, u0 = f0 / np.linalg.norm(f0), u0 / np.linalg.norm(u0)
    R0w = np.column_stack([np.cross(f0, u0), u0, -f0])
    shifted = 0
    for sg in model.grids:
        if sg.parent is not g or sg.joint is None or not all(beyond(c) for c in sg.joint.cells()):
            continue
        step_w = R0w @ (Rw @ (np.eye(3)[kw] * by * side_of(sg.joint.cells()[0]) * g.size))
        for x in subtree(sg):
            p = grids[x.index].find("PositionAndOrientation/Position")
            v = np.array([float(p.get(a)) for a in "xyz"]) + step_w
            for a, xx in zip("xyz", v):
                p.set(a, repr(float(xx)))
            shifted += 1
    dest = os.path.join(work, "bulge-%s-%d" % (zone.replace(" ", "_"), by))
    os.makedirs(dest, exist_ok=True)
    out = os.path.join(dest, "bp.sbc")
    tree.write(out, encoding="utf-8", xml_declaration=True)
    _carry(prev, dest, kw, cuts, mid, span, by, zone)
    clash = stretch._overlaps(out)
    if clash:
        raise ValueError("%s: the bulge puts two blocks in one cell (%s)" % (model.name, clash[:3]))
    ok, lines = verify.variant_check(out, path, grow=True, networks=False)
    if not ok:
        raise ValueError("%s: the bulge changed what a stretch must keep (%s)" % (
            model.name, "; ".join(l.strip() for l in lines if "(source" in l)))
    return out, ("the %s section bulged +%d a side (stations %d..%d along %s): %d blocks moved out, %d copied into the "
                 "gap, %d chamfers at its ends, %d grids moved" % (zone, by, lo_l, hi_l, "xyz"[kl], moved, copied,
                                                                  chamfers, shifted))


def _carry(prev, dest, kw, cuts, mid, span, by, zone):
    """stretch.json and grow.json carried: cells beyond a cut moved out; the zone widened by its cut columns' copies."""
    def side_of(c):
        return 1 if c[kw] > mid else -1

    def out_(c):
        c = [int(v) for v in c]
        s = side_of(c)
        if span(c) and (c[kw] - cuts[s]) * s > 0:
            c[kw] += by * s
        return c
    side = {"fill": [], "rejoin": [], "rooms_added": 0}
    try:
        side.update(json.load(open(os.path.join(prev, "stretch.json"), encoding="utf-8")))
    except (OSError, ValueError):
        pass
    side["fill"] = [out_(c) for c in side.get("fill") or []]
    side["rejoin"] = [[out_(a), out_(b)] for a, b in side.get("rejoin") or []]
    json.dump(side, open(os.path.join(dest, "stretch.json"), "w", encoding="utf-8"), indent=1)
    try:
        comps = json.load(open(os.path.join(prev, "grow.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return
    for comp in comps.get("compartments") or []:
        cells = [out_(c) for c in comp.get("cells") or []]
        if comp.get("zone") == zone:
            extra = []
            for c in comp.get("cells") or []:
                c = [int(v) for v in c]
                s = side_of(c)
                if c[kw] == cuts[s]:
                    for i in range(1, by + 1):
                        x = list(c)
                        x[kw] += i * s
                        extra.append(x)
            cells += extra
        comp["cells"] = cells
    json.dump(comps, open(os.path.join(dest, "grow.json"), "w", encoding="utf-8"), indent=1)
