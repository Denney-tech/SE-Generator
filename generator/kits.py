"""Zone kits: what each kind of zone holds, learned from the corpus (plan, phase 3: zone targets; the base of
interior generation).

  python -m generator kits             learn them -> research/corpus/kits.json and research/kits.md
  load() -> {label: kit}               the learned kits

A zone's kit is the blocks its zones hold, by family, from the corpus analyses (build/generator/analysis: every
design report.sources() reads, never the owner's local blueprints: plan, Decisions). Per zone label:
  designs        how many designs have a zone of it
  cells          the median of a design's cells of it
  families       per family that stands in it (inside its air) or in its walls:
    share        the share of those designs that have it there
    count        the median count where it's present
    per_cell     its median count per cell of the zone (density)
    wall         the share of them in the zone's walls (rather than in its air)
    keys         the blocks used most for it (the style a design without its own picks from)
Structure (armour, catwalks, walls, trim) isn't a kit: it's the room's shell. A family is in the kit when at
least MIN_SHARE of the designs with the zone have it.
"""
import collections
import json
import os

import numpy as np

from . import paths
from .analyze.layout import STRUCTURE

OUT_JSON = os.path.join(paths.ROOT, "research", "corpus", "kits.json")
OUT_MD = os.path.join(paths.ROOT, "research", "kits.md")
MIN_SHARE = 0.2
NOT_KIT = STRUCTURE | {"doors", "hangar doors", "conveyors", "interior lights and inset decor", "neon", "armour",
                       "light armour", "heavy armour", "air ducts", "thrusters", "turrets", "fixed guns",
                       "launchers", "exterior lights", "solar", "docking", "mechanisms"}


def _zone_cells(lay):
    out = collections.Counter()
    for r in lay.get("rooms") or []:
        if r.get("zones"):
            out.update(r["zones"])
        else:
            out[r["label"]] += r["cells"]
    return out


def learn():
    from . import report
    per = collections.defaultdict(list)          # label -> [(cells, {family: (inside, wall)}, {family: Counter(keys)})]
    for kind, i in report.sources():
        path = os.path.join(report.OUT, report.out_name(kind, i))
        if not os.path.exists(path):
            continue
        r = json.load(open(path, encoding="utf-8"))
        lay = r.get("layout") or {}
        cells = _zone_cells(lay)
        fam = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
        keys = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
        for b in lay.get("blocks") or []:
            f = b.get("family")
            if not f or f in NOT_KIT:
                continue
            if b.get("zone") in cells:
                fam[b["zone"]][f][0] += 1
                keys[b["zone"]][f][b["key"]] += 1
            elif b.get("wall_of") in cells:
                fam[b["wall_of"]][f][1] += 1
                keys[b["wall_of"]][f][b["key"]] += 1
        for label, n in cells.items():
            per[label].append((n, dict(fam.get(label, {})), keys.get(label, {})))
    kits = {}
    for label, rows in sorted(per.items()):
        n = len(rows)
        fams = collections.defaultdict(list)
        keyc = collections.defaultdict(collections.Counter)
        for cells, fam, keys in rows:
            for f, (inside, wall) in fam.items():
                fams[f].append((inside, wall, cells))
            for f, c in keys.items():
                keyc[f].update(c)
        kit = {}
        for f, xs in fams.items():
            share = len(xs) / n
            if share < MIN_SHARE:
                continue
            counts = [a + b for a, b, _ in xs]
            kit[f] = {"share": round(share, 2), "count": float(np.median(counts)),
                      "per_cell": round(float(np.median([(a + b) / max(c, 1) for a, b, c in xs])), 3),
                      "wall": round(sum(b for _, b, _ in xs) / max(sum(counts), 1), 2),
                      "keys": [k for k, _ in keyc[f].most_common(3)]}
        kits[label] = {"designs": n, "cells": float(np.median([c for c, _, _ in rows])),
                       "families": dict(sorted(kit.items(), key=lambda kv: -kv[1]["share"]))}
    json.dump(kits, open(OUT_JSON, "w", encoding="utf-8"), indent=1)
    L = ["# Zone kits", "", "What each kind of zone holds across the corpus (`generator/kits.py`, from the corpus analyses;",
         "the owner's local blueprints never count). Share: of the designs with that zone, how many have the family",
         "in or on it; count: the median where present; per cell: its density; wall: how much of it stands in the",
         "zone's walls rather than its air.", ""]
    for label, k in kits.items():
        L.append("## %s (%d designs, median %d cells)" % (label, k["designs"], k["cells"]))
        L.append("")
        if not k["families"]:
            L.append("No family in at least %d %% of them." % (100 * MIN_SHARE))
            L.append("")
            continue
        L += ["| Family | Share | Count | Per cell | Wall | Blocks used most |", "|---|---|---|---|---|---|"]
        for f, x in k["families"].items():
            L.append("| %s | %.0f %% | %g | %.3f | %.0f %% | %s |" % (
                f, 100 * x["share"], x["count"], x["per_cell"], 100 * x["wall"],
                ", ".join(key.split("/", 1)[1] or key for key in x["keys"])))
        L.append("")
    open(OUT_MD, "w", encoding="utf-8").write("\n".join(L) + "\n")
    return kits


def load():
    return json.load(open(OUT_JSON, encoding="utf-8")) if os.path.exists(OUT_JSON) else {}
