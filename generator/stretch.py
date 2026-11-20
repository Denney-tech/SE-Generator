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

Moulded (spec "moulded": true; the owner, 2026-10-02: a zone moulded into the hull, not bolted on): the cut may
part rooms, and what it breaks is repaired instead of refused, as a builder lengthening a ship by hand would:
  - a run of left-out cells (a machine, a bed, a desk in the slice) that touches one kind of air at most stays
    empty in the copies, as above: the room it opens onto gains floor;
  - a run that would join two (a room and the hull's outside, two rooms, a room and dead space) is walled in the
    copies instead: armour cubes, coloured like the nearest armour in the slice (FILL_SEALS), so every room stays
    sealed as it was;
  - every conveyor connection the cut crosses (a port in the slice facing one in the slice ahead) is bridged
    through the copies with conveyor blocks (BRIDGE: large or small ports), unless the copies carry it already;
  - cuts a block straddles are skipped (its other end would leave a gap outside the copies);
  - the hull's runs are carried through (the IIIc's flanges, carried forward with the hull): on the hull's outside,
    where a run of identical single-cell blocks (walls, armour) ends at the cut in an end piece, the copies continue
    the run and the end piece moves to the copies' far end, so the run (a flange, its walls and plating) lengthens
    instead of its end being repeated. Sun blocks then have a frame to continue their rows on.
The variant check then holds the result to the same terms: rooms sealed as before, the walk and the networks whole.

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

# what a stretch copies: structure, never systems (thrusters, power, machines: the owner, 2026-10-02: a stretch
# mustn't change the thrust-to-weight ratio by itself; re-sizing systems is a target of its own)
STRUCTURE = {"light armour", "heavy armour", "armour panels", "conveyors", "windows", "interior lights and inset decor"}
TILES = {"walls and pillars", "floors and structural", "catwalks", "railings and trim", "corridors and passages",
         "passages", "windows", "trusses, pipes and beams"}
TRIES = 6                            # candidate cuts built and checked before giving up
SPAN = 0.95                          # a mesh spanning this share of its cell along forward tiles along it
NEVER_COPY = {"MotorStator", "MotorAdvancedStator", "ExtendedPistonBase", "PistonBase", "MotorSuspension",
              "ShipConnector", "MergeBlock", "LandingGear", "MotorRotor", "MotorAdvancedRotor", "PistonTop"}


def _axis(fr, axis=None):
    """(k, sign): the way the hull grows: an axis of the main grid given ("x+", "z-" ...), else its forward axis."""
    if axis:
        a = str(axis).strip().lower()
        if len(a) != 2 or a[0] not in "xyz" or a[1] not in "+-":
            raise ValueError("a stretch's axis is x, y or z and + or - (got %r)" % axis)
        return "xyz".index(a[0]), 1 if a[1] == "+" else -1
    v = np.array(DIRS[fr["forward"]])
    k = int(np.argmax(np.abs(v)))
    return k, int(v[k])


MECHANICAL = ("Piston", "Motor", "Stator", "Hinge", "Suspension", "Rotor", "Wheel")


def _mechanical(b):
    """A mechanical base (a piston, a rotor, a hinge): a grid hangs off it, so it isn't moved aside for a moulded cut."""
    return any(m in (b.type or "") or m in (b.subtype or "") for m in MECHANICAL)


def _overlaps(path, index=None):
    """Cells of the main grid that two blocks claim in a written blueprint: a stretch that made them failed."""
    m = Model("file:" + path)
    g = m.main if index is None else m.grids[index]
    seen, twice = set(), set()
    for b in g.blocks:
        for c in b.cells():
            if c in seen:
                twice.add(c)
            seen.add(c)
    return sorted(twice)


def _subgrid_clashes(path):
    """Blocks of the other grids (what pistons, rotors and hinges carry, docked craft) whose cells, in the main grid's
    frame, fall in a cell a main-grid block fills: a count. A stretch that raises it put a wall or a moved-aside block
    where a carried grid stands (compared with its source, so a design's own close fits don't count)."""
    from .analyze.modules import world
    m = Model("file:" + path)
    g = m.main
    R, pos = np.asarray(g.R, float), np.asarray(g.pos, float)
    n = 0
    for sg in m.grids:
        if sg is g:
            continue
        for b in sg.blocks:
            c = R.T @ (world(b) - pos) / g.size
            if tuple(int(round(v)) for v in c) in g.occ:
                n += 1
    return n


def _filler(b):
    """A plain armour cube with solid blocks on all six sides (no room air, no outside, no dead space beside it): the
    hull's filler, which a stretch's void interior leaves out of its copies."""
    if b.subtype not in PLAIN or len(b.cells()) != 1:
        return False
    c = b.cells()[0]
    for d in NEIGH:
        n = b.grid.occ.get((c[0] + d[0], c[1] + d[1], c[2] + d[2]))
        if n is None or not air._solid(n):
            return False
    return True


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


def _structure(b):
    """Structure a stretch may copy (STRUCTURE, TILES): never a system."""
    return b.lib.get("family") in STRUCTURE or b.lib.get("family") in TILES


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


def candidates(model, fr, airres=None, why=None, purpose="room", axis=None):
    """The cuts, best first; why (a dict), when given, gets each refused slice's reason. purpose: "room" (a cut
    through room air: the rooms grow) or "bay" (a cut through machinery: the copy leaves enclosed dead space, as the
    III branch grew its bay for batteries, tanks and reactors)."""
    g = model.main
    k, sign = _axis(fr, axis)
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
            if (twin or (thin and _tiles(b, k))) and b.type not in NEVER_COPY and _structure(b):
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
        # dead space the copy gains: the slice's own (enclosed, not a room, empty) and the left-out blocks' cells
        # that touch only dead space
        bay = sum(1 for c in airres["env"]["enclosed"] if c[k] == t and c not in room_cells)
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
            if sides <= {("dead",)}:                    # a ported block's cells carry the line's bridge instead
                bay += sum(1 for c in run if not (g.occ[c].d and g.occ[c].d.get("conveyor_ports")))
            if len(sides) > 1:
                bad += 1
                blocks = sorted({g.occ[c].subtype or g.occ[c].type for c in run})
                issues.append("left-out blocks part %s: %s" % (" and ".join(sorted("-".join(map(str, x)) for x in sides)),
                                                               ", ".join(blocks[:6])))
        room = sum(1 for c in room_cells if c[k] == t)
        if purpose == "room" and room == 0:
            if why is not None:
                why[t] = "no room air in the slice"
            continue                                     # stretching where no room is gains nothing
        if purpose == "bay" and bay == 0:
            if why is not None:
                why[t] = "no machinery or dead space in the slice"
            continue
        if why is not None and issues:
            why[t] = "; ".join(issues)
        strict = not issues
        gain = room if purpose == "room" else bay
        score = (1000 if strict else 0) + gain - 2 * len(holes) - 0.25 * len(synth) - 3 * len(strad) - 3 * len(ported) \
            - 5 * bad - 0.5 * abs(t - mid)
        out.append({"station": t, "score": round(score, 2), "room": room, "bay": bay, "copies": len(copies),
                    "holes": len(holes),
                    "fitted": len(synth), "strict": strict, "straddlers": len(strad), "issues": issues,
                    "fixed": sorted({b.subtype or b.type for b in strad if _mechanical(b)}),
                    "fraction": _fraction(t, lo_t, hi_t, sign)})
    out.sort(key=lambda x: -x["score"])
    return out


def _ranked(model, fr, moulded, purpose="room", axis=None):
    """The cuts make() chooses from, best first: a moulded stretch drops straddled cuts and doesn't count what it
    repairs against a cut."""
    cands = candidates(model, fr, purpose=purpose, axis=axis)
    if moulded:                                          # a straddler is moved aside whole (_write), its gaps moulded;
        for c in cands:                                  # a mechanical base with what it carries (checked after)                                  # what moulding repairs doesn't count against a cut
            # (a block crossing the cut, moved aside, is a last resort: a cut no block crosses first, as before)
            c["score"] = c[purpose] - 0.5 * abs(c["fraction"] - 0.5) * 20 - 0.25 * c["holes"] - 3 * c["straddlers"]
        cands.sort(key=lambda c: -c["score"])
    return cands


def cuts(src, moulded=False, purpose="room", axis=None):
    """The stations a stretch of src may cut at (the viewer's choice of AT; purpose bay: the machinery bay's):
    {"best": station auto picks, "cuts": [{station, fraction (bow 0 to stern 1), room (room cells in the slice), bay
    (dead space a copy gains), strict, issues}] from the bow}."""
    from . import design as design_mod
    from .paths import BUILD
    name = convert.work_name(src)
    path = design_mod.source_blueprint(src, os.path.join(BUILD, "designs", name, "source"))
    model = Model("file:" + path)
    cands = _ranked(model, frame.analyse(model), moulded, purpose, axis)
    keep = ("station", "fraction", "room", "bay", "strict", "issues")
    return {"best": cands[0]["station"] if cands else None,
            "cuts": sorted(({k: c[k] for k in keep} for c in cands), key=lambda c: c["fraction"])}


def _min(e):
    """A block element's <Min>: the game leaves it out at (0, 0, 0), so it's made there when missing."""
    m = e.find("Min")
    if m is None:
        m = ET.Element("Min", {"x": "0", "y": "0", "z": "0"})
        sub = e.find("SubtypeName")
        e.insert(list(e).index(sub) + 1 if sub is not None else 0, m)
    return m


def _shift_vec(e, k, by):
    v = [int(round(float(e.get(a, 0)))) for a in "xyz"]
    v[k] += by
    for a, x in zip("xyz", v):
        e.set(a, str(x))


BRIDGE = {False: ("Conveyor", "LargeBlockConveyor"), True: ("ConveyorConnector", "ConveyorTubeSmall")}


def make(src, spec, out_root=None, info=None):
    """The stretched blueprint for a source: (path, note). spec: {"at": "auto" | 0..1 (bow to stern) | station,
    "by": cells (1 to 20), "moulded": repair what the cut breaks (the docstring), "axis": the way the hull grows
    ("x+", "y-" ...: an axis of the main grid and its sign; default its forward axis, the length), "mirror": "both"
    (a cut on the design's mirrored axis made on the other side too, growing the other way, so the hull grows alike
    on both sides and its mirror plane stays put: the default there) or "one"}. The owner, 2026-10-04: the stretch
    vector and the cut plane chosen by hand, and whether the cut honours mirroring.
    info: a dict given is filled with the cuts made, "cuts": [(station, cells, axis index, sign)], so a request of
    several stretches can say where an earlier one's stations went (reproduce._build)."""
    out, note, t = _make_one(src, spec, out_root)
    note = _axis_words(note, spec)
    k0, sign0 = _axis(frame.analyse(Model("file:" + out)), spec.get("axis"))
    if info is not None:
        info["cuts"] = [(t, int(spec.get("by", 1)), k0, sign0)]
    mir = _mirrored_axis(src, spec)
    if mir is None:
        return out, note
    k, sign, plane = mir
    t2 = int(round(2 * plane - t))                        # the cut between t and t+sign mirrors to t2 and t2-sign
    spec2 = {kk: v for kk, v in spec.items() if kk not in ("zone", "rooms", "enclose", "walls", "widen", "fit")}
    spec2.update(at=str(t2), axis="xyz"[k] + ("-" if sign > 0 else "+"), mirror="one")
    out2, note2, _t = _make_one("file:" + out, spec2, out_root, exact=True)
    note2 = _axis_words(note2, spec2)                     # (its side files carried from the first: _make_one)
    if info is not None:
        info["cuts"].append((t2, int(spec.get("by", 1)), k, -sign))
    return out2, note + "; mirrored across the %s plane at %s: %s" % ("xyz"[k], plane, note2)


def _prev_bp(src):
    """The blueprint file a source reads (its side files beside it), else None."""
    from . import blueprint
    try:
        return blueprint.find(src).split("#")[0]
    except (OSError, ValueError, KeyError, StopIteration):
        return None


def _prev_comps(src):
    """The zoned compartments a source carries (grow.json beside it: an earlier stretch's or growth's), else []."""
    import json
    p = _prev_bp(src)
    try:
        return json.load(open(os.path.join(os.path.dirname(p), "grow.json"), encoding="utf-8")).get("compartments") or []
    except (OSError, ValueError, TypeError):
        return []


def _merge_side(first, second, t, by, k, sign):
    """The first cut's stretch.json (its floor's fill cells, the lines to rejoin) carried into the second's, its cells
    moved where the second cut moved them (forward of t along sign: by cells on): both are rejoined at build."""
    import json
    if not first or os.path.abspath(os.path.dirname(first)) == os.path.abspath(os.path.dirname(second)):
        return
    f1 = os.path.join(os.path.dirname(first), "stretch.json")
    f2 = os.path.join(os.path.dirname(second), "stretch.json")
    try:
        one = json.load(open(f1, encoding="utf-8"))
    except (OSError, ValueError):
        return
    try:
        two = json.load(open(f2, encoding="utf-8"))
    except (OSError, ValueError):
        two = {"fill": [], "rejoin": []}

    def moved(c):
        c = [int(v) for v in c]
        if (c[k] - t) * sign > 0:
            c[k] += by * sign
        return c
    two["fill"] = (two.get("fill") or []) + [moved(c) for c in one.get("fill") or []]
    two["rejoin"] = (two.get("rejoin") or []) + [[moved(a), moved(b)] for a, b in one.get("rejoin") or []]
    json.dump(two, open(f2, "w", encoding="utf-8"), indent=1)


def _axis_words(note, spec):
    """A note's words for a stretch along a given axis: where along it, not "from the bow"; "moved on", not forward."""
    import re
    if not spec.get("axis"):
        return note
    a = spec["axis"]
    note = re.sub(r" \(\d+ % from the bow\)", " (along %s)" % a, note)
    return note.replace("moved forward", "moved on along %s" % a)


def _mirrored_axis(src, spec):
    """(k, sign, plane) when spec's axis is one the design mirrors across and the cut honours it (mirror "both", the
    default on a mirrored axis), else None. The plane: the owner's saved one (corrections "mirror"), else the frame's
    (the left-right plane, or the frame's mirror on that axis); mirrored: the owner's on/off, else the left-right axis."""
    if not spec.get("axis") or spec.get("mirror") == "one":
        return None
    from . import corrections, design as design_mod
    from .paths import BUILD
    model = Model("file:" + design_mod.source_blueprint(src, os.path.join(BUILD, "designs", convert.work_name(src), "source")))
    fr = frame.analyse(model)
    k, sign = _axis(fr, spec.get("axis"))
    name = "xyz"[k]
    own = next((r["value"] for r in corrections.load(src) if r.get("kind") == "mirror" and r.get("subject") == name
                and isinstance(r.get("value"), dict)), None)
    if own is not None:
        on, plane = bool(own.get("on", True)), own.get("plane")
    else:
        on = name == fr["left_right_axis"]
        plane = ((fr.get("mirror") or {}).get("axes") or {}).get(name, {}).get("plane")
    if spec.get("mirror") == "both" and not on:
        raise ValueError("mirror=both: the design doesn't mirror across %s (its mirroring: the Mirror panel, or "
                         "--mirror)" % name)
    if not on or plane is None:
        return None
    return k, sign, float(plane)


def _make_one(src, spec, out_root=None, exact=False):
    """One cut (make()): (path, note, station). exact: the station asked for or nothing (a mirrored cut)."""
    from . import design as design_mod
    from .paths import BUILD
    at, by = spec.get("at", "auto"), int(spec.get("by", 1))
    moulded = bool(spec.get("moulded"))
    purpose = "bay" if at == "bay" else "room"           # bay: the best cut through machinery (dead space gained)
    if purpose == "bay":
        at = "auto"
    if not 1 <= by <= 20:
        raise ValueError("a stretch is 1 to 20 cells (got %d)" % by)
    name = convert.work_name(src)
    work = os.path.join(out_root or os.path.join(BUILD, "designs"), name)
    path = design_mod.source_blueprint(src, os.path.join(work, "source"))
    model = Model("file:" + path)
    fr = frame.analyse(model)
    k, sign = _axis(fr, spec.get("axis"))
    cands = _ranked(model, fr, moulded, purpose, spec.get("axis"))
    if not cands:
        raise ValueError("%s has no slice with %s to stretch" % (
            model.name, "room air" if purpose == "room" else "machinery or dead space"))
    if at != "auto":
        # a share of the length from the bow ("0.5", "50%"), or a station (a whole number of cells): the nearest
        # cuts first, the better ones breaking ties
        a = str(at).strip()
        if a.endswith("%") or "." in a:
            f = float(a.rstrip("%")) / (100.0 if a.endswith("%") else 1.0)
            cands.sort(key=lambda c: (round(abs(c["fraction"] - f), 2), -c["score"]))
        else:
            cands.sort(key=lambda c: (abs(c["station"] - int(a)), -c["score"]))
            if exact:                                    # (a mirrored cut: that station or none)
                cands = [c for c in cands if c["station"] == int(a)]
                if not cands:
                    raise ValueError("the mirrored cut at station %s along %s isn't one the hull takes (its slice "
                                     "has no room air, or a block crosses it)" % (a, "xyz"[k]))
    zones = spec.get("zone") or []
    walled = _walled(spec)
    across = _across(spec)
    if zones:
        _split(zones, walled, by, across)                # (a ValueError: too short for its zones and bulkheads)
    from . import verify
    tried = []
    base_clash = None
    from . import trace
    floor = spec.get("floor") or ("fill" if moulded else "copy")
    # runs ending at the cut from ahead (an aft cut's flange): "carry" continues them through the new section,
    # "profile" repeats the cut face's armour instead (the hull's section: the owner likes that look on the III's
    # aft); "auto" carries them when the build adds sun blocks, whose rows lie on those runs (spec "sun": the owner,
    # 2026-10-03: "I would expect the flange to stretch ... as a styling detection with the solar panels")
    runs = spec.get("runs") or "auto"
    if runs not in ("auto", "carry", "profile"):
        raise ValueError("runs is auto, carry or profile (got %r)" % runs)
    ahead_runs = runs == "carry" or (runs == "auto" and bool(spec.get("sun")))
    # a stretch's folder names its station and length; the settings that change what's written (a zone, the floor,
    # the runs, enclosed rooms, sun rows) add a short tag, so two such stretches don't overwrite each other's builds
    import hashlib
    import json as _json
    extra = {k: spec[k] for k in ("zone", "floor", "runs", "rooms", "enclose", "sun", "walls", "axis", "mirror", "level")
             if spec.get(k)}
    # the new section's interior (the owner, 2026-11-17: "the stretch filled the interior with armor block that it
    # could have left as a void"): "void" (moulded's default) leaves the filler armour out of the copies, and walls
    # only the cells of a parted run that face a room or the outside, so the rest is dead space machinery and
    # conveyors can use; "fill" repeats it as before
    # (side rooms are made of the same interior beside the corridor: with walled zones walled "side", the interior
    # is theirs, filled as before, unless the spec says void)
    side_rooms = bool(_walled(spec)) and not _across(spec)
    interior = spec.get("interior") or ("fill" if side_rooms else "void")
    if interior not in ("void", "fill", "open"):
        raise ValueError("a stretch's interior is void, fill or open (got %r)" % interior)
    if interior == "open" and (not zones or side_rooms):
        raise ValueError("interior open opens the new section's interior into its zones: it needs zones, and walled "
                         "zones walled across (walls=across), not side rooms")
    void = moulded and interior in ("void", "open")
    if spec.get("interior"):
        extra["interior"] = interior
    if spec.get("widen") is not None and int(spec["widen"]) != 1:
        extra["widen"] = int(spec["widen"])
    tag = "-" + hashlib.sha1(_json.dumps(extra, sort_keys=True).encode()).hexdigest()[:6] if extra else ""
    for pick in cands[:TRIES]:
        trace.t(1, "stretch", "cut at station %d, %d cells%s", pick["station"], by, " (moulded)" if moulded else "")
        out, note = _write(model, path, work, pick, by, k, sign, moulded, floor=floor, ahead_runs=ahead_runs, tag=tag,
                           void=void)
        clash = _overlaps(out)
        if clash:                                        # (a block moved aside onto another, a wall in a block)
            tried.append("station %d: %d cells claimed twice (%s)" % (pick["station"], len(clash), clash[:3]))
            continue
        if pick.get("fixed"):                            # a piston or rotor moved aside: what it carries mustn't meet a
            if base_clash is None:                       # wall or block that wasn't there
                base_clash = _subgrid_clashes(path)
            got = _subgrid_clashes(out)
            if got > base_clash:
                tried.append("station %d: %d blocks of a carried grid meet the hull (moved aside with %s)" % (
                    pick["station"], got - base_clash, ", ".join(pick["fixed"])))
                continue
        # filled floors part conveyor lines on purpose: the build rejoins them (adjust._rejoin)
        nets = floor != "fill"                           # (the filled floor's parted lines, a moved-aside block's
                                                         # joints: rejoined at build, checked there)
        ok, lines = verify.variant_check(out, path, grow=True, networks=nets)
        if not ok and moulded:                             # a shaped wall may leak where a cube sealed: cubes then
            out2, note2 = _write(model, path, work, pick, by, k, sign, moulded, floor=floor, shaped=False, void=void,
                                 ahead_runs=ahead_runs, tag=tag)
            ok2, lines2 = verify.variant_check(out2, path, grow=True, networks=nets)
            if ok2:
                out, note, ok, lines = out2, note2 + "; walled with cubes (shaped walls didn't seal here)", ok2, lines2
        if ok and interior == "open":                    # the zones out to the hull's skin (_open_interior)
            n_open = _open_interior(out, pick["station"], by, k, sign)
            ok, lines = verify.variant_check(out, path, grow=True, networks=nets)
            if not ok:
                tried.append("station %d opened: %s" % (pick["station"], "; ".join(
                    l.strip() for l in lines if "(source" in l)))
                continue
            note += "; its interior opened into the rooms on the walk's level (%d cells, the skin kept)" % n_open
        if ok:
            if not pick["strict"]:
                note += "; a relaxed cut (%s), checked: rooms sealed, walk and networks whole" % "; ".join(pick["issues"])
            _merge_side(_prev_bp(src), out, pick["station"], by, k, sign)   # an earlier stretch's floor lines
            note += _zone(out, pick["station"], by, k, sign, zones, walled, across, _prev_comps(src))
            if spec.get("level") == "walk":              # (opt-in: it can wall a block off from its user)
                note += _level_zones(out, k)
            if spec.get("zone") and spec.get("rooms") == "enclosed":
                n_rooms, n_note = _enclose(out, path, k, model.main.large, spec.get("enclose"),
                                           "across" if across else "side", int(spec.get("widen", 1)))
                note += n_note
                ok, lines = verify.variant_check(out, path, grow=True, networks=nets, rooms_added=n_rooms)
                if not ok:
                    tried.append("station %d enclosed: %s" % (pick["station"], "; ".join(
                        l.strip() for l in lines if "(source" in l)))
                    continue
            note += _carry_marks(src, out, pick["station"], by, k, sign, model.main.index)
            return out, note, pick["station"]
        tried.append("station %d: %s" % (pick["station"], "; ".join(l.strip() for l in lines if "(source" in l)))
    raise ValueError("no cut of %s stretches cleanly: the %d best were built and each changed what a stretch must "
                     "keep (%s)" % (model.name, len(tried), " | ".join(tried)))


def _carry_marks(src, out, t, by, k, sign, main_index):
    """The source's marks carried through the stretch (the plan's "marks surviving a stretch"): the zones painted on it
    and its hand-placed blocks (edit.zones_of, edit.manual_of: a build mode generation, or a build from one), written
    beside the stretched blueprint (zones.json, manual.json) so the build from it keeps them as it keeps them from any
    painted parent (reproduce._carry_sidecars). On the main grid what lies forward of the cut moves on with it (a
    zone's cells one by one; a hand-placed block by its min cell); the other grids move whole, their own cells
    unchanged. Without marks the files are removed (a stretch of an unpainted source in the same folder). A note's
    tail."""
    import json
    from . import blueprint, edit
    d = os.path.dirname(out)
    try:
        parent = blueprint.find(src).split("#")[0]
    except (OSError, ValueError, StopIteration):
        parent = None
    zones = edit.zones_of(parent) if parent else []
    manual = edit.manual_of(parent) if parent else []

    def moved(c):
        c = [int(v) for v in c]
        if (c[k] - t) * sign > 0:
            c[k] += by * sign
        return c
    shifted = 0
    for z in zones:
        if int(z.get("grid", 0)) == main_index:
            new = [moved(c) for c in z.get("cells") or []]
            shifted += sum(1 for a, b in zip(z.get("cells") or [], new) if list(a) != b)
            z["cells"] = new
    for m_ in manual:
        if int(m_.get("grid", 0)) == main_index:
            new = moved(m_["min"])
            shifted += list(m_["min"]) != new
            m_["min"] = new
    for name, key, val in (("zones.json", "zones", zones), ("manual.json", "manual", manual)):
        f = os.path.join(d, name)
        if val:
            json.dump({key: val, "from": src}, open(f, "w", encoding="utf-8"), indent=1)
        elif os.path.exists(f):
            os.remove(f)
    if not zones and not manual:
        return ""
    return "; its marks carried through (%d painted zone%s, %d hand-placed block%s; %d moved on with the cut)" % (
        len(zones), "" if len(zones) == 1 else "s", len(manual), "" if len(manual) == 1 else "s", shifted)


def _lived(rooms, walk):
    """The rooms people walk (some walk cell in them): sealed air nobody can reach, a stretch's void interior, is dead
    space."""
    return [r for r in rooms if any(c in walk for c in r)] if walk else list(rooms)


def _walled(spec):
    """The zones a stretch walls in: rooms "enclosed" walls them all, or only those named (spec "enclose")."""
    zones = spec.get("zone") or []
    if not zones or spec.get("rooms") != "enclosed":
        return set()
    return set(spec.get("enclose") or zones)


def _across(spec):
    """How a walled zone is walled (spec "walls"): "side" (the default; the owner, 2026-11-17) a room beside the
    corridor, made of the section's own interior armour, the corridor's edge its wall and door, so the walk runs on
    past it; "across" bulkheads across the whole section, a door each end (a room the walk passes through)."""
    w = spec.get("walls") or "side"
    if w not in ("side", "across"):
        raise ValueError("walls is side or across (got %r)" % w)
    return w == "across"


def _bulkheads(zones, walled, across=True):
    """The bulkhead stations each zone takes (_split): walled across, one at each end facing open air (a side room
    takes none: the corridor runs on beside it)."""
    out = []
    for j, z in enumerate(zones):
        if z not in walled or not across:
            out.append(0)
            continue
        out.append((0 if j > 0 and zones[j - 1] in walled else 1) + 1)
    return out


# stations of floor a zone takes at least (else 1): production layout B's 4 rows, a mess hall a table with free sides
ZONE_MIN = {"captain cabin": 2, "officer cabin": 2, "cryo room": 2, "production": 4, "quarters": 2, "mess hall": 3}


def min_cells(spec):
    """The shortest moulded stretch its zones fit (a station of floor each, and a walled zone's bulkheads): 0
    without zones. Stretch-to-fit (reproduce._build_fit) starts there."""
    zones = spec.get("zone") or []
    return sum(ZONE_MIN.get(z, 1) for z in zones) + sum(_bulkheads(zones, _walled(spec), _across(spec))) if zones else 0


def _split(zones, walled, by, across=True):
    """The new section's stations for each zone, bow to stern: [[station index 0..by-1, ...] a zone]. A walled zone
    takes a bulkhead station at each end that faces open air (the ship either side of the section, an open zone;
    between two walled zones the first one's bulkhead serves both, as _enclose walls them), its own floor between;
    the stations left are shared between the zones as evenly as they go, the earlier zones taking the odd ones.
    ValueError when the section is shorter than the zones and their bulkheads need (each zone a station of floor):
    a zone two stations deep walled in at both ends has no floor left (the III's 5-cell corridor)."""
    n = len(zones)
    walls = _bulkheads(zones, walled, across)
    base = [ZONE_MIN.get(z, 1) for z in zones]
    need = sum(base) + sum(walls)
    if by < need:
        raise ValueError("a stretch of %d cells is too short for its zones (%s): %s walled in, each takes a bulkhead "
                         "station at each end facing open air besides a station of floor, so it needs %d cells or "
                         "more" % (by, ", ".join(zones), ", ".join(z for z in zones if z in walled), need))
    free = by - sum(walls) - sum(base)                   # beyond each zone's least floor: shared as evenly as it goes
    floor = [base[j] + free // n + (1 if j < free % n else 0) for j in range(n)]
    out, i = [], 0
    for j in range(n):
        w = walls[j] + floor[j]
        out.append(list(range(i, i + w)))
        i += w
    return out


def _zone(out, t, by, k, sign, zones, walled=(), across=True, prev=()):
    """The new section's room space zoned (spec "zone": [galley, farm ...]): grow.json beside the stretched blueprint,
    one requested compartment a zone, the copied stations split between them bow to stern, so furnishing puts each
    zone's pieces there first (stages/furnish.py), as in a grown compartment. prev: the source's own compartments (an
    earlier stretch's zones, a growth's), carried with their cells beyond the cut moved on and marked "carried" (this
    stretch's walls and levelling leave them be). Without either the file is removed (a rebuild of the same stretch
    without them). A note's tail."""
    import json
    f = os.path.join(os.path.dirname(out), "grow.json")
    kept = []
    for c0 in prev or ():
        c1 = dict(c0, carried=True, cells=[[int(v) for v in c] for c in c0.get("cells") or ()])
        for c in c1["cells"]:
            if (c[k] - t) * sign > 0:
                c[k] += by * sign
        kept.append(c1)
    if not zones:
        if kept:
            json.dump({"compartments": kept}, open(f, "w", encoding="utf-8"), indent=1)
        elif os.path.exists(f):
            os.remove(f)
        return ""
    m = Model("file:" + out)
    rooms = air.analyse(m)["rooms"]
    stations = [t + sign * i for i in range(1, by + 1)]
    comps = []
    for j, (z, idx) in enumerate(zip(zones, _split(zones, set(walled), by, across))):
        mine = {stations[i] for i in idx}
        cells = sorted({c for r in rooms for c in r if c[k] in mine})
        if cells:
            comps.append({"use": "requested", "zone": z, "suggested": False, "side": "moulded", "door": None,
                          "cells": [list(c) for c in cells]})
    json.dump({"compartments": kept + comps}, open(f, "w", encoding="utf-8"), indent=1)
    return "; the new section zoned: %s" % ", ".join("%s (%d room cells)" % (c["zone"], len(c["cells"])) for c in comps)


def _level_zones(out, k):
    """Living zones on the walk's level (the owner, 2026-11-18: the IV's quarters, galley and mess hall; the III's
    rooms are one cell tall on their deck; opt-in, spec "level": "walk", since a floored cell can cut a block off
    from where it's used: the III's office at station 4): in a zone a stretch cut through a two-level space (the III's engineering
    section: the hall's walkway a catwalk over the deck below), the cells below the walk's level in its stations
    become floor (the design's floor block), the zone the cells at and above it. Tall zones (decks.TALL: the
    production room) keep their height. A note's tail."""
    import json
    from .analyze import walk as walk_mod
    from .analyze.shell import ship_axes
    from .decks import TALL
    gpath = os.path.join(os.path.dirname(out), "grow.json")
    if not os.path.exists(gpath):
        return ""
    info = json.load(open(gpath, encoding="utf-8"))
    comps = [c for c in info.get("compartments") or [] if c.get("side") == "moulded" and c.get("zone") not in TALL
             and not c.get("carried")]                    # (an earlier stretch's zones: levelled there)
    if not comps:
        return ""
    m = Model("file:" + out)
    fr = frame.analyse(m)
    u = np.array([int(x) for x in ship_axes(fr)[1]])
    walk = [tuple(int(v) for v in c) for c in (walk_mod.analyse(m, fr, air.analyse(m)).get("_cells") or ())]
    tmpl = _floor_template(m)
    if tmpl is None:
        return ""
    tree = ET.parse(out)
    main = list(tree.getroot().iter("CubeGrid"))[m.main.index]
    cb = main.find("CubeBlocks")
    elem = {id(b): e for b, e in zip(m.main.blocks, list(cb))}
    used = {e.text for e in tree.getroot().iter("EntityId") if e.text}
    rng = random.Random(len(used) + 17)
    filled = 0
    for comp in comps:
        cells = [tuple(int(v) for v in c) for c in comp["cells"]]
        st = {c[k] for c in cells}
        levels = collections.Counter(int(np.dot(c, u)) for c in walk if c[k] in st)
        if not levels:
            continue
        L = max(l_ for l_, n_ in levels.items() if n_ >= 2) if any(n_ >= 2 for n_ in levels.values()) else             levels.most_common(1)[0][0]                   # (the highest walk there: the crew deck's walkway)
        keep = []
        for c in cells:
            if int(np.dot(c, u)) >= L:
                keep.append(c)
                continue
            if c in m.main.occ:
                continue
            e = copy.deepcopy(elem[id(tmpl)])
            mn = _min(e)
            for a_, v in zip("xyz", c):
                mn.set(a_, str(int(v)))
            eid = e.find("EntityId")
            if eid is not None:
                while True:
                    x = str(rng.randrange(72057594037927936, 144115188075855872))
                    if x not in used:
                        used.add(x)
                        eid.text = x
                        break
            cb.append(e)
            filled += 1
        comp["cells"] = [list(c) for c in keep]
    if not filled:
        return ""
    tree.write(out, encoding="utf-8", xml_declaration=True)
    json.dump(info, open(gpath, "w", encoding="utf-8"), indent=1)
    return "; its living zones on the walk's level (%d cells below it made floor)" % filled


STRUCTURAL = {"light armour", "heavy armour", "armour panels", "floors and structural"}


def _floor_template(model):
    """The block the design's floors are (FLOOR mode "fill"): the most common structural block under its rooms' air
    (armour, panels, floor pieces; never a conveyor or a machine), else its most common light armour cube."""
    g = model.main
    rooms = air.analyse(model)["rooms"]
    rc = {c for r in rooms for c in r}
    from .analyze.shell import ship_axes
    u = tuple(int(x) for x in ship_axes(frame.analyse(model))[1])
    under = collections.Counter()
    for c in rc:
        x = (c[0] - u[0], c[1] - u[1], c[2] - u[2])
        b = g.occ.get(x)
        if b is not None and x not in rc and b.lib.get("family") in STRUCTURAL and len(b.cells()) == 1:
            under[id(b)] += 1
    by_id = {id(b): b for b in g.blocks}
    if under:
        return by_id[under.most_common(1)[0][0]]
    cubes = [b for b in g.blocks if b.subtype in ("LargeBlockArmorBlock", "SmallBlockArmorBlock")]
    return cubes[0] if cubes else None


DOOR_TYPES = ("AirtightSlideDoor", "Door")


def _enclose(out, src_path, k, large, only=None, mode="across", widen=1):
    """The new section's zones walled in (rooms "enclosed"): every zone cell beside another room's air (the rest of the
    hall) becomes wall, the design's light armour cube, except where the walk crosses: there the design's own upright
    one-cell door (else the game's sliding door), facing across. grow.json marks the zones enclosed, stretch.json
    counts the rooms they make. (rooms made, a note's tail). mode "side": each zone a room beside the corridor
    instead (_side_room), its wall and door in the corridor's edge; ValueError when a zone's section has none.
    widen (side rooms): the hull's notches beside them filled first (_widen), so the rooms are a cell wider."""
    import json
    from .analyze.model import VEC2DIR
    from .analyze.shell import ship_axes
    gpath = os.path.join(os.path.dirname(out), "grow.json")
    info = json.load(open(gpath, encoding="utf-8"))
    comps = [c for c in info.get("compartments") or [] if c.get("side") == "moulded" and not c.get("carried")
             and (not only or c.get("zone") in only)]       # only: the zones to wall (the rest stay open; an earlier
                                                            # stretch's zones walled there)
    if not comps:
        return 0, ""
    widened = _widen(out, comps, k) if mode == "side" and widen else []
    from .analyze import walk as walk_mod
    m = Model("file:" + out)
    airres = air.analyse(m)
    walk = set(tuple(c) for c in (walk_mod.analyse(m, frame.analyse(m), airres).get("_cells") or ()))
    rooms = _lived(airres["rooms"], walk)                 # (sealed air nobody walks, the void interior: no room)
    room_cells = {c for r in rooms for c in r}
    u = tuple(int(x) for x in ship_axes(frame.analyse(m))[1])
    tree = ET.parse(out)
    main = list(tree.getroot().iter("CubeGrid"))[m.main.index]
    cb = main.find("CubeBlocks")
    elems = list(cb)
    # the templates: the design's most-used one-cell upright door, and its light armour cube
    # (the wall: the ship's own interior wall piece when it has one, as build mode's walls.enclose: interior armour
    # is filler; else its light armour cube)
    door_t, cube_t, inner_t = None, None, None
    for b, e in zip(m.main.blocks, elems):
        if door_t is None and b.type in DOOR_TYPES and len(b.cells()) == 1 and b.up == VEC2DIR[u]:
            door_t = e
        if cube_t is None and b.subtype in ("LargeBlockArmorBlock", "SmallBlockArmorBlock"):
            cube_t = e
        if inner_t is None and (b.subtype or "").endswith("InteriorWall") and len(b.cells()) == 1:
            inner_t = e
    cube_t = inner_t if inner_t is not None else cube_t
    used = {e.text for e in tree.getroot().iter("EntityId") if e.text}
    rng = random.Random(len(used))

    def new_id():
        while True:
            x = str(rng.randrange(72057594037927936, 144115188075855872))
            if x not in used:
                used.add(x)
                return x

    def place(tmpl, typ, sub, cell, fwd, up):
        e = copy.deepcopy(tmpl) if tmpl is not None else ET.Element(
            "MyObjectBuilder_CubeBlock", {"{http://www.w3.org/2001/XMLSchema-instance}type": "MyObjectBuilder_" + typ})
        for tag in ("SubtypeName", "Min", "BlockOrientation", "EntityId", "ShowOnHUD", "CustomName"):
            x = e.find(tag)
            if x is not None:
                e.remove(x)
        if tmpl is None:
            ET.SubElement(e, "SubtypeName").text = sub
        else:
            ET.SubElement(e, "SubtypeName").text = tmpl.findtext("SubtypeName") or sub
        ET.SubElement(e, "EntityId").text = new_id()
        ET.SubElement(e, "Min", {a: str(int(v)) for a, v in zip("xyz", cell)})
        ET.SubElement(e, "BlockOrientation", {"Forward": fwd, "Up": up})
        cb.append(e)
    walls = doors = 0
    zone_cells = {}
    for c in comps:
        for x in c["cells"]:
            zone_cells[tuple(x)] = c["zone"]
    elem_of = {id(b): e for b, e in zip(m.main.blocks, elems)}
    PASS = {"catwalks", "railings and trim", "stairs and ramps", "corridors and passages", "passages", "ladders"}

    def clear(c):
        """A pass-through block in a bulkhead's cell taken out (a catwalk, a railing): True; a solid one: False."""
        b = m.main.occ.get(c)
        if b is None:
            return True
        if b.lib.get("family") in PASS and len(b.cells()) == 1:
            e = elem_of.get(id(b))
            if e is not None and e in list(cb):
                cb.remove(e)
            return True
        return False
    order = {c["zone"]: i for i, c in enumerate(comps)}
    sides = []
    if mode == "side":
        rvec = tuple(int(x) for x in ship_axes(frame.analyse(m))[2])
        removed = set()
        for comp in comps:
            stations = sorted({int(x[k]) for x in comp["cells"]})
            got = _side_room(m, stations, k, u, rvec, room_cells, removed, airres.get("space"))
            if got is None:
                raise ValueError("the %s zone has no room beside the corridor (a side room is made of the section's "
                                 "own interior armour beside the walk, the corridor at least 3 cells wide at its "
                                 "floor; walls=across walls the corridor itself, a door each end)" % comp["zone"])
            room, wall_at, sv = got
            for c in room:
                if c not in m.main.occ:
                    continue                              # already empty (the void interior's dead space)
                e = elem_of.get(id(m.main.occ[c]))
                if e is not None and e in list(cb):
                    cb.remove(e)
            mid = (stations[0] + stations[-1]) / 2.0
            door_at = min(wall_at, key=lambda t: (abs(t - mid), t))
            for t, c in sorted(wall_at.items()):
                if not clear(c):
                    raise ValueError("the %s zone's side room: the corridor's edge at %s holds a block"
                                     % (comp["zone"], c))
                if t == door_at:
                    place(door_t, "AirtightSlideDoor", "LargeBlockSlideDoor" if large else "SmallBlockSlideDoor", c,
                          VEC2DIR[sv], VEC2DIR[u])
                    doors += 1
                else:
                    place(cube_t, "CubeBlock", "LargeBlockArmorBlock" if large else "SmallBlockArmorBlock", c,
                          "Forward", "Up")
                    walls += 1
            removed |= room
            comp["cells"] = [list(x) for x in sorted(room)]
            comp["enclosed"] = True
            comp["side_room"] = "starboard" if sv == rvec else "port"
            sides.append("%s %s (%d cells along %d stations)" % (comp["zone"], comp["side_room"], len(room),
                                                                  len(wall_at)))
    for comp in (comps if mode != "side" else ()):
        mine = {tuple(x) for x in comp["cells"]}
        bulk = collections.defaultdict(list)               # (direction, plane) -> the zone's cells on that face
        for c in mine:
            for d in NEIGH:
                n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                if n in room_cells and zone_cells.get(n) != comp["zone"] and n not in mine:
                    if n in zone_cells and order[zone_cells[n]] < order[comp["zone"]]:
                        continue                           # two zones meet: the first one's wall is enough
                    bulk[(d, int(np.dot(c, np.abs(d))))].append(c)
        taken = set()
        for (d, _), cells in sorted(bulk.items()):
            # a door a walk level, where the walk crosses, the most central such cell; the rest wall
            crossing = [c for c in cells if c in walk and (c[0] + d[0], c[1] + d[1], c[2] + d[2]) in walk]
            levels = collections.defaultdict(list)
            for c in crossing:
                levels[int(np.dot(c, u))].append(c)
            centre = np.mean(np.array(cells, float), axis=0)
            door_cells = {min(cs, key=lambda c: float(np.sum((np.array(c, float) - centre) ** 2))) for cs in levels.values()}
            for c in sorted(set(cells)):
                if c in taken or not clear(c):
                    continue
                if c in door_cells:
                    place(door_t, "AirtightSlideDoor", "LargeBlockSlideDoor" if large else "SmallBlockSlideDoor", c,
                          VEC2DIR[tuple(d)], VEC2DIR[u])
                    doors += 1
                else:
                    place(cube_t, "CubeBlock", "LargeBlockArmorBlock" if large else "SmallBlockArmorBlock", c,
                          "Forward", "Up")
                    walls += 1
                taken.add(c)
        comp["cells"] = [list(x) for x in sorted(mine - taken)]
        comp["enclosed"] = True
    tree.write(out, encoding="utf-8", xml_declaration=True)
    json.dump(info, open(gpath, "w", encoding="utf-8"), indent=1)
    side = os.path.join(os.path.dirname(out), "stretch.json")
    sinfo = json.load(open(side, encoding="utf-8")) if os.path.exists(side) else {}
    m2 = Model("file:" + out)
    a2 = air.analyse(m2)
    w2 = set(tuple(c) for c in (walk_mod.analyse(m2, frame.analyse(m2), a2).get("_cells") or ()))
    made = len(_lived(a2["rooms"], w2)) - len(rooms)
    sinfo["rooms_added"] = made
    json.dump(sinfo, open(side, "w", encoding="utf-8"), indent=1)
    if sides:
        return made, "; its zones enclosed beside the corridor: %s; %d wall blocks and %d doors, %d room%s made%s" % (
            ", ".join(sides), walls, doors, made, "" if made == 1 else "s",
            ", the hull widened a cell beside them (%d notch cells filled, both sides)" % len(widened) if widened else "")
    return made, "; its zones enclosed: %d wall blocks and %d doors (one a walk level a bulkhead), %d room%s made" % (
        walls, doors, made, "" if made == 1 else "s")

PLAIN = ("LargeBlockArmorBlock", "LargeHeavyBlockArmorBlock", "SmallBlockArmorBlock", "SmallHeavyBlockArmorBlock")


def _open_interior(out, t, by, k, sign):
    """A stretch's interior "open" (the owner, 2026-11-19: the OFSV IV's mess hall, its desks against the windows; a
    narrow corridor through a filled hull): in each new station the cells beside the walk on its own level, out to
    the hull's skin, opened into the walk's room: a one-cell armour piece or the void interior's dead space, never
    a cell beside the open space outside (the skin), another room's air or any other block, and only where every face
    the opened cells show seals (the fixed point: a cell beside unsealed space or a block that doesn't seal that face
    stays). The blocks taken out of the blueprint; how many cells opened."""
    from .analyze import walk as walk_mod
    from .analyze.shell import ship_axes
    m = Model("file:" + out)
    g = m.main
    fr = frame.analyse(m)
    u, rv = (np.array([int(x) for x in v]) for v in ship_axes(fr)[1:3])
    a = air.analyse(m)
    space = a["space"]
    room_cells = {tuple(c) for r in a["rooms"] for c in r}
    walk = [tuple(int(v) for v in c) for c in (walk_mod.analyse(m, fr, a).get("_cells") or ())]

    def add(c, v):
        return tuple(int(c[i] + v[i]) for i in range(3))

    def outside(c):
        return c not in g.occ and c in space
    opened, own = set(), set()                            # own: the walk's rooms these stations open into
    for i in range(1, by + 1):
        st = t + sign * i
        wl = [c for c in walk if c[k] == st]
        if not wl:
            continue
        fl = min(int(np.dot(c, u)) for c in wl)
        stack, seen = [c for c in wl if int(np.dot(c, u)) == fl], set()
        own |= {a["room_of"][c] for c in stack if c in a["room_of"]}
        while stack:
            c = stack.pop()
            for sv in (rv, -rv):
                n = add(c, sv)
                if n in seen:
                    continue
                seen.add(n)
                b = g.occ.get(n)
                if any(outside(add(n, v)) for v in NEIGH):
                    continue                              # (the skin)
                if b is None:
                    if n in room_cells or n in space:
                        continue                          # (another room's air)
                elif b.lib.get("family") not in ("light armour", "heavy armour") or len(b.cells()) != 1:
                    continue                              # (filler armour of any shape: the stretch's walls take the
                opened.add(n)                             # hull's shape; never a machine, a door, a conveyor)
                stack.append(n)
    while True:                                           # every face the opened cells show seals
        drop = set()
        for c in opened:
            for v in NEIGH:
                n = add(c, v)
                if n in opened or a["room_of"].get(n, -1) in own:
                    continue                              # (the walk's own room: another's would join it)
                b = g.occ.get(n)
                if b is None or not air.seals(b, n, tuple(-x for x in v)):
                    drop.add(c)
                    break
        if not drop:
            break
        opened -= drop
    if not opened:
        return 0
    tree = ET.parse(out)
    main = list(tree.getroot().iter("CubeGrid"))[g.index]
    cb = main.find("CubeBlocks")
    gone = {id(g.occ[c]) for c in opened if c in g.occ}
    for b, e in zip(g.blocks, list(cb)):
        if id(b) in gone:
            cb.remove(e)
    tree.write(out, encoding="utf-8", xml_declaration=True)
    return len(opened)


def _side_room(m, stations, k, u, rvec, room_cells, taken=frozenset(), space=None):
    """A room beside the corridor in a moulded stretch's stations (walls "side"): on one side of the walk, the
    section's own interior armour cubes at or above the corridor's floor (never the skin: a cube with open air beside
    it) taken out, each station's
    corridor edge at floor level the room's wall (one of them its door), so the corridor narrows by a cell and runs
    on. A cell stays armour unless every face it shows is sealed (another room cell, the new wall, a block sealing
    that face), so the room holds air; the room is what joins a station's floor cell. The side with more floor wins,
    starboard on a tie. (room cells, {station: wall cell}, side vector) or None. taken: cells already opened."""
    occ = m.main.occ
    u_, r_ = np.array(u), np.array(rvec)

    def add(c, v):
        return tuple(int(c[i] + v[i]) for i in range(3))

    def outside(c):                                      # the open space outside (the air model's), not dead space
        if space is not None:
            return c not in occ and c in space
        return c not in occ and c not in room_cells and c not in taken
    best = None
    for s in (1, -1):
        sv = tuple(int(x) for x in s * r_)
        cand, edge = set(), {}
        for t in stations:
            sl = [c for c in room_cells if c[k] == t]
            if not sl:
                continue
            fl = min(int(np.dot(c, u_)) for c in sl)
            floor = [c for c in sl if int(np.dot(c, u_)) == fl]
            if len(floor) < 3:
                continue                                   # a narrow corridor keeps its width here
            e = max(floor, key=lambda c: (s * int(np.dot(c, r_)), c))
            edge[t] = e
            stack, seen = [add(e, sv)], set()
            while stack:
                c = stack.pop()
                if c in seen:
                    continue
                seen.add(c)
                b = occ.get(c)
                dead = b is None and c not in room_cells and c not in taken and not outside(c)   # the void interior
                if (c[k] != t or (not dead and (b is None or b.subtype not in PLAIN or len(b.cells()) != 1))
                        or c in taken or int(np.dot(c, u_)) < fl or any(outside(add(c, v)) for v in NEIGH)):
                    continue                               # (never below the corridor's floor: the door stays level)
                cand.add(c)
                stack.extend(add(c, v) for v in NEIGH)
        while True:
            active = {t: e for t, e in edge.items() if add(e, sv) in cand}
            walls_ = set(active.values())
            drop = set()
            for c in cand:
                for v in NEIGH:
                    n = add(c, v)
                    if n in cand or n in walls_:
                        continue
                    b = occ.get(n)
                    if b is None and space is not None and n not in space and n not in room_cells and n not in taken:
                        continue                           # enclosed dead space (the void interior): it holds
                    if b is None or n in taken or not air.seals(b, n, tuple(-x for x in v)):
                        drop.add(c)
                        break
            # what doesn't join a station's floor cell isn't the room
            floors = [add(e, sv) for e in active.values() if add(e, sv) not in drop]
            keep, stack = set(), list(floors)
            while stack:
                c = stack.pop()
                if c in keep or c not in cand or c in drop:
                    continue
                keep.add(c)
                stack.extend(add(c, v) for v in NEIGH)
            if keep == cand:
                break
            cand = keep
        active = {t: e for t, e in edge.items() if add(e, sv) in cand}
        if not active:
            continue
        key = (len(active), len(cand), s)
        if best is None or key > best[0]:
            best = (key, (set(cand), active, sv))
    return best[1] if best else None

def _widen(out, comps, k):
    """The hull widened slightly beside side rooms (spec "widen", the owner, 2026-11-17: "You can also widen
    slightly"): along each side-room zone's stations, on both sides (the profile stays symmetric), the first outside
    cell beyond the hull's skin at the corridor's floor level takes a copy of that skin block (its paint and all)
    where the hull lies above and below it (a notch, as between the III's upper and lower flange walls), so the skin
    cell behind it is interior and the room beside the corridor a cell wider. Never a cell that would stick out on
    its own. Writes the blueprint; the cells filled."""
    from .analyze.shell import ship_axes
    m = Model("file:" + out)
    _f, u, r = ship_axes(frame.analyse(m))
    u_, r_ = np.array([int(x) for x in u]), np.array([int(x) for x in r])
    from .analyze import walk as walk_mod
    a_ = air.analyse(m)
    w_ = set(tuple(c) for c in (walk_mod.analyse(m, frame.analyse(m), a_).get("_cells") or ()))
    room_cells = {c for rr in _lived(a_["rooms"], w_) for c in rr}
    occ = m.main.occ
    tree = ET.parse(out)
    main = list(tree.getroot().iter("CubeGrid"))[m.main.index]
    cb = main.find("CubeBlocks")
    elem_of = {id(b): e for b, e in zip(m.main.blocks, list(cb))}
    used = {e.text for e in tree.getroot().iter("EntityId") if e.text}
    rng = random.Random(len(used) + 7)

    def add(c, v):
        return tuple(int(c[i] + v[i]) for i in range(3))
    filled = []
    for comp in comps:
        stations = sorted({int(x[k]) for x in comp["cells"]})
        for s in (1, -1):
            sv = tuple(int(x) for x in s * r_)
            for t in stations:
                sl = [c for c in room_cells if c[k] == t]
                if not sl:
                    continue
                fl = min(int(np.dot(c, u_)) for c in sl)
                e = max((c for c in sl if int(np.dot(c, u_)) == fl), key=lambda c: (s * int(np.dot(c, r_)), c))
                q = add(e, sv)
                while q in occ and occ[q].subtype in PLAIN and len(occ[q].cells()) == 1:
                    q = add(q, sv)
                skin = add(q, tuple(-x for x in sv))
                if (q in occ or q in room_cells or q in filled or skin == e or add(q, sv) in occ
                        or add(q, tuple(u_)) not in occ or add(q, tuple(-u_)) not in occ):
                    continue                               # not a notch beside plain armour: left as it is
                src = elem_of.get(id(occ[skin]))
                if src is None:
                    continue
                e2 = copy.deepcopy(src)
                mn = _min(e2)
                for a, v in zip("xyz", q):
                    mn.set(a, str(int(v)))
                eid = e2.find("EntityId")
                if eid is not None:
                    while True:
                        x = str(rng.randrange(72057594037927936, 144115188075855872))
                        if x not in used:
                            used.add(x)
                            break
                    eid.text = x
                cb.append(e2)
                filled.append(q)
    if filled:
        tree.write(out, encoding="utf-8", xml_declaration=True)
    return filled


def _write(model, path, work, pick, by, k, sign, moulded=False, floor="copy", shaped=True, ahead_runs=False, tag="",
           void=False):
    """One stretch written: (path, note). floor "fill": the slice's conveyor blocks aren't repeated, nor the lines
    the cut crosses bridged; their cells take the design's floor block (_floor_template), and stretch.json beside
    the blueprint lists them (fill: the router may swap them for ducts at any tier) and the lines to rejoin, which
    the build's networks repair joins as any route is (stages/adjust.py _rejoin). "copy": as before."""
    t = pick["station"]
    dest = os.path.join(work, "%s-%d-%d%s" % ("mould" if moulded else "stretch", t, by, tag))
    os.makedirs(dest, exist_ok=True)
    out = os.path.join(dest, "bp.sbc")
    tree = ET.parse(path)
    root = tree.getroot()
    grids = list(root.iter("CubeGrid"))
    main = grids[model.main.index]
    blocks_x = list(main.find("CubeBlocks"))
    assert len(blocks_x) == len(model.main.blocks)
    forward = lambda cell: (cell[k] - t) * sign > 0        # noqa: E731  (forward of the cut)

    # a mechanical base crossing the cut goes with the grid it carries (a flank piston's head and plate reach out past
    # the cut: the hull moving on would meet them if the base stayed), wherever most of its own cells lie
    carried_side = {}
    from .analyze.modules import subtree, world as _world
    _R, _pos = np.asarray(model.main.R, float), np.asarray(model.main.pos, float)
    for sg in model.grids:
        if sg.parent is model.main and sg.joint is not None:
            cs = sg.joint.cells()
            if any(forward(c) for c in cs) and not all(forward(c) for c in cs):
                pts = [_R.T @ (_world(b) - _pos) / model.main.size for x in subtree(sg) for b in x.blocks]
                if pts:
                    carried_side[id(sg.joint)] = forward(tuple(int(round(v)) for v in np.mean(pts, 0)))

    def ahead(b):
        """A block moving forward: all of it forward of the cut, or most of a block crossing it (a mechanical base: the
        side its carried grid lies on)."""
        if id(b) in carried_side:
            return carried_side[id(b)]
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
    copied = {}                                           # slice cell -> the block copied there (moulded repair)
    carried = {}
    moved = fitted = 0
    # the source's armour poses, to prefer among a fitted piece's equivalents
    poses = collections.Counter((b.subtype, b.fwd, b.up) for b in model.main.blocks if _synthesisable(b))
    carried = _carried(model, t, k, sign) if moulded else {}
    elem_of = {id(b): e for b, e in zip(model.main.blocks, blocks_x)}
    for cap_cell, (run, caps) in carried.items():         # the run continues; its end pieces move to the far end
        first = t - sign * (len(caps) - 1)                # the innermost end piece's station
        for i in range(0, by):
            if run is None:                               # left empty for a sun row to continue into
                cell = list(cap_cell)
                cell[k] = first + sign * i
                copied[tuple(cell)] = caps[0]
                continue
            fit = run if isinstance(run, tuple) else None    # ("fit", block, subtype, fwd, up): its back face held
            run_b = fit[1] if fit is not None else run
            c = copy.deepcopy(elem_of[id(run_b)])
            if fit is not None:
                c.find("SubtypeName").text = fit[2]
                o_ = c.find("BlockOrientation")
                if o_ is None:
                    o_ = ET.SubElement(c, "BlockOrientation")
                o_.set("Forward", fit[3])
                o_.set("Up", fit[4])
            cell = list(cap_cell)
            cell[k] = first + sign * i
            for a, v in zip("xyz", cell):
                _min(c).set(a, str(v))
            eid = c.find("EntityId")
            if eid is not None:
                eid.text = new_id()
            copies.append(c)
            copied[tuple(cell)] = run_b
        for cap in caps:
            _shift_vec(_min(elem_of[id(cap)]), k, by * sign)
    carried_ids = {id(cap) for _, caps in carried.values() for cap in caps}
    # runs ending at the cut from the other side (an aft cut: the flange lies ahead of its aft tips): the end pieces
    # stay where they are, and the run continues through the new cells between them and the run that moved on
    carried_a = {c: v for c, v in (_carried_ahead(model, t, k, sign).items() if moulded and ahead_runs else ())
                 if c not in carried}
    for cap_cell, (run, caps) in carried_a.items():
        first = t + sign * len(caps)
        copied[tuple(cap_cell)] = run if run is not None else caps[0]   # the cut's cell: not a hole to wall
        for i in range(0, by):
            cell = list(cap_cell)
            cell[k] = first + sign * i
            if run is None:                               # left empty for a sun row to continue into
                copied[tuple(cell)] = caps[0]
                continue
            c = copy.deepcopy(elem_of[id(run)])
            for a, v in zip("xyz", cell):
                _min(c).set(a, str(v))
            eid = c.find("EntityId")
            if eid is not None:
                eid.text = new_id()
            copies.append(c)
            copied[tuple(cell)] = run
    carried_ids |= {id(cap) for _, caps in carried_a.values() for cap in caps}
    carried = {**carried, **carried_a}
    fill_cells, rejoin = [], []
    floor_b = _floor_template(model) if floor == "fill" else None
    if floor == "fill":
        # the lines the cut crosses: a port in slice t facing forward, met by one in the slice ahead (which moves on)
        for b in model.main.blocks:
            for cell, v, small in b.ports():
                if cell[k] != t or v[k] != sign or any(v[i] for i in range(3) if i != k):
                    continue
                ahead_c = tuple(cell[i] + v[i] for i in range(3))
                nb = model.main.occ.get(ahead_c)
                if nb is None or nb is b or not any(c2 == ahead_c and tuple(-x for x in v2) == tuple(v)
                                                   for c2, v2, _ in nb.ports()):
                    continue
                moved_c = list(ahead_c)
                moved_c[k] += by * sign
                rejoin.append([list(int(x) for x in cell), [int(x) for x in moved_c]])
    voided = 0
    for b, e in zip(model.main.blocks, blocks_x):
        mn = _min(e)
        cells = b.cells()
        if id(b) in carried_ids:
            continue                                      # carried through: moved to the far end above
        if ahead(b):
            _shift_vec(mn, k, by * sign)
            moved += 1
        elif void and span[id(b)] == (t, t) and _filler(b):
            voided += 1                                   # left out: dead space in the copies (its cells are holes the
            continue                                      # moulding leaves empty: no air touches them)
        elif span[id(b)] == (t, t) and b.type not in NEVER_COPY and _structure(b) and (
                _sig(b, k) in sigs.get(t - 1, ()) or _sig(b, k) in sigs.get(t + 1, ()) or _tiles(b, k)):
            fill = floor == "fill" and b.lib.get("family") == "conveyors" and floor_b is not None
            for i in range(1, by + 1):
                if fill:                                  # the floor block, as the design's floors are painted
                    c = copy.deepcopy(elem_of[id(floor_b)])
                    for a_, v_ in zip("xyz", cells[0]):
                        _min(c).set(a_, str(int(v_)))
                    fc = [int(x) for x in cells[0]]
                    fc[k] += i * sign
                    fill_cells.append(fc)
                else:
                    c = copy.deepcopy(e)
                _shift_vec(_min(c), k, i * sign)
                eid = c.find("EntityId")
                if eid is not None:
                    eid.text = new_id()
                copies.append(c)
            for cell in cells:
                copied[cell] = b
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
                _shift_vec(_min(c), k, i * sign)
                eid = c.find("EntityId")
                if eid is not None:
                    eid.text = new_id()
                copies.append(c)
                fitted += 1
            for cell in cells:
                copied[cell] = b
    walled = bridged = 0
    if moulded:
        fill_stats = {}
        fill_stats["voided"] = voided
        # blocks crossing the cut moved aside whole (ahead() decides which side: most of their cells): the cells they
        # fill after it are kept clear of walls, and the cells their stretched shape would have filled and they don't
        # (behind the cut when they went ahead; ahead, moved on, when they stayed) take the moulding's decision
        def shifted(c):
            c = list(c)
            c[k] += by * sign
            return tuple(c)
        body, gaps = set(), []
        for b in model.main.blocks:
            cs = b.cells()
            if not (any((c[k] - t) * sign > 0 for c in cs) and any((c[k] - t) * sign <= 0 for c in cs)):
                continue
            if ahead(b):
                body |= {shifted(c) for c in cs}
                gaps += [c for c in cs if (c[k] - t) * sign <= 0]
            else:
                body |= set(cs)
                gaps += [shifted(c) for c in cs if (c[k] - t) * sign > 0]
            # its conveyor joints with blocks that went the other way are parted by the stretch: rejoined at build
            # (stretch.json "rejoin", as the filled floor's lines)
            for cell, v, small in b.ports():
                n_ = tuple(cell[i] + v[i] for i in range(3))
                nb = model.main.occ.get(n_)
                if nb is None or nb is b or ahead(nb) == ahead(b) or not any(
                        c2 == n_ and tuple(-x for x in v2) == tuple(v) for c2, v2, _ in nb.ports()):
                    continue
                here = shifted(cell) if ahead(b) else tuple(cell)
                there = shifted(n_) if ahead(nb) else tuple(n_)
                pair = sorted([[int(x) for x in here], [int(x) for x in there]])
                if pair not in rejoin:
                    rejoin.append(pair)
        extra, walled, bridged = _mould(model, t, k, sign, by, copied, new_id, blocks_x,
                                        bridge=floor != "fill", fill_out=fill_cells, shaped=shaped, stats=fill_stats,
                                        body=body, gaps=[c for c in gaps if c not in body], void=void)
        copies.extend(extra)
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
    import json
    side = os.path.join(dest, "stretch.json")
    tail = ""
    if floor == "fill":
        json.dump({"fill": fill_cells, "rejoin": rejoin}, open(side, "w", encoding="utf-8"), indent=1)
        tail = "; the new floor filled with the design's floor block (%d cells), %d conveyor line%s to rejoin at build" % (
            len(fill_cells), len(rejoin), "" if len(rejoin) == 1 else "s")
    elif os.path.exists(side):
        os.remove(side)
    if moulded:
        return out, ("moulded +%d cells at station %d (%.0f %% from the bow): %d blocks copied (%d armour fitted to the "
                     "hull's profile), %d moved forward, %d grids moved; %d cells walled where the cut parted rooms, "
                     "%d conveyor blocks bridging the lines it crossed; %d of the hull's runs carried through (flanges, "
                     "walls and plating lengthened, their ends moved on)" % (
                         by, t, 100 * pick["fraction"], len(copies) - walled - bridged, fitted, moved, shifted, walled,
                         bridged, len(carried))) + (
            "; of the walled cells %d take the shape of the hull beside them along the stretch and %d its paint" % (
                fill_stats.get("shaped", 0), fill_stats.get("painted", 0))
            if fill_stats.get("shaped") or fill_stats.get("painted") else "") + (
            "; %d filler armour cube%s left out of the copies (dead space for machinery and conveyors)" % (
                voided, "" if voided == 1 else "s") if voided else "") + tail
    note = ("stretched +%d cells at station %d (%.0f %% from the bow): %d blocks copied (%d of them armour fitted to the "
            "hull's profile), %d moved forward, %d grids moved; the slice crosses %d room cells, %d blocks left out of "
            "the copies (where only one kind of air meets them)" % (
                by, t, 100 * pick["fraction"], len(copies), fitted, moved, shifted, pick["room"], pick["holes"])) + tail
    return out, note


def _mould(model, t, k, sign, by, copied, new_id, blocks_x, bridge=True, fill_out=None, shaped=True, stats=None,
           body=(), gaps=(), void=False):
    """The moulded stretch's repairs in the copies (the docstring): ([new block elements], cells walled, conveyor blocks
    bridging)."""
    g = model.main
    airres = air.analyse(model)
    room_of = {c: i for i, r in enumerate(airres["rooms"]) for c in r}
    open_, space = airres["env"]["open"], airres["space"]
    elem = {id(b): e for b, e in zip(g.blocks, blocks_x)}

    def plane(c):
        return tuple(c[i] for i in range(3) if i != k)

    def at(pp, station):
        c = list(pp)
        c.insert(k, station)
        return tuple(c)

    def kind(c):
        """The air at an empty cell: ("room", i), ("open",) or ("dead",); None for a solid one."""
        if c in room_of:
            return ("room", room_of[c])
        b = g.occ.get(c)
        if b is not None and air._solid(b):
            return None
        if c in open_ or c in space:
            return ("open",)
        return ("dead",) if b is None else None
    # a left-out cell that's room air already (a block a character stands among: a locker, a sensor in a corridor)
    # stays room air in the copies; only solid ones are holes whose air is decided
    holes = {plane(c) for c, b in g.occ.items() if c[k] == t and c not in copied and c not in room_of}
    voids = set()                                         # cells of walled planes left empty (void interior)
    floors = set()                                        # planes under the open space's floor: floor filler
    from .analyze.shell import ship_axes
    upv = np.array([int(x) for x in ship_axes(frame.analyse(model))[1]])

    def skin_face(pp):
        """A hole's cell beside the real outside in its plane (an empty cell the outside's air reaches), where the hull's
        surface must go on; one behind other holes (air passes the thrusters there) is enclosed once that's walled."""
        for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            q = at((pp[0] + d[0], pp[1] + d[1]), t)
            if q not in g.occ and (q in open_ or q in space) and q not in room_of:
                return True
        return False
    # the slice's empty cells keep their air in the copies; a hole run takes one kind of air, or is walled
    walls = set()
    seen = set()
    for p0 in holes:
        if p0 in seen:
            continue
        run, todo, sides = [], [p0], set()
        seen.add(p0)
        while todo:
            pp = todo.pop()
            run.append(pp)
            for x in (kind(at(pp, t)), kind(at(pp, t + sign))):     # the block itself, and the slice ahead
                if x:
                    sides.add(x)
            for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                q = (pp[0] + d[0], pp[1] + d[1])
                if q in holes:
                    if q not in seen:
                        seen.add(q)
                        todo.append(q)
                    continue
                if at(q, t) in copied and air._solid(copied[at(q, t)]):
                    continue                              # a copied block air doesn't pass (a railing lets it)
                x = kind(at(q, t))
                if x:
                    sides.add(x)
        if void:
            # under the room's floor: floor, as the design's floors are, listed as filler (conveyors run through it,
            # machinery may take it: the owner, "run conveyor through the floor"), never a pit in the open space;
            # whatever kinds of air the run meets
            fl = None
            for pp in run:
                for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    q = at((pp[0] + d[0], pp[1] + d[1]), t)
                    x = kind(q)
                    if x and x[0] == "room":                  # (its cell may hold stairs, a seat ...)
                        h = int(np.dot(q, upv))
                        fl = h if fl is None else min(fl, h)
            for pp in run:
                if fl is not None and int(np.dot(at(pp, t), upv)) < fl:
                    floors.add(pp)
                    walls.add(pp)
        if len(sides) > 1 and void:
            # open space by default (the owner, 2026-11-17: "void should fill with air/empty blocks by default, not
            # with armor blocks. It only needs a block to fill in case there is an air leak. Open space leaves room
            # and easy access for later modifications"): the run's air joins one room (the first it meets); a cell is
            # wall only where it would leak, facing the outside or another room: across the section (a neighbour in
            # its plane), the first station facing the slice behind, the last the slice ahead
            rooms_ = sorted(x for x in sides if x[0] == "room")
            keep = rooms_[0] if rooms_ else None

            def airy(x, keep=keep):
                return bool(x) and (x[0] == "open" or (x[0] == "room" and x != keep))
            for pp in run:
                if pp in floors:
                    walls.add(pp)
                    continue
                across = False
                for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    q = (pp[0] + d[0], pp[1] + d[1])
                    if q in holes or (at(q, t) in copied and air._solid(copied[at(q, t)])):
                        continue
                    if at(q, t) in g.occ and at(q, t) not in room_of:
                        continue                          # a block (a skin slope air "passes"): the hull is there
                    if airy(kind(at(q, t))):
                        across = True
                        break
                behind, ahead_ = airy(kind(at(pp, t))), airy(kind(at(pp, t + sign)))
                if across or behind or ahead_:
                    walls.add(pp)
                    if not across:                        # only its end stations are wall
                        for i in range(1, by + 1):
                            if not ((i == 1 and behind) or (i == by and ahead_)):
                                voids.add(at(pp, t + sign * i))
        elif len(sides) > 1:
            walls.update(run)
        elif sides == {("open",)}:
            # a hole in the hull's skin (a roof duct, an inset light: nothing but the outside touches it): the hull's
            # surface continues over it where hull stands ahead of or behind it along the stretch; a block standing
            # proud of the hull (a turret, an antenna) has none, and its cells stay empty (the owner, 2026-10-03:
            # "what happened to the roof")
            for pp in run:
                if any((nb := g.occ.get(at(pp, t + s_))) is not None and len(nb.cells()) == 1
                       and nb.lib.get("family") in RUNNY for s_ in (sign, -sign)):
                    if void and not skin_face(pp):
                        continue                          # deep in the run (behind thrusters air passes): left empty
                    walls.add(pp)
    # a block left out standing in room air whose face toward the copies is sealed (an inset bed's back against the
    # hull, a door with a cryo room or a kitchen ahead of it): the copies behind that face aren't its room's air; they're
    # walled, continuing it (else a pocket behind the bed, leaking where the hull beside it seals only some faces, or
    # the air let round a door: the III cut across). Not a block with conveyor ports (a vent): its line goes on through
    # the copies and is rejoined there
    toward = [0, 0, 0]
    toward[k] = sign
    for c, b in g.occ.items():
        if c[k] == t and c not in copied and c in room_of and air.seals(b, c, tuple(toward))                 and not (b.d and b.d.get("conveyor_ports")):
            walls.add(plane(c))
    # conveyor lines crossing the cut: a port in slice t facing one in the slice ahead
    bridges, bridges_skipped = {}, set()
    for b in g.blocks:
        for cell, v, small in b.ports():
            if cell[k] != t or v[k] != sign or any(v[i] for i in range(3) if i != k):
                continue
            ahead = tuple(cell[i] + v[i] for i in range(3))
            nb = g.occ.get(ahead)
            if nb is None or nb is b or not any(c2 == ahead and tuple(-x for x in v2) == tuple(v) for c2, v2, _ in nb.ports()):
                continue
            if cell in copied and any(c2 == cell and v2[k] for c2, v2, _ in copied[cell].ports()):
                continue                                  # the copies carry the line already
            if bridge:
                bridges[plane(cell)] = small
            else:                                         # a filled floor: the line is rejoined at build instead
                bridges_skipped.add(plane(cell))
    armour = [b for b in g.blocks if b.lib.get("family") in ("light armour", "heavy armour") and b.cells()[0][k] == t]
    tmpl = elem[id(armour[0])] if armour else None
    out, walled, bridged = [], 0, 0
    axis_dir = {(0, 1, 0)[k] if False else None: None}
    del axis_dir
    along = [0, 0, 0]
    along[k] = 1
    from .analyze.model import VEC2DIR
    fwd_name = VEC2DIR[tuple(along)]
    up_name = VEC2DIR[tuple(1 if i == (k + 1) % 3 else 0 for i in range(3))]
    gaps_at = collections.defaultdict(list)               # a moved-aside block's gaps outside the new section
    for c in gaps:
        gaps_at[plane(c)].append(c)
    for pp in sorted(walls | set(bridges) | bridges_skipped):
        cell_t = at(pp, t)
        like = min(armour, key=lambda a: sum((np.array(a.cells()[0]) - np.array(cell_t)) ** 2)) if armour else None
        cells_here = [at(pp, t + sign * i) for i in range(1, by + 1)] + (gaps_at.get(pp, []) if pp in walls else [])
        for cell in cells_here:
            if cell in body:
                continue                                  # a block moved aside stands there
            if cell in voids and pp not in bridges and pp not in bridges_skipped:
                continue                                  # the void interior: open space, no wall
            if pp in floors and fill_out is not None:
                fill_out.append(list(int(v) for v in cell))   # floor filler: ducts and machinery may take it
            if pp in bridges_skipped and pp not in walls:
                # the bridge's cell takes armour (the floor), listed as fill for the rejoin to route through
                e = copy.deepcopy(elem[id(like)]) if like is not None else ET.Element("MyObjectBuilder_CubeBlock")
                for tag in ("SubtypeName", "Min", "BlockOrientation", "EntityId"):
                    x = e.find(tag)
                    if x is not None:
                        e.remove(x)
                ET.SubElement(e, "SubtypeName").text = "LargeBlockArmorBlock" if g.large else "SmallBlockArmorBlock"
                ET.SubElement(e, "Min", {a: str(v) for a, v in zip("xyz", cell)})
                ET.SubElement(e, "BlockOrientation", {"Forward": "Forward", "Up": "Up"})
                out.append(e)
                if fill_out is not None:
                    fill_out.append(list(int(v) for v in cell))
                continue
            if pp in bridges:
                typ, sub = BRIDGE[bridges[pp]]
                e = ET.Element("MyObjectBuilder_CubeBlock", {"{http://www.w3.org/2001/XMLSchema-instance}type":
                                                            "MyObjectBuilder_" + typ})
                ET.SubElement(e, "SubtypeName").text = sub
                ET.SubElement(e, "EntityId").text = new_id()
                ET.SubElement(e, "Min", {a: str(v) for a, v in zip("xyz", cell)})
                # a tube's ports are Forward and Backward: along the cut's axis; the big conveyor has them all
                ET.SubElement(e, "BlockOrientation", {"Forward": fwd_name, "Up": up_name})
                if like is not None and like.colour is not None:
                    ET.SubElement(e, "ColorMaskHSV", {a: repr(float(v)) for a, v in zip("xyz", like.colour)})
                out.append(e)
                bridged += 1
            else:
                # a walled cell continues what stands beside it along the stretch (the owner, 2026-10-03: "filling
                # with its neighbor block and color": gold angled armour, not a white cube): the block ahead of the
                # cut, else the one behind it. Its armour's profile is held through the new cells (_extruded: a slope
                # stays a slope); its colour and skin are taken even when it isn't armour (a thruster in a gold band).
                # With neither, a cube in the nearest armour's colour, as before.
                sub = "LargeBlockArmorBlock" if g.large else "SmallBlockArmorBlock"
                fwd_, up_ = "Forward", "Up"
                ahead_b, behind_b = g.occ.get(at(pp, t + sign)), g.occ.get(at(pp, t - sign))
                base, paint = like, None
                for nb, face in ((ahead_b, -sign), (behind_b, sign)):
                    if nb is None or nb.lib.get("family") == "conveyors":
                        continue                         # conveyors aren't a look to continue: the networks stage's
                    if paint is None and nb.colour is not None:
                        paint = nb
                    if shaped and _synthesisable(nb):
                        fit = _extruded(nb, k, face)
                        if fit is not None:
                            sub, fwd_, up_ = fit[:3]
                            base, paint = nb, nb
                            if stats is not None and sub != ("LargeBlockArmorBlock" if g.large else "SmallBlockArmorBlock"):
                                stats["shaped"] = stats.get("shaped", 0) + 1
                            break
                e = copy.deepcopy(elem[id(base)]) if base is not None else ET.Element("MyObjectBuilder_CubeBlock")
                for tag in ("SubtypeName", "Min", "BlockOrientation", "EntityId"):
                    x = e.find(tag)
                    if x is not None:
                        e.remove(x)
                if paint is not None and paint is not base:      # the neighbour's paint on the nearest armour's block
                    for tag in ("ColorMaskHSV", "SkinSubtypeId"):
                        x = e.find(tag)
                        if x is not None:
                            e.remove(x)
                    ET.SubElement(e, "ColorMaskHSV", {a: repr(float(v)) for a, v in zip("xyz", paint.colour)})
                    if paint.skin:
                        ET.SubElement(e, "SkinSubtypeId").text = paint.skin
                if stats is not None and paint is not None and like is not None and like.colour is not None and \
                        tuple(paint.colour) != tuple(like.colour):
                    stats["painted"] = stats.get("painted", 0) + 1
                ET.SubElement(e, "SubtypeName").text = sub
                ET.SubElement(e, "Min", {a: str(v) for a, v in zip("xyz", cell)})
                ET.SubElement(e, "BlockOrientation", {"Forward": fwd_, "Up": up_})
                out.append(e)
                walled += 1
                was = g.occ.get(cell_t)
                if fill_out is not None and was is not None and was.lib.get("family") == "conveyors":
                    fill_out.append(list(int(v) for v in cell))   # a duct stood here: the rejoin may take it back
    return out, walled, bridged


SUN_TYPES = ("SolarPanel", "OxygenFarm", "FunctionalBlock")
CAPS = 3                             # end pieces a carried run may have (an end cap, an end wall ...)
RUNNY = {"light armour", "heavy armour"} | TILES


def _carried(model, t, k, sign):
    """The hull's runs ending at the cut (the docstring): {cut cell: (a block of the run, [its end pieces, from the
    cut inwards])}. From the cut backwards: up to CAPS single-cell end pieces, then two identical single-cell blocks
    (the run); all of walls or armour, on the hull's outside."""
    g = model.main
    env = air.envelope(g)
    out = {}

    def back(c, n):
        return g.occ.get(tuple(c[i] - n * sign * (i == k) for i in range(3)))
    for c, cap0 in g.occ.items():
        if c[k] != t or len(cap0.cells()) != 1 or cap0.lib.get("family") not in RUNNY:
            continue
        if not any(x in env["skin"] for x in (c, tuple(c[i] - sign * (i == k) for i in range(3)))):
            continue                                       # inside: carrying it would carve the gained room
        caps = [cap0]
        behind = back(c, 1)
        if behind is not None and behind.type in SUN_TYPES:
            out[c] = (None, caps)                          # a sun row ends here: its end moves on, the row may follow
            continue
        for n in range(1, CAPS + 1):
            b1, b2 = back(c, n), back(c, n + 1)
            if any(b is None or len(b.cells()) != 1 or b.lib.get("family") not in RUNNY for b in (b1, b2)):
                break
            if _sig(b1, k) == _sig(b2, k):
                if _sig(b1, k) != _sig(caps[-1], k):
                    out[c] = (b1, caps)                    # a run behind its end pieces
                break
            caps.append(b1)
    # an end shape is more than its tips: armour in the cut's slice that touches a carried end piece and changes
    # along the stretch itself (an inside corner between two tips: sloped at its front, full behind) is part of the
    # same nose, and moves on with them (the owner, 2026-10-03: "the white angled tips move but not the inside corner
    # block that matches in between them"). What it leaves behind continues its back face: ("fit", block, piece).
    ends = [c for c, (run, caps) in out.items() if _synthesisable(caps[0])]
    grew = True
    while grew:
        grew = False
        for c in list(ends):
            for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                q = list(c)
                for i, v in zip([i for i in range(3) if i != k], d):
                    q[i] += v
                q = tuple(q)
                b = g.occ.get(q)
                if q in out or b is None or not _synthesisable(b) or not _tapers(b, k):
                    continue
                fit = _extruded(b, k, -sign)               # its back face, held through the new cells
                if fit is None:
                    continue
                out[q] = (("fit", b) + tuple(fit[:3]), [b])
                ends.append(q)
                grew = True
    return out


def _carried_ahead(model, t, k, sign):
    """_carried from the other side: runs lying ahead of the cut that end at it (an aft cut: a flange's aft tips at
    the cut, the flange ahead of them). {cut cell: (a block of the run, [its end pieces, from the cut forwards])};
    the run None where a sun row ends there (its cells are left for the row to continue into)."""
    g = model.main
    env = air.envelope(g)
    out = {}

    def fore(c, n):
        return g.occ.get(tuple(c[i] + n * sign * (i == k) for i in range(3)))
    for c, cap0 in g.occ.items():
        if c[k] != t or len(cap0.cells()) != 1 or cap0.lib.get("family") not in RUNNY:
            continue
        if not any(x in env["skin"] for x in (c, tuple(c[i] + sign * (i == k) for i in range(3)))):
            continue
        caps = [cap0]
        nxt = fore(c, 1)
        if nxt is not None and nxt.type in SUN_TYPES:
            out[c] = (None, caps)
            continue
        for n in range(1, CAPS + 1):
            b1, b2 = fore(c, n), fore(c, n + 1)
            if any(b is None or len(b.cells()) != 1 or b.lib.get("family") not in RUNNY for b in (b1, b2)):
                break
            if _sig(b1, k) == _sig(b2, k):
                if _sig(b1, k) != _sig(caps[-1], k):
                    out[c] = (b1, caps)
                break
            caps.append(b1)
    return out


def _tapers(b, k):
    """An armour piece whose section changes along axis k (a tip, a corner, an inside corner): not one a stretch can
    repeat, an end shape."""
    from .lib import armorfit
    from .stages.shapes import shapes
    ss = shapes("Large" if b.grid.large else "Small")
    o = ss.occ(b.subtype, b.fwd, b.up)
    if o is None:
        return False
    N = armorfit.N
    grid = o.reshape(N, N, N)
    return not np.array_equal(np.take(grid, 0, axis=k), np.take(grid, N - 1, axis=k))
