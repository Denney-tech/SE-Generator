"""Layout: what each room is, and where every kind of block stands (the placement statistics that
the placement stage learns its rules from, plan stage 4).

Room labels: each block in a room (2 votes) or on its walls (1) votes for zones by its family (a helm
seat for the bridge, beds and cryo for quarters, medical for the medbay, refineries and assemblers
for production ...). A room is:
  airlock   a pass-through between the outside and the inside (a sealed room with a door to space or to a
            leaky room and one into another sealed room: networks.automation), small (up to AIRLOCK_M3 of
            air: a few people between two doors) and with no zone of its own (its top vote under STRONG). A
            big or furnished room with a door to the outside keeps its own label: a bridge, a hangar
  hangar    a big room (over SPLIT_M3) with a hangar door in its walls: a bay for craft, however many doors
  hall      a hub (three or more doors) that's mostly walkway: at least half its cells walked (the walk
            model), or the blocks *in* it (not on its walls) give its top zone under HALL_DENSITY votes a cell. A
            corridor lined with machinery is still a corridor
  else      its top vote, or `passage` with none
Zones: a room bigger than SPLIT_M3 (one air volume holding several zones: a hall with a bridge and an
engineering bay off it, a hangar bay beside the crew deck) is split where the votes of the blocks in it
cluster. Each claims the room's cells within REACH_M of it; a cell takes the zone that claims it most, and
cells no zone claims are the open space between them: the hangar's bay in a hangar, else the walkway (`hall`).
A cell a character stands in (the walk) takes a zone only when it's surrounded by it (WALK_CLAIM: a bridge's
floor between its consoles); else it's the walkway, so a corridor past a machine stays a corridor.
Zones under MIN_ZONE_M3 join their neighbour.

Placement, per block of the main grid that isn't structure (armour, trim, catwalks, walls, floors):
  family       the block library's family
  zone         the label of the room it stands in, else `exterior` (a face on open space) or `hull`
  wall_of      for a block in no room, the room whose wall it's in (a refinery panel onto the hall)
  station      0 at the bow to 1 at the stern; height 0 bottom to 1 top; lateral 0 on the mirror
               plane to 1 at the side
  facing       its Forward in the design's frame
  against      the families across its faces (its walls and neighbours)
  door         cells to the nearest door (how far from entrances); none on a grid without doors
  clustered    a block of its own family touches it
Summaries per family (count, zones, mean station, height and lateral, facings, share clustered, mean
door distance) are what the corpus pass turns into placement knobs with ranges.
"""
import collections

import numpy as np

from .model import DIRS, NEIGH
from .shell import ship_axes, ship_dir

VOTES = {
    "bridge": {"command furniture", "turret control", "comms control", "remote control"},
    "quarters": {"beds and cryo", "couches"},
    "medbay": {"medical", "survival kits"},
    "galley": {"kitchen", "food processors", "food dispensers"},
    "bathroom": {"bathrooms"},
    "farm": {"farms", "planters", "irrigation"},
    "lab": {"laboratory decor", "lab screens and billboards"},
    "engineering": {"power generation", "power storage", "gas", "gravity", "jump drives", "attitude", "air"},
    "production": {"production"},
    "cargo hold": {"cargo", "freight", "inset storage"},
    "hangar": {"hangar doors", "docking"},
    "armory": {"interior turrets"},
    "office": {"desks", "programmable blocks"},
}
AIRLOCK_M3 = 8 * 2.5 ** 3            # an airlock's air: up to 8 large cells (125 m³)
STRONG = 6                           # a top vote this strong is a zone of its own (3 blocks in it, or 6 on its walls)
HALL_DENSITY = 0.15                  # a hub is a hall while its top zone has under this many votes a cell
SPLIT_M3 = 24 * 2.5 ** 3             # rooms with more air than this (24 large cells) are split into zones
REACH_M = 5.0                        # a voting block claims the room's cells this near it (2 large cells)
MIN_ZONE_M3 = 2 * 2.5 ** 3           # a zone smaller than this joins the zone beside it
WALK_CLAIM = 3.0                     # a walked cell joins a zone when its blocks claim it this strongly (two near)
WALKWAY = 0.5                        # a hub at least this share walked is a hall
STRUCTURE = {"light armour", "heavy armour", "armour panels", "railings and trim", "catwalks",
             "walls and pillars", "floors and structural", "trusses, pipes and beams", "corridors and passages",
             "stairs and ramps", "ladders", "windows", "passages", "uncatalogued"}


def _family_zone(b):
    fam = b.lib.get("family")
    if b.type == "Cockpit" and b.d and b.d.get("stats", {}).get("EnableShipControl", True):
        return "bridge"
    for z, fams in VOTES.items():
        if fam in fams:
            return z
    return None


def _voters(g, r):
    """The blocks voting for a room's zones: in it (2 votes), on its walls (1)."""
    inside = {id(g.occ[c]): g.occ[c] for c in r if c in g.occ}
    walls = {}
    for c in r:
        for d in NEIGH:
            b = g.occ.get((c[0] + d[0], c[1] + d[1], c[2] + d[2]))
            if b is not None and id(b) not in inside:
                walls[id(b)] = b
    out = []
    for bs, w in ((inside, 2), (walls, 1)):
        for b in bs.values():
            z = _family_zone(b)
            if z:
                out.append((b, z, w))
    return out


def _split(g, r, voters, rest, walk=frozenset()):
    """{cell: zone} for a big room: each block in it claims the cells within REACH_M (weight falling with distance),
    a cell takes the zone claiming it most; unclaimed cells are `rest` (the walkway). Small zones join the zone
    they share the most faces with."""
    cells = sorted(r)
    C = np.array(cells, float)
    reach = REACH_M / g.size
    voters = [v for v in voters if v[2] == 2]            # the blocks in the room, not its walls
    zones = sorted({z for _, z, _ in voters})
    if not zones:
        return {c: rest for c in cells}
    weight = np.zeros((len(cells), len(zones)))
    for b, z, w in voters:
        d = np.linalg.norm(C - np.array(b.centre, float), axis=1)
        near = d <= reach
        weight[near, zones.index(z)] += w * (1.0 - d[near] / (reach + 1.0))
    best = weight.argmax(1)
    need = np.array([WALK_CLAIM if c in walk else 1.0 for c in cells])
    claimed = weight.max(1) >= need
    zone_of = {c: (zones[best[i]] if claimed[i] else rest) for i, c in enumerate(cells)}
    # connected parts per zone; the small ones join their neighbour
    min_cells = max(1, int(round(MIN_ZONE_M3 / g.size ** 3)))
    for _ in range(3):
        seen, parts = set(), []
        for c in cells:
            if c in seen:
                continue
            lab, part, todo = zone_of[c], [], [c]
            seen.add(c)
            while todo:
                x = todo.pop()
                part.append(x)
                for d in NEIGH:
                    n = (x[0] + d[0], x[1] + d[1], x[2] + d[2])
                    if n in zone_of and n not in seen and zone_of[n] == lab:
                        seen.add(n)
                        todo.append(n)
            parts.append((lab, part))
        moved = False
        for lab, part in parts:
            if len(part) >= min_cells:
                continue
            ps = set(part)
            touch = collections.Counter(zone_of[n] for x in part for d in NEIGH
                                        for n in [(x[0] + d[0], x[1] + d[1], x[2] + d[2])] if n in zone_of and n not in ps)
            if touch:
                to = touch.most_common(1)[0][0]
                for x in part:
                    zone_of[x] = to
                moved = True
        if not moved:
            break
    return zone_of


def rooms(model, airres, net, up=(0, 1, 0), walk=None):
    """(room rows, {cell: zone label}). up: the design's up in grid axes (its decks are levels along it); walk:
    the cells a character stands in (walk.py), when walked."""
    walk = walk or set()
    g = model.main
    degree = collections.Counter()
    for d in airres["doors"]:
        for s in d["sides"]:
            if s != "space":
                degree[s] += 1
    transit = {a["room"] for a in net["automation"]["airlocks"]}       # a door out and a door in
    out, zone_of = [], {}
    vol = g.size ** 3
    for i, r in enumerate(airres["rooms"]):
        voters = _voters(g, r)
        votes = collections.Counter()
        for _, z, w in voters:
            votes[z] += w
        top = votes.most_common(1)[0][1] if votes else 0
        own = votes.most_common(1)[0][0] if votes else "passage"
        inside = collections.Counter()
        for _, z, w in voters:
            if w == 2:
                inside[z] += w
        big = len(r) * vol > SPLIT_M3
        bay = big and any(b.lib.get("family") == "hangar doors" for b, _, _ in voters)
        if i in transit and len(r) * vol <= AIRLOCK_M3 and top < STRONG:
            label = "airlock"
        elif bay:
            label = "hangar"
        elif degree[i] >= 3 and (sum(1 for c in r if c in walk) / max(len(r), 1) >= WALKWAY or
                                 (inside.most_common(1)[0][1] if inside else 0) / max(len(r), 1) < HALL_DENSITY):
            label = "hall"
        else:
            label = own
        zones = None
        if big and label != "airlock" and len(votes) > 0:
            z = _split(g, r, voters, "hangar" if bay else "hall" if degree[i] >= 2 or label == "hall" else label, walk)
            counts = collections.Counter(z.values())
            if len(counts) > 1:
                zones = dict(counts.most_common())
            zone_of.update(z)
        if zones is None:
            zone_of.update({c: label for c in r})
        out.append({"room": i, "cells": len(r), "label": label, "votes": dict(votes.most_common(4)),
                    "doors": degree[i], "hub": degree[i] >= 3, "transit": i in transit,
                    "decks": len({int(np.dot(c, up)) for c in r}), "zones": zones})
    return out, zone_of


def placement(model, fr, airres, room_rows):
    g = model.main
    f, u, r = ship_axes(fr)
    cells = np.array(list(g.occ))
    s_, h_, w_ = cells @ f, cells @ u, cells @ r
    mirror = fr["mirror"]["axes"][fr["left_right_axis"]]["plane"]
    lr = "xyz".index(fr["left_right_axis"])
    half = max(abs(cells[:, lr].max() - mirror), abs(cells[:, lr].min() - mirror), 1)
    door_cells = [c for b in g.blocks if b.type in ("Door", "AdvancedDoor", "AirtightSlideDoor", "AirtightHangarDoor")
                  for c in b.cells()]
    door_cells = np.array(door_cells) if door_cells else None
    room_rows, zone_of = room_rows
    env = airres["env"]
    rows = []
    for b in g.blocks:
        fam = b.lib.get("family")
        if fam in STRUCTURE or b.type == "CubeBlock" and "Armor" in b.subtype:
            continue
        bc = [tuple(int(v) for v in c) for c in b.cells()]
        own = [zone_of[c] for c in bc if c in zone_of]
        wall = [zone_of[n] for c in bc for d in NEIGH
                for n in [(c[0] + d[0], c[1] + d[1], c[2] + d[2])] if n in zone_of and n not in bc]
        if own:
            zone = collections.Counter(own).most_common(1)[0][0]
        else:
            zone = "exterior" if any(c in env["skin"] for c in bc) else "hull"
        against = collections.Counter()
        same = False
        for c in bc:
            for d in NEIGH:
                n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                o = g.occ.get(n)
                if o is not None and o is not b:
                    against[o.lib.get("family")] += 1
                    same |= o.lib.get("family") == fam
        c = np.array(b.centre)
        rows.append({"key": b.key, "family": fam, "zone": zone,
                     "wall_of": collections.Counter(wall).most_common(1)[0][0] if wall and not own else None,
                     "station": round(float((s_.max() - c @ f) / max(s_.max() - s_.min(), 1)), 2),
                     "height": round(float((c @ u - h_.min()) / max(h_.max() - h_.min(), 1)), 2),
                     "lateral": round(float(min(abs(c[lr] - mirror) / half, 1)), 2),
                     "facing": ship_dir(b.vec("Forward"), f, u, r),
                     "against": [k for k, _ in against.most_common(3)],
                     "door": int(np.abs(door_cells - c).sum(1).min()) if door_cells is not None else None,
                     "clustered": same})
    fams = collections.defaultdict(list)
    for x in rows:
        fams[x["family"]].append(x)
    summary = {}
    for fam, xs in sorted(fams.items(), key=lambda kv: -len(kv[1])):
        summary[fam] = {"count": len(xs),
                        "zones": dict(collections.Counter(x["zone"] for x in xs).most_common(4)),
                        "walls_of": dict(collections.Counter(x["wall_of"] for x in xs if x["wall_of"]).most_common(3)),
                        "station": round(float(np.mean([x["station"] for x in xs])), 2),
                        "height": round(float(np.mean([x["height"] for x in xs])), 2),
                        "lateral": round(float(np.mean([x["lateral"] for x in xs])), 2),
                        "facing": dict(collections.Counter(x["facing"] for x in xs).most_common(3)),
                        "clustered": round(sum(x["clustered"] for x in xs) / len(xs), 2),
                        "door": round(float(np.mean(ds)), 1) if (ds := [x["door"] for x in xs if x["door"] is not None]) else None,
                        "against": dict(collections.Counter(a for x in xs for a in x["against"]).most_common(4))}
    return rows, summary


def analyse(model, fr, airres, net, walk=None):
    rr, zone_of = rooms(model, airres, net, DIRS[fr["up"]] if fr else (0, 1, 0), set(walk or ()))
    rows, summary = placement(model, fr, airres, (rr, zone_of))
    # the zones' cells (the overlay's rooms and the design's), kept out of the report
    zones = []
    for row in rr:
        r = airres["rooms"][row["room"]]
        if row["zones"]:
            by = collections.defaultdict(list)
            for c in r:
                by[zone_of[c]].append(c)
            for lab, cs in sorted(by.items(), key=lambda kv: -len(kv[1])):
                zones.append({"room": row["room"], "label": lab, "cells": cs})
        else:
            zones.append({"room": row["room"], "label": row["label"], "cells": list(r)})
    return {"rooms": rr, "placement": summary, "blocks": rows, "_zones": zones}
