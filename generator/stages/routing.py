"""Conveyor routing for added blocks: the loose connection rule (the owner, 2026-09-29) — every added block with
conveyor ports is joined to the network it needs, anywhere if it must, but never by flooding a volume.

  ports_of(anchor) -> [(cell, outward dir, small)]
  Networks(site)                         the main grid's conveyor networks as placed (ports facing across a face)
  route(site, starts, net, tier) -> Route | None

A route is a shortest path (Dijkstra, with turns) from the added block's free ports to a free-facing port of
the wanted network, through cells that cost:
  empty cell inside the hull (dead space, not a room)      1
  hull armour, swapped for an armoured duct                1.5   (from the swap tier, fidelity 0.7, down)
  open space outside the hull                              20    (allowed, at very low priority)
  a turn                                                   0.5
Never: rooms and walkways (entrances never obstruct pathing), other blocks, other grids, flame paths. The search is A* (the fewest cells to a goal, at the cheapest cost, as its estimate),
kept within MARGIN cells of the hull, and never farther from a goal than the length it has left. A route
longer than MAX_LEN (a share of the design's length, at least MIN_LEN cells) isn't taken: the build pauses
instead of filling a volume with conveyor.
Pieces are the source's own style: per kind of cell (inside, hull, outside), the straight, bend and
junction pieces it uses most (an armoured duct in the hull; a junction for any piece the style lacks). Once every
route is laid, --conveyor-pieces sets each context's pieces (piece_sets: reinforced tubes, the heavy industry pipes,
the full junction) and face_out turns the armoured ones' faces out.
"""
import collections
import heapq
import xml.etree.ElementTree as ET

import numpy as np

from .. import blueprint
from ..analyze.model import defs
from ..lib import armorfit
from .skin import cells_of

NEIGH = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
COST = {"inside": 1.0, "hull": 1.5, "outside": 20.0}
TURN = 0.5
MIN_LEN, LEN_SHARE = 6, 0.6
MARGIN = 3                     # cells: how far off the hull a route over the outside may stand
JUNCTION = {"Large": "Conveyor/LargeBlockConveyor", "Small": "Conveyor/SmallBlockConveyor"}
DUCT = {"Large": ("ConveyorConnector/ConveyorTubeDuct", "ConveyorConnector/ConveyorTubeDuctCurved"),
        "Small": ("ConveyorConnector/ConveyorTubeDuctSmall", "ConveyorConnector/ConveyorTubeDuctSmallCurved")}


def ports_of(a):
    d = defs().get(a["key"])
    if not d:
        return []
    size = np.array(d["size"], int)
    R = blueprint.block_basis(a["fwd"], a["up"])
    ext = np.rint(np.abs(R) @ size).astype(int)
    centre = np.array(a["min"], float) + (ext - 1) / 2.0
    out = []
    for p in d.get("conveyor_ports") or []:
        c = np.array(p["cell"], float) + np.array(d["center"], float)
        cell = tuple(int(v) for v in np.rint(centre + R @ (c - (size - 1) / 2.0)))
        v = tuple(int(x) for x in np.rint(R @ np.array(armorfit.DIRS[p["dir"]], float)))
        out.append((cell, v, p["small"]))
    return out


class Networks:
    """The main grid's conveyor networks: net id per block, and each network's free-facing ports."""

    def __init__(self, site):
        blocks = [a for a in site.anchors if a["grid"] == site.gi and defs().get(a["key"], {}).get("conveyor_ports")]
        at = {}
        for a in blocks:
            for cell, v, small in ports_of(a):
                at[(cell, v)] = a
        parent = {id(a): id(a) for a in blocks}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        for (cell, v), a in at.items():
            o = at.get(((cell[0] + v[0], cell[1] + v[1], cell[2] + v[2]), (-v[0], -v[1], -v[2])))
            if o is not None and o is not a:
                parent[find(id(a))] = find(id(o))
        self.of = {id(a): find(id(a)) for a in blocks}
        self.blocks = blocks
        self.at = at

    def members(self, test):
        """Network ids holding a block that passes test(anchor)."""
        return {self.of[id(a)] for a in self.blocks if test(a)}

    def open_ports(self, nets, site, tier=None):
        """(facing cell, direction into the port) for every port of these networks that faces an empty cell, or
        (above the keep tier) single-cell hull plating a duct can replace (a port walled in by the hull: the route
        may end there, swapping the plating)."""
        out = {}
        for (cell, v), a in self.at.items():
            if self.of[id(a)] not in nets:
                continue
            f = (cell[0] + v[0], cell[1] + v[1], cell[2] + v[2])
            b = site.occ.get(f)
            if b is not None:
                if not ((tier not in (None, "keep") and b.get("stage") == "skin" and len(cells_of(b)) == 1)
                        or _filler(site, f, b)):
                    continue                     # faces another block (connected or walled)
            out[f] = (-v[0], -v[1], -v[2])
        return out


class Route:
    def __init__(self, cells, cost):
        self.cells = cells        # [(cell, dir in, dir out, kind)]
        self.cost = cost


def _filler(site, c, a):
    """A stretch's floor filler still standing (a route's duct there since isn't filler: never swapped again)."""
    return c in getattr(site, "fill", ()) and a.get("stage") != "networks"


WALL_PLATING = ("walls and pillars", "corridors and passages", "passages")


def plating(site, a, c):
    """A block a duct may take the place of: one-cell skin plating, or a one-cell wall or passage piece on the hull's
    outside (the III's flange walls: the IIIc's farms fed through a junction in one; the owner's Apex farms have their
    port under them)."""
    if len(cells_of(a)) != 1:
        return False
    if a.get("stage") == "skin":
        return True
    from ..analyze.model import lib
    if lib().get(a["key"], {}).get("family") not in WALL_PLATING:
        return False
    return any(site.free_out((c[0] + d[0], c[1] + d[1], c[2] + d[2]))
               for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)))


def _kind(site, c, tier, rooms, outside=True):
    if c in rooms or c in site.others or c in site.flame:
        return None
    a = site.occ.get(c)
    if a is not None:
        if c in getattr(site, "no_swap", ()):              # a swap here unsealed a room (adjust.Site._connect)
            return None
        if (tier != "keep" and plating(site, a, c)) or _filler(site, c, a):
            return "hull"                                  # plating a duct may take (a stretch's filler: any tier)
        return None
    if site.inside(c):
        return "inside"
    return "outside" if outside else None


def route(site, starts, goals, tier, rooms=frozenset(), max_len=None, outside=True, feed=False, outside_cost=None):
    """starts: [(cell, dir)] the first cells out of the new block's ports and the direction into them;
    goals: {facing cell: dir into the network's port}; outside=False keeps the route off the hull's outside (the
    conveyor policy's call: adjust.conveyor_policy); outside_cost: an outside cell's cost (COST's by default); feed=True still lets its first cell, at the port, stand outside: a
    junction on the deck beside a farm, turning into the hull (the IIIc's farm feeds). Returns the cheapest Route, or
    None."""
    cost_of = dict(COST, **({"outside": outside_cost} if outside_cost is not None else {}))
    if not goals:
        return None
    pts = np.array(list(site.occ))
    L = max(MIN_LEN, int(LEN_SHARE * max(np.ptp(pts, axis=0)))) if max_len is None else max_len
    lo, hi = pts.min(0) - MARGIN, pts.max(0) + MARGIN       # outside the hull, no farther than MARGIN cells off it
    gl = np.array(list(goals))
    least = min(cost_of.values())

    def h(c):                                              # A*: the fewest cells to the nearest goal, at the least cost
        return least * float(np.abs(gl - np.array(c)).sum(1).min())

    def boxed(c):
        return all(lo[i] <= c[i] <= hi[i] for i in range(3))
    heap, best = [], {}
    for cell, d in starts:
        k = _kind(site, cell, tier, rooms, outside or feed)
        if k is None:
            continue
        heapq.heappush(heap, (cost_of[k] + h(cell), cost_of[k], 1, cell, d, ((cell, d, k),)))
    while heap:
        _f, cost, n, c, din, path = heapq.heappop(heap)
        if best.get((c, din), 1e18) <= cost:
            continue
        best[(c, din)] = cost
        if c in goals:
            dout = goals[c]
            if dout != (-din[0], -din[1], -din[2]):
                cells = [(p[0], p[1], None, p[2]) for p in path]
                cells[-1] = (c, din, dout, path[-1][2])
                for i in range(len(cells) - 1):
                    cells[i] = (cells[i][0], cells[i][1], cells[i + 1][1], cells[i][3])
                return Route(cells, cost + (TURN if dout != din else 0))
        if n >= L:
            continue
        for dout in NEIGH:
            if dout == (-din[0], -din[1], -din[2]):
                continue
            m = (c[0] + dout[0], c[1] + dout[1], c[2] + dout[2])
            if not boxed(m):
                continue
            k = _kind(site, m, tier, rooms, outside)
            if k is None or n + 1 + h(m) / least > L + 1 or any(p[0] == m for p in path):
                continue                                   # (a goal farther than the length left: no way there)
            c2 = cost + cost_of[k] + (TURN if dout != din else 0)
            if best.get((m, dout), 1e18) <= c2:
                continue
            heapq.heappush(heap, (c2 + h(m), c2, n + 1, m, dout, path + ((m, dout, k),)))
    return None


def _orient(key, dirs):
    """An orientation (fwd, up) of piece key whose ports are exactly the grid directions `dirs` (a subset
    for junction-like pieces with more ports than needed), or None."""
    d = defs()[key]
    want = set(dirs)
    for f, u, R in armorfit.orientations():
        got = {tuple(int(x) for x in np.rint(R @ np.array(armorfit.DIRS[p["dir"]], float))) for p in d["conveyor_ports"]}
        if (len(got) == 2 and got == want) or (len(got) > 2 and want <= got):
            return f, u
    return None


def style(site, size):
    """{kind: {"straight": key, "bend": key}}: the source's conveyor pieces per kind of cell."""
    use = {k: collections.Counter() for k in ("inside", "hull", "outside")}
    for a in site.anchors:
        if a["grid"] != site.gi or not a["key"].split("/")[0] in ("Conveyor", "ConveyorConnector"):
            continue
        c = cells_of(a)[0]
        kind = "hull" if any(n not in site.occ and not site.inside(n)
                             for n in [(c[0] + d[0], c[1] + d[1], c[2] + d[2]) for d in NEIGH]) else "inside"
        use[kind][a["key"]] += 1
    out = {}
    for kind, cnt in use.items():
        straight = bend = None
        for key, _ in cnt.most_common():
            ports = defs()[key]["conveyor_ports"]
            if len(ports) == 2:
                opp = armorfit.DIRS[ports[0]["dir"]] == tuple(-x for x in armorfit.DIRS[ports[1]["dir"]])
                if opp and straight is None:
                    straight = key
                if not opp and bend is None:
                    bend = key
            elif len(ports) > 2 and straight is None and bend is None:
                straight = bend = key
        if kind == "hull" and (straight is None or bend is None):
            straight, bend = straight or DUCT[size][0], bend or DUCT[size][1]
        out[kind] = {"straight": straight or JUNCTION[size], "bend": bend or JUNCTION[size]}
    out["outside"] = out.get("outside") or out["inside"]
    prefs = site.ctx.get("prefs")
    if prefs is not None:                                   # the build's block style and DLC preferences
        for kind in out:
            out[kind] = {shape: prefs.choose(key, site.gi) or prefer(site, JUNCTION[size]) for shape, key in out[kind].items()}
    return out


def prefer(site, key):
    """A piece in the build's preferred style (the base junction when nothing else is allowed)."""
    prefs = site.ctx.get("prefs")
    return (prefs.choose(key, site.gi) if prefs is not None else None) or key


REINFORCED = {"Large": {"straight": "ConveyorConnector/ConveyorTubeDuct", "bend": "ConveyorConnector/ConveyorTubeDuctCurved",
                        "t": "Conveyor/ConveyorTubeDuctT"},
              "Small": {"straight": "ConveyorConnector/ConveyorTubeDuctSmall",
                        "bend": "ConveyorConnector/ConveyorTubeDuctSmallCurved", "t": "Conveyor/ConveyorTubeDuctSmallT"}}


# the heavy industry pipes: exposed pieces, not airtight and not a full cube (never hull, wall, floor or ceiling); large
# grid only
INDUSTRIAL = {"Large": {"straight": "ConveyorConnector/LargeBlockConveyorPipeSeamless",
                        "bend": "ConveyorConnector/LargeBlockConveyorPipeCorner", "t": "Conveyor/LargeBlockConveyorPipeT",
                        "cross": "Conveyor/LargeBlockConveyorPipeIntersection",
                        "junction": "Conveyor/LargeBlockConveyorPipeJunction"}}
PIECE_SETS = ("source", "junction", "reinforced", "industrial")
CONTEXTS = ("hull", "inside", "outside")
EXPOSED_SETS = ("industrial",)                            # (sets that may not stand in the hull or bound a room's air)


def conveyor_pieces(auto):
    """--conveyor-pieces ("conveyorpieces:..." in auto): the piece set conveyor routes end as, by where each piece runs:
    {"hull": set, "inside": set, "outside": set}. hull: in the hull's armour (a piece in place of plating); inside: within
    the hull (dead space, or beside a room's air: then it is the room's wall, floor or ceiling and takes the hull's set,
    an exposed set never); outside: in open space outside the hull. Sets: source (the routing style's pieces, the
    default), junction (the full junction), reinforced (the reinforced conveyor tubes: straight, curved, T; a junction
    where those can't), industrial (the heavy industry pipes: straight, corner, T, cross, junction; inside or outside
    only). Written CTX=SET,... or one SET for all three (the bare word junction keeps its first meaning: the routing
    style's)."""
    out = dict.fromkeys(CONTEXTS, "source")
    for x in auto or ():
        if not x.startswith("conveyorpieces:"):
            continue
        v = x.split(":", 1)[1]
        if "=" not in v:
            out = dict.fromkeys(CONTEXTS, "source" if v == "junction" else v)
            continue
        for part in v.replace(":", ",").split(","):
            k, _, s_ = part.partition("=")
            if k in CONTEXTS and s_ in PIECE_SETS:
                out[k] = s_
    return out


def _shape(used):
    """A piece's shape from the port directions it uses: straight, bend, t, cross or junction (any other)."""
    opp = [v for v in used if (-v[0], -v[1], -v[2]) in used]
    if len(used) == 2:
        return "straight" if opp else "bend"
    if len(used) == 3 and len(opp) == 2:
        return "t"
    if len(used) == 4 and len(opp) == 4:
        return "cross"
    return "junction"


def _orients(key, dirs):
    """Every orientation (fwd, up) of piece key whose ports are exactly the directions dirs, or include them where the
    piece has more ports than the shape asks (a junction)."""
    d = defs()[key]
    want = set(dirs)
    out = []
    for f, u, R in armorfit.orientations():
        got = {tuple(int(x) for x in np.rint(R @ np.array(armorfit.DIRS[p["dir"]], float))) for p in d["conveyor_ports"]}
        if got == want or (len(got) > len(want) and want <= got):
            out.append((f, u))
    return out


def _context(site, a, cell):
    """Where an added piece runs: hull (in place of plating), inside or outside the hull (the route's own word, else
    the cell's)."""
    k = a.get("route_kind")
    if k in CONTEXTS:
        return k
    if not site.inside(cell):
        return "outside"
    return "hull" if any(site.free_out((cell[0] + d[0], cell[1] + d[1], cell[2] + d[2])) for d in NEIGH) else "inside"


def _set_xml(a, key, f, u):
    e = ET.fromstring(a["xml"])
    e.set("{http://www.w3.org/2001/XMLSchema-instance}type", "MyObjectBuilder_" + key.split("/")[0])
    e.find("SubtypeName").text = key.split("/", 1)[1]
    bo = e.find("BlockOrientation")
    if bo is None:
        bo = ET.SubElement(e, "BlockOrientation")
    bo.set("Forward", f)
    bo.set("Up", u)
    a.update(key=key, fwd=f, up=u, xml=ET.tostring(e, encoding="unicode"))


def piece_sets(site, changes, sets):
    """--conveyor-pieces (the owner, 2026-11-20: "prefer armored conveyors when they run through hull/armor unless it
    would cause an air leak regardless of orientation (then use junction to seal the leak opening) or if the additional
    ports are needed. Outside of the hull/skin armor placement, prefer DLC style choices, such as using the Industrial
    conveyors ... The armored conveyors can also serve as floor/wall/ceiling, so long as the floor is the flat armor
    surface ... The industrial conveyor ... is not a full-size block, so it is not suitable for hull/skin/wall/floor/
    ceiling"): once every route is laid, each one-cell conveyor piece the build added takes its context's set (sets:
    conveyor_pieces) in the shape of the ports it uses (straight, bend, T, cross, junction). A piece beside a room's air
    bounds the room and takes the hull's set. Every face a piece turns to air inside the hull must seal unless the set
    is exposed and that air no room's; where no orientation of the set's piece does (or the set lacks the shape: a
    reinforced cross), the full junction, armoured all round. No neighbour is left joined by nothing, and a swap is kept
    only where the rooms stay as sealed. A set the grid or the DLC filter doesn't allow (the pipes: large grid, Heavy
    Industry) leaves the routing style's pieces and warns. Returns ({context: pieces changed}, [warnings])."""
    size = "Small" if getattr(site, "size", "Large") == "Small" else "Large"
    if all(v == "source" for v in sets.values()):
        return collections.Counter(), []
    prefs = site.ctx.get("prefs")
    warns = collections.defaultdict(list)                # {reason: [contexts]}
    table = {"reinforced": REINFORCED[size], "industrial": INDUSTRIAL.get(size) or {}}
    usable = {}
    for ctx, set_ in sets.items():
        if set_ in table:
            keys = [k for k in table[set_].values() if k in defs()]
            if not keys:
                warns["the %s set has no %s-grid pieces" % (set_, size.lower())].append(ctx)
                usable[ctx] = "source"
                continue
            if prefs is not None and not all(prefs.allowed(k) for k in keys):
                warns["the %s set needs %s, which the DLC filter leaves out" % (
                    set_, ", ".join(sorted({x for k in keys for x in (defs()[k].get("dlcs") or [])})))].append(ctx)
                usable[ctx] = "source"
                continue
        usable[ctx] = set_
    removed = {id(a) for k, a in changes if k == "remove"}
    from ..analyze import air as air_mod
    from .furnish import _model
    outside = set(air_mod.envelope(_model(site).main)["open"])   # (open space outside the hull: no air to hold)
    # a room's air as it stands now: every air volume the walk reaches (a room's pockets and the air a moved block left
    # too), and the cells the build started as room
    lived = set(getattr(site, "lived", ()) or ())
    a0_ = air_mod.analyse(_model(site))
    rooms = set(getattr(site, "rooms", ())) | {tuple(int(v) for v in c) for r in a0_["rooms"]
                                               if not lived or any(tuple(int(v) for v in c) in lived for c in r)
                                               for c in r}
    junction = prefer(site, JUNCTION[size])

    def held_air():                                       # (the air sealed rooms hold)
        a_ = air_mod.analyse(_model(site))
        return sum(len(r) for r, sl in zip(a_["rooms"], a_["sealed"]) if sl)
    air0 = held_air()
    swaps = []                                            # (the piece, its fields before, after, context)
    for k, a in changes:
        if k != "add" or id(a) in removed or a.get("stage") != "networks" or len(cells_of(a)) != 1:
            continue
        if a["key"].split("/")[0] not in ("Conveyor", "ConveyorConnector") or a["key"] not in defs():
            continue
        cell = tuple(int(v) for v in a["min"])
        if site.occ.get(cell) is not a:
            continue
        used = []
        for pc, pv, _ in ports_of(a):
            n = (pc[0] + pv[0], pc[1] + pv[1], pc[2] + pv[2])
            b = site.occ.get(n)
            if b is not None and b is not a and any(q == n and qv == (-pv[0], -pv[1], -pv[2])
                                                    for q, qv, _ in ports_of(b)):
                used.append(pv)
        if len(used) < 2:
            continue
        ctx = _context(site, a, cell)
        air_in = [d for d in NEIGH if d not in used for n in [(cell[0] + d[0], cell[1] + d[1], cell[2] + d[2])]
                  if n not in site.occ and n not in outside and n not in getattr(site, "others", ())]
        bounds = ctx == "inside" and (cell in rooms or any(                # (a piece in a room's pocket, or beside
            (cell[0] + d[0], cell[1] + d[1], cell[2] + d[2]) in rooms for d in NEIGH if d not in used))   # its air)
        set_ = usable["hull"] if bounds else usable[ctx]
        if set_ in EXPOSED_SETS and (ctx == "hull" or bounds):
            set_ = "source"
        if set_ == "source":
            continue
        shape = _shape(used)
        key = table[set_].get(shape) if set_ in table else None
        if key is not None and set_ not in EXPOSED_SETS:
            key = prefer(site, key)
            if key not in table[set_].values():
                key = None                                # (the build's style keeps the junction)
        cands = []
        for key_ in ([key] if key else []) + [junction]:
            if key_ not in defs():
                continue
            for o in _orients(key_, used):
                if any(not _seals_face(key_, o[0], o[1], d) for d in air_in
                       if set_ not in EXPOSED_SETS or key_ == junction
                       or (cell[0] + d[0], cell[1] + d[1], cell[2] + d[2]) in rooms):
                    continue                              # (a face toward air inside the hull: it must seal)
                if _strands(site, cell, key_, o, set()):
                    continue
                cands.append((key_, o))
            if cands:
                break
        if not cands:
            continue
        if any(c_ == (a["key"], (a["fwd"], a["up"])) for c_ in cands):
            continue                                      # (already the set's piece: as it stands)
        ports_ = set(used)
        best = max(cands, key=lambda c_: _face_score(site, dict(a, key=c_[0]), c_[1][0], c_[1][1], ports_)
                   if c_[0] != junction else 0)
        before = {k_: a[k_] for k_ in ("key", "fwd", "up", "xml")}
        _set_xml(a, best[0], best[1][0], best[1][1])
        swaps.append((a, before, {k_: a[k_] for k_ in ("key", "fwd", "up", "xml")}, "room" if bounds else ctx))
    if swaps and held_air() < air0:
        # a tube's faces toward its conveyor neighbours pass air along a run of them (a room's air out through two
        # tubes in the hull, the face checks above don't see): each kept only where the rooms stay as sealed
        for a, before, _, _ in swaps:
            a.update(before)
        kept = []
        for sw in swaps:
            sw[0].update(sw[2])
            if held_air() < air0:
                sw[0].update(sw[1])
            else:
                kept.append(sw)
        swaps = kept
    return collections.Counter(sw[3] for sw in swaps), ["%s: %s" % (" and ".join(c), w) for w, c in warns.items()]


def reinforce(site, changes):
    """The reinforced tubes in every context (--conveyor-pieces reinforced, round 11): how many pieces changed."""
    return sum(piece_sets(site, changes, dict.fromkeys(CONTEXTS, "reinforced"))[0].values())


def _seals_face(key, fwd, up, d):
    """Whether a one-cell piece posed (fwd, up) seals its face toward world direction d (the definition's airtight
    faces, as air.seals reads a block's)."""
    dd = defs().get(key) or {}
    if dd.get("airtight") is not None:
        return bool(dd["airtight"])
    loc = tuple(int(v) for v in np.rint(blueprint.block_basis(fwd, up).T @ np.array(d, float)))
    name = next((n for n, v in armorfit.DIRS.items() if tuple(v) == loc), None)
    faces = (dd.get("pressurized") or {}).get("0,0,0") or {}
    return name in (faces.get("always") or ())


def _face_score(site, a, f, u, ports):
    """A one-cell conveyor piece posed (f, u): how far out its armoured (airtight) faces look, its ports aside. A face
    looks out by how near open space outside lies that way (3 the next cell, 2 the one past it, 1 the third), and a
    face toward air inside the hull counts 1 (it holds the air)."""
    cell = tuple(int(v) for v in a["min"])
    s_ = 0
    for d in NEIGH:
        if d in ports or not _seals_face(a["key"], f, u, d):
            continue
        for k in (1, 2, 3):
            n = (cell[0] + d[0] * k, cell[1] + d[1] * k, cell[2] + d[2] * k)
            if n in getattr(site, "others", ()):
                break
            if n not in site.occ and not site.inside(n):
                s_ += 4 - k
                break
            if n not in site.occ and k == 1:
                s_ += 1
                break
    return s_


def _shows_scaffold(site, a, f, u, ports):
    """Whether a piece posed (f, u) turns an open face (not a port, not airtight: a tube's supports) toward open space
    outside or a hull piece that doesn't cover it."""
    cell = tuple(int(v) for v in a["min"])
    for d in NEIGH:
        if d in ports or _seals_face(a["key"], f, u, d):
            continue
        n = (cell[0] + d[0], cell[1] + d[1], cell[2] + d[2])
        nb = site.occ.get(n)
        if nb is None:
            if not site.inside(n) and n not in getattr(site, "others", ()):
                return True
        elif nb.get("stage") == "skin" and not (len(cells_of(nb)) == 1 and _seals_face(
                nb["key"], nb["fwd"], nb["up"], (-d[0], -d[1], -d[2]))):
            return True
    return False


def face_out(site, changes):
    """Every one-cell conveyor piece the build added turned about its ports so its armoured faces (airtight) face open
    space: outside the hull first, then air inside it (the owner, 2026-11-20: the H2 thrusters' armoured conveyors
    "appear to be the same orientation instead of mirrored (so the port side has armor facing out, and the starboard
    side has the scaffold/support side facing out). Preference is armor facing out"). Its ports stay where they are;
    a tie keeps the piece as it is; one whose supports still show (open space outside, or a hull piece that doesn't
    cover the face) is made a junction, armoured all round. Returns how many turned or made junctions."""
    removed = {id(a) for k, a in changes if k == "remove"}
    from ..analyze import air as air_mod
    from .furnish import _model
    pieces = [a for k, a in changes if k == "add" and id(a) not in removed and a.get("stage") == "networks"]
    if not pieces:
        return 0
    before_ = {id(a): {k_: a[k_] for k_ in ("key", "fwd", "up", "xml")} for a in pieces}

    def held_air():                                       # (the air sealed rooms hold)
        a_ = air_mod.analyse(_model(site))
        return sum(len(r) for r, sl in zip(a_["rooms"], a_["sealed"]) if sl)
    air0 = held_air()
    turned = 0
    for k, a in changes:
        if k != "add" or id(a) in removed or a.get("stage") != "networks" or len(cells_of(a)) != 1:
            continue
        if a["key"].split("/")[0] not in ("Conveyor", "ConveyorConnector") or a["key"] not in defs():
            continue
        if any(a["key"] in t.values() for t in INDUSTRIAL.values()):
            continue                                      # (an exposed piece: meant to show)
        cell = tuple(int(v) for v in a["min"])
        if site.occ.get(cell) is not a:
            continue
        ports = {tuple(int(x) for x in np.rint(blueprint.block_basis(a["fwd"], a["up"]) @ np.array(
            armorfit.DIRS[p["dir"]], float))) for p in defs()[a["key"]]["conveyor_ports"]}

        def score(f, u):
            return _face_score(site, a, f, u, ports)
        best, best_s = None, score(a["fwd"], a["up"])
        for f, u, R in armorfit.orientations():
            got = {tuple(int(x) for x in np.rint(R @ np.array(armorfit.DIRS[p["dir"]], float)))
                   for p in defs()[a["key"]]["conveyor_ports"]}
            if got != ports or (f, u) == (a["fwd"], a["up"]):
                continue
            if any(d not in ports and not _seals_face(a["key"], f, u, d) and n not in site.occ and site.inside(n)
                   for d in NEIGH for n in [(cell[0] + d[0], cell[1] + d[1], cell[2] + d[2])]):
                continue                                  # (never its supports toward air inside: a room's air out)
            sc = score(f, u)
            if sc > best_s:
                best, best_s = (f, u), sc
        f_, u_ = best or (a["fwd"], a["up"])
        if _shows_scaffold(site, a, f_, u_, ports):         # no turn hides it: a junction, armoured all round
            jk = prefer(site, JUNCTION["Small" if getattr(site, "size", "Large") == "Small" else "Large"])
            if jk != a["key"] and jk in defs():
                e = ET.fromstring(a["xml"])
                e.set("{http://www.w3.org/2001/XMLSchema-instance}type", "MyObjectBuilder_" + jk.split("/")[0])
                e.find("SubtypeName").text = jk.split("/", 1)[1]
                bo = e.find("BlockOrientation")
                if bo is None:
                    bo = ET.SubElement(e, "BlockOrientation")
                bo.set("Forward", "Forward")
                bo.set("Up", "Up")
                a.update(key=jk, fwd="Forward", up="Up", xml=ET.tostring(e, encoding="unicode"))
                turned += 1
                continue
        if best is None:
            continue
        e = ET.fromstring(a["xml"])
        bo = e.find("BlockOrientation")
        if bo is None:
            bo = ET.SubElement(e, "BlockOrientation")
        bo.set("Forward", best[0])
        bo.set("Up", best[1])
        a.update(fwd=best[0], up=best[1], xml=ET.tostring(e, encoding="unicode"))
        turned += 1
    turned += _mirror_twins(site, changes, removed)
    swaps = [(a, before_[id(a)], {k_: a[k_] for k_ in ("key", "fwd", "up", "xml")}) for a in pieces
             if (a["key"], a["fwd"], a["up"]) != (before_[id(a)]["key"], before_[id(a)]["fwd"], before_[id(a)]["up"])]
    if swaps and held_air() < air0:                       # (a scaffold face turned toward a room's air: each turn
        for a, b0, _ in swaps:                            # kept only where the rooms stay as sealed)
            a.update(b0)
        turned = 0
        for a, b0, b1 in swaps:
            a.update(b1)
            if held_air() < air0:
                a.update(b0)
            else:
                turned += 1
    return turned


def _mirror_twins(site, changes, removed):
    """Added conveyor pieces standing mirrored across the centreline, one the same kind as the other: the second
    turned to the mirror image of the first where it seals the same faces toward open space and its ports stay (a
    mirrored ship's pieces mirrored). How many turned."""
    if getattr(site, "axis", None) is None or not hasattr(site, "mirror_cell"):
        return 0
    from ..lib import symmetry
    by_cell = {}
    for k, a in changes:
        if k == "add" and id(a) not in removed and a.get("stage") == "networks" and len(cells_of(a)) == 1                 and site.occ.get(tuple(int(v) for v in a["min"])) is a:
            by_cell[tuple(int(v) for v in a["min"])] = a
    turned = 0
    for c, a in sorted(by_cell.items()):
        mc = tuple(int(v) for v in site.mirror_cell(c))
        b = by_cell.get(mc)
        if b is None or mc <= c or b["key"] != a["key"]:
            continue
        mk, mf, mu, _ = symmetry.mirror_orientation(a["key"], a["fwd"], a["up"], "XYZ"[site.axis])
        if mk != b["key"] or (mf, mu) == (b["fwd"], b["up"]):
            continue
        pb = {tuple(int(x) for x in np.rint(blueprint.block_basis(b["fwd"], b["up"]) @ np.array(
            armorfit.DIRS[p["dir"]], float))) for p in defs()[b["key"]]["conveyor_ports"]}
        pm = {tuple(int(x) for x in np.rint(blueprint.block_basis(mf, mu) @ np.array(
            armorfit.DIRS[p["dir"]], float))) for p in defs()[b["key"]]["conveyor_ports"]}
        if pm != pb:
            continue
        if _face_score(site, b, mf, mu, pb) < _face_score(site, b, b["fwd"], b["up"], pb):
            continue                                      # (its side differs: its own best stays)
        e = ET.fromstring(b["xml"])
        bo = e.find("BlockOrientation")
        if bo is None:
            bo = ET.SubElement(e, "BlockOrientation")
        bo.set("Forward", mf)
        bo.set("Up", mu)
        b.update(fwd=mf, up=mu, xml=ET.tostring(e, encoding="unicode"))
        turned += 1
    return turned


def _face_mount(key, fwd, up, d):
    """The share of a block's face toward world direction d that has mount points (blockfaces.coverage)."""
    from .. import blockfaces
    loc = tuple(int(v) for v in np.rint(blueprint.block_basis(fwd, up).T @ np.array(d, float)))
    return blockfaces.coverage(key).get(loc, 0.0)


def _strands(site, cell, key, o, route_cells):
    """Whether piece key, posed o at cell, leaves a neighbour joined by nothing (verify.loose): a one-cell block whose
    face toward the cell has mount points, the piece's face there none, and no other face of it meeting a neighbour's
    with mount points (the carrier's gyro on a stretched conveyor line: a pipe corner where a curved duct held it)."""
    for d in NEIGH:
        n = (cell[0] + d[0], cell[1] + d[1], cell[2] + d[2])
        b = site.occ.get(n)
        if n in route_cells or b is None or len(cells_of(b)) != 1:
            continue
        back = (-d[0], -d[1], -d[2])
        if _face_mount(b["key"], b["fwd"], b["up"], back) <= 0 or _face_mount(key, o[0], o[1], d) > 0:
            continue
        held = False
        for d2 in NEIGH:
            m = (n[0] + d2[0], n[1] + d2[1], n[2] + d2[2])
            o2 = site.occ.get(m)
            if d2 == back or o2 is None or _face_mount(b["key"], b["fwd"], b["up"], d2) <= 0:
                continue
            if m in route_cells or len(cells_of(o2)) > 1 or \
                    _face_mount(o2["key"], o2["fwd"], o2["up"], (-d2[0], -d2[1], -d2[2])) > 0:
                held = True
                break
        if not held:
            return True
    return False


def build_pieces(site, route_, pal, size, new_eid):
    """The route as conveyor anchors, and the hull cells it swaps. A piece's saved fields are the game's for
    its type (type, subtype, entity, position, orientation, colour, builder); its colour is the source's
    conveyors' (or, swapped into the hull, the armour's it replaces), so the skin looks the same."""
    conv = [a for a in site.anchors if a["grid"] == site.gi and a["key"].split("/")[0] in ("Conveyor", "ConveyorConnector")]
    col = collections.Counter()
    built_by = None
    for a in conv or site.anchors:
        e = ET.fromstring(a["xml"])
        c = e.find("ColorMaskHSV")
        if c is not None:
            col[tuple(c.get(k) for k in "xyz")] += 1
        built_by = built_by or e.findtext("BuiltBy")
    colour = col.most_common(1)[0][0] if col else None
    out, replaced = [], []
    route_cells = {c_ for c_, *_ in route_.cells}
    for cell, din, dout, kind in route_.cells:
        dirs = {(-din[0], -din[1], -din[2]), dout}
        key = pal[kind]["straight" if dout == din else "bend"]
        if kind == "hull" and any((cell[0] + d[0], cell[1] + d[1], cell[2] + d[2]) in getattr(site, "rooms", ())
                                  for d in NEIGH):
            # beside a room's air (the stretch's open interior): the full junction, airtight on every face, where an
            # armoured duct seals only three and would let the room's air out (the owner's choice, 2026-11-17)
            key = prefer(site, JUNCTION[size])
        o = _orient(key, dirs)
        if o is None or _strands(site, cell, key, o, route_cells):   # the style's piece can't (or would leave a
            key = prefer(site, JUNCTION[size])                         # neighbour held by nothing): a junction can
            o = _orient(key, dirs)
        c = colour
        if kind == "hull":
            old = ET.fromstring(site.occ[cell]["xml"]).find("ColorMaskHSV")
            c = tuple(old.get(k) for k in "xyz") if old is not None else colour
            replaced.append(cell)
        e = ET.Element("MyObjectBuilder_CubeBlock", {"{http://www.w3.org/2001/XMLSchema-instance}type":
                                                      "MyObjectBuilder_" + key.split("/")[0]})
        ET.SubElement(e, "SubtypeName").text = key.split("/", 1)[1]
        ET.SubElement(e, "EntityId").text = new_eid()
        ET.SubElement(e, "Min", {"x": str(cell[0]), "y": str(cell[1]), "z": str(cell[2])})
        ET.SubElement(e, "BlockOrientation", {"Forward": o[0], "Up": o[1]})
        if c:
            ET.SubElement(e, "ColorMaskHSV", {"x": c[0], "y": c[1], "z": c[2]})
        if built_by:
            ET.SubElement(e, "BuiltBy").text = built_by
        out.append({"grid": site.gi, "stage": "networks", "key": key, "min": list(cell), "fwd": o[0], "up": o[1],
                    "xml": ET.tostring(e, encoding="unicode"), "route_kind": kind})
    return out, replaced
