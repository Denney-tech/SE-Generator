"""The C# port's plan against the Python's: decks, sections, circulation, zones (plan.md, "The C# port").

  python research/tools/port_plan_compare.py DIR SOURCE...      DIR: what `SEGenerator analyse --walk --uses --out DIR SOURCE...` wrote

The Python is given the walk and the rooms' uses the C# found, so only the plan is compared. Run from the repository's root."""
import collections
import json
import os
import sys

sys.path[:0] = [".", os.path.dirname(os.path.abspath(__file__))]
from port_names import file_name  # noqa: E402
from generator import corrections  # noqa: E402
from generator.analyze import air, frame, lifts, model as model_mod, networks  # noqa: E402
from generator.analyze.passes import Context, circulation, plan, sections  # noqa: E402

out = sys.argv[1]
kinds = collections.defaultdict(collections.Counter)
where = {}
total = collections.Counter()
for src in sys.argv[2:]:
    def check(kind, a, b):
        total[kind] += 1
        if a != b:
            kinds[kind][src] += 1
            where.setdefault((kind, src), "Python %s, C# %s" % (str(a)[:170], str(b)[:170]))
    f = os.path.join(out, file_name(src))
    if not os.path.exists(f):
        kinds["not read by the C#"][src] += 1
        continue
    new, m = json.load(open(f, encoding="utf-8")), model_mod.Model(src)
    for g in m.grids:
        for b in g.blocks:
            if b.key in new["families"]:
                b.lib = dict(b.lib, family=new["families"][b.key])
    fr = frame.analyse(m)
    li = lifts.find(m, fr)
    a = air.analyse(m, lifts.shafts(li))
    rows = corrections.load(src)
    corrections.join_rooms(rows, a)
    his = {frozenset(map(tuple, r["cells"])): i for i, r in enumerate(new["air"]["rooms"])}
    ours = [frozenset(tuple(int(v) for v in c) for c in r) for r in a["rooms"]]
    if set(ours) != set(his):
        kinds["other rooms (not compared)"][src] += 1
        continue
    no = [his[r] for r in ours]
    walk, x = set(map(tuple, new["walk"]["cells"])), new["plan"]
    ctx = Context(m, {"frame": fr, "air": a, "walk": {"_cells": walk}, "lifts": li,
                      "layout": {"_zones": [z for z in new["uses"]["areas"] if z["room"] is not None]}})
    rooms = [{"id": "room %d" % i, "index": i, "kind": new["uses"]["rooms"][no[i]]["label"]} for i in range(len(ours))]
    decks, _ = plan._decks(ctx, rooms, [])
    check("decks", [d["level"] for d in decks], x["decks"])
    for r in rooms:
        if decks:
            y = x["rooms"][no[r["index"]]]
            for k, k2 in (("deck", "deck"), ("decks", "spans"), ("floor", "floor"), ("height", "height")):
                check("room " + k, r[k], y[k2])
            check("room neighbours", {(-1 if n["to"] == "space" else no[int(n["to"][5:])], n["by"]) for n in r["neighbours"]},
                  {(n["room"], n["by"]) for n in y["neighbours"]})
    ctx.owner_rows = rows
    secs = sections.analyse(m, fr, walk, a)
    corrections.apply_sections(rows, secs["sections"])
    check("spaces", sorted((s["cells"], len(s["doors_to"])) for s in secs["spaces"]), sorted((s["cells"], s["doors"]) for s in x["spaces"]))
    p, c = sorted(secs["sections"], key=lambda s: (s["stations"], len(s["spaces"]))), sorted(x["sections"], key=lambda s: (s["stations"], 0))
    check("sections", sorted(s["stations"] for s in p), sorted(s["stations"] for s in c))
    if sorted(s["stations"] for s in p) == sorted(s["stations"] for s in c):
        check("section names", sorted((s["stations"], s["name"]) for s in p), sorted((s["stations"], s["name"]) for s in c))
        check("levels", sorted((s["stations"], [(v["level"], v["kind"] == "gallery", v["cells"]) for v in s["levels"]]) for s in p),
              sorted((s["stations"], [(v["level"], v["gallery"], v["cells"]) for v in s["levels"]]) for s in c))
        check("level names", sorted((s["stations"], [v["name"] for v in s["levels"]]) for s in p), sorted((s["stations"], [v["name"] for v in s["levels"]]) for s in c))
    circ = circulation.analyse(ctx, rooms, secs["sections"])
    if circ:
        t = {tuple(c): k for k, cs in x["tags"].items() for c in cs}
        total["cells"] += len(t)
        for (o, n), k in collections.Counter((circ["_tags"].get(c), t.get(c)) for c in set(t) | set(circ["_tags"])).items():
            if o != n:
                kinds["cell: %s -> %s" % (o, n)][src] += k
        check("ways", {k: n for k, n in collections.Counter(z["tag"] for z in circ["zones"]).items()}, x["ways"])
        check("lifts that join places", [r["circulation"] for r in circ["lifts"]], [r["joins"] for r in x["rides"]])
    if "zones" not in x:
        continue
    ctx.facts["networks"] = networks.analyse(m, a)
    ctx.facts["layout"]["rooms"] = [{"label": r["kind"]} for r in rooms]
    ctx.facts["layout"]["_zones"] = [dict(z, room=None if z["room"] is None else no.index(z["room"]), machinery=z["room"] is None and z["grid"] is None and not z["open"])
                                     for z in new["uses"]["areas"]]
    full, _ = plan.build(ctx)

    def key(z, group, his_rooms):
        return z["kind"], z["type"], group, tuple(sorted(his_rooms))
    mine, theirs = collections.defaultdict(list), collections.defaultdict(list)
    for z in full["zones"]:
        mine[key(z, z["level"] == "group", (no[int(r[5:])] for r in z["rooms"]))].append(z)
    for z in (z for z in x["zones"] if z["type"] != "bank"):
        theirs[key(z, z["members"] is not None, z["rooms"])].append(z)
    check("zones", sorted((k, len(v)) for k, v in mine.items() if k not in theirs or len(theirs[k]) != len(v)),
          sorted((k, len(v)) for k, v in theirs.items() if k not in mine or len(mine[k]) != len(v)))
    for k in set(mine) & set(theirs):
        if len(mine[k]) != len(theirs[k]):
            continue
        total["zones compared"] += len(mine[k])
        ways = k[0] == "circulation"
        check("zone sizes", sorted(z["cells"] for z in mine[k]), sorted(z["size"] for z in theirs[k]))
        if not ways and not k[2]:
            check("zone blocks", sorted(sorted((b[0], tuple(b[1]), b[2]) for b in z["blocks"]) for z in mine[k]),
                  sorted(sorted((b[0], tuple(b[1]), b[2]) for b in z["blocks"]) for z in theirs[k]))
            check("zone decks", sorted(str(z.get("deck")) for z in mine[k]), sorted(str(z["deck"]) for z in theirs[k]))
            check("zone overlaps", sorted(len(z["overlaps"]) for z in mine[k]), sorted(len(z["overlaps"]) for z in theirs[k]))
            check("ways in a zone", sorted(z.get("circulation_cells", 0) for z in mine[k]), sorted(z["ways"] for z in theirs[k]))
            if len(mine[k]) == 1:
                check("why a zone", mine[k][0]["why"], theirs[k][0]["why"])
        if k[2]:
            check("group members", sorted(len(z["members"]) for z in mine[k]), sorted(len(z["members"]) for z in theirs[k]))
    v, w = full["life_support"], x["vents"]
    check("vent policy", (v["policy"], v["min_cells"], sorted(no[i] for i in v["vented"]), v["rooms"], v["airlocks"], v["airlocks_vented"]),
          (w["policy"], w["min_cells"], w["vented"], w["rooms"], w["airlocks"], w["airlocks_vented"]))
    check("kinds' decks", {k: sorted(v) for k, v in full["rules"].items()} if isinstance(full["rules"], dict) else full["rules"], x["decks_of"])
    check("kinds' levels", full["role_rules"], x["levels_of"])
    for r in full["rooms"]:
        y = x["parts"][no[r["index"]]]
        check("room parts", (len(r["blocks"]), len(r["walls"])), (y["blocks"], y["walls"]))
        check("room structure", r["structure"], y["structure"])
print(", ".join("%d %s" % (n, k) for k, n in total.items()))
for k, c in sorted(kinds.items(), key=lambda kv: -sum(kv[1].values())):
    print("%s: %d in %d" % (k, sum(c.values()), len(c)))
    for w, n in c.most_common(3):
        print("  %6d  %s   %s" % (n, w[-50:], where.get((k, w), "")))
