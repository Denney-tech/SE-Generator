"""The systems stage: what a design provides, and the targets a build must meet (plan, "Targets and
flexibility").

  measure(design, anchors) -> {target: value}      what these blocks provide, in the design's frame
  targets(design, spec) -> {target: wanted value}  the source's values, changed by a user's spec

Targets (units):
  accel.<dir>        acceleration the thrusters give in each direction of the design's frame (m/s², on
                     the design's mass: every block but docked craft); dir: forward back left right up down
  thrust.<dir>       the same as force (N), per direction
  thrusters.<dir>.<type>   thrusters of a type pushing a direction (count; type: ion, hydrogen, atmospheric): an
                     absolute pin ("exactly 2 hydrogen") the acceleration targets then fill around
  power              generation (MW: reactors, hydrogen engines, solar, wind; batteries' output counted apart)
  storage            battery capacity (MWh)
  h2, o2             tank capacity (L)
  cargo              cargo container volume (m³: the game's inventory components, EntityComponents.sbc)
  turrets, weapons   turrets and fixed weapons (count)
  drills, welders, grinders, refineries, assemblers, crew   (count; crew: cryo chambers, beds, seats that fly)
  kitchens, food processors, farms, irrigation, beds, bathrooms   (count: facilities, furnished into their zones)
A spec changes a target relative ("x1.5", "+20%", "+2", "-1") or absolute ("=12.5" in the target's unit);
symmetry (on by default) makes additions and removals come in mirrored pairs.
"""
import os
import re
import xml.etree.ElementTree as ET

import numpy as np

from .. import paths
from ..analyze.model import defs, lib
from ..analyze.shell import ship_axes, ship_dir
from ..lib import armorfit

DIRS6 = ("forward", "back", "left", "right", "up", "down")
COUNTS = {"turrets": lambda k, t, e: e.get("family") in ("turrets", "interior turrets"),
          "weapons": lambda k, t, e: e.get("family") in ("fixed guns", "launchers"),
          "drills": lambda k, t, e: t == "Drill", "welders": lambda k, t, e: t == "ShipWelder",
          "grinders": lambda k, t, e: t == "ShipGrinder", "refineries": lambda k, t, e: t == "Refinery",
          "assemblers": lambda k, t, e: t == "Assembler",
          "crew": lambda k, t, e: t == "CryoChamber" or "Bed" in k or
          (t == "Cockpit" and (defs().get(k) or {}).get("stats", {}).get("EnableShipControl", True)),
          # facilities (the crew complement's; furnish.py places them in their zones)
          "kitchens": lambda k, t, e: e.get("family") == "kitchen",
          "food processors": lambda k, t, e: e.get("family") == "food processors",
          "farms": lambda k, t, e: e.get("family") == "farms",                 # planters are decor, not farms
          "irrigation": lambda k, t, e: e.get("family") == "irrigation",
          # beds and cryo pods apart (the complement's tiers weigh them apart: a bed and a pod each, or pods only)
          "beds": lambda k, t, e: e.get("family") == "beds and cryo" and "Bed" in k,
          "cryo pods": lambda k, t, e: e.get("family") == "beds and cryo" and "Bed" not in k,
          "bathrooms": lambda k, t, e: e.get("family") == "bathrooms",
          "farm plots": lambda k, t, e: "FarmPlot" in k, "planters": lambda k, t, e: e.get("family") == "planters",
          "algae farms": lambda k, t, e: "AlgaeFarm" in k, "oxygen farms": lambda k, t, e: t == "OxygenFarm",
          "solar panels": lambda k, t, e: t == "SolarPanel",
          # more room kinds' furnishings (furnish.FAMILIES, KEY_HAS)
          "medical rooms": lambda k, t, e: k.startswith("MedicalRoom/LargeMedicalRoom"),
          "refill stations": lambda k, t, e: "RefillStation" in k,
          "survival kits": lambda k, t, e: e.get("family") == "survival kits",
          "desks": lambda k, t, e: e.get("family") == "desks",
          "couches": lambda k, t, e: e.get("family") == "couches",
          "entertainment": lambda k, t, e: e.get("family") == "entertainment",
          "consoles": lambda k, t, e: e.get("family") == "command furniture",
          "lab benches": lambda k, t, e: e.get("family") == "laboratory decor",
          "lab equipment": lambda k, t, e: e.get("family") == "lab screens and billboards" and "Lab" in k,
          "food dispensers": lambda k, t, e: e.get("family") == "food dispensers",
          "lockers": lambda k, t, e: e.get("family") == "inset storage" and "Locker" in k,
          "interior turrets": lambda k, t, e: e.get("family") == "interior turrets",
          "air vents": lambda k, t, e: t == "AirVent"}
_INV = None


def inventory_volumes():
    """{Type/Subtype: m³} of the game's inventory components (cargo containers and the like)."""
    global _INV
    if _INV is None:
        _INV = {}
        p = os.path.join(os.path.dirname(paths.GAME_DATA.rstrip("\\/")), "Data", "EntityComponents.sbc")
        if not os.path.exists(p):
            p = os.path.join(paths.GAME_DATA, "EntityComponents.sbc")
        if os.path.exists(p):
            for c in ET.parse(p).getroot().iter("EntityComponent"):
                if not (c.get("{http://www.w3.org/2001/XMLSchema-instance}type") or "").endswith("InventoryComponentDefinition"):
                    continue
                sub = c.findtext("Id/SubtypeId") or ""
                size = c.find("Size")
                vol = c.findtext("Volume")
                if size is not None:
                    v = float(size.get("x", 0)) * float(size.get("y", 0)) * float(size.get("z", 0))
                elif vol:
                    v = float(vol)
                else:
                    continue
                _INV[sub] = v
    return _INV


def _frame(design):
    f, u, r = ship_axes(design["plan"]["frame"])
    return f, u, r


THRUST_TYPES = ("ion", "hydrogen", "atmospheric")      # the game's ThrusterType values, lower case


def measure(design, anchors):
    f, u, r = _frame(design)
    main_grids = {g["index"] for g in design["grids"] if g["role"] != "docked"}
    out = {"thrust." + d: 0.0 for d in DIRS6}
    out.update({"thrusters.%s.%s" % (d, t): 0 for d in DIRS6 for t in THRUST_TYPES})
    by_type = {}
    mass = power = storage = h2 = o2 = cargo = 0.0
    counts = {k: 0 for k in COUNTS}
    inv = inventory_volumes()
    for a in anchors:
        if a["grid"] not in main_grids:
            continue
        key = a["key"]
        t, sub = key.split("/", 1)
        d = defs().get(key) or {}
        st = d.get("stats", {})
        mass += float(d.get("mass") or 0)
        e = lib().get(key, {})
        for name, test in COUNTS.items():
            if test(key, t, e):
                counts[name] += 1
        if t == "Thrust":
            push = -np.array(armorfit.DIRS[a["fwd"]])       # the flame leaves the block's Front: it pushes the other way
            dname = ship_dir(push, f, u, r)
            fm = float(st.get("ForceMagnitude", 0))
            out["thrust." + dname] += fm
            kind = st.get("ThrusterType", "Ion")
            out["thrusters.%s.%s" % (dname, kind.lower())] = out.get("thrusters.%s.%s" % (dname, kind.lower()), 0) + 1
            by_type.setdefault(dname, {}).setdefault(kind, 0.0)
            by_type[dname][kind] += fm
        if t in ("Reactor", "HydrogenEngine", "SolarPanel", "WindTurbine"):
            power += float(st.get("MaxPowerOutput", 0))
        if t == "BatteryBlock":
            storage += float(st.get("MaxStoredPower", 0))
        if t == "OxygenTank":
            cap = float(st.get("Capacity", 0))
            if "Hydrogen" in (st.get("StoredGasId") or "") or "Hydrogen" in sub:
                h2 += cap
            else:
                o2 += cap
        if t == "CargoContainer":
            cargo += inv.get(sub, 0.0) or float(st.get("InventoryMaxVolume") or 0)
    for dname in DIRS6:
        out["accel." + dname] = out["thrust." + dname] / (mass * 1.0) if mass else 0.0
    out.update({"mass": mass, "power": power, "storage": storage, "h2": h2, "o2": o2, "cargo": cargo})
    out.update(counts)
    out["thrust_types"] = by_type
    return out


SPEC = re.compile(r"^(?P<op>x|\*|\+|-|=)?(?P<num>[0-9.]+)(?P<pct>%)?$")


def apply(value, spec):
    """A target from the source's value and a spec: x1.5, +20%, +2, -1, =12.5."""
    m = SPEC.match(spec.strip())
    if not m:
        raise ValueError("a target is x1.5, +20%%, +2, -1 or =12.5, not %r" % spec)
    op, num, pct = m.group("op") or "=", float(m.group("num")), m.group("pct")
    if op in ("x", "*"):
        return value * num
    if op == "=":
        return num
    delta = value * num / 100.0 if pct else num
    return value + delta if op == "+" else value - delta


def targets(design, spec=None):
    """{target: (source value, wanted value)} for every target a spec changes."""
    src = design.get("systems") or measure(design, design["anchors"])
    if any(k not in src for k in spec or {}):
        src = measure(design, design["anchors"])          # a design cached before a target existed
    out = {}
    for k, s in (spec or {}).items():
        if k not in src or k == "thrust_types":
            raise ValueError("unknown target %r (known: %s)" % (k, ", ".join(sorted(x for x in src if x != "thrust_types"))))
        out[k] = (src[k], apply(src[k], s))
    return out


def measure_file(bp_path, design):
    """What a built blueprint provides, in its design's frame (the build's own blocks, read back)."""
    from ..analyze import model as model_mod
    m = model_mod.Model(bp_path)
    main = m.main
    anchors = []
    for gi, g in enumerate(m.grids):
        if g is not main and g.parent is None:
            continue                                   # docked craft don't count
        for b in g.blocks:
            anchors.append({"grid": gi if g is not main else next(x["index"] for x in design["grids"] if x["role"] == "main"),
                            "key": b.key, "fwd": b.fwd, "up": b.up, "min": [int(v) for v in b.min]})
    return measure(design, anchors)


UNITS = {"accel": "m/s²", "thrust": "N", "power": "MW", "storage": "MWh", "h2": "L", "o2": "L", "cargo": "m³", "mass": "kg"}


def rows(m):
    """The targets a user can set, with their source values and units (the viewer's table)."""
    out = []
    for d in DIRS6:
        out.append({"target": "accel." + d, "value": m["accel." + d], "unit": "m/s²", "group": "thrust"})
    for k, g in (("power", "power"), ("storage", "power"), ("h2", "gas"), ("o2", "gas"), ("cargo", "cargo")):
        out.append({"target": k, "value": m[k], "unit": UNITS[k], "group": g})
    for k in COUNTS:
        out.append({"target": k, "value": m[k], "unit": "", "group": "count"})
    return out


def text(m):
    lines = ["mass %.1f t" % (m["mass"] / 1000.0),
             "accel (m/s²): " + ", ".join("%s %.2f" % (d, m["accel." + d]) for d in DIRS6),
             "power %.2f MW, batteries %.1f MWh, H2 %.0f L, O2 %.0f L, cargo %.1f m³" % (
                 m["power"], m["storage"], m["h2"], m["o2"], m["cargo"]),
             "counts: " + ", ".join("%s %d" % (k, m[k]) for k in COUNTS)]
    return "\n".join(lines)
