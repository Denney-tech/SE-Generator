"""Layout: what each room is, and where every kind of block stands (the placement statistics that
the placement stage learns its rules from, plan stage 4).

Room labels: each block in a room (2 votes) or on its walls (1) votes for zones by its family (a helm
seat for the bridge, beds and cryo for quarters, medical for the medbay, refineries and assemblers
for production ...). A room is:
  hangar    a bay for craft, however many doors: a big room (over SPLIT_M3) with a hangar door to space or to a
            leaky room, or one with a craft door (a hangar door, or a door at least CRAFT_DOOR_M across both ways:
            the Gate) into such a hangar (an interior hangar, reached through the outer one); or any room a docked
            craft stands in with a craft door. A Gate out alone isn't a hangar's (the Stellar Horizon's stern cargo
            hall has one: the owner, 2026-10-01); with a craft docked inside, it is. The door must be a working door between this room and the
            other side (the air stage's doors): blast-door blocks built into a wall, or a hangar door in a wall
            that only faces the hull, are no way in for a craft (the owner, 2026-10-08: the Hestia's bridge,
            pressurised, with hangar-door blocks in its walls and only small doors, is no hangar) A connector alone is no hangar: it docks craft outside the hull, or moves cargo
  airlock   a pass-through between the outside and the inside (a sealed room with a door to space or to a
            leaky room and one into another sealed room: networks.automation), small (up to AIRLOCK_M3 of
            air: a few people between two doors), with no zone of its own (its top vote under STRONG) and no
            helm seat in it, and with a vent that works it (the owner, 2026-10-08: an airlock has some degree of
            automation): a vent serving the room that's set to depressurise, or that automation acts on (a button,
            a sensor, a timer, an event controller, a script, a seat's toolbar), or that acts on things itself
            (its own toolbar). It needn't be fully automatic. With such a vent the room's size weighs rather
            than decides: the bigger it is the less likely an airlock (up to AIRLOCK_MOST times the typical air; past
            that it's something else: a pressurised hangar, a hall).
  manual airlock  (a subtype of airlock; the owner, 2026-10-08) the same pass-through with no vent working it, kept
            to the typical size (AIRLOCK_M3): plenty of designs have one. The builder didn't know how to automate it,
            or had no room for the parts, or built for an atmosphere where it needn't hold air, or didn't mind the
            air lost each time it opens. It's the second choice, after an automated airlock and a pressurised
            hangar, and is weighed against what the room's blocks vote for (its top vote under STRONG, as before)
  hangar    also a room past an airlock's typical size with a door out, a door in and a craft door: a door that
            big says craft, not people (a small pressurised hangar, automated or not) A vent that faces out of the grid (drawing a planet's
            air into the tanks) serves no room and doesn't count. Two doors and no such vent is an entry, labelled
            by whatever else is in it. A big or furnished room with a door to the outside keeps its own label: a bridge
            (a seat that flies the ship makes the bow's small bridge a bridge, whatever its doors), a hangar
  exterior  a room open to space: leaky (the gas flood from outside reaches it) with at least EXTERIOR_SHARE
            of its cells beside open space (a deck, a recess, a catwalk round the hull; a ship that simply isn't
            airtight has leaky rooms inside its hull, and those keep their labels). It's never a hall: it's an
            `exterior deck` unless the blocks in it vote for a zone (two of them). A docked craft that stands in
            it, with no craft door to make it a hangar, gets a `docking bay`: the room's cells beside the craft,
            one bay a craft (a deck with two craft on it has two)
  hall      an interior hub (three or more doors) that's mostly walkway: at least half its cells walked (the walk
            model), or the blocks *in* it (not on its walls) give its top zone under HALL_DENSITY votes a cell. A
            corridor lined with machinery is still a corridor
  else      its top vote, or `passage` with none
Zones: a room bigger than SPLIT_M3 (one air volume holding several zones: a hall with a bridge and an
engineering bay off it, a hangar bay beside the crew deck) is split where the votes of the blocks in it
cluster. Each claims the room's cells within REACH_M of it; a cell takes the zone that claims it most, and
cells no zone claims are the open space between them: the hangar's bay in a hangar, else the walkway (`hall`).
A cell a character stands in (the walk) takes a zone only when it's surrounded by it (WALK_CLAIM: a bridge's
floor between its consoles); else it's the walkway, so a corridor past a machine stays a corridor.
Zones under MIN_ZONE_M3 join their neighbour. A helm seat claims as strongly as HELM_CLAIM blocks (a lone
seat in a hall is a station of its own: the cockpit at the bow of a deck).
Subtypes (SUBTYPES): a zone of a kind that has a main one and backups. `auxiliary controls` is a bridge that
isn't the main one: of the bridge zones (connected cells), the main bridge scores most, each helm seat in or
on it 2 when it faces the bow and 1 when it faces aside (a side station for docking or flying sideways), and
each other command block (turret, comms, remote controls) 1. The game's main cockpit doesn't decide it: on
the OFSV IV-VI it's the bow's flight seat, an auxiliary station for aligning the tools, and the tower is the
bridge. parent(label) gives a subtype's kind.
Machinery zones (machinery_zones()): the voting blocks that stand in no room and on no room's walls (an open-frame
station's production floor, a ship's batteries packed in its hull) cluster by zone, blocks of a zone within one
empty cell of each other, and MACHINE_MIN or more make a zone over their own cells. Here tools vote too (RIGS: a
drilling, welding or grinding rig, kind `tool rig`); in a room they don't (a welder bay is a hangar or workshop).
Sub-grid zones (subgrid_zones()): each joint's subtree, voted the same way. A rig on a joint is one apparatus with
its mount, the mechanisms beside it (pistons, rotors, connectors, merge blocks, projectors) and the rig tools near
it: the AD-09's self-building drill string (the welders that print its pipe, the pistons and connectors that walk
it down, the drill head) is one drilling rig. Neither kind is air: they're in the overlay and the report, not the
generator's plan rooms.
Craft spaces (craft_spaces()): a landing pad or an open hangar is open space, outside the hull's envelope, so it's
no room. Open pads come first: a connector facing up with open sky over it (no block within HEADROOM cells above)
is a landing position, and its pad is the deck around it: the empty cells of its layer with the deck beneath and
the same headroom above, up to the railings and walls (a station's top deck, a small pad on an arm). The connectors
facing up on one pad are its landing positions (neighbouring connectors are one position: a craft's pair). Connectors mark them (the owner: a connector is a key indicator of a docking area), and so does a docked
craft. From the cell in front of each connector (and each docked craft's cells in the open), the sheltered open
space floods out: empty cells that have the hull within SHELTER_REACH cells in at least SHELTER_SIDES of the six
directions (a pad walled round, a bay with a roof and a floor), taking in the exterior-deck cells it touches. Its
label is by shape: an `open hangar` (a hangar's subtype: a bay open to space) when it's roofed (under OPEN_ABOVE of it
open along up) and holds MIN_BAY cells or more, else a `docking bay`. Only an open pad is a `landing pad`. A space
that's mostly open above with no craft in it is no craft space at all: a walkway beside a connector (the Stellar
Horizon's starboard deck) stays the exterior deck it is.
Docking clamps: a landing gear or magnetic plate whose pad (its Down) faces sideways or up holds a craft against the
hull; its docking bay is the open cells at its pad (the Stellar Horizon's starboard gear, which the owner described
as clamps for craft too big for its bays). One facing down is a foot.
Connectors (connectors()): each gets a purpose: `craft` (a docked craft at it), `docking` (in or opening onto a
docking area: a hangar, open hangar, landing pad, docking bay), `apparatus` (on a tool rig's sub-grids, or mating with the
design's own blocks: the AD-09's drill string linked to its conveyors), `port` (facing open space with room to approach: an exterior
docking or transfer port on the hull, or a docking arm's on a joint), `link` (facing another connector of its
own grid: a conveyor link or an ejector chain), or `unexplained`, which the report lists for review.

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
import re

import numpy as np

from .model import DIRS, NEIGH
from .shell import ship_axes, ship_dir

VOTES = {
    "bridge": {"command furniture", "turret control", "comms control", "remote control"},
    "quarters": {"beds and cryo", "couches"},
    "medbay": {"medical", "survival kits"},
    "galley": {"kitchen", "food processors", "food dispensers"},
    "bathroom": {"bathrooms"},
    "farm": {"farms", "irrigation"},             # planters are decor (the owner, 2026-10-15), not farms
    "lab": {"laboratory decor", "lab screens and billboards"},
    "engineering": {"power generation", "power storage", "gas", "gravity", "jump drives", "attitude"},
    "production": {"production"},
    "cargo hold": {"cargo", "freight", "inset storage"},
    "hangar": {"hangar doors"},
    "armory": {"interior turrets"},
    "office": {"desks", "programmable blocks"},
}
CRAFT_DOOR_M = 5.0                   # a door this wide and tall lets a craft through (the 10 x 5 m Gate)
AIRLOCK_M3 = 8 * 2.5 ** 3            # an airlock's air: typically up to 8 large cells (125 m³)
AIRLOCK_MOST = 2.0                   # times that at the very most: the bigger the room, the less likely an airlock
STRONG = 6                           # a top vote this strong is a zone of its own (3 blocks in it, or 6 on its walls)
EXTERIOR_SHARE = 0.35                # a leaky room this much beside open space is outside (corpus: 0 inside, 0.4+ out)
HELM_CLAIM = 3                       # a helm seat claims a big room's cells as strongly as this many blocks
HALL_DENSITY = 0.15                  # a hub is a hall while its top zone has under this many votes a cell
SPLIT_M3 = 24 * 2.5 ** 3             # rooms with more air than this (24 large cells) are split into zones
REACH_M = 5.0                        # a voting block claims the room's cells this near it (2 large cells)
SOLO = {"medbay", "bathroom", "galley"}                # a zone one block in a room makes (a medical room, a toilet, a
#                                                        kitchen): open in a bigger space when no wall parts it (the III's
#                                                        medbay, the owner 2026-10-02)
MIN_ZONE_M3 = 2 * 2.5 ** 3           # a zone smaller than this joins the zone beside it
WALK_CLAIM = 3.0                     # a walked cell joins a zone when its blocks claim it this strongly (two near)
WALKWAY = 0.5                        # a hub at least this share walked is a hall
SHELTER_REACH = 10                   # cells to look for the hull, each way, from a craft space's cell
SHELTER_SIDES = 4                    # the hull this many ways round makes open space sheltered (a pad, a bay)
OPEN_ABOVE = 0.5                     # a craft space this open along up is a landing pad
HEADROOM = 10                        # cells of open sky over a landing pad
MIN_SPACE = 4                        # a craft space has at least this many cells
CLEAR_M = 4.5                        # headroom a craft needs over a hangar's floor (two large cells: 5 m)
CLEAR_COLUMNS = 4                    # columns of that headroom a hangar has at the least
CLEAR_SHARE = 0.25                   # and this share of its floor
HANGAR_DOORS = 4                     # hangar door blocks round a roofed craft space that make it a hangar, not open
MIN_BAY = 32                         # a roofed craft space this big is an open hangar; smaller, a docking bay
APPROACH = 3                         # clear cells ahead of an exterior port
BAY_APPROACH = 10                    # clear cells ahead of a side-facing connector that make it a docking bay of its own
DOCKING = {"hangar", "open hangar", "landing pad", "docking bay"}
AUTOMATION_NAMES = {"SensorBlock": "a sensor", "TimerBlock": "a timer", "EventControllerBlock": "an event controller",
                    "ButtonPanel": "buttons", "Cockpit": "a seat's toolbar", "RemoteControl": "a remote control",
                    "MyProgrammableBlock": "a script"}
RIGS = {"Drill": "drilling rig", "ShipWelder": "welding rig", "ShipGrinder": "grinding rig"}
# subtype: its kind (the analysis and the generator share it)
SUBTYPES = {"auxiliary controls": "bridge", "open hangar": "hangar", "manual airlock": "airlock",
            **{v: "tool rig" for v in RIGS.values()}}
ROOM_ONLY = {"hangar", "armory"}      # zones only a room can be (machinery and sub-grid zones never are)
MACHINE_MIN = 2                      # a machinery zone has at least this many voting blocks
LIVING = {"quarters", "bathroom", "washroom", "galley", "office", "locker room"}   # uses whose wall machines don't vote
BED_ROOM = ("quarters", "bathroom", "washroom", "office", "locker room", "cargo hold")   # a bedroom's occupants' things
DUCT_REACH = 60                      # duct cells followed from a room to the vents at the line's end
CREW_MODULE_M3 = 32 * 2.5 ** 3         # a crew module is a small craft's one room: bigger, the bridge and cabins part
CREW_USES = {"bathroom", "washroom", "galley", "locker room", "cargo hold", "office"}   # its domestic uses beside the berth
FACILITY = {"locker room", "bathroom", "washroom"}        # uses that claim only the floor beside their blocks
SIGNED = {"locker room", "bathroom", "washroom"}          # rooms a sign may gender (men's, women's, mixed)
LOCKER_ROOM_M3 = 6 * 2.5 ** 3          # a locker room is a public changing area: room to change in (a closet with a
                                     # locker beside its toilet is a bathroom with storage)
LOCKER_W = 0.5                         # lockers outside a locker room: the room's equipment storage, a weak storage vote (a block that
                                     # makes a use outweighs four)
SIGNS = (("women's", ("women", "womens", "female", "ladies", "girls")), ("men's", ("men", "mens", "male", "gents", "boys")),
         ("mixed", ("unisex", "mixed", "all gender", "all-gender")))
TOILETS = ("Toilet", "Bathroom")     # a toilet (the bathroom block has one): what makes a bathroom; a shower alone doesn't
MACHINES = {"engineering", "production"}
BED_OUTWEIGH = 2                     # another use outweighs a room's beds with this many times their votes (and STRONG)
NAME_W = 1                           # a custom name naming a use: a hint
NAME_WORDS = {"quarters": ("quarters", "cabin", "bunk", "berth", "bedroom", "dormitory"),
              "bathroom": ("bathroom", "toilet", "shower", "washroom", "lavatory"),
              "office": ("office", "study"), "galley": ("galley", "kitchen", "mess hall", "canteen"),
              "medbay": ("medbay", "med bay", "infirmary", "sickbay", "sick bay"),
              "engineering": ("engineering", "engine room", "reactor room"), "armory": ("armory", "armoury"),
              "farm": ("hydroponics", "greenhouse"), "lab": ("laboratory",)}
HEADS = {"MotorRotor", "MotorAdvancedRotor", "PistonTop", "Wheel"}      # the moving half of a joint
APPARATUS = {"ExtendedPistonBase", "PistonBase", "MotorStator", "MotorAdvancedStator", "MotorSuspension",
             "ShipConnector", "MergeBlock", "Projector"}           # mechanisms that join a rig beside them
STRUCTURE = {"light armour", "heavy armour", "armour panels", "railings and trim", "catwalks",
             "walls and pillars", "floors and structural", "trusses, pipes and beams", "corridors and passages",
             "stairs and ramps", "ladders", "windows", "passages", "uncatalogued"}


def parent(label):
    """A zone label's kind: a subtype's parent, else itself."""
    return SUBTYPES.get(label, label)


def _helm(b):
    return b.type == "Cockpit" and bool(b.d) and b.d.get("stats", {}).get("EnableShipControl", True) is not False


def _block_zone(b):
    """A block's vote outside rooms: a tool's rig, else its family's zone. A hangar door out there is a door, not a
    hangar, and an interior turret on the hull is point defence, not an armory: neither votes."""
    z = RIGS.get(b.type) or _family_zone(b)
    return None if z in ROOM_ONLY else z


def _near(a, b, gap=2):
    """Whether two cell sets come within `gap` cells (Chebyshev) of each other."""
    if not a or not b:
        return False
    A, B = np.array(sorted(a)), np.array(sorted(b))
    if (A.min(0) > B.max(0) + gap).any() or (B.min(0) > A.max(0) + gap).any():     # boxes apart
        return False
    for c in A:
        if (np.abs(B - c).max(1) <= gap).any():
            return True
    return False


def machinery_zones(model, zone_of):
    """Zones of the voting blocks outside rooms (the docstring): [{label, kind, blocks, cells, machinery}]. Command
    blocks out there are equipment (comms gear, remote controls in the hull) unless a helm seat is among them: a
    station of its own, auxiliary controls when the rooms hold a bridge."""
    g = model.main
    near_room = set(zone_of)
    for c in zone_of:
        for d in NEIGH:
            near_room.add((c[0] + d[0], c[1] + d[1], c[2] + d[2]))
    blocks = [b for b in g.blocks if _block_zone(b) and not any(c in near_room for c in b.cells())]
    at = {}
    for i, b in enumerate(blocks):
        for c in b.cells():
            at[c] = i
    up = list(range(len(blocks)))

    def find(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    span = range(-2, 3)
    for i, b in enumerate(blocks):
        z = _block_zone(b)
        for c in b.cells():
            for dx in span:
                for dy in span:
                    for dz in span:
                        j = at.get((c[0] + dx, c[1] + dy, c[2] + dz))
                        if j is not None and j != i and _block_zone(blocks[j]) == z:
                            up[find(i)] = find(j)
    groups = collections.defaultdict(list)
    for i in range(len(blocks)):
        groups[find(i)].append(blocks[i])
    out = []
    for bs in groups.values():
        if len(bs) < MACHINE_MIN:
            continue
        lab = _block_zone(bs[0])
        if lab == "bridge":
            if not any(_helm(b) for b in bs):
                continue
            if any(z == "bridge" for z in zone_of.values()):
                lab = "auxiliary controls"
        out.append({"room": None, "machinery": True, "label": lab, "kind": parent(lab), "blocks": len(bs),
                    "cells": sorted({c for b in bs for c in b.cells()})})
    return out


def _family_zone(b):
    fam = b.lib.get("family")
    if b.type == "Cockpit" and b.d and b.d.get("stats", {}).get("EnableShipControl", True):
        return "bridge"
    if any(w in b.subtype for w in TOILETS):         # a toilet (a restroom wherever it stands), whatever its family
        return "bathroom"
    if "Shower" in b.subtype:                        # a shower: a washroom, or a locker room's (_voters)
        return "washroom"
    if "Locker" in b.subtype:                        # lockers: what the room they're in is (_voters)
        return "lockers"
    for z, fams in VOTES.items():
        if fam in fams:
            return z
    return None


def _craft_door(b):
    """A door a craft passes: a hangar door, or a door whose opening is at least CRAFT_DOOR_M both ways."""
    if b.lib.get("family") == "hangar doors":
        return True
    if b.lib.get("family") != "doors":
        return False
    side = sorted(float(x) * b.grid.size for x in b.size)
    return side[1] >= CRAFT_DOOR_M


def _main_cells(model, grids):
    """The main grid's cells the blocks of some grids stand in (block centres carried into its frame)."""
    from .modules import world
    g = model.main
    R, pos = np.asarray(g.R, float), np.asarray(g.pos, float)
    return {tuple(int(x) for x in np.rint(R.T @ (world(b) - pos) / g.size)) for s in grids for b in s.blocks}


def _craft_cells(model):
    """{main-grid cell: {docked craft (its root grid's index)}} for the air the docked craft stand in: every
    separate grid (not one a joint carries) and what its joints carry."""
    from .modules import subtree
    out = collections.defaultdict(set)
    for root in model.grids:
        if root is model.main or root.parent is not None:
            continue
        if any(b.type in HEADS for b in root.blocks):
            continue                       # a rotor's, hinge's or piston's head saved apart from its base: the design's
        for c in _main_cells(model, subtree(root)):
            out[c].add(root.index)
    return out


def subgrid_zones(model, bridge=False):
    """Zones for the blocks the main grid's joints carry (a tank pod on a hinge, a turret, a drill rig): each
    joint's subtree voted like a room's blocks, drawn over the cells it stands in. A seat on a joint (a gunner's
    turret, a crane cab) is auxiliary controls when the main grid has a bridge (bridge=True)."""
    from .modules import subtree
    out = []
    for child in model.main.children:
        grids = subtree(child)
        votes = collections.Counter(z for sg in grids for b in sg.blocks for z in [_block_zone(b)] if z)
        if not votes:
            continue
        lab = votes.most_common(1)[0][0]
        if lab == "bridge" and bridge:
            lab = "auxiliary controls"
        out.append({"room": None, "grid": child.index, "label": lab, "kind": parent(lab),
                    "blocks": sum(len(sg.blocks) for sg in grids), "cells": sorted(_main_cells(model, grids))})
    return out


def _front_cells(b):
    """The cells in front of a block's Forward face (a connector's mating face)."""
    f = b.vec("Forward")
    cells = set(b.cells())
    return [(c[0] + f[0], c[1] + f[1], c[2] + f[2]) for c in cells
            if (c[0] + f[0], c[1] + f[1], c[2] + f[2]) not in cells]


def _joint_cells(model):
    """{main-grid cell: block} for every cell of every block the main grid's joints carry (sub-grids' blocks in the
    main grid's frame; a small-grid part fills the large cells it touches)."""
    from .modules import subtree
    g = model.main
    R0, p0 = np.asarray(g.R, float), np.asarray(g.pos, float)
    out = {}
    for sg in subtree(g):
        if sg is g:
            continue
        Rs, ps = np.asarray(sg.R, float), np.asarray(sg.pos, float)
        for b in sg.blocks:
            for c in b.cells():
                w = Rs @ (np.asarray(c, float) * sg.size) + ps
                out.setdefault(tuple(int(v) for v in np.rint(R0.T @ (w - p0) / g.size)), b)
    return out


def craft_spaces(model, fr, zone_of, craft):
    """The craft spaces in the open (the docstring): ([{label, kind, cells, open, seeds}], {main cell: zone label}
    for the exterior-deck cells they take in)."""
    g = model.main
    # the design's own moving parts (landing gear on hinges, rotor heads, arms) fill the cells they stand in: a
    # retracted gear's well is the ship's, not open space a craft could use (the owner, 2026-10-09: the Red Team
    # frigate's gear wells read as an open hangar)
    hull = g.occ                                           # what shelters a space, and the sky over a pad: the hull
    occ = dict(g.occ)
    occ.update(_joint_cells(model))
    up = DIRS[fr["up"]] if fr else (0, 1, 0)
    lo, hi = g.lo - 1, g.hi + 1

    def hits(c, d):
        for k in range(1, SHELTER_REACH + 1):
            if (c[0] + d[0] * k, c[1] + d[1] * k, c[2] + d[2] * k) in hull:
                return True
        return False

    shelter = {}

    def sheltered(c):
        if c not in shelter:
            shelter[c] = sum(hits(c, d) for d in NEIGH) >= SHELTER_SIDES
        return shelter[c]

    def inside_box(c):
        return all(lo[i] <= c[i] <= hi[i] for i in range(3))

    def sky(c):
        return not any((c[0] + up[0] * k, c[1] + up[1] * k, c[2] + up[2] * k) in hull for k in range(1, HEADROOM + 1))

    # open pads: an up-facing connector under open sky, and the deck around it
    pads, pad_of = [], {}
    for b in g.blocks:
        if b.type != "ShipConnector" or b.vec("Forward") != tuple(up):
            continue
        for start in _front_cells(b):
            if start in pad_of:
                pads[pad_of[start]]["seeds"].append(b)
                continue
            if start in occ or not sky(start) or not inside_box(start):
                continue
            cells, todo = {start}, [start]
            while todo:
                c = todo.pop()
                for d in NEIGH:
                    if np.dot(d, up) != 0:
                        continue                        # the deck's own layer
                    n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                    deck_n = zone_of.get(n) == "exterior deck"     # an exterior deck's catwalks are part of the pad
                    if n in cells or (n in occ and not deck_n) or not inside_box(n) or (n in zone_of and not deck_n):
                        continue
                    if (n[0] - up[0], n[1] - up[1], n[2] - up[2]) not in occ or not sky(n):
                        continue                        # no deck under it, or no sky over it
                    cells.add(n)
                    todo.append(n)
            for c in cells:
                pad_of[c] = len(pads)
            pads.append({"cells": cells, "seeds": [b], "pad": True})
            break
    # exterior docking ports: a connector facing sideways onto open space with BAY_APPROACH clear cells ahead is a docking
    # bay of its own (the Void Station's pad edges and arm tips: the owner, 2026-10-01): the open cells at its face
    for b in g.blocks:
        if b.type != "ShipConnector" or np.dot(b.vec("Forward"), up) != 0:
            continue
        f = b.vec("Forward")
        front = [c for c in _front_cells(b) if c not in occ and c not in pad_of and c not in zone_of]
        if any(c in craft for c in front):
            continue                                    # a craft docked there has its own bay
        if not front or any(any((c[0] + f[0] * k, c[1] + f[1] * k, c[2] + f[2] * k) in occ for k in range(BAY_APPROACH))
                            for c in front):
            continue
        if sheltered(front[0]):
            continue                                    # a recess: the sheltered flood below makes its bay
        for c in front:
            pad_of[c] = len(pads)
        pads.append({"cells": set(front), "seeds": [b], "clamp": True, "port": True})
    # docking clamps: a landing gear or magnetic plate whose pad (its Down: it mounts by its top) faces sideways or up
    # holds a craft against the hull; one facing down is a foot. The clamp's docking bay is the open cells at its pad
    for b in g.blocks:
        if b.type not in ("LandingGear", "MagneticPlate"):
            continue
        pad = b.vec("Down")
        if np.dot(pad, up) < 0:
            continue                                    # a foot, for setting down on a surface
        cells = {(c[0] + pad[0], c[1] + pad[1], c[2] + pad[2]) for c in b.cells()} - set(b.cells())
        cells = {c for c in cells if c not in occ and c not in pad_of}
        if not cells:
            continue
        for c in cells:
            pad_of[c] = len(pads)
        pads.append({"cells": cells, "seeds": [], "clamp": True, "gear": [b]})
    seeds = []
    for b in g.blocks:
        if b.type == "ShipConnector":
            seeds += [(c, b) for c in _front_cells(b) if (c not in occ or zone_of.get(c) == "exterior deck")
                      and c not in pad_of]
    seeds += [(c, None) for c in craft if c not in occ and c not in zone_of]
    owner, spaces = dict(pad_of), list(pads)
    for start, b in seeds:
        if start in owner:
            if b is not None:
                spaces[owner[start]]["seeds"].append(b)
            continue
        deck = zone_of.get(start) == "exterior deck"
        if not inside_box(start) or not (sheltered(start) or deck) or (start in occ and not deck):
            continue
        k = len(spaces)
        cells, todo = {start}, [start]
        merged = set()
        while todo:
            c = todo.pop()
            for d in NEIGH:
                n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                if n in cells or not inside_box(n) or (n in occ and zone_of.get(n) != "exterior deck"):
                    continue                        # an exterior deck's catwalks are part of the space
                if n in owner:
                    if not (spaces[owner[n]] or {}).get("pad"):
                        merged.add(owner[n])        # two sheltered floods that meet are one space; a pad stays its own
                    continue
                z = zone_of.get(n)
                if z is not None and z != "exterior deck":
                    continue                        # a room's air (a hangar's inside) isn't open space
                if z is None and not sheltered(n):
                    continue
                cells.add(n)
                todo.append(n)
        sp = {"cells": cells, "seeds": [b] if b is not None else [], "craft": b is None}
        for j in sorted(merged):                    # two seeds' floods that met are one space
            sp["cells"] |= spaces[j]["cells"]
            sp["seeds"] += spaces[j]["seeds"]
            sp["craft"] = sp["craft"] or spaces[j].get("craft")
            spaces[j] = None
        for c in sp["cells"]:
            owner[c] = k
        spaces.append(sp)
    out, relabel = [], {}
    for sp in spaces:
        if sp is None or (len(sp["cells"]) < MIN_SPACE and not sp.get("clamp")):
            continue                                # a gap in front of a connector: a port, not a space
        cells = sp["cells"]
        above = sum(1 for c in cells if not hits(c, up)) / len(cells)
        if sp.get("pad"):
            lab = "landing pad"
        elif sp.get("clamp"):
            lab = "docking bay"
        elif above >= OPEN_ABOVE and not sp.get("craft") and not any(c in craft for c in cells):
            continue                                # open walkway beside a connector: the deck it is, not a bay
        else:
            # a pad is where a craft sets down on a connector under the sky (above); a sheltered space is a roofed bay
            # (an open hangar) when big, else a docking bay; one walled in by hangar doors is a hangar whose doors were
            # saved open or whose walls aren't sealed (the owner, 2026-10-09: the Gallant Cruiser's hangar, with its
            # landing bays and two exits, read as open space)
            hd = {id(b): b for c in cells for d in NEIGH for b in [g.occ.get((c[0] + d[0], c[1] + d[1], c[2] + d[2]))]
                  if b is not None and b.type == "AirtightHangarDoor"}
            if above < OPEN_ABOVE and len(cells) >= MIN_BAY and len(hd) >= HANGAR_DOORS:
                lab = "hangar"
            else:
                lab = "open hangar" if above < OPEN_ABOVE and len(cells) >= MIN_BAY else "docking bay"
        # landing positions: the up-facing connectors, neighbours (a craft's pair) counted once
        ups = [b for b in sp["seeds"] if b.vec("Forward") == tuple(up)]
        groups = []
        for b in ups:
            c = tuple(int(v) for v in b.min)
            g_ = next((x for x in groups if any(max(abs(c[i] - y[i]) for i in range(3)) <= 1 for y in x)), None)
            if g_ is None:
                groups.append([c])
            else:
                g_.append(c)
        for c in cells:
            if zone_of.get(c) == "exterior deck":
                relabel[c] = lab
        out.append({"room": None, "open": True, "label": lab, "kind": parent(lab), "open_above": round(above, 2),
                    "connectors": len(sp["seeds"]), "positions": len(groups),
                    "cells": sorted(c for c in cells if c not in zone_of), "_all": cells})
    return out, relabel


def connectors(model, zone_of, spaces, rig_grids=frozenset()):
    """Each connector's purpose (the docstring): ({purpose: count}, [unexplained: {subtype, grid, cell}], rows: one a
    connector, {grid, cell, main_cell, purpose, and what the rules read: craft, docking, link, rig, joint, mates,
    on_joint, clear} for the connectors pass)."""
    from .modules import subtree, world
    g = model.main
    R, pos = np.asarray(g.R, float), np.asarray(g.pos, float)

    def main_cell(x):
        return tuple(int(v) for v in np.rint(R.T @ (np.asarray(x, float) - pos) / g.size))
    own = {}                                       # main cell: "joint" (a sub-grid the design's joints carry) or "craft"
    for root in model.grids:
        if root is g:
            continue
        top = root
        while top.parent is not None:
            top = top.parent
        tag = "joint" if top is g else "craft"
        for b in root.blocks:
            own.setdefault(main_cell(world(b)), (tag, root.index))
    space_of = {}
    for sp in spaces:
        for c in sp["_all"]:
            space_of[c] = sp["label"]
    counts, odd, rows = collections.Counter(), [], []
    tree = {id(sg) for sg in subtree(g)}
    for sg in model.grids:
        if id(sg) not in tree:
            continue
        for b in sg.blocks:
            if b.type != "ShipConnector":
                continue
            if sg is g:
                front = _front_cells(b)
            else:
                f = np.asarray(sg.R, float) @ np.array(b.vec("Forward"), float) * sg.size
                front = [main_cell(world(b) + f)]
            near = set()
            for c in front:
                near.add(c)
                near.update((c[0] + d[0], c[1] + d[1], c[2] + d[2]) for d in NEIGH)
            others = {c: t for c in near for t in [own.get(c)] if t is not None and t[1] != sg.index}
            fw = b.vec("Forward")
            read = {"craft": any(t[0] == "craft" for t in others.values()),
                    "docking": any(space_of.get(c) or (zone_of.get(c) in DOCKING) for c in near),
                    "link": sg is g and any(g.occ.get(c) is not None and g.occ[c] is not b and
                                            g.occ[c].type == "ShipConnector" for c in front),
                    "rig": sg.index in rig_grids, "joint": any(t[0] == "joint" for t in others.values()),
                    "mates": sg is not g and any(c in g.occ for c in front), "on_joint": sg is not g,
                    "clear": sg is g and all(not any((c[0] + fw[0] * k, c[1] + fw[1] * k, c[2] + fw[2] * k) in g.occ
                                                     for k in range(APPROACH)) for c in front)}
            if any(t[0] == "craft" for t in others.values()):
                purpose = "craft"
            elif any(space_of.get(c) or (zone_of.get(c) in DOCKING) for c in near):
                purpose = "docking"
            elif sg is g and any(g.occ.get(c) is not None and g.occ[c] is not b and g.occ[c].type == "ShipConnector"
                                 for c in front):
                purpose = "link"                    # facing another of its own connectors: a conveyor link, an ejector chain
            elif (sg.index in rig_grids or any(t[0] == "joint" for t in others.values())
                  or (sg is not g and any(c in g.occ for c in front))):
                purpose = "apparatus"               # a rig's, or it mates with the design's own blocks
            elif sg is not g or all(not any((c[0] + v[0] * k, c[1] + v[1] * k, c[2] + v[2] * k) in g.occ
                                            for k in range(APPROACH)) for c in front for v in [b.vec("Forward")]):
                purpose = "port"                    # facing open space: an exterior port, or a docking arm's
            else:
                purpose = "unexplained"
                odd.append({"subtype": b.subtype, "grid": sg.index, "cell": [int(v) for v in b.min]})
            counts[purpose] += 1
            rows.append({"grid": sg.index, "cell": [int(v) for v in b.min], "main_cell": [int(v) for v in front[0]],
                         "name": b.name if getattr(b, "name", None) else None, "purpose": purpose, **read})
    return dict(counts.most_common()), odd, rows


def craft_access(g, airres, up=(0, 1, 0)):
    """{room index: {any, out, hangar_out, inner, hangar_door, to}} from the air stage's working doors: whether a
    room has a craft door at all, one to space or a leaky room (out), a hangar door proper out (hangar_out), one
    into a big room that has a hangar door out (inner: a hangar reached through another), whether any is a hangar
    door proper, and the rooms its craft doors join (to)."""
    rooms, sealed = airres["rooms"], airres["sealed"]
    vol = g.size ** 3
    out = {i: {"any": False, "out": False, "hangar_out": False, "inner": False, "hangar_door": False, "to": set()}
           for i in range(len(rooms))}
    for d in airres["doors"]:
        b = d["block"]
        if not _craft_door(b):
            continue
        sides = [s for s in d["sides"]]
        outward = "space" in sides or any(s != "space" and not sealed[s] for s in sides)
        for s in sides:
            if s == "space":
                continue
            o = out[s]
            o["any"] = True
            o["hangar_door"] |= b.lib.get("family") == "hangar doors"
            o["out"] |= outward and any(x == "space" or (x != s and not sealed[x]) for x in sides)
            o["hangar_out"] |= o["out"] and b.lib.get("family") == "hangar doors" and outward
            if b.lib.get("family") == "hangar doors":      # only a hangar door makes the room beyond part of a hangar
                o["to"] |= {x for x in sides if x not in ("space", s)}
    # clearance: a hangar has floor with headroom over it for craft, not only walkway (the owner, 2026-10-09: the
    # Gallant Cruiser's big rooms are mostly walk space with little clearance); columns of empty cells two or more tall
    up = np.array(up)
    for i, r in enumerate(rooms):
        cols = collections.defaultdict(list)
        for c in r:
            if c in g.occ:
                continue
            h = int(np.dot(c, up))
            cols[tuple(int(v) for v in np.subtract(c, up * h))].append(h)
        tall = 0
        for hs in cols.values():
            hs, run, best = sorted(hs), 1, 1
            for a_, b_ in zip(hs, hs[1:]):
                run = run + 1 if b_ == a_ + 1 else 1
                best = max(best, run)
            tall += best * g.size >= CLEAR_M
        out[i]["clear"] = tall >= max(CLEAR_COLUMNS, CLEAR_SHARE * max(1, len(cols)))
        out[i]["tall_columns"] = tall
    big = {i for i, r in enumerate(rooms) if len(r) * vol > SPLIT_M3}
    outer = {i for i in big if out[i]["hangar_out"]}
    for i in big:
        out[i]["inner"] = not out[i]["hangar_out"] and bool(out[i]["to"] & outer)
    return out


def room_vents(g, r, onto):
    """(the vents serving a room, the ones that work it as an airlock's does, why): a vent in the room's cells, or
    in its walls with its grate (its Forward face) on the room. One works it when it's set to depressurise, is acted
    on by automation (onto: networks.targets), or acts on things itself."""
    rset = r if isinstance(r, (set, frozenset)) else set(r)
    vents = {}
    ducts = set()
    for c in rset:
        b = g.occ.get(c)
        if b is not None and b.type == "AirVent":
            vents[id(b)] = b
        for d in NEIGH:
            n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            b = g.occ.get(n)
            if b is not None and b.type == "AirVent" and id(b) not in vents and any(f in rset for f in _front_cells(b)):
                vents[id(b)] = b
            elif b is not None and b.lib.get("family") == "air ducts" and n not in rset:
                ducts.add(n)
    # a vent at the end of a duct line serves the room the ducts open on (ducts carry a vent's air: they bound rooms,
    # air.py, but don't cut their vents off)
    todo, seen = list(ducts), set(ducts)
    while todo and len(seen) < DUCT_REACH:
        x = todo.pop()
        for d in NEIGH:
            n = (x[0] + d[0], x[1] + d[1], x[2] + d[2])
            b = g.occ.get(n)
            if b is None or n in seen or n in rset:
                continue
            if b.type == "AirVent":
                vents[id(b)] = b
            elif b.lib.get("family") == "air ducts":
                seen.add(n)
                todo.append(n)
    working, why = [], []
    for b in vents.values():
        how = (["set to depressurise"] if getattr(b, "depressurize", False) else []) + \
              (["worked by " + ", ".join(sorted({AUTOMATION_NAMES.get(s.type, s.type) for s in onto.get(id(b), ())}))]
               if onto.get(id(b)) else []) + (["acts on %d thing%s itself" % (len(b.actions), "" if len(b.actions) == 1 else "s")]
                                               if b.actions else [])
        if how:
            working.append(b)
            why.append("; ".join(how))
    return list(vents.values()), working, why


def _exterior(airres, i, r):
    if airres["sealed"][i]:
        return False
    op = airres["env"]["open"]
    near = sum(1 for c in r if any((c[0] + d[0], c[1] + d[1], c[2] + d[2]) in op for d in NEIGH))
    return near >= EXTERIOR_SHARE * len(r)


def _blocks_of(g, r):
    """({id: block} in a room, {id: block} on its walls)."""
    inside = {id(g.occ[c]): g.occ[c] for c in r if c in g.occ}
    walls = {}
    for c in r:
        for d in NEIGH:
            b = g.occ.get((c[0] + d[0], c[1] + d[1], c[2] + d[2]))
            if b is not None and id(b) not in inside:
                walls[id(b)] = b
    return inside, walls


def _wall_blocks(g, r):
    inside, walls = _blocks_of(g, r)
    return list(inside.values()) + list(walls.values())


def _voters(g, r):
    """The blocks voting for a room's zones: in it (2 votes), on its walls (1). Where people live (a bed, a desk, a
    galley, a shower or toilet in the room), the machines in its walls don't vote: they serve the space on their
    other side (the owner, 2026-10-09: the frigate's cabin by the hangar, with two gas generators in its walls, is
    quarters, not engineering). A block's custom name naming a use (a door named "Captain's Quarters") adds NAME_W:
    a hint, not a qualifier."""
    inside, walls = _blocks_of(g, r)
    zs = {id(b): _family_zone(b) for b in list(inside.values()) + list(walls.values())}
    # (a cabin's: in a big open room the machines in its walls are its own, the Ogun refinery's reactor hall with a
    # locker corner; the zone split gives each its part)
    lives = len(r) * g.size ** 3 <= SPLIT_M3 and any(zs[id(b)] in LIVING for b in inside.values())
    # a locker (changing) room: lockers with showers or toilets, and no beds (the owner, 2026-10-09: lockers alone are
    # the room's equipment storage; a locker room is a changing area, its showers its own, its toilets a restroom)
    changing = (len(r) * g.size ** 3 >= LOCKER_ROOM_M3 and not any(_bed(b) for b in inside.values())
                and any(zs[id(b)] == "lockers" for b in bs_all(inside, walls))
                and any(zs[id(b)] in ("bathroom", "washroom") for b in inside.values()))
    out = []
    for bs, w in ((inside, 2), (walls, 1)):
        for b in bs.values():
            if w == 1 and not _faces_room(b, r):         # a wall block whose working face opens elsewhere
                continue
            z = zs[id(b)]
            if z == "lockers":
                z, w_ = ("locker room", w) if changing else ("cargo hold", min(w, LOCKER_W))
            elif z == "washroom" and changing:
                z, w_ = "locker room", w
            else:
                w_ = w
            if z and not (w == 1 and lives and z in MACHINES):
                out.append((b, z, w_))
            hint = _named(b)
            if hint and hint != z:
                out.append((b, hint, NAME_W))
    return out


def _faces_room(b, r):
    """Whether a wall block serves this room: its known working faces (the owner's use faces, else its model's
    interaction detectors) open onto it, or it has none known. The pirate towship's cryo pod faces up into its crew
    module, not down into the maintenance space under it (the owner, 2026-10-10)."""
    from ..lib import interior
    if b.key not in interior.USE_FACES and b.key not in interior.DETECTOR_FACES:
        return True
    rset = r if isinstance(r, (set, frozenset)) else set(r)
    return any((c[0] + d[0], c[1] + d[1], c[2] + d[2]) in rset for c in b.cells() for d in interior.access_dirs(b))


def bs_all(inside, walls):
    return list(inside.values()) + list(walls.values())


def signage(g, r):
    """A room's signage: men's, women's or mixed, when a name its builder gave a door of it or a block in it says so
    (characters' gender is cosmetic in the game; a locker room is gendered only by its signs). None when none does."""
    inside, walls = _blocks_of(g, r)
    for b in bs_all(inside, walls):
        name = _own_name(b)
        if not name:
            continue
        for sign, words in SIGNS:
            if any(re.search(r"\b%s\b" % re.escape(w), name) for w in words):
                return sign
    return None


def _own_name(b):
    """A block's name, lower case, when its builder gave it one (not its display name, or that with a number)."""
    name = (getattr(b, "name", None) or "").strip().lower()
    own = ((b.d or {}).get("display_name") or "").strip().lower()
    if not name or (own and re.sub(r"\s*\d+$", "", name) == own):
        return None
    return name


def _named(b):
    """The use a block's custom name names, if the builder named it: a name that is the block's own display name
    (with a number after it, as the game numbers copies) says nothing, nor does a word the display name has itself
    ("Laboratory O2/H2-Generator 2" is the generator's own name, not its room's: older defaults spell out what
    today's display name shortens, "Lab O2/H2 Generator")."""
    name = (getattr(b, "name", None) or "").strip().lower()
    if not name:
        return None
    own = ((b.d or {}).get("display_name") or "").strip().lower()
    if own and re.sub(r"\s*\d+$", "", name) == own:
        return None
    own_words = re.findall(r"[a-z]{3,}", own)

    def owns(w):                                   # the display name has the word, or a short form of it (lab)
        return w in own or any(w.startswith(o) for o in own_words)
    for z, words in NAME_WORDS.items():
        if any(re.search(r"\b%s\b" % re.escape(w), name) and not owns(w) for w in words):
            return z
    return None


SHAFTS = {"air ducts": "maintenance access", "ladders": "ladder shaft"}


SERVICE = {"air", "conveyors", "trusses, pipes and beams", "ladders", "air ducts"}   # service parts in a room
MAINTENANCE_M3 = 8 * 2.5 ** 3          # a maintenance space is small (a bigger room of the kind is a passage or hall)


def shaft_kind(g, r, voters=None):
    """A room that is a shaft only (air.py: ducts and ladders bound rooms): maintenance access (air ducts) or ladder
    shaft (ladders). With its voters: a small room with service parts in it (a vent, conveyors, pipes, a ladder) and
    nothing in it that makes a use is a maintenance space (the owner, 2026-10-10: the space under the pirate towship's
    crew module, with only a vent in it). None for any other room."""
    fams = {g.occ[c].lib.get("family") if g.occ.get(c) is not None else None for c in r}
    if len(fams) == 1 and next(iter(fams)) in SHAFTS:
        return SHAFTS[next(iter(fams))]
    if (voters is not None and len(r) * g.size ** 3 <= MAINTENANCE_M3 and not any(w == 2 for _, _, w in voters)
            and fams & SERVICE):
        return "maintenance"
    return None


def own_vote(voters, votes, m3=None, shaft=None):
    """(the room's own use, the runner-up) from its votes: the top one but the hangar's (the hangar rule decides
    that); a bed in the room makes it quarters unless another use clearly outweighs the beds: BED_OUTWEIGH times
    their votes and STRONG at least (the owner, 2026-10-09: beds give quarters priority; a desk there is the
    occupant's office furniture, a shower or toilet in the same room its en-suite, its lockers the occupant's; a room
    with beds is never a locker room). Without beds: showers with no toilet are a locker (changing) room's washroom,
    not a bathroom; toilets and showers among lockers are the locker room's own bathroom."""
    if shaft:                                         # a duct run or a ladder shaft: circulation of its own
        return shaft, None
    ranked = [kv for kv in votes.most_common() if kv[0] != "hangar"]
    helm = any(w == 2 and z == "bridge" and b.type == "Cockpit" for b, z, w in voters)
    beds = any(w == 2 and _bed(b) for b, _, w in voters)
    berth = any(w == 2 and b.lib.get("family") == "beds and cryo" for b, _, w in voters)   # a bed or a cryo pod
    if (helm and berth and m3 is not None and m3 <= CREW_MODULE_M3
            and any(w == 2 and z in CREW_USES for _, z, w in voters)):
        # a small craft's one room where its crew flies, sleeps and washes (the owner, 2026-10-09: the pirate towship's
        # "studio apartment"): a crew module, as a spacecraft's crew module is its crew's whole space, controls with it
        rest = [kv for kv in ranked if kv[0] not in BED_ROOM + ("bridge",)]
        return "crew module", (rest[0][0] if rest else "quarters")
    if beds:
        living = sum(votes.get(z, 0) for z in BED_ROOM)  # the quarters with what its occupants use in them
        rest = [kv for kv in ranked if kv[0] not in BED_ROOM]
        if rest and rest[0][1] >= STRONG and rest[0][1] >= BED_OUTWEIGH * votes.get("quarters", 0):
            ranked = rest + [("quarters", living)]
        else:
            ranked = [("quarters", living)] + rest
        return ranked[0][0], (ranked[1][0] if len(ranked) > 1 else None)
    if votes.get("bathroom") and votes.get("washroom") and not votes.get("locker room"):
        # a toilet makes a bathroom, its showers with it; a washroom is showers with no toilet (the owner, 2026-10-09)
        ranked = [("bathroom" if z == "washroom" else z, n) for z, n in ranked]
        merged = collections.Counter()
        for z, n in ranked:
            merged[z] += n
        ranked = merged.most_common()
    if votes.get("locker room"):                      # a changing area: the locker room with its toilets (a restroom
        lr = votes["locker room"] + votes.get("bathroom", 0)     # area in it, _split keeps them apart), against the rest
        ranked = sorted([("locker room", lr)] + [kv for kv in ranked if kv[0] not in ("locker room", "bathroom")],
                        key=lambda kv: (-kv[1], kv[0] == "locker room"))    # a tie: the room's other use
    return (ranked[0][0] if ranked else "passage"), (ranked[1][0] if len(ranked) > 1 else None)


def _bed(b):
    return b.lib.get("family") == "beds and cryo" and ("Bed" in b.subtype or "Bunk" in b.subtype)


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
        weight[near, zones.index(z)] += w * (HELM_CLAIM if _helm(b) else 1) * (1.0 - d[near] / (reach + 1.0))
    best = weight.argmax(1)
    need = np.array([WALK_CLAIM if c in walk else 1.0 for c in cells])
    claimed = weight.max(1) >= need
    zone_of = {c: (zones[best[i]] if claimed[i] else rest) for i, c in enumerate(cells)}
    # a block that makes a zone by itself (SOLO) keeps the air beside it as that zone: an open medbay in a hall
    solo = set()
    rset = set(cells)
    for b, z, w in voters:
        if z not in SOLO:
            continue
        for x in b.cells():
            for d in NEIGH:
                n = (x[0] + d[0], x[1] + d[1], x[2] + d[2])
                if n in rset and not any(o is not b and n in o.cells() for o, z2, _ in voters if z2 in SOLO):
                    zone_of[n] = z
                    solo.add(n)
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
            if len(part) >= min_cells or (lab in SOLO and any(x in solo for x in part)):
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


def _main_bridge(g, zone_of, forward):
    """Relabel every bridge zone but the main one `auxiliary controls` (see the docstring); {cell: label} changed."""
    cells = {c for c, z in zone_of.items() if z == "bridge"}
    parts, seen = [], set()
    for c in cells:
        if c in seen:
            continue
        part, todo = [], [c]
        seen.add(c)
        while todo:
            x = todo.pop()
            part.append(x)
            for d in NEIGH:
                n = (x[0] + d[0], x[1] + d[1], x[2] + d[2])
                if n in cells and n not in seen:
                    seen.add(n)
                    todo.append(n)
        parts.append(part)
    if len(parts) < 2:
        return {}

    def score(part):
        blocks = {}
        for c in part:
            for d in ((0, 0, 0),) + tuple(NEIGH):
                b = g.occ.get((c[0] + d[0], c[1] + d[1], c[2] + d[2]))
                if b is not None:
                    blocks[id(b)] = b
        sc = 0
        for b in blocks.values():
            if _helm(b):
                sc += 2 if forward is not None and b.vec("Forward") == tuple(forward) else 1
            elif _family_zone(b) == "bridge":
                sc += 1
        return sc, len(part)
    main = max(parts, key=score)
    return {c: "auxiliary controls" for part in parts if part is not main for c in part}


def bridge_scores(g, zone_of, forward):
    """[{cell (its lowest), cells, label, score, helms, command}] for each bridge zone (main and auxiliary): what
    _main_bridge chose between, for the bridges pass."""
    cells = {c for c, z in zone_of.items() if parent(z) == "bridge"}
    out, seen = [], set()
    for c in sorted(cells):
        if c in seen:
            continue
        part, todo = [], [c]
        seen.add(c)
        while todo:
            x = todo.pop()
            part.append(x)
            for d in NEIGH:
                n = (x[0] + d[0], x[1] + d[1], x[2] + d[2])
                if n in cells and n not in seen:
                    seen.add(n)
                    todo.append(n)
        blocks = {}
        for x in part:
            for d in ((0, 0, 0),) + tuple(NEIGH):
                b = g.occ.get((x[0] + d[0], x[1] + d[1], x[2] + d[2]))
                if b is not None:
                    blocks[id(b)] = b
        helms = [b for b in blocks.values() if _helm(b)]
        ahead = sum(1 for b in helms if forward is not None and b.vec("Forward") == tuple(forward))
        command = sum(1 for b in blocks.values() if not _helm(b) and _family_zone(b) == "bridge")
        out.append({"cell": [int(v) for v in min(part)], "cells": len(part), "label": zone_of[part[0]],
                    "score": 2 * ahead + (len(helms) - ahead) + command, "helms": len(helms), "ahead": ahead,
                    "command": command})
    return out


def rooms(model, airres, net, up=(0, 1, 0), walk=None, forward=None, forced=None):
    """(room rows, {cell: zone label}, {docking bay cell: its craft's grid index}). up, forward: the design's in grid axes (its decks are levels along up); walk:
    the cells a character stands in (walk.py), when walked."""
    walk = walk or set()
    g = model.main
    degree = collections.Counter()
    for d in airres["doors"]:
        for s in d["sides"]:
            if s != "space":
                degree[s] += 1
    transit = {a["room"] for a in net["automation"]["airlocks"]}       # a door out and a door in
    from .networks import targets
    onto = targets(model)[1]
    access = craft_access(g, airres, up)
    out, zone_of, bay_of = [], {}, {}      # bay_of: a docking bay cell's craft (one bay a craft)
    vol = g.size ** 3
    craft = _craft_cells(model)
    for i, r in enumerate(airres["rooms"]):
        voters = _voters(g, r)
        votes = collections.Counter()
        for _, z, w in voters:
            votes[z] += w
        top = votes.most_common(1)[0][1] if votes else 0
        # a hangar is the hangar rule's to call (its doors out, its clearance): hangar doors in a wall don't make a
        # room a hangar by their vote (the Gallant Cruiser's corridors with a hangar door at the end)
        own = own_vote(voters, votes, len(r) * vol, shaft_kind(g, r, voters)
                       or ("lift shaft" if i in airres.get("lift_shafts", ()) else None))[0]
        inside = collections.Counter()
        for _, z, w in voters:
            if w == 2:
                inside[z] += w
        big = len(r) * vol > SPLIT_M3
        doors = _wall_blocks(g, r)
        held = sum(1 for c in r if c in craft)
        acc = access[i]
        bay = ((big and (acc["hangar_out"] or acc["inner"]) and acc["clear"]) or (held > 0 and acc["any"]) or
               (i in transit and len(r) * vol > AIRLOCK_M3 and acc["hangar_out"] and acc["clear"]))
        helm = any(z == "bridge" and w == 2 and b.type == "Cockpit" for b, z, w in voters)
        outside = _exterior(airres, i, r)
        docks = {}                         # a cell beside a docked craft in an exterior room: that craft's bay
        if outside and not bay and held:
            for c in r:
                ids = set()
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        for dz in (-1, 0, 1):
                            ids |= craft.get((c[0] + dx, c[1] + dy, c[2] + dz), set())
                if ids:
                    docks[c] = bay_of[c] = min(ids)
        if bay:
            label = "hangar"
        elif outside:
            top_in = inside.most_common(1)[0] if inside else (None, 0)
            label = top_in[0] if top_in[1] >= 4 else "docking bay" if len(docks) == len(r) else "exterior deck"
        elif (i in transit and len(r) * vol <= AIRLOCK_M3 * AIRLOCK_MOST and top < STRONG and not helm
              and room_vents(g, r, onto)[1]):
            label = "airlock"
        elif i in transit and len(r) * vol <= AIRLOCK_M3 and top < STRONG and not helm:
            label = "manual airlock"
        elif degree[i] >= 3 and (sum(1 for c in r if c in walk) / max(len(r), 1) >= WALKWAY or
                                 (inside.most_common(1)[0][1] if inside else 0) / max(len(r), 1) < HALL_DENSITY):
            label = "hall"
        else:
            label = own
        if forced and i in forced:         # the owner's correction (corrections.py): the room is what they say
            label = forced[i]
            bay = label == "hangar"
        zones = None
        solo_in = any(z in SOLO and w == 2 and z != label for _, z, w in voters)
        if (big or (solo_in and label in ("hall", "passage", "engineering", "cargo hold", "quarters", "office",
                                          "locker room", "bridge", "crew module")))                and parent(label) != "airlock" and len(votes) > 0:
            # a facility claims the floor beside its own blocks; the rest of its air is walkway (the owner, 2026-10-09:
            # the Ogun refinery's hallway past the reactors isn't its locker room)
            rest = "hangar" if bay else label if outside else "hall" if (degree[i] >= 2 or label == "hall"
                                                                          or label in FACILITY) else label
            z = _split(g, r, voters, rest, walk)
            z.update({c: "docking bay" for c in docks})
            counts = collections.Counter(z.values())
            if len(counts) > 1:
                zones = dict(counts.most_common())
            zone_of.update(z)
        elif docks and label != "docking bay":
            zone_of.update({c: "docking bay" if c in docks else label for c in r})
            zones = dict(collections.Counter(zone_of[c] for c in r).most_common())
        if zones is None:
            zone_of.update({c: label for c in r})
        # zones sharing this air are open to each other (no wall between them): a room of one zone is enclosed
        open_zones = sorted(zones) if zones and len(zones) > 1 else []
        out.append({"room": i, "cells": len(r), "label": label, "votes": dict(votes.most_common(4)),
                    "signage": signage(g, r) if parent(label) in SIGNED else None,
                    "open_zones": open_zones,
                    "doors": degree[i], "hub": degree[i] >= 3, "transit": i in transit,
                    "decks": len({int(np.dot(c, up)) for c in r}), "zones": zones,
                    "exterior": outside, "docked": len(set().union(*(craft[c] for c in r if c in craft))) if held else 0})
    aux = _main_bridge(g, zone_of, forward)
    if aux:
        zone_of.update(aux)
        for row in out:
            r = airres["rooms"][row["room"]]
            if row["zones"]:
                row["zones"] = dict(collections.Counter(zone_of[c] for c in r).most_common())
            elif row["label"] == "bridge" and any(c in aux for c in r):
                row["label"] = "auxiliary controls"
    for row in out:
        row["kind"] = parent(row["label"])
    return out, zone_of, bay_of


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


def analyse(model, fr, airres, net, walk=None, forced=None):
    """forced: {room index: label}, the owner's corrections."""
    rr, zone_of, bay_of = rooms(model, airres, net, DIRS[fr["up"]] if fr else (0, 1, 0), set(walk or ()),
                        DIRS[fr["forward"]] if fr else None, forced)
    spaces, relabel = craft_spaces(model, fr, zone_of, _craft_cells(model)) if fr else ([], {})
    if relabel:                                    # exterior-deck cells a craft space takes in
        zone_of.update(relabel)
        for row in rr:
            r = airres["rooms"][row["room"]]
            if not any(c in relabel for c in r):
                continue
            counts = collections.Counter(zone_of[c] for c in r)
            if len(counts) > 1:
                row["zones"] = dict(counts.most_common())
            else:
                row["label"], row["zones"] = next(iter(counts)), None
            row["kind"] = parent(row["label"])
    rows, summary = placement(model, fr, airres, (rr, zone_of))
    # the zones' cells (the overlay's rooms and the design's), kept out of the report
    zones = []
    for row in rr:
        r = airres["rooms"][row["room"]]
        if row["zones"] or any(c in bay_of for c in r):     # each zone a connected part; each craft its own bay
            parts = []
            for lab in set((zone_of[c], bay_of.get(c)) for c in r):
                cells = {c for c in r if (zone_of[c], bay_of.get(c)) == lab}
                while cells:
                    part, todo = [], [cells.pop()]
                    while todo:
                        x = todo.pop()
                        part.append(x)
                        for d in NEIGH:
                            n = (x[0] + d[0], x[1] + d[1], x[2] + d[2])
                            if n in cells:
                                cells.discard(n)
                                todo.append(n)
                    parts.append((lab[0], part))
            for lab, cs in sorted(parts, key=lambda kv: -len(kv[1])):
                zones.append({"room": row["room"], "label": lab, "kind": parent(lab), "cells": cs})
        else:
            zones.append({"room": row["room"], "label": row["label"], "kind": parent(row["label"]), "cells": list(r)})
    subs = subgrid_zones(model, any(z == "bridge" for z in zone_of.values()))
    from .modules import subtree
    rigs = {sg.index for z in subs if z["kind"] == "tool rig" for c in model.main.children if c.index == z["grid"]
            for sg in subtree(c)}
    ports, odd, conn_rows = connectors(model, zone_of, spaces, rigs)
    machines = machinery_zones(model, zone_of)
    # a rig on a joint is one apparatus: its mount, the mechanisms beside it and the rig tools near it join it
    g = model.main
    for z in subs:
        if z["kind"] != "tool rig":
            continue
        child = g.children[[c.index for c in g.children].index(z["grid"])]
        cells = set(z["cells"]) | set(child.joint.cells())
        grew = True
        while grew:
            grew = False
            for b in g.blocks:
                if b.type in APPARATUS and not cells.issuperset(b.cells()) and _near(cells, set(b.cells())):
                    cells |= set(b.cells())
                    grew = True
            for m in [m for m in machines if m["kind"] == "tool rig" and _near(cells, set(m["cells"]))]:
                cells |= set(m["cells"])
                z["blocks"] += m["blocks"]
                machines.remove(m)
                grew = True
        z["cells"] = sorted(cells)
    zones += subs + machines + [{k: v for k, v in sp.items() if k != "_all"} for sp in spaces if sp["cells"]]
    return {"rooms": rr, "placement": summary, "blocks": rows, "_zones": zones,
            "subgrids": [{k: v for k, v in z.items() if k != "cells"} for z in subs],
            "machinery": [{k: v for k, v in z.items() if k not in ("cells", "room", "machinery")} for z in machines],
            "craft_spaces": [{"label": sp["label"], "cells": len(sp["_all"]), "open_above": sp["open_above"],
                              "connectors": sp["connectors"], "positions": sp["positions"]} for sp in spaces],
            "connectors": {"purposes": ports, "unexplained": odd}, "_connectors": conn_rows,
            "_bridge": bridge_scores(model.main, zone_of, DIRS[fr["forward"]] if fr else None)}
