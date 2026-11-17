"""An added airlock's automation (grow.py's airlock compartments: a door in, a door out, an air vent).

No script and no timer: the game's own triggers, each holding up to ten actions a state (a toolbar of 2 slots x 10
pages: even indices the first state, odd the second; MyToolbar.ActivateAllItemsAtSlot, MyEventControllerBlock
.TriggerAction).

  cycle      a sensor in the room and the vent's own actions:
               sensor, someone enters   both doors close, the vent's Depressurize toggles
               sensor, the room empties both doors close
               vent, room full          the inner door opens
               vent, room empty         the outer door opens
  interlock  cycle, and an event controller a door (event 9, door opened), so the two are never open together and the
             vent's mode always matches the door last used (which makes the toggle go the right way):
               inner door opens         the outer door is switched off, the vent pressurizes
               inner door closes        the outer door is switched on
               outer door opens         the inner door is switched off, the vent depressurizes
               outer door closes        the inner door is switched on

A door that's on can always be opened by hand: with the airlock's own tank empty (nothing to fill the room with) or
full (it can't take the room's air: the tank is a buffer, the owner 2026-10-02), the vent's actions never fire, and the
doors work by hand.

The sensor hangs from the ceiling over the way through (the walk passes under it: the III's sensor hangs so). An
event controller is a full block: the two stand on free cells off the way (grow.py sizes the room for them).
The walk model is checked after, and what cuts the walk is taken back.
"""
import xml.etree.ElementTree as ET

import numpy as np

from .. import blueprint
from ..analyze.model import VEC2DIR, defs
from . import furnish
from .skin import cells_of

MODES = ("none", "cycle", "interlock")
DEFAULT = "interlock"
SENSOR = "SensorBlock/LargeBlockSensor"
CONTROLLER = "EventControllerBlock/EventControllerLarge"
NIL = "{http://www.w3.org/2001/XMLSchema-instance}nil"
DOOR_OPENED = 9                      # the event controller's event (EntityComponents.sbc: EventDoorOpened)
MARGIN = 0.5                         # the sensor's field stops this far inside the room's walls, in metres
NEIGH = furnish.NEIGH


def pending(design):
    """The airlock compartments that ask for automation."""
    seen, out = set(), []
    for comp in furnish.grown_compartments(design).values():
        if id(comp) not in seen and comp.get("zone") == "airlock" and comp.get("automation", "none") != "none":
            seen.add(id(comp))
            out.append(comp)
    return out


def _toolbar(items):
    """<Toolbar> of (index, action, block entity id)."""
    tb = ET.Element("Toolbar")
    ET.SubElement(tb, "ToolbarType").text = "Character"
    ET.SubElement(tb, "SelectedSlot", {NIL: "true"})
    slots = ET.SubElement(tb, "Slots")
    for index, action, eid in sorted(items):
        s = ET.SubElement(slots, "Slot")
        ET.SubElement(s, "Index").text = str(index)
        ET.SubElement(s, "Item")
        d = ET.SubElement(s, "Data", {blueprint.XSI: "MyObjectBuilder_ToolbarItemTerminalBlock"})
        ET.SubElement(d, "Action").text = action
        ET.SubElement(d, "BlockEntityId").text = str(eid)
    ET.SubElement(tb, "SlotsGamepad")
    return tb


def _put(e, tag, text):
    x = e.find(tag)
    if x is None:
        x = ET.SubElement(e, tag)
    x.text = text
    return x


def _terminal(e, name):
    _put(e, "CustomName", name)
    for tag, v in (("ShowOnHUD", "false"), ("ShowInTerminal", "true"), ("ShowInToolbarConfig", "true"),
                   ("ShowInInventory", "true"), ("Enabled", "true")):
        if e.find(tag) is None:
            ET.SubElement(e, tag).text = v


def _edit(a, fn):
    e = ET.fromstring(a["xml"])
    fn(e)
    a["xml"] = ET.tostring(e, encoding="unicode")


def _own_id(site, a):
    """A fresh entity id for a block the automation names (a grown door is a copy of another door, id and all)."""
    eid = site.new_eid()
    _edit(a, lambda e: _put(e, "EntityId", eid))
    return eid


def _eid(a):
    return ET.fromstring(a["xml"]).findtext("EntityId")


def _field(site, a, cells):
    """The sensor's field (FieldMin, FieldMax in its own axes, metres from its centre): the room, MARGIN inside its
    walls, so a doorway doesn't count as inside."""
    size = 2.5 if site.size == "Large" else 0.5         # a cell, in metres
    c0 = np.array(a["min"], float)
    lo = (np.min(np.array(sorted(cells), float), axis=0) - c0 - 0.5) * size + MARGIN
    hi = (np.max(np.array(sorted(cells), float), axis=0) - c0 + 0.5) * size - MARGIN
    R = blueprint.block_basis(a["fwd"], a["up"])
    p, q = R.T @ lo, R.T @ hi
    mn = np.minimum(np.minimum(p, q), -0.1)                 # every extent at least 0.1 (the game's least)
    mx = np.maximum(np.maximum(p, q), 0.1)
    return [float(round(v, 2)) for v in mn], [float(round(v, 2)) for v in mx]


def _key(site, family_type, fallback):
    """The design's own block of this type (its style), else the base game's."""
    for a in site.anchors:
        if a["grid"] == site.gi and a["key"].split("/")[0] == family_type and \
                (defs().get(a["key"]) or {}).get("size") == [1, 1, 1]:
            return a["key"]
    return fallback


def automate(site, changes):
    """Wire every airlock compartment that asks for it. Notes and warnings on the site."""
    from .adjust import fix
    up = tuple(int(x) for x in site.u)
    down = VEC2DIR[(-up[0], -up[1], -up[2])]
    hor = [v for v in NEIGH if np.dot(v, up) == 0]
    for comp in pending(site.design):
        mode = comp.get("automation")
        cells = {tuple(c) for c in comp.get("cells") or ()}
        inner = site.occ.get(tuple(comp["door"]))
        outer = site.occ.get(tuple(comp["outer_door"])) if comp.get("outer_door") else None
        vent = next((a for a in site.anchors if a["grid"] == site.gi and a["key"].startswith("AirVent/")
                     and set(cells_of(a)) & cells), None)
        missing = [n for n, a in (("an inner door", inner), ("an outer door", outer), ("an air vent", vent)) if a is None]
        if missing:
            site.warnings.append({"what": "airlock automation", "note": None, "fixes": [
                fix("Add an air vent to the airlock", {"targets": {"air vents": "+1"}}, '--target "air vents=+1"', True)]
                if vent is None else [],
                "text": "airlock automation: the airlock at %s has no %s, so it isn't automated (its doors work by "
                        "hand)" % (tuple(comp["door"]), ", no ".join(m.split(" ", 1)[1] for m in missing))})
            continue
        fronts = {(c[0] + v[0], c[1] + v[1], c[2] + v[2]) for d in (inner, outer) for c in cells_of(d) for v in hor}
        free = [c for c in sorted(cells) if c not in site.occ and c not in site.others]
        centre = np.mean(np.array(sorted(cells), float), axis=0)
        free.sort(key=lambda c: (float(np.abs(np.array(c) - centre).sum()), c))
        if not free:
            site.warn_off(1, 1, "airlock automation", "a sensor on the ceiling of a free cell of the airlock",
                          ["an airlock with more floor"], note="the airlock isn't automated: its doors work by hand")
            continue
        # the way through: the room's cells in line with the two doors; the controllers stand off it, the sensor
        # hangs over it
        d0, d1 = np.array(comp["door"]), np.array(comp["outer_door"])
        way = {c for c in cells if not np.any(np.cross(np.array(c) - d0, d1 - d0))}
        fronts |= way
        off = [c for c in free if c not in fronts]
        ctrl = sorted(off, key=lambda c: (-float(np.abs(np.array(c) - centre).sum()), c))[:2]
        if mode == "interlock" and len(ctrl) < 2:
            tank = bool(comp.get("tank"))
            if comp.get("how") == "hull":                  # cut through the hull: as much as the hull there allows
                site.warn_off(1, 1, "airlock door interlock", "two event controllers (full blocks) on free cells of "
                              "the airlock off the way through",
                              ["thicker hull beside the walk (a longer moulded stretch), or the airlock bolted on"],
                              note="the hull there had %d free cell%s beside the way through; the airlock cycles without "
                                   "the interlock: nothing stops both doors being opened by hand" % (
                                       len(ctrl), "" if len(ctrl) == 1 else "s"))
                mode = "cycle"
        if mode == "interlock" and len(ctrl) < 2:
            tank = bool(comp.get("tank"))
            site.warn_off(1, 1, "airlock door interlock", "two event controllers (full blocks) on free cells of the "
                          "airlock off the way through",
                          ["an airlock with %d cells beside the way through (grown for the interlock: %d cells of "
                           "floor)" % (5 if tank else 3, 10 if tank else 6)],
                          [fix("Grow the airlock to %d cells, so its controllers fit" % (10 if tank else 6),
                               {"grow": dict({"floor": 10 if tank else 6, "side": "auto", "symmetry": "none",
                                              "twin": "spare", "zone": "airlock", "automation": "interlock"},
                                             **({"tank": True} if tank else {}))},
                               "--grow %d:auto:none:spare:airlock --airlock-automation interlock" % (10 if tank else 6),
                               True)],
                          note="the airlock cycles without the interlock: nothing stops both doors being opened by hand")
            mode = "cycle"
        rest = [c for c in free if mode != "interlock" or c not in ctrl]
        order = sorted(rest, key=lambda c: (c not in way, free.index(c))) or free
        # the sensor where the rest of the airlock's free cells stay one (in a one-cell-high airlock it takes a cell
        # of the way: one beside the tank parted the frigate's airlock in two, 2026-11-17); else the first as before
        spots = [next((c for c in order if _joined(set(free) - {c})), order[0])]
        if mode == "interlock":
            # the pair farthest out that leaves the rest of the airlock's free cells one air (a pair walling off a
            # nook made the airlock two air volumes: the frigate's, 2026-11-17)
            far_first = sorted(off, key=lambda c: (-float(np.abs(np.array(c) - centre).sum()), c))
            pick = None
            for i in range(len(far_first)):
                for j in range(i + 1, len(far_first)):
                    pair = [far_first[i], far_first[j]]
                    if spots[0] in pair:
                        continue
                    if _joined(set(free) - set(pair) - {spots[0]}):
                        pick = pair
                        break
                if pick:
                    break
            if pick is None:
                site.warn_off(1, 1, "airlock door interlock", "two event controllers (full blocks) on free cells of "
                              "the airlock off the way through, leaving its air whole",
                              ["an airlock with more floor beside the way through"],
                              note="every place for them walled off part of the airlock: it cycles without the "
                                   "interlock")
                mode = "cycle"
            else:
                spots += pick
        before, blocked0 = furnish._walk_state(site)
        state, mark = site.snapshot(), len(changes)
        olds = {id(a): a["xml"] for a in (inner, outer, vent)}
        placed = _place(site, changes, comp, mode, spots, inner, outer, vent, cells, down, hor)
        after, blocked1 = furnish._walk_state(site)
        own = {c for a in placed for c in cells_of(a)}
        if (before - after) - (own - fronts) or (blocked1 - blocked0):
            # the controllers cut the walk: without them; the sensor too: by hand
            for a in (inner, outer, vent):
                a["xml"] = olds[id(a)]
            site.restore(state)
            del changes[mark:]
            placed = []
            if mode == "interlock":
                placed = _place(site, changes, comp, "cycle", spots[:1], inner, outer, vent, cells, down, hor)
                after, blocked1 = furnish._walk_state(site)
                own = {c for a in placed for c in cells_of(a)}
                if (before - after) - (own - fronts) or (blocked1 - blocked0):
                    for a in (inner, outer, vent):
                        a["xml"] = olds[id(a)]
                    site.restore(state)
                    del changes[mark:]
                    placed = []
            site.warn_off(1, 1, "airlock automation", "the sensor over the way through, the controllers off it",
                          ["an airlock with more floor"],
                          note="the airlock %s" % ("cycles without the door interlock" if placed else
                                                   "isn't automated: its doors work by hand"))
            if not placed:
                continue
            mode = "cycle"
        site.notes.append("the airlock at %s is automated (%s): a sensor at %s%s; the vent opens the inner door when "
                          "the room is full and the outer door when it's empty" % (
                              tuple(comp["door"]), mode, tuple(placed[0]["min"]),
                              ", event controllers at %s and %s locking one door while the other is open" % (
                                  tuple(placed[1]["min"]), tuple(placed[2]["min"])) if mode == "interlock" else ""))


def _joined(cells):
    """Whether cells are one face-joined set (empty: yes)."""
    cells = set(cells)
    if not cells:
        return True
    seed = next(iter(cells))
    seen, todo = {seed}, [seed]
    while todo:
        c = todo.pop()
        for v in NEIGH:
            n = (c[0] + v[0], c[1] + v[1], c[2] + v[2])
            if n in cells and n not in seen:
                seen.add(n)
                todo.append(n)
    return len(seen) == len(cells)


def _place(site, changes, comp, mode, spots, inner, outer, vent, cells, down, hor):
    """The sensor (and the two controllers) at spots, wired to the doors and the vent. The blocks placed."""
    i_id, o_id = _own_id(site, inner), _own_id(site, outer)
    v_id = _eid(vent) or _own_id(site, vent)
    up_name = VEC2DIR[hor[0]]
    out = []

    def block(key, cell, fill):
        a = furnish._place(furnish._template(site, key, vent), key, cell, down, up_name, site, fresh_id=True)
        _edit(a, fill)
        a["order"] = 2_600_000 + len(changes)
        site.add(a, changes)
        out.append(a)
        return a

    def sensor(e):
        _terminal(e, "Airlock Sensor")
        mn, mx = _field(site, {"min": spots[0], "fwd": down, "up": up_name}, cells)
        ET.SubElement(e, "FieldMin", {k: str(v) for k, v in zip("xyz", mn)})
        ET.SubElement(e, "FieldMax", {k: str(v) for k, v in zip("xyz", mx)})
        e.append(_toolbar([(0, "Open_Off", i_id), (2, "Open_Off", o_id), (4, "Depressurize", v_id),
                           (1, "Open_Off", i_id), (3, "Open_Off", o_id)]))
        for tag, v in (("PlaySound", "false"), ("DetectPlayers", "true"), ("DetectFloatingObjects", "false"),
                       ("DetectSmallShips", "false"), ("DetectLargeShips", "false"), ("DetectStations", "false"),
                       ("DetectSubgrids", "false"), ("IsActive", "false"), ("DetectAsteroids", "false"),
                       ("DetectOwner", "true"), ("DetectFriendly", "true"), ("DetectNeutral", "true"),
                       ("DetectEnemy", "false")):
            ET.SubElement(e, tag).text = v

    block(_key(site, "SensorBlock", SENSOR), spots[0], sensor)

    def vent_actions(e):
        _put(e, "CustomName", "Airlock Vent")
        _put(e, "IsDepressurizing", "false")
        for tag in ("Toolbar", "OnFullAction", "OnEmptyAction"):
            for x in e.findall(tag):
                e.remove(x)
        e.append(_toolbar([(0, "Open_On", i_id), (1, "Open_On", o_id)]))
    _edit(vent, vent_actions)

    if mode == "interlock":
        for name, cell, watched, other, depress in (("Airlock Inner Interlock", spots[1], i_id, o_id, "Depressurize_Off"),
                                                    ("Airlock Outer Interlock", spots[2], o_id, i_id, "Depressurize_On")):
            def controller(e, name=name, watched=watched, other=other, depress=depress):
                _terminal(e, name)
                e.append(_toolbar([(0, "OnOff_Off", other), (2, depress, v_id), (1, "OnOff_On", other)]))
                ET.SubElement(e, "Threshold").text = "0"
                ET.SubElement(e, "ANDGate").text = "false"
                ET.SubElement(e, "SelectedEvent").text = str(DOOR_OPENED)
                ET.SubElement(ET.SubElement(e, "SelectedBlocks"), "long").text = str(watched)
                ET.SubElement(e, "ConditionInvert").text = "false"
            block(_key(site, "EventControllerBlock", CONTROLLER), cell, controller)
    return out
