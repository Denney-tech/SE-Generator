"""Furnishing: facility targets met by placing a zone's kit into a room's spare floor (plan, phase 3: zone targets;
the crew complement's facilities).

  add(site, target, want, have, symmetric, tier, changes) -> None, or why it couldn't (adjust.py calls it)

Facility targets (systems.COUNTS): kitchens, food processors, farms (plots, oxygen and algae farms, planters),
irrigation, beds (beds and cryo), bathrooms. Each belongs to a zone (ZONE: a kitchen to the galley, beds to
quarters) whose kit (kits.py: what that zone holds across the corpus) names the blocks a design without its own
picks from.

Where a piece goes, in order:
  - a room of its zone (its zone's label in the design's plan); else the spare floor of a hall or another big room
    (a new zone starts there: the analysis labels it by its blocks once built);
  - a cell a character stands in (the walk), empty, against a wall (a block beside it, square to up), never in front
    of a door or in a stairway;
  - taking it must leave the walk as it was but for the piece's own cell, every block used in person still usable,
    and the piece usable itself: checked with the walk model itself (analyze/walk.py) on the ship as furnished so
    far, since a piece can narrow a passage a character no longer fits (TRIES places a piece, best first);
  - upright (the design's up), its back to the wall where it can be;
  - the placement rules (exposure.py) judge it, and its mirror twin comes with it when symmetry is on.
A piece copies the design's own block of its family (its style, settings and colour) when it has one; else it's
the kit's most-used block, coloured like the room's other furniture. A piece with conveyor ports is joined to the
main network where a route is found; else it's placed unjoined and the notes say so (a galley's kitchen works by
hand).
Furnishing changes a room, so it needs the zoning stage's swap tier (fidelity below 0.95); at the keep tier the
build pauses and says so.
"""
import collections
import os
import xml.etree.ElementTree as ET

import numpy as np

from .. import blueprint
from ..analyze.model import VEC2DIR, defs, lib
from ..lib import armorfit, symmetry
from .skin import cells_of

FAMILIES = {"kitchens": {"kitchen"}, "food processors": {"food processors"}, "farms": {"farms", "planters"},
            "irrigation": {"irrigation"}, "beds": {"beds and cryo"}, "bathrooms": {"bathrooms"}}
ZONE = {"kitchens": "galley", "food processors": "galley", "farms": "farm", "irrigation": "farm", "beds": "quarters",
        "bathrooms": "bathroom"}
# rooms a new zone may start in, best first (never an airlock, a bridge, a hangar or a docking area)
HOSTS = ("hall", "passage", "cargo hold", "office", "lab", "engineering", "quarters", "galley", "farm", "medbay")
FALLBACK_KEYS = {"kitchens": "Kitchen/LargeBlockKitchen", "food processors": "Assembler/FoodProcessor",
                 "farms": "FunctionalBlock/LargeBlockFarmPlot", "irrigation": "OxygenGenerator/IrrigationSystem",
                 "beds": "CryoChamber/LargeBlockInsetBed", "bathrooms": "Cockpit/LargeBlockBathroom"}
MIRRORED = 0.5                       # a design this mirror-symmetric (its left-right score) furnishes in pairs
TRIES = 12                           # places a piece is tried in (each a walk-model run), best first
NEIGH = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
DOORS = ("Door", "AdvancedDoor", "AirtightSlideDoor", "AirtightHangarDoor")


def family(a):
    return lib().get(a["key"], {}).get("family")


def _key_for(site, target):
    """The block to place: the design's own most-used one of the family, else the zone kit's, else a fallback."""
    from .. import kits
    fams = FAMILIES[target]
    own = collections.Counter(a["key"] for a in site.anchors if a["grid"] == site.gi and family(a) in fams)
    size = "Large" if site.size == "Large" else "Small"
    if own:
        key = own.most_common(1)[0][0]
        return key, next(a for a in site.anchors if a["key"] == key and a["grid"] == site.gi)
    kit = kits.load().get(ZONE[target], {}).get("families", {})
    for f in fams:
        for key in (kit.get(f) or {}).get("keys", []):
            d = defs().get(key)
            if d and lib().get(key, {}).get("grid", size) == size:
                return key, None
    return FALLBACK_KEYS[target], None


def _template(site, key, colour_from):
    """A new block's XML: a copy of `colour_from`'s colour, owner and builder, with nothing else of it."""
    t, sub = key.split("/", 1)
    e = ET.Element("MyObjectBuilder_CubeBlock", {blueprint.XSI: "MyObjectBuilder_" + t})
    ET.SubElement(e, "SubtypeName").text = sub
    ET.SubElement(e, "EntityId").text = site.new_eid()
    ET.SubElement(e, "Min", {"x": "0", "y": "0", "z": "0"})
    ET.SubElement(e, "BlockOrientation", {"Forward": "Forward", "Up": "Up"})
    if colour_from is not None:
        src = ET.fromstring(colour_from["xml"])
        for tag in ("ColorMaskHSV", "SkinSubtypeId", "Owner", "BuiltBy", "ShareMode"):
            x = src.find(tag)
            if x is not None:
                e.append(x)
    return {"grid": site.gi, "stage": "placement", "key": key, "min": [0, 0, 0], "fwd": "Forward", "up": "Up",
            "xml": ET.tostring(e, encoding="unicode")}


def _place(tmpl, key, mn, fwd, up, site, fresh_id):
    e = ET.fromstring(tmpl["xml"])
    e.find("SubtypeName").text = key.split("/", 1)[1]
    m = e.find("Min")
    for k, v in zip("xyz", mn):
        m.set(k, str(int(v)))
    o = e.find("BlockOrientation")
    if o is None:
        o = ET.SubElement(e, "BlockOrientation")
    o.set("Forward", fwd)
    o.set("Up", up)
    if fresh_id and e.find("EntityId") is not None:
        e.find("EntityId").text = site.new_eid()
    return {"grid": site.gi, "stage": "placement", "key": key, "min": list(mn), "fwd": fwd, "up": up,
            "xml": ET.tostring(e, encoding="unicode")}


def _access(key, fwd, up, mn):
    """World directions of a block's use faces, placed so."""
    from ..analyze.model import Block
    from ..lib import interior
    t, sub = key.split("/", 1)
    b = Block(None, {"key": key, "type": t, "subtype": sub, "min": tuple(mn), "fwd": fwd, "up": up})
    return interior.access_dirs(b)


def _offsets(ext, up):
    """Where a cell may sit in a box of extent ext: on its lowest layer along up, anywhere across it."""
    k = int(np.argmax(np.abs(up)))
    rng = [range(int(e)) for e in ext]
    rng[k] = [0] if up[k] > 0 else [int(ext[k]) - 1]
    return [(i, j, l) for i in rng[0] for j in rng[1] for l in rng[2]]


def _walk_state(site):
    """(walk cells, cells of blocks used in person that can't be used) for the main grid as placed so far."""
    from ..analyze import air, walk as walk_mod
    from ..analyze.model import Model
    blocks = []
    for a in site.anchors:
        if a["grid"] != site.gi:
            continue
        t, sub = a["key"].split("/", 1)
        blocks.append({"key": a["key"], "type": t, "subtype": sub, "min": tuple(a["min"]), "fwd": a["fwd"], "up": a["up"],
                       "colour": None, "name": None, "skin": None, "eid": None, "top": None, "enabled": True, "items": [],
                       "actions": []})
    raw = {"name": "furnishing", "author": "", "path": "", "grids": [
        {"name": "main", "size": 2.5 if site.size == "Large" else 0.5, "static": False, "R": np.eye(3),
         "pos": np.zeros(3), "groups": {}, "blocks": blocks}]}
    m = Model("furnishing", raw=raw)
    w = walk_mod.analyse(m, site.design["plan"]["frame"], air.analyse(m))
    return set(w.get("_cells") or ()), {tuple(x["at"]) for x in w.get("blocked") or []}


def _components(cells):
    seen, n = set(), 0
    for c in cells:
        if c in seen:
            continue
        n += 1
        todo = [c]
        seen.add(c)
        while todo:
            x = todo.pop()
            for d in NEIGH:
                y = (x[0] + d[0], x[1] + d[1], x[2] + d[2])
                if y in cells and y not in seen:
                    seen.add(y)
                    todo.append(y)
    return n


def add(site, target, want, have, symmetric, t, changes):
    if t == "keep":
        return ("furnishing changes a room (its floor takes the %s): the zoning stage's swap tier allows it "
                "(--stage zoning=0.9)" % target)
    key, own = _key_for(site, target)
    d = defs().get(key)
    if not d:
        return "no %s block is known to the catalogue (%s)" % (target, key)
    # a design that isn't mirror-symmetric gets no mirrored pairs (its own symmetry, not the knob's default)
    symmetric = symmetric and float(site.design["plan"]["frame"]["left_right_symmetry"]["score"]) >= MIRRORED
    zone = ZONE[target]
    up = tuple(int(x) for x in site.u)
    up_name = VEC2DIR[up]
    sides = [v for v in NEIGH if np.dot(v, up) == 0]
    walk = set(site.walk or ())
    room_of = {}
    for i, r in enumerate(site.room_sets):
        for c in r:
            room_of.setdefault(c, i)
    labels = site.room_labels
    door_front = set()
    for a in site.anchors:
        if a["grid"] == site.gi and a["key"].split("/")[0] in DOORS:
            for c in cells_of(a):
                for v in NEIGH:
                    door_front.add((c[0] + v[0], c[1] + v[1], c[2] + v[2]))
    # the room a furniture piece of this design stands in takes its colour
    colour_from = own
    if colour_from is None:
        furn = [a for a in site.anchors if a["grid"] == site.gi and lib().get(a["key"], {}).get("family") in
                ("furniture", "couches", "desks", "kitchen", "beds and cryo", "inset storage", "cargo")]
        colour_from = furn[0] if furn else None
    tmpl = own if own is not None else _template(site, key, colour_from)

    def rank(c):
        lab = labels[room_of[c]] if c in room_of else None
        if lab == zone:
            return 0
        return 1 + HOSTS.index(lab) if lab in HOSTS else None

    def options(c, taken):
        """(fwd, up, min) placements of the piece standing on walk cell c that face the walk left after `taken`, back
        to a wall first. A piece bigger than a cell has c in its lowest layer, that layer on floor (walk cells) and the
        rest in the same room's empty air."""
        if c not in walk or c in site.occ or c in door_front or c in taken or c in site.others:
            return []
        room = room_of.get(c)
        out = []
        for f, u, _ in armorfit.orientations():
            if u != up_name:
                continue
            R = blueprint.block_basis(f, u)
            ext = np.rint(np.abs(R) @ np.array(d["size"], float)).astype(int)
            # the piece's box with c at its lowest corner along up and every other way (the box tried each way)
            for off in _offsets(ext, up):
                mn = tuple(int(c[i] - off[i]) for i in range(3))
                cells = cells_of({"key": key, "min": list(mn), "fwd": f, "up": u})
                if c not in cells or any(x in site.occ or x in taken or x in site.others or x in door_front or
                                         room_of.get(x) != room for x in cells):
                    continue
                if any(x not in walk for x in cells if np.dot(np.subtract(x, c), up) == 0):
                    continue                             # a long piece stands on floor all along (the walk model checks the rest)
                walls = [v for v in sides if any((x[0] + v[0], x[1] + v[1], x[2] + v[2]) in site.occ for x in cells)]
                if not walls:
                    continue
                uses = _access(key, f, u, mn)
                free = [v for v in uses if any((x[0] + v[0], x[1] + v[1], x[2] + v[2]) in walk and
                                               (x[0] + v[0], x[1] + v[1], x[2] + v[2]) not in taken and
                                               (x[0] + v[0], x[1] + v[1], x[2] + v[2]) not in cells for x in cells)]
                if not free:
                    continue
                back = tuple(-x for x in armorfit.DIRS["Forward"])
                bv = tuple(int(x) for x in np.rint(R @ np.array(back, float)))
                out.append((0 if bv in walls else 1, f, u, mn))
        return sorted(out)


    base = _components(walk)
    base_walk, base_blocked = _walk_state(site)
    taken = set()
    added = 0
    near = [c for a in site.anchors if a["grid"] == site.gi and family(a) in FAMILIES[target] for c in cells_of(a)]
    while have + added < want:
        cands = []
        for c in walk:
            r = rank(c)
            if r is None or c in taken:
                continue
            opts = options(c, taken)
            if not opts:
                continue
            dist = min((abs(c[0] - n[0]) + abs(c[1] - n[1]) + abs(c[2] - n[2]) for n in near), default=0)
            cands.append(((r, opts[0][0], dist, c), c, opts[0]))
        cands.sort(key=lambda x: x[0])
        if os.environ.get("GEN_FURNISH_DEBUG"):
            print("  [furnish] %s: %d candidate cells, best %s" % (target, len(cands), [x[0] for x in cands[:3]]))
        placed = False
        tries, tried = 0, set()
        for _, c, (_, f, u, mn) in cands[:200]:
            if tries >= TRIES:
                break
            if (mn, f, u) in tried:
                continue                                 # another floor cell of a placement already tried
            tried.add((mn, f, u))
            group = [(c, f, u, mn)]
            if symmetric:
                m = site.mirror_cell(c)
                if m != c:
                    mk, mf, mu, _ = symmetry.mirror_orientation(key, f, u, "XYZ"[site.axis])
                    mine = set(cells_of({"key": key, "min": list(mn), "fwd": f, "up": u}))
                    twin = [x for x in options(m, taken | mine) if x[1:3] == (mf, mu)]
                    if mk != key or not twin:
                        continue
                    group.append((m, mf, mu, twin[0][3]))
            left = walk - taken - {x for g in group for x in cells_of({"key": key, "min": list(g[3]), "fwd": g[1],
                                                                       "up": g[2]})}
            if _components(left) > base:
                continue                                     # it would cut part of the walk off
            rules = site.ctx.get("rules")
            if rules is not None and rules.ruled(key):
                from . import exposure
                quota = getattr(site, "quota", None) or exposure.Quota(rules, site)
                site.quota = quota
                if any(exposure.judge(rules, quota, key, site.gi, exposure.exposure(site, [g[0]]))[0] for g in group):
                    continue
            # the walk model on the ship with these pieces: nothing cut off, nothing made unusable, the pieces usable
            tries += 1
            state, mark = site.snapshot(), len(changes)
            new = []
            for cell, ff, uu, mm in group:
                a = _place(tmpl, key, mm, ff, uu, site, fresh_id=True)
                a["order"] = 2_500_000 + len(changes)
                site.add(a, changes)
                new.append(a)
            cells_now, blocked_now = _walk_state(site)
            own = {x for a in new for x in cells_of(a)}
            if os.environ.get("GEN_FURNISH_DEBUG"):
                print("    try %s: walk lost %d (own %d), newly blocked %s" % (
                    group[0][3], len(base_walk - cells_now), len(own), sorted(blocked_now - base_blocked)[:3]))
            if not (base_walk - cells_now) <= own or not blocked_now <= base_blocked:
                site.restore(state)
                del changes[mark:]
                continue
            base_walk, base_blocked = cells_now, blocked_now
            for a, (cell, ff, uu, mm) in zip(new, group):
                taken.update(cells_of(a))
                near.append(cell)
                if d.get("conveyor_ports"):
                    from .adjust import _joins
                    joins = _joins(site, "main", key)
                    r = site.connect(a, joins, t) if joins else None
                    if r:
                        site.apply_route(r, changes)
                    elif r is None:
                        site.notes.append("%s at %s: no conveyor route to the main network (it works by hand)" % (
                            key.split("/", 1)[1], tuple(cell)))
            added += len(group)
            placed = True
            break
        if not placed:
            return ("no more spare floor for %s after adding %d: %d of %d (a piece needs an empty walk cell against a "
                    "wall, off doorways, facing the walk; %d places were refused because taking them cut part of the "
                    "walk off or left a block unusable; more floor needs room generation or a stretch)" % (
                        target, added, have + added, want, tries))
    site.walk = walk - taken
    site.notes.append("furnished %d %s (%s) in %s" % (added, target, key.split("/", 1)[1], ", ".join(sorted(
        {labels[room_of[c]] for c in taken if c in room_of}))))
    return None
