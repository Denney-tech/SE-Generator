"""The airlock automation pass: what each airlock's automation is set to do, from the blocks' settings, not their
presence (the owner, 2026-10-15: "Those blocks aren't indicators themselves, but must be configured in some way to
automate the airlocks. Make sure we're checking what block settings are set").

For each airlock (networks.automation: a sealed room of its own air with an outer door and a different inner one),
its parts are its outer doors, inner doors and the air vents in it. The commands are every toolbar slot, on any block,
that acts on a part (or on a group holding one), followed through timers: a slot that starts a timer (Start,
TriggerNow) runs that timer's slots, after its delay (Start) or at once (TriggerNow). What starts a command:
  button        a button panel's, a seat's or a cockpit's toolbar, a control panel ...: a person, by hand
  sensor        its field (metres) and what it detects (players, ships ...); slot 0 runs when something enters,
                slot 1 when the field empties
  event         an event controller: its event (the game's list, SEOffline dump-events: 9 is a door opened), the
                blocks it watches (whether they're this airlock's parts), threshold, AND gate, invert; slot 0 runs
                when the condition starts, slot 1 when it ends
  timer         a timer no other block starts (it runs only when someone starts it from the terminal)
What the commands do (works):
  cycles        a trigger both switches a vent (Depressurize on, off or toggled) and opens or closes a door
  vent          a vent is switched, but no door with it
  interlock     an event watching one of the airlock's doors acts on another of its doors (closes it, or turns it
                off: a locked door); or a sensor or button that opens one door closes or turns off the other
  auto close    a door is closed by a delayed timer (a timer started, then closing it)
  door buttons  doors are opened or closed by hand only
  manual        no block's settings act on its parts
  The trigger kinds and works are hypotheses (kind "airlock automation", subject the room), and the plan's airlock
  areas keep them.
"""
import collections

from . import analysis_pass, hyp

DOORS = {"Door", "AdvancedDoor", "AirtightSlideDoor", "AirtightHangarDoor"}
TIMER_RUN = {"Start": True, "TriggerNow": False}             # action -> waits its delay
DOOR_ACTIONS = {"Open": "toggle", "Open_On": "open", "Open_Off": "close", "OnOff": "power toggle",
                "OnOff_On": "power on", "OnOff_Off": "power off"}
VENT_ACTIONS = {"Depressurize": "toggle", "Depressurize_On": "depressurize", "Depressurize_Off": "pressurize",
                "OnOff": "power toggle", "OnOff_On": "power on", "OnOff_Off": "power off"}
MANUAL = {"ButtonPanel", "Cockpit", "CryoChamber", "RemoteControl", "TerminalBlock"}


def _groups(model):
    out = collections.defaultdict(list)
    for g in model.grids:
        cells = {tuple(int(v) for v in c): b for c, b in g.occ.items()}
        for name, members in g.groups.items():
            out[name].extend(b for b in (cells.get(tuple(m)) for m in members) if b is not None)
    return out


def _targets(model, groups, tgt):
    if not tgt:
        return []
    if tgt.startswith("group:"):
        return groups.get(tgt[6:], [])
    t = model.by_eid.get(tgt)
    return [t] if t is not None else []


def _trigger(b, events):
    """What starts the block's slots, from its settings."""
    t = b.trigger or {}
    if b.type == "SensorBlock":
        return {"kind": "sensor", "name": b.name, "field_m": t.get("field"), "detects": t.get("detects") or []}
    if b.type == "EventControllerBlock":
        return {"kind": "event", "name": b.name, "event": events.get(str(t.get("event")), "event %s" % t.get("event")),
                "watched": t.get("watched") or [], "threshold": t.get("threshold"), "and": t.get("and"),
                "invert": t.get("invert")}
    if b.type == "TimerBlock":
        return {"kind": "timer", "name": b.name}
    return {"kind": "button", "name": b.name, "block": b.type}


def commands(model, parts, events):
    """[{trigger, slot, part, block, action, does, delay_s, via}] for every configured slot reaching a part."""
    groups = _groups(model)
    started = set()                                          # timers some block starts
    for b in model.blocks():
        for _, tgt, act in getattr(b, "slots", None) or ():
            if act in TIMER_RUN:
                for t in _targets(model, groups, tgt):
                    if t.type == "TimerBlock":
                        started.add(id(t))
    out = []

    def walk(b, slots, trig, delay, via, seen):
        for slot, tgt, act in slots:
            for t in _targets(model, groups, tgt):
                if t.type == "TimerBlock" and act in TIMER_RUN and id(t) not in seen:
                    d = delay + ((t.trigger or {}).get("delay_ms", 0) / 1000.0 if TIMER_RUN[act] else 0.0)
                    walk(t, getattr(t, "slots", None) or (), trig, d, via + [t.name or "timer"], seen | {id(t)})
                elif id(t) in parts:
                    table = DOOR_ACTIONS if t.type in DOORS else VENT_ACTIONS
                    out.append({"trigger": trig, "slot": slot if trig["kind"] in ("sensor", "event") else None,
                                "part": parts[id(t)], "block": t, "action": act, "does": table.get(act, act),
                                "delay_s": round(delay, 2), "via": via})
    for b in model.blocks():
        slots = getattr(b, "slots", None) or ()
        if not slots or (b.type == "TimerBlock" and id(b) in started):
            continue                                         # a started timer runs through what starts it
        walk(b, slots, _trigger(b, events), 0.0, [], {id(b)})
    return out


def works(cmds, parts_by_block, door_parts):
    """What the commands do together (the module docstring's list)."""
    out = set()
    by_trigger = collections.defaultdict(list)
    for c in cmds:
        by_trigger[id(c["trigger"])].append(c)
    for cs in by_trigger.values():
        trig = cs[0]["trigger"]
        vent = [c for c in cs if c["part"] == "vent" and c["does"] in ("toggle", "depressurize", "pressurize")]
        door = [c for c in cs if c["part"] != "vent" and c["does"] in ("toggle", "open", "close")]
        if vent and door:
            out.add("cycles")
        elif vent:
            out.add("vent")
        if trig["kind"] == "event":
            watched = {w for w in trig.get("watched") or ()}
            watched_doors = {id(b) for b in door_parts if b.eid in watched}
            if watched_doors and any(c["part"] != "vent" and id(c["block"]) not in watched_doors
                                     and c["does"] in ("close", "power off", "toggle", "power toggle") for c in cs):
                out.add("interlock")
        elif trig["kind"] in ("sensor", "button"):
            opens = {id(c["block"]) for c in cs if c["part"] != "vent" and c["does"] == "open"}
            if opens and any(c["part"] != "vent" and id(c["block"]) not in opens and c["does"] in ("close", "power off")
                             for c in cs):
                out.add("interlock")
        if any(c["part"] != "vent" and c["does"] == "close" and c["delay_s"] > 0 for c in cs):
            out.add("auto close")
    if not out and cmds:
        out.add("door buttons" if all(c["trigger"]["kind"] == "button" for c in cmds) else "doors")
    return sorted(out) or ["manual"]


@analysis_pass("airlock automation", reads=(), produces=("airlock automation",))
def airlock_automation(ctx):
    from ... import seoffline
    a, net = ctx.fact("air"), ctx.fact("networks") or {}
    locks = (net.get("automation") or {}).get("airlocks") or []
    if not a or not locks:
        return []
    m = ctx.model
    events = ((seoffline.events(getattr(m, "mods", None) or ()) or {}).get("EventControllerBlockComponent")) or {}
    g = m.main
    found = []
    for lk in locks:
        r = lk["room"]
        parts = {}
        door_parts = []
        for d in a["doors"]:
            if r not in d["sides"]:
                continue
            out = any(s == "space" or (s != r and not a["sealed"][s]) for s in d["sides"])
            parts[id(d["block"])] = "outer door" if out else "inner door"
            door_parts.append(d["block"])
        for c in a["rooms"][r]:
            b = g.occ.get(c)
            if b is not None and b.type == "AirVent":
                parts[id(b)] = "vent"
        cmds = commands(m, parts, events)
        w = works(cmds, parts, door_parts)
        trig = collections.Counter(c["trigger"]["kind"] for c in cmds)
        events_used = sorted({c["trigger"]["event"] for c in cmds if c["trigger"]["kind"] == "event"})
        sensors = [c["trigger"] for c in cmds if c["trigger"]["kind"] == "sensor"]
        ev = ["%d configured command%s on its %s" % (len(cmds), "" if len(cmds) == 1 else "s",
                                                    ", ".join(sorted(set(parts.values()))))]
        for c in cmds[:8]:
            ev.append("%s%s -> %s %s: %s%s" % (
                c["trigger"]["kind"] + (" '%s'" % c["trigger"]["name"] if c["trigger"].get("name") else ""),
                " (slot %d)" % (c["slot"] + 1) if c["slot"] is not None else "",
                c["part"], c["block"].name or c["block"].subtype, c["does"],
                " after %.1f s via %s" % (c["delay_s"], " > ".join(x for x in c["via"] if x)) if c["via"] else ""))
        value = {"works": w, "triggers": dict(trig.most_common()), "events": events_used,
                 "sensors": [{"field_m": s["field_m"], "detects": s["detects"]} for s in sensors[:4]],
                 "commands": len(cmds)}
        found.append(hyp("airlock automation", r, value, 0.9 if cmds else 0.6, ev))
    return found
