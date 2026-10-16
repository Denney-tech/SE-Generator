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
              braking the rest). The game's rules from Space Engineers Offline (seoffline.physics: dump-physics): a
              light grid's torque is divided by max(1, limit / its largest inertia) (MyGridGyroSystem), and turning
              is capped (the environment's, 180 deg/s large, 360 small): a turn that would pass it cruises at it.
              The inertia is of point masses at the blocks' centres: an estimate
  solar       the panels' output as the sun moves (_solar: the game's facing and 8-pivot shading rule, the panels'
              facts from dump-solar; shade from each panel's own grid only): at best, on average over every sun
              direction, and with the sun overhead, against their rated output (which "power" counts as sustained)
  speed       the game's top speed (the environment's cap, MyGridPhysics), and in space the time and distance from
              rest to it forward and from it to rest (the forward-facing thrust brakes), empty and full at 1x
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
              with the turrets' longest range and the ammunition room; damage to blocks a second, nominal (_damage:
              the game's fire rates, bursts, reloads, railgun capacitors and damage a shot, from dump-weapons), in a
              burst and sustained, by weapon block, and how long their own inventories feed sustained fire.
              Railguns' capacitor recharge counts in the power budget's weapons draw
  fuel        per fuel gas the design burns (hydrogen), with the game's fuel facts from Space Engineers Offline
              (seoffline.fuel: dump-fuel, the blueprint's mods loaded): storage (its tanks), what the thrusters burn
              at full thrust by direction (MaxPowerConsumption / (energy density * efficiency) litres a second,
              MyEntityThrustComponent.PowerAmountToFuel), what the gas-fuelled engines burn at full output (output
              / their multiplier, MyGasFueledPowerProducer) and what the ice-to-gas generators make (fed ice).
              Scenarios, each a rate and how long the tanks last starting full (and with the generators offsetting):
              one direction at full burn, three directions, hovering at 1 g (the game gives every thruster in a
              direction the same share of its thrust, so the fuel burnt is that share of the hydrogen thrusters'
              full burn: with air and airless, empty and full at 1x), and the engines at full output.
              Fuel items (reactors' uranium): kg an hour at full output (the definition's items a second; a reactor
              burns in proportion to its output), and how long the reactors' own inventories last full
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
    phys = seoffline.physics(getattr(model, "mods", None) or ())
    size = "large" if g.size > 1 else "small"
    cap = (phys or {}).get("max_angular", {}).get(size)                 # rad/s; None without SEOffline
    torque_used = torque
    if mass and gyros:
        com = (ms[:, None] * ps_).sum(0) / ms.sum()
        rel = ps_ - com
        inertias = {}
        for name, axis in (("pitch", r), ("yaw", u), ("roll", f)):
            a = np.asarray(axis, float)
            perp = rel - np.outer(rel @ a, a)
            inertias[name] = float((ms * (perp ** 2).sum(1)).sum())
        # the game divides a light grid's gyro torque (MyGridGyroSystem: by max(1, limit / the largest inertia))
        limit = float(((phys or {}).get("gyro") or {}).get("inv_tensor_max_limit") or 0)
        biggest = max(inertias.values())
        if limit and biggest:
            torque_used = torque / max(1.0, limit / biggest)
        for name, inertia in inertias.items():
            alpha = torque_used / inertia if inertia else 0.0
            t90, capped = None, False
            if alpha:
                theta = math.pi / 2
                if cap and math.sqrt(alpha * theta) > cap:                # reaches the cap: cruise at it between
                    t90, capped = theta / cap + cap / alpha, True
                else:
                    t90 = 2 * math.sqrt(theta / alpha)
            turning[name] = {"inertia": inertia, "deg_s2": math.degrees(alpha), "turn90_s": t90, "capped": capped}

    # power
    weapons = seoffline.weapons(getattr(model, "mods", None) or ())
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
        cap_ = ((weapons or {}).get(b.key) or {}).get("capacitor")
        if cap_:
            mx = max(mx, float(cap_["recharge_draw"]))         # a railgun recharging its capacitor (dump-weapons)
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
                  b.key for b, *_ in blocks if COMBAT.get(b.lib.get("family")) or "Flare" in b.subtype).most_common(12)),
              "damage": _damage(weapons, blocks)}
    fuel = _fuel(facts, blocks, loads, burn, space, air) if mass else {"gases": {}, "items": {}, "error": None}
    return {"mass": mass, "inventory_m3": vol, "load_density": LOAD_DENSITY, "loads": loads, "unknown_blocks": unknown,
            "thrust": {d: dict(thrust[d]) for d in DIRS6}, "thrust_space": dict(space), "thrust_air": dict(air),
            "accel": accel, "gravity": gravity, "diagonal": diagonal,
            "turning": {"gyros": gyros, "torque": torque, "torque_used": torque_used,
                        "max_deg_s": math.degrees(cap) if cap else None, "axes": turning},
            "speed": _speed(phys, size, loads, space) if mass else None,
            "wheels": _wheels(blocks, phys, size, f, u, r, R0),
            "solar": _solar(model, seoffline.solar(getattr(model, "mods", None) or ()), u)
            if any(b.type == "SolarPanel" for b, *_ in blocks) else None,
            "power": power, "jump": jump, "combat": combat, "fuel": fuel}


def _damage(weapons, blocks):
    """Damage a second to blocks, nominal (every shot hits one block, its first ammo loaded), from the game's weapon
    facts (seoffline.weapons: dump-weapons). A shot: its projectiles' damage times the weapon's multiplier, plus its
    explosion, plus a penetrator's pool. Burst: at the fire rate. Sustained: a burst then its reload, or a railgun's
    capacitor recharging between shots. And how long the weapons' own inventories feed sustained fire."""
    if weapons is None:
        return None
    rows = collections.defaultdict(lambda: {"count": 0, "burst_dps": 0.0, "sustained_dps": 0.0, "shot": 0.0,
                                            "fire_s": None, "range_m": 0.0, "ammo": None})
    for b, *_ in blocks:
        w = weapons.get(b.key)
        if not w or not w["magazines"]:
            continue
        m = w["magazines"][0]
        shot = (m["damage"] * m["count"] * w["damage_multiplier"] + m["explosion_damage"] + m["penetration"])
        interval = 60.0 / m["rate_per_min"] if m["rate_per_min"] else None
        if not interval or not shot:
            continue
        cap = w.get("capacitor")
        if cap:
            per_shot = max(interval, float(cap["recharge_s"]))
            sustained = 1.0 / per_shot
        elif m["burst"] > 0:
            sustained = m["burst"] / (m["burst"] * interval + w["reload_ms"] / 1000.0)
        else:
            sustained = 1.0 / interval
        held = (w["inventory"] / m["volume"] * m["capacity"]) if m["volume"] else 0     # rounds in its own inventory
        r = rows[b.key]
        r["count"] += 1
        r["shot"] = shot
        # a burst: shots at the fire rate (a magazine of shots, or continuous fire); one shot a reload is no burst
        r["burst_dps"] += shot / interval if not cap and m["burst"] != 1 else shot * sustained
        r["sustained_dps"] += shot * sustained
        r["fire_s"] = held / sustained if sustained and held else None
        r["range_m"] = m["range"]
        r["ammo"] = m["ammo"].split("/")[-1]
    return {"weapons": dict(rows), "burst_dps": sum(r["burst_dps"] for r in rows.values()),
            "sustained_dps": sum(r["sustained_dps"] for r in rows.values())}


SUN_DIRECTIONS = 96                 # sun directions sampled over the sphere (a Fibonacci spiral)
SUN_STEP = 0.5                      # the shading ray's step, in cells


def _sun_dirs(n):
    k = np.arange(n) + 0.5
    z = 1 - 2 * k / n
    phi = math.pi * (1 + math.sqrt(5)) * k
    rr = np.sqrt(1 - z * z)
    return np.stack([rr * np.cos(phi), rr * np.sin(phi), z], 1)


def _solar(model, panels, up):
    """Solar output as the sun moves (the game's rule: SEOffline dump-solar's docstring): each panel's facing against
    the sun, times the share of its 8 pivots with a clear ray toward the sun through the blocks of its own grid
    (other grids and voxels aside: a simplification). Over SUN_DIRECTIONS sun directions in the design's frame: the
    best, the average (a ship turning at random, or a station through every hour of a day and season), and the sun
    straight overhead (a ground base at noon). In MW, against the panels' rated output."""
    if panels is None:
        return None
    main = model.main
    R0 = np.asarray(main.R, float)
    dirs = _sun_dirs(SUN_DIRECTIONS)                                     # the main grid's frame
    total = np.zeros(len(dirs) + 1)                                      # the last: overhead
    rated, count = 0.0, 0
    sky = np.vstack([dirs, np.asarray(up, float)[None, :]])
    for sg in _tree(model):
        mine = [(b, panels[b.key]) for b in sg.blocks if b.key in panels]
        if not mine:
            continue
        owner = {}
        for i, b in enumerate(sg.blocks):
            for c in b.cells():
                owner[c] = i
        cells = np.array(list(owner), int)
        lo = cells.min(0) - 1
        dims = cells.max(0) - lo + 2
        occ = np.full(dims, -1, np.int32)
        occ[tuple((cells - lo).T)] = list(owner.values())
        rel = np.asarray(sg.R, float).T @ R0                            # main frame -> this grid's frame
        d_g = sky @ rel.T
        steps = np.arange(0.25, float(np.linalg.norm(dims)) + 1, SUN_STEP)
        index = {id(b): i for i, b in enumerate(sg.blocks)}
        for b, p in mine:
            count += 1
            rated += float(p["max_output"])
            R = np.asarray(b.R, float)
            facing = R @ np.asarray(p["orientation"], float)
            fwd = R @ np.array((0.0, 0.0, -1.0))
            num = float(fwd @ facing)
            left, upv = R @ np.array((-1.0, 0, 0)), R @ np.array((0, 1.0, 0))
            sx, sy, sz = p["size"]
            piv = np.array([np.asarray(b.centre, float) + ((i % 4) - 1.5) * num * (sx / 4) * left
                            + ((i // 4) - 0.5) * num * (sy / 2) * upv + num * (sz / 2) * facing * p["offset"]
                            for i in range(8)])
            cos = d_g @ facing
            ratio = np.abs(cos) if p["two_sided"] else np.maximum(cos, 0)
            me = index[id(b)]
            lit = np.nonzero(ratio > 1e-6)[0]
            if not len(lit):
                continue
            # every lit direction's 8 rays at once: [direction, pivot, step, xyz]
            pts = np.rint(piv[None, :, None, :] + steps[None, None, :, None] * d_g[lit][:, None, None, :]).astype(np.int32)
            pts -= lo.astype(np.int32)
            inside = np.all((pts >= 0) & (pts < dims), axis=3)
            hit = np.full(inside.shape, -1, np.int32)
            hit[inside] = occ[tuple(pts[inside].T)]
            shaded = np.any((hit >= 0) & (hit != me), axis=2).sum(1)
            total[lit] += float(p["max_output"]) * ratio[lit] * (8 - shaded) / 8
    if not count:
        return None
    sphere = total[:-1]
    best = int(np.argmax(sphere))
    return {"panels": count, "rated_mw": rated, "best_mw": float(sphere[best]), "average_mw": float(sphere.mean()),
            "overhead_mw": float(total[-1]), "best_sun": [round(float(v), 3) for v in dirs[best]]}


def _assist(blocks, up, fwd, R0):
    """A wheeled design's thrust in the wheels' frame (the owner, 2026-10-16: rovers with thrusters to assist: aft
    thrusters (forward thrust) to climb steep hills under load, downward thrust to hold it to the ground so it doesn't
    flip): N each way at the better of in air and in space, and against its weight at 1 g. Lift of 1 or more: it can
    fly."""
    mass = sum(float(d.get("mass") or 0) for b, sg, d, st, c, Rs in blocks)
    way = collections.Counter()
    for env in ("EffectivenessAtMinInfluence", "EffectivenessAtMaxInfluence"):
        t = collections.Counter()
        for b, sg, d, st, c, Rs in blocks:
            if b.type != "Thrust":
                continue
            push = -(np.asarray(R0, float).T @ np.asarray(Rs, float) @ np.array(b.vec("Forward"), float))
            fm = float(st.get("ForceMagnitude") or 0) * float(st.get(env, 1) or 0)
            k = ("lift" if np.dot(push, up) > 0.9 else "down" if np.dot(push, up) < -0.9 else
                 "forward" if np.dot(push, fwd) > 0.9 else "brake" if np.dot(push, fwd) < -0.9 else "lateral")
            t[k] += fm
        for k, v in t.items():
            way[k] = max(way[k], v)
    w = mass * 9.81 or 1.0
    return {"forward_n": way["forward"], "forward_m_s2": way["forward"] / (mass or 1), "brake_n": way["brake"],
            "down_n": way["down"], "down_share": way["down"] / w, "lift_n": way["lift"], "lift_share": way["lift"] / w,
            "lateral_n": way["lateral"], "can_fly": way["lift"] >= w}


def _rig(blocks, rows, heads, top, u, r, f, R0, gyro=0.0, factor=2.0, assist=None):
    """WheelBench.cs's input for the rover as built: the chassis (everything off the wheels' own grids: its mass and
    the half extents of its blocks, about its centre of mass) and each wheel standing upright (its suspension's travel
    along the design's up): its rest point (its centre as built, less its height), radius, width and mass, and the
    suspension's definition and settings. Wheels mounted otherwise are left out (and said)."""
    chassis = [(float(d.get("mass") or 0), c) for b, sg, d, st, c, Rs in blocks if id(sg) not in heads]
    m = sum(x for x, _ in chassis)
    if not m:
        return None, []
    com = sum(x * c for x, c in chassis) / m
    pts = np.array([c - com for _, c in chassis])
    axes = np.array([r, u, f], float)
    loc = pts @ axes.T
    half = np.maximum((loc.max(0) - loc.min(0)) / 2, 0.25)
    lines = ["gravity 9.81", "maxspeed %.3f" % (top or 100.0), "chassis %.3f %.3f %.3f %.3f" % (m, half[0], half[1], half[2]),
             "gyro %.1f %.2f" % (gyro, factor)]
    if assist and (assist["forward_n"] or assist["down_n"]):
        lines.append("assist %.1f %.1f" % (assist["forward_n"], assist["down_n"]))
    skipped = []
    for x in rows:
        if x["upright"] < 0.9 or x["centre"] is None or not x["radius_m"]:
            skipped.append(x["block"])
            continue
        w = x["settings"]
        s = x.get("S", 1)                                 # the travel axis is s * up (the wheel's mount)
        rest = (x["centre"] - com) @ axes.T - np.array([0, s * w["height"], 0])
        lines.append("wheel %.4f %.4f %.4f %.4f %.4f %.3f %.3f %.4f %.4f %.4f %.4f %.4f %.4f %.3f %.3f %d %d" % (
            rest[0], rest[1], rest[2], x["radius_m"], x["width_m"], x["wheel_kg"], x["propulsion_force"], w["power"],
            w["strength"], w["friction"], w["height"], x["min_h"], x["max_h"], x["axle_friction"], w["speed_limit_kmh"],
            1 if w["propulsion"] else 0, s))
    return ("\n".join(lines) + "\n") if any(x.startswith("wheel ") for x in lines) else None, skipped


def _wheels(blocks, phys, size, f, u, r, R0=None):
    """The wheels (suspensions and the wheels on them), as configured and at their settings' maximums (the owner,
    2026-10-15: wheel configuration, speed, power, all as configured and with the wheel settings tweaked for
    maximums). From the game's code (MyMotorSuspension, MyGridWheelSystem):
      layout       each wheel's size (its radius: the wheel block's width times half a cell), side and station along
                   the length; axles (wheels at one station); wheelbase and track (metres); which steer (and how far)
                   and which drive, inverted or not
      speed        a driving wheel stops pushing past its speed limit (km/h, 0..360) and the grid's top speed caps it:
                   the configured cap is the lowest driving wheel's limit, the maximum its 360 km/h, so the grid's
      drive        the push a driving wheel gets each physics frame: PropulsionForce * Power (an angular impulse on
                   the wheel; the game halves it over 10 m/s and fades it with the wheel's speed); configured and at
                   100 % power
      power        a wheel draws its idle input plus its Power share of the rest (lerp(idle, RequiredPowerInput,
                   Power)) while driving; configured and at 100 %
      strength, friction, height as set; their maximums are 100 % (strength 1 is the stiffest spring, friction 1
                   the most grip)
    Not computed: how fast it gets up to speed and how much load its springs carry. Both come out of Havok's wheel
    constraint and tyre friction (the strength is the constraint's 0..1 stiffness, not a force), which a blueprint's
    numbers don't decide; they need a physics measurement."""
    rows, heads = [], set()
    where = {id(b): c for b, sg, d, st, c, Rs in blocks}
    mass_of = {id(b): float(d.get("mass") or 0) for b, sg, d, st, c, Rs in blocks}
    for b, sg, d, st, centre, Rs in blocks:
        if b.type != "MotorSuspension" or not getattr(b, "wheel", None):
            continue
        w = b.wheel
        head = next((c for c in sg.children if c.joint is b), None)
        tyre = next((x for x in (head.blocks if head is not None else ()) if x.type == "Wheel"), None)
        radius = (float(tyre.d["size"][0]) * head.size / 2) if tyre is not None and tyre.d else None
        width = (float(tyre.d["size"][1]) * head.size) if tyre is not None and tyre.d else None
        if head is not None:
            heads.add(id(head))
        travel = (np.asarray(R0, float).T @ np.asarray(Rs, float) @ np.array(b.vec("Forward"), float)) if R0 is not None else None
        rows.append({"block": b.key, "wheel": tyre.key if tyre is not None else None, "radius_m": radius,
                     "width_m": width, "centre": where.get(id(tyre)) if tyre is not None else None,
                     "wheel_kg": sum(mass_of.get(id(x), 0) for x in (head.blocks if head is not None else ())),
                     "upright": float(np.dot(travel, u)) if travel is not None else 0.0,
                     "travel": tuple(int(v) for v in np.rint(travel)) if travel is not None else None,
                     "min_h": float(st.get("MinHeight") or 0), "max_h": float(st.get("MaxHeight") or 0),
                     "axle_friction": float(st.get("AxleFriction") or 0),
                     "station_m": float(np.dot(centre, f)), "lateral_m": float(np.dot(centre, r)),
                     "side": "left" if np.dot(centre, r) < 0 else "right", "settings": w,
                     "propulsion_force": float(st.get("PropulsionForce") or 0),
                     "idle_mw": float(st.get("RequiredIdlePowerInput") or 0), "max_mw": float(st.get("RequiredPowerInput") or 0),
                     "max_steer_def": float(st.get("MaxSteer") or 0)})
    # wheels by what carries them (the owner, 2026-10-16: wheels without suspension are bumpers, feet for legged
    # mechs, or wheels on piston, hinge or rotor suspension): suspension, rotor (a driven wheel), hinge (a leg or a
    # suspension arm), piston (a leg or a suspension strut), fixed (a bumper or a skid)
    mounts = collections.Counter()
    for b, sg, d, st, c, Rs in blocks:
        if b.type != "Wheel":
            continue
        j = getattr(sg, "joint", None)
        kind = "fixed" if j is None else "suspension" if j.type == "MotorSuspension" else             "piston" if "Piston" in j.type else "hinge" if "hinge" in (j.subtype or "").lower() else             "rotor" if j.type in ("MotorStator", "MotorAdvancedStator") else "fixed"
        mounts[kind] += 1
    if not rows:
        return {"wheels": 0, "mounts": dict(mounts)} if mounts else None
    drive = [x for x in rows if x["settings"]["propulsion"]]
    steer = [x for x in rows if x["settings"]["steering"]]
    top = ((phys or {}).get("max_speed") or {}).get(size)
    lim = min((x["settings"]["speed_limit_kmh"] for x in drive), default=0.0) / 3.6
    stations = sorted({round(x["station_m"] / 1.25) * 1.25 for x in rows})
    axles = []
    for s in stations:
        at = [x for x in rows if abs(x["station_m"] - s) <= 0.625]
        axles.append({"station_m": s, "wheels": len(at), "drive": sum(1 for x in at if x["settings"]["propulsion"]),
                      "steer": sum(1 for x in at if x["settings"]["steering"])})
    lerp = lambda a, b, t: a + (b - a) * t
    out = {
        "wheels": len(rows), "driving": len(drive), "steering": len(steer),
        "sizes": dict(collections.Counter(x["wheel"].split("/")[-1] if x["wheel"] else "no wheel" for x in rows).most_common()),
        "axles": axles, "wheelbase_m": (max(x["station_m"] for x in rows) - min(x["station_m"] for x in rows)),
        "track_m": (max(x["lateral_m"] for x in rows) - min(x["lateral_m"] for x in rows)),
        "inverted": {"propulsion": sum(1 for x in rows if x["settings"]["invert_propulsion"]),
                     "steering": sum(1 for x in rows if x["settings"]["invert_steer"])},
        "max_steer_deg": max((math.degrees(min(x["settings"]["max_steer"], x["max_steer_def"] or 9)) for x in steer), default=0),
        "speed": {"configured_m_s": min(lim, top) if top else lim, "max_m_s": min(100.0, top) if top else 100.0,
                  "limit_m_s": lim, "grid_m_s": top},
        "drive": {"configured": sum(x["propulsion_force"] * x["settings"]["power"] for x in drive),
                  "max": sum(x["propulsion_force"] for x in rows)},
        "power_mw": {"idle": sum(x["idle_mw"] for x in rows),
                     "configured": sum(lerp(x["idle_mw"], x["max_mw"], x["settings"]["power"]) for x in drive),
                     "max": sum(x["max_mw"] for x in rows)},
        "settings": {k: [round(min(x["settings"][k] for x in rows), 3), round(max(x["settings"][k] for x in rows), 3)]
                     for k in ("power", "strength", "friction", "height")},
        "brakes": sum(1 for x in rows if x["settings"]["brakes"]),
        "mounts": dict(mounts),
        "rows": [{k: v for k, v in x.items() if k != "centre"} for x in rows],
    }
    # the game's physics on the rover (SEOffline wheel-bench): how much its springs carry, how it gets up to speed
    from .. import seoffline
    gyro = sum(float(st.get("ForceMagnitude") or 0) for b, sg, d, st, c, Rs in blocks if b.type == "Gyro")
    factor = float(((phys or {}).get("gyro") or {}).get("slowdown_torque_" + size) or 2.0)
    # the bench's up is the wheels' own: the way most suspensions travel (a design's frame can read a rover wrong)
    # a suspension mounts either way round (its wheel on its Forward side or behind it), so up is the travel axis from
    # the wheels toward the centre of mass (the Scavenger: wheels set to height +1.3, on their blocks' Forward side)
    ways = collections.Counter(tuple(abs(v) for v in x["travel"]) for x in rows if x["travel"])
    wu, wf, wr = u, f, r
    if ways:
        axis = np.array(ways.most_common(1)[0][0], float)
        ms = np.array([float(d.get("mass") or 0) for b, sg, d, st, c, Rs in blocks])
        com = (ms[:, None] * np.array([c for *_, c, _ in blocks])).sum(0) / max(ms.sum(), 1e-9)
        at = [x["centre"] for x in rows if x["centre"] is not None]
        wu = axis if not at or float(np.dot(com - np.mean(at, 0), axis)) >= 0 else -axis
        if abs(float(np.dot(wu, u))) < 0.9:
            wf = f if abs(float(np.dot(f, wu))) < 0.1 else np.cross(wu, r)
            wr = np.cross(wu, wf)
            out["bench_up"] = "the wheels' (the design's frame reads another up)"
    for x in rows:
        tv = float(np.dot(np.array(x["travel"] or (0, 0, 0), float), wu))
        x["upright"], x["S"] = abs(tv), (1 if tv >= 0 else -1)
    out["assist"] = _assist(blocks, wu, wf, R0) if R0 is not None else None
    rig, skipped = _rig(blocks, rows, heads, top, wu, wr, wf, R0, gyro, factor, out["assist"]) if R0 is not None else (None, [])
    bench = seoffline.wheel_bench(rig) if rig else None
    out["bench"] = bench
    out["bench_skipped"] = skipped
    out["unknown"] = [] if bench else ["acceleration and the springs' load (the physics bench didn't run: %s)" % (
        seoffline.last_error or "no upright wheels")]
    return out


def _speed(phys, size, loads, space):
    """The game's top speed (the environment's cap), and in space from rest to it forward and from it to rest (the
    thrust facing forward brakes: "back"), empty and full at 1x: time and distance at constant acceleration."""
    top = ((phys or {}).get("max_speed") or {}).get(size)
    if not top:
        return None
    out = {"max_m_s": top}
    for key, d in (("to_top", "forward"), ("stop", "back")):
        out[key] = []
        for ld in (loads[0], loads[2]):
            a = space[d] / ld["mass"]
            out[key].append({"case": ld["case"], "s": top / a if a else None, "m": top * top / (2 * a) if a else None})
    return out


def _fuel(facts, blocks, loads, burn, space, air):
    """The fuel section (the module docstring's "fuel"): per fuel gas, storage, rates and endurance."""
    from .. import seoffline
    burns_gas = any(str(st.get("ThrusterType", "")).lower() == "hydrogen" for b, _, _, st, _, _ in blocks
                    if b.type == "Thrust") or any(b.type in ("HydrogenEngine", "Reactor") for b, *_ in blocks)
    if facts is None:
        return {"gases": {}, "items": {}, "error": seoffline.last_error if burns_gas else None}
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
    # fuel items (reactors' uranium): burnt in proportion to the output (MyReactor); at full output, and how long
    # the reactors' own inventories last full (a conveyor tops them up from cargo)
    items = {}
    for b, _, _, st, _, _ in blocks:
        rx = facts.get("reactors", {}).get(b.key)
        if not rx:
            continue
        for item, fi in rx["fuels"].items():
            x = items.setdefault(item, {"reactors": 0, "per_hour_kg": 0.0, "held_kg": 0.0, "output_mw": 0.0})
            x["reactors"] += 1
            x["output_mw"] += float(rx["max_output"])
            x["per_hour_kg"] += float(fi["per_second"]) * float(fi["mass"]) * 3600
            if fi["volume"]:
                x["held_kg"] += float(rx["inventory"]) / float(fi["volume"]) * float(fi["mass"])
    for x in items.values():
        x["held_s"] = x["held_kg"] / x["per_hour_kg"] * 3600 if x["per_hour_kg"] else None
    return {"gases": out, "items": items, "error": None}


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
    sp = s.get("speed")
    if sp:
        L.append("    top speed %.0f m/s (the game's cap): reached forward in %s / %s, stopped from it in %s / %s "
                 "(empty / full at 1x, in space)" % (sp["max_m_s"], _dur(sp["to_top"][0]["s"]), _dur(sp["to_top"][1]["s"]),
                                                      _dur(sp["stop"][0]["s"]), _dur(sp["stop"][1]["s"])))
    wh = s.get("wheels")
    mt = (wh or {}).get("mounts") or {}
    others = {k: v for k, v in mt.items() if k != "suspension"}
    if wh and others:
        L.append("    wheels off suspensions: %s (fixed: bumpers or skids; rotor: driven by rotors; hinge, piston: legs "
                 "or a suspension of their own)" % ", ".join("%s %d" % kv for kv in sorted(others.items())))
    if wh and wh.get("wheels"):
        L.append("    wheels: %d (%s); %d drive, %d steer (up to %.0f deg); %d axle%s, wheelbase %.1f m, track %.1f m" % (
            wh["wheels"], ", ".join("%s x%d" % kv for kv in wh["sizes"].items()), wh["driving"], wh["steering"],
            wh["max_steer_deg"], len(wh["axles"]), "" if len(wh["axles"]) == 1 else "s", wh["wheelbase_m"], wh["track_m"]))
        sp_, pw = wh["speed"], wh["power_mw"]
        L.append("      speed cap %.0f m/s as set (%.0f km/h on the slowest driving wheel), %.0f m/s at the maximum; "
                 "power %.2f MW driving as set, %.2f at 100 %%, %.3f idle; drive push %s as set, %s at 100 %%" % (
                     sp_["configured_m_s"], sp_["limit_m_s"] * 3.6, sp_["max_m_s"], pw["configured"], pw["max"], pw["idle"],
                     format(round(wh["drive"]["configured"]), ","), format(round(wh["drive"]["max"]), ",")))
        st_ = wh["settings"]
        L.append("      set: power %s, strength %s, friction %s (%%, lowest-highest; 100 at the maximum)%s" % (
            "-".join("%.0f" % (100 * v) for v in st_["power"]), "-".join("%.0f" % (100 * v) for v in st_["strength"]),
            "-".join("%.0f" % (100 * v) for v in st_["friction"]),
            "; not computed: " + "; ".join(wh["unknown"]) if wh.get("unknown") else ""))
        for k, name in (("set", "as set"), ("max", "at the maximum")):
            x = (wh.get("bench") or {}).get(k)
            if not x:
                continue
            a = x.get("accel") or {}
            to = a.get("t_to") or {}
            marks = ", ".join("%s m/s in %.1f s" % (v, to[v]) for v in ("5", "10", "20", "50", "100") if v in to)
            L.append("      physics %s (flat ground, 1 g; SEOffline wheel-bench): %s; top %.0f m/s%s; springs %s" % (
                name, marks or "doesn't reach 5 m/s", a.get("top_m_s") or 0, ", tips over" if a.get("tipped") else "",
                "bottomed out at its own mass" if x.get("bottomed") else
                "carry %s t before one bottoms out (sag %.0f mm)" % (format(round(x["load_kg"] / 1000), ","), 1000 * x["sag"])
                if x.get("load_kg") else "carry over 1000x its mass (sag %.0f mm)" % (1000 * x["sag"])))
        ax = wh.get("assist") or {}
        if ax and (ax.get("forward_n") or ax.get("down_n") or ax.get("lift_n")):
            L.append("      thrust in the wheels' frame: forward %s kN (+%.1f m/s2), braking %s kN, down %s kN (+%.0f %% of its "
                     "weight on the tyres), lift %s kN (%.0f %% of its weight%s)" % (
                         format(round(ax["forward_n"] / 1000), ","), ax["forward_m_s2"], format(round(ax["brake_n"] / 1000), ","),
                         format(round(ax["down_n"] / 1000), ","), 100 * ax["down_share"], format(round(ax["lift_n"] / 1000), ","),
                         100 * ax["lift_share"], ": it can fly" if ax["can_fly"] else ""))
        x = ((wh.get("bench") or {}).get("set") or {}).get("assisted")
        if x:
            to = x.get("t_to") or {}
            L.append("      physics as set with the thrust assist at full: %s; top %.0f m/s%s" % (
                ", ".join("%s m/s in %.1f s" % (v, to[v]) for v in ("5", "10", "20", "50", "100") if v in to) or
                "doesn't reach 5 m/s", x.get("top_m_s") or 0, ", tips over" if x.get("tipped") else ""))
    tu = s["turning"]
    if tu["axes"]:
        L.append("    turning (%d gyros%s): 90 degrees in %s%s" % (
            tu["gyros"], ", torque cut to %.0f %% for a light grid" % (100 * tu["torque_used"] / tu["torque"])
            if tu.get("torque_used") is not None and tu["torque"] and tu["torque_used"] < tu["torque"] * 0.999 else "",
            ", ".join("%s %.1f s%s" % (k, v["turn90_s"], " (capped)" if v.get("capped") else "")
                      for k, v in tu["axes"].items() if v["turn90_s"]),
            "; at most %.0f deg/s" % tu["max_deg_s"] if tu.get("max_deg_s") else ""))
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
    so = s.get("solar")
    if so:
        L.append("    solar: %d panel%s, %.2f MW rated; with the sun moving %.2f MW at best, %.2f on average, %.2f "
                 "overhead (shade from the design's own blocks)" % (
                     so["panels"], "" if so["panels"] == 1 else "s", so["rated_mw"], so["best_mw"], so["average_mw"],
                     so["overhead_mw"]))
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
    for item, x in (fu.get("items") or {}).items():
        L.append("    %s: %d reactor%s, %.0f kg/h at full output (%.0f MW); their inventories take up to %s kg "
                 "(%s at full output)" % (
                     item.split("/")[-1].lower(), x["reactors"], "" if x["reactors"] == 1 else "s", x["per_hour_kg"],
                     x["output_mw"], format(round(x["held_kg"]), ","), _dur(x["held_s"])))
    c = s["combat"]
    if c["counts"]:
        L.append("    combat: " + ", ".join("%d %s" % (v, k) for k, v in c["counts"].items()) +
                 ("; longest range %.0f m" % c["longest_range_m"] if c["longest_range_m"] else ""))
        dm = c.get("damage")
        if dm and dm["weapons"]:
            L.append("      damage to blocks a second (nominal, every shot hits): %s in a burst, %s sustained" % (
                format(round(dm["burst_dps"]), ","), format(round(dm["sustained_dps"]), ",")))
    return L
