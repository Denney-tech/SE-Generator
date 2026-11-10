"""Fitting out a generated room (interior.py): the blocks a room kind holds, placed so the room still works (the
owner, 2026-11-06: furnish the station, engineering first).

A kind's "fit" in the programme: [{key, count | fill: true, stack: true, props: [[name, value] ...]}]:
  count   that many (each where it fits); fill: as many as fit
  stack   a 1-cell block stacked floor to ceiling in each cell it takes (a battery wall)
Where a block goes: its footprint inside the room's cells, the room as tall as it, never the cell inside the door;
after it, every free cell still reached from the door and the block itself beside a free cell (it can be used and
reached); far from the door first, so the way in stays open. Both turns about Up are tried (Forward, then Right).
"""
import collections

from .lib import sebp

DIRS4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
NAME_OF = {(1, 0): "Right", (-1, 0): "Left", (0, 1): "Backward", (0, -1): "Forward"}


def wall_backed(key):
    """A block that mounts on its Forward face and not its Backward (the game's desks, lockers, consoles, signs and
    panels): its back goes to a wall, its usable face (Backward) to the room."""
    m = sebp.DEFS[key].get("mount_sides") or []
    return "Forward" in m and "Backward" not in m


def _reach(free, start):
    seen, q = {start}, collections.deque([start])
    while q:
        c = q.popleft()
        for dx, dz in DIRS4:
            n = (c[0] + dx, c[1] + dz)
            if n in free and n not in seen:
                seen.add(n)
                q.append(n)
    return seen


def room(r, fit, height, put, report):
    """Fit one room: r {cells, door, facing, floor, name}; height: its clear rows over the floor."""
    if not fit:
        return 0
    f = r["floor"]
    inside_door = (r["door"][0] - r["facing"][0], r["door"][1] - r["facing"][1])
    free = set(r["cells"])
    if inside_door not in free:
        return 0
    placed = 0
    for item in fit:
        key = item["key"]
        size = sebp.DEFS[key]["size"]
        want = item.get("count", 10 ** 6 if item.get("fill") else 1)
        props = [tuple(p) for p in item.get("props", [])]
        backed = size[0] == 1 and size[2] == 1 and wall_backed(key)
        got = 0
        while got < want:
            best = None
            for fwd, (w, d) in (("Forward", (size[0], size[2])), ("Right", (size[2], size[0]))):
                h = size[1]
                if h > height:
                    continue
                order = sorted(free, key=lambda c: -abs(c[0] - inside_door[0]) - abs(c[1] - inside_door[1]))
                if backed:                                         # against a wall (a cell of the room's edge)
                    order = [c for c in order if any((c[0] + dx, c[1] + dz) not in r["cells"] for dx, dz in DIRS4)]
                for c in order:
                    foot = {(c[0] + i, c[1] + j) for i in range(w) for j in range(d)}
                    if not foot <= free or inside_door in foot:
                        continue
                    rest = free - foot
                    if len(_reach(rest, inside_door)) != len(rest):
                        continue
                    if not any((x + dx, z + dz) in rest for (x, z) in foot for dx, dz in DIRS4):
                        continue
                    best = (fwd, c, foot, h)
                    break
                if best:
                    break
            if not best:
                break
            fwd, c, foot, h = best
            if backed:                                             # Forward to the wall, Backward to a free cell
                rest = free - foot
                for dx, dz in DIRS4:
                    if (c[0] + dx, c[1] + dz) not in r["cells"] and (c[0] - dx, c[1] - dz) in rest:
                        fwd = NAME_OF[(dx, dz)]
                        break
                else:
                    for dx, dz in DIRS4:
                        if (c[0] + dx, c[1] + dz) not in r["cells"]:
                            fwd = NAME_OF[(dx, dz)]
                            break
            rows = range(f + 1, f + 1 + height) if item.get("stack") and h == 1 else [f + 1]
            ok_any = False
            for y in rows:
                ok_any |= put(key, (c[0], y, c[1]), fwd, "Up", props=props)
            if not ok_any:
                break
            free -= foot
            got += 1
            placed += len(rows)
        if got < want and not item.get("fill"):
            report["warnings"].append("%s: %d of %d %s fit" % (r["name"], got, want, key.split("/")[-1] or key))
    return placed
