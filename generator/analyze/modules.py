"""Modules: the design's sub-grids, what carries each one, and what it's for.

A sub-grid is carried by a joint: a piston, rotor, hinge or wheel suspension on its parent grid
(the base block's TopBlockId). Grids no joint carries besides the main grid are docked craft (a
connector of theirs sits against a connector of another grid) or loose. Per module:
  kind       what it's for, from the blocks on it and on every grid it carries in turn: drill rig,
             welder rig, grinder rig, wheel, turret, weapon mount, landing leg (landing gear or
             magnetic plates), docking arm (a connector), solar array, antenna mount, sensor or camera mount, light mount,
             door or hatch, seat or pod, cargo, structure
  joint      the joint's type and grid size; mixed when the joint and the module differ in grid size
             (the owner's rule: only rotors and hinges may mix sizes, never pistons)
  depth      how many joints from the main grid
  at         where the joint sits on the main hull, in the design's frame: bow, stern, top, bottom,
             left, right (the face of the envelope nearest to it) and its station along the length (0
             at the bow, 1 at the stern)

Docked craft: every grid no joint carries, other than the main grid, is a craft of its own (with the grids
its joints carry): a carrier's fighters, a station's docked ships, a freighter's shuttle. Per craft:
  method     how it's held: connector (one of its connectors against one of the parent's), merge block,
             landing gear (its gear or magnetic plates against the parent), inside (parked in the
             parent's hull with nothing locking it), else loose
  class      its own class and role mix (roles.py on its blocks), and its size against the parent's
  inside     whether it sits inside the parent's hull (a hangar) or outside (external clamps, pads)
A grid tree with no thrust, wheels, seat that flies it or power isn't a craft: it's a loose part (decor,
cargo, debris saved as its own grid), counted apart.
Docked craft are the generator's "secondary craft" knobs (knobs.json `docked`): how many, of what
classes and roles (identical or differing), how big, and how they dock."""
import collections

import numpy as np

from .shell import ship_axes

JOINTS = {"ExtendedPistonBase": "piston", "PistonBase": "piston", "MotorStator": "rotor",
          "MotorAdvancedStator": "rotor", "MotorSuspension": "suspension"}
KINDS = [
    ("drill rig", lambda b: b.type == "Drill"),
    ("welder rig", lambda b: b.type == "ShipWelder"),
    ("grinder rig", lambda b: b.type == "ShipGrinder"),
    ("wheel", lambda b: b.type == "Wheel" or b.type == "MotorSuspension"),
    ("turret", lambda b: b.lib.get("family") in ("turrets", "turret control")),
    ("weapon mount", lambda b: b.lib.get("family") in ("fixed guns", "launchers")),
    ("landing leg", lambda b: b.type in ("LandingGear", "MagneticPlate") or "Magnetic" in b.subtype),
    ("docking arm", lambda b: b.type == "ShipConnector"),
    ("solar array", lambda b: b.type == "SolarPanel"),
    ("antenna mount", lambda b: b.type in ("RadioAntenna", "LaserAntenna")),
    ("sensor or camera mount", lambda b: b.type in ("CameraBlock", "SensorBlock")),
    ("light mount", lambda b: b.lib.get("family") == "exterior lights"),
    ("door or hatch", lambda b: b.lib.get("family") in ("doors", "hangar doors")),
    ("seat or pod", lambda b: b.type in ("Cockpit", "CryoChamber")),
    ("thruster pod", lambda b: b.type == "Thrust"),
    ("cargo", lambda b: b.type == "CargoContainer"),
]


def joint_kind(b):
    k = JOINTS.get(b.type, b.type)
    if k == "rotor" and "Hinge" in b.subtype:
        return "hinge"
    return k


def subtree(g):
    out = [g]
    for c in g.children:
        out += subtree(c)
    return out


def kind(g):
    blocks = [b for s in subtree(g) for b in s.blocks]
    for name, test in KINDS:
        if any(test(b) for b in blocks):
            return name
    return "structure"


def where(model, fr, g):
    """The joint's place on the main hull in the design's frame."""
    j = g.joint
    while j is not None and j.grid is not model.main:
        j = j.grid.joint
    if j is None:
        return None
    f, u, r = ship_axes(fr)
    cells = np.array(list(model.main.occ))
    c = np.array(j.centre)
    s, h, w = cells @ f, cells @ u, cells @ r
    cs, ch, cw = c @ f, c @ u, c @ r
    span = {"bow": s.max() - cs, "stern": cs - s.min(), "top": h.max() - ch, "bottom": ch - h.min(),
            "right": w.max() - cw, "left": cw - w.min()}
    face = min(span, key=span.get)
    return {"face": face, "station": round(float((s.max() - cs) / max(s.max() - s.min(), 1)), 2)}


def _place_of(model, fr, point):
    """A world point's place on the main hull: the nearest face of its box (bow, stern, top, bottom, left, right) and
    its station, bow 0 to stern 1."""
    f, u, r = ship_axes(fr)
    g = model.main
    cells = np.array(list(g.occ))
    c = np.asarray(g.R, float).T @ (np.asarray(point, float) - np.asarray(g.pos, float)) / g.size   # the main grid's cells
    s, h, w = cells @ f, cells @ u, cells @ r
    cs, ch, cw = c @ f, c @ u, c @ r
    span = {"bow": s.max() - cs, "stern": cs - s.min(), "top": h.max() - ch, "bottom": ch - h.min(),
            "right": w.max() - cw, "left": cw - w.min()}
    face = min(span, key=span.get)
    return {"face": face, "station": round(float((s.max() - cs) / max(s.max() - s.min(), 1)), 2)}


def world(b):
    g = b.grid
    return g.R @ (np.array(b.centre, float) * g.size) + g.pos


def reach(b):
    """How far a block reaches from its centre (metres): half its longest side."""
    return 0.5 * float(max(b.ext)) * b.grid.size


def _touching(a_blocks, b_blocks, slack=0.35):
    """Pairs whose centres are no farther apart than their half-sizes and a little slack."""
    if not a_blocks or not b_blocks:
        return False
    B = np.array([world(b) for b in b_blocks])
    rb = np.array([reach(b) for b in b_blocks])
    for a in a_blocks:
        d = np.linalg.norm(B - world(a), axis=1)
        if (d <= rb + reach(a) + slack).any():
            return True
    return False


def docked(model, fr):
    from . import roles as roles_mod
    parent = [b for s in subtree(model.main) for b in s.blocks]
    by_type = collections.defaultdict(list)
    for b in parent:
        by_type[b.type].append(b)
    P = np.array([world(b) for b in parent])
    lo, hi = P.min(0), P.max(0)
    role_data = roles_mod.load_roles()
    crafts = []
    for root in model.grids:
        if root is model.main or root.parent is not None:
            continue
        blocks = [b for s in subtree(root) for b in s.blocks]
        mine = collections.defaultdict(list)
        for b in blocks:
            mine[b.type].append(b)
        if _touching(mine["ShipConnector"], by_type["ShipConnector"]):
            method = "connector"
        elif _touching(mine["MergeBlock"], by_type["MergeBlock"]):
            method = "merge block"
        elif _touching(mine["LandingGear"] + mine["MagneticPlate"], parent):
            method = "landing gear"
        else:
            method = None
        C = np.array([world(b) for b in blocks]).mean(0)
        inside = bool((C >= lo).all() and (C <= hi).all())
        if method is None:
            method = "inside" if inside else "loose"
        sig = roles_mod.class_signals(model, blocks, root.static)
        helm = any(b.type in ("Cockpit", "RemoteControl") and b.d and b.d.get("stats", {}).get("EnableShipControl", True)
                   for b in blocks)
        power = any(b.type in ("Reactor", "BatteryBlock", "SolarPanel", "HydrogenEngine") for b in blocks)
        if not (sig["thrust_n"] or sig["wheels"] or helm or power):
            crafts.append({"grid": root.name, "blocks": len(blocks), "part": True, "method": method or "loose",
                           "inside": inside})
            continue
        counts = roles_mod.tell_counts(model, role_data, blocks)
        mix, _ = roles_mod.mix_from_counts(counts, len(blocks), role_data)
        # (the ship complement, plan Phase 3: its grid, its size along the carrier's axes, and where it sits)
        W = np.array([world(b) for b in blocks])
        f_, u_, r_ = ship_axes(fr)
        Rm = np.asarray(model.main.R, float)
        ax = [Rm @ np.asarray(v, float) for v in (f_, u_, r_)]   # the carrier's axes in the world
        ext = [round(float(np.ptp(W @ v)) + (2.5 if root.large else 0.5), 1) for v in ax]
        crafts.append({"index": root.index, "length_m": ext[0], "height_m": ext[1], "width_m": ext[2],
                       "at": _place_of(model, fr, C),
                       "grid": root.name, "blocks": len(blocks), "grids": len(subtree(root)),
                       "size": "large" if root.large else "small", "method": method, "inside": inside,
                       "class": roles_mod.class_from(sig), "roles": dict(list(mix.items())[:3]),
                       "top_role": next(iter(mix), None), "size_ratio": round(len(blocks) / max(len(parent), 1), 3)})
    parts = [c for c in crafts if c.get("part")]
    crafts = [c for c in crafts if not c.get("part")]
    real = [c for c in crafts if c["method"] != "loose"]
    tops = {c["top_role"] for c in real}
    return {"craft": crafts, "count": len(real), "loose": len(crafts) - len(real),
            "methods": dict(collections.Counter(c["method"] for c in real).most_common()),
            "classes": dict(collections.Counter(c["class"] for c in real).most_common()),
            "roles": "identical" if len(real) > 1 and len(tops) == 1 else ("differing" if len(real) > 1 else None),
            "inside": sum(1 for c in real if c["inside"]), "parts": len(parts), "part_list": parts[:20]}


def analyse(model, fr):
    mods = []
    for g in model.grids:
        if g is model.main:
            continue
        depth, p = 0, g
        while p.parent is not None:
            depth, p = depth + 1, p.parent
        if p is not model.main:
            continue                          # a docked craft's grid (docked() reads it)
        if g.joint is not None:
            jk = joint_kind(g.joint)
            mixed = g.joint.grid.large != g.large
            mods.append({"grid": g.name, "kind": kind(g), "blocks": len(g.blocks),
                         "size": "large" if g.large else "small", "joint": jk, "joint_size": "large" if g.joint.grid.large else "small",
                         "mixed": mixed, "mixed_by_piston": mixed and jk == "piston", "depth": depth, "at": where(model, fr, g)})
    count = collections.Counter(m["kind"] for m in mods)
    joints = collections.Counter(m["joint"] for m in mods if m["joint"])
    return {"modules": mods, "kinds": dict(count.most_common()), "joints": dict(joints.most_common()),
            "mixed": sum(1 for m in mods if m.get("mixed")), "max_depth": max([m["depth"] for m in mods], default=0),
            "docked": docked(model, fr)}
