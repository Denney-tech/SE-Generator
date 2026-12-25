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
  inside    cargo, power (reactors, hydrogen engines), batteries, H2 and O2 tanks, refineries, assemblers:
            more of the design's most common block of the kind, in the hull's dead space (empty cells inside
            the hull that no room or walkway uses), clustered with its siblings (KINDS).
  mounted   turrets (a ring of clear cells to turn in) and fixed weapons (a clear line of fire ahead): on the
            hull, mounted by the side their siblings are, clustered, sticking out least.
Removals (any target set lower): mirrored pairs of the kind (or one on the mirror plane), each step the group
that lands closest to the target, the farthest from its siblings breaking ties; never a block a toolbar names
directly, never one whose removal cuts other blocks off their conveyor network.
Crew places and tools pause: they need room layout and module work.
Every addition comes in mirrored pairs across the design's mirror plane when symmetry is on (or one block on
the plane), each step only if it lands closer to the target, the closest first; when every step overshoots, the
build says the nearest whole step is where it stands; a copy takes a sibling's settings and groups, so the controls that work the group work
it. An addition with conveyor ports is joined to the network it needs (hydrogen thrusters to the hydrogen
network, cargo to the main cargo network): directly when a port faces a free port of it, else by a route
(routing.py: the loose connection rule; through the hull only from the swap tier, where hull armour is swapped
for an armoured duct). A placement that can't be connected isn't taken.
Anything else pauses: the report says what's unmet and why, what the user can adjust, and which automatic
adjustments (`auto`) apply: 'most' (take the most that fits), 'asymmetric' (allow unpaired additions), 'ion'
(ion thrusters where hydrogen can't be connected).
"""
import collections
import os
import random
import xml.etree.ElementTree as ET

import numpy as np

from .. import blockstyle, blueprint
from ..analyze.model import VEC2DIR, defs
from ..analyze.shell import ship_axes, ship_dir
from ..lib import armorfit, symmetry
from . import exposure, furnish, routing, space, systems
from .. import trace
from .skin import _volume, cells_of

# (irrigation isn't one: conveyor-fed machinery nobody works by hand, it goes where machinery goes, engineering or
# hidden in the hull: KINDS; the owner, 2026-11-17: "Irrigation can go in maintenance/engineering or hidden inside")
FACILITIES = ("kitchens", "food processors", "farms", "beds", "cryo pods", "bathrooms", "farm plots", "planters",
              "algae farms", "oxygen farms", "solar panels",
              "medical rooms", "refill stations", "survival kits", "desks", "couches", "entertainment", "consoles", "lab benches", "lab equipment", "food dispensers", "lockers", "interior turrets", "air vents")
TOLERANCE = 0.02                   # a target counts as met within 2 %
TIERS = [(0.95, "keep"), (0.7, "swap"), (0.5, "shift"), (0.3, "re-place"), (0.0, "style only")]
FLAME = 3                          # cells ahead of a thruster's flame face that must be clear
ROUTE_TRIES = 30                   # best-scoring placements tried for a connection before giving up
CHOOSE_FROM = 8                    # placements compared for the least conveyor once one connects
RULE_WEIGHT = 1000                 # a placement rule missed (exposure.judge's penalty) outweighs any distance
HEAVIEST = 5                       # copies weighing so many times the design are no way to a target
HOPELESS = "even 5 times the design's own mass of them wouldn't be enough, as each has itself to move too"
OUTSIDE_PENALTY = 20               # a conveyor piece over the outside, against a placement, where the policy avoids it
LINE = 50                          # a thruster out of its bank's rows ranks behind any in a row
BANK_GAP = 2                       # a thruster continues its bank's row with at most a cell's gap (cells apart)
OWNER = {"accel": "placement", "thrust": "placement", "cargo": "placement", "power": "placement",
         "storage": "placement", "h2": "placement", "o2": "placement", "turrets": "placement",
         "weapons": "placement", "drills": "modules", "welders": "modules", "grinders": "modules",
         "refineries": "placement", "assemblers": "placement", "crew": "placement",
         "kitchens": "zoning", "food processors": "zoning", "farms": "zoning", "irrigation": "placement",
         "beds": "zoning", "cryo pods": "zoning", "bathrooms": "zoning", "farm plots": "zoning", "planters": "zoning",
         "medical rooms": "zoning", "refill stations": "zoning", "survival kits": "zoning", "desks": "zoning", "couches": "zoning", "entertainment": "zoning", "consoles": "zoning", "lab benches": "zoning", "lab equipment": "zoning", "food dispensers": "zoning", "lockers": "zoning", "interior turrets": "zoning", "air vents": "zoning",
         # sun blocks only add to the hull's outside, moving nothing: placement, allowed at its keep tier
         "algae farms": "placement", "oxygen farms": "placement", "solar panels": "placement"}
NEIGH = routing.NEIGH


class TargetsUnmet(Exception):
    def __init__(self, report):
        super().__init__("\n".join(report["lines"]))
        self.report = report


VENT_MODES = ("every", "main", "none")
OUTSIDE = {"exterior deck", "docking bay", "landing pad", "open hangar"}     # rooms no vent pressurises


def vent_policy(auto):
    """(rooms, min cells, airlocks) from the auto options (the owner, 2026-10-09: controls for air vents in every room,
    or rooms of a minimum size, airlocks apart):
      vents:every | vents:min=N | vents:main | vents:none    a vent in every room, every room of N cells or more, the
                                                             main (largest) room only, or none outside the airlocks
      airlock-vents:each | airlock-vents:none                every airlock its own vent (it cycles the airlock), or none
    None for either: as the design (its own vents, nothing added or taken)."""
    rooms, n, locks = None, 0, None
    for x in auto or ():
        if x.startswith("vents:"):
            v = x.split(":", 1)[1]
            if v.startswith("min="):
                rooms, n = "min", int(v[4:])
            elif v in VENT_MODES:
                rooms = v
        elif x.startswith("airlock-vents:") and x.split(":", 1)[1] in ("each", "none"):
            locks = x.split(":", 1)[1]
    return rooms, n, locks


def air_rooms(site):
    """[(room index, its label, its cells)]: the design's air rooms (the plan's areas regrouped by room)."""
    labels = site.design["plan"].get("labels") or []
    cells = collections.defaultdict(set)
    for area, s in zip(site.design["plan"].get("rooms") or [], site.room_sets):
        if area.get("room") is not None:
            cells[area["room"]] |= s
    return [(i, labels[i] if i < len(labels) else "room", cells[i]) for i in sorted(cells)]


def new_rooms(site):
    """The rooms a growth or a walled stretch added to the design ([cells] each: grow.json's compartments, bolted on or
    walled in; a moulded stretch's open section is part of the room it opens into)."""
    import json
    from .. import blueprint
    try:
        path = blueprint.file_of(blueprint.find(site.design["source"]))
        info = json.load(open(os.path.join(os.path.dirname(path), "grow.json"), encoding="utf-8"))
    except (OSError, ValueError, KeyError, StopIteration):
        return []
    return [[tuple(c) for c in comp.get("cells") or []] for comp in info.get("compartments") or []
            if comp.get("cells") and (comp.get("side") != "moulded" or comp.get("enclosed"))]


def vents(site, auto, t, changes):
    """Air vents by room, as vent_policy asks: a room the policy wants a vent in and that has none takes one
    (furnish.add, that room only); with none, the vents outside (or in) the airlocks go. A room that can't take one
    warns, naming the knobs. A vent counts for a room when it stands in it or beside it."""
    rooms, n, locks = vent_policy(auto)
    new = new_rooms(site)
    if rooms is None and locks is None and not new:
        return
    from ..analyze.layout import parent
    ar = air_rooms(site)
    locked = {i for i, lab, _ in ar if parent(lab) == "airlock"}
    inner = [(i, lab, cs) for i, lab, cs in ar if i not in locked and lab not in OUTSIDE]
    vent_blocks = [a for a in site.anchors if a["grid"] == site.gi and a["key"].startswith("AirVent/")]

    def serves(a):
        near = {(c[0] + d[0], c[1] + d[1], c[2] + d[2]) for c in cells_of(a) for d in ((0, 0, 0),) + NEIGH}
        return {i for i, _, cs in ar if near & cs}
    have = collections.defaultdict(list)
    for a in vent_blocks:
        for i in serves(a):
            have[i].append(a)
    want = set()
    if rooms == "every":
        want |= {i for i, _, _ in inner}
    elif rooms == "min":
        want |= {i for i, _, cs in inner if len(cs) >= n}
    elif rooms == "main" and inner:
        want.add(max(inner, key=lambda x: len(x[2]))[0])
    if locks == "each":
        want |= locked
    # the rooms a growth or a walled stretch added (grow.json): the knob's rule, else the design's own (as the design)
    rule, at_least = (rooms, n) if rooms in ("every", "min") else (None, 0)
    if rooms is None:
        own = site.design["plan"].get("vents") or {}
        if own.get("policy") in ("every", "min"):
            rule, at_least = own["policy"], own.get("min_cells") or 0
    new_added, new_missed = 0, []
    for k, cells in enumerate(new):
        if rule is None or (rule == "min" and len(cells) < at_least):
            continue
        near = {(c[0] + d[0], c[1] + d[1], c[2] + d[2]) for c in cells for d in ((0, 0, 0),) + NEIGH}
        if any(set(cells_of(a)) & near for a in vent_blocks):
            continue
        v = furnish.vent_in_wall(site, set(cells), t, changes)
        if isinstance(v, dict):
            new_added += 1
            vent_blocks.append(v)
        else:
            new_missed.append("a new room of %d cells: %s" % (len(cells), v))
    if new_added or new_missed:
        site.notes.append("air vents in the new rooms (%s): %d added%s" % (
            {"every": "every room", "min": "rooms of %d cells or more" % at_least}[rule], new_added,
            "; %d couldn't take one" % len(new_missed) if new_missed else ""))
    if new_missed:
        site.warnings.append({"what": "air vents", "note": None, "fixes": [], "text": (
            "air vents: %s. To allow it: lower the zoning stage's fidelity (--stage zoning=0.9), or ask for fewer rooms "
            "(--vents main)" % "; ".join(new_missed[:3]))})
    if rooms is None and locks is None:
        return
    drop = set()
    if rooms == "none":
        drop |= {i for i, _, _ in inner}
    if locks == "none":
        drop |= locked
    gone, carried = 0, []
    for i in sorted(drop):
        cells = next(cs for j, _, cs in ar if j == i)
        for a in have.get(i, ()):
            if any(x is a for x in site.anchors) and not (serves(a) - drop):   # a vent serving a kept room stays
                if _junction(site, a):                   # a conveyor line passes through it: taking it parts the line
                    what = "%s at %s" % (a["key"].split("/", 1)[1] or "AirVent", tuple(a["min"]))
                    if what not in carried:
                        carried.append(what)
                    continue
                site.remove(a, changes)
                _plug_vent(site, a, cells, changes)
                gone += 1
    if carried:
        site.warnings.append({"what": "air vents", "note": None, "fixes": [], "text": (
            "air vents: %d vent%s the knobs would take out stay, as a conveyor line passes through %s (%s). To allow "
            "it: replace %s with a conveyor junction by hand, or keep the vents (--vents unset)" % (
                len(carried), "" if len(carried) == 1 else "s", "it" if len(carried) == 1 else "them",
                "; ".join(carried[:4]), "it" if len(carried) == 1 else "them"))})
    added, missed = 0, []
    for i in sorted(want):
        if have.get(i):
            continue
        idx = {k for k, area in enumerate(site.design["plan"].get("rooms") or []) if area.get("room") == i}
        why = furnish.add(site, "air vents", 1, 0, False, t, changes, rooms=idx)
        if why:                                           # no spare floor: in its ceiling or a wall, as vents sit
            cells = next(cs for j, _, cs in ar if j == i)
            v = furnish.vent_in_wall(site, cells, t, changes)
            why = None if isinstance(v, dict) else "%s; in a wall: %s" % (why.split(" (")[0], v)
        if why:
            missed.append("room %d (%s): %s" % (i, dict((j, lab) for j, lab, _ in ar)[i], why))
        else:
            added += 1
    site.notes.append("air vents (%s%s): %d added, %d removed%s" % (
        "rooms: " + (rooms if rooms != "min" else "%d cells or more" % n) if rooms else "rooms as the design",
        ", airlocks: " + locks if locks else "", added, gone, "; %d rooms couldn't take one" % len(missed) if missed else ""))
    if missed:
        site.warnings.append({"what": "air vents", "note": None, "fixes": [], "text": (
            "air vents: %d room%s the vent knobs want pressurised couldn't take a vent (%s). To allow it: lower the zoning "
            "stage's fidelity (--stage zoning=0.9) so furnishing may change a room, or ask for fewer rooms (--auto "
            "vents:min=N, vents:main)" % (len(missed), "" if len(missed) == 1 else "s", "; ".join(missed[:4])))})


def _junction(site, a):
    """Whether a conveyor line passes through a block: two or more of its ports meet another block's port."""
    from ..analyze.model import Block
    t, sub = a["key"].split("/", 1)
    b = Block(None, {"key": a["key"], "type": t, "subtype": sub, "min": tuple(a["min"]), "fwd": a["fwd"], "up": a["up"]})
    met = 0
    for cell, out, _ in b.ports():
        nb = site.occ.get((cell[0] + out[0], cell[1] + out[1], cell[2] + out[2]))
        if nb is not None and nb is not a and (defs().get(nb["key"]) or {}).get("conveyor_ports"):
            met += 1
    return met >= 2


def _plug_vent(site, a, room, changes):
    """A vent taken out of a wall leaves a hole: an armour cube fills it, copying the wall beside it (its colour and
    skin), so the room keeps its air. A vent standing in the room (its back on the room) leaves nothing to fill."""
    back = tuple(int(x) for x in np.rint(blueprint.block_basis(a["fwd"], a["up"]) @ np.array((0, 0, 1), float)))
    cell = tuple(a["min"])
    if (cell[0] + back[0], cell[1] + back[1], cell[2] + back[2]) in room:
        return None
    walls = [site.occ.get((cell[0] + d[0], cell[1] + d[1], cell[2] + d[2])) for d in NEIGH]
    walls = [w for w in walls if w is not None and furnish.family(w) in furnish.WALLS and len(cells_of(w)) == 1]
    key = next((w["key"] for w in walls if w["key"].endswith("ArmorBlock")),
               "CubeBlock/LargeBlockArmorBlock" if site.size == "Large" else "CubeBlock/SmallBlockArmorBlock")
    tmpl = walls[0] if walls else furnish._template(site, key, None)
    plug = furnish._place(tmpl, key, cell, "Forward", "Up", site, fresh_id=True)
    plug["stage"] = "skin"
    plug["order"] = 2_600_000 + len(changes)
    site.add(plug, changes)
    return plug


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


CONVEYOR_OUTSIDE = ("never", "avoid", "allow")
ALLOW_COST = 1.5                   # an outside cell's route cost where conveyors outside are normal (as a hull duct's)


def conveyor_policy(design, auto=()):
    """Conveyors over the hull's outside (--conveyor-outside, "conveyors:<policy>" in auto): never (inside only), avoid
    (inside first; outside where no inside route is found, with a warning), allow (a normal run: bases joining their
    structures, a ship's side modules). The default by class: avoid for ships and rovers, allow for stations and
    bases (the owner, 2026-10-02: no hard rule; to calibrate on the corpus)."""
    for x in auto or ():
        if x.startswith("conveyors:") and x.split(":", 1)[1] in CONVEYOR_OUTSIDE:
            return x.split(":", 1)[1]
    return "allow" if design.get("class") in ("station", "base") else "avoid"


SYM_GROUPS = {"rooms": "furnishings in rooms (kitchens, farm plots, beds ...)", "sun": "sun blocks (solar panels, "
              "algae and oxygen farms)", "thrust": "thrusters", "machinery": "machinery (power, batteries, tanks, cargo, "
              "refineries, assemblers)", "mounts": "turrets and fixed weapons"}
SYM_DEFAULT = {"rooms": "none"}    # one lopsided room is the default (the owner, 2026-10-02); the rest follow the master


def symmetry_group(target):
    from .furnish import SUN
    if target in SUN:
        return "sun"
    if target in FACILITIES or target == "irrigation":      # (hidden irrigation needn't come in pairs)
        return "rooms"
    if target.split(".")[0] in ("accel", "thrust", "thrusters"):
        return "thrust"
    if target in KINDS and KINDS[target]["place"] in ("mount", "fire"):
        return "mounts"
    return "machinery"


def mirror_knobs(auto=()):
    """A build's mirroring knobs (--mirror AXIS=on|off[@PLANE], auto entries "mirror:x=off", "mirror:x=on@4.5"):
    {axis: {on, plane}} over the design's saved settings."""
    out = {}
    for x in auto or ():
        if not x.startswith("mirror:"):
            continue
        ax, _, rest = x[7:].partition("=")
        mode, _, at = rest.partition("@")
        out[ax] = {"on": {"on": True, "off": False}.get(mode), "plane": float(at) if at else None}
    return out


def symmetry_for(target, master, auto=()):
    """Whether additions and removals for target come in mirrored pairs: its group's setting (--symmetry GROUP=mirror|
    none, "sym:<group>=<mode>" in auto), else SYM_DEFAULT, else the master toggle (--no-symmetry turns the master off;
    --auto asymmetric too)."""
    g = symmetry_group(target)
    for x in auto or ():
        if x.startswith("sym:%s=" % g):
            return x.split("=", 1)[1] == "mirror"
    if g in SYM_DEFAULT:
        return SYM_DEFAULT[g] == "mirror"
    return master


def _swap_knob(site):
    """The networks stage's swap tier as a knob that would help a route, where the build isn't there already."""
    try:
        f = float(site.fid("networks"))
    except (AttributeError, TypeError, KeyError, ValueError):
        return []
    return ["routes that may swap hull plating for ducts (--stage networks=0.7)"] if f > 0.7 else []


def fix(label, patch, cli, recommended=False):
    """An adjustment a placement warning offers: patch is the build request's change (stretch {moulded, fit} merged
    into the stretch, targets {target: spec} merged, symmetric, grow {...}); cli the same as reproduce flags."""
    return {"label": label, "patch": patch, "cli": cli, "recommended": recommended}


MACHINE_FIX = {"dead": "Keep machinery out of rooms (dead space only: short of the target where none is left)",
               "walls": "Machinery against host rooms' walls, off the walk",
               "hidden": "Machinery behind a false wall in a host room (a closet)",
               "both": "Machinery against host rooms' walls, else behind a false wall"}


def machinery_fix(mode, recommended=False):
    return fix(MACHINE_FIX[mode], {"machinery_rooms": mode}, "--machinery-rooms " + mode, recommended)


def fit_fix(recommended=False):
    return fix("Stretch the hull (moulded), trying up to 4 more cells until they take their preferred place",
               {"stretch": {"moulded": True, "fit": 4}}, "--stretch AT:CELLS:moulded:fit", recommended)


def count_fix(target, n, have):
    """Ask for only what took its preferred place: the target, absolute (n in all; have: the design's own)."""
    label = ("Drop this addition: keep the design's %d %s (none took a preferred place)" % (have, target)
             if n <= have else "Ask for %d %s in all: only the added ones that took a preferred place" % (n, target))
    return fix(label, {"targets": {target: "=%d" % n}}, '--target "%s==%d"' % (target, n))


def zone_fix(zone, recommended=False):
    return fix("Make the stretch's new section the %s (a moulded stretch; its room space zoned %s, no compartment "
               "bolted on)" % (zone, zone), {"stretch_zone": zone}, "--stretch AT:CELLS:moulded:zone=%s" % zone,
               recommended)


def grow_fix(zone, recommended=False):
    return fix("Grow a %s compartment onto the hull (bolted on, 6 cells of floor, lopsided)" % zone,
               {"grow": {"floor": 6, "side": "auto", "symmetry": "none", "twin": "spare", "zone": zone}},
               "--grow 6:auto:none:spare:%s" % zone, recommended)


def asym_fix():
    return fix("Add single blocks rather than mirrored pairs", {"symmetric": False}, "--no-symmetry")


KEEP_OUT_MARGIN = 8       # cells around a grid its carrier's keep-out boxes are taken in (reproduce.craft_build)
KEEP_OUT_EPS_M = 0.05     # metres: a box reaching no further into a cell doesn't take it (docked connectors touch, and
                          # a small craft's faces sit a little into its carrier's: reproduce.make_room's clash tolerance)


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
        # a docked craft built on its own (reproduce.craft_build): its carrier's blocks around it, as boxes in the
        # carrier's frame (its main grid's axes: a carrier saved turned in the world keeps them tight); every cell of
        # this grid a box reaches into (near the grid: its cells' bounds and a margin)
        ko = ctx.get("keep_out") or {}
        if ko.get("boxes") and self.occ:
            Rk, pk = ko["frame"]
            pts = np.array(list(self.occ))
            blo, bhi = pts.min(axis=0) - KEEP_OUT_MARGIN, pts.max(axis=0) + KEEP_OUT_MARGIN
            for lo, hi in ko["boxes"]:
                cs = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], float)
                cs = (np.asarray(Rk) @ cs.T).T + np.asarray(pk)              # to the world
                loc = (R0.T @ (cs - p0).T).T / s0
                eps = KEEP_OUT_EPS_M / s0
                a_ = np.floor(loc.min(axis=0) + eps - 0.5).astype(int) + 1
                b_ = np.ceil(loc.max(axis=0) - eps + 0.5).astype(int) - 1
                a_, b_ = np.maximum(a_, blo), np.minimum(b_, bhi)
                if (a_ > b_).any():
                    continue
                for x in range(a_[0], b_[0] + 1):
                    for y in range(a_[1], b_[1] + 1):
                        for z in range(a_[2], b_[2] + 1):
                            self.others.add((x, y, z))
        # The plan has the rooms and the walk as the viewer draws them (analyze.overlay): cell centres in the first
        # grid's frame, in metres; to the world, then this grid's cells.
        Rf, pf, _ = poses[min(poses)]

        def cell(w):
            world = Rf @ np.array(w, float) + pf
            return tuple(int(v) for v in np.rint(R0.T @ (world - p0) / s0))
        self.room_sets = [{cell(w) for w in room["cells"]} for room in (design["plan"].get("rooms") or [])]
        self.room_labels = [room.get("label") or "room" for room in (design["plan"].get("rooms") or [])]
        walk = design["plan"].get("walk")
        # the room space (stages/space.py): the walk (the cells a character stands in; small grid, not walked yet:
        # every room's cells), the open air it's in (a tall room's upper air is room space, not dead space), and
        # the cells kept clear: the walk and the open air up to each zone's ceiling (zoning.ceiling)
        self.space = space.Space(self, design, self.room_sets, self.room_labels,
                                 {cell(w) for w in walk} if walk is not None else None,
                                 ctx.get("ceiling"), tier(fid("zoning")))
        self.walk = self.space.walk
        # where people are: the walk; sealed air nobody walks (a stretch's void interior, dead space) is no room whose
        # seal a route must keep
        self.lived = set(self.walk or ())
        self.seen = self.space.open
        self.rooms = self.space.kept          # never a conveyor, a container or a machine
        if tier(fid("zoning")) == "keep":     # every room stays as the source built it: unwalked ones too (a nook
            self.rooms = set(self.rooms).union(*self.room_sets)    # the walk doesn't reach isn't dead space)
        fr = design["plan"]["frame"]
        self.f, self.u, self.r = ship_axes(fr)
        self.axis = "xyz".index(fr["left_right_axis"])
        self.plane = float(fr["left_right_symmetry"]["plane"])
        # the design's mirroring (design.plan "mirror": the analysis, the owner's setting first; the owner,
        # 2026-10-04: "a design's mirror settings become knobs: which axes mirror, and where each plane lies"):
        # where the owner set the left-right axis, its plane and whether it mirrors at all; a build's --mirror over it
        lr = fr["left_right_axis"]
        s = dict(((design.get("plan") or {}).get("mirror") or {}).get(lr) or {})
        self.mirror_on = True
        if s.get("owner"):
            if s.get("plane") is not None:
                self.plane = float(s["plane"])
            self.mirror_on = bool(s.get("on", True))
        knobs = mirror_knobs(ctx.get("auto"))
        k = knobs.get(lr)
        if k:
            if k.get("plane") is not None:
                self.plane = float(k["plane"])
            if k.get("on") is not None:
                self.mirror_on = bool(k["on"])
        # the other axes the owner switched on (the III's top and bottom): additions outside rooms are mirrored across
        # them too (furnish.add_sun); only an owner's setting or a build's knob turns one on, never the analysis alone
        self.extra_mirrors = []
        for ax in "xyz":
            if ax == lr:
                continue
            s2 = dict(((design.get("plan") or {}).get("mirror") or {}).get(ax) or {})
            on = bool(s2.get("owner") and s2.get("on"))
            plane = s2.get("plane")
            k2 = knobs.get(ax)
            if k2:
                on = bool(k2["on"]) if k2.get("on") is not None else on
                plane = k2["plane"] if k2.get("plane") is not None else plane
            if on and plane is not None:
                self.extra_mirrors.append(("xyz".index(ax), float(plane)))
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
        # (a docked craft built on its own, or its carrier built again: the other's entity ids are taken too; both
        # builds draw new ids from the same seed)
        self.used_eids |= set((ctx.get("keep_out") or {}).get("eids") or ())
        self.header = ctx.setdefault("grid_xml", {}).get(self.gi) or design["grids"][self.gi]["xml"]
        self.fid = fid
        self.rng = random.Random(ctx.get("seed", 1))
        self.pal = None
        self.notes = []
        self.warnings = []
        # pieces left off the main conveyor network: (anchors, emit(those still apart)), warned at the end of adjust,
        # once the network repair (_rejoin_networks) has had its try
        self.unrouted = []
        self.conveyor_outside = conveyor_policy(design, ctx.get("auto"))
        self.feeds = set()                 # a sun block's feed junction: the one outside cell any policy allows
        side = stretch_side(design)
        self.fill = {tuple(c) for c in side.get("fill") or ()}   # a stretch's floor filler: ducts may take it, any tier
        self.rejoin = [(tuple(a), tuple(b)) for a, b in side.get("rejoin") or ()]

    def warn_off(self, off, placed, what, preferred, knobs, fixes=(), note=None):
        """Every placement has a preferred place; pieces that couldn't take it still go where they fit, and the build
        log warns, naming the knobs that would let them (the owner, 2026-10-02: a warning, not a silent fallback).
        fixes (fix()): adjustments the viewer offers as buttons and the CLI prints as flags, the recommended one
        marked; note: what the fixes can't promise."""
        if off:
            text = "%s: %d of %d off their preferred place (%s), placed where they fit. To allow it: %s" % (
                what, off, placed, preferred, "; ".join(knobs))
            self.warnings.append({"what": what, "text": text + ("" if not note else " (%s)" % note),
                                  "fixes": [f for f in fixes if f], "note": note})

    def inside(self, c):
        v = np.array(c) - self.lo
        return all(0 <= v[k] < self.volume.shape[k] for k in range(3)) and bool(self.volume[tuple(v)])

    def free_out(self, c):
        """Open space outside the hull, clear of every block and flame."""
        return c not in self.occ and c not in self.others and not self.inside(c) and c not in self.flame

    def dead(self, c):
        """Dead space: an empty cell inside the hull that the room space doesn't keep: a void behind walls and
        machinery (the open air doesn't reach it), or open air above a zone's ceiling once rooms may change."""
        return c not in self.occ and c not in self.others and self.inside(c) and c not in self.rooms and c not in self.flame

    def mirror_cell(self, c, axis=None, plane=None):
        """c's mirror cell across the left-right plane (or a given axis and plane: Site.extra_mirrors)."""
        a = self.axis if axis is None else axis
        p = self.plane if plane is None else plane
        m = list(c)
        m[a] = int(round(2 * p - c[a]))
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

    def connect(self, a, joins, t, outside=None, max_len=None, feed=False):
        """Join an added block's ports to the network(s) holding a block that passes joins(anchor) (named by what
        they hold: network ids change as blocks are added): [] when a port already meets one, the route's pieces
        and the hull cells they swap, or None when it can't be joined. outside: whether the route may run over the
        hull's outside; None: the conveyor policy's (conveyor_policy: never, avoid: inside first, allow)."""
        if outside is None:
            if self.conveyor_outside == "allow":
                return self._connect(a, joins, t, True, max_len, feed, ALLOW_COST)
            r = self._connect(a, joins, t, False, max_len, feed)
            if r is None and self.conveyor_outside == "avoid":
                r = self._connect(a, joins, t, True, max_len, feed)
            return r
        return self._connect(a, joins, t, outside, max_len, feed)

    def outside_pieces(self, pieces):
        """The conveyor pieces of a route over the hull's outside (a feed junction aside)."""
        return [p for p in pieces if any(not self.inside(c) and c not in self.feeds for c in cells_of(p))]

    def _walk_keeps(self, c):
        """Whether the walk stays in as many pieces with cell c taken (furnish's own test)."""
        from .furnish import _components
        walk = set(self.walk or ())
        if c not in walk:
            return True
        return _components(walk - {c}) <= _components(walk)

    def nooks(self):
        """A room's pockets: cells of its air with a block on every face (under a cryo pod beside a crate, where a
        widened room's moved block stood: no way in but through a block), or on five and the walk never reaching
        them: a conveyor piece there takes no space anyone uses. A route may pass them only where Site.nook_routes is
        set (_rejoin: a line a reshaping parted)."""
        walk = self.walk or set()
        u = tuple(int(x) for x in self.u)
        out = set()
        for c in self.rooms:
            if c in self.occ:
                continue
            open_ = sum(1 for d in routing.NEIGH for n in [(c[0] + d[0], c[1] + d[1], c[2] + d[2])]
                        if n not in self.occ and n not in self.others and self.inside(n))
            if open_ == 0 or (open_ == 1 and c not in walk):
                out.add(c)
            elif getattr(self, "dead_air_routes", False):     # (the network repair only: _rejoin_networks)
                over = (c[0] + u[0], c[1] + u[1], c[2] + u[2])
                under = (c[0] - u[0], c[1] - u[1], c[2] - u[2])
                if ((c not in walk and under not in walk and (self.occ.get(over) is not None or over in walk))
                        or (c in walk and under not in self.occ and self.occ.get(over) is not None
                            and self._walk_keeps(c))):
                    # the dead air under a piece hung beside a raised walk: off the walk and no one's headroom, a block
                    # or a footprint's overlap over it; or that overlap itself (nothing under it to stand on, a block
                    # over it) where the walk keeps whole without it
                    out.add(c)
        return out

    def _connect(self, a, joins, t, outside, max_len, feed, outside_cost=None):
        rooms_ = frozenset(self.rooms) - self.nooks() if getattr(self, "nook_routes", False) else frozenset(self.rooms)
        if t == "keep":                                    # a route is the networks stage's: it may swap hull plating
            try:                                           # for ducts when that stage's tier allows, whatever stage
                t = tier(self.fid("networks"))             # owns the block being joined
            except (TypeError, KeyError):
                pass
            if t not in ("swap", "shift", "re-place"):
                t = "keep"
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
                if (t != "keep" and net.of.get(id(b)) in nets and b.get("stage") == "networks" and len(cells_of(b)) == 1
                        and b["key"].split("/")[0] in ("Conveyor", "ConveyorConnector")):
                    # a route this build laid runs past the port: its piece there made a full junction (every face a
                    # port, airtight), joined to it (a mirrored twin's port behind its sibling's route)
                    jk = routing.prefer(self, routing.JUNCTION["Small" if str(self.size).startswith("Small") else "Large"])
                    if b["key"] != jk:
                        e_ = ET.fromstring(blockstyle._swap_xml(b["xml"], jk))
                        e_.set("{http://www.w3.org/2001/XMLSchema-instance}type", "MyObjectBuilder_" + jk.split("/")[0])
                        return [_block(dict(b, xml=ET.tostring(e_, encoding="unicode")), jk, tuple(f), "Forward", "Up",
                                       self, stage="networks")], [f]
                if (t != "keep" and b.get("stage") == "skin" and len(cells_of(b)) == 1) or routing._filler(self, f, b):
                    starts.append((f, v))
                continue
            if f not in rooms_ and f not in self.others:
                starts.append((f, v))
        if self.pal is None:
            self.pal = routing.style(self, self.size)
        if not hasattr(self, "no_swap"):
            self.no_swap = set()
        if getattr(self, "nook_routes", False):
            # a parted line's port boxed in by the build's own pieces (the walled cell at the port, a route's ducts all
            # round it): a junction at the port's cell and the route piece beside it made one too, as a route passing a
            # port does (above)
            jk = routing.prefer(self, routing.JUNCTION["Small" if str(self.size).startswith("Small") else "Large"])
            # (and a port facing a room: one junction in the cell before it, against the wall as furniture stands,
            # where it meets the network there and the walk stays whole)
            stubs = []
            for cell, v, _small in routing.ports_of(a):
                f = (cell[0] + v[0], cell[1] + v[1], cell[2] + v[2])
                if f not in self.occ and f not in self.others and f in rooms_ and self.inside(f):
                    stubs.append((f, v))
            for f, v in list(starts) + stubs:
                for d in routing.NEIGH:
                    n = (f[0] + d[0], f[1] + d[1], f[2] + d[2])
                    nb = self.occ.get(n)
                    if (nb is None or nb is a or net.of.get(id(nb)) not in nets or nb.get("stage") != "networks"
                            or len(cells_of(nb)) != 1 or nb["key"].split("/")[0] not in ("Conveyor", "ConveyorConnector")):
                        continue
                    if (f, v) in stubs and not self._walk_keeps(f):
                        continue
                    meets = any(pc == n and pv == (-d[0], -d[1], -d[2]) for pc, pv, _ in routing.ports_of(nb))
                    made = []
                    for c_ in ((f,) if meets else (f, n)):
                        e_ = ET.fromstring(blockstyle._swap_xml(nb["xml"], jk))
                        e_.set("{http://www.w3.org/2001/XMLSchema-instance}type", "MyObjectBuilder_" + jk.split("/")[0])
                        made.append(_block(dict(nb, xml=ET.tostring(e_, encoding="unicode")), jk, tuple(c_), "Forward",
                                           "Up", self, stage="networks"))
                    built = (made, [c_ for c_ in ((f,) if meets else (f, n)) if c_ in self.occ])
                    if not self._unseals(built):
                        return built
        for _try in range(4):
            starts_ = [(c, v) for c, v in starts if c not in self.no_swap]
            r = routing.route(self, starts_, net.open_ports(nets, self, t), t, rooms_,
                              max_len=max_len, outside=outside, feed=feed, outside_cost=outside_cost)
            if r is None:
                return None
            built = routing.build_pieces(self, r, self.pal, self.size, self.new_eid)
            if not built[1] or not self._unseals(built):
                return built
            self.no_swap |= set(built[1])                  # a duct there lets a room's air out: route round it
            self.notes.append("a conveyor route through the hull at %s would unseal a room (a duct seals fewer faces "
                              "than the armour it replaces): routed round it" % (sorted(built[1])[0],))
        return None

    def _unseals(self, built):
        """Whether swapping hull cells for the route's ducts leaves fewer sealed rooms (or less sealed air): the cells
        the route's own pieces fill (a room's pocket: Site.nooks) aside, as no air lost."""
        own = {tuple(int(v) for v in c) for p in built[0] for c in cells_of(p)}

        def state():
            from ..analyze import air as air_mod
            from .furnish import _model
            a = air_mod.analyse(_model(self))
            return sum(len(r) for r, sl in zip(a["rooms"], a["sealed"]) if sl and r & self.lived)
        snap = self.snapshot()
        before = state()
        try:
            self.apply_route(built, [])
            after = state()
        finally:
            self.restore(snap)
        if after < before and own & set(self.rooms):
            from ..analyze import air as air_mod
            from .furnish import _model
            a = air_mod.analyse(_model(self))
            held = set().union(*[set(map(tuple, r)) for r, sl in zip(a["rooms"], a["sealed"]) if sl]) if a["rooms"] else set()
            after += len(own & held)                       # (the pocket's air, now the route's pieces: not a leak)
        return after < before

    def apply_route(self, route_, changes):
        pieces, replaced = route_
        gone = set()
        for cell in replaced:                              # (a cell already cleared, or a block met twice: once)
            b = self.occ.get(cell)
            if b is None or id(b) in gone:
                continue
            gone.add(id(b))
            self.remove(b, changes)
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
          value_of=lambda v, m: v, facings=None, twin_counts=None, preferred=None, off=None, displace=None,
          connect_kw=None, accept=None, prefer_first=False):
    """Add copies of template (in mirrored pairs when symmetric) until value_of(have, mass) is closest to want.
    candidates: minimum cells to try; fits(key, min, fwd, up) -> cells or None; score(cells) lower is better;
    nets: joins(anchor) -> the network an addition must join holds such a block (None: no connection needed);
    facings: the (fwd, up) a copy may take (default: the template's);
    preferred(cells) -> whether a place is the preferred kind (off[0] counts the blocks placed elsewhere);
    accept(blocks, changes) -> whether a placement, joined (changes: what it did), may stand (else it's taken back as an unjoinable one);
    connect_kw: Site.connect's options for the conveyor route (outside=False: through the hull's inside only);
    displace(cells) -> anchors a block replaces there (hull plating a thruster takes the slot of): removed first,
    their mass taken off;
    prefer_first: a place preferred() ranks before any other, however much closer the other's step lands (--bank: a
    bank's place while one helps; the rest the fallback);
    twin_counts(pair) -> whether a mirrored twin adds to this target too (a sideways thruster's twin pushes the other
    way: it adds to the opposite target, so a lateral pair is one step here, as the III's one-per-flank rule).
    Returns (added, have, mass, why-not or None)."""
    key = template["key"]
    facings = facings or [(template["fwd"], template["up"])]
    mass = site.mass
    added = 0
    # a thruster moves its own mass too: past some acceleration each brings it nearer, and none there
    most = HEAVIEST * mass / max(mass_each, 1)
    if mass_each > 0 and value_of(have, 2 * mass) != value_of(have, mass) and \
            value_of(have + most * value_each, mass + most * mass_each) < want * (1 - TOLERANCE):
        return added, have, mass, HOPELESS
    while True:
        now_v = value_of(have, mass)
        if now_v >= want * (1 - getattr(site, "tol_now", TOLERANCE)):
            return added, have, mass, None
        # when even the smallest step (one block) would land no closer, this is the nearest whole step, room or not
        if abs(value_of(have + value_each, mass + mass_each) - want) >= abs(now_v - want):
            site.notes.append("%s: %.4g is the nearest whole step to %.4g" % (key.split("/")[1], now_v, want))
            return added, have, mass, None
        opts = []
        for mn in candidates():
            for fwd, up in facings:
                cells = fits(key, mn, fwd, up)
                if cells is None:
                    continue
                pair = _mirror(site, key, cells, fwd, up, fits) if symmetric else ()
                if pair is None:
                    continue
                # blocks come in whole steps (a mirrored pair, or one on the mirror plane): only a step that lands
                # closer to the target than now is taken, the closest first
                n = 2 if pair and (twin_counts is None or twin_counts(pair)) else 1
                after = value_of(have + n * value_each, mass + (2 if pair else 1) * mass_each)
                if abs(after - want) >= abs(now_v - want):
                    continue
                near_ = round(abs(after - want) / max(abs(want) * 0.01, 1e-12))
                opts.append((((0 if preferred(cells) else 1), near_, score(cells)) if prefer_first and preferred
                             else (near_, score(cells)), mn, cells, pair, fwd, up))
        if not opts:
            fits_any = any(fits(key, mn, f, u) is not None for mn in candidates() for f, u in facings)
            if fits_any:                                  # room, but every step overshoots: the nearest is now
                site.notes.append("%s: %.4g is the nearest whole step to %.4g%s" % (
                    key.split("/")[1], now_v, want, " (a mirrored pair is too big a step: --auto asymmetric may get "
                    "closer)" if symmetric else ""))
                return added, have, mass, None
        opts.sort(key=lambda o: o[0])
        from .. import trace
        trace.t(2, "grow", "%s: %.4g of %.4g, %d places", key.split("/")[-1], now_v, want, len(opts))

        def attempt(mn, pair, fwd, up):
            """Place and join the block and its twin, one after the other (so the twin's route can join its
            sibling's); the conveyor pieces used, or None (rolled back) when either can't be joined."""
            blocks = [_block(template, key, mn, fwd, up, site)] + ([_block(template, *pair, site)] if pair else [])
            mark = len(changes)
            gone[0] = 0.0
            for b in blocks:
                for x in (displace(cells_of(b)) if displace is not None else ()):
                    gone[0] += float((defs().get(x["key"]) or {}).get("mass") or 0)
                    site.remove(x, changes)
                site.add(b, changes, template)
                if nets is not None:
                    r = site.connect(b, nets, t, **(connect_kw or {}))
                    if r is None:
                        return None, blocks
                    site.apply_route(r, changes)
            if accept is not None and not accept(blocks, changes[mark:]):
                refused_by[0] += 1
                return None, blocks
            pieces = [a for k, a in changes[mark:] if k == "add" and a["stage"] == "networks"]
            outside = len(site.outside_pieces(pieces)) if site.conveyor_outside == "avoid" else 0
            return len(pieces) + OUTSIDE_PENALTY * outside, blocks

        # the placements that connect with the least conveyor (the anti-flooding rule), placement score breaking ties;
        # a placement rule's preference ranks them (RULE_WEIGHT classes), and when every place of the preferred
        # class fails to connect, the next class is tried (a preference, not a requirement)
        gone = [0.0]                                      # mass of what the last attempt displaced
        refused_by = [0]                                  # attempts accept() turned down
        tries, per = [], collections.Counter()
        for o in opts:
            cls = int(o[0][-1] // RULE_WEIGHT)
            if per[cls] < (ROUTE_TRIES if nets is not None or accept is not None else 1):
                per[cls] += 1
                tries.append(o)
        best, joined_ = None, []
        for rank, (sc, mn, cells, pair, fwd, up) in enumerate(tries):
            state, mark = site.snapshot(), len(changes)
            used, blocks = attempt(mn, pair, fwd, up)
            site.restore(state)
            del changes[mark:]
            if used is None:
                continue
            k_ = ((sc[0] if prefer_first else 0), used, rank)   # (prefer_first: a preferred place that joins wins)
            joined_.append((k_, mn, pair, fwd, up))
            if best is None or k_ < best[0]:
                best = (k_, mn, pair, fwd, up)
            if used == 0 or (nets is not None and rank >= CHOOSE_FROM and best is not None):
                break
        placed_one = False
        # the best again, for good; where its route doesn't come out the same (the router keeps what it learnt in the
        # tries: cells a duct would unseal), the next best: never a block kept unjoined
        for best in sorted(joined_, key=lambda x: x[0]):
            state, mark = site.snapshot(), len(changes)
            used, blocks = attempt(best[1], best[2], best[3], best[4])
            if used is None:
                site.restore(state)
                del changes[mark:]
                continue
            if preferred is not None and off is not None and not preferred(
                    cells_of({"key": key, "min": list(best[1]), "fwd": best[3], "up": best[4]})):
                off[0] += len(blocks)
            have += value_each * (2 if best[2] and (twin_counts is None or twin_counts(best[2])) else 1)
            mass += mass_each * len(blocks) - gone[0]
            added += len(blocks)
            placed_one = True
            trace.t(1, "grow", "%s: placed %d at %s (%d conveyor pieces, %d tries)", key.split("/")[-1], len(blocks),
                    tuple(best[1]), used or 0, len(tries))
            break
        if not placed_one:
            why = ("no more room" if not opts else NO_PLACE_KEPT if refused_by[0] and nets is None
                   else "no placement could be joined to its conveyor network")
            return added, have, mass, why


def restyle_turn_free():
    from .restyle import TURN_FREE
    return TURN_FREE


def _upright_turns(tmpl):
    """The template's facing and its three other turns about its up (a machine whose use doesn't hang on its
    facing, kept upright: the model's walkways and look stay the right way up)."""
    from .restyle import facings
    return [x for x in facings(tmpl, tmpl["key"]) if x[2] <= 1][:4]


def _quota(site):
    """The access rules' counts on this site (stages/exposure.py), made once."""
    if getattr(site, "quota", None) is None:
        site.quota = exposure.Quota(site.ctx["rules"], site)
    return site.quota


def _styled(site, tmpl):
    """The template an addition copies, in the build's preferred style (blockstyle): None when neither it nor any
    other style of it is allowed."""
    prefs = site.ctx.get("prefs")
    if prefs is None:
        return tmpl
    key = prefs.choose(tmpl["key"], tmpl.get("grid"))
    if key is None or key == tmpl["key"]:
        return None if key is None else tmpl
    return dict(tmpl, key=key, xml=blockstyle._swap_xml(tmpl["xml"], key))


def _shell(site):
    out = set()
    for c in site.occ:
        for d in NEIGH:
            n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            if site.free_out(n):
                out.add(n)
    return out


def _kind_of(a):
    return (defs().get(a["key"]) or {}).get("stats", {}).get("ThrusterType", "Ion")


def _pushing(site, dname):
    return [a for a in site.anchors if a["grid"] == site.gi and a["key"].startswith("Thrust/")
            and site.ship(-np.array(armorfit.DIRS[a["fwd"]])) == dname]


def fill_kinds(auto, dname):
    """The thruster types an acceleration target scales in a direction (--thrust-fill: "fill:<dir|all>=<type>[+<type>]"
    in auto, the direction's own over all), in order; None: the design's own (the direction's dominant type)."""
    out = {}
    for x in auto:
        if x.startswith("fill:"):
            d, _, ts = x[5:].partition("=")
            out[d] = [THRUST_KINDS[t] for t in ts.split("+") if t in THRUST_KINDS]
    return out.get(dname) or out.get("all")


BANK_SHAPES = ("keep", "linear", "rect", "square", "cluster")
BANK_FILLED = 0.7                  # a flat bank filling under this share of its box is a cluster (analyze/passes/banks)


def bank_knob(auto, dname):
    """--bank DIR[.TYPE][:FIELD=VALUE]... (auto "bank:..."; DIR all for every direction, the direction's own over all;
    entries for one key merge, the later's fields over the earlier's): how a direction's thrusters are grouped into
    banks and how a bank grows (the owner, 2026-11-20: a bank defined like a room, by its arrangement, orientation,
    cluster size and shape, and composition; added thrusters beside the bank's own; mirroring optional).
      split=type|none    one bank a thruster type, or mixed as they stand (a .TYPE entry implies type)
      shape=keep|linear|rect|square|cluster   how it grows when no size is set (keep: as the design has it)
      size=WxH           the bank's place across the flame axis, W the horizontal way (the ship's width, or its
                         length for side thrusters) and H up (width for up and down thrusters): the bank's own grown
                         to that rectangle, toward grow=out|in|up|down (out: away from the centreline), or set
                         beside=TYPE@out|in|up|down another bank's place; its own outside it move in
      max=N, mirror=yes|no, cover (armour around the banks' open sides up to the outer nozzle plane), odd=down|up|
      single (a mirrored bank short by one: stop short and warn, round up a pair, or a single on the centreline)
    None when the request names no bank for dname (the row rule as before)."""
    cfg = {"split": "none", "shape": "keep", "max": None, "mirror": None, "cover": False, "odd": "down", "types": {}}
    found = False
    for want_d in ("all", dname):
        for x in auto:
            if not x.startswith("bank:"):
                continue
            d, *fields = x[5:].split(":")
            d, _, kind = d.partition(".")
            if d != want_d:
                continue
            found = True
            tgt = cfg if not kind else cfg["types"].setdefault(THRUST_KINDS[kind], {})
            if kind:
                cfg["split"] = "type"
            for f_ in fields:
                k, _, v = f_.partition("=")
                if k == "max":
                    tgt["max"] = int(v)
                elif k == "mirror":
                    tgt["mirror"] = v == "yes"
                elif k == "cover":
                    cfg["cover"] = False if v == "no" else ("cubes" if v == "cubes" else True)
                elif k == "odd":
                    cfg["odd"] = v
                elif k == "size":
                    w_, _, h_ = v.partition("x")
                    tgt["size"] = (int(w_), int(h_))
                elif k == "beside":
                    kk, _, side = v.partition("@")
                    tgt["beside"] = (THRUST_KINDS[kk], side or "out")
                else:
                    tgt[k] = v
    return cfg if found else None


def _bank_sub(cfg, kind):
    """A type's bank settings: the direction's, the type's own over them."""
    return dict({k: v for k, v in cfg.items() if k != "types"}, **cfg["types"].get(kind, {}))


class _Banks:
    """A direction's thrusters as banks (--bank): those within a cell's gap of each other (any way), one bank a type
    when split=type, each with its nozzle plane, its footprint across the flame axis and its shape, as the banks pass
    reads them (analyze/passes/banks.py). fits(kind, cells) -> (rank, distance from the bank's middle) for a new
    thruster of kind beside a bank's own in its plane, keeping its shape; None off every bank."""

    def __init__(self, members, ax, sgn, cfg, regions=None):
        self.ax, self.sgn, self.cfg, self.regions = ax, sgn, cfg, regions or {}
        self.pq = [i for i in range(3) if i != ax]
        at = {}
        for i, a in enumerate(members):
            for c in cells_of(a):
                at[tuple(int(v) for v in c)] = i
        key = (lambda a: _kind_of(a)) if cfg["split"] == "type" else (lambda a: None)
        reach = range(-2, 3)                               # (a cell's gap, any way: the banks pass's GAP)
        offs = [(x, y, z) for x in reach for y in reach for z in reach]
        seen, self.banks = set(), []
        for i in range(len(members)):
            if i in seen:
                continue
            part, todo = [], [i]
            seen.add(i)
            while todo:
                j = todo.pop()
                part.append(members[j])
                for c in cells_of(members[j]):
                    for d in offs:
                        k = at.get((int(c[0]) + d[0], int(c[1]) + d[1], int(c[2]) + d[2]))
                        if k is not None and k not in seen and key(members[k]) == key(members[j]):
                            seen.add(k)
                            todo.append(k)
            self.banks.append(self._describe(part))

    def _face(self, cells):
        return max(int(c[self.ax]) for c in cells) if self.sgn > 0 else min(int(c[self.ax]) for c in cells)

    def _describe(self, part):
        p, q = self.pq
        foot = {(int(c[p]), int(c[q])) for a in part for c in cells_of(a)}
        spans = [((min(int(c[p]) for c in cells_of(a)), max(int(c[p]) for c in cells_of(a))),
                  (min(int(c[q]) for c in cells_of(a)), max(int(c[q]) for c in cells_of(a)))) for a in part]
        kinds_ = {_kind_of(a) for a in part}
        sub = _bank_sub(self.cfg, next(iter(kinds_))) if len(kinds_) == 1 else self.cfg
        shape, axis = sub.get("shape", "keep"), None
        if shape in ("keep", "linear"):
            if len(part) == 1:
                shape = "linear"                          # (a bank of one: a row either way)
            elif len({s_[0] for s_ in spans}) == 1:
                shape, axis = "linear", 1                 # one p-range: a row along q
            elif len({s_[1] for s_ in spans}) == 1:
                shape, axis = "linear", 0
            elif shape == "keep":
                lo = [min(f_[i] for f_ in foot) for i in (0, 1)]
                hi = [max(f_[i] for f_ in foot) for i in (0, 1)]
                fill = len(foot) / float((hi[0] - lo[0] + 1) * (hi[1] - lo[1] + 1))
                shape = "cluster" if fill < BANK_FILLED else "square" if hi[0] - lo[0] == hi[1] - lo[1] else "rect"
            else:
                shape = "cluster"                         # (linear asked of a bank that's no row: it grows any way)
        return {"members": part, "foot": foot, "faces": {self._face(cells_of(a)) for a in part},
                "kinds": {_kind_of(a) for a in part}, "shape": shape, "axis": axis}

    def fits(self, kind, cells):
        p, q = self.pq
        mine = {(int(c[p]), int(c[q])) for c in cells}
        face = self._face(cells)
        if self.regions.get(kind):                        # a bank with a place (size=): anywhere in it, in its plane
            best = None
            for r in self.regions[kind]:
                if mine <= r["cells"] and face == r["face"]:
                    mid = np.mean([list(f_) for f_ in r["cells"]], axis=0)
                    d_ = min(abs(m[0] - mid[0]) + abs(m[1] - mid[1]) for m in mine)
                    best = (0, d_) if best is None or d_ < best[1] else best
            return best
        best = None
        for b in self.banks:
            if (self.cfg["split"] == "type" and kind not in b["kinds"]) or face not in b["faces"] or mine & b["foot"]:
                continue
            max_ = _bank_sub(self.cfg, kind).get("max")
            if max_ is not None and len(b["members"]) >= max_:
                continue
            if not any((u + du, v + dv) in b["foot"] for u, v in mine for du, dv in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                continue                                  # beside the bank's own, across the flame axis
            lo = [min(f_[i] for f_ in b["foot"]) for i in (0, 1)]
            hi = [max(f_[i] for f_ in b["foot"]) for i in (0, 1)]
            if b["shape"] == "linear":
                o = None if b["axis"] is None else 1 - b["axis"]
                if o is not None and not all(lo[o] <= m[o] <= hi[o] for m in mine):
                    continue                              # a row keeps its width
                rank = 0
            elif b["shape"] in ("rect", "square"):
                inside = all(lo[i] <= m[i] <= hi[i] for m in mine for i in (0, 1))
                nlo = [min([lo[i]] + [m[i] for m in mine]) for i in (0, 1)]
                nhi = [max([hi[i]] + [m[i] for m in mine]) for i in (0, 1)]
                dims = [nhi[i] - nlo[i] + 1 for i in (0, 1)]
                rank = 0 if inside else 1 + (abs(dims[0] - dims[1]) if b["shape"] == "square" else 0)
            else:
                rank = 0
            mid = np.mean([list(f_) for f_ in b["foot"]], axis=0)
            dist = min(abs(m[0] - mid[0]) + abs(m[1] - mid[1]) for m in mine)
            if best is None or (rank, dist) < best:
                best = (rank, dist)
        return best


def _bank_axes(site, ax):
    """(W, H): the grid axes across a flame axis, W the horizontal way (the ship's width, or its length for side
    thrusters) and H up (the width for up and down thrusters)."""
    pq = [i for i in range(3) if i != ax]

    def name(i):
        v = [0, 0, 0]
        v[i] = 1
        return site.ship(np.array(v))
    up = next((i for i in pq if name(i) in ("up", "down")), None)
    if up is not None:
        return next(i for i in pq if i != up), up
    w = next((i for i in pq if name(i) in ("forward", "back")), pq[0])
    return w, next(i for i in pq if i != w)


def _bank_layout(site, dname, cfg, changes):
    """--bank ...:size=: each sized bank's place across the flame axis, on each side of the centreline (the bank's own
    grown to the size toward grow=, or beside= another's place), in its nozzle plane; its own thrusters outside it
    taken out to be placed in it again (their template kept, site.bank_templates). {kind: [region]}."""
    pushing = _pushing(site, dname)
    if not pushing or not any("size" in v for v in cfg["types"].values()) and "size" not in cfg:
        return {}
    a0 = pushing[0]
    fv = np.rint(blueprint.block_basis(a0["fwd"], a0["up"]) @ np.array(armorfit.DIRS["Forward"], float)).astype(int)
    ax = int(np.argmax(np.abs(fv)))
    sgn = int(fv[ax])
    banks = _Banks(pushing, ax, sgn, dict(cfg, split="type")).banks
    pq = [i for i in range(3) if i != ax]
    W, H = _bank_axes(site, ax)

    def side_of(foot):
        j = pq.index(site.axis) if site.axis in pq else None
        if j is None:
            return 0
        v = float(np.mean([f_[j] for f_ in foot])) - site.plane
        return 0 if abs(v) < 0.25 else (1 if v > 0 else -1)

    def way(name, side):
        """(index into pq, sign) of a grow or beside direction."""
        if name in ("out", "in"):
            if site.axis not in pq or not side:
                return None
            return pq.index(site.axis), side if name == "out" else -side
        for j, i in enumerate(pq):
            v = [0, 0, 0]
            v[i] = 1
            n = site.ship(np.array(v))
            if n in ("up", "down") and name in ("up", "down"):
                return j, (1 if n == name else -1)
        return None
    regions, placed = {}, []
    order = sorted(banks, key=lambda b: "beside" in _bank_sub(cfg, next(iter(b["kinds"]))))
    for b in order:
        kind = next(iter(b["kinds"]))
        sub = _bank_sub(cfg, kind)
        if "size" not in sub:
            continue
        want = [sub["size"][0] if pq[j] == W else sub["size"][1] for j in (0, 1)]
        side = side_of(b["foot"])
        lo = [min(f_[j] for f_ in b["foot"]) for j in (0, 1)]
        hi = [max(f_[j] for f_ in b["foot"]) for j in (0, 1)]
        if "beside" in sub:
            pk, pdir = sub["beside"]
            partner = min((r for r in placed if r["kind"] == pk and r["side"] == side), default=None,
                          key=lambda r: min(abs(f_[0] - g_[0]) + abs(f_[1] - g_[1]) for f_ in r["cells"] for g_ in b["foot"]))
            w_ = way(pdir, side)
            if partner is None or w_ is None:
                site.notes.append("thruster banks (--bank %s.%s:beside=...): no %s bank's place on its side to stand "
                                  "beside; left as it stands" % (dname, kind.lower(), pk.lower()))
                continue
            j, sg = w_
            plo = [min(f_[k] for f_ in partner["cells"]) for k in (0, 1)]
            phi = [max(f_[k] for f_ in partner["cells"]) for k in (0, 1)]
            lo, hi = list(plo), list(phi)
            if sg > 0:
                lo[j], hi[j] = phi[j] + 1, phi[j] + want[j]
            else:
                lo[j], hi[j] = plo[j] - want[j], plo[j] - 1
            k = 1 - j
            mid = (plo[k] + phi[k]) / 2.0
            lo[k] = int(np.floor(mid - (want[k] - 1) / 2.0 + 1e-9))
            hi[k] = lo[k] + want[k] - 1
        else:
            w_ = way(sub.get("grow", "out"), side)
            for j in (0, 1):
                extra = want[j] - (hi[j] - lo[j] + 1)
                if extra <= 0:
                    continue
                if w_ is not None and w_[0] == j:
                    if w_[1] > 0:
                        hi[j] += extra
                    else:
                        lo[j] -= extra
                else:
                    lo[j] -= extra // 2
                    hi[j] += extra - extra // 2
        cells = {(u, v) for u in range(lo[0], hi[0] + 1) for v in range(lo[1], hi[1] + 1)}
        face = collections.Counter(b["faces"]).most_common(1)[0][0] if len(b["faces"]) == 1 else max(
            b["faces"], key=lambda f_: f_ * sgn)
        r = {"kind": kind, "side": side, "cells": cells, "face": face, "members": b["members"]}
        placed.append(r)
        regions.setdefault(kind, []).append(r)
    moved = []
    for r in placed:                                      # its own outside its place: taken out, placed in it again
        for a in r["members"]:
            foot = {(int(c[pq[0]]), int(c[pq[1]])) for c in cells_of(a)}
            if not foot <= r["cells"]:
                moved.append(a)
    if moved:
        site.bank_templates = getattr(site, "bank_templates", {})
        site.bank_vacated = getattr(site, "bank_vacated", set())
        for a in moved:
            site.bank_templates.setdefault((dname, _kind_of(a)), dict(a))
            site.bank_vacated |= set(cells_of(a)) | flame_cells(a)
            site.remove(a, changes)
        site.flame = set()
        for a in site.anchors:
            if a["grid"] == site.gi and a["key"].startswith("Thrust/"):
                site.flame |= flame_cells(a)
        site.notes.append("thruster banks (--bank %s): %d thrusters taken out of their place to stand in their bank's "
                          "(%s)" % (dname, len(moved), ", ".join(sorted({_kind_of(a).lower() for a in moved}))))
    return regions


def _bank_cover(site, dname, changes, fair_it=True):
    """--bank DIR:cover: armour cubes (the hull's own, as _plug) in the open cells beside the banks' thrusters across
    the flame axis, and beside their flames up to the outer nozzle plane: the banks set into the hull as the design's
    own are (the owner, 2026-11-20: "grow the hull if needed to keep the thrusters protected similarly to the OFSV
    III's original configuration"). Where nothing holds one, the hull's plating behind it (against the flame) is made a
    cube first: the hull grown there. Then those cubes and the pieces beside them are faired (fair.refit_cells: the
    hull's own shapes, sloping where the hull's surface smoothed does, every face toward a thruster solid), unless
    cover=cubes. (cubes added, plating made cubes, pieces faired)."""
    regions = (getattr(site, "bank_regions", {}) or {}).get(dname) or {}
    pushing = _pushing(site, dname)
    if not pushing:
        return 0, 0, 0
    a0 = pushing[0]
    fv = np.rint(blueprint.block_basis(a0["fwd"], a0["up"]) @ np.array(armorfit.DIRS["Forward"], float)).astype(int)
    ax = int(np.argmax(np.abs(fv)))
    sgn = int(fv[ax])
    pq = [i for i in range(3) if i != ax]
    if regions:                                           # (the banks with a place; else every thruster this way)
        inr = [a for a in pushing if any({(int(c[pq[0]]), int(c[pq[1]])) for c in cells_of(a)} <= r["cells"]
                                         for rs in regions.values() for r in rs)]
    else:
        inr = pushing
    if not inr:
        return 0, 0, 0
    flames = set().union(*(flame_cells(a) for a in pushing))
    face = (max if sgn > 0 else min)(int(c[ax]) for a in inr for c in cells_of(a))
    body = {tuple(c) for a in inr for c in cells_of(a)}
    body |= {c for a in inr for c in flame_cells(a) if (c[ax] - face) * sgn <= 0}
    steps = []
    for i in pq:
        for s_ in (1, -1):
            d = [0, 0, 0]
            d[i] = s_
            steps.append(tuple(d))
    want = sorted({(c[0] + d[0], c[1] + d[1], c[2] + d[2]) for c in body for d in steps}
                  - body - flames, key=lambda c: tuple(c))
    want = [c for c in want if site.free_out(c)]
    skin = [a for a in site.anchors if a["grid"] == site.gi and a.get("stage") == "skin" and len(cells_of(a)) == 1
            and lib_family(a) in ("light armour", "heavy armour")]
    if not want or not skin:
        return 0, 0, 0
    size = "Small" if str(site.design["grids"][site.gi].get("size") or "Large").startswith("Small") else "Large"
    sk = np.array([cells_of(a)[0] for a in skin], float)
    from .. import blockfaces

    def held(c):                                          # a neighbour's mounted face meets the cube's (verify.loose)
        for d in NEIGH:
            a = site.occ.get((c[0] + d[0], c[1] + d[1], c[2] + d[2]))
            if a is None:
                continue
            if len(cells_of(a)) > 1:
                return True
            loc = tuple(int(v) for v in np.rint(blueprint.block_basis(a["fwd"], a["up"]).T @ -np.array(d, float)))
            if blockfaces.coverage(a["key"]).get(loc, 0.0) > 0:
                return True
        return False
    def cube(c):
        src = skin[int(np.argmin(np.abs(sk - np.array(c, float)).sum(axis=1)))]
        key = "CubeBlock/" + FULL_CUBE[(lib_family(src), size)]
        xml = blockstyle._swap_xml(src["xml"], key) if src["key"] != key else src["xml"]
        site.add(_block(dict(src, key=key, xml=xml), key, c, "Forward", "Up", site, stage="skin"), changes)
    added, left, grew = 0, list(want), 0
    made = []                                             # (the cells it made cubes: placed, or grown behind)
    for _ in range(len(want) + 4):
        if not left:
            break
        ready = [c for c in left if held(c)]              # held by a block (a cube placed first may hold the next)
        if ready:
            for c in ready:                               # each a cube of the hull's nearest armour, painted as it is
                cube(c)
                made.append(c)
                added += 1
            left = [c for c in left if c not in ready]
            continue
        grown = 0                                         # none held: the hull's plating behind one (against the
        for c in left:                                    # flame) made a cube to hold it: the hull grown there
            bk = tuple(int(c[i] - fv[i]) for i in range(3))
            a = site.occ.get(bk)
            if (a is not None and a.get("stage") == "skin" and len(cells_of(a)) == 1 and a["key"].startswith("CubeBlock/")
                    and lib_family(a) in ("light armour", "heavy armour") and a["key"].split("/")[1] not in FULL_CUBE.values()):
                site.remove(a, changes)                   # (every one in the pass: the banks' sides alike)
                cube(bk)
                made.append(bk)
                grown += 1
        grew += grown
        if not grown:
            break
    faired = 0
    if made and fair_it:                                  # the shroud faired into the hull's own shapes (fair.py)
        from .. import fair as fair_mod
        from .furnish import _model
        ch = fair_mod.refit_cells(_model(site).main, made)
        for c, (s_, f_, u_) in ch.items():
            a = site.occ.get(c)
            if a is None or not a["key"].startswith("CubeBlock/"):
                continue
            e = ET.fromstring(a["xml"])
            e.find("SubtypeName").text = s_
            bo = e.find("BlockOrientation")
            if bo is None:
                bo = ET.SubElement(e, "BlockOrientation")
            bo.set("Forward", f_)
            bo.set("Up", u_)
            a.update(key="CubeBlock/" + s_, fwd=f_, up=u_, xml=ET.tostring(e, encoding="unicode"))
            faired += 1
    return added, grew, faired


THRUST_KINDS = {"ion": "Ion", "hydrogen": "Hydrogen", "atmospheric": "Atmospheric"}
FALLBACK_THRUST = {"Ion": "SmallThrust", "Hydrogen": "SmallHydrogenThrust", "Atmospheric": "SmallAtmosphericThrust"}


def _thrust(site, dname, want, now, symmetric, auto, t, changes, kinds=None, count=False):
    """Thrusters pushing dname until want: an acceleration (count False), or a count of kinds[0] thrusters (count
    True: a pin). kinds: the types to add, tried in order (--thrust-fill); None: the direction's dominant type (the
    design's own; --auto ion swaps hydrogen for its other type). None, or why the target can't be met."""
    pushing = _pushing(site, dname)
    if kinds is None:
        if not pushing:
            return ("no thrusters push %s to copy (--thrust-fill %s=TYPE adds a type; a new kind of thruster is the "
                    "systems stage's choice below fidelity 0.5)" % (dname, dname))
        kind = collections.Counter(_kind_of(a) for a in pushing).most_common(1)[0][0]
        if "ion" in auto and kind == "Hydrogen":
            non_h2 = [a for a in pushing if _kind_of(a) != "Hydrogen"]
            if not non_h2:
                return "no non-hydrogen thrusters push %s to copy" % dname
            kind = _kind_of(non_h2[0])
        kinds = [kind]
    why = None
    cfg = bank_knob(auto, dname)
    if cfg is not None and cfg["mirror"] is not None:    # (a bank's own mirroring over the request's)
        symmetric = cfg["mirror"]
    if cfg is not None and dname not in (getattr(site, "bank_regions", None) or {}):
        site.bank_regions = getattr(site, "bank_regions", None) or {}
        n0 = len(changes)
        site.bank_regions[dname] = _bank_layout(site, dname, cfg, changes)
        if len(changes) != n0:                            # (thrusters moved: measured again)
            now = systems.measure(site.design, site.anchors)
            site.mass = now["mass"]
    for i, kind in enumerate(kinds):
        if i:                                              # the next type fills what the last couldn't
            now = systems.measure(site.design, site.anchors)
            site.mass = now["mass"]
        why = _thrust_kind(site, dname, kind, want, now, symmetric, t, changes, count, cfg)
        if why is None:
            return None
    return why


def _thrust_template(site, dname, kind):
    """(template anchor, bank) for a thruster of kind pushing dname: the direction's own of that type, else one of
    that type pushing elsewhere turned to push dname, else the game's small one of that type (painted as a thruster
    of the design's); the bank is the direction's thrusters of that type, else all the direction's. (None, why)."""
    pushing = _pushing(site, dname)
    same = [a for a in pushing if _kind_of(a) == kind]
    kept = (getattr(site, "bank_templates", None) or {}).get((dname, kind))
    if not same and kept is not None:                     # (a bank taken out to be placed in its place: --bank)
        return kept, []
    if same:
        key = collections.Counter(a["key"] for a in same).most_common(1)[0][0]
        return next(a for a in same if a["key"] == key), same
    thrusters = [a for a in site.anchors if a["grid"] == site.gi and a["key"].startswith("Thrust/")]
    if not thrusters:
        return None, "the design has no thruster to copy (a new kind is the systems stage's choice below fidelity 0.5)"
    v = next(np.array(n) for n in NEIGH if site.ship(np.array(n)) == dname)
    fwd = VEC2DIR[tuple(int(x) for x in -v)]
    of_kind = [a for a in thrusters if _kind_of(a) == kind]
    if of_kind:
        key = collections.Counter(a["key"] for a in of_kind).most_common(1)[0][0]
        src = next(a for a in of_kind if a["key"] == key)
    else:
        size = site.design["grids"][site.gi].get("size") or "Large"
        key = "Thrust/%sBlock%s" % ("Small" if str(size).startswith("Small") else "Large", FALLBACK_THRUST[kind])
        if key not in defs():
            return None, "no %s thruster is known to the catalogue (%s)" % (kind.lower(), key)
        src = thrusters[0]
    up = src["up"] if not np.dot(armorfit.DIRS[src["up"]], armorfit.DIRS[fwd]) else next(
        u for u in armorfit.DIRS if not np.dot(armorfit.DIRS[u], armorfit.DIRS[fwd]))
    xml = src["xml"] if src["key"] == key else blockstyle._swap_xml(src["xml"], key)
    return dict(src, key=key, fwd=fwd, up=up, xml=xml), pushing


def _thrust_kind(site, dname, kind, want_v, now, symmetric, t, changes, count, cfg=None):
    base, siblings = _thrust_template(site, dname, kind)
    if base is None:
        return siblings
    tmpl = _styled(site, base)
    key = base["key"]
    if tmpl is None:
        return "the thrusters pushing %s (%s) need %s, which the DLC filter excludes, and come in no allowed style" % (
            dname, key.split("/")[1], ", ".join(blockstyle.dlcs_of(key)))
    key = tmpl["key"]
    want_accel = want_v
    nets = None
    if kind == "Hydrogen":
        nets = lambda a: a["key"].startswith("OxygenGenerator/") or (
            a["key"].startswith("OxygenTank/") and "Hydrogen" in (defs().get(a["key"], {}).get("stats", {}).get("StoredGasId") or a["key"]))
        if not routing.Networks(site).members(nets):
            return "the thrusters pushing %s are hydrogen, and the design has no hydrogen network to join" % dname
    sib = np.array([c for a in siblings for c in cells_of(a)] or [[0.0, 0.0, 0.0]], float)
    occ = np.array(list(site.occ), float)
    lo, hi = occ.min(0), occ.max(0)
    # a bank's nozzle plane: where its thrusters' flame faces lie (the III branch's place_thrusters, generalised:
    # a new thruster continues a bank, its nozzle face in the bank's plane and in one of its rows)
    fv = np.rint(blueprint.block_basis(tmpl["fwd"], tmpl["up"]) @ np.array(armorfit.DIRS["Forward"], float)).astype(int)
    ax = int(np.argmax(np.abs(fv)))
    sgn = int(fv[ax])

    def face(cells):
        return max(c[ax] for c in cells) if sgn > 0 else min(c[ax] for c in cells)
    banks = [(face(cells_of(a)), cells_of(a)) for a in siblings]
    # the bank's row: the axis its thrusters keep (the III's side bank: one height, strung along the length). A new
    # thruster is in the row when it keeps it too; a bank of one, or one that keeps no axis, takes either
    spans = [[(min(c[i_] for c in bc), max(c[i_] for c in bc)) for i_ in range(3)] for _, bc in banks]
    kept = [i_ for i_ in range(3) if i_ != ax and len(spans) > 1 and len({s_[i_] for s_ in spans}) == 1]
    _bank_memo = [None, None]

    def bank_now():
        """The bank as it stands: the design's thrusters and the ones this build added facing the same way (the
        row continues from the last one placed, not from where it started: the owner, 2026-10-03)."""
        if _bank_memo[0] != len(changes):
            more = [x for kind_, x in changes if kind_ == "add" and x["key"] == key and x["fwd"] == tmpl["fwd"]]
            cells_ = [c for a in list(siblings) + more for c in cells_of(a)] or [[0.0, 0.0, 0.0]]
            _bank_memo[0], _bank_memo[1] = len(changes), np.array(cells_, float)
        return _bank_memo[1]

    def in_line(cells):
        f = face(cells)
        axes = kept or [i_ for i_ in range(3) if i_ != ax]
        for bf, bc in banks:
            if bf != f:
                continue
            ok = [min(c[i_] for c in bc) <= min(c[i_] for c in cells) and max(c[i_] for c in cells) <= max(c[i_] for c in bc)
                  for i_ in axes]
            if (all(ok) if kept else any(ok)):
                return True                               # the same row: it keeps what the bank's thrusters keep
        return False
    # wall slots: from the swap tier, a thruster may take the place of single-cell hull plating (removed first,
    # as a conveyor duct takes it), so a bank grows along the hull wall rather than standing on it
    room_air = set().union(*site.room_sets) if site.room_sets else set()
    near_air = room_air | set(site.walk or ())
    swap = t != "keep"

    def plating(c):
        a = site.occ.get(c)
        # any single-cell armour of the hull: a deep thruster's back cells sit in the wall behind the plating (its
        # nozzle faces open space: the flame check), and the room check keeps the air sealed
        return (swap and a is not None and c in site.original and a.get("stage") == "skin" and len(cells_of(a)) == 1
                and lib_family(a) in ("light armour", "heavy armour"))

    regions_on = bool(cfg is not None and ((getattr(site, "bank_regions", None) or {}).get(dname) or {}).get(kind))
    vacated = getattr(site, "bank_vacated", set()) if regions_on else set()

    def flame_of(cells):
        cs_ = set(cells)
        return [n for c in cells for k2 in range(1, FLAME + 1)
                for n in [(c[0] + fv[0] * k2, c[1] + fv[1] * k2, c[2] + fv[2] * k2)] if n not in cs_]

    def displace(cells):
        out_ = [site.occ[c] for c in cells if plating(c)]
        if regions_on:                                    # (a bank's place: the hull's plating in its flames goes)
            out_ += [site.occ[n] for n in flame_of(cells) if plating(n) and site.occ[n] not in out_]
        return out_

    def fits(k, mn, fwd, up):
        cells = cells_of({"key": k, "min": list(mn), "fwd": fwd, "up": up})
        if not all(site.free_out(c) or plating(c) or (c in vacated and c not in site.occ) for c in cells):
            return None
        R = blueprint.block_basis(fwd, up)
        front = tuple(int(x) for x in np.rint(R @ np.array(armorfit.DIRS["Forward"], float)))
        back = tuple(-x for x in front)
        cs = set(cells)
        slot = any(plating(c) for c in cells)
        if slot:
            # in the wall: its nozzle never meets a room's air or the walk, and a kept block holds it
            # (the nozzle end's cells: a deep thruster's back may stand against a room, as the III's bank backs onto
            # its machinery; the air check after placing it, air_kept, keeps every room sealed either way)
            tip = max(int(np.dot(c, front)) for c in cells)
            if any((c[0] + d[0], c[1] + d[1], c[2] + d[2]) in near_air for c in cells if int(np.dot(c, front)) == tip
                   for d in NEIGH if (c[0] + d[0], c[1] + d[1], c[2] + d[2]) not in cs):
                return None
            if not any(n in site.original and n not in cs and not plating(n)
                       for c in cells for n in ((c[0] + d[0], c[1] + d[1], c[2] + d[2]) for d in NEIGH)):
                return None
        elif not any((c[0] + back[0], c[1] + back[1], c[2] + back[2]) in site.original for c in cells
                     if (c[0] + back[0], c[1] + back[1], c[2] + back[2]) not in cs):
            return None
        for c in cells:
            for k2 in range(1, FLAME + 1):
                n = (c[0] + front[0] * k2, c[1] + front[1] * k2, c[2] + front[2] * k2)
                if n not in cs and (n in site.occ or n in site.others or site.inside(n)):
                    if regions_on and (plating(n) or (n in vacated and n not in site.occ)):
                        continue                          # (a bank's place: its flames through plating, or freed)
                    return None
        return cells

    def score(cells):
        p = np.array(cells, float)
        dist = np.min(np.linalg.norm(bank_now()[:, None, :] - p[None, :, :], axis=2))
        stick = np.maximum(p.max(0) - hi, 0).sum() + np.maximum(lo - p.min(0), 0).sum()
        return (0 if in_line(cells) else LINE) + dist + 2.0 * stick

    slots = {c for c in site.original if plating(c)}       # before anything takes them
    air0 = []
    from ..analyze import air as _air
    from .furnish import _model as _fm
    _a0 = _air.analyse(_fm(site))
    air_before = (frozenset(c for r in _a0["rooms"] for c in r),
                  sorted((len(r), bool(sl)) for r, sl in zip(_a0["rooms"], _a0["sealed"])))

    def air_kept(blocks, done):
        """A placement that took hull blocks away (a thruster's wall slot, its feed's ducts) keeps the air as it was:
        the same room cells, each room sealed as before (a thruster's faces aren't all airtight: the III branch's
        nozzle_sealed, checked on the whole ship)."""
        if not any(kind_ == "remove" and x.get("stage") == "skin" for kind_, x in done):
            return True
        from ..analyze import air as air_mod
        from .furnish import _model

        def state():
            a = air_mod.analyse(_model(site))
            return (frozenset(c for r in a["rooms"] for c in r),
                    sorted((len(r), bool(sl)) for r, sl in zip(a["rooms"], a["sealed"])))
        if not air0:
            air0.append(air_before)
        now_ = state()
        if trace.on(2):
            trace.t(2, "thrust", "  [thrust %s] air check: room cells %d -> %d, rooms %s -> %s" % (
                dname, len(air0[0][0]), len(now_[0]), air0[0][1], now_[1]))
        return now_ == air0[0]

    def bank(cells):
        """Continuing a bank: in one of its rows (in_line), at most a cell's gap from it (BANK_GAP), not sticking out
        of the hull's bounds; with no bank pushing this way, in the hull's wall."""
        p = np.array(cells, float)
        stick = np.maximum(p.max(0) - hi, 0).sum() + np.maximum(lo - p.min(0), 0).sum()
        if not siblings:
            return stick == 0 and any(c in slots for c in cells)
        if kept:                                           # a true row: anywhere along it, close first (score),
            return stick == 0 and in_line(cells)           # spaced out where the cells beside the bank are taken
        return (stick == 0 and in_line(cells)
                and float(np.min(np.abs(bank_now()[:, None, :] - p[None, :, :]).sum(axis=2))) <= BANK_GAP)

    def candidates():
        return _shell(site) | {c for c in site.original if plating(c)}

    if regions_on:                                         # (a bank's place: the cells its moved thrusters freed too)
        cand0 = candidates

        def candidates():
            return cand0() | {c for c in vacated if c not in site.occ}

    if cfg is not None:                                    # --bank: growth by bank, beside a bank's own, its shape kept
        _bmemo = [None, None]
        row_score = score

        def score(cells):                                  # a bank's place first; then the row rule's, warned
            r_ = banks_now().fits(kind, cells)
            return r_[0] * 10 + r_[1] if r_ is not None else RULE_WEIGHT + row_score(cells)

        def bank(cells):                                   # (once placed, judged against the banks without it)
            p = np.array(cells, float)
            stick = np.maximum(p.max(0) - hi, 0).sum() + np.maximum(lo - p.min(0), 0).sum()
            cs_ = {tuple(int(v) for v in c) for c in cells}
            if any({tuple(int(v) for v in c) for c in cells_of(a)} == cs_ for a in _pushing(site, dname)):
                return stick == 0 and _Banks([a for a in _pushing(site, dname) if {
                    tuple(int(v) for v in c) for c in cells_of(a)} != cs_], ax, sgn, cfg,
                    (getattr(site, "bank_regions", None) or {}).get(dname)).fits(kind, cells) is not None
            return stick == 0 and banks_now().fits(kind, cells) is not None

        regions_ = (getattr(site, "bank_regions", None) or {}).get(dname) or {}

        def banks_now():                                   # (with the banks' places, when sized)
            if _bmemo[0] != len(changes):
                _bmemo[0], _bmemo[1] = len(changes), _Banks(_pushing(site, dname), ax, sgn, cfg, regions_)
            return _bmemo[1]
        if symmetric and cfg.get("odd", "down") != "single":
            fits_all = fits

            def fits(k, mn, fwd, up):                      # a mirrored bank: no single on the centreline off a bank
                cells_ = fits_all(k, mn, fwd, up)
                if cells_ is not None and {site.mirror_cell(c) for c in cells_} == set(cells_) and not bank(cells_):
                    return None
                return cells_

    # any roll about the flame axis (a 1-cell thruster's roll doesn't show; a bigger one's fits the slot)
    facings = [(tmpl["fwd"], u) for u in armorfit.DIRS if not np.dot(armorfit.DIRS[u], armorfit.DIRS[tmpl["fwd"]])]
    facings.sort(key=lambda fu: fu[1] != tmpl["up"])

    if trace.on(2):                # why each in-line slot beside the bank is refused
        seen_ = set()
        for _, bc in banks:
            for c in bc:
                for d in NEIGH:
                    n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                    if d[ax] or n in seen_ or n in site.occ and site.occ[n]["key"].startswith("Thrust/"):
                        continue
                    seen_.add(n)
                    a_ = site.occ.get(n)
                    state = ("free outside" if site.free_out(n) else "plating" if plating(n) else
                             "inside" if a_ is None and site.inside(n) else
                             "%s (%s)" % (a_["key"].split("/")[1], a_.get("stage")) if a_ else "other")
                    why_ = "fits" if any(fits(key, n, f_, u_) for f_, u_ in facings) else "refused"
                    if why_ == "refused" and plating(n):
                        fl = [(n[0] + fv[0] * k_, n[1] + fv[1] * k_, n[2] + fv[2] * k_) for k_ in range(1, FLAME + 1)]
                        bad = [x for x in fl if x in site.occ or x in site.others or site.inside(x)]
                        air_ = [x for x in ((n[0] + d_[0], n[1] + d_[1], n[2] + d_[2]) for d_ in NEIGH) if x in near_air]
                        why_ += " (flames hit %s; beside room/walk %s)" % (
                            [(x, site.occ[x]["key"].split("/")[1] if x in site.occ else "inside/other") for x in bad], air_)
                    trace.t(2, "thrust", "  [thrust %s] %s: %s -> %s" % (dname, n, state, why_))

    force = float(defs()[key]["stats"]["ForceMagnitude"])
    off = [0]
    mark0 = len(changes)
    if count:                                              # a pin: so many thrusters of this type
        start, step, value_of = float(now["thrusters.%s.%s" % (dname, kind.lower())]), 1.0, lambda v, m: v
    else:
        start, step, value_of = now["thrust." + dname], force, lambda v, m: v / max(m, 1)
    added, have, mass, why = _grow(site, tmpl, fits, candidates, score, nets, t, step,
                                   float(defs()[key].get("mass") or 0), start, want_accel,
                                   symmetric, changes, value_of=value_of,
                                   twin_counts=lambda pair: site.ship(-np.array(armorfit.DIRS[pair[2]])) == dname,
                                   preferred=bank, off=off, displace=displace, facings=facings,
                                   accept=air_kept, prefer_first=cfg is not None)                   # feeds by the conveyor policy
    if cfg is not None and symmetric and why is None and value_of(have, mass) < want_accel * (1 - TOLERANCE) and \
            abs(value_of(have + step, mass + float(defs()[key].get("mass") or 0)) - want_accel) < abs(
                value_of(have, mass) - want_accel):         # a mirrored bank short by one (a single would land closer)
        me_ = float(defs()[key].get("mass") or 0)
        if cfg.get("odd") == "up":                          # a pair more
            a2, have, mass, why = _grow(site, tmpl, fits, candidates, score, nets, t, step, me_, have,
                                        value_of(have + 2 * step, mass + 2 * me_), symmetric, changes,
                                        value_of=value_of, twin_counts=lambda pair: site.ship(
                                            -np.array(armorfit.DIRS[pair[2]])) == dname,
                                        preferred=bank, off=off, displace=displace, facings=facings,
                                        accept=air_kept, prefer_first=True)
            added += a2
        elif cfg.get("odd", "down") == "down":
            spot = None
            for mn in candidates():                          # where a single would go: a new bank on the centreline
                for f_, u_ in facings:
                    c_ = fits_all(key, mn, f_, u_)
                    if c_ is not None and {site.mirror_cell(c) for c in c_} == set(c_):
                        if spot is None or score(c_) < spot[0]:
                            spot = (score(c_), c_)
            site.warnings.append({"what": "%s thrusters pushing %s" % (key.split("/")[1], dname), "text": (
                "%s thrusters pushing %s: %.4g of %.4g, the nearest mirrored step (the banks mirror: pairs only); one "
                "more would land closer. To allow it: --bank %s:odd=up (a pair more, over the target) or "
                "--bank %s:odd=single (one on the centreline%s)" % (
                    key.split("/")[1], dname, value_of(have, mass), want_accel, dname, dname,
                    ", a new bank at %s" % (sorted(spot[1]),) if spot else ": no place for one")),
                "fixes": [fix("Round up: a mirrored pair more (over the target)", {"bank": dname + ":odd=up"},
                              "--bank %s:odd=up" % dname, True)] + (
                    [fix("A new bank of one on the centreline at %s" % (sorted(spot[1]),),
                         {"bank": dname + ":odd=single"}, "--bank %s:odd=single" % dname)] if spot else []),
                "note": None})
    if trace.on(2):
        trace.t(2, "thrust", "  [thrust %s] %s: started %.4g, want %.4g; now %.4g (mass %.4g); why %s" % (
            dname, key, start, want_accel, value_of(have, mass), mass, why))
        for kind_, x in changes[mark0:]:
            if kind_ == "add" and x["key"] == key:
                cs_ = cells_of(x)
                p_ = np.array(cs_, float)
                trace.t(2, "thrust", "  [thrust %s] placed %s up %s: in line %s, from the bank %.1f" % (
                    dname, cs_, x["up"], in_line(cs_), float(np.min(np.abs(sib[:, None, :] - p_[None, :, :]).sum(axis=2)))))
    site.mass = mass
    site.warn_off(off[0], added, "%s thrusters pushing %s" % (key.split("/")[1], dname),
                  ("beside a bank's own (--bank: in its nozzle plane, keeping its shape), flames clear" if cfg is not None
                   else "in the row of a bank of the design's own (its nozzle in the bank's plane, keeping the bank's "
                   "line), in the hull's wall or on it, flames clear"),
                  (["another bank shape or size (--bank %s:shape=rect|cluster, :max=N)" % dname] if cfg is not None
                   else []) +
                  ["a longer stretch gives the banks more wall (--stretch AT:CELLS:moulded, :fit tries longer)",
                   "a lower target (--target accel.%s=..., or --keep without accel)" % dname,
                   "--auto asymmetric (single thrusters rather than mirrored pairs)",
                   "place them by hand (manual placement, phase 7)"],
                  fixes=[fit_fix(), asym_fix() if symmetric else None] + (
                      [] if swap else [fix("Let thrusters take hull plating's place in the wall (placement fidelity "
                                           "0.9: the swap tier)", {"stages": {"placement": 0.9}},
                                           "--stage placement=0.9", True)]))
    if why == HOPELESS:
        return "%s thrusters can't: %s; another type of thruster might" % (key.split("/")[1], why)
    if why:
        return "%s outside the hull for %s%s thrusters after adding %d: %.2f of %.2f %s" % (
            why, "mirrored " if symmetric else "", key.split("/")[1], added, value_of(have, mass), want_accel,
            "thrusters" if count else "m/s²") + (
            " (hydrogen thrusters join the hydrogen network: through the hull only from the swap tier)"
            if kind == "Hydrogen" and t == "keep" else "")
    return None


def _stat(key, name):
    return float((defs().get(key) or {}).get("stats", {}).get(name) or 0)


def _is_h2(a):
    return a["key"].startswith("OxygenTank/") and "Hydrogen" in (
        (defs().get(a["key"]) or {}).get("stats", {}).get("StoredGasId") or a["key"])


def _h2_source(a):
    return a["key"].startswith("OxygenGenerator/") or _is_h2(a)


def lib_family(a):
    from ..analyze.model import lib
    return lib().get(a["key"], {}).get("family")


# target -> what counts toward it, what one block adds, where copies go, which network they join
KINDS = {
    "cargo": dict(test=lambda a: a["key"].startswith("CargoContainer/") and systems.inventory_volumes().get(a["key"].split("/", 1)[1]),
                  value=lambda k: systems.inventory_volumes()[k.split("/", 1)[1]], place="inside", join="main", unit="m³"),
    "power": dict(test=lambda a: a["key"].split("/")[0] in ("Reactor", "HydrogenEngine"),
                  value=lambda k: _stat(k, "MaxPowerOutput"), place="inside",
                  join=lambda k: "hydrogen" if k.startswith("HydrogenEngine/") else "main", unit="MW"),
    "storage": dict(test=lambda a: a["key"].startswith("BatteryBlock/"), value=lambda k: _stat(k, "MaxStoredPower"),
                    place="inside", join=None, unit="MWh"),
    "h2": dict(test=_is_h2, value=lambda k: _stat(k, "Capacity"), place="inside", join="hydrogen", unit="L"),
    "o2": dict(test=lambda a: a["key"].startswith("OxygenTank/") and not _is_h2(a), value=lambda k: _stat(k, "Capacity"),
               place="inside", join="main", unit="L"),
    "refineries": dict(test=lambda a: a["key"].startswith("Refinery/"), value=lambda k: 1, place="inside", join="main", unit=""),
    "assemblers": dict(test=lambda a: a["key"].startswith("Assembler/") and "Food" not in a["key"], value=lambda k: 1,
                       place="inside", join="main", unit=""),
    # the farm plots' irrigation system: machinery (conveyor-fed, nothing to work by hand), so in the hull's dead space
    # or a machinery room; the design's own when it has one, else the game's (fallback)
    "irrigation": dict(test=lambda a: a["key"].startswith("OxygenGenerator/") and "Irrigation" in a["key"],
                       value=lambda k: 1, place="inside", join="main", unit="", fallback="OxygenGenerator/IrrigationSystem",
                       near=("farms",), floor=True),     # floor: may take a stretch's floor filler (under a farm plot)
    "turrets": dict(test=lambda a: lib_family(a) in ("turrets",), value=lambda k: 1, place="mount", join="main", unit=""),
    "weapons": dict(test=lambda a: lib_family(a) in ("fixed guns", "launchers"), value=lambda k: 1, place="fire",
                    join="main", unit=""),
}


def _joins(site, how, key):
    """The predicate naming the network an addition joins: 'main' is the network with the most cargo (named by a
    container on it), 'hydrogen' the one with hydrogen tanks or generators."""
    how = how(key) if callable(how) else how
    if how is None:
        return None
    if how == "hydrogen":
        return _h2_source
    net = routing.Networks(site)
    boxes = [a for a in site.anchors if a["grid"] == site.gi and a["key"].startswith("CargoContainer/") and id(a) in net.of]
    counts = collections.Counter(net.of[id(a)] for a in boxes)
    if not counts:
        return lambda a: False
    box = next(a for a in boxes if net.of[id(a)] == counts.most_common(1)[0][0])
    return lambda a, box=box: a is box


def _mount_side(site, a):
    """The template's local side it's mounted by: the one whose neighbours are most occupied."""
    R = blueprint.block_basis(a["fwd"], a["up"])
    cells = set(cells_of(a))
    best = None
    for name, v in armorfit.DIRS.items():
        g = tuple(int(x) for x in np.rint(R @ np.array(v, float)))
        n = sum(1 for c in cells if (c[0] + g[0], c[1] + g[1], c[2] + g[2]) in site.original
                and (c[0] + g[0], c[1] + g[1], c[2] + g[2]) not in cells)
        if best is None or n > best[0]:
            best = (n, name)
    return best[1]


def _add_kind(site, target, want, now, symmetric, t, changes):
    """A kind's blocks added toward its target (_add_kind_); a moved machine's kind in full (no tolerance)."""
    site.tol_now = 0 if target in getattr(site, "moved", {}) else TOLERANCE
    try:
        return _add_kind_(site, target, want, now, symmetric, t, changes)
    finally:
        site.tol_now = TOLERANCE


def _add_kind_(site, target, want, now, symmetric, t, changes):
    k = KINDS[target]
    have_blocks = [a for a in site.anchors if a["grid"] == site.gi and k["test"](a)]
    if site.moved.get(target):                            # a moved machine: that block again
        key = site.moved[target][0]
        same = next((a for a in have_blocks if a["key"] == key), None)
        like = have_blocks[0] if have_blocks else next((a for a in site.anchors if a["grid"] == site.gi), None)
        tmpl = same if same is not None else furnish._template(site, key, like)
    elif not have_blocks and k.get("fallback"):
        # none to copy: the game's block, painted as the design's machinery (else its first block)
        like = next((a for a in site.anchors if a["grid"] == site.gi and lib_family(a) in
                     ("refineries", "assemblers", "oxygen", "gas generators", "batteries", "reactors")), None)
        like = like or next((a for a in site.anchors if a["grid"] == site.gi), None)
        tmpl = _styled(site, furnish._template(site, k["fallback"], like))
        key = k["fallback"]
    elif not have_blocks:
        return "the design has no %s to copy (a new kind of block is the systems stage's choice below fidelity 0.5)" % target
    else:
        key = collections.Counter(a["key"] for a in have_blocks).most_common(1)[0][0]
        tmpl = _styled(site, next(a for a in have_blocks if a["key"] == key))
    if tmpl is None:
        return "the design's %s (%s) need %s, which the DLC filter excludes, and come in no allowed style" % (
            target, key.split("/")[1], ", ".join(blockstyle.dlcs_of(key)))
    key = tmpl["key"]
    joins = _joins(site, k["join"], key) if routing.ports_of(tmpl) else None
    near = np.array([c for a in have_blocks for c in cells_of(a)], float)
    occ = np.array(list(site.occ), float)
    lo, hi = occ.min(0), occ.max(0)
    if not len(near):
        # none of its own to stand near (a fallback block): what it serves (k "near": the irrigation, the farm
        # plots it waters), else the hull's middle
        fams = k.get("near") or ()
        near = np.array([c for a in site.anchors if a["grid"] == site.gi and lib_family(a) in fams
                         and site.inside(tuple(cells_of(a)[0])) for c in cells_of(a)], float).reshape(-1, 3)
        if not len(near) and k.get("floor"):
            # none yet: the floor of their zone's room at the walk's edge, where a plot will stand on it (the farm)
            from . import furnish as fm
            zone = fm.ZONE.get(target)
            grown = fm.grown_compartments(site.design)
            sides_ = [v for v in NEIGH if not np.dot(v, site.u)]
            def wall_at(n):                               # the ship's own armour or wall beside it (not stairs)
                b_ = site.occ.get(n)
                return n in site.original and b_ is not None and lib_family(b_) in (
                    "light armour", "heavy armour", "armour panels", "walls and pillars")
            near = np.array([c for c, g in grown.items() if g.get("zone") == zone and c in (site.walk or ())
                             and any(wall_at((c[0] + v[0], c[1] + v[1], c[2] + v[2])) for v in sides_)],
                            float).reshape(-1, 3)
        if not len(near):
            near = ((lo + hi) / 2.0).reshape(1, 3)
    side = _mount_side(site, tmpl) if k["place"] in ("mount", "fire") else None

    def local(fwd, up, name):
        R = blueprint.block_basis(fwd, up)
        return tuple(int(x) for x in np.rint(R @ np.array(armorfit.DIRS[name], float)))

    rules = site.ctx.get("rules")
    ruled = rules is not None and rules.ruled(key)
    quota = _quota(site) if ruled else None
    seen, pen_of, refused = [len(changes)], {}, collections.Counter()

    def counted():
        """Additions since the last look count toward the access rule's count (a rolled-back try doesn't)."""
        seen[0] = min(seen[0], len(changes))
        for kind, x in changes[seen[0]:]:
            if kind == "add" and x["key"] == key:
                quota.took(key, x["grid"], exposure.exposure(site, cells_of(x)))
        seen[0] = len(changes)

    def ruled_fit(kk, cells):
        """The placement rules (stages/exposure.py): None when a requirement refuses the cells, else the cells."""
        if not ruled or cells is None:
            return cells
        counted()
        fail, pen = exposure.judge(rules, quota, kk, site.gi, exposure.exposure(site, cells))
        if fail:
            refused[fail] += 1
            return None
        pen_of[tuple(cells)] = pen
        return cells

    def fits(kk, mn, fwd, up):
        cells = ruled_fit(kk, fits_shape(kk, mn, fwd, up))
        if cells is not None and up_fam:
            from . import upgrades as up_mod                # the cells in front of its upgrade ports kept free
            fronts_ = [tuple(int(c[i]) + int(d[i]) for i in range(3)) for c, d in up_mod._ports_of(kk, fwd, up, mn)]
            cs_ = set(cells)
            ports_blocked[tuple(cells)] = sum(1 for f_ in fronts_ if f_ not in cs_ and (
                f_ in site.occ or f_ in site.others or not (site.inside(f_) or f_ in host)))
        return cells

    def in_fill(c):                                       # a stretch's floor filler a floor kind may take
        a_ = site.occ.get(c)
        return bool(k.get("floor")) and a_ is not None and routing._filler(site, c, a_)

    def fits_shape(kk, mn, fwd, up):
        cells = cells_of({"key": kk, "min": list(mn), "fwd": fwd, "up": up})
        if k["place"] == "inside":
            if all(site.dead(c) or in_fill(c) for c in cells):
                return cells
            if not walls_ok or not any(c in host for c in cells):
                return None
            # against a host room's walls: on its floor, beside a block, off doorways (the walk check decides the rest)
            cs = set(cells)
            for c in cells:
                if not (site.dead(c) or (c in host and c not in site.occ and c not in site.others
                                         and c not in site.flame and c not in fronts)):
                    return None
            if any((c[0] - upv[0], c[1] - upv[1], c[2] - upv[2]) not in cs
                   and (c[0] - upv[0], c[1] - upv[1], c[2] - upv[2]) not in site.occ for c in cells):
                return None                                 # every cell rests on something (no machinery hung in air)
            if not any((c[0] + v[0], c[1] + v[1], c[2] + v[2]) in site.original for c in cells for v in sides_
                       if (c[0] + v[0], c[1] + v[1], c[2] + v[2]) not in cs):
                return None
            return cells
        if not all(site.free_out(c) for c in cells):
            return None
        cs = set(cells)
        m = local(fwd, up, side)
        if not any((c[0] + m[0], c[1] + m[1], c[2] + m[2]) in site.original for c in cells
                   if (c[0] + m[0], c[1] + m[1], c[2] + m[2]) not in cs):
            return None
        if k["place"] == "mount":                               # a turret turns: a ring of clear cells around it
            for c in cells:
                for d in NEIGH:
                    if d == m:
                        continue
                    n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                    if n not in cs and (n in site.occ or n in site.others):
                        return None
        else:                                                   # a fixed gun fires ahead: its line clear
            front = local(fwd, up, "Forward")
            for c in cells:
                for k2 in range(1, 2 * FLAME + 1):
                    n = (c[0] + front[0] * k2, c[1] + front[1] * k2, c[2] + front[2] * k2)
                    if n not in cs and (n in site.occ or n in site.others or site.inside(n)):
                        return None
        return cells

    def score(cells):
        p = np.array(cells, float)
        dist = float(np.min(np.linalg.norm(near[:, None, :] - p[None, :, :], axis=2)))
        stick = np.maximum(p.max(0) - hi, 0).sum() + np.maximum(lo - p.min(0), 0).sum()
        roomy = ROOM_WEIGHT if any(c in host0 for c in cells) else 0
        roomy += PORT_WEIGHT * ports_blocked.get(tuple(cells), 0)
        if target in PRODUCTION_KINDS and prod_cells and all(c in prod_cells for c in cells):
            roomy = -2 * ROOM_WEIGHT                      # the production room: before any dead space
        return RULE_WEIGHT * pen_of.get(tuple(cells), 0) + roomy + dist + 2.0 * stick

    def candidates():
        if k["place"] == "inside":
            out = [tuple(int(v) for v in x + site.lo) for x in np.argwhere(site.volume)
                   if site.dead(tuple(int(v) for v in x + site.lo))]
            out += [c for c in getattr(site, "fill", ()) if in_fill(c)]     # (a floor kind: the floor filler)
            if walls_ok:
                out += [c for c in host if c not in site.occ]          # on the walk or beside it
            return out
        return _shell(site)

    # machinery in rooms (machinery_mode): host rooms' cells, the walk as it was, the walk check on every place in one
    mode = machinery_mode(site.ctx.get("auto")) if k["place"] == "inside" else "dead"
    host0 = _host_cells(site) if mode != "dead" and site.walk else {}
    from . import upgrades as up_mod_
    up_fam = any(up_mod_.FAMILIES[f](tmpl["key"]) for f in up_mod_.knob(site.ctx.get("auto")))
    ports_blocked = {}
    prod_cells = {tuple(c) for c, comp in furnish.grown_compartments(site.design).items()
                  if comp.get("zone") == PRODUCTION_ZONE} if target in PRODUCTION_KINDS else set()
    host = dict(host0)
    walls_ok = mode in ("walls", "both") and bool(host)
    fronts = _door_fronts(site) if host else set()
    upv = tuple(int(x) for x in site.u)
    sides_ = [v for v in NEIGH if np.dot(v, upv) == 0]
    base = []

    def walk_now():
        return set(site.walk or ())

    def walk_kept(blocks, done):
        if not any(c in host0 for b in blocks for c in cells_of(b)):
            return True
        if not base:
            from . import furnish as fm
            snap = site.snapshot()
            for b in blocks:
                site.remove(b, [])
            site.air_read = None
            base.append(fm._walk_state(site))
            base.append(_air_rooms(site))
            site.restore(snap)
        lost, newly = _walk_lost(site, base[0])
        if not lost and not newly:                        # and every room still stands (none filled to nothing)
            from ..analyze import air as air_mod
            from .furnish import _model
            if len(air_mod.analyse(_model(site))["rooms"]) < base[1]:
                lost = {"a room filled"}
        if trace.on(2):
            trace.t(2, "rooms", "  [rooms %s] at %s: lost %s, newly blocked %s" % (target, [cells_of(b_) for b_ in blocks],
                                                                     sorted(lost)[:6], sorted(newly)[:6]))
        return not lost and not newly

    facings = None
    if k["place"] == "inside" and key.split("/")[0] in restyle_turn_free():
        facings = [(f, u) for f, u, turn in _upright_turns(tmpl)]
    def preferred(cells):
        if pen_of.get(tuple(cells), 0):
            return False                                  # a placement rule's preference given up
        if k["place"] == "inside":
            if prod_cells and all(c in prod_cells for c in cells):
                return True                               # the production room: its machines' own place
            if any(c in host0 for c in cells):
                in_room[0] += 1                           # off its preferred place: in a room
                return False
            return True
        p = np.array(cells, float)
        return (np.maximum(p.max(0) - hi, 0).sum() + np.maximum(lo - p.min(0), 0).sum()) == 0

    off, in_room = [0], [0]
    value_each, mass_each = k["value"](key), float(defs()[key].get("mass") or 0)
    accept = walk_kept if host else None
    def displace(cells):                                  # the floor filler a floor kind takes: removed first
        return list({id(site.occ[c]): site.occ[c] for c in cells if in_fill(c)}.values())
    added, have, mass, why = _grow(site, tmpl, fits, candidates, score, joins, t, value_each, mass_each,
                                   now[target], want, symmetric, changes, facings=facings, preferred=preferred,
                                   off=off, accept=accept, displace=displace if k.get("floor") else None)
    site.mass = mass
    # hidden: a closet behind a false wall in a host room, then the dead space it makes is filled
    closets = 0
    while why in ("no more room", NO_PLACE_KEPT) and mode in ("hidden", "both") and host and closets < MAX_CLOSETS:
        if not base:
            from . import furnish as fm
            site.air_read = None
            base.append(fm._walk_state(site))
            base.append(_air_rooms(site))
        need = max(1, int(np.ceil(max(want - have, 0) / max(value_each, 1e-9)))) * len(cells_of(tmpl))
        if symmetric:
            need = max(1, -(-need // 2))
        made = _closet(site, host, need, symmetric, changes, base[0],
                       lambda cl: any(fits(key, c, f_, u_) for c in cl for f_, u_ in (facings or [(tmpl["fwd"], tmpl["up"])])))
        if made is None:
            break
        closets += 1
        closet, walls_made = made
        for c in closet | {tuple(w["min"]) for w in walls_made}:
            host.pop(c, None)
        base[0] = (base[0][0] - closet - {tuple(w["min"]) for w in walls_made}, base[0][1])
        site.mass = mass + sum(float((defs().get(w["key"]) or {}).get("mass") or 0) for w in walls_made)
        more, have, mass, why = _grow(site, tmpl, fits, candidates, score, joins, t, value_each, mass_each,
                                      have, want, symmetric, changes, facings=facings, preferred=preferred,
                                      off=off, accept=accept)
        added += more
        site.mass = mass
        site.notes.append("a false wall in the %s: a closet of %d cells for %s (%d wall blocks)" % (
            ", ".join(sorted({host0[c] for c in closet if c in host0})), len(closet), key.split("/")[1], len(walls_made)))
    if in_room[0] and off[0]:
        others = [m for m in MACHINE_MODES if m != mode]
        site.warn_off(off[0], added, "%s (%s)" % (target, key.split("/")[1]),
                      "in the hull's dead space; with none left they stand in a host room (%s): %s" % (
                          "/".join(machine_hosts(site.ctx.get("auto"))), {"walls": "against its walls", "hidden": "behind a false wall",
                                                    "both": "against its walls, else behind a false wall"}[mode]),
                      ["--machinery-rooms %s" % m for m in others] +
                      ["other host rooms (--machinery-hosts engineering,cargo,hall ...)"] +
                      ["a lower target (--target %s=..., or --keep without it)" % target,
                       "place them by hand (manual placement, phase 7)"],
                      fixes=[machinery_fix(m) for m in others])
        off[0] = 0
    site.warn_off(off[0], added, "%s (%s)" % (target, key.split("/")[1]),
                  "within the placement rules learned for it" + (
                      "" if k["place"] == "inside" else ", inside the hull's bounds"),
                  (["more dead space: a longer stretch (--stretch AT:CELLS:moulded) or a grown compartment (--grow)"]
                   if k["place"] == "inside" else ["a longer stretch (--stretch AT:CELLS:moulded, :fit tries longer)"]) +
                  (["relax its placement rules (--access / --visibility LAYER:NAME=RULE)"] if ruled else []) +
                  ["a lower target (--target %s=..., or --keep without it)" % target,
                   "place them by hand (manual placement, phase 7)"],
                  fixes=[fit_fix(recommended=k["place"] != "inside") if k["place"] != "inside" else None,
                         asym_fix() if symmetric else None],
                  note=("a stretch copies structure, not dead space: more room for it needs a bay that grows (not "
                        "built yet)" if k["place"] == "inside" else None))
    if ruled:
        counted()
    if why:
        where = "in the hull's dead space" if k["place"] == "inside" else "on the hull"
        return "%s %s for %s%s after adding %d: %.1f of %.1f %s%s" % (
            why, where, "mirrored " if symmetric else "", key.split("/")[1], added, have, want, k["unit"],
            "".join("; %d places refused because %s" % (n, exposure.why(f, key, rules, site.gi))
                    for f, n in refused.items()))
    return None


def _referenced(site):
    """Entity ids a toolbar, timer or event controller names directly: such a block isn't removed."""
    import re
    out = set()
    for a in site.anchors:
        out.update(re.findall(r"<BlockEntityId>(\d+)</BlockEntityId>", a["xml"]))
    return out


MACHINE_MODES = ("dead", "walls", "hidden", "both")
MACHINE_HOSTS = ("engineering", "production", "cargo", "refinery", "workshop", "hangar", "storage")
def _air_shell(site, gone_cells, changes, outside=False):
    """Where blocks taken out held air in (the III's refineries lie against the keel, among thrusters and slopes air
    passes; an inset bed in a cabin's wall): their space keeps a shell of armour wherever it meets anything but an
    airtight block or more of their space; the rest is dead space. outside: blocks on the hull's outside (sun blocks
    relocated): only a cell that meets a room's air is shelled, the rest is open space again. Returns the cubes
    placed."""
    from ..analyze.model import lib as lib_
    from . import furnish as fm_
    cube = next((a for a in site.anchors if a["grid"] == site.gi and a["key"].endswith("/LargeBlockArmorBlock")),
                None) or next((a for a in site.anchors if a["grid"] == site.gi and lib_family(a) == "light armour"), None)
    gone_set = set(gone_cells)

    def tight(n):
        b = site.occ.get(n)
        return n in gone_set or (b is not None and (lib_().get(b["key"], {}).get("airtight") is True))
    patched = 0
    room_air = set().union(*site.room_sets) if outside and site.room_sets else set()
    for c in gone_cells:
        if c in site.occ or cube is None:
            continue
        if outside and not any((c[0] + v[0], c[1] + v[1], c[2] + v[2]) in room_air for v in NEIGH):
            v_ = np.array(c) - site.lo                    # (open space again: the hull's volume let go of it)
            if all(0 <= v_[k] < site.volume.shape[k] for k in range(3)):
                site.volume[tuple(v_)] = False
            continue
        if any(not tight((c[0] + v[0], c[1] + v[1], c[2] + v[2])) for v in NEIGH):
            near_ = [site.occ.get((c[0] + v[0], c[1] + v[1], c[2] + v[2])) for v in NEIGH]
            like = next((b for b in near_ if b is not None and lib_family(b) in ("light armour", "heavy armour")), cube)
            arm = fm_._place(fm_._template(site, cube["key"], like), cube["key"], c, "Forward", "Up", site, fresh_id=True)
            arm["stage"] = "skin"
            site.add(arm, changes)
            patched += 1
    return patched


PRODUCTION_KINDS = ("refineries", "assemblers")    # the machines a production zone takes first
PORT_WEIGHT = RULE_WEIGHT // 4     # an upgrade port a placement blocks, with an upgrades knob set (stages/upgrades.py)
PRODUCTION_ZONE = "production"
ROOM_WEIGHT = 2 * RULE_WEIGHT      # machinery in a room ranks behind any place in dead space
NO_PLACE_KEPT = "no more room that keeps the walk and the air as they were"
MAX_CLOSETS = 3                    # false-walled closets one target may build


def machinery_mode(auto=()):
    """Machinery with no dead space left (--machinery-rooms, "machinery:<mode>" in auto): dead (dead space only),
    walls (against a host room's walls, off the walk), hidden (behind a false wall in a host room: a closet), both
    (walls first, then hidden). Default both (the owner, 2026-10-02: both, as a knob); every piece placed in a room
    warns, with the other modes as fixes."""
    for x in auto or ():
        if x.startswith("machinery:") and x.split(":", 1)[1] in MACHINE_MODES:
            return x.split(":", 1)[1]
    return "both"


def machine_hosts(auto=()):
    """The room labels machinery may stand in (--machinery-hosts, "machinery-hosts:<a>+<b>" in auto): MACHINE_HOSTS
    by default; a label matches a room whose label holds it (cargo: cargo hold)."""
    for x in auto or ():
        if x.startswith("machinery-hosts:"):
            return tuple(h for h in x.split(":", 1)[1].split("+") if h)
    return MACHINE_HOSTS


def _host_cells(site):
    """{cell: label} of the rooms machinery may stand in (machine_hosts: engineering, production, cargo ...)."""
    out = {}
    hosts = machine_hosts(site.ctx.get("auto"))
    for cells, lab in zip(site.room_sets, site.room_labels):
        if any(h in (lab or "") for h in hosts):
            for c in cells:
                out[c] = lab
    for c, comp in furnish.grown_compartments(site.design).items():     # a zone added for it (Add zone: production ...)
        if any(h in (comp.get("zone") or "") for h in hosts):
            out[tuple(c)] = comp["zone"]
    return out


def _door_fronts(site):
    from .furnish import DOORS
    out = set()
    for a in site.anchors:
        if a["grid"] == site.gi and a["key"].split("/")[0] in DOORS:
            for c in cells_of(a):
                for v in NEIGH:
                    out.add((c[0] + v[0], c[1] + v[1], c[2] + v[2]))
    return out


def _wall_template(site):
    """The block a false wall is built of: the design's most-used light armour cube (painted as it is), else the game's."""
    cubes = collections.Counter(a["key"] for a in site.anchors if a["grid"] == site.gi
                                and a["key"].split("/")[-1] in FULL_CUBE.values())
    if cubes:
        key = cubes.most_common(1)[0][0]
        return next(a for a in site.anchors if a["key"] == key and a["grid"] == site.gi)
    armour = next((a for a in site.anchors if a["grid"] == site.gi and lib_family(a) in ("light armour", "heavy armour")), None)
    if armour is None:
        return None
    size = "Small" if str(site.design["grids"][site.gi].get("size") or "Large").startswith("Small") else "Large"
    key = "CubeBlock/" + FULL_CUBE[("light armour", size)]
    return dict(armour, key=key, xml=blockstyle._swap_xml(armour["xml"], key))


def _air_rooms(site):
    from ..analyze import air as air_mod
    from .furnish import _model
    return len(air_mod.analyse(_model(site))["rooms"])


def _walk_lost(site, base):
    """Walk cells a change cut off (not walkable now and not taken by a block) and blocks it made unusable."""
    from . import furnish as fm
    site.air_read = None                         # the rooms changed: the air is read again
    now_walk, now_blocked = fm._walk_state(site)
    lost = {c for c in base[0] if c not in now_walk and c not in site.occ}
    return lost, now_blocked - base[1]


def _closet(site, host, need, symmetric, changes, base, fits_dead):
    """A false wall in a host room (the docstring of machinery_mode, hidden): a run of floor cells along the room's
    wall is walled in, a cell out, full height; the run's air becomes dead space. Sized to need cells (mirrored when
    symmetric); kept only if the walk keeps every cell and block it reached, and a block fits behind it
    (fits_dead(cells) -> whether one fits there). (closet cells, wall blocks) or None."""
    tmpl = _wall_template(site)
    if tmpl is None:
        return None
    up = tuple(int(x) for x in site.u)
    sides = [v for v in NEIGH if np.dot(v, up) == 0]
    fronts = _door_fronts(site)

    def add(c, v, j=1):
        return (c[0] + v[0] * j, c[1] + v[1] * j, c[2] + v[2] * j)

    def column(c):
        out, x = [], c
        while x in host and x not in site.occ and x not in site.others:
            out.append(x)
            x = add(x, up)
        return out
    runs = []
    for v in sides:                                       # v: from the run toward the room's wall
        inward = tuple(-x for x in v)
        along = next(u for u in sides if np.dot(u, v) == 0)
        ok = {c for c in host if c not in site.occ and c not in fronts
              and add(c, v) in site.original and add(c, v) in site.occ
              and add(c, inward) in host and add(c, inward) not in site.occ and add(c, inward) not in fronts
              and add(c, tuple(-x for x in up)) in site.occ}
        seen = set()
        for c in sorted(ok):
            if c in seen:
                continue
            run = [c]
            seen.add(c)
            for sgn in (1, -1):
                x = add(c, along, sgn)
                while x in ok and x not in seen:
                    run.append(x)
                    seen.add(x)
                    x = add(x, along, sgn)
            runs.append((v, inward, along, sorted(run, key=lambda x: np.dot(x, along))))
    per_floor = max(1, min(len(column(r[3][0])) for r in runs) if runs else 1)
    want_len = max(1, -(-need // per_floor))
    # the shortest run that holds the need, else the longest
    runs.sort(key=lambda r: (len(r[3]) < want_len, abs(len(r[3]) - want_len)))
    for v, inward, along, run in runs[:12]:
        part = run[:want_len]
        groups = [part]
        if symmetric:
            m = [site.mirror_cell(c) for c in part]
            if set(m) & set(part):
                continue
            groups.append(m)
        state, mark = site.snapshot(), len(changes)
        rooms0, walk0 = set(site.rooms), set(site.walk or ())
        closet, walls, good = set(), [], True
        for g in groups:
            for c in g:
                cells = column(c)
                if not cells or any(x in fronts for x in cells):
                    good = False
                    break
                closet.update(cells)
                # the wall: the column a cell inward, as tall as the closet, and the run's ends closed
                ends = [add(c, inward)]
                for sgn in (1, -1):
                    e = add(c, along, sgn)
                    if e not in g and e in host and e not in site.occ:
                        ends.append(e)
                for e in ends:
                    for j in range(len(cells)):
                        w = add(e, up, j)
                        if w in site.occ or w in site.others or w in closet:
                            continue
                        if w not in host:
                            break
                        walls.append(w)
            if not good:
                break
        walls = [w for w in dict.fromkeys(walls) if w not in closet]
        if not good or not walls:
            site.restore(state)
            del changes[mark:]
            continue
        made = []
        for w in walls:
            a = _block(tmpl, tmpl["key"], w, "Forward", "Up", site, stage="placement")
            a["closet"] = True
            site.add(a, changes)
            made.append(a)
        site.rooms = rooms0 - closet - set(walls)
        site.walk = walk0 - closet - set(walls)
        lost, newly = _walk_lost(site, base)
        if lost - closet or newly or not fits_dead(closet):
            site.restore(state)
            del changes[mark:]
            site.rooms, site.walk = rooms0, walk0
            site.air_read = None
            continue
        return closet, made
    return None


def _has_bay(site):
    """Whether a bay stretch would gain dead space: a slice of the hull holding machinery in enclosed dead space."""
    from .. import stretch as stretch_mod
    from ..analyze import frame
    from .furnish import _model
    m = _model(site)
    try:
        return bool(stretch_mod.candidates(m, frame.analyse(m), purpose="bay"))
    except Exception:                                      # noqa: BLE001 - an unanalysable shape offers no bay
        return False


def _air_state(site):
    """The main grid's air as placed: (room cells, each room's size and whether it's sealed)."""
    from ..analyze import air as air_mod
    from .furnish import _model
    a = air_mod.analyse(_model(site))
    return (frozenset(c for r in a["rooms"] for c in r),
            sorted((len(r), bool(sl)) for r, sl in zip(a["rooms"], a["sealed"])))


FULL_CUBE = {("light armour", "Large"): "LargeBlockArmorBlock", ("heavy armour", "Large"): "LargeHeavyBlockArmorBlock",
             ("light armour", "Small"): "SmallBlockArmorBlock", ("heavy armour", "Small"): "SmallHeavyBlockArmorBlock"}


def _plug(site, cells, changes):
    """Armour cubes in cells a removal emptied (a thruster out of the hull's wall): each the full cube of the armour
    beside it, painted as it is. The plugs' mass."""
    size = "Small" if str(site.design["grids"][site.gi].get("size") or "Large").startswith("Small") else "Large"
    mass = 0.0
    for c in cells:
        nb = [site.occ.get((c[0] + d[0], c[1] + d[1], c[2] + d[2])) for d in NEIGH]
        src = next((x for x in nb if x is not None and x.get("stage") == "skin"
                    and lib_family(x) in ("light armour", "heavy armour")), None)
        if src is None:
            continue
        key = "CubeBlock/" + FULL_CUBE[(lib_family(src), size)]
        xml = blockstyle._swap_xml(src["xml"], key) if src["key"] != key else src["xml"]
        a = _block(dict(src, key=key, xml=xml), key, c, "Forward", "Up", site, stage="skin")
        site.add(a, changes)
        mass += float((defs().get(key) or {}).get("mass") or 0)
    return mass


def _remove(site, blocks, value_of_block, have, want, symmetric, changes, value_of=lambda v, m: v, plug=False):
    """Remove blocks (a mirrored pair, or one on the mirror plane, when symmetric) until the value is closest to
    want: each step removes the group that lands closest, the one farthest from its siblings breaking ties.
    Never a block a toolbar names directly, and never one whose removal cuts others off their conveyor network.
    plug: a removal that opens the air (a thruster out of the hull's wall) is plugged with armour (_plug), and one
    that still does isn't made."""
    if not blocks:
        return 0, value_of(have, site.mass)
    refs = _referenced(site)
    air0 = _air_state(site) if plug else None
    centre = np.array([c for a in blocks for c in cells_of(a)], float).mean(0)
    mass = site.mass
    removed = 0
    left = [a for a in blocks if not a.get("manual")]      # never a hand-placed block (build mode)
    blocked = False                    # a closer step existed, but its blocks couldn't go
    while True:
        now_v = value_of(have, mass)
        if now_v <= want * (1 + TOLERANCE):
            break
        blocked = False
        groups, seen = [], set()
        for a in left:
            if id(a) in seen:
                continue
            twin = None
            no_twin = False
            if symmetric:
                mc = {site.mirror_cell(c) for c in cells_of(a)}
                if mc != set(cells_of(a)):
                    twin = next((b for b in left if b is not a and set(cells_of(b)) == mc), None)
                    no_twin = twin is None
            group = [a] + ([twin] if twin else [])
            seen.update(id(b) for b in group)
            step_v = sum(value_of_block(b) for b in (group if not no_twin else [a, a]))
            step_m = sum(float((defs().get(b["key"]) or {}).get("mass") or 0) for b in (group if not no_twin else [a, a]))
            nxt = value_of(have - step_v, mass - step_m)
            if abs(nxt - want) >= abs(now_v - want):
                continue
            if no_twin or any(ET.fromstring(b["xml"]).findtext("EntityId") in refs for b in group):
                blocked = True
                continue
            far = np.linalg.norm(np.array(cells_of(a), float).mean(0) - centre)
            groups.append((abs(nxt - want), -far, group, step_v, step_m))
        groups.sort(key=lambda g: (g[0], g[1]))
        done = False
        for _, _, group, step_v, step_m in groups:
            before = routing.Networks(site)
            state, mark = site.snapshot(), len(changes)
            for b in group:
                site.remove(b, changes)
            after = routing.Networks(site)
            by_net = collections.defaultdict(set)
            for x in before.blocks:
                if all(x is not g for g in group):
                    by_net[before.of[id(x)]].add(id(x))
            if any(len({after.of.get(i) for i in members}) > 1 for members in by_net.values()):
                site.restore(state)                       # it would cut others off their network
                del changes[mark:]
                blocked = True
                continue
            plugged = 0.0
            if plug and _air_state(site) != air0:         # the hole opens the air: armour in it
                plugged = _plug(site, [c for b in group for c in cells_of(b)], changes)
                if _air_state(site) != air0:
                    site.restore(state)
                    del changes[mark:]
                    blocked = True
                    continue
            left = [b for b in left if all(b is not g for g in group)]
            have -= step_v
            mass -= step_m - plugged
            removed += len(group)
            done = True
            break
        if not done:
            break
    site.mass = mass
    site.removal_blocked = blocked
    return removed, value_of(have, mass)


def stretch_side(design):
    """A filled stretch's sidecar (stretch.py _write): {"fill": cells, "rejoin": [[cell, cell] ...]}, else {}."""
    import json
    try:
        p = blueprint.file_of(blueprint.find(design["source"]))
        return json.load(open(os.path.join(os.path.dirname(p), "stretch.json"), encoding="utf-8"))
    except (OSError, ValueError, KeyError, StopIteration):
        return {}


def _rejoin(site, changes, t):
    """The conveyor lines a filled stretch parted (stretch.json "rejoin"): each pair's blocks joined again where they
    aren't one network, by the router as any route is: the fewest pieces, through dead space or the filler (swapped
    for armoured ducts at any tier) or, from the swap tier, other hull plating. (joined, routes, [unjoined])."""
    from .. import trace
    joined, pieces, missed = 0, 0, []
    site.nook_routes = True                               # (a parted line may pass a room's pockets: Site.nooks)
    try:
        return _rejoin_lines(site, changes, t, trace, joined, pieces, missed)
    finally:
        site.nook_routes = False


REPAIR_TRIES = 12                     # blocks of a split-off network a repair route is tried from


def _rejoin_networks(site, changes, t):
    """Once the build stands: each conveyor network with machines (not the main, the largest) that the reshaping or
    this build split off (a parted line's end on it, or a block this build added) joined to the main one, from its
    blocks nearest the main network, as a parted line is (Site.nooks, the ports' one-cell armour). It mends what no
    line names: a line whose end the build replaced (an old refinery that linked the network's halves), a furnished
    piece no route reached when it was placed. Networks the design keeps apart and the build never touched stay
    apart, and so does any the route would merge besides (the owner, 2026-11-20: everything that needs a route has a
    route). (networks joined, conveyor pieces)."""
    if not site.rejoin and not any(op == "add" for op, _ in changes) and not any(a.get("manual") for a in site.anchors):
        return 0, 0
    joined = pieces = 0
    fill0 = set(getattr(site, "fill", ()) or ())
    site.nook_routes = site.dead_air_routes = True
    try:
        tried = set()
        while True:
            net = routing.Networks(site)
            members = collections.defaultdict(list)
            for a in net.blocks:
                members[net.of[id(a)]].append(a)
            if len(members) < 2:
                break
            main = max(members, key=lambda n_: len(members[n_]))
            added = {id(a) for op, a in changes if op == "add"}
            ends = {tuple(int(v) for v in c) for p_ in site.rejoin or [] for c in p_[:2]}

            def machine(a):
                return a["key"].split("/")[0] not in ("Conveyor", "ConveyorConnector", "ConveyorTube")

            def made(n_):                                  # (a network the build set apart on purpose, an airlock's
                if any(a.get("apart") for a in members[n_]):  # own tank: never)
                    return False
                if any(id(a) in added or any(c in ends for c in cells_of(a)) for a in members[n_]):
                    return True
                # a block placed by hand (a manual step's) is joined too, but not a tank and its vent put on a network
                # of their own: an airlock's, as the build's own airlock tank
                kinds = {a["key"].split("/")[0] for a in members[n_] if machine(a)}
                return any(a.get("manual") for a in members[n_]) and not (
                    {"OxygenTank", "AirVent"} <= kinds <= {"OxygenTank", "AirVent", "OxygenGenerator"})
            cands = [n_ for n_ in members if n_ != main and n_ not in tried and any(machine(a) for a in members[n_])
                     and made(n_)]
            if not cands:
                break
            n_ = max(cands, key=lambda x: len(members[x]))
            tried.add(n_)
            m_cells = np.array([c for a in members[main] for c in cells_of(a)], float)
            m0 = members[main][0]

            def dist(a):
                return float(np.min(np.abs(m_cells - np.array(cells_of(a)[0], float)).sum(axis=1)))
            before = len(members)
            for a in sorted(members[n_], key=dist)[:REPAIR_TRIES]:
                site.fill = fill0 | _port_walls(site, a) | (_buried(site, a) if a.get("manual") else set())
                r = site.connect(a, lambda x, m0=m0: x is m0, t)
                site.fill = fill0
                if not r:
                    continue
                state, mark = site.snapshot(), len(changes)
                site.apply_route(r, changes)
                net2 = routing.Networks(site)
                mine = net2.of.get(id(m0))
                extra = {net.of[i] for i, x in net2.of.items() if x == mine and i in net.of} - {main, n_}
                if len(set(net2.of.values())) < before - 1 and not all(made(x) for x in extra):
                    # (it joined a third network the design keeps apart: left as it was)
                    site.restore(state)
                    del changes[mark:]
                    continue
                joined += 1
                pieces += len(r[0])
                break
    finally:
        site.nook_routes = site.dead_air_routes = False
        site.fill = fill0
    return joined, pieces


BURIED_REACH = 6                      # cells of solid hull a hand-placed block's repair route may cut through


def _buried(site, a, reach=BURIED_REACH):
    """The armour cubes buried in the hull round a hand-placed block's ports (a manual step's container set into
    solid armour, the owner 2026-11-21): one-cell armour inside the hull, within reach cells of a port, off the skin
    and not beside a room's air, so a route through it opens nothing. The repair may route through them as fill."""
    def solid(c):
        w = site.occ.get(c)
        return (w is not None and w is not a and len(cells_of(w)) == 1
                and lib_family(w) in ("light armour", "heavy armour") and site.inside(c))
    out, front = set(), []
    for cell, v, _ in routing.ports_of(a):
        f = (cell[0] + v[0], cell[1] + v[1], cell[2] + v[2])
        if solid(f):
            front.append((f, 0))
    while front:
        c, k = front.pop(0)                                # (nearest first)
        if c in out:
            continue
        if any(not site.inside(n) or n in site.rooms for n in ((c[0] + d[0], c[1] + d[1], c[2] + d[2]) for d in NEIGH)):
            continue                                       # (the skin, or a room's wall: left whole)
        out.add(c)
        if k < reach:
            front.extend(((c[0] + d[0], c[1] + d[1], c[2] + d[2]), k + 1) for d in NEIGH
                         if solid((c[0] + d[0], c[1] + d[1], c[2] + d[2])))
    return out


def _port_walls(site, a):
    """The one-cell armour standing in front of a block's conveyor ports inside the hull (a stretch's wall where its
    cut parted a room, put up where the line ran): a parted line's route may take it, as the floor's filler."""
    out = set()
    for cell, v, _ in routing.ports_of(a):
        f = (cell[0] + v[0], cell[1] + v[1], cell[2] + v[2])
        w = site.occ.get(f)
        if (w is not None and w is not a and len(cells_of(w)) == 1 and lib_family(w) in ("light armour", "heavy armour")
                and site.inside(f)):
            out.add(f)
    return out


def _rejoin_lines(site, changes, t, trace, joined, pieces, missed):
    fill0 = set(getattr(site, "fill", ()) or ())
    for a_cell, b_cell in site.rejoin:
        a, b = site.occ.get(a_cell), site.occ.get(b_cell)
        if a is None or b is None:
            missed.append((a_cell, b_cell, "a block of the line isn't there"))
            continue
        site.fill = fill0 | _port_walls(site, a) | _port_walls(site, b)
        net = routing.Networks(site)
        if net.of.get(id(a)) is not None and net.of.get(id(a)) == net.of.get(id(b)):
            joined += 1
            continue
        r = site.connect(a, lambda x, b=b: x is b, t)
        if r is None:
            r = site.connect(b, lambda x, a=a: x is a, t)
        if r is None:
            missed.append((a_cell, b_cell, "no route"))
            trace.t(1, "rejoin", "line %s - %s: no route", a_cell, b_cell)
            continue
        # a rejoin joins these two networks and no other: networks the design keeps apart on purpose (a sorter's
        # section, an isolated tank) stay apart (the owner, 2026-10-03)
        before = len(set(net.of.values()))
        parted = {net.of.get(id(site.occ[c])) for p_ in site.rejoin for c in p_ if c in site.occ} - {None}
        state, mark = site.snapshot(), len(changes)
        site.apply_route(r, changes)
        net2 = routing.Networks(site)
        mine = net2.of.get(id(a))
        merged = {net.of[i] for i, n_ in net2.of.items() if n_ == mine and i in net.of}
        if len(set(net2.of.values())) < before - 1 and not merged <= parted:
            # (more than these two networks joined: fine where each was parted by the reshaping too)
            site.restore(state)
            del changes[mark:]
            missed.append((a_cell, b_cell, "its route would join a network the design keeps apart"))
            trace.t(1, "rejoin", "line %s - %s: the route would join another network: left apart", a_cell, b_cell)
            continue
        pieces += len(r[0])
        joined += 1
        trace.t(1, "rejoin", "line %s - %s: joined (%d pieces)", a_cell, b_cell, len(r[0]))
    site.fill = fill0
    # a line with no route of its own may be joined all the same, through the lines rejoined after it (both its
    # blocks on one network): that's whole, not a miss
    net = routing.Networks(site)
    still = []
    for a_cell, b_cell, why_ in missed:
        a, b = site.occ.get(a_cell), site.occ.get(b_cell)
        if a is not None and b is not None and net.of.get(id(a)) is not None and net.of.get(id(a)) == net.of.get(id(b)):
            joined += 1
            trace.t(1, "rejoin", "line %s - %s: joined through another line", a_cell, b_cell)
        else:
            still.append((a_cell, b_cell, why_))
    return joined, pieces, still


def adjust(design, placed, ctx, spec, symmetric=True, auto=(), fidelity_of=lambda stage: 1.0):
    from . import airlock
    if (not spec and not stretch_side(design).get("rejoin") and not airlock.pending(design)
            and vent_policy(auto) == (None, 0, None) and not any(x.startswith(("upgrades:", "replace:"))
                                                                 for x in auto or ())):
        return []
    spec = spec or {}
    now = systems.measure(design, [a for blocks in placed.values() for a in blocks])
    want = systems.targets(design, spec)
    site = Site(design, placed, ctx, fidelity_of)
    # machinery a docked craft's growth moved out of its way (reproduce.make_room: "move:KIND=KEY"): that very block
    # placed again, its capacity in full (no tolerance)
    site.moved = {}
    for x in auto or ():
        if x.startswith("move:") and "=" in x:
            k_, _, key_ = x[5:].partition("=")
            site.moved.setdefault(k_, []).append(key_)
    changes = []
    # replaced machines (the owner, 2026-11-18: "the production room replaces the old refineries", swapped to the DLC
    # blocks): "replace:KIND=KEY" takes the design's blocks of the kind out and asks the same capacity back as that
    # block, in full (site.moved), a production zone first (PRODUCTION_ZONE)
    site.replaced = {}
    for x in auto or ():
        if x.startswith("replace:") and "=" in x:
            k_, _, key_ = x[len("replace:"):].partition("=")
            if k_ not in KINDS:
                continue
            old = [a for a in site.anchors if a["grid"] == site.gi and KINDS[k_]["test"](a) and not a.get("manual")]
            if not old:
                continue
            had = sum(KINDS[k_]["value"](a["key"]) for a in old)
            gone_cells = [c for a in old for c in cells_of(a)]
            gone_ids = {id(a) for a in old}
            for a in old:                                  # the lines through it: its conveyor neighbours rejoined
                nbs = []
                for cell, v, _small in routing.ports_of(a):
                    n_ = tuple(int(cell[i] + v[i]) for i in range(3))
                    b_ = site.occ.get(n_)
                    if b_ is None or id(b_) in gone_ids:
                        continue
                    if any(tuple(int(x) for x in c2) == n_ and tuple(int(-x) for x in v2) == tuple(int(x) for x in v)
                           for c2, v2, _s in routing.ports_of(b_)):
                        nbs.append(n_)
                site.rejoin = list(getattr(site, "rejoin", [])) + [(nbs[0], n_) for n_ in nbs[1:]]
            for a in old:
                site.remove(a, changes)
            patched = _air_shell(site, gone_cells, changes)
            site.moved.setdefault(k_, []).insert(0, key_)
            site.replaced[k_] = (len(old), key_)
            now[k_] = max(0, now.get(k_, 0) - had)
            want = dict(want, **{k_: (want.get(k_, (had, had))[0], max(had, want.get(k_, (had, had))[1]))})
            site.notes.append("replaced %d %s (%s) by %s, placed again in full%s" % (
                len(old), k_, ", ".join(sorted({a["key"].split("/")[1] for a in old})), key_.split("/")[1],
                "; %d hull cells they formed armoured" % patched if patched else ""))
    # relocated rooms' pieces (the owner, 2026-11-18, round 8: "allow the old rooms to be loose enough to relocate";
    # "the old beds move up" into the new deck's quarters): "relocate:TARGET" takes the design's pieces of a furnishing
    # target out (never a hand-placed one, one in a cabin or already in its zone's compartment) and asks the same
    # number back, its zone's compartment first (furnish.add's ranking); their space keeps a shell where it held air
    from . import furnish as fm_r
    grown_r = None
    for x in auto or ():
        if not x.startswith("relocate:"):
            continue
        tgt = x[len("relocate:"):]
        if tgt not in fm_r.FAMILIES:
            continue
        if grown_r is None:
            grown_r = fm_r.grown_compartments(design)
        zone_r = fm_r.ZONE.get(tgt)

        def placed_well(a):
            zs = {(grown_r.get(tuple(c)) or {}).get("zone") for c in cells_of(a)}
            return bool(zs & set(fm_r.CABIN_ZONES)) or zone_r in zs
        old = [a for a in site.anchors if a["grid"] == site.gi and fm_r.counts_as(a, tgt) and not a.get("manual")
               and not placed_well(a)]
        if not old:
            continue
        total = sum(1 for a in site.anchors if a["grid"] == site.gi and fm_r.counts_as(a, tgt))
        gone_cells = [c for a in old for c in cells_of(a)]
        for a in old:
            site.remove(a, changes)
        patched = _air_shell(site, gone_cells, changes, outside=tgt in fm_r.SUN)
        now[tgt] = max(0, total - len(old))
        src_, w_ = want.get(tgt, (total, total))
        want = dict(want, **{tgt: (src_, max(w_, total))})
        site.notes.append("relocated %d %s (%s): taken out to be placed again, their zone (%s) first%s" % (
            len(old), tgt, ", ".join(sorted({a["key"].split("/")[1] for a in old})), zone_r,
            "; %d cells where they held air armoured" % patched if patched else ""))
    upgraded = False
    lay = []
    if "refineries" in site.replaced and "assemblers" in site.replaced:
        # the production room laid out as the owner's layout B (stages/production.py): pairs across the aisle
        from . import production
        lay, lay_note = production.layout(site, changes, site.replaced["refineries"][1], site.replaced["assemblers"][1])
        for kind_, a_ in lay:
            now[kind_] = now.get(kind_, 0) + KINDS[kind_]["value"](a_["key"])
        site.notes.append(lay_note)
        if lay:                                            # their modules before the room is furnished: the ports first
            from . import upgrades
            site.notes.extend(upgrades.fit(site, auto, changes))
            upgraded = True
    from . import mess                                     # the mess hall's tables and window desks, before its kit
    mess_note = mess.layout(site, changes, auto)
    if mess_note:
        site.notes.append(mess_note)
    if site.rejoin:                                        # a filled stretch's parted lines, before anything else
        joined, pieces, missed = _rejoin(site, changes, tier(fidelity_of("networks")))
        site.notes.append("rejoined %d of %d conveyor line%s the stretch's filled floor parted (%d conveyor pieces)" % (
            joined, len(site.rejoin), "" if len(site.rejoin) == 1 else "s", pieces))
        site.rejoin_missed = missed                       # (warned at the end, those still apart then)
    if lay:                                                # the production room's machines on the main network (once
        t_ = tier(fidelity_of("networks"))                 # the parted lines are whole: "main" is the ship's)
        alone = []
        for kind_, a_ in lay:
            joins_ = _joins(site, KINDS[kind_]["join"], a_["key"])
            r_ = site.connect(a_, joins_, t_) if joins_ is not None and routing.ports_of(a_) else []
            if r_:
                site.apply_route(r_, changes)
            elif r_ is None:
                alone.append(a_)
        if alone:
            n_lay = len(lay)
            site.unrouted.append((alone, lambda still, n_lay=n_lay: site.warn_off(
                len(still), n_lay, "the production room's machines", "on the main conveyor network",
                ["a longer production room lets each machine meet the next (--stretch AT:CELLS:moulded, :fit tries "
                 "longer)", "routes over the hull's outside (--conveyor-outside allow)", *_swap_knob(site)],
                fixes=[fit_fix(True), fix("Let conveyor routes run over the hull's outside", {"conveyor_outside": "allow"},
                                          "--conveyor-outside allow")],
                note="%s stand%s on a network of %s own" % (
                    ", ".join("%s at %s" % (a_["key"].split("/")[1], tuple(a_["min"])) for a_ in still),
                    "s" if len(still) == 1 else "", "its" if len(still) == 1 else "their"))))
    site.mass = now["mass"]
    symmetric = symmetric and "asymmetric" not in auto and site.mirror_on    # (the design's axis switched off)
    unmet = []
    # sun blocks: solar panels first (wide flat rows), then the farms (narrow, they fit around them)
    # furnishings, then sun blocks (solar first: wide rows), then power and storage, then thrust: sized for the mass
    # everything before it added
    # solar first: its rows (and wings) fill the decks; tried farms first, it left panels short and farms no better
    order = {"solar panels": 0, "oxygen farms": 1, "algae farms": 2}
    # acceleration last: it's thrust over the mass, and every block added before it (reactors, tanks) is mass
    # irrigation before the farm plots: it takes the floor at the farm's edge, and a plot stands on it (a plot first
    # routes its own feed through the floor under it, and the irrigation can't go there)
    late = {"irrigation": -2, "power": 5, "storage": 5, "h2": 5, "o2": 5, "thrusters": 5.5, "accel": 6, "thrust": 6}
    items = sorted(want.items(), key=lambda kv: order.get(kv[0], late.get(kv[0].split(".")[0], -1)))
    # a second pass over acceleration: each direction's thrusters are mass the directions sized before them carry
    items += [kv for kv in items if kv[0].split(".")[0] in ("accel", "thrust")]
    from .. import trace
    import time as _time
    for target, (src, wanted) in items:
        if any(u[0] == target for u in unmet):
            continue                                      # unmet once: the report has it
        fam = target.split(".")[0]
        _t0 = _time.time()
        trace.t(1, "adjust", "target %s: source %.4g, wanted %.4g", target, src, wanted)
        sym = site.mirror_on and symmetry_for(target, symmetric, auto)   # mirroring by kind of addition (SYM_GROUPS)
        if fam in ("accel", "thrust", "thrusters", "power", "storage", "h2", "o2"):
            # measured as the ship stands now: what earlier targets added counts (a lateral pair pushes both ways),
            # and its mass too (furnishings and sun blocks add mass the running tally doesn't see)
            now = systems.measure(design, [a for a in site.anchors])
            site.mass = now["mass"]
        stage = OWNER.get(fam, "placement")
        t = tier(fidelity_of(stage))
        have = now.get(target, 0)
        if abs(have - wanted) <= max((0 if target in site.moved else TOLERANCE) * abs(wanted), 1e-9):
            continue
        why = None
        if t == "style only":
            why = "the %s stage's fidelity leaves its anchors as style only: the systems stage chooses (not built yet)" % stage
        elif target in FACILITIES and wanted > have:
            why = furnish.add(site, target, wanted, have, sym, t, changes)
        elif target in FACILITIES:
            blocks = [a for a in site.anchors if a["grid"] == site.gi and furnish.counts_as(a, target)]
            n, got = _remove(site, blocks, lambda b: 1.0, have, wanted, sym, changes)
            if got > wanted and getattr(site, "removal_blocked", False):
                why = "no more could be removed after %d: the rest are named by toolbars or have no mirror twin" % n
        elif fam == "thrusters":
            _, dname, tname = target.split(".")
            if wanted > have:
                why = _thrust(site, dname, wanted, now, sym, auto, t, changes, kinds=[THRUST_KINDS[tname]],
                              count=True)
            else:
                blocks = [a for a in _pushing(site, dname) if _kind_of(a) == THRUST_KINDS[tname]]
                n, got = _remove(site, blocks, lambda b: 1.0, have, wanted, sym, changes, plug=True)
                if got > wanted and getattr(site, "removal_blocked", False):
                    why = "no more could be removed after %d: the rest are named by toolbars or have no mirror twin" % n
        elif wanted < have and (fam in ("accel", "thrust") or target in KINDS):
            if fam in ("accel", "thrust"):
                dname = target.split(".")[1]
                # never a pinned type (thrusters.<dir>.<type>), and only the fill's types when one is set
                pinned = {THRUST_KINDS[k.split(".")[2]] for k in want if k.startswith("thrusters.%s." % dname)}
                fill = fill_kinds(auto, dname)
                blocks = [a for a in _pushing(site, dname) if _kind_of(a) not in pinned
                          and (fill is None or _kind_of(a) in fill)]
                want_v = wanted if fam == "accel" else wanted / max(now["mass"], 1)
                n, got = _remove(site, blocks, lambda b: _stat(b["key"], "ForceMagnitude"), now["thrust." + dname],
                                 want_v, sym, changes, value_of=lambda v, m: v / max(m, 1), plug=True)
            else:
                want_v = wanted
                blocks = [a for a in site.anchors if a["grid"] == site.gi and KINDS[target]["test"](a)]
                n, got = _remove(site, blocks, lambda b: KINDS[target]["value"](b["key"]), have, wanted, sym, changes)
            if abs(got - want_v) > TOLERANCE * abs(want_v) + 1e-9:
                if getattr(site, "removal_blocked", False):
                    why = ("no more could be removed after %d: %.4g of %.4g; the blocks a closer step needs are named by "
                           "toolbars, carry conveyors other blocks need, or have no mirror twin" % (n, got, want_v))
                else:
                    site.notes.append("%s: %.4g is the nearest whole step to %.4g" % (target, got, want_v))
        elif fam in ("accel", "thrust"):
            dname = target.split(".")[1]
            want_accel = wanted if fam == "accel" else wanted / max(now["mass"], 1)
            why = _thrust(site, dname, want_accel, now, sym, auto, t, changes, kinds=fill_kinds(auto, dname))
        elif target == "irrigation" and "irrigation:visible" in (auto or ()):
            # --irrigation visible: furnished where the farm plots go (their zone's floor), before them, so they
            # stand on it (furnish ranks a plot on the irrigation first)
            have2 = sum(1 for a in site.anchors if a["grid"] == site.gi and KINDS[target]["test"](a))
            why = furnish.add(site, target, wanted, have2, False, tier(fidelity_of("zoning")), changes)
        elif target in KINDS:
            why = _add_kind(site, target, wanted, now, sym, t, changes)
            if why and target == "irrigation":
                # no machinery place (no dead space, the machinery rooms full): its zone's floor, the farm, as a
                # furnishing (the owner allows engineering or hidden; the farm room is where it stood before)
                have2 = sum(1 for a in site.anchors if a["grid"] == site.gi and KINDS[target]["test"](a))
                why2 = furnish.add(site, target, wanted, have2, False, tier(fidelity_of("zoning")), changes)
                if why2 is None:
                    site.notes.append("irrigation: no place for it as machinery (%s); placed in its zone instead "
                                      "(the farm)" % why.split(" after ")[0])
                    why = None
        else:
            why = "adjusting %s isn't built yet (it needs %s)" % (
                target, "room layout: crew places go in rooms with walkways" if target == "crew"
                else "module work: tools are rigs on joints")
        trace.t(1, "adjust", "target %s: %s (%.1f s, %d changes so far)", target, "unmet: " + why[:160] if why else "done",
                _time.time() - _t0, len(changes))
        if why:
            unmet.append((target, src, wanted, why, stage, t))
    for dname_ in sorted(getattr(site, "bank_regions", None) or {}):    # --bank DIR:cover: the banks set in the hull
        cfg_ = bank_knob(auto, dname_)
        if cfg_ is not None and cfg_.get("cover"):
            n_, g_, f_ = _bank_cover(site, dname_, changes, fair_it=cfg_.get("cover") != "cubes")
            if n_:
                site.notes.append("thruster banks (--bank %s:cover): %d armour cubes around the banks pushing %s, up to "
                                  "their outer nozzle plane%s%s" % (
                                      dname_, n_, dname_, "; %d hull pieces behind them made cubes to hold them" % g_
                                      if g_ else "", "; %d pieces faired into the hull's shapes" % f_ if f_ else ""))
    if unmet:
        lines = ["targets not met:"]
        opts = set()
        for target, src, wanted, why, stage, t in unmet:
            lines.append("  %s: source %.2f, wanted %.2f: %s (%s stage, %s tier)" % (target, src, wanted, why, stage, t))
            if "hydrogen" in why:
                opts.add("ion")
            if "no more room" in why or "joined" in why or "no more could be removed" in why or "refused because" in why:
                opts.update(["most", "asymmetric"] if symmetric else ["most"])
            if "refused because" in why:
                lines.append("    (the placement rules refused places: relax the rule where it's set (placement access or "
                             "visibility, e.g. --visibility style:dlc=visible makes a DLC block's visibility a preference), "
                             "or keep the block's own style; placing into rooms beside the walk needs re-zoning, not "
                             "built yet)")
            if t == "keep" and ("joined" in why or "hydrogen" in why or "no more room" in why):
                lines.append("    (at the keep tier nothing existing changes: additions mount on the design's own blocks and "
                             "conveyors can't pass through the hull; --stage %s=0.8 allows swapping hull armour for "
                             "armoured ducts; growing the hull is yours to allow)" % stage)
        lines.append("you can: lower a target; lower the owning stage's fidelity" + ("; or apply an automatic adjustment:" if opts else "."))
        for o in sorted(opts):
            lines.append("  --auto %s   %s" % (o, {"ion": "add ion thrusters where hydrogen can't be connected",
                                                  "most": "take the most that fits and report the shortfall",
                                                  "asymmetric": "allow unpaired additions"}[o]))
        # machinery with no dead space left: the bay grows (the III branch's NeedSpace("bay"))
        bayless = [target for target, src, wanted, why, stage, t in unmet
                   if target in KINDS and KINDS[target]["place"] == "inside" and "no more room" in why]
        has_bay = bool(bayless) and _has_bay(site)
        fixes = [fix("Grow the machinery bay by 2 cells (a moulded stretch through machinery: dead space for %s)"
                     % ", ".join(bayless), {"bay": 2}, "--bay 2", True)] if has_bay else []
        mmode = machinery_mode(auto)
        if bayless and mmode != "both":
            fixes += [machinery_fix(m, recommended=not has_bay and m == "both") for m in MACHINE_MODES if m != mmode]
        if has_bay:
            lines.append("  --bay 2   grow the machinery bay (dead space for %s)" % ", ".join(bayless))
        elif bayless:
            lines.append("    (no slice of the hull holds machinery in enclosed dead space, so a bay stretch gains none; "
                         "machinery in rooms is set to %s (--machinery-rooms dead, walls, hidden or both)%s)" % (
                             mmode, "" if mmode == "dead" else ": the host rooms (%s) had no place left that keeps the "
                             "walk; --machinery-hosts lets other rooms take it (e.g. engineering,cargo,hall)"
                             % "/".join(machine_hosts(auto))))
        report = {"lines": lines, "unmet": unmet, "options": sorted(opts), "changes": len(changes), "fixes": fixes}
        if "most" not in auto:
            raise TargetsUnmet(report)
        ctx.setdefault("notes", []).extend(lines)
        if bayless:                                        # taken as far as it fits: a warning, with the fix if any
            site.warnings.append({"what": "machinery", "fixes": fixes, "note": None,
                                  "text": "machinery: %s found no dead space left in the hull, so they're short of their "
                                          "targets. To allow it: %s" % (", ".join(bayless), "grow the machinery bay "
                                          "(--bay N)" if has_bay else "no bay can grow here (the machinery stands beside "
                                          "the rooms); %s; a lower target" % (
                                              "machinery in host rooms (--machinery-rooms walls, hidden or both)"
                                              if mmode == "dead" else "the host rooms are full (machinery rooms: %s): "
                                              "more host rooms (--machinery-hosts ...,hall)" % mmode))})
    if not upgraded:                                       # upgrade modules on the machines, as the mix knob asks
        from . import upgrades
        site.notes.extend(upgrades.fit(site, auto, changes))
    vents(site, auto, tier(fidelity_of("zoning")), changes)  # air vents by room, as the knobs ask (none: as the design)
    if airlock.pending(design):                            # once its vent stands: the airlock's automation
        airlock.automate(site, changes)
    n_rep, p_rep = _rejoin_networks(site, changes, tier(fidelity_of("networks")))
    if n_rep:
        site.notes.append("%d conveyor network%s the reshaping or this build split off joined to the main one once the "
                          "build stood (%d conveyor pieces)" % (n_rep, "" if n_rep == 1 else "s", p_rep))
    if site.unrouted:                                      # the pieces still apart now: warned
        net_ = routing.Networks(site)
        sizes_ = collections.Counter(net_.of.values())
        main_ = max(sizes_, key=sizes_.get) if sizes_ else None
        here_ = {id(a) for a in site.anchors}
        for group_, emit_ in site.unrouted:
            still_ = [a for a in group_ if id(a) in here_ and net_.of.get(id(a)) != main_]
            if still_:
                emit_(still_)
    missed = getattr(site, "rejoin_missed", None) or []
    if missed:                                             # a parted line whose blocks no later route joined either
        net_ = routing.Networks(site)
        missed = [m_ for m_ in missed if site.occ.get(m_[0]) is not None and site.occ.get(m_[1]) is not None
                  and routing.ports_of(site.occ[m_[0]]) and routing.ports_of(site.occ[m_[1]])   # (an end taken out
                  and net_.of.get(id(site.occ[m_[0]])) != net_.of.get(id(site.occ[m_[1]]))]        # since: no line)
    if missed:
        site.warnings.append({"what": "conveyor lines", "note": None, "fixes": [
            fix("Copy the cut's conveyors into the new section instead of filling its floor",
                {"stretch_floor": "copy"}, "--stretch AT:CELLS:moulded:floor=copy", True)] + ([
            fix("Let routes swap hull plating for armoured ducts (the networks stage at the swap tier)",
                {"stages": {"networks": 0.7}}, "--stage networks=0.7")] if fidelity_of("networks") > 0.7 else []),
            "text": "conveyor lines: %d the stretch parted couldn't be rejoined (%s): their blocks work apart. To "
                    "allow it: copy the cut's conveyors (floor=copy)%s" % (
                        len(missed), "; ".join("%s-%s: %s" % m for m in missed[:3]),
                        ", or let routes swap hull plating for ducts (--stage networks=0.7)"
                        if fidelity_of("networks") > 0.7 else "")})
    sets_ = routing.conveyor_pieces(auto)                  # the routes' pieces by where they run (--conveyor-pieces)
    n_r, w_r = routing.piece_sets(site, changes, sets_)
    if n_r:
        site.notes.append("conveyor pieces by where they run (--conveyor-pieces %s): %s changed to their set's piece "
                          "for the ports they use, every face toward a room's air sealed" % (
                              ",".join("%s=%s" % kv for kv in sets_.items()),
                              ", ".join("%d %s" % (n, {"room": "bounding a room (the hull's set)"}.get(c, c))
                                        for c, n in sorted(n_r.items()))))
    for w in w_r:
        site.warnings.append({"what": "conveyor pieces", "fixes": [], "note": None,
                              "text": "conveyor pieces: " + w + "; the routing style's pieces stand there. To allow "
                                      "it: allow that DLC (--dlcs), or another set for that context (--conveyor-pieces "
                                      "CTX=reinforced|junction)"})
    n_o = routing.face_out(site, changes)                 # (the added pieces' armoured faces toward open space)
    if n_o:
        site.notes.append("%d conveyor pieces turned about their ports to face their armour out" % n_o)
    removed = {id(a) for kind, a in changes if kind == "remove"}
    for stage in list(placed):
        placed[stage] = [a for a in placed[stage] if id(a) not in removed]
    for kind, a in changes:
        if kind == "add" and id(a) not in removed:
            a.setdefault("order", 2_000_000 + len(placed.get(a["stage"], [])))
            placed.setdefault(a["stage"], []).append(a)
    ctx.setdefault("grid_xml", {})[site.gi] = site.header
    ctx.setdefault("notes", []).extend(site.notes)
    added_pieces = [a for k, a in changes if k == "add" and a["stage"] == "networks" and id(a) not in removed]
    over = site.outside_pieces(added_pieces)
    if site.conveyor_outside == "avoid":
        site.warn_off(len(over), len(added_pieces), "conveyor pieces", "inside the hull: conveyors over the outside "
                      "are avoided for a %s" % (design.get("class") or "design"),
                      ["--conveyor-outside never keeps them inside (a block with no inside route works by hand)",
                       "--conveyor-outside allow makes outside runs normal (bases, side modules)",
                       "place them by hand (manual placement, phase 7)"],
                      fixes=[fix("Keep conveyors inside the hull (a block with no inside route works by hand)",
                                 {"conveyor_outside": "never"}, "--conveyor-outside never"),
                             fix("Allow conveyors over the outside", {"conveyor_outside": "allow"},
                                 "--conveyor-outside allow")])
    ctx.setdefault("warnings", []).extend(site.warnings)          # dicts: Site.warn_off
    room0 = set().union(*site.room_sets) if site.room_sets else set()
    vented = sum(1 for k_, a in changes if a["key"].startswith("AirVent/") and (k_ == "remove" or id(a) not in removed))
    ctx["room_taken"] = sum(1 for k_, a in changes if k_ == "add" and id(a) not in removed and a["stage"] != "networks"
                            for c in cells_of(a) if c in room0) + vented     # a vent's grate opens its cell to the room
    after = systems.measure(design, [a for blocks in placed.values() for a in blocks])
    n_add = sum(1 for k, a in changes if k == "add" and id(a) not in removed)
    doors = sum(1 for k, a in changes if k == "add" and a.get("stage") == "zoning" and id(a) not in removed
                and not a["key"].startswith("AirVent/"))
    walled = sum(1 for k, a in changes if k == "add" and a.get("stage") == "zoning" and id(a) not in removed
                 and a["key"].startswith("AirVent/") and a.get("order", 0) >= 2_500_000)
    plugs = sum(1 for k, a in changes if k == "add" and a.get("stage") == "skin" and id(a) not in removed)
    ctx.setdefault("notes", []).append("changes: %d blocks added (%d conveyor pieces%s%s), %d removed (%d of them hull "
                                       "blocks a duct or a thruster took the place of%s)" % (
        n_add, sum(1 for k, a in changes if k == "add" and a["stage"] == "networks" and id(a) not in removed),
        (", %d doors opening voids" % doors if doors else "") + (", %d vents set into walls" % walled if walled else ""),
        ", %d armour plugs where a thruster left the wall" % plugs if plugs else "",
        len(removed), sum(1 for k, a in changes if k == "remove" and a.get("stage") == "skin") - doors - walled,
        (", %d walls made doors" % doors if doors else "") + (", %d walls made vents" % walled if walled else "")))
    for target, (src, wanted) in want.items():
        ctx.setdefault("notes", []).append("target %s: source %.2f, wanted %.2f, built %.2f" % (
            target, src, wanted, after.get(target, 0)))
    return changes
