"""The C# port's room uses, areas, craft spaces, connectors and placement against the Python's (plan.md, "The C# port").

  python research/tools/port_uses_compare.py DIR SOURCE...      DIR: what `SEGenerator analyse --walk --uses --out DIR SOURCE...` wrote

The Python is given the rooms and the walk the C# found (its own walk is another model), so only the uses are compared. Each kind of
difference is counted with an example, to be traced. Run from the repository's root."""
import collections
import json
import os
import sys

sys.path[:0] = [".", os.path.dirname(os.path.abspath(__file__))]
from port_names import file_name  # noqa: E402
from generator import blueprint, corrections, edit  # noqa: E402
from generator.analyze import air, frame, layout, lifts, model as model_mod, networks  # noqa: E402

out = sys.argv[1]
kinds = collections.defaultdict(collections.Counter)
where = {}
total = collections.Counter()


def note(kind, src, text, n=1):
    kinds[kind][src] += n
    where.setdefault((kind, src), text)


for src in sys.argv[2:]:
    f = os.path.join(out, file_name(src))
    if not os.path.exists(f):
        note("not read by the C#", src, "")
        continue
    new = json.load(open(f, encoding="utf-8"))
    if not new.get("uses") or not new.get("walk"):
        note("no uses or walk in the C#'s file", src, "")
        continue
    m = model_mod.Model(src)
    for g in m.grids:                                  # the families the C# reads (a mod's weapons ...)
        for b in g.blocks:
            if b.key in new["families"]:
                b.lib = dict(b.lib, family=new["families"][b.key])
    fr = frame.analyse(m)
    a = air.analyse(m, lifts.shafts(lifts.find(m, fr)))
    said = corrections.load(src)                       # the owner's word on it, as the analysis applies it
    corrections.join_rooms(said, a)
    his = {frozenset(map(tuple, r["cells"])): i for i, r in enumerate(new["air"]["rooms"])}
    ours = [frozenset(tuple(int(v) for v in c) for c in r) for r in a["rooms"]]
    if set(ours) != set(his):
        note("other rooms (not compared)", src, "")
        continue
    lay = layout.analyse(m, fr, a, networks.analyse(m, a), set(map(tuple, new["walk"]["cells"])), corrections.resolve(said, a)[1])
    corrections.apply_layout(said, a, lay)
    corrections.apply_painted(edit.zones_of(blueprint.find(src)), a, lay)
    u = new["uses"]
    ties = set()
    total["designs"] += 1
    for i, r in enumerate(lay["rooms"]):
        x = u["rooms"][his[ours[i]]]
        total["rooms"] += 1
        what = "room of %d cells at %s: " % (len(ours[i]), min(ours[i]))
        tied = r["label"] != x["label"] and abs(x["votes"].get(r["label"], 0) - x["votes"].get(x["label"], -1)) < 0.01 and r["label"] in r["votes"]
        if tied:                                       # as many votes each: the C# takes them in a set order (Zones.Order)
            kinds["room label: a tie"][src] += 1
            ties.update(ours[i])
        elif r["label"] != x["label"]:
            note("room label: %s -> %s" % (r["label"], x["label"]), src, what + "votes %s, C# %s" % (r["votes"], x["votes"]))
        votes = dict(x["votes"])
        if any(abs(votes.get(k, 0) - v) > 0.01 for k, v in r["votes"].items()) or (len(r["votes"]) < 4 and set(votes) != set(r["votes"])):
            note("room votes", src, what + "%s, C# %s" % (r["votes"], votes))
        for k, k2 in (("doors", "doors"), ("transit", "transit"), ("exterior", "exterior"), ("docked", "docked"), ("decks", "decks"), ("signage", "sign")):
            if r[k] != x[k2]:
                note("room " + k, src, what + "%s, C# %s" % (r[k], x[k2]))

    def cells(areas):
        return {tuple(c): z for z in areas for c in z["cells"]}
    for kind, pick in (("rooms", lambda z: z.get("room") is not None), ("sub-grids", lambda z: z.get("grid") is not None and z.get("room") is None),
                       ("machinery", lambda z: z.get("room") is None and z.get("grid") is None and not z.get("open")),
                       ("craft spaces", lambda z: bool(z.get("open")))):
        p, c = cells(filter(pick, lay["_zones"])), cells(filter(pick, u["areas"]))
        total["area cells, " + kind] += len(p)
        for (k, n) in collections.Counter(((p.get(x) or {}).get("label"), (c.get(x) or {}).get("label")) for x in (set(p) | set(c)) - ties).items():
            if k[0] != k[1]:
                ex = min(x for x in (set(p) | set(c)) - ties if ((p.get(x) or {}).get("label"), (c.get(x) or {}).get("label")) == k)
                note("area cells, %s: %s -> %s" % ((kind,) + k), src, "at %s" % (ex,), n)

    def shape(rows, k):
        return sorted((s["label"], s["cells"], s["positions"]) for s in rows)
    p, c = shape(lay["craft_spaces"], 0), shape(u["spaces"], 1)
    total["craft spaces"] += len(p)
    if p != c:
        note("craft spaces", src, "%s, C# %s" % ([x for x in p if x not in c][:4], [x for x in c if x not in p][:4]))
    p = {(r["grid"], tuple(r["cell"])): r["purpose"] for r in lay["_connectors"]}
    c = {(r["grid"], tuple(r["at"])): r["purpose"] for r in u["connectors"]}
    total["connectors"] += len(p)
    for k in set(p) | set(c):
        if p.get(k) != c.get(k):
            note("connector: %s -> %s" % (p.get(k), c.get(k)), src, "at %s" % (k,))
    p, c = sorted((b["cells"], b["score"], b["helms"]) for b in lay["_bridge"]), sorted((b["cells"], b["score"], b["helms"]) for b in u["bridges"])
    if p != c:
        note("bridges", src, "%s, C# %s" % (p[:4], c[:4]))
    c = {(tuple(r["at"]), r["key"]): r for r in u["placed"]}
    rows = [b for b in m.main.blocks if not (b.lib.get("family") in layout.STRUCTURE or b.type == "CubeBlock" and "Armor" in b.subtype)]
    if len(rows) != len(lay["blocks"]) or len(rows) != len(u["placed"]):
        note("placed blocks", src, "%d, C# %d" % (len(rows), len(u["placed"])))
    for b, r in zip(rows, lay["blocks"]):
        x = c.get((tuple(int(v) for v in b.min), b.key))
        total["placed blocks"] += 1
        if x is None:
            note("placed blocks", src, "%s at %s only in the Python" % (b.key, b.min))
            continue
        for k, k2, tol in (("zone", "zone", 0), ("wall_of", "wall", 0), ("facing", "facing", 0), ("clustered", "clustered", 0), ("station", "station", .0051), ("height", "height", .0051),
                           ("lateral", "lateral", .0051), ("door", "door", 1)):
            if k in ("zone", "wall_of") and any(tuple(int(v) + e for v, e in zip(q, d)) in ties for q in b.cells() for d in ((0, 0, 0),) + tuple(model_mod.NEIGH)):
                continue
            if (abs(r[k] - x[k2]) > tol if tol and r[k] is not None and x[k2] is not None else r[k] != x[k2]):
                note("placed: " + k, src, "%s at %s: %s, C# %s" % (b.key, tuple(int(v) for v in b.min), r[k], x[k2]))
print(", ".join("%d %s" % (n, k) for k, n in total.items()))
for k, c in sorted(kinds.items(), key=lambda kv: -sum(kv[1].values())):
    print("%s: %d in %d" % (k, sum(c.values()), len(c)))
    for w, n in c.most_common(2):
        print("  %6d  %s   %s" % (n, w[-60:], where.get((k, w), "")[:260]))
