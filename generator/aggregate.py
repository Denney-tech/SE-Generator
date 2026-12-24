"""The corpus pass: every blueprint's analysis (build/generator/analysis/<id>.json) turned into what
the generator learns from (plan, phase 1).

  build()   writes research/corpus/analysis.json (the learned data) and research/analysis.md (a summary)

Learned:
  ranges      every numeric measure (hull ratios and fill, armour share and mix, heavy share, poses,
              symmetry, palette size, clutter, rooms, modules, networks, stock ...) as p10 / median /
              p90, per class and grid size: the range a random design samples a knob from (plan: "ranges
              learned from the corpus")
  roles       each design's role mix and sub-class
  zones       block families that share rooms more often than chance (lift over independence, in rooms
              of at least two designs): the zone definitions the generator's zoning stage starts from,
              plus what the room labels hold
  placement   per family, pooled over the corpus: where it stands (zones, walls of), along the
              length, height and side, which way it faces, how often it clusters, how far from a door
  networks    sorter use and isolation patterns, airlock automation, sensor doors, entrances
  palette     palette size, armour colour roles, how often each purpose gets a colour of its own
  stock       per item category, the share of designs stocking it and where it's held
  modules     module kinds and joints, mixed grid sizes
Per-block detail stays in build/ (other creators' work); only these summaries are committed.
"""
import collections
import glob
import json
import math
import os

import numpy as np

from . import paths

ANALYSIS = os.path.join(paths.BUILD, "analysis")
OUT_JSON = os.path.join(paths.ROOT, "research", "corpus", "analysis.json")
OUT_MD = os.path.join(paths.ROOT, "research", "analysis.md")


def load():
    out = []
    for f in sorted(glob.glob(os.path.join(ANALYSIS, "*.json"))):
        out.append(json.load(open(f, encoding="utf-8")))
    return out


def pct(xs):
    xs = [x for x in xs if x is not None and not (isinstance(x, float) and math.isnan(x))]
    if not xs:
        return None
    a = np.array(xs, float)
    return {"n": len(a), "p10": round(float(np.percentile(a, 10)), 3), "median": round(float(np.median(a)), 3),
            "p90": round(float(np.percentile(a, 90)), 3)}


def measures(r):
    """The numeric measures of one report, flat."""
    m = {}
    ro, sh, fr, ai, st, ne, sk, mo, w = (r.get(k) for k in ("roles", "shell", "frame", "air", "style", "networks",
                                                            "stock", "modules", "walk"))
    if ro:
        m["blocks"], m["crew"] = ro["blocks"], ro["crew"]
    if fr:
        m["symmetry"] = fr["left_right_symmetry"]["score"]
        m["forward_thrust_share"] = fr["forward_thrust_share"]
    if sh:
        p, a = sh["profile"], sh["armour"]
        for k in ("length", "width", "height", "length_width", "length_height", "fill", "section_fill", "bow", "stern"):
            m["hull." + k] = p[k]
        m["armour.share"], m["armour.heavy_share"], m["armour.poses"] = a["share"], a["heavy_share"], a["poses"]
        for k in ("cube", "1:1", "2:1", "tip", "panel", "round"):
            m["armour.mix." + k] = a["mix"].get(k, 0.0)
            m["armour.skin_mix." + k] = a["skin_mix"].get(k, 0.0)
    if ai:
        m["rooms"] = len(ai["rooms"])
        m["room_share"] = ai["room_share"]
        m["sealed_share"] = ai["sealed_share"]
        m["pockets"] = ai["pockets"]
        m["doors"] = len(ai["doors"])
    if st:
        m["palette.colours"], m["palette.size"] = st["palette"]["colours"], st["palette"]["size"]
        m["palette.primary_share"] = st["palette"]["armour"][0]["share"] if st["palette"]["armour"] else None
        m["clutter.per_room_cell"] = st["clutter"]["per_room_cell"]
        m["clutter.per_100_envelope"] = st["clutter"].get("per_100_envelope")
    if ne:
        c = ne["conveyors"]
        m["conveyor.networks"] = len(c["networks"])
        m["conveyor.sorters"] = len(c["sorters"])
        m["conveyor.main_share"] = round(c["networks"][0]["blocks"] / max(sum(n["blocks"] for n in c["networks"]), 1), 3) if c["networks"] else None
        m["doors.sensor_share"] = round(ne["automation"]["sensor_doors"] / ne["automation"]["doors"], 3) if ne["automation"]["doors"] else None
        m["airlocks"] = len(ne["automation"]["airlocks"])
    if sk:
        m["stock.share"] = sk["stocked_share"]
    if mo:
        m["modules"] = len(mo["modules"])
        m["modules.mixed"] = mo["mixed"]
        if mo.get("docked"):
            m["docked.count"] = mo["docked"]["count"]
    if w and "skipped" not in w:
        tot = w["usable"] + len(w["blocked"])
        m["walk.usable_share"] = round(w["usable"] / tot, 3) if tot else None
    return m


def group_of(r):
    ro = r.get("roles") or {}
    g = "%s, %s grid" % (ro.get("class", "?"), ro.get("grid", "?"))
    return ("game: " + g) if r["src"].startswith("game:") else g


def player(r):
    return not r["src"].startswith("game:")


def zones(reports):
    """Families that share rooms: lift = P(a and b in a room) / (P(a) P(b)), over every room."""
    rooms = []
    labels = collections.defaultdict(collections.Counter)
    for r in reports:
        lay = r.get("layout")
        if not lay:
            continue
        by_room = collections.defaultdict(set)
        for b in lay["blocks"]:
            z = b["zone"]
            room_ix = None
            # a block's room: its own zone when that's a room label, else the room whose wall it's in
            if z not in ("hull", "exterior"):
                room_ix = z
            elif b.get("wall_of"):
                room_ix = b["wall_of"]
            if room_ix:
                by_room[room_ix].add(b["family"])
                labels[room_ix][b["family"]] += 1
        for fams in by_room.values():
            rooms.append((r["src"], fams))
    n = len(rooms)
    single = collections.Counter(f for _, fams in rooms for f in fams)
    pair = collections.Counter()
    designs = collections.defaultdict(set)
    for src, fams in rooms:
        for a in fams:
            for b in fams:
                if a < b:
                    pair[(a, b)] += 1
                    designs[(a, b)].add(src)
    lifts = []
    for (a, b), k in pair.items():
        if k < 3 or len(designs[(a, b)]) < 2:
            continue
        lift = (k / n) / ((single[a] / n) * (single[b] / n))
        lifts.append((round(lift, 2), k, a, b))
    lifts.sort(reverse=True)
    companions = collections.defaultdict(list)
    for lift, k, a, b in lifts:
        if lift >= 1.5:
            companions[a].append([b, lift, k])
            companions[b].append([a, lift, k])
    return {"rooms": n, "pairs": [[a, b, lift, k] for lift, k, a, b in lifts[:60]],
            "companions": {f: sorted(v, key=lambda x: -x[1])[:6] for f, v in sorted(companions.items())},
            "labels": {lab: dict(c.most_common(10)) for lab, c in sorted(labels.items(), key=lambda kv: -sum(kv[1].values()))}}


def placement(reports):
    fams = collections.defaultdict(list)
    for r in reports:
        lay = r.get("layout")
        if not lay:
            continue
        for b in lay["blocks"]:
            fams[b["family"]].append((r["src"], b))
    out = {}
    for fam, xs in sorted(fams.items(), key=lambda kv: -len(kv[1])):
        bs = [b for _, b in xs]
        if len(bs) < 5:
            continue
        out[fam] = {"blocks": len(bs), "designs": len({s for s, _ in xs}),
                    "zones": {k: round(v / len(bs), 2) for k, v in collections.Counter(b["zone"] for b in bs).most_common(5)},
                    "walls_of": {k: round(v / len(bs), 2) for k, v in collections.Counter(b["wall_of"] for b in bs if b.get("wall_of")).most_common(4)},
                    "station": pct([b["station"] for b in bs]), "height": pct([b["height"] for b in bs]),
                    "lateral": pct([b["lateral"] for b in bs]),
                    "facing": {k: round(v / len(bs), 2) for k, v in collections.Counter(b["facing"] for b in bs).most_common(4)},
                    "clustered": round(sum(b["clustered"] for b in bs) / len(bs), 2),
                    "door": pct([b["door"] for b in bs if b["door"] is not None]),
                    "against": {k: v for k, v in collections.Counter(a for b in bs for a in b["against"]).most_common(5)}}
    return out


def networks(reports):
    auto, works = collections.Counter(), collections.Counter()
    sorter_designs, sections = 0, collections.Counter()
    entrances = []
    for r in reports:
        ne = r.get("networks")
        if not ne:
            continue
        for a in ne["automation"]["airlocks"]:
            auto["+".join(a["automation"])] += 1
        for h in r.get("hypotheses") or []:          # what it's set to do (passes/automation.py)
            if h["kind"] == "airlock automation":
                works["+".join(h["value"]["works"])] += 1
        c = ne["conveyors"]
        if c["sorters"]:
            sorter_designs += 1
            for s in c["sections"]:
                if s["blocks"] > 1 and s["contents"]:
                    sections[" + ".join(sorted(s["contents"]))] += 1
        entrances.append(ne["automation"]["entrances"])
    return {"airlock_automation": dict(auto.most_common()), "airlock_works": dict(works.most_common()),
            "designs_with_sorters": sorter_designs,
            "section_patterns": dict(sections.most_common(20)), "entrances": pct(entrances)}


def palette(reports):
    uses = collections.defaultdict(collections.Counter)
    primary = collections.Counter()
    for r in reports:
        st = r.get("style")
        if not st:
            continue
        pal = st["palette"]
        if pal["armour"]:
            primary[pal["armour"][0]["name"]] += 1
        for p, v in pal["purpose"].items():
            uses[p][v["uses"]] += 1
    return {"primary": dict(primary.most_common()),
            "purpose_uses": {p: dict(c.most_common()) for p, c in sorted(uses.items())}}


def stock(reports):
    cats = collections.defaultdict(lambda: {"designs": 0, "holders": collections.Counter()})
    n = 0
    for r in reports:
        sk = r.get("stock")
        if not sk:
            continue
        n += 1
        for k, v in sk["categories"].items():
            cats[k]["designs"] += 1
            cats[k]["holders"].update(v["holders"])
    return {"designs": n, "categories": {k: {"share": round(v["designs"] / n, 2), "holders": dict(v["holders"].most_common(5))}
                                         for k, v in sorted(cats.items(), key=lambda kv: -kv[1]["designs"])}}


def modules(reports):
    kinds, joints = collections.Counter(), collections.Counter()
    mixed = piston_mixed = 0
    for r in reports:
        mo = r.get("modules")
        if not mo:
            continue
        kinds.update(mo["kinds"])
        joints.update(mo["joints"])
        mixed += mo["mixed"]
        piston_mixed += sum(1 for m in mo["modules"] if m.get("mixed_by_piston"))
    return {"kinds": dict(kinds.most_common()), "joints": dict(joints.most_common()), "mixed": mixed,
            "mixed_by_piston": piston_mixed}


def docked(reports):
    """Docked craft (secondary designs): how often each class carries them, how many, how held, of what
    classes and roles, and how big against the parent."""
    per = collections.defaultdict(lambda: {"designs": 0, "with": 0, "counts": [], "methods": collections.Counter(),
                                           "classes": collections.Counter(), "roles": collections.Counter(),
                                           "ratio": [], "inside": 0, "craft": 0})
    for r in reports:
        dk = (r.get("modules") or {}).get("docked")
        if dk is None:
            continue
        g = per[group_of(r)]
        g["designs"] += 1
        if dk["count"]:
            g["with"] += 1
            g["counts"].append(dk["count"])
            g["methods"].update(dk["methods"])
            g["classes"].update(dk["classes"])
            if dk["roles"]:
                g["roles"][dk["roles"]] += 1
            for c in dk["craft"]:
                if c["method"] != "loose":
                    g["ratio"].append(c["size_ratio"])
                    g["inside"] += c["inside"]
                    g["craft"] += 1
    return {k: {"designs": v["designs"], "share_with": round(v["with"] / v["designs"], 2) if v["designs"] else 0,
                "count": pct(v["counts"]), "methods": dict(v["methods"].most_common()),
                "classes": dict(v["classes"].most_common()), "roles": dict(v["roles"]),
                "size_ratio": pct(v["ratio"]), "inside_share": round(v["inside"] / v["craft"], 2) if v["craft"] else None}
            for k, v in sorted(per.items())}


def build():
    reports = load()
    groups = collections.defaultdict(list)
    for r in reports:
        groups[group_of(r)].append(r)
    ranges = {}
    for gname, rs in sorted(groups.items()):
        ms = [measures(r) for r in rs]
        keys = sorted({k for m in ms for k in m})
        ranges[gname] = {"designs": len(rs), **{k: pct([m.get(k) for m in ms]) for k in keys}}
    for name, sel in (("all", [r for r in reports if player(r)]), ("game: all", [r for r in reports if not player(r)])):
        if sel:
            ms = [measures(r) for r in sel]
            ranges[name] = {"designs": len(sel), **{k: pct([m.get(k) for m in ms]) for k in sorted({k for m in ms for k in m})}}
    designs = []
    for r in reports:
        ro = r.get("roles") or {}
        designs.append({"src": r["src"], "set": r["src"].split(":")[0], "name": r["name"], "class": ro.get("class"), "grid": ro.get("grid"),
                        "blocks": ro.get("blocks"), "sub_class": (ro.get("sub_class") or {}).get("name"),
                        "roles": dict(list((ro.get("roles") or {}).items())[:4]),
                        "rooms": [x["label"] for x in (r.get("layout") or {}).get("rooms", [])],
                        "errors": sorted(k for k in r["errors"] if not k.endswith("_trace")),
                        "unknown_blocks": sum(r["unknown_blocks"].values())})
    out = {"designs": designs, "ranges": ranges, "zones": zones(reports), "placement": placement(reports),
           "networks": networks(reports), "palette": palette(reports), "stock": stock(reports),
           "modules": modules(reports), "docked": docked(reports)}
    json.dump(out, open(OUT_JSON, "w", encoding="utf-8"), indent=1)
    open(OUT_MD, "w", encoding="utf-8").write(markdown(out))
    print("wrote", OUT_JSON, "and", OUT_MD)
    return out


def _r(p, fmt="%.2f"):
    return "–" if not p else ("%s (%s–%s)" % (fmt % p["median"], fmt % p["p10"], fmt % p["p90"]))


def markdown(o):
    L = ["# Corpus analysis (phase 1)", "",
         "Generated by `python -m generator analyse --corpus` from %d designs: the owner's subscriptions, "
         "an extra sample of popular, recently updated Workshop blueprints, and the game's own spawned designs "
         "(per-blueprint reports in `build/generator/analysis/`, not committed). Values are medians with the "
         "10th–90th percentile range: the ranges the generator samples its knobs from." % len(o["designs"]), ""]
    L += ["## Designs", "", "Set: `corpus` is the owner's subscribed blueprints, `sample` the popular, recently updated extra "
          "sample (`research/corpus/sample.json`), `game` the game's own spawned designs (`build/game/game.json, not committed`).", "",
          "| Design | Set | Class | Blocks | Sub-class | Roles (top) | Rooms |", "|---|---|---|---|---|---|---|"]
    for d in sorted(o["designs"], key=lambda d: (d["class"] or "", d["grid"] or "", d["blocks"] or 0)):
        L.append("| %s | %s | %s, %s | %s | %s | %s | %s |" % (
            d["name"].replace("|", "/"), d["set"], d["class"], d["grid"], d["blocks"], d["sub_class"],
            ", ".join("%s %.2f" % kv for kv in d["roles"].items()),
            ", ".join(d["rooms"][:8]) + (" …" if len(d["rooms"]) > 8 else "")))
    errs = [d for d in o["designs"] if d["errors"]]
    if errs:
        L += ["", "Stages that failed: " + "; ".join("%s (%s)" % (d["name"], ", ".join(d["errors"])) for d in errs)]
    L += ["", "## Knob ranges", "",
          "Player-built designs (the owner's subscriptions and the Workshop sample) and the game's own spawned "
          "designs (set `game`: cargo ships, encounters, respawn ships, stations ...) are ranged apart: the "
          "generator learns its style knobs from the player-built ones; the game's are a reference.", ""]
    keys = ["blocks", "hull.length_width", "hull.length_height", "hull.fill", "hull.section_fill", "hull.bow", "hull.stern",
            "symmetry", "armour.share", "armour.heavy_share", "armour.mix.cube", "armour.mix.1:1", "armour.mix.2:1",
            "armour.mix.tip", "armour.poses", "palette.size", "palette.primary_share", "clutter.per_100_envelope", "rooms",
            "room_share", "sealed_share", "doors", "airlocks", "modules", "conveyor.networks", "conveyor.sorters", "stock.share",
            "walk.usable_share"]
    for title, groups in (("Player-built", [g for g in o["ranges"] if not g.startswith("game") and g != "all"] + ["all"]),
                          ("The game's", [g for g in o["ranges"] if g.startswith("game:") and g != "game: all"] + ["game: all"])):
        groups = [g for g in groups if g in o["ranges"]]
        if not groups:
            continue
        L += ["", "### " + title, ""]
        L.append("| Measure | " + " | ".join("%s (%d)" % (g.replace("game: ", ""), o["ranges"][g]["designs"]) for g in groups) + " |")
        L.append("|---|" + "---|" * len(groups))
        for k in keys:
            fmt = "%.0f" if k in ("blocks", "armour.poses", "palette.size", "rooms", "doors", "airlocks", "modules",
                                  "conveyor.networks", "conveyor.sorters") else "%.2f"
            L.append("| %s | " % k + " | ".join(_r(o["ranges"][g].get(k), fmt) for g in groups) + " |")
    z = o["zones"]
    L += ["", "## Zones learned from rooms", "",
          "%d rooms over the corpus. Families that share a room at least 1.5 times as often as chance "
          "(lift, with the number of rooms) — the zoning stage's starting zones:" % z["rooms"], ""]
    for f, comp in list(z["companions"].items())[:40]:
        L.append("- **%s**: %s" % (f, ", ".join("%s %.1f (%d)" % (c, l, k) for c, l, k in comp)))
    L += ["", "What rooms of each label hold (block families, count):", ""]
    for lab, c in list(z["labels"].items())[:14]:
        L.append("- **%s**: %s" % (lab, ", ".join("%s %d" % kv for kv in list(c.items())[:8])))
    L += ["", "## Placement (pooled per family)", "",
          "| Family | Blocks (designs) | Zones | Station | Height | Lateral | Facing | Clustered | Door |", "|---|---|---|---|---|---|---|---|---|"]
    for f, p in list(o["placement"].items())[:40]:
        L.append("| %s | %d (%d) | %s | %s | %s | %s | %s | %.2f | %s |" % (
            f, p["blocks"], p["designs"], ", ".join("%s %.2f" % kv for kv in list(p["zones"].items())[:3]),
            _r(p["station"]), _r(p["height"]), _r(p["lateral"]), ", ".join("%s %.2f" % kv for kv in list(p["facing"].items())[:2]),
            p["clustered"], _r(p["door"], "%.0f")))
    n = o["networks"]
    L += ["", "## Networks", "",
          "- Airlock automation: " + (", ".join("%s %d" % kv for kv in n["airlock_automation"].items()) or "none found"),
          "- Airlocks as set up (what their blocks' settings do): " + (
              ", ".join("%s %d" % kv for kv in n.get("airlock_works", {}).items()) or "none found"),
          "- Designs with sorters: %d; sections they split off: %s" % (
              n["designs_with_sorters"], "; ".join("%s (%d)" % kv for kv in list(n["section_patterns"].items())[:10]) or "none"),
          "- Entrances (doors to space): %s" % _r(n["entrances"], "%.0f")]
    p = o["palette"]
    L += ["", "## Palette", "", "- Armour primary colour: " + ", ".join("%s %d" % kv for kv in p["primary"].items()),
          "- Colour a purpose takes (the armour's primary, secondary or accent, or its own):", ""]
    for k, v in p["purpose_uses"].items():
        L.append("  - %s: %s" % (k, ", ".join("%s %d" % kv for kv in v.items())))
    s = o["stock"]
    L += ["", "## Stock", "", "Share of designs stocking each category, and what holds it:", ""]
    for k, v in s["categories"].items():
        L.append("- %s: %.0f %% (%s)" % (k, 100 * v["share"], ", ".join("%s %d" % kv for kv in v["holders"].items())))
    L += ["", "## Docked craft", "",
          "Secondary designs docked to a design (knobs.json `docked`): the share of designs carrying any, how many "
          "(among those that do), how they're held, their classes, whether several craft share one role, their "
          "size against the parent, and the share parked inside the hull.", "",
          "| Group | Designs | With craft | Count | Held by | Craft classes | Roles | Size ratio | Inside |",
          "|---|---|---|---|---|---|---|---|---|"]
    for g, d in o["docked"].items():
        L.append("| %s | %d | %.0f %% | %s | %s | %s | %s | %s | %s |" % (
            g, d["designs"], 100 * d["share_with"], _r(d["count"], "%.0f"),
            ", ".join("%s %d" % kv for kv in d["methods"].items()) or "–",
            ", ".join("%s %d" % kv for kv in d["classes"].items()) or "–",
            ", ".join("%s %d" % kv for kv in d["roles"].items()) or "–", _r(d["size_ratio"], "%.3f"),
            "%.0f %%" % (100 * d["inside_share"]) if d["inside_share"] is not None else "–"))
    m = o["modules"]
    L += ["", "## Modules", "", "- Kinds: " + ", ".join("%s %d" % kv for kv in m["kinds"].items()),
          "- Joints: " + ", ".join("%s %d" % kv for kv in m["joints"].items()),
          "- Mixed grid sizes: %d (%d by piston)" % (m["mixed"], m["mixed_by_piston"]), ""]
    return "\n".join(L)
