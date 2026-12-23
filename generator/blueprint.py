"""Reading any blueprint (bp.sbc) or prefab (Data/Prefabs/*.sbc) into a neutral model.

  Model:  {name, author, grids: [grid]}
  grid:   {name, size (metres per cell: 2.5 or 0.5), static, pos, R (3x3, grid axes in the first grid's
           frame), blocks: [block], groups {name: [block min cell]}}
  block:  {key "Type/Subtype", type, subtype, min (cell), fwd, up, colour (ColorMaskHSV) or None, name,
           skin, eid, top (a mechanical base's TopBlockId), enabled, items [(type, subtype, amount)],
           sorter {whitelist, drain, ids, types} (sorters only), actions [(target eid or group, action)],
           slots [(slot, target, action)], trigger (an event controller's event, watched blocks, threshold, AND
           gate, invert; a timer's delay; a sensor's field and what it detects)
           (toolbar slots of sensors, timers, buttons, event controllers ...)}

Grids other than the first are placed relative to the first by their saved world pose, so sub-grids
(turrets, rigs, wheels) sit where the game has them. Parsed with a real XML parser: an empty subtype
(`<SubtypeName />`, e.g. the O2/H2 generator) is kept.
"""
import os
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

XSI = "{http://www.w3.org/2001/XMLSchema-instance}type"
DIRS = {"Forward": (0, 0, -1), "Backward": (0, 0, 1), "Left": (-1, 0, 0), "Right": (1, 0, 0),
        "Up": (0, 1, 0), "Down": (0, -1, 0)}


def block_basis(fwd, up):
    """Columns: the block's local X (Right), Y (Up), Z (Backward) in grid axes."""
    f = np.array(DIRS[fwd], float)
    u = np.array(DIRS[up], float)
    r = np.cross(f, u)
    return np.column_stack([r, u, -f])


def _vec(e, default=(0.0, 0.0, 0.0)):
    if e is None:
        return np.array(default, float)
    return np.array([float(e.get(k, 0)) for k in ("x", "y", "z")])


def _own(e, tag):
    """The element's descendants named tag, without reading into a projector's saved blueprint
    (ProjectedGrids holds whole grids, with their own inventories and toolbars)."""
    for c in e:
        if c.tag.startswith("Projected"):
            continue
        if c.tag == tag:
            yield c
        yield from _own(c, tag)


def _items(b):
    """Every inventory item the block holds: [(type, subtype, amount)]."""
    out = []
    for it in _own(b, "MyObjectBuilder_InventoryItem"):
        pc = it.find("PhysicalContent")
        if pc is None:
            continue
        try:
            amount = float(it.findtext("Amount") or 1)
        except ValueError:
            amount = 1.0
        out.append((pc.get(XSI, "").replace("MyObjectBuilder_", ""), pc.findtext("SubtypeName") or "", amount))
    return out


def _actions(b):
    """Toolbar slots that act on blocks or groups: [(entity id or 'group:<name>', action)]."""
    out = []
    for d in _own(b, "Data"):
        kind = d.get(XSI, "")
        act = d.findtext("_Action") or d.findtext("Action") or ""
        if kind.endswith("ToolbarItemTerminalBlock"):
            out.append((d.findtext("BlockEntityId"), act))
        elif kind.endswith("ToolbarItemTerminalGroup"):
            out.append(("group:" + (d.findtext("GroupName") or ""), act))
    return out


def _slots(b):
    """Toolbar slots that act on blocks or groups, with their slot (0-based): [(slot, target, action)]. A sensor's
    and an event controller's slot 0 runs when its condition starts, slot 1 when it ends; a timer runs them all."""
    out = []
    for slot in _own(b, "Slot"):
        d = slot.find("Data")
        if d is None:
            continue
        kind = d.get(XSI, "")
        act = d.findtext("_Action") or d.findtext("Action") or ""
        at = int(slot.findtext("Index") or 0)
        if kind.endswith("ToolbarItemTerminalBlock"):
            out.append((at, d.findtext("BlockEntityId"), act))
        elif kind.endswith("ToolbarItemTerminalGroup"):
            out.append((at, "group:" + (d.findtext("GroupName") or ""), act))
    return out


def _num(b, tag, default):
    v = b.findtext(tag)
    try:
        return float(v) if v is not None else default
    except ValueError:
        return default


def _wheel(b):
    """A suspension's settings as MyMotorSuspension.Init reads them (0..1 where the terminal shows a percentage):
    power max(Power, PowerNew); strength min(Strength, StrengthNew); friction FrictionNew, else from the old Friction
    (under 0.8: 0.05, else 0.5); speed limit (km/h, 0..360); height (m); steering and propulsion on or off, inverted;
    the max steer angle (rad); brakes, air shocks; propulsion and steering overrides."""
    clamp = lambda v: max(0.0, min(1.0, v))
    fn = b.findtext("FrictionNew")
    return {"steering": b.findtext("Steering") != "false", "propulsion": b.findtext("Propulsion") != "false",
            "invert_steer": b.findtext("InvertSteer") == "true", "invert_propulsion": b.findtext("InvertPropulsion") == "true",
            "power": clamp(max(_num(b, "Power", 0.2), _num(b, "PowerNew", 0.6))),
            "strength": clamp(min(_num(b, "Strength", 0.06), _num(b, "StrengthNew", 0.1))),
            "friction": clamp(float(fn) if fn is not None else (0.05 if _num(b, "Friction", 2.8) / 4 < 0.2 else 0.5)),
            "speed_limit_kmh": max(0.0, min(360.0, _num(b, "SpeedLimit", 180.0))),
            "height": _num(b, "Height", -0.458), "max_steer": _num(b, "MaxSteerAngle", 0.349066),
            "brakes": b.findtext("BrakingEnabled") != "false", "air_shock": b.findtext("AirShockEnabled") != "false",
            "propulsion_override": _num(b, "PropulsionOverride", 0.0), "steering_override": _num(b, "SteeringOverride", 0.0)}


# blocks whose settings say what a grid is for (analyze/passes/roomless.py): control, autopilot, AI, payload, signal,
# how it parts from another grid
CONFIG_TYPES = {"RemoteControl", "Cockpit", "CryoChamber", "Warhead", "MyProgrammableBlock", "Beacon", "RadioAntenna",
                "LaserAntenna", "ShipMergeBlock", "ShipConnector", "Parachute", "Decoy", "OffensiveCombatBlock",
                "DefensiveCombatBlock", "FlightMovementBlock", "BasicMissionBlock", "PathRecorderBlock",
                "EmotionControllerBlock", "TurretControlBlock", "SearchlightBlock", "Gyro", "TimerBlock"}
NOISE = {"SubtypeName", "EntityId", "Owner", "BuiltBy", "ShareMode", "ShowOnHUD", "ShowInTerminal",
         "ShowInToolbarConfig", "ShowInInventory", "NumberInGrid", "ColorMaskHSV", "SkinSubtypeId", "Min",
         "BlockOrientation", "IntegrityPercent", "BuildPercent", "CustomName", "ComponentContainer", "Toolbar",
         "BuildToolbar", "Program", "Storage", "Inventory", "ConstructionInventory"}
SCRIPT_WORDS = ("missile", "torpedo", "guidance", "warhead", "target", "lidar", "raycast", "drone", "swarm",
                "autopilot", "waypoint", "dock", "turret", "airlock", "inventory", "mining", "miner")


def _config(b, t):
    """A block's simple settings (its leaf elements, the noise aside): a remote control's autopilot, an AI block's
    targeting, a warhead's arming, a beacon's range ... ; for a programmable block the script's size and the telling
    words in it (SCRIPT_WORDS), never the script; a remote control's waypoints counted."""
    if t not in CONFIG_TYPES:
        return None
    out = {}
    for c in b:
        if c.tag in NOISE or len(c):
            continue
        if c.text is not None and len(c.text) <= 80:
            out[c.tag] = c.text
    if t == "RemoteControl":
        out["waypoints"] = sum(1 for _ in b.iter("MyObjectBuilder_AutopilotWaypoint"))
    if t == "MyProgrammableBlock":
        code = (b.findtext("Program") or "")
        low = code.lower()
        out["script_chars"] = len(code)
        out["script_words"] = [w for w in SCRIPT_WORDS if w in low]
    return out


def _trigger(b, t):
    """An automation block's settings: what starts it (analyze/passes/automation.py reads them)."""
    if t == "EventControllerBlock":
        return {"event": int(b.findtext("SelectedEvent") or 0),
                "watched": [x.text for x in (b.find("SelectedBlocks") or [])],
                "threshold": float(b.findtext("Threshold") or 0), "and": b.findtext("ANDGate") == "true",
                "invert": b.findtext("ConditionInvert") == "true"}
    if t == "TimerBlock":
        return {"delay_ms": float(b.findtext("Delay") or 0), "silent": b.findtext("Silent") == "true"}
    if t == "SensorBlock":
        lo, hi = b.find("FieldMin"), b.find("FieldMax")
        size = ([abs(float(hi.get(k, 0)) - float(lo.get(k, 0))) for k in "xyz"] if lo is not None and hi is not None
                else None)
        return {"field": size, "min": [float(lo.get(k, 0)) for k in "xyz"] if lo is not None else None,
                "max": [float(hi.get(k, 0)) for k in "xyz"] if hi is not None else None,
                "detects": sorted(x.tag[6:].lower() for x in b if x.tag.startswith("Detect") and x.text == "true")}
    return None


def read(path):
    """The model of a bp.sbc, a prefab .sbc, a zip holding one (a legacy Workshop .bin), or a binary
    .sbcB5 of any of them (auto-converted: convert.py). A prefab file holding several prefabs is read one
    prefab at a time: `file.sbc#PrefabName`, else its first."""
    from . import convert
    want = None
    if "#" in os.path.basename(path):
        path, want = path.rsplit("#", 1)
    if want and convert.detect(path) == "world":
        path, want = convert.world_group(path, want), None
    else:
        path = convert.readable(path)
    if zipfile.is_zipfile(path):
        z = zipfile.ZipFile(path)
        name = next(n for n in z.namelist() if n.lower().endswith(".sbc"))
        root = ET.fromstring(z.read(name))
    else:
        root = ET.parse(path).getroot()
    holder = root.find(".//ShipBlueprint")
    if holder is None:
        prefabs = list(root.iter("Prefab"))
        holder = next((pf for pf in prefabs if want and convert.prefab_id(pf) == want), prefabs[0] if prefabs else None)
        if want and (holder is None or convert.prefab_id(holder) != want):
            raise ValueError("no prefab %s in %s" % (want, path))
    name = author = ""
    if holder is not None:
        i = holder.find("Id")
        name = (i.get("Subtype") if i is not None and i.get("Subtype") else ((i.findtext("SubtypeId") or "").strip() if i is not None else "")) or ""
        author = holder.findtext("DisplayName") or ""
    grids = []
    raw = list((holder if holder is not None else root).iter("CubeGrid"))
    base = None
    for g in raw:
        po = g.find("PositionAndOrientation")
        pos = _vec(po.find("Position")) if po is not None else np.zeros(3)
        fwd = _vec(po.find("Forward"), (0, 0, -1)) if po is not None else np.array([0.0, 0, -1])
        up = _vec(po.find("Up"), (0, 1, 0)) if po is not None else np.array([0.0, 1, 0])
        if np.linalg.norm(fwd) < 0.5 or np.linalg.norm(up) < 0.5:
            fwd, up = np.array([0.0, 0, -1]), np.array([0.0, 1, 0])
        fwd, up = fwd / np.linalg.norm(fwd), up / np.linalg.norm(up)
        Rw = np.column_stack([np.cross(fwd, up), up, -fwd])       # grid axes in world
        if base is None:
            base = (pos, Rw)
        R = base[1].T @ Rw
        rel = base[1].T @ (pos - base[0])
        size = 0.5 if (g.findtext("GridSizeEnum") or "Large") == "Small" else 2.5
        blocks = []
        cb = g.find("CubeBlocks")
        for b in (cb if cb is not None else []):
            t = b.get(XSI, "MyObjectBuilder_CubeBlock").replace("MyObjectBuilder_", "")
            st = b.findtext("SubtypeName") or ""
            mn = b.find("Min")
            m = tuple(int(round(float(mn.get(k, 0)))) for k in "xyz") if mn is not None else (0, 0, 0)
            o = b.find("BlockOrientation")
            f, u = (o.get("Forward", "Forward"), o.get("Up", "Up")) if o is not None else ("Forward", "Up")
            c = b.find("ColorMaskHSV")
            col = tuple(float(c.get(k, 0)) for k in "xyz") if c is not None else None
            blk = {"key": "%s/%s" % (t, st), "type": t, "subtype": st, "min": m, "fwd": f, "up": u,
                   "colour": col, "name": b.findtext("CustomName"), "skin": b.findtext("SkinSubtypeId"),
                   "build": float(b.findtext("BuildPercent") or 1.0),
                   "piston": float(b.findtext("CurrentPosition")) if b.find("CurrentPosition") is not None else None,
                   "limits": ((float(b.findtext("MinLimit")) if b.find("MinLimit") is not None else None,
                               float(b.findtext("MaxLimit")) if b.find("MaxLimit") is not None else None)
                              if t in ("PistonBase", "ExtendedPistonBase") else None),
                   # a rotor's or hinge's angles (radians): min, max, now, whether the limits hold (lifts.py: arcs)
                   "angles": ((float(b.findtext("MinAngle") or "nan"), float(b.findtext("MaxAngle") or "nan"),
                               float(b.findtext("CurrentAngle") or 0), b.findtext("LimitsActive") == "true")
                              if t in ("MotorStator", "MotorAdvancedStator") else None),
                   "aim": ((float(b.findtext("Rotation") or 0), float(b.findtext("Elevation") or 0))
                           if b.find("Rotation") is not None or b.find("Elevation") is not None else None),
                   "door": (max(0.0, float(b.findtext("Opening") or 0)) if t == "Door"
                            else float(b.findtext("CurrOpening") or 0) if t in ("AirtightHangarDoor", "AirtightSlideDoor")
                            else None),
                   "eid": b.findtext("EntityId"), "top": b.findtext("TopBlockId"),
                   "enabled": b.findtext("Enabled") != "false", "items": _items(b), "actions": _actions(b),
                   "slots": _slots(b), "trigger": _trigger(b, t), "config": _config(b, t)}
            if t == "ConveyorSorter":
                blk["sorter"] = {"whitelist": b.findtext("IsWhiteList") == "true", "drain": b.findtext("DrainAll") == "true",
                                 "ids": ["%s/%s" % (i.get("Type", "").replace("MyObjectBuilder_", ""), i.get("Subtype", ""))
                                         for i in _own(b, "Id") if i.get("Type")] if b.find("DefinitionIds") is not None else [],
                                 "types": [x.text for x in b.find("DefinitionTypes") or []]}
            if t == "MotorSuspension":                         # a wheel's settings, read as the game reads them
                blk["wheel"] = _wheel(b)
            from . import screens                              # its saved screens (LCDs, cockpits, consoles)
            sc = screens.saved(b, t)
            if sc:
                blk["screen"] = sc
            if t == "BatteryBlock":                            # charge held, and its mode (1: recharge only)
                try:
                    blk["stored"] = float(b.findtext("CurrentStoredPower") or 0)
                except ValueError:
                    blk["stored"] = 0.0
                cm = (b.findtext("ChargeMode") or "0").strip()
                blk["charge_mode"] = {"Auto": 0, "Recharge": 1, "Discharge": 2}.get(cm, int(cm) if cm.isdigit() else 0)
            if t == "OxygenTank":                              # its fill (emissive.py: the tank's bars)
                try:
                    blk["filled"] = float(b.findtext("FilledRatio") or 0)
                except ValueError:
                    blk["filled"] = 0.0
                blk["stockpile"] = b.findtext("IsStockpiling") == "true"
            if b.find("Intensity") is not None and b.find("Falloff") is not None:   # a light: colour and intensity
                try:
                    blk["light"] = [float(b.findtext(c_) or 1) for c_ in ("ColorRed", "ColorGreen", "ColorBlue")] + [
                        float(b.findtext("Intensity"))]
                except ValueError:
                    pass
            if t == "ButtonPanel":                             # its assigned buttons (emissive.py: their colours)
                tb = b.find("Toolbar")
                blk["buttons"] = sorted(int(sl.findtext("Index") or 0) for sl in (tb.iter("Slot") if tb is not None else [])
                                        if sl.find("Data") is not None)
            if t == "AirVent":                                 # set to draw the air out of its room
                blk["depressurize"] = b.findtext("IsDepressurizing") == "true"
            if b.findtext("IsMainCockpit") == "true":          # the seat the builder set to fly the grid
                blk["main"] = True
            blocks.append(blk)
        groups = {}
        bg = g.find("BlockGroups")
        for grp in (bg if bg is not None else []):
            groups[grp.findtext("Name") or ""] = [tuple(int(v.findtext(k) or 0) for k in "XYZ") for v in grp.iter("Vector3I")]
        grids.append({"name": g.findtext("DisplayName") or "", "size": size, "static": g.findtext("IsStatic") == "true",
                      "pos": rel, "R": R, "blocks": blocks, "groups": groups})
    return {"name": name, "author": author, "path": path, "grids": grids}


def instances(model, defs, skip=(), look=None):
    """Every block's placement in the first grid's frame: {key: [(3x4 matrix as 12 floats, rgb, grid size, paint)]}.
    The matrix maps the block's mesh (model-offset applied, metres) into the first grid's frame; paint is the raw
    ColorMaskHSV the game's shader colourises with (unpainted blocks: the game's default grey), then the skin.
    look(block) may draw a block as another model: (model key, (fwd, up), model offset), e.g. a construction stage
    (appearance.py); its key then groups it."""
    from .paint import hsv_to_rgb
    out = {}
    for g in model["grids"]:
        S = g["size"]
        for b in g["blocks"]:
            if id(b) in skip:                        # drawn otherwise (armour as tiles: armor.py)
                continue
            d = defs.get(b["key"])
            size = np.array(d["size"], float) if d else np.ones(3)
            Rb = block_basis(b["fwd"], b["up"])
            ext = np.abs(Rb) @ size
            centre = (np.array(b["min"], float) + (ext - 1) / 2.0) * S
            other = look(b) if look else None
            key = b["key"]
            if other:
                key, (f, u), off = other
                Rb = block_basis(f, u)
                centre = centre + Rb @ np.asarray(off, float)
            M = g["R"] @ Rb
            T = g["R"] @ centre + g["pos"]
            mat = [M[0, 0], M[0, 1], M[0, 2], T[0], M[1, 0], M[1, 1], M[1, 2], T[1], M[2, 0], M[2, 1], M[2, 2], T[2]]
            rgb = hsv_to_rgb(b["colour"]) if b["colour"] is not None else (0.6, 0.6, 0.6)
            hsv = b["colour"] if b["colour"] is not None else (0.0, -1.0, 0.0)
            out.setdefault(key, []).append(([round(float(v), 4) for v in mat], [round(float(v), 3) for v in rgb], S,
                                            [round(float(v), 4) for v in hsv], b.get("skin") or "", b))
    return out


def file_of(path):
    """The file of a found path: a "#Name" after the file's name (a prefab or a world's group) taken off. A folder's
    name may hold a "#" too, so only the last part is split."""
    head, name = os.path.split(path)
    return os.path.join(head, name.rsplit("#", 1)[0]) if "#" in name else path


def find(src):
    """A source: 'corpus:<workshop id>' (subscribed), 'sample:<workshop id>' (the extra sample in build/sample),
    'modded:<workshop id>' (a blueprint that needs mods, with them: mods.fetch),
    'game:<prefab>' (a game prefab converted into build/game), 'local:<blueprint folder>', or 'file:<path>' / a
    path to any file with grids (auto-converted: convert.py; a prefab in a multi-prefab file as path#Name)."""
    from . import paths
    if src.startswith("corpus:"):
        d = os.path.join(paths.WORKSHOP, src.split(":", 1)[1])
        for f in os.listdir(d):
            if f.lower() == "bp.sbc":
                return os.path.join(d, f)
        for f in os.listdir(d):
            if f.lower() == "bp.sbcb5":                        # the binary only (auto-converted: convert.py)
                return os.path.join(d, f)
        for f in os.listdir(d):
            if f.endswith("_legacy.bin"):
                return os.path.join(d, f)
        raise FileNotFoundError("no blueprint in %s" % d)
    if src.startswith("sample:"):
        return os.path.join(paths.SAMPLE, src.split(":", 1)[1], "bp.sbc")
    if src.startswith("modded:"):                          # a blueprint that needs mods, kept by mods.fetch
        from . import mods
        return os.path.join(mods.MODDED, src.split(":", 1)[1], "bp.sbc")
    if src.startswith("game:"):
        return os.path.join(paths.GAME_PREFABS, src.split(":", 1)[1], "bp.sbc")
    if src.startswith("file:"):
        return src.split(":", 1)[1]
    if src.startswith("local:"):
        return os.path.join(paths.LOCAL_BLUEPRINTS, src.split(":", 1)[1], "bp.sbc")
    return src
