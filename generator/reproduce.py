"""Reproduction and target builds (plan, phase 2): a source's design extracted (once), built, and checked.

  python -m generator reproduce <source> [--fidelity F] [--stage S=F] [--target T=SPEC] [--no-symmetry] [--auto OPT]
  build(src, ...) -> result dict            the same, for the viewer (/api/build)

A build writes build/designs/<name>/<tag>/bp.sbc (tag: the fidelity, and a hash of the targets and stage
fidelities when there are any). Without targets it's verified field by field against the source (verify.py);
with targets, meeting them changes the build, so the result lists each target's source, wanted and built value
instead. The game's check-bp runs when asked (problems the source has too are the source's own).
Result: {status: built | paused | cant, name, bp, log [(stage, text)], targets [{target, source, wanted, built}],
verify {category: [matched, total]}, check {ok, text}, report (paused: lines, options)}.
"""
import hashlib
import os
import time

from . import design as design_mod, engine, verify
from .stages import systems


def tag_of(fidelity, stage_fidelity, targets, symmetric, auto):
    tag = "fidelity-%.2f" % fidelity
    if targets or stage_fidelity or not symmetric or auto:
        tag += "-" + hashlib.sha1(repr((sorted((targets or {}).items()), sorted((stage_fidelity or {}).items()),
                                         symmetric, sorted(auto or ()))).encode()).hexdigest()[:8]
    return tag


def build(src, fidelity=1.0, seed=1, stage_fidelity=None, targets=None, symmetric=True, auto=(), check=False,
          compare=True):
    t = time.time()
    d, out_dir = design_mod.cached(src)
    res = {"name": d["name"], "src": src, "design_seconds": round(time.time() - t, 1), "stages": d["stages"],
           "anchors": len(d["anchors"])}
    try:
        xml, log = engine.build(d, fidelity, seed, stage_fidelity, targets, symmetric, auto)
    except engine.NotReleasable as e:
        res.update(status="cant", message=str(e))
        return res
    except engine.TargetsUnmet as e:
        res.update(status="paused", report=e.report["lines"], options=e.report["options"])
        return res
    dest = os.path.join(out_dir, tag_of(fidelity, stage_fidelity, targets, symmetric, auto))
    os.makedirs(dest, exist_ok=True)
    bp = os.path.join(dest, "bp.sbc")
    open(bp, "wb").write(xml)
    res.update(status="built", bp=bp, log=log)
    if targets:
        want = systems.targets(d, targets)
        built = systems.measure_file(bp, d)
        res["targets"] = [{"target": k, "source": s, "wanted": w, "built": built.get(k)} for k, (s, w) in want.items()]
    elif compare:
        src_bp = design_mod.source_blueprint(src, os.path.join(out_dir, "source"))
        cats, diffs = verify.compare(bp, src_bp)
        res["verify"] = {c: list(v) for c, v in cats.items()}
        res["diffs"] = [list(x) for x in diffs[:15]]
    if check:
        good, text, problems = verify.check_bp(bp)
        if good is False:
            src_bp = design_mod.source_blueprint(src, os.path.join(out_dir, "source"))
            _, _, src_problems = verify.check_bp(src_bp)
            new = [p for p in problems if p not in src_problems]
            text = "%d problems" % len(problems) + (", all of them the source's own" if not new else
                                                    ", %d new: %s" % (len(new), "; ".join(new[:3])))
            good = not new
        res["check"] = {"ok": good, "text": text}
    res["seconds"] = round(time.time() - t, 1)
    return res


def run(src, fidelity=1.0, seed=1, check=True, stage_fidelity=None, targets=None, symmetric=True, auto=()):
    r = build(src, fidelity, seed, stage_fidelity, targets, symmetric, auto, check=check)
    print("%s: %d anchors (%s)" % (r["name"], r["anchors"], ", ".join("%s %d" % kv for kv in r["stages"].items() if kv[1])))
    if r["status"] == "cant":
        print("  can't build at fidelity %.2f: %s" % (fidelity, r["message"]))
        return 2
    if r["status"] == "paused":
        print("  paused: " + "\n  ".join(r["report"]))
        return 3
    for stage, what in r["log"]:
        print("  %-10s %s" % (stage, what))
    ok = True
    if "targets" in r:
        print("  targets (meeting targets changes the build: field matching against the source is skipped):")
        for x in r["targets"]:
            print("    %-16s source %.4g, wanted %.4g, built %.4g" % (x["target"], x["source"], x["wanted"], x["built"] or 0))
    if "verify" in r:
        m, n, pct = verify.summary({k: tuple(v) for k, v in r["verify"].items()})
        for c, (cm, cn) in r["verify"].items():
            print("  %-11s %6d / %-6d %7.2f%%" % (c, cm, cn, 100.0 * cm / cn if cn else 100.0))
        print("  %-11s %6d / %-6d %7.2f%%" % ("TOTAL", m, n, pct))
        for cat, what in r.get("diffs", []):
            print("   [%s] %s" % (cat, what))
        ok = m == n
    if "check" in r:
        print("  check-bp: %s" % r["check"]["text"])
        ok = ok and r["check"]["ok"] is not False
    print("wrote", r["bp"])
    return 0 if ok else 1
