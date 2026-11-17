"""Rooms that move, the first slice (plan Step 3; the owner, 2026-11-16: "move one wall"): one wall of a room shifted
along its normal, the room on one side growing and what's on the other side shrinking.

  plan(gx, room, at, by) -> {"moves": [(element, new Min)], "removes": [element], "adds": [(template element, cell)],
                             "notes": [str], "gained": n cells, "wall": n blocks}
        gx: the grid's XML element; room: an open (air) cell of the room; at: a cell of the wall, next to the room's
        air along one grid axis (that axis is the wall's normal, pointing out of the room); by: cells, positive out of
        the room (it grows), negative into it (it shrinks). Raises ValueError with the reason when the wall can't move.

How it reads the grid (no analysis needed, so it works mid-edit):
  the room      the air reached from `room` through open cells, with the blocks standing in it (any block that isn't
                a wall piece and touches that air)
  the wall      the wall pieces (armour, interior walls and floors, windows) and doors in the plane of `at` that face
                the room or the blocks standing in it; a piece thicker than the plane, and anything else in the plane
                (a conveyor through the wall), stays where it is
  mounted       blocks on either face of the wall that touch nothing but the wall (screens, panels, lights): they move
                with it when their new cells are free, else stay, said so
What a move does:
  - the wall's pieces and doors move `by` along the normal;
  - where they land: wall pieces are replaced; a machine is shifted further along (up to SHIFT cells, onto free
    cells, keeping a wall piece or floor under or behind it as before), else the move is refused, naming it;
  - between the old and the new plane, wall pieces are carved out; machines stay, and now stand in the other room;
  - the strip gained is sealed: an open cell beside it that isn't the growing side's own air gets a wall piece like
    the wall's most common one (so a wall moved into a wider room grows its own side walls, and the wider room loses
    that floor);
  - stairs, ladders and ramps are never shifted (they join two levels): a wall, floor or ceiling that would land
    on one is refused;
  - never through the hull: a landing, carved or sealing cell that is open to space refuses the move (growing the
    hull is a later slice), and so does a result where the room's air reaches anything it didn't before.
"""
import collections
import copy

import numpy as np

from . import edit

AXES = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
ROOM_CAP = 60000          # cells: more open air than this from the seed isn't a room
SHIFT = 3                 # how far a machine in the way is pushed along
LINKS = ("Stairs", "Ladder", "Ramp", "Elevator")      # what joins two levels: never shifted out of a wall's way
DOORS = ("Door", "AdvancedDoor", "AirtightSlideDoor", "AirtightHangarDoor")


def is_wall(key):
    """A wall piece: what a wall is made of and what a moved wall may replace or carve."""
    if edit.is_fill(key):
        return True
    t, _, sub = key.partition("/")                           # and the walls, floors and windows of other sets (mods'
    return t == "CubeBlock" and any(w in sub for w in ("Window", "Floor", "Wall", "Ceiling"))   # hangar floors ...)


def is_door(key):
    return key.split("/")[0] in DOORS


def _add(c, d, k=1):
    return (c[0] + d[0] * k, c[1] + d[1] * k, c[2] + d[2] * k)


def _outside(occ):
    """The open cells joined to space: a test fn(cell) (the grid's box and a margin, flooded from its corner)."""
    from scipy import ndimage
    pts = np.array(list(occ))
    lo = pts.min(0) - 2
    shape = pts.max(0) + 2 - lo + 1
    solid = np.zeros(shape, bool)
    solid[tuple((pts - lo).T)] = True
    lab, _ = ndimage.label(~solid)
    out = lab == lab[0, 0, 0]

    def outside(c):
        v = (c[0] - lo[0], c[1] - lo[1], c[2] - lo[2])
        return any(not 0 <= v[i] < shape[i] for i in range(3)) or bool(out[v])
    return outside


def _air(occ, seed, outside, extra=()):
    """The open cells reached from seed (extra: cells counted as occupied): a set; ValueError when it's no room."""
    if seed in occ or seed in extra:
        raise ValueError("the room's cell %s isn't open" % (seed,))
    if outside(seed):
        raise ValueError("that cell is open to space: not a closed room")
    seen, todo = {seed}, [seed]
    while todo:
        c = todo.pop()
        for d in AXES:
            n = _add(c, d)
            if n in seen or n in occ or n in extra:
                continue
            seen.add(n)
            todo.append(n)
        if len(seen) > ROOM_CAP:
            raise ValueError("more than %d open cells from there: not a closed room" % ROOM_CAP)
    return seen


def _stands(e, cells, to, occ, after, info):
    """A shifted block keeps its footing: where a wall piece or floor was under it (under its own Up: furniture stands
    upright), one is under it at its new cells too. So nothing is pushed up off its floor or out over a drop."""
    up = edit.blueprint_vec(edit._block_of(e)[3])
    down = tuple(-int(x) for x in up)
    mine, new = set(cells), set(to)
    had = any(_add(x, down) in occ and _add(x, down) not in mine and is_wall(info[id(occ[_add(x, down)])][1]) for x in cells)
    if not had:
        return True
    return all(_add(x, down) in new or (_add(x, down) in after and is_wall(info[id(after[_add(x, down)])][1])) for x in to)


def room(gx, cell):
    """The room holding the open cell `cell`, as plan() reads one: {cells, size [x, y, z], blocks: [{min, key, name}]
    standing in it, doors: [{min, key, name}] in its walls, walls: {"+x": n, ...} wall cells facing it a side}.
    ValueError when the cell isn't in a closed room."""
    cell = tuple(int(v) for v in cell)
    info, occ = {}, {}
    for e in gx.find("CubeBlocks"):
        key, mn, f, u = edit._block_of(e)
        cells = edit._cells(key, mn, f, u)
        info[id(e)] = (e, key, mn)
        for c in cells:
            occ[c] = e
    A = _air(occ, cell, _outside(occ))
    standing, doors = {}, {}
    faces = collections.Counter()
    for c in A:
        for dd in AXES:
            n = _add(c, dd)
            e = occ.get(n)
            if e is None:
                continue
            key = info[id(e)][1]
            if is_door(key):
                doors[id(e)] = e
                faces[dd] += 1
            elif is_wall(key):
                faces[dd] += 1
            else:
                standing[id(e)] = e
    pts = np.array(sorted(A))
    row = lambda e: {"min": list(info[id(e)][2]), "key": info[id(e)][1], "name": e.findtext("CustomName")}
    name = lambda dd: "+-"[sum(dd) < 0] + "xyz"[next(i for i in range(3) if dd[i])]
    return {"cells": [list(c) for c in sorted(A)], "size": [int(v) for v in pts.max(0) - pts.min(0) + 1],
            "blocks": sorted((row(e) for e in standing.values()), key=lambda r: r["min"]),
            "doors": sorted((row(e) for e in doors.values()), key=lambda r: r["min"]),
            "walls": {name(dd): n for dd, n in sorted(faces.items())}}


def plan(gx, room, at, by):
    room, at, by = tuple(int(v) for v in room), tuple(int(v) for v in at), int(by)
    if not by:
        raise ValueError("no distance to move the wall by")
    d = tuple(at[i] - room[i] for i in range(3))
    if sorted(abs(v) for v in d) != [0, 0, 1]:
        raise ValueError("the wall's cell must be next to the room's cell along one axis")
    ax = next(i for i in range(3) if d[i])
    cb = gx.find("CubeBlocks")
    info, occ = {}, {}                                      # id(element) -> (element, key, cells); cell -> element
    for e in cb:
        key, mn, f, u = edit._block_of(e)
        cells = edit._cells(key, mn, f, u)
        info[id(e)] = (e, key, cells)
        for c in cells:
            occ[c] = e
    key_at = lambda c: info[id(occ[c])][1]
    outside = _outside(occ)
    A = _air(occ, room, outside)
    p = at[ax]
    # the blocks standing in the room: not wall pieces, touching its air
    standing = set()
    for c in A:
        for dd in AXES:
            n = _add(c, dd)
            if n in occ and not is_wall(key_at(n)) and not is_door(key_at(n)):
                standing.add(id(occ[n]))
    inroom = set(A) | {c for i in standing for c in info[i][2]}
    # the wall: wall pieces and doors in the plane that face the room
    wall = {}
    for c, e in occ.items():
        if c[ax] != p or _add(c, d, -1) not in inroom:
            continue
        key = info[id(e)][1]
        if not (is_wall(key) or is_door(key)):
            continue
        if any(x[ax] != p for x in info[id(e)][2]):
            continue                                        # thicker than the plane: it stays
        wall[id(e)] = e
    if id(occ.get(at)) not in wall:
        raise ValueError("no wall piece or door at %s facing that room" % (at,))
    X = {c for i in wall for c in info[i][2]}               # the wall's cells
    notes = []
    sign = 1 if by > 0 else -1
    step = tuple(v * sign for v in d)                       # the way the wall travels
    n = abs(by)
    L = {_add(c, step, n) for c in X}                       # where it lands
    between = {_add(c, step, k) for c in X for k in range(1, n)}
    # mounted blocks: on either face of the wall, touching nothing but the wall (and each other)
    mounted = {}
    for side in (-1, 1):
        cand = {}
        for c in X:
            q = _add(c, d, side)
            e = occ.get(q)
            if e is None or id(e) in wall:
                continue
            key = info[id(e)][1]
            if is_wall(key) or is_door(key) or any(x[ax] != p + side for x in info[id(e)][2]):
                continue
            cand[id(e)] = e
        changed = True
        while changed:                                      # only those held by the wall and by each other
            changed = False
            for i in list(cand):
                for c in info[i][2]:
                    for dd in AXES:
                        q = _add(c, dd)
                        o = occ.get(q)
                        if o is None or o is cand[i] or id(o) in wall or id(o) in cand:
                            continue
                        del cand[i]
                        changed = True
                        break
                    if i not in cand:
                        break
        mounted.update(cand)
    moving = dict(wall)
    removes, moves, pushed = {}, {}, {}
    after = dict(occ)                                       # the grid as it will stand: cell -> element

    def skin(i):                                            # a piece of the hull's skin: it touches space
        return any(outside(_add(x, dd)) for x in info[i][2] for dd in AXES)

    def clear(i):
        for c in info[i][2]:
            if after.get(c) is info[i][0]:
                del after[c]
    for i in moving:
        clear(i)
    # what stands where the wall lands
    for c in sorted(L):
        e = after.get(c)
        if e is None:
            continue
        i = id(e)
        key = info[i][1]
        if is_wall(key):
            if skin(i):
                raise ValueError("the wall would land in the hull's skin (growing the hull comes later)")
            removes[i] = e
            clear(i)
            continue
        if i in mounted:
            continue                                        # (decided below)
        if is_door(key):
            raise ValueError("a door of another wall (%s) is where the wall would land" % key.split("/")[1])
        if any(w in key for w in LINKS):
            raise ValueError("%s is where the wall would land: it joins two levels and can't be shifted (moving a "
                             "deck comes with room relocation)" % key.split("/")[1])
        # a machine: pushed further along
        cells = info[i][2]
        held = {dd for x in cells for dd in AXES if _add(x, dd) in occ and occ[_add(x, dd)] is not e
                and is_wall(key_at(_add(x, dd))) and dd != tuple(-v for v in step) and dd != step}
        clear(i)
        done = False
        for k in range(1, SHIFT + 1):
            to = [_add(x, step, k) for x in cells]
            if any(x in L or x in between or outside(x) for x in to):
                continue
            if any(x in after for x in to):
                continue
            if held and not any(_add(x, dd) in after and is_wall(info[id(after[_add(x, dd)])][1]) for x in to for dd in held):
                continue
            if not _stands(e, cells, to, occ, after, info):
                continue
            pushed[i] = (e, k)
            for x in to:
                after[x] = e
            done = True
            break
        if not done:
            name = e.findtext("CustomName") or key.split("/")[1]
            raise ValueError("%s is where the wall would land, with no free place within %d cells to shift it to "
                             "(moving it elsewhere comes with room relocation)" % (name, SHIFT))
    # carved: wall pieces between the old and the new plane
    for c in sorted(between):
        e = after.get(c)
        if e is not None and is_wall(info[id(e)][1]) and all(x in between or x in L for x in info[id(e)][2]):
            if skin(id(e)):
                raise ValueError("the wall would pass through the hull's skin (growing the hull comes later)")
            removes[id(e)] = e
            clear(id(e))
    # the mounted blocks go with the wall when their new cells are free
    for i, e in mounted.items():
        clear(i)
    for i, e in sorted(mounted.items(), key=lambda kv: info[kv[0]][2]):
        to = [_add(x, step, n) for x in info[i][2]]
        if any(x in after or x in L for x in to):
            for x in info[i][2]:
                after[x] = e
            notes.append("%s on the wall stays where it is: its new place isn't free" % (
                e.findtext("CustomName") or info[i][1].split("/")[1]))
            if any(x in L for x in info[i][2]):
                raise ValueError("%s is mounted where the wall would land and can't go with it" % info[i][1].split("/")[1])
            continue
        moving[i] = e
        for x in to:
            after[x] = e
    for i, e in wall.items():
        for x in info[i][2]:
            after[_add(x, step, n)] = e
    for cset, what in ((L, "land"), (between, "pass")):
        if any(outside(c) for c in cset):
            raise ValueError("the wall would %s outside the hull (growing the hull comes later)" % what)
    # the strip gained, and its sealing
    strip = {_add(c, step, k) for c in X for k in range(0, n)}
    open_side = p - sign                                    # the plane the growing side keeps open to the strip
    if by > 0:
        grower = A
    else:                                                   # the other side grows: its air, when it has any
        grower = set()
        for c in X:
            q = _add(c, d)
            if q not in occ and not outside(q) and q not in grower:
                try:
                    grower |= _air(occ, q, outside)
                except ValueError:
                    pass
    counts = collections.Counter(info[i][1] for i in wall if len(info[i][2]) == 1 and edit.is_full_fill(info[i][1]))
    if not counts:
        counts = collections.Counter(info[i][1] for i in wall if len(info[i][2]) == 1 and is_wall(info[i][1])
                                     and "Window" not in info[i][1])
    template = next((wall[i] for i in wall if counts and info[i][1] == counts.most_common(1)[0][0]), None)
    adds = []
    for c in sorted(strip):
        if c in after:
            continue
        for dd in AXES:
            q = _add(c, dd)
            if q in after or q in strip or q[ax] == open_side or q in grower:
                continue
            if outside(q):
                raise ValueError("the room would open to space at %s (growing the hull comes later)" % (q,))
            if by < 0 and q not in A:
                continue                                    # not this room's air: an enclosed gap, left as it is
            if template is None:
                raise ValueError("the wall has no plain piece to seal the gained strip with")
            adds.append(q)
            after[q] = template
    # the check: the room's air afterwards reaches nothing it shouldn't
    land = p + by                                           # the wall's new plane; the room is on its -d side
    mine = [c for c in sorted(A) if c not in after and (c[ax] - land) * d[ax] < 0]
    seed = room if room in mine else (mine[0] if mine else None)
    if seed is None:
        raise ValueError("the wall would fill the whole room")
    try:
        now = _air(after, seed, outside)
    except ValueError as err:
        raise ValueError("the room wouldn't stay closed: %s" % err)
    allowed = A | strip | {c for c in occ if c not in after} if by > 0 else A | {c for c in occ if c not in after}
    leak = now - allowed
    if leak:
        raise ValueError("the room would open into the space beside it at %s (%d cells): the wall doesn't close it "
                         "there" % (min(leak), len(leak)))
    gained = len(now) - len(A)
    for i, e in moving.items():
        moves[i] = (e, _add(edit._block_of(e)[1], step, n))
    for i, (e, k) in pushed.items():
        moves[i] = (e, _add(edit._block_of(e)[1], step, k))
        notes.append("%s shifted %d cell%s out of the wall's way" % (
            e.findtext("CustomName") or info[i][1].split("/")[1], k, "" if k == 1 else "s"))
    if removes:
        notes.append("%d wall piece%s replaced or carved" % (len(removes), "" if len(removes) == 1 else "s"))
    if adds:
        notes.append("%d wall piece%s added to seal the sides" % (len(adds), "" if len(adds) == 1 else "s"))
    return {"moves": list(moves.values()), "removes": list(removes.values()),
            "adds": [(template, c) for c in adds], "notes": notes, "cells": sorted(X), "gained": gained, "wall": len(wall),
            "mounted": len(moving) - len(wall)}


def open_up(gx, room):
    """A closed room made open (the plan's "make the room open or closed"): its own walls, doors and corner pieces
    are taken away (those slide() would carry: the ones whose far side is the bigger room it stands in), so its
    floor joins that room. What it shares stays: the deck, the hull, a wall to another room. Its contents and the
    zones painted on it stay where they are. A plan as plan() gives (removes only), or ValueError: a room with no
    walls of its own (every wall shared) can't be opened this way."""
    s = slide(gx, room, (0, 0, 0), survey=True)
    walls_ = [e for i, e in s["own"].items()]
    if walls_ and s["home"] <= len(s["cells"]):
        raise ValueError("it is the bigger room: open the smaller rooms standing in it instead")
    if not walls_:
        raise ValueError("the room has no walls of its own to take away (they are all shared: the hull, a deck, "
                         "another room's)")
    return {"moves": [], "removes": walls_, "adds": [], "cells": s["cells"],
            "notes": ["%d of its own wall pieces and doors taken away; %d shared stayed" % (len(walls_), len(s["stay"]))]}


def slide(gx, room, by, survey=False):
    """Rooms that move, the second slice (the owner, 2026-11-16: "slide within a bigger room"): the room holding the
    open cell `room` moved `by` (cells along the grid's axes) through the open air it stands in or beside, with its
    walls, doors and contents. A plan as plan() gives (moves, removes, adds, notes; "cells": the room's air), or
    ValueError with the reason.

      what moves    the room's own walls and doors (those whose far side is its home: the air its walls face most,
                    the bigger room it stands in, which is the air it slides through unless it's relocated; and the
                    walls joined to them whose far side is solid: its roof under a ceiling), the corner pieces
                    between them, the blocks standing in the room, and what's mounted only on what moves
      what stays    walls it shares with anything else (the deck under it, the hull, another room): a copy travels
                    with the room, and is dropped wherever a wall piece already stands (so a room slid along a deck
                    keeps the deck, and one pulled off a wall gets a wall of its own). A shared door stays; the room
                    gets a plain wall piece there, said so
      its doors     a shared door stays; the room gets a door like it when that opens onto open floor at the new
                    place, else a plain wall piece (said so). A door that opens onto a block at the new place is
                    said so ("blocked": how many, for a caller choosing between places)
      where it was  is left to the bigger room: open, on whatever floor was shared
      in its way    a block of the bigger room where the room lands is shifted on along the slide (up to SHIFT
                    cells past it, onto free cells, keeping a wall or floor beside it as before); stairs, ladders
                    and ramps never
      conveyors     a conveyor line running out through its wall is cut there (said so, "cuts"): the room's end
                    goes with it, and Validate build (validate.py) or Auto-sort rejoins it to the network
      refused       when something in its way has nowhere to go, when a
                    block standing in it runs on out of the room (a conveyor through its wall), when it would leave
                    the hull, and when the moved room wouldn't be the same closed air"""
    room, v = tuple(int(x) for x in room), tuple(int(x) for x in by)
    if not any(v) and not survey:
        raise ValueError("no distance to slide the room by")
    info, occ = {}, {}
    for e in gx.find("CubeBlocks"):
        key, mn, f, u = edit._block_of(e)
        cells = edit._cells(key, mn, f, u)
        info[id(e)] = (e, key, cells)
        for c in cells:
            occ[c] = e
    outside = _outside(occ)
    A = _air(occ, room, outside)
    name = lambda i: info[i][0].findtext("CustomName") or info[i][1].split("/")[1] or info[i][1].split("/")[0]
    shell, standing = {}, {}
    for c in A:
        for dd in AXES:
            e = occ.get(_add(c, dd))
            if e is None:
                continue
            key = info[id(e)][1]
            (shell if is_wall(key) or is_door(key) else standing)[id(e)] = e
    V = set(A) | {c for i in standing for c in info[i][2]}  # the room's volume: its air and what stands in it
    E0 = {(c[0] + i, c[1] + j, c[2] + k) for c in V for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)}
    for c in sorted(V - A):                                 # a block set in its wall behind one of those (a conveyor
        for dd in AXES:                                     # through the wall) is the room's too: it goes with the wall
            e = occ.get(_add(c, dd))
            if e is None or id(e) in standing or is_wall(info[id(e)][1]) or is_door(info[id(e)][1]):
                continue
            if all(x in E0 for x in info[id(e)][2]):
                standing[id(e)] = e
    V |= {c for i in standing for c in info[i][2]}
    for c in V - A:                                         # (the walls and floor behind and under those blocks)
        for dd in AXES:
            e = occ.get(_add(c, dd))
            if e is not None and (is_wall(info[id(e)][1]) or is_door(info[id(e)][1])):
                shell[id(e)] = e
    # the air it slides through: what its cells and walls would land in
    D = {_add(c, v) for c in V} | {_add(c, v) for i in shell for c in info[i][2]}
    H = set()
    for c in sorted(D):
        if c in occ or c in V or c in H:
            continue
        if outside(c):
            raise ValueError("the room would leave the hull at %s (growing the hull comes later)" % (c,))
        H |= _air(occ, c, outside)

    # its home: the air its walls face most (the bigger room it stands in). Walls facing only that are its own; a
    # wall facing anything else (another room, the deck below, space) is shared and stays. Sliding within its home,
    # that is the air it slides through; relocated to another deck, its own walls still come away with it
    region, regions = {}, []
    faces = collections.Counter()
    for i in shell:
        for c in info[i][2]:
            for dd in AXES:
                q = _add(c, dd)
                if q in V or q in occ or outside(q):
                    continue
                if q not in region:
                    try:
                        cells_ = H if q in H else _air(occ, q, outside)
                    except ValueError:
                        cells_ = {q}
                    regions.append(cells_)
                    for x in cells_:
                        region[x] = len(regions) - 1
                faces[region[q]] += 1
    home = regions[faces.most_common(1)[0][0]] if faces else H

    def far(i):
        """A piece's open neighbours that aren't the room's air: (in its home, elsewhere)."""
        mine = set(info[i][2])
        through = other = 0
        for c in mine:
            for dd in AXES:
                q = _add(c, dd)
                if q in mine or q in V or q in occ:
                    continue
                if q in home:
                    through += 1
                else:
                    other += 1
        return through, other
    # a surface that runs on past the room is shared, whatever is behind it: the deck under it, a long partition
    # it's built against. Followed from each of its pieces along the surface, through wall pieces, to the first one
    # beyond the room's own shell: shared when that one faces open air on the room's side too
    E = {(c[0] + i, c[1] + j, c[2] + k) for c in V for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)}

    def continued(i):
        for c in info[i][2]:
            for dd in AXES:
                if _add(c, dd, -1) not in V:
                    continue                                # dd: from the room's air to this piece
                for t in AXES:
                    if any(t[k] and dd[k] for k in range(3)):
                        continue
                    q = _add(c, t)
                    while q in E and q in occ and is_wall(info[id(occ[q])][1]):
                        q = _add(q, t)
                    if q in E or q not in occ or not is_wall(info[id(occ[q])][1]):
                        continue
                    side = _add(q, dd, -1)
                    if side not in occ and side not in V and not outside(side):
                        return True
        return False
    runs_on = {i for i in shell if continued(i)}
    own = {i: e for i, e in shell.items() if not far(i)[1] and i not in runs_on}      # (its roof under a ceiling too)
    grew = True
    while grew:
        grew = False
        for c, e in occ.items():
            i = id(e)
            if i in standing or i in own or not is_wall(info[i][1]):
                continue
            all_near = {id(occ[_add(x, dd)]) for x in info[i][2] for dd in AXES if _add(x, dd) in occ}
            near = all_near & set(own)
            if i in shell:                                  # a wall of its own joined to one: its roof, say (the
                ok = bool(near) and not far(i)[1] and i not in runs_on      # deck under it runs on past the room)
            else:                                           # a corner piece between two of its own walls (never one
                ok = len(near) >= 2 and far(i)[0] and not far(i)[1] and not (all_near & runs_on)   # of a shared surface)
            if ok:
                own[i] = e
                grew = True
    stay = {i: e for i, e in shell.items() if i not in own}
    if survey:                                              # (open_up: which walls are its own)
        return {"own": own, "stay": stay, "standing": standing, "cells": sorted(A), "home": len(home)}
    from .analyze.model import defs
    ported = lambda i: bool((defs().get(info[i][1]) or {}).get("conveyor_ports"))      # noqa: E731
    cuts = []
    for i, e in standing.items():                           # a block that runs on out of the room would be cut: a
        for c in info[i][2]:                                # conveyor line may be (the cut is said, to be rejoined by
            for dd in AXES:                                 # Validate build or Auto-sort); anything else refuses
                o = occ.get(_add(c, dd))
                if o is not None and o is not e and id(o) not in shell and id(o) not in standing and id(o) not in own:
                    if ported(i) and ported(id(o)):
                        cuts.append("%s from %s" % (name(i), name(id(o))))
                        continue
                    raise ValueError("%s runs on out of the room (into %s): sliding the room would cut it" % (
                        name(i), name(id(o))))
    moving = dict(own)
    moving.update(standing)
    changed = True
    while changed:                                          # what's mounted only on what moves
        changed = False
        for i in list(moving):
            for c in info[i][2]:
                for dd in AXES:
                    o = occ.get(_add(c, dd))
                    if o is None or id(o) in moving or id(o) in stay or is_wall(info[id(o)][1]) or is_door(info[id(o)][1]):
                        continue
                    held = {id(occ[_add(x, d2)]) for x in info[id(o)][2] for d2 in AXES if _add(x, d2) in occ} - {id(o)}
                    if held <= set(moving):
                        moving[id(o)] = o
                        changed = True
    after = {c: e for c, e in occ.items() if id(e) not in moving}
    moves, removes, adds, notes = [], [], [], []
    # what stands where the room lands, in the bigger room: shifted on along the slide, as a moved wall shifts it
    foot = {_add(c, v) for c in V} | {_add(c, v) for i in shell for c in info[i][2]} | {
        _add(c, v) for i in moving for c in info[i][2]}
    unit = tuple((x > 0) - (x < 0) for x in v) if sum(1 for x in v if x) == 1 else None
    for c in sorted(foot):
        e = after.get(c)
        if e is None:
            continue
        i = id(e)
        key = info[i][1]
        if is_wall(key) or is_door(key) or i in stay:
            continue
        if unit is None or any(w in key for w in LINKS):
            continue                                        # (refused below, named)
        cells = info[i][2]
        held = {dd for x in cells for dd in AXES if _add(x, dd) in occ and occ[_add(x, dd)] is not e
                and is_wall(info[id(occ[_add(x, dd)])][1]) and dd != unit and dd != tuple(-q for q in unit)}
        for x in cells:
            del after[x]
        for k in range(1, max(abs(x) for x in v) + SHIFT + 1):
            to = [_add(x, unit, k) for x in cells]
            if any(x in foot or x in after or outside(x) for x in to):
                continue
            if held and not any(_add(x, dd) in after and is_wall(info[id(after[_add(x, dd)])][1]) for x in to for dd in held):
                continue
            if not _stands(e, cells, to, occ, after, info):
                continue
            moves.append((e, _add(edit._block_of(e)[1], unit, k)))
            for x in to:
                after[x] = e
            notes.append("%s shifted %d cell%s out of the room's way" % (name(i), k, "" if k == 1 else "s"))
            break
        else:
            for x in cells:
                after[x] = e                                # nowhere to go: it stays, and the slide is refused below
    for i, e in sorted(moving.items(), key=lambda kv: info[kv[0]][2]):
        to = [_add(c, v) for c in info[i][2]]
        if any(outside(c) for c in to):
            raise ValueError("%s would leave the hull (growing the hull comes later)" % name(i))
        hit = [after[c] for c in to if c in after]
        if not hit:
            moves.append((e, _add(edit._block_of(e)[1], v)))
            continue
        if is_wall(info[i][1]) and len(hit) == len(to) and all(is_wall(info[id(o)][1]) for o in hit):
            removes.append(e)                               # a wall piece onto wall pieces: those serve
            continue
        raise ValueError("%s is in the way of the room's %s (nowhere to shift it to)" % (name(id(hit[0])), name(i)))
    for e, mn in moves:
        if id(e) not in moving:
            continue                                        # (a shifted block: placed already)
        key, _mn, f, u = edit._block_of(e)
        for c in edit._cells(key, mn, f, u):
            after[c] = e
    doorless = False
    counts = collections.Counter(info[i][1] for i in shell if edit.is_full_fill(info[i][1]))
    plain = next((shell[i] for i in shell if counts and info[i][1] == counts.most_common(1)[0][0]), None)
    for i, e in sorted(stay.items(), key=lambda kv: info[kv[0]][2]):
        to = [_add(c, v) for c in info[i][2]]
        if any(outside(c) for c in to):
            raise ValueError("the room would leave the hull at %s (growing the hull comes later)" % (to[0],))
        hit = [after[c] for c in to if c in after]
        if hit:
            if len(hit) == len(to) and all(is_wall(info[id(o)][1]) or id(o) in moving and is_wall(edit._block_of(o)[0]) for o in hit):
                continue                                    # a wall piece stands there already
            bad = next((o for o in hit if not is_wall(edit._block_of(o)[0])), hit[0])
            raise ValueError("%s is in the way of the room's wall (nowhere to shift it to)" % (
                bad.findtext("CustomName") or edit._block_of(bad)[0].split("/")[1]))
        if is_door(info[i][1]):
            beyond = [q for c in info[i][2] for dd in AXES if _add(c, dd, -1) in V for q in [_add(_add(c, v), dd)]]
            if beyond and all(q not in after and not outside(q) for q in beyond):
                adds.append((e, _add(edit._block_of(e)[1], v)))     # it opens onto open floor there: a door of its own
                notes.append("the door %s stays where it was (it opens onto another space); the moved room has a "
                             "door like it" % name(i))
            else:
                if plain is None or len(to) != 1:
                    raise ValueError("the door %s is shared with another room and the room has no plain wall piece "
                                     "to close its own wall with" % name(i))
                adds.append((plain, to[0]))
                notes.append("the door %s stays (it opens onto another space); the moved room has a wall piece "
                             "there" % name(i))
                doorless = True
        else:
            adds.append((e, _add(edit._block_of(e)[1], v)))
        for c in to:
            after[c] = e
    want = {_add(c, v) for c in A}
    for c in sorted(want):
        if c in after:
            o = after[c]
            raise ValueError("%s is in the way of the room (nowhere to shift it to)" % (
                o.findtext("CustomName") or edit._block_of(o)[0].split("/")[1]))
    try:
        now = _air(after, _add(room, v), outside)
    except ValueError as err:
        raise ValueError("the moved room wouldn't be closed: %s" % err)
    if now != want:
        leak = now - want
        raise ValueError("the moved room wouldn't be closed: its air would reach %s (%d cells more)" % (
            min(leak) if leak else "less than it had", len(leak)))
    for c in sorted(A):                                     # where it was: left to the bigger room, never to space
        if c not in after and c not in want:
            try:
                _air(after, c, outside)
            except ValueError as err:
                raise ValueError("where the room was would be left open: %s" % err)
            break
    # its doors at the new place: one that opens onto a block is said so
    blocked = 0
    for i, e in own.items():
        if not is_door(info[i][1]) or e in removes:
            continue
        for c in info[i][2]:
            for dd in AXES:
                if _add(c, dd, -1) not in V:
                    continue
                q = _add(_add(c, v), dd)                    # the cell beyond the door, at its new place
                o = after.get(q)
                if o is not None:
                    blocked += 1
                    notes.append("the door %s opens onto %s there" % (name(i), o.findtext("CustomName") or
                                                                      edit._block_of(o)[0].split("/")[1]))
    if doorless and not any(is_door(info[i][1]) for i in own):
        blocked += 1
        notes.append("the moved room has no door")
    if cuts:
        notes.append("conveyors cut at its wall (%s): Validate build rejoins them" % ", ".join(sorted(set(cuts))[:4]))
    if removes:
        notes.append("%d of its wall pieces met wall already there" % len(removes))
    if adds:
        notes.append("%d shared wall piece%s copied for it" % (len(adds), "" if len(adds) == 1 else "s"))
    return {"moves": moves, "removes": removes, "adds": adds, "notes": notes, "cells": sorted(A), "blocked": blocked,
            "cuts": len(cuts),
            "walls": len(own), "blocks": len(moving) - len(own), "stay": len(stay)}


def parts(cells):
    """Cells split into the sets that touch (face to face): [set, ...], the lowest first."""
    left = {tuple(int(v) for v in c) for c in cells}
    out = []
    while left:
        seed = left.pop()
        part, todo = {seed}, [seed]
        while todo:
            c = todo.pop()
            for d in AXES:
                n = _add(c, d)
                if n in left:
                    left.discard(n)
                    part.add(n)
                    todo.append(n)
        out.append(part)
    return sorted(out, key=min)


def enclose(gx, cells):
    """A set of open cells made a closed room of its own (the plan's "make each zone its own closed room"): a plan
    as plan() gives (adds only), or ValueError.

      the walls   every open cell beside the cells (not one of them) takes a wall piece: the plain interior wall
                  piece of the room round them, else of the ship, else the armour cube found the same way. So the
                  room takes one cell more of
                  the bigger room on each open side, and a roof where there's air above
      the door    one of those wall cells takes a door instead: at floor level, with one of the cells behind it and
                  open floor of the bigger room before it; a copy of a door of the ship, turned to face that way
                  (its passage is along its Forward). No door of the ship, or no such place: the room has no door, said
      refused     when a block that isn't a wall stands where a wall must go (named), when a cell isn't open, and
                  when the cells are open to space"""
    Z = {tuple(int(v) for v in c) for c in cells}
    if not Z:
        raise ValueError("no cells to enclose")
    info, occ = {}, {}
    for e in gx.find("CubeBlocks"):
        key, mn, f, u = edit._block_of(e)
        cs = edit._cells(key, mn, f, u)
        info[id(e)] = (e, key, cs)
        for c in cs:
            occ[c] = e
    outside = _outside(occ)
    P = set(Z)                                              # the cells given: its air and the cells of what stands in it
    Z = {c for c in P if c not in occ}
    if not Z:
        raise ValueError("none of those cells are open")
    if any(outside(c) for c in Z):
        raise ValueError("those cells are open to space: not inside a room")
    ring = set()
    for c in P:
        for dd in AXES:
            q = _add(c, dd)
            if q in P or q in occ:
                continue
            if outside(q):
                raise ValueError("the room would open to space at %s" % (q,))
            ring.add(q)
    if not ring:
        raise ValueError("those cells are a closed room already")
    A = _air(occ, min(Z), outside)
    near = collections.Counter()
    for c in A:
        for dd in AXES:
            o = occ.get(_add(c, dd))
            if o is not None and edit.is_full_fill(info[id(o)][1]) and len(info[id(o)][2]) == 1:
                near[info[id(o)][1]] += 1
    every = collections.Counter(k for _e, k, cs in info.values() if edit.is_full_fill(k) and len(cs) == 1)
    inner = lambda cnt: collections.Counter({k: n for k, n in cnt.items() if "InteriorWall" in k})      # noqa: E731
    # an interior partition: the interior wall piece of the room round it, else of the ship, before any armour
    keys = inner(near) or inner(every) or near or every
    if not keys:
        raise ValueError("the ship has no plain wall piece to wall the room with")
    want = keys.most_common(1)[0][0]
    template = next(e for e, k, cs in info.values() if k == want and len(cs) == 1)
    # the door
    notes, adds, door_at = [], [], None
    doors = [(e, k) for e, k, cs in info.values() if is_door(k) and len(cs) == 1]
    if doors:
        k0 = collections.Counter(k for _e, k in doors).most_common(1)[0][0]
        e0 = next(e for e, k in doors if k == k0)
        _k, _mn, f0, u0 = edit._block_of(e0)
        upv = edit.blueprint_vec(u0)
        down = tuple(-int(x) for x in upv)
        floor = lambda c: _add(c, down) in occ and is_wall(info[id(occ[_add(c, down)])][1])      # noqa: E731
        best = None
        for q in sorted(ring):
            for n in AXES:
                if any(n[k] and upv[k] for k in range(3)):
                    continue                                # (n: out of the room, level)
                inside, beyond = _add(q, n, -1), _add(q, n)
                if inside not in Z or q in P or beyond in occ or beyond in Z or beyond in ring or outside(beyond):
                    continue
                if not (floor(q) and floor(inside) and floor(beyond)):
                    continue
                best = (q, n)
                break
            if best:
                break
        if best:
            q, n = best
            d = copy.deepcopy(e0)
            fwd = edit.blueprint_name(n)
            edit._set_orient(d, fwd, u0)
            name = d.find("CustomName")
            if name is not None and name.text:
                name.text = name.text + " (new room)"
            adds.append((d, q))
            door_at = q
        else:
            notes.append("no place for a door at floor level with open floor before it: the room has no door")
    else:
        notes.append("the ship has no single-cell door to copy: the room has no door")
    for q in sorted(ring):
        if q != door_at:
            adds.append((template, q))
    after = dict(occ)
    for _t, q in adds:
        after[q] = template
    try:
        now = _air(after, min(Z), outside)
    except ValueError as err:
        raise ValueError("the room wouldn't be closed: %s" % err)
    if now != Z:
        extra = now - Z
        raise ValueError("the room wouldn't be closed: its air would reach %s (%d cells more)" % (min(extra), len(extra)))
    notes.insert(0, "%d wall piece%s%s" % (len(ring) - (1 if door_at else 0), "" if len(ring) - (1 if door_at else 0) == 1 else "s",
                                         " and a door at %s" % (list(door_at),) if door_at else ""))
    return {"moves": [], "removes": [], "adds": adds, "notes": notes, "cells": sorted(Z), "door": door_at,
            "walls": len(ring) - (1 if door_at else 0)}


def apply(gx, pl, new_id):
    """A plan carried out on the grid: [(Min, how)] of the blocks it placed (the edit's manual anchors)."""
    cb = gx.find("CubeBlocks")
    for e in pl["removes"]:
        cb.remove(e)
    out = []
    for e, to in pl["moves"]:
        edit._set_min(e, to)
        out.append((tuple(to), pl.get("how", "wall moved")))
    for template, c in pl["adds"]:
        e = copy.deepcopy(template)
        for ent in e.iter("EntityId"):
            ent.text = new_id()
        edit._set_min(e, c)
        cb.append(e)
        out.append((tuple(c), "wall added"))
    return out
