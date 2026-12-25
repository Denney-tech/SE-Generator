"""The C# port's rebuilt blueprints against their sources, as text (plan.md, "The C# port"): the C# checks its own work through the game's
reader, which leaves out what the game doesn't know; this reads both files as they stand, with the Python's field by field comparison.

  python research/tools/port_build_compare.py DIR SOURCE...      DIR: what `SEGenerator reproduce --out DIR SOURCE...` wrote

Each kind of difference is counted with an example. Run from the repository's root."""
import collections
import os
import re
import sys

sys.path[:0] = [".", os.path.dirname(os.path.abspath(__file__))]
from port_names import file_name  # noqa: E402
from generator import design, verify  # noqa: E402

line = verify.lib_verify.line_key
verify.lib_verify.line_key = lambda text: str(line(text))           # (a line it can't read stays text: sorted with the others)
CELL = r"\(-?\d+, -?\d+, -?\d+\)"
out, work = sys.argv[1], os.path.join(sys.argv[1], "sources")
kinds, where = collections.defaultdict(collections.Counter), {}
matched, fields, defaults = 0, 0, 0
for src in sys.argv[2:]:
    bp = os.path.join(out, file_name(src, ""), "bp.sbc")
    if not os.path.exists(bp):
        kinds["not built"][src] += 1
        continue
    try:
        cats, diffs = verify.compare(bp, design.source_blueprint(src, os.path.join(work, file_name(src, ""))))
    except AttributeError as e:                                       # (an old file without poses: the Python can't read it)
        kinds["not read by the Python"][src] += 1
        where[("not read by the Python", src)] = str(e)
        continue
    m, n, _ = verify.summary(cats)
    matched, fields = matched + m, fields + n
    for cat, text in diffs:
        text = str(text)
        kind = cat + ": " + re.sub(r"\([-\d, ]+\)", "", re.sub(r"(:| is| expected).*", "", text)).split(" ")[-1] if cat != "note" else "note"
        extra = ", expected " not in text and re.search(CELL + r" extra field ([\w#]+)$", text)     # (a difference in value always says what was expected)
        if extra:                                                     # (what the file has beyond its source: mostly defaults the game's
            defaults += 1                                             # writer spells out, but only a look at each kind can tell)
            kind = "extra field " + extra[1].split("#")[0]
        kinds[kind][src] += 1
        where.setdefault((kind, src), text[:300])
print("%d of %d fields match; %d more than the source has, listed as extra fields" % (matched, fields - defaults, defaults))
for k, c in sorted(kinds.items(), key=lambda kv: -sum(kv[1].values())):
    print("%s: %d in %d" % (k, sum(c.values()), len(c)))
    for w, n in c.most_common(2):
        print("  %6d  %s   %s" % (n, w[-40:], where.get((k, w), "")))
