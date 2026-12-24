"""The C# port's judging passes against the Python's (plan.md, "The C# port"): how sure each call is, the overview, the crew and
passengers, banks, what the airlocks' automation does, mirroring, and what a design without rooms is.

  python research/tools/port_judging_compare.py DIR SOURCE...      DIR: what `SEGenerator analyse --walk --uses --out DIR SOURCE...` wrote

The Python is given the walk the C# found. Where the two call a room differently (port_uses_compare.py) it isn't compared here.
Run from the repository's root."""
import collections
import json
import os
import sys

sys.path[:0] = [".", os.path.dirname(os.path.abspath(__file__))]
from port_names import file_name  # noqa: E402
from generator import corrections  # noqa: E402
from generator.analyze import air, frame, layout, lifts, model as model_mod, networks, passes, roles  # noqa: E402
from generator.analyze.passes import roomless  # noqa: E402

roomless.ENABLED = True
out = sys.argv[1]
kinds = collections.defaultdict(collections.Counter)
where = {}
total = collections.Counter()
for src in sys.argv[2:]:
    def check(kind, a, b, tol=0.0):
        total[kind] += 1
        if (abs(a - b) > tol) if tol and a is not None and b is not None else a != b:
            kinds[kind][src] += 1
            where.setdefault((kind, src), "Python %s, C# %s" % (str(a)[:230], str(b)[:230]))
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
    walk, x = set(map(tuple, new["walk"]["cells"])), new["judging"]
    net = networks.analyse(m, a)
    corr, forced = corrections.resolve(rows, a)
    lay = layout.analyse(m, fr, a, net, walk, forced)
    corrections.apply_layout(rows, a, lay)
    ctx = passes.Context(m, {"frame": fr, "air": a, "walk": {"_cells": walk}, "lifts": li, "networks": net, "layout": lay, "roles": roles.analyse(m)}, corr)
    ctx.owner_rows = rows
    done = passes.run(ctx)
    for name, r in done["passes"].items():
        if r.get("error"):
            kinds["the Python's %s failed" % name][src] += 1
            where[("the Python's %s failed" % name, src)] = r["error"]

    def about(h):
        s = h["subject"]
        return str(no[s]) if h["kind"] == "room kind" else s if isinstance(s, str) else json.dumps(s, separators=(",", ":"))

    def same_votes(i):
        return {k: v for k, v in lay["rooms"][i]["votes"].items() if v} == {k: v for k, v in new["uses"]["rooms"][no[i]]["votes"].items() if v}
    theirs = {(c["kind"], c["about"]): c for c in x["calls"]}
    mine = {}
    for h in ctx.hyps:
        if h["kind"] in ("class", "sub-class", "interior", "room kind", "bridge", "craft space", "connector") and h["by"] != "owner":
            k = (h["kind"], about(h))
            if k not in mine or h["confidence"] > mine[k]["confidence"]:
                mine[k] = h
    for k in sorted(set(mine) | set(theirs)):
        h, c = mine.get(k), theirs.get(k)
        if h is None or c is None:
            check(k[0] + ": there", h and h["value"], c and c["value"])
            continue
        value = c["read"] or c["value"]
        check(k[0], h["value"], value)
        if h["value"] == value and (k[0] != "room kind" or same_votes(h["subject"])):
            check(k[0] + ": how sure", h["confidence"], c["read_sure"] if c["read"] else c["sure"], .0051)
            if "-v" in os.environ.get("PORT_COMPARE", "") and abs(h["confidence"] - (c["read_sure"] if c["read"] else c["sure"])) > .0051:
                print(src, k, h["value"], h["confidence"], c["sure"], h["evidence"], h["alternatives"], "| C#", c["why"], c["others"])
            if abs(h["confidence"] - (c["read_sure"] if c["read"] else c["sure"])) <= .0051:
                p, q = {o["value"]: o["confidence"] for o in h["alternatives"]}, dict(c["others"])
                same = all(abs(p.get(o, 0) - q.get(o, 0)) <= .0051 for o in set(p) | set(q))
                check(k[0] + ": others", sorted(p.items()), sorted(p.items()) if same else sorted(q.items()))
    count = {h["subject"]: h["value"] for h in ctx.of("count")}
    check("counts", [count[k] for k in ("docked craft", "craft doors", "landing connectors", "connectors", "connectors on joints", "clamps on joints")], x["counts"])
    prior = {h["subject"]: h["value"] for h in ctx.of("prior")}
    check("priors", [round(prior[k], 3) for k in ("hangar", "landing pad", "docking", "carrier")], [round(v, 3) for v in x["priors"]])
    cap = ctx.of("capacity")
    if cap:
        check("docks", (cap[0]["value"], round(cap[0]["confidence"], 2)), (x["docks"], round(x["docks_sure"], 2)))
    check("review", sorted(collections.Counter(h["value"] for h in ctx.of("review")).items()), sorted(collections.Counter(r[1] for r in x["review"]).items()))
    comp, c = {h["subject"]: h["value"] for h in ctx.hyps if h["kind"] == "complement" and h["by"] != "owner"}, x["complement"]
    told = {h["subject"]: h["value"] for h in ctx.hyps if h["kind"] == "complement" and h["by"] == "owner" and isinstance(h["value"], dict)}
    check("crewing", (comp["crewing"]["kind"], comp["crewing"]["remote"], comp["crewing"]["ai"]), (c["crewing"], c["remote"], c["ai"]))
    for who, n_, t_ in (("crew", c["crew"], c["crew_tier"]), ("passengers", c["passengers"], c["passenger_tier"])):
        said = told.get(who, {})                            # (only what the C# takes: a whole count, a text for the tier)
        n, t = said.get("count"), said.get("tier")
        v = dict(comp[who])
        if isinstance(n, (int, float)) and not isinstance(n, bool) and 0 <= n < 2 ** 31 and n == int(n):
            v["count"] = int(n)
        if isinstance(t, str):
            v["tier"] = t
        check(who, (v["count"], v["tier"]), (n_, t_))
    n = comp["crew"]["counts"]
    check("berths", (n["seats"], n["cabins"], n["en-suite"], n["beds by room"]), (c["seats"], c["cabins"], c["ensuite"], c["beds"]))
    check("services", {k: v for k, v in (("bathrooms", n["bathrooms"]), ("kitchen", n["kitchens"]), ("food processors", n["food processors"]), ("food dispensers", n["food dispensers"]),
                                         ("medical", n["medical rooms"]), ("couches", n["couches"]), ("entertainment", n["entertainment"])) if v}, c["serves"])
    pl = getattr(ctx, "plan", None) or {}
    at = {z["id"]: tuple(sorted(tuple(b[1]) for b in z["blocks"])) for z in pl.get("zones") or [] if z.get("type") == "bank" and z["level"] == "zone"}
    p, q = {at[b["id"]]: b for b in pl.get("banks") or []}, {tuple(sorted(map(tuple, b["blocks"]))): b for b in x["banks"]}
    back, names = {v["id"]: k for k, v in p.items()}, {v["id"]: k for k, v in q.items()}
    check("banks", sorted(len(k) for k in p), sorted(len(k) for k in q))
    for k in set(p) & set(q):
        s, t = p[k], q[k]
        for key, u, v in (("kind", s["kind"], t["kind"]), ("arrangement", s["arrangement"], t["arrangement"]), ("size", s["dims"], t["size"]), ("gaps", s["gaps"], t["gaps"]), ("members", s["members"], t["members"]),
                          ("side", s["side"], t["side"]), ("stations", s["stations"], t["stations"]), ("deck", s["deck"], t["deck"]), ("section", s["section"], t["section"]),
                          ("twin", back.get(s["twin"], s["twin"] and k), names.get(t["twin"])), ("beside", sorted(back[b] for b in s["beside"]), sorted(names[b] for b in t["beside"]))):
            check("bank's " + key, u, v)
    locks, his_locks = {no[h["subject"]]: h["value"] for h in ctx.of("airlock automation")}, {r["room"]: r for r in x["airlocks"]}
    check("airlocks", sorted(locks), sorted(his_locks))
    for r in set(locks) & set(his_locks):
        check("what an airlock's automation does", locks[r]["works"], his_locks[r]["works"])
        check("an airlock's commands", locks[r]["commands"], len(his_locks[r]["commands"]))
        check("an airlock's events", locks[r]["events"], his_locks[r]["events"])
    for h in ctx.of("mirror"):
        if h["by"] != "owner":
            s = x["symmetry"]["xyz".index(h["subject"])]
            if not s["told"]:
                v = h["value"]
                check("mirror", (v["role"], v["plane"], v["mirrored"]), (s["role"], s["plane"], s["mirrored"]))
                if v["plane"] == s["plane"]:
                    for k in ("skin", "inside", "strict"):
                        check("mirrored " + k, v[k], s[k], .0006)
    h = ctx.of("roomless kind")
    check("without rooms", bool(h), x["roomless"] is not None)
    if h and x["roomless"]:
        check("what it is without rooms", [(h[0]["value"], round(h[0]["confidence"], 2))] + [(o["value"], round(o["confidence"], 2)) for o in h[0]["alternatives"]], [(k, round(s, 2)) for k, s, _ in x["roomless"][:4]])
print(", ".join("%d %s" % (n, k) for k, n in total.items()))
for k, c in sorted(kinds.items(), key=lambda kv: -sum(kv[1].values())):
    print("%s: %d in %d" % (k, sum(c.values()), len(c)))
    for w, n in c.most_common(3):
        print("  %6d  %s   %s" % (n, w[-50:], where.get((k, w), "")))
