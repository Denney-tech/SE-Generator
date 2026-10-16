"""The roomless corpus (a trial, the owner, 2026-10-16): grids with no rooms, analysed apart until the roomless pass
(analyze/passes/roomless.py) is worth integrating into the full corpus (then checked for regressions there).

  python -m generator analyse --roomless [--only SRC,...] [--refresh]

Sources (research/roomless/sources.json, made once and kept, --refresh to remake it): every corpus design whose last
full analysis (build/generator/analysis/) found no rooms, and the game's props (research/corpus/game.json: kind
"prop", the world-start set pieces and legacy content the full corpus leaves out). Each is analysed with the roomless
pass on into build/generator/analysis-roomless/; the summary (research/roomless/analysis.md and .json) sets each
verdict beside the labels known for it, for calibration:
  the game's own   a prefab's spawn-group categories (drone, drop container, contract, encounters ...); a prop
  names            telling words in the design's or its blocks' names (drone, missile, torpedo, probe, satellite ...)
"""
import collections
import re
import glob
import json
import os
import time

from . import paths, report

DIR = os.path.join(paths.ROOT, "research", "roomless")
SOURCES = os.path.join(DIR, "sources.json")
OUT = os.path.join(paths.BUILD, "analysis-roomless")
WORDS = ("drone", "missile", "torpedo", "probe", "satellite", "relay", "container", "pod", "mine", "decoy", "turret",
         "rover", "fighter", "bomber", "shuttle", "cargo", "miner", "drill", "welder", "grinder", "prop", "statue",
         "wreck", "debris", "beacon", "station", "outpost", "platform", "trailer", "module")


def _game():
    try:
        return {b["src"]: b for b in json.load(open(paths.GAME_LIST, encoding="utf-8"))["blueprints"]}
    except (OSError, ValueError, KeyError):
        return {}


def sources(refresh=False):
    if not refresh and os.path.exists(SOURCES):
        return json.load(open(SOURCES, encoding="utf-8"))
    out = []
    for f in sorted(glob.glob(os.path.join(report.OUT, "*.json"))):
        try:
            r = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not (r.get("layout") or {}).get("rooms"):
            out.append(r["src"])
    out += sorted(src for src, b in _game().items() if b.get("kind") == "prop" and src not in out)
    os.makedirs(DIR, exist_ok=True)
    json.dump(out, open(SOURCES, "w", encoding="utf-8"), indent=1)
    return out


def labels(src, r, game):
    b = game.get(src) or {}
    lab = {"game": [c for c in b.get("categories") or [] if not c.startswith(("world start", "unspawned"))],
           "prop": b.get("kind") == "prop"}
    text = (r.get("name") or "").lower()
    lab["words"] = [w for w in WORDS if re.search(r"(^|[^a-z])%s(s|es)?([^a-z]|$)" % w, text)]
    return lab


def run(only=None, refresh=False):
    from .analyze.passes import roomless as rl
    rl.ENABLED = True
    srcs = sources(refresh)
    if only:
        srcs = [s for s in srcs if s in only or s.split(":", 1)[-1] in only]
    os.makedirs(OUT, exist_ok=True)
    game = _game()
    rows = []
    for src in srcs:
        kind, i = src.split(":", 1)
        t = time.time()
        try:
            r = report.one(src, os.path.join(OUT, report.out_name(kind, i)))
        except Exception as e:                    # noqa: BLE001 - an unreadable blueprint is reported, not fatal
            print("%-44.44s FAILED %s" % (src, e))
            rows.append({"src": src, "error": str(e)})
            continue
        h = next((x for x in r.get("hypotheses") or [] if x["kind"] == "roomless kind"), None)
        if h is None and (r.get("layout") or {}).get("rooms"):
            print("%-40.40s has rooms (the full corpus's)" % r["name"])
            rows.append({"src": src, "name": r["name"], "has_rooms": True})
            continue
        lab = labels(src, r, game)
        row = {"src": src, "name": r["name"], "blocks": r.get("blocks"), "labels": lab,
               "kind": h["value"] if h else None, "confidence": h["confidence"] if h else None,
               "why": h["evidence"][0] if h and h["evidence"] else None,
               "alternatives": [a["value"] for a in (h or {}).get("alternatives") or []],
               "errors": [k for k in r.get("errors") or [] if not k.endswith("_trace")]}
        rows.append(row)
        print("%-40.40s %-26.26s %.2f  %-24.24s %s" % (r["name"], row["kind"], row["confidence"] or 0,
                                                     ",".join(lab["game"]) or ("prop" if lab["prop"] else ""),
                                                     ("ERR " + ",".join(row["errors"])) if row["errors"] else ""))
    summary(rows)
    return rows


def summary(rows):
    ok = [r for r in rows if r.get("kind")]
    roomed = sum(1 for r in rows if r.get("has_rooms"))
    kinds = collections.Counter(r["kind"] for r in ok)
    by_label = collections.defaultdict(collections.Counter)
    for r in ok:
        keys = r["labels"]["game"] or (["prop (the game's)"] if r["labels"]["prop"] else ["no label"])
        for k in keys:
            by_label[k][r["kind"]] += 1
    words = collections.defaultdict(collections.Counter)
    for r in ok:
        for w in r["labels"]["words"]:
            words[w][r["kind"]] += 1
    json.dump({"kinds": dict(kinds.most_common()), "by_label": {k: dict(v.most_common()) for k, v in by_label.items()},
               "by_word": {k: dict(v.most_common()) for k, v in words.items()}, "designs": rows},
              open(os.path.join(DIR, "analysis.json"), "w", encoding="utf-8"), indent=1)
    L = ["# The roomless corpus", "",
         "Grids with no rooms, analysed apart with the roomless pass (`analyze/passes/roomless.py`; "
         "`python -m generator analyse --roomless`): %d designs; %d have rooms after all (left to the full corpus); "
         "%d failed." % (len(ok), roomed, len(rows) - len(ok) - roomed), "",
         "## Verdicts", "", ", ".join("%s %d" % kv for kv in kinds.most_common()), "",
         "## Against the game's labels (its spawn groups; its props)", "", "| Label | Verdicts |", "|---|---|"]
    for k, c in sorted(by_label.items(), key=lambda kv: -sum(kv[1].values())):
        L.append("| %s (%d) | %s |" % (k, sum(c.values()), ", ".join("%s %d" % kv for kv in c.most_common())))
    L += ["", "## Against words in the names", "", "| Word | Verdicts |", "|---|---|"]
    for k, c in sorted(words.items(), key=lambda kv: -sum(kv[1].values())):
        L.append("| %s (%d) | %s |" % (k, sum(c.values()), ", ".join("%s %d" % kv for kv in c.most_common())))
    L += ["", "## Every design", "", "| Design | Labels | Verdict | Confidence | Why | Else |", "|---|---|---|---|---|---|"]
    for r in sorted(ok, key=lambda r: (r["kind"], r["name"])):
        lab = r["labels"]
        L.append("| %s | %s | %s | %.2f | %s | %s |" % (
            r["name"].replace("|", "/"), ", ".join(lab["game"] + (["prop"] if lab["prop"] else []) + lab["words"]),
            r["kind"], r["confidence"], (r["why"] or "").replace("|", "/"), ", ".join(r["alternatives"])))
    open(os.path.join(DIR, "analysis.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("wrote %s and analysis.json" % os.path.join(DIR, "analysis.md"))
