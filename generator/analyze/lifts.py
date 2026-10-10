"""Lifts: mechanisms that carry people between places (the owner, 2026-10-10: there are no true elevators in the
game, but vertical lifts are often built like elevators with a shaft of their own; the Gallant Cruiser's lift raises
and lowers its platform at an angle; others carry a platform sideways between two areas or more; other mechanisms
have nothing to do with circulation, so a lift is told apart carefully).

A lift is a piston (on the main grid or on a sub-grid, whatever carries it) whose head carries a platform:
  platform   a small carried grid (PLATFORM_MAX blocks at most, with what it carries) with standing surfaces (armour,
             floors, catwalks, passages) and something people use: railings, a button panel, or a name saying lift or
             elevator; and nothing that makes it a machine (tools, weapons, thrusters, hangar doors, a hull section)
  travel     along the piston's axis in the main grid's frame. Its range: the piston's saved limits, or its whole
             range (the definition's Minimum to Maximum) when automation acts on it or its name says lift or elevator
             (limits are what timers change)
  kind       vertical (the axis within VERTICAL_DEG of the design's up), horizontal (within that of level), else
             inclined
It's circulation when the platform's ends of travel lie beside walkable places in different rooms or on different
levels, or one end beside them and the other out of the ship (an entrance lift down to the ground, an EVA lift out:
joins(), after the air and walk stages); a carried platform that joins nothing is a mechanism only.
A vertical lift travelling a deck or more is built like an elevator: its shaft (the cells the platform sweeps) parts
the floors it serves as a ladder does (air.py), the shaft a room of its own, "lift shaft".

  find(model, frame) -> [{piston (block), name, kind, axis [x, y, z] main frame, travel [lo, hi] m, at (m),
                          platform [cells], swept [cells], automated}]
  shafts(lifts) -> {cell: axis (a grid direction)}: the vertical lifts' shafts, for air.analyse
  joins(lift, airres, walk_cells, up) -> {ends: [[rooms], [rooms]], rooms: [...], levels: [...], circulation: bool}
"""
import math

import numpy as np

from .model import DIRS

PISTONS = ("PistonBase", "ExtendedPistonBase")
PLATFORM_MAX = 120
STAND = {"light armour", "heavy armour", "armour panels", "floors and structural", "catwalks", "corridors and passages",
         "stairs and ramps"}
USED = {"railings and trim", "button panels", "control and access panels"}
MACHINE = {"drills", "welders", "grinders", "turrets", "interior turrets", "fixed guns", "launchers", "thrusters",
           "hangar doors", "tool rigs"}
NAMED = ("lift", "elevator", "elevater")
VERTICAL_DEG = 10.0
SHAFT_MIN_M = 2.5                  # a vertical lift travelling at least a large cell is built like an elevator


def _tree(g):
    out, todo = [], [g]
    while todo:
        x = todo.pop()
        out.append(x)
        todo.extend(x.children)
    return out


def _to_main(model, grid, local):
    """Metres in a grid's frame (cell coordinates times its size) -> metres in the main grid's frame."""
    R0, p0 = np.asarray(model.main.R, float), np.asarray(model.main.pos, float)
    Rs, ps = np.asarray(grid.R, float), np.asarray(grid.pos, float)
    return R0.T @ (Rs @ np.asarray(local, float) + ps - p0)


def find(model, frame):
    from .networks import targets
    acted = targets(model)[1]
    main = model.main
    up = np.array(DIRS[frame["up"]], float) if frame else np.array((0, 1, 0), float)
    out = []
    for g in model.grids:
        for p in g.blocks:
            if p.type not in PISTONS:
                continue
            head = next((c for c in g.children if c.joint is p), None)
            if head is None:
                continue
            carried = [b for sg in _tree(head) for b in sg.blocks]
            fams = {b.lib.get("family") for b in carried}
            name = (p.name or "").lower()
            named = any(w in name for w in NAMED)
            if (len(carried) > PLATFORM_MAX or fams & MACHINE or not fams & STAND
                    or not (fams & USED or named)):
                continue
            R0 = np.asarray(main.R, float)
            axis = R0.T @ (np.asarray(g.R, float) @ np.array(p.vec("Up"), float))
            axis = axis / (np.linalg.norm(axis) or 1)
            st = (p.d or {}).get("stats") or {}
            lo_def, hi_def = float(st.get("Minimum", 0)), float(st.get("Maximum", 10 if g.large else 2))
            lo, hi = getattr(p, "limits", None) or (None, None)
            automated = bool(acted.get(id(p)))
            if automated or named or lo is None or hi is None:
                lo, hi = lo_def, hi_def
            at = float(getattr(p, "piston", None) or 0.0)
            angle = math.degrees(math.acos(min(1.0, abs(float(np.dot(axis, up))))))
            kind = "vertical" if angle <= VERTICAL_DEG else "horizontal" if angle >= 90 - VERTICAL_DEG else "inclined"
            size0 = main.size
            plat = set()
            for b in carried:
                for c in b.cells():
                    m = _to_main(model, b.grid, np.asarray(c, float) * b.grid.size) / size0
                    plat.add(tuple(int(round(v)) for v in m))
            swept = set()
            steps = max(1, int(math.ceil(abs(hi - lo) / (size0 / 2))))
            for k in range(steps + 1):
                off = (lo + (hi - lo) * k / steps - at) * axis / size0
                for c in plat:
                    swept.add(tuple(int(round(c[i] + off[i])) for i in range(3)))
            out.append({"piston": p, "name": p.name, "kind": kind, "axis": [round(float(v), 3) for v in axis],
                        "angle": round(angle, 1), "travel": [lo, hi], "at": at, "automated": automated,
                        "platform": sorted(plat), "swept": sorted(swept), "blocks": len(carried), "size": size0})
    return out


def shafts(lifts):
    """{cell: the grid direction of travel} for the vertical lifts travelling a deck or more: their shafts."""
    out = {}
    for x in lifts:
        if x["kind"] != "vertical" or abs(x["travel"][1] - x["travel"][0]) < SHAFT_MIN_M:
            continue
        ax = tuple(int(round(v)) for v in x["axis"])
        plat = {tuple(c) for c in x["platform"]}
        for c in x["swept"]:
            if tuple(c) not in plat:
                out[tuple(c)] = ax
    return out


def joins(lift, airres, walk, up):
    """Where the lift's ends of travel are: the rooms beside the walkable cells the platform reaches at its lowest
    and highest, and their levels; circulation when the ends differ (rooms or levels)."""
    room_of = airres.get("room_of") or {}
    outside = (airres.get("env") or {}).get("open") or set()
    up = np.asarray(up, float)
    axis = np.asarray(lift["axis"], float)
    plat = [np.asarray(c, float) for c in lift["platform"]]
    ends, out_ends = [], []
    for t in lift["travel"]:
        off = (t - lift["at"]) * axis
        here, out_here = set(), False
        for c in plat:
            cc = tuple(int(round(v)) for v in c + off / lift["size"])
            for d in ((0, 0, 0), tuple(int(v) for v in up), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1),
                      (0, 0, -1)):
                n = (cc[0] + d[0], cc[1] + d[1], cc[2] + d[2])
                if n in walk or n in room_of:
                    here.add(n)
            above = (cc[0] + int(up[0]), cc[1] + int(up[1]), cc[2] + int(up[2]))
            out_here = out_here or above in outside
        ends.append(here)
        out_ends.append(out_here and not here)
    rooms = [sorted({room_of[c] for c in e if c in room_of}) for e in ends]
    levels = [sorted({int(round(float(np.dot(c, up)))) for c in e if c in walk}) for e in ends]
    differ = bool(ends[0]) and bool(ends[1]) and (set(rooms[0]) != set(rooms[1]) or set(levels[0]) != set(levels[1]))
    to_out = (bool(ends[0]) and out_ends[1]) or (bool(ends[1]) and out_ends[0])     # a room and the outside
    return {"ends": [r if r or not o else ["outside"] for r, o in zip(rooms, out_ends)], "levels": levels,
            "circulation": differ or to_out}
