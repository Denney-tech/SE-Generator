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
  power       output in MW: sustained (reactors, hydrogen engines, solar, wind: fuelled, and solar in full sun) and
              with batteries; the batteries' storage (MWh), the most they give (output) and take (input: recharging,
              at their recharge efficiency). Draw: idle (each block's idle or standby input), and the most by system
              (hydrogen thrusters burn fuel, not power; jump drives' charging apart)
  budget      the owner's question (2026-10-08): will it brown out? Scenarios, each a draw against the output:
              idle; one direction at full burn; three directions at once (the diagonal drawing the most power);
              everything at once (every system at its most, and the three directions); the jump drives charging.
              Each: covered by the producers (the surplus can recharge the batteries, up to their input), or the
              batteries make up the rest (how long they last, starting full, with the producers offsetting), or a
              brown-out (short even with the batteries at full output). And how long the batteries alone last
              at that draw
  jump        jump drives: how many; one drive's charge time and all of them at once, on the power left after the idle
              draw (the game shares input equally, so all finish together; switching all but one off charges one
              sooner); the longest jump fully charged per load case (the game's rule: the sum of each drive's
              range, scaled by its rated mass over the ship's, never over the sum of the ranges); the shortest jump
  combat      turrets, fixed weapons, launchers, interior turrets, decoys and flare launchers, counted by kind,
              with the turrets' longest range and the ammunition room
  fuel        per fuel gas the design burns (hydrogen), with the game's fuel facts from Space Engineers Offline
              (seoffline.fuel: dump-fuel, the blueprint's mods loaded): storage (its tanks), what the thrusters burn
              at full thrust by direction (MaxPowerConsumption / (energy density * efficiency) litres a second,
              MyEntityThrustComponent.PowerAmountToFuel), what the gas-fuelled engines burn at full output (output
              / their multiplier, MyGasFueledPowerProducer) and what the ice-to-gas generators make (fed ice).
              Scenarios, each a rate and how long the tanks last starting full (and with the generators offsetting):
              one direction at full burn, three directions, hovering at 1 g (the game gives every thruster in a
              direction the same share of its thrust, so the fuel burnt is that share of the hydrogen thrusters'
              full burn: with air and airless, empty and full at 1x), and the engines at full output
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
    jumps = []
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

    # thrust by direction and type, in space and in air; the fuel it burns at full thrust
    from .. import seoffline
    facts = seoffline.fuel(getattr(model, "mods", None) or ())
    gases = (facts or {}).get("gases") or {}
    burn = collections.defaultdict(collections.Counter)                # gas -> direction -> L/s at full thrust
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
        conv = ((facts or {}).get("converters") or {}).get(b.key)
        density = float((gases.get(conv["fuel"]) or {}).get("energy_density") or 0) if conv else 0.0
        if density and conv["efficiency"]:
            burn[conv["fuel"]][dn] += float(st.get("MaxPowerConsumption", 0)) / (density * conv["efficiency"])
    accel =[{"case": ld["case"], "space": {d: space[d] / ld["mass"] for d in DIRS6},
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
    storage = battery_out = battery_in = 0.0
    recharge = []
    thrust_draw = collections.Counter()
    for b, _, d, st, _, Rs in blocks:
        t = b.type
        if t in ("Reactor", "HydrogenEngine", "SolarPanel", "WindTurbine"):
            out_kinds[{"Reactor": "reactors", "HydrogenEngine": "hydrogen engines", "SolarPanel": "solar",
                       "WindTurbine": "wind"}[t]] += float(st.get("MaxPowerOutput", 0))
            continue
        if t == "BatteryBlock":
            storage += float(st.get("MaxStoredPower", 0))
            battery_out += float(st.get("MaxPowerOutput", 0))
            battery_in += float(st.get("RequiredPowerInput", 0))
            recharge.append(float(st.get("RechargeMultiplier", 1)))
            continue
        if t == "JumpDrive":
            jumps.append(st)
            draw_idle["jump drives"] += 0.0
            continue
        fam = b.lib.get("family") or "other"
        group = ("thrusters" if t == "Thrust" else "gyros" if t == "Gyro" else "weapons" if fam in COMBAT
                 else "production" if fam == "production" else "life support" if fam in ("air", "gas", "medical", "farms")
                 else "other")
        idle = float(st.get("RequiredIdlePowerInput") or st.get("StandbyPowerConsumption") or st.get("MinPowerConsumption") or 0)
        if t == "Thrust":
            if str(st.get("ThrusterType", "")).lower() == "hydrogen":
                continue                                   # burns hydrogen, not power
            push = -(R0.T @ Rs @ np.array(b.vec("Forward"), float))
            dn = ship_dir(np.rint(push).astype(int), f, u, r)
            thrust_draw[dn] += float(st.get("MaxPowerConsumption", 0))
            draw_idle["thrusters"] += idle
            continue
        mx = float(st.get("MaxPowerConsumption") or st.get("OperationalPowerConsumption") or st.get("RequiredPowerInput") or 0)
        draw_idle[group] += idle
        draw_max[group] += max(mx, idle)
    worst = max(thrust_draw.items(), key=lambda kv: kv[1]) if thrust_draw else (None, 0.0)
    systems = sum(draw_max.values())                       # every system but the thrusters at its most
    draw_max["thrusters (%s at full burn)" % worst[0] if worst[0] else "thrusters"] += worst[1]
    sustained = sum(out_kinds.values())
    idle = sum(draw_idle.values())
    # three directions at once: the diagonal that draws the most power
    tri, tri_dirs = 0.0, []
    for a in ("forward", "back"):
        for b_ in ("up", "down"):
            for c in ("left", "right"):
                w_ = thrust_draw[a] + thrust_draw[b_] + thrust_draw[c]
                if w_ > tri:
                    tri, tri_dirs = w_, [a, b_, c]
    jump_in = sum(float(j.get("RequiredPowerInput", 0)) for j in jumps)

    def scenario(name, draw, what):
        deficit = draw - sustained
        if deficit <= 0:
            state, last = "covered", None
        elif deficit <= battery_out:
            state, last = "batteries", storage / deficit * 3600 if deficit else None
        else:
            state, last = "brown-out", None
        return {"name": name, "what": what, "draw": draw, "deficit": max(0.0, deficit), "state": state,
                "batteries_last_s": last, "short_mw": max(0.0, deficit - battery_out),
                "batteries_alone_s": storage / draw * 3600 if draw and draw <= battery_out else None,
                "recharge_mw": min(-deficit, battery_in) if deficit < 0 else 0.0}
    budget = [scenario("idle", idle, "every block idle"),
              scenario("one direction", idle + worst[1], "%s at full burn" % (worst[0] or "no thrusters")),
              scenario("three directions", idle + tri, " + ".join(tri_dirs) + " at full burn" if tri_dirs else "no thrusters"),
              scenario("everything", systems + tri, "every system at its most, and " + (" + ".join(tri_dirs) or "no thrust"))]
    if jumps:
        budget.append(scenario("jump charging", idle + jump_in, "%d jump drive%s charging" % (len(jumps), "" if len(jumps) == 1 else "s")))
    power = {"sources": dict(out_kinds), "sustained": sustained, "with_batteries": sustained + battery_out,
             "storage_mwh": storage, "battery_out": battery_out, "battery_in": battery_in,
             "recharge_efficiency": (sum(recharge) / len(recharge)) if recharge else None,
             "idle": dict(draw_idle), "idle_total": idle, "max": dict(draw_max), "max_total": sum(draw_max.values()),
             "thrust_draw": {d: thrust_draw[d] for d in DIRS6}, "three_directions": {"directions": tri_dirs, "draw": tri},
             "budget": budget}
    # jump drives: charge times on the power left after the idle draw, the longest jump per load case
    jump = None
    if jumps:
        spare = max(0.0, sustained + battery_out - idle)
        need = [float(j.get("PowerNeededForJump", 0)) for j in jumps]
        eff = [float(j.get("PowerEfficiency", 1)) for j in jumps]
        rate = [float(j.get("RequiredPowerInput", 0)) for j in jumps]
        one = need[0] / (min(rate[0], spare) * eff[0]) * 3600 if spare else None
        share = min(sum(rate), spare)
        every = max(n / ((share * r / sum(rate)) * e) for n, r, e in zip(need, rate, eff)) * 3600 if share else None
        ranges = []
        for ld in loads:
            total = sum(float(j.get("MaxJumpDistance", 0)) for j in jumps)
            scaled = sum(float(j.get("MaxJumpDistance", 0)) * float(j.get("MaxJumpMass", 0)) / ld["mass"] for j in jumps)
            ranges.append({"case": ld["case"], "km": min(total, scaled) / 1000})
        jump = {"drives": len(jumps), "one_charge_s": one, "all_charge_s": every, "charge_input_mw": sum(rate),
                "spare_mw": spare, "min_km": min(float(j.get("MinJumpDistance", 0)) for j in jumps) / 1000,
                "ranges": ranges, "rated_mass_t": sum(float(j.get("MaxJumpMass", 0)) for j in jumps) / 1000}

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
    fuel = _fuel(facts, blocks, loads, burn, space, air) if mass else {"gases": {}, "error": None}
    return {"mass": mass, "inventory_m3": vol, "load_density": LOAD_DENSITY, "loads": loads, "unknown_blocks": unknown,
            "thrust": {d: dict(thrust[d]) for d in DIRS6}, "thrust_space": dict(space), "thrust_air": dict(air),
            "accel": accel, "gravity": gravity, "diagonal": diagonal,
            "turning": {"gyros": gyros, "torque": torque, "axes": turning}, "power": power, "jump": jump, "combat": combat,
            "fuel": fuel}


def _fuel(facts, blocks, loads, burn, space, air):
    """The fuel section (the module docstring's "fuel"): per fuel gas, storage, rates and endurance."""
    from .. import seoffline
    burns_gas = any(str(st.get("ThrusterType", "")).lower() == "hydrogen" for b, _, _, st, _, _ in blocks
                    if b.type == "Thrust") or any(b.type == "HydrogenEngine" for b, *_ in blocks)
    if facts is None:
        return {"gases": {}, "error": seoffline.last_error if burns_gas else None}
    tanks, stored, engines, buffer, makes = (collections.Counter() for _ in range(5))
    for b, *_ in blocks:
        t = facts.get("tanks", {}).get(b.key)
        if t:
            tanks[t["gas"]] += 1
            stored[t["gas"]] += float(t["capacity"])
        p = facts.get("producers", {}).get(b.key)
        if p and p["multiplier"]:
            engines[p["fuel"]] += float(p["max_output"]) / float(p["multiplier"])
            buffer[p["fuel"]] += float(p["capacity"])
        g = facts.get("generators", {}).get(b.key)
        if g:
            for gas, ratio in g["gases"].items():
                makes[gas] += float(g["ice_per_second"]) * float(ratio)
    out = {}
    for gas in sorted(set(burn) | set(engines)):
        if not float((facts["gases"].get(gas) or {}).get("energy_density") or 0):
            continue
        b6 = burn[gas]
        rows = []

        def add(name, what, rate):
            net = rate - makes[gas]
            rows.append({"name": name, "what": what, "rate_ls": rate,
                         "tanks_last_s": stored[gas] / rate if rate and stored[gas] else None,
                         "with_generators_s": (stored[gas] / net if net > 0 and stored[gas] else None),
                         "sustained": bool(makes[gas]) and net <= 0})
        if b6:
            worst = max(DIRS6, key=lambda d: b6[d])
            add("one direction", "%s at full burn" % worst, b6[worst])
            tri, tri_dirs = 0.0, []
            for a in ("forward", "back"):
                for b_ in ("up", "down"):
                    for c in ("left", "right"):
                        if b6[a] + b6[b_] + b6[c] > tri:
                            tri, tri_dirs = b6[a] + b6[b_] + b6[c], [a, b_, c]
            if tri > b6[worst]:                                    # else the same thrusters as one direction
                add("three directions", " + ".join(tri_dirs) + " at full burn", tri)
            if b6["up"]:
                for env, eff in (("with air", air), ("airless", space)):
                    for ld in (loads[0], loads[2]):
                        share = ld["mass"] * G / eff["up"] if eff["up"] else float("inf")
                        if share <= 1:
                            add("hover, %s, %s" % (env, ld["case"]),
                                "hovering at 1 g %s, %s: the up thrusters at %.0f %%" % (env, ld["case"], 100 * share),
                                share * b6["up"])
                        else:
                            rows.append({"name": "hover, %s, %s" % (env, ld["case"]), "rate_ls": None,
                                         "what": "can't hover at 1 g %s, %s (%.0f %% of the thrust needed)" % (
                                             env, ld["case"], 100 * share), "tanks_last_s": None,
                                         "with_generators_s": None, "sustained": False})
        if engines[gas]:
            add("engines", "the engines at full output", engines[gas])
        out[gas] = {"tanks": tanks[gas], "stored_l": stored[gas], "engine_buffer_l": buffer[gas],
                    "generators_ls": makes[gas], "thrust_ls": {d: b6[d] for d in DIRS6}, "engines_ls": engines[gas],
                    "scenarios": rows}
    return {"gases": out, "error": None}


def _litres(v):
    return "%.0f L" % v if v < 10000 else "%s kL" % format(round(v / 1000), ",")


def _dur(sec):
    if sec is None:
        return "-"
    return "%.0f s" % sec if sec < 120 else "%.1f min" % (sec / 60) if sec < 7200 else "%.1f h" % (sec / 3600)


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
    L.append("    power: %.1f MW sustained, %.1f with batteries (%.1f MWh; in %.1f, out %.1f MW); draw idle %.2f MW" % (
        p["sustained"], p["with_batteries"], p["storage_mwh"], p["battery_in"], p["battery_out"], p["idle_total"]))
    for b in p["budget"]:
        L.append("      %-16s %7.1f MW: %s" % (b["name"], b["draw"], {
            "covered": "covered by the producers",
            "batteries": "batteries make up %.1f MW for %s" % (b["deficit"], _dur(b["batteries_last_s"])),
            "brown-out": "BROWN-OUT, %.1f MW short even with the batteries" % b["short_mw"]}[b["state"]]))
    j = s.get("jump")
    if j:
        L.append("    jump: %d drive%s; one charged in %s, all in %s; longest jump %.0f km empty, %.0f km full at 1x" % (
            j["drives"], "" if j["drives"] == 1 else "s", _dur(j["one_charge_s"]), _dur(j["all_charge_s"]),
            j["ranges"][0]["km"], j["ranges"][2]["km"]))
    fu = s.get("fuel") or {}
    if fu.get("error"):
        L.append("    fuel: not computed (%s)" % fu["error"])
    for gas, x in (fu.get("gases") or {}).items():
        L.append("    %s: %d tank%s, %s%s" % (
            gas.lower(), x["tanks"], "" if x["tanks"] == 1 else "s", _litres(x["stored_l"]),
            "; generators make %s/s from ice" % _litres(x["generators_ls"]) if x["generators_ls"] else ""))
        for row in x["scenarios"]:
            if row["rate_ls"] is None:
                L.append("      %-28s %s" % (row["name"], row["what"]))
                continue
            L.append("      %-28s %9s/s: tanks last %s%s" % (
                row["name"], _litres(row["rate_ls"]), _dur(row["tanks_last_s"]),
                ", sustained by the generators" if row["sustained"] else
                ", %s with the generators" % _dur(row["with_generators_s"]) if x["generators_ls"] else ""))
    c = s["combat"]
    if c["counts"]:
        L.append("    combat: " + ", ".join("%d %s" % (v, k) for k, v in c["counts"].items()) +
                 ("; longest range %.0f m" % c["longest_range_m"] if c["longest_range_m"] else ""))
    return L
