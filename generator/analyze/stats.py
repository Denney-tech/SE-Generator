"""Ship statistics: mass, thrust, acceleration under load, the gravity it can hold against, turning, power, combat.
What a design can do, from the game's block definitions; the analysis's Stats tab draws it, and class and
sub-class work can read it (the owner, 2026-10-08).

Every number is the design's own grid tree (the main grid and what its joints carry; docked craft aside), from the
game's definitions:
  mass        dry: the blocks' masses. Cargo: inventory volume (cargo containers' inventory components, every
              other block's InventoryMaxVolume) times LOAD_DENSITY (iron ore, the densest common load: 1 kg in
              0.37 L), in the load cases LOADS: 10 % full at the game's 1x inventory size, and full at 1x, 3x and 10x
  thrust      by direction of the design's frame and by type; effective in space (each thruster's effectiveness at
              no planetary influence: ion 1, hydrogen 1, atmospheric 0) and on a planet with air (at full influence:
              ion 0.2, hydrogen 1, atmospheric 1)
  accel       thrust over mass, per direction, per load case, in space and in air
  gravity     the strongest gravity (in g) the upward thrust holds against: on a planet with air, and on an airless
              one (a moon), per load case. Over 1: it can hover there and climb away; under 1: it can't take off
  diagonal    the most thrust three directions give together (one of forward/back, one of up/down, one of
              left/right), and its acceleration empty and full at 1x
  turning     the gyros' torque (their ForceMagnitude) over the moment of inertia about each axis through the centre
              of mass: angular acceleration, and the time for a 90 degree turn from rest (accelerating half way,
              braking the rest). An estimate: the game also caps a grid's turning speed, which isn't applied here
  power       output in MW: sustained (reactors, hydrogen engines, solar, wind) and with batteries; batteries'
              storage in MWh. Draw: idle (each block's idle or standby input), and the most: every system at once
              with the thrusters of the hungriest direction at full burn (hydrogen thrusters burn fuel, not power)
  combat      turrets, fixed weapons, launchers, interior turrets, decoys and flare launchers, counted by kind,
              with the turrets' longest range and the ammunition room
"""
import collections
import math

import numpy as np

from .model import DIRS
from .shell import ship_axes, ship_dir

LOAD_DENSITY = 1 / 0.37 * 1000     # kg a m3: iron ore (1 kg in 0.37 L)
LOADS = [("empty", 0.0, 1), ("10 % at 1x", 0.1, 1), ("full at 1x", 1.0, 1), ("full at 3x", 1.0, 3), ("full at 10x", 1.0, 10)]
G = 9.81
DIRS6 = ("forward", "back", "up", "down", "left", "right")
COMBAT = {"turrets": "turrets", "fixed guns": "fixed weapons", "launchers": "launchers", "interior turrets": "interior turrets",
          "decoys": "decoys"}


def _tree(model):
    from .modules import subtree
    return subtree(model.main)


def analyse(model, fr):
    from ..stages.systems import inventory_volumes
    g = model.main
    f, u, r = ship_axes(fr)
    R0, p0 = np.asarray(g.R, float), np.asarray(g.pos, float)
    inv = inventory_volumes()
    blocks, unknown = [], 0
    for sg in _tree(model):
        Rs, ps = np.asarray(sg.R, float), np.asarray(sg.pos, float)
        for b in sg.blocks:
            d = b.d or {}
            if not d:
                unknown += 1
            centre = R0.T @ (Rs @ (np.asarray(b.centre, float) * sg.size) + ps - p0)    # metres, the main grid's frame
            blocks.append((b, sg, d, d.get("stats") or {}, centre, Rs))
    mass = sum(float(d.get("mass") or 0) for _, _, d, _, _, _ in blocks)
    vol = 0.0
    for b, _, d, st, _, _ in blocks:
        if b.type == "CargoContainer":
            vol += inv.get(b.subtype, 0.0) or float(st.get("InventoryMaxVolume") or 0)
        else:
            vol += float(st.get("InventoryMaxVolume") or 0)
    loads = [{"case": n, "fill": fill, "multiplier": k, "mass": mass + vol * k * fill * LOAD_DENSITY} for n, fill, k in LOADS]

    # thrust by direction and type, in space and in air
    thrust = {d: collections.Counter() for d in DIRS6}
    space, air = collections.Counter(), collections.Counter()
    for b, sg, d, st, _, Rs in blocks:
        if b.type != "Thrust":
            continue
        push = -(R0.T @ Rs @ np.array(b.vec("Forward"), float))          # the flame leaves the Front: it pushes back
        dn = ship_dir(np.rint(push).astype(int), f, u, r)
        if dn == "?":
            continue
        fm = float(st.get("ForceMagnitude", 0))
        kind = str(st.get("ThrusterType", "Ion")).lower()
        thrust[dn][kind] += fm
        space[dn] += fm * float(st.get("EffectivenessAtMinInfluence", 1))
        air[dn] += fm * float(st.get("EffectivenessAtMaxInfluence", 1))
    accel = [{"case": ld["case"], "space": {d: space[d] / ld["mass"] for d in DIRS6},
              "air": {d: air[d] / ld["mass"] for d in DIRS6}} for ld in loads] if mass else []
    gravity = [{"case": ld["case"], "air": air["up"] / (ld["mass"] * G), "airless": space["up"] / (ld["mass"] * G)}
               for ld in loads] if mass else []
    best, combo = 0.0, None
    for a in ("forward", "back"):
        for b_ in ("up", "down"):
            for c in ("left", "right"):
                t = math.sqrt(space[a] ** 2 + space[b_] ** 2 + space[c] ** 2)
                if t > best:
                    best, combo = t, (a, b_, c)
    diagonal = {"directions": list(combo) if combo else [], "thrust": best,
                "accel_empty": best / loads[0]["mass"] if mass else 0, "accel_full": best / loads[2]["mass"] if mass else 0}

    # turning: gyro torque over the moment of inertia through the centre of mass
    torque = sum(float(st.get("ForceMagnitude", 0)) for b, _, _, st, _, _ in blocks if b.type == "Gyro")
    gyros = sum(1 for b, *_ in blocks if b.type == "Gyro")
    ms = np.array([float(d.get("mass") or 0) for _, _, d, _, _, _ in blocks])
    ps_ = np.array([c for *_, c, _ in blocks]) if blocks else np.zeros((0, 3))
    turning = {}
    if mass and gyros:
        com = (ms[:, None] * ps_).sum(0) / ms.sum()
        rel = ps_ - com
        for name, axis in (("pitch", r), ("yaw", u), ("roll", f)):
            a = np.asarray(axis, float)
            perp = rel - np.outer(rel @ a, a)
            inertia = float((ms * (perp ** 2).sum(1)).sum())
            alpha = torque / inertia if inertia else 0.0
            turning[name] = {"inertia": inertia, "deg_s2": math.degrees(alpha),
                             "turn90_s": 2 * math.sqrt((math.pi / 2) / alpha) if alpha else None}

    # power
    out_kinds, draw_idle, draw_max = collections.Counter(), collections.Counter(), collections.Counter()
    storage = battery_out = 0.0
    thrust_draw = collections.Counter()
    for b, _, d, st, _, _ in blocks:
        t = b.type
        if t in ("Reactor", "HydrogenEngine", "SolarPanel", "WindTurbine"):
            out_kinds[{"Reactor": "reactors", "HydrogenEngine": "hydrogen engines", "SolarPanel": "solar",
                       "WindTurbine": "wind"}[t]] += float(st.get("MaxPowerOutput", 0))
            continue
        if t == "BatteryBlock":
            storage += float(st.get("MaxStoredPower", 0))
            battery_out += float(st.get("MaxPowerOutput", 0))
            continue
        fam = b.lib.get("family") or "other"
        group = ("thrusters" if t == "Thrust" else "gyros" if t == "Gyro" else "weapons" if fam in COMBAT
                 else "production" if fam == "production" else "life support" if fam in ("air", "gas", "medical", "farms")
                 else "other")
        idle = float(st.get("RequiredIdlePowerInput") or st.get("StandbyPowerConsumption") or st.get("MinPowerConsumption") or 0)
        if t == "Thrust":
            if str(st.get("ThrusterType", "")).lower() == "hydrogen":
                continue                                   # burns hydrogen, not power
            push = -(R0.T @ np.array(b.vec("Forward"), float))
            dn = ship_dir(np.rint(push).astype(int), f, u, r)
            thrust_draw[dn] += float(st.get("MaxPowerConsumption", 0))
            draw_idle["thrusters"] += idle
            continue
        mx = float(st.get("MaxPowerConsumption") or st.get("OperationalPowerConsumption") or st.get("RequiredPowerInput") or 0)
        draw_idle[group] += idle
        draw_max[group] += max(mx, idle)
    worst = max(thrust_draw.items(), key=lambda kv: kv[1]) if thrust_draw else (None, 0.0)
    draw_max["thrusters (%s at full burn)" % worst[0] if worst[0] else "thrusters"] += worst[1]
    sustained = sum(out_kinds.values())
    power = {"sources": dict(out_kinds), "sustained": sustained, "with_batteries": sustained + battery_out,
             "storage_mwh": storage, "idle": dict(draw_idle), "idle_total": sum(draw_idle.values()),
             "max": dict(draw_max), "max_total": sum(draw_max.values()),
             "thrust_draw": {d: thrust_draw[d] for d in DIRS6}}

    # combat
    kinds, ranges, ammo = collections.Counter(), [], 0.0
    for b, _, d, st, _, _ in blocks:
        fam = b.lib.get("family")
        what = COMBAT.get(fam)
        if "Flare" in b.subtype:
            what = "flare launchers"
        if not what:
            continue
        kinds[what] += 1
        if st.get("MaxRangeMeters"):
            ranges.append(float(st["MaxRangeMeters"]))
        ammo += float(st.get("InventoryMaxVolume") or 0)
    combat = {"counts": dict(kinds.most_common()), "longest_range_m": max(ranges) if ranges else None,
              "ammo_m3": ammo, "by_type": dict(collections.Counter(
                  b.key for b, *_ in blocks if COMBAT.get(b.lib.get("family")) or "Flare" in b.subtype).most_common(12))}
    return {"mass": mass, "inventory_m3": vol, "load_density": LOAD_DENSITY, "loads": loads, "unknown_blocks": unknown,
            "thrust": {d: dict(thrust[d]) for d in DIRS6}, "thrust_space": dict(space), "thrust_air": dict(air),
            "accel": accel, "gravity": gravity, "diagonal": diagonal,
            "turning": {"gyros": gyros, "torque": torque, "axes": turning}, "power": power, "combat": combat}


def text(s):
    """The analysis text's lines for the statistics."""
    if not s:
        return []
    L = ["  stats: %.0f t dry, %.0f m3 of inventory; %.0f t full at 1x (iron ore)" % (
        s["mass"] / 1000, s["inventory_m3"], s["loads"][2]["mass"] / 1000)]
    if s["accel"]:
        a0, a1 = s["accel"][0]["space"], s["accel"][2]["space"]
        L.append("    accel in space (m/s2, empty / full at 1x): " + ", ".join(
            "%s %.1f/%.1f" % (d, a0[d], a1[d]) for d in DIRS6))
        g0, g1 = s["gravity"][0], s["gravity"][2]
        L.append("    holds against gravity (g, empty / full at 1x): with air %.2f/%.2f, airless %.2f/%.2f" % (
            g0["air"], g1["air"], g0["airless"], g1["airless"]))
    tu = s["turning"]
    if tu["axes"]:
        L.append("    turning (%d gyros): 90 degrees in %s" % (tu["gyros"], ", ".join(
            "%s %.1f s" % (k, v["turn90_s"]) for k, v in tu["axes"].items() if v["turn90_s"])))
    p = s["power"]
    L.append("    power: %.1f MW sustained, %.1f with batteries (%.1f MWh); draw idle %.2f MW, at most %.1f MW" % (
        p["sustained"], p["with_batteries"], p["storage_mwh"], p["idle_total"], p["max_total"]))
    c = s["combat"]
    if c["counts"]:
        L.append("    combat: " + ", ".join("%d %s" % (v, k) for k, v in c["counts"].items()) +
                 ("; longest range %.0f m" % c["longest_range_m"] if c["longest_range_m"] else ""))
    return L
