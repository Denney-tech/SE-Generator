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
"""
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


def analyse(model, fr):
    mods = []
    for g in model.grids:
        if g is model.main:
            continue
        depth, p = 0, g
        while p.parent is not None:
            depth, p = depth + 1, p.parent
        if g.joint is not None:
            jk = joint_kind(g.joint)
            mixed = g.joint.grid.large != g.large
            mods.append({"grid": g.name, "kind": kind(g), "blocks": len(g.blocks),
                         "size": "large" if g.large else "small", "joint": jk, "joint_size": "large" if g.joint.grid.large else "small",
                         "mixed": mixed, "mixed_by_piston": mixed and jk == "piston", "depth": depth, "at": where(model, fr, g)})
        elif p is not model.main:
            mods.append({"grid": g.name, "kind": "docked or loose", "blocks": len(g.blocks),
                         "size": "large" if g.large else "small", "joint": None, "depth": 0, "at": None})
    count = collections.Counter(m["kind"] for m in mods)
    joints = collections.Counter(m["joint"] for m in mods if m["joint"])
    return {"modules": mods, "kinds": dict(count.most_common()), "joints": dict(joints.most_common()),
            "mixed": sum(1 for m in mods if m.get("mixed")), "max_depth": max([m["depth"] for m in mods], default=0)}
