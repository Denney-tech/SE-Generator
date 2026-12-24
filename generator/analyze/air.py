"""Envelope and air: the design's hull volume and its rooms, on the main grid.

Envelope: open space is every empty cell reachable from outside the bounding box through empty
cells. Everything else (blocks, and the empty cells they enclose) is the envelope, the hull
volume a generator shapes. Skin cells are blocks with a face on open space.

Air: the game's gas flood (MyGridGasSystem), as sebp.leaks does it for one room: a face between two
cells seals when either block seals it (a block's per-face pressurisation data, or airtight as a
whole); cells within one block connect unless it is airtight; doors count as closed, sealed as the game
seals them (MyGridGasSystem.IsAirtightBlock, IsDoorAirtight): a face marked pressurised always, or when
closed, seals; a door or advanced door also seals its faces with no mount point (its doorway); a sliding
door its Front, a hangar door Front and Back. A door's other faces let air by: a door standing free, or
beside open passages, leaks round itself as in the game (a door set in a wall doesn't: the wall seals).
A door only the stored dump knows (no mount data) seals every face, as it always did. The air volumes are the
compartments (rooms() below), each sealed (the flood from outside doesn't reach it) or leaky.
Rooms are compartments, or their parts where a character can't walk from one to the other (the air
gets round a door through a block nobody can pass: _rooms_in()); each room keeps its compartment's
sealed flag, and `compartment` names it (research/terminology.md: compartment and room). Doors join
rooms into the room graph; an airlock is a room with a door to space or to a leaky room, and a different
one to a sealed room, whose air is its own: no room people enter by a door shares its compartment
(networks.automation).

The blocks' airtightness (IsAirTight, the per-face facts) is the installed game's, read from its
definitions and the blueprint's mods (blockdefs.py) over the stored dump.
"""
import collections

from .model import DIRS, NEIGH

DOOR_TYPES = {"Door", "AdvancedDoor", "AirtightSlideDoor", "AirtightHangarDoor"}


def seals(b, cell, v):
    """Whether a block's face in one of its cells holds air, its doors closed: the game's own answer (blockdefs.py)."""
    if not b.d:
        return b.type in DOOR_TYPES                   # a door nobody defines: closed, sealed
    whole = b.d.get("sealed")
    if whole is not None:
        return whole
    return b.local_dir(v) in b.d["seals"].get("%d,%d,%d" % b.local_cell(cell), ())


def _box(g):
    lo, hi = g.lo - 1, g.hi + 1
    return lo, hi


def _inside(c, lo, hi):
    return all(lo[i] <= c[i] <= hi[i] for i in range(3))


def envelope(g):
    lo, hi = _box(g)
    start = tuple(int(x) for x in lo)
    out = {start}
    q = collections.deque([start])
    while q:
        c = q.popleft()
        for d in NEIGH:
            n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            if n in out or n in g.occ or not _inside(n, lo, hi):
                continue
            out.add(n)
            q.append(n)
    volume = set()
    for x in range(int(g.lo[0]), int(g.hi[0]) + 1):
        for y in range(int(g.lo[1]), int(g.hi[1]) + 1):
            for z in range(int(g.lo[2]), int(g.hi[2]) + 1):
                if (x, y, z) not in out:
                    volume.add((x, y, z))
    skin = {c for c in g.occ if any((c[0] + d[0], c[1] + d[1], c[2] + d[2]) in out for d in NEIGH)}
    enclosed = {c for c in volume if c not in g.occ}
    return {"open": out, "volume": volume, "skin": skin, "enclosed": enclosed}


def _open_between(g, a, b):
    ba, bb = g.occ.get(a), g.occ.get(b)
    if ba is not None and ba is bb:
        return not (ba.d and ba.d.get("airtight") is True)
    v = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    if ba is not None and seals(ba, a, v):
        return False
    if bb is not None and seals(bb, b, (-v[0], -v[1], -v[2])):
        return False
    return True


def _solid(b):
    """A block no air enters: airtight as a whole (a door the library knows isn't: seals() says which of its faces
    hold; one it doesn't know is solid)."""
    if b.type in DOOR_TYPES and (not b.d or b.d.get("mount_sides") is None):
        return True
    return b.d is not None and b.d.get("airtight") is True


# blocks a character stands among: a room's cells are empty cells and cells of these
OCCUPIABLE = {"catwalks", "corridors and passages", "passages", "stairs and ramps", "ladders", "floors and structural",
              "railings and trim", "interior lights and inset decor", "neon", "screens", "furniture", "couches", "desks",
              "command furniture", "cockpits and seats", "beds and cryo", "medical", "survival kits", "button panels",
              "control and access panels", "kitchen", "food processors", "food dispensers", "bathrooms",
              "entertainment", "inset storage", "lab screens and billboards", "laboratory decor", "planters", "air"}


def occupiable(b):
    return b is None or b.lib.get("family") in OCCUPIABLE


def _flood(g, seeds, allowed):
    """Connected sets of `allowed` cells (a set, or None for every non-solid cell in the box), joined
    across faces that don't seal."""
    lo, hi = _box(g)
    seen, out = set(), []
    for s in seeds:
        if s in seen:
            continue
        reg = {s}
        seen.add(s)
        q = collections.deque([s])
        while q:
            c = q.popleft()
            for d in NEIGH:
                n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                if n in seen or not _inside(n, lo, hi):
                    continue
                if allowed is not None and n not in allowed:
                    continue
                nb = g.occ.get(n)
                if nb is not None and _solid(nb):
                    continue
                if not _open_between(g, c, n):
                    continue
                seen.add(n)
                reg.add(n)
                q.append(n)
        out.append(reg)
    return out


def rooms(g, env):
    """(space, [(cells, sealed)]). Sealed rooms are the air regions the gas flood from outside doesn't
    reach (every cell of them, machinery included, as the game counts a room). Leaky rooms are the
    spaces a character can be in (empty cells and OCCUPIABLE blocks: catwalks, corridors, seats,
    furniture ...) inside the envelope that the flood does reach, joined where faces don't seal; hull
    machinery that doesn't hold air (thrusters, conveyors, slopes) is never part of one, so a leaky
    hull doesn't become one big room."""
    lo, _ = _box(g)
    space = _flood(g, [tuple(int(v) for v in lo)], None)[0]
    nodes = [c for c in sorted(env["volume"]) if c not in space and not (g.occ.get(c) is not None and _solid(g.occ[c]))]
    sealed = _flood(g, nodes, set(nodes))
    leaky_cells = {c for c in env["volume"] if c in space and occupiable(g.occ.get(c))}
    leaky = _flood(g, sorted(leaky_cells), leaky_cells)
    return space, [(r, True) for r in sealed] + [(r, False) for r in leaky]


def _door_cells(g, b):
    """The cells a door opens onto: through the faces its definition doesn't seal always (a sliding
    door's Front and Back, a hatch's Top and Bottom ...); Front and Back when it has no such data."""
    out = set()
    press = (b.d or {}).get("pressurized", {})
    for c in b.cells():
        faces = press.get("%d,%d,%d" % b.local_cell(c))
        dirs = [k for k in DIRS if k not in faces["always"]] if faces else ["Forward", "Backward"]
        for ld in dirs:
            d = b.vec(ld)
            n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            if g.occ.get(n) is not b:
                out.add(n)
    return out


def analyse(model, shafts=None):
    """Rooms are air regions a character can be in: with an empty cell, or with a door opening onto
    them (the III's rooms are full of catwalks, corridors and seats). Other sealed regions are pockets
    (the inside of a conveyor-duct run, a tank's spare cell) and are only counted. shafts: {cell: axis} of
    the vertical lifts (lifts.shafts): they part the floors they serve as ladders do; `lift_shafts` names
    the rooms that are such a shaft."""
    g = model.main
    env = envelope(g)
    space, regs = rooms(g, env)
    door_cells = {id(b): _door_cells(g, b) for b in g.blocks if b.type in DOOR_TYPES}
    opened = set().union(*door_cells.values()) if door_cells else set()
    real, pockets, sealed = [], [], []
    for r, sl in regs:
        if all(g.occ.get(c) is not None and g.occ[c].type in DOOR_TYPES for c in r):
            pockets.append(r)                              # a door's own cells holding air: never a room by themselves
        elif any(c not in g.occ for c in r) or r & opened:
            real.append(r)
            sealed.append(sl)
        else:
            pockets.append(r)
    # rooms within a compartment: where people can't walk from one part of an air volume to another (the air leaks
    # round a door through a block they can't pass), the parts are rooms of their own
    compartment = list(range(len(real)))
    for i in range(len(real)):
        parts, ducted = _rooms_in(g, real[i], opened, shafts)
        pockets.extend(ducted)                             # air behind the ducts: no room's (machinery, a duct run)
        if len(parts) > 1 or ducted:
            real[i] = parts[0]                             # the biggest keeps the index; the rest go at the end
            for p in parts[1:]:
                real.append(p)
                sealed.append(sealed[i])
                compartment.append(i)
    room_of = {}
    for i, r in enumerate(real):
        for c in r:
            room_of[c] = i
    doors = []
    for b in g.blocks:
        if b.type not in DOOR_TYPES:
            continue
        sides = set()
        for n in door_cells[id(b)]:
            if n in room_of:
                sides.add(room_of[n])
            elif n in space or n in env["open"]:
                sides.add("space")
        doors.append({"block": b, "sides": sides})
    return {"env": env, "space": space, "rooms": real, "sealed": sealed, "pockets": pockets, "room_of": room_of,
            "doors": doors, "compartment": compartment,
            "lift_shafts": [k for k, rr in enumerate(real) if shafts and rr and all(c in shafts for c in rr)]}


def merge(a, i, j):
    """Room j joins room i (i < j), in place: the rooms after j move down one; doors, compartments and the lift shafts
    follow (the owner's "these are one room": corrections.join_rooms)."""
    a["rooms"][i] = set(a["rooms"][i]) | set(a["rooms"][j])
    del a["rooms"][j]
    a["sealed"][i] = a["sealed"][i] and a["sealed"][j]
    del a["sealed"][j]
    if a.get("compartment"):
        del a["compartment"][j]
    a["lift_shafts"] = [k if k < j else k - 1 for k in a.get("lift_shafts", ()) if k != j]

    def moved(s):
        return s if s == "space" else i if s == j else s - 1 if s > j else s
    for d in a["doors"]:
        d["sides"] = {moved(s) for s in d["sides"]}
    a["room_of"] = {c: k for k, r in enumerate(a["rooms"]) for c in r}


ROOM_MIN = 8                                      # cells: a part of an air volume this big (or with a door) is a room


def _fam(g, c):
    b = g.occ.get(c)
    return b.lib.get("family") if b is not None else None


def _rooms_in(g, r, opened, shafts=None):
    """A compartment's rooms: the parts of it a character can be in (empty and OCCUPIABLE cells) that they can't
    walk between, each with a door opening onto it or ROOM_MIN cells or more (the Gallant Cruiser's hangar and lift
    room: one air volume, as the air gets round the Gate between them through an irrigation block and armour
    panels; the owner, 2026-10-09). The rest of the compartment (machinery, small nooks) goes to the nearest room
    through the air.
    Shafts bound rooms (the owner, 2026-10-09):
      air ducts      a maintenance access a character crawls through: the ducts are a room of their own, and what lies
                     only behind them is a room of its own (the pirate towship's cargo rooms)
      ladders        vertical circulation that parts one floor from the next, vertically only (the owner,
                     2026-10-10): a step along a ladder's climb (its Up) is barred, a step across it isn't, so floors
                     joined only by a ladder are rooms of their own (the mobile shipyard's bridge, up a ladder from
                     the floor below) while a room on one floor stays whole past it (the pirate towship's bathroom
                     beside its ladder). Ladder cells left between floors are a shaft, a room of its own; a ladder
                     whose floors share open air besides (a gallery over the floor it climbs from) joins its room
    A self-contained bathroom block (one with its own door: LargeBlockBathroom, not the open one) is a one-cell
    bathroom of its own unless its room justifies it (a berth: quarters, a suite, a crew module; other toilets or
    showers: a bigger bathroom). Lockers don't: they're the room's storage.
    ([rooms: the walked ones, the biggest first, then the shafts and what's behind them], []); ([r], []) when it's
    one room."""
    duct = {c for c in r if _fam(g, c) == "air ducts"}
    ladder = {c for c in r if _fam(g, c) == "ladders"}
    lift = {c: shafts[c] for c in r if shafts and c in shafts}     # a vertical lift's shaft: it parts floors too
    bound = duct
    free = {c for c in r if occupiable(g.occ.get(c)) and c not in bound}

    def climbs(x, n):
        """Whether a step parts rooms at a ladder: along its climb (it joins the floors as a door joins rooms, they
        stay rooms of their own), or through its back (mounted there: a wall). Its front and sides are open (the
        owner, 2026-10-10: a ladder lets a character through five of its six faces)."""
        d = (n[0] - x[0], n[1] - x[1], n[2] - x[2])
        for c in (x, n):
            if c in lift and abs(sum(lift[c][i] * d[i] for i in range(3))) == 1:
                return True
        for c, out in ((x, d), (n, (-d[0], -d[1], -d[2]))):
            if c in ladder:
                b = g.occ[c]
                v = b.vec("Up")
                if abs(v[0] * d[0] + v[1] * d[1] + v[2] * d[2]) == 1 or tuple(out) == tuple(b.vec("Backward")):
                    return True
        return False
    parts, seen = [], set()
    for s in sorted(free):
        if s in seen:
            continue
        part, todo = {s}, [s]
        seen.add(s)
        while todo:
            x = todo.pop()
            for d in NEIGH:
                n = (x[0] + d[0], x[1] + d[1], x[2] + d[2])
                if n in free and n not in seen and not climbs(x, n) and _open_between(g, x, n):
                    seen.add(n)
                    part.add(n)
                    todo.append(n)
        parts.append(part)
    climbers = ladder | set(lift)
    rooms_ = [p for p in parts if (len(p) >= ROOM_MIN or p & opened or p & _beside(climbers)) and not p <= climbers]
    if not rooms_:
        return [r], []
    # everything else joins the nearest room through the air (breadth first from every room at once), never through
    # a duct or a ladder
    owner = {c: k for k, p in enumerate(rooms_) for c in p}
    q = collections.deque(sorted(owner))
    while q:
        x = q.popleft()
        for d in NEIGH:
            n = (x[0] + d[0], x[1] + d[1], x[2] + d[2])
            if n in r and n not in owner and n not in bound and n not in climbers and _open_between(g, x, n):
                owner[n] = owner[x]
                q.append(n)
    out = [set() for _ in rooms_]
    for c in owner:
        out[owner[c]].add(c)
    shafts = []
    for part in _parts(ladder - set(owner)) + _parts(set(lift) - set(owner)):   # a ladder (or lift) between parts
        # of one room joins it; else it's a shaft
        rooms_by = {owner[n] for x in part for d in NEIGH
                    for n in [(x[0] + d[0], x[1] + d[1], x[2] + d[2])] if n in owner}
        if len(rooms_by) == 1:
            out[next(iter(rooms_by))] |= part
        else:
            shafts.append(part)
    taken = set().union(*out) | set().union(*shafts) if shafts else set().union(*out)
    rest = set(r) - taken
    extra = shafts + _parts(rest & duct) + _parts(rest - duct)
    rooms = [p for p in out if p] + extra
    rooms = _own_bathrooms(g, rooms)
    if len(rooms) == 1:
        return [r], []
    walked = sorted(rooms[:len([p for p in out if p])], key=len, reverse=True)
    return walked + sorted(rooms[len(walked):], key=len, reverse=True), []


SELF_BATHROOM = ("Bathroom",)                        # subtypes ending so: the closed bathroom block, with its own door


def _beside(cells):
    return {(c[0] + d[0], c[1] + d[1], c[2] + d[2]) for c in cells for d in NEIGH}


def _own_bathrooms(g, rooms):
    """rooms with each self-contained bathroom block split off as a room of its own where its room doesn't justify it
    (_rooms_in's docstring); the split-off ones at the end."""
    out, extra = [], []
    for p in rooms:
        blocks = {id(g.occ[c]): g.occ[c] for c in p if g.occ.get(c) is not None}
        baths = [b for b in blocks.values() if b.subtype.endswith(SELF_BATHROOM)]
        if not baths:
            out.append(p)
            continue
        others = [b for b in blocks.values() if b not in baths]
        # a berth (bed or cryo pod: quarters, a suite, a crew module) or other toilets and showers (a bigger bathroom);
        # lockers don't: they're storage, and a locker room's toilets are restrooms of their own anyway
        justified = any(b.lib.get("family") == "beds and cryo" or "Toilet" in b.subtype or "Shower" in b.subtype
                        for b in others) or len(baths) > 1
        if justified:
            out.append(p)
            continue
        cells = {tuple(c) for b in baths for c in b.cells()} & p
        if cells and p - cells:
            out.append(p - cells)
            extra.append(cells)
        else:
            out.append(p)
    return out + extra


def _parts(cells):
    """Face-connected parts of a set of cells."""
    cells, out = set(cells), []
    while cells:
        part, todo = set(), [cells.pop()]
        while todo:
            x = todo.pop()
            part.add(x)
            for d in NEIGH:
                n = (x[0] + d[0], x[1] + d[1], x[2] + d[2])
                if n in cells:
                    cells.discard(n)
                    todo.append(n)
        out.append(part)
    return out
