"""Growing the hull: a new compartment built onto the outside of a design (plan, phase 3: room generation step 2; hull
growth is the owner's call, so it's an explicit knob like the stretch).

  sites(model, ...) -> [site]          where a compartment can go, best first
  make(src, spec) -> (path, note, rooms added)   spec {"floor": cells wanted, "height": "auto" | cells, "side": "auto" | "port"
                                       | "starboard" | "fore" | "aft", "symmetry": "auto" | "mirror" | "none",
                                       "twin": "spare" | "match", "zone": a zone label (galley, farm, quarters
                                       ...) the compartment is for, or none}

A compartment is a room on a vertical face of the hull, at the level of a deck the walk already reaches, so a plain
door in the hull wall joins it (a room on the roof or under the keel would need a ladder: not yet):
  - the door: a single-cell wall block (armour, an armour panel, an interior wall; no conveyor ports) beside a walk
    cell becomes a door in the design's own door style, facing the new room. Where the hull is thicker, a passage
    of up to PASSAGE cells cuts on through armour and walls to open space; it stays enclosed (blocks on all four
    sides of it), so it opens into nothing but the new room;
  - the room: floor cells x headroom outwards from the door, its floor, ceiling and walls a shell of armour; where the
    hull already stands in the shell, the hull is the wall;
  - kept clear (KEEP): what a block needs in front of it (a thruster's exhaust, a tool's reach, a connector's
    approach, a landing gear's pad), turrets and doors on the hull, sub-grids and docked craft and their swing,
    the craft spaces (pads, open hangars, docking approaches), and any block that isn't armour (the shell may only
    lean on armour);
  - the style: the walls are the hull's own armour cube (light or heavy, as its outside mostly is), each taking the
    colour and skin of the nearest hull armour, so stripes and panels carry on;
  - symmetry is a knob, not a rule (the owner: builders toggle mirroring as they like, so asymmetric additions
    are normal): mirror keeps the shell mirrored (a pair on the sides, or one compartment fore or aft centred on the
    mirror plane), none puts one wherever it fits best, auto mirrors a mirrored design. The room asked for gets its
    whole floor; a mirrored pair's twin is a spare room (bonus space, reported as such) or, with twin "match", meant
    for the same furnishing. Existing rooms growing into the twin's space instead is to come.
Sites are scored by how snugly the shell sits against the hull (cells touching it), how little it stands proud of
the design's bounds, and how near midship the door is. The best (TRIES) are written and checked: the variant check
(rooms one more a compartment, nothing else lost) and the walk reaching the new room. The grown blueprint is a new
source for the analysis and the engine (build/designs/<name>/grow-.../bp.sbc), whose zone and facility targets then
furnish the new room (stages/furnish.py).

What it's for: the compartment asked for, and a twin meant to match it, are recorded beside the grown blueprint
(grow.json: each compartment's cells, its use, requested, spare or match, and its zone). Furnishing places a target's
pieces there first (stages/furnish.py): in the compartment for the piece's zone, or for any piece when no zone was
given; a spare compartment is bonus floor, used last.

Not yet: chamfered or fitted edges (the shell is cubes), lights and an air vent in the new room (it holds air
behind its door, but nothing fills it), compartments needing a ladder, small grids (doors are large-grid here).
"""
import collections
import copy
import math
import os
import random
import xml.etree.ElementTree as ET

import numpy as np

from . import convert  # noqa: F401  (registers the xsi prefix for writing)
from .analyze import air, frame, walk
from .analyze.model import DIRS, NEIGH, Model

MIRRORED = 0.8                       # left-right symmetry score above which compartments come in mirrored pairs
TRIES = 4                            # sites written and checked before giving up
ARMOUR = {"light armour", "heavy armour"}
WALLS = ARMOUR | {"armour panels", "walls and pillars", "floors and structural"}   # what a door or passage may replace
FLOORED = {"catwalks", "corridors and passages", "passages", "floors and structural"}   # walked in, level
LEAN = WALLS | {"corridors and passages", "solar", "farms"}   # what may stand against new blocks outside (a row continues)
PASSAGE = 3                          # hull cells a passage may cut through to reach open space
REACH = {"Thrust": ("Forward", 8), "ShipDrill": ("Forward", 3), "ShipWelder": ("Forward", 3),
         "ShipGrinder": ("Forward", 3), "ShipConnector": ("Forward", 6), "LandingGear": ("Down", 2),
         "MagneticPlate": ("Down", 2), "SolarPanel": ("Forward", 2), "OxygenFarm": ("Forward", 2)}
SWINGS = ("MotorStator", "MotorAdvancedStator")
MECHANISMS = ("ExtendedPistonBase", "PistonBase", "MotorStator", "MotorAdvancedStator", "MotorSuspension",
              "ShipConnector", "MergeBlock", "LandingGear", "MagneticPlate")   # joints whose sub-grid turns (rotors, hinges)
AROUND = 2                           # cells kept clear around turrets, hull doors, sub-grids and docked craft
WHY = collections.Counter()          # why sites were turned down (for the message)
SHAPES = ((2, 2), (2, 3), (3, 3), (2, 4), (3, 4), (2, 5), (4, 4), (3, 5), (3, 6), (4, 5), (4, 6), (5, 6))


def _v(name):
    return np.array(DIRS[name], int)


def _t(a):
    return tuple(int(x) for x in a)


def keep_out(model, fr, airres):
    """Main-grid cells a compartment must leave empty (the docstring's KEEP). Only cells in open space matter (the
    door and a passage are hull cells, turned into the way in)."""
    g = model.main
    out = {}
    open_ = airres["env"]["open"]

    def outside(c):
        return c in open_ or any(c[i] < g.lo[i] or c[i] > g.hi[i] for i in range(3))
    for b in g.blocks:
        cells = b.cells()
        reach = REACH.get(b.type)
        if b.type in ("ExtendedPistonBase", "PistonBase"):      # its head travels along its Up, the whole stroke
            stroke = float((b.d or {}).get("stats", {}).get("Maximum", 0)) / g.size
            reach = ("Up", int(math.ceil(stroke)) + 2)
        if reach:
            d = np.array(b.vec(reach[0]), int)
            for c in cells:
                for i in range(1, reach[1] + 1):
                    out.setdefault(_t(np.array(c) + d * i), "in front of " + b.type)
        door = b.type in ("Door", "AirtightHangarDoor", "AirtightSlideDoor", "AdvancedDoor")
        if door and not any(outside((c[0] + n[0], c[1] + n[1], c[2] + n[2])) for c in cells for n in NEIGH):
            door = False                                  # an inner door: nothing outside to keep clear
        if b.type in MECHANISMS:                         # a joint and what it carries: room around it
            for c in cells:
                for d in NEIGH:
                    out.setdefault((c[0] + d[0], c[1] + d[1], c[2] + d[2]), "around " + b.type)
        if b.type.endswith("Turret") or door:
            # a turret's ring: at or above its mounting plane (it turns and fires above it); a door's: all round
            upv = np.array(b.vec("Up"), int)
            base = min(int(np.dot(c, upv)) for c in cells)
            for c in cells:
                for dx in range(-AROUND, AROUND + 1):
                    for dy in range(-AROUND, AROUND + 1):
                        for dz in range(-AROUND, AROUND + 1):
                            n = (c[0] + dx, c[1] + dy, c[2] + dz)
                            if door or int(np.dot(n, upv)) >= base:
                                out.setdefault(n, "around " + b.type)
        if b.lib.get("family") not in LEAN:              # what it works from (its front) stays clear
            fv = b.vec("Forward")
            for c in cells:
                n = (c[0] + fv[0], c[1] + fv[1], c[2] + fv[2])
                if outside(n) and n not in cells:
                    out.setdefault(n, "in front of " + (b.lib.get("family") or b.type))
    # sub-grids and docked craft, where they stand, and a margin for their swing
    R, pos, size = np.asarray(g.R, float), np.asarray(g.pos, float), g.size
    from .analyze.modules import world
    for other in model.grids:
        if other is g:
            continue
        top = other
        while top.parent is not None and top.parent is not g:
            top = top.parent
        swings = top.joint is not None and top.joint.type in SWINGS     # turns on a rotor or hinge: room to swing
        for b in other.blocks:
            c = np.rint(R.T @ (world(b) - pos) / size).astype(int)
            m = (AROUND + int(math.ceil(max(b.size) * other.size / size / 2))) if swings else 1
            for dx in range(-m, m + 1):
                for dy in range(-m, m + 1):
                    for dz in range(-m, m + 1):
                        out.setdefault((c[0] + dx, c[1] + dy, c[2] + dz), "sub-grid or docked craft")
    from .analyze.layout import _craft_cells, craft_spaces
    spaces, _ = craft_spaces(model, fr, {}, _craft_cells(model))
    for space in spaces:
        for c in space.get("cells") or ():
            out.setdefault(_t(c), "craft space")
    return out


def _mirror(c, axis, plane):
    c = list(c)
    c[axis] = int(round(2 * plane - c[axis]))
    return tuple(c)


def sites(model, fr, airres, walked, keep, floor, height, fits=None):
    """Where a compartment of at least `floor` cells and `height` headroom can go: [{door, out, side, cells, shell,
    hull, score, ...}], best first."""
    g = model.main
    occ = g.occ
    env = airres["env"]
    inside = env["volume"]                                # the hull and what it encloses
    f, u, r = _v(fr["forward"]), _v(fr["up"]), _v(fr["right"])
    lo, hi = np.array(g.lo), np.array(g.hi)
    k_f = int(np.argmax(np.abs(f)))
    mid = (lo[k_f] + hi[k_f]) / 2.0
    sides = {"starboard": r, "port": -r, "fore": f, "aft": -f}
    out = []
    for w in walked:
        here = occ.get(w)
        if (here is not None and here.lib.get("family") not in FLOORED) or (here is None and _t(np.array(w) - u) not in occ):
            WHY["the walk cell isn't level floor (a slope, a window, a step)"] += 1
            continue                                      # a doorway needs level floor on the walk's side
        for side, d in sides.items():
            door = _t(np.array(w) + d)
            if not _wall(occ.get(door)) or door in keep:
                WHY["no wall block to make a door of beside the walk"] += 1
                continue
            t = r if side in ("fore", "aft") else f       # the other horizontal axis
            passage, c = [], np.array(door) + d
            for _ in range(PASSAGE + 1):
                tc = _t(c)
                if tc not in occ and tc not in inside:
                    break                                 # open space: the room starts here
                if not _wall(occ.get(tc)) or tc in keep or len(passage) == PASSAGE or not all(
                        _t(c + n) in occ for n in (t, -t, u, -u)):
                    WHY["the hull behind the wall is machinery, too thick, or opens sideways" if tc in occ or len(passage) == PASSAGE
                        else "enclosed space behind the wall (a room or dead space)"] += 1
                    passage = None
                    break
                passage.append(tc)
                c = c + d
            if passage is None:
                continue
            if _t(c) in keep:
                WHY["the open space outside is kept clear"] += 1
                continue
            edge = passage[-1] if passage else door       # the hull's outer face here
            for a, b_ in SHAPES:
                for depth, span in ((a, b_), (b_, a)):     # out from the hull, along it
                    if depth * span < floor or (fits is not None and not fits(depth, span)):
                        continue
                    for shift in range(span):
                        site = _site(occ, inside, keep, edge, d, t, u, depth, span, shift, height, set(passage), door)
                        if site is None:
                            continue
                        site.update(side=side, walk=w, door=door, depth=depth, span=span, passage=passage)
                        proud = sum(1 for c in site["cells"] + site["shell"]
                                    if any(c[i] < lo[i] or c[i] > hi[i] for i in range(3)))
                        site["score"] = (site["hug"] * 2 - proud - abs(door[k_f] - mid) * 0.5 - 2 * (depth * span - floor)
                                         - 3 * len(passage))
                        out.append(site)
    out.sort(key=lambda s: -s["score"])
    return out


HULL_RUN = 6                         # the thickest hull an in-hull airlock is cut through, in cells
HULL_BESIDE = 6                      # the most cells carved beside its way through
HULL_CLEAR = 2                       # hull blocks cleared beyond its outer door (the door stands recessed)
HULL_SQUARE = 4                      # sloped armour around it squared to cubes, so it seals


def hull_sites(model, fr, airres, walked, keep, beside, row=False):
    """Where an airlock can be cut through the hull itself (moulded in: nothing stands proud of the hull): from a
    walk cell a wall block becomes the inner door, the hull blocks behind it in a straight line are cut away as the
    way through, and the last one, open space beyond it, becomes the outer door. Cells beside the way are carved for
    what the airlock holds (`beside`: the vent, its tank, the interlock's controllers; row: three of them in a row,
    the vent and its tank). Only armour and wall blocks are cut, and every face of what's cut stays sealed by the
    hull left standing. Best first: [{door, walk, side, cells, way, outer_cell, ...}]."""
    g = model.main
    occ = g.occ
    inside = airres["env"]["volume"]
    f, u, r = _v(fr["forward"]), _v(fr["up"]), _v(fr["right"])
    lo, hi = np.array(g.lo), np.array(g.hi)
    k_f = int(np.argmax(np.abs(f)))
    mid = (lo[k_f] + hi[k_f]) / 2.0
    sides = {"starboard": r, "port": -r, "fore": f, "aft": -f}
    out = []

    def gaps(x, room):
        """The neighbours of cut cell x that don't seal toward it: [] sealed; armour among them can be squared (a
        slope swapped for a cube); None when one can't be (open space, a block that isn't armour)."""
        bad = []
        for n in NEIGH:
            y = (x[0] + n[0], x[1] + n[1], x[2] + n[2])
            if y in room:
                continue
            b = occ.get(y)
            if b is not None and air.seals(b, y, (-n[0], -n[1], -n[2])):
                continue
            if b is None or b.lib.get("family") not in ARMOUR or len(b.cells()) != 1 or y in keep:
                return None
            bad.append(y)
        return bad

    for w in walked:
        here = occ.get(w)
        if (here is not None and here.lib.get("family") not in FLOORED) or (here is None and _t(np.array(w) - u) not in occ):
            WHY["the walk cell isn't level floor (a slope, a window, a step)"] += 1
            continue
        for side, d in sides.items():
            door = _t(np.array(w) + d)
            if not _wall(occ.get(door)) or door in keep:
                WHY["no wall block to make a door of beside the walk"] += 1
                continue
            t = r if side in ("fore", "aft") else f
            run, c = [], np.array(door) + d
            while len(run) <= HULL_RUN and _wall(occ.get(_t(c))) and _t(c) not in keep:
                run.append(_t(c))
                c = c + d
            beyond = _t(c)
            if len(run) < 2 or beyond in occ or beyond in inside or beyond in keep:
                WHY["the hull behind the wall is too thin for an airlock inside it (a door, a cell, a door), or doesn't "
                    "open onto clear space"] += 1
                continue
            # the way through as deep as the hull seals around it; the outer door after it; what's left of the hull
            # beyond the door (its sloped skin) cleared, so the door stands recessed
            best = None
            for k in range(len(run) - 1, 0, -1):
                way, outer, clear = run[:k], run[k], run[k + 1:]
                if len(clear) > HULL_CLEAR:
                    break
                fixed = {door, outer}
                room, square = set(way), set()
                ok = True
                for x in way:
                    bad = gaps(x, room | fixed)
                    if bad is None:
                        ok = False
                        break
                    square |= set(bad)
                if not ok:
                    continue
                carved, todo = [], list(way)
                want_n = min(max(beside, 1), HULL_BESIDE)
                while todo and len(carved) < want_n:
                    x = todo.pop(0)
                    for n in (t, -t, d, -d):
                        y = _t(np.array(x) + n)
                        if len(carved) >= want_n:
                            break
                        if y in room or y in fixed or y in keep or y in clear or y in square or not _wall(occ.get(y)):
                            continue
                        bad = gaps(y, room | fixed | {y})
                        if bad is None or any(q in clear for q in bad):
                            continue
                        room.add(y)
                        square |= set(bad)
                        carved.append(y)
                        todo.append(y)
                square -= room
                if not carved or len(square) > HULL_SQUARE:
                    continue
                lined = any(all(_t(np.array(x) + np.array(n) * i) in carved for i in range(3))
                            for x in carved for n in (t, d))
                score = (3 * min(len(carved), beside) + (4 if (lined or not row) else 0) - len(way) - len(clear)
                         - 0.5 * len(square) - abs(door[k_f] - mid) * 0.25)
                if best is None or score > best["score"]:
                    best = {"door": door, "walk": w, "side": side, "cells": list(way) + carved, "way": list(way),
                            "shell": [], "hull": [], "passage": [], "outer_cell": outer, "in_hull": True,
                            "depth": len(way), "span": 1, "carved": carved, "hug": 0, "clear": list(clear),
                            "square": sorted(square), "score": score}
            if best is None:
                WHY["the hull around the way through doesn't seal, or no cell beside it can be carved for the vent"] += 1
                continue
            out.append(best)
    out.sort(key=lambda s: -s["score"])
    return out


def _wall(b):
    return (b is not None and b.lib.get("family") in WALLS and len(b.cells()) == 1
            and not (b.d or {}).get("conveyor_ports"))


def _site(occ, inside, keep, door, d, t, u, depth, span, shift, height, passage=(), door_cell=None):
    """One compartment's cells (door: the hull's outer face cell it stands against), or None where it can't."""
    d, t, u = np.array(d), np.array(t), np.array(u)
    base = np.array(door)
    cells, shell, hull = [], [], []
    for i in range(0, depth + 2):
        for j in range(-shift - 1, span - shift + 1):
            for k in range(-1, height + 1):
                c = _t(base + d * i + t * j + u * k)
                room = 1 <= i <= depth and -shift <= j < span - shift and 0 <= k < height
                if i == 0:                                 # the hull wall's plane: the hull, or a new wall
                    if c in passage:
                        continue
                    if c in occ:
                        hull.append(c)
                        continue
                    if c in inside or c in keep:
                        WHY["the hull's face beside the door: " + ("enclosed air" if c in inside else keep[c])] += 1
                        return None
                    shell.append(c)
                    continue
                if c in occ or c in inside or c in keep:
                    WHY["the room's space outside isn't free: " + ("blocks" if c in occ else "hull" if c in inside else keep[c])] += 1
                    return None
                (cells if room else shell).append(c)
    room = set(cells) | set(passage)
    new = set(shell)
    for c in room:
        for n in NEIGH:
            x = (c[0] + n[0], c[1] + n[1], c[2] + n[2])
            if x in room or x in new or x == door_cell:
                continue
            b = occ.get(x)
            if b is None or not air.seals(b, x, (-n[0], -n[1], -n[2])):
                WHY["the hull around the room or passage doesn't seal (%s)" % (b.lib.get("family") if b else "open")] += 1
                return None
    hug = sum(1 for c in shell if any((c[0] + n[0], c[1] + n[1], c[2] + n[2]) in occ for n in NEIGH))
    return {"cells": cells, "shell": shell, "hull": hull, "hug": hug}


def _paired(model, fr, site, airres, keep, height):
    """The mirror twin of a side site, or None when the other side can't take it."""
    mi = fr.get("left_right_symmetry") or {}
    axis = "xyz".index(fr["left_right_axis"])
    plane = mi.get("plane", 0.0)
    occ, inside = model.main.occ, airres["env"]["volume"]
    door = _mirror(site["door"], axis, plane)
    b = occ.get(door)
    other = {"port": "starboard", "starboard": "port"}.get(site["side"], site["side"])
    twin = {"door": door, "walk": _mirror(site["walk"], axis, plane), "cells": [], "shell": [], "hull": [],
            "side": other, "depth": site["depth"], "span": site["span"],
            "passage": [_mirror(c, axis, plane) for c in site.get("passage") or ()]}
    if not _wall(b) or any(not _wall(occ.get(c)) for c in twin["passage"]):
        return None
    for key in ("cells", "shell"):
        for c in site[key]:
            m = _mirror(c, axis, plane)
            if m in occ or m in inside or m in keep:
                return None
            twin[key].append(m)
    twin["hull"] = [_mirror(c, axis, plane) for c in site["hull"]]
    if any(c not in occ for c in twin["hull"]):
        return None
    return twin


def make(src, spec, out_root=None):
    """The grown blueprint for a source: (path, note)."""
    from . import design as design_mod, verify
    from .paths import BUILD
    floor = int(spec.get("floor", 6))
    # an airlock's shape: the way through (one cell wide, as deep as the room), and beside it room for the vent, its
    # tank (two more cells, in a row of three with the vent) and the door interlock's event controllers (two full
    # blocks)
    airlock = (spec.get("zone") == "airlock")
    tank = airlock and bool(spec.get("tank"))
    locked = airlock and (spec.get("automation") or "interlock") == "interlock"
    beside = 1 + (2 if tank else 0) + (2 if locked else 0)

    def fits(depth, span):
        return depth * (span - 1) >= beside and (not tank or depth >= 3 or span >= 4)
    if not 1 <= floor <= 64:
        raise ValueError("a compartment is 1 to 64 cells of floor (got %d)" % floor)
    name = convert.work_name(src)
    work = os.path.join(out_root or os.path.join(BUILD, "designs"), name)
    path = design_mod.source_blueprint(src, os.path.join(work, "source"))
    model = Model("file:" + path)
    if not model.main.large:
        raise ValueError("%s is small grid: growing the hull is large grid only for now (doors)" % model.name)
    fr = frame.analyse(model)
    airres = air.analyse(model)
    walked = sorted(walk.analyse(model, fr, airres).get("_cells") or ())
    if not walked:
        raise ValueError("%s has no walk to join a compartment to" % model.name)
    height = spec.get("height", "auto")
    height = 1 if height in (None, "auto") else int(height)
    keep = keep_out(model, fr, airres)
    # symmetry (the owner, 2026-10-02: builders toggle mirroring as they like, so it's a knob, not a rule):
    #   mirror  the shell mirrored: a pair on the sides, or one fore or aft centred on the mirror plane
    #   none    one compartment wherever it fits best (as a builder with symmetry off)
    #   auto    mirror on a mirrored design (left_right_symmetry >= MIRRORED), else none
    #   the default is none: one lopsided room (the owner, 2026-10-02); mirroring is asked for
    # the twin of a mirrored pair (twin): "spare", an empty room, bonus space reported as such, or "match", meant to
    # take the same furnishing; the room asked for gets its whole floor either way (never halved across the pair)
    symmetry = spec.get("symmetry") or "none"            # one lopsided room is the default (the owner)
    if symmetry not in ("auto", "mirror", "none"):
        raise ValueError("symmetry is auto, mirror or none (got %r)" % symmetry)
    zone = spec.get("zone") or None
    twin_use = spec.get("twin", "spare")
    if twin_use not in ("spare", "match"):
        raise ValueError("twin is spare or match (got %r)" % twin_use)
    mirrored = (fr.get("left_right_symmetry") or {}).get("score", 0) >= MIRRORED
    mirror = symmetry == "mirror" or (symmetry == "auto" and mirrored)
    axis = "xyz".index(fr["left_right_axis"])
    plane = (fr.get("left_right_symmetry") or {}).get("plane", 0.0)
    want_side = spec.get("side", "auto")
    WHY.clear()
    cands = []
    how = spec.get("how") or "bolted"                    # bolted: a room outside the hull; hull: cut through it
    if how not in ("bolted", "hull"):
        raise ValueError("how is bolted or hull (got %r)" % how)
    if how == "hull" and not airlock:
        raise ValueError("only an airlock is cut through the hull (how: hull); other rooms are bolted on or moulded "
                         "by a stretch")
    found = (hull_sites(model, fr, airres, walked, keep, beside, row=tank) if how == "hull" else
             sites(model, fr, airres, walked, keep, floor, height, fits=fits if airlock else None))
    for s in found:
        if want_side != "auto" and s["side"] != want_side:
            continue
        s["use"], s["zone"] = "requested", zone
        if not mirror or how == "hull":
            cands.append([s])
        elif s["side"] in ("fore", "aft"):
            xs = [c[axis] for c in s["cells"]]
            if abs((min(xs) + max(xs)) / 2.0 - plane) <= 0.01:
                cands.append([s])                         # centred on the mirror plane: one is symmetric
        else:
            twin = _paired(model, fr, s, airres, keep, height)
            if twin is not None and not set(twin["cells"]) & set(s["cells"]):
                twin["use"], twin["zone"] = twin_use, zone if twin_use == "match" else None
                cands.append([s, twin])
    if not cands and how == "hull":
        raise ValueError("no place in %s's hull takes an airlock cut through it: beside the walk it needs a wall block "
                         "(the inner door), hull at least two cells thick behind it in a straight line (the way through "
                         "and the outer door) opening onto clear space, and a cell beside the way to carve for the vent"
                         % model.name + " (tried: %s)" % "; ".join("%s %d" % kv for kv in WHY.most_common(5)))
    if not cands:
        raise ValueError("no place on %s's hull takes a %d-cell compartment at deck level: every face is taken by "
                         "what must stay clear (thrusters' exhaust, tools, connectors, landing gear, turrets, doors, "
                         "sub-grids, craft spaces), or the walk reaches no wall with open space behind it%s" % (
                             model.name, floor, " (mirrored: a pair on the sides, or one fore or aft on the mirror "
                                                 "plane; symmetry none allows one anywhere)" if mirror else "")
                         + " (tried: %s)" % "; ".join("%s %d" % kv for kv in WHY.most_common(5)))
    suggestion = None
    if any(s.get("use") == "spare" for g in cands for s in g):
        suggestion = suggest_zone(path, exclude={zone} if zone else set())
        for g in cands:
            for s in g:
                if s.get("use") == "spare":
                    s["zone"], s["suggested"] = suggestion, True
    tried, seen = [], set()
    for group in cands:
        key = tuple(sorted(s["door"] for s in group))
        if key in seen:
            continue
        seen.add(key)
        if len(tried) >= TRIES:
            break
        for s in group:                                   # an airlock: a door out too (the requested room's)
            if spec.get("outer_door", zone == "airlock") and s.get("use", "requested") != "spare":
                s["outer_door"] = True
                s["tank"] = bool(spec.get("tank"))
                s["automation"] = spec.get("automation") or "interlock"   # stages/airlock.py: none, cycle, interlock
        out, note = _write(model, path, work, group, height, _prior(src))
        _carry_stretch(src, os.path.dirname(out))
        ok, lines = verify.variant_check(out, path, grow=True, rooms_added=len(group))
        reached = _reached(out, group)
        if ok and reached:
            return out, note, len(group)
        tried.append("%s at %s: %s" % ("/".join(s.get("side", "twin") for s in group), group[0]["door"],
                                       "; ".join(l.strip() for l in lines if "(source" in l) or "the walk doesn't reach it"))
    raise ValueError("no compartment on %s checks out: the %d best were built and each changed what growing must keep "
                     "(%s)" % (model.name, len(tried), " | ".join(tried)))


SUGGEST = ("farm", "galley", "medbay", "lab", "office", "armory", "cargo hold", "production", "quarters")


def suggest_zone(path, exclude=()):
    """A zone for a spare room (the owner: a spare room takes a suggested zone, easy to change): the zone the most
    corpus designs have (kits.py) among SUGGEST that this design has none of; else the most common one."""
    from . import analyze, kits
    have = {row.get("label") for row in (analyze.analyse("file:" + path).get("layout") or {}).get("rooms") or []}
    k = kits.load()
    ranked = sorted((z for z in SUGGEST if z in k and z not in exclude), key=lambda z: -k[z].get("designs", 0))
    return next((z for z in ranked if z not in have), ranked[0] if ranked else None)


def _reached(path, group):
    m = Model("file:" + path)
    fr = frame.analyse(m)
    cells = walk.analyse(m, fr, air.analyse(m)).get("_cells") or set()
    return all(any(c in cells for c in s["cells"]) for s in group)


def _style(model):
    """The hull's armour: the cube most used on its outside, and the outside armour blocks to take colours from."""
    g = model.main
    env = air.envelope(g)
    outside = [b for b in g.blocks if b.lib.get("family") in ARMOUR and any(c in env["skin"] for c in b.cells())]
    heavy = sum(1 for b in outside if b.lib.get("family") == "heavy armour")
    cube = "LargeHeavyBlockArmorBlock" if heavy * 2 > len(outside) else "LargeBlockArmorBlock"
    return cube, outside


RADII = (0, 2, 3, 4, 6)              # smoothing radii tried for the shell's shape (voxels, armorfit.N a cell)
FALLBACK = 0.25                      # a fit worse than this keeps the cube
CUBE = "LargeBlockArmorBlock"


def restyle(model, fr, group):
    """The compartments' shells as the hull would have them (stages/skin.py's methods, applied to the new cells):
    {cell: (subtype, fwd, up, colour, skin)}; a shell cell missing from it stays empty (the outline passes inside it).
      shape   a shell cell touching the room nowhere (an edge or corner of the box) takes the armour piece that best
              fills the smoothed outline of hull and compartment together, in a pose the source's armour uses; the
              smoothing radius is the one whose new pieces come closest to the share of cubes on the hull's outside.
              Cells touching the room stay cubes, so the room stays sealed.
      look    colour, texture skin and light or heavy as the hull's armour has them for the piece's shape class,
              on the skin or not, and its band along height, side and length (the skin stage's palette layer)."""
    from scipy import ndimage
    from .analyze.shell import ship_axes, ship_dir
    from .lib import armorfit
    from .stages.shapes import shapes
    from .stages.skin import FEATURES, _features
    g = model.main
    ss = shapes("Large")
    n = armorfit.N
    room = {c for s in group for c in list(s["cells"]) + list(s.get("passage") or ())}
    shell = {c for s in group for c in s["shell"]}
    occ = set(g.occ) | shell | room
    pts = np.array(sorted(occ))
    lo = pts.min(0) - 2
    solid = np.zeros(pts.max(0) + 2 - lo + 1, bool)
    solid[tuple((pts - lo).T)] = True
    volume = ndimage.binary_fill_holes(solid)
    features = _features({"plan": {"frame": fr}}, volume, lo)
    f, u, r = ship_axes(fr)
    light = lambda sub: ss.light_of.get(sub, sub)          # noqa: E731

    def to_ship(fw, up):
        return ship_dir(np.array(armorfit.DIRS[fw]), f, u, r), ship_dir(np.array(armorfit.DIRS[up]), f, u, r)
    armour = [b for b in g.blocks if b.lib.get("family") in ARMOUR and len(b.cells()) == 1]
    poses = collections.Counter((light(b.subtype),) + to_ship(b.fwd, b.up) for b in armour)
    pose_of, allowed = [], []
    for i, (sub, fw, up, _) in enumerate(ss.cands):
        if light(sub) == CUBE:
            pose_of.append((CUBE, "Forward", "Up"))
            allowed.append(True)
            continue
        used = max((poses.get((light(s2),) + to_ship(f2, u2), 0), (s2, f2, u2)) for s2, f2, u2 in ss.equivalents[i])
        pose_of.append(used[1] if used[0] else (sub, fw, up))
        allowed.append(used[0] > 0)
    allowed = np.array(allowed)
    cube_i = next(i for i, c in enumerate(ss.cands) if light(c[0]) == CUBE)
    # the palette layer: the hull's armour looks by feature pattern, most specific first
    tables = [collections.defaultdict(collections.Counter) for _ in FEATURES]
    for b in armour:
        look = (tuple(b.colour) if b.colour is not None else None, b.skin or "", b.subtype in ss.heavy)
        feat = features(b.cells()[0], light(b.subtype))
        for i, keep in enumerate(FEATURES):
            tables[i][tuple(feat[j] for j in keep)][look] += 1

    def style(c, sub):
        feat = features(c, sub)
        for i, keep in enumerate(FEATURES):
            t = tables[i].get(tuple(feat[j] for j in keep))
            if t and (sum(t.values()) >= 2 or i == len(FEATURES) - 1):
                return t.most_common(1)[0][0]
        return (None, "", False)
    # the shape: a window around the compartments at the fitter's resolution
    free = [c for c in shell if not any((c[0] + d[0], c[1] + d[1], c[2] + d[2]) in room for d in NEIGH)]
    sh = np.array(sorted(shell))
    wlo = np.maximum(sh.min(0) - 3 - lo, 0)
    whi = np.minimum(sh.max(0) + 3 - lo, np.array(volume.shape) - 1)
    win = volume[wlo[0]:whi[0] + 1, wlo[1]:whi[1] + 1, wlo[2]:whi[2] + 1].astype(float)
    fine = np.repeat(np.repeat(np.repeat(win, n, 0), n, 1), n, 2)
    outside = [b for b in armour if features(b.cells()[0], light(b.subtype))[1]]
    target = sum(1 for b in outside if light(b.subtype) == CUBE) / len(outside) if outside else None
    best = None
    for rad in RADII:
        sm = ndimage.uniform_filter(fine, size=2 * rad + 1) if rad else fine
        fit = {}
        for c in free:
            v = (np.array(c) - lo - wlo) * n
            t = (sm[v[0]:v[0] + n, v[1]:v[1] + n, v[2]:v[2] + n] > 0.5).reshape(-1)
            if not t.any():
                fit[c] = None                                 # smoothed away
                continue
            i, mism = ss.nearest(t, allowed)
            fit[c] = pose_of[cube_i if mism > FALLBACK else i]
        made = [x for x in fit.values() if x]
        share = sum(1 for x in made if light(x[0]) == CUBE) / max(len(made), 1)
        cost = abs(share - target) if target is not None else rad
        if best is None or cost < best[0]:
            best = (cost, fit, rad)
    fit = best[1]
    out = {}
    for c in shell:
        if c in fit and fit[c] is None:
            continue
        sub, fw, up = fit.get(c) or (CUBE, "Forward", "Up")
        colour, skin, heavy = style(c, light(sub))
        if heavy:
            sub = ss.heavy_of.get(sub, sub)
        out[c] = (sub, fw, up, colour, skin)
    return out


def _prior(src):
    """Zoned compartments the source already has (a moulded stretch's new section, an earlier compartment)."""
    import json
    from . import blueprint
    try:
        p = blueprint.file_of(blueprint.find(src))
        return json.load(open(os.path.join(os.path.dirname(p), "grow.json"), encoding="utf-8")).get("compartments") or []
    except (OSError, ValueError, KeyError, StopIteration):
        return []


def _carry_stretch(src, dest):
    """A stretched source's stretch.json (its floor filler, the conveyor lines to rejoin at build) beside the grown
    blueprint too: the build that follows still has them to rejoin."""
    import shutil
    from . import blueprint
    try:
        p = os.path.join(os.path.dirname(blueprint.file_of(blueprint.find(src))), "stretch.json")
    except (OSError, ValueError, KeyError, StopIteration):
        return
    if os.path.exists(p) and os.path.abspath(os.path.dirname(p)) != os.path.abspath(dest):
        shutil.copyfile(p, os.path.join(dest, "stretch.json"))


def _write(model, path, work, group, height, prior=()):
    tree = ET.parse(path)
    root = tree.getroot()
    grids = list(root.iter("CubeGrid"))
    main = grids[model.main.index]
    cb = main.find("CubeBlocks")
    blocks_x = list(cb)
    assert len(blocks_x) == len(model.main.blocks)
    cube, outside = _style(model)
    looks = restyle(model, frame.analyse(model), group) if any(s["shell"] for s in group) else {}
    template = next((e for b, e in zip(model.main.blocks, blocks_x) if b.lib.get("family") in ARMOUR
                     and len(b.cells()) == 1), None)
    doors = collections.Counter(b.key for b in model.main.blocks if b.type == "Door")
    door_key = doors.most_common(1)[0][0] if doors else "Door/"
    door_t = next((e for b, e in zip(model.main.blocks, blocks_x) if b.key == door_key), None)
    rng = random.Random(hash(tuple(group[0]["door"])) & 0xFFFF)
    used = {e.text for e in root.iter("EntityId") if e.text}

    def new_id():
        while True:
            e = str(rng.randrange(72057594037927936, 144115188075855872))
            if e not in used:
                used.add(e)
                return e

    class Look:                                           # a shell piece's colour and skin, as a block has them
        def __init__(self, colour, skin):
            self.colour, self.skin = colour, skin

    def element(tmpl, xsi_type, sub, cell, fwd, up, like):
        e = copy.deepcopy(tmpl) if tmpl is not None else ET.Element("MyObjectBuilder_CubeBlock")
        if tmpl is None:
            e.set("{http://www.w3.org/2001/XMLSchema-instance}type", xsi_type)
            ET.SubElement(e, "SubtypeName")
        e.find("SubtypeName").text = sub
        mn = e.find("Min") if e.find("Min") is not None else ET.SubElement(e, "Min")
        for a, v in zip("xyz", cell):
            mn.set(a, str(int(v)))
        o = e.find("BlockOrientation") if e.find("BlockOrientation") is not None else ET.SubElement(e, "BlockOrientation")
        o.set("Forward", fwd)
        o.set("Up", up)
        for tag in ("ColorMaskHSV", "SkinSubtypeId", "BuildPercent", "IntegrityPercent"):
            x = e.find(tag)
            if x is not None:
                e.remove(x)
        if like is not None and like.colour is not None:
            col = ET.SubElement(e, "ColorMaskHSV")
            for a, v in zip("xyz", like.colour):
                col.set(a, repr(float(v)))
        if like is not None and like.skin:
            ET.SubElement(e, "SkinSubtypeId").text = like.skin
        eid = e.find("EntityId")
        if eid is not None:
            eid.text = new_id()
        return e

    added = removed = 0
    gone = set()
    outer_note = ""
    for s in group:
        outer = None
        if s.get("in_hull"):                              # cut through the hull: its last block is the outer door
            outer = s["outer"] = s["outer_cell"]
            gone.add(id(model.main.occ[outer]))
            for c in list(s["cells"]) + list(s["clear"]):
                gone.add(id(model.main.occ[c]))
            for c in s["square"]:                         # a slope that wouldn't seal: the cube, in its colour
                ob = model.main.occ[c]
                gone.add(id(ob))
                cb.append(element(template, "MyObjectBuilder_CubeBlock",
                                  "LargeHeavyBlockArmorBlock" if "Heavy" in ob.key else "LargeBlockArmorBlock",
                                  c, "Forward", "Up", ob))
                added += 1
            outer_note = ("; cut through the hull: %d cells of way, %d carved beside it, an outer door at %s%s%s" % (
                len(s["way"]), len(s["carved"]), (outer,),
                ", %d hull blocks beyond it cleared (the door stands recessed)" % len(s["clear"]) if s["clear"] else "",
                ", %d sloped armour blocks squared so it seals" % len(s["square"]) if s["square"] else ""))
        elif s.get("outer_door"):
            # the far wall's cell in line with the inner door (else any far-wall cell at the door's level behind which
            # the room is): the walk goes straight through
            dv = np.array(s["door"]) - np.array(s["walk"])
            room = set(s["cells"]) | set(s.get("passage") or ())
            upv = np.array(_v(frame_up(model)))
            level = int(np.dot(np.array(s["door"]), upv))
            cands = [c for c in s["shell"] if _t(np.array(c) - dv) in room and int(np.dot(np.array(c), upv)) == level]
            inline = [c for c in cands if not np.any(np.cross(np.array(c) - np.array(s["door"]), dv))]
            pick = inline or cands
            if pick:
                outer = max(pick, key=lambda c: int(np.dot(np.array(c) - np.array(s["door"]), dv)))
                s["outer"] = outer
                outer_note = "; an outer door at %s (an airlock: a door in, a door out)" % (outer,)
            else:
                outer_note = "; no far wall at the door's level took an outer door"
        for c in s["shell"]:
            if c == outer:
                continue                                  # the outer door stands here
            if c not in looks:
                continue                                  # the fitted outline passes inside this cell
            sub, fw, up, colour, skin = looks[c]
            cb.append(element(template, "MyObjectBuilder_CubeBlock", sub, c, fw, up, Look(colour, skin)))
            added += 1
        # the door: the hull block between the walk and the room
        old = model.main.occ[s["door"]]
        gone.add(id(old))
        for c in s.get("passage") or ():                 # cut through the thick hull
            gone.add(id(model.main.occ[c]))
        d = np.array(s["door"]) - np.array(s["walk"])
        from .analyze.model import VEC2DIR
        inner = element(door_t, "MyObjectBuilder_Door", door_key.split("/", 1)[1], s["door"], VEC2DIR[_t(d)],
                        frame_up(model), old)
        cb.append(inner)
        added += 1
        if outer is not None:
            oe = element(door_t, "MyObjectBuilder_Door", door_key.split("/", 1)[1], outer, VEC2DIR[_t(d)],
                         frame_up(model), old)
            for e_, name in ((inner, "Airlock Inner Door"), (oe, "Airlock Outer Door")):
                n_ = e_.find("CustomName")
                if n_ is None:
                    n_ = ET.SubElement(e_, "CustomName")
                n_.text = name
            cb.append(oe)
            added += 1
    for b, e in zip(model.main.blocks, blocks_x):
        if id(b) in gone:
            cb.remove(e)
            removed += 1
    for tag in ("ConveyorLines", "OxygenRooms", "Skeleton"):
        x = main.find(tag)
        if x is not None:
            main.remove(x)
    holder = root.find(".//ShipBlueprint")
    label_bits = "+".join("%s%d" % (s.get("side", "twin")[0], len(s["cells"])) for s in group)
    if holder is not None and holder.find("Id") is not None:
        i = holder.find("Id")
        sub = i.get("Subtype") or i.findtext("SubtypeId") or model.name
        label = "%s (grown %s)" % (sub, label_bits)
        if i.get("Subtype") is not None:
            i.set("Subtype", label)
        elif i.find("SubtypeId") is not None:
            i.find("SubtypeId").text = label
    dest = os.path.join(work, "grow-%s-%s" % (label_bits, "_".join(str(v) for v in group[0]["door"])))
    os.makedirs(dest, exist_ok=True)
    out = os.path.join(dest, "bp.sbc")
    tree.write(out, encoding="utf-8", xml_declaration=True)
    import json
    json.dump({"compartments": [{"use": s.get("use", "requested"), "zone": s.get("zone"),
                                 "suggested": bool(s.get("suggested")), "side": s.get("side"),
                                 "door": list(s["door"]),
                                 **({"outer_door": list(s["outer"])} if s.get("outer") else {}),
                                 **({"tank": True} if s.get("tank") else {}),
                                 **({"how": "hull"} if s.get("in_hull") else {}),
                                 **({"automation": s["automation"]} if s.get("automation") else {}),
                                 "cells": [list(c) for c in list(s["cells"]) + list(s.get("passage") or ())]}
                                for s in group] + list(prior)},
              open(os.path.join(dest, "grow.json"), "w", encoding="utf-8"), indent=1)
    sides = ", ".join("%s (%d x %d x %d cells, door at %s)" % (s.get("side", "mirrored"), s.get("depth", 0), s.get("span", 0),
                                                              height, s["door"]) for s in group)
    spare = [s for s in group if s.get("use") == "spare"]
    note = ("grew %d compartment%s: %s%s; %d floor cells, %d armour blocks (%s and fitted pieces, in the hull's palette) and %d door "
            "(%s) added, %d hull block%s made a door" % (
                len(group), "s" if len(group) > 1 else "", sides,
                (" (the mirrored twin is a spare room, suggested for %s: change it with its zone)" % (
                    spare[0].get("zone") or "nothing")) if spare else "", sum(len(s["cells"]) // height for s in group),
                added - len(group), cube, len(group), door_key, removed, "s" if removed > 1 else ""))
    note += outer_note
    return out, note


def frame_up(model):
    return frame.analyse(model)["up"]
