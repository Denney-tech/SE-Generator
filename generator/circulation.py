"""Vertical circulation for the interior (interior.py): stairwells, ladders and elevators (the owner, 2026-11-06).

The owner's rules:
  - stairs in most places, ladders in some; no ladder the station's whole height;
  - elevators: 3 x 3 platforms on pistons, sunk in the floor so the platform is the floor of its lowest stop when
    fully down; short stacks (at most MAX_PISTONS, every piston sharing inertia with the station: the world needs
    the experimental setting "Share inertia tensor"); a section may have several, each serving a run of decks, the
    next one up starting at the last one's top stop, in the next corner of the grid; not everywhere;
  - buttons at every stop and on the platform; a button triggers a timer; the timer sends its elevator to that
    floor; event controllers open the doors.

Stairwells: beside the cross corridor, mirrored four ways, two lanes of straight 45-degree flights taking turns (a
scissor stair) from a section's lowest deck to the lowest deck of the section above; sections alternate between
the x and z corridors so stairwells never meet; walled round, open to the corridor at both ends. Where one doesn't
fit, a ladder stands beside the corridor in its place.

Elevators: in the plaza at the corridors' crossing (Chebyshev ELEVATOR_PLAZA), its shaft 3 x 3 at (+-5, +-5), a
wall round it with a door on the plaza side and a call panel beside the door at every stop. The stack stands in a
walled 1 x 1 pit under the lowest stop (2 cells a piston and one more). How a trip works, from the game's code:
  - a piston's "SetAndMove" (position, speed) sets the limit on the side it moves toward and the speed
    (MyPistonBase.RequestMoveToPosition), so every piston of the stack, given the same position, moves in step and
    stops exactly there: a stop is each piston at (its extension) / (pistons);
  - "To Level L" timer: closes the other stops' doors, turns the other stops' arrival controllers off and this
    stop's on, and sends each piston to the stop's position;
  - two Event Controllers a stop on the first piston's position, which the game measures between its current
    limits (MyPistonBase.NormalizedPosition): moving up it reaches 1 at the stop, moving down 0 (the controllers
    act on crossing a threshold only: MyEventControllerGenericEvent.RaiseEvent). Each opens this stop's door;
    only the called stop's pair is on, so passing a floor never opens its door;
  - call panels: one button, "To Level L" timer; the platform's panel: a button a stop (4 at most, the panel's
    buttons: an elevator serves at most 4 stops).
The stack stands on a deck's floor in a 5 x 5 machinery room with a maintenance door; its timers and controllers
stand on that floor in the room's walls (the owner, 2026-11-06: nothing hanging from the ceiling).
"""
import collections

QUADS = ((1, 1), (-1, 1), (-1, -1), (1, -1))    # the corners the elevators take, one after another
STAIR = "CubeBlock/LargeStairsSolid"            # 45 degrees, a cell a cell; it climbs toward its Backward face
PISTON = "ExtendedPistonBase/LargePistonBase"
PISTON_TOP = "PistonTop/LargePistonTop"
PLATFORM = "CubeBlock/LargeBlockFloorSlab"      # Fieldwork: a 3 x 3 floor slab, a whole cell high
TIMER = "TimerBlock/TimerBlockLarge"
EVENTS = "EventControllerBlock/EventControllerLarge"
PANEL = "ButtonPanel/ButtonPanelLarge"          # 4 buttons; stands on the floor against the wall at its Forward face
PISTON_EVENT = 5                                # EventPistonPosition's UniqueSelectionId (EntityComponents.sbc)
PISTON_REACH = 10.0                             # metres a large piston extends
PISTON_LIFT = 0.157 / 2.5                       # cells a retracted piston's top stands above its box's middle
MAX_PISTONS = 4                                 # the owner, 2026-11-06: short stacks, every piston sharing inertia
MAX_STOPS = 4                                   # the platform panel's buttons
SPEED = 1.5                                     # m/s, each piston (the stack moves at pistons x this)
DOOR_CLOSE = 1500                               # ms from a call to the platform moving: the doors shut first
ARM_AFTER = 1000                                # ms into a trip before the stop's arrival controllers go on (the
                                                # shortest trip, a 3-cell gap on 4 pistons, takes 1.25 s)
ELEVATOR_PLAZA = 7                              # the plaza's Chebyshev half size where a section has elevators
SHAFT = 5                                       # the shaft's middle, cells from the axis on both x and z
NAME_OF = {(1, 0): "Right", (-1, 0): "Left", (0, 1): "Backward", (0, -1): "Forward"}
LADDER = "Ladder2/LadderShaft"                  # the owner (2026-11-06): a wall block with a ladder in it, open at its
                                                # Forward face (its mesh); plain ladders only where walk space is short
LIGHT = "InteriorLight/LargeBlockInsetWallLight"   # Signal: a wall block lit on its Forward face


def chains(prog, decks):
    """Each rooms section's walking rows, bottom up, and the first walking row of the rooms section above it:
    [(section, rows, above, hall)]. A section's hall (interior.py, a deck rising to a later level's floor) breaks
    its rows: the core's stairs and elevators serve the runs below and above it, never the hall (the owner,
    2026-11-09: no elevators in the hangar and cargo levels, the hall's stairwells in its corners); the hall's own
    entry, hall = {level, up_to}, rows = [the deck below it, its level, the level it rises to]."""
    by_sec = collections.defaultdict(list)
    for i, f in decks:
        if prog["sections"][i].get("use", "rooms") in ("rooms", "city"):
            by_sec[i].append(f + 1)
    order = sorted(by_sec, key=lambda i: min(by_sec[i]))
    out = []
    for k, i in enumerate(order):
        rows = sorted(by_sec[i])
        above = next((min(by_sec[j]) for j in order[k + 1:] if min(by_sec[j]) > rows[-1]), None)
        hall_of = {int(lv): h for lv, h in (prog["sections"][i].get("halls") or {}).items()}
        halls = {lv: int(h["up_to"]) for lv, h in hall_of.items()}
        segs, cur = [], []
        for r in rows:
            if r in halls:
                if cur:
                    segs.append((cur, None))
                segs.append(((cur[-1:] if cur else []) + [r, halls[r]], {"level": r, "up_to": halls[r],
                                                                       "imperial": hall_of[r].get("imperial")}))
                cur = []
            else:
                cur.append(r)
        if cur:
            segs.append((cur, None))
        last = max(j for j, (sg, hl) in enumerate(segs) if hl is None) if any(hl is None for _sg, hl in segs) else -1
        for j, (sg, hl) in enumerate(segs):
            out.append((i, sg, above if (hl is None and j == last) else None, hl))
    return out


def hall_rows(s):
    """The rows a section's halls fill (their floors up to under the level each rises to): no elevator there."""
    out = set()
    for lv, h in (s.get("halls") or {}).items():
        out |= set(range(int(lv) - 1, int(h["up_to"]) - 1))
    return out


def plaza(prog, i, rows):
    """A section's plaza half size: the city's round its administration building, and a plaza only where the section
    is a communal one ("plaza": true, a cafeteria or a recreation deck: the owner, 2026-11-10: "plazas should only
    exist in a communal/recreational level ... the rest of the neck and lower levels do not need a plaza")."""
    s = prog["sections"][i]
    core = int(s.get("core", 1))
    if s.get("use") == "city":
        from . import city
        return max(core, city.admin_half(prog, s) + 3)
    if s.get("plaza") and s.get("use", "rooms") == "rooms":
        return max(core, ELEVATOR_PLAZA)
    return core


def shaft_x(s, C):
    """An elevator shaft's middle across the z corridor: in a plaza at SHAFT; with no plaza, beside the corridor (its
    door, on the axis side, opening straight onto it)."""
    if C >= ELEVATOR_PLAZA:
        return SHAFT
    return int(s.get("cross", 1)) // 2 + 3


def plan(prog, decks, interior, floor3, W, report):
    """The stairwells, ladders and elevators (the docstring): {block: {cell: (key, fwd, up)}, open, wall, exclude:
    {floor row: plan cells kept out of the rooms}, label: {(x, floor row, z): what}, core: {section: plaza},
    elevators, stairwells}."""
    n, H, _ = interior.shape
    out = {"block": {}, "open": set(), "wall": set(), "exclude": collections.defaultdict(set), "label": {},
           "core": {}, "elevators": [], "stairwells": [], "exits": [], "landing": set(),
           "rim": {}}                                              # a hall stairwell's wall cell -> its outward faces

    def ok(x, y, z):
        return 0 <= x + W < n and 0 <= y < H and 0 <= z + W < n and bool(interior[x + W, y, z + W] or
                                                                         floor3[x + W, y, z + W])

    def floor_at(x, y, z):
        return 0 <= x + W < n and 0 <= y < H and 0 <= z + W < n and bool(floor3[x + W, y, z + W])
    corner = 0

    def lay_stairs(xz, axis, u0, vr, levels, real, opens, sec, beside, hall_=False):
        """A scissor stairwell (the docstring): its inner rim at v = vr (open there at both ends at each of
        `opens`, the side it is reached from), lanes at vr + 1 and vr + 2, its outer rim at vr + 3; mirrored four
        ways. Levels not in `real` are landings inside it (their floor laid here). Returns the openings [(the
        cell outside, level)]."""
        rise = max(b - a for a, b in zip(levels, levels[1:]))
        u_end = u0 + rise + 1
        lo_row, hi_row = levels[0] - 1, levels[-1]
        foot = [(u, v) for u in range(u0 - 1, u_end + 2) for v in range(vr, vr + 4)]
        out["stairwells"].append({"section": sec, "beside": beside, "levels": sorted(real),
                                  "landings": sorted(set(levels) - set(real))})
        openings = []
        for su in (1, -1):
            for sv in (1, -1):
                for (u, v) in foot:
                    x, z = xz(u, v, su, sv)
                    rim = u in (u0 - 1, u_end + 1) or v in (vr, vr + 3)
                    for L in levels:
                        if L in real:
                            out["exclude"][L - 1].add((x, z))
                            out["label"][(x, L - 1, z)] = "stairs"
                        elif not rim:                              # a landing inside the stairwell: its floor
                            out["landing"].add((x, L - 1, z))
                    if not rim:
                        continue
                    if hall_:                                      # its walls' outward faces (Imperial columns)
                        nrm = []
                        for (du, dv) in (((-1, 0),) if u == u0 - 1 else ((1, 0),) if u == u_end + 1 else ()) +                                 (((0, -1),) if v == vr else ((0, 1),) if v == vr + 3 else ()):
                            a_ = xz(u + du, v + dv, su, sv)
                            nrm.append((a_[0] - x, a_[1] - z))
                        out["rim"][(x, z)] = (tuple(nrm), (u, v) in ((u0, vr), (u_end, vr)))
                    for y in range(lo_row, hi_row + 1):            # walled, open at both ends on its inner side
                        if not (v == vr and u in (u0, u_end) and y in opens) and ok(x, y, z):
                            out["wall"].add((x, y, z))
                    if v == vr and u in (u0, u_end):
                        cx_, cz_ = xz(u, vr - 1, su, sv)
                        for L in sorted(opens):
                            openings.append(((cx_, cz_), L))
                        for L in sorted(real):                     # a red exit light over each opening (3d)
                            if ok(x, L + 1, z) and not floor_at(x, L + 1, z) and L + 1 <= hi_row:
                                out["exits"].append(((x, L + 1, z), (cx_ - x, cz_ - z)))
                    y = hi_row + 1                                 # a row over the top landing, below a floor
                    while y <= hi_row + 1 and ok(x, y, z) and not floor_at(x, y, z):
                        out["wall"].add((x, y, z))
                        y += 1
                for fl, (a, b) in enumerate(zip(levels, levels[1:])):
                    r = b - a
                    lane = vr + 1 if fl % 2 == 0 else vr + 2
                    for j in range(1, r + 1):
                        u = u0 + j if fl % 2 == 0 else u_end - j
                        x, z = xz(u, lane, su, sv)
                        climb = su if fl % 2 == 0 else -su
                        cv = (climb, 0) if axis == 0 else (0, climb)
                        out["block"][(x, a + j - 1, z)] = (STAIR, NAME_OF[(-cv[0], -cv[1])], "Up")
                        if j == r - 1:                             # headroom: the floor over it open
                            out["open"].add((x, b - 1, z))
        return openings

    def fits_at(xz, u0, vr, lv, opens, reach=(), strict=False):
        """The flights' lanes inside on every row, its openings inside at every open level, and the cell outside
        each opening inside and clear at the `reach` levels; the walls round them may fall in the hull's skin, unless
        `strict` (a hall's stairwell: all its walls built, no hull inside it, the owner 2026-11-11)."""
        rise = max(b - a for a, b in zip(lv, lv[1:]))
        if strict:
            rim = [(u, v) for u in range(u0 - 1, u0 + rise + 3) for v in range(vr, vr + 4)]
            if not all(ok(xz(u, v, su, sv)[0], y, xz(u, v, su, sv)[1]) for (u, v) in rim
                       for su, sv in ((1, 1), (1, -1), (-1, 1), (-1, -1)) for y in range(lv[0] - 1, lv[-1] + 1)):
                return False
        lanes = [(u, v) for u in range(u0, u0 + rise + 2) for v in (vr + 1, vr + 2)]
        q = [(1, 1), (1, -1), (-1, 1), (-1, -1)]
        return (all(ok(xz(u, v, su, sv)[0], y, xz(u, v, su, sv)[1]) for (u, v) in lanes for su, sv in q
                    for y in range(lv[0] - 1, lv[-1] + 1))
                and all(ok(xz(u, vr, su, sv)[0], y, xz(u, vr, su, sv)[1]) for u in (u0, u0 + rise + 1)
                        for su, sv in q for y in opens)
                and all(ok(xz(u, vr - 1, su, sv)[0], y, xz(u, vr - 1, su, sv)[1]) and
                        not floor_at(xz(u, vr - 1, su, sv)[0], y, xz(u, vr - 1, su, sv)[1])
                        for u in (u0, u0 + rise + 1) for su, sv in q for y in reach))

    def landed(lv, pitch):
        """A gap taller than the pitch (a hall's height) with landings inside the stairwell, the pitch apart, so
        every flight is one pitch long (the owner: stairs in most places)."""
        out_ = lv[:1]
        for b_ in lv[1:]:
            while b_ - out_[-1] > pitch and b_ - out_[-1] - pitch >= 2:
                out_.append(out_[-1] + pitch)
            out_.append(b_)
        return out_
    out["hall_stairs"] = []
    out["spur"] = collections.defaultdict(set)
    for k, (i, rows, above, hall) in enumerate(chains(prog, decks)):
        s = prog["sections"][i]
        h = int(s.get("cross", 3)) // 2
        pitch = int(s.get("pitch", prog.get("pitch", 3)))
        if hall:
            # ---- a hall's stairwells, in its corners (the owner, 2026-11-09): from the deck under it, through
            # its landings (each a door onto the mezzanine) to the level it rises to; the decks above and below
            # reach their doors by spur corridors (interior.py)
            levels = landed(rows, pitch)
            real, opens = set(rows), set(levels)
            ends = [r for r in rows if r != hall["level"]]
            rise = max(b - a for a, b in zip(levels, levels[1:]))
            best = None
            for axis in (0, 1):
                def xz(u, v, su, sv, axis=axis):
                    return (su * u, sv * v) if axis == 0 else (sv * v, su * u)
                for vr in range(W, h + 2, -1):
                    for u0 in range(W, h + 2, -1):
                        score = vr + u0 + rise
                        if best and score <= best[0]:
                            continue
                        if fits_at(xz, u0, vr, levels, opens, reach=ends, strict=bool(hall.get("imperial"))):
                            best = (score, axis, xz, u0, vr)
            if not best:
                report["warnings"].append("%s: no corner stairwell fits the hall at level %d"
                                          % (s["name"], hall["level"]))
                continue
            _sc, axis, xz, u0, vr = best
            ops = lay_stairs(xz, axis, u0, vr, levels, real, opens, s["name"], "corners of the hall",
                             hall_=bool(hall.get("imperial")))
            out["hall_stairs"].append({"section": i, "level": hall["level"], "up_to": hall["up_to"],
                                       "landings": sorted(opens - real), "openings": ops})
            for (c, L) in ops:
                if L in ends:
                    out["spur"][L - 1].add(c)
            continue
        C = plaza(prog, i, rows)
        out["core"][i] = C
        if s.get("use") == "city":                                 # one street level: its buildings climb (city.py)
            continue
        # ---- stairwells (or ladders) -----------------------------------------------------------------------
        axis = k % 2                                               # 0: beside the x corridor, 1: beside the z one

        def xz(u, v, su, sv):
            return (su * u, sv * v) if axis == 0 else (sv * v, su * u)
        u0 = C + 2

        def stair_fits(lv):
            return fits_at(xz, u0, h + 1, lv, lv)
        # stairs up to the section above; else stairs within the section and a ladder up into the next; else ladders
        full = rows + ([above] if above else [])
        levels, ladder_hop = landed(full, pitch), None
        if len(full) >= 2 and not stair_fits(levels) and above and len(rows) >= 2 and stair_fits(landed(rows, pitch)):
            levels, ladder_hop = landed(rows, pitch), [rows[-1], above]
        real = set(full if ladder_hop is None else rows)
        fits = False
        if len(levels) >= 2 and s.get("stairs", True):
            fits = stair_fits(levels)
            if fits:
                lay_stairs(xz, axis, u0, h + 1, levels, real, real, s["name"], "xz"[axis] + " corridor")
            else:
                levels, ladder_hop = full, None
        if len(levels) >= 2 and (ladder_hop or not fits):
            lo_row, hi_row = (ladder_hop[0] - 1, ladder_hop[1]) if ladder_hop else (levels[0] - 1, levels[-1])
            x0, z0 = xz(u0 - 2 if ladder_hop else u0, h + 1, 1, 1)   # a hop: at the plaza's edge, by the stairwell
            levels_l = ladder_hop or levels
            if all(ok(sx * x0, y, sz * z0) for sx in (1, -1) for sz in (1, -1) for y in range(lo_row + 1, hi_row + 1)):
                out["stairwells"].append({"section": s["name"], "beside": "xz"[axis] + " corridor",
                                          "levels": levels_l, "ladder": True})
                for sx in (1, -1):
                    for sz in (1, -1):
                        x, z = sx * x0, sz * z0
                        for L in levels_l:
                            out["exclude"][L - 1].add((x, z))
                            out["label"][(x, L - 1, z)] = "ladder"
                        face = (0, -sz) if axis == 0 else (-sx, 0)   # its open side toward the corridor
                        for y in range(lo_row + 1, hi_row + 1):
                            out["block"][(x, y, z)] = (prog.get("ladder", LADDER), NAME_OF[face], "Up")
            else:
                report["warnings"].append("%s: neither a stairwell nor a ladder fits beside its corridor"
                                          % s["name"])
        # ---- elevators -------------------------------------------------------------------------------------
        if not (s.get("elevators", True) and s.get("use", "rooms") == "rooms" and len(rows) >= 2):
            continue
        SX = shaft_x(s, C)
        a = 0
        banned = hall_rows(s)
        while a < len(rows) - 1:
            best = None
            hall_hit = False
            cx_, cz_ = SX * QUADS[corner % 4][0], SHAFT * QUADS[corner % 4][1]
            for b in range(a + 1, min(len(rows), a + MAX_STOPS)):
                f_low, f_top = rows[a] - 1, rows[b] - 1
                got = None
                for np_ in range(1, MAX_PISTONS + 1):
                    base = f_low - 2 * np_ - 1
                    while base > 0 and ok(cx_, base - 1, cz_) and not floor_at(cx_, base - 1, cz_):
                        base -= 1                                  # down to a floor (or the hull): it stands on it
                    if banned & set(range(base, rows[b])):         # never in a hall (the owner, 2026-11-09)
                        hall_hit = True
                        continue
                    e_low = (f_low - base - 2 * np_ - np_ * PISTON_LIFT) * 2.5
                    e_top = e_low + (f_top - f_low) * 2.5
                    if e_top <= np_ * PISTON_REACH + 1e-6:
                        got = (b, np_, base, e_low)
                        break
                if got is None:
                    break
                best = got
            if best is None:
                report["warnings"].append(("%s: no elevator from level %d to %d: its pit would reach into the hall"
                                           % (s["name"], rows[a], rows[a + 1])) if hall_hit else
                                          ("%s: no piston stack of %d reaches from level %d to %d"
                                           % (s["name"], MAX_PISTONS, rows[a], rows[a + 1])))
                a += 1
                continue
            b, np_, base, e_low = best
            f_low = rows[a] - 1
            sx, sz = QUADS[corner % 4]
            cx, cz = SX * sx, SHAFT * sz
            if not all(ok(cx + dx, y, cz + dz) for y in range(base, f_low) for dx in (-1, 0, 1) for dz in (-1, 0, 1)):
                report["warnings"].append("%s: the elevator from level %d has no room for its pit" % (s["name"], rows[a]))
                a = b
                continue
            if not all(ok(cx + dx, r, cz + dz) for r in rows[a:b + 1] for dx in (-2, -1, 0, 1, 2) for dz in (-2, -1, 0, 1, 2)):
                report["warnings"].append("%s: the elevator from level %d doesn't fit its shaft" % (s["name"], rows[a]))
                a = b
                continue
            corner += 1
            e = {"no": len(out["elevators"]) + 1, "section": s["name"], "corner": [sx, sz], "centre": [cx, cz],
                 "stops": rows[a:b + 1], "pistons": np_, "base_row": base,
                 "positions": [round((e_low + (r - rows[a]) * 2.5) / np_, 4) for r in rows[a:b + 1]],
                 "pit_walls": []}
            out["elevators"].append(e)
            # the machinery room (the owner, 2026-11-06: the pit walled in with a maintenance door, nothing hanging):
            # on the deck the stack stands on, a 5 x 5 room round it, its timers and controllers standing on the floor
            # in its walls; above that deck's ceiling the column is walled round to the lowest stop
            room_top = base
            while room_top + 1 < f_low and ok(cx, room_top + 1, cz) and not floor_at(cx, room_top + 1, cz):
                room_top += 1
            e["machine_slots"], e["machine_door"] = [], (cx - 2 * sx, base, cz)
            for y in range(base, room_top + 1):
                for dx in range(-2, 3):
                    for dz in range(-2, 3):
                        c = (cx + dx, y, cz + dz)
                        if max(abs(dx), abs(dz)) == 2:
                            if not ok(*c):
                                continue
                            if (c[0], c[2]) == (e["machine_door"][0], e["machine_door"][2]):
                                if y > base:
                                    out["wall"].add(c)
                                continue
                            out["wall"].add(c)
                            e["pit_walls"].append(c)
                            if y <= base + 1 and dx * sx >= 0:     # the far side: timers and controllers
                                e["machine_slots"].append(c)
                        elif dx or dz:
                            out["open"].add(c)
                        else:
                            out["open"].add(c)
                        out["label"][(cx + dx, base - 1, cz + dz)] = "elevator machinery"
                        out["exclude"][base - 1].add((cx + dx, cz + dz))
            e["machine_slots"].sort(key=lambda c: (c[1], -abs(c[0] - cx) - abs(c[2] - cz)))
            for y in range(room_top + 1, f_low):                   # above: the column walled round
                for dx in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        c = (cx + dx, y, cz + dz)
                        if dx or dz:
                            out["wall"].add(c)
                            e["pit_walls"].append(c)
                        else:
                            out["open"].add(c)
            for r in rows[a:b + 1]:                                # the shaft at every stop, walled round
                f = r - 1
                for dx in range(-2, 3):
                    for dz in range(-2, 3):
                        c = (cx + dx, f, cz + dz)
                        out["label"][c] = "elevator"
                        out["exclude"][f].add((cx + dx, cz + dz))
                        if max(abs(dx), abs(dz)) <= 1:
                            out["open"].add(c)                     # the floor open: the platform's slab
                            y = r
                            while ok(cx + dx, y, cz + dz) and not floor_at(cx + dx, y, cz + dz):
                                out["open"].add((cx + dx, y, cz + dz))
                                y += 1
                        else:
                            y = r
                            while ok(cx + dx, y, cz + dz) and not floor_at(cx + dx, y, cz + dz):
                                out["wall"].add((cx + dx, y, cz + dz))
                                y += 1
            a = b
    return out


def build(bp, g, circ, put, placed, report):
    """The stairs, ladders and each elevator's stack, platform, doors, panels, timers and event controllers."""
    from .lib import sebp
    for c, (key, fwd, up) in sorted(circ["block"].items()):
        put(key, c, fwd, up)
    for c in sorted(circ["landing"] - circ["open"]):               # landings inside stairwells (after the flights)
        if c not in circ["block"]:
            put("CubeBlock/LargeBlockArmorBlock", c)
    for e in circ["elevators"]:
        _elevator(bp, g, e, put, placed, sebp)


def _elevator(bp, g, e, put, placed, sebp):
    no = e["no"]
    cx, cz = e["centre"]
    sx, sz = e["corner"]
    tag = "Elevator %d" % no
    stops = e["stops"]
    pos = e["positions"]
    # the stack: each piston's top its own grid, the next piston on it; the slab on the last
    grid, at, pistons = g, (cx, e["base_row"], cz), []
    for p in range(e["pistons"]):
        props = [("ShareInertiaTensor", "true"), ("MinLimit", "0"), ("MaxLimit", repr(float(pos[0]))),
                 ("CurrentPosition", repr(float(pos[0]))), ("Velocity", repr(SPEED))]
        base = grid.place(PISTON, at, "Forward", "Up", name="%s Piston %d" % (tag, p + 1), props=props)
        placed[PISTON] += 1
        pistons.append(base)
        grid, _top = bp.attach_top(base, PISTON_TOP, "%s Stage %d" % (tag, p + 1), cur=float(pos[0]))
        placed[PISTON_TOP] += 1
        at = (0, 1, 0)
    top_grid = grid
    top_grid.place(PLATFORM, (-1, 1, -1), "Forward", "Up")
    placed[PLATFORM] += 1
    # a door and a call panel at every stop, on the plaza side (toward the corridor along x)
    doors, mount = [], []
    for k, r in enumerate(stops):
        d_at = (cx - 2 * sx, r, cz)
        g.remove(g.at(d_at)) if g.at(d_at) is not None else None
        fwd = NAME_OF[(-sx, 0)]
        door = g.place("Door/", d_at, fwd, "Up", name="%s Door, Level %d" % (tag, r),
                       props=[("State", "true" if k == 0 else "false")])
        placed["Door/"] += 1
        doors.append(door)
    # the machinery room's maintenance door; timers and controllers standing on its floor in its walls
    md = e.get("machine_door")
    if md and g.at(md) is None:
        g.place("Door/", md, NAME_OF[(-sx, 0)], "Up", name="%s Machinery" % tag)
        placed["Door/"] += 1
    slots = list(e.get("machine_slots") or []) + [c for c in e["pit_walls"] if c not in (e.get("machine_slots") or [])]
    arrive = []
    for k, r in enumerate(stops):
        pair = []
        for mode, thr, inv in (("up", "1", "false"), ("down", "0", "true")):
            c = slots.pop(0)
            if g.at(c) is not None:
                g.remove(g.at(c))
            ev = g.place(EVENTS, c, "Forward", "Up", name="%s Arrive Level %d (%s)" % (tag, r, mode),
                         props=[("Enabled", "false")])
            placed[EVENTS] += 1
            pair.append((ev, thr, inv))
        arrive.append(pair)
    for k, pair in enumerate(arrive):
        for ev, thr, inv in pair:
            ev.xml = "\n".join([sebp.toolbar([{"index": 0, "action": "Open_On", "block": doors[k]}]),
                                "<Threshold>%s</Threshold>" % thr, "<ANDGate>false</ANDGate>",
                                "<SelectedEvent>%d</SelectedEvent>" % PISTON_EVENT,
                                "<SelectedBlocks>", "  <long>%d</long>" % pistons[0].eid, "</SelectedBlocks>",
                                "<ConditionInvert>%s</ConditionInvert>" % inv])
    for k, r in enumerate(stops):                                  # groups: the other stops' doors
        for j in range(len(stops)):
            if j != k:
                g.groups.setdefault("%s Doors not %d" % (tag, r), []).append(doors[j])
    # a trip in three timers (the owner's test, 2026-11-09: doors opened inconsistently). An Event Controller
    # switched on re-checks its condition against the state it last knew (MyEventControllerGenericEvent.
    # NotifyValuesChanged), and that state isn't kept while it is off (TriggerAction returns first), so switching a
    # stop's controllers on with the piston at rest could open that stop's door at once. So:
    #   Call   stop any trip under way, every arrival controller off, the other stops' doors closed, Move started
    #   Move   (after DOOR_CLOSE, the doors shut before the platform moves) each piston to the stop, Arm started
    #   Arm    (ARM_AFTER into the trip, the piston mid-travel: the re-check finds nothing to fire) this stop's two
    #          arrival controllers on; they open its door on arrival only
    def timer(c_, name, delay):
        if g.at(c_) is not None:
            g.remove(g.at(c_))
        tb = g.place(TIMER, c_, "Forward", "Up", name=name, props=[("Delay", str(delay)), ("Silent", "true")])
        placed[TIMER] += 1
        return tb
    calls, moves, arms = [], [], []
    for k, r in enumerate(stops):
        calls.append(timer(slots.pop(0), "%s To Level %d" % (tag, r), 1000))
        moves.append(timer(slots.pop(0), "%s To Level %d, Move" % (tag, r), DOOR_CLOSE))
        arms.append(timer(slots.pop(0), "%s To Level %d, Arm" % (tag, r), ARM_AFTER))
    for k in range(len(stops)):
        for tb in (moves[k], arms[k]):
            g.groups.setdefault("%s Sequence" % tag, []).append(tb)
        for ev, _t, _i in arrive[k]:
            g.groups.setdefault("%s Arrivals" % tag, []).append(ev)
    for k, r in enumerate(stops):
        calls[k].xml = sebp.toolbar([
            {"index": 0, "action": "Stop", "group": "%s Sequence" % tag, "owner": calls[k]},
            {"index": 1, "action": "OnOff_Off", "group": "%s Arrivals" % tag, "owner": calls[k]},
            {"index": 2, "action": "Open_Off", "group": "%s Doors not %d" % (tag, r), "owner": calls[k]},
            {"index": 3, "action": "Start", "block": moves[k]}])
        items = [{"index": p, "action": "SetAndMove", "block": pb, "params": [pos[k], SPEED]}
                 for p, pb in enumerate(pistons)]
        items.append({"index": len(pistons), "action": "Start", "block": arms[k]})
        moves[k].xml = sebp.toolbar(items)
        arms[k].xml = sebp.toolbar([{"index": 0, "action": "OnOff_On", "block": arrive[k][0][0]},
                                    {"index": 1, "action": "OnOff_On", "block": arrive[k][1][0]}])
    timers = calls
    for k, r in enumerate(stops):                                  # call panels beside the doors
        p_at = (cx - 3 * sx, r, cz - sz)
        if g.at(p_at) is not None:
            continue
        panel = g.place(PANEL, p_at, NAME_OF[(sx, 0)], "Up", name="%s Call, Level %d" % (tag, r),
                        props=[("AnyoneCanUse", "true")])
        placed[PANEL] += 1
        panel.xml = "\n".join([sebp.toolbar([{"index": 0, "action": "TriggerNow", "block": timers[k]}]),
                               "<CustomButtonNames>", "  <dictionary>", "    <item>", "      <Key>0</Key>",
                               "      <Value>Call</Value>", "    </item>", "  </dictionary>", "</CustomButtonNames>"])
    # the platform's panel: a button a stop, facing the door from the far side
    panel = top_grid.place(PANEL, (sx, 2, sz), NAME_OF[(sx, 0)], "Up", name="%s Platform" % tag,
                           props=[("AnyoneCanUse", "true")])
    placed[PANEL] += 1
    names = ["<CustomButtonNames>", "  <dictionary>"]
    for k, r in enumerate(stops):
        names += ["    <item>", "      <Key>%d</Key>" % k, "      <Value>Level %d</Value>" % r, "    </item>"]
    names += ["  </dictionary>", "</CustomButtonNames>"]
    panel.xml = "\n".join([sebp.toolbar([{"index": k, "action": "TriggerNow", "block": timers[k]}
                                         for k in range(len(stops))])] + names)
