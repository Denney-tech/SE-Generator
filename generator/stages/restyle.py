"""Style swaps that change a block's geometry: another size, other conveyor ports, or a model turned another way
(the industrial refinery, assembler, container and tank, the Warfare 2 reactors, the industrial large hydrogen
thruster, the modular thrusters, the reskinned landing gear, jump drive and wind turbine ...).

  Swapper(design, placed, ctx, fidelity_of, generated)  the main grid as placed (adjust.Site), for swaps
  .swap(a, new_key) -> None, or [blocker lines]         fit the new block where `a` stands, or say what's in the way
  .finish(placed)                                       the swaps written into the placed stages

A swap is fitted where the block stands:
  - facing: the orientations its type allows. Directional blocks keep their working axis (a thruster's flame, a
    tool's or gun's front: turned only about it; a turret its mount: turned only about its up); production,
    power, storage and the like turn freely (the same up first: upright models keep their walkways upright);
    anything else keeps its facing;
  - footprint: every alignment of the new box that holds the old one (or sits inside it). The cells it takes must
    be empty, outside every room, clear of other thrusters' flames and sub-grids; a thruster's own flame must stay
    clear and out of the hull;
  - conveyors: every connection the old block made is kept, or rerouted (routing.py, at the networks stage's
    tier); a swap never joins two networks that were apart;
  - the placement rules (exposure.py): the new block reached by walking or at least seen where the knobs want
    it (a DLC block must be seen, by default): a requirement refuses a placement, a preference ranks it;
  - a mirrored twin takes the mirror of its twin's placement where that fits.
What's in the way is released by the knobs: armour the skin stage regenerated (skin fidelity below 1) makes room,
conveyor pieces go and are rerouted from the networks stage's swap tier (below 0.95). Functional blocks in the way
(moving them is the shift tier) and room space (re-zoning) are blockers until those are built: the build pauses
and names them.
"""
import collections
import xml.etree.ElementTree as ET

import numpy as np

from .. import blueprint
from ..analyze.model import defs
from ..lib import armorfit, symmetry
from . import exposure, routing
from .adjust import FLAME, Site, flame_cells, tier
from .skin import cells_of

ATTEMPTS = 4                     # placements tried (placed, rerouted) per swap, the best first

# types whose function doesn't hang on their facing (the same up is tried first)
TURN_FREE = {"Refinery", "Assembler", "CargoContainer", "OxygenTank", "BatteryBlock", "Reactor", "HydrogenEngine",
             "Gyro", "JumpDrive", "OxygenGenerator", "UpgradeModule", "RadioAntenna", "Beacon", "OreDetector",
             "SolarPanel"}
# types that work along their front (thrust, tools, fixed guns): turned only about it
TURN_ABOUT_FRONT = {"Thrust", "Drill", "ShipWelder", "ShipGrinder", "SmallGatlingGun", "SmallMissileLauncher",
                    "SmallMissileLauncherReload"}
# types mounted by their base (turrets, wind turbines): turned only about their up
TURN_ABOUT_UP = {"LargeGatlingTurret", "LargeMissileTurret", "InteriorTurret", "WindTurbine", "LandingGear"}


def _vec(fwd, up, name):
    R = blueprint.block_basis(fwd, up)
    return tuple(int(x) for x in np.rint(R @ np.array(armorfit.DIRS[name], float)))


def facings(a, new_key):
    """(fwd, up, turn) the new block may take, turn 0 (the old facing), 1 (the same working axis), 2 (any)."""
    t = a["key"].split("/")[0]
    f0, u0 = _vec(a["fwd"], a["up"], "Forward"), _vec(a["fwd"], a["up"], "Up")
    out = []
    for f, u, _ in armorfit.orientations():
        vf, vu = _vec(f, u, "Forward"), _vec(f, u, "Up")
        if (vf, vu) == (f0, u0):
            out.append((f, u, 0))
        elif t in TURN_ABOUT_FRONT and vf == f0:
            out.append((f, u, 1))
        elif (t in TURN_ABOUT_UP or t in TURN_FREE) and vu == u0:
            out.append((f, u, 1))
        elif t in TURN_FREE:
            out.append((f, u, 2))
    return sorted(out, key=lambda x: x[2])


def _ext(key, fwd, up):
    size = np.array(defs()[key]["size"], int)
    return np.rint(np.abs(blueprint.block_basis(fwd, up)) @ size).astype(int)


def placements(a, new_key):
    """Every (fwd, up, min, turn) of the new block whose box holds the old one or sits inside it."""
    old = np.array(cells_of(a))
    lo, hi = old.min(0), old.max(0) + 1
    out = []
    for f, u, turn in facings(a, new_key):
        e = _ext(new_key, f, u)
        ranges = []
        for k in range(3):
            n_old = hi[k] - lo[k]
            if e[k] >= n_old:
                ranges.append(range(lo[k] - (e[k] - n_old), lo[k] + 1))
            else:
                ranges.append(range(lo[k], lo[k] + (n_old - e[k]) + 1))
        for x in ranges[0]:
            for y in ranges[1]:
                for z in ranges[2]:
                    out.append((f, u, (int(x), int(y), int(z)), turn))
    return out


def connections(site, a):
    """The old block's conveyor connections: {(port cell, dir)} that meet another block's port."""
    out = set()
    for cell, v, small in routing.ports_of(a):
        f = (cell[0] + v[0], cell[1] + v[1], cell[2] + v[2])
        b = site.occ.get(f)
        if b is not None and b is not a and any(pc == f and pv == (-v[0], -v[1], -v[2]) for pc, pv, _ in routing.ports_of(b)):
            out.add((cell, v))
    return out


class Swapper:
    def __init__(self, design, placed, ctx, fidelity_of, generated):
        self.site = Site(design, placed, ctx, fidelity_of)
        self.fid = fidelity_of
        self.generated = generated
        self.changes = []
        self.done = {}                  # id(old) -> the new anchor (for its mirror twin)
        self.twin_of = {}
        self.notes = collections.Counter()
        self.rules = ctx.get("rules")
        self.quota = exposure.Quota(self.rules, self.site) if self.rules is not None else None

    def _tier(self, stage):
        return tier(self.fid(stage))

    def _removable(self, b):
        """What may make room: armour the skin stage generated, conveyor pieces from the networks swap tier."""
        if id(b) in self.generated and b.get("stage") == "skin":
            return True
        return b.get("stage") == "networks" and b["key"].split("/")[0] in routing_types() and self._tier("networks") != "keep"

    def _nets(self):
        n = routing.Networks(self.site)
        groups = collections.defaultdict(set)
        for a in n.blocks:
            groups[n.of[id(a)]].add(id(a))
        return n, groups

    def _twin(self, a):
        cells = {self.site.mirror_cell(c) for c in cells_of(a)}
        b = self.site.occ.get(next(iter(cells)))
        if b is not None and b is not a and set(cells_of(b)) == cells and b["key"].split("/")[0] == a["key"].split("/")[0]:
            return b
        return None

    def _mirrored(self, twin_new):
        mk, mf, mu, _ = symmetry.mirror_orientation(twin_new["key"], twin_new["fwd"], twin_new["up"], "XYZ"[self.site.axis])
        mcells = [self.site.mirror_cell(c) for c in cells_of(twin_new)]
        return mk, mf, mu, tuple(int(v) for v in np.array(mcells).min(0))

    def _check(self, a, cand, old_cells, own_flame, other_flame):
        """Blockers of a placement: [(kind, anchor or None, cell)] (removable ones included, marked)."""
        s = self.site
        out = []
        cells = cells_of(cand)
        for c in cells:
            if c in old_cells:
                continue
            b = s.occ.get(c)
            if b is not None and b is not a:
                out.append(("block", b, c))
            elif c in s.others:
                out.append(("sub-grid", None, c))
            elif c in s.rooms:
                out.append(("room", None, c))
            elif c in other_flame:
                out.append(("flame", None, c))
        if cand["key"].startswith("Thrust/"):
            for c in flame_cells(cand):
                b = s.occ.get(c)
                if b is not None and b is not a:
                    out.append(("own flame", b, c))
                elif c in s.others or (s.inside(c) and c not in own_flame):
                    out.append(("own flame", None, c))
        return out

    def swap(self, a, new_key):
        s = self.site
        old_cells = set(cells_of(a))
        own_flame = flame_cells(a) if a["key"].startswith("Thrust/") else set()
        other_flame = set()
        for b in s.anchors:
            if b is not a and b["grid"] == s.gi and b["key"].startswith("Thrust/"):
                other_flame |= flame_cells(b)
        conn = connections(s, a)
        twin = self._twin(a)
        want = self._mirrored(self.done[id(twin)]) if twin is not None and id(twin) in self.done else None
        scored = []
        for f, u, mn, turn in placements(a, new_key):
            cand = {"grid": a["grid"], "key": new_key, "min": list(mn), "fwd": f, "up": u}
            blockers = self._check(a, cand, old_cells, own_flame, other_flame)
            hard = [x for x in blockers if not (x[1] is not None and x[0] == "block" and self._removable(x[1]))]
            pen = 0
            if self.rules is not None and self.rules.ruled(new_key):
                fail, pen = exposure.judge(self.rules, self.quota, new_key, a["grid"],
                                           exposure.exposure(s, cells_of(cand), ignore=old_cells))
                if fail:
                    hard = hard + [("rule", fail, None)]
            ports = {(c, v) for c, v, _ in routing.ports_of(cand)}
            lost = len(conn - ports)
            mirror = 0 if want is None or (new_key, f, u, tuple(mn)) == want else 1
            shift = int(np.abs(np.array(mn) - np.array(a["min"])).sum())
            scored.append(((len(hard), pen, mirror, lost, turn, len(blockers), shift), cand, blockers, hard))
        scored.sort(key=lambda x: x[0])
        tried = []
        _, groups = self._nets() if conn or routing.ports_of(a) else (None, {})
        before = {k: set(v) for k, v in groups.items()}
        for score, cand, blockers, hard in [x for x in scored if not x[3]][:ATTEMPTS]:
            why = self._apply(a, cand, blockers, conn, before)
            if why is None:
                return None
            tried.append((score, why))
        # what's in the way of the placement that keeps every connection and the facing (the natural one) says the
        # most; else what stopped the best that was tried
        natural = sorted((x for x in scored if x[0][3] == 0), key=lambda x: (x[0][4], x[0][0], x[0][2], x[0][6]))
        if natural and natural[0][3]:
            return self._describe(a, new_key, natural[0][3])
        if tried:
            return self._describe(a, new_key, tried[0][1])
        return self._describe(a, new_key, scored[0][3] if scored else [("fit", None, None)])

    def _apply(self, a, cand, blockers, conn, before):
        """Place the new block (making room, rerouting): None, or the blockers when its networks can't be kept.
        before: {network id: {block ids}} as they were."""
        s = self.site
        state, mark = s.snapshot(), len(self.changes)
        names = s.groups_of(tuple(a["min"]))
        e = ET.fromstring(a["xml"])
        e.find("SubtypeName").text = cand["key"].split("/", 1)[1]
        m = e.find("Min")
        for k, v in zip("xyz", cand["min"]):
            m.set(k, str(v))
        o = e.find("BlockOrientation")
        if o is None:
            o = ET.Element("BlockOrientation")
            e.insert(list(e).index(m) + 1, o)
        o.set("Forward", cand["fwd"])
        o.set("Up", cand["up"])
        new = dict(a, key=cand["key"], min=list(cand["min"]), fwd=cand["fwd"], up=cand["up"],
                   xml=ET.tostring(e, encoding="unicode"))
        for kind, b, c in blockers:
            if b is not None and b in s.anchors:
                s.remove(b, self.changes)
        s.remove(a, self.changes)
        s.add(new, self.changes)
        if names:
            s.edit_groups(add=[(names, tuple(new["min"]))])
        # the networks as they were: every network the old block or a removed piece was on stays whole, and none joins
        gone = [b for k, b in self.changes[mark:] if k == "remove"]
        removed = {id(b) for b in gone}
        alias = {id(a): id(new)}
        # where a reroute starts: the blocks that met a port of the old block or of a removed piece
        touch = set()
        for b in gone:
            for cell, v, small in routing.ports_of(b):
                x = state[0].get((cell[0] + v[0], cell[1] + v[1], cell[2] + v[2]))
                if x is not None:
                    touch.add(id(x))
        t = self._tier("networks")
        for nid, members in before.items():
            if not (members & removed):
                continue                           # a network nothing was taken from stays as it was
            members = {alias.get(x, x) for x in members if x not in removed or x in alias}
            if not members:
                continue
            for _ in range(8):
                n1, groups1 = self._nets()
                parts = collections.defaultdict(set)
                for x in members:
                    if x in n1.of:
                        parts[n1.of[x]].add(x)
                if len(parts) <= 1:
                    break
                ordered = sorted(parts.values(), key=len, reverse=True)
                main, rest = ordered[0], ordered[1:]
                joined = False
                for part in rest:
                    starts = [x for x in s.anchors if id(x) in part and (id(x) in touch or x is new)]
                    starts = starts or [x for x in s.anchors if id(x) in part][:3]
                    for b in starts:
                        r = s.connect(b, lambda x, main=main: id(x) in main, t)
                        if r:
                            s.apply_route(r, self.changes)
                            joined = True
                            break
                        if r == []:
                            joined = True
                            break
                    if joined:
                        break
                if not joined:
                    s.restore(state)
                    del self.changes[mark:]
                    return [("conveyor", None, (len(conn - {(c, v) for c, v, _ in routing.ports_of(new)}), len(conn),
                                                len(routing.ports_of(new))))]
        n1, groups1 = self._nets()
        if id(new) in n1.of:
            # the networks that were apart before and now meet in the new block's network
            of_before = {alias.get(x, x): nid for nid, v in before.items() for x in v}
            met = {of_before[x] for x in groups1[n1.of[id(new)]] if x in of_before}
            if len(met) > 1:
                s.restore(state)
                del self.changes[mark:]
                return [("joins networks", None, None)]
        self.done[id(a)] = new
        if self.quota is not None:
            self.quota.took(new["key"], new["grid"], exposure.exposure(s, cells_of(new)))
        self.notes["moved" if (new["min"], new["fwd"], new["up"]) != (a["min"], a["fwd"], a["up"]) else "same place"] += 1
        return None

    def _describe(self, a, new_key, blockers):
        by = collections.Counter()
        stages = set()
        for kind, b, c in blockers:
            if kind in ("block", "own flame") and b is not None:
                st = b.get("stage", "?")
                if st == "skin":
                    why = "hull armour: skin fidelity below 1 regenerates it around the new block"
                    stages.add(("skin", 0.9))
                elif st == "networks" and b["key"].split("/")[0] in routing_types():
                    why = "a conveyor piece: networks fidelity below 0.95 reroutes it"
                    stages.add(("networks", 0.9))
                else:
                    why = "%s stage, %s tier: moving it is the shift tier (not built yet)" % (st, self._tier(st))
                by["%s (%s)" % (b["key"].split("/", 1)[1] or b["key"], why)] += 1
            elif kind == "rule":
                by[exposure.why(b, new_key, self.rules, a["grid"])] += 1
            elif kind == "room":
                by["room space: the walk or open air under the zone's ceiling (the ceiling knob, with zoning "
                   "fidelity below 0.95, frees the air above it)"] += 1
            elif kind == "sub-grid":
                by["cells of a sub-grid"] += 1
            elif kind == "flame":
                by["cells in another thruster's flame path"] += 1
            elif kind == "own flame":
                by["cells of its flame path (%d ahead) inside the hull shape or a sub-grid" % FLAME] += 1
            elif kind == "conveyor":
                lost, had, ports = c
                t = self._tier("networks")
                by["its conveyor connections: %d of its %d can't stay (the new block has %d ports) and no reroute was "
                   "found at the networks stage's %s tier%s" % (
                       lost, had, ports, t, "" if t == "keep" else " (routes stay out of rooms and within %s)" % "the "
                       "routing length cap")] += 1
                if t == "keep":
                    stages.add(("networks", 0.9))
            elif kind == "joins networks":
                by["joining two conveyor networks that were apart"] += 1
            else:
                by["no facing its type allows fits the old footprint"] += 1
        line = "%s at %s -> %s: %s" % (a["key"].split("/", 1)[1] or a["key"], tuple(a["min"]),
                                      new_key.split("/", 1)[1], ", ".join("%s x%d" % kv for kv in by.most_common(6)))
        return line, stages

    def finish(self, placed):
        removed = {id(a) for k, a in self.changes if k == "remove"}
        added = [a for k, a in self.changes if k == "add" and id(a) not in removed]
        for stage in list(placed):
            placed[stage] = [a for a in placed[stage] if id(a) not in removed]
        for a in added:
            placed.setdefault(a.get("stage", "networks"), []).append(a)
        self.site.ctx.setdefault("grid_xml", {})[self.site.gi] = self.site.header
        return sum(1 for k, a in self.changes if k == "add" and a.get("stage") == "networks" and id(a) not in removed)


def routing_types():
    return ("Conveyor", "ConveyorConnector")
