"""The C# port's analysis against the Python's, stage by stage (plan.md, "The C# port").

  python research/tools/port_analysis_compare.py DIR SOURCE...      DIR: what `SEGenerator analyse --out DIR SOURCE...` wrote

As port_model_compare.py: each kind of difference is counted with an example, to be traced. Run from the repository's root."""
import collections
import json
import os
import sys

import numpy as np

sys.path[:0] = [".", os.path.dirname(os.path.abspath(__file__))]
from port_names import file_name  # noqa: E402
from generator import corrections  # noqa: E402
from generator.analyze import air, frame, lifts, model as model_mod, modules, networks, roles, shell, stock, style  # noqa: E402

out = sys.argv[1]
kinds = collections.defaultdict(collections.Counter)
where = {}
for src in sys.argv[2:]:
    f = os.path.join(out, file_name(src))

    def check(kind, a, b, tol=None):
        if (abs(a - b) > tol if tol is not None else a != b):
            kinds[kind][src] += 1
            where.setdefault((kind, src), "Python %s, C# %s" % (str(a)[:150], str(b)[:150]))
    if not os.path.exists(f):
        kinds["not read by the C#"][src] += 1
        continue
    new, m = json.load(open(f, encoding="utf-8")), model_mod.Model(src)
    for g in m.grids:
        for b in g.blocks:
            if b.key in new["families"] and b.lib.get("family") != new["families"][b.key]:
                k = "%s: %s -> %s" % (b.key, b.lib.get("family"), new["families"][b.key])
                kinds["family"][k] += 1
                where.setdefault(("family", k), src)
    # the game's rule, which the Python doesn't have: a block built too little holds no air
    for c in new["unfinished"]:
        b = m.main.occ[tuple(c)]
        b.d = dict(b.d, sealed=False, airtight=False)
        kinds["half-built blocks"][src] += 1
    fr = frame.analyse(m)
    for k in ("forward", "up", "right", "signal"):
        check("frame " + k, fr[k], new["frame"][k])
    check("helms", fr["helms"], new["helms"])
    check("push", {k: v for k, v in fr["thrust_n"].items()}, {k: round(v) for k, v in new["push"].items()})
    for k, x in zip("xyz", new["mirrors"]):
        o = fr["mirror"]["axes"][k]
        check("mirror plane", o["plane"], x["plane"])
        check("mirror score", o["score"], x["score"], 0.00051)
        check("mirror occupancy", o["occupancy"], x["occupancy"], 0.00051)
    for i, x in frame.frames(m, fr)["grids"].items():
        check("grid frames", x, new["frames"].get(str(i)))
    li = lifts.find(m, fr)
    check("lifts", len(li), len(new["lifts"]))
    for o, x in zip(li, new["lifts"]):
        for k, a, b in (("where", [int(v) for v in o["piston"].min], x["at"]), ("kind", o["kind"], x["kind"]), ("automated", o["automated"], x["automated"]),
                        ("platform", set(o["platform"]), set(map(tuple, x["platform"]))),
                        ("positions", [set(p) for p in o["positions"]], [set(map(tuple, p)) for p in x["positions"]])):
            check("lift " + k, a, b)
        check("lift swept (cells apart)", len(set(o["swept"]) ^ set(map(tuple, x["swept"]))) / len(x["swept"]), 0.0, 0.02)
        check("lift travel", max(abs(a - b) for a, b in zip(o["travel"], x["travel"])), 0.0, 0.06)
    a, x = air.analyse(m, lifts.shafts(li)), new["air"]
    corrections.join_rooms(corrections.load(src), a)          # (the owner's word on what's one room, as the C# has it)
    for k in ("volume", "skin", "enclosed", "open"):
        check("envelope " + k, len(a["env"][k]), x[k])
    check("space", len(a["space"]), x["space"])
    check("pockets", sorted(map(len, a["pockets"])).__len__(), x["pockets"])
    mine = {frozenset(tuple(int(v) for v in c) for c in r): (s, k) for r, s, k in zip(a["rooms"], a["sealed"], a["compartment"])}
    his = {frozenset(map(tuple, r["cells"])): (r["sealed_"], r["compartment"]) for r in x["rooms"]}
    check("rooms", len(mine), len(his))
    if set(mine) != set(his):
        kinds["room cells"][src] += len(set(mine) ^ set(his))
        lost, new_ = [r for r in mine if r not in his], [r for r in his if r not in mine]
        where[("room cells", src)] = "Python only %s, C# only %s" % ([(len(r), min(r)) for r in lost][:3], [(len(r), min(r)) for r in new_][:3])
    else:
        check("room seal", mine and {k: v[0] for k, v in mine.items()}, his and {k: v[0] for k, v in his.items()})
        # (the Python takes rooms of one size in no set order: a room's number is compared through its cells)
        check("room order", [len(r) for r in a["rooms"]], [len(r["cells"]) for r in x["rooms"]])
        name = {frozenset(map(tuple, r["cells"])): i for i, r in enumerate(x["rooms"])}
        his_no = [name[frozenset(tuple(int(v) for v in c) for c in r)] for r in a["rooms"]] + [-1]
        def together(numbers):                             # the rooms of each compartment, whatever its own number
            by = collections.defaultdict(list)
            for i, k in numbers:
                by[k].append(i)
            return sorted(map(sorted, by.values()))
        check("compartments", together(zip(his_no, a["compartment"])), together(enumerate(r["compartment"] for r in x["rooms"])))
        check("shafts", sorted(his_no[i] for i in a["lift_shafts"]), [i for i, r in enumerate(x["rooms"]) if r["shaft"]])
        check("doors", {tuple(int(v) for v in d["block"].min): sorted(his_no[-1 if s == "space" else s] for s in d["sides"]) for d in a["doors"]},
              {tuple(d["at"]): d["sides"] for d in x["doors"]})
    s, x = shell.analyse(m, fr, a), new["shell"]
    p, r = s["profile"], s["armour"]
    for k in ("length", "width", "height", "profile"):
        check("shell " + k, p[k], x[k])
    for k in ("fill", "section_fill", "bow", "stern"):
        check("shell " + k, p[k], x[k], 0.00051)
    check("armour", r["blocks"], x["armour"])
    n = max(r["blocks"], 1)
    check("armour heavy", r["heavy_share"], x["heavy"] / n, 0.00051)
    check("armour mix", r["mix"], {k: round(v / n, 3) for k, v in x["shapes"].items()})
    check("armour skin mix", r["skin_mix"], {k: round(v / max(sum(x["skin_shapes"].values()), 1), 3) for k, v in x["skin_shapes"].items()})
    check("armour poses", sorted(map(tuple, r["pose_list"])), sorted(map(tuple, x["poses"])))
    o, x = roles.analyse(m), new["roles"]
    sig, w = o["class_signals"], o["class_signals"]["wheel"]
    check("class", o["class"], x["cls"])
    check("thrust", sig["thrust_n"], x["thrust"], 1)
    check("mass (t)", sig["mass_t"], x["mass"] / 1000, 0.051)
    check("wheels", w["mounts"], x["wheels"])
    for k, h, tol in (("lift", "lift", 0.0011), ("t_per", "each", 0.051), ("low", "low", 0.0051)):
        check("wheels: " + k, -1 if w[k] is None else w[k], -1 if x[h] is None else x[h], tol)
    check("tells", o["tell_counts"], x["tells"])
    check("role mix", max([abs(o["roles"].get(k, 0) - x["mix"].get(k, 0)) for k in set(o["roles"]) | set(x["mix"])], default=0), 0, 0.00051)
    check("sub-class", o["sub_class"]["name"], x["sub"]["name"])
    c = o["crew_range"]
    check("crew", [c[k] for k in ("low", "high", "beds", "cryo", "helms", "stations", "passengers")], x["crew"])
    for g in m.grids:                                 # an interior turret has no conveyor port (port_model_compare.py)
        for b in g.blocks:
            if b.type == "InteriorTurret" and b.d:
                b.d = dict(b.d, conveyor_ports=[])
    c, x = networks.conveyors(m), new["conveyors"]

    def sizes(rows):
        return sorted((r["blocks"], sorted(r["contents"].items())) for r in rows)
    check("networks", sizes(c["networks"]), sizes(x["networks"]))
    check("sections", sizes(c["sections"]), sizes(x["sections"]))
    check("small links", c["small_links"], x["small"])

    def size(i):
        return 0 if i is None else c["sections"][i]["blocks"]
    check("sorters", sorted((size(s["from"]), size(s["to"])) for s in c["sorters"]), sorted((s["from"], s["to"]) for s in x["sorters"]))
    def lock(cells, o, i, by, v):
        return (min(map(tuple, cells)), o, i, tuple(b for b in by if b != "manual"), v)
    check("airlocks", sorted(lock([[int(v) for v in c] for c in a["rooms"][k["room"]]], k["outer_doors"], k["inner_doors"], k["automation"], k["vents"])
                             for k in networks.automation(m, a)["airlocks"]),
          sorted(lock(k["cells"], k["outer"], k["inner"], k["by"], k["vents"]) for k in new["airlocks"]))
    o, x = modules.analyse(m, fr), new["modules"]
    for k, a_, b_ in (("kind", "kind", "kind"), ("joint", "joint", "joint"), ("mixed", "mixed", "mixed"), ("depth", "depth", "depth")):
        check("module " + k, [r[a_] for r in o["modules"]], [r[b_] for r in x])
    check("module place", [r["at"]["face"] for r in o["modules"]], [r["face"] for r in x])
    check("module station", max([abs(r["at"]["station"] - s["station"]) for r, s in zip(o["modules"], x)], default=0), 0, 0.0051)
    o, x = o["docked"], new["craft"]
    check("parts", sorted((r["blocks"], r["method"], r["inside"]) for r in o["part_list"]), sorted((r["blocks"], r["method"], r["inside"]) for r in x if r["part"])[:20])
    x = {r["index"]: r for r in x if not r["part"]}
    check("craft", sorted(r["index"] for r in o["craft"]), sorted(x))
    for r in o["craft"]:
        if r["index"] in x:
            s = x[r["index"]]
            check("craft facts", [r[k] for k in ("blocks", "method", "inside", "class", "top_role")] + [r["at"]["face"]],
                  [s[k] for k in ("blocks", "method", "inside", "cls", "top")] + [s["face"]])
            # (the Python measures from its blocks' middles, and adds a cell: less than its boxes take)
            check("craft size", max(0, *(p - q for p, q in zip((r["length_m"], r["height_m"], r["width_m"]), s["size"]))), 0, 0.051)
    o, x = stock.analyse(m, a), new["stock"]
    check("stocked", o["stocked_blocks"], x["stocked"])
    for k in sorted({b.key for b in m.blocks() if stock.has_inventory(b)} ^ set(x["inventories"])):
        kinds["can hold items"][k + (": only the game says so" if k in x["inventories"] else ": only the Python says so")] += 1
    check("stock categories", sorted(o["categories"]), sorted(x["categories"]))
    for k, c in o["categories"].items():
        c2 = x["categories"].get(k) or {"items": {}, "holders": {}, "hull": 0}
        check("stock items", max([abs(v - c2["items"].get(i, 0)) / max(v, 1) for i, v in c["items"].items()], default=0), 0, 0.011)
        check("stock holders", c["holders"], c2["holders"])
        check("stock places", c["where"].get("hull", 0), c2["hull"])
    for b in m.blocks():                              # saved without a colour: the game's default one
        b.colour = b.colour or (0.0, -1.0, 0.0)
    o, x = style.analyse(m, a), new["style"]
    p = o["palette"]
    check("palette colours", (p["colours"], p["size"]), (len(x["colours"]), x["size"]))
    check("palette shares", max([abs(r["share"] - s["share"]) for r, s in zip(p["grid"], x["colours"])], default=0), 0, 0.00051)
    check("armour colours", [[round(v, 3) for v in r["hsv"]] for r in p["armour"]], [[round(v, 3) for v in r["hsv"]] for r in x["armour"]])
    check("colour names", [r["name"] for r in p["armour"]], [r["name"] for r in x["armour"]])
    check("shown colour (of 255)", max([abs(int(r["hex"][1 + 2 * i:3 + 2 * i], 16) - s["rgb"][i]) for r, s in zip(p["armour"], x["armour"]) for i in range(3)], default=0), 0, 1)
    check("purposes", {k: (r["name"], r["uses"], r["blocks"]) for k, r in p["purpose"].items()}.keys(), x["purposes"].keys())
    check("purpose colours", {k: r["uses"] for k, r in p["purpose"].items()}, {k: r["uses"] for k, r in x["purposes"].items()})
    check("room colours", len(p["zone"]), x["rooms"])
    check("skins", o["skins"], x["skins"])
    check("clutter", (o["clutter"]["blocks"], o["clutter"]["per_100_envelope"]), (x["clutter"], round(x["per_hundred"], 2)))
print("%d designs compared" % (len(sys.argv) - 2 - len(kinds["not read by the C#"])))
for k, c in kinds.items():
    if c:
        print("%s: %d in %d" % (k, sum(c.values()), len(c)))
        for w, n in c.most_common(40 if k == "can hold items" else 6):
            print("  %6d  %s   %s" % (n, w[-110:], where.get((k, w), "")))
