"""The owner's corrections to a design's analysis: kept beside the generator's other work (never in the blueprint's
own folder), read by every analysis of that source.

  build/generator/corrections/<source>.json    [{kind, at | subject, value, time}]

A correction says what something is, over what a pass judged. It's a hypothesis by "owner" with full confidence
(analyze/passes): the pass's own answer is kept beside it, and those pairs are what tuning fits the weights to.

Kinds so far:
  room kind    at: a cell of the room (it names the room whatever index the air stage gives it); value: its label
               (bridge, quarters, office ...). The room takes the label everywhere: the overlay, the zones, the
               design's plan, so what's generated from the design follows.
  mirror       subject: the axis ("x", "y", "z"); value: {plane (cells)}: the mirror plane there.
Any other kind is kept and shown as the owner's, and has no further effect until its pass reads it.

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


def load(src):
    try:
        return json.load(open(path(src), encoding="utf-8"))
    except (OSError, ValueError):
        return []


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
    rows = [r for r in load(src) if not _same(r, row)]
    if row.get("value") is not None:
        rows.append(dict(row, time=time.strftime("%Y-%m-%d %H:%M")))
    save(src, rows)
    return rows


def room_cell(src, index):
    """A room's naming cell (its lowest), from the air stage."""
    from .analyze import air, model as model_mod
    a = air.analyse(model_mod.Model(src))
    if not 0 <= index < len(a["rooms"]):
        raise ValueError("%s has no room %d (it has %d)" % (src, index, len(a["rooms"])))
    return [int(v) for v in min(a["rooms"][index])]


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
