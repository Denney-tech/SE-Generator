"""Target adjustment: bend the anchors, as little as the fidelity allows, until the build meets its targets
(plan, "Targets and flexibility").

  adjust(design, placed, ctx, spec, symmetric=True, auto=(), fidelity_of) -> changes   (raises TargetsUnmet)

Each changed target is met by the least flexible action its owning stage's fidelity allows, on the ladder:
keep (add or remove only) >= 0.95, swap >= 0.7, shift >= 0.5, re-place >= 0.3, style only below.

Additions (every tier from keep):
  thrust    accel.<dir> / thrust.<dir>: more of the thrusters that already push that way (the most common
            subtype of the most common type among them), outside the hull and clear of other grids, mounted by
            the back face on the design's own blocks (mounting on an addition would be growing the hull: the
            owner's call), out of every flame path and with their own clear for FLAME cells, clustered with
            their siblings and sticking out least.
  cargo     more of the design's most common cargo container, in the hull's dead space (empty cells inside
            the hull that no room or walkway uses), clustered with the cargo it has.
Every addition comes in mirrored pairs across the design's mirror plane when symmetry is on, in whole steps
closest to the target; a copy takes a sibling's settings and groups, so the controls that work the group work
it. An addition with conveyor ports is joined to the network it needs (hydrogen thrusters to the hydrogen
network, cargo to the main cargo network): directly when a port faces a free port of it, else by a route
(routing.py: the loose connection rule; through the hull only from the swap tier, where hull armour is swapped
for an armoured duct). A placement that can't be connected isn't taken.
Anything else pauses: the report says what's unmet and why, what the user can adjust, and which automatic
adjustments (`auto`) apply: 'most' (take the most that fits), 'asymmetric' (allow unpaired additions), 'ion'
(ion thrusters where hydrogen can't be connected).
"""
import collections
import random
import xml.etree.ElementTree as ET

import numpy as np

from .. import blueprint
from ..analyze.model import defs
from ..analyze.shell import ship_axes, ship_dir
from ..lib import armorfit, symmetry
from . import routing, systems
from .skin import _volume, cells_of

TOLERANCE = 0.02                   # a target counts as met within 2 %
TIERS = [(0.95, "keep"), (0.7, "swap"), (0.5, "shift"), (0.3, "re-place"), (0.0, "style only")]
FLAME = 3                          # cells ahead of a thruster's flame face that must be clear
ROUTE_TRIES = 30                   # best-scoring placements tried for a connection before giving up
CHOOSE_FROM = 8                    # placements compared for the least conveyor once one connects
OWNER = {"accel": "placement", "thrust": "placement", "cargo": "placement", "power": "placement",
         "storage": "placement", "h2": "placement", "o2": "placement", "turrets": "placement",
         "weapons": "placement", "drills": "modules", "welders": "modules", "grinders": "modules",
         "refineries": "placement", "assemblers": "placement", "crew": "placement"}
NEIGH = routing.NEIGH


class TargetsUnmet(Exception):
    def __init__(self, report):
        super().__init__("\n".join(report["lines"]))
        self.report = report


def tier(f):
    return next(name for lim, name in TIERS if f >= lim)


def _pose(grid_xml):
    """(R, position, cell size) of a grid from its saved fields: axes in world, metres."""
    g = ET.fromstring(grid_xml)
    po = g.find("PositionAndOrientation")

    def vec(tag, default):
        e = po.find(tag) if po is not None else None
        return np.array([float(e.get(k, 0)) for k in "xyz"]) if e is not None else np.array(default, float)
    pos = vec("Position", (0, 0, 0))
    fwd = vec("Forward", (0, 0, -1))
    up = vec("Up", (0, 1, 0))
    fwd, up = fwd / np.linalg.norm(fwd), up / np.linalg.norm(up)
    R = np.column_stack([np.cross(fwd, up), up, -fwd])
    return R, pos, 0.5 if (g.findtext("GridSizeEnum") or "Large") == "Small" else 2.5


def flame_cells(a):
    """The cells ahead of a thruster's flame face (FLAME deep), in its grid."""
    cells = cells_of(a)
    R = blueprint.block_basis(a["fwd"], a["up"])
    front = tuple(int(x) for x in np.rint(R @ np.array(armorfit.DIRS["Forward"], float)))
    cs = set(cells)
    out = set()
    for c in cells:
        for k in range(1, FLAME + 1):
            n = (c[0] + front[0] * k, c[1] + front[1] * k, c[2] + front[2] * k)
            if n not in cs:
                out.add(n)
    return out


class Site:
    """The main grid as placed so far: occupancy, the hull volume, rooms, the mirror plane, groups."""

    def __init__(self, design, placed, ctx, fid):
        self.design, self.ctx = design, ctx
        self.gi = next(g["index"] for g in design["grids"] if g["role"] == "main")
        self.size = "Large" if design["grids"][self.gi]["size"] == "large" else "Small"
        self.anchors = [a for blocks in placed.values() for a in blocks]
        self.occ = {}
        for a in self.anchors:
            if a["grid"] == self.gi:
                for c in cells_of(a):
                    self.occ[c] = a
        self.volume, self.lo = _volume(self.gi, ctx, [])
        poses = {g["index"]: _pose(g["xml"]) for g in design["grids"]}
        R0, p0, s0 = poses[self.gi]
        # other grids' blocks (rigs on joints, docked craft) in the main grid's cells: nothing goes there
        self.others = set()
        for a in self.anchors:
            if a["grid"] == self.gi:
                continue
            R, p, s = poses[a["grid"]]
            for c in cells_of(a):
                w = R @ (np.array(c, float) * s) + p
                self.others.add(tuple(int(v) for v in np.rint(R0.T @ (w - p0) / s0)))
        # the rooms (cells people use): never a conveyor or a cargo container
        self.rooms = set()
        for room in (design["plan"].get("rooms") or []):
            for w in room["cells"]:
                self.rooms.add(tuple(int(v) for v in np.rint(R0.T @ (np.array(w, float) - p0) / s0)))
        fr = design["plan"]["frame"]
        self.f, self.u, self.r = ship_axes(fr)
        self.axis = "xyz".index(fr["left_right_axis"])
        self.plane = float(fr["left_right_symmetry"]["plane"])
        self.flame = set()
        for a in self.anchors:
            if a["grid"] == self.gi and a["key"].startswith("Thrust/"):
                self.flame |= flame_cells(a)
        self.original = set(self.occ)
        self.used_eids = set()
        for a in self.anchors:
            e = ET.fromstring(a["xml"]).findtext("EntityId")
            if e:
                self.used_eids.add(e)
        self.header = ctx.setdefault("grid_xml", {}).get(self.gi) or design["grids"][self.gi]["xml"]
        self.fid = fid
        self.rng = random.Random(ctx.get("seed", 1))
        self.pal = None

    def inside(self, c):
        v = np.array(c) - self.lo
        return all(0 <= v[k] < self.volume.shape[k] for k in range(3)) and bool(self.volume[tuple(v)])

    def free_out(self, c):
        """Open space outside the hull, clear of every block and flame."""
        return c not in self.occ and c not in self.others and not self.inside(c) and c not in self.flame

    def dead(self, c):
        """Dead space: an empty cell inside the hull that no room uses."""
        return c not in self.occ and c not in self.others and self.inside(c) and c not in self.rooms and c not in self.flame

    def mirror_cell(self, c):
        m = list(c)
        m[self.axis] = int(round(2 * self.plane - c[self.axis]))
        return tuple(m)

    def ship(self, v):
        return ship_dir(np.array(v), self.f, self.u, self.r)

    def new_eid(self):
        while True:
            e = str(self.rng.randrange(72057594037927936, 144115188075855872))
            if e not in self.used_eids:
                self.used_eids.add(e)
                return e

    def groups_of(self, cell):
        root = ET.fromstring(self.header)
        out = []
        for g in root.iter("MyObjectBuilder_BlockGroup"):
            if tuple(cell) in [tuple(int(v.findtext(k) or 0) for k in "XYZ") for v in g.iter("Vector3I")]:
                out.append(g.findtext("Name"))
        return out

    def edit_groups(self, add=(), remove=()):
        root = ET.fromstring(self.header)
        rem = {tuple(c) for c in remove}
        for g in root.iter("MyObjectBuilder_BlockGroup"):
            name = g.findtext("Name")
            blocks = g.find("Blocks")
            if blocks is None:
                continue
            for v in list(blocks):
                if tuple(int(v.findtext(k) or 0) for k in "XYZ") in rem:
                    blocks.remove(v)
            for names, cell in add:
                if name in names:
                    v = ET.SubElement(blocks, "Vector3I")
                    for k, x in zip("XYZ", cell):
                        ET.SubElement(v, k).text = str(int(x))
        self.header = ET.tostring(root, encoding="unicode")

    # ---- changes

    def snapshot(self):
        return (dict(self.occ), list(self.anchors), set(self.flame), self.header, set(self.used_eids), self.pal)

    def restore(self, s):
        self.occ, self.anchors, self.flame, self.header, self.used_eids, self.pal = \
            dict(s[0]), list(s[1]), set(s[2]), s[3], set(s[4]), s[5]

    def add(self, a, changes, template=None):
        for c in cells_of(a):
            self.occ[c] = a
        if a["key"].startswith("Thrust/"):
            self.flame |= flame_cells(a)
        self.anchors.append(a)
        if template is not None:
            self.edit_groups(add=[(self.groups_of(cells_of(template)[0]), tuple(a["min"]))])
        changes.append(("add", a))

    def remove(self, a, changes):
        for c in cells_of(a):
            if self.occ.get(c) is a:
                del self.occ[c]
        self.anchors = [b for b in self.anchors if b is not a]
        self.edit_groups(remove=[tuple(a["min"])])
        changes.append(("remove", a))

    def connect(self, a, joins, t):
        """Join an added block's ports to the network(s) holding a block that passes joins(anchor) (named by what
        they hold: network ids change as blocks are added): [] when a port already meets one, the route's pieces
        and the hull cells they swap, or None when it can't be joined."""
        net = routing.Networks(self)
        nets = net.members(lambda b: b is not a and joins(b))
        if not nets:
            return None
        starts = []
        for cell, v, small in routing.ports_of(a):
            f = (cell[0] + v[0], cell[1] + v[1], cell[2] + v[2])
            b = self.occ.get(f)
            if b is not None and b is not a:
                if net.of.get(id(b)) in nets and any(pc == f and pv == (-v[0], -v[1], -v[2]) for pc, pv, _ in routing.ports_of(b)):
                    return [], []
                if t != "keep" and b.get("stage") == "skin" and len(cells_of(b)) == 1:
                    starts.append((f, v))
                continue
            if f not in self.rooms and f not in self.others:
                starts.append((f, v))
        r = routing.route(self, starts, net.open_ports(nets, self), t, frozenset(self.rooms))
        if r is None:
            return None
        if self.pal is None:
            self.pal = routing.style(self, self.size)
        return routing.build_pieces(self, r, self.pal, self.size, self.new_eid)

    def apply_route(self, route_, changes):
        pieces, replaced = route_
        for cell in replaced:
            self.remove(self.occ[cell], changes)
        for p in pieces:
            p["order"] = 3_000_000 + len(changes)
            self.add(p, changes)


def _block(template, key, mn, fwd, up, site, stage="placement"):
    e = ET.fromstring(template["xml"])
    e.find("SubtypeName").text = key.split("/", 1)[1]
    m = e.find("Min")
    for k, v in zip("xyz", mn):
        m.set(k, str(v))
    o = e.find("BlockOrientation")
    if o is None:
        o = ET.Element("BlockOrientation")
        e.insert(list(e).index(m) + 1, o)
    o.set("Forward", fwd)
    o.set("Up", up)
    if e.find("EntityId") is not None:
        e.find("EntityId").text = site.new_eid()
    return {"grid": site.gi, "stage": stage, "key": key, "min": list(mn), "fwd": fwd, "up": up,
            "xml": ET.tostring(e, encoding="unicode")}


def _mirror(site, key, cells, fwd, up, fits):
    """The mirrored placement of a block: () when it lies on the mirror plane, (key, min, fwd, up) when its
    mirror fits too, None when it doesn't."""
    mk, mf, mu, _ = symmetry.mirror_orientation(key, fwd, up, "XYZ"[site.axis])
    mcells = sorted(site.mirror_cell(c) for c in cells)
    if set(mcells) == set(cells):
        return ()
    mmin = tuple(int(v) for v in np.array(mcells).min(0))
    mc = fits(mk, mmin, mf, mu)
    if mc is None or set(mc) & set(cells):
        return None
    return (mk, mmin, mf, mu)


def _grow(site, template, fits, candidates, score, nets, t, value_each, mass_each, have, want, symmetric, changes,
          value_of=lambda v, m: v):
    """Add copies of template (in mirrored pairs when symmetric) until value_of(have, mass) is closest to want.
    candidates: minimum cells to try; fits(key, min, fwd, up) -> cells or None; score(cells) lower is better;
    nets: joins(anchor) -> the network an addition must join holds such a block (None: no connection needed).
    Returns (added, have, mass, why-not or None)."""
    key, fwd, up = template["key"], template["fwd"], template["up"]
    step = 2 if symmetric else 1
    mass = site.mass
    added = 0
    while True:
        now_v = value_of(have, mass)
        nxt = value_of(have + step * value_each, mass + step * mass_each)
        if now_v >= want * (1 - TOLERANCE) or abs(nxt - want) >= abs(now_v - want):
            return added, have, mass, None
        opts = []
        for mn in candidates():
            cells = fits(key, mn, fwd, up)
            if cells is None:
                continue
            pair = _mirror(site, key, cells, fwd, up, fits) if symmetric else ()
            if pair is None:
                continue
            opts.append((score(cells), mn, cells, pair))
        opts.sort(key=lambda o: o[0])

        def attempt(mn, pair):
            """Place and join the block and its twin, one after the other (so the twin's route can join its
            sibling's); the conveyor pieces used, or None (rolled back) when either can't be joined."""
            blocks = [_block(template, key, mn, fwd, up, site)] + ([_block(template, *pair, site)] if pair else [])
            mark = len(changes)
            for b in blocks:
                site.add(b, changes, template)
                if nets is not None:
                    r = site.connect(b, nets, t)
                    if r is None:
                        return None, blocks
                    site.apply_route(r, changes)
            return sum(1 for k, a in changes[mark:] if a["stage"] == "networks"), blocks

        # the placements that connect with the least conveyor (the anti-flooding rule), placement score breaking ties
        best = None
        for rank, (sc, mn, cells, pair) in enumerate(opts[:ROUTE_TRIES if nets is not None else 1]):
            state, mark = site.snapshot(), len(changes)
            used, blocks = attempt(mn, pair)
            site.restore(state)
            del changes[mark:]
            if used is None:
                continue
            if best is None or (used, rank) < best[0]:
                best = ((used, rank), mn, pair)
            if used == 0 or (nets is not None and rank >= CHOOSE_FROM and best is not None):
                break
        placed_one = False
        if best is not None:
            used, blocks = attempt(best[1], best[2])
            have += value_each * len(blocks)
            mass += mass_each * len(blocks)
            added += len(blocks)
            placed_one = True
        if not placed_one:
            why = "no more room" if not opts else "no placement could be joined to its conveyor network"
            return added, have, mass, why


def _shell(site):
    out = set()
    for c in site.occ:
        for d in NEIGH:
            n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            if site.free_out(n):
                out.add(n)
    return out


def _thrust(site, dname, want_accel, now, symmetric, auto, t, changes):
    siblings = [a for a in site.anchors if a["grid"] == site.gi and a["key"].startswith("Thrust/")
                and site.ship(-np.array(armorfit.DIRS[a["fwd"]])) == dname]
    if not siblings:
        return "no thrusters push %s to copy (a new kind of thruster is the systems stage's choice below fidelity 0.5)" % dname
    kind_of = lambda a: (defs().get(a["key"]) or {}).get("stats", {}).get("ThrusterType", "Ion")
    kind = collections.Counter(kind_of(a) for a in siblings).most_common(1)[0][0]
    if "ion" in auto and kind == "Hydrogen":
        non_h2 = [a for a in siblings if kind_of(a) != "Hydrogen"]
        if not non_h2:
            return "no non-hydrogen thrusters push %s to copy" % dname
        siblings, kind = non_h2, kind_of(non_h2[0])
    siblings = [a for a in siblings if kind_of(a) == kind]
    key = collections.Counter(a["key"] for a in siblings).most_common(1)[0][0]
    tmpl = next(a for a in siblings if a["key"] == key)
    nets = None
    if kind == "Hydrogen":
        nets = lambda a: a["key"].startswith("OxygenGenerator/") or (
            a["key"].startswith("OxygenTank/") and "Hydrogen" in (defs().get(a["key"], {}).get("stats", {}).get("StoredGasId") or a["key"]))
        if not routing.Networks(site).members(nets):
            return "the thrusters pushing %s are hydrogen, and the design has no hydrogen network to join" % dname
    sib = np.array([c for a in siblings for c in cells_of(a)], float)
    occ = np.array(list(site.occ), float)
    lo, hi = occ.min(0), occ.max(0)

    def fits(k, mn, fwd, up):
        cells = cells_of({"key": k, "min": list(mn), "fwd": fwd, "up": up})
        if not all(site.free_out(c) for c in cells):
            return None
        R = blueprint.block_basis(fwd, up)
        front = tuple(int(x) for x in np.rint(R @ np.array(armorfit.DIRS["Forward"], float)))
        back = tuple(-x for x in front)
        cs = set(cells)
        if not any((c[0] + back[0], c[1] + back[1], c[2] + back[2]) in site.original for c in cells
                   if (c[0] + back[0], c[1] + back[1], c[2] + back[2]) not in cs):
            return None
        for c in cells:
            for k2 in range(1, FLAME + 1):
                n = (c[0] + front[0] * k2, c[1] + front[1] * k2, c[2] + front[2] * k2)
                if n not in cs and (n in site.occ or n in site.others or site.inside(n)):
                    return None
        return cells

    def score(cells):
        p = np.array(cells, float)
        dist = np.min(np.linalg.norm(sib[:, None, :] - p[None, :, :], axis=2))
        stick = np.maximum(p.max(0) - hi, 0).sum() + np.maximum(lo - p.min(0), 0).sum()
        return dist + 2.0 * stick

    force = float(defs()[key]["stats"]["ForceMagnitude"])
    added, have, mass, why = _grow(site, tmpl, fits, lambda: _shell(site), score, nets, t, force,
                                   float(defs()[key].get("mass") or 0), now["thrust." + dname], want_accel,
                                   symmetric, changes, value_of=lambda v, m: v / max(m, 1))
    site.mass = mass
    if why:
        return "%s outside the hull for %s%s thrusters after adding %d: %.2f of %.2f m/s²" % (
            why, "mirrored " if symmetric else "", key.split("/")[1], added, have / mass, want_accel) + (
            " (hydrogen thrusters join the hydrogen network: through the hull only from the swap tier)"
            if kind == "Hydrogen" and t == "keep" else "")
    return None


def _cargo(site, want, now, symmetric, t, changes):
    inv = systems.inventory_volumes()
    boxes = [a for a in site.anchors if a["grid"] == site.gi and a["key"].startswith("CargoContainer/")
             and inv.get(a["key"].split("/", 1)[1])]
    if not boxes:
        return "the design has no cargo container to copy"
    key = collections.Counter(a["key"] for a in boxes).most_common(1)[0][0]
    tmpl = next(a for a in boxes if a["key"] == key)
    net = routing.Networks(site)
    counts = collections.Counter(net.of.get(id(a)) for a in boxes if id(a) in net.of)
    # the main cargo network, named by a container on it
    main_box = next((a for a in boxes if counts and net.of.get(id(a)) == counts.most_common(1)[0][0]), None)
    nets = (lambda a, box=main_box: a is box) if main_box is not None else None
    near = np.array([c for a in boxes for c in cells_of(a)], float)

    def fits(k, mn, fwd, up):
        cells = cells_of({"key": k, "min": list(mn), "fwd": fwd, "up": up})
        return cells if all(site.dead(c) for c in cells) else None

    def score(cells):
        p = np.array(cells, float)
        return float(np.min(np.linalg.norm(near[:, None, :] - p[None, :, :], axis=2)))

    def candidates():
        return [c for c in site.lo_cells() if site.dead(c)] if hasattr(site, "lo_cells") else \
            [tuple(int(v) for v in x + site.lo) for x in np.argwhere(site.volume) if site.dead(tuple(int(v) for v in x + site.lo))]

    added, have, mass, why = _grow(site, tmpl, fits, candidates, score, nets, t, inv[key.split("/", 1)[1]],
                                   float(defs()[key].get("mass") or 0), now["cargo"], want, symmetric, changes)
    site.mass = mass
    if why:
        return "%s in the hull's dead space for %s%s after adding %d: %.1f of %.1f m³" % (
            why, "mirrored " if symmetric else "", key.split("/")[1], added, have, want)
    return None


def adjust(design, placed, ctx, spec, symmetric=True, auto=(), fidelity_of=lambda stage: 1.0):
    if not spec:
        return []
    now = systems.measure(design, [a for blocks in placed.values() for a in blocks])
    want = systems.targets(design, spec)
    site = Site(design, placed, ctx, fidelity_of)
    site.mass = now["mass"]
    symmetric = symmetric and "asymmetric" not in auto
    changes, unmet = [], []
    for target, (src, wanted) in want.items():
        fam = target.split(".")[0]
        stage = OWNER.get(fam, "placement")
        t = tier(fidelity_of(stage))
        have = now.get(target, 0)
        if abs(have - wanted) <= max(TOLERANCE * abs(wanted), 1e-9):
            continue
        why = None
        if t == "style only":
            why = "the %s stage's fidelity leaves its anchors as style only: the systems stage chooses (not built yet)" % stage
        elif wanted < have:
            why = "lowering %s (removing blocks) isn't built yet" % target
        elif fam in ("accel", "thrust"):
            dname = target.split(".")[1]
            want_accel = wanted if fam == "accel" else wanted / max(now["mass"], 1)
            why = _thrust(site, dname, want_accel, now, symmetric, auto, t, changes)
        elif fam == "cargo":
            why = _cargo(site, wanted, now, symmetric, t, changes)
        else:
            why = "adjusting %s isn't built yet" % target
        if why:
            unmet.append((target, src, wanted, why, stage, t))
    if unmet:
        lines = ["targets not met:"]
        opts = set()
        for target, src, wanted, why, stage, t in unmet:
            lines.append("  %s: source %.2f, wanted %.2f: %s (%s stage, %s tier)" % (target, src, wanted, why, stage, t))
            if "hydrogen" in why:
                opts.add("ion")
            if "room" in why or "joined" in why:
                opts.update(["most", "asymmetric"] if symmetric else ["most"])
            if t == "keep" and ("joined" in why or "hydrogen" in why or "room" in why):
                lines.append("    (at the keep tier nothing existing changes: additions mount on the design's own blocks and "
                             "conveyors can't pass through the hull; --stage %s=0.8 allows swapping hull armour for "
                             "armoured ducts; growing the hull is yours to allow)" % stage)
        lines.append("you can: lower a target; lower the owning stage's fidelity" + ("; or apply an automatic adjustment:" if opts else "."))
        for o in sorted(opts):
            lines.append("  --auto %s   %s" % (o, {"ion": "add ion thrusters where hydrogen can't be connected",
                                                  "most": "take the most that fits and report the shortfall",
                                                  "asymmetric": "allow unpaired additions"}[o]))
        report = {"lines": lines, "unmet": unmet, "options": sorted(opts), "changes": len(changes)}
        if "most" not in auto:
            raise TargetsUnmet(report)
        ctx.setdefault("notes", []).extend(lines)
    removed = {id(a) for kind, a in changes if kind == "remove"}
    for stage in list(placed):
        placed[stage] = [a for a in placed[stage] if id(a) not in removed]
    for kind, a in changes:
        if kind == "add" and id(a) not in removed:
            a.setdefault("order", 2_000_000 + len(placed.get(a["stage"], [])))
            placed.setdefault(a["stage"], []).append(a)
    ctx.setdefault("grid_xml", {})[site.gi] = site.header
    after = systems.measure(design, [a for blocks in placed.values() for a in blocks])
    n_add = sum(1 for k, a in changes if k == "add" and id(a) not in removed)
    ctx.setdefault("notes", []).append("changes: %d blocks added (%d conveyor pieces), %d hull blocks swapped out" % (
        n_add, sum(1 for k, a in changes if k == "add" and a["stage"] == "networks" and id(a) not in removed),
        len(removed)))
    for target, (src, wanted) in want.items():
        ctx.setdefault("notes", []).append("target %s: source %.2f, wanted %.2f, built %.2f" % (
            target, src, wanted, after.get(target, 0)))
    return changes
