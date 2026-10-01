"""Layout: what each room is, and where every kind of block stands (the placement statistics that
the placement stage learns its rules from, plan stage 4).

Room labels: each block in a room (2 votes) or on its walls (1) votes for zones by its family (a helm
seat for the bridge, beds and cryo for quarters, medical for the medbay, refineries and assemblers
for production ...). A room's label is `airlock` for a room with a door to space and one to another
room, `hall` for a hub (three or more doors: the room the others open off), else its top vote.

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


def rooms(model, airres, net, up=(0, 1, 0)):
    """up: the design's up in grid axes (its decks are levels along it, whichever grid axis that is)."""
    g = model.main
    degree = collections.Counter()
    for d in airres["doors"]:
        for s in d["sides"]:
            if s != "space":
                degree[s] += 1
    airlocks = {a["room"] for a in net["automation"]["airlocks"]}
    out = []
    for i, r in enumerate(airres["rooms"]):
        inside = {id(g.occ[c]): g.occ[c] for c in r if c in g.occ}
        walls = {}
        for c in r:
            for d in NEIGH:
                b = g.occ.get((c[0] + d[0], c[1] + d[1], c[2] + d[2]))
                if b is not None and id(b) not in inside:
                    walls[id(b)] = b
        votes = collections.Counter()
        for bs, w in ((inside, 2), (walls, 1)):
            for b in bs.values():
                z = _family_zone(b)
                if z:
                    votes[z] += w
        label = ("airlock" if i in airlocks else "hall" if degree[i] >= 3
                 else votes.most_common(1)[0][0] if votes else "passage")
        out.append({"room": i, "cells": len(r), "label": label, "votes": dict(votes.most_common(4)),
                    "doors": degree[i], "hub": degree[i] >= 3,
                    "decks": len({int(np.dot(c, up)) for c in r})})
    return out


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
    label = {i: row["label"] for i, row in enumerate(room_rows)}
    env = airres["env"]
    rows = []
    for b in g.blocks:
        fam = b.lib.get("family")
        if fam in STRUCTURE or b.type == "CubeBlock" and "Armor" in b.subtype:
            continue
        bc = [tuple(int(v) for v in c) for c in b.cells()]
        own = [airres["room_of"][c] for c in bc if c in airres["room_of"]]
        wall = [airres["room_of"][n] for c in bc for d in NEIGH
                for n in [(c[0] + d[0], c[1] + d[1], c[2] + d[2])] if n in airres["room_of"] and n not in bc]
        if own:
            zone = label[own[0]]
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
        rows.append({"key": b.key, "family": fam, "zone": zone, "wall_of": label[wall[0]] if wall and not own else None,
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


def analyse(model, fr, airres, net):
    rr = rooms(model, airres, net, DIRS[fr["up"]] if fr else (0, 1, 0))
    rows, summary = placement(model, fr, airres, rr)
    return {"rooms": rr, "placement": summary, "blocks": rows}
