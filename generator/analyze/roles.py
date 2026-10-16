"""Roles: the design's class, its role mix and its nearest sub-class, from its blocks.

Class: a static main grid is a station (a base when it has landing gear or wheels to stand on, or
drills, as planet bases do; the two differ mostly by where they stand, which a blueprint doesn't
record), unless it has the thrust to lift itself (a ship saved static); a design with wheels on suspension and less thrust than wheels is a rover; anything with
thrust is a ship.

Role mix: each role's tell-tale blocks (data/roles.json "tells") scored over every grid. A tell names
a block type ("Drill"), a type/subtype prefix ("Cockpit/PassengerSeat"), or a group of the block
library: a family ("turrets", "heavy armour"), a theme ("domestic"), a palette purpose ("weapon",
"cargo", "hydrogen storage") or a zone ("lab", "farm"). A tell counts with diminishing returns
(1 - e^(-n/k), k = 2 for a design up to roles.json _scoring.saturate_per_blocks, growing with the square
root of its size beyond: a big design needs more of a tell before it counts; or, with _scoring.relative,
at the count per 1000 blocks that designs really using the tell have, roles.json _strong, fitted by
calibrate.py), times its weight; a role scoring under 1 is left out; the mix is the scores normalised to 1. Before scoring, a tell's count loses the class baseline
(roles.json "_baseline": the cargo, antenna, medical room, cryo pods ... any crewed design carries,
a + b per 1000 blocks), so basic kit doesn't read as a role.

Sub-class: the class's sub-class that best combines size fit (1 inside its block range, falling off
outside) and role fit (the cosine of its role emphasis and the mix), weighted by classes.json
_scoring.sub_class_size_weight; crew = cryo chambers, beds and seats that fly it.
"""
import collections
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
    "farm": lambda b: b.lib.get("family") in ("farms", "irrigation"),          # planters are decor, not farms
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


def main_tree(model):
    """The main grid and every grid its joints carry: the design itself, without docked craft."""
    out, todo = [], [model.main]
    while todo:
        g = todo.pop()
        out.append(g)
        todo += g.children
    return [b for g in out for b in g.blocks]


WHEEL_HEADS = {"MotorStator": "rotor", "MotorAdvancedStator": "rotor", "ExtendedPistonBase": "piston",
               "PistonBase": "piston", "MotorSuspension": "suspension"}
LOW = 1.5                   # m: a wheel's bottom this near the grid's lowest point stands on the ground
CARRY_T = 250.0             # t a suspension carries at most in a rover (the corpus's rovers: 5 to 150; landing gear: 290 up)


def wheel_signals(model):
    """How a design's wheels are mounted and whether they hold it up (the owner, 2026-10-16: some ships with wheels
    are rovers with thrusters to assist; wheels without suspension are bumpers, feet, or rotor-, piston- or
    hinge-suspended wheels). In the main grid's frame, the wheels' up the way most suspensions travel:
      mounts      wheel blocks by what carries them: suspension, rotor (a hinge is an advanced stator too: by its axis,
                  across the wheels' up a driven wheel, else a leg), piston, fixed (on a grid of its own: a bumper or
                  a skid)
      lift        upward thrust (along the wheels' up, the better of in air and in space) over the weight at 1 g
      t_per       tonnes per suspension
      low         the share of suspension wheels standing at the bottom (within LOW of the lowest block)"""
    import numpy as np
    grids, todo = [], [model.main]
    while todo:
        g = todo.pop()
        grids.append(g)
        todo += g.children
    R0, p0 = np.asarray(model.main.R, float), np.asarray(model.main.pos, float)
    frame = {id(g): (R0.T @ np.asarray(g.R, float), np.asarray(g.pos, float)) for g in grids}

    def at(b, g):
        Rg, pg = frame[id(g)]
        return R0.T @ (np.asarray(g.R, float) @ (np.asarray(b.centre, float) * g.size) + pg - p0)
    susp = [(b, g) for g in grids for b in g.blocks if b.type == "MotorSuspension"]
    ways = collections.Counter(tuple(abs(int(v)) for v in np.rint(frame[id(g)][0] @ np.array(b.vec("Forward"), float)))
                               for b, g in susp)
    up = np.array(ways.most_common(1)[0][0], float) if ways else None
    if up is not None:
        # a suspension mounts either way round (its wheel on its Forward side or behind it: the Scavenger's set
        # height +1.3): up is the travel axis from the wheels toward the centre of mass
        allb = [(b, g) for g in grids for b in g.blocks]
        ms = np.array([float((b.d or {}).get("mass") or 0) for b, g in allb])
        com = (ms[:, None] * np.array([at(b, g) for b, g in allb])).sum(0) / max(ms.sum(), 1e-9)
        wheels_at = [at(b, g) for g in grids for b in g.blocks if b.type == "Wheel"
                     and getattr(g, "joint", None) is not None and g.joint.type == "MotorSuspension"]
        if wheels_at and float(np.dot(com - np.mean(wheels_at, 0), up)) < 0:
            up = -up
    mounts = collections.Counter()
    tyres = []
    for g in grids:
        for b in g.blocks:
            if b.type != "Wheel":
                continue
            j = getattr(g, "joint", None)
            kind = WHEEL_HEADS.get(j.type, "fixed") if j is not None else "fixed"
            if kind == "rotor" and up is not None:
                axis = frame[id(j.grid)][0] @ np.array(j.vec("Up"), float) if getattr(j, "grid", None) is not None else None
                if axis is not None and abs(float(np.dot(axis, up))) > 0.7:
                    kind = "leg"                          # turning about the up: not a driven wheel
            mounts[kind] += 1
            tyres.append((b, g, kind))
    blocks = [b for g in grids for b in g.blocks]
    mass = sum(float((b.d or {}).get("mass") or 0) for b in blocks)
    out = {"mounts": dict(mounts), "lift": None, "t_per": None, "low": None}
    if up is None or not mass:
        return out
    best = 0.0
    for key in ("EffectivenessAtMinInfluence", "EffectivenessAtMaxInfluence"):
        t = 0.0
        for g in grids:
            for b in g.blocks:
                if b.type != "Thrust" or not b.d:
                    continue
                if float(np.dot(-(frame[id(g)][0] @ np.array(b.vec("Forward"), float)), up)) > 0.9:
                    st = b.d.get("stats") or {}
                    t += float(st.get("ForceMagnitude") or 0) * float(st.get(key, 1) or 0)
        best = max(best, t)
    heights = [float(np.dot(at(b, g), up)) for g in grids for b in g.blocks]
    floor = min(heights) if heights else 0.0
    on = [(b, g) for b, g, k in tyres if k == "suspension"]
    out.update({"lift": round(best / (mass * 9.81), 3), "t_per": round(mass / 1000.0 / max(1, len(susp)), 1),
                "low": round(sum(1 for b, g in on if float(np.dot(at(b, g), up)) - floor <= LOW + float(b.d["size"][0]) * g.size / 2
                                 if b.d) / len(on), 2) if on else 0.0})
    return out


def class_signals(model, blocks=None, static=None):
    """What the class is decided from (stored so a calibration can re-decide it): the main grid and what
    its joints carry, so a station's docked ships don't make it a ship (or the blocks given: a craft's)."""
    wheels = None
    if blocks is None:
        blocks, static = main_tree(model), model.main.static
        wheels = wheel_signals(model)
    return {"static": bool(static), "wheel": wheels,
            "thrust_n": round(sum(float(b.d.get("stats", {}).get("ForceMagnitude", 0)) for b in blocks if b.type == "Thrust" and b.d)),
            "wheels": sum(1 for b in blocks if b.type == "MotorSuspension"),
            "stand": sum(1 for b in blocks if b.type in ("LandingGear", "Drill")),
            "gyros": sum(1 for b in blocks if b.type == "Gyro"),
            "mass_t": round(sum(float((b.d or {}).get("mass") or 0) for b in blocks) / 1000.0, 1)}


def design_class(model):
    return class_from(class_signals(model))


FLIES = 8.0                 # m/s² of thrust on its own mass: a static grid above this is a ship


def class_from(sig):
    """The class from its signals. A static grid with the thrust to fly (over FLIES m/s² on its own mass)
    is a ship parked static, as blueprints are often saved (requiring gyros as well scored worse against
    the labels: wrecked ships have none); stations carry station-keeping thrust (the
    corpus: 0.05 to 4.7 m/s²), a parked cruiser 28."""
    thrust, wheels, stand = sig["thrust_n"], sig["wheels"], sig["stand"]
    flies = thrust > FLIES * max(sig.get("mass_t", 0), 0.001) * 1000
    if sig["static"] and flies:
        return "ship"
    if sig["static"]:
        return "base" if (wheels or stand) and not thrust else "station"
    w = sig.get("wheel") or {}
    if w.get("lift") is not None and wheels >= 3:
        # its wheels hold it up (at the bottom, a rover's load each) and its thrust doesn't fly it, or is a rover's
        # (assist: aft thrust up hills, down thrust to hold it to the ground: the owner, 2026-10-16)
        holds = (w.get("low") or 0) >= 0.5 and (w.get("t_per") or 1e9) <= CARRY_T
        if holds and (w["lift"] < 1.0 or thrust < 2e6 * wheels):
            return "rover"
        if not holds:
            return "ship" if thrust else "station"
    if wheels >= 3 and thrust < 2e6 * wheels:
        return "rover"
    if (w.get("mounts") or {}).get("rotor", 0) >= 3 and not thrust:
        return "rover"                                    # rotor-driven wheels, no thrust: a rotor rover
    if thrust:
        return "ship"
    return "station"


def tell_counts(model, roles, blocks=None):
    """How many blocks answer each tell of every role (and the baseline's), over every grid (or the blocks
    given: a docked craft's)."""
    blocks = list(model.blocks()) if blocks is None else blocks
    tells = {t for k, spec in roles.items() if not k.startswith("_") for t in spec["tells"]}
    return {t: sum(1 for b in blocks if tell_match(t, b)) for t in sorted(tells)}


def mix_from_counts(counts, n_blocks, roles):
    """The role mix from tell counts (so a calibration can re-score stored counts without re-reading)."""
    base = roles.get("_baseline", {})
    per = roles.get("_scoring", {}).get("saturate_per_blocks")
    strong = roles.get("_strong") if roles.get("_scoring", {}).get("relative") else None
    k0 = 2.0 * max(1.0, math.sqrt(n_blocks / per)) if per else 2.0
    scores, evidence = {}, {}
    for r, spec in roles.items():
        if r.startswith("_"):
            continue
        s, ev = 0.0, {}
        for tell, w in spec["tells"].items():
            n = counts.get(tell, 0)
            a, per_k = base.get(tell, (0, 0))[:2]
            extra = n - (a + per_k * n_blocks / 1000.0)
            if extra > 0:
                # relative: a tell saturates at the count a design that really uses it has at this size
                k = max(k0, strong[tell] * n_blocks / 1000.0) if strong and tell in strong else k0
                s += w * (1 - math.exp(-extra / k))
            if n:
                ev[tell] = n
        if s >= 1:
            scores[r], evidence[r] = s, ev
    total = sum(scores.values())
    m = {r: round(s / total, 3) for r, s in sorted(scores.items(), key=lambda kv: -kv[1])} if total else {}
    return m, evidence


def mix(model, roles):
    counts = tell_counts(model, roles)
    return mix_from_counts(counts, sum(1 for _ in model.blocks()), roles)


def crew(model):
    n = 0
    for b in model.blocks():
        if b.type == "CryoChamber" or "Bed" in b.subtype:
            n += 1
        elif b.type == "Cockpit" and b.d and b.d.get("stats", {}).get("EnableShipControl", True) and "Bed" not in b.subtype:
            n += 1
    return n


_SCREENED = None
# poses a character takes standing at a block (the helm consoles, the console modules): screens there aren't a seat
STANDING = {"HelmCockpitPose", "HelmCockpitPoseSmall", "ConsoleModulePose"}


def screened():
    """Seat subtypes whose definition has screens (ScreenAreas: a console's LCDs), read once from the game's data."""
    global _SCREENED
    if _SCREENED is None:
        import glob
        import os
        import re
        from .. import paths
        _SCREENED = set()
        for root in (paths.GAME_DATA, paths.GAME_CONTENT):
            files = glob.glob(os.path.join(root, "CubeBlocks", "*.sbc"))
            if not files:
                continue
            for f in files:
                text = open(f, encoding="utf-8", errors="ignore").read()
                for d in re.findall(r"<Definition[ >].*?</Definition>", text, re.S):
                    if "<ScreenAreas>" not in d:
                        continue
                    m = re.search(r"<TypeId>(\w+)</TypeId>\s*<SubtypeId>([^<]*)</SubtypeId>", d)
                    if m and m.group(1) == "Cockpit":
                        _SCREENED.add(m.group(2))
            break
    return _SCREENED


def crew_range(model):
    """The crew a design houses, as a likely range, and its passenger seats (the owner sets the real numbers: knobs,
    plan "crew complement"). Counted on the design and what its joints carry, never docked craft.
      cryo pods         the minimum: each crew member needs one to log out safely in multiplayer (it keeps their health,
                        oxygen and hunger while they're away; the owner)
      beds              with pods, the maximum is beds and pods together (one place each); beds alone: one each
      neither           low: 1 with a seat that flies it (0 for an unmanned station); high: the work stations
    Work stations: where a crew member works: the seats and helms that fly it, desks with chairs (the captain's desk),
    and other seats with screens. Screens and a seat are cross-checked: a seat is a Cockpit block a character sits
    in (its pose isn't a STANDING one), and screens are its definition's ScreenAreas; an LCD block has no seat, and
    a console module's screens are used standing. Every other seat (passenger seats and benches, couches) is a
    passenger's; passengers aren't crew. A toilet isn't a seat.
    {low, high, beds, cryo, helms, stations, passengers, basis}."""
    from .modules import subtree
    screens = screened()
    beds = cryo = helms = stations = passengers = 0
    for g in subtree(model.main):
        for b in g.blocks:
            fam = b.lib.get("family")
            if b.type == "CryoChamber":
                if "Bed" in b.subtype:
                    beds += 1
                else:
                    cryo += 1
            elif b.type == "Cockpit" and fam != "bathrooms":
                st = (b.d or {}).get("stats", {})
                helm = bool(b.d) and st.get("EnableShipControl", True) is not False
                seated = st.get("CharacterAnimation") not in STANDING
                if helm or fam == "desks" or (seated and b.subtype in screens):
                    stations += 1
                    helms += helm
                else:
                    passengers += 1
    if cryo:
        low, high = max(cryo, 1 if helms else 0), beds + cryo
        basis = "the cryo pods (one each, to log out safely), up to beds and pods together"
    elif beds:
        low = high = beds
        basis = "the beds, one each"
    else:
        low, high = (1 if helms or stations else 0), stations
        basis = "no beds or cryo pods: a pilot, up to every work station"
    return {"low": low, "high": high, "beds": beds, "cryo": cryo, "helms": helms, "stations": stations,
            "passengers": passengers, "basis": basis}


def sub_class(cls, n_blocks, m, classes, size_weight=None):
    """score = w * size fit + (1 - w) * role fit; w from classes.json _scoring (fitted by calibrate.py)."""
    return sub_class_scores(cls, n_blocks, m, classes, size_weight)[0]


def sub_class_scores(cls, n_blocks, m, classes, size_weight=None):
    """Every sub-class of the class scored as sub_class() scores them, the best first."""
    w = size_weight if size_weight is not None else classes.get("_scoring", {}).get("sub_class_size_weight", 0.4)
    rows = []
    for name, sc in classes[cls]["sub_classes"].items():
        lo, hi = sc["blocks"]
        # 1 at the range's (log) centre, 0.5 at its ends, falling off outside: overlapping ranges prefer the
        # one the size sits in the middle of
        half = max(math.log(hi / lo) / 2, 1e-6)
        off = abs(math.log(n_blocks) - (math.log(lo) + half))
        size_fit = 1 - 0.5 * off / half if off <= half else 0.5 * math.exp(-(off - half))
        emph = sc.get("emphasis") or {}
        keys = set(emph) | set(m)
        dot = sum(emph.get(k, 0) * m.get(k, 0) for k in keys)
        na = math.sqrt(sum(v * v for v in emph.values())) or 1
        nb = math.sqrt(sum(v * v for v in m.values())) or 1
        role_fit = dot / (na * nb) if emph else 0.3
        score = w * size_fit + (1 - w) * role_fit
        rows.append((score, {"name": name, "score": round(score, 3), "size_fit": round(size_fit, 3),
                             "role_fit": round(role_fit, 3)}))
    rows.sort(key=lambda r: -r[0])                         # stable: a tie keeps the data's order, as before
    return [r for _, r in rows]


def analyse(model):
    roles, classes = load_roles(), load_classes()
    cls = design_class(model)
    counts = tell_counts(model, roles)
    n = sum(1 for _ in model.blocks())
    m, ev = mix_from_counts(counts, n, roles)
    return {"class": cls, "grid": "large" if model.main.large else "small", "blocks": n, "crew": crew(model),
            "crew_range": crew_range(model),
            "roles": m, "evidence": ev, "tell_counts": counts, "class_signals": class_signals(model),
            "sub_class": sub_class(cls, n, m, classes)}
