"""Reverse engineering (plan, phase 1): a blueprint read into the measures a design's knobs set.

  analyse(src) -> report          every stage on one blueprint (a source as blueprint.find takes it)

Stages, in order (each takes the model and what the stages before it found):
  frame     forward, up, mirror plane                                    frame.py
  air       envelope (hull volume), rooms, doors, pockets                 air.py
  shell     hull profile, armour shape and pose mix                       shell.py
  roles     class, role mix, sub-class, crew                              roles.py
  modules   sub-grids by kind, joint and place                            modules.py
  walk      pathing and in-person access (large grid)                     walk.py
  style     palette layers, skins, clutter                                style.py
  networks  conveyors, sorter sections, door automation, airlocks        networks.py
  stock     inventories by category, holder and room                      stock.py
  layout    room labels and placement statistics                          layout.py
  passes    the judgements as hypotheses (phase 1b): the overview so far   passes/
            report keys: overview {class, sub-class, counts, priors}, hypotheses, passes (each one's time and count)
A stage that fails records its error and the rest still run, so a corpus pass always completes.
"""
import collections
import time
import traceback

from . import air, frame, layout, model as model_mod, modules, networks, roles, shell, stock, style, walk
from . import lifts, passes, stats
from .. import tuning as _tuning
_tuning.install()                          # the owner's applied tuning (data/tuning.json) over the analysis's own values


def _rooms_summary(model, a, fr=None):
    g = model.main
    up = model_mod.DIRS[fr["up"]] if fr else (0, 1, 0)     # decks are levels along the design's up
    rows = []
    for r, sealed in zip(a["rooms"], a["sealed"]):
        rows.append({"cells": len(r), "empty": sum(1 for c in r if c not in g.occ), "sealed": sealed,
                     "decks": sorted({int(sum(x * y for x, y in zip(c, up))) for c in r})})
    return {"envelope_cells": len(a["env"]["volume"]), "skin_cells": len(a["env"]["skin"]),
            "enclosed_empty": len(a["env"]["enclosed"]), "rooms": rows, "pockets": len(a["pockets"]),
            "compartments": len(set(a.get("compartment") or range(len(a["rooms"])))),   # air volumes (rooms within)
            "room_cells": sum(len(r) for r in a["rooms"]),
            "sealed_share": round(sum(len(r) for r, sl in zip(a["rooms"], a["sealed"]) if sl) / max(sum(len(r) for r in a["rooms"]), 1), 3),
            "room_share": round(sum(len(r) for r in a["rooms"]) / max(len(a["env"]["volume"]), 1), 3),
            "doors": [{"key": d["block"].key, "at": [int(v) for v in d["block"].min],
                       "sides": sorted(str(s) for s in d["sides"])} for d in a["doors"]]}


def overlay(m, fr, a, lay, walk_cells=None, zones=None):
    """What the viewer draws over a design: rooms (cell centres in the first grid's frame, metres) with
    their labels, the cells a character walks (the walk model's reached cells, large grid), the forward and up
    directions, and the mirror plane."""
    import numpy as np
    g = m.main
    S = g.size

    def world(c):
        return [round(float(v), 3) for v in (g.R @ (np.array(c, float) * S) + g.pos)]

    rooms = []
    if zones is not None:                  # a big room split into its zones (layout.py): each zone drawn as a room
        for z in zones:
            rooms.append({"label": z["label"], "kind": z.get("kind", z["label"]), "room": z["room"], "deck": z.get("deck"),
                          **({"grid": z["grid"]} if z.get("grid") is not None else {}),
                          **({"machinery": True} if z.get("machinery") else {}),
                          **({"open": True} if z.get("open") else {}),
                          "cells": [world(c) for c in sorted(z["cells"])]})
    else:
        for i, r in enumerate(a["rooms"]):
            rooms.append({"label": lay["rooms"][i]["label"] if lay else "room", "room": i,
                          "cells": [world(c) for c in sorted(r)]})
    from .model import DIRS
    ov = {"cell": S, "rooms": rooms}
    if walk_cells is not None:
        ov["walk"] = [world(c) for c in walk_cells]
    if fr:
        ax = "xyz".index(fr["left_right_axis"])
        normal = np.zeros(3)
        normal[ax] = 1
        ov["frame"] = {"forward": [float(v) for v in g.R @ np.array(DIRS[fr["forward"]], float)],
                       "up": [float(v) for v in g.R @ np.array(DIRS[fr["up"]], float)],
                       "mirror_normal": [float(v) for v in g.R @ normal],
                       "mirror_point": world([fr["left_right_symmetry"]["plane"] if i == ax else 0 for i in range(3)]),
                       "centre": world((g.lo + g.hi) / 2.0)}
    return ov


def analyse(src, keep_overlay=False, owner=None):
    """owner: the source name the owner's corrections are kept under (corrections.path), when src is the file it
    resolved to (design.extract analyses the blueprint file; the viewer posts corrections under the source's name)."""
    out = {"src": src, "stages": {}, "errors": {}}
    t0 = time.time()
    m = model_mod.Model(src)
    out.update({"name": m.name, "grids": len(m.grids), "unknown_blocks": dict(m.unknown.most_common())})
    # the blueprint's mods and what the analysis makes of their blocks (mods.library: a family from the game type, or
    # "unknown (modded)" for a block whose type says little and whose mod's scripts decide what it does)
    out["mods"] = {"ids": list(m.mods), "kinds": dict(m.modded.most_common()),
                   "families": dict(collections.Counter(b.lib.get("family") for g in m.grids for b in g.blocks
                                                        if (b.lib or {}).get("mod")).most_common()),
                   "unknown": [{"key": k, "why": next((b.lib.get("unknown") for g in m.grids for b in g.blocks
                                                       if b.key == k), None)} for k in m.unknown_kinds]}
    out["stages"]["read"] = round(time.time() - t0, 2)
    res = {}

    def run(name, fn):
        t = time.time()
        try:
            res[name] = fn()
        except Exception as e:                # noqa: BLE001 - one stage's failure is reported, not fatal
            res[name] = None
            out["errors"][name] = "%s: %s" % (type(e).__name__, e)
            out["errors"][name + "_trace"] = traceback.format_exc(limit=4)
        out["stages"][name] = round(time.time() - t, 2)

    run("frame", lambda: frame.analyse(m))
    if res.get("frame") and len(m.grids) > 1:
        run("frames", lambda: {i: v for i, v in frame.frames(m, res["frame"])["grids"].items()})
    if res.get("frame"):                   # lifts first: a vertical one's shaft parts the floors it serves
        run("lifts", lambda: lifts.find(m, res["frame"]))
    run("air", lambda: air.analyse(m, lifts.shafts(res.get("lifts") or [])))
    from .. import corrections as corrections_mod
    owner_rows = corrections_mod.load(owner or src)        # the owner's corrections to this source
    if res.get("air"):
        corrections_mod.join_rooms(owner_rows, res["air"])   # rooms they say are one: before anything reads the rooms
    fr, a = res["frame"], res["air"]
    if fr and a:
        run("shell", lambda: shell.analyse(m, fr, a))
    run("roles", lambda: roles.analyse(m))
    if fr:
        run("modules", lambda: modules.analyse(m, fr))
        run("stats", lambda: stats.analyse(m, fr))
    if fr and a:
        run("walk", lambda: walk.analyse(m, fr, a))
    if a:
        run("style", lambda: style.analyse(m, a))
        run("networks", lambda: networks.analyse(m, a))
        run("stock", lambda: stock.analyse(m, a))
    corr, forced = corrections_mod.resolve(owner_rows, a)
    if fr and a and res.get("networks"):
        run("layout", lambda: layout.analyse(m, fr, a, res["networks"], (res.get("walk") or {}).get("_cells"), forced))
    if res.get("layout"):
        corrections_mod.apply_layout(owner_rows, a, res["layout"])     # signage, areas
        try:                                                           # zones painted in build mode (edit.py)
            from .. import blueprint as _bp, edit as _edit
            corrections_mod.apply_painted(_edit.zones_of(_bp.find(src)), a, res["layout"])
        except (OSError, ValueError, StopIteration):
            pass
    ctx = passes.Context(m, res, corr)
    ctx.owner_rows = owner_rows
    run("passes", lambda: passes.run(ctx))
    done = res.pop("passes", None) or {"hypotheses": [], "passes": {}}
    out["hypotheses"], out["passes"] = done["hypotheses"], done["passes"]
    out["review"] = [{"about": h["subject"], "why": h["value"], "text": h["evidence"][0]} for h in ctx.of("review")]
    out["corrections"] = corr
    out["overview"] = {"class": ctx.best("class", "design"), "sub-class": ctx.best("sub-class", "design"),
                       "interior": ctx.best("interior", "design"),
                       "counts": {h["subject"]: h["value"] for h in ctx.of("count")},
                       "priors": {h["subject"]: h["value"] for h in ctx.of("prior")}}
    walk_cells = (res.get("walk") or {}).pop("_cells", None)
    zones = (res.get("layout") or {}).pop("_zones", None)
    for k in ("_connectors", "_bridge"):                  # the passes' working data, kept out of the report
        (res.get("layout") or {}).pop(k, None)
    ((res.get("networks") or {}).get("conveyors") or {}).pop("_nets", None)
    out["plan"] = getattr(ctx, "plan", None)
    for k, v in res.items():
        if k == "air":
            out[k] = _rooms_summary(m, v, res.get("frame")) if v else None
        elif k == "lifts":                  # without the piston block and the cell lists (the plan's circulation has them)
            out[k] = [{k2: v2 for k2, v2 in x.items() if k2 not in ("piston", "platform", "swept")} for x in v or []]
        else:
            out[k] = v
    out["seconds"] = round(time.time() - t0, 1)
    if keep_overlay and res.get("air"):
        out["overlay"] = overlay(m, res.get("frame"), res["air"], res.get("layout"), walk_cells, zones)
    return out
