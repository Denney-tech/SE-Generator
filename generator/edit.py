"""Manual edits (phase 7, build mode): a list of edits applied to a blueprint, written as a new one.

  blocks(src) -> {"grids": [{index, size, R, pos, blocks: [{i, key, name, min, fwd, up, cells, settings}]}]}
  apply(src, edits) -> (path to the edited blueprint, [notes])

An edit names its block by grid index and the block's Min cell (its "at"), as the viewer saw it when the edit was made;
edits apply in order, each on the result of the ones before:
  {"op": "move", "grid": g, "at": [x, y, z], "by": [dx, dy, dz]}   one cell (or more) along the grid's axes; onto
        another block: the two swap (that block takes the moved one's place, when it fits there), else refused
  {"op": "rotate", "grid": g, "at": [...], "fwd": "Forward", "up": "Up"}    in place, when the new footprint fits
  {"op": "set", "grid": g, "at": [...], "fields": {"CustomName": "...", "Enabled": "false", ...}}
  {"op": "remove", "grid": g, "at": [...], "fill": false, "prune": false}
        prune: the conveyor pieces that served only it (a run left dead-ended) go too; fill: each cell left that was
        embedded (four or more of its six neighbours fill) takes a matching full block, as a pick-and-place backfill
        (the owner, 2026-11-21: "Remove all of the small cargo containers (fill appropriately, re-route conveyor
        network including removing unnecessary conveyor branches)")
  {"op": "add", "grid": g, "key": "Type/Subtype", "min": [...], "fwd": "...", "up": "...", "like": [x, y, z] | None}
        a new block; "like": a block whose paint and skin it takes (else the grid's most used paint)
Groups (the owner's multi-cell select, 2026-10-03: a selection moved, turned and deleted as one, one edit, one Undo):
  "move" and "remove" take "ats": [[x, y, z], ...] in place of "at": the blocks move as a rigid group; blocks in
        their way (not in the group) slide back along the move into the cells the group leaves (a swap as a whole),
        else the move is refused
  {"op": "turn", "grid": g, "ats": [...], "axis": [0, 1, 0], "turns": 1}   the group turned a quarter turn (or more)
        about its box's middle, each block's pose turned with it; refused when it would overlap another block
Pick and place (the owner, 2026-10-04: pick the block, then its destination; what was there is displaced):
  {"op": "place", "grid": g, "ats": [...] | "at": [...], "by": [dx, dy, dz]}   the block or group lands `by` away.
        The simple case only: it may land on open space and on fill (armour, interior walls and floors), which it
        replaces; where it came from is backfilled with a matching full block wherever the cell was embedded (four
        or more of its six neighbours fill), and left open otherwise (a room's space). A machine where it lands
        is displaced to a place of its own (_displace: the place the group leaves, else the nearest open place
        inside the hull on a floor, within DISPLACE_REACH cells); refused when it finds none.
Paste (the owner, 2026-10-03: cut, copy and paste):
  {"op": "paste", "grid": g, "src": <the blueprint copied from>, "from": g0, "ats": [...], "by": [dx, dy, dz]}
        copies of those blocks of `src` (the ship as it stood when they were copied; a cut is this and a "remove"),
        `by` away from where they were, with their settings and paint and new entity ids. They may land on open
        space and on fill (replaced), and must touch the grid. A machine where they land is displaced to the
        nearest open place of its own (_displace; the plan's "rearrange, else refuse").
Painted zones (the owner, 2026-10-03, the zone painter; decided 2026-11-15):
  {"op": "zone", "grid": g, "cells": [[x, y, z], ...], "label": "galley" | None}   those cells are that use (None:
        released). A painted zone is a use area on exactly its cells, over what the analysis reads there; it's kept
        in edits.json ("zones": [{grid, label, cells}]) beside the edited blueprint, so it travels with a
        generation chain, and the analysis of that blueprint applies it (corrections.apply_painted), so a build from
        it furnishes by it: a target's pieces go into the painted zone of their use first (furnish.rank on the
        room labels; research/tools/painted_zone_build_test.py). A stretch carries it through (stretch._carry_marks).
Paint (the owner, 2026-10-03, the palette painter and colour picker):
  {"op": "paint", "grid": g, "ats": [...] | "at": [...], "colour": [h, s, v], "skin": "Name" | ""}
        those blocks take the colour (the game's ColorMaskHSV) and the skin ("": none); either may be left out, and
        is then left as it is. blocks() gives the ship's palette (each colour and skin pair in use, most used
        first) and every skin the game has, for the painter to offer.
Rooms that move, the first slice (the owner, 2026-11-16: move one wall; walls.py has the rules):
  {"op": "wall", "grid": g, "room": [x, y, z], "at": [x, y, z], "by": n}   the wall of the room holding the open cell
        `room`, in the plane of the wall cell `at` beside it, moved n cells: positive out of the room (it grows),
        negative into it. Doors and what's mounted on the wall go with it; what it lands on is replaced (wall
        pieces) or shifted along (machines); the gained strip's sides are sealed. Refused when it would open the
        room to space or to the room beside it.
  {"op": "slide", "grid": g, "room": [x, y, z], "by": [dx, dy, dz]}   the room holding the open cell `room` slid
        `by` through the open air it stands in or beside, with its own walls, doors and contents (walls.slide: shared
        walls stay and are copied where the room needs them; refused when anything but wall is in the way).
Anchors (the plan's "release or restore its anchor", for a room's blocks or any selection):
  {"op": "anchor", "grid": g, "ats": [...], "on": true | false}   those blocks are hand-placed anchors (on: a
        regeneration keeps them as they are) or are released (off: it may regenerate, move or restyle them again).
  {"op": "open", "grid": g, "room": [x, y, z]}   the closed room holding that open cell made open: its own walls and
        doors taken away (walls.open_up); what it shares, its contents and its zones stay.
  {"op": "enclose", "grid": g, "cells": [[x, y, z], ...]}   those open cells made a closed room of their own: wall
        pieces in every open cell beside them, one a door at floor level (walls.enclose). The plan's "make each zone
        its own closed room".
Mirroring (the owner, 2026-10-04: an edit on one side is made on its mirror too): any edit may carry
  "mirror": {"x": 4.5, "z": 16}   the planes switched on, each at a cell coordinate of its grid axis (a whole cell
        or between two); the edit is repeated on its mirror images (each plane, and their combinations), with the
        game's own mirrored block and pose (lib/symmetry.py: the block definitions' mirroring). An image that is the
        edit itself (a block on the plane) is left out; an image that can't be made is said so in the notes.
Blocks the edits touched are listed in the output's edits.json as manual anchors (phase 7: a regeneration keeps them).
A refused edit is skipped and said so in the notes; the rest still apply.
"""
import collections
import copy
import hashlib
import json
import os
import random
import xml.etree.ElementTree as ET

import numpy as np

from . import blueprint, convert, paths
from .analyze.model import defs

XSI = "{http://www.w3.org/2001/XMLSchema-instance}type"
# what a block's settings popup leaves out: placement, identity, ownership, construction and state the game keeps
HIDDEN = {"SubtypeName", "EntityId", "Min", "BlockOrientation", "ColorMaskHSV", "SkinSubtypeId", "BuildPercent",
          "IntegrityPercent", "Owner", "BuiltBy", "ShareMode", "ComponentContainer", "DeformationRatio",
          "MultiBlockId", "MultiBlockDefinition", "MultiBlockIndex", "BlockGeneralDamageModifier", "ConstructionInventory",
          "ConstructionStockpile", "Inventory", "InventoryBase", "Toolbar", "BuildToolbar", "Program", "Storage",
          "TopBlockId", "ParentEntityId", "CurrentPosition", "Rotation", "Elevation"}


def _grids(root):
    holder = root.find(".//ShipBlueprint")
    return list((holder if holder is not None else root).iter("CubeGrid"))


def _cells(key, mn, fwd, up):
    d = defs().get(key)
    size = np.array(d["size"] if d else [1, 1, 1], float)
    ext = np.rint(np.abs(blueprint.block_basis(fwd, up)) @ size).astype(int)
    return [(mn[0] + i, mn[1] + j, mn[2] + k) for i in range(ext[0]) for j in range(ext[1]) for k in range(ext[2])]


def _block_of(e):
    t = e.get(XSI, "MyObjectBuilder_CubeBlock").replace("MyObjectBuilder_", "")
    mn = e.find("Min")
    m = tuple(int(round(float(mn.get(k, 0)))) for k in "xyz") if mn is not None else (0, 0, 0)
    o = e.find("BlockOrientation")
    f, u = (o.get("Forward", "Forward"), o.get("Up", "Up")) if o is not None else ("Forward", "Up")
    return "%s/%s" % (t, e.findtext("SubtypeName") or ""), m, f, u


def _settings(e):
    """The block's settings a player sets: its direct fields with a plain value (text, number, true/false)."""
    out = {}
    for x in e:
        if x.tag in HIDDEN or len(x) or x.attrib:
            continue
        if x.text is None or len(x.text) > 200:
            continue
        out[x.tag] = x.text
    return out


def _read(path):
    """The blueprint's XML tree: a prefab file's or a world's grids as a blueprint of the one that's shown (the one
    named after "#", else the first, as blueprint.read takes it)."""
    f = blueprint.file_of(path)
    if convert.detect(f) in ("prefabs", "world"):
        from . import design
        f = design.source_blueprint(path, os.path.join(paths.BUILD, "converted", "edit", convert.work_name(path)))
    return ET.parse(convert.readable(f))


def blocks(src):
    """Every grid's blocks as build mode picks them (cells in the grid, settings), with the grid's frame in the first
    grid's (as the scene draws it)."""
    path = blueprint.find(src)
    model = blueprint.read(path)
    root = _read(path).getroot()
    out = []
    for gi, (g, gx) in enumerate(zip(model["grids"], _grids(root))):
        cb = gx.find("CubeBlocks")
        elems = list(cb) if cb is not None else []
        rows = []
        for i, (b, e) in enumerate(zip(g["blocks"], elems)):
            rows.append({"i": i, "key": b["key"], "name": b.get("name"), "min": list(b["min"]), "fwd": b["fwd"],
                         "up": b["up"], "cells": [list(c) for c in _cells(b["key"], b["min"], b["fwd"], b["up"])],
                         "settings": _settings(e),
                         "colour": [round(float(v), 4) for v in b["colour"]] if b.get("colour") is not None else None,
                         "skin": b.get("skin") or ""})
        out.append({"index": gi, "size": g["size"], "R": np.asarray(g["R"]).tolist(),
                    "pos": [float(v) for v in g["pos"]], "blocks": rows})
    from . import appearance, paint
    cnt = collections.Counter((tuple(b["colour"]), b["skin"]) for g in out for b in g["blocks"] if b["colour"] is not None)
    palette = [{"hsv": list(c), "skin": sk, "n": n,
                "hex": "#%02x%02x%02x" % tuple(int(v * 255) for v in paint.hsv_to_rgb(c))}
               for (c, sk), n in cnt.most_common()]
    try:
        skins = sorted(appearance.skins())
    except OSError:
        skins = sorted({p["skin"] for p in palette if p["skin"]})
    return {"grids": out, "zones": zones_of(path), "palette": palette, "skins": skins, "manual": manual_of(path)}


def _occ(gx):
    occ = {}
    cb = gx.find("CubeBlocks")
    for e in (cb if cb is not None else []):
        key, mn, f, u = _block_of(e)
        for c in _cells(key, mn, f, u):
            occ[c] = e
    return occ


def _at(gx, at):
    """The block element whose Min is at (else the one covering that cell)."""
    at = tuple(int(v) for v in at)
    cb = gx.find("CubeBlocks")
    for e in (cb if cb is not None else []):
        if _block_of(e)[1] == at:
            return e
    return _occ(gx).get(at)


def blueprint_vec(name):
    return {"Forward": (0, 0, -1), "Backward": (0, 0, 1), "Left": (-1, 0, 0), "Right": (1, 0, 0), "Up": (0, 1, 0),
            "Down": (0, -1, 0)}[name]


def blueprint_name(v):
    return {(0, 0, -1): "Forward", (0, 0, 1): "Backward", (-1, 0, 0): "Left", (1, 0, 0): "Right", (0, 1, 0): "Up",
            (0, -1, 0): "Down"}[tuple(int(x) for x in v)]


def _turn_f(v, axis, turns):
    """A vector turned about a unit grid axis by quarter turns (v' = a x v + (a . v) a); halves allowed."""
    v = [float(x) for x in v]
    a = [int(x) for x in axis]
    for _ in range(turns % 4):
        d = a[0] * v[0] + a[1] * v[1] + a[2] * v[2]
        v = [a[1] * v[2] - a[2] * v[1] + d * a[0], a[2] * v[0] - a[0] * v[2] + d * a[1], a[0] * v[1] - a[1] * v[0] + d * a[2]]
    return v


def is_fill(key):
    """A block a moved block may replace and backfill with: armour, and the interior's walls and floors."""
    t, _, sub = key.partition("/")
    return t == "CubeBlock" and ("Armor" in sub or "InteriorWall" in sub or sub.startswith(("LargeBlockFloor", "SmallBlockFloor")))


DISPLACE_REACH = 8                    # cells (along the axes, in all) a displaced machine may go to find its place


def _displace(gx, displaced, after, freed=(), by=None):
    """Places for machines a group lands on (pick and place, paste; the owner, 2026-10-04: "the displaced block moves to
    a valid place of its own"), the ship as it will stand (after: {cell: element}, without the displaced). Each, in
    turn: first the place the group leaves (freed), back along the move as a step move swaps, else the nearest open
    place within DISPLACE_REACH cells, in the same pose, inside the hull (never open to space), keeping its footing
    (walls._stands: furniture stays on a floor). ([(element, old min, new min, how)], None) or (None, the block that
    found no place)."""
    from . import walls
    info = {}
    for e in gx.find("CubeBlocks"):
        info[id(e)] = (e, _block_of(e)[0])
    occ0 = _occ(gx)
    taken = dict(after)
    outside = walls._outside(taken)
    out = []
    for o in displaced:
        key, mn, f, u = _block_of(o)
        mine = _cells(key, mn, f, u)
        found = None
        if by is not None and any(by):
            for k in range(1, 65):                        # back along the move, into the gap (a swap)
                to = tuple(mn[i] - by[i] * k for i in range(3))
                cs = _cells(key, to, f, u)
                if set(cs) <= set(freed) and not any(c in taken for c in cs):
                    found = (to, "the place the moved blocks left")
                    break
        if found is None:
            real = {c: x for c, x in taken.items() if x is not None}     # (the landing group's cells: no floor yet)
            moves = sorted(((dx, dy, dz) for dx in range(-DISPLACE_REACH, DISPLACE_REACH + 1)
                            for dy in range(-DISPLACE_REACH, DISPLACE_REACH + 1)
                            for dz in range(-DISPLACE_REACH, DISPLACE_REACH + 1)
                            if 0 < abs(dx) + abs(dy) + abs(dz) <= DISPLACE_REACH),
                           key=lambda v: (abs(v[0]) + abs(v[1]) + abs(v[2]), v))
            for v in moves:
                to = tuple(mn[i] + v[i] for i in range(3))
                cs = _cells(key, to, f, u)
                if any(c in taken or outside(c) for c in cs):
                    continue
                if not walls._stands(o, mine, cs, occ0, real, info):
                    continue
                found = (to, "the nearest open place, %d cell%s away" % (sum(abs(x) for x in v),
                                                                          "" if sum(abs(x) for x in v) == 1 else "s"))
                break
        if found is None:
            return None, key
        to, how = found
        for c in _cells(key, to, f, u):
            taken[c] = o
        out.append((o, mn, to, how))
    return out, None

def is_full_fill(key):
    """A fill block that is a whole cube (what a backfill copies)."""
    return is_fill(key) and (key.endswith("ArmorBlock") or key.endswith("InteriorWall"))


N6 = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
CONVEYOR_PIECES = ("Conveyor", "ConveyorConnector")     # (the routes' pieces: junctions, tubes, ducts, pipes)


def _ports_el(e):
    from .stages import routing
    key, mn, f, u = _block_of(e)
    return routing.ports_of({"key": key, "min": list(mn), "fwd": f, "up": u})


def _joined_to(e, occ):
    """The blocks meeting e port to port."""
    out = []
    for c, v, _ in _ports_el(e):
        n = (c[0] + v[0], c[1] + v[1], c[2] + v[2])
        o = occ.get(n)
        if o is not None and o is not e and any(pc == n and pv == (-v[0], -v[1], -v[2]) for pc, pv, _ in _ports_el(o)):
            out.append(o)
    return out


def _port_fronts(e):
    return [(c[0] + v[0], c[1] + v[1], c[2] + v[2]) for c, v, _ in _ports_el(e)]


def _prune(gx, cb, fronts, taken=None):
    """The conveyor pieces a removal left dead-ended, from the cells its ports faced: a one-cell route piece meeting
    one other block port to port (or none) goes, and the piece it met is looked at in turn, until a run meets a
    machine or branches on. The cells freed (taken: a list the pieces taken out are added to)."""
    occ = _occ(gx)
    queue = [occ[c] for c in fronts if c in occ]
    freed, gone = [], set()
    while queue:
        e = queue.pop()
        if id(e) in gone:
            continue
        key, mn, f, u = _block_of(e)
        cells = _cells(key, mn, f, u)
        if key.split("/")[0] not in CONVEYOR_PIECES or len(cells) != 1:
            continue
        met = _joined_to(e, occ)
        if len(met) > 1 or any(_block_of(o)[0].split("/")[0] not in CONVEYOR_PIECES for o in met):
            continue                                     # (it branches on, or it is a machine's own feed)
        cb.remove(e)
        gone.add(id(e))
        if taken is not None:
            taken.append(e)
        for c in cells:
            occ.pop(c, None)
        freed.extend(cells)
        queue.extend(met)
    return freed


def _backfill(gx, cb, cells, sample=None, always=()):
    """Each cell left empty that was embedded in fill (four or more of its six neighbours), or that is in always (a
    removed block's own cells: the owner, 2026-11-21, "fill appropriately"), takes a matching full block (the
    neighbours' most used whole cube, else sample, else the grid's most used); a room's space beside a pruned pipe
    stays open. The cells filled."""
    occ = _occ(gx)
    filled = []
    always = set(always)
    if sample is None and any(c not in occ for c in always):
        by_key = {}                                       # the grid's most used whole cube: {key: [count, the first]}
        for o in cb:
            k = _block_of(o)[0]
            if is_full_fill(k):
                by_key.setdefault(k, [0, o])[0] += 1
        sample = max(by_key.values(), key=lambda v: v[0])[1] if by_key else None
    for c in sorted(set(cells) | always):
        if c in occ:
            continue
        nbs = [occ.get((c[0] + d[0], c[1] + d[1], c[2] + d[2])) for d in N6]
        fills = [o for o in nbs if o is not None and is_fill(_block_of(o)[0])]
        if len(fills) < 4 and c not in always:
            continue
        full = [o for o in fills if is_full_fill(_block_of(o)[0])]
        tpl = max(full, key=lambda o: sum(_block_of(o)[0] == _block_of(q)[0] for q in full)) if full else sample
        if tpl is None:
            continue
        e2 = copy.deepcopy(tpl)
        _set_min(e2, c)
        cb.append(e2)
        occ[c] = e2
        filled.append(c)
    return filled


def _parted_lines(cb, occ0, gone, gi, parted):
    """The lines a removal cut: the blocks taken out grouped as they joined port to port; each group as {grid, gone:
    its cells, ends: a cell of each block left that met it}."""
    gone_ids = {id(e): e for e in gone}
    left = {id(e) for e in cb}
    root = {k: k for k in gone_ids}

    def find(k):
        while root[k] != k:
            root[k] = root[root[k]]
            k = root[k]
        return k
    met = {id(e): _joined_to(e, occ0) for e in gone}
    for e in gone:
        for o in met[id(e)]:
            if id(o) in gone_ids:
                root[find(id(e))] = find(id(o))
    groups = {}
    for e in gone:
        grp = groups.setdefault(find(id(e)), {"grid": gi, "gone": [], "ends": []})
        key, mn, f, u = _block_of(e)
        grp["gone"].extend([int(v) for v in c] for c in _cells(key, mn, f, u))
        for o in met[id(e)]:
            if id(o) not in gone_ids and id(o) in left:
                c = [int(v) for v in _block_of(o)[1]]
                if c not in grp["ends"]:
                    grp["ends"].append(c)
    ported = {find(id(e)) for e in gone if _ports_el(e)}
    parted.extend(g for k, g in groups.items() if k in ported)     # (armour taken out cuts no line)


def _removed(gx, cb, els, ed, manual, gi, notes, tag, parted=None, backfilled=None):
    """A remove edit's blocks taken out, their dead-ended conveyor runs pruned and the cells backfilled as the edit
    asks. parted: a list the conveyor lines the removal cut are added to (_parted_lines: a block it took out that a line
    ran through, the blocks left at the run's ends, for the build to rejoin as a stretch's parted lines)."""
    occ0 = _occ(gx)
    fronts = [f for x in els for f in _port_fronts(x)] if ed.get("prune") else []
    cells = []
    for x in els:
        key, mn, f, u = _block_of(x)
        manual.pop((gi, mn), None)
        cells.extend(_cells(key, mn, f, u))
        cb.remove(x)
    took = []
    pruned = _prune(gx, cb, [c for c in fronts if c not in cells], took) if fronts else []
    if parted is not None:
        _parted_lines(cb, occ0, list(els) + took, gi, parted)
    filled = _backfill(gx, cb, pruned, always=cells) if ed.get("fill") else []
    if backfilled is not None:                           # (fill, not hand-placed: the router may swap it for a duct)
        backfilled.extend([gi, [int(v) for v in c]] for c in filled)
    if pruned or filled:
        notes.append("%s: %d conveyor piece%s it alone used taken out, %d cell%s backfilled" % (
            tag.replace("edit", "note", 1), len(pruned), "" if len(pruned) == 1 else "s", len(filled),
            "" if len(filled) == 1 else "s"))


def _set_min(e, mn):
    m = e.find("Min")
    if m is None:
        m = ET.Element("Min")
        e.insert(1, m)
    for k, v in zip("xyz", mn):
        m.set(k, str(int(v)))


def _set_orient(e, f, u):
    o = e.find("BlockOrientation")
    if o is None:
        o = ET.SubElement(e, "BlockOrientation")
    o.set("Forward", f)
    o.set("Up", u)


def zones_of(path):
    """The zones painted on a blueprint: [{grid, label, cells}]. Those beside it in edits.json (painted on it in build
    mode: the whole set, apply() starts from its source's), else those carried to it in zones.json (a build made from
    a painted parent: reproduce._carry_sidecars). The owner, 2026-11-15: painted zones persist like a generation
    chain: a build from a painted generation keeps them, and so does a later step of a kept chain; a build from the
    source has none, as the source has none."""
    d = os.path.dirname(blueprint.file_of(path))
    for name in ("edits.json", "zones.json"):
        try:
            z = json.load(open(os.path.join(d, name), encoding="utf-8")).get("zones")
        except (OSError, ValueError):
            continue
        if z is not None:
            return z
    return []


def manual_of(path):
    """The hand-placed blocks of a blueprint: [{grid, min, how}] (how: moved, pasted, painted, set ...). Those beside
    it in edits.json (edited in build mode: the whole set, apply() starts from its source's), else those carried to
    it in manual.json (a build made from an edited parent). They persist as painted zones do (zones_of): a build
    from an edited generation keeps them as anchors no stage regenerates (design.extract marks them; engine.py), and
    a build from the source has none."""
    d = os.path.dirname(blueprint.file_of(path))
    for name in ("edits.json", "manual.json"):
        try:
            z = json.load(open(os.path.join(d, name), encoding="utf-8")).get("manual")
        except (OSError, ValueError):
            continue
        if z is not None:
            return z
    return []


def _turn(v, axis, turns):
    """An integer vector turned about a unit grid axis by quarter turns (v' = a x v + (a . v) a)."""
    return tuple(int(round(x)) for x in _turn_f(v, axis, turns))


def _images(gx, ed):
    """The edit's mirror images (the docstring), as edits without "mirror": [(edit or None, label)]."""
    from .lib import symmetry
    planes = {k: float(v) for k, v in (ed.get("mirror") or {}).items() if k in "xyz" and v is not None}
    if not planes:
        return []
    names = sorted(planes)
    subsets = [[n for i, n in enumerate(names) if m >> i & 1] for m in range(1, 1 << len(names))]

    def cell(c, a):
        c = [int(v) for v in c]
        i = "xyz".index(a)
        c[i] = int(round(2 * planes[a] - c[i]))
        return c

    def block(at, a):                                   # a block's image: its Min there, or None
        e = _at(gx, at)
        if e is None:
            return None
        key, mn, f, u = _block_of(e)
        cs = [cell(c, a) for c in _cells(key, mn, f, u)]
        m2 = [min(c[i] for c in cs) for i in range(3)]
        o = _at(gx, m2)                                 # its counterpart: the same block (or the game's mirrored
        if o is None:                                   # one) on exactly the mirrored cells
            return None
        okey, omn, of_, ou = _block_of(o)
        k2 = symmetry.mirror_orientation(key, f, u, a.upper())[0]
        if okey not in (key, k2) or set(_cells(okey, omn, of_, ou)) != {tuple(c) for c in cs}:
            return None
        return m2

    def image(e0, a):
        e1 = {k: v for k, v in e0.items() if k != "mirror"}
        i = "xyz".index(a)
        op = e1.get("op")
        if op == "paste":                               # (a pasted group isn't mirrored: its blocks are copies as they
            return None                                 # stood; mirror them by hand, or paste with the mirror off)
        if op == "wall":
            e1["room"], e1["at"] = cell(e1["room"], a), cell(e1["at"], a)
            return e1
        if op == "open":
            e1["room"] = cell(e1["room"], a)
            return e1
        if op == "slide":
            by = [int(v) for v in e1.get("by", (0, 0, 0))]
            by[i] = -by[i]
            e1["room"], e1["by"] = cell(e1["room"], a), by
            return e1
        if op == "enclose":
            e1["cells"] = [cell(c, a) for c in e1.get("cells") or []]
            return e1
        if op == "zone":
            cs = [e1.get("cells") or []][0]
            for a_ in [a]:
                cs = [cell(c, a_) for c in cs]
            e1["cells"] = cs
            return e1
        if op == "add":
            f, u = e1.get("fwd", "Forward"), e1.get("up", "Up")
            cs = [cell(c, a) for c in _cells(e1["key"], tuple(int(v) for v in e1["min"]), f, u)]
            k2, f2, u2, _ = symmetry.mirror_orientation(e1["key"], f, u, a.upper())
            if k2 not in defs():
                k2 = e1["key"]
            e1.update(key=k2, fwd=f2, up=u2, min=[min(c[j] for c in cs) for j in range(3)])
            if e1.get("like") is not None:
                e1["like"] = cell(e1["like"], a)
            return e1
        ats = e1.get("ats") if e1.get("ats") is not None else [e1.get("at", (0, 0, 0))]
        imgs = [block(at, a) for at in ats]
        if any(b is None for b in imgs):
            return None
        if op == "rotate":                              # the turned pose, mirrored as the game mirrors that block
            key = _block_of(_at(gx, ats[0]))[0]
            _, f2, u2, _ = symmetry.mirror_orientation(key, e1.get("fwd", "Forward"), e1.get("up", "Up"), a.upper())
            e1.update(fwd=f2, up=u2)
        elif op in ("move", "place"):
            by = [int(v) for v in e1.get("by", (0, 0, 0))]
            by[i] = -by[i]
            e1["by"] = by
        elif op == "turn":                              # a mirrored turn runs the other way round a mirrored axis
            ax = [int(v) for v in e1.get("axis", (0, 1, 0))]
            e1["axis"] = [(v if j == i else -v) for j, v in enumerate(ax)]
        if e1.get("ats") is not None:
            e1["ats"] = imgs
        else:
            e1["at"] = imgs[0]
        return e1

    def ident(e):
        if e.get("op") == "add":
            return json.dumps(["add", [int(v) for v in e["min"]]])
        if e.get("op") == "paste":
            return json.dumps(["paste", e.get("by"), e.get("ats")])
        if e.get("op") == "zone":
            return json.dumps(["zone", sorted([int(v) for v in c] for c in e.get("cells") or [])])
        if e.get("op") == "enclose":
            return json.dumps(["enclose", sorted([int(v) for v in c] for c in e.get("cells") or [])])
        if e.get("op") in ("slide", "open"):            # the room it slides or opens (its image may be the same room)
            from . import walls
            try:
                cells_ = set(walls._air(_occ(gx), tuple(int(v) for v in e["room"]), walls._outside(_occ(gx))))
                return json.dumps([e["op"], sorted(cells_)])
            except (ValueError, KeyError):
                return json.dumps([e["op"], [int(v) for v in e.get("room", ())]])
        if e.get("op") == "wall":                       # the wall it moves (its image may be the same wall)
            from . import walls
            try:
                return json.dumps(["wall", walls.plan(gx, e["room"], e["at"], e.get("by", 0))["cells"]])
            except (ValueError, KeyError):
                at_, room_ = [int(v) for v in e.get("at", ())], [int(v) for v in e.get("room", ())]
                try:                                    # (its room cell holds a block: the same wall when its
                    mine = walls.plan(gx, ed["room"], ed["at"], ed.get("by", 0))["cells"]     # cell is the edit's)
                    same_way = [at_[j] - room_[j] for j in range(3)] == [int(ed["at"][j]) - int(ed["room"][j]) for j in range(3)]
                    if same_way and tuple(at_) in {tuple(c) for c in mine}:
                        return json.dumps(["wall", mine])
                except (ValueError, KeyError):
                    pass
                return json.dumps(["wall", room_, at_])
        ats = e.get("ats") if e.get("ats") is not None else [e.get("at", (0, 0, 0))]
        return json.dumps([e.get("op"), sorted([int(v) for v in a] for a in ats)])
    out, seen = [], {ident(ed)}
    for sub in subsets:
        e1 = ed
        for a in sub:
            e1 = image(e1, a) if e1 is not None else None
        label = "the %s mirror" % "".join(sub).upper()
        if e1 is None:
            out.append((None, label))
            continue
        if ident(e1) in seen:                           # on the plane: the edit itself
            continue
        seen.add(ident(e1))
        out.append((e1, label))
    return out


def apply(src, edits):
    """The edits applied in order to src: (path of the edited blueprint, notes, manual anchors [{grid, min}])."""
    path = blueprint.find(src)
    tree = _read(path)
    root = tree.getroot()
    grids = _grids(root)
    notes, manual, parted, backfilled = [], {}, [], []
    used = {x.text for x in root.iter("EntityId") if x.text}
    rng = random.Random(len(used))

    def new_id():
        while True:
            x = str(rng.randrange(72057594037927936, 144115188075855872))
            if x not in used:
                used.add(x)
                return x
    for m in manual_of(path):                               # its source's hand-placed blocks (an edited parent's)
        manual[(int(m.get("grid", 0)), tuple(int(v) for v in m["min"]))] = m.get("how", "manual")
    clips = {}                                              # a paste's source blueprint -> its grids
    painted = {}                                            # (grid, cell) -> the zone painted on it
    for z in zones_of(path):                                # what its source carries already (a painted parent's)
        for c in z.get("cells") or []:
            painted[(int(z.get("grid", 0)), tuple(int(v) for v in c))] = z["label"]
    queue = [(n, ed, "") for n, ed in enumerate(edits)]
    qi = 0
    while qi < len(queue):
        n, ed, label = queue[qi]
        qi += 1
        op = ed.get("op")
        gi = int(ed.get("grid", 0))
        if not 0 <= gi < len(grids):
            notes.append("edit %d (%s): no grid %d" % (n + 1, op, gi))
            continue
        gx = grids[gi]
        cb = gx.find("CubeBlocks")
        if ed.get("mirror"):                                # its mirror images, read before the edit changes anything
            more = []
            for img, lab in _images(gx, ed):
                if img is None:
                    notes.append("edit %d (%s, %s): no matching block there to mirror it on" % (n + 1, op, lab))
                else:
                    more.append((n, img, ", " + lab))
            queue[qi:qi] = more
        tag = "edit %d (%s%s)" % (n + 1, op, label)
        if op == "place" and ed.get("ats") is None:
            ed = dict(ed, ats=[ed.get("at", (0, 0, 0))])
        if op in ("move", "remove", "turn", "place") and ed.get("ats") is not None:
            els = []
            for at in ed["ats"]:
                x = _at(gx, at)
                if x is not None and all(x is not y for y in els):
                    els.append(x)
            if not els:
                notes.append("%s: none of the group's blocks are there" % tag)
                continue
            if op == "remove":
                _removed(gx, cb, els, ed, manual, gi, notes, tag, parted, backfilled)
                continue
            info = [(x,) + _block_of(x) for x in els]
            mine = {id(x) for x in els}
            rest = {c: x for c, x in _occ(gx).items() if id(x) not in mine}
            src_cells = {c for x, key, mn, f, u in info for c in _cells(key, mn, f, u)}
            if op == "turn":
                axis = tuple(int(v) for v in ed.get("axis", (0, 1, 0)))
                turns = int(ed.get("turns", 1)) % 4
                lo = [min(c[i] for c in src_cells) for i in range(3)]
                hi = [max(c[i] for c in src_cells) for i in range(3)]
                mid = [(lo[i] + hi[i]) / 2.0 for i in range(3)]
                turning = [i for i in range(3) if not axis[i]]
                if (mid[turning[0]] % 1 == 0) != (mid[turning[1]] % 1 == 0):   # cells must land on cells
                    for i in turning:
                        mid[i] = float(int(mid[i]))

                def tcell(c):
                    v = _turn_f([c[i] - mid[i] for i in range(3)], axis, turns)
                    return tuple(int(round(v[i] + mid[i])) for i in range(3))
                plan, dst = [], set()
                for x, key, mn, f, u in info:
                    cs = [tcell(c) for c in _cells(key, mn, f, u)]
                    nf = blueprint_name(_turn(blueprint_vec(f), axis, turns))
                    nu = blueprint_name(_turn(blueprint_vec(u), axis, turns))
                    plan.append((x, mn, tuple(min(c[i] for c in cs) for i in range(3)), nf, nu))
                    dst |= set(cs)
                if any(c in rest for c in dst):
                    notes.append("%s: the group turned would overlap a block" % tag)
                    continue
                for x, mn, to, nf, nu in plan:
                    _set_min(x, to)
                    _set_orient(x, nf, nu)
                    manual.pop((gi, mn), None)
                for x, mn, to, nf, nu in plan:
                    manual[(gi, to)] = "turned"
                continue
            by = tuple(int(v) for v in ed.get("by", (0, 0, 0)))
            if not sum(abs(v) for v in by):
                continue
            dst = {tuple(c[i] + by[i] for i in range(3)) for c in src_cells}
            if op == "place":
                there = {id(rest[c]): rest[c] for c in dst if c in rest}
                # machines where it lands move to a place of their own (the place the group leaves first)
                machines = [o for o in there.values() if not is_fill(_block_of(o)[0])]
                moved_off = []
                if machines:
                    after = {c: x for c, x in rest.items() if id(x) not in there}
                    for c in dst:
                        after[c] = None
                    moved_off, stuck = _displace(gx, machines, after, src_cells - dst, by)
                    if stuck:
                        notes.append("%s: %s is there and finds no place of its own (the place the group leaves, or "
                                     "an open place within %d cells inside the hull, on a floor)" % (
                                         tag, stuck.split("/")[1], DISPLACE_REACH))
                        continue
                sample = next((o for o in there.values() if is_full_fill(_block_of(o)[0])), None)
                for o in there.values():                                     # the fill it lands on: replaced
                    if not is_fill(_block_of(o)[0]):
                        continue
                    manual.pop((gi, _block_of(o)[1]), None)
                    cb.remove(o)
                for o, omn, to, how in moved_off:
                    manual.pop((gi, omn), None)
                    _set_min(o, to)
                    manual[(gi, to)] = "displaced"
                    notes.append("%s: %s displaced to %s, %s" % (tag.replace("edit", "note", 1),
                                                                 _block_of(o)[0].split("/")[1], list(to), how))
                for x, key, mn, f, u in info:
                    manual.pop((gi, mn), None)
                for x, key, mn, f, u in info:
                    to = tuple(mn[i] + by[i] for i in range(3))
                    _set_min(x, to)
                    manual[(gi, to)] = "placed"
                occ = _occ(gx)                                               # where it came from: backfilled where
                filled = 0                                                   # the cell was embedded in fill
                for c in sorted(src_cells - dst):
                    if c in occ:
                        continue                                             # a displaced machine took it
                    nbs = [occ.get((c[0] + d[0], c[1] + d[1], c[2] + d[2]))
                           for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]
                    fills = [o for o in nbs if o is not None and is_fill(_block_of(o)[0])]
                    if len(fills) < 4:
                        continue
                    full = [o for o in fills if is_full_fill(_block_of(o)[0])]
                    tpl = max(full, key=lambda o: sum(_block_of(o)[0] == _block_of(p)[0] for p in full)) if full else sample
                    if tpl is None:
                        continue
                    e2 = copy.deepcopy(tpl)
                    _set_min(e2, c)
                    cb.append(e2)
                    occ[c] = e2
                    manual[(gi, c)] = "backfilled"
                    filled += 1
                if filled:
                    notes.append("%s: %d cell%s backfilled where it came from" % (tag.replace("edit", "note", 1), filled,
                                                                              "" if filled == 1 else "s"))
                continue
            away = {id(rest[c]): rest[c] for c in dst if c in rest}          # the blocks in the group's way
            freed = src_cells - dst                                          # what the group leaves behind
            taken, plan, stuck = set(), [], None
            for o in away.values():
                okey, omn, of_, ou = _block_of(o)
                for k in range(1, 65):                                       # back along the move, into the gap
                    to = tuple(omn[i] - by[i] * k for i in range(3))
                    cs = set(_cells(okey, to, of_, ou))
                    if cs <= freed and not cs & taken:
                        plan.append((o, omn, to))
                        taken |= cs
                        break
                else:
                    stuck = okey
                    break
            if stuck:
                notes.append("%s: %s is in the way and doesn't fit the place the group leaves (a swap as a whole)" % (
                    tag, stuck.split("/")[1]))
                continue
            for x, key, mn, f, u in info:
                manual.pop((gi, mn), None)
            for x, key, mn, f, u in info:
                to = tuple(mn[i] + by[i] for i in range(3))
                _set_min(x, to)
                manual[(gi, to)] = "moved"
            for o, omn, to in plan:
                _set_min(o, to)
                manual.pop((gi, omn), None)
                manual[(gi, to)] = "swapped"
            continue
        if op == "zone":
            cells = [tuple(int(v) for v in c) for c in ed.get("cells") or []]
            if not cells:
                notes.append("%s: no cells" % tag)
                continue
            for c in cells:
                if ed.get("label"):
                    painted[(gi, c)] = str(ed["label"])
                else:
                    painted.pop((gi, c), None)
            continue
        if op == "wall":
            from . import walls
            try:
                pl = walls.plan(gx, ed.get("room", (0, 0, 0)), ed.get("at", (0, 0, 0)), ed.get("by", 0))
            except ValueError as err:
                notes.append("%s: %s" % (tag, err))
                continue
            for x in pl["removes"]:
                manual.pop((gi, _block_of(x)[1]), None)
            for x, _to in pl["moves"]:
                manual.pop((gi, _block_of(x)[1]), None)
            for mn_, how in walls.apply(gx, pl, new_id):
                manual[(gi, mn_)] = how
            notes.append("note %d (wall%s): %d wall block%s moved %+d (%d mounted with it), the room %s %d cell%s%s" % (
                n + 1, label, pl["wall"], "" if pl["wall"] == 1 else "s", int(ed.get("by", 0)), pl["mounted"],
                "gained" if pl["gained"] >= 0 else "lost", abs(pl["gained"]), "" if abs(pl["gained"]) == 1 else "s",
                "".join("; " + x for x in pl["notes"])))
            continue
        if op == "open":
            from . import walls
            try:
                pl = walls.open_up(gx, ed.get("room", (0, 0, 0)))
            except ValueError as err:
                notes.append("%s: %s" % (tag, err))
                continue
            for x in pl["removes"]:
                manual.pop((gi, _block_of(x)[1]), None)
            walls.apply(gx, pl, new_id)
            notes.append("note %d (open%s): the room of %d cells opened: %s" % (n + 1, label, len(pl["cells"]), "; ".join(pl["notes"])))
            continue
        if op == "enclose":
            from . import walls
            for part in walls.parts(ed.get("cells") or []) or [set()]:      # cells in two places: two rooms
                try:
                    pl = walls.enclose(gx, part)
                except ValueError as err:
                    notes.append("%s: %s" % (tag, err))
                    continue
                for mn_, how in walls.apply(gx, pl, new_id):
                    manual[(gi, mn_)] = how
                notes.append("note %d (enclose%s): a room of %d cells walled in: %s" % (
                    n + 1, label, len(pl["cells"]), "; ".join(pl["notes"])))
            continue
        if op == "anchor":
            ats = ed.get("ats") if ed.get("ats") is not None else [ed.get("at", (0, 0, 0))]
            n_ = 0
            for at in ats:
                x = _at(gx, at)
                if x is None:
                    continue
                n_ += 1
                if ed.get("on", True):
                    manual.setdefault((gi, _block_of(x)[1]), "anchored")
                else:
                    manual.pop((gi, _block_of(x)[1]), None)
            if not n_:
                notes.append("%s: none of those blocks are there" % tag)
            continue
        if op == "slide":
            from . import walls
            try:
                pl = walls.slide(gx, ed.get("room", (0, 0, 0)), ed.get("by", (0, 0, 0)))
            except ValueError as err:
                notes.append("%s: %s" % (tag, err))
                continue
            for x in pl["removes"]:
                manual.pop((gi, _block_of(x)[1]), None)
            for x, _to in pl["moves"]:
                manual.pop((gi, _block_of(x)[1]), None)
            for mn_, how in walls.apply(gx, dict(pl, how="room moved"), new_id):
                manual[(gi, mn_)] = how
            by_ = tuple(int(v) for v in ed.get("by", (0, 0, 0)))                # the zones painted on it go with it
            went = {tuple(c): painted.pop((gi, tuple(c))) for c in pl["cells"] if (gi, tuple(c)) in painted}
            for c, lab in went.items():
                painted[(gi, (c[0] + by_[0], c[1] + by_[1], c[2] + by_[2]))] = lab
            notes.append("note %d (slide%s): the room of %d cells moved %s: %d of its walls and doors, %d blocks; %d "
                         "shared wall piece%s stayed%s" % (
                             n + 1, label, len(pl["cells"]), list(ed.get("by", ())), pl["walls"], pl["blocks"],
                             pl["stay"], "" if pl["stay"] == 1 else "s", "".join("; " + x for x in pl["notes"])))
            continue
        if op == "paint":
            ats = ed.get("ats") if ed.get("ats") is not None else [ed.get("at", (0, 0, 0))]
            els = []
            for at in ats:
                x = _at(gx, at)
                if x is not None and all(x is not y for y in els):
                    els.append(x)
            if not els:
                notes.append("%s: none of those blocks are there" % tag)
                continue
            if ed.get("colour") is None and ed.get("skin") is None:
                notes.append("%s: no colour and no skin given" % tag)
                continue
            for x in els:
                if ed.get("colour") is not None:
                    c = x.find("ColorMaskHSV")
                    if c is None:
                        c = ET.SubElement(x, "ColorMaskHSV")
                    for k, v in zip("xyz", ed["colour"]):
                        c.set(k, repr(float(v)))
                if ed.get("skin") is not None:
                    s = x.find("SkinSubtypeId")
                    if ed["skin"]:
                        if s is None:
                            s = ET.SubElement(x, "SkinSubtypeId")
                        s.text = str(ed["skin"])
                    elif s is not None:
                        x.remove(s)
                manual.setdefault((gi, _block_of(x)[1]), "painted")
            continue
        if op == "paste":
            try:
                if ed.get("src") not in clips:
                    clips[ed.get("src")] = _grids(_read(blueprint.find(ed.get("src", ""))).getroot())
                sx = clips[ed["src"]][int(ed.get("from", 0))]
            except (OSError, IndexError, ValueError, StopIteration) as err:
                notes.append("%s: the copied blocks' blueprint can't be read (%s)" % (tag, err))
                continue
            by = tuple(int(v) for v in ed.get("by", (0, 0, 0)))
            els = []
            for at in ed.get("ats") or []:
                x = _at(sx, at)
                if x is not None and all(x is not y for y in els):
                    els.append(x)
            if not els:
                notes.append("%s: none of the copied blocks are in the blueprint they came from" % tag)
                continue
            occ = _occ(gx)
            plan, dst = [], set()
            for x in els:
                key, mn, f, u = _block_of(x)
                to = tuple(mn[i] + by[i] for i in range(3))
                plan.append((x, to))
                dst |= set(_cells(key, to, f, u))
            there = {id(occ[c]): occ[c] for c in dst if c in occ}
            machines = [o for o in there.values() if not is_fill(_block_of(o)[0])]
            moved_off = []
            if machines:                                  # they move to a place of their own (nothing is left behind)
                after = {c: x for c, x in occ.items() if id(x) not in there}
                for c in dst:
                    after[c] = None
                moved_off, stuck = _displace(gx, machines, after)
                if stuck:
                    notes.append("%s: %s is there and finds no place of its own (an open place within %d cells "
                                 "inside the hull, on a floor)" % (tag, stuck.split("/")[1], DISPLACE_REACH))
                    continue
            if not any((c[0] + d[0], c[1] + d[1], c[2] + d[2]) in occ and (c[0] + d[0], c[1] + d[1], c[2] + d[2]) not in dst
                       for c in dst for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))):
                notes.append("%s: the pasted blocks wouldn't touch the grid" % tag)
                continue
            for o in there.values():
                if not is_fill(_block_of(o)[0]):
                    continue
                manual.pop((gi, _block_of(o)[1]), None)
                cb.remove(o)
            for o, omn, to_, how in moved_off:
                manual.pop((gi, omn), None)
                _set_min(o, to_)
                manual[(gi, to_)] = "displaced"
                notes.append("%s: %s displaced to %s, %s" % (tag.replace("edit", "note", 1),
                                                             _block_of(o)[0].split("/")[1], list(to_), how))
            for x, to in plan:
                e2 = copy.deepcopy(x)
                for ent in e2.iter("EntityId"):
                    ent.text = new_id()
                _set_min(e2, to)
                cb.append(e2)
                manual[(gi, to)] = "pasted"
            continue
        if op == "add":
            key, mn = ed["key"], tuple(int(v) for v in ed["min"])
            f, u = ed.get("fwd", "Forward"), ed.get("up", "Up")
            if key not in defs():
                notes.append("edit %d (add%s): %s isn't a block the catalogue knows" % (n + 1, label, key))
                continue
            occ = _occ(gx)
            cells = _cells(key, mn, f, u)
            if any(c in occ for c in cells):
                notes.append("edit %d (add%s): %s at %s overlaps a block" % (n + 1, label, key.split("/")[1], mn))
                continue
            if not any((c[0] + d[0], c[1] + d[1], c[2] + d[2]) in occ for c in cells
                       for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))):
                notes.append("edit %d (add%s): %s at %s doesn't touch the grid" % (n + 1, label, key.split("/")[1], mn))
                continue
            like = _at(gx, ed["like"]) if ed.get("like") is not None else None
            t, sub = key.split("/", 1)
            e = ET.Element("MyObjectBuilder_CubeBlock", {XSI: "MyObjectBuilder_" + t})
            ET.SubElement(e, "SubtypeName").text = sub
            ET.SubElement(e, "EntityId").text = new_id()
            _set_min(e, mn)
            _set_orient(e, f, u)
            src_col = like.find("ColorMaskHSV") if like is not None else None
            if src_col is not None:
                ET.SubElement(e, "ColorMaskHSV", dict(src_col.attrib))
            if like is not None and like.find("SkinSubtypeId") is not None:
                ET.SubElement(e, "SkinSubtypeId").text = like.findtext("SkinSubtypeId")
            cb.append(e)
            manual[(gi, mn)] = "added"
            continue
        e = _at(gx, ed.get("at", (0, 0, 0)))
        if e is None:
            notes.append("edit %d (%s): no block at %s" % (n + 1, op, tuple(ed.get("at", ()))))
            continue
        key, mn, f, u = _block_of(e)
        if op == "remove":
            _removed(gx, cb, [e], ed, manual, gi, notes, "edit %d (%s)" % (n + 1, op), parted, backfilled)
            continue
        if op == "set":
            for tag, val in (ed.get("fields") or {}).items():
                if tag in HIDDEN:
                    continue
                x = e.find(tag)
                if x is None:
                    x = ET.SubElement(e, tag)
                x.text = str(val)
            if "colour" in ed:                              # [h, s, v] as the game's ColorMaskHSV
                c = e.find("ColorMaskHSV")
                if c is None:
                    c = ET.SubElement(e, "ColorMaskHSV")
                for k, v in zip("xyz", ed["colour"]):
                    c.set(k, repr(float(v)))
            manual[(gi, mn)] = "set"
            continue
        if op == "rotate":
            nf, nu = ed.get("fwd", f), ed.get("up", u)
            occ = {c: x for c, x in _occ(gx).items() if x is not e}
            cells = _cells(key, mn, nf, nu)
            if any(c in occ for c in cells):
                notes.append("%s: %s turned would overlap a block" % (tag, key.split("/")[1]))
                continue
            _set_orient(e, nf, nu)
            manual[(gi, mn)] = "rotated"
            continue
        if op == "move":
            by = tuple(int(v) for v in ed.get("by", (0, 0, 0)))
            to = tuple(mn[i] + by[i] for i in range(3))
            occ = {c: x for c, x in _occ(gx).items() if x is not e}
            cells = _cells(key, to, f, u)
            others = {id(occ[c]): occ[c] for c in cells if c in occ}
            if not others:
                _set_min(e, to)
                manual.pop((gi, mn), None)
                manual[(gi, to)] = "moved"
                continue
            if len(others) > 1:
                notes.append("%s: %s would land on %d blocks (a swap takes one)" % (
                    tag, key.split("/")[1], len(others)))
                continue
            o = next(iter(others.values()))                # a swap: the other block takes the moved one's place
            okey, omn, of, ou = _block_of(o)
            rest = {c: x for c, x in occ.items() if x is not o}
            theirs = _cells(okey, mn, of, ou)              # (nor may the two overlap each other once swapped)
            if any(c in rest for c in theirs) or any(c in rest for c in cells) or set(theirs) & set(cells):
                notes.append("%s: %s and %s can't swap: one doesn't fit the other's place" % (
                    tag, key.split("/")[1], okey.split("/")[1]))
                continue
            _set_min(e, to)
            _set_min(o, mn)
            manual.pop((gi, mn), None)
            manual[(gi, to)] = "moved"
            manual[(gi, mn)] = "swapped"
            continue
        notes.append("edit %d: unknown op %r" % (n + 1, op))
    h = hashlib.sha1((src + json.dumps(edits, sort_keys=True)).encode("utf-8")).hexdigest()[:10]
    dest = os.path.join(paths.BUILD, "edits", convert.work_name(src), h)
    os.makedirs(dest, exist_ok=True)
    out = os.path.join(dest, "bp.sbc")
    tree.write(out, encoding="utf-8", xml_declaration=True)
    there = [{_block_of(e)[1] for e in (gx.find("CubeBlocks") if gx.find("CubeBlocks") is not None else [])}
             for gx in grids]                               # (a carried one whose block has since gone is dropped)
    anchors = [{"grid": g, "min": list(m), "how": how} for (g, m), how in sorted(manual.items()) if m in there[g]]
    by_zone = {}
    for (g_, c), lab in sorted(painted.items()):
        by_zone.setdefault((g_, lab), []).append(list(c))
    zones = [{"grid": g_, "label": lab, "cells": cs} for (g_, lab), cs in sorted(by_zone.items())]
    json.dump({"source": src, "edits": edits, "notes": notes, "manual": anchors, "zones": zones, "parted": parted,
               "backfilled": backfilled},
              open(os.path.join(dest, "edits.json"), "w", encoding="utf-8"), indent=1)
    return out, notes, anchors
