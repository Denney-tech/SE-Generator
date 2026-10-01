"""Frame: which way the design faces, which way is up, and its mirror plane.

Forward, from the strongest signal present:
  main      the cockpit the builder set as the main cockpit (the game flies the grid from it)
  helm      the seats that fly it (cockpits whose definition enables ship control), each facing its
            Forward. Seats disagree on a bridge (consoles along its sides, the helm at its front), so of
            the ways they face, the one the main engines push wins ("helm and thrust") when they push it
            ENGINE_MARGIN times harder than the way most seats face; else the most seats
  thrust    the direction the thrusters push hardest square to up (a thruster's flame leaves its Front,
            so it pushes Backward): a ship's main engines push it forward; thrust along up only lifts
            (hover and VTOL thrusters on an atmospheric ship or a drone)
  remote    a remote control's Forward, when there's neither (its facing is arbitrary: a drone's remote
            control sits whichever way it fitted)
  long axis the longest bounding-box axis, when none exists (stations); its sign is then arbitrary
Up is settled first: the cockpits' Up, else the Up most of the blocks people use point (doors, beds, cryo, seats, catwalks,
stairs, furniture: a station built on its side has them all along one grid axis), else the grid's +Y (a
builder starts a grid upright). A remote control never sets up: on the game's drones it points every way.

Every grid has a frame of its own (frames()): in the game a player often can't tell which way they're
building on a grid, so front and up are the design's intent, not a fixed grid axis. A grid takes, in order:
  own       its own signals, as above, when it has a helm, or thrust and upright interior blocks (a docked
            ship, a separate ship in the same blueprint)
  joint     a grid on a joint (a turret, a rig, a pod on a rotor, hinge or piston): up is the joint's head's
            Up, away from what carries it; forward is the parent's forward carried through the two grids'
            poses, made square to that up
  main      a separate grid with nothing to go by: the main grid's frame, carried through the poses
The main grid's frame is analyse()'s; frames() adds every grid's, with the main grid's up and forward in the
first grid's frame (the viewer's scene axes): what the render stands the design on.

Mirror plane: for each grid axis, the plane (on a cell centre or a cell face) that maps the most
blocks onto a block of the same type (armour onto armour, a thruster onto a thruster). The score is
the share of occupied cells that land on such a cell; `occupancy` is the looser share that land on
any block. Hand-built designs score 0.85-0.98 across their left-right plane (the corpus survey).
"""
import collections

import numpy as np

from .model import DIRS, VEC2DIR

HELM_WEIGHT = {"Cockpit": 3.0, "RemoteControl": 1.0}
ENGINE_MARGIN = 1.5      # thrust picks among the seats' ways only when its push is this clear (not a balanced ship)
# blocks placed upright for a character: their Up is the design's up
UPRIGHT_TYPES = {"Door", "AirtightSlideDoor", "CryoChamber", "MedicalRoom", "Cockpit", "SurvivalKit", "Ladder2"}
UPRIGHT_FAMILIES = {"catwalks", "stairs and ramps", "furniture", "desks", "beds and cryo", "cockpits and seats",
                    "couches", "bathrooms", "kitchen", "command furniture", "inset storage", "entertainment"}


def _helms(g):
    out = []
    for b in g.blocks:
        if b.type not in HELM_WEIGHT or not b.d:
            continue
        if b.d.get("stats", {}).get("EnableShipControl", True) is False:
            continue
        out.append(b)
    return out


def forward_up(g):
    votes, ups, remote = collections.Counter(), collections.Counter(), collections.Counter()
    helms = _helms(g)
    main = [b for b in helms if getattr(b, "main", False) and b.type != "RemoteControl"]
    for b in helms:
        if b.type == "RemoteControl":                 # arbitrary facing: forward only as a last resort, never up
            remote[b.vec("Forward")] += 1
            continue
        w = HELM_WEIGHT[b.type]
        votes[b.vec("Forward")] += w
        ups[b.vec("Up")] += w
    push = collections.Counter()
    for b in g.blocks:
        if b.type == "Thrust" and b.d:
            push[b.vec("Backward")] += float(b.d.get("stats", {}).get("ForceMagnitude", 1))
    span = g.hi - g.lo + 1
    # up first: the cockpits', else the interior's, else the grid's +Y
    up_signal = "helm"
    if not ups:
        for b in g.blocks:
            if b.type in UPRIGHT_TYPES or b.lib.get("family") in UPRIGHT_FAMILIES:
                ups[b.vec("Up")] += 1
        up_signal = "interior" if ups else "grid"
    up = ups.most_common(1)[0][0] if ups else (0, 1, 0)

    def square(c):                                    # the directions of a vote square to up
        return collections.Counter({k: v for k, v in c.items() if np.dot(k, up) == 0})
    signal = "long axis"
    lift = push and np.dot(push.most_common(1)[0][0], up) != 0
    if main:
        fwd, up = main[0].vec("Forward"), main[0].vec("Up")
        signal = up_signal = "main cockpit"
    elif votes:
        fwd = votes.most_common(1)[0][0]
        signal = "helm" if push.get(fwd) != max(square(push).values() or [0]) else "helm and thrust"
        engines = square(push).most_common(1)[0][0] if square(push) else None
        if engines is not None and engines in votes and push[engines] >= ENGINE_MARGIN * push.get(fwd, 0.0):
            fwd = engines
            signal = "helm and thrust"
    elif square(push):
        # thrust along up lifts the craft (hover and VTOL thrusters on an atmospheric ship or a drone): the
        # main engines are the strongest push square to up
        fwd = square(push).most_common(1)[0][0]
        signal = "thrust" + (" (lift aside)" if lift else "") + (
            " and remote" if remote and remote.most_common(1)[0][0] == fwd else "")
    elif square(remote):
        fwd = square(remote).most_common(1)[0][0]
        signal = "remote" + (" (thrust only lifts)" if push else "")
    else:
        # the long axis square to up (a tower's long axis is up: forward is the longest of the other two)
        order = np.argsort(-span)
        k = next(int(i) for i in order if abs(up[int(i)]) == 0)
        fwd = tuple(-1 if i == k else 0 for i in range(3))
        if push:
            signal = "long axis (thrust only lifts)"
    if abs(np.dot(up, fwd)) > 0:           # a helm facing up (a lander's seat): take the grid's up, else any
        up = next(v for v in ((0, 1, 0), (0, 0, -1), (1, 0, 0)) if np.dot(v, fwd) == 0)
    total = sum(push.values())
    ahead = push.get(fwd, 0.0)
    return {"forward": VEC2DIR[fwd], "up": VEC2DIR[tuple(up)], "right": VEC2DIR[tuple(int(x) for x in np.cross(fwd, up))],
            "signal": signal, "up_signal": up_signal, "helms": len(helms),
            "thrust_n": {VEC2DIR[k]: round(v) for k, v in push.items()},
            "forward_thrust_share": round(ahead / total, 3) if total else None}


def mirror(g):
    """{axis: {plane (cell units), score, occupancy}} for each grid axis, and the best."""
    cells = np.array(list(g.occ))
    types = {c: b.type for c, b in g.occ.items()}
    out = {}
    for a, name in enumerate("xyz"):
        mid = (cells[:, a].min() + cells[:, a].max()) / 2.0
        best = None
        for p in np.arange(round(mid * 2) / 2 - 2, round(mid * 2) / 2 + 2.01, 0.5):
            same = anyb = 0
            for c, t in types.items():
                m = list(c)
                m[a] = int(round(2 * p - c[a]))
                o = types.get(tuple(m))
                if o is not None:
                    anyb += 1
                    same += o == t
            r = (round(same / len(types), 3), round(anyb / len(types), 3), float(p))
            if best is None or r > best:
                best = r
        out[name] = {"plane": best[2], "score": best[0], "occupancy": best[1]}
    axis = max(out, key=lambda k: out[k]["score"])
    return {"axes": out, "best": axis}


def analyse(model):
    g = model.main
    fu = forward_up(g)
    mi = mirror(g)
    # the left-right axis: the one that is neither forward nor up
    right = np.abs(DIRS[fu["right"]])
    lr = "xyz"[int(np.argmax(right))]
    return {**fu, "mirror": mi, "left_right_axis": lr, "left_right_symmetry": mi["axes"][lr]}


def _axis(v):
    """The grid axis nearest a vector (a direction carried between two grids' poses)."""
    v = np.asarray(v, float)
    k = int(np.argmax(np.abs(v)))
    out = [0, 0, 0]
    out[k] = 1 if v[k] > 0 else -1
    return tuple(out)


def _square(up, fwd, fallbacks):
    """fwd made square to up: itself when it is, else the first fallback that is."""
    for v in (fwd,) + tuple(fallbacks):
        if v is not None and np.dot(v, up) == 0:
            return tuple(v)
    return next(v for v in ((0, 0, -1), (1, 0, 0), (0, 1, 0)) if np.dot(v, up) == 0)


def _carry(v, src, dst):
    """A direction of grid src in grid dst's axes (both grids' rotations are against the first grid)."""
    return _axis(np.asarray(dst.R).T @ (np.asarray(src.R) @ np.array(v, float)))


def frames(model, main_frame=None):
    """{grid index: {forward, up, right, signal}} for every grid, and "scene": the main grid's up and forward in
    the first grid's frame (the viewer's)."""
    main = model.main
    mf = main_frame or forward_up(main)
    out = {main.index: {"forward": mf["forward"], "up": mf["up"], "right": mf["right"], "signal": "main: " + mf["signal"]}}

    def own(g):
        fu = forward_up(g)
        if fu["signal"].startswith(("helm", "main")) or (fu["signal"] == "thrust" and fu["up_signal"] != "grid"):
            return fu
        return None

    def put(g, fwd, up, signal):
        fwd = _square(up, fwd, ())
        out[g.index] = {"forward": VEC2DIR[fwd], "up": VEC2DIR[up], "right": VEC2DIR[tuple(int(x) for x in np.cross(fwd, up))],
                        "signal": signal}

    def frame_of(g):
        if g.index in out:
            return out[g.index]
        fu = own(g)
        if fu is not None:
            out[g.index] = {"forward": fu["forward"], "up": fu["up"], "right": fu["right"], "signal": "own: " + fu["signal"]}
            return out[g.index]
        if g.parent is not None:
            pf = frame_of(g.parent)
            head = model.by_eid.get(g.joint.top) if g.joint is not None and g.joint.top else None
            p_up = _carry(DIRS[pf["up"]], g.parent, g)
            up = head.vec("Up") if head is not None and head.grid is g else p_up
            fwd = _carry(DIRS[pf["forward"]], g.parent, g)
            put(g, _square(up, fwd, (p_up, _carry(DIRS[pf["right"]], g.parent, g))), up, "joint: %s" % (
                g.joint.type if g.joint is not None else "?"))
            return out[g.index]
        fwd, up = _carry(DIRS[mf["forward"]], main, g), _carry(DIRS[mf["up"]], main, g)
        put(g, fwd, up, "the main grid's")
        return out[g.index]

    for g in model.grids:
        frame_of(g)
    R0 = np.asarray(main.R)
    return {"grids": {i: out[i] for i in sorted(out)},
            "scene": {"up": [float(x) for x in R0 @ np.array(DIRS[mf["up"]], float)],
                      "forward": [float(x) for x in R0 @ np.array(DIRS[mf["forward"]], float)]}}
