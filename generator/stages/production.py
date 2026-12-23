"""The production room's layout (the owner, 2026-11-18; research/ofsv-fleet-spec.md "The pairing" and "The layout"):
refinery/assembler pairs across a central aisle, refineries inward, the second pair the first turned 180 degrees
(rotated, not mirrored), as the owner picked on the layout plate (research/tools/production_plate.py, variant B):

    [assembler | refinery refinery] aisle [refinery refinery | assembler]

The plate's axes onto the ship's: its x along the ship's width (right), its front (-z) toward the bow, up as up. Both
pairs are placed in one pass (the owner, 2026-11-20): each assembler meeting its refinery first (turned lengthwise
where its ports would face the room's air, its refinery moved along the room to make way), then the refineries opposite
each other, then the plate's arrangement, then the row nearest the room's aft end. A full-width grated catwalk one
cell up (the stairs' landing and the assemblers' platforms) runs across the pairs' fronts and along the aisle (the
walkway's bridge, where it stands already); the backs are left open for the refineries' upgrade modules
(stages/upgrades.py). The machines' own stairs and platforms are the way between the levels.
"""
import numpy as np

from .skin import cells_of

CATWALK = "CubeBlock/Catwalk"
HALF_STAIRS = "CubeBlock/GratedHalfStairs"
CLEARABLE = {"armour panels", "walls and pillars", "catwalks", "railings and trim", "interior lights and inset decor",
             "floors and structural", "light armour", "heavy armour"}   # interior structure a stretch (or a deck's floor)
             # put inside the room: taken out of the layout's way (only what lies wholly inside the room's columns: never its hull)
ZONE = "production"


RAILED = ("CubeBlock/Catwalk", "CubeBlock/CatwalkStraight", "CubeBlock/CatwalkCorner", "CubeBlock/CatwalkRailingEnd")
_RAILS = {}


def rail_sides(key, fwd, up, upv):
    """The sides (grid directions) a catwalk piece's railings stand on at a pose, from its mesh: voxels half a metre up or more
    along an edge."""
    k = (key, fwd, up)
    if k not in _RAILS:
        from .. import clearance  # noqa: F401  (lib/ on the path)
        import walkmodel
        v = walkmodel.shape(key, fwd, up)
        u = np.array(upv)
        out = set()
        if len(v):
            ui = int(np.argmax(np.abs(u)))
            tall = v[(v[:, ui] if u[ui] > 0 else 9 - v[:, ui]) >= 2]   # (railings stand about 1 m: voxel rows 2-3)
            for i in range(3):
                if i == ui:
                    continue
                for s_, edge in ((1, 9), (-1, 0)):
                    if len(tall) and np.sum(tall[:, i] == edge) >= 6:
                        d = [0, 0, 0]
                        d[i] = s_
                        out.add(tuple(d))
        _RAILS[k] = frozenset(out)
    return _RAILS[k]


EDGE_RAIL = "CubeBlock/RailingStraight"   # the vanilla edge railing, the catwalks' own railing style: stands at one edge of
                                         # its cell, so set in the open cell beside a catwalk it rails that catwalk's side


def rail(site, changes, cats, u, keep_clear=frozenset()):
    """Guard rails where the circulation ends instead of connecting (the owner, 2026-11-18): each catwalk piece turned
    into the one whose railings stand where its sides drop into open air (a side meeting walkable floor, a machine or a
    wall needs none), never railing a side that doesn't drop; a drop the grated set can't rail that way (it has no
    piece with one railing) gets an edge railing in the open cell beside it. Returns (pieces changed, railings added)."""
    from ..lib import armorfit
    from . import furnish
    names = _names()
    upv = tuple(int(x) for x in u)
    up_name = names[upv]
    dirs = [d for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)) if np.dot(d, upv) == 0]
    poses = [(f_, u_) for f_, u_, _ in armorfit.orientations() if u_ == up_name]
    changed = added = 0
    drops_of = {}                                        # (all found before anything is added: a railing is no floor)
    for a in cats:
        c = tuple(a["min"])
        drops_of[c] = set()
        for d in dirs:
            n = tuple(c[i] + d[i] for i in range(3))
            below = tuple(n[i] - upv[i] for i in range(3))
            if n not in site.occ and n not in site.others and below not in site.occ:
                drops_of[c].add(d)
    for a in list(cats):
        c = tuple(a["min"])
        drops = drops_of[c]
        best = None
        for key in RAILED:
            for f_, u_ in poses:
                rs = rail_sides(key, f_, u_, upv)
                # a railed side that doesn't drop blocks the way (costly); a drop left open takes an edge railing
                miss = len(rs - drops) * 3 + len(drops - rs)
                if best is None or miss < best[0]:
                    best = (miss, key, f_, u_, rs)
        if best is None:
            continue
        _, key, f_, u_, rs = best
        if not (key == a["key"] and f_ == a["fwd"]):
            site.remove(a, changes)
            b = furnish._place(furnish._template(site, key, a), key, c, f_, u_, site, fresh_id=True)
            b["order"] = a.get("order", 2_600_000)
            site.add(b, changes)
            changed += 1
        for d in sorted(drops - rs):
            n = tuple(c[i] + d[i] for i in range(3))
            back = tuple(-x for x in d)
            pose = next(((pf, pu) for pf, pu in poses if rail_sides(EDGE_RAIL, pf, pu, upv) == {back}), None)
            if pose is None or n in site.occ or n in site.others or n in keep_clear:
                continue
            r_ = furnish._place(furnish._template(site, EDGE_RAIL, a), EDGE_RAIL, n, pose[0], pose[1], site, fresh_id=True)
            r_["order"] = a.get("order", 2_600_000)
            site.add(r_, changes)
            added += 1
    return changed, added


def _names():
    from ..analyze.model import VEC2DIR
    return VEC2DIR


def _joined(p, q):
    """Whether two posed blocks (key, min, fwd, up, cells) meet port to port."""
    from . import routing
    pa = routing.ports_of({"key": p[0], "min": list(p[1]), "fwd": p[2], "up": p[3]})
    pb = routing.ports_of({"key": q[0], "min": list(q[1]), "fwd": q[2], "up": q[3]})
    return any((c[0] + v[0], c[1] + v[1], c[2] + v[2]) == c2 and v2 == (-v[0], -v[1], -v[2])
               for c, v, _ in pa for c2, v2, _ in pb)


SIDES = ("port", "starboard")
ROW_KINDS = {"refinery": "refineries", "refineries": "refineries", "assembler": "assemblers",
             "assemblers": "assemblers"}


def rows_knob(auto=()):
    """{(side, kind): (lo, hi)} from the request's production-rows entries: the stations (the grid's coordinate along
    the ship) a side's machine stands on; later entries win."""
    out = {}
    for x in auto or ():
        if not x.startswith("production-rows:"):
            continue
        k, _, v = x[len("production-rows:"):].partition("=")
        side, _, kind = k.partition(".")
        lo, _, hi = v.partition("..")
        try:
            out[(side, ROW_KINDS[kind])] = tuple(sorted((int(lo), int(hi or lo))))
        except (KeyError, ValueError):
            raise ValueError("production rows take SIDE.KIND=A..B, KIND refinery or assembler, A..B stations (got %r)"
                             % x[len("production-rows:"):]) from None
    return out


def rows_arg(values):
    """--production-rows SIDE.KIND=A..B (several) -> auto entries; SystemExit on a bad one. SIDE port or starboard,
    KIND refinery or assembler, A..B the stations it stands on (one station: A)."""
    out = []
    for v in values or ():
        k, _, rows = v.partition("=")
        side, _, kind = k.partition(".")
        lo, _, hi = rows.partition("..")
        try:
            int(lo), int(hi or lo)
        except ValueError:
            lo = None
        if side not in SIDES or kind not in ROW_KINDS or lo is None:
            raise SystemExit("--production-rows takes SIDE.KIND=A..B, SIDE port or starboard, KIND refinery or "
                             "assembler, A..B stations (got %r)" % v)
        out.append("production-rows:" + v)
    return tuple(out)


def layout(site, changes, ref_key, asm_key, pairs=1):
    """Layout B in the production zone: (placed [(kind, anchor)], note). Nothing placed when there's no zone or no row
    fits (the generic placement takes over)."""
    from . import furnish
    grown = furnish.grown_compartments(site.design)
    zone = {tuple(c) for c, comp in grown.items() if comp.get("zone") == ZONE}
    if not zone:
        return [], "no production zone"
    names = _names()
    f, u, r = (np.array([int(x) for x in v]) for v in (site.f, site.u, site.r))
    kl, kw = int(np.argmax(np.abs(f))), int(np.argmax(np.abs(r)))
    floor = min(int(np.dot(c, u)) for c in zone)
    ws = sorted({int(np.dot(c, r)) for c in zone if int(np.dot(c, u)) == floor})
    aisle = int(round((ws[0] + ws[-1]) / 2.0))
    ls = sorted({int(np.dot(c, f)) for c in zone if int(np.dot(c, u)) == floor})

    def grid(w, h, l):
        """A cell from the room's own terms (across, up, along toward the bow) to the grid's."""
        return tuple(int(v) for v in (w * r + h * u + l * f))

    def pose(fwd_plate):
        """A direction (a plate name: Forward toward the bow, Backward aft; or a grid vector) as the grid's names."""
        v = f if fwd_plate == "Forward" else -f if fwd_plate == "Backward" else np.array(fwd_plate)
        return names[tuple(int(x) for x in v)], names[tuple(int(x) for x in u)]

    def block(key, w_cells, l_cells, height, fwd_plate):
        """(key, min, fwd, up, cells) for a block over these room columns, its pose checked against its cells."""
        want = {grid(w, floor + h, l) for w in w_cells for l in l_cells for h in range(height)}
        fwd, up = pose(fwd_plate)
        mn = tuple(int(min(c[i] for c in want)) for i in range(3))
        got = set(cells_of({"key": key, "min": list(mn), "fwd": fwd, "up": up}))
        return (key, mn, fwd, up, want) if got == want else None

    cols = {(int(np.dot(c, r)), int(np.dot(c, f))) for c in zone}

    def in_room(c):
        """Within the room: one of its columns, from its floor up four cells (the industrial machines rise through what
        a deck put over the room's columns: its floor and room layer there are taken; deckrooms.py leaves them out)."""
        return (int(np.dot(c, r)), int(np.dot(c, f))) in cols and floor <= int(np.dot(c, u)) <= floor + 3

    def clearable(b):
        from ..analyze.model import lib
        return (lib().get(b["key"], {}).get("family") in CLEARABLE and not b.get("manual")
                and all(in_room(tuple(c)) for c in cells_of(b)))
    placed, note = [], None
    taken = set()
    from . import upgrades
    specced = upgrades.knob((getattr(site, "ctx", None) or {}).get("auto")) or {}
    rv = tuple(int(x) for x in r)
    lv_ = tuple(-int(x) for x in r)

    def fits(cells_):
        if any(c in site.others or c in taken or not in_room(c) for c in cells_):
            return False
        return all(clearable(site.occ[c]) for c in cells_ if c in site.occ)

    def stations(cells_):
        return (min(int(c[kl]) for c in cells_), max(int(c[kl]) for c in cells_))

    def side_options(ws_, fwd_, plate_aft, pin):
        """Each place for one side's pair: its refinery's rows, and its assembler beside it (aft or fore) as the plate
        poses it, or turned lengthwise (one column across, two along) where an end port meets the refinery's. pin:
        {kind: (lo, hi)} the stations the request puts a machine on (--production-rows): only those, the assembler there
        whether or not it meets its refinery."""
        out = []
        sign = int(f[kl])
        for l in ls:
            ref = block(ref_key, ws_, (l, l - 1), 4, fwd_)
            if ref is None or not fits(ref[4]):
                continue
            if "refineries" in pin and stations(ref[4]) != pin["refineries"]:
                continue
            for aft in ((plate_aft, not plate_aft) if "assemblers" not in pin else (None,)):
                if aft is None:                               # (the asked rows: as the plate poses it on one, turned on two)
                    lo_, hi_ = pin["assemblers"]
                    al = sorted(s_ * sign for s_ in range(lo_, hi_ + 1))
                    cands = ([(block(asm_key, ws_, al, 2, fwd_), False)] if len(al) == 1 else []) + [
                        (block(asm_key, [w], al, 2, f_), True) for w in ws_ for f_ in ("Forward", "Backward")]
                else:
                    plate = block(asm_key, ws_, [l - 2] if aft else [l + 1], 2, fwd_)
                    cands = [(plate, False)] + [(block(asm_key, [w], [l - 2, l - 3] if aft else [l + 1, l + 2], 2, f_),
                                                 True) for w in ws_ for f_ in ("Forward", "Backward")]
                for asm, turned in cands:
                    if asm is None or not fits(asm[4]) or set(asm[4]) & set(ref[4]):
                        continue
                    joined = _joined(asm, ref)
                    if not turned and not joined:             # (a port reaching past the room: the floor's line feeds
                        fronts = [(c[0] + v[0], c[1] + v[1], c[2] + v[2]) for c, v, _ in routing.ports_of(
                            {"key": asm[0], "min": list(asm[1]), "fwd": asm[2], "up": asm[3]})]   # it, as the base
                        joined = any(not in_room(x) for x in fronts if x not in asm[4])          # assembler's Down port)
                    if turned and not joined and aft is not None:
                        continue                              # (turned: only where a turn joins them)
                    out.append({"l": l, "ref": ref, "asm": asm, "joined": joined, "turned": turned,
                                "plate": aft is not None and aft == plate_aft and not turned, "inboard": inboard(asm, ws_)})
        return out
    from . import routing

    def inboard(p_, ws_):
        """The machine's upgrade ports facing the aisle (its modules would stand there): the owner (2026-11-18, the
        refineries; 2026-11-21, the assemblers: "rotate 180 degrees so that its 2 upgrade modules ... also rotate")
        wants every module outboard."""
        toward = 1 if max(ws_) < aisle else -1          # (across the room toward the aisle, in r)
        return sum(1 for _c, d_ in upgrades._ports_of(p_[0], p_[2], p_[3], p_[1])
                   if int(np.dot(np.array(d_, float), r)) * toward > 0)
    # the owner (2026-11-18): the refineries face each other across the aisle, their rears (every upgrade port)
    # outboard; each pair is the owner's pairing plate turned so: the assembler beside its refinery along the ship's
    # length, facing the aisle too (port side: aft of it; starboard, the pair turned 180 degrees: fore). The owner
    # (2026-11-20): refineries and assemblers placed in one pass, every assembler meeting its refinery before the
    # interior's symmetry ("Interior symmetry is not nearly as important as exterior symmetry"): a refinery moves along
    # the room to make way for its assembler to turn, and the two pairs needn't stand opposite each other
    # the request's rows (--production-rows, the owner 2026-11-21: a side's assembler and refinery on stations of
    # their choosing); a side whose rows don't fit is placed as the room fits it, with a warning
    pins = rows_knob((getattr(site, "ctx", None) or {}).get("auto"))
    pin_of = {s_: {k_: v_ for (sd, k_), v_ in pins.items() if sd == s_} for s_ in SIDES}
    sides_ = {"port": ([aisle - 2, aisle - 1], rv, True), "starboard": ([aisle + 1, aisle + 2], lv_, False)}
    opts = {s_: side_options(*sides_[s_], pin_of[s_]) for s_ in SIDES}
    unpinned = [s_ for s_ in SIDES if pin_of[s_] and not opts[s_]]
    for s_ in unpinned:
        opts[s_] = side_options(*sides_[s_], {})
    if unpinned:
        site.warn_off(len(unpinned), 2, "production machines (a side's pair)", "on the stations --production-rows asks",
                      ["rows within the production room that the machines fit, clear of each other (the %s side's)"
                       % " and ".join(unpinned)], note="placed as the room's layout fits them")
    def choose(port_o, star_o):
        best_ = None
        for a_ in port_o:
            for b_ in star_o:
                if (set(a_["ref"][4]) | set(a_["asm"][4])) & (set(b_["ref"][4]) | set(b_["asm"][4])):
                    continue
                key_ = (-(a_["joined"] + b_["joined"]), a_["inboard"] + b_["inboard"], a_["l"] != b_["l"],
                        -(a_["plate"] + b_["plate"]),
                        a_["turned"] + b_["turned"], min(a_["l"], b_["l"]), max(a_["l"], b_["l"]))
                if best_ is None or key_ < best_[0]:
                    best_ = (key_, a_, b_)
        return best_
    best = choose(opts["port"], opts["starboard"])
    if any(pin_of[s_] for s_ in SIDES if s_ not in unpinned):
        # the rows move only the side they name: the other keeps the place it takes without them, where that place
        # is clear of the named side's (else the pair is chosen afresh)
        free_ = choose(side_options(*sides_["port"], {}), side_options(*sides_["starboard"], {}))
        if free_ is not None:
            keep = {s_: [free_[1 if s_ == "port" else 2]] if not pin_of[s_] or s_ in unpinned else opts[s_]
                    for s_ in SIDES}
            best = choose(keep["port"], keep["starboard"]) or best
    for _once in ([best] if best is not None else []):
        _, a_, b_ = _once
        plan = [("refineries", a_["ref"]), ("assemblers", a_["asm"]),
                ("refineries", b_["ref"]), ("assemblers", b_["asm"])][: 4 * pairs]
        ls_used = sorted({int(np.dot(c, f)) for _, p in plan for c in p[4]})
        l_lo, l_hi = ls_used[0], ls_used[-1]
        joined_n, apart_rows = a_["joined"] + b_["joined"], a_["l"] != b_["l"]
        cells = [c for _, p in plan for c in p[4]]
        in_way = {id(site.occ[c]): site.occ[c] for c in cells if c in site.occ}
        for b in in_way.values():
            site.remove(b, changes)
        cleared = len(in_way)
        like = next((a for a in site.anchors if a["grid"] == site.gi), None)
        for kind, (key, mn, fwd, up, cs) in plan:
            a = furnish._place(furnish._template(site, key, like), key, mn, fwd, up, site, fresh_id=True)
            a["order"] = 2_600_000 + len(changes)
            site.add(a, changes)
            placed.append((kind, a))
            taken |= set(cs)
        # the cells in front of the machines' upgrade ports where modules are specced: kept clear of everything here
        ports = set()
        for kind, a in placed:
            if kind in specced or "all" in specced:
                for c_, d_ in upgrades._ports_of(a["key"], a["fwd"], a["up"], a["min"]):
                    ports.add(tuple(int(c_[i] + d_[i]) for i in range(3)))
        site.port_fronts = set(getattr(site, "port_fronts", None) or ()) | ports

        def free(c):
            return c not in site.occ and c not in site.others and in_room(c) and c not in ports
        tmpl = furnish._template(site, CATWALK, like)
        cats = []

        def cat(c):
            a = furnish._place(tmpl, CATWALK, c, *pose("Forward"), site, fresh_id=True)
            a["order"] = 2_600_000 + len(changes)
            site.add(a, changes)
            cats.append(a)
        # one cell up, along the aisle between the pairs: the assemblers' platforms and the refineries' landings face it
        for l in range(l_lo, l_hi + 1):
            c = grid(aisle, floor + 1, l)
            if free(c):
                cat(c)
        # the top level (the refineries' tops, two cells up) along the aisle the room's whole length: at each end it
        # meets the walk beyond (a deck at that level: the bridge joining its fore and aft parts), or a deck's floor a
        # level up, where a half stair climbs onto it (the nearer such end, when neither end meets the walk)
        top = floor + 2
        al = sorted({int(np.dot(c, f)) for c in zone if int(np.dot(c, r)) == aisle and int(np.dot(c, u)) == top}
                    or ls)
        for l in range(al[0], al[-1] + 1):
            c = grid(aisle, top, l)
            if free(c):
                cat(c)
        ends = []
        from ..analyze.model import lib as lib_
        PASSING = {"catwalks", "stairs and ramps", "corridors and passages", "passages", "ladders"}
        for l_end, step in ((al[-1], 1), (al[0], -1)):
            beyond = grid(aisle, top, l_end + step)
            under = grid(aisle, top - 1, l_end + step)
            bb = site.occ.get(beyond)
            if bb is None and under in site.occ:
                ends.append("walk")                         # floor beyond, at the same level
            elif bb is not None and (lib_().get(bb["key"], {}).get("family") in PASSING
                                     or any(t in bb["key"] for t in furnish.DOORS)):
                ends.append("walk")                         # a door, a catwalk, a stair: the walk goes on
            elif bb is not None:
                ends.append(("stair", l_end, step))
            else:
                ends.append("open")
        n_up = 0
        stairs = sorted((e for e in ends if isinstance(e, tuple)), key=lambda e: abs(e[1] - (l_lo + l_hi) / 2.0))
        if stairs and "walk" not in ends:
            _, l_end, step = stairs[0]
            stair_cell = grid(aisle, top, l_end)
            b_ = site.occ.get(stair_cell)
            if b_ is not None and any(b_ is x for x in cats):
                site.remove(b_, changes)
                cats = [x for x in cats if x is not b_]
            if stair_cell not in site.occ and stair_cell not in site.others:
                from ..decks import _rises
                v_ = tuple(int(x) for x in (f * step))
                p_ = _rises(HALF_STAIRS, v_, tuple(int(x) for x in u))
                if p_ is not None:
                    a = furnish._place(furnish._template(site, HALF_STAIRS, like), HALF_STAIRS, stair_cell, p_[0],
                                       p_[1], site, fresh_id=True)
                    a["order"] = 2_600_000 + len(changes)
                    site.add(a, changes)
                    n_up = 1
        n_cat = len(cats)
        bridged = ends.count("walk")
        railed, edge_rails = rail(site, changes, cats, u, keep_clear=ports)
        note = ("the production room laid out (the owner's layout B, the refineries facing each other across the "
                "aisle, their upgrade ports outboard): %d refineries and %d assemblers at %s %d, rows %d..%d along %s%s; "
                "%d catwalk pieces along the aisle (a cell up, and the top level the room's length: %s); %d port "
                "cells kept clear; %d copied interior pieces cleared from their way; %d catwalk pieces railed and %d "
                "edge railings where they drop%s" % (
                    sum(1 for k, _ in placed if k == "refineries"), sum(1 for k, _ in placed if k == "assemblers"),
                    "xyz"[kw], aisle, l_lo, l_hi, "xyz"[kl],
                    ("" if not apart_rows and joined_n == 2 else
                     " (%s%s)" % ("the pairs at different rows" if apart_rows else "",
                                  ("; " if apart_rows else "") + "%d of 2 assemblers meeting their refinery" % joined_n
                                  if joined_n < 2 else "")), n_cat,
                    "a bridge, the walk beyond at both ends" if bridged == 2 else
                    "the walk beyond at one end" if bridged == 1 else "the walk beyond at neither end",
                    len(ports), cleared, railed, edge_rails,
                    "; a half stair up to the deck at the room's end" if n_up else ""))
        break
    return placed, note or "the production room's layout found no free row for the pairs (the generic placement takes over)"
