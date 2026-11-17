"""Auto-sort layout, the first version (plan Step 3; the owner, 2026-11-16: "fix layout warnings"): each room or
painted zone standing on a deck its layout rule doesn't allow is moved to a deck that does, with the room slide
(walls.slide), and what moved and what couldn't is reported.

  plan(src, base=None, allow=(), budget=90.0, radius=10) ->
      {"edits": [slide edits, to apply to src in order], "moved": [text], "left": [text], "before": n, "after": n}
      src: the ship (an edited one: its painted zones count); base: the design whose layout rules apply (layout.rules:
      each kind and its decks), widened by the knobs `allow`.

How a subject is moved:
  - it must be a closed room of its own (the open air round its cells: walls.room). A painted zone that is part of
    a larger room is walled in first (walls.enclose: walls round it and a door), then moved; with enclose off (the
    knob layout:no-enclose) it isn't moved: it is reported, to be allowed by a knob. An unpainted use area in a
    larger room is reported the same way;
  - places are tried deck by deck (the allowed deck nearest in height first), from straight below or above it
    outward, up to `radius` cells aside, and the first place the slide accepts with its doors opening onto open
    floor is taken (a place where a door would face a block is kept in hand, and used only when the first 40
    places give none better): the room's own walls, doors
    and contents go, the deck it stands on stays, the zones painted on it travel with it;
  - the search stops at `budget` seconds; what's left is reported.
A conveyor line cut at a moved room's wall is rejoined to the network afterwards (validate.py's router), and said.
Nothing here grows the hull or retailors a room yet: those are the next versions.
"""
import time

import numpy as np

from . import analyze, blueprint, edit, layout, walls


def root_of(src):
    """The design a ship came from: back through the hand edits (edits.json "source") and the builds that carried
    them (zones.json, manual.json "from") to the first source with neither. Its layout is the one that applies."""
    import json
    import os
    seen = set()
    while src not in seen:
        seen.add(src)
        try:
            d = os.path.dirname(blueprint.find(src).split("#")[0])
        except (OSError, ValueError, StopIteration):
            break
        nxt = None
        for name, key in (("edits.json", "source"), ("zones.json", "from"), ("manual.json", "from")):
            try:
                nxt = json.load(open(os.path.join(d, name), encoding="utf-8")).get(key)
            except (OSError, ValueError):
                continue
            if nxt:
                break
        if not nxt:
            break
        src = nxt
    return src


def _parts(cells):
    left = {tuple(int(v) for v in c) for c in cells}
    while left:
        seed = left.pop()
        part, todo = {seed}, [seed]
        while todo:
            c = todo.pop()
            for d in walls.AXES:
                n = walls._add(c, d)
                if n in left:
                    left.discard(n)
                    part.add(n)
                    todo.append(n)
        yield part


def plan(src, base=None, allow=(), budget=90.0, radius=10, enclose=True):
    t0 = time.time()
    base_rep = analyze.analyse(base or src)
    rules_ = layout.rules(base_rep, allow)
    rep = analyze.analyse(src, keep_overlay=True)
    warns = layout.check(rep, rules_, base_rep)
    out = {"edits": [], "moved": [], "left": [], "before": len(warns), "after": len(warns)}
    if not warns:
        return out
    from .analyze.model import DIRS
    up = tuple(int(v) for v in DIRS[(rep.get("frame") or {}).get("up") or "Up"])
    level = {int(d["deck"]): int(d["level"]) for d in (base_rep.get("plan") or {}).get("decks") or []}   # the design's
    size = edit.blocks(src)["grids"][0]["size"]
    h = lambda c: c[0] * up[0] + c[1] * up[1] + c[2] * up[2]

    def deck_at(cells):                                     # the deck a set of cells stands on
        low = min(h(c) for c in cells)
        under = [d for d, lv in level.items() if lv <= low]
        return max(under, key=lambda d: level[d]) if under else min(level, key=lambda d: level[d])
    side = [a for a in walls.AXES if not any(a[i] and up[i] for i in range(3))]
    a1, a2 = side[0], next(a for a in side if a != side[0] and a != tuple(-v for v in side[0]))
    offsets = sorted(((i, j) for i in range(-radius, radius + 1) for j in range(-radius, radius + 1)),
                     key=lambda ij: (abs(ij[0]) + abs(ij[1]), ij))
    cur = src
    cut = 0
    out["items"] = []                                       # what was left, for a build's fixes: {text, kind, deck, floor}

    def leave(w, text, floor=None):
        out["left"].append(text)
        out["items"].append({"text": text, "kind": w["kind"], "deck": w["deck"], "floor": floor})
    for w in warns:
        if time.time() - t0 > budget:
            leave(w, "%s: not tried (the search's %d s were up)" % (w["id"], budget))
            continue
        path = blueprint.find(cur)
        gx = edit._grids(edit._read(path).getroot())[0]
        occ = edit._occ(gx)
        outside = walls._outside(occ)
        # the subject's cells: a painted area on that deck, else the analysis's room
        subject = None
        if w["painted"]:
            from .analyze.layout import parent
            for z in edit.zones_of(path):
                if int(z.get("grid", 0)) == 0 and parent(z["label"]) == w["kind"]:
                    for part in _parts(z["cells"]):
                        if deck_at(part) == w["deck"]:
                            subject = part
        else:
            for x in (rep.get("overlay") or {}).get("rooms") or []:
                if x.get("grid") is None and "room %s" % x.get("room") == w["id"]:
                    subject = {tuple(int(round(v / size)) for v in c) for c in x["cells"]}
        if not subject:
            leave(w, "%s: its cells weren't found" % w["id"])
            continue
        seed = min(c for c in subject if c not in occ) if any(c not in occ for c in subject) else None
        try:
            if seed is None:
                raise ValueError("no open cell in it")
            A = walls._air(occ, seed, outside)
        except ValueError as err:
            leave(w, "%s (%s): not a closed room (%s)" % (w["id"], w["kind"], err))
            continue
        walled = ""
        if len(A) > max(2 * len(subject), len(subject) + 8) and w["painted"] and enclose:
            try:                                            # a painted zone in a bigger room: walled in first, a room
                walls.enclose(gx, subject)                  # of its own (with a door), then moved as one
                out["edits"].append({"op": "enclose", "grid": 0, "cells": [list(c) for c in sorted(subject)]})
                path = edit.apply(src, out["edits"])[0]
                cur = "file:" + path
                gx = edit._grids(edit._read(path).getroot())[0]
                occ = edit._occ(gx)
                outside = walls._outside(occ)
                A = walls._air(occ, seed, outside)
                walled = "walled in as a room of its own, then "
            except ValueError as err:
                leave(w, "%s (%s) is part of a larger room and couldn't be walled in (%s): not moved" % (
                    w["id"], w["kind"], err), len({(c[0] - up[0] * h(c), c[1] - up[1] * h(c), c[2] - up[2] * h(c)) for c in subject}))
                continue
        if len(A) > max(2 * len(subject), len(subject) + 8):
            leave(w, "%s (%s) is part of a larger room (%d of its %d open cells): not moved. Make it a room "
                     "of its own, or allow %s on deck %d" % (w["id"], w["kind"], len(subject), len(A), w["kind"], w["deck"]),
                  len({(c[0] - up[0] * h(c), c[1] - up[1] * h(c), c[2] - up[2] * h(c)) for c in subject}))
            continue
        low = min(h(c) for c in A)
        done = spare = None
        tried = 0
        for d in sorted((d for d in w["allowed"] if d in level), key=lambda d: abs(level[d] - low)):
            lift = level[d] - low
            for i, j in offsets:
                if time.time() - t0 > budget:
                    break
                v = tuple(up[k] * lift + a1[k] * i + a2[k] * j for k in range(3))
                to = [walls._add(c, v) for c in A]
                if any(c in occ or outside(c) for c in to):
                    continue                                # (quick: its air must land in open air inside the hull)
                tried += 1
                try:
                    pl = walls.slide(gx, seed, v)
                except ValueError:
                    continue
                if pl["blocked"] and tried <= 40:           # a door would face a block there: kept in hand, a
                    spare = spare or (d, v, pl)             # place where its doors open is looked for first
                    continue
                done = (d, v, pl)
                break
            if done:
                break
        done = done or spare
        if not done:
            leave(w, "%s (%s): no place found for it on deck%s %s within %d cells (%d tried)" % (
                w["id"], w["kind"], "" if len(w["allowed"]) == 1 else "s", ", ".join(str(d) for d in w["allowed"]),
                radius, tried), len({(c[0] - up[0] * h(c), c[1] - up[1] * h(c), c[2] - up[2] * h(c)) for c in A}))
            continue
        d, v, pl = done
        out["edits"].append({"op": "slide", "grid": 0, "room": list(seed), "by": list(v)})
        out["moved"].append("%s (%s) %smoved from deck %d to deck %d, %s cells: %d of its walls and doors, %d blocks%s" % (
            w["id"], w["kind"], walled, w["deck"], d, list(v), pl["walls"], pl["blocks"],
            "".join("; " + n for n in pl["notes"])))
        cut += 1 if pl.get("cuts") else 0
        cur = "file:" + edit.apply(src, out["edits"])[0]
    if cut:                                                # conveyors cut by a move: rejoined as Validate build does
        from . import validate
        try:
            v = validate.validate(src, cur)
            fixes = [r for r in v.get("repairs") or [] if r.get("repair") == "conveyors"]
            if fixes:
                out["edits"] += fixes
                cur = "file:" + edit.apply(src, out["edits"])[0]
            c = next((x for x in v.get("checks") or [] if x.get("name") == "conveyors"), None)
            (out["moved"] if c and c.get("ok") else out["left"]).append("conveyors after the move%s: %s" % (
                "" if cut == 1 else "s", c["detail"] if c else "not checked"))
        except (OSError, ValueError, KeyError, StopIteration) as err:
            out["left"].append("conveyors cut by the move%s weren't rejoined: %s" % ("" if cut == 1 else "s", err))
    if out["edits"]:
        out["after"] = len(layout.check(analyze.analyse(cur, keep_overlay=True), rules_, base_rep))
    return out
