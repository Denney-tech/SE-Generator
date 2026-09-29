"""Roles: the design's class, its role mix and its nearest sub-class, from its blocks.

Class: a static main grid is a station (a base when it has landing gear or wheels to stand on, or
drills, as planet bases do; the two differ mostly by where they stand, which a blueprint doesn't
record); a design with wheels on suspension and less thrust than wheels is a rover; anything with
thrust is a ship.

Role mix: each role's tell-tale blocks (data/roles.json "tells") scored over every grid. A tell names
a block type ("Drill"), a type/subtype prefix ("Cockpit/PassengerSeat"), or a group of the block
library: a family ("turrets", "heavy armour"), a theme ("domestic"), a palette purpose ("weapon",
"cargo", "hydrogen storage") or a zone ("lab", "farm"). A tell counts with diminishing returns
(1 - e^(-n/2): the first two blocks say the most), times its weight; a role scoring under 1 is left
out; the mix is the scores normalised to 1. Before scoring, a tell's count loses the class baseline
(roles.json "_baseline": the cargo, antenna, medical room, cryo pods ... any crewed design carries,
a + b per 1000 blocks), so basic kit doesn't read as a role.

Sub-class: the class's sub-class whose block range holds the design's block count and whose role
emphasis is closest to the mix (cosine); crew = cryo chambers, beds and seats that fly it.
"""
import json
import math
import os

from .. import paths

ALIASES = {
    "turrets": lambda b: b.lib.get("family") in ("turrets", "interior turrets"),
    "weapons": lambda b: b.lib.get("family") in ("fixed guns", "launchers"),       # forward guns; turrets are their own tell
    "heavy armour": lambda b: b.lib.get("family") == "heavy armour",
    "cargo": lambda b: b.type == "CargoContainer",
    "hydrogen tanks": lambda b: "hydrogen storage" in b.lib.get("purposes", []),
    "AI": lambda b: b.lib.get("family") == "AI automation",
    "lab": lambda b: "lab" in b.lib.get("zones", []) or b.lib.get("family") == "laboratory decor",
    "farm": lambda b: b.lib.get("family") in ("farms", "planters", "irrigation"),
    "domestic": lambda b: "domestic" in b.lib.get("themes", []) and b.lib.get("family") not in ("light armour", "heavy armour"),
}


def load_roles():
    return json.load(open(os.path.join(paths.DATA, "roles.json"), encoding="utf-8"))


def load_classes():
    return json.load(open(os.path.join(paths.DATA, "classes.json"), encoding="utf-8"))


def tell_match(tell, b):
    if tell in ALIASES:
        return ALIASES[tell](b)
    if "/" in tell:
        return b.key.startswith(tell)
    return b.type == tell


def design_class(model):
    g = model.main
    blocks = list(model.blocks())
    thrust = sum(float(b.d.get("stats", {}).get("ForceMagnitude", 0)) for b in blocks if b.type == "Thrust" and b.d)
    wheels = sum(1 for b in blocks if b.type == "MotorSuspension")
    stand = sum(1 for b in blocks if b.type in ("LandingGear", "Drill"))
    if g.static:
        return "base" if (wheels or stand) and not thrust else "station"
    if wheels >= 3 and thrust < 2e6 * wheels:
        return "rover"
    if thrust:
        return "ship"
    return "station"


def mix(model, roles):
    blocks = list(model.blocks())
    base = roles.get("_baseline", {})
    scores, evidence = {}, {}
    for r, spec in roles.items():
        if r.startswith("_"):
            continue
        s, ev = 0.0, {}
        for tell, w in spec["tells"].items():
            n = sum(1 for b in blocks if tell_match(tell, b))
            a, per_k = base.get(tell, (0, 0))
            extra = n - (a + per_k * len(blocks) / 1000.0)
            if extra > 0:
                s += w * (1 - math.exp(-extra / 2.0))
            if n:
                ev[tell] = n
        if s >= 1:
            scores[r], evidence[r] = s, ev
    total = sum(scores.values())
    m = {r: round(s / total, 3) for r, s in sorted(scores.items(), key=lambda kv: -kv[1])} if total else {}
    return m, evidence


def crew(model):
    n = 0
    for b in model.blocks():
        if b.type == "CryoChamber" or "Bed" in b.subtype:
            n += 1
        elif b.type == "Cockpit" and b.d and b.d.get("stats", {}).get("EnableShipControl", True) and "Bed" not in b.subtype:
            n += 1
    return n


def sub_class(cls, n_blocks, m, classes):
    best = None
    for name, sc in classes[cls]["sub_classes"].items():
        lo, hi = sc["blocks"]
        size_fit = 1.0 if lo <= n_blocks <= hi else math.exp(-abs(math.log(n_blocks / (lo if n_blocks < lo else hi))))
        emph = sc.get("emphasis") or {}
        keys = set(emph) | set(m)
        dot = sum(emph.get(k, 0) * m.get(k, 0) for k in keys)
        na = math.sqrt(sum(v * v for v in emph.values())) or 1
        nb = math.sqrt(sum(v * v for v in m.values())) or 1
        role_fit = dot / (na * nb) if emph else 0.3
        score = size_fit * (0.4 + 0.6 * role_fit)
        if best is None or score > best[1]:
            best = (name, score, size_fit, role_fit)
    return {"name": best[0], "score": round(best[1], 3), "size_fit": round(best[2], 3), "role_fit": round(best[3], 3)}


def analyse(model):
    roles, classes = load_roles(), load_classes()
    cls = design_class(model)
    m, ev = mix(model, roles)
    n = sum(1 for _ in model.blocks())
    return {"class": cls, "grid": "large" if model.main.large else "small", "blocks": n, "crew": crew(model),
            "roles": m, "evidence": ev, "sub_class": sub_class(cls, n, m, classes)}
