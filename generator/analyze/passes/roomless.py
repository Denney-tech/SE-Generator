"""The roomless pass (a trial: the owner, 2026-10-16): what a grid with no rooms is for, from its blocks' configuration.
Not everything needs to be engineer- or character-friendly: a drone, a missile, a prop are judged as what they are.

  The owner's terms: "Drones by the game's own terms are generally hostile autopiloted craft. In more general terms,
  a drone might be a fully remote control craft or an autopilot capable remote control craft. Drones can potentially
  support autopilot without any remote control. Some workshop blueprints may be single-use missile grids that fly a
  warhead at a target with a combination of autopilot and automation/scripts."

Isolated while it's calibrated (ENABLED: set by the roomless run, `python -m generator analyse --roomless`, which reads
only roomless grids and writes its own summary), so the full corpus is untouched until it's integrated (then checked for
regressions).

Facets (each a hypothesis, kind "roomless <facet>", subject "design"), from the whole grid tree:
  control     who or what flies it: a pilot (a seat that controls the ship: enclosed when its cockpit holds air, else
              open), remote control (a remote control block), autopilot (a remote control set to fly itself or holding
              waypoints; the AI blocks: flight, basic mission, offensive, defensive, recorder), a script (a
              programmable block with a program: its telling words), automation (timers, sensors, event controllers
              set to act on its thrusters, gyros, wheels or warheads); none
  mobility    flies (thrusters: the directions they push), drives (wheels), static (a station), drifts (no propulsion)
  payload     warheads (armed, counting down), weapons, tools, cargo, signal (antennas, beacons), decoys, parachutes
  parting     how it leaves another grid: merge blocks, connectors, a rotor or hinge head of its own (launched, docked,
              mounted)
  power       what powers it, if anything
  kind        the judgement: missile, drone (combat, work, kamikaze, scout ...), remote craft, piloted craft (open or
              in a cockpit), container (a drop pod, a cargo pod), satellite or relay, station platform, module (a part
              made to attach), powered decor, prop; with alternatives and the evidence. The rules are a first set, to
              be calibrated on the roomless corpus (the game's spawn groups label drones and drop containers; its
              props are props)
"""
import collections

from . import analysis_pass, hyp

ENABLED = False                     # the roomless run turns it on (generator/roomless.py)

POWER = {"Reactor": "reactor", "BatteryBlock": "battery", "SolarPanel": "solar", "HydrogenEngine": "hydrogen engine",
         "WindTurbine": "wind"}
AI = {"FlightMovementBlock": "flight", "BasicMissionBlock": "mission", "OffensiveCombatBlock": "offensive",
      "DefensiveCombatBlock": "defensive", "PathRecorderBlock": "recorder"}
SIGNAL = {"RadioAntenna", "LaserAntenna", "Beacon", "BroadcastController"}
TOOLS = {"Drill", "ShipWelder", "ShipGrinder"}
WEAPON_FAMILIES = {"turrets", "fixed guns", "launchers", "interior turrets"}
MOVE_TARGETS = {"Thrust", "Gyro", "MotorSuspension", "Warhead", "RemoteControl", "FlightMovementBlock"}
HEADS = {"MotorRotor", "MotorAdvancedRotor", "PistonTop"}         # rotor, hinge and piston heads
STRUCTURE = {"light armour", "heavy armour", "armour panels", "windows", "trusses, pipes and beams", "walls and pillars",
             "floors and structural", "railings and trim", "interior lights and inset decor", "neon", "catwalks",
             "stairs and ramps", "corridors and passages", "passages", "uncatalogued"}


def _true(cfg, key):
    return str((cfg or {}).get(key, "")).lower() == "true"


def features(model):
    blocks = list(model.blocks())
    types = collections.Counter(b.type for b in blocks)
    fams = collections.Counter(b.lib.get("family") for b in blocks)
    f = {"blocks": len(blocks), "grids": len(model.grids), "static": bool(getattr(model.main, "static", False)),
         "grid_size": "small" if model.main.size < 1 else "large"}
    # control
    seats = [b for b in blocks if b.type == "Cockpit"]
    flies = [b for b in seats if ((b.d or {}).get("stats") or {}).get("EnableShipControl")]
    enclosed = [b for b in flies if ((b.d or {}).get("stats") or {}).get("IsPressurized")]
    rc = [b for b in blocks if b.type == "RemoteControl"]
    rc_auto = [b for b in rc if _true(b.config, "AutoPilotEnabled") or (b.config or {}).get("waypoints")]
    ai = collections.Counter(AI[b.type] for b in blocks if b.type in AI)
    pbs = [b for b in blocks if b.type == "MyProgrammableBlock"]
    scripted = [b for b in pbs if (b.config or {}).get("script_chars")]
    words = sorted({w for b in scripted for w in (b.config or {}).get("script_words") or ()})
    by_eid = {b.eid: b for b in blocks if b.eid}
    acts = collections.Counter()
    for b in blocks:
        if b.type not in ("TimerBlock", "SensorBlock", "EventControllerBlock"):
            continue
        for _, tgt, act in getattr(b, "slots", None) or ():
            t = by_eid.get(tgt)
            if t is not None and t.type in MOVE_TARGETS:
                acts[t.type] += 1
    f["control"] = {"pilot seats": len(flies), "enclosed": len(enclosed), "passenger seats": len(seats) - len(flies),
                    "remote controls": len(rc), "autopilot remote controls": len(rc_auto), "ai": dict(ai),
                    "scripts": len(scripted), "script words": words, "automation on": dict(acts)}
    # mobility
    dirs = set()
    for b in blocks:
        if b.type == "Thrust":
            dirs.add(tuple(int(v) for v in b.vec("Forward")))
    from .. import roles as roles_mod
    ws = roles_mod.wheel_signals(model)
    f["mobility"] = {"thrusters": types["Thrust"], "thrust directions": len(dirs), "wheels": types["MotorSuspension"],
                     "rotor wheels": (ws.get("mounts") or {}).get("rotor", 0), "gyros": types["Gyro"],
                     "lift": ws.get("lift"), "wheels hold it": bool((ws.get("low") or 0) >= 0.5 and
                                                                    (ws.get("t_per") or 1e9) <= roles_mod.CARRY_T),
                     "wheel mounts": ws.get("mounts") or {}}
    # payload
    heads = [b for b in blocks if b.type == "Warhead"]
    f["payload"] = {"warheads": len(heads), "armed": sum(1 for b in heads if _true(b.config, "IsArmed")),
                    "counting down": sum(1 for b in heads if _true(b.config, "IsCountingDown")),
                    "weapons": sum(n for k, n in fams.items() if k in WEAPON_FAMILIES),
                    "tools": sum(types[t] for t in TOOLS), "cargo": types["CargoContainer"],
                    "signal": sum(types[t] for t in SIGNAL), "decoys": types["Decoy"], "parachutes": types["Parachute"]}
    f["parting"] = {"merge blocks": types["ShipMergeBlock"], "connectors": types["ShipConnector"],
                    "heads": sum(1 for b in model.main.blocks if b.type in HEADS)}   # a head of its own, its base elsewhere
    f["power"] = dict(collections.Counter(POWER[b.type] for b in blocks if b.type in POWER))
    f["functional"] = sum(n for k, n in fams.items() if k not in STRUCTURE)
    f["names"] = " ".join(sorted({(b.name or "").lower() for b in blocks if b.name} | {(model.name or "").lower()}))[:400]
    return f


def judge(f):
    """[(kind, confidence, why)] best first: the first rule set (calibrated on the roomless corpus)."""
    c, mob, pay, part = f["control"], f["mobility"], f["payload"], f["parting"]
    powered = bool(f["power"])
    # it moves: thrust two ways or more (one thruster pushing one way brakes a drop pod's fall), or wheels; a static
    # grid doesn't, whatever it carries (calibration: Container_MK-11, Repair_Satellite)
    moves = not f["static"] and (mob["thrust directions"] >= 2 or mob["wheels"] > 0 or mob["rotor wheels"] >= 3)
    # a rover: its wheels hold it up and its thrust, if any, can't lift it (the owner: thrust may assist a rover)
    rover = (mob["wheels"] >= 3 and mob["wheels hold it"] and (mob["lift"] or 0) < 1) or         (mob["rotor wheels"] >= 3 and mob["thrust directions"] < 2)
    flown = bool(c["ai"].get("flight") or c["ai"].get("mission"))      # AI that flies it (calibration: the snub ships)
    auto = c["autopilot remote controls"] or c["ai"] or c["scripts"] or c["automation on"]
    out = []
    if pay["cargo"] and pay["parachutes"] and not c["pilot seats"]:
        out.append(("container (drop pod)", 0.85 if not flown else 0.6,
                    "%d cargo container%s and parachutes" % (pay["cargo"], "" if pay["cargo"] == 1 else "s")))
    if pay["warheads"] and moves and not c["pilot seats"]:
        why = "%d warhead%s (%d armed) on a %s with no pilot seat" % (pay["warheads"], "" if pay["warheads"] == 1 else "s",
                                                                      pay["armed"], "rover" if rover else "flier")
        # a missile is launched (it parts from a carrier: a merge block or connector) and its script guides it; a
        # warhead on a craft flying itself without either is a kamikaze drone (calibration: Blue Drone MK1, DroneS)
        # a merge block is the launch sign (a connector docks a drone as often: Blue Drone MK1's), and a missile carries
        # no weapons but its warhead (Eco_Missile_LM3LateralMissile)
        launched = bool(part["merge blocks"])
        guided = bool(set(c["script words"]) & {"missile", "torpedo", "guidance", "target"})
        bare = not pay["weapons"] and not pay["tools"] and not pay["cargo"]
        conf = 0.45 + 0.2 * launched + 0.05 * bool(part["connectors"]) + 0.15 * guided + 0.1 * (f["blocks"] < 200) + \
            0.1 * bare + 0.05 * bool(auto)
        out.append(("missile", min(conf, 0.95 if (launched or bare) else 0.65),
                    why + ("; parts from a carrier" if launched else "") + ("; its script guides it" if guided else "")))
        # armed and flying itself, from no carrier: the specific case of a combat drone
        kam = 0.55 + 0.15 * bool(c["remote controls"] or flown) + 0.22 * bool(pay["armed"]) + 0.05 * bool(pay["weapons"]) \
            - 0.3 * launched
        out.append(("drone (kamikaze)", min(kam, 0.92), why))
    if moves and (not c["pilot seats"] or flown) and (c["remote controls"] or auto):
        kind = ("drone (combat)" if pay["weapons"] else "drone (work)" if pay["tools"] else
                "drone (cargo)" if pay["cargo"] else "drone")
        conf = 0.6 + 0.2 * bool(auto) + 0.1 * powered
        if kind == "drone" and pay["warheads"]:
            conf = 0.6                                    # a warhead its only payload: the warhead rules say what it is
        how = ("autopilot" if c["autopilot remote controls"] else "AI blocks (%s)" % ", ".join(c["ai"]) if c["ai"] else
               "a script" if c["scripts"] else "automation" if c["automation on"] else "remote control only")
        seat = "a seat that could fly it, but " if c["pilot seats"] else "no pilot seat; "
        out.append((kind, min(conf, 0.95) - 0.1 * bool(c["pilot seats"]), "%sflown by %s" % (seat, how)))
        if pay["cargo"] and not pay["weapons"]:
            out.append(("container (self-flying)", 0.5, "cargo, and flies itself"))
        elif pay["cargo"]:
            out.append(("container (armed, self-flying)", 0.5, "cargo and weapons, and flies itself"))
        if c["remote controls"] and not auto:
            out.append(("remote craft", 0.7, "a remote control and nothing to fly itself"))
    if c["pilot seats"]:
        where = "in a cockpit" if c["enclosed"] else "in the open"
        what = ("rover" if rover else "flier" if moves else "craft")
        out.append(("piloted %s (%s)" % (what, where), (0.75 if moves else 0.4) - 0.2 * flown,
                    "%d seat%s fly it, %s" % (c["pilot seats"], "" if c["pilot seats"] == 1 else "s", where)))
    if not moves and pay["cargo"] and not c["pilot seats"]:
        out.append(("container" + (" (drop pod)" if pay["parachutes"] or pay["signal"] else ""),
                    0.6 + 0.2 * bool(pay["parachutes"]) + 0.1 * bool(pay["signal"]),
                    "%d cargo container%s%s" % (pay["cargo"], "" if pay["cargo"] == 1 else "s",
                                                ", parachutes" if pay["parachutes"] else "")))
    if (not moves or mob["thrust directions"] <= 1) and pay["signal"] and powered and not c["pilot seats"]             and not pay["cargo"] and not pay["weapons"] and not pay["tools"]:
        out.append(("satellite or relay", 0.65 + 0.1 * bool(f["power"].get("solar")),
                    "antennas or beacons and power, little else"))
    if mob["wheels"] and not c["pilot seats"] and not c["remote controls"] and not auto:
        out.append(("trailer", 0.7, "wheels and nothing to drive or steer it"))
    if f["static"] and (pay["weapons"] or powered):
        out.append(("station platform", 0.55 + 0.2 * bool(pay["weapons"]), "a static grid with %s" % (
            "weapons" if pay["weapons"] else "power")))
    if not powered and not c["pilot seats"] and not c["remote controls"] and f["functional"] and \
            (part["merge blocks"] or part["connectors"] or part["heads"]):
        out.append(("module", 0.55, "functional blocks, no power or control of its own, and a way to attach"))
    if not powered and not moves and not c["pilot seats"] and not c["remote controls"]:
        out.append(("prop", 0.6 + 0.2 * (f["functional"] == 0), "no power, nothing that moves it, nobody flies it"))
    if powered and not moves and not c["pilot seats"] and not pay["weapons"] and not pay["cargo"] and not pay["signal"]:
        out.append(("powered decor", 0.45, "power but nothing to do with it"))
    if not out:
        out.append(("other", 0.3, "no rule fits"))
    out.sort(key=lambda x: -x[1])
    return out


@analysis_pass("roomless", reads=(), produces=("roomless kind",))
def roomless(ctx):
    if not ENABLED:
        return []
    lay, a = ctx.fact("layout") or {}, ctx.fact("air") or {}
    if lay.get("rooms") or (a.get("rooms") if isinstance(a, dict) else None):
        return []                                         # a grid with rooms: not this pass's (yet)
    f = features(ctx.model)
    js = judge(f)
    best = js[0]
    out = [hyp("roomless kind", "design", best[0], best[1], [best[2]] + ["features: %s" % {
        k: v for k, v in f.items() if k not in ("names",)}],
        [(k, cf) for k, cf, _ in js[1:4]])]
    for facet in ("control", "mobility", "payload", "parting", "power"):
        out.append(hyp("roomless " + facet, "design", f[facet], 0.9, []))
    return out
