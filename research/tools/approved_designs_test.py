"""The designs the owner looked at and approved, built again with the C# generator and judged against what was approved.

  python research/tools/approved_designs_test.py                  every design
  python research/tools/approved_designs_test.py ring airlock     those whose name holds one of these words
  python research/tools/approved_designs_test.py --accept [WORD]  keep what this run built as what later runs are judged by
  python research/tools/approved_designs_test.py --accept --seen  ... the owner having looked at it
  python research/tools/approved_designs_test.py --exe FILE       a generator already built (else the code as it is, built apart)

Different isn't wrong: a change is judged by what it does to the design, and an improvement wins over the approved result.
  same     block for block what was approved
  BETTER   something measured improved and nothing got worse: passes; --accept makes it the new mark
  changed  other blocks, everything measured as it was: passes, and is named, as looks can't be measured: look at it
  MIXED    better in some things and worse in others: fails until somebody decides (--accept, or a fix)
  WORSE    fails
The measures are few and don't see everything (an odd piece of armour that fits its place, say). They say nothing of how
a design does in game. Options, measures and a digest of the blocks are in approved-designs.json; the blocks themselves
stay on this computer (build/generator/approved), without which a change is told but not listed.
Exit code: 0 nothing worse, 1 otherwise."""
import argparse
import datetime
import gzip
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
APPROVED = os.path.join(ROOT, "research", "tools", "approved-designs.json")      # (in git: a change to it is reviewed)
BLOCKS = os.path.join(ROOT, "build", "generator", "approved")                    # (not in git: others' designs)
LOGS = os.path.join(ROOT, "build", "generator", "tests")
AT_ONCE = 4
TIMEOUT = 1200

# name: (which way is better, the share of the approved value a change must pass to count, what it is)
MEASURES = {
    "faults": (-1, 0, "things the build itself calls wrong or failed"),
    "not met": (-1, 0, "targets not met"),
    "short": (-1, 0.01, "how far the targets fall short, in shares of what was wanted"),
    "warnings": (-1, 0, "warnings"),
    "lost": (-1, 0, "blocks of the source that are gone, armour and conveyors aside (a line may get a branch)"),
    "off the conveyors": (-1, 0, "blocks with ports that aren't on the largest network"),
    "sealed": (1, 0.02, "cells of airtight rooms"),
    "airlocks": (1, 0, "airlocks"),
    "no vent": (-1, 0, "rooms that should have an air vent and got none"),
    "in use": (1, 0, "blocks used in person that somebody can walk up to"),
    "no floor": (-1, 0.02, "cells on the walk with nothing below them"),
    "bare cubes": (-1, 0, "full cubes of armour with three or more sides open"),
    "in the open": (-1, 0, "air vents that hang free in a room, and conveyors with nothing but conveyors beside them"),
    "docked": (1, 0, "connectors with another grid's right before them"),
    "in the bridge": (-1, 0, "signs of other rooms in the bridge"),
    "symmetry": (1, 0.005, "the share of the hull that mirrors"),
}
WAYS = {"Forward": (0, 0, -1), "Backward": (0, 0, 1), "Left": (-1, 0, 0), "Right": (1, 0, 0), "Up": (0, 1, 0), "Down": (0, -1, 0)}


def add(a, b, times=1):
    return tuple(p + times * q for p, q in zip(a, b))


def launch(exe, args, log):
    env = dict(os.environ, GEN_NO_SHARED="1", SE_GENERATOR_DIR=ROOT)
    with open(log, "w", encoding="utf-8") as fh:
        return subprocess.run([exe] + args, cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT, env=env, timeout=TIMEOUT).returncode


def read(exe, source, work, name):
    """A design as the generator reads it: (its blocks, its analysis)."""
    got = []
    for command, more in (("model", []), ("analyse", ["--walk", "--stats", "--uses"])):
        out = os.path.join(work, name + "-" + command)
        os.makedirs(out)
        log = os.path.join(LOGS, "approved-%s-%s.log" % (name, command))      # (the work folder doesn't outlast the run)
        code = launch(exe, [command] + more + ["--out", out, source], log)
        files = [os.path.join(out, f) for f in os.listdir(out) if f.endswith(".json")]
        if code or len(files) != 1:
            raise RuntimeError("%s of the %s: exit %s, see %s" % (command, name, code, log))
        with open(files[0], encoding="utf-8") as fh:
            got.append(json.load(fh))
    return got


def axes(grid):
    """A grid's right, up and back."""
    r, u = grid["right"], grid["up"]
    return r, u, (r[1] * u[2] - r[2] * u[1], r[2] * u[0] - r[0] * u[2], r[0] * u[1] - r[1] * u[0])


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def blocks(model):
    """Every block as a line, with its paint and skin, whatever its ids; and every grid, with where it stands from the main one."""
    first = main_grid(model)

    def seen(v):                                               # (+ 0: no minus nought)
        return ",".join("%.2f" % (round(dot(v, w), 2) + 0) for w in axes(first))
    return sorted(["%d grid %s %s %s" % (i, seen(add(g["pos"], first["pos"], -1)), seen(g["right"]), seen(g["up"]))
                   for i, g in enumerate(model["grids"])] +
                  ["%d %s %s %s %s %s %s" % (i, b["key"], ",".join(map(str, b["min"])), b["fwd"], b["up"], ",".join(map(str, b["colour"])), b["skin"] or "-")
                   for i, g in enumerate(model["grids"]) for b in g["blocks"]])


def main_grid(model):
    return model["grids"][model["main"] if isinstance(model["main"], int) else 0]


def digest(lines):
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()[:16]


def connectors(model):
    """The connectors that face another grid's as the game wants it to connect them (more than 135 degrees between their
    ways), each before the other and no more than 3 m away, middle to middle."""
    at = []
    for i, g in enumerate(model["grids"]):
        size, (r, u, back) = 2.5 if str(g["size"]).lower() in ("large", "2.5") else 0.5, axes(g)

        def turned(v):
            return [r[k] * v[0] + u[k] * v[1] + back[k] * v[2] for k in range(3)]
        for b in g["blocks"]:
            if b["key"].startswith("ShipConnector/"):
                middle = turned([size * (m + (e - 1) / 2) for m, e in zip(b["min"], b["ext"])])
                # (the game's ConnectDirection: forward for all but the platform one)
                way = WAYS[b["up" if b["key"].endswith("Structural_PlatformConnector") else "fwd"]]
                at.append((i, add(g["pos"], middle), turned(way)))

    def joined(p, v, q, w):
        between = add(q, p, -1)
        return math.hypot(*between) <= 3 and dot(v, w) < -math.sqrt(0.5) and dot(between, v) > 0 > dot(between, w)
    return sum(any(i != j and joined(p, v, q, w) for j, q, w in at) for i, p, v in at)


def measure(model, analysis, source, families, report):
    main = main_grid(model)
    taken = {add(b["min"], (i, j, k)): b["key"] for b in main["blocks"]
             for i in range(b["ext"][0]) for j in range(b["ext"][1]) for k in range(b["ext"][2])}
    families = dict(families, **analysis["families"])

    def kinds(m):
        return Counter((i, b["key"]) for i, g in enumerate(m["grids"]) for b in g["blocks"]
                       if "armour" not in families.get(b["key"], "") and not re.match("Conveyor(Connector)?/", b["key"]))

    def sides(b):
        """What stands at each side of a block of one cell."""
        return [taken.get(add(b["min"], w), "") for w in WAYS.values()] if b["ext"] == [1, 1, 1] else ["?"]

    nets = [sum(n["contents"].values()) for n in analysis["conveyors"]["networks"]]
    down = tuple(-x for x in WAYS[analysis["frame"]["up"]])
    walk = [tuple(c) for c in analysis["walk"]["cells"]]
    short = [max(0.0, 1 - float(m[2]) / float(m[1])) for m in re.finditer(r"([\d.]+) wanted, ([\d.]+) built", report) if float(m[1]) > 0]
    return {
        "faults": len(re.findall(r"WRONG|FAILED", report)),
        "not met": report.count("not met:"),
        "short": round(sum(short), 3),
        "warnings": len(re.findall(r"^ *(?:grid .*)?warning:", report, re.M)),
        "lost": sum((kinds(source) - kinds(model)).values()),
        "off the conveyors": sum(nets) - max(nets or [0]),
        "sealed": sum(len(r["cells"]) for r in analysis["air"]["rooms"] if r["sealed_"]),
        "airlocks": len(analysis["airlocks"]),
        "no vent": sum(int(n) for n in re.findall(r"(\d+) rooms? that should have one took none", report)),
        "in use": sum(u["away"] >= 0 for u in analysis["walk"]["uses"]),      # (-1: nobody gets there)
        "no floor": sum(add(c, down) not in taken and c not in taken for c in walk),
        "bare cubes": sum(sum(add(b["min"], w) not in taken for w in WAYS.values()) >= 3
                          for b in main["blocks"] if re.search(r"/(Large|Small)(Heavy)?BlockArmorBlock$", b["key"])),
        "in the open": sum(sides(b).count("") > 2 if b["key"].startswith("AirVent/") else
                           b["key"].startswith("Conveyor") and all(k == "" or k.startswith("Conveyor") for k in sides(b)) for b in main["blocks"]),
        "docked": connectors(model),
        "in the bridge": round(sum(n for r in analysis["uses"]["rooms"] if r["kind"] == "bridge"
                                   for k, n in r["votes"].items() if k != r["own"]), 2),
        "symmetry": round(max([m["score"] for m in analysis["mirrors"]] or [0]), 4),
    }


def judge(was, now, alike):
    """("same" | "BETTER" | "changed" | "MIXED" | "WORSE", [what is otherwise])."""
    better, worse = [], []
    for name, (way, slack, _) in MEASURES.items():
        if name not in was:
            continue
        a, b = was[name], now[name]
        if abs(b - a) > slack * max(abs(a), 1):
            (better if (b - a) * way > 0 else worse).append("%s %s, was %s" % (name, b, a))
    verdict = "MIXED" if better and worse else "WORSE" if worse else "BETTER" if better else "same" if alike else "changed"
    return verdict, ["worse:  " + x for x in worse] + ["better: " + x for x in better]


def run(exe, name, design, work):
    t = time.time()
    out, log = os.path.join(work, name), os.path.join(LOGS, "approved-%s.log" % name)
    code = launch(exe, ["reproduce", "--out", out] + design["options"] + [design["source"]], log)
    with open(log, encoding="utf-8", errors="replace") as fh:
        report = fh.read()
    built = [os.path.join(at, "bp.sbc") for at, _, files in os.walk(out) if "bp.sbc" in files]
    if code not in (0, 3) or len(built) != 1:                # (3: a target not met, which is measured)
        raise RuntimeError("exit %s, %d blueprints written: see %s" % (code, len(built), log))
    with ThreadPoolExecutor(2) as two:
        build = two.submit(read, exe, built[0], work, name + "-build")
        source = two.submit(read, exe, design["source"], work, name + "-source")
        (model, analysis), (before, its) = build.result(), source.result()
    return blocks(model), measure(model, analysis, before, its["families"], report), round(time.time() - t)


def kept(name, mark):
    """The accepted blocks, where this computer has those the digest is of."""
    try:
        with gzip.open(os.path.join(BLOCKS, name + ".gz"), "rt", encoding="utf-8") as fh:
            lines = fh.read().split("\n")
    except (OSError, EOFError):
        return None
    return lines if digest(lines) == mark else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("words", nargs="*")
    ap.add_argument("--accept", action="store_true")
    ap.add_argument("--seen", action="store_true")
    ap.add_argument("--exe")
    a = ap.parse_args()
    if a.seen and not a.accept:
        ap.error("--seen goes with --accept")
    with open(APPROVED, encoding="utf-8") as fh:
        designs = json.load(fh)
    names = [n for n in designs if not a.words or any(w in n for w in a.words)]
    if not names:
        ap.error("no design of that name; there are " + ", ".join(designs))
    os.makedirs(LOGS, exist_ok=True)
    work = tempfile.mkdtemp(prefix="se-gen-approved-")
    bad = 0
    try:
        exe = a.exe and os.path.abspath(a.exe)
        if not exe:                                            # (apart: the viewer may be running the usual one)
            made = subprocess.run(["dotnet", "build", "-c", "Release", os.path.join("src", "SEGenerator"), "-o", os.path.join(work, "exe")],
                                  cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if made.returncode:
                print("FAIL  the generator doesn't build\n" + made.stdout[-2000:])
                return 1
            exe = os.path.join(work, "exe", "SEGenerator.exe")
        with ThreadPoolExecutor(AT_ONCE) as pool:
            jobs = {n: pool.submit(run, exe, n, designs[n], work) for n in names}
            for n in names:
                d = designs[n]
                try:
                    lines, now, seconds = jobs[n].result()
                except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
                    bad += 1
                    print("FAIL  %s: %s" % (n, e), flush=True)
                    continue
                alike = d.get("digest") == digest(lines)
                if "measures" in d:
                    verdict, why = judge(d["measures"], now, alike)
                else:
                    verdict, why = "new", ["nothing accepted yet"]
                fails = verdict in ("WORSE", "MIXED")
                bad += fails and not a.accept
                print("%s  %-8s %-22s %4d s%s" % ("FAIL" if fails else "ok  ", verdict, n, seconds,
                                                  "" if d.get("seen") else "  (the owner hasn't looked at the accepted one)"), flush=True)
                for x in why:
                    print("        " + x)
                before = None if alike else kept(n, d.get("digest"))
                if not alike and not before and "digest" in d:
                    print("        blocks: other than accepted; the accepted ones aren't on this computer, so not listed")
                if before:
                    gone, new = Counter(before) - Counter(lines), Counter(lines) - Counter(before)
                    count = Counter(x.split()[1] for x in gone.elements()), Counter(x.split()[1] for x in new.elements())
                    print("        blocks: %d gone, %d new or elsewhere: %s" % (sum(gone.values()), sum(new.values()), ", ".join(
                        "%s -%d +%d" % (k, count[0][k], count[1][k]) for k, _ in (count[0] + count[1]).most_common(8))))
                if a.accept:
                    d.update(measures=now, digest=digest(lines), accepted=datetime.date.today().isoformat(),
                             seen=a.seen or alike and d.get("seen", False))
                    os.makedirs(BLOCKS, exist_ok=True)
                    with gzip.open(os.path.join(BLOCKS, n + ".gz"), "wt", encoding="utf-8") as fh:
                        fh.write("\n".join(lines))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if a.accept:
        with open(APPROVED + ".part", "w", encoding="utf-8", newline="\n") as fh:
            json.dump(designs, fh, indent=1)
            fh.write("\n")
        os.replace(APPROVED + ".part", APPROVED)
    print("%d designs, %d worse or failed%s" % (len(names), bad, "; accepted" if a.accept else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
