"""Stretch: a design made longer by repeating one of its own cross-sections (plan, phase 3: edits on a loaded
design; the owner allows hull growth by setting it).

  candidates(model, fr) -> [{station, score, room, holes, ...}]   where the hull can be cut, best first
  make(src, spec) -> (path to the stretched blueprint, note)       spec {"at": "auto" | fraction | station, "by": cells}

Builders repeat cross-sections along a hull (a corridor, a cargo deck, a run of hull plating), so a slice whose
blocks repeat identically in the slice beside it can be repeated again without inventing anything. A slice (the
cells at one station along the design's forward) is a cut:
  - no block straddles the cut (between the slice and the next one forward);
  - every block in the slice is one cell thick along forward and has an identical twin (the same block, facing,
    and cells across) in the slice behind or in front: a copy repeats what the design already repeats;
  - a block that doesn't (a machine, a seat, a thick block ending in the slice) is a hole in the copies, allowed only
    where its cells touch one kind of air at most (one room, which grows; the dead space; the open space), never a
    hole that parts two (a wall between a room and the hull, or space);
  - joints (rotors, hinges, pistons), connectors and merge blocks are never copied;
  - interior structure that doesn't repeat but tiles along forward (TILES: a wall, a floor, a catwalk, a railing, a
    window or a beam whose mesh spans its whole cell along forward, as builders lay them in runs) is copied too;
    stairs and ladders climb, so they never are;
  - single-cell hull armour that doesn't repeat (a hull whose shape changes every slice) isn't left out: its copies
    are fitted (synthesised): the piece's own profile at the cut's face, held along forward, takes the armour
    piece that fills it best (stages/shapes.py), in a pose the source uses where one fits, with the piece's colour,
    texture and weight. The copies meet both neighbours, since the slice's face toward the cut met the next slice.
Scored by the room air the slice crosses (what the stretch gains), how near midship it is, and its holes.
Those are the strict cuts, tried first. Dense hand-built designs (the III) have none: every slice is crossed by a
machine or holds one with conveyor ports. So a cut may also be relaxed: a block crossing it goes wholly to the side
holding most of it (leaving a gap of the stretch's length at its other end), and a machine with conveyor ports may
be left out of the copies. Whether that holds isn't guessed: make() builds the best candidates (TRIES) and keeps
the first that passes the variant check (verify.variant_check: the rooms sealed as before, the walk and the
conveyor networks whole, room and walk only growing).

The copies take fresh entity ids; everything forward of the cut moves forward by the cells inserted: its blocks,
the group cells, and the sub-grids and docked craft attached there (their positions). The grid caches the game
rebuilds (conveyor lines, oxygen rooms, deformation) are dropped. The stretched blueprint is a new source: the
analysis and the engine run on it as on any other (build/designs/<name>/stretch-<at>-<by>/bp.sbc).
"""
import collections
import copy
import os
import random
import xml.etree.ElementTree as ET

import numpy as np

from . import convert  # noqa: F401  (registers the xsi prefix for writing)
from .analyze import air, frame
from .analyze.model import DIRS, NEIGH, Model

TILES = {"walls and pillars", "floors and structural", "catwalks", "railings and trim", "corridors and passages",
         "passages", "windows", "trusses, pipes and beams"}
TRIES = 6                            # candidate cuts built and checked before giving up
SPAN = 0.95                          # a mesh spanning this share of its cell along forward tiles along it
NEVER_COPY = {"MotorStator", "MotorAdvancedStator", "ExtendedPistonBase", "PistonBase", "MotorSuspension",
              "ShipConnector", "MergeBlock", "LandingGear", "MotorRotor", "MotorAdvancedRotor", "PistonTop"}


def _axis(fr):
    v = np.array(DIRS[fr["forward"]])
    k = int(np.argmax(np.abs(v)))
    return k, int(v[k])


def _sig(b, k):
    """A block's identity across a slice: its key, facing and its cells with the forward coordinate dropped."""
    return (b.key, b.fwd, b.up, tuple(sorted(tuple(c[i] for i in range(3) if i != k) for c in b.cells())))


_meshes = None
_extent = {}


def _tiles(b, k):
    """Interior structure that tiles along grid axis k: a TILES family, its mesh spanning its whole cell along k."""
    global _meshes
    if b.lib.get("family") not in TILES:
        return False
    key = (b.key, b.fwd, b.up, k)
    if key not in _extent:
        if _meshes is None:
            import json
            from .paths import REFERENCE
            _meshes = json.load(open(os.path.join(REFERENCE, "meshes.json"), encoding="utf-8"))
        m = _meshes.get(b.key)
        if not m or not m.get("tris"):
            _extent[key] = False
        else:
            v = np.array(m["tris"], float).reshape(-1, 3) @ np.asarray(b.R, float).T
            _extent[key] = float(np.ptp(v[:, k])) >= SPAN * b.grid.size
    return _extent[key]


def _synthesisable(b):
    """Single-cell hull armour: its copies can be fitted to its profile."""
    from .analyze.shell import is_armour
    return is_armour(b) and len(b.cells()) == 1


def _extruded(b, k, sign):
    """The armour piece filling b's profile at the cut face, held along axis k: (subtype, fwd, up) or None (no
    material on that face)."""
    from .lib import armorfit
    from .stages.shapes import shapes
    ss = shapes("Large" if b.grid.large else "Small")
    N = armorfit.N
    o = ss.occ(b.subtype, b.fwd, b.up)
    o = np.ones(N ** 3, bool) if o is None else o
    grid = o.reshape(N, N, N)
    face = np.take(grid, N - 1 if sign > 0 else 0, axis=k)
    if not face.any():
        return None
    target = np.repeat(np.expand_dims(face, k), N, axis=k).reshape(-1)
    i, _ = ss.nearest(target)
    sub, fwd, up = ss.cands[i][:3]
    if b.subtype in ss.heavy:
        sub = ss.heavy_of.get(sub, sub)
    return sub, fwd, up, ss.equivalents[i]


def _fraction(t, lo_t, hi_t, sign):
    """A station as a share of the length from the bow (0) to the stern (1)."""
    span = max(hi_t - lo_t, 1)
    return round((hi_t - t) / span if sign > 0 else (t - lo_t) / span, 3)


def candidates(model, fr, airres=None, why=None):
    """The cuts, best first; why (a dict), when given, gets each refused slice's reason."""
    g = model.main
    k, sign = _axis(fr)
    airres = airres or air.analyse(model)
    room_cells = {c for r in airres["rooms"] for c in r}
    room_of = {c: i for i, r in enumerate(airres["rooms"]) for c in r}
    open_ = airres["env"]["open"]
    space = airres["space"]                                # what the gas flood from outside reaches
    by_slice = collections.defaultdict(list)
    for b in g.blocks:
        cs = b.cells()
        lo, hi = min(c[k] for c in cs), max(c[k] for c in cs)
        for t in range(lo, hi + 1):
            by_slice[t].append(b)
    span = {id(b): (min(c[k] for c in b.cells()), max(c[k] for c in b.cells())) for b in g.blocks}
    sigs = {t: {_sig(b, k) for b in bs if span[id(b)][0] == span[id(b)][1]} for t, bs in by_slice.items()}
    lo_t, hi_t = int(g.lo[k]), int(g.hi[k])
    mid = (lo_t + hi_t) / 2.0
    out = []
    for t in range(lo_t + 1, hi_t):
        # the cut is between slice t and the next one forward (t + sign)
        nxt = t + sign
        strad = [b for b in by_slice[t] if min(span[id(b)]) <= min(t, nxt) and max(span[id(b)]) >= max(t, nxt)]
        issues = []
        if strad:
            issues.append("straddled by " + ", ".join(sorted({b.subtype or b.type for b in strad})))
        crossing = {id(b) for b in strad}
        copies, holes, synth = [], [], []
        for b in by_slice[t]:
            if id(b) in crossing:
                continue
            thin = span[id(b)][0] == span[id(b)][1]
            twin = thin and (_sig(b, k) in sigs.get(t - 1, ()) or _sig(b, k) in sigs.get(t + 1, ()))
            if (twin or (thin and _tiles(b, k))) and b.type not in NEVER_COPY:
                copies.append(b)
            elif _synthesisable(b):
                synth.append(b)
            else:
                holes.append(b)
        ported = [b for b in holes if b.d and b.d.get("conveyor_ports")]
        if ported:                                       # a conveyor line may pass the cut there
            issues.append("conveyor blocks that don't repeat: " + ", ".join(sorted({b.subtype or b.type for b in ported})))
        # left out of the copies, their cells are empty there. Each connected run of them (in the slice) may touch one
        # kind of air at most: one room (which grows), the dead space or the open space; never two (a wall's hole).
        # The copies' last slice also meets the next slice forward: what's there counts too.
        empty = {c for b in holes for c in b.cells() if c[k] == t}
        bad = 0
        seen = set()
        for c0 in empty:
            if c0 in seen:
                continue
            run, todo, sides = [], [c0], set()
            seen.add(c0)
            while todo:
                c = todo.pop()
                run.append(c)
                # behind the copies is the block itself: a wall unless air passes it (a railing, a screen in a room)
                if c in room_of:
                    sides.add(("room", room_of[c]))
                elif not air._solid(g.occ[c]):
                    sides.add(("open",) if c in space else ("dead",))     # where the air through it comes from
                for d in NEIGH:
                    if d[k] == -sign:
                        continue
                    n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                    if d[k] == 0 and n in empty:
                        if n not in seen:
                            seen.add(n)
                            todo.append(n)
                    elif n in room_of:
                        sides.add(("room", room_of[n]))
                    elif n in open_:
                        sides.add(("open",))
                    elif n not in g.occ:
                        sides.add(("dead",))
            if len(sides) > 1:
                bad += 1
                blocks = sorted({g.occ[c].subtype or g.occ[c].type for c in run})
                issues.append("left-out blocks part %s: %s" % (" and ".join(sorted("-".join(map(str, x)) for x in sides)),
                                                               ", ".join(blocks[:6])))
        room = sum(1 for c in room_cells if c[k] == t)
        if room == 0:
            if why is not None:
                why[t] = "no room air in the slice"
            continue                                     # stretching where no room is gains nothing
        if why is not None and issues:
            why[t] = "; ".join(issues)
        strict = not issues
        score = (1000 if strict else 0) + room - 2 * len(holes) - 0.25 * len(synth) - 3 * len(strad) - 3 * len(ported) \
            - 5 * bad - 0.5 * abs(t - mid)
        out.append({"station": t, "score": round(score, 2), "room": room, "copies": len(copies), "holes": len(holes),
                    "fitted": len(synth), "strict": strict, "straddlers": len(strad), "issues": issues,
                    "fraction": _fraction(t, lo_t, hi_t, sign)})
    out.sort(key=lambda x: -x["score"])
    return out


def _shift_vec(e, k, by):
    v = [int(round(float(e.get(a, 0)))) for a in "xyz"]
    v[k] += by
    for a, x in zip("xyz", v):
        e.set(a, str(x))


def make(src, spec, out_root=None):
    """The stretched blueprint for a source: (path, note). spec: {"at": "auto" | 0..1 (bow to stern) | station,
    "by": cells (1 to 20)}."""
    from . import design as design_mod
    from .paths import BUILD
    at, by = spec.get("at", "auto"), int(spec.get("by", 1))
    if not 1 <= by <= 20:
        raise ValueError("a stretch is 1 to 20 cells (got %d)" % by)
    name = convert.safe(src.replace(":", "_").replace("/", "_"))
    work = os.path.join(out_root or os.path.join(BUILD, "designs"), name)
    path = design_mod.source_blueprint(src, os.path.join(work, "source"))
    model = Model("file:" + path)
    fr = frame.analyse(model)
    k, sign = _axis(fr)
    cands = candidates(model, fr)
    if not cands:
        raise ValueError("%s has no slice with room air to stretch" % model.name)
    if at != "auto":
        # a share of the length from the bow ("0.5", "50%"), or a station (a whole number of cells): the nearest
        # cuts first, the better ones breaking ties
        a = str(at).strip()
        if a.endswith("%") or "." in a:
            f = float(a.rstrip("%")) / (100.0 if a.endswith("%") else 1.0)
            cands.sort(key=lambda c: (round(abs(c["fraction"] - f), 2), -c["score"]))
        else:
            cands.sort(key=lambda c: (abs(c["station"] - int(a)), -c["score"]))
    from . import verify
    tried = []
    for pick in cands[:TRIES]:
        out, note = _write(model, path, work, pick, by, k, sign)
        ok, lines = verify.variant_check(out, path, grow=True)
        if ok:
            if not pick["strict"]:
                note += "; a relaxed cut (%s), checked: rooms sealed, walk and networks whole" % "; ".join(pick["issues"])
            return out, note
        tried.append("station %d: %s" % (pick["station"], "; ".join(l.strip() for l in lines if "(source" in l)))
    raise ValueError("no cut of %s stretches cleanly: the %d best were built and each changed what a stretch must "
                     "keep (%s)" % (model.name, len(tried), " | ".join(tried)))


def _write(model, path, work, pick, by, k, sign):
    """One stretch written: (path, note)."""
    t = pick["station"]
    dest = os.path.join(work, "stretch-%d-%d" % (t, by))
    os.makedirs(dest, exist_ok=True)
    out = os.path.join(dest, "bp.sbc")
    tree = ET.parse(path)
    root = tree.getroot()
    grids = list(root.iter("CubeGrid"))
    main = grids[model.main.index]
    blocks_x = list(main.find("CubeBlocks"))
    assert len(blocks_x) == len(model.main.blocks)
    forward = lambda cell: (cell[k] - t) * sign > 0        # noqa: E731  (forward of the cut)

    def ahead(b):
        """A block moving forward: all of it forward of the cut, or most of a block crossing it."""
        cs = b.cells()
        n = sum(1 for c in cs if forward(c))
        return n == len(cs) or (0 < n and 2 * n > len(cs))
    rng = random.Random(t * 1009 + by)
    used = {e.text for e in root.iter("EntityId") if e.text}

    def new_id():
        while True:
            e = str(rng.randrange(72057594037927936, 144115188075855872))
            if e not in used:
                used.add(e)
                return e
    # the slice's blocks that repeat: copied `by` times forward of it
    span = {id(b): (min(c[k] for c in b.cells()), max(c[k] for c in b.cells())) for b in model.main.blocks}
    sigs = collections.defaultdict(set)
    for b in model.main.blocks:
        if span[id(b)][0] == span[id(b)][1]:
            sigs[span[id(b)][0]].add(_sig(b, k))
    copies = []
    moved = fitted = 0
    # the source's armour poses, to prefer among a fitted piece's equivalents
    poses = collections.Counter((b.subtype, b.fwd, b.up) for b in model.main.blocks if _synthesisable(b))
    for b, e in zip(model.main.blocks, blocks_x):
        mn = e.find("Min")
        cells = b.cells()
        if ahead(b):
            _shift_vec(mn, k, by * sign)
            moved += 1
        elif span[id(b)] == (t, t) and b.type not in NEVER_COPY and (
                _sig(b, k) in sigs.get(t - 1, ()) or _sig(b, k) in sigs.get(t + 1, ()) or _tiles(b, k)):
            for i in range(1, by + 1):
                c = copy.deepcopy(e)
                _shift_vec(c.find("Min"), k, i * sign)
                eid = c.find("EntityId")
                if eid is not None:
                    eid.text = new_id()
                copies.append(c)
        elif span[id(b)] == (t, t) and _synthesisable(b):
            fit = _extruded(b, k, sign)
            if fit is None:
                continue
            sub, fwd, up, eq = fit
            best = max(eq, key=lambda x: poses.get(x, 0))
            if poses.get(best, 0):
                sub, fwd, up = best
            for i in range(1, by + 1):
                c = copy.deepcopy(e)
                c.find("SubtypeName").text = sub
                o = c.find("BlockOrientation")
                if o is None:
                    o = ET.SubElement(c, "BlockOrientation")
                o.set("Forward", fwd)
                o.set("Up", up)
                _shift_vec(c.find("Min"), k, i * sign)
                eid = c.find("EntityId")
                if eid is not None:
                    eid.text = new_id()
                copies.append(c)
                fitted += 1
    cb = main.find("CubeBlocks")
    for c in copies:
        cb.append(c)
    for v in main.iter("Vector3I"):                       # group cells
        cell = [int(v.findtext(a) or 0) for a in "XYZ"]
        if (cell[k] - t) * sign > 0:
            v.find("XYZ"[k]).text = str(cell[k] + by * sign)
    for tag in ("ConveyorLines", "OxygenRooms", "Skeleton", "XMirroxPlane", "YMirroxPlane", "ZMirroxPlane"):
        x = main.find(tag)
        if x is not None:
            main.remove(x)
    # sub-grids and docked craft attached forward of the cut move with it (their world positions)
    g = model.main
    Rw = np.asarray(g.R, float)
    step = Rw @ (np.eye(3)[k] * by * sign * g.size)      # the shift in the first grid's frame
    base = grids[0].find("PositionAndOrientation")
    _f, _u = base.find("Forward"), base.find("Up")
    fwd0 = np.array([float(_f.get(a)) for a in "xyz"])
    up0 = np.array([float(_u.get(a)) for a in "xyz"])
    fwd0, up0 = fwd0 / np.linalg.norm(fwd0), up0 / np.linalg.norm(up0)
    R0w = np.column_stack([np.cross(fwd0, up0), up0, -fwd0])
    step_w = R0w @ step
    from .analyze.modules import subtree, world
    shifted = 0
    for root_g in model.grids:
        if root_g is g:
            continue
        top = root_g
        while top.parent is not None:
            top = top.parent
        if root_g.parent is not None and root_g.parent is not g:
            continue                                      # moves with its parent's tree
        if root_g.parent is g:
            if not ahead(root_g.joint):
                continue                                  # its mount stays: so does it
        else:
            pts = [Rw.T @ (world(b) - np.asarray(g.pos, float)) / g.size for b in root_g.blocks]
            if not pts or not forward(tuple(int(round(v)) for v in np.mean(pts, 0))):
                continue
        for sg in subtree(root_g):
            p = grids[sg.index].find("PositionAndOrientation/Position")
            v = np.array([float(p.get(a)) for a in "xyz"]) + step_w
            for a, x in zip("xyz", v):
                p.set(a, repr(float(x)))
            shifted += 1
    holder = root.find(".//ShipBlueprint")
    if holder is not None and holder.find("Id") is not None:
        i = holder.find("Id")
        sub = i.get("Subtype") or i.findtext("SubtypeId") or model.name
        label = "%s (stretched +%d)" % (sub, by)
        if i.get("Subtype") is not None:
            i.set("Subtype", label)
        elif i.find("SubtypeId") is not None:
            i.find("SubtypeId").text = label
    tree.write(out, encoding="utf-8", xml_declaration=True)
    note = ("stretched +%d cells at station %d (%.0f %% from the bow): %d blocks copied (%d of them armour fitted to the "
            "hull's profile), %d moved forward, %d grids moved; the slice crosses %d room cells, %d blocks left out of "
            "the copies (where only one kind of air meets them)" % (
                by, t, 100 * pick["fraction"], len(copies), fitted, moved, shifted, pick["room"], pick["holes"]))
    return out, note
