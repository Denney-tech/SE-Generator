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

import numpy as np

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


def upgrade_ports(d, key=None):
    """A block's upgrade ports in its own frame, as the game makes them (MyMultilineConveyorEndpoint
    .GetLinePositions over the "detector_upgrade" dummies): each dummy moved into the block's box (+ ModelOffset +
    half its size), the cell it falls in (clamped to the block), and the face of that cell it lies toward (the
    dominant axis of its offset from the cell's middle): [((i, j, k) cell from the min corner, (dx, dy, dz))]."""
    import numpy as np
    size = np.array(d["size"], float)
    off = np.array(d.get("model_offset") or [0, 0, 0], float)
    out = []
    for dm in d.get("dummies", []):
        if "detector_upgrade" not in dm.get("name", "").lower():
            continue
        v = np.array(dm["pos"], float) + off + size * 0.5 * 2.5
        c = np.clip(np.floor(v / 2.5), 0, size - 1).astype(int)
        r = v - (c + 0.5) * 2.5
        a = int(np.argmax(np.abs(r)))
        dv = [0, 0, 0]
        dv[a] = 1 if r[a] > 0 else -1
        out.append((tuple(int(x) for x in c), tuple(dv)))
    return out


def _module_spots(g, b, key):
    """Where an upgrade module can attach to machine b: [(min, fwd, up, cells)], lowest first. The game attaches a
    module on each of its ports whose neighbouring cell and opposite face is one of the machine's ports
    (MyUpgradeModule.RefreshConnections); here every port of the module must meet one of the machine's (the
    owner, 2026-11-11: modules facing a side with no ports aren't attached)."""
    import numpy as np
    md = sebp.DEFS[key]
    mine = set()
    for c, dv in upgrade_ports(b.d):
        mine.add((tuple(int(v) for v in b.local_to_cell(c)), tuple(int(v) for v in np.rint(b.R @ np.array(dv, float)))))
    theirs = upgrade_ports(md)
    if not mine or not theirs:
        return []
    names = ("Forward", "Backward", "Left", "Right", "Up", "Down")
    out, seen = [], set()
    for f in names:
        for u in names:
            if abs(np.dot(sebp.DIRS[f], sebp.DIRS[u])) > 0.5:
                continue
            m0 = sebp.Block(None, key, (0, 0, 0), f, u, None, None, None, None, 0)
            ports0 = [(tuple(int(v) for v in m0.local_to_cell(c)), tuple(int(v) for v in np.rint(m0.R @ np.array(dv, float))))
                      for c, dv in theirs]
            for mc, mdv in mine:
                for pc, pdv in ports0:                             # this module port onto that machine port
                    if pdv != tuple(-v for v in mdv):
                        continue
                    want = tuple(mc[i] + mdv[i] for i in range(3))
                    mn = tuple(int(want[i] - pc[i]) for i in range(3))
                    ok = all((tuple(qc[i] + mn[i] + qd[i] for i in range(3)), tuple(-v for v in qd)) in mine
                             for qc, qd in ports0)
                    if not ok:
                        continue
                    blk = sebp.Block(None, key, mn, f, u, None, None, None, None, 0)
                    cells = blk.cells()
                    k_ = tuple(sorted(cells))
                    if k_ in seen:
                        continue
                    seen.add(k_)
                    out.append((mn, f, u, cells))
    out.sort(key=lambda s_: (s_[0][1], s_[0]))
    return out


def room(r, fit, height, put, report, g=None):
    """Fit one room: r {cells, door, facing, floor, name}; height: its clear rows over the floor. An item's
    "modules": upgrade modules attached to each machine (the owner, 2026-11-10: on its mount points, never by
    replacing a wall: only on the room's free cells); a machine stands where they fit."""
    if not fit:
        return 0
    f = r["floor"]
    inside_door = (r["door"][0] - r["facing"][0], r["door"][1] - r["facing"][1])
    free = set(r["cells"])
    feet = []                                                      # what's placed: every one keeps a free cell beside
    if g is not None:                                              # a second pass: what an earlier one placed stays
        held = {}
        for (x, z) in r["cells"]:
            for y in range(f + 1, f + 1 + height):
                b = g.at((x, y, z))
                if b is not None:
                    held.setdefault(id(b), set()).add((x, z))
        for cs in held.values():
            free -= cs
            feet.append(cs)
    if inside_door not in free:
        return 0
    placed = 0
    for item in fit:
        key = item["key"]
        from .sketch import _defs
        _defs(key)                                                 # a mod's block: its definition registered
        size = sebp.DEFS[key]["size"]
        want = item.get("count", 10 ** 6 if item.get("fill") else 1)
        props = [tuple(p) for p in item.get("props", [])]
        mods = list(item.get("modules") or [])
        if item.get("high"):                                       # at the top of a wall (the owner, 2026-11-11: air
            got = 0                                                # vents in the ceiling or high on the walls), over
            for c in sorted(r["cells"], key=lambda c: -abs(c[0] - inside_door[0]) - abs(c[1] - inside_door[1])):
                if got >= want:                                    # the floor, facing into the room
                    break
                out_d = next(((dx, dz) for dx, dz in DIRS4 if (c[0] + dx, c[1] + dz) not in r["cells"]), None)
                if out_d is None or height < 2:
                    continue
                if put(key, (c[0], f + height, c[1]), NAME_OF[(-out_d[0], -out_d[1])], "Up", props=props):
                    got += 1
                    placed += 1
            if got < want:
                report["warnings"].append("%s: %d of %d %s fit high" % (r["name"], got, want, key.split("/")[-1]))
            continue
        backed = size[0] == 1 and size[2] == 1 and wall_backed(key)
        got = 0
        bad = set()
        while got < want:
            best = None
            if item.get("poses"):                                  # set poses, taken in turn (repulsors facing
                f_, u_ = item["poses"][got % len(item["poses"])]   # each way)
                ext = [int(round(v)) for v in abs(sebp.basis(f_, u_)) @ np.array(size, float)]
                turns = ((f_, u_, (ext[0], ext[2]), ext[1]),)
            else:
                turns = (("Forward", "Up", (size[0], size[2]), size[1]), ("Right", "Up", (size[2], size[0]), size[1]))
                if mods:
                    turns += (("Backward", "Up", (size[0], size[2]), size[1]), ("Left", "Up", (size[2], size[0]), size[1]))
            for fwd, up, (w, d), h in turns:
                if h > height:
                    continue
                order = sorted(free, key=lambda c: -abs(c[0] - inside_door[0]) - abs(c[1] - inside_door[1]))
                if backed:                                         # against a wall (a cell of the room's edge)
                    order = [c for c in order if any((c[0] + dx, c[1] + dz) not in r["cells"] for dx, dz in DIRS4)]
                for c in order:
                    if (fwd, c) in bad:
                        continue
                    foot = {(c[0] + i, c[1] + j) for i in range(w) for j in range(d)}
                    if not foot <= free or inside_door in foot:
                        continue
                    rest = free - foot
                    if len(_reach(rest, inside_door)) != len(rest):
                        continue
                    if not any((x + dx, z + dz) in rest for (x, z) in foot for dx, dz in DIRS4):
                        continue
                    # racks with aisles (the owner, 2026-11-10: functional blocks reachable): nothing placed
                    # earlier loses its last free cell beside it
                    if any(not any((x + dx, z + dz) in rest for (x, z) in ft for dx, dz in DIRS4) for ft in feet):
                        continue
                    best = (fwd, c, foot, h, up)
                    break
                if best:
                    break
            if not best:
                if mods:                                           # nowhere with its modules: the machine alone,
                    report["warnings"].append("%s: %s without its upgrade modules (no room beside it)"
                                              % (r["name"], key.split("/")[-1]))
                    mods = []                                      # (the plan: a module that won't fit is skipped)
                    bad = set()
                    continue
                break
            fwd, c, foot, h, up = best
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
                ok_any |= put(key, (c[0], y, c[1]), fwd, up, props=props)
            if not ok_any:                                         # something in the way above the floor: elsewhere
                bad.add((best[0], c))                              # (the pose the search tried)
                continue
            used = set(foot)
            if mods and g is not None:                             # its upgrade modules, on the room's free cells
                b = g.at((c[0], f + 1, c[1]))
                rest = free - foot
                got_m = []
                mod_plan = set()                                   # floor cells this machine's modules stand on
                side0 = None                                       # the first module's side (from the machine)
                ctr = np.mean(b.cells(), axis=0)
                for mk in mods:
                    _defs(mk)
                    spots = _module_spots(g, b, mk)
                    if item.get("opposite") and side0 is not None:  # the next one on the far side (the owner, 2026-11-11)
                        spots = sorted(spots, key=lambda sp: float(np.dot(np.mean(sp[3], axis=0) - ctr, side0)))
                    for mn, mf, mu, cells in spots:
                        plan = {(x, z) for (x, y, z) in cells}
                        # a machine's modules may stack on one face (the industrial refinery's are all on its back):
                        # they share floor cells; the grid keeps them from overlapping
                        if not plan <= (rest | mod_plan) or any(not f + 1 <= y <= f + height for (x, y, z) in cells):
                            continue
                        rest2 = rest - plan
                        if len(_reach(rest2, inside_door)) != len(rest2) or inside_door in plan:
                            continue
                        if any(not any((x + dx, z + dz) in rest2 for (x, z) in ft for dx, dz in DIRS4)
                               for ft in feet + [set(foot)]):
                            continue
                        if put(mk, mn, mf, mu):
                            got_m.append(g.at(mn))
                            rest = rest2
                            used |= plan
                            mod_plan |= plan
                            if side0 is None:
                                side0 = np.mean(cells, axis=0) - ctr
                            break
                if len(got_m) < len(mods):                         # not here: try the machine elsewhere
                    for mb in got_m:
                        g.remove(mb)
                    g.remove(b)
                    bad.add((fwd, c))
                    continue
                report.setdefault("modules", 0)
                report["modules"] += len(got_m)
            free -= used
            feet.append(used)
            got += 1
            placed += len(rows)
        if got < want and not item.get("fill"):
            report["warnings"].append("%s: %d of %d %s fit" % (r["name"], got, want, key.split("/")[-1] or key))
    return placed
