"""How the C# viewer server draws a design against the Python one: every instance's model, place, paint, skin, pattern cell, moved parts
and glow, and the screens.

  SEGenerator serve --port 8899            (the C# server, running)
  python research/tools/port_scene_compare.py [--port 8899] SOURCE...
"""
import collections
import itertools
import json
import os
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.environ.get("SE_GENERATOR_PY", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))


def rows(scene):
    """{(model, skin): the instances}, each as what's seen of it."""
    out = collections.defaultdict(list)
    for name, v in scene["keys"].items():
        model = (v.get("model") or name).lower().replace("/", "\\").split("@")[0]
        for i, m in enumerate(v["m"]):
            pose = {p: each[i] for p, each in (v.get("poses") or {}).items() if i < len(each) and each[i]}
            out[model].append({"m": m, "k": v["k"][i], "skin": v["skin"] or "", "o": v["o"][i] if v.get("o") else None,
                               "poses": pose, "emit": v.get("emit") or None, "mesh": v["mesh"]})
    return out


def near(a, b, by=0.011):
    return len(a) == len(b) and all(abs(x - y) <= by for x, y in zip(a, b))


def at(m):
    return tuple(int(round(m[i] * 2)) for i in (3, 7, 11))


def compare(ours, theirs):
    """What differs, counted by kind, with an example each."""
    said = collections.Counter()
    like = {}

    def differ(what, example):
        said[what] += 1
        like.setdefault(what, example)
    a, b = rows(ours), rows(theirs)
    n = 0
    for model in sorted(set(a) | set(b)):
        by = collections.defaultdict(list)
        for r in b.get(model, []):
            by[at(r["m"])].append(r)
        for r in a.get(model, []):
            n += 1
            x0, y0, z0 = at(r["m"])
            here, hit = next(((c, x) for d in itertools.product((0, -1, 1), repeat=3) for c in [by.get((x0 + d[0], y0 + d[1], z0 + d[2]), [])]
                              for x in c if near(x["m"], r["m"])), (None, None))
            if hit is None:
                differ("only the C# draws it there", "%s at %s" % (model, r["m"][3::4]))
                continue
            here.remove(hit)
            if not near(r["k"], hit["k"]):
                differ("paint", "%s %s, was %s" % (model, r["k"], hit["k"]))
            if r["skin"] != hit["skin"]:
                differ("skin", "%s %s, was %s" % (model, r["skin"], hit["skin"]))
            if (r["o"] is None) != (hit["o"] is None) or r["o"] and not near(r["o"], hit["o"], 1e-4):
                differ("pattern", "%s %s, was %s" % (model, r["o"], hit["o"]))
            if r["mesh"] != hit["mesh"]:
                differ("drawn as a model: %s" % r["mesh"], model)
            if set(r["poses"]) != set(hit["poses"]) or any(not near(r["poses"][p], hit["poses"][p]) for p in r["poses"]):
                differ("moved parts", "%s %s, was %s" % (model, r["poses"], hit["poses"]))
            if json.dumps(r["emit"], sort_keys=True) != json.dumps(hit["emit"], sort_keys=True):
                differ("glow of " + model, [(k, p, (r["emit"] or {}).get(k, {}) and r["emit"][k].get(p), (hit["emit"] or {}).get(k, {}) and hit["emit"][k].get(p))
                                            for k in ("auto", "on", "offline") for p in sorted(set((r["emit"] or {}).get(k) or {}) | set((hit["emit"] or {}).get(k) or {}))
                                            if ((r["emit"] or {}).get(k) or {}).get(p) != ((hit["emit"] or {}).get(k) or {}).get(p)])
        for left in by.values():
            for r in left:
                differ("only the Python draws it there", "%s at %s" % (model, r["m"][3::4]))
    for field in ("name", "blocks", "grids", "types"):
        if ours[field] != theirs[field]:
            differ(field, "%s, was %s" % (ours[field], theirs[field]))
    for field in ("up", "forward"):
        if not near(ours["frame"][field], theirs["frame"][field]):
            differ("its " + field, "%s, was %s" % (ours["frame"][field], theirs["frame"][field]))

    def screens(s):
        return collections.Counter((x["model"].split("@")[0], x["material"], at(x["m"]), x["on"] is None, x["off"] is None, x["able"]) for x in s["screens"]["screens"])
    s, t = screens(ours), screens(theirs)
    for x in (s - t):
        differ("a screen of the C#'s", x)
    for x in (t - s):
        differ("a screen of the Python's", x)
    if ours["screens"]["powered"] != theirs["screens"]["powered"]:
        differ("power", ours["screens"]["powered"])
    if ours["skins"] != theirs["skins"]:
        differ("skins", [k for k in set(ours["skins"]) | set(theirs["skins"]) if ours["skins"].get(k) != theirs["skins"].get(k)])
    return n, said, like


def main():
    args = sys.argv[1:]
    port = 8899
    if args and args[0] == "--port":
        port, args = int(args[1]), args[2:]
    from generator import server
    client = server.app.test_client()
    total, wrong, failed = 0, collections.Counter(), 0
    for src in args:
        q = urllib.parse.quote(src)
        try:
            ours = json.load(urllib.request.urlopen("http://127.0.0.1:%d/api/scene?src=%s" % (port, q), timeout=900))
        except urllib.error.HTTPError as e:
            print("%s: the C# server: %s" % (src, e.read().decode("utf-8")[:300]))
            failed += 1
            continue
        theirs = json.loads(client.get("/api/scene?src=" + q).data)
        if "error" in theirs:
            print("%s: the Python: %s" % (src, theirs["error"]))
            failed += 1
            continue
        n, said, like = compare(ours, theirs)
        total += n
        wrong.update(said)
        print("%s: %d drawn, %s" % (src, n, "the same" if not said else ""), flush=True)
        for k, v in said.most_common():
            print("    %d x %s, like %s" % (v, k, str(like[k])[:400]))
    print("%d drawn; %s%s" % (total, ", ".join("%d x %s" % (v, k) for k, v in wrong.most_common())
                              or ("nothing compared" if failed == len(args) else "the others are the same" if failed else "all the same"),
                              "; %d of %d designs couldn't be compared" % (failed, len(args)) if failed else ""))
    return 1 if wrong or failed else 0


if __name__ == "__main__":
    sys.exit(main())
