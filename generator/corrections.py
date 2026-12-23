"""The owner's corrections to a design's analysis: kept beside the generator's other work (never in the blueprint's
own folder), read by every analysis of that source.

  build/generator/corrections/<source>.json    [{kind, at | subject, value, time}]

A correction says what something is, over what a pass judged. It's a hypothesis by "owner" with full confidence
(analyze/passes): the pass's own answer is kept beside it, and those pairs are what tuning fits the weights to.

Kinds so far:
  room kind    at: a cell of the room (it names the room whatever index the air stage gives it); value: its label
               (bridge, quarters, office ...). The room takes the label everywhere: the overlay, the zones, the
               design's plan, so what's generated from the design follows.
  mirror       subject: the axis of the main grid ("x", "y", "z"); value: {plane (cells), on}: the mirror plane there
               and whether that axis mirrors (build mode's Mirror panel saves them; the mirroring pass reports them
               as the owner's, the design's plan keeps them, the generator's pairs follow the left-right one).
  rooms join   at: a cell of one room; value: a cell of another: they're one room (the air stage merges them before
               anything reads the rooms: air.merge)
  signage      at: a cell of the room; value: men's, women's or mixed (or "none": no sign, whatever the names say)
  area         at: a cell of an area inside a room (the plan's use areas carry one); value: its label (the
               bathroom corner of a bridge, say)
  section      at: a walked cell of the section; value: {name, role}: what the owner calls it
  level        at: a walked cell of the level (a deck, a gallery); value: {name}
A ship made from another (a build mode generation, a build) inherits the corrections of what it came from, nearest
last (load, parent_of): the owner's word on a design holds for its generations. One taken back on a generation is
marked "cleared" there, so the inherited one stops applying there and below.
Corrections of the kinds after room kind are applied where their readings are made (join_rooms, apply_layout,
apply_sections); the analysis keeps what it had said beside them ("was"), for tuning. Any other kind is kept and
shown as the owner's, and has no further effect until its pass reads it.

  python -m generator correct <source>                         list them
  python -m generator correct <source> room <index> <label>    a room's label (the index as the analysis lists it)
  python -m generator correct <source> room <index> --clear    take a correction back
"""
import json
import os
import time

from . import convert, paths

DIR = os.path.join(paths.BUILD, "corrections")


def path(src):
    return os.path.join(DIR, convert.work_name(src) + ".json")


def own(src):
    """The corrections made on this source itself (its file)."""
    try:
        return json.load(open(path(src), encoding="utf-8"))
    except (OSError, ValueError):
        return []


def parent_of(src):
    """The source a ship was made from, or None: a build mode generation's (edits.json "source"), a build's
    (source.json, and the zones.json / manual.json it carried, "from")."""
    from . import blueprint
    try:
        d = os.path.dirname(blueprint.file_of(blueprint.find(src)))
    except (OSError, ValueError, StopIteration):
        return None
    for name, key in (("edits.json", "source"), ("source.json", "from"), ("zones.json", "from"), ("manual.json", "from")):
        try:
            nxt = json.load(open(os.path.join(d, name), encoding="utf-8")).get(key)
        except (OSError, ValueError, AttributeError):
            continue
        if nxt and nxt != src:
            return nxt
    return None


def load(src):
    """The corrections that apply to a source: its design's, then those made on each ship between, nearest last, so a
    generation inherits what the owner said about the design it came from (the owner's mirroring saved in build mode
    on one generation reaches the next) and a correction made nearer wins."""
    chain, seen, s = [], set(), src
    while s and s not in seen and len(chain) < 64:
        seen.add(s)
        chain.append(s)
        s = parent_of(s)
    rows = []
    for s in reversed(chain):
        for r in own(s):                                   # (a "cleared" row: one inherited, taken back here)
            rows = [x for x in rows if not _same(x, r)] + ([] if r.get("cleared") else [r])
    return rows


def save(src, rows):
    os.makedirs(DIR, exist_ok=True)
    tmp = path(src) + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=1)
    os.replace(tmp, path(src))


def _same(a, b):
    return a["kind"] == b["kind"] and a.get("at") == b.get("at") and a.get("subject") == b.get("subject")


def put(src, row):
    """A correction set (value None: taken back). Returns the source's corrections."""
    rows = [r for r in own(src) if not _same(r, row)]
    if row.get("value") is not None:
        rows.append(dict(row, time=time.strftime("%Y-%m-%d %H:%M")))
    elif parent_of(src) and any(_same(r, row) for r in load(parent_of(src))):    # inherited from what it came from:
        rows.append(dict(row, value=None, cleared=True, time=time.strftime("%Y-%m-%d %H:%M")))   # taken back here
    save(src, rows)
    return rows


def room_cell(src, index):
    """A room's naming cell (its lowest), from the air stage, the rooms numbered as the analysis numbers them (the
    lifts' shafts parted, the owner's joins made)."""
    from .analyze import air, frame, lifts, model as model_mod
    m = model_mod.Model(src)
    fr = frame.analyse(m)
    a = air.analyse(m, lifts.shafts(lifts.find(m, fr) if fr else []))
    join_rooms(load(src), a)
    if not 0 <= index < len(a["rooms"]):
        raise ValueError("%s has no room %d (it has %d)" % (src, index, len(a["rooms"])))
    return [int(v) for v in min(a["rooms"][index])]


def join_rooms(rows, airres):
    """Merge the rooms the owner says are one (rooms join), in place, before anything reads the rooms."""
    from .analyze import air
    for r in rows:
        if r["kind"] != "rooms join" or r.get("at") is None or r.get("value") is None:
            continue
        i, j = airres["room_of"].get(tuple(r["at"])), airres["room_of"].get(tuple(r["value"]))
        if i is not None and j is not None and i != j:
            air.merge(airres, min(i, j), max(i, j))


def apply_layout(rows, airres, lay):
    """Signage and area corrections on the layout's rooms and areas (their analysis readings kept as "was")."""
    if not lay:
        return
    from .analyze.layout import parent
    room_of = airres.get("room_of") or {}
    for r in rows:
        at = tuple(r["at"]) if r.get("at") is not None else None
        if at is None:
            continue
        if r["kind"] == "signage":
            i = room_of.get(at)
            if i is not None and i < len(lay["rooms"]):
                row = lay["rooms"][i]
                row["signage_was"] = row.get("signage")
                row["signage"] = None if r["value"] == "none" else r["value"]
        elif r["kind"] == "area":
            for z in lay.get("_zones") or []:
                if at in {tuple(c) for c in z["cells"]}:
                    z["was"], z["label"], z["kind"] = z["label"], r["value"], parent(r["value"])
                    i = z.get("room")
                    if i is not None and i < len(lay["rooms"]) and lay["rooms"][i].get("zones"):
                        counts = {}
                        for o in lay["_zones"]:
                            if o.get("room") == i:
                                counts[o["label"]] = counts.get(o["label"], 0) + len(o["cells"])
                        lay["rooms"][i]["zones"] = dict(sorted(counts.items(), key=lambda kv: -kv[1]))
                    break


def apply_painted(zones, airres, lay):
    """Painted zones (build mode's zone painter, edit.py) on the layout: each is a use area on exactly its cells of
    the main grid, over what the analysis read there. The cells leave the areas they were in (an area left empty
    goes); the painted area takes the room most of its cells lie in (none: painted outside any room), and each
    room's uses are counted again. Returns how many areas were added."""
    if not lay or not zones:
        return 0
    from .analyze.layout import parent
    room_of = airres.get("room_of") or {}
    zs = lay.setdefault("_zones", [])
    added, touched = 0, set()
    parts = []                                             # a label painted in two places is two areas: its cells
    for pz in zones:                                       # split where they don't touch
        if pz.get("grid", 0) != 0 or not pz.get("cells"):
            continue
        left = {tuple(int(v) for v in c) for c in pz["cells"]}
        while left:
            seed = left.pop()
            part, todo = {seed}, [seed]
            while todo:
                c = todo.pop()
                for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
                    n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                    if n in left:
                        left.discard(n)
                        part.add(n)
                        todo.append(n)
            parts.append((min(part), pz["label"], part))
    for _first, label_, cells in sorted(parts):
        pz = {"label": label_}
        was = {}
        for z in zs:
            hit = [c for c in z["cells"] if tuple(c) in cells]
            if hit:
                was[z["label"]] = was.get(z["label"], 0) + len(hit)
                z["cells"] = [c for c in z["cells"] if tuple(c) not in cells]
                touched.add(z.get("room"))
        zs[:] = [z for z in zs if z["cells"]]
        rooms = [room_of[c] for c in cells if c in room_of]
        room = max(set(rooms), key=rooms.count) if rooms else None
        zs.append({"room": room, "label": pz["label"], "kind": parent(pz["label"]), "cells": sorted(cells),
                   "painted": True, "was": max(was, key=was.get) if was else None})
        touched.add(room)
        added += 1
    for i in touched:
        if i is None or i >= len(lay["rooms"]):
            continue
        counts = {}
        for o in zs:
            if o.get("room") == i:
                counts[o["label"]] = counts.get(o["label"], 0) + len(o["cells"])
        if counts:
            lay["rooms"][i]["zones"] = dict(sorted(counts.items(), key=lambda kv: -kv[1]))
    lay["painted"] = added
    return added


def apply_sections(rows, sections):
    """Section and level corrections on the plan's sections (their readings kept as "was")."""
    for r in rows:
        if r["kind"] not in ("section", "level") or r.get("at") is None or not isinstance(r.get("value"), dict):
            continue
        at = list(r["at"])
        for s in sections:
            for lv in s["levels"]:
                if at not in lv.get("at", []):
                    continue
                target = s if r["kind"] == "section" else lv
                for k in ("name", "role"):
                    if r["value"].get(k):
                        target.setdefault("was", {})[k] = target.get(k)
                        target[k] = r["value"][k]
                target["corrected"] = True


def resolve(rows, airres):
    """(corrections with subjects the passes use, {room index: label}): a room's `at` cell as its index now."""
    out, forced = [], {}
    room_of = (airres or {}).get("room_of") or {}
    for r in rows:
        if r["kind"] == "room kind" and r.get("at") is not None:
            i = room_of.get(tuple(r["at"]))
            if i is None:
                continue                                   # the room's gone (the blueprint changed): not applied
            forced[i] = r["value"]
            out.append({"kind": "room kind", "subject": i, "value": r["value"]})
        elif r["kind"] in ("rooms join", "signage", "area", "section", "level"):
            out.append({"kind": r["kind"], "at": r.get("at"), "value": r["value"]})    # applied where they're read
        elif r.get("subject") is not None:
            out.append({"kind": r["kind"], "subject": r["subject"], "value": r["value"]})
    return out, forced


def main(a):
    if a.what is None:
        rows = load(a.source)
        print("%s: %d correction%s (%s)" % (a.source, len(rows), "" if len(rows) == 1 else "s", path(a.source)))
        for r in rows:
            print("  %-10s %-16s -> %s   (%s)" % (r["kind"], r.get("at") if r.get("at") is not None else r.get("subject"),
                                                 r["value"], r.get("time", "")))
        return 0
    if a.what == "room":
        if a.index is None or (a.value is None and not a.clear):
            raise SystemExit("error: correct SOURCE room INDEX LABEL (or --clear)")
        try:
            at = room_cell(a.source, int(a.index))
        except ValueError as e:
            raise SystemExit("error: %s" % e)
        put(a.source, {"kind": "room kind", "at": at, "value": None if a.clear else a.value})
        print("room %s of %s: %s" % (a.index, a.source, "correction taken back" if a.clear else "is " + a.value))
        return 0
    raise SystemExit("error: correct SOURCE [room INDEX LABEL]")
