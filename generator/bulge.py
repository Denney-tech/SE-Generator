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


SMOOTH = 2          # growth's skin smoothness by default (the owner, 2026-11-19: "Default 2"; 0 for the old copies)


def _add(c, v, n=1):
    return tuple(int(c[i] + n * v[i]) for i in range(3))


def bulge(src, zone="production", by=1, out_root=None, axis="width", cells=None, copy_fams=None, room=None, band=None,
          stay=None, gap_piece=None, smooth=SMOOTH, stations=None):
    """The stations `zone` takes in the source's grow.json bulged out `by` cells each side: (path, note). ValueError
    when there's no such zone, a block crosses the bulge's ends, or the result breaks what a stretch must keep.
    axis "height" (the owner, 2026-11-18: the hull grows "1 cell in both directions", up and down, centred): the cut
    runs through the hull's middle layer in those stations; everything above it moves up `by`, everything below down
    (the roof and keel, the flanges' walls with their solar wings: to the top and bottom edges), the middle layer's
    structure (armour, walls, floors) is copied into the cells they leave and the rest stays air, so the rooms
    crossing it (the zone) grow taller; blocks on the middle layer (the flank thrusters, the docking pistons) stay
    centred.
    smooth: the skin's smoothness (the owner, 2026-11-19: the Lormar's fitted skin, sketch.armour; 0: copies, cubes
    and a 45-degree wedge a cell long, as before): from 1, a gap cell on the hull's skin takes the swept profile of
    the cut's piece there (a machine at the cut: of the armour beside it along the cut), fitted to the armour piece
    that best fills it (lib/armorfit), and an end's chamfer is one plane `smooth` cells along for each cell of step
    (2: 1:2, the Lormar's default and SMOOTH's; 1: 45 degrees).
    gap_piece(block): the piece the gap beside a block of the cut's slice takes, outside the widened room, as
    (subtype, forward, up), else None for armour (cockpit(): a helm's straight canopy piece).
    stations (a, b): a station-range bulge (the owner, 2026-11-19: "stations 9-12 should grow and push the angled
    corners out"; --stretch ...:bulge=N@A..B): no zone, the span those stations along the length, cut through the
    hull's middle (one row copied both ways as structure, a room's floor carried across, or the rows a block crosses
    there kept between two cuts), so the skin, the angled corners and every fitting off the middle move out with
    their side; up and down (bulgeh) cut as a zone of the sealed rooms there would be (their top row and under their
    floor: a floor stays level with the deck beyond its door), else through the middle. Where nothing beyond the range's
    end would move (the hull's tail), the range runs on to the hull's end; a gap cell at its ends facing a room's air
    beyond it takes armour (_seal_room_ends).
    cells: the cells to bulge around instead of a zone's (a room: cockpit() below); copy: the families the cut's slice
    copies into the gap (default: all for width, structure for height)."""
    from . import design as design_mod, stretch, verify
    from .paths import BUILD
    name = convert.work_name(src)
    work = os.path.join(out_root or os.path.join(BUILD, "designs"), name)
    path = design_mod.source_blueprint(src, os.path.join(work, "source"))
    prev = os.path.dirname(path)
    if cells is not None:
        zcells = [tuple(int(v) for v in c) for c in cells]
    elif not zone and stations is not None:
        zcells = None                                     # (a station-range bulge: no zone)
        copy_fams = copy_fams if copy_fams is not None else {"light armour", "heavy armour", "armour panels",
                                                              "walls and pillars", "floors and structural",
                                                              "catwalks"}   # (a walkway goes on across the gap)
    else:
        try:
            comps = json.load(open(os.path.join(prev, "grow.json"), encoding="utf-8"))
        except (OSError, ValueError):
            raise ValueError("no zones to bulge: %s has no grow.json beside it" % src)
        zcells = [tuple(int(v) for v in c) for comp in comps.get("compartments") or [] if comp.get("zone") in
                  zone.split("+")                         # (zones joined by +: a section of several, bulged as one)
                  for c in comp.get("cells") or ()]
    if zcells is not None and not zcells:
        raise ValueError("no %s zone to bulge in %s" % (zone, src))
    model = Model("file:" + path)
    g = model.main
    fr = frame.analyse(model)
    f, u, r = (np.array([int(x) for x in v]) for v in ship_axes(fr))
    kl, kw = int(np.argmax(np.abs(f))), int(np.argmax(np.abs(r)))
    ka, av = (int(np.argmax(np.abs(u))), u) if axis == "height" else (kw, r)
    if zcells:
        lo_l, hi_l = min(c[kl] for c in zcells), max(c[kl] for c in zcells)
    else:
        lo_l, hi_l = min(stations), max(stations)
    if band is None:
        span = lambda c: lo_l <= c[kl] <= hi_l           # noqa: E731
    else:                                                 # (only a band of the hull: band = (axis, lo, hi))
        span = lambda c: lo_l <= c[kl] <= hi_l and band[1] <= c[band[0]] <= band[2]   # noqa: E731
    airres = air.analyse(model)
    open_ = set(airres["env"]["open"])
    cuts = {}
    if zcells is None and axis == "height":               # a station range up and down: cut as a zone of its sealed
        zcells = [tuple(int(v) for v in c) for r_, sl_ in zip(airres["rooms"], airres["sealed"]) if sl_
                  for c in r_ if lo_l <= int(c[kl]) <= hi_l]   # rooms would be (a compartment's floor level with
                                                               # the deck beyond its door; not a nook between catwalks
                                                               # outside), else through the middle as a side does
    if not zcells:                                        # a station range a side (the owner, 2026-11-19: "I expected
        # the rear ion thrusters to move to the sides with the hydrogen thrusters"): through the hull's middle
        vs = [int(c[ka]) for c in g.occ if lo_l <= c[kl] <= hi_l]
        if not vs:
            raise ValueError("no hull at stations %d..%d to bulge in %s" % (lo_l, hi_l, src))
        # (between rows no block crosses, nearest the hull's centre: the rows between stay, the top one copied up and
        # the bottom one down, one row copied both ways where it can; a hatch two cells tall stays whole)
        spans_ = [(min(int(c[ka]) for c in cs), max(int(c[ka]) for c in cs))
                  for cs in (b_.cells() for b_ in g.blocks) if any(lo_l <= c[kl] <= hi_l for c in cs)]
        open_above = {r for r in range(min(vs), max(vs) + 1) if not any(a <= r < b for a, b in spans_)}
        open_below = {r for r in range(min(vs), max(vs) + 1) if not any(a < r <= b for a, b in spans_)}
        c0 = (min(vs) + max(vs)) / 2.0
        pairs = [(d, u) for u in open_above for d in open_below if d <= u]
        if not pairs:
            raise ValueError("every row of the hull at stations %d..%d has a block crossing it: no middle to bulge "
                             "through in %s" % (lo_l, hi_l, src))
        d_, u_ = min(pairs, key=lambda p: (max(abs(p[0] - c0), abs(p[1] - c0)), p[1] - p[0], -p[1]))
        cuts = {1: u_, -1: d_}
    elif axis == "height":                                  # the hull's middle layer in those stations, both ways
        hs = [c[ka] for c in zcells]
        from .decks import TALL
        if any(z_ in TALL for z_ in (zone or "").split("+")):   # a tall room (production): its own middle row, both ways
            m_ = int(np.floor((min(hs) + max(hs)) / 2.0))  # (the layout's bridge carries the walk across)
            cuts = {1: m_, -1: m_}
        else:                                             # rooms on the deck: up from their top row, down from the
            cuts = {1: max(hs), -1: min(hs) - 1}          # floor under them, so their floor stays level with the
                                                          # deck beyond (the owner, 2026-11-19: the IV's living rooms)
    else:
        for s in (1, -1):
            cuts[s] = max(c[ka] * s for c in zcells) * s  # the zone's outermost column that side
    if zone is None and stations is not None:            # a station range: where nothing beyond its end would move
        for s_ in (1, -1):                                # (the hull's tail, an antenna on its middle), the range runs
            past = [c for c in g.occ if (c[kl] - (hi_l if s_ > 0 else lo_l)) * s_ > 0]   # on to the hull's end: no
            if past and all(cuts[-1] <= c[ka] <= cuts[1] for c in past):              # step there to chamfer
                if s_ > 0:
                    hi_l = max(int(c[kl]) for c in past)
                else:
                    lo_l = min(int(c[kl]) for c in past)
    mid = (cuts[1] + cuts[-1]) / 2.0
    both = cuts[1] == cuts[-1]                            # (the middle layer copied both ways)
    STRUCT = {"light armour", "heavy armour", "armour panels", "walls and pillars", "floors and structural"}

    # (height: what sticks out of the hull on a cut row, a flange with open space above or below it,
    # moves out with the half of the hull it's on, as its twin across the hull's middle does: the owner, 2026-11-19,
    # "why did the bottom flange move, but not the top flange?", a one-row zone's cut on the flange's own row)
    lift = {}
    if axis == "height":
        space_ = airres["space"]
        hc = float(np.mean([c[ka] for c in g.occ if span(c)] or [mid]))
        ue = [0, 0, 0]
        ue[ka] = 1

        def out_cell(x):
            return x not in g.occ and (x in space_ or x in open_)
        aired = set(airres["room_of"])                    # (the skin has a face on a room's air: it stays)
        n6 = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
        for b in g.blocks:
            cs = [tuple(int(v) for v in c) for c in b.cells()]
            row = next((s_ for s_ in (1, -1) if all(span(c) and c[ka] == cuts[s_] for c in cs)), None)
            if row is None:
                continue
            if not all(out_cell(_add(c, tuple(ue))) or out_cell(_add(c, tuple(-x for x in ue))) for c in cs):
                continue
            if any(_add(c, d) in aired for c in cs for d in n6):
                continue
            side = 1 if cuts[row] > hc + 0.25 else -1 if cuts[row] < hc - 0.25 else 0
            if side and (both or side == row):           # (two cut rows: each lifts what's on its own side)
                lift.update({c: side for c in cs})

    # smooth: the hull's profile ends on a cut row (the keel's and the roof's edge: a 1:2 tip, the slope inside it):
    # that edge moves out with its side, as the flanges and the nose's corner tips do, and the cells it leaves carry
    # on the profile from inside it (_sweep: the first full-faced piece's face held), so the section widens without a
    # half block's step (the owner, 2026-11-19: the Lormar's practice for the growth's angled armour). The edge: from
    # the cut row inward, the single-cell armour whose face toward the gap isn't full (EDGE pieces at most), open space
    # beyond it; each of its faces on a room's air sealed by it and by the profile that fills behind it
    edge, landed_edge, landed_edge_from = {}, set(), set()
    if smooth and not both:
        from .lib import armorfit as _af
        fit0 = _af.Fitter()
        aired_ = set(airres["room_of"])
        space0 = set(airres["space"]) | open_
        ek = [0, 0, 0]
        ek[ka] = 1
        for b in g.blocks:
            cs = b.cells()
            c = tuple(int(v) for v in cs[0])
            if len(cs) != 1 or not span(c) or c in lift or b.subtype not in fit0.all:
                continue
            s_ = 1 if c[ka] > mid else -1
            if c[ka] != cuts[s_]:
                continue
            o = _occ(fit0, b)
            if o is None or np.take(o.reshape((_af.N,) * 3), _af.N - 1 if s_ > 0 else 0, axis=ka).mean() >= 0.9:
                continue                                  # (a full face: the hull goes on beyond it, as before)
            ahead_ = _add(c, tuple(ek), s_)
            if ahead_ in g.occ or ahead_ not in space0:
                continue
            run, x, inner = [c], c, None
            while True:                                   # (inward: the rest of the edge, then the profile behind)
                x = _add(x, tuple(ek), -s_)
                nb = g.occ.get(x)
                if nb is None or len(nb.cells()) != 1 or _occ(fit0, nb) is None or not span(x) or x in lift:
                    break
                o_ = _occ(fit0, nb).reshape((_af.N,) * 3)
                if np.take(o_, _af.N - 1 if s_ > 0 else 0, axis=ka).mean() >= 0.9:
                    inner = nb
                    break
                if len(run) >= EDGE:
                    break
                run.append(x)
            if inner is None:
                continue
            fill = _sweep(_occ(fit0, inner), ka, s_).reshape((_af.N,) * 3)

            def seals(o_, d):                             # (the fill's face toward d full, as the lattice samples it)
                k_ = int(np.argmax(np.abs(d)))
                return np.take(o_, _af.N - 1 if d[k_] > 0 else 0, axis=k_).mean() >= 0.85
            if any(_add(x, d) in aired_ and not (air.seals(g.occ[x], x, d) and seals(fill, d)) for x in run
                   for d in N6):
                continue
            for x in run:
                lift[x] = s_
                landed_edge.add(_add(x, tuple(ek), by * s_))
                landed_edge_from.add(x)
            edge[run[-1]] = inner

    def side_of(c):
        c = tuple(int(v) for v in c)
        if c in lift:
            return lift[c]
        return 1 if c[ka] > mid else -1

    def beyond(c):
        if tuple(int(v) for v in c) in lift:
            return True
        s = side_of(c)
        return span(c) and (c[ka] - cuts[s]) * s > 0

    def wside(cs):                                        # (the side a block moving out whole goes: its cells beyond)
        return side_of(next((c for c in cs if beyond(c)), None) or next(c for c in cs if span(c)))

    # a block straddling the span's end whose cells inside it lie beyond the cut (a magnetic-plate piston beside the
    # helm, a side thruster) moves out whole, with what it carries; the cells it leaves outside the span take armour
    whole, kept = set(), set()
    for b in g.blocks:
        cs = b.cells()
        inn = [span(c) for c in cs]
        if any(inn) and not all(inn) and all(beyond(c) for c in cs if span(c)):
            if b.lib.get("family") == "mechanisms" or b.type == "Thrust" or cells is None:
                whole.add(id(b))                          # (a piston: out with what it carries; a thruster: out with
                                                          # its side, its flame clear of the side moved out)
            else:
                kept.add(id(b))                           # (a widened room's neighbour, a side thruster: it stays
                                                          # where it is, its in-span cells hull)
        elif b.type == "Thrust" and all(inn) and any(beyond(c) for c in cs) and not all(beyond(c) for c in cs):
            # a thruster crossing the cut, its flame facing out that way (flush with the roof, the cut row its body):
            # out whole with the skin it's mounted in (the owner, 2026-11-19: "the thrusters should move with the
            # hull/skin when it grows"), the cell it leaves on the cut row hull
            from .analyze.model import DIRS as _D
            fv_ = np.rint(b.R @ np.array(_D["Forward"], float)).astype(int)
            s_out = side_of(next(c for c in cs if beyond(c)))
            if fv_[ka] == s_out:
                whole.add(id(b))
    # a thruster just past the span's end, under the end's chamfer (within its run of stations), its flame facing out
    # the way its side grows and the skin beside it at the end station moving out: out with the skin too, so its
    # nozzle stays flush with the grown face, not sunk in a pit the chamfer wraps round its flame (the owner,
    # 2026-11-20: "the top/bottom thrusters are sunk into the armor again"; the IV's production and stern ends)
    from .analyze.model import DIRS as _D2
    run_ = max(1, int(smooth) * by) if smooth else 1
    end_movers = set()
    for b in g.blocks:
        if b.type != "Thrust" or id(b) in whole or id(b) in kept:
            continue
        cs = [tuple(int(v) for v in c) for c in b.cells()]
        if any(span(c) for c in cs):
            continue
        fv_ = tuple(int(x) for x in np.rint(b.R @ np.array(_D2["Forward"], float)))
        s_ = fv_[ka]
        if not s_ or any(fv_[i] for i in range(3) if i != ka):
            continue
        noz = max(cs, key=lambda c: c[ka] * s_)
        if _add(noz, fv_) not in open_:
            continue                                      # (its flame doesn't leave the hull's outer face)
        near = None
        for end, dl in ((lo_l, -1), (hi_l, 1)):
            if all(1 <= (c[kl] - end) * dl <= run_ for c in cs):
                near = end
        if near is None:
            continue
        x_ = list(noz)
        x_[kl] = near
        x_ = tuple(x_)                                    # (the end station's cell level with its nozzle: the outer
        if not (x_ in g.occ and beyond(x_) and side_of(x_) == s_ and _add(x_, fv_) not in g.occ):   # skin there,
            continue                                      # moving out its way; else it isn't in the chamfer's pit)
        end_movers.add(id(b))
        lift.update({c: s_ for c in cs})
    if stay is not None:                                  # (blocks a widened room keeps where they are: the
        kept |= {id(b) for b in g.blocks if stay(b) and any(span(c) for c in b.cells())}   # cockpit's consoles)
    kept_cells = {tuple(int(v) for v in c) for b in g.blocks if id(b) in kept for c in b.cells()}
    for b in g.blocks:
        cs = b.cells()
        inn = [span(c) for c in cs]
        if id(b) in whole or id(b) in kept:
            continue
        if any(inn) and not all(inn) and any(beyond(c) for c in cs if span(c)):
            raise ValueError("%s crosses the bulge's end (station %d..%d): a bulge there would part it" % (
                b.key, lo_l, hi_l))
        out_ = [beyond(c) for c in cs]
        if any(out_) and not all(out_):
            raise ValueError("%s crosses the bulge's cut (%s %d): a bulge there would part it" % (
                b.key, "xyz"[ka], cuts[side_of(cs[0])]))
    tree = ET.parse(path)
    root = tree.getroot()
    grids = list(root.iter("CubeGrid"))
    main = grids[g.index]
    blocks_x = list(main.find("CubeBlocks"))
    elem = {id(b): e for b, e in zip(g.blocks, blocks_x)}
    rng = random.Random(lo_l * 31 + hi_l)
    used = {e.text for e in root.iter("EntityId") if e.text}
    old_ids = set(used)                                   # (the source's blocks: _drop_loose leaves them be)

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
    room_cells = room(cuts, by) if room is not None else None
    # the moves resolved first (a widened room's bulge): a block that would land on one that stays stays too (armour
    # is dropped instead: the staying block fills that hull cell), until nothing changes
    dropped = set()
    if True:                                              # (every bulge: a whole move that lands on what stays)
        def dest(b):
            cs = b.cells()
            s_ = wside(cs) if id(b) in whole else side_of(cs[0])
            out_ = []
            for c in cs:
                x = [int(v) for v in c]
                x[ka] += by * s_
                out_.append(tuple(x))
            return out_
        movers = [b for b in g.blocks if id(b) not in kept and (all(beyond(c) for c in b.cells()) or id(b) in whole)]
        mover_ids = {id(b) for b in movers}
        static_cells = {tuple(int(v) for v in c) for b in g.blocks if id(b) not in mover_ids for c in b.cells()}
        changed_ = True
        while changed_:
            changed_ = False
            for b in movers:
                if id(b) in kept or id(b) in dropped:
                    continue
                if any(x in kept_cells or (id(b) in whole and x in static_cells) for x in dest(b)):
                    if len(b.cells()) == 1 and b.lib.get("family") in ("light armour", "heavy armour", "armour panels"):
                        dropped.add(id(b))
                    else:
                        kept.add(id(b))
                        kept_cells |= {tuple(int(v) for v in c) for c in b.cells()}
                    changed_ = True
    left = []                                              # (the cells whole-moved blocks leave outside the span)
    landed_all = set()
    for b, e in zip(g.blocks, blocks_x):
        cs = b.cells()
        if id(b) in dropped:
            main.find("CubeBlocks").remove(e)             # (hull where a staying block now stands)
            continue
        if id(b) in kept:
            continue
        if all(beyond(c) for c in cs) or id(b) in whole:
            s_ = wside(cs) if id(b) in whole else side_of(cs[0])
            dest_ = []
            for c in cs:
                x = [int(v) for v in c]
                x[ka] += by * s_
                dest_.append(tuple(x))
            if any(x in kept_cells for x in dest_):
                if len(cs) == 1 and b.lib.get("family") in ("light armour", "heavy armour", "armour panels"):
                    main.find("CubeBlocks").remove(e)     # (hull where a kept block now stands: it fills the cell)
                    continue
                raise ValueError("%s would move onto %s, which stays where it is" % (b.key, dest_))
            stretch._shift_vec(stretch._min(e), ka, by * s_)
            moved += 1
            landed_all.update(dest_)
            if id(b) in whole:
                left += [tuple(int(v) for v in c) for c in cs if not span(c) or not beyond(c)]
            elif id(b) in end_movers:                     # (the cells it leaves under the chamfer: hull)
                left += [tuple(int(v) for v in c) for c in cs]
    # a block that stays (beyond the cut, in the span) leaves the place it would have gone to empty: hull there
    for b in g.blocks:
        if id(b) not in kept:
            continue
        for c in b.cells():
            if not beyond(c):
                continue
            x = [int(v) for v in c]
            x[ka] += by * side_of(c)
            x = tuple(x)
            if x not in landed_all and x not in kept_cells and (room_cells is None or x not in room_cells):
                left.append(x)
    if left:
        landed = set()
        for b in g.blocks:
            if id(b) in whole:
                s_ = wside(b.cells())
                for c in b.cells():
                    x = [int(v) for v in c]
                    x[ka] += by * s_
                    landed.add(tuple(x))
        cube = next((b for b in g.blocks if b.subtype in ("LargeBlockArmorBlock", "LargeHeavyBlockArmorBlock")), None)
        for c in left:
            if c in landed or c in landed_all or cube is None:
                continue
            if smooth:                                    # (only where the cell was embedded, four or more of its
                own = g.occ.get(c)                        # six neighbours filled, as build mode backfills: a piston
                n_full = sum(1 for d in N6 if g.occ.get(_add(c, d)) is not None   # standing out ahead of the nose
                             and g.occ.get(_add(c, d)) is not own)                # leaves open space)
                if n_full < 4:
                    continue
            near = [g.occ.get(_add(c, d)) for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]
            like = next((x for x in near if x is not None and x.lib.get("family") in ("light armour", "heavy armour")
                         and id(x) not in whole), cube)
            new.append(put(elem[id(like)], c, sub="LargeBlockArmorBlock", fwd="Forward", up="Up"))
            copied += 1
    # the cut's slice copied into the cells the side left (single-cell blocks; the rest of the slice stays air)
    from .lib import armorfit
    fit_ = armorfit.Fitter() if smooth else None
    space_all = set(airres["space"]) | open_
    swept = 0
    for b in g.blocks:
        cs = b.cells()
        if len(cs) != 1 or not span(cs[0]) or cs[0][ka] not in (cuts[1], cuts[-1]) or tuple(
                int(v) for v in cs[0]) in lift:
            continue                                      # (a lifted piece moved out, not copied)
        allowed = copy_fams if copy_fams is not None else (STRUCT if axis == "height" else None)
        door = b.type in ("Door", "AirtightSlideDoor", "AdvancedDoor", "AirtightHangarDoor")
        if smooth and not door and not (gap_piece is not None and gap_piece(b)) and any(
                _add(cs[0], d) in space_all and _add(cs[0], d) not in g.occ for d in N6):
            prof = _profile(g, fit_, b, cs[0], ka)        # (the hull's skin: its profile swept across the gap)
            if prof is not None:
                src_b, occ = prof
                for s_ in ((1, -1) if both else (1 if cs[0][ka] == cuts[1] else -1,)):
                    tgt = _sweep(occ, ka, s_)                 # (its face toward the gap, held across it)
                    if not tgt.any():
                        continue
                    sub_, f_, u_, _ = fit_.fit(tgt)
                    for i in range(1, by + 1):
                        cell = list(cs[0])
                        cell[ka] += i * s_
                        if tuple(cell) in kept_cells or (room_cells is not None and tuple(cell) in room_cells):
                            continue
                        new.append(put(elem[id(src_b)], tuple(cell), sub=sub_, fwd=f_, up=u_))
                        copied += 1
                        swept += 1
                continue
        if allowed is not None and b.lib.get("family") not in allowed and not door:
            above_ = tuple(int(cs[0][i]) + int(u[i]) for i in range(3))
            if stations is not None and room_cells is None and above_ in airres["room_of"]:
                # (a station range's middle: what's under a room's air there (the walkway's conveyor block) is its
                # floor: the gap beside it takes armour, so the floor goes on and what moved out stays reachable)
                like = next((x for x in (g.occ.get(_add(cs[0], d)) for d in N6)
                             if x is not None and x.lib.get("family") in ("light armour", "heavy armour")), None)
                if like is not None:
                    for s in ((1, -1) if both else (1 if cs[0][ka] == cuts[1] else -1,)):
                        for i in range(1, by + 1):
                            cell = list(cs[0])
                            cell[ka] += i * s
                            if tuple(cell) in kept_cells or tuple(cell) in landed_all:
                                continue
                            new.append(put(elem[id(like)], tuple(cell), sub="LargeBlockArmorBlock", fwd="Forward",
                                           up="Up"))
                            copied += 1
                continue
            if room_cells is not None:                    # (a widened room's bulge: the gap beside such a block,
                like = next((x for x in (g.occ.get(_add(cs[0], d)) for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0),
                                                                              (0, -1, 0), (0, 0, 1), (0, 0, -1)))
                             if x is not None and x.lib.get("family") in ("light armour", "heavy armour")), None)
                piece = gap_piece(b) if gap_piece is not None else None
                for s in ((1, -1) if both else (1 if cs[0][ka] == cuts[1] else -1,)):   # outside the room, is
                    for i in range(1, by + 1):            # hull: armour, not a pocket of air)
                        cell = list(cs[0])
                        cell[ka] += i * s
                        if tuple(cell) in kept_cells or tuple(cell) in room_cells:
                            continue
                        tmpl = like or next((x for x in g.blocks if x.type == "CubeBlock"), None)
                        if piece is not None and tmpl is not None:   # (a helm's straight canopy piece: its row
                            new.append(put(elem[id(tmpl)], tuple(cell), sub=piece[0], fwd=piece[1], up=piece[2]))
                            copied += 1                       # goes on)
                        elif like is not None:
                            new.append(put(elem[id(like)], tuple(cell), sub="LargeBlockArmorBlock",
                                           fwd="Forward", up="Up"))
                            copied += 1
            continue                                      # (a light, a machine: once is enough; air beside)
        c = cs[0]
        if door and allowed is not None:                  # a bulkhead's door: its wall goes on across the gap
            like = next((x for x in (g.occ.get(_add(c, d)) for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0),
                                                                   (0, 0, 1), (0, 0, -1)))
                         if x is not None and x.lib.get("family") in ("light armour", "heavy armour")), None)
            if like is None:
                continue
            for s in ((1, -1) if both else (1 if c[ka] == cuts[1] else -1,)):
                for i in range(1, by + 1):
                    cell = list(c)
                    cell[ka] += i * s
                    if tuple(cell) not in kept_cells:
                        new.append(put(elem[id(like)], tuple(cell), sub="LargeBlockArmorBlock", fwd="Forward",
                                       up="Up"))
                    copied += 1
            continue
        for s in ((1, -1) if both else (1 if c[ka] == cuts[1] else -1,)):
            for i in range(1, by + 1):
                cell = list(c)
                cell[ka] += i * s
                if tuple(cell) not in kept_cells:
                    new.append(put(elem[id(b)], tuple(cell)))
                copied += 1
    # smooth: the cells an edge piece left, the profile inside it carried on (above)
    for c, inner in edge.items():
        s_ = lift[c]
        sub_, f_, u_, _ = fit_.fit(_sweep(_occ(fit_, inner), ka, s_))
        for i in range(by):
            cell = list(c)
            cell[ka] += i * s_
            cell = tuple(cell)
            if cell in kept_cells or (room_cells is not None and cell in room_cells):
                continue
            new.append(put(elem[id(inner)], cell, sub=sub_, fwd=f_, up=u_))
            copied += 1
            swept += 1
    # smooth: a block of more than one cell at the cut (the drill's ore detector under the helm, through the nose)
    # isn't copied, but the gap beside each of its cells is filled: flush with its face in the skin, hull inside
    if smooth:
        for b in g.blocks:
            cs = [tuple(int(v) for v in c) for c in b.cells()]
            if len(cs) < 2 or id(b) in whole or id(b) in kept or any(c in lift for c in cs):
                continue
            for c0 in cs:
                if not span(c0) or c0[ka] not in (cuts[1], cuts[-1]):
                    continue
                if any(_add(c0, d) in space_all and _add(c0, d) not in g.occ for d in N6):
                    prof = _profile(g, fit_, b, c0, ka)
                else:                                     # (inside: hull, painted as the armour beside it)
                    like = next((x for x in (g.occ.get(_add(c0, d)) for d in N6) if x is not None
                                 and x.type == "CubeBlock" and x.lib.get("family") in ("light armour", "heavy armour")),
                                None)
                    prof = (like, np.ones(len(fit_.occ[0]), bool)) if like is not None else None
                if prof is None:
                    continue
                src_b, occ = prof
                for s_ in ((1, -1) if both else (1 if c0[ka] == cuts[1] else -1,)):
                    tgt = _sweep(occ, ka, s_)
                    if not tgt.any():
                        continue
                    sub_, f_, u_, _ = fit_.fit(tgt)
                    for i in range(1, by + 1):
                        cell = list(c0)
                        cell[ka] += i * s_
                        cell = tuple(cell)
                        if cell in kept_cells or (room_cells is not None and cell in room_cells):
                            continue
                        new.append(put(elem[id(src_b)], cell, sub=sub_, fwd=f_, up=u_))
                        copied += 1
                        swept += 1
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
        if (cs[0][ka] - cuts[side_of(cs[0])]) * side_of(cs[0]) > by or tuple(int(v) for v in cs[0]) in landed_edge:
            continue                                      # (a block further out moved into its cell)
        if room_cells is not None and tuple(int(v) for v in cs[0]) in room_cells:
            continue                                      # (a widened room's own cell: it opens)
        if cs[0] in copied_cells or b.lib.get("family") not in ("light armour", "heavy armour", "armour panels",
                                                                 "walls and pillars"):
            continue
        new.append(put(elem[id(b)], cs[0]))
        copied += 1
    # the ends: the cell beside the moved side, fore and aft of the span, where the old side goes on: a chamfer
    fit = fit_ or armorfit.Fitter()
    lat = armorfit.lattice()                               # voxel centres of a cell, 0..1 on each axis
    chamfers = 0
    flame = _flames(g, kept, dropped, whole, beyond, wside, ka, by)
    flamed = 0
    kept_cells_all = kept_cells if cells is not None else set()
    moved_cells = {}
    for b in g.blocks:
        cs = b.cells()
        if all(beyond(c) for c in cs) and len(cs) == 1 and b.lib.get("family") in ("light armour", "heavy armour"):
            moved_cells[cs[0]] = b
    def holds(x):                                         # the old side's line going on there (smooth: a block that
        ob = g.occ.get(tuple(x))                          # stays, not a piston that moves out whole; a thruster that
        if ob is None:                                    # stays holds it, its flame then keeping the cell open)
            return False
        if not smooth:
            return True
        return id(ob) not in whole and not all(beyond(q) for q in ob.cells())
    for c, b in moved_cells.items():
        s = side_of(c)
        if not any(_add(c, tuple(int(x) for x in (av * s))) in open_ for _ in (0,)) and \
                _add(c, tuple(int(x) for x in av * s)) in g.occ:
            continue                                      # (not the outer face of the side)
        for end, dl in ((lo_l, -1), (hi_l, 1)):
            if c[kl] != end:
                continue
            old_line = list(c)
            old_line[kl] += dl
            if not holds(old_line):
                continue
            # the wedge over the whole step (by cells across, one along: a 2:1 base and tip when the step is 2):
            # full along the third axis, in the length-width plane from the old line out to the new one; smooth:
            # one plane `smooth` cells along for each cell of step (2: the 1:2 pieces, Slope2Base and Tip)
            pts = np.asarray(lat, float) + 0.5               # 0..1 across the cell
            run = max(1, int(smooth) * by) if smooth else 1
            for j in range(1, run + 1):
                if j > 1:                                 # (the old side goes on that far, or the wedge stops)
                    ol = list(c)
                    ol[kl] += j * dl
                    if not holds(ol):
                        break
                for i in range(1, by + 1):
                    gap = list(c)
                    gap[ka] += i * s
                    gap[kl] += j * dl
                    gap = tuple(gap)
                    if gap in g.occ or gap in kept_cells_all or gap in landed_all:
                        continue                          # (a thruster moved out under the chamfer stands there)
                    if gap in flame:                      # (a thruster's flame: clear, as the build's rule keeps it;
                                                          # a light's or a camera's face)
                        flamed += 1
                        continue
                    wv = pts[:, ka] if s > 0 else 1 - pts[:, ka]   # 0 inner face .. 1 outer face, across this cell
                    lv = pts[:, kl] if dl < 0 else 1 - pts[:, kl]  # 0 far end .. 1 the bulge's end, along
                    along = (j - 1) + (1 - lv)            # the distance from the bulge's end, cells
                    target = (i - 1 + wv) <= by * (1 - along / run)
                    if smooth and i == by and _occ(fit, b) is not None:   # (in line with the moved piece: its
                        target = target & _sweep(_occ(fit, b), kl)        # section, the wedge cut to it: the keel's
                    if not target.any():                                  # edge slope's chamfer a corner, no cube)
                        continue
                    sub, fwd, up, miss = fit.fit(target)
                    new.append(put(elem[id(b)], gap, sub=sub, fwd=fwd, up=up))
                    chamfers += 1
    cb = main.find("CubeBlocks")
    for e in new:
        cb.append(e)
    for v in main.iter("Vector3I"):                      # group cells
        cell = [int(v.findtext(a) or 0) for a in "XYZ"]
        if beyond(cell):
            v.find("XYZ"[ka]).text = str(cell[ka] + by * side_of(cell))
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
        if sg.parent is not g or sg.joint is None or not (all(beyond(c) for c in sg.joint.cells())
                                                           or id(sg.joint) in whole):
            continue
        step_w = R0w @ (Rw @ (np.eye(3)[ka] * by * side_of(sg.joint.cells()[0]) * g.size))
        for x in subtree(sg):
            p = grids[x.index].find("PositionAndOrientation/Position")
            v = np.array([float(p.get(a)) for a in "xyz"]) + step_w
            for a, xx in zip("xyz", v):
                p.set(a, repr(float(xx)))
            shifted += 1
    label = zone or "stations %d..%d" % (lo_l, hi_l)
    dest = os.path.join(work, "bulge-%s-%d%s%s" % (label.replace(" ", "_").replace("..", "-"), by,
                                                 "-h" if axis == "height" else "", "-s%d" % smooth if smooth else ""))
    os.makedirs(dest, exist_ok=True)
    out = os.path.join(dest, "bp.sbc")
    tree.write(out, encoding="utf-8", xml_declaration=True)
    _carry(prev, dest, ka, cuts, mid, span, by, zone)
    squared = _seal_ends(out, g.index, kl, lo_l, hi_l, ka, cuts[-1] - by, cuts[1] + by, smooth)
    if zone is None:                                      # (a station range's ends may meet a room: its air held)
        squared += _seal_room_ends(out, g.index, kl, lo_l, hi_l, ka, cuts, by,
                                   {c for c in airres["room_of"] if not lo_l <= c[kl] <= hi_l})
    edge_cells = {c for c in lift if c in landed_edge_from}
    n_edge = len(edge_cells)
    n_stick = len({id(g.occ[c]) for c in lift if c not in edge_cells})
    if room is not None:                                  # a room widened (cockpit()): its every face held
        squared += _seal_room(out, g.index, room_cells, ka, by, mid)
    loose = _drop_loose(out, g.index, old_ids)
    clash = stretch._overlaps(out)
    if clash:
        raise ValueError("%s: the bulge puts two blocks in one cell (%s)" % (model.name, clash[:3]))
    # (height: a deck running through the section steps up inside it until the production layout's aisle catwalk
    # carries the walk across, so the walk is held to the build's own check, not here)
    after_g = Model("file:" + out).grids[g.index]
    _follow_blocks(prev, dest, g, after_g)
    parted = _parted_joints(g, after_g)
    if parted:                                            # (the lines the bulge parted: rejoined at build, as a
        side_f = os.path.join(dest, "stretch.json")       # stretch's are: adjust._rejoin)
        side = json.load(open(side_f, encoding="utf-8"))
        side["rejoin"] = (side.get("rejoin") or []) + [p for p in parted if p not in (side.get("rejoin") or [])]
        json.dump(side, open(side_f, "w", encoding="utf-8"), indent=1)
    ok, lines = verify.variant_check(out, path, grow=True, networks=False, walk=axis != "height")
    if not ok:
        raise ValueError("%s: the bulge changed what a stretch must keep (%s)" % (
            model.name, "; ".join(l.strip() for l in lines if "(source" in l)))
    return out, ("the %s section bulged +%d %s (stations %d..%d along %s): %d blocks moved out, %d copied into the "
                 "gap, %d chamfers at its ends, %d grids moved" % (
                     label, by,
                     ("up and down (the middle layer at %s %d)" % ("xyz"[ka], cuts[1]) if both else
                                         "up and down (up from %s %d, down from %d: the floor kept level)" % (
                                             "xyz"[ka], cuts[1], cuts[-1])) if axis == "height"
                     else "a side", lo_l, hi_l, "xyz"[kl], moved, copied, chamfers, shifted)) + (
        "; %d placed pieces that joined nothing (no face with mount points met another) dropped" % loose
        if loose else "") + (
        "; %d chamfer cells left open in a thruster's flame or before a light's or camera's face" % flamed
        if flamed else "") + (
        "; smooth %d: %d gap cells fitted to the swept skin, chamfers %d cells along a cell of step" % (
            smooth, swept, max(1, int(smooth))) if smooth else "") + (
        "; %d pieces sticking out on a cut row moved out with their half of the hull" % n_stick
        if n_stick else "") + (
        "; the hull's edge moved out with its side in %d rows (%d pieces), the profile inside it carried on" % (
            len(edge), n_edge) if edge else "") + (
        "; %d slopes at its ends made full cubes (the step's face)" % squared if squared else "") + (
        "; %d conveyor joints it parted, to rejoin at build" % len(parted) if parted else "")


def _joined(b, nb):
    """Whether blocks b and nb meet port to port."""
    occ = {tuple(int(v) for v in c) for c in nb.cells()}
    for cell, v, _ in b.ports():
        n = tuple(int(cell[i] + v[i]) for i in range(3))
        if n in occ and any(tuple(int(x) for x in c2) == n and tuple(-x for x in v2) == tuple(v)
                            for c2, v2, _ in nb.ports()):
            return True
    return False


def _follow_blocks(prev, dest, before, after):
    """stretch.json's cells (a filled floor's cells, the ends of the lines to rejoin) moved with the blocks that stood
    there (by entity id), where _carry's rule (a cell beyond the cut moves out) misses how the block moved: a piece
    lifted out with its half of the hull, an edge moved with its side. Cells with no single block to follow keep
    _carry's place."""
    try:
        one = json.load(open(os.path.join(prev, "stretch.json"), encoding="utf-8"))
        two = json.load(open(os.path.join(dest, "stretch.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return
    by_id = {}
    for b in after.blocks:
        if getattr(b, "eid", None):
            by_id.setdefault(b.eid, []).append(b)

    def follow(c, carried):
        b = before.occ.get(tuple(int(v) for v in c))
        a = by_id.get(getattr(b, "eid", None)) if b is not None else None
        if not a or len(a) > 1:
            return carried
        d = [int(a[0].cells()[0][i]) - int(b.cells()[0][i]) for i in range(3)]
        return [int(c[i]) + d[i] for i in range(3)]
    if len(one.get("fill") or []) == len(two.get("fill") or []):
        two["fill"] = [follow(c, c2) for c, c2 in zip(one.get("fill") or [], two.get("fill") or [])]
    if len(one.get("rejoin") or []) == len(two.get("rejoin") or []):
        two["rejoin"] = [[follow(a, a2), follow(b, b2)]
                         for (a, b), (a2, b2) in zip(one.get("rejoin") or [], two.get("rejoin") or [])]
    json.dump(two, open(os.path.join(dest, "stretch.json"), "w", encoding="utf-8"), indent=1)


def _parted_joints(before, after):
    """The conveyor joints of a grid that a reshaping parted: two blocks that met port to port before and both stand
    after (by entity id), no longer meeting. [[a cell, b cell]] in the after grid's cells (stretch.json "rejoin")."""
    by_id = {}
    for b in after.blocks:
        if getattr(b, "eid", None):
            by_id.setdefault(b.eid, []).append(b)
    occ = before.occ
    out, seen = [], set()
    for b in before.blocks:
        if not getattr(b, "eid", None) or not b.ports():
            continue
        for cell, v, _ in b.ports():
            n = tuple(int(cell[i] + v[i]) for i in range(3))
            nb = occ.get(n)
            if nb is None or nb is b or not getattr(nb, "eid", None) or (nb.eid, b.eid) in seen:
                continue
            if not any(tuple(int(x) for x in c2) == n and tuple(-x for x in v2) == tuple(v) for c2, v2, _ in nb.ports()):
                continue
            seen.add((b.eid, nb.eid))
            a2, b2 = by_id.get(b.eid), by_id.get(nb.eid)
            if not a2 or not b2 or len(a2) > 1 or len(b2) > 1 or _joined(a2[0], b2[0]):
                continue
            pair = sorted([[int(x) for x in a2[0].cells()[0]], [int(x) for x in b2[0].cells()[0]]])
            if pair not in out:
                out.append(pair)
    return out


CUBE = {"light armour": "LargeBlockArmorBlock", "heavy armour": "LargeHeavyBlockArmorBlock"}


def cockpit(src, width, out_root=None, smooth=SMOOTH):
    """The cockpit's room widened to `width` cells inside (the owner, 2026-11-18: the OFSV IV's cockpit as wide as the
    old IV references measure, 5 cells, room for crew stations beside the pilot; a knob): the bow-most cockpit's room
    found, the hull bulged out around it by half the difference each side over the room's stations, the room's own
    middle column copied into the gap only as structure and glass (floor, ceiling, the canopy: never the helm), the
    side walls, canopy corners and what they carry moved out. (path, note); the source unchanged when it's wide enough.
    smooth (bulge()'s): from 1 the bulge reaches through the nose ahead of the helm too (the owner, 2026-11-19: the
    nose's 1:2 tips widen with it, the corner tips out at the new edges like the flanges, the gap the tip in front
    of the helm swept across), its skin fitted. ValueError as bulge()."""
    from . import design as design_mod
    from .paths import BUILD
    name = convert.work_name(src)
    path = design_mod.source_blueprint(src, os.path.join(out_root or os.path.join(BUILD, "designs"), name, "source"))
    m = Model("file:" + path)
    g = m.main
    f, u, r = (np.array([int(x) for x in v]) for v in ship_axes(frame.analyse(m)))
    cps = [b for b in g.blocks if b.type == "Cockpit" and (b.lib.get("family") or "").startswith("cockpits")]
    if not cps:
        raise ValueError("no cockpit to widen")
    cp = max(cps, key=lambda b: max(int(np.dot(c, f)) for c in b.cells()))
    cc = {tuple(int(x) for x in c) for c in cp.cells()}
    n6 = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
    near = cc | {_add(c, d) for c in cc for d in n6}
    rm = next((set(map(tuple, rr)) for rr in air.analyse(m)["rooms"] if set(map(tuple, rr)) & near), None)
    if not rm:
        raise ValueError("the cockpit (%s) has no room of its own to widen" % cp.subtype)
    lv = int(np.dot(next(iter(cc)), u))
    ws = [int(np.dot(c, r)) for c in rm if int(np.dot(c, u)) == lv] or [int(np.dot(c, r)) for c in rm]
    have = max(ws) - min(ws) + 1
    by = -(-(int(width) - have) // 2)
    if by <= 0:
        return path, "the cockpit's room is %d cells wide already (%d asked)" % (have, width)
    struct = {"light armour", "heavy armour", "armour panels", "walls and pillars", "floors and structural", "windows"}
    # a corridor piece in the room (the III's nook behind its console: closed on its sides) opens into floor: the
    # room's widened cells join it (its floor and ceiling are the hull's own pieces above and below)
    corr = [b for b in g.blocks if (b.lib.get("family") == "corridors and passages" or "Corridor" in (b.subtype or ""))
            and all(tuple(int(v) for v in c) in rm for c in b.cells())]      # (the Signal corridor light too)
    if corr:
        tree = ET.parse(path)
        cbx = list(tree.getroot().iter("CubeGrid"))[g.index].find("CubeBlocks")
        gone = {id(b) for b in corr}
        for b, e in zip(g.blocks, list(cbx)):
            if id(b) in gone:
                cbx.remove(e)
        opened = os.path.join(os.path.dirname(path), "..", "cockpit-open")
        os.makedirs(opened, exist_ok=True)
        path = os.path.normpath(os.path.join(opened, "bp.sbc"))
        tree.write(path, encoding="utf-8", xml_declaration=True)
        for side in ("grow.json", "stretch.json", "zones.json", "manual.json"):
            f_ = os.path.join(os.path.dirname(design_mod.source_blueprint(src, os.path.join(
                out_root or os.path.join(BUILD, "designs"), name, "source"))), side)
            if os.path.exists(f_):
                import shutil
                shutil.copy2(f_, os.path.join(opened, side))
        src = "file:" + path
    kw_ = int(np.argmax(np.abs(r)))

    def room(cuts, by_):
        """The widened room: its cells, and copies of the cut column's out to the moved walls."""
        out_ = set()
        for c in rm:
            c = tuple(int(v) for v in c)
            b_ = g.occ.get(c)
            if b_ is not None and b_.type in ("Door", "AirtightSlideDoor", "AdvancedDoor", "AirtightHangarDoor"):
                continue                                  # (the door's row is the bulkhead: wall across the gap)
            out_.add(c)
            if c in cc and straight is not None:
                continue                                  # (the helm's row goes on as helm pieces: gap_piece)
            if c[kw_] == cuts[1]:
                for s_ in (1, -1):
                    for i in range(1, by_ + 1):
                        x = list(c)
                        x[kw_] += i * s_
                        out_.add(tuple(x))
        return out_
    ku = int(np.argmax(np.abs(u)))
    lv_lo = min(c[ku] for c in rm | cc)
    doors_ = {tuple(int(v) for v in c) for c in rm
              if g.occ.get(c) is not None and g.occ[c].type in ("Door", "AirtightSlideDoor", "AdvancedDoor")}
    span = rm | cc                                        # (the door's row too: its bulkhead goes on as wall)
    if smooth:                                            # the nose ahead of the helm, to the bow
        fv = tuple(int(x) for x in f)
        for c in cc:
            k = 1
            while _add(c, fv, k) in g.occ:
                span.add(_add(c, fv, k))
                k += 1
    span_cells = sorted(span)
    # a helm of a modular set (the Bridge Helm, the III's: its corners Bridge Corner 2x1 Base): the helm counts as skin
    # (the owner, 2026-11-19: "treat helm blocks like valid skin, so that when the cockpit is widened, it uses helm
    # blocks instead of armor"): its corners move out with the walls and the gap beside the helm takes the set's
    # straight canopy piece in the helm's pose (Bridge Floor; Bridge Floorless beside floorless corners)
    straight = None
    sets = [k for k in HELM_STRAIGHT if (cp.subtype or "").startswith(k)]
    if sets:
        corners = [b for b in g.blocks if (b.subtype or "").startswith(sets[0]) and b.type == "CubeBlock"]
        floorless = bool(corners) and all("Floorless" in (b.subtype or "") for b in corners)
        straight = (HELM_STRAIGHT[sets[0]][1 if floorless else 0], cp.fwd, cp.up)
    helm_at = (cp.subtype, tuple(int(v) for v in cp.min))   # (bulge reads the blueprint again: the helm by place)
    out, note = bulge(src, zone="cockpit", by=by, out_root=out_root, cells=span_cells, copy_fams=struct,
                      room=room, gap_piece=(lambda b: straight if (b.subtype, tuple(int(v) for v in b.min)) == helm_at
                                            else None) if straight else None, smooth=smooth,
                      stay=lambda b: ((b.type in ("Cockpit", "ButtonPanel") and (b.subtype or "").startswith(
                          "LargeBlockModularBridge")) or (straight is None and (b.subtype or "").startswith(
                              "LargeBlockModularBridge")) or b.type == "CryoChamber"))
                                          # (the helm and its consoles stay beside the pilot, the new floor opening
                                          # outboard of them; the cryo pods in the bulkhead's row stay reachable)
                                          # (the whole cross-section: the owner, 2026-11-18: the landing-gear and
                                          # side tool pistons move out to make room; the drill stays centred)
    return out, "the cockpit's room widened from %d to %d cells (%s): %s%s" % (
        have, have + 2 * by, cp.subtype, note.replace("the cockpit section ", ""),
        "; the helm row went on in %s (its corners moved out)" % straight[0] if straight else "")


# a helm's modular set: its subtype prefix -> its straight canopy piece (with a floor, floorless)
HELM_STRAIGHT = {"LargeBlockModularBridge": ("LargeBlockModularBridgeFloor", "LargeBlockModularBridgeEmpty")}


def _seal_room(out, gi, room, ka=None, by=0, mid=0.0):
    """A widened room held in: on each face of its cells that lets air out, the piece beyond (a slope, a corner: copied
    from the nose or the hull's edge into the gap) becomes a full cube, or an empty cell beyond takes one in its
    neighbour's colour. Returns how many."""
    from .analyze import air as air_mod
    m = Model("file:" + out)
    g = m.main
    tree = ET.parse(out)
    main = list(tree.getroot().iter("CubeGrid"))[gi]
    cb = main.find("CubeBlocks")
    elem = {id(b): e for b, e in zip(g.blocks, list(cb))}
    room = {tuple(int(v) for v in c) for c in room}
    n6 = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
    done, seen = 0, set()
    for c in sorted(room):
        if c in g.occ and g.occ[c].lib.get("airtight") is True:
            continue
        for d in n6:
            n = _add(c, d)
            if n in room or n in seen:
                continue
            b = g.occ.get(n)
            if b is None and c in g.occ and air_mod.seals(g.occ[c], c, d):
                continue                                  # (the room cell's own block seals that face: a helm's canopy)
            if b is None:
                like = next((g.occ[_add(n, d2)] for d2 in n6 if _add(n, d2) in g.occ
                             and g.occ[_add(n, d2)].lib.get("family") in CUBE and len(g.occ[_add(n, d2)].cells()) == 1),
                            None)
                if like is None:
                    continue
                e = copy.deepcopy(elem[id(like)])
                e.find("SubtypeName").text = CUBE[like.lib.get("family")]
                o = e.find("BlockOrientation")
                if o is not None:
                    o.set("Forward", "Forward")
                    o.set("Up", "Up")
                mn = e.find("Min")
                for a_, v in zip("xyz", n):
                    mn.set(a_, str(int(v)))
                eid = e.find("EntityId")
                if eid is not None:
                    eid.text = str(int(eid.text) + 7919 * (done + 1))
                cb.append(e)
            elif (ka is not None and len(b.cells()) == 1 and b.type in ("ReflectorLight", "InteriorLight")
                  and air_mod._open_between(g, n, c)):
                # a light under or over the widened room (the III's front lights under its cockpit's sides): it
                # moves out with the walls, its cell armour
                to = list(n)
                to[ka] += by * (1 if n[ka] > mid else -1)
                to = tuple(to)
                like = next((g.occ[_add(n, d2)] for d2 in n6 if _add(n, d2) in g.occ
                             and g.occ[_add(n, d2)].lib.get("family") in CUBE), None)
                if to in g.occ or like is None:
                    continue
                e = elem[id(b)]
                mn = e.find("Min")
                for a_, v in zip("xyz", to):
                    mn.set(a_, str(int(v)))
                e2 = copy.deepcopy(elem[id(like)])
                e2.find("SubtypeName").text = CUBE[like.lib.get("family")]
                o = e2.find("BlockOrientation")
                if o is not None:
                    o.set("Forward", "Forward")
                    o.set("Up", "Up")
                mn2 = e2.find("Min")
                for a_, v in zip("xyz", n):
                    mn2.set(a_, str(int(v)))
                eid = e2.find("EntityId")
                if eid is not None:
                    eid.text = str(int(eid.text) + 104729 * (done + 1))
                cb.append(e2)
            elif (len(b.cells()) == 1 and b.lib.get("family") in CUBE and b.subtype not in CUBE.values()
                  and air_mod._open_between(g, n, c)):
                e = elem[id(b)]
                e.find("SubtypeName").text = CUBE[b.lib.get("family")]
                o = e.find("BlockOrientation")
                if o is not None:
                    o.set("Forward", "Forward")
                    o.set("Up", "Up")
            else:
                continue
            seen.add(n)
            done += 1
    if done:
        tree.write(out, encoding="utf-8", xml_declaration=True)
    return done


N6 = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


def _profile(g, fit_, b, c, ka):
    """(the block whose element the gap's piece copies, its occupancy N^3 in the grid frame) of the skin at a cut's
    cell: an armour piece the fitter knows, its own; anything else in the skin (a machine at the cut: the drill's ore
    detector in a nose), a full cell, the hull's surface going on flush with its face (the armour beside it along
    the cut is the row's edge, a tip that moves out), painted as the armour nearest it along the cut's axis; None
    without such armour."""
    def occ_of(x):
        for f_, u_, o in fit_.all.get(x.subtype, ()):
            if f_ == x.fwd and u_ == x.up:
                return o
        return None
    if b.subtype in fit_.all:
        o = occ_of(b)
        return (b, o) if o is not None else None
    for k in (1, 2):
        for sg in (1, -1):
            n = list(c)
            n[ka] += k * sg
            x = g.occ.get(tuple(n))
            if x is not None and len(x.cells()) == 1 and x.subtype in fit_.all and x.type == "CubeBlock":
                return x, np.ones(len(fit_.occ[0]), bool)
    return None


EDGE = 3             # a hull edge's pieces moved out together at most (bulge, smooth: a 1:2 tip and its base, a slope)


def _occ(fit_, b):
    """A single-cell armour piece's occupancy (N^3, grid frame) as the fitter knows it, else None."""
    for f_, u_, o in fit_.all.get(b.subtype, ()):
        if f_ == b.fwd and u_ == b.up:
            return o
    return None


def _sweep(occ, ka, s=None):
    """An occupancy swept along a grid axis: its face toward the gap (side s along it) held across the gap, so the
    gap's piece meets the cut's piece face to face and the moved piece as the cut's piece did (stretch._extruded, the
    Lormar's continuous faces: the owner, 2026-11-19); s None: each line along the axis filled where at least half
    of it is."""
    from .lib.armorfit import N as N_
    o = np.asarray(occ, bool).reshape(N_, N_, N_)
    mean = np.broadcast_to(o.mean(axis=ka, keepdims=True) >= 0.5, o.shape)
    if s is None:
        return mean.reshape(-1)
    held = np.broadcast_to(np.take(o, N_ - 1 if s > 0 else 0, axis=ka)[(slice(None),) * ka + (None,)], o.shape)
    # the face held, unless it's empty or seals less than the line-by-line sweep across the gap (a tip's point
    # toward the gap: the gap would open the room)
    if not held.any():
        return mean.reshape(-1)
    for k in range(3):
        if k == ka:
            continue
        for i in (0, N_ - 1):
            if np.take(mean, i, axis=k).mean() >= 0.9 and np.take(held, i, axis=k).mean() < 0.9:
                return mean.reshape(-1)
    return held.reshape(-1)


FACING = ("InteriorLight", "ReflectorLight", "LightingBlock", "CameraBlock")   # (a face kept clear: _flames)


def _flames(g, kept, dropped, whole, beyond, wside, ka, by):
    """The cells ahead of every thruster's flame face (stages/adjust.FLAME deep, the build's clearance rule), and the
    cell before a light's or a camera's face (the owner, 2026-11-19: the lights and cameras on the hull's outside
    "should move with the hull/skin", not be covered), where the bulge leaves the block: moved out with its side, or
    where it stands."""
    from .analyze.model import DIRS
    from .stages.adjust import FLAME
    out = set()
    for t in g.blocks:
        if t.type not in ("Thrust",) + FACING:
            continue
        fv = tuple(int(x) for x in np.rint(t.R @ np.array(DIRS["Forward"], float)))
        cs = [tuple(int(v) for v in c) for c in t.cells()]
        sh = [0, 0, 0]
        if id(t) not in kept and id(t) not in dropped and (id(t) in whole or all(beyond(c) for c in cs)):
            sh[ka] = by * wside(cs)
        for c in cs:
            for k in range(1, (FLAME if t.type == "Thrust" else 1) + 1):
                out.add(tuple(c[j] + sh[j] + fv[j] * k for j in range(3)))
    return out


def _seal_ends(out, gi, kl, lo_l, hi_l, ka, lo_a, hi_a, smooth=0):
    """A height bulge's ends: where a cell at the section's end row doesn't hold air in on its outer face (fore of the
    first station, aft of the last) and the hull piece beyond it is a slope or corner (the roof's or keel's edge
    chamfer, still at its old height), that piece becomes a full cube in its colour: the face of the step. Returns
    how many. smooth: not toward the open space outside the hull (no room's air reaches the cell: the moved edge's
    slopes stay slopes at the step, the chamfer beside them)."""
    from .analyze import air as air_mod
    m = Model("file:" + out)
    g = m.main
    tree = ET.parse(out)
    main = list(tree.getroot().iter("CubeGrid"))[gi]
    elems = list(main.find("CubeBlocks"))
    elem = {id(b): e for b, e in zip(g.blocks, elems)}
    done = 0
    seen = set()
    filled = set()                                        # (cells taken: every block's min too, the model's occupancy
    for e_ in elems:                                      # may miss one it doesn't know, a vent with no subtype)
        m_ = e_.find("Min")
        if m_ is not None:
            filled.add(tuple(int(m_.get(a_, 0)) for a_ in "xyz"))
    lo = [min(c[i] for c in g.occ) for i in range(3)]
    hi = [max(c[i] for c in g.occ) for i in range(3)]
    aired = {tuple(c) for r in air_mod.analyse(m)["rooms"] for c in r}
    outside = air_mod.envelope(g)["open"] if smooth else set()   # (a room's air at the end: any height, the
    kw_ = 3 - kl - ka                                     # (the third axis: a station's columns along the bulge's)

    def ext(t):                                           # (each column's extent along the bulge's axis at a station)
        out_ = {}
        for c in g.occ:
            if c[kl] == t:
                lo_, hi_ = out_.get(c[kw_], (c[ka], c[ka]))
                out_[c[kw_]] = (min(lo_, c[ka]), max(hi_, c[ka]))
        return out_

    def enclosed(end, dl):                                # (the station beyond the end at least as big in every
        a_, b_ = ext(end), ext(end + dl)                  # column: no step face; a mast alone doesn't make it so)
        return bool(a_) and all(w in b_ and b_[w][0] <= v[0] and b_[w][1] >= v[1] for w, v in a_.items())
    rows = [(e, dl) for end, dl in ((lo_l, -1), (hi_l, 1)) if not enclosed(end, dl)
            for e in (end - dl, end, end + dl)]           # (the end row and
    for end, dl in rows:                                  # one either side: the span may have taken in a block)
        for x in range(lo[0] - 1, hi[0] + 2) if kl != 0 else (end,):
            for y in range(lo[1] - 1, hi[1] + 2) if kl != 1 else (end,):
                for z in range(lo[2] - 1, hi[2] + 2) if kl != 2 else (end,):
                    c = (x, y, z)
                    n = list(c)
                    n[kl] += dl
                    n = tuple(n)
                    b = g.occ.get(n)
                    if b is None or id(b) in seen or len(b.cells()) != 1:
                        continue
                    fam = b.lib.get("family")
                    if (fam in ("walls and pillars", "corridors and passages") and c not in g.occ
                            and c not in filled and lo_a - 1 <= c[ka] <= hi_a + 1
                            and air_mod._open_between(g, n, c)):
                        # a flange's passage wall (it seals its back and top only, and it shapes the flange: it
                        # stays): the cell it lets air into is closed with a cube beside it, in its neighbours' colour
                        like = next((x for x in (g.occ.get(_add(c, d)) for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0),
                                                                              (0, -1, 0), (0, 0, 1), (0, 0, -1)))
                                     if x is not None and x.lib.get("family") in CUBE), None) or next(
                            (x for x in g.blocks if x.lib.get("family") in CUBE and len(x.cells()) == 1), None)
                        if like is not None:
                            e2 = copy.deepcopy(elem[id(like)])
                            e2.find("SubtypeName").text = CUBE[like.lib.get("family")]
                            o2 = e2.find("BlockOrientation")
                            if o2 is not None:
                                o2.set("Forward", "Forward")
                                o2.set("Up", "Up")
                            mn2 = e2.find("Min")
                            for a_, v in zip("xyz", c):
                                mn2.set(a_, str(int(v)))
                            eid2 = e2.find("EntityId")
                            if eid2 is not None:
                                eid2.text = str(int(eid2.text) + 1299709 * (done + 1))
                            main.find("CubeBlocks").append(e2)
                            seen.add(id(b))
                            filled.add(c)
                            done += 1
                        continue
                    if fam not in CUBE or b.subtype in ("LargeBlockArmorBlock", "LargeHeavyBlockArmorBlock"):
                        continue
                    if not air_mod._open_between(g, n, c):
                        continue                          # (its face toward the section seals)
                    if not lo_a <= c[ka] <= hi_a and c not in aired:
                        continue
                    if smooth and c in outside and c not in aired:
                        continue                          # (beside the bulge's band and no room's air: nothing it
                                                          # opened; a room grown up past the band's top is)
                    ib = g.occ.get(c)
                    if ib is not None and ib.lib.get("airtight") is True:
                        continue
                    e = elem[id(b)]
                    e.find("SubtypeName").text = CUBE[fam]
                    o = e.find("BlockOrientation")
                    if o is not None:
                        o.set("Forward", "Forward")
                        o.set("Up", "Up")
                    seen.add(id(b))
                    done += 1
    if done:
        tree.write(out, encoding="utf-8", xml_declaration=True)
    return done


def _seal_room_ends(out, gi, kl, lo_l, hi_l, ka, cuts, by, room_air):
    """A station range's ends: a gap cell at the span's first or last station facing a room's air beyond the span (the
    hull piece that sealed that room moved out with its side) takes an armour cube, in its neighbours' colour, unless
    what the gap holds there seals that face. Returns how many."""
    from .analyze import air as air_mod
    m = Model("file:" + out)
    g = m.main
    tree = ET.parse(out)
    main = list(tree.getroot().iter("CubeGrid"))[gi]
    cbs = main.find("CubeBlocks")
    elems = list(cbs)
    elem = {id(b): e for b, e in zip(g.blocks, elems)}
    done = 0
    for end, dl in ((lo_l, -1), (hi_l, 1)):
        for c in sorted({c for c in room_air if c[kl] == end + dl}):
            for s in (1, -1):
                for i in range(1, by + 1):
                    x = list(c)
                    x[kl] = end
                    x[ka] = cuts[s] + i * s
                    x = tuple(x)
                    if not (x[ka] - cuts[s]) * s > 0 or c[ka] != x[ka]:
                        continue
                    d = [0, 0, 0]
                    d[kl] = dl
                    b = g.occ.get(x)
                    if b is not None and (len(b.cells()) != 1 or air_mod.seals(b, x, tuple(d))):
                        continue
                    like = next((y for y in (g.occ.get(_add(x, v)) for v in N6)
                                 if y is not None and y.lib.get("family") in CUBE), None) or next(
                        (y for y in g.blocks if y.lib.get("family") in CUBE and len(y.cells()) == 1), None)
                    if like is None:
                        continue
                    e2 = copy.deepcopy(elem[id(like)])
                    e2.find("SubtypeName").text = CUBE[like.lib.get("family")]
                    o2 = e2.find("BlockOrientation")
                    if o2 is not None:
                        o2.set("Forward", "Forward")
                        o2.set("Up", "Up")
                    for a_, v in zip("xyz", x):
                        e2.find("Min").set(a_, str(int(v)))
                    eid2 = e2.find("EntityId")
                    if eid2 is not None:
                        eid2.text = str(int(eid2.text) + 7919 * (done + 1) + 104729)
                    if b is not None:
                        cbs.remove(elem[id(b)])
                    cbs.append(e2)
                    done += 1
    if done:
        tree.write(out, encoding="utf-8", xml_declaration=True)
    return done


def _mounted(b, d):
    """The share of block b's face toward world direction d that has mount points (blockfaces.coverage)."""
    from . import blockfaces
    loc = tuple(int(v) for v in np.rint(b.R.T @ np.array(d, float)))
    return blockfaces.coverage(b.key).get(loc, 0.0)


def _drop_loose(out, gi, old_ids):
    """The pieces the bulge placed (an EntityId the source didn't have) that join nothing: no face with mount points
    meets a neighbour's face with mount points (the owner, 2026-11-19: a full armour block beside a 45-degree slope's
    sloped face "does not have a valid connection point to the rest of the grid"). Dropped, until none is left (a
    dropped one may have held another). Returns how many."""
    tree = ET.parse(out)
    main = list(tree.getroot().iter("CubeGrid"))[gi]
    cbs = main.find("CubeBlocks")
    done = 0
    while True:
        m = Model("file:" + out)
        g = m.main
        elems = list(cbs)
        gone = []
        for b, e in zip(g.blocks, elems):
            eid = e.find("EntityId")
            if eid is not None and eid.text in old_ids:
                continue
            cs = [tuple(int(v) for v in c) for c in b.cells()]
            if len(cs) != 1:
                continue
            c = cs[0]
            if not any(_add(c, d) in g.occ and _mounted(b, d) > 0 and (
                    len(g.occ[_add(c, d)].cells()) > 1 or _mounted(g.occ[_add(c, d)], tuple(-x for x in d)) > 0)
                       for d in N6):
                gone.append(e)
        if not gone:
            break
        for e in gone:
            cbs.remove(e)
        done += len(gone)
        tree.write(out, encoding="utf-8", xml_declaration=True)
    return done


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
        if (comp.get("zone") in zone.split("+")) if zone else True:   # (a station range: every room it crosses)
            extra = []
            for c in comp.get("cells") or []:
                c = [int(v) for v in c]
                if not span(c):
                    continue
                for s in ((1, -1) if cuts[1] == cuts[-1] else (side_of(c),)):
                    if c[kw] == cuts[s]:
                        for i in range(1, by + 1):
                            x = list(c)
                            x[kw] += i * s
                            extra.append(x)
            cells += extra
        comp["cells"] = cells
    json.dump(comps, open(os.path.join(dest, "grow.json"), "w", encoding="utf-8"), indent=1)
