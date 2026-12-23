"""Whole new decks (the owner's decisions, 2026-11-17; research/ofsv-fleet-spec.md, round 5): the hull grows in
height a deck at a time, on top, under the roof.

A deck is two cells: a floor layer and one cell of room, as the III's decks are. The cut runs above the top deck
people walk (the crew deck); everything above it (the roof, what stands on it, the grids it carries and the docked
craft there) moves up by two cells. In the two new layers, column by column of the top deck's slice:
  - the hull's wall (a block with the outside beside it in the slice) rises through both layers: the block itself
    when it's a cube, a wall or a panel, else an armour cube in its colour (a slope stacked would be a saw);
  - inside the hull (room air, a block standing in a room, enclosed dead space) the floor layer takes the design's
    floor block (stretch._floor_template: armour where rooms meet; open over a tall room once one asks) and the room
    layer is air: the new deck, one room;
  - outside, nothing.
The way up: stairs on the walkway (the design's own stairs, two of them climbing the two cells), placed where they
don't cut the deck's walk in two, else a ladder shaft (Ladder2/LadderShaft, two high) where one fits: the owner's
"stairs on the walkway, ladder shaft blocks when needed". Conveyor lines the cut crosses are rejoined at build
(stretch.json "rejoin", the floor's cells "fill" the router may take). The variant check holds the result to a
stretch's terms, the new deck counted as a room added.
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

WAY_TRIES = 6                  # ways up built and checked before giving up
DECK = 2                       # cells a deck adds: its floor layer and a cell of room
TALL = {"production"}          # zones a deck leaves its floor out over: rooms two decks tall (the owner, 2026-11-18:
                               # the production room 3 to 4 cells tall, the industrial machines standing)
STAIRS = "CubeBlock/GratedStairs"     # the stairs when the design has none of its own
SHAFT = "Ladder2/LadderShaft"
TOP_MIN = 4                    # room cells on a level that make it a deck people walk
CUBES = {"LargeBlockArmorBlock", "LargeHeavyBlockArmorBlock", "SmallBlockArmorBlock", "SmallHeavyBlockArmorBlock"}
WALLISH = {"walls and pillars", "armour panels", "windows"}
NEIGH4 = None


def _plane_dirs(k):
    out = []
    for i in range(3):
        if i == k:
            continue
        for s in (1, -1):
            v = [0, 0, 0]
            v[i] = s
            out.append(tuple(v))
    return out


def _add(c, v, n=1):
    return tuple(c[i] + n * v[i] for i in range(3))


def deck(src, levels=1, out_root=None):
    """`levels` new decks on top of the design's top deck: (path, note). ValueError when there's no top deck, no way
    up fits, or the result breaks what a stretch must keep."""
    out, note = None, []
    for i in range(int(levels)):
        out, n = _one(src if out is None else "file:" + out, out_root)
        note.append(n)
    return out, "; then ".join(note)


def _one(src, out_root=None):
    from . import design as design_mod, stretch, verify
    from .paths import BUILD
    name = convert.work_name(src)
    work = os.path.join(out_root or os.path.join(BUILD, "designs"), name)
    path = design_mod.source_blueprint(src, os.path.join(work, "source"))
    model = Model("file:" + path)
    g = model.main
    fr = frame.analyse(model)
    u = np.array([int(x) for x in ship_axes(fr)[1]])
    k = int(np.argmax(np.abs(u)))
    sign = int(u[k])
    upv = tuple(int(x) for x in u)
    airres = air.analyse(model)
    rooms = airres["rooms"]
    room_of = {c: i for i, r in enumerate(rooms) for c in r}
    sealed_room = list(airres.get("sealed") or [True] * len(rooms))
    open_ = set(airres["env"]["open"])                   # the outside (no block between it and the box's edge)
    # the top deck people walk: the highest level with room air standing on something
    lv = collections.Counter()
    for c in room_of:
        if g.occ.get(_add(c, upv, -1)) is not None:
            lv[c[k] * sign] += 1
    tops = [h for h, n in lv.items() if n >= TOP_MIN]
    if not tops:
        raise ValueError("%s has no deck with room air to build a deck over" % model.name)
    t = max(tops) * sign                                  # the cut between t and t + sign
    by = DECK
    above = lambda c: (c[k] - t) * sign > 0               # noqa: E731
    dirs = _plane_dirs(k)

    def outside(c):
        return c not in g.occ and c not in room_of and c in open_

    # the slice's columns: inside, the hull's wall, or outside
    slice_cells = {c for c in list(g.occ) + list(room_of) if c[k] == t}
    lo = np.min(np.array(list(g.occ)), axis=0)
    hi = np.max(np.array(list(g.occ)), axis=0)
    raw = {}
    for c in slice_cells:
        b = g.occ.get(c)
        raw[c] = ("wall", b) if b is not None and any(outside(_add(c, v)) for v in dirs) else ("inside", b)
    for x in range(lo[0], hi[0] + 1):                      # enclosed dead space in the slice: inside too
        for y in range(lo[1], hi[1] + 1):
            for z in range(lo[2], hi[2] + 1):
                c = (x, y, z)
                if c[k] != t or c in raw or c in g.occ or c in open_:
                    continue
                if any(_add(c, v, n) in g.occ for v in dirs for n in range(1, 3)):
                    raw[c] = ("inside", None)
    # the deck goes only where the source covered the top deck from above (its roof): where the top deck's own
    # pieces are the roof (a lower bow's canopy) the hull stays as it was. A covered column inside the hull with every
    # neighbour covered takes floor and air; one at the covered area's edge (the hull's wall, or inside beside an
    # uncovered column) is the new deck's wall, through both layers
    def roofed(c):
        """The hull's roof over the top deck's cell: up through its room's air, the first cell that isn't room air:
        "solid" (a block holding air), "leaky" (a solar panel, a slope: the new deck's air mustn't be under it), or
        None (the sky, a mast standing a few cells up)."""
        x = _add(c, upv)
        while x in room_of:
            x = _add(x, upv)
        b = g.occ.get(x)
        if b is None:
            return None
        down = tuple(-v for v in upv)                      # its face toward the new deck holds air, or it held a
        held = c in room_of and c not in g.occ and sealed_room[room_of[c]]   # a sealed room's open air under it (a vent, a duct)
        return "solid" if (air._solid(b) or air.seals(b, x, down) or held) else "leaky"
    roof = {c: roofed(c) for c in raw}
    covered = {c for c, r in roof.items() if r}
    # the hull's top edge: a block on the top deck with the sky over it beside a covered column (the 45-degree chamfer
    # where the sides meet a narrower roof): it goes up with the roof, the hull's side rising under it (cubes), so the
    # deck is as wide as the deck below it and the profile is kept
    edge_up = {}
    for c, (what, b) in raw.items():
        if c in covered or b is None or len(b.cells()) != 1 or _add(c, upv) not in open_:
            continue
        inward = [v for v in dirs if _add(c, v) in covered and raw.get(_add(c, v), ("x",))[0] == "inside"]
        # (only a piece whose faces toward the deck hold air: a 2:1 corner's open face would let the sky in)
        if inward and all(air._solid(b) or air.seals(b, c, v) for v in inward):
            edge_up[id(b)] = c
            covered.add(c)
            raw[c] = ("wall", None)
    cols = {}
    for c, (what, b) in raw.items():
        if c not in covered:
            continue
        edge = what == "wall" or roof.get(c) == "leaky" or any(_add(c, v) not in covered for v in dirs)
        cols[c] = ("wall", b) if edge else ("inside", b)
    # a block crossing the cut on the hull's skin is the roof's (a thruster set in it, reaching down into the top
    # deck's level): it goes up with the roof, and the cells it leaves are walled, as the hull it stood in
    # (on the hull's skin; one inside, a door two cells tall, stays where it is, its top in the floor layer)
    skin = set(airres["env"]["skin"])
    crossing, body, gaps = {}, set(), []
    for b in g.blocks:
        cs = b.cells()
        if any(above(c) for c in cs) and not all(above(c) for c in cs):
            up_ = any(c in skin for c in cs)
            crossing[id(b)] = up_
            if up_:
                body |= {_add(c, upv, by) for c in cs}
                gaps += [c for c in cs if not above(c)]
            else:
                body |= {c for c in cs if above(c)}
    # the flank features stay centred on the hull's side as it grows (the owner, 2026-11-18): a thruster pushing
    # sideways, or a joint base on the side (a docking piston) with what it carries, below the cut, rises by half the
    # deck, trading places with the single-cell wall piece above it; at the top deck's own level it rises into the new
    # layer (no wall raised over it, its old cell walled). Anything else in the way leaves it where it is (said)
    half = by // 2
    rvec = np.array([int(x) for x in ship_axes(fr)[2]])
    # a joint base counts when what it carries lies out to the side (along the ship's width), not ahead (the bow's tools)
    from .analyze.modules import subtree as _subtree, world as _world
    _Rw, _pw = np.asarray(g.R, float), np.asarray(g.pos, float)
    fvec_, uvec_ = np.array([int(x) for x in ship_axes(fr)[0]]), np.array([int(x) for x in ship_axes(fr)[1]])
    carried = set()
    for sg in model.grids:
        if sg.parent is not g or sg.joint is None:
            continue
        pts = [_Rw.T @ (_world(b) - _pw) / g.size for x in _subtree(sg) for b in x.blocks]
        if not pts:
            continue
        off = np.mean(pts, axis=0) - np.array(sg.joint.centre, float)
        if abs(np.dot(off, rvec)) >= 1 and abs(np.dot(off, rvec)) > max(abs(np.dot(off, fvec_)), abs(np.dot(off, uvec_))):
            carried.add(id(sg.joint))
    flank, swap, held = {}, {}, []
    for b in g.blocks:
        cs = b.cells()
        if any(above(c) for c in cs) or b.lib.get("family") not in ("thrusters", "mechanisms"):
            continue
        side = any(_add(c, tuple(int(s_ * v) for v in rvec)) in open_ for c in cs for s_ in (1, -1))
        lateral = b.type == "Thrust" and abs(int(np.dot(np.array(b.vec("Forward")), rvec))) == 1
        if not side or not (lateral or id(b) in carried):
            continue
        ok_, trades = True, []
        for c in cs:
            to = _add(c, upv, half)
            if to in [tuple(x) for x in cs]:
                continue
            if (to[k] - t) * sign > 0:
                continue                                  # into the new layer: nothing there yet
            o = g.occ.get(to)
            if o is None:
                trades.append(c)                          # (an empty cell above: its old cell walled behind it)
                continue
            if len(o.cells()) != 1 or o.lib.get("family") not in ("light armour", "heavy armour", "armour panels",
                                                                  "walls and pillars"):
                ok_ = False
                break
            trades.append(o)
        if ok_:
            flank[id(b)] = b
            for o in trades:
                if isinstance(o, tuple):
                    gaps.append(o)
                else:
                    swap[id(o)] = -half                   # (down into the cell it leaves)
        else:
            held.append(b.key.split("/")[1])
    for b in flank.values():                              # its cells risen into the new layer: no wall there
        for c in b.cells():
            to = _add(c, upv, half)
            if (to[k] - t) * sign > 0:
                body.add(to)
                gaps.append(c)

    def moves(b):
        if id(b) in crossing:
            return crossing[id(b)]
        if id(b) in edge_up:
            return True
        return all(above(c) for c in b.cells())
    for i_, c in edge_up.items():                         # (its own cell and the new layers: the side, as cubes)
        body.add(_add(c, upv, by))
        gaps.append(c)

    tall = set()                                          # columns of a tall zone (TALL): no floor, the zone goes up
    try:
        for comp in json.load(open(os.path.join(os.path.dirname(path), "grow.json"), encoding="utf-8")).get(
                "compartments") or []:
            if comp.get("zone") in TALL:
                tall |= {tuple(int(v) for v in c) for c in comp.get("cells") or () if int(c[k]) == t}
    except (OSError, ValueError):
        pass
    for c in tall:                                        # (not a place for stairs: no floor to land on)
        if c in cols and cols[c][0] == "inside":
            cols[c] = ("tall", cols[c][1])
    # the ways up: stairs off the walkway, then ladder shafts; each is built and checked in turn (the walk model has
    # the last word: a place a grid count says is free may still cut a room off)
    d_, _ = design_mod.cached(src)
    walk = _walk_cells(d_, g.index)
    level = {c for c in walk if c[k] == t}
    stairs_key = _own_stairs(g) or STAIRS
    if tall:
        # a tall room's machines climb to the deck themselves (the owner, 2026-11-18): the decks are joined by a ladder
        # shaft, against the hull wall first (it can share the wall), stairs only if none fits
        skin_ = set(airres["env"]["skin"])
        shafts = sorted(_shaft_sites(level, cols, body, g, dirs, upv),
                        key=lambda w_: -sum(1 for v in dirs if _add(tuple(w_["blocks"][0][1]), v) in skin_))
        ways = (_wall_shaft_sites(level, cols, body, g, dirs, upv) + shafts
                + _stairs_sites(walk, t, k, cols, body, g, dirs, upv, by, stairs_key))
    else:
        ways = _stairs_sites(walk, t, k, cols, body, g, dirs, upv, by, stairs_key) + _shaft_sites(level, cols, body, g, dirs, upv)
    if not ways:
        raise ValueError("%s: no place on the top deck for a way up (stairs or a ladder shaft) that keeps its walk "
                         "whole" % model.name)
    def write(way):
        tree = ET.parse(path)
        root = tree.getroot()
        grids = list(root.iter("CubeGrid"))
        main = grids[g.index]
        blocks_x = list(main.find("CubeBlocks"))
        elem = {id(b): e for b, e in zip(g.blocks, blocks_x)}
        rng = random.Random(t * 7919 + 3)
        used = {e.text for e in root.iter("EntityId") if e.text}

        def new_id():
            while True:
                e = str(rng.randrange(72057594037927936, 144115188075855872))
                if e not in used:
                    used.add(e)
                    return e

        def put(e0, cell, sub=None, fwd=None, up=None, colour_from=None):
            e = copy.deepcopy(e0)
            if sub:
                e.find("SubtypeName").text = sub
            if fwd:
                o = e.find("BlockOrientation")
                if o is None:
                    o = ET.SubElement(e, "BlockOrientation")
                o.set("Forward", fwd)
                o.set("Up", up)
            if colour_from is not None:                       # its colour, in place (the reader wants the fields' order)
                cm, old = colour_from.find("ColorMaskHSV"), e.find("ColorMaskHSV")
                if cm is not None and old is not None:
                    old.attrib.clear()
                    old.attrib.update(cm.attrib)
                elif cm is not None:
                    after = e.find("BlockOrientation") if e.find("BlockOrientation") is not None else stretch._min(e)
                    e.insert(list(e).index(after) + 1, copy.deepcopy(cm))
            m = stretch._min(e)
            for a, v in zip("xyz", cell):
                m.set(a, str(int(v)))
            eid = e.find("EntityId")
            if eid is not None:
                eid.text = new_id()
            return e

        for b, e in zip(g.blocks, blocks_x):
            if moves(b):
                stretch._shift_vec(stretch._min(e), k, by * sign)
            elif id(b) in flank:
                stretch._shift_vec(stretch._min(e), k, half * sign)
            elif id(b) in swap:
                stretch._shift_vec(stretch._min(e), k, swap[id(b)] * sign)
        floor_b = stretch._floor_template(model)
        cube_b = next((b for b in g.blocks if b.subtype in CUBES), floor_b)
        new, fill_cells = [], []
        holes = set(way["holes"])
        clear_ = {tuple(b_[1]) for b_ in way["blocks"]}
        for c_ in way.get("remove") or ():                   # (a wall piece the way replaces)
            b_ = g.occ.get(tuple(c_))
            if b_ is not None and id(b_) in elem:
                main.find("CubeBlocks").remove(elem[id(b_)])
        for c, (what, b) in cols.items():
            for i in range(1, by + 1):
                cell = _add(c, upv, i)
                if cell in body or cell in clear_:
                    continue
                if what == "wall":
                    if b is None:
                        new.append(put(elem[id(cube_b)], cell))
                    elif b.subtype in CUBES or (len(b.cells()) == 1 and b.lib.get("family") in WALLISH):
                        new.append(put(elem[id(b)], cell))
                    else:
                        new.append(put(elem[id(cube_b)], cell, colour_from=elem[id(b)]))
                elif what == "tall":
                    continue                              # open: the tall room's air through both layers
                elif i == 1 and cell not in holes and floor_b is not None:
                    new.append(put(elem[id(floor_b)], cell))
                    fill_cells.append([int(v) for v in cell])
        for c, (what, b) in cols.items():                   # the new deck's roof where nothing moved up over it
            if what not in ("inside", "tall"):
                continue
            old = _add(c, upv)
            if old in room_of:
                continue                                  # (a tall room's air: its roof is further up, moved)
            ob = g.occ.get(old)
            if ob is None or not moves(ob):
                r = _add(c, upv, by + 1)
                if r not in body:
                    new.append(put(elem[id(cube_b)], r))
        for c in gaps:                                        # where a roof block reached down: the hull's wall
            if c not in body:
                new.append(put(elem[id(cube_b)], c))
        tmpl = elem[id(floor_b)] if floor_b is not None else blocks_x[0]
        from .blueprint import XSI
        for key, cell, f_, u_ in way["blocks"]:
            typ, sub = key.split("/", 1)
            e = ET.Element("MyObjectBuilder_CubeBlock", {XSI: "MyObjectBuilder_" + typ})
            ET.SubElement(e, "SubtypeName").text = sub
            ET.SubElement(e, "EntityId").text = "0"
            ET.SubElement(e, "Min", {"x": "0", "y": "0", "z": "0"})
            ET.SubElement(e, "BlockOrientation", {"Forward": f_, "Up": u_})
            cm = tmpl.find("ColorMaskHSV")
            if cm is not None:
                e.append(copy.deepcopy(cm))
            new.append(put(e, cell))
        cb = main.find("CubeBlocks")
        for e in new:
            cb.append(e)
        # conveyor lines the cut crosses (a port in the top slice facing up, met above): rejoined at build
        rejoin = []
        for b in g.blocks:
            for cell, v, small in b.ports():
                n_ = _add(cell, v)
                nb = g.occ.get(n_)
                if nb is None or nb is b or moves(nb) == moves(b):
                    continue
                if not any(c2 == n_ and tuple(-x for x in v2) == tuple(v) for c2, v2, _ in nb.ports()):
                    continue
                here = _add(cell, upv, by) if moves(b) else cell
                there = _add(n_, upv, by) if moves(nb) else n_
                pair = sorted([[int(x) for x in here], [int(x) for x in there]])
                if pair not in rejoin:
                    rejoin.append(pair)
        for v in main.iter("Vector3I"):                       # group cells
            cell = [int(v.findtext(a) or 0) for a in "XYZ"]
            if (cell[k] - t) * sign > 0:
                v.find("XYZ"[k]).text = str(cell[k] + by * sign)
        for tag in ("ConveyorLines", "OxygenRooms", "Skeleton", "XMirroxPlane", "YMirroxPlane", "ZMirroxPlane"):
            x = main.find(tag)
            if x is not None:
                main.remove(x)
        # the grids above the cut (carried by a joint there, or a docked craft whose middle is above) move up with it
        from .analyze.modules import subtree, world
        Rw = np.asarray(g.R, float)
        step = Rw @ (np.eye(3)[k] * by * sign * g.size)
        base = grids[0].find("PositionAndOrientation")
        f0 = np.array([float(base.find("Forward").get(a)) for a in "xyz"])
        u0 = np.array([float(base.find("Up").get(a)) for a in "xyz"])
        f0, u0 = f0 / np.linalg.norm(f0), u0 / np.linalg.norm(u0)
        step_w = np.column_stack([np.cross(f0, u0), u0, -f0]) @ step
        shifted = 0
        for rg in model.grids:
            if rg is g or (rg.parent is not None and rg.parent is not g):
                continue
            if rg.parent is g and id(rg.joint) in flank:      # a centred flank piston's head and what it carries
                for sg in subtree(rg):
                    p = grids[sg.index].find("PositionAndOrientation/Position")
                    v = np.array([float(p.get(a)) for a in "xyz"]) + step_w * (half / by)
                    for a, x in zip("xyz", v):
                        p.set(a, repr(float(x)))
                    shifted += 1
                continue
            if rg.parent is g:
                if not moves(rg.joint):
                    continue
            else:
                pts = [Rw.T @ (world(b) - np.asarray(g.pos, float)) / g.size for b in rg.blocks]
                if not pts or not above(tuple(int(round(v)) for v in np.mean(pts, 0))):
                    continue
            for sg in subtree(rg):
                p = grids[sg.index].find("PositionAndOrientation/Position")
                v = np.array([float(p.get(a)) for a in "xyz"]) + step_w
                for a, x in zip("xyz", v):
                    p.set(a, repr(float(x)))
                shifted += 1
        holder = root.find(".//ShipBlueprint")
        if holder is not None and holder.find("Id") is not None:
            i_ = holder.find("Id")
            sub = i_.get("Subtype") or i_.findtext("SubtypeId") or model.name
            if i_.get("Subtype") is not None:
                i_.set("Subtype", "%s (deck +1)" % sub)
            elif i_.find("SubtypeId") is not None:
                i_.find("SubtypeId").text = "%s (deck +1)" % sub
        dest = os.path.join(work, "deck-%d" % t)
        os.makedirs(dest, exist_ok=True)
        out = os.path.join(dest, "bp.sbc")
        tree.write(out, encoding="utf-8", xml_declaration=True)
        _carry(os.path.dirname(path), dest, k, t, sign, by, fill_cells, rejoin, tall, upv)

        return out, rejoin, fill_cells, shifted
    tried = []
    for way in ways[:WAY_TRIES]:
        out, rejoin, fill_cells, shifted = write(way)
        clash = stretch._overlaps(out)
        if clash:
            tried.append("%s: two blocks in one cell (%s)" % (way["note"], clash[:2]))
            continue
        ok, lines = verify.variant_check(out, path, grow=True, networks=False)
        added = 0                                         # (a stairwell joins the deck's air to the room below)
        if not ok:                                        # (the new deck its own compartment: one more)
            ok1, lines1 = verify.variant_check(out, path, grow=True, networks=False, rooms_added=1)
            if ok1:
                ok, lines, added = ok1, lines1, 1
        if ok:
            _deck_rooms(os.path.dirname(out), added)
            break
        tried.append("%s: %s" % (way["note"], "; ".join(l.strip() for l in lines if "(source" in l)))
    else:
        raise ValueError("%s: no way up kept what a stretch must keep (%s)" % (model.name, " | ".join(tried)))
    walls = sum(1 for w, _ in cols.values() if w == "wall")
    centred = ("; %d flank feature%s kept centred (risen %d cell%s)" % (
        len(flank), "" if len(flank) == 1 else "s", half, "" if half == 1 else "s") if flank else "") + (
        "; left where they are (something not a wall piece above): %s" % ", ".join(sorted(set(held))) if held else "")
    return out, ("a deck on top: +%d cells over the top deck (level %d), %d floor cells, the hull's wall raised in %d "
                 "columns, %d grids moved up; the way up %s; %d conveyor line%s to rejoin at build%s" % (
                     by, t, len(fill_cells), walls, shifted, way["note"], len(rejoin), "" if len(rejoin) == 1 else "s",
                     centred)) + ("; tried first: %s" % " | ".join(tried[:3]) if tried else "")


def _carry(prev, dest, k, t, sign, by, fill_cells, rejoin, tall=(), upv=None):
    """The previous step's side files carried into the deck's folder (a length stretch's zones, grow.json; its floor
    filler and lines to rejoin, stretch.json), their cells above the cut moved up by the deck; the deck's own floor
    and lines added. The new deck counts as a room added."""
    def up(c):
        c = [int(v) for v in c]
        if (c[k] - t) * sign > 0:
            c[k] += by * sign
        return c
    side = {"fill": [], "rejoin": [], "rooms_added": 0}
    try:
        side.update(json.load(open(os.path.join(prev, "stretch.json"), encoding="utf-8")))
    except (OSError, ValueError):
        pass
    side["fill"] = [up(c) for c in side.get("fill") or []] + fill_cells
    side["rejoin"] = [[up(a), up(b)] for a, b in side.get("rejoin") or []] + rejoin
    side["rooms_added"] = int(side.get("rooms_added") or 0)
    json.dump(side, open(os.path.join(dest, "stretch.json"), "w", encoding="utf-8"), indent=1)
    gj = os.path.join(prev, "grow.json")
    if os.path.exists(gj):
        try:
            comps = json.load(open(gj, encoding="utf-8"))
        except ValueError:
            comps = None

        def walk(x):
            if isinstance(x, list) and len(x) == 3 and all(isinstance(v, (int, float)) for v in x):
                return up(x)
            if isinstance(x, list):
                return [walk(v) for v in x]
            if isinstance(x, dict):
                return {kk: walk(v) for kk, v in x.items()}
            return x
        if comps is not None:
            comps = walk(comps)
            for comp in comps.get("compartments") or []:     # a tall zone goes up through the deck's two layers
                if comp.get("zone") in TALL and upv is not None:
                    have = {tuple(c) for c in comp.get("cells") or ()}
                    comp["cells"] = list(comp.get("cells") or []) + [
                        list(_add(c, upv, i)) for c in sorted(tall) for i in range(1, by + 1) if _add(c, upv, i) not in have]
            json.dump(comps, open(os.path.join(dest, "grow.json"), "w", encoding="utf-8"), indent=1)


def _deck_rooms(dest, added):
    """The compartments the deck added (0: its air joined to the room below by the stairwell; 1: its own), in its
    stretch.json: the build's variant check counts them (reproduce._build)."""
    f = os.path.join(dest, "stretch.json")
    side = json.load(open(f, encoding="utf-8"))
    side["deck_rooms"] = int(side.get("deck_rooms") or 0) + int(added)
    side["rooms_added"] = int(side.get("rooms_added") or 0) + int(added)
    json.dump(side, open(f, "w", encoding="utf-8"), indent=1)


def _walk_cells(design, main):
    """The design's walk (plan "walk": metres in the first grid's frame) as main-grid cells."""
    from .stages.adjust import _pose
    poses = {g_["index"]: _pose(g_["xml"]) for g_ in design["grids"]}
    Rf, pf, _ = poses[min(poses)]
    R0, p0, s0 = poses[main]
    out = set()
    for w in (design.get("plan") or {}).get("walk") or ():
        world = Rf @ np.array(w, float) + pf
        out.add(tuple(int(v) for v in np.rint(R0.T @ (world - p0) / s0)))
    return out


def _own_stairs(g):
    n = collections.Counter("%s/%s" % (b.type, b.subtype) for b in g.blocks
                            if b.lib.get("family") == "stairs and ramps" and len(b.cells()) == 1
                            and "Half" not in b.subtype)
    return n.most_common(1)[0][0] if n else None


def _rises(key, d, upv):
    """(fwd, up) turning a stairs block so it climbs toward d (a grid direction), from its mesh: the pose whose
    sampled surface is highest where d points."""
    from . import clearance  # noqa: F401  (puts lib/ on the path walkmodel imports from)
    import walkmodel
    up_name = VEC2DIR[tuple(upv)]
    best = None
    for f in VEC2DIR.values():
        if f == up_name or np.dot(_vec(f), upv) != 0:
            continue
        try:
            v = walkmodel.shape(key, f, up_name).astype(float)
        except Exception:
            continue
        if not len(v):
            continue
        along = v @ np.array(d, float)
        height = v @ np.array(upv, float)
        if np.std(along) == 0:
            continue
        r = np.corrcoef(along, height)[0, 1]
        if best is None or r > best[0]:
            best = (r, f, up_name)
    return (best[1], best[2]) if best and best[0] > 0.3 else None


def _vec(name):
    return next(np.array(v) for v, n in VEC2DIR.items() if n == name)


def _connected_without(level, w, dirs):
    """Whether the deck's walk stays one piece (as many pieces as before) without cell w."""
    def parts(cells):
        cells, n = set(cells), 0
        while cells:
            n += 1
            todo = [cells.pop()]
            while todo:
                c = todo.pop()
                for v in dirs:
                    x = _add(c, v)
                    if x in cells:
                        cells.discard(x)
                        todo.append(x)
        return n
    return parts(level - {w}) <= parts(level)


def _stairs_sites(walk, t, k, cols, body, g, dirs, upv, by, key):
    """Stairs up to the new deck: from a walk cell w on the top deck (two stairs climbing its two cells) or on the floor
    of a tall room below it (three from the level under), each step one cell along d and one up, every step in a
    column inside the hull or a tall room, the floor layer left open over the steps, the landing on the deck's floor.
    Quiet places first (a cell with few walk neighbours: beside the walkway, not its crossing), then the hull's middle.
    [way ...]"""
    by_level = collections.defaultdict(set)
    for c in walk:
        by_level[c[k]].add(c)

    def column(c):
        x = list(c)
        x[k] = t
        return cols.get(tuple(x), ("x",))[0]
    top = _add(tuple(0 if i != k else t for i in range(3)), upv, by)[k]       # the new deck's walk level
    level = by_level.get(t, set())
    mid = np.mean(np.array(list(level or walk)), axis=0) if (level or walk) else np.zeros(3)
    cands = []
    for w in walk:
        n = (top - w[k]) * int(np.sign(upv[k]))
        if n < 2 or n > 3 or w in g.occ or (n == 3 and column(w) != "tall"):
            continue
        same = by_level.get(w[k], set())
        for d in dirs:
            a = _add(w, d, -1)
            if a not in same:
                continue
            steps = [_add(_add(w, d, i), upv, i) for i in range(n)]
            land = _add(_add(w, d, n), upv, n)
            # (above the cut the source's blocks move up out of the way: only a crossing block's cells stand there)
            taken_ = lambda c: c in body or ((c[k] - t) * int(np.sign(upv[k])) <= 0 and c in g.occ)   # noqa: E731
            if any(taken_(s_) for s_ in steps) or taken_(land):
                continue
            # every step under the new deck's air (inside or a tall room); the first, on the top deck itself, may stand
            # where no deck goes over it (open above), never under the deck's wall
            ok_cols = all(column(s_) in ("inside", "tall") or (i == 0 and s_[k] == t and column(s_) == "x")
                          for i, s_ in enumerate(steps))
            if not ok_cols or column(land) != "inside":
                continue
            if not _connected_without(same, w, dirs):
                continue
            pose = _rises(key, d, upv)
            if pose is None:
                continue
            nb = sum(1 for v in dirs if _add(w, v) in same)
            cands.append((nb, n, float(np.abs(np.array(w) - mid).sum()), w, d, pose, steps))
    cands.sort(key=lambda x: (x[0], x[1], x[2]))
    out = []
    for _, n, _, w, d, (f, u_), steps in cands:
        holes = set(steps) | {_add(s_, upv) for s_ in steps}  # the steps, and the headroom over each
        out.append({"blocks": [(key, s_, f, u_) for s_ in steps], "holes": sorted(holes),
                    "note": "%d stairs (%s) from %s, climbing %s" % (n, key.split("/")[1], list(w), VEC2DIR[tuple(d)])})
    return out


def _wall_shaft_sites(level, cols, body, g, dirs, upv):
    """Ladder shafts in the hull's wall (the owner, 2026-11-18: "the ladder shaft can share the hull wall to make
    room"): a single-cell wall piece of the top deck's side, a walk cell beside it whose column takes the deck's floor
    and air, takes a shaft opening toward the walk, up to the new deck's own level (the wall's next piece would close
    its top: the climber steps off onto the deck through the shaft's front); the piece it replaces comes out. [way ...]"""
    up_name = VEC2DIR[tuple(upv)]
    out = []
    for c, (what, b) in sorted(cols.items()):
        if what != "wall" or b is None or len(b.cells()) != 1 or b.lib.get("family") not in (
                "light armour", "heavy armour", "armour panels", "walls and pillars"):
            continue
        rungs = [_add(c, upv, i) for i in range(DECK + 1)]
        if any(r_ in body for r_ in rungs[1:]):
            continue
        for d in dirs:
            n_ = _add(c, d)
            if n_ in level and cols.get(n_, ("x",))[0] == "inside" and _connected_without(level | {c}, c, dirs):
                out.append({"blocks": [(SHAFT, r_, VEC2DIR[tuple(d)], up_name) for r_ in rungs],
                            "holes": [], "remove": [c],
                            "note": "a ladder shaft in a wall at %s, opening %s" % ([int(v) for v in c], VEC2DIR[tuple(d)])})
                break
    return out


def _shaft_sites(level, cols, body, g, dirs, upv):
    """Ladder shafts two high on walk cells of the top deck that keep its walk whole, under the new deck's floor:
    quiet places first. [way ...]"""
    up_name = VEC2DIR[tuple(upv)]
    out = []
    for w in sorted(level, key=lambda c: sum(1 for v in dirs if _add(c, v) in level)):
        above1 = _add(w, upv, 1)
        if w in g.occ or above1 in body or cols.get(w, ("x",))[0] != "inside" or not _connected_without(level, w, dirs):
            continue
        face = next((d for d in dirs if _add(w, d) in level), dirs[0])
        out.append({"blocks": [(SHAFT, w, VEC2DIR[tuple(face)], up_name), (SHAFT, above1, VEC2DIR[tuple(face)], up_name)],
                    "holes": [above1], "note": "a ladder shaft at %s" % list(w)})
    return out
