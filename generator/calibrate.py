"""Calibration: tune the analysis's guesses against what the designs say they are.

  python -m generator calibrate [--write]     report agreement; --write stores the fitted baselines and
                                              sub-class weighting in data/roles.json and data/classes.json
                                              and the learned ranges in data/knobs.json

Labels: a design's title (and, for the sample, its Workshop tags) is a weak label of what its builder meant:
"miner", "freighter", "frigate", "rover", "station" ... (TITLE_WORDS). Only designs whose title says
something are scored. Measured before and after fitting:
  class      the analysis's class against the label's (ship, station or base, rover)
  role       the label's role is among the design's top two roles
  sub-class  the label's sub-class (fighter, corvette, frigate, destroyer, cruiser, carrier, miner,
             freighter, explorer, shuttle ...) is the one picked

Fitted:
  baselines  per tell, the basic kit a design carries whatever its role: a + b per 1000 blocks, the
             corpus median (a = median count of the smallest third, b = median of the rest per 1000
             blocks), so a role scores only on what exceeds the typical design; never on a tell that is
             a role's defining kit in few designs (median zero stays zero)
  scoring    how fast a tell saturates with design size, and prior vs fitted baselines, by role agreement
  sub-class  block ranges widened to take in labelled designs (up to 3 times outside), and how much block
             count weighs against role fit, by a small search over the weighting
  ranges     the p10 / median / p90 of each knob's measure per class, written as `learned` beside the knob
"""
import collections
import json
import math
import os
import re

import numpy as np

from . import aggregate, paths
from .analyze import roles as roles_mod

TITLE_WORDS = [
    # (pattern, what it says)
    (r"\b(rover|truck|buggy|crawler|tank|apc|car|jeep|vehicle|trailer|off-road|mbv)\b", {"class": "rover"}),
    (r"\b(colony ship|ship|shuttle|freighter|frigate|corvette|cruiser|destroyer|carrier|fighter|bomber|drone)\b",
     {"class": "ship"}),
    (r"\b(station|outpost|platform|starbase|hub|colony|shipyard|depot|bastion|tower|landing pad|airbase|base)\b",
     {"class": "station"}),
    (r"\b(miner|mining|drill|driller|excavator|harvester|prospector|ore)\b", {"role": "mining", "sub": "miner"}),
    (r"\b(welder|builder|construction|constructor)\b", {"role": "construction"}),
    (r"\b(salvage|salvager|scrap|scavenger|grinder)\b", {"role": "salvage"}),
    (r"\b(refinery|forge|smelter)\b", {"role": "refinement"}),
    (r"\b(freighter|hauler|cargo|logistics|trader|courier|lifter)\b", {"role": "trade", "sub": "freighter"}),
    (r"\b(carrier|supercarrier)\b", {"role": "hangar", "sub": "carrier"}),
    (r"\b(fighter|interceptor)\b", {"role": "military", "sub": "fighter"}),
    (r"\b(bomber)\b", {"role": "military", "sub": "bomber"}),
    (r"\b(corvette|gunboat|patrol)\b", {"role": "military", "sub": "corvette"}),
    (r"\b(frigate)\b", {"role": "military", "sub": "frigate"}),
    (r"\b(destroyer|star destroyer)\b", {"role": "military", "sub": "destroyer"}),
    (r"\b(cruiser|battlecruiser|battleship|dreadnought)\b", {"role": "military", "sub": "cruiser"}),
    (r"\b(assault|defense|defence|defender|security|warship|gunship|military|combat|superiority)\b",
     {"role": "military"}),
    (r"\b(explorer|exploration|scout|recon|survey|pathfinder)\b", {"role": "exploration", "sub": "explorer"}),
    (r"\b(research|science|lab|laboratory)\b", {"role": "survey"}),
    (r"\b(shuttle|transport|passenger|liner)\b", {"role": "transport", "sub": "shuttle"}),
    (r"\b(habitat|agri|farm|colony ship)\b", {"role": "habitat"}),
    (r"\b(relay|beacon|comms|antenna)\b", {"role": "relay"}),
    (r"\b(tanker|fuel)\b", {"role": "logistics"}),
    (r"\b(medical|rescue|hospital)\b", {"role": "medical"}),
    (r"\b(command|flagship)\b", {"role": "command"}),
]
CLASS_OF = {"ship": "ship", "station": "station", "base": "station", "rover": "rover"}


# in the game's prefab names, codes and faction or mission words say who flies it or what the contract is,
# not what it is: C00_Builder_Hauler is the Builder faction's hauler, Salvage_... a wreck to salvage
GAME_TOKENS = {"builder", "mining", "military", "pirate", "salvage", "repair", "bounty", "escort", "derelict",
               "eco", "economy", "encounter", "factorum", "hauling", "search", "acquisition", "ds", "ge", "re",
               "frozen", "rusted", "planetary", "mk"}


def words(name, game=False):
    """A title as words: prefab names like 'C00_Builder_Hauler' or 'RespawnRover' split at _ and case;
    for the game's own prefabs, without their code, faction and mission words (GAME_TOKENS)."""
    t = re.sub(r"[_\-]+", " ", name or "")
    t = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", t)
    ws = t.lower().split()
    if game:
        ws = [w for w in ws if w not in GAME_TOKENS and not re.fullmatch(r"[a-z]?\d+[a-z]?|[a-z]\d+|mk\.?\d*|\d+", w)]
    return " ".join(ws)


def label(name, tags=(), game=False):
    t = words(name, game)
    out = {}
    for pat, says in TITLE_WORDS:
        if re.search(pat, t):
            for k, v in says.items():
                out.setdefault(k, v)
    if "class" not in out and tags:
        # Workshop tags when the title doesn't say (only one class tag: several means the author hedged)
        cls = [c for c in ("rover", "ship") if c in tags]
        if len(cls) == 1:
            out["class"] = cls[0]
    return out


def reports():
    tags = {}
    if os.path.exists(paths.SAMPLE_LIST):
        for b in json.load(open(paths.SAMPLE_LIST, encoding="utf-8"))["blueprints"]:
            tags[b["id"]] = b["tags"]
    out = []
    game = {}
    if os.path.exists(paths.GAME_LIST):
        for b in json.load(open(paths.GAME_LIST, encoding="utf-8"))["blueprints"]:
            game[b["src"]] = b["categories"]
    for r in aggregate.load():
        if not r.get("roles") or "tell_counts" not in r["roles"]:
            continue
        r["_label"] = label(r["name"], tags.get(r["src"].split(":")[1], ()), r["src"].startswith("game:"))
        cats = game.get(r["src"], [])
        if "respawn ship" in cats and "class" not in r["_label"]:
            r["_label"]["class"] = "rover" if "rover" in words(r["name"], True) else "ship"
        if "economy station" in cats:
            r["_label"]["class"] = "station"
        out.append(r)
    return out


def score(rs, roles, classes, size_weight=None, only=None):
    """Agreement with the labels, re-scoring the stored tell counts with the given role data. only:
    'player' (the subscriptions and the sample) or 'game' (the game's prefabs), else every design."""
    if only == "player":
        rs = [r for r in rs if not r["src"].startswith("game:")]
    elif only == "game":
        rs = [r for r in rs if r["src"].startswith("game:")]
    res = {"class": [0, 0], "role": [0, 0], "sub": [0, 0]}
    misses = collections.defaultdict(list)
    for r in rs:
        lab, ro = r["_label"], r["roles"]
        c0 = roles_mod.class_from(ro["class_signals"]) if "class_signals" in ro else ro["class"]
        cls = "station" if c0 in ("station", "base") else c0
        m, _ = roles_mod.mix_from_counts(ro["tell_counts"], ro["blocks"], roles)
        if "class" in lab:
            res["class"][1] += 1
            ok = lab["class"] == cls
            res["class"][0] += ok
            if not ok:
                misses["class"].append((r["name"], lab["class"], cls))
        if "role" in lab:
            res["role"][1] += 1
            top = list(m)[:2]
            ok = lab["role"] in top
            res["role"][0] += ok
            if not ok:
                misses["role"].append((r["name"], lab["role"], ", ".join("%s %.2f" % (k, v) for k, v in list(m.items())[:3])))
        if "sub" in lab and c0 in classes and lab["sub"] in classes[c0]["sub_classes"]:
            res["sub"][1] += 1
            sc = roles_mod.sub_class(c0, ro["blocks"], m, classes, size_weight)["name"]
            ok = sc == lab["sub"]
            res["sub"][0] += ok
            if not ok:
                misses["sub"].append((r["name"], lab["sub"], sc, ro["blocks"]))
    return res, misses


def fit_baselines(rs, roles):
    """Per tell: a + b per 1000 blocks, the corpus median kit."""
    tells = sorted({t for k, s in roles.items() if not k.startswith("_") for t in s["tells"]})
    sizes = np.array([r["roles"]["blocks"] for r in rs], float)
    small = sizes <= np.percentile(sizes, 33)
    out = {}
    for t in tells:
        c = np.array([r["roles"]["tell_counts"].get(t, 0) for r in rs], float)
        a = float(np.median(c[small]))
        per_k = (c[~small] - a) / (sizes[~small] / 1000.0)
        b = max(0.0, float(np.median(per_k)))
        if a == 0 and b == 0:
            continue
        out[t] = [round(a, 1), round(b, 2)]
    return out


def fit_strong(rs, roles):
    """Per tell: the 75th-percentile count per 1000 blocks among designs that have it (a design that really
    uses the tell), the count at which it saturates under relative scoring."""
    tells = sorted({t for k, s in roles.items() if not k.startswith("_") for t in s["tells"]})
    out = {}
    for t in tells:
        rates = [r["roles"]["tell_counts"].get(t, 0) / (r["roles"]["blocks"] / 1000.0) for r in rs
                 if r["roles"]["tell_counts"].get(t, 0) > 0]
        if len(rates) >= 3:
            out[t] = round(float(np.percentile(rates, 75)), 2)
    return out


def learned_ranges():
    """Knob id -> {class: [p10, median, p90]} from the aggregate's measures."""
    agg = json.load(open(aggregate.OUT_JSON, encoding="utf-8"))["ranges"]
    MAP = {("envelope", "symmetry"): "symmetry", ("skin", "heavy_share"): "armour.heavy_share",
           ("skin", "shape_cube"): "armour.mix.cube", ("skin", "shape_slope"): "armour.mix.1:1",
           ("skin", "shape_2to1"): "armour.mix.2:1", ("skin", "shape_tip"): "armour.mix.tip",
           ("skin", "panels"): "armour.mix.panel", ("envelope", "length"): "hull.length",
           ("envelope", "width"): "hull.width", ("envelope", "height"): "hull.height",
           ("networks", "conveyor_networks"): "conveyor.networks", ("stock", "fill"): "stock.share",
           ("docked", "docked_count"): "docked.count"}
    out = {}
    for (stage, knob), measure in MAP.items():
        per = {}
        for grp, vals in agg.items():
            p = vals.get(measure) if isinstance(vals, dict) else None
            if p:
                per[grp] = [p["p10"], p["median"], p["p90"]]
        out[(stage, knob)] = {"measure": measure, "by_class": per}
    return out


def fit_ranges(rs, classes):
    """Widen a sub-class's block range to take in labelled designs up to 3 times outside it; farther ones
    (fiction-scale "star destroyers") stay misses."""
    out = json.loads(json.dumps(classes))
    for r in rs:
        lab, ro = r["_label"], r["roles"]
        sub = lab.get("sub")
        cls = roles_mod.class_from(ro["class_signals"]) if "class_signals" in ro else ro["class"]
        if not sub or cls not in out or sub not in out[cls]["sub_classes"]:
            continue
        sc = out[cls]["sub_classes"][sub]
        lo, hi = sc["blocks"]
        n = ro["blocks"]
        if lo / 3 <= n < lo:
            sc["blocks"][0] = n
        elif hi < n <= hi * 3:
            sc["blocks"][1] = n
        else:
            continue
        sc.setdefault("fitted_from", []).append("%s (%d blocks)" % (r["name"], n))
    return out


def priors(roles, classes):
    """The data as it was before any calibration: a written calibration keeps the priors beside what it
    fitted (_baseline_prior, blocks_prior), so running it again starts from them, not from its own output."""
    roles = json.loads(json.dumps(roles))
    if "_baseline_prior" in roles:
        roles["_baseline"] = roles.pop("_baseline_prior")
    roles.pop("_strong", None)
    roles.pop("_scoring", None)
    classes = json.loads(json.dumps(classes))
    for cls, spec in classes.items():
        if cls.startswith("_"):
            continue
        for sc in spec["sub_classes"].values():
            if "blocks_prior" in sc:
                sc["blocks"] = sc.pop("blocks_prior")
            sc.pop("fitted_from", None)
    classes.pop("_scoring", None)
    return roles, classes


def run(write=False):
    roles, classes = priors(roles_mod.load_roles(), roles_mod.load_classes())
    rs = reports()
    labelled = sum(1 for r in rs if r["_label"])
    before, _ = score(rs, roles, classes)
    fitted_base = {"about": "Kit any design carries whatever its role, as [a, b]: a + b per 1000 blocks, "
                            "subtracted from a tell's count before it scores. Fitted by `python -m generator "
                            "calibrate` from %d designs: a is the median count of the smallest third, b the "
                            "median of the rest per 1000 blocks." % len(rs)}
    fitted_base.update(fit_baselines(rs, roles))
    # the saturation scale and which baselines, chosen by role agreement
    trials = []
    for base_name, base in (("prior", roles["_baseline"]), ("fitted", fitted_base)):
        for per in (None, 250, 500, 1000, 2000):
            cand = json.loads(json.dumps(roles))
            cand["_baseline"] = base
            cand["_scoring"] = {"saturate_per_blocks": per}
            res, _ = score(rs, cand, classes, only="player")
            res_all, _ = score(rs, cand, classes)
            trials.append(((res["role"][0], res_all["role"][0]), base_name, per, cand))
    # relative saturation: each tell's 75th-percentile rate per 1000 blocks among designs that have it
    strong = fit_strong(rs, roles)
    for base_name, base in (("prior", roles["_baseline"]), ("fitted", fitted_base)):
        cand = json.loads(json.dumps(roles))
        cand["_baseline"], cand["_strong"] = base, strong
        cand["_scoring"] = {"saturate_per_blocks": None, "relative": True}
        res, _ = score(rs, cand, classes, only="player")
        res_all, _ = score(rs, cand, classes)
        trials.append(((res["role"][0], res_all["role"][0]), base_name, "relative", cand))
    # per tell: from the priors, take a tell's fitted baseline wherever that doesn't lower agreement
    best_trial = max(trials, key=lambda t: t[0])
    mixed = json.loads(json.dumps(best_trial[3]))
    mixed["_baseline"] = json.loads(json.dumps(roles["_baseline"]))
    def key(x):
        return (score(rs, x, classes, only="player")[0]["role"][0], score(rs, x, classes)[0]["role"][0])
    cur = key(mixed)
    switched = []
    for t, v in sorted(fitted_base.items()):
        if t == "about":
            continue
        cand = json.loads(json.dumps(mixed))
        cand["_baseline"][t] = v
        k = key(cand)
        if k >= cur:
            mixed, cur = cand, k
            switched.append(t)
    mixed["_baseline"]["about"] = ("Kit any design carries whatever its role, as [a, b]: a + b per 1000 blocks, "
                                   "subtracted from a tell's count before it scores. Fitted by `python -m generator "
                                   "calibrate` from %d designs (a: median count of the smallest third; b: median of "
                                   "the rest per 1000 blocks) for %s; the priors kept where the fit lowered agreement "
                                   "with the designs' titles." % (len(rs), ", ".join(switched) or "no tell"))
    trials.append((cur, "per-tell", best_trial[2], mixed))
    trials.sort(key=lambda t: (tuple(-x for x in t[0]), {"per-tell": 0, "fitted": 1, "prior": 2}[t[1]], str(t[2])))
    _, base_name, per, fitted = trials[0]
    fitted["_scoring"]["about"] = ("saturate_per_blocks: a tell saturates after about 2 blocks on a design up to this "
                                   "size, more beyond it (square root); chosen by `python -m generator calibrate`")
    after, _ = score(rs, fitted, classes)
    # ranges widen to player-built designs only: the game's prefabs are named for factions and missions,
    # and would stretch a freighter down to a 49-block ferry
    classes2 = fit_ranges([r for r in rs if not r["src"].startswith("game:")], classes)
    best = None
    for w in (0.2, 0.35, 0.5, 0.65, 0.8):
        res, _ = score(rs, fitted, classes2, size_weight=w, only="player")
        res_all, _ = score(rs, fitted, classes2, size_weight=w)
        k = (res["sub"][0], res_all["sub"][0], -abs(w - 0.4))
        if best is None or k > best[0]:
            best = (k, w, res)
    best_w = best[1]
    final, misses = score(rs, fitted, classes2, size_weight=best_w)

    def pc(x):
        return "%d/%d (%.0f %%)" % (x[0], x[1], 100 * x[0] / x[1]) if x[1] else "–"

    n_corpus = sum(1 for r in rs if r["src"].startswith("corpus:"))
    L = ["# Calibration", "",
         "Generated by `python -m generator calibrate`. %d designs analysed: the owner's %d subscriptions, the "
         "extra Workshop sample, and the game's spawned prefabs; %d with a title, tags or spawn category that say "
         "what they are (the labels: `generator/calibrate.py` TITLE_WORDS; in game prefab names the code, faction "
         "and mission words are left out, GAME_TOKENS). Titles are weak labels: a 'star destroyer' of 62,000 "
         "blocks is fiction-sized, a 'mobile base' may be a rover. The fit is chosen by the player-built designs' "
         "agreement (what the generator learns from), the game's breaking ties." % (len(rs), n_corpus, labelled), "",
         "| Check | Before | Roles: %s baselines, saturation per %s blocks | + sub-class ranges and weighting (size %.2f) |"
         % (base_name, per, best_w), "|---|---|---|---|"]
    stages = [(roles, classes, None), (fitted, classes, None), (fitted, classes2, best_w)]
    for k, name in (("class", "Class"), ("role", "Label's role in the top two"), ("sub", "Sub-class")):
        for who, label_ in (("player", "player-built"), ("game", "game prefabs")):
            cells = [pc(score(rs, ro_, cl_, w_, only=who)[0][k]) for ro_, cl_, w_ in stages]
            L.append("| %s, %s | %s |" % (name, label_, " | ".join(cells)))
    L += ["", "Role scoring trials (baselines/saturation: role agreement): " + ", ".join(
        "%s/%s %d (all %d)" % (b, p, n[0], n[1]) for n, b, p, _ in sorted(trials, key=lambda t: (t[1], str(t[2])))),
          "", "Per-tell baselines: fitted for %s; prior for the rest." % (", ".join(switched) or "none")]
    L += ["", "## Baselines", "", "| Tell | Prior | Fitted (a + b per 1000 blocks) |", "|---|---|---|"]
    fb = fit_baselines(rs, roles)
    for t in sorted(set(fb) | {k for k in roles["_baseline"] if k != "about"}):
        L.append("| %s | %s | %s |" % (t, roles["_baseline"].get(t, "–"), "%s + %s" % tuple(fb[t]) if t in fb else "–"))
    L += ["", "## Sub-class ranges widened", ""]
    for cls, spec in classes2.items():
        if cls.startswith("_"):
            continue
        for name, sc in spec["sub_classes"].items():
            if sc.get("fitted_from"):
                L.append("- %s %s: %s → %s, from %s" % (cls, name, classes[cls]["sub_classes"][name]["blocks"], sc["blocks"],
                                                        "; ".join(sc["fitted_from"])))
    for k, name in (("class", "Class misses (label, analysis)"), ("role", "Role misses (label, top roles)"),
                    ("sub", "Sub-class misses (label, picked, blocks)")):
        L += ["", "## " + name, ""]
        for m in misses[k]:
            L.append("- " + " — ".join(str(x) for x in m))
    text = "\n".join(L) + "\n"
    open(os.path.join(paths.ROOT, "research", "calibration.md"), "w", encoding="utf-8").write(text)
    print(text[:4000])
    if write:
        fitted["_baseline_prior"] = roles["_baseline"]
        for cls, spec in classes2.items():
            if cls.startswith("_"):
                continue
            for name, sc in spec["sub_classes"].items():
                if sc.get("fitted_from"):
                    sc["blocks_prior"] = classes[cls]["sub_classes"][name]["blocks"]
        json.dump(fitted, open(os.path.join(paths.DATA, "roles.json"), "w", encoding="utf-8"), indent=1)
        classes2.setdefault("_scoring", {})["sub_class_size_weight"] = best_w
        classes2["_scoring"]["about"] = "sub_class_size_weight: how much block count weighs against role fit (calibrate.py)"
        json.dump(classes2, open(os.path.join(paths.DATA, "classes.json"), "w", encoding="utf-8"), indent=1)
        kn = json.load(open(os.path.join(paths.DATA, "knobs.json"), encoding="utf-8"))
        for (stage, knob), v in learned_ranges().items():
            for k in kn.get(stage, {}).get("knobs", []):
                if k["id"] == knob:
                    k["learned"] = v
        json.dump(kn, open(os.path.join(paths.DATA, "knobs.json"), "w", encoding="utf-8"), indent=1)
        print("wrote data/roles.json, data/classes.json, data/knobs.json")
    return before, after, final
