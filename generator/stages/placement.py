"""Placement regeneration: the machines move when the placement stage's fidelity releases its anchors (plan,
"Targets and flexibility": the shift and re-place tiers).

  regenerate(design, placed, ctx, fidelity_of, symmetric=True) -> notes

What moves: machines (MOVABLE: production, cargo, tanks, power, batteries, gyros, jump drives, gas generators,
upgrade modules) of the main grid, except the ones used in person (the walk model's: lockers, cargo terminals,
weapon racks, lab cabinets: their use side must stay on the walk, which moving them doesn't model yet). Structure (catwalks, walls, stairs, furniture), thrusters, weapons, tools,
doors and everything outside the hull stay where the design has them.

How much: at the shift tier (fidelity 0.5 to RELEASE 0.75) a share of the machines, growing as the fidelity falls
((0.75 - f) / 0.25); at the re-place tier (0.3 to 0.5) all of them. Which ones and where they go follow the seed,
so each seed is another variant.

Two kinds of move, both keeping the rooms and the walk exactly as they were:
  pocket move  a machine in the hull's dead space (touching no room's air) moves to other dead space: within its
               own pocket (the connected dead space around it) at the shift tier, anywhere in the hull at the
               re-place tier. Dead space never touches a room's air, so no room gains or loses a cell.
  exchange     a machine in a room or forming its wall swaps places with another machine of the same footprint,
               each sealing every face of its new place that the block before it sealed toward a room's air (air
               analysis: a block's per-face pressurisation) and holding air the same way (both solid, or both
               letting air through their cells), so no room leaks, grows or shrinks: within the same room at the
               shift tier, with any room's or the hull's machine at the re-place tier. A room's machines can't
               simply leave: the hole would open the room to the hull or space.
A machine keeps its entity id, settings, inventory and groups, so toolbars, timers and event controllers still work
it. Its conveyor networks are kept whole: rerouted where its ports no longer meet them (restyle.Swapper's repair,
at the networks stage's tier), and two networks that were apart never join. A mirrored twin moves with it, to the
mirror of its place, when symmetry is on. The placement rules (exposure.py) judge every new place, and a machine
keeps its relation to the walk: one a character could reach (a container's terminal) stays reachable, one that
could be seen stays seen.

Where a machine goes is scored by the corpus statistics (research/corpus/analysis.json, placement per family):
the families it stands against, whether it clusters with its own family, and at the re-place tier the zones its
family stands in; plus the seed's variety (JITTER).
"""
import collections
import json
import math
import os
import random

import numpy as np

from .. import paths
from ..analyze.model import defs, lib
from . import exposure
from .adjust import RULE_WEIGHT, tier
from .restyle import Swapper, connections, facings, placements
from .skin import cells_of

MOVABLE = {"Refinery", "Assembler", "CargoContainer", "OxygenTank", "BatteryBlock", "Reactor", "HydrogenEngine",
           "Gyro", "JumpDrive", "OxygenGenerator", "UpgradeModule"}
# containers that are furniture a character uses (catalogued as cargo): a terminal, a cabinet, a desk, a rack
FURNITURE_WORDS = ("Terminal", "Cabinet", "Desk", "WeaponRack", "Locker", "Bookshelf")
SHIFT_FROM = 0.75                    # the placement stage's RELEASE: below it machines shift
JITTER = 1.5                         # the seed's variety, against the statistics' score
TRIES = 6                            # best-scoring places tried per move (placed and rerouted)
SAMPLE = 600                         # candidate places scored per machine at most
STATS = os.path.join(paths.ROOT, "research", "corpus", "analysis.json")

_stats = None


def stats():
    global _stats
    if _stats is None:
        try:
            _stats = json.load(open(STATS, encoding="utf-8")).get("placement", {})
        except (OSError, ValueError):
            _stats = {}
    return _stats


def share(f):
    """The share of the machines that move at placement fidelity f."""
    if f >= SHIFT_FROM:
        return 0.0
    if tier(f) == "shift":
        return min(1.0, (SHIFT_FROM - f) / (SHIFT_FROM - 0.5))
    return 1.0


def _family(key):
    return lib().get(key, {}).get("family")


def _block(a):
    """An anchor as an analysis block (for the air analysis' per-face seal)."""
    from ..analyze.model import Block
    t, st = a["key"].split("/", 1)
    return Block(None, {"key": a["key"], "type": t, "subtype": st, "min": tuple(a["min"]), "fwd": a["fwd"],
                        "up": a["up"]})


def in_person(a):
    """Whether a character uses the block in person (analyze.walk's test)."""
    from ..analyze.walk import IN_PERSON, NOT_IN_PERSON
    from ..lib import interior
    b = _block(a)
    if interior.interactive(b) or any(w in b.subtype for w in FURNITURE_WORDS):
        return True
    return b.lib.get("family") in IN_PERSON and b.type not in NOT_IN_PERSON


def solid(a):
    from ..analyze.air import _solid
    return _solid(_block(a))


def seals_as_well(old, new, room_cells):
    """Whether `new` (in old's place) seals every face toward a room's air that `old` sealed."""
    from ..analyze.air import seals
    bo, bn = _block(old), _block(new)
    cells = set(cells_of(old))
    for c in cells:
        for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            if n in cells or n not in room_cells:
                continue
            if seals(bo, c, d) and not seals(bn, c, d):
                return False
    return True


class Mover(Swapper):
    """restyle.Swapper's site and network repair, for moving several blocks at once."""
    room_cells = frozenset()             # the rooms' air: conveyor pieces in or beside it are walls, never pulled

    def _rejoin(self, members, touch, new_ids, t, tries):
        """Join the parts of a network (block ids) back into one: True, or False when a part can't be joined."""
        s = self.site
        for _ in range(tries):
            n1, _g = self._nets()
            parts = collections.defaultdict(set)
            for x in members:
                if x in n1.of:
                    parts[n1.of[x]].add(x)
            if len(parts) <= 1:
                return True
            ordered = sorted(parts.values(), key=len, reverse=True)
            main, rest = ordered[0], ordered[1:]
            joined = False
            for part in rest:
                starts = [x for x in s.anchors if id(x) in part and (id(x) in touch or id(x) in new_ids)]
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
                if os.environ.get("GEN_PLACEMENT_DEBUG"):
                    from . import routing
                    n2 = routing.Networks(s)
                    print("       unjoined: main part %d blocks (%d open ports); %s" % (
                        len(main), len(n2.open_ports({n1.of[next(iter(main))]}, s)),
                        "; ".join("%d: %s" % (len(p), ",".join(sorted({a["key"].split("/")[1] or a["key"] for a in s.anchors
                                                                         if id(a) in p}))[:80]) for p in rest[:4])))
                return False
        return False

    def regrow(self, members):
        """The networks stage's re-place tier: pull the network's conveyor pieces that aren't a room's wall, so it can
        be routed afresh around the machines' new places. True when any came out."""
        from .restyle import routing_types
        s = self.site
        out = 0
        for a in [a for a in s.anchors if id(a) in members and a.get("stage") == "networks"
                  and a["key"].split("/")[0] in routing_types()]:
            cells = cells_of(a)
            if any(c in self.room_cells or any((c[0] + d[0], c[1] + d[1], c[2] + d[2]) in self.room_cells
                                               for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)))
                   for c in cells):
                continue
            s.remove(a, self.changes)
            out += 1
        return out > 0

    def place_many(self, moves):
        """Move each (old anchor, candidate {key, min, fwd, up}) at once: None, or why it couldn't (rolled back)."""
        import xml.etree.ElementTree as ET
        s = self.site
        state, mark = s.snapshot(), len(self.changes)
        _, groups = self._nets()
        before = {k: set(v) for k, v in groups.items()}
        names = {id(a): s.groups_of(tuple(a["min"])) for a, _ in moves}
        news = []
        for a, cand in moves:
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
            news.append(dict(a, key=cand["key"], min=list(cand["min"]), fwd=cand["fwd"], up=cand["up"],
                             xml=ET.tostring(e, encoding="unicode")))
        for a, _ in moves:
            s.remove(a, self.changes)
        for (a, _), new in zip(moves, news):
            if any(c in s.occ for c in cells_of(new)):
                s.restore(state)
                del self.changes[mark:]
                return "its new place is taken"
            s.add(new, self.changes)
            if names[id(a)]:
                s.edit_groups(add=[(names[id(a)], tuple(new["min"]))])
        alias = {id(a): id(new) for (a, _), new in zip(moves, news)}
        removed = {id(a) for a, _ in moves}
        touch = set()
        for a, _ in moves:
            from . import routing
            for cell, v, small in routing.ports_of(a):
                x = state[0].get((cell[0] + v[0], cell[1] + v[1], cell[2] + v[2]))
                if x is not None:
                    touch.add(id(x))
        t = self._tier("networks")
        new_ids = {id(n) for n in news}
        for nid, members in before.items():
            if not (members & removed):
                continue
            members = {alias.get(x, x) for x in members}
            ok = self._rejoin(members, touch, new_ids, t, 8)
            if not ok and t == "re-place" and self.regrow(members):
                ok = self._rejoin(members, touch, new_ids, t, len(members) + 8)
            if not ok:
                s.restore(state)
                del self.changes[mark:]
                return "its conveyor network couldn't be rejoined"
        n1, groups1 = self._nets()
        of_before = {alias.get(x, x): nid for nid, v in before.items() for x in v}
        for new in news:
            if id(new) in n1.of:
                met = {of_before[x] for x in groups1[n1.of[id(new)]] if x in of_before}
                if len(met) > 1:
                    s.restore(state)
                    del self.changes[mark:]
                    return "it would join two conveyor networks that were apart"
        if self.quota is not None:
            for new in news:
                self.quota.took(new["key"], new["grid"], exposure.exposure(s, cells_of(new)))
        return None


def regenerate(design, placed, ctx, fidelity_of, symmetric=True):
    f = fidelity_of("placement")
    t = tier(f)
    if t not in ("shift", "re-place"):
        return []
    mv = Mover(design, placed, ctx, fidelity_of, set())
    s = mv.site
    mv.room_cells = frozenset(c for r in s.room_sets for c in r)
    s.rooms = set(s.rooms) | mv.room_cells          # routes and moves keep out of every room's air, walked or not
    rng = random.Random(ctx.get("seed", 1) * 7919 + 17)
    room_of = {}
    for i, r in enumerate(s.room_sets):
        for c in r:
            room_of[c] = i

    kept = set(s.rooms)                  # the walk and its open air (the walk runs on decks and hull tops too)

    def touches_room(cells):
        """The rooms (indices) a block is in or on; -1 for the walk or its open air outside any room."""
        out = set()
        for c in cells:
            for d in ((0, 0, 0), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
                n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                if n in room_of:
                    out.add(room_of[n])
                elif n in kept:
                    out.add(-1)
        return out

    machines = [a for a in s.anchors if a["grid"] == s.gi and a.get("stage") == "placement"
                and a["key"].split("/")[0] in MOVABLE and all(s.inside(c) for c in cells_of(a)) and not in_person(a)
                and not a.get("manual")]                    # a hand-placed machine stays where it was put
    # one move a mirrored pair: the representative is the twin on the lower side of the plane
    twins = {}
    if symmetric:
        for a in machines:
            b = mv._twin(a)
            if b is not None and b is not a:
                twins[id(a)] = b
    reps, seen = [], set()
    for a in machines:
        if id(a) in seen:
            continue
        seen.add(id(a))
        b = twins.get(id(a))
        if b is not None:
            seen.add(id(b))
        reps.append(a)
    rng.shuffle(reps)
    n_move = int(round(share(f) * len(reps)))
    chosen = reps[:n_move]
    st = stats()
    zone_label = s.room_labels

    def score(key, cells, own):
        fam = _family(key)
        p = st.get(fam) or {}
        against = p.get("against") or {}
        total = sum(against.values()) or 1
        cs = set(cells)
        neigh = []
        for c in cells:
            for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
                n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                b = s.occ.get(n)
                if n in cs or b is None or id(b) in own:
                    continue
                neigh.append(_family(b["key"]))
        sc = 0.0
        if neigh:
            sc += sum(-math.log((against.get(nf, 0) + 1) / (total + 50)) for nf in neigh) / len(neigh)
        if p.get("clustered", 0) > 0.5 and fam in neigh:
            sc -= 1.0
        if t == "re-place":
            rooms = touches_room(cells)
            zones = p.get("zones") or {}
            zl = [zone_label[i] for i in rooms] or ["hull"]
            sc += min(-math.log(zones.get(z, 0) + 0.01) for z in zl)
        return sc + rng.uniform(0, JITTER)

    def free(c, own):
        b = s.occ.get(c)
        return (b is None or id(b) in own) and s.inside(c) and c not in s.rooms and c not in s.others \
            and c not in s.flame and c not in room_of

    def pocket(a, own):
        """The dead space a machine may move through: its own pocket (shift) or the whole hull (re-place)."""
        start = cells_of(a)
        if t == "re-place":
            return None                                       # any free cell
        out, todo = set(start), list(start)
        while todo:
            c = todo.pop()
            for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
                n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                if n not in out and free(n, own):
                    out.add(n)
                    todo.append(n)
        return out

    def turns(a):
        ty = a["key"].split("/")[0]
        return [(fw, up) for fw, up, turn in facings(a, a["key"]) if turn <= 1] if ty in MOVABLE else [(a["fwd"], a["up"])]

    def mirrored(cand):
        mk, mf, mu, mmin = mv._mirrored(dict(cand, grid=s.gi))
        return {"key": mk, "min": list(mmin), "fwd": mf, "up": mu}

    conns = {}
    exp0 = {id(a): exposure.exposure(s, cells_of(a)) for a in machines}

    def keeps_exposure(group):
        """Each moved machine reachable and seen at least as it was (exposure: (pathable, visible, face))."""
        ignore = {c for x, _ in group for c in cells_of(x)}
        for x, c in group:
            p0, v0, _f0 = exp0[id(x)]
            p1, v1, _f1 = exposure.exposure(s, cells_of(c), ignore=ignore)
            if (p0 and not p1) or (v0 and not v1):
                return False
        return True

    def conn_of(x):
        """The conveyor connections a machine makes where it stands (restyle.connections), as found."""
        if id(x) not in conns:
            conns[id(x)] = connections(s, x)
        return conns[id(x)]

    moved = exchanged = stayed = 0
    why_not = collections.Counter()
    done = set()
    for a in chosen:
        if id(a) in done or a not in s.anchors:
            continue
        twin = twins.get(id(a))
        own = {id(a)} | ({id(twin)} if twin is not None else set())
        opts = []
        if not touches_room(cells_of(a)):
            region = pocket(a, own)
            if region is None:
                region = {tuple(int(v) for v in x + s.lo) for x in np.argwhere(s.volume)}
                region = {c for c in region if free(c, own)}
            region_l = sorted(region)
            mins = rng.sample(region_l, min(len(region_l), SAMPLE))
            for mn in mins:
                for fw, up in turns(a):
                    cand = {"grid": s.gi, "key": a["key"], "min": list(mn), "fwd": fw, "up": up}
                    cells = cells_of(cand)
                    if not all(c in region for c in cells) or (list(mn), fw, up) == (a["min"], a["fwd"], a["up"]):
                        continue
                    if touches_room(cells):
                        continue
                    pair = []
                    if twin is not None:
                        m = mirrored(cand)
                        mcells = cells_of(dict(m, grid=s.gi))
                        if set(mcells) & set(cells) or not all(free(c, own) and c not in room_of for c in mcells):
                            continue
                        pair = [(twin, dict(m, grid=s.gi))]
                    opts.append((score(a["key"], cells, own), [(a, cand)] + pair, "move"))
        # exchanges: a machine of the same footprint, both airtight (the wall still seals), in the same room
        # (shift) or anywhere (re-place)
        if True:
            ra = touches_room(cells_of(a))
            ext = sorted(np.ptp(np.array(cells_of(a)), 0) + 1)
            for b in machines:
                if b is a or id(b) in own or b not in s.anchors or b["key"] == a["key"] or solid(a) != solid(b):
                    continue
                if sorted(np.ptp(np.array(cells_of(b)), 0) + 1) != ext:
                    continue
                rb = touches_room(cells_of(b))
                if t == "shift" and not (ra & rb if ra else not rb):
                    continue
                if twins.get(id(b)) is not None and twin is None or twins.get(id(b)) is None and twin is not None:
                    continue
                pa = [p for p in placements(b, a["key"]) if (p[3] <= 1 and sorted(_box(p, a["key"])) == sorted(cells_of(b)))]
                pb = [p for p in placements(a, b["key"]) if (p[3] <= 1 and sorted(_box(p, b["key"])) == sorted(cells_of(a)))]
                if not pa or not pb:
                    continue
                ca = next(({"grid": s.gi, "key": a["key"], "min": list(p[2]), "fwd": p[0], "up": p[1]} for p in pa
                           if seals_as_well(b, {"key": a["key"], "min": list(p[2]), "fwd": p[0], "up": p[1]}, room_of)
                           and _carries(conn_of(b), {"key": a["key"], "min": list(p[2]), "fwd": p[0], "up": p[1]})), None)
                cb = next(({"grid": s.gi, "key": b["key"], "min": list(p[2]), "fwd": p[0], "up": p[1]} for p in pb
                           if seals_as_well(a, {"key": b["key"], "min": list(p[2]), "fwd": p[0], "up": p[1]}, room_of)
                           and _carries(conn_of(a), {"key": b["key"], "min": list(p[2]), "fwd": p[0], "up": p[1]})), None)
                if ca is None or cb is None:
                    continue
                group = [(a, ca), (b, cb)]
                if twin is not None:
                    tb = twins[id(b)]
                    if tb is b or tb is a:
                        continue
                    group += [(twin, dict(mirrored(ca), grid=s.gi)), (tb, dict(mirrored(cb), grid=s.gi))]
                own2 = own | {id(x) for x, _ in group}
                sc = score(a["key"], cells_of(ca), own2) + score(b["key"], cells_of(cb), own2)
                opts.append((sc / 2, group, "exchange"))
        opts.sort(key=lambda o: o[0])
        if os.environ.get("GEN_PLACEMENT_DEBUG"):
            print("  [placement] %s at %s: %d options (%s), touches rooms %s" % (
                a["key"], a["min"], len(opts), dict(collections.Counter(o[2] for o in opts)),
                sorted(touches_room(cells_of(a)))))
        ok = False
        rules = mv.rules
        for sc, group, kind in opts[:TRIES * 4]:
            if not keeps_exposure(group):
                why_not["it would lose its reach or sight from the walk"] += 1
                continue
            if rules is not None and any(rules.ruled(c["key"]) and exposure.judge(
                    rules, mv.quota, c["key"], s.gi, exposure.exposure(s, cells_of(c), ignore=set(cells_of(x))))[0]
                    for x, c in group):
                continue
            why = mv.place_many(group)
            if os.environ.get("GEN_PLACEMENT_DEBUG") and why:
                print("     %s %s: %s" % (kind, [(x["key"].split("/")[1], c["min"]) for x, c in group], why))
            if why is None:
                if os.environ.get("GEN_PLACEMENT_DEBUG"):
                    print("     DONE %s %s" % (kind, [(x["key"].split("/")[1], x["min"], x["fwd"], x["up"], "->", c["min"], c["fwd"], c["up"])
                                                 for x, c in group]))
                ok = True
                for x, _ in group:
                    done.add(id(x))
                if kind == "move":
                    moved += len(group)
                else:
                    exchanged += len(group)
                break
            why_not[why] += 1
        if not ok:
            stayed += 1 + (twin is not None)
    rerouted = mv.finish(placed)
    notes = ["placement (%s tier, fidelity %.2f): %d of %d machines chosen to move (%d places); %d moved in the hull's "
             "dead space, %d exchanged places, %d stayed (no place that keeps the rooms, the walk and their conveyor "
             "networks%s); %d conveyor pieces added to reroute" % (
                 t, f, sum(1 + (id(a) in twins) for a in chosen), len(machines), len(chosen), moved, exchanged, stayed,
                 "; " + ", ".join("%s x%d" % kv for kv in why_not.most_common(3)) if why_not else "", rerouted)]
    return notes


def _carries(conn, cand):
    """Whether a block placed as cand has a port at every (cell, dir) connection in conn: a machine that passes the
    conveyors through (a container between two others) is only replaced by one that passes them too."""
    from . import routing
    ports = {(c, v) for c, v, _ in routing.ports_of(cand)}
    return conn <= ports


def _box(p, key):
    fw, up, mn, turn = p
    return cells_of({"key": key, "min": list(mn), "fwd": fw, "up": up})
