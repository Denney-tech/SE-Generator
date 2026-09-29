"""Style measures of the reference corpus: the quantities a generator's knobs would control.

  python research/tools/corpus_style.py        writes research/corpus/style.json, prints a table

Per blueprint (main grid unless noted): armour share; heavy share of the armour; the armour shape mix
(cubes, 1:1 slopes and corners, 2:1 pieces, tips, panels, round); mirror symmetry across the best
axis; palette size and the top colours' shares; the theme mix of the non-armour blocks; sub-grids by
joint and grid size.
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import corpus  # noqa: E402

ROOT = corpus.ROOT


def shape(sub):
    s = sub.replace("Heavy", "").replace("Large", "").replace("Small", "")
    if "Panel" in s:
        return "panel"
    if "Round" in s:
        return "round"
    if "Tip" in s:
        return "tip"
    if "2Base" in s or "2" in s and ("Slope" in s or "Corner" in s):
        return "2:1"
    if s.endswith("ArmorBlock") or s == "BlockArmorBlock" or "ArmorBlock" in s and "Slope" not in s and "Corner" not in s:
        return "cube"
    if "Slope" in s or "Corner" in s:
        return "1:1"
    return "other"


def symmetry(blocks):
    """The best mirror score over the three axes: the share of blocks with a same-subtype block at the
    mirrored cell (mirror plane through the grid's bounding-box centre)."""
    best = (0.0, "-")
    cells = {}
    for t, st, m, f, u, col in blocks:
        cells[m] = st
    if not cells:
        return best
    for ax, name in ((0, "x"), (1, "y"), (2, "z")):
        lo = min(c[ax] for c in cells)
        hi = max(c[ax] for c in cells)
        hits = 0
        for c, st in cells.items():
            m = list(c)
            m[ax] = lo + hi - c[ax]
            if cells.get(tuple(m)) == st:
                hits += 1
        score = hits / len(cells)
        if score > best[0]:
            best = (score, name)
    return best


def main():
    cat = json.load(open(os.path.join(ROOT, "reference", "block_catalogue.json"), encoding="utf-8"))
    rows = []
    for wid, path in corpus.blueprints():
        try:
            bp = corpus.parse(path)
        except Exception as e:           # noqa: BLE001 - a corrupt file is reported, not fatal
            print("unreadable %s: %s" % (wid, e), file=sys.stderr)
            continue
        main_g = max(bp["grids"], key=lambda g: len(g["blocks"]))
        blocks = main_g["blocks"]
        armour = [b for b in blocks if "Armor" in b[1] or cat.get("%s/%s" % (b[0], b[1]), {}).get("family", "").endswith("armour")]
        heavy = [b for b in armour if "Heavy" in b[1]]
        shapes = collections.Counter(shape(b[1]) for b in armour)
        themes = collections.Counter()
        for b in blocks:
            e = cat.get("%s/%s" % (b[0], b[1]))
            if e and b not in armour:
                for th in e["themes"]:
                    themes[th] += 1
        colours = collections.Counter(b[5] for g in bp["grids"] for b in g["blocks"] if b[5] is not None)
        total_c = sum(colours.values()) or 1
        sym, axis = symmetry(blocks)
        subs = collections.Counter()
        for g in bp["grids"]:
            if g is not main_g:
                subs[g["size"].lower()] += 1
        n = len(blocks)
        rows.append({"id": wid, "name": bp["name"], "blocks": n,
                     "armour_share": round(len(armour) / max(n, 1), 2),
                     "heavy_share": round(len(heavy) / max(len(armour), 1), 2),
                     "shapes": {k: round(v / max(len(armour), 1), 2) for k, v in shapes.most_common()},
                     "symmetry": round(sym, 2), "mirror_axis": axis,
                     "colours": len(colours),
                     "top_colours": [[corpus.hsv_to_hex(c), round(k / total_c, 2)] for c, k in colours.most_common(4)],
                     "themes": {k: v for k, v in themes.most_common(6)},
                     "subgrids": dict(subs)})
    json.dump(rows, open(os.path.join(ROOT, "research", "corpus", "style.json"), "w", encoding="utf-8"), indent=1)
    for r in sorted(rows, key=lambda r: -r["blocks"]):
        print("%-34.34s %6d  armour %.2f heavy %.2f  sym %.2f(%s)  colours %3d  top %s  shapes %s" % (
            r["name"], r["blocks"], r["armour_share"], r["heavy_share"], r["symmetry"], r["mirror_axis"],
            r["colours"], " ".join("%s:%.2f" % tuple(c) for c in r["top_colours"][:3]),
            " ".join("%s %.2f" % kv for kv in r["shapes"].items())))


if __name__ == "__main__":
    main()
