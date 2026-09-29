"""Frame: which way the design faces, which way is up, and its mirror plane.

Forward, from the strongest signal present:
  helm      the seats that fly it (cockpits whose definition enables ship control), each facing its
            Forward; weighted by kind (a cockpit counts more than a remote control, whose facing is
            arbitrary)
  thrust    the direction the thrusters push hardest (a thruster's flame leaves its Front, so it
            pushes Backward): a ship's main engines push it forward
  long axis the longest bounding-box axis, when neither exists (stations); its sign is then arbitrary
Up: the helm's Up, else the Up most of the blocks people use point (doors, beds, cryo, seats, catwalks,
stairs, furniture: a station built on its side has them all along one grid axis), else the grid's +Y.

Mirror plane: for each grid axis, the plane (on a cell centre or a cell face) that maps the most
blocks onto a block of the same type (armour onto armour, a thruster onto a thruster). The score is
the share of occupied cells that land on such a cell; `occupancy` is the looser share that land on
any block. Hand-built designs score 0.85-0.98 across their left-right plane (the corpus survey).
"""
import collections

import numpy as np

from .model import DIRS, VEC2DIR

HELM_WEIGHT = {"Cockpit": 3.0, "RemoteControl": 1.0}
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
    votes, ups = collections.Counter(), collections.Counter()
    helms = _helms(g)
    for b in helms:
        w = HELM_WEIGHT[b.type]
        votes[b.vec("Forward")] += w
        ups[b.vec("Up")] += w
    push = collections.Counter()
    for b in g.blocks:
        if b.type == "Thrust" and b.d:
            push[b.vec("Backward")] += float(b.d.get("stats", {}).get("ForceMagnitude", 1))
    span = g.hi - g.lo + 1
    signal = "long axis"
    if votes:
        fwd = votes.most_common(1)[0][0]
        signal = "helm"
        if push and push.most_common(1)[0][0] == fwd:
            signal = "helm and thrust"
    elif push:
        fwd = push.most_common(1)[0][0]
        signal = "thrust"
    else:
        a = int(np.argmax(span))
        fwd = tuple(-1 if i == a else 0 for i in range(3))
    up_signal = "helm"
    if not ups:
        for b in g.blocks:
            if b.type in UPRIGHT_TYPES or b.lib.get("family") in UPRIGHT_FAMILIES:
                ups[b.vec("Up")] += 1
        up_signal = "interior" if ups else "grid"
    up = ups.most_common(1)[0][0] if ups else (0, 1, 0)
    if not votes and not push and np.dot(up, fwd) != 0:
        # the long axis is up (a tower): forward is then the longest of the other two
        order = np.argsort(-span)
        a = next(int(i) for i in order if abs(up[int(i)]) == 0)
        fwd = tuple(-1 if i == a else 0 for i in range(3))
    if abs(np.dot(up, fwd)) > 0:           # a helm facing up (a lander's seat): take the grid's up, else any
        up = next(v for v in ((0, 1, 0), (0, 0, -1), (1, 0, 0)) if np.dot(v, fwd) == 0)
    total = sum(push.values())
    main = push.get(fwd, 0.0)
    return {"forward": VEC2DIR[fwd], "up": VEC2DIR[tuple(up)], "right": VEC2DIR[tuple(int(x) for x in np.cross(fwd, up))],
            "signal": signal, "up_signal": up_signal, "helms": len(helms),
            "thrust_n": {VEC2DIR[k]: round(v) for k, v in push.items()},
            "forward_thrust_share": round(main / total, 3) if total else None}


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
