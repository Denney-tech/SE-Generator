"""The power budget (the owner, 2026-11-10: "Do we need that many batteries to begin with? ... re-calculate power needs
afterwards"): what the placed blocks draw against what the reactors and batteries supply, from the game's
definitions (MW, MWh).

  load(blocks)      {group: MW}: each block at its working rate (OperationalPowerConsumption, RequiredPowerInput or a
                    thruster's MaxPowerConsumption); upgrade modules change a machine's draw as the game's do (each
                    Speed module +100%, each Power Efficiency module x 0.79 ... approximated per machine)
  budget(g, knobs)  the report: steady load, peak (the jump drive charging on top), supply, and the counts the
                    programme should fit: reactors for the peak with a margin, batteries for `reserve_hours` of the
                    steady load (and one jump's charge)

The jump drive charges at its RequiredPowerInput until it holds PowerNeededForJump (MWh): a peak, not a steady
draw. Lights, doors, timers and the like are counted but are small.
"""
import collections
import math

from .lib import sebp

REACTOR = "Reactor/LargeBlockLargeGeneratorWarfare2"
BATTERY = "BatteryBlock/LargeBlockBatteryBlockWarfare2"
GROUPS = {"Refinery": "production", "Assembler": "production", "OxygenGenerator": "life support",
          "AirVent": "life support", "OxygenFarm": "life support", "Gyro": "gyros", "Thrust": "thrust",
          "JumpDrive": "jump drive", "InteriorLight": "lighting", "ReflectorLight": "lighting"}


def draw(b):
    """A block's working draw (MW) from its definition."""
    st = b.d.get("stats") or {}
    for k in ("OperationalPowerConsumption", "MaxPowerConsumption", "RequiredPowerInput"):
        if isinstance(st.get(k), (int, float)):
            if b.type in ("BatteryBlock",):
                return 0.0                                          # a battery's input is charging, not load
            return float(st[k])
    return 0.0


def load(grids):
    """{group: MW} over every grid's blocks, the jump drive apart."""
    out = collections.Counter()
    mods = collections.Counter()
    for gr in grids:
        for b in gr.blocks:
            if b.type == "UpgradeModule":
                mods[b.subtype] += 1
            out[GROUPS.get(b.type, "other")] += draw(b)
    # the machines' modules: each Speed (Productivity) module doubles a machine's draw, each Power Efficiency
    # (Energy) module cuts it to 0.79 of it (the game's effects, per module; spread over the machines)
    machines = sum(1 for gr in grids for b in gr.blocks if b.type in ("Refinery", "Assembler"))
    if machines and out["production"]:
        per = out["production"] / machines
        sp = mods["LargeProductivityModule"] / machines
        ef = mods["LargeEnergyModule"] / machines
        out["production"] = machines * per * (1 + sp) * (0.79 ** ef)
    return out


def budget(grids, knobs=None):
    """The station's budget (the module docstring) and the reactor and battery counts it asks for."""
    kn = dict({"reserve_hours": 2.0, "margin": 1.5, "min_reactors": 2, "min_batteries": 8}, **(knobs or {}))
    ld = load(grids)
    jump_in = jump_store = 0.0
    for gr in grids:
        for b in gr.blocks:
            if b.type == "JumpDrive":
                st = b.d.get("stats") or {}
                jump_in += float(st.get("RequiredPowerInput", 0))
                jump_store += float(st.get("PowerNeededForJump", 0))
    thrust = ld.get("thrust", 0.0)                                 # engines and repulsors at full: a peak
    steady = sum(v for k, v in ld.items() if k not in ("jump drive", "thrust"))
    peak = steady + max(jump_in, thrust)
    r_out = float(sebp.DEFS[REACTOR]["stats"]["MaxPowerOutput"])
    b_cap = float(sebp.DEFS[BATTERY]["stats"]["MaxStoredPower"])
    reactors = max(int(kn["min_reactors"]), int(math.ceil(peak * kn["margin"] / r_out)))
    store = steady * kn["reserve_hours"] + jump_store
    batteries = max(int(kn["min_batteries"]), int(math.ceil(store / b_cap)))
    return {"load_mw": {k: round(v, 3) for k, v in sorted(ld.items())}, "steady_mw": round(steady, 2),
            "thrust_mw": round(thrust, 1),
            "jump_charge_mw": jump_in, "jump_store_mwh": jump_store, "peak_mw": round(peak, 2),
            "reactor_mw": r_out, "reactors": reactors, "supply_mw": reactors * r_out,
            "battery_mwh": b_cap, "reserve_mwh": round(store, 2), "batteries": batteries,
            "knobs": kn}


def summary(rep):
    return ("power: steady %.1f MW (%s), peak %.1f MW with the jump drive charging; %d reactors (%.0f MW), "
            "%d batteries (%.0f MWh for %.1f h and a jump)"
            % (rep["steady_mw"], ", ".join("%s %.2f" % kv for kv in rep["load_mw"].items() if kv[1]),
               rep["peak_mw"], rep["reactors"], rep["supply_mw"], rep["batteries"],
               rep["batteries"] * rep["battery_mwh"], rep["knobs"]["reserve_hours"]))


REPULSOR = "Thrust/GFA_LG_RepulsorSmall"
POSES6 = [("Forward", "Up"), ("Backward", "Up"), ("Left", "Up"), ("Right", "Up"), ("Up", "Forward"), ("Down", "Forward")]


def mass(grids, hull_blocks=()):
    """The blocks' mass (kg): every grid's blocks and the hull's armour still to be placed ([key])."""
    m = 0.0
    for gr in grids:
        for b in gr.blocks:
            m += float(b.d.get("mass") or 0)
    for key in hull_blocks:
        d = sebp.DEFS.get(key)
        m += float((d or {}).get("mass") or 0)
    return m


def repulsors(mass_kg, kn=None):
    """Repulsors a direction for station-keeping: mass x accel over one repulsor's push in space (the mod's 0.667
    effectiveness without air; research/lormar-thrusters.md)."""
    kn = dict({"accel": 0.5, "min": 2}, **(kn or {}))
    from .sketch import _defs
    st = _defs(REPULSOR).get("stats") or {}
    f = float(st.get("ForceMagnitude", 1.8e7)) * float(st.get("EffectivenessAtMinInfluence", 1.0))
    return max(int(kn["min"]), int(math.ceil(mass_kg * float(kn["accel"]) / f)))
