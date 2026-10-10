"""Lifts: mechanisms that carry people between places (the owner, 2026-10-10: there are no true elevators in the
game, but vertical lifts are often built like elevators with a shaft of their own; the Gallant Cruiser's lift raises
and lowers its platform at an angle; others carry a platform sideways between two areas or more; other mechanisms
have nothing to do with circulation, so a lift is told apart carefully).

A lift is a piston, or a rotor or hinge (on the main grid or on a sub-grid, whatever carries it), whose head carries
a platform:
  platform   a small carried grid (PLATFORM_MAX blocks at most, with what it carries) with standing surfaces (armour,
             floors, catwalks, passages) and something people use: railings, a button panel, or a name saying lift,
             elevator or ramp; nothing that makes it a machine (tools, weapons, thrusters, hangar doors, a hull
             section); and no equipment (UTILITY: tanks, cargo, solar, docking ...) unless its name says lift or ramp
  travel     along the piston's axis in the main grid's frame. Its range: the piston's saved limits, or its whole
             range (the definition's Minimum to Maximum) when automation acts on it or its name says lift or elevator
             (limits are what timers change)
  kind       a piston's: vertical (the axis within VERTICAL_DEG of the design's up), horizontal (within that of
             level), else inclined; a rotor's or hinge's: arc, the platform swung about the joint's axis between its
             angle limits (a locked joint, its limits equal, moves nothing: it only tilts what it carries, as the
             Gallant's hinge under its piston lift); with no limits, the whole turn
It's circulation when the platform's positions (its ends of travel; a free rotor's eight points of its turn) lie
beside walkable places in different rooms or on different levels, or one beside them and another out of the ship
(an entrance lift down to the ground, an EVA lift out: joins(), after the air and walk stages); a carried platform
that joins nothing is a mechanism only.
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
JOINTS = ("MotorStator", "MotorAdvancedStator")
ARC_STEP = math.radians(10)        # the arc's sweep, sampled
FREE_TURN = 8                      # a free rotor's positions round its turn
PLATFORM_MAX = 120
STAND = {"light armour", "heavy armour", "armour panels", "floors and structural", "catwalks", "corridors and passages",
         "stairs and ramps"}
USED = {"railings and trim", "button panels", "control and access panels"}
MACHINE = {"drills", "welders", "grinders", "turrets", "interior turrets", "fixed guns", "launchers", "thrusters",
           "hangar doors", "tool rigs"}
NAMED = ("lift", "elevator", "elevater", "ramp", "gangway", "boarding")
# what a platform that carries people doesn't carry: equipment on a joint is a machine (a swung tank or cargo module, a
# solar array, a docking arm, a torpedo rack), unless its name says it's a lift or a ramp
UTILITY = {"solar", "wind", "cargo", "gas", "power storage", "power generation", "production", "docking", "projectors",
           "warheads"}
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
            if p.type not in PISTONS + JOINTS:
                continue
            head = next((c for c in g.children if c.joint is p), None)
            if head is None:
                continue
            carried = [b for sg in _tree(head) for b in sg.blocks]
            fams = {b.lib.get("family") for b in carried}
            name = (p.name or "").lower()
            named = any(w in name for w in NAMED)
            if (len(carried) > PLATFORM_MAX or fams & MACHINE or not fams & STAND
                    or not (fams & USED or named) or (fams & UTILITY and not named)):
                continue
            if p.type in JOINTS:
                arc = _arc(model, g, p, carried, up, acted, named)
                if arc:
                    out.append(arc)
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
            positions = [sorted({tuple(int(round(c[i] + (t - at) * axis[i] / size0)) for i in range(3)) for c in plat})
                         for t in (lo, hi)]
            out.append({"piston": p, "name": p.name, "kind": kind, "axis": [round(float(v), 3) for v in axis],
                        "angle": round(angle, 1), "travel": [lo, hi], "at": at, "automated": automated,
                        "platform": sorted(plat), "swept": sorted(swept), "positions": positions,
                        "blocks": len(carried), "size": size0, "named": named})
    return out


def _rotate(v, axis, a):
    """v rotated by angle a (radians) about the unit axis (Rodrigues)."""
    return v * math.cos(a) + np.cross(axis, v) * math.sin(a) + axis * float(np.dot(axis, v)) * (1 - math.cos(a))


def _arc(model, g, p, carried, up, acted, named):
    """A rotor's or hinge's platform swung about its axis (find()'s docstring); None for a locked joint."""
    main = model.main
    lo, hi, now, limited = getattr(p, "angles", None) or (float("nan"), float("nan"), 0.0, False)
    if limited and not (math.isnan(lo) or math.isnan(hi)) and abs(hi - lo) < 1e-3:
        return None                                       # locked: it tilts what it carries, it moves nothing
    R0 = np.asarray(main.R, float)
    axis = R0.T @ (np.asarray(g.R, float) @ np.array(p.vec("Up"), float))
    axis = axis / (np.linalg.norm(axis) or 1)
    pivot = _to_main(model, g, np.asarray(p.centre, float) * g.size) + axis * g.size / 2   # the joint's top face
    size0 = main.size
    pts = [_to_main(model, b.grid, np.asarray(c, float) * b.grid.size) for b in carried for c in b.cells()]

    def at(a):
        return {tuple(int(round(v)) for v in (pivot + _rotate(q - pivot, axis, a - now)) / size0) for q in pts}
    free = not limited or math.isnan(lo) or math.isnan(hi)
    if free and not named:
        return None                                       # a free rotor swinging a platform: a lift only when named so
    if free:
        angles = [now + 2 * math.pi * k / FREE_TURN for k in range(FREE_TURN)]
        span = [now, now + 2 * math.pi]
    else:
        angles = [lo, hi]
        span = [min(lo, hi), max(lo, hi)]
    swept = set()
    steps = max(1, int(math.ceil((span[1] - span[0]) / ARC_STEP)))
    for k in range(steps + 1):
        swept |= at(span[0] + (span[1] - span[0]) * k / steps)
    tilt = math.degrees(math.acos(min(1.0, abs(float(np.dot(axis, up))))))
    return {"piston": p, "name": p.name, "kind": "arc", "axis": [round(float(v), 3) for v in axis],
            "angle": round(tilt, 1), "travel": [round(math.degrees(span[0]), 1), round(math.degrees(span[1]), 1)],
            "at": round(math.degrees(now), 1), "automated": bool(acted.get(id(p))) or named,
            "platform": sorted(at(now)), "swept": sorted(swept), "positions": [sorted(at(a)) for a in angles],
            "blocks": len(carried), "size": size0, "free": free, "named": named}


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
    """Where the lift's positions are (its ends of travel; a free rotor's points round its turn): the rooms beside the
    walkable cells the platform reaches there, and their levels; circulation when two positions differ (rooms or
    levels), or one reaches them and another the outside."""
    room_of = airres.get("room_of") or {}
    outside = (airres.get("env") or {}).get("open") or set()
    up = np.asarray(up, float)
    ends, out_ends = [], []
    for cells in lift["positions"]:
        here, out_here = set(), False
        for cc in cells:
            cc = tuple(cc)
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
    reached = [(frozenset(r), frozenset(lv)) for e, r, lv in zip(ends, rooms, levels) if e]
    differ = len(set(reached)) >= 2
    to_out = bool(reached) and any(out_ends)                                          # a room and the outside
    if lift["kind"] == "arc" and not lift.get("named"):
        to_out = False                  # a swung flap that meets a walkway at one end isn't a way out; a named ramp is
    return {"ends": [r if r or not o else ["outside"] for r, o in zip(rooms, out_ends)], "levels": levels,
            "circulation": differ or to_out}
