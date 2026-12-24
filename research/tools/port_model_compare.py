"""The C# port's blueprint model against the Python's, block by block (plan.md, "The C# port").

  python research/tools/port_model_compare.py DIR SOURCE...      DIR: what `SEGenerator model --out DIR SOURCE...` wrote

A difference isn't a fault in itself: where the C# has the game's own answer, that is kept. Each kind is counted with
examples, so every one can be traced. Run from the repository's root."""
import collections
import hashlib
import json
import os
import re
import sys

import numpy as np

sys.path.insert(0, ".")
from generator.analyze import model as model_mod  # noqa: E402


def near(a, b, tol=1e-4):
    return np.allclose(np.array(a, float), np.array(b, float), atol=tol, rtol=1e-6)


def file_name(src):
    """The C#'s name for a source's file (Cli.FileName)."""
    return re.sub("[^A-Za-z0-9]+", "_", src)[-40:].strip("_") + "-" + hashlib.sha1(src.encode("utf-8")).hexdigest()[:12] + ".json"


def ports(ps):
    return sorted([[int(x) for x in c], model_mod.VEC2DIR[tuple(d)]] + ([bool(s[0])] if s else []) for c, d, *s in ps)


out = sys.argv[1]
kinds = collections.defaultdict(collections.Counter)
where = {}
blocks = 0
for src in sys.argv[2:]:
    f = os.path.join(out, file_name(src))
    if not os.path.exists(f):
        kinds["not read by the C#"][src] += 1
        continue
    new, old = json.load(open(f, encoding="utf-8")), model_mod.Model(src)

    def diff(kind, what, a=None, b=None):
        kinds[kind][what] += 1
        where.setdefault((kind, what), "%s: Python %s, C# %s" % (src, a, b))
    if new["name"] != old.name:
        diff("name", src, old.name, new["name"])
    if sorted(new["mods"]) != sorted(str(m) for m in old.mods):
        diff("mods", src, old.mods, new["mods"])
    if len(new["grids"]) != len(old.grids):
        diff("grids", src, len(old.grids), len(new["grids"]))
        continue
    if new["main"] != old.main.index:
        diff("main grid", src, old.main.index, new["main"])
    for g, o in zip(new["grids"], old.grids):
        for k, a, b in (("grid name", o.name, g["name"]), ("grid size", o.size, g["size"]), ("static", o.static, g["static"]),
                        ("parent", o.parent.index if o.parent else None, g["parent"]),
                        ("joint", [int(x) for x in o.joint.min] if o.joint else None, g["joint"]),
                        ("bounds", [list(map(int, o.lo)), list(map(int, o.hi))], [g["lo"], g["hi"]])):
            if a != b and not (k == "grid size" and near(a, b)) and not (k == "bounds" and not o.blocks):
                diff(k, src, a, b)
        far = max(1.0, float(np.abs(o.pos).max()))
        if not near(o.pos, g["pos"], 1e-3 * far) or not near(o.R[:, 0], g["right"], 1e-3) or not near(o.R[:, 1], g["up"], 1e-3):
            diff("pose", src, [o.pos.tolist(), o.R[:, 0].tolist()], [g["pos"], g["right"]])
        if len(o.blocks) != len(g["blocks"]):
            diff("block count", src, len(o.blocks), len(g["blocks"]))
            continue
        for b, n in zip(o.blocks, g["blocks"]):
            blocks += 1
            if b.key != n["key"]:
                diff("block", "%s -> %s" % (b.key, n["key"]), tuple(map(int, b.min)), n["min"])
                continue
            if n["fault"]:
                diff("the game couldn't place it", b.key, "-", n["fault"])
            for k, a, c in (("known", b.d is not None, n["known"]), ("min", list(map(int, b.min)), n["min"]), ("cells", list(map(int, b.ext)), n["ext"]),
                            ("orientation", (b.fwd, b.up), (n["fwd"], n["up"])), ("skin", b.skin or "", n["skin"] or ""),
                            ("custom name", b.name or "", n["name"] or ""), ("enabled", b.enabled, n["enabled"]),
                            ("ports", ports(b.ports()), sorted(n["ports"])), ("upgrade ports", ports(b.upgrade_ports()), sorted(p[:2] for p in n["upgrades"]))):
                if a != c and not (n["fault"] and "ports" in k):    # (its ports weren't read)
                    diff(k, b.key, a, c)
            if not near(b.colour or (0, -1, 0), n["colour"]):
                diff("colour", b.key, b.colour, n["colour"])
            if not near(b.build, n["build"]):
                diff("build", b.key, b.build, n["build"])
print("%d designs, %d blocks compared" % (len(sys.argv) - 2, blocks))
for kind, c in kinds.items():
    print("%s: %d in %d" % (kind, sum(c.values()), len(c)))
    for what, n in c.most_common(8):
        print("    %6d  %s   %s" % (n, what, where.get((kind, what), "")[:330]))
