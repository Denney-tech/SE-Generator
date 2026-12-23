"""Furnishing: facility targets met by placing a zone's kit into a room's spare floor (plan, phase 3: zone targets;
the crew complement's facilities).

  add(site, target, want, have, symmetric, tier, changes) -> None, or why it couldn't (adjust.py calls it)

Facility targets (systems.COUNTS): kitchens, food processors, farms (plots, oxygen and algae farms), irrigation,
beds (beds and cryo), bathrooms; planters are decor (the owner, 2026-10-15), placed in the lounge. Each belongs to a zone (ZONE: a kitchen to the galley, beds to
quarters) whose kit (kits.py: what that zone holds across the corpus) names the blocks a design without its own
picks from.

Where a piece goes, in order:
  - a room of its zone (its zone's label in the design's plan); else the spare floor of a hall or another big room
    (a new zone starts there: the analysis labels it by its blocks once built);
  - a cell a character stands in (the walk), empty, against a wall (a block beside it, square to up), never in front
    of a door or in a stairway;
  - taking it must leave the walk as it was but for the piece's own cell, every block used in person still usable,
    and the piece usable itself: checked with the walk model itself (analyze/walk.py) on the ship as furnished,
    since a piece can narrow a passage a character no longer fits. Cheap checks (walk cells still connected, a free
    use face) pass each piece; the walk model runs after every BATCH of them, and the pieces beside any damage are
    taken back and their places ruled out (a walk check on a 10,000-block station takes ~16 s);
  - upright (the design's up), its back to the wall where it can be;
  - the placement rules (exposure.py) judge it, and its mirror twin comes with it when symmetry is on and the mirror
    is floor too (a one-sided room, like an opened void, takes single pieces).
A piece copies the design's own block of its family (its style, settings and colour) when it has one; else it's
the kit's most-used block, coloured like the room's other furniture. A piece with conveyor ports is joined to the
main network where a route is found; else it's placed unjoined and the notes say so (a galley's kitchen works by
hand).
Furnishing changes a room, so it needs the zoning stage's swap tier (fidelity below 0.95); at the keep tier the
build pauses and says so.

Opening a void (room generation's first step): when no spare floor is left, an unused enclosed space becomes a room.
The air analysis counts any sealed void with empty cells as a room, reachable or not, so a void beside the walk is a
room already, only shut. One interior wall block between it and a walk cell (single-cell armour, a wall or a panel;
never a block with conveyor ports) becomes a door in the design's own door style, facing through. The door seals as
the wall did, so no room changes but by gaining the walk. The largest such void with MIN_FLOOR cells of floor is
opened first; the walk model checks that it's reached and nothing else was lost. At most MAX_VOIDS a target.
"""
import collections
import os
import xml.etree.ElementTree as ET

import numpy as np

from .. import blueprint
from ..analyze.model import VEC2DIR, defs, lib
from ..lib import armorfit, symmetry
from .skin import cells_of

FAMILIES = {"kitchens": {"kitchen"}, "food processors": {"food processors"}, "farms": {"farms"},
            "irrigation": {"irrigation"}, "beds": {"beds and cryo"}, "cryo pods": {"beds and cryo"},
            "bathrooms": {"bathrooms"},
            "farm plots": {"farms"}, "planters": {"planters"},
            # sun blocks: they work in sunlight (the game's solar logic), so they stand on the hull's outside (add_sun)
            "algae farms": {"farms"}, "oxygen farms": {"farms"}, "solar panels": {"solar"},
            # more room kinds (the owner, 2026-10-02: "more zone types"): each a furnishing target with its zone
            "medical rooms": {"medical"}, "refill stations": {"medical"}, "survival kits": {"survival kits"},
            "desks": {"desks"}, "couches": {"couches"}, "entertainment": {"entertainment"},
            "consoles": {"command furniture"}, "lab benches": {"laboratory decor"},
            "lab equipment": {"lab screens and billboards"}, "food dispensers": {"food dispensers"},
            "lockers": {"inset storage"}, "interior turrets": {"interior turrets"},
            # an airlock's vent: it fills and empties the room (on the ship's conveyors, or its own tank: AIRLOCK_TANK)
            "air vents": {"air"}}
ZONE = {"kitchens": "galley", "food processors": "galley", "farms": "farm", "irrigation": "farm", "beds": "quarters",
        "cryo pods": "cryo room",
        "bathrooms": "bathroom", "farm plots": "farm", "planters": "lounge", "algae farms": "farm",
        "oxygen farms": "farm", "solar panels": "farm",
        "medical rooms": "medbay", "refill stations": "medbay", "survival kits": "medbay", "desks": "office",
        "couches": "lounge", "entertainment": "lounge", "consoles": "bridge", "lab benches": "lab",
        "lab equipment": "lab", "food dispensers": "galley", "lockers": "armory", "interior turrets": "armory",
        "air vents": "airlock"}
AIRLOCK_TANK = "OxygenTank/"         # an airlock's own tank ("airlock:isolated" in auto): the vent joins it and nothing else
TANK_VENT = "AirVent/AirVentFull"    # the vent beside its tank: ports on its sides (a plain vent's is at its back)
TANK_ROUTE = 8                       # the longest conveyor from an airlock's vent to its tank, in cells
# what a room of each kind is furnished with by default (the Add zone dialog's kit: target, count); machinery rooms
# take their machines (targets of adjust.KINDS); a kind with no kit is an empty room of that zone
# (a galley is its food processor; any other kitchen block is decoration: the owner, 2026-11-17)
ZONE_KITS = {"galley": [("food processors", 1), ("kitchens", 0), ("food dispensers", 0)],
             "farm": [("farm plots", 2), ("irrigation", 1)],
             "quarters": [("beds", 2)], "bathroom": [("bathrooms", 1)],
             # a captain's suite: a bed and a desk in one room (the IIId's suite, as a zone of its own)
             "suite": [("beds", 1), ("desks", 1)],
             # private cabins by rank (the owner, 2026-11-17): the captain's with an office (a desk) and its own
             # bathroom, an officer's with its own bathroom and a desk, a crew cabin a bed and a locker; a luxury
             # passenger's guest cabin its own bathroom (berthing.CABIN_ZONE)
             "captain cabin": [("beds", 1), ("desks", 1), ("bathrooms", 1)],
             "officer cabin": [("beds", 1), ("desks", 1), ("bathrooms", 1)],
             "cabin": [("beds", 1), ("lockers", 1)],
             # the crew's cryo pods in a room of their own (the owner, 2026-11-18: "replace the cryopods with a
             # cryoroom"), their styles mixed by the mix knob (MIX)
             "cryo room": [("cryo pods", 4)],
             "guest cabin": [("beds", 1), ("bathrooms", 1)],
             "medbay": [("medical rooms", 1), ("survival kits", 0), ("refill stations", 0)],
             "office": [("desks", 1)], "lounge": [("couches", 2), ("entertainment", 0), ("planters", 0)],
             "lab": [("lab benches", 1), ("lab equipment", 1)],
             "armory": [("lockers", 2), ("interior turrets", 0)],
             "bridge": [("consoles", 2)],
             # (the owner, 2026-11-18: 2 farm plots and the irrigation in the production room too)
             "production": [("refineries", 1), ("assemblers", 1), ("farm plots", 2), ("irrigation", 1)],
             "airlock": [("air vents", 1)],
             # a locker (changing) room: lockers and a restroom (the owner, 2026-10-09: lockers with showers or toilets)
             "locker room": [("lockers", 2), ("bathrooms", 1)],
             # the new deck's mess hall (the owner, 2026-11-18): a lounge, its couches; its corner-desk tables and
             # window desks are its own layout (stages/mess.py)
             "mess hall": [("couches", 2)],
             "cargo hold": [], "engineering": [], "spare": []}
CABIN_ZONES = ("captain cabin", "officer cabin", "cabin", "guest cabin")   # each holds one of each piece of its kit
# a target narrower than its family: the blocks whose key holds this
KEY_HAS = {"beds": "Bed", "cryo pods": "BlockCryo", "farm plots": "FarmPlot", "planters": "Planter", "algae farms": "AlgaeFarm", "oxygen farms": "OxygenFarm",
           "medical rooms": "MedicalRoom/LargeMedicalRoom", "refill stations": "RefillStation", "lockers": "Locker",
           "lab equipment": "Lab"}
SUN = ("algae farms", "oxygen farms", "solar panels")
MAX_TRIES = 120                      # places a sun block is tried at in all, a step (each runs the air analysis)
def _swap_knob(site):
    from .adjust import _swap_knob as k
    return k(site)


NO_ROUTE_TRIES = 6                   # places a furnished piece with ports is taken back from for want of a route
ROUTE_TRIES = 40                     # places a sun block with ports is tried at for a conveyor route through the inside
SUN_ROUTE = 25                       # the longest such route, in cells
# what a sun block may rest on: structure, never a mechanism, a machine or a weapon (the owner, 2026-10-02: no sun
# blocks on pistons)
SUN_SUPPORT = {"light armour", "heavy armour", "armour panels", "walls and pillars", "floors and structural",
               "corridors and passages", "catwalks", "trusses, pipes and beams", "windows"}
SHADE = 6                            # cells of open sky a sun block needs above it
SUPPORT = 0.5                        # the share of its cells held by a solid face behind (a panel on a flange wall:
                                     # one column along its length, as the IIIc's inner panels sit)
# rooms a new zone may start in, best first (never an airlock, a bridge, a hangar or a docking area)
HOSTS = ("hall", "passage", "cargo hold", "office", "lab", "engineering", "quarters", "galley", "farm", "medbay",
         "lounge", "armory", "bridge", "airlock", "manual airlock")
FALLBACK_KEYS = {"farm plots": "FunctionalBlock/LargeBlockFarmPlot", "planters": "Planter/LargeBlockPlanters",
                 "algae farms": "FunctionalBlock/LargeBlockAlgaeFarm", "oxygen farms": "OxygenFarm/LargeBlockOxygenFarm",
                 "solar panels": "SolarPanel/LargeBlockColorableSolarPanel",
                 "kitchens": "Kitchen/LargeBlockKitchen", "food processors": "Assembler/FoodProcessor",
                 "farms": "FunctionalBlock/LargeBlockFarmPlot", "irrigation": "OxygenGenerator/IrrigationSystem",
                 "beds": "CryoChamber/LargeBlockInsetBed", "cryo pods": "CryoChamber/LargeBlockCryoChamber", "bathrooms": "Cockpit/LargeBlockBathroom",
                 "medical rooms": "MedicalRoom/LargeMedicalRoom", "refill stations": "MedicalRoom/LargeRefillStation",
                 "survival kits": "SurvivalKit/SurvivalKitLarge", "desks": "Cockpit/LargeBlockDesk",
                 "couches": "Cockpit/LargeBlockCouch", "entertainment": "Jukebox/Jukebox",
                 "consoles": "CubeBlock/LargeBlockConsoleModule", "lab benches": "CubeBlock/LargeBlockLabDesk",
                 "lab equipment": "LCDPanelsBlock/LabEquipment", "food dispensers": "VendingMachine/FoodDispenser",
                 "lockers": "CargoContainer/LargeBlockLockers", "interior turrets": "InteriorTurret/LargeInteriorTurret",
                 "air vents": "AirVent/"}
MIRRORED = 0.5                       # a design this mirror-symmetric (its left-right score) furnishes in pairs
MIN_FLOOR = 4                        # a void needs this many floor cells (empty, a block beneath) to be worth a door
MAX_VOIDS = 3                        # voids one target may open
WALLS = {"light armour", "heavy armour", "armour panels", "walls and pillars", "floors and structural"}
BATCH = 6                            # pieces placed between walk-model checks (each check is the slow part)
TRIES = 12                           # places a piece is tried in (each a walk-model run), best first
NEIGH = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
DOORS = ("Door", "AdvancedDoor", "AirtightSlideDoor", "AirtightHangarDoor")


def family(a):
    return lib().get(a["key"], {}).get("family")


def counts_as(a, target):
    """Whether a placed block is one of a facility target's."""
    return family(a) in FAMILIES[target] and KEY_HAS.get(target, "") in a["key"]


def _key_for(site, target):
    """The block to place: the design's own most-used one of the family, else the zone kit's, else a fallback; in the
    build's preferred style (the owner's Apex farms: --style-at family:farms=ApexSurvival)."""
    key, like = _key_own(site, target)
    prefs = site.ctx.get("prefs")
    if prefs is not None and key is not None:                                 # the build's block style (blockstyle: --style, --style-at)
        k2 = prefs.choose(key, site.gi)
        if k2:
            key = k2
    return key, like


def _key_own(site, target):
    from .. import kits
    fams = FAMILIES[target]
    own = collections.Counter(a["key"] for a in site.anchors if a["grid"] == site.gi and counts_as(a, target))
    size = "Large" if site.size == "Large" else "Small"
    if own:
        key = own.most_common(1)[0][0]
        return key, next(a for a in site.anchors if a["key"] == key and a["grid"] == site.gi)
    kit = kits.load().get(ZONE[target], {}).get("families", {})
    for f in fams:
        for key in (kit.get(f) or {}).get("keys", []):
            d = defs().get(key)
            if d and lib().get(key, {}).get("grid", size) == size and KEY_HAS.get(target, "") in key:
                return key, None
    return _fallback(target, size), None


def _fallback(target, size):
    """The fallback block for a target on a grid of this size: FALLBACK_KEYS' (large grid), else the plainest block of
    the family the catalogue has for the size (a small craft's solar panel, bed, cryo pod); None when the game has
    none of that size (a small grid's farm plot or kitchen: a large one on a hinge sub-grid isn't built yet)."""
    key = FALLBACK_KEYS[target]
    if lib().get(key, {}).get("grid", size) == size:
        return key
    twin = key.replace("/Large", "/Small").replace("Large", "Small", 1)    # its own small twin first
    if twin != key and lib().get(twin, {}).get("grid") == size and defs().get(twin):
        return twin
    fams = FAMILIES[target]
    got = [k for k, v in lib().items() if v.get("grid") == size and v.get("family") in fams
           and KEY_HAS.get(target, "") in k and defs().get(k)]
    return min(got, key=lambda k: (len(k), k)) if got else None


def _no_key(site, target):
    return ("no %s block for a %s grid in the game's catalogue (one of the other size on a rotor or hinge sub-grid "
            "isn't built yet)" % (target, site.size.lower()))


def mix_cycle(auto, target, key):
    """The mix knob (the owner, 2026-11-18: "mix the cryopod styles"; a knob, not a rule): auto entries
    "mix:TARGET=KEY+KEY..." deal a target's pieces from those blocks in turn (each the same size as the target's own
    block, so the places found for it fit them). None without one."""
    import itertools
    for x in auto or ():
        if x.startswith("mix:") and "=" in x:
            t_, _, keys = x[4:].partition("=")
            if t_ != target:
                continue
            size = (defs().get(key) or {}).get("size")
            ks = [k for k in keys.split("+") if k and defs().get(k) and defs()[k].get("size") == size]
            if ks:
                return itertools.cycle(ks)
    return None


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


def _model(site):
    """The main grid as placed so far, as an analysis model."""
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
    return Model("furnishing", raw=raw)




def _walk_state(site, model=None, airres=None):
    """(walk cells, cells of blocks used in person that can't be used) for the main grid as placed so far."""
    from ..analyze import air, walk as walk_mod
    m = model or _model(site)
    # furniture doesn't change the rooms or their doors: the air is analysed once a site and after a door opens
    # (site.air_read, kept with the site: None once a door or a wall changes)
    a = airres or getattr(site, "air_read", None)
    if a is None:
        a = site.air_read = air.analyse(m)
    else:                                                   # the doors, as this model's blocks (the walk finds them so)
        by = {(b.key, tuple(int(x) for x in b.min)): b for b in m.main.blocks}
        a = dict(a, doors=[dict(d, block=by[(d["block"].key, tuple(int(x) for x in d["block"].min))])
                           for d in a["doors"] if (d["block"].key, tuple(int(x) for x in d["block"].min)) in by])
    w = walk_mod.analyse(m, site.design["plan"]["frame"], a)
    return set(w.get("_cells") or ()), {tuple(x["at"]) for x in w.get("blocked") or []}


def _door_template(site):
    """The design's most-used door (its anchor, to copy), else a plain door's XML."""
    doors = collections.Counter(a["key"] for a in site.anchors if a["grid"] == site.gi and a["key"].split("/")[0] in
                                ("Door", "AirtightSlideDoor"))
    if doors:
        key = doors.most_common(1)[0][0]
        return next(a for a in site.anchors if a["key"] == key and a["grid"] == site.gi)
    return _template(site, "Door/", None)


def open_void(site, changes, base_walk, base_blocked):
    """Open the largest unused enclosed space beside the walk with a door (the docstring): (cells reached now, blocked
    now, the void's size) or None."""
    from ..analyze import air
    m = _model(site)
    a = air.analyse(m)
    occ = site.occ
    up = tuple(int(x) for x in site.u)
    sides = [v for v in NEIGH if np.dot(v, up) == 0]
    cands = []
    for r, sealed in zip(a["rooms"], a["sealed"]):
        if not sealed or any(c in base_walk for c in r):
            continue
        floor = [c for c in r if c not in occ and (c[0] - up[0], c[1] - up[1], c[2] - up[2]) in occ]
        if len(floor) < MIN_FLOOR:
            continue
        for c in floor:
            for d in sides:
                wcell = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                beyond = (c[0] + 2 * d[0], c[1] + 2 * d[1], c[2] + 2 * d[2])
                b = occ.get(wcell)
                if (b is None or beyond not in base_walk or len(cells_of(b)) != 1 or family(b) not in WALLS
                        or (defs().get(b["key"]) or {}).get("conveyor_ports")):
                    continue
                cands.append((-len(floor), c, d, b, len(r)))
    cands.sort(key=lambda x: x[0])
    tmpl = _door_template(site)
    up_name = VEC2DIR[up]
    seen = set()
    for _, c, d, b, size in cands[:TRIES]:
        if id(b) in seen:
            continue
        seen.add(id(b))
        state, mark = site.snapshot(), len(changes)
        through = VEC2DIR[tuple(-x for x in d)]       # the door faces the walk it opens from
        door = _place(tmpl, tmpl["key"], tuple(b["min"]), through, up_name, site, fresh_id=True)
        door["stage"] = "zoning"
        door["order"] = 2_400_000 + len(changes)
        site.remove(b, changes)
        site.add(door, changes)
        site.air_read = None                          # a door changes the air: analyse it afresh
        cells_now, blocked_now = _walk_state(site)
        if c in cells_now and (base_walk - cells_now) <= {tuple(b["min"])} and blocked_now <= base_blocked:
            site.notes.append("opened an unused enclosed space of %d cells with a door (%s) at %s" % (
                size, tmpl["key"].split("/", 1)[1] or "Door", tuple(b["min"])))
            return cells_now, blocked_now, size
        site.restore(state)
        del changes[mark:]
        site.air_read = None
    return None


WALL_VENT = "AirVent/AirVentFull"     # a vent set into a wall: it seals every face but its grate (the plain one leaks
                                     # through its sides)


def vent_in_wall(site, room, t, changes):
    """A vent set into a room's ceiling or wall, its grate on the room, where no floor is spare (vents usually sit
    so: the OFSV III's airlock vent): a single-cell wall block beside the room's air becomes the design's own sealed
    vent (one sealing every face but its grate), else AirVentFull, joined to the main conveyor network for its
    oxygen. The air and the walk must stay as they were (checked with the air and walk models); a wall whose other
    side is open space is left alone. room: the room's cells. The vent anchor, or why not."""
    if t == "keep":
        return "a vent in a wall changes the wall: the zoning stage's swap tier allows it (--stage zoning=0.9)"
    from ..analyze import air
    own = [a for a in site.anchors if a["grid"] == site.gi and a["key"].startswith("AirVent/")
           and "Full" in a["key"]]
    key = own[0]["key"] if own else WALL_VENT
    if key not in defs():
        return "no sealed air vent is known to the catalogue (%s)" % key
    tmpl = own[0] if own else _template(site, key, None)
    up = tuple(int(x) for x in site.u)
    env_open = air.envelope(_model(site).main)["open"]
    cands = []
    for c in room:                                        # (a room's air may be all in passages and furniture: the III's)
        for d in NEIGH:
            w = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            beyond = (w[0] + d[0], w[1] + d[1], w[2] + d[2])
            b = site.occ.get(w)
            if (w in room or b is None or len(cells_of(b)) != 1 or family(b) not in WALLS or beyond in env_open
                    or (defs().get(b["key"]) or {}).get("conveyor_ports")):
                continue
            cands.append((0 if d == up else 1, c, d, b))     # a ceiling first, then a wall
    if not cands:
        return "no single-cell interior wall or ceiling block beside the room to set a vent into"
    cands.sort(key=lambda x: x[0])
    base_air = air.analyse(_model(site))
    base_n = (len(base_air["rooms"]), sum(base_air["sealed"]))
    base_walk, base_blocked = _walk_state(site)
    seen = set()
    for _, c, d, b in cands[:TRIES]:
        if id(b) in seen:
            continue
        seen.add(id(b))
        state, mark = site.snapshot(), len(changes)
        into = VEC2DIR[tuple(-x for x in d)]              # the grate (Forward) faces the room
        side = next(v for v in NEIGH if np.dot(v, d) == 0)
        vent = _place(tmpl, key, tuple(b["min"]), into, VEC2DIR[side], site, fresh_id=True)
        vent["stage"] = "zoning"
        vent["order"] = 2_500_000 + len(changes)
        site.remove(b, changes)
        site.add(vent, changes)
        site.air_read = None
        a2 = air.analyse(_model(site))
        cells_now, blocked_now = _walk_state(site)
        if (len(a2["rooms"]), sum(a2["sealed"])) == base_n and base_walk <= cells_now and blocked_now <= base_blocked:
            from .adjust import _joins
            joins = _joins(site, "main", key)
            r = site.connect(vent, joins, t, max_len=SUN_ROUTE) if joins else None
            if r:
                site.apply_route(r, changes)
            elif r is None:
                site.notes.append("%s at %s: no conveyor route to the main network (it can't draw oxygen)" % (
                    key.split("/", 1)[1], tuple(vent["min"])))
            return vent
        site.restore(state)
        del changes[mark:]
        site.air_read = None
    return "every wall or ceiling place tried changed the air or the walk"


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


def _beside_tank(site, vent, changes, taken, tmpl, cells_room, door_front, up):
    """The vent and its tank in a row: the vent turned so one of its ports meets the tank's, the tank lying along the
    wall (a room one cell high takes no upright tank). No conveyor between them, so nothing else can join. The row
    keeps clear of the doors' fronts, and the way from door to door stays open. The (tank, vent's old cells) or None."""
    from . import routing as routing_mod
    room = set(cells_room)
    mine = set(cells_of(vent))
    hor = [v for v in NEIGH if np.dot(v, up) == 0]
    fronts = [c for c in room if c in door_front]

    def free(c):
        return (c in room and c not in door_front and c not in site.others and (c not in taken or c in mine)
                and (site.occ.get(c) is None or site.occ.get(c) is vent))

    def through(blocked):
        if len(fronts) < 2:
            return True
        seen, todo = {fronts[0]}, [fronts[0]]
        while todo:
            x = todo.pop()
            for v in hor:
                y = (x[0] + v[0], x[1] + v[1], x[2] + v[2])
                if y in room and y not in blocked and y not in seen and (site.occ.get(y) is None or y in mine):
                    seen.add(y)
                    todo.append(y)
        return all(f in seen for f in fronts)

    old = {k: vent[k] for k in ("key", "min", "fwd", "up", "xml")}
    keys = [vent["key"]] + [k for k in (TANK_VENT,) if k != vent["key"] and k in defs()]
    up_name = VEC2DIR[up]
    tank_tmpl = _template(site, AIRLOCK_TANK, tmpl)
    options = []
    for c in sorted(room):
        for v in hor:                                    # the tank lies along v, beyond the vent
            row = [c, (c[0] + v[0], c[1] + v[1], c[2] + v[2]), (c[0] + 2 * v[0], c[1] + 2 * v[1], c[2] + 2 * v[2])]
            if not all(free(x) for x in row) or not through(set(row)):
                continue
            for fv in hor:                               # the vent's face: onto open floor of the room
                front = (c[0] + fv[0], c[1] + fv[1], c[2] + fv[2])
                if front in row or front not in room or (site.occ.get(front) is not None and front not in mine):
                    continue
                walls = sum(1 for x in row for w in hor
                            if (x[0] + w[0], x[1] + w[1], x[2] + w[2]) not in room)
                options.append((-walls, c == tuple(old["min"]) and -1 or 0, row, v, fv))
    for key, (_, _, row, v, fv) in ((k, o) for k in keys for o in sorted(options, key=lambda o: (o[0], o[1], o[2]))):
        state, mark = site.snapshot(), len(changes)
        for x in mine:
            if site.occ.get(x) is vent:
                del site.occ[x]
        turned = _place(vent, key, row[0], VEC2DIR[fv], up_name, site, fresh_id=False)
        vent.update(key=key, min=turned["min"], fwd=turned["fwd"], up=turned["up"], xml=turned["xml"])
        site.occ[row[0]] = vent
        mn = tuple(min(row[1][i], row[2][i]) for i in range(3))
        ok = False
        for tank_up in (v, (-v[0], -v[1], -v[2])):
            tank = _place(tank_tmpl, AIRLOCK_TANK, mn, up_name, VEC2DIR[tank_up], site, fresh_id=True)
            if set(cells_of(tank)) != set(row[1:]):
                continue
            meets = {(pc, pv) for pc, pv, _ in routing_mod.ports_of(tank)}
            if not any(((pc[0] + pv[0], pc[1] + pv[1], pc[2] + pv[2]), (-pv[0], -pv[1], -pv[2])) in meets
                       for pc, pv, _ in routing_mod.ports_of(vent)):
                continue
            tank["order"] = 2_500_000 + len(changes)
            site.add(tank, changes)
            net = routing_mod.Networks(site)
            if all(b is tank or b is vent for b in net.blocks if net.of[id(b)] == net.of[id(tank)]) \
                    and net.of[id(vent)] == net.of[id(tank)]:
                ok = True
                break
            site.remove(tank, changes)
        if ok:
            return tank, mine
        site.restore(state)
        del changes[mark:]
        vent.update(old)
    return None


def _own_tank(site, vent, t, changes, taken, walk, base, tmpl, door_front=frozenset()):
    """An airlock's own oxygen tank (AIRLOCK_TANK), in the vent's room, joined to the vent and nothing else: a separate
    conveyor network, so cycling the airlock moves air between the room and this tank alone (the owner, 2026-10-02).
    First beside the vent, port to port (_beside_tank); else upright on a floor cell against a wall where the room has
    the headroom, a short route (TANK_ROUTE) from the vent's port to it. True when it's placed and joined."""
    from . import routing as routing_mod
    if AIRLOCK_TANK not in defs():
        return False
    up = tuple(int(x) for x in site.u)
    up_name = VEC2DIR[up]
    room = grown_compartments(site.design)
    here = room.get(tuple(cells_of(vent)[0]))
    cells_room = [c for c, comp in room.items() if comp is here] if here is not None else []
    got = _beside_tank(site, vent, changes, taken, tmpl, cells_room, door_front, up)
    if got:
        tank, was = got
        tank["apart"] = vent["apart"] = True             # (a network apart on purpose: adjust._rejoin_networks)
        taken.difference_update(was)
        taken.update(cells_of(vent))
        taken.update(cells_of(tank))
        site.notes.append("the airlock's vent at %s has a tank of its own beside it at %s, port to port: a conveyor "
                          "network apart from the ship's" % (tuple(vent["min"]), tuple(tank["min"])))
        return True
    sides = [v for v in NEIGH if np.dot(v, up) == 0]
    spots = []
    for c in cells_room:
        if c in site.occ or c in taken or c not in walk:
            continue
        for f in ("Forward", "Backward", "Left", "Right"):
            if np.dot(armorfit.DIRS[f], up):
                continue
            top = (c[0] + up[0], c[1] + up[1], c[2] + up[2])
            mn = tuple(min(c[i], top[i]) for i in range(3))
            cs = cells_of({"key": AIRLOCK_TANK, "min": list(mn), "fwd": f, "up": up_name})
            if set(cs) != {c, top} or any(x in site.occ or x in taken or x in site.others for x in cs):
                continue
            if not any((x[0] + v[0], x[1] + v[1], x[2] + v[2]) in site.occ for x in cs for v in sides):
                continue                                   # against a wall
            if _components(walk - taken - set(cs)) > base:
                continue                                   # it would cut the walk (the way through the airlock)
            dist = sum(abs(c[i] - vent["min"][i]) for i in range(3))
            spots.append((dist, mn, f))
            break
    for _, mn, f in sorted(spots)[:6]:
        state, mark = site.snapshot(), len(changes)
        tank = _place(_template(site, AIRLOCK_TANK, tmpl), AIRLOCK_TANK, mn, f, up_name, site, fresh_id=True)
        tank["order"] = 2_500_000 + len(changes)
        site.add(tank, changes)
        r = site.connect(vent, lambda x, tank=tank: x is tank, t, outside=False, max_len=TANK_ROUTE)
        if r is None:
            site.restore(state)
            del changes[mark:]
            continue
        site.apply_route(r, changes)
        net = routing_mod.Networks(site)
        mine = net.of.get(id(tank))
        own = {id(tank), id(vent)} | {id(p) for p in r[0]}
        others = [b for b in net.blocks if net.of[id(b)] == mine and id(b) not in own]
        if others:                                         # the route touched another network: not isolated
            site.restore(state)
            del changes[mark:]
            continue
        taken.update(cells_of(tank))
        tank["apart"] = vent["apart"] = True             # (a network apart on purpose: adjust._rejoin_networks)
        site.notes.append("the airlock's vent at %s has a tank of its own at %s, on a conveyor network apart from the "
                          "ship's (%d pieces)" % (tuple(vent["min"]), tuple(mn), len(r[0])))
        return True
    return False


def grown_compartments(design):
    """{cell: compartment} for the compartments a grown hull added (grow.py's grow.json beside the blueprint)."""
    import json
    from .. import blueprint
    try:
        path = blueprint.file_of(blueprint.find(design["source"]))
        info = json.load(open(os.path.join(os.path.dirname(path), "grow.json"), encoding="utf-8"))
    except (OSError, ValueError, KeyError, StopIteration):
        return {}
    return {tuple(c): comp for comp in info.get("compartments") or [] for c in comp.get("cells") or []}


def _reflect_pose(fwd, up, axis):
    """A pose reflected across a plane normal to axis (0..2): the forward and up directions with that component
    negated; the block itself isn't mirrored (no mirrored subtype), it faces as its mirror image would."""
    def refl(name):
        v = [int(x) for x in armorfit.DIRS[name]]
        v[axis] = -v[axis]
        return VEC2DIR[tuple(v)]
    return refl(fwd), refl(up)


def add_sun(site, target, want, have, symmetric, t, changes):
    """Sun blocks (SUN: algae farms, oxygen farms, solar panels) on the hull's outside. They can face any way; how
    they do is style (research/sun-blocks.md, the calibration survey: builders lay them flush on a surface, facing
    out of it: on the roof up or down, on the sides left or right, on the ends forward or back, most designs on one
    surface only). So a sun block lies flush on any outer surface of the main grid (its panel, its Forward, along
    the surface's normal: two-sided, the sign as the source has it on that surface, else outward), with:
      SUPPORT   half its cells held by a solid face, a non-sun block whose face toward it seals (nothing hangs off
                an edge or a panel, nothing looks detached: the owner)
      SHADE     cells of open sky in front, never shading a sun block behind it (up to the first block)
      keep-out  clear of exhaust, tools, connectors, turrets, outer doors, craft (grow.keep_out)
    Best first: continuing a row of the same block (sharing an edge, the same facing), then the surfaces the
    design's own sun blocks use, then their plane, then the corpus's preference (top, then the ends, the sides, the
    bottom). Sub-grids that track the sun (rotors, hinges) are modules (phase 5). Pieces with conveyor ports join
    the main network where a route is found. None, or why the target can't be met."""
    from .. import grow
    from ..analyze import air as air_mod
    key, own = _key_for(site, target)
    if key is None:
        return _no_key(site, target)
    d = defs().get(key)
    if not d:
        return "no %s block is known to the catalogue (%s)" % (target, key)
    symmetric = symmetric and float(site.design["plan"]["frame"]["left_right_symmetry"]["score"]) >= MIRRORED
    model = _model(site)
    fr = site.design["plan"]["frame"]
    keep = grow.keep_out(model, fr, air_mod.analyse(model))
    blocks_at = model.main.occ                            # analysis blocks: what a face of each seals
    tmpl = own if own is not None else _template(site, key, next(
        (a for a in site.anchors if a["grid"] == site.gi and family(a) in ("solar", "farms")), None))
    sunny = [a for a in site.anchors if a["grid"] == site.gi and family(a) in ("solar", "farms")
             and lib().get(a["key"], {}).get("family") and a["key"].split("/")[0] in ("SolarPanel", "OxygenFarm", "FunctionalBlock")]
    sun_cells = {c: a for a in sunny for c in cells_of(a)}
    planes = {(tuple(abs(int(v)) for v in np.array(armorfit.DIRS[a["fwd"]])),
               int(np.dot(cells_of(a)[0], np.abs(np.array(armorfit.DIRS[a["fwd"]]))))) for a in sunny}
    planes0 = set(planes)                                  # the design's own sun planes, before any is added
    dirs = list(NEIGH)                                     # every outer surface: its normal

    def surface_of(a):
        """The outer surface a placed sun block is on: the normal pointing away from what holds it."""
        fv = np.array(armorfit.DIRS[a["fwd"]])
        for sgn in (1, -1):
            if any(tuple(int(x) for x in np.array(c) - fv * sgn) in site.occ for c in cells_of(a)):
                return tuple(int(x) for x in fv * sgn)
        return tuple(int(x) for x in fv)
    own_surface = collections.Counter(surface_of(a) for a in sunny)
    # sun zones: the design's clusters; additions shared evenly between them (as many as each held), unless
    # --sun-zone weights one (the owner, 2026-10-02: "evenly distributed unless knobs control a zone")
    zrows = sun_zones(site.anchors, site.f, site.u, site.r, site.gi)
    zone_of_id = {i: z["name"] for z in zrows for i in z["ids"]}
    zone_own = {z["name"]: z["count"] for z in zrows}
    zweight = sun_zone_weights(site.ctx.get("auto"))
    added_in = collections.Counter()

    def zone_at(cells, across):
        for c in cells:
            for v in across:
                o = sun_cells.get((c[0] + v[0], c[1] + v[1], c[2] + v[2]))
                if o is not None and id(o) in zone_of_id:
                    return zone_of_id[id(o)]
        return None
    # its sign on a surface: as the design's own (the III: up on the roof, down underneath), else outward
    outward = {}
    for a in sunny:
        n = surface_of(a)
        fv = tuple(int(v) for v in np.array(armorfit.DIRS[a["fwd"]]))
        outward.setdefault(n, collections.Counter())[fv == n] += 1
    prior = _corpus_facings()
    # the design's own way: when most of its sun blocks hang in arrays (nothing solid behind them: 44 % across the
    # corpus), a new one may hang too, edge to edge with its own row (never alone, never off another kind)
    def held(a):
        fv = np.array(armorfit.DIRS[a["fwd"]])
        return any(tuple(int(x) for x in np.array(c) - fv * sg) in site.occ and
                   tuple(int(x) for x in np.array(c) - fv * sg) not in sun_cells for c in cells_of(a) for sg in (1, -1))
    hanging = bool(sunny) and sum(1 for a in sunny if not held(a)) * 2 > len(sunny)

    why = collections.Counter()

    cell_memo = {}                                         # (cell, facing) -> refusal or whether held; reset a step

    def cell_check(c, fwd, face):
        """One cell of a sun block facing fwd, as the site stands this step: a refusal, or True/False (held by a
        solid face behind). Shared by every candidate that covers the cell (the scan's cost)."""
        k_ = (c, fwd)
        r = cell_memo.get(k_)
        if r is not None:
            return r
        free_ = site.free_out(c) or edge_ok(c)            # (--sun-edges: an edge piece it may take)
        if c in refused or not free_ or c in keep:
            r = "not free outside" if not free_ else "kept clear: " + keep[c] if c in keep else "refused"
        else:
            ahead = [(c[0] + face[0] * j, c[1] + face[1] * j, c[2] + face[2] * j) for j in range(1, SHADE + 1)]
            if any(not site.free_out(x) for x in ahead):
                r = "shaded"
            else:
                r = None
                for j in range(1, SHADE + 1):               # behind it, up to the first block: a sun block shaded?
                    x_ = (c[0] - face[0] * j, c[1] - face[1] * j, c[2] - face[2] * j)
                    if x_ in sun_cells:
                        if sun_cells[x_]["fwd"] == fwd:      # one facing this way; a panel under a deck faces down,
                            r = "would shade a sun block"    # away from one above: not shaded
                        break
                    if x_ in site.occ:
                        break
                if r is None:
                    behind = (c[0] - face[0], c[1] - face[1], c[2] - face[2])
                    b = blocks_at.get(behind)
                    # held by a solid face: a block (not another sun block) whose face toward it is whole (air.seals)
                    r = bool(b is not None and behind not in sun_cells and b.lib.get("family") in SUN_SUPPORT
                             and air_mod.seals(b, behind, tuple(face)))
        cell_memo[k_] = r
        return r

    first_why = collections.Counter()                     # (--sun-place: why its first place refused them)

    def place_ok(mn, fwd, upd, taken):
        if not places:
            return _place_ok(mn, fwd, upd, taken)
        w0 = collections.Counter(why)
        r_ = _place_ok(mn, fwd, upd, taken)
        if r_ is None and place_rank(cells_of({"key": key, "min": list(mn), "fwd": fwd, "up": upd}),
                                     tuple(int(v) for v in armorfit.DIRS[fwd])) == len(places):
            first_why.update(why - w0)
        return r_

    def _place_ok(mn, fwd, upd, taken):
        cells = cells_of({"key": key, "min": list(mn), "fwd": fwd, "up": upd})
        face = tuple(int(v) for v in armorfit.DIRS[fwd])
        backed = 0
        for c in cells:
            if c in taken:
                why["taken"] += 1
                return None
            r = cell_check(c, fwd, face)
            if isinstance(r, str):
                why[r] += 1
                return None
            if any((c[0] + face[0] * j, c[1] + face[1] * j, c[2] + face[2] * j) in taken for j in range(1, SHADE + 1)):
                why["shaded"] += 1
                return None
            backed += r
        face = np.array(face)
        fwd_now[0] = fwd
        if point == "out" and backed < SUPPORT * len(cells) and end_held(cells, face):
            backed = len(cells)                           # (--sun-point out: held by its inner end, as a fin)
        held_of[tuple(cells)] = backed >= SUPPORT * len(cells)
        backed_of[tuple(cells)] = backed
        if backed < SUPPORT * len(cells):
            across = [v for v in NEIGH if np.dot(v, face) == 0]
            in_row = any(sun_cells.get((c[0] + v[0], c[1] + v[1], c[2] + v[2]), {}).get("key") == key and
                         sun_cells[(c[0] + v[0], c[1] + v[1], c[2] + v[2])]["fwd"] == fwd for c in cells for v in across)
            fwd_now[0] = fwd
            if not (hanging and in_row) and not (in_row and winged(cells)):
                why["not held by solid faces" + ("" if wings else " (--sun-wings lets a row hang outward)")] += 1
                return None
        return cells

    def end_held(cells, face):
        """--sun-point out (the owner, 2026-11-19: the farms "pointing outward instead of hugging the hull"): a long
        block lying across the ship, its inner end against a solid face of the hull (a block whose face toward it
        seals, as a held face does), or its inner cell held from behind, stands out from the hull as a fin, held
        there."""
        ext = [max(int(np.dot(c, v)) for c in cells) - min(int(np.dot(c, v)) for c in cells) for v in (rvec, fvec)]
        if ext[0] <= ext[1]:
            return False
        inner = min(cells, key=lambda c: abs(int(np.dot(c, rvec))))
        if cell_check(inner, fwd_now[0], tuple(int(x) for x in face)) is True:
            return True                                   # (its inner cell on a solid face behind it)
        s_ = 1 if np.dot(inner, rvec) > 0 else -1
        n_ = tuple(int(x) for x in np.array(inner) - s_ * rvec)
        a_ = site.occ.get(n_)                             # (the build as it stands: a relocated block's shell)
        if a_ is None and feed_gap(cells) == n_ and any(
                (n_[0] + v[0], n_[1] + v[1], n_[2] + v[2]) in site.occ and (n_[0] + v[0], n_[1] + v[1], n_[2] + v[2])
                not in sun_cells for v in NEIGH):
            feed_held[tuple(cells)] = n_                  # (a gap against the hull: held by its feed's first piece,
            return True                                   # which its route must lay there, or the place isn't it)
        if a_ is None or n_ in sun_cells:
            return False
        b_ = blocks_at.get(n_)
        if b_ is not None and b_.key == a_["key"]:        # (the design's own block: its face as the model reads it)
            return b_.lib.get("family") in SUN_SUPPORT and air_mod.seals(b_, n_, tuple(int(x) for x in s_ * rvec))
        return a_["key"].split("/")[-1] in ("LargeBlockArmorBlock", "LargeHeavyBlockArmorBlock")   # (a cube placed)

    def feed_gap(cells):
        """--sun-point out: a long block with conveyor ports lying across the ship, the free cell just inward of its
        inner end (a gap between it and the hull): its feed's first piece goes there; None where there's none."""
        if point != "out" or not d.get("conveyor_ports"):
            return None
        ext = [max(int(np.dot(c, v)) for c in cells) - min(int(np.dot(c, v)) for c in cells) for v in (rvec, fvec)]
        if ext[0] <= ext[1]:
            return None
        inner = min(cells, key=lambda c: abs(int(np.dot(c, rvec))))
        s_ = 1 if np.dot(inner, rvec) > 0 else -1
        n_ = tuple(int(x) for x in np.array(inner) - s_ * rvec)
        return n_ if n_ not in site.occ and n_ not in sun_cells and site.free_out(n_) else None

    def winged(cells):
        """A wing (--sun-wings N, the IIIc's widened decks): the row hangs outward from itself, sideways, in the plane of
        one of the design's own sun rows, at most N cells past the hull's side; every cell hangs off the row or the
        hull just inward of it (never lengthwise past the row, never alone)."""
        if not wings:
            return False
        fa = np.abs(np.array(armorfit.DIRS[fwd_now[0]]))
        if (tuple(int(v) for v in fa), int(np.dot(cells[0], fa))) not in planes0:
            return False                                   # in the plane of one of the design's own rows
        cs = set(cells)
        for c in cells:
            s_ = 1 if np.dot(c, rvec) > 0 else -1
            d_ = int(np.dot(c, rvec)) * s_ - side_bound[s_]
            if d_ > wings:
                return False
            if ends == "stepped" and d_ > col_w:          # a column farther out: a panel shorter at each end
                ext = row_extent.get((tuple(int(v) for v in fa), int(np.dot(cells[0], fa)), s_))
                j = (d_ - 1) // col_w
                al = int(np.dot(c, fvec))
                if ext is None or not (ext[0] + j * col_l <= al <= ext[1] - j * col_l):
                    return False
            inward = tuple(int(x) for x in np.array(c) - s_ * rvec)
            if not (inward in sun_cells or inward in cs or inward in site.original):
                return False
        return True

    from . import routing as routing_mod

    def plugged(mn, fwd, upd):
        """Every conveyor port faces a block it can join through: hull plating (swapped for a duct) or a port (the
        IIIc's farms sit against the hull, so their ports meet it: no conveyor over the outside)."""
        ports = routing_mod.ports_of({"key": key, "min": list(mn), "fwd": fwd, "up": upd})
        if not ports:
            return True
        for cell, v, _ in ports:
            f = (cell[0] + v[0], cell[1] + v[1], cell[2] + v[2])
            b = site.occ.get(f)
            if f in sun_cells:
                return False
            if b is None:
                # a feed junction on the deck at the port: it must turn straight into the hull, or meet a port beside
                # it (another farm's feed junction: the 6-cell III variant's algae farms lie beside the oxygen farms'
                # feeds, and were sent off the rows when only plating counted)
                def joins_at(n):
                    q = (f[0] + n[0], f[1] + n[1], f[2] + n[2])
                    x = site.occ.get(q)
                    if x is None:
                        return False
                    if routing_mod.plating(site, x, q):
                        return True
                    return any(pc == q and pv == (-n[0], -n[1], -n[2]) for pc, pv, _ in routing_mod.ports_of(x))
                if not site.free_out(f) or not any(joins_at(n) for n in NEIGH):
                    return False
                continue
            meets = any(pc == f and pv == (-v[0], -v[1], -v[2]) for pc, pv, _ in routing_mod.ports_of(b))
            laid = (b.get("stage") == "networks" and len(cells_of(b)) == 1
                    and b["key"].split("/")[0] in ("Conveyor", "ConveyorConnector"))
            if not meets and not laid and not routing_mod.plating(site, b, f):
                return False                              # neither a port nor plating a duct can replace (a route
                                                          # this build laid there: its piece made a junction, as the
                                                          # router joins a port behind it: Site._connect)
        return True

    wings = sun_wings(site.ctx.get("auto"))
    ends = sun_wing_ends(site.ctx.get("auto"))
    surfaces = sun_surfaces(site.ctx.get("auto"), target)
    places_all = sun_places(site.ctx.get("auto"), target)
    places = [p for p in places_all if not p.startswith("not-")]
    avoid = [p[4:] for p in places_all if p.startswith("not-")]
    point = sun_point(site.ctx.get("auto"), target)
    edges = sun_edges(site.ctx.get("auto"), target)
    rooms_ = getattr(site, "rooms", ()) or ()

    def edge_ok(c):
        """--sun-edges: the cell holds an edge piece a sun block may take (see sun_edges)."""
        if not edges or c in sun_cells:
            return False
        a_, b_ = site.occ.get(c), blocks_at.get(c)
        if a_ is None or b_ is None or b_.key != a_["key"] or len(cells_of(a_)) != 1:
            return False
        if b_.lib.get("family") not in ("light armour", "heavy armour") or b_.subtype in (
                "LargeBlockArmorBlock", "LargeHeavyBlockArmorBlock", "SmallBlockArmorBlock", "SmallHeavyBlockArmorBlock"):
            return False
        n6 = [(c[0] + v[0], c[1] + v[1], c[2] + v[2]) for v in NEIGH]
        return not any(x in rooms_ for x in n6) and any(site.free_out(x) for x in n6)

    def take_edges(cells):
        """--sun-edges: the edge pieces under a sun block's cells removed before it's placed."""
        for c in cells:
            if edge_ok(c):
                site.remove(site.occ[c], changes)
    fvec = next(np.array(v) for v in NEIGH if site.ship(np.array(v)) == "forward")
    t_cells = cells_of({"key": key, "min": [0, 0, 0], "fwd": "Up", "up": "Forward"})    # a panel lying flat, along
    col_w = max(1, len({c[0] for c in t_cells}))                                         # across: its width
    col_l = max(1, len({c[2] for c in t_cells}))                                         # along: its length
    row_extent = {}                                        # (plane axis, level, side) -> along span of its held rows

    def extents():
        row_extent.clear()
        for c, a in sun_cells.items():
            fa_ = tuple(int(abs(v)) for v in armorfit.DIRS[a["fwd"]])
            s_ = 1 if np.dot(c, rvec) > 0 else -1
            if int(np.dot(c, rvec)) * s_ > side_bound[s_]:
                continue                                   # a wing cell: the rows are what the hull holds
            k_ = (fa_, int(np.dot(c, fa_)), s_)
            al = int(np.dot(c, fvec))
            lo_, hi_ = row_extent.get(k_, (al, al))
            row_extent[k_] = (min(lo_, al), max(hi_, al))
    rvec = next(np.array(v) for v in NEIGH if site.ship(np.array(v)) == "right")
    side_bound = {s_: max(int(np.dot(c, rvec)) * s_ for c in site.original) for s_ in (1, -1)}
    hull_ = [c for c in site.original if c not in sun_cells]
    neck = waist(hull_, fvec, rvec, next(np.array(v) for v in NEIGH if site.ship(np.array(v)) == "up")) \
        if "neck" in places + avoid else set()
    side_at = {}                                          # (station, side) -> the hull's outermost column there
    if "flanges" in places + avoid:
        for c in hull_:
            k_ = (int(np.dot(c, fvec)), 1 if np.dot(c, rvec) > 0 else -1)
            side_at[k_] = max(side_at.get(k_, 0), abs(int(np.dot(c, rvec))))

    def is_place(p, cells, n, touch=False):
        """Whether a place's cells are on a --sun-place place: the neck (every cell at the waist's stations; touch:
        any, as a not-PLACE keeps a block off it wholly), the flanges (on top or underneath, in the hull's two
        outermost columns at its stations: a flange's deck), or a surface."""
        surf = SURFACE_OF.get(site.ship(np.array(n)))
        if p == "neck":
            return bool(neck) and (any if touch else all)(int(np.dot(c, fvec)) in neck for c in cells)
        if p == "flanges":
            return surf in ("top", "bottom") and all(
                abs(int(np.dot(c, rvec))) >= side_at.get((int(np.dot(c, fvec)), 1 if np.dot(c, rvec) > 0 else -1),
                                                         10 ** 6) - 1 for c in cells)
        return p == surf

    def place_rank(cells, n):
        """--sun-place: the first place listed that this one is, its rank from the top (higher first); 0 where none
        is."""
        for i, p in enumerate(places):
            if is_place(p, cells, n):
                return len(places) - i
        return 0

    def pointing(cells):
        """--sun-point: 1 where a long block's length points as asked (out: across the ship; along: its length)."""
        if point is None:
            return 0
        ext = [max(int(np.dot(c, v)) for c in cells) - min(int(np.dot(c, v)) for c in cells) for v in (rvec, fvec)]
        if ext[0] == ext[1]:
            return 0
        return int((ext[0] > ext[1]) == (point == "out"))
    held_of = {}
    feed_held = {}                                         # a place held by its feed: the cell its route must fill
    backed_of = {}                                         # a place's cells held by solid faces: more is less overhang
    added_on = collections.Counter()                       # sun blocks added a surface (its outward normal)
    fwd_now = [None]
    up_now = [None]                                        # the orientation being scored (score: aligned)

    def score(cells, fwd, n, plug=True):
        face = tuple(int(v) for v in np.array(armorfit.DIRS[fwd]))
        across = [v for v in NEIGH if np.dot(v, n) == 0]
        row = sum(1 for c in cells for v in across if (c[0] + v[0], c[1] + v[1], c[2] + v[2]) in sun_cells
                  and sun_cells[(c[0] + v[0], c[1] + v[1], c[2] + v[2])]["key"] == key        # the same block's row
                  and tuple(int(x) for x in np.array(armorfit.DIRS[sun_cells[(c[0] + v[0], c[1] + v[1], c[2] + v[2])]["fwd"]])) == face)
        axis = tuple(abs(int(v)) for v in n)
        level = (axis, int(np.dot(cells[0], axis))) in planes
        beside = sum(1 for c in cells for v in across if (c[0] + v[0], c[1] + v[1], c[2] + v[2]) in sun_cells)
        # shared between the surfaces the design's own sun blocks use, as they share them (its top and bottom
        # decks: one more where fewest were added for what it had); none of its own there: last
        z = zone_at(cells, across)
        w = zweight.get(z, zweight.get("all", 1.0)) if z else 0.0
        if z and w > 0:                                    # one more where fewest were added for what it held
            share = -(added_in[z] + 1) / (zone_own[z] * w)
        else:
            share = -(added_on[n] + 1) / own_surface[n] - 1e6 if own_surface.get(n) else -1e9
        # among places that continue a row equally: the one lying as the row's blocks lie (a panel lengthwise in a
        # lengthwise row, not turned across it), then the one more of which the hull holds (less overhang)
        ups = {sun_cells[x]["up"] for c in cells for v in across
               if (x := (c[0] + v[0], c[1] + v[1], c[2] + v[2])) in sun_cells and sun_cells[x]["key"] == key}
        axis_of = lambda d: tuple(abs(int(v)) for v in armorfit.DIRS[d])            # noqa: E731
        aligned = 0
        if ups and up_now[0] is not None:
            aligned = 2 if up_now[0] in ups else int(any(axis_of(u_) == axis_of(up_now[0]) for u_ in ups))
        if not aligned:
            # beside another kind's row (a farm beside the solar panels): lying along it, its long side with theirs
            def long_axis(cs):
                ext = [max(c[i] for c in cs) - min(c[i] for c in cs) for i in range(3)]
                return int(np.argmax(ext)) if max(ext) > min(e for e in ext if True) else None
            mine = long_axis(cells)
            near = {id(sun_cells[x]): sun_cells[x] for c in cells for v in across
                    if (x := (c[0] + v[0], c[1] + v[1], c[2] + v[2])) in sun_cells}
            if mine is not None and any(long_axis(cells_of(a_)) == mine for a_ in near.values()):
                aligned = 1
        return (plug, place_rank(cells, n), pointing(cells), preferred(cells, n), held_of.get(tuple(cells), True),
                share, row > 0, row, aligned,
                backed_of.get(tuple(cells), 0), beside > 0, own_surface.get(n, 0), level,
                prior.get(site.ship(np.array(n)), 0))

    def preferred(cells, n):
        """On one of the design's own sun planes, beside a sun block (its rows: the IIIc's farms on the flange decks
        beside the panels). A moulded stretch grows the hull until every added one is (reproduce.FIT)."""
        axis = tuple(abs(int(v)) for v in n)
        across = [v for v in NEIGH if np.dot(v, n) == 0]
        return (axis, int(np.dot(cells[0], axis))) in planes0 and any(
            (c[0] + v[0], c[1] + v[1], c[2] + v[2]) in sun_cells for c in cells for v in across)

    added, taken, off = 0, set(), 0
    refused = set()
    rooms_before = len(air_mod.analyse(_model(site))["rooms"])

    def sealed_cells():
        """Cells of sealed rooms as the site stands: a conveyor route that swaps hull plating for a duct air passes
        opens a room to space, and this drops."""
        a_ = air_mod.analyse(_model(site))
        lived = getattr(site, "lived", None)              # (people's rooms: a void's seal doesn't matter)
        return sum(len(r_) for r_, s_ in zip(a_["rooms"], a_["sealed"]) if s_ and (lived is None or r_ & lived))
    sealed_before = sealed_cells()
    import time as _time
    from .. import trace
    short = None
    while have + added < want:
        cell_memo.clear()                                  # the site changed: what a cell allows may have too
        extents()
        cands = []
        _t0 = _time.time()
        edge_seeds = [c for c in site.occ if edge_ok(c)] if edges else []
        for f in dirs:
            n = tuple(f)
            if surfaces is not None and SURFACE_OF.get(site.ship(np.array(n))) not in surfaces:
                continue                                   # --sun-surfaces: not on this one
            sign = 1 if sum(outward.get(n, {}).values()) == 0 or outward[n][True] >= outward[n][False] else -1
            fwd = VEC2DIR[tuple(x * sign for x in n)]
            surface = {c for c in site.occ if site.free_out(tuple(c[i] + n[i] for i in range(3)))}
            for u2 in [v for v in NEIGH if np.dot(v, n) == 0]:
                upd = VEC2DIR[tuple(u2)]
                offs = cells_of({"key": key, "min": [0, 0, 0], "fwd": fwd, "up": upd})
                seeds = [tuple(sc[i] + f[i] for i in range(3)) for sc in surface]
                if edges:                                   # (--sun-edges: an edge piece's cell seeds a place too)
                    seeds += edge_seeds
                if wings:                                   # wing cells hang beside a row: nothing under them
                    seeds += [tuple(int(x) for x in np.array(c) + s_ * rvec * j) for c in sun_cells
                              for s_ in (1, -1) for j in range(1, wings + 1)]
                for c0 in dict.fromkeys(seeds):
                    for o in offs:
                        mn = tuple(c0[i] - o[i] for i in range(3))
                        cells = place_ok(mn, fwd, upd, taken)
                        if cells is None:
                            continue
                        if avoid and any(is_place(p_, cells, n, True) for p_ in avoid):
                            why["--sun-place not-" + next(p_ for p_ in avoid if is_place(p_, cells, n, True))] += 1
                            continue
                        if zweight:
                            z0 = zone_at(cells, [v for v in NEIGH if np.dot(v, n) == 0])
                            if z0 and zweight.get(z0, zweight.get("all", 1.0)) == 0:
                                why["--sun-zone %s=0" % z0] += 1
                                continue
                        up_now[0] = upd
                        cands.append((score(cells, fwd, n, plugged(mn, fwd, upd)), mn, fwd, upd, cells))
        if not cands:
            trace.t(1, "sun", "%s: no place left; refusals: %s", target, why.most_common(8))
            short = ("no more room for %s in the sun after adding %d: %d of %d (a sun block lies flush on an outer "
                     "surface, half its cells on solid faces, %d cells of open sky in front, clear of exhaust, tools, "
                     "connectors, turrets and doors; more needs the hull's frame to grow: a moulded stretch carries the "
                     "hull's runs; a sun tracker on a rotor is a module)" % (target, added, have + added, want, SHADE))
            break                                          # short of the target: what was placed is still warned of
        cands.sort(key=lambda x: x[0], reverse=True)
        from .. import trace
        trace.t(1, "sun", "%s: step %d of %d, %d candidate places (%.1f s to find)", target, have + added + 1, want,
                len(cands), _time.time() - _t0)
        if trace.on(2):
            trace.t(2, "sun", "refusals so far: %s", why.most_common(6))
        seen, fallback, done = set(), None, False
        for _, mn, fwd, upd, cells in cands:
            if (mn, fwd, upd) in seen:
                continue
            seen.add((mn, fwd, upd))
            if len(seen) > ROUTE_TRIES and fallback is not None:
                break
            if trace.on(2) and len(seen) % 20 == 0:
                trace.t(2, "sun", "%d places tried; refusals: %s", len(seen), why.most_common(4))
            if len(seen) > MAX_TRIES:
                why["tried %d places, none kept the air and found a route" % MAX_TRIES] += 1
                break                                     # each try runs the air analysis: never all of thousands
            group = [(mn, fwd, upd)]
            if symmetric and have + added + 2 <= want:
                m_cells = [site.mirror_cell(c) for c in cells]
                zm = zone_at(m_cells, [v for v in NEIGH if np.dot(v, np.array(armorfit.DIRS[fwd])) == 0]) if zweight else None
                if zm and zweight.get(zm, zweight.get("all", 1.0)) == 0:
                    m_cells = cells                       # --sun-zone ZONE=0: its mirror twin isn't added there
                mk, mf, mu, _ = symmetry.mirror_orientation(key, fwd, upd, "XYZ"[site.axis])
                if mk == key and not set(m_cells) & set(cells):
                    m_min = tuple(min(c[i] for c in m_cells) for i in range(3))
                    if place_ok(m_min, mf, mu, taken | set(cells)) is not None:
                        group.append((m_min, mf, mu))
            extra_group = None
            for ax_, pl_ in (getattr(site, "extra_mirrors", ()) if symmetric else ()):
                # the owner's other mirror axes (the III's top and bottom): the group's image across each, where it
                # is the same block, fits, and the target takes them all
                grown_ = list(extra_group or group)
                held = {c for mn_, f_, u_ in grown_ for c in cells_of({"key": key, "min": list(mn_), "fwd": f_, "up": u_})}
                for mn_, f_, u_ in list(grown_):
                    cs = cells_of({"key": key, "min": list(mn_), "fwd": f_, "up": u_})
                    im = [site.mirror_cell(c, ax_, pl_) for c in cs]
                    if set(im) & held:
                        continue
                    i_min = tuple(min(c[i] for c in im) for i in range(3))
                    # the game's mirror of the pose first (its symmetry tool's); where that doesn't fit (a farm's
                    # definition turns it to face the hull), the pose reflected: the same block, facing out of the
                    # mirrored surface (a top deck's farm facing down from the bottom deck)
                    ik, if_, iu_, _ = symmetry.mirror_orientation(key, f_, u_, "XYZ"[ax_])
                    poses = ([(if_, iu_)] if ik == key else []) + [_reflect_pose(f_, u_, ax_)]
                    for pf, pu in poses:
                        if place_ok(i_min, pf, pu, taken | held) is not None:
                            grown_.append((i_min, pf, pu))
                            held |= set(im)
                            break
                if len(grown_) > len(extra_group or group) and have + added + len(grown_) <= want:
                    extra_group = grown_
            # with the owner's other mirror axes: the group with its images first, then without them at the same
            # place (an image may find no route: the III's lower inside isn't its upper's mirror), then the next place
            tries_ = [extra_group, group] if extra_group is not None else [group]
            if len(group) > 1:                            # a pair that can't be fed as one: the one block alone
                tries_.append(group[:1])
            ok_here = False
            for group in tries_:
                state, mark = site.snapshot(), len(changes)
                placed_now = []
                for mn_, f_, u_ in group:
                    take_edges(cells_of({"key": key, "min": list(mn_), "fwd": f_, "up": u_}))
                    a = _place(tmpl, key, mn_, f_, u_, site, fresh_id=True)
                    a["order"] = 2_600_000 + len(changes)
                    site.add(a, changes)
                    placed_now.append(a)
                feeds_ = {c_ for mn_, f_, u_ in group for c_ in [feed_gap(cells_of(
                    {"key": key, "min": list(mn_), "fwd": f_, "up": u_}))] if c_ is not None}
                rooms_ = air_mod.analyse(_model(site))["rooms"]
                gaps_ = [r_ for r_ in rooms_ if feeds_ and {tuple(int(v) for v in c_) for c_ in r_} <= feeds_]
                if len(rooms_) - len(gaps_) > rooms_before:   # (a gap its feed's first piece fills: not a pocket)
                    site.restore(state)                       # it sealed off a pocket of air
                    del changes[mark:]
                    why["would seal off a pocket of air"] += 1
                    continue
                # a piece with conveyor ports: joined through the hull's inside, a short way, or this place isn't it
                # (no conveyors sprawling over the outside: the owner)
                if d.get("conveyor_ports"):
                    from .adjust import _joins
                    joins = _joins(site, "main", key)
                    inside_only = site.conveyor_outside != "allow"
                    # each in turn, its route laid before the next is routed (a mirror twin may join its twin's feed)
                    feeds0 = set(site.feeds)
                    routes = []
                    for i_, a in enumerate(placed_now):
                        if i_:                                # (what the first one's route laid joins the network too)
                            joins = _joins(site, "main", key)
                        r = site.connect(a, joins, t, outside=not inside_only, max_len=SUN_ROUTE, feed=True) if joins else None
                        routes.append(r)
                        if r is None:
                            break
                        site.feeds.update(c for p in r[0] for c in cells_of(p) if not site.inside(c))
                        site.apply_route(r, changes)
                    unfed = [c_ for mn_, f_, u_ in group for c_ in [feed_held.get(tuple(cells_of(
                        {"key": key, "min": list(mn_), "fwd": f_, "up": u_})))] if c_ is not None and c_ not in site.occ]
                    unfed += [tuple(int(v) for v in c_) for r_ in gaps_ for c_ in r_
                              if tuple(int(v) for v in c_) not in site.occ]   # (a gap left closed: a pocket after all)
                    if unfed and not any(r is None for r in routes):
                        site.restore(state)               # held by a feed its route didn't lay: it would join nothing
                        del changes[mark:]
                        site.feeds = feeds0
                        why["held only by its feed, which its route didn't take"] += 1
                        continue
                    if any(r is None for r in routes):
                        if fallback is None and not any(feed_held.get(tuple(cells_of(
                                {"key": key, "min": list(mn_), "fwd": f_, "up": u_}))) for mn_, f_, u_ in group):
                            fallback = group
                        site.restore(state)
                        del changes[mark:]
                        site.feeds = feeds0
                        why["no short conveyor route through the inside"] += 1
                        continue
                    if any(routes) and sealed_cells() < sealed_before:
                        if fallback is None and not any(feed_held.get(tuple(cells_of(
                                {"key": key, "min": list(mn_), "fwd": f_, "up": u_}))) for mn_, f_, u_ in group):
                            fallback = group
                        site.restore(state)
                        del changes[mark:]
                        site.feeds = feeds0
                        why["its conveyor route opened a room to space"] += 1
                        continue
                ok_here = True
                break
            if ok_here:
                done = True
                break
        if not done:
            if fallback is None:
                short = ("no place for %s in the sun after adding %d: %d of %d (every place either sealed off a pocket "
                         "of air or found no conveyor route)" % (target, added, have + added, want))
                break
            placed_now = []                               # the best place: over the outside if the policy avoids
            for mn_, f_, u_ in fallback:                  # rather than forbids it, else worked by hand (said so)
                take_edges(cells_of({"key": key, "min": list(mn_), "fwd": f_, "up": u_}))
                a = _place(tmpl, key, mn_, f_, u_, site, fresh_id=True)
                a["order"] = 2_600_000 + len(changes)
                site.add(a, changes)
                placed_now.append(a)
                from .adjust import _joins
                joins = _joins(site, "main", key) if d.get("conveyor_ports") else None
                r = site.connect(a, joins, t, outside=True) if joins and site.conveyor_outside == "avoid" else None
                if r:
                    st_, mk_ = site.snapshot(), len(changes)
                    site.apply_route(r, changes)
                    if sealed_cells() < sealed_before:        # the route would open a room to space: by hand instead
                        site.restore(st_)
                        del changes[mk_:]
                        r = None
                if not r and joins:
                    site.notes.append("%s at %s: no conveyor route through the hull's inside within %d cells (it works "
                                      "by hand; conveyors outside: %s)" % (key.split("/", 1)[1], tuple(a["min"]),
                                                                            SUN_ROUTE, site.conveyor_outside))
        trace.t(1, "sun", "%s: placed %s after %d tries", target, [tuple(a["min"]) for a in placed_now], len(seen))
        for a in placed_now:
            added_on[surface_of(a)] += 1
            fa_z = np.array(armorfit.DIRS[a["fwd"]])
            z_ = zone_at(cells_of(a), [v for v in NEIGH if not np.dot(v, fa_z)])
            if z_:
                added_in[z_] += 1
                zone_of_id[id(a)] = z_                    # it joins its zone: rows continue it
        for a in placed_now:
            fa_ = np.array(armorfit.DIRS[a["fwd"]])
            if places:                                     # (--sun-place: its first place the preferred one)
                off += place_rank(cells_of(a), tuple(int(v) for v in fa_)) < len(places)
            else:
                off += not preferred(cells_of(a), tuple(int(v) for v in fa_))
            taken.update(cells_of(a))
            for c in cells_of(a):
                sun_cells[c] = a
            fa = np.abs(np.array(armorfit.DIRS[a["fwd"]]))
            planes.add((tuple(int(v) for v in fa), int(np.dot(cells_of(a)[0], fa))))
            added += 1
    site.notes.append("placed %d %s (%s) on the hull in the sun" % (added, target, key.split("/", 1)[1]))
    if ends in ("angled", "stepped") and wings and key in CORNERS:
        n_c = _corner_wings(site, changes, key, rvec, fvec, side_bound, tmpl)
        if n_c:
            site.notes.append("%s wing ends: %d panels cut on the diagonal (corner panels)" % (ends, n_c))
    from .adjust import count_fix, fit_fix, fix

    def wings_fix(now_):
        if now_ >= WINGS_FIX * 2:
            return None
        n_ = max(WINGS_FIX, now_ + WINGS_FIX)
        return fix("Let the sun rows hang outward as wings, %d cells past the hull's sides (as the IIIc's decks)" % n_,
                   {"sun_wings": n_}, "--sun-wings %d" % n_, True)
    if places:                                            # (--sun-place: its first place, and what refused it)
        first = places[0]
        k_ = int(np.argmax(np.abs(fvec)))                 # (the design's own stations: its length axis's coordinate)
        raw_ = sorted(int(t * fvec[k_]) for t in neck)
        if first != "neck":
            where_ = "the %s" % first
        elif neck:
            where_ = "the neck (the hull's waist: stations %d..%d along %s)" % (raw_[0], raw_[-1], "xyz"[k_])
        else:
            where_ = "the neck (none: no station narrower than the hull fore and aft)"
        site.warn_off(off, added, "%s (%s)" % (target, key.split("/", 1)[1]),
                      "on %s, as --sun-place asks first" % where_,
                      ["room there (refused: %s)" % ", ".join("%s, %d" % kv for kv in first_why.most_common(3)) if first_why else
                       "room there (no place to try)",
                       "a sun block is held by a solid face behind half its cells (armour, a wall whose face seals: "
                       "a passage's open side doesn't)",
                       "another first place (--sun-place KIND=%s)" % "+".join(places[1:] + places[:1])],
                      fixes=[count_fix(target, int(round(have + added - off)), int(round(have)))])
        return short
    site.warn_off(off, added, "%s (%s)" % (target, key.split("/", 1)[1]),
                  "beside the design's own sun blocks, on their planes (the flange decks' rows)",
                  ["wings: the rows hang outward past the hull's sides (--sun-wings N)",
                   "a longer moulded stretch lengthens the rows (--stretch AT:CELLS:moulded; :fit tries up to %d more "
                   "cells until every placement is preferred)" % FIT_DEFAULT,
                   "fewer of them, or fewer solar panels sharing the rows (--target %s=..., --keep without solar)" % target,
                   "place them by hand (manual placement, phase 7)"],
                  fixes=[wings_fix(wings), fit_fix(recommended=not wings_fix(wings)), count_fix(target, int(round(have + added - off)), int(round(have)))])
    return short


FIT_DEFAULT = 4                      # reproduce.FIT: the stations :fit may add
WINGS_FIX = 2                        # the wing a warning's fix offers: one large panel's width (the IIIc's)


SUN_KIND = {"solar panels": "solar", "algae farms": "algae", "oxygen farms": "oxygen"}
SURFACE_OF = {"up": "top", "down": "bottom", "left": "sides", "right": "sides", "forward": "ends", "back": "ends"}
WING_ENDS = ("square", "angled", "stepped")
CORNERS = {"SolarPanel/LargeBlockColorableSolarPanel": ("SolarPanel/LargeBlockColorableSolarPanelCorner",
                                                       "SolarPanel/LargeBlockColorableSolarPanelCornerInverted")}


def _corner_wings(site, changes, key, rvec, fvec, side_bound, tmpl):
    """Wing ends cut on the diagonal (--sun-wing-ends angled|stepped): in each wing column (the panels past the hull's
    side, on one plane and side, at one distance out), the panels at its fore and aft ends become corner panels, up
    toward their end, the mirrored kind as the side, the facing and the end ask (the IIIc's). Only panels lying
    along the ship (their Up fore or aft): the corner's footprint is theirs. How many were cut."""
    corner, inverted = CORNERS[key]
    fname = VEC2DIR[tuple(int(v) for v in fvec)]
    bname = VEC2DIR[tuple(int(-v) for v in fvec)]
    cols = {}
    for a in [a for a in site.anchors if a["grid"] == site.gi and a["key"] == key]:
        if a["up"] not in (fname, bname):
            continue
        cs = cells_of(a)
        s_ = 1 if np.dot(cs[0], rvec) > 0 else -1
        d_ = min(int(np.dot(c, rvec)) * s_ for c in cs) - side_bound[s_]
        if d_ < 1:
            continue                                       # not a wing panel
        fa = tuple(int(abs(v)) for v in armorfit.DIRS[a["fwd"]])
        cols.setdefault((fa, int(np.dot(cs[0], fa)), s_, d_, a["fwd"]), []).append(a)
    n = 0
    for (fa, lvl, s_, d_, fwd), panels in cols.items():
        al = lambda a: max(int(np.dot(c, fvec)) for c in cells_of(a))          # noqa: E731
        ordered = sorted(panels, key=al)
        ends_ = [(ordered[-1], 1)] + ([(ordered[0], -1)] if len(ordered) > 1 else [])
        dsign = 1 if np.dot(np.array(armorfit.DIRS[fwd]), site.u) > 0 else -1
        for a, e in ends_:
            new_key = inverted if s_ * dsign * e > 0 else corner
            up = fname if e > 0 else bname
            site.remove(a, changes)
            b = _place(tmpl, new_key, a["min"], fwd, up, site, fresh_id=True)
            b["order"] = a.get("order", 2_600_000)
            site.add(b, changes)
            n += 1
    return n


SUN_TYPES_ = ("SolarPanel", "OxygenFarm")


def is_sun(a):
    return a["key"].split("/")[0] in SUN_TYPES_ or "AlgaeFarm" in a["key"]


def sun_zones(anchors, f, u, r, gi=None):
    """The design's sun zones: its sun blocks in clusters (sharing a face across their plane, facing the same way),
    named by where they are: the surface (top, bottom, sides, ends: their outward normal) and the side (left, right,
    centre), numbered fore to aft when two share a name. [{name, count, ids}], ids: the anchors' id()s."""
    from ..analyze.shell import ship_dir
    sun = [a for a in anchors if (gi is None or a["grid"] == gi) and is_sun(a)]
    at = {c: a for a in sun for c in cells_of(a)}
    parent = {id(a): id(a) for a in sun}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for c, a in at.items():
        fv = np.array(armorfit.DIRS[a["fwd"]])
        for v in NEIGH:
            if np.dot(v, fv):
                continue
            o = at.get((c[0] + v[0], c[1] + v[1], c[2] + v[2]))
            if o is not None and o is not a and o["fwd"] == a["fwd"]:
                parent[find(id(a))] = find(id(o))
    groups = collections.defaultdict(list)
    for a in sun:
        groups[find(id(a))].append(a)
    rows = []
    for members in groups.values():
        cells = np.array([c for a in members for c in cells_of(a)], float)
        mid = cells.mean(0)
        fv = np.array(armorfit.DIRS[members[0]["fwd"]], float)
        normal = fv if np.dot(fv, u) >= 0 or abs(np.dot(fv, u)) < 0.5 else fv     # the facing is the deck's side
        surf = SURFACE_OF.get(ship_dir(np.rint(normal).astype(int), f, u, r), "sides")
        side = "right" if np.dot(mid, r) > 0.5 else "left" if np.dot(mid, r) < -0.5 else "centre"
        rows.append({"name": "%s-%s" % (surf, side), "count": len(members), "ids": [id(a) for a in members],
                     "along": float(np.dot(mid, f))})
    names = collections.Counter(x["name"] for x in rows)
    for name, n in names.items():
        if n > 1:                                          # fore to aft: name-1, name-2 ...
            for i, x in enumerate(sorted([x for x in rows if x["name"] == name], key=lambda x: -x["along"]), 1):
                x["name"] = "%s-%d" % (name, i)
    return rows


def sun_zone_weights(auto=()):
    """--sun-zone NAME=WEIGHT ("sunzone:<name>=<w>" in auto): a zone's share of additions (1 default, 0 none, 2
    twice its share); NAME all sets every zone's."""
    out = {}
    for x in auto or ():
        if x.startswith("sunzone:"):
            k, _, v = x[8:].partition("=")
            try:
                out[k] = max(0.0, float(v))
            except ValueError:
                pass
    return out


def sun_surfaces(auto, target):
    """The surfaces a kind of sun block may be added on (--sun-surfaces KIND=top+bottom+sides+ends, "sunsurf:<kind|all>=
    ..." in auto; the kind's own over all): a set of top, bottom, sides, ends, or None (any)."""
    kind, out = SUN_KIND.get(target), {}
    for x in auto or ():
        if x.startswith("sunsurf:"):
            k, _, v = x[8:].partition("=")
            out[k] = {s for s in v.split("+") if s in ("top", "bottom", "sides", "ends")}
    return out.get(kind) or out.get("all")


PLACES = ("neck", "flanges", "top", "bottom", "sides", "ends")


def sun_places(auto, target):
    """The places a kind of sun block goes first (--sun-place KIND=neck+sides, "sunplace:<kind|all>=..." in auto; the
    kind's own over all), in order: a list of neck, flanges, top, bottom, sides, ends, or [] (as the design's own); a
    place written not-PLACE is one it never takes (the owner, 2026-11-19: the farms on the neck's flanges, the panels
    moved to the fore and aft flanges: solar=flanges+not-neck)."""
    kind, out = SUN_KIND.get(target), {}
    for x in auto or ():
        if x.startswith("sunplace:"):
            k, _, v = x[9:].partition("=")
            out[k] = [s for s in v.split("+") if s.replace("not-", "", 1) in PLACES]
    return out.get(kind) or out.get("all") or []


def sun_edges(auto, target):
    """--sun-edges KIND=take ("sunedges:<kind|all>=take" in auto): a sun block may take the hull's edge pieces it
    overlaps (a chamfer's slope or corner: armour that isn't a cube, on the outside, no room's air beside it), which go
    (the owner, 2026-11-20: the neck's fifth row of farms "same y/x position and orientation as their neighbors",
    over the production section's end chamfer)."""
    kind, out = SUN_KIND.get(target), {}
    for x in auto or ():
        if x.startswith("sunedges:"):
            k, _, v = x[9:].partition("=")
            out[k] = v == "take"
    return out.get(kind, out.get("all", False))


def sun_point(auto, target):
    """--sun-point KIND=out|along ("sunpoint:<kind|all>=..." in auto; the kind's own over all): a long sun block (a
    farm) lies with its length pointing out from the hull's side (the owner, 2026-11-19: the farms "pointing outward
    instead of hugging the hull") or along the length; None: as its row lies."""
    kind, out = SUN_KIND.get(target), {}
    for x in auto or ():
        if x.startswith("sunpoint:"):
            k, _, v = x[9:].partition("=")
            if v in ("out", "along"):
                out[k] = v
    return out.get(kind) or out.get("all")


def waist(cells, fvec, rvec, uvec):
    """The hull's waist (the owner, 2026-11-19: the farms "in the neck between the fore/aft sections"): the stations
    along the length whose hull (cells: its blocks, not its sun blocks) is narrower than somewhere fore of them
    and somewhere aft of them, so the neck between two wider sections; it follows the hull when a section grows. A
    set of stations (dot with fvec)."""
    ext = {}
    for c in cells:
        t = int(np.dot(c, fvec))
        w, h = int(np.dot(c, rvec)), int(np.dot(c, uvec))
        lo_w, hi_w, lo_h, hi_h = ext.get(t, (w, w, h, h))
        ext[t] = (min(lo_w, w), max(hi_w, w), min(lo_h, h), max(hi_h, h))
    size = {t: (e[1] - e[0], e[3] - e[2]) for t, e in ext.items()}
    ts = sorted(size)
    out = set()
    for i, t in enumerate(ts):
        fore, aft = ts[:i], ts[i + 1:]
        if not fore or not aft:
            continue
        mw_f, mw_a = max(size[x][0] for x in fore), max(size[x][0] for x in aft)
        if size[t][0] < min(mw_f, mw_a):                  # (narrower than the hull both ways: its width the measure;
            out.add(t)                                    # the height alone makes a step, not a waist)
    return out


def sun_wing_ends(auto=()):
    """--sun-wing-ends square|angled|stepped ("sunends:<mode>" in auto): a wing's ends straight, cut on the diagonal by
    corner panels (the IIIc's), or each column farther out a panel shorter at each end, corners at the steps."""
    for x in auto or ():
        if x.startswith("sunends:") and x[8:] in WING_ENDS:
            return x[8:]
    return "square"


def sun_wings(auto=()):
    """--sun-wings N ("sunwings:N" in auto): how far a sun row may hang outward past the hull's side (0: off)."""
    for x in auto or ():
        if x.startswith("sunwings:"):
            try:
                return max(0, int(x.split(":", 1)[1]))
            except ValueError:
                return 0
    return 0
_PRIOR = None


def _corpus_facings():
    """{facing: share} of sun blocks on main grids across the corpus (research/tools/sun_survey.py), else the survey's
    order as of 2026-10-02 (up, down, forward, back, right, left)."""
    global _PRIOR
    if _PRIOR is None:
        import json
        from .. import paths
        f = os.path.join(paths.ROOT, "research", "corpus", "sun_blocks.json")
        counts = {"up": 130, "down": 114, "forward": 67, "back": 62, "right": 53, "left": 40}
        if os.path.exists(f):
            counts = json.load(open(f, encoding="utf-8"))["summary"].get("main: facing") or counts
        total = sum(counts.values()) or 1
        _PRIOR = {k: v / total for k, v in counts.items()}
    return _PRIOR


def add(site, target, want, have, symmetric, t, changes, rooms=None):
    """rooms: only these rooms (indices into site.room_sets) take the pieces (adjust.vents: one vent a room)."""
    if target in SUN:                                    # adding on the outside moves nothing: any tier
        return add_sun(site, target, want, have, symmetric, t, changes)
    if t == "keep":
        return ("furnishing changes a room (its floor takes the %s): the zoning stage's swap tier allows it "
                "(--stage zoning=0.9)" % target)
    key, own = _key_for(site, target)
    if key is None:
        return _no_key(site, target)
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
    visible_irr = target == "irrigation" and "irrigation:visible" in (site.ctx.get("auto") or ())
    walk0 = set(walk)                                     # (the walk as found: extend_walk() sets it)
    passing = {"catwalks", "stairs and ramps", "corridors and passages", "passages", "ladders"}
    irr_tops = set()                                      # the tops of an irrigation row reached from the walk

    def beside_walk(n):                                   # (the walk, or a catwalk this build laid since it was found)
        b_ = site.occ.get(n)
        return n in walk0 or (b_ is not None and lib().get(b_["key"], {}).get("family") in passing)

    def top_free(x):                                      # (free room air: a farm plot fits there)
        return x not in site.occ and x not in site.others and x in room_of

    def plot_top(x):
        """A cell a farm plot can stand in on top of a piece: free room air with the walk beside it."""
        return top_free(x) and any(beside_walk((x[0] + v[0], x[1] + v[1], x[2] + v[2])) for v in sides)

    def extend_walk(w):
        """The walk the pieces stand on, w, with what an irrigation system and its farm plots add (in place)."""
        walk0.clear()
        walk0.update(w)
        if visible_irr:
            # --irrigation visible (the owner, 2026-11-21: "Move the irrigation to the production room where it's
            # visible and put the 2 farm plots directly on top of it"): conveyor-fed, nobody works it by hand, so it may
            # stand on a room's floor off the walk (between machines, below a catwalk's level), the plots on it reached
            # from the walk (a row of them from its end: options() asks one top beside the walk)
            for c_ in list(room_of):
                below_ = tuple(int(c_[i] - up[i]) for i in range(3))
                top_ = tuple(int(c_[i] + up[i]) for i in range(3))
                if c_ not in site.occ and c_ not in site.others and below_ in site.occ and top_free(top_):
                    w.add(c_)
        if target == "farm plots":
            # the top of an irrigation system is floor a plot stands on (the owner, 2026-11-21, "put the 2 farm plots
            # directly on top of it")
            for a_ in site.anchors:
                if a_["grid"] == site.gi and "Irrigation" in a_["key"]:
                    tops_ = [tuple(int(c_[i] + up[i]) for i in range(3)) for c_ in cells_of(a_)]
                    tops_ = [t_ for t_ in tops_ if top_free(t_)]
                    for t_ in tops_:
                        w.add(t_)
                        w.update(n_ for n_ in ((t_[0] + v[0], t_[1] + v[1], t_[2] + v[2]) for v in sides)
                                 if n_ in site.occ and beside_walk(n_))    # (its catwalk: where it's worked)
                    if any(plot_top(t_) for t_ in tops_):
                        irr_tops.update(tops_)            # (a plot on the row's far end is reached from its near one)
        return w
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
    mix_keys = mix_cycle(site.ctx.get("auto"), target, key)

    grown = grown_compartments(site.design)

    cabin_full = set()                                    # cabins (compartments) holding this target already
    for a_ in site.anchors:
        if a_["grid"] == site.gi and counts_as(a_, target):
            for c_ in cells_of(a_):
                g_ = grown.get(tuple(c_))
                if g_ is not None and g_.get("zone") in CABIN_ZONES:
                    cabin_full.add(id(g_))

    def kit_of(z):                                        # a room kind whose kit holds this target takes it too
        return any(t == target for t, _ in ZONE_KITS.get(z, ()))

    def rank(c):
        if rooms is not None:                             # asked for given rooms: those, nowhere else
            return 0 if room_of.get(c) in rooms else None
        g = grown.get(c)
        if g is not None and g.get("zone") in CABIN_ZONES and (id(g) in cabin_full or not kit_of(g["zone"])):
            return None                                   # a cabin holds its kit, one of each: this one has it (or
                                                          # it isn't the cabin's: a crew cryo pod stays out)
        # the food processor in the farm plot's room when there's space (the owner, 2026-11-17), else its galley
        if target == "food processors" and ((g is not None and g.get("zone") == "farm")
                                            or (g is None and c in room_of and labels[room_of[c]] == "farm")):
            return -2
        if g is not None:                                 # a compartment grown onto the hull (grow.py)
            if g["use"] != "spare" and (g["zone"] in (None, zone) or kit_of(g["zone"])):
                return -1                                 # grown for this: first
            if g["use"] == "spare":
                return 0 if g.get("zone") == zone else len(HOSTS) + 1   # its suggested zone's; else bonus floor, last
        lab = labels[room_of[c]] if c in room_of else None
        if lab == zone or kit_of(lab):
            return 0
        return 1 + HOSTS.index(lab) if lab in HOSTS else None

    def zone_id(c):                                       # the zone a cell is in: a grown compartment's, else its room
        g = grown.get(c)
        return ("zone", g.get("zone"), g.get("use")) if g is not None else ("room", room_of.get(c))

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
                if not free and not visible_irr and not (target == "farm plots" and set(cells) <= irr_tops):
                    continue                             # (a visible irrigation system: worked by nobody, conveyor-fed)
                back = tuple(-x for x in armorfit.DIRS["Forward"])
                bv = tuple(int(x) for x in np.rint(R @ np.array(back, float)))
                # a piece kept to one zone first: a cell of it in another zone (a stretch's or grown compartment's) is
                # worth ten, more than anything else (the III variant's irrigation, two cells, hung from the farm into
                # the office); then beside the walkway (six); then a usable port (worth two), then the back to a wall:
                # one score, the room's rank before it
                spill = sum(1 for x in cells if zone_id(x) != zone_id(c))
                # beside the walkway, not in its middle (the owner, 2026-11-17): a piece against the ship's own
                # blocks (not one just placed: a row of pieces down a corridor's middle isn't beside it)
                edge = any((x[0] + v[0], x[1] + v[1], x[2] + v[2]) in site.original and
                           (x[0] + v[0], x[1] + v[1], x[2] + v[2]) not in cells for x in cells for v in sides)
                p_ = ported(f, u, mn)
                if p_ == 2 and retry_rank[0] is not None:
                    continue                             # (placed again for want of a route: only where one can start)
                # a visible irrigation system: the farm plots stand on it, so every cell on top must take one (worth
                # more than anything else)
                tops_ = [tuple(int(x[i] + up[i]) for i in range(3)) for x in cells if np.dot(np.subtract(x, c), up) == 0]
                if visible_irr and any(tuple(int(x[i] - up[i]) for i in range(3)) not in site.occ
                                       for x in cells if np.dot(np.subtract(x, c), up) == 0):
                    continue                             # (on the floor, not hung over empty air)
                tops_bad = 0 if not visible_irr else 20 * sum(1 for x in tops_ if not top_free(x)) + (
                    0 if any(plot_top(x) for x in tops_) else 20)
                out.append((tops_bad + 10 * spill + (0 if edge else 6) + 2 * p_ + (0 if bv in walls else 1), f, u, mn))
        return sorted(out)

    def ported(f, u, mn):
        """A piece with conveyor ports: 0 when one faces a conveyor port or single-cell plating inside the hull (a
        duct may replace it), 1 when only the hull's outer skin (a duct there seals fewer faces than the plating, so
        a route through it often unseals a room), 2 when nothing a route can start from (worked by hand)."""
        if not d.get("conveyor_ports"):
            return 0
        best = 2
        from . import routing
        for cell, v, _small in routing.ports_of({"key": key, "min": list(mn), "fwd": f, "up": u}):
            fc = (cell[0] + v[0], cell[1] + v[1], cell[2] + v[2])
            b = site.occ.get(fc)
            if b is None:
                continue
            if any(pc == fc and pv == (-v[0], -v[1], -v[2]) for pc, pv, _ in routing.ports_of(b)):
                return 0
            if routing._filler(site, fc, b):              # (a filled floor's armour: the router swaps it at any tier)
                return 0
            if b.get("stage") == "skin" and len(cells_of(b)) == 1:
                outer = any((fc[0] + n[0], fc[1] + n[1], fc[2] + n[2]) not in site.occ and not
                            site.inside((fc[0] + n[0], fc[1] + n[1], fc[2] + n[2])) for n in routing.NEIGH)
                best = min(best, 1 if outer else 0)
        return best


    base_walk, base_blocked = _walk_state(site)
    walk = extend_walk(set(base_walk))                  # the walk model's cells: the truth the checks keep
    base = _components(walk)

    def hand_on():
        """The walk the later stages work with: this target's own additions to it (extend_walk) taken off again."""
        site.walk = (walk & walk0) - taken
    voids = 0
    taken, refused = set(), set()
    added = turned_down = off_room = 0
    no_route = [0]                                        # places taken back for want of a conveyor route
    retry_rank = [None]                                   # (while retrying: no place ranked worse than the first)
    saved = []                                            # (the build as it stood when the first piece was taken
                                                          # back: restored when no place as good routes)
    pending = []                                         # pieces placed since the last walk-model check
    near = [c for a in site.anchors if a["grid"] == site.gi and counts_as(a, target) for c in cells_of(a)]

    def verify():
        """The walk model on the ship as furnished: nothing cut off, nothing made unusable, the new pieces usable.
        Pieces beside the damage are taken back and their places ruled out; returns how many were."""
        nonlocal base_walk, base_blocked, added, turned_down
        out = 0
        while pending:
            cells_now, blocked_now = _walk_state(site)
            own = {x for grp in pending for a in grp for x in cells_of(a)}
            lost = base_walk - cells_now - own
            newly = blocked_now - base_blocked
            if target == "farm plots":                   # (a plot on an irrigation row's far end: reached from the
                newly -= irr_tops                        # row's near one, beside the walk)
            if not lost and not newly:
                base_walk, base_blocked = cells_now, blocked_now
                unjoined = []                            # (a piece no route reaches: its place tried again elsewhere)
                for grp in pending:                      # joined to the conveyors once they stand
                    for a in grp:
                        if d.get("conveyor_ports"):
                            from .adjust import _joins
                            comp = grown.get(tuple(cells_of(a)[0])) or {}
                            if target == "air vents" and comp.get("zone") == "airlock" and (
                                    comp.get("tank") or "airlock:isolated" in (site.ctx.get("auto") or ())):
                                if _own_tank(site, a, t, changes, taken, walk, base, tmpl, door_front):
                                    continue
                                from .adjust import fix
                                site.warn_off(1, 1, "the airlock's own oxygen tank",
                                              "beside its vent in the airlock, on a conveyor network of its own",
                                              ["an airlock of 6 cells or more, 3 deep (the way through, and a row of "
                                               "three beside it for the vent and the tank)"],
                                              [fix("Grow the airlock 3 deep and 2 wide (6 cells), so its tank fits",
                                                   {"grow": {"floor": 6, "side": "auto", "symmetry": "none",
                                                             "twin": "spare", "zone": "airlock", "tank": True}},
                                                   "--grow 6:auto:none:spare:airlock --airlock-tank", True)],
                                              note="the vent joins the ship's conveyors instead")
                            joins = _joins(site, "main", key)
                            r = site.connect(a, joins, t, max_len=SUN_ROUTE) if joins else None
                            if r:
                                site.apply_route(r, changes)
                            elif r is None and not (visible_irr or (target == "farm plots" and set(
                                    tuple(int(v) for v in x) for x in cells_of(a)) <= irr_tops)):
                                unjoined.append((grp, a))
                            # (a visible irrigation system's side port faces the room: it and the plots on it keep
                            # their place, and the network repair joins them once the build stands, through the room's
                            # nooks: adjust._rejoin_networks)
                if not unjoined and saved:               # (a retried piece joined: the retry is over)
                    saved.clear()
                    retry_rank[0] = None
                r_un = [rank(tuple(int(v) for v in x)) for g_, _ in unjoined for a_ in g_ for x in cells_of(a_)]
                r_un = min((x for x in r_un if x is not None), default=None)
                own_ = {tuple(int(v) for v in x) for g_, _ in unjoined for a_ in g_ for x in cells_of(a_)}
                as_good = r_un is not None and any(
                    c not in taken and c not in refused and c not in own_ and rank(c) is not None and rank(c) <= r_un
                    for c in walk)
                if unjoined and no_route[0] < NO_ROUTE_TRIES and as_good:
                    # (the owner, 2026-11-20: everything that needs a route has one): taken back, its place ruled out,
                    # and placed again where a route reaches, in a place ranked as well (its room, its zone)
                    retry_rank[0] = r_un if retry_rank[0] is None else min(retry_rank[0], r_un)
                    if not saved:
                        saved.append({"state": site.snapshot(), "mark": len(changes), "taken": set(taken),
                                      "refused": set(refused), "added": added, "turned_down": turned_down,
                                      "base_walk": set(base_walk), "base_blocked": set(base_blocked),
                                      "unjoined": [a_ for _, a_ in unjoined]})
                    for grp in {id(g_): g_ for g_, _ in unjoined}.values():
                        for a in grp:
                            site.remove(a, changes)
                            for x in cells_of(a):
                                taken.discard(x)
                                refused.add(x)
                        added -= len(grp)
                        out += len(grp)
                        no_route[0] += 1
                    pending.clear()
                    return out
                for grp, a in unjoined:                  # no place a route reaches: it stands, warned (at the end of
                    from .adjust import fix, fit_fix     # adjust, if the network repair can't join it either)
                    n_tries = no_route[0] + 1
                    site.unrouted.append(([a], lambda still, a=a, n_tries=n_tries, key=key, target=target: site.warn_off(
                        1, 1, "%s at %s" % (key.split("/", 1)[1], tuple(a["min"])), "on the main conveyor network", [
                            "routes over the hull's outside (--conveyor-outside allow)",
                            *_swap_knob(site), "a longer stretch gives the route other ways round (--stretch AT:CELLS:moulded, :fit tries longer)", "a lower %s target" % target],
                        [fix("Let conveyor routes run over the hull's outside", {"conveyor_outside": "allow"},
                             "--conveyor-outside allow", True), fit_fix()],
                        note="no route reached it from %d places; it stands on a network of its own" % n_tries)))
                pending.clear()
                return out
            # the piece nearest the damage is taken back first, and the walk checked again (others may be innocent)
            hot = lost | newly

            def dist(grp):
                return min(max(abs(x[i] - y[i]) for i in range(3)) for a in grp for x in cells_of(a) for y in hot)
            bad = [min(pending, key=dist)]
            for grp in bad:
                for a in grp:
                    site.remove(a, changes)
                    for x in cells_of(a):
                        taken.discard(x)
                        refused.add(x)
                        g_ = grown.get(tuple(x))          # a cabin whose piece is taken back may take another
                        if g_ is not None and g_.get("zone") in CABIN_ZONES:
                            cabin_full.discard(id(g_))
                added -= len(grp)
                turned_down += len(grp)
                out += len(grp)
                pending.remove(grp)
        return out

    while True:
        if have + added >= want:
            if pending and verify():
                continue                                 # some were taken back: place again
            break
        cands = []
        for c in walk:
            r = rank(c)
            if r is None or c in taken or c in refused or (retry_rank[0] is not None and r > retry_rank[0]):
                continue
            opts = options(c, taken | refused)
            if not opts:
                continue
            dist = min((abs(c[0] - n[0]) + abs(c[1] - n[1]) + abs(c[2] - n[2]) for n in near), default=0)
            # a farm plot on top of the irrigation system first (the owner: in cramped rooms, as the III's)
            below = site.occ.get(tuple(int(c[i] - up[i]) for i in range(3)))
            on_irr = 0 if target == "farm plots" and below is not None and "Irrigation" in below["key"] else 1
            cands.append(((r, on_irr, opts[0][0], dist, c), c, opts[0]))
        cands.sort(key=lambda x: x[0])
        if os.environ.get("GEN_FURNISH_DEBUG"):
            print("  [furnish] %s: %d candidate cells, best %s" % (target, len(cands), [x[0] for x in cands[:3]]))
        placed = False
        tried = set()
        for _, c, (_, f, u, mn) in cands[:200]:
            if (mn, f, u) in tried:
                continue                                 # another floor cell of a placement already tried
            tried.add((mn, f, u))
            group = [(c, f, u, mn)]
            if symmetric and have + added + 2 <= want:   # a pair only where the target takes both
                m = site.mirror_cell(c)
                lone = c in grown and grown.get(m, {}).get("use") == "spare"    # a room asked for once: no copy
                if m != c and m in walk and not lone:    # a one-sided room (an opened void) takes single pieces
                    mk, mf, mu, _ = symmetry.mirror_orientation(key, f, u, "XYZ"[site.axis])
                    mine = set(cells_of({"key": key, "min": list(mn), "fwd": f, "up": u}))
                    twin = [x for x in options(m, taken | refused | mine) if x[1:3] == (mf, mu)]
                    if mk != key or not twin:
                        continue
                    group.append((m, mf, mu, twin[0][3]))
            cells = {x for g in group for x in cells_of({"key": key, "min": list(g[3]), "fwd": g[1], "up": g[2]})}
            if _components(walk - taken - cells) > base:
                continue                                 # it would cut part of the walk off
            rules = site.ctx.get("rules")
            if rules is not None and rules.ruled(key):
                from . import exposure
                quota = getattr(site, "quota", None) or exposure.Quota(rules, site)
                site.quota = quota
                if any(exposure.judge(rules, quota, key, site.gi, exposure.exposure(site, [g[0]]))[0] for g in group):
                    continue
            grp = []
            for cell, ff, uu, mm in group:
                k_ = next(mix_keys) if mix_keys is not None else key
                t_ = tmpl if k_ == key else _template(site, k_, colour_from)
                a = _place(t_, k_, mm, ff, uu, site, fresh_id=True)
                a["order"] = 2_500_000 + len(changes)
                site.add(a, changes)
                grp.append(a)
                taken.update(cells_of(a))
                for c_ in cells_of(a):                    # a cabin that took its bed (bathroom) takes no other
                    g_ = grown.get(tuple(c_))
                    if g_ is not None and g_.get("zone") in CABIN_ZONES:
                        cabin_full.add(id(g_))
                near.append(cell)
            pending.append(grp)
            # off its room: outside its zone's room, or hanging across into another zone (stretch-to-fit then
            # tries a longer section, whose zones are deeper)
            off_room += sum(1 for g in group if (rank(g[0]) or 0) > 0 or any(
                zone_id(x) != zone_id(g[0]) for x in cells_of({"key": key, "min": list(g[3]), "fwd": g[1], "up": g[2]})))
            added += len(grp)
            placed = True
            break
        if placed:
            if len(pending) >= BATCH:
                verify()
            continue
        if pending and verify():
            continue                                     # pieces were taken back: their neighbours may fit
        if saved:                                        # no place as good that a route reaches: the build as it
            s_ = saved.pop()                             # stood at the first take-back, those pieces alone, warned
            site.restore(s_["state"])
            del changes[s_["mark"]:]
            taken.clear()
            taken.update(s_["taken"])
            refused.clear()
            refused.update(s_["refused"])
            added, turned_down = s_["added"], s_["turned_down"]
            base_walk, base_blocked = s_["base_walk"], s_["base_blocked"]
            pending.clear()
            from .adjust import fix, fit_fix
            n_tries = no_route[0] + 1
            site.unrouted.append((list(s_["unjoined"]), lambda still, n_tries=n_tries, key=key, target=target: site.warn_off(
                len(still), len(still), "%s (%s)" % (target, key.split("/", 1)[1]), "on the main conveyor network", [
                    "routes over the hull's outside (--conveyor-outside allow)",
                    *_swap_knob(site), "a longer stretch gives the route other ways round (--stretch AT:CELLS:moulded, :fit tries longer)", "a lower %s target" % target],
                [fix("Let conveyor routes run over the hull's outside", {"conveyor_outside": "allow"},
                     "--conveyor-outside allow", True), fit_fix()],
                note="no route reached %s from %d places as good; %s on a network of %s own" % (
                    ", ".join("%s" % (tuple(a_["min"]),) for a_ in still), n_tries,
                    "it stands" if len(still) == 1 else "they stand", "its" if len(still) == 1 else "their"))))
            retry_rank[0] = None
            no_route[0] = NO_ROUTE_TRIES                 # (no more tries this target)
            continue
        if voids < MAX_VOIDS:
            opened = open_void(site, changes, base_walk, base_blocked)
            if opened is not None:
                voids += 1
                base_walk, base_blocked, _ = opened
                walk = extend_walk(set(base_walk)) - taken
                base = _components(walk)
                continue                                 # furnish the new room
        hand_on()
        return ("no more spare floor for %s after adding %d: %d of %d (a piece needs an empty walk cell against a "
                "wall, off doorways, facing the walk; the walk model turned down %d pieces: they cut part of the walk "
                "off or left a block unusable; no unused enclosed space beside the walk was left to open (%d opened); "
                "more floor needs the hull to grow (--grow FLOOR::::ZONE, grow.py) or a stretch)" % (target, added, have + added, want, turned_down,
                                                                      voids))
    hand_on()
    has_zone = any(rank(c) is not None and rank(c) <= 0 for c in base_walk)
    where = {(("the new section (%s)" if grown[c].get("side") == "moulded" else "the grown compartment (%s)")
                  % (grown[c]["zone"] or grown[c]["use"])) if c in grown
             else labels[room_of[c]] for c in taken if c in room_of or c in grown}
    site.notes.append("furnished %d %s (%s) in %s" % (added, target, key.split("/", 1)[1], ", ".join(sorted(where))))
    from .adjust import count_fix, fit_fix, grow_fix, zone_fix
    site.warn_off(min(off_room, added), added, "%s (%s)" % (target, key.split("/", 1)[1]),
                  "in a %s room, or a compartment grown for it, all of it in that zone" % zone,
                  ["make a moulded stretch's new section the %s (--stretch AT:CELLS:moulded:zone=%s)" % (zone, zone),
                   "grow a compartment for it (--grow FLOOR::::%s)" % zone] + (
                      ["a longer stretch gives its room more floor (--stretch AT:CELLS:moulded, :fit tries longer)"]
                      if has_zone else
                      ["the design has no %s room: a longer stretch won't make one; a room zoned %s (the Add zone "
                       "popup, to come) or a grown compartment will" % (zone, zone)]) +
                  ["fewer of them (--target %s=...)" % target,
                   "place them by hand (manual placement, phase 7)"],
                  fixes=[zone_fix(zone, recommended=not has_zone), grow_fix(zone),
                         fit_fix(recommended=has_zone) if has_zone else None,
                         count_fix(target, int(round(have + added - min(off_room, added))), int(round(have)))])
    return None
