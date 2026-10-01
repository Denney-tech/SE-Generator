"""Room space: the walk, the open air over it, and what's dead.

  Space(site, design, ceiling, zoning_tier)
    .walk      the cells a character stands in (the walk model; small grid, not walked yet: the rooms' cells)
    .open      the open air the walk is in: empty cells (or ones air and sight pass: catwalks, stairs, corridors,
               railings) inside the hull, joined to the walk. A tall room's upper air, a production hall's
               headroom, a hangar's volume are room space, not dead space.
    .height    {open cell: cells above the walk level under it} (0: the walk's own cell)
    .zone      {open cell: its room's label} (the layout's labels: hall, engineering, quarters, hangar ...)
    .kept      the cells the engine keeps clear: the walk, and the open air up to each zone's ceiling
  ceiling knob (zoning.ceiling): {"global": "source" | N, "zone": {label: "source" | N}} (a subtype's label falls
    back to its kind's: auxiliary controls to bridge, analyze/layout.SUBTYPES). N is the ceiling in
    cells (the walk's cell counts as one): open air below it is kept clear; above it the engine may place blocks
    once the zoning stage's fidelity lets rooms change (below 0.95; at the keep tier every room stays as the
    source built it, "source" keeps it at any fidelity). Raising a ceiling (clearing blocks) is room generation,
    not built yet.
  stats(design) -> [{label, walk, open, heights {median, max}}] per room: the corpus statistics that calibrate
    the ceiling knob (`python -m generator rooms <src>`).
Dead space is what's left: empty hull cells the open air doesn't reach (voids behind walls and machinery).
"""
import collections
import json
import os

import numpy as np

from .. import paths
from ..analyze import layout
from ..analyze.model import lib
from ..lib import armorfit

NEIGH = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
PASS = {"catwalks", "stairs and ramps", "corridors and passages", "passages", "ladders", "railings and trim"}


def ceiling_default():
    k = json.load(open(os.path.join(paths.DATA, "knobs.json"), encoding="utf-8"))
    for x in k.get("zoning", {}).get("knobs", []):
        if x["id"] == "ceiling":
            return x["default"]
    return {"global": "source"}


def parse_ceiling(spec):
    spec = spec or ceiling_default()
    if isinstance(spec, (str, int)):
        spec = {"global": spec}

    def one(v):
        if v in (None, "", "source"):
            return "source"
        n = int(v)
        if n < 1:
            raise ValueError("a ceiling is 'source' or a height in cells (1 or more), not %r" % v)
        return n
    return {"global": one(spec.get("global", "source")),
            "zone": {z: one(v) for z, v in (spec.get("zone") or {}).items() if v not in (None, "", "inherit")}}


class Space:
    def __init__(self, site, design, room_sets, labels, walk, ceiling=None, zoning_tier="keep"):
        self.site = site
        fr = design["plan"]["frame"]
        self.up = np.array(armorfit.DIRS[fr["up"]], int) if fr and fr.get("up") in armorfit.DIRS else np.array((0, 1, 0))
        self.walk = set(walk) if walk is not None else set().union(*room_sets) if room_sets else set()
        # the open air the walk is in
        self.open = set(self.walk)
        todo = list(self.walk)
        while todo:
            c = todo.pop()
            for d in NEIGH:
                n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                if n in self.open or n in site.others or not site.inside(n):
                    continue
                b = site.occ.get(n)
                if b is not None and (lib().get(b["key"]) or {}).get("family") not in PASS:
                    continue
                self.open.add(n)
                todo.append(n)
        # each open cell's height over the walk level under it, and its zone
        u = self.up
        lvl = lambda c: int(np.dot(c, u))
        walk_levels = collections.defaultdict(list)            # column (the cell with its up part dropped) -> levels
        for c in self.walk:
            walk_levels[self._col(c)].append(lvl(c))
        floors = sorted({lvl(c) for c in self.walk})
        self.height = {}
        for c in self.open:
            below = [x for x in walk_levels.get(self._col(c), []) if x <= lvl(c)]
            if below:
                self.height[c] = lvl(c) - max(below)
            else:                                              # air over machinery: from the nearest deck below
                fl = [x for x in floors if x <= lvl(c)]
                self.height[c] = lvl(c) - max(fl) if fl else 0
        self.zone = {}
        room_of = {}
        for r, lab in zip(room_sets, labels):
            for c in r:
                room_of[c] = lab
        for c in self.open:
            self.zone[c] = room_of.get(c) or room_of.get(tuple(np.array(c) - u * self.height.get(c, 0))) or "room"
        ceil = parse_ceiling(ceiling)
        self.ceiling = ceil
        self.kept = set(self.walk)
        for c in self.open:
            z = self.zone[c]                 # a subtype (auxiliary controls) takes its kind's ceiling unless it has one
            n = ceil["zone"].get(z, ceil["zone"].get(layout.parent(z), ceil["global"]))
            if zoning_tier == "keep" or n == "source" or self.height[c] < n:
                self.kept.add(c)

    def _col(self, c):
        c = np.array(c)
        return tuple(c - self.up * int(np.dot(c, self.up)))


def stats(design):
    """Per room of a design (as the source built it): its label, walk and open-air cells, and the open height over
    each walk cell (the walk's own cell counts: 1 is a one-cell room)."""
    from .adjust import Site
    placed = {}
    for a in design["anchors"]:
        placed.setdefault(a["stage"], []).append(a)
    site = Site(design, placed, {"seed": 1, "placed": placed, "envelope": design.get("envelope")}, lambda s: 1.0)
    sp = site.space
    out = []
    for r, lab in zip(site.room_sets, site.room_labels):
        w = [c for c in sp.walk if c in r]
        if not w:
            continue
        hs = []
        for c in w:
            h, n = 1, tuple(np.array(c) + sp.up)
            while n in sp.open:
                h += 1
                n = tuple(np.array(n) + sp.up)
            hs.append(h)
        out.append({"label": lab, "walk": len(w), "open": sum(1 for c in sp.open if sp.zone.get(c) == lab and c in r),
                    "heights": {"median": float(np.median(hs)), "max": int(max(hs)), "min": int(min(hs))}})
    return out


def corpus(only=None):
    """Every design's rooms (the corpus, the sample, the game's): research/corpus/rooms.json, and the ceiling
    heights per zone (the ceiling knob's learned values, knobs.json) where there's a walk to measure over."""
    import sys
    import time
    from .. import design as design_mod, report
    rows = []
    srcs = ["%s:%s" % x for x in report.sources()]
    if only:
        srcs = [x for x in srcs if any(o in x for o in only)]
    t0 = time.time()
    for i, src in enumerate(srcs):
        try:
            d, _ = design_mod.cached(src)
        except Exception as e:                          # noqa: BLE001 - one design's failure is reported, not fatal
            print("could not read %s: %s" % (src, e), file=sys.stderr)
            continue
        if d["plan"].get("walk") is None:
            continue                                    # small grid, or not walked
        try:
            for r in stats(d):
                rows.append(dict(r, src=src, cls=d["class"]))
        except Exception as e:                          # noqa: BLE001
            print("could not measure %s: %s" % (src, e), file=sys.stderr)
        print("%d/%d %s (%.0f s)" % (i + 1, len(srcs), src, time.time() - t0), flush=True)
    out = os.path.join(paths.ROOT, "research", "corpus", "rooms.json")
    json.dump(rows, open(out, "w", encoding="utf-8"), indent=0)
    by = collections.defaultdict(list)
    for r in rows:
        by[r["label"]].append(r["heights"]["max"])
    learned = {z: [int(np.percentile(v, 10)), float(np.median(v)), int(np.percentile(v, 90)), len(v)]
               for z, v in sorted(by.items()) if len(v) >= 3}
    p = os.path.join(paths.DATA, "knobs.json")
    txt = open(p, encoding="utf-8").read()
    k = json.loads(txt, object_pairs_hook=collections.OrderedDict)
    for x in k["zoning"]["knobs"]:
        if x["id"] == "ceiling":
            x["learned"] = {"measure": "a room's tallest open air over its walk, in cells (10th, median, 90th "
                                       "percentile, rooms)", "by_zone": learned}
    open(p, "w", encoding="utf-8", newline="").write(json.dumps(k, indent=1, ensure_ascii=False) + "\n")
    print("wrote %s (%d rooms) and the ceiling knob's learned values:" % (out, len(rows)))
    for z, (lo, med, hi, n) in learned.items():
        print("  %-14s %d rooms: %.1f (%d-%d)" % (z, n, med, lo, hi))
    return 0
