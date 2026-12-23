"""Validate build (phase 7): after hand edits, check the edited blueprint against the one build mode began from, and
repair what the edits broke, as edits (so an undo takes a repair back too).

  validate(base_src, edited_src) -> {"checks": [{name, ok, detail}], "repairs": [edit ...], "notes": [...]}

Checks and repairs:
  air        a room sealed before that leaks now: the cells a block left empty that open it to space are plugged
             with the design's light armour cube (the hole a moved hull block left)
  conveyors  blocks on the main network before and off it now (matched by EntityId): joined again by the router,
             the fewest pieces, through dead space or, swapped for armoured ducts, hull plating
  pathing    the walk's cells and the blocks used in person, before and after: reported (a block standing in the walk
             is the edit's to undo or move)
"""
import collections
import re


from .analyze import air, frame, networks
from .analyze import walk as walk_mod
from .analyze.model import Model

NEIGH = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


def _main_eids(m):
    """EntityIds of the blocks in the main grid's biggest conveyor network holding machines."""
    blocks = [b for b in m.blocks() if b.d and b.d.get("conveyor_ports")]
    uf = networks._UF()
    for b in blocks:
        uf.find(id(b))
    for a, b, _ in networks._links(m):
        uf.union(id(a), id(b))
    groups = collections.defaultdict(list)
    for b in blocks:
        groups[uf.find(id(b))].append(b)
    if not groups:
        return set()
    big = max(groups.values(), key=lambda g: (sum(1 for b in g if not b.lib.get("family") == "conveyors"), len(g)))
    return {b.eid for b in big if b.eid}


def _walk(m):
    a = air.analyse(m)
    w = walk_mod.analyse(m, frame.analyse(m), a)
    return set(map(tuple, w.get("_cells") or ())), w.get("usable"), a


def rejoin(base, work_src, gi):
    """The blocks on the base's main network and off it in work_src (matched by EntityId) joined to it again by the
    router: (their EntityIds, the routes as edits on grid gi: plating out, pieces in)."""
    work = Model(work_src)
    main_now = _main_eids(work)
    lost = (_main_eids(base) & {b.eid for b in work.blocks() if b.eid}) - main_now
    routed = []
    if not lost:
        return lost, routed
    from . import design as design_mod, engine
    from .stages import adjust, routing
    d, _ = design_mod.cached(work_src)
    fid = {"networks": 0.9}
    placed, _, ctx = engine.run(d, 1.0, 1, fid, None, True, (), None, None)
    site = adjust.Site(d, placed, ctx, lambda st: fid.get(st, 1.0))

    def eid_of(a):
        return (re.search(r"<EntityId>(\d+)</EntityId>", a["xml"]) or [None, None])[1]
    changes = []
    for a in [a for a in site.anchors if a["grid"] == site.gi and eid_of(a) in lost]:
        net = routing.Networks(site)                       # an earlier route may have joined it already
        if net.of.get(id(a)) in net.members(lambda x: eid_of(x) in main_now):
            continue
        r = site.connect(a, lambda x: eid_of(x) in main_now, "swap")
        if r is not None:
            site.apply_route(r, changes)
    for kind, a in changes:
        if kind == "remove":
            routed.append({"op": "remove", "grid": gi, "at": list(a["min"]), "repair": "conveyors"})
    for kind, a in changes:
        if kind == "add":
            routed.append({"op": "add", "grid": gi, "key": a["key"], "min": list(a["min"]), "fwd": a["fwd"],
                           "up": a["up"], "like": None, "repair": "conveyors"})
    return lost, routed


def validate(base_src, edited_src):
    base, ed = Model(base_src), Model(edited_src)
    checks, repairs, notes = [], [], []
    g0, g1 = base.main, ed.main
    gi = g1.index
    large = g1.large
    cube = "CubeBlock/LargeBlockArmorBlock" if large else "CubeBlock/SmallBlockArmorBlock"
    # ---- air
    a0, a1 = air.analyse(base), air.analyse(ed)
    sealed0 = set().union(*[r for r, s in zip(a0["rooms"], a0["sealed"]) if s]) if a0["rooms"] else set()
    open_ = a1["env"]["open"] | a1["space"]
    leaks = [r for r, s in zip(a1["rooms"], a1["sealed"]) if not s and r & sealed0]
    plugs = set()
    for r in leaks:
        # the hole: cells a block filled before, empty now, in the leaking room or beside open space
        for c in set(r) | {(x[0] + d[0], x[1] + d[1], x[2] + d[2]) for x in r for d in NEIGH}:
            if c in g0.occ and c not in g1.occ and (c in r or c in open_) and any(
                    (c[0] + d[0], c[1] + d[1], c[2] + d[2]) in open_ for d in NEIGH):
                plugs.add(c)
    for c in sorted(plugs):
        like = next((g1.occ[(c[0] + d[0], c[1] + d[1], c[2] + d[2])].min for d in NEIGH
                     if (c[0] + d[0], c[1] + d[1], c[2] + d[2]) in g1.occ), None)
        was = g0.occ[c]                                    # the block that was there, when it was one cell: its shape
        key, f, u = (was.key, was.fwd, was.up) if len(was.cells()) == 1 else (cube, "Forward", "Up")
        repairs.append({"op": "add", "grid": gi, "key": key, "min": [int(v) for v in c], "fwd": f, "up": u,
                        "like": [int(v) for v in like] if like is not None else None, "repair": "air"})
    lost_rooms = len(leaks)
    checks.append({"name": "air", "ok": not leaks or bool(plugs), "state": "ok" if not leaks else "fixed" if plugs else "problem",
                   "detail": "rooms sealed as before" if not leaks else
                   "%d room%s sealed before leak%s now: %d hole%s plugged (the block that was there)" % (
                       lost_rooms, "" if lost_rooms == 1 else "s", "s" if lost_rooms == 1 else "", len(plugs),
                       "" if len(plugs) == 1 else "s") if plugs else
                   "%d room%s sealed before leak%s now, and no hole a block left was found to plug (undo the edit, "
                   "or close it by hand)" % (lost_rooms, "" if lost_rooms == 1 else "s", "s" if lost_rooms == 1 else "")})
    # ---- conveyors (on the edited ship with the air plugs, as the route must see it)
    work_src = edited_src
    if repairs:
        from . import edit
        p, _, _ = edit.apply(edited_src, repairs)
        work_src = "file:" + p
    work = Model(work_src)
    lost, routed = rejoin(base, work_src, gi)
    joined, unjoined = 0, []
    if lost:
        repairs += routed
        # what's still off the main network, by the whole ship's links (sub-grids too), once the repairs are in
        from . import edit
        p2, _, _ = edit.apply(edited_src, repairs)
        after = Model("file:" + p2)
        still = (_main_eids(base) & {b.eid for b in after.blocks() if b.eid}) - _main_eids(after)
        by_eid = {b.eid: b for b in after.blocks() if b.eid}
        unjoined = sorted({by_eid[e].subtype for e in still if e in by_eid})
        joined = len(lost) - len(still)
        work = after
    checks.append({"name": "conveyors", "ok": not lost or not unjoined,
                   "state": "ok" if not lost else "fixed" if not unjoined else "problem",
                   "detail": "every block on the main network is still on it" if not lost else
                   "%d block%s fell off the main network: %d back on it (%d conveyor pieces)%s" % (
                       len(lost), "" if len(lost) == 1 else "s", joined, sum(1 for x in routed if x["op"] == "add"),
                       "; no route for %s" % ", ".join(unjoined) if unjoined else "")})
    # ---- pathing
    w0, u0, _ = _walk(base)
    w1, u1, _ = _walk(work)                            # the repaired ship
    lost_walk = len(w0 - w1 - set(g1.occ))
    worse = (u1 or 0) < (u0 or 0)
    checks.append({"name": "pathing", "ok": not worse and lost_walk == 0,
                   "state": "ok" if not worse and lost_walk == 0 else "problem",
                   "detail": "the walk reaches what it did (%d cells, %s blocks used in person)" % (len(w1), u1)
                   if not worse and lost_walk == 0 else
                   "the walk lost %d cell%s and reaches %s of %s blocks used in person: a hand-placed block may stand "
                   "in a walkway or a doorway (undo or move it)" % (lost_walk, "" if lost_walk == 1 else "s", u1, u0)})
    return {"checks": checks, "repairs": repairs, "notes": notes}
