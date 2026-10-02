"""Calibration survey: how sun blocks (solar panels, oxygen farms, algae farms) are placed across the corpus
(the owner, 2026-10-02: they can face any direction; lying flat facing up and down is the III's style).

For every sun block in every analysed blueprint (report.sources(): the corpus, the sample and the game set; never
the owner's local blueprints):
  grid      main, a sub-grid (and the joint that carries it: a rotor or hinge makes a sun tracker), or docked craft
  facing    its panel's normal (the block's Forward: two-sided) in the design's frame: up/down, left/right,
            forward/back, or angled (a sub-grid turned off the axes)
  surface   where on the main grid: top (nothing of the grid above it), bottom, side, end (bow or stern), or inset
  row       how many of the same block, facing the same way, share an edge with it
  backing   the family of what's behind its back

  python research/tools/sun_survey.py      -> research/corpus/sun_blocks.json, research/sun-blocks.md
"""
import collections
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))

from generator import paths, report  # noqa: E402
from generator.analyze import frame  # noqa: E402
from generator.analyze.model import Model  # noqa: E402
from generator.analyze.shell import ship_axes, ship_dir  # noqa: E402

SUN = ("SolarPanel", "OxygenFarm")
OUT_JSON = os.path.join(paths.ROOT, "research", "corpus", "sun_blocks.json")
OUT_MD = os.path.join(paths.ROOT, "research", "sun-blocks.md")


def is_sun(b):
    return b.type in SUN or "AlgaeFarm" in b.key


def kind(b):
    return "solar panel" if b.type == "SolarPanel" else "oxygen farm" if b.type == "OxygenFarm" else "algae farm"


def carrier(model, g):
    """How a grid is held: ("main",), ("sub-grid", joint type), or ("docked",)."""
    if g is model.main:
        return ("main", "")
    top = g
    while top.parent is not None and top.parent is not model.main:
        top = top.parent
    if top.parent is model.main and top.joint is not None:
        j = top.joint
        name = "hinge" if "Hinge" in (j.subtype or "") else {"MotorStator": "rotor", "MotorAdvancedStator": "rotor",
                                                             "ExtendedPistonBase": "piston", "PistonBase": "piston",
                                                             "MotorSuspension": "wheel"}.get(j.type, j.type)
        return ("sub-grid", name)
    return ("docked", "")


def survey():
    rows, designs = [], {}
    for kind_src, sid in report.sources():
        src = "%s:%s" % (kind_src, sid)
        try:
            m = Model(src)
            fr = frame.analyse(m)
        except Exception as e:                              # noqa: BLE001 - an unreadable source is skipped, said so
            print("skip %s: %s" % (src, e), file=sys.stderr)
            continue
        f, u, r = ship_axes(fr)
        main = m.main
        M = np.asarray(main.R, float)
        occ = main.occ
        n = 0
        for g in m.grids:
            sun = [b for b in g.blocks if is_sun(b)]
            if not sun:
                continue
            held = carrier(m, g)
            Rg = np.asarray(g.R, float)
            by_cell = {c: b for b in sun for c in b.cells()}
            for b in sun:
                v = M.T @ (Rg @ np.array(b.vec("Forward"), float))          # its normal in the main grid's axes
                vi = np.rint(v).astype(int)
                facing = ship_dir(vi, f, u, r) if np.allclose(v, vi, atol=0.05) else "angled"
                surface, backing = "", ""
                if g is main:
                    cells = b.cells()

                    def clear(d):
                        d = np.array(d)
                        return all(not any(tuple(np.array(c) + d * j) in occ for j in range(1, 40)) for c in cells)
                    names = {"top": u, "bottom": -u, "side": r, "side ": -r, "end": f, "end ": -f}
                    surface = next((k.strip() for k, d in names.items() if clear(d)), "inset")
                    fv = np.array(b.vec("Forward"))
                    behind = collections.Counter()
                    for c in cells:
                        for s in (1, -1):
                            x = occ.get(tuple(np.array(c) - fv * s))
                            if x is not None and x is not b and not is_sun(x):
                                behind[x.lib.get("family") or x.type] += 1
                    backing = behind.most_common(1)[0][0] if behind else "nothing"
                # a row: the same block, the same way, sharing an edge
                row = set()
                for c in b.cells():
                    for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
                        o = by_cell.get((c[0] + d[0], c[1] + d[1], c[2] + d[2]))
                        if o is not None and o is not b and o.key == b.key and o.fwd == b.fwd:
                            row.add(id(o))
                rows.append({"src": src, "kind": kind(b), "key": b.key, "grid": held[0], "joint": held[1],
                             "facing": facing, "surface": surface, "row": len(row), "backing": backing,
                             "large": g.large})
                n += 1
        if n:
            designs[src] = {"name": m.name, "sun blocks": n}
    return rows, designs


def summarise(rows, designs):
    out = {"blocks": len(rows), "designs": len(designs)}
    by = lambda key, rs: collections.Counter(x[key] for x in rs)       # noqa: E731
    out["by kind"] = dict(by("kind", rows))
    out["by grid"] = dict(collections.Counter("%s%s" % (x["grid"], " (%s)" % x["joint"] if x["joint"] else "") for x in rows))
    main = [x for x in rows if x["grid"] == "main"]
    out["main: facing"] = dict(by("facing", main))
    out["main: surface"] = dict(by("surface", main))
    out["main: backing"] = dict(by("backing", main).most_common(10))
    out["main: in a row"] = round(sum(1 for x in main if x["row"]) / max(len(main), 1), 2)
    out["main: facing by surface"] = {s: dict(by("facing", [x for x in main if x["surface"] == s])) for s in by("surface", main)}
    out["designs: facings used"] = dict(collections.Counter(
        "+".join(sorted({x["facing"] for x in main if x["src"] == src})) for src in designs
        if any(x["src"] == src for x in main)))
    out["designs with trackers"] = sorted({x["src"] for x in rows if x["grid"] == "sub-grid" and x["joint"] in ("rotor", "hinge")})
    out["by kind: facing"] = {k: dict(by("facing", [x for x in main if x["kind"] == k])) for k in by("kind", rows)}
    return out


def main():
    rows, designs = survey()
    s = summarise(rows, designs)
    json.dump({"summary": s, "designs": designs, "blocks": rows}, open(OUT_JSON, "w", encoding="utf-8"), indent=1)
    L = ["# Sun blocks: how builders place them (calibration survey)", "",
         "`research/tools/sun_survey.py` over the analysed blueprints (corpus, sample, game set; never the owner's",
         "local blueprints). %d sun blocks in %d designs." % (s["blocks"], s["designs"]), ""]
    for k, v in s.items():
        if k in ("blocks", "designs"):
            continue
        L.append("- **%s:** %s" % (k, json.dumps(v)))
    open(OUT_MD, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
