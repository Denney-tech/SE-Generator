"""Reproduction (plan, phase 2): a source's design extracted and rebuilt, and the build verified.

  python -m generator reproduce <source> [--fidelity F]

Writes build/designs/<name>/design.json (design.py), build/designs/<name>/fidelity-<F>/bp.sbc (engine.py) and
prints the verification per category against the source blueprint (verify.py), then the game's check-bp
(problems the source has too are the source's own: a reproduction keeps them). Exit code 0 when every field
matches and the build adds no problem of its own.
"""
import os
import time

from . import design as design_mod, engine, verify


def run(src, fidelity=1.0, seed=1, check=True, stage_fidelity=None, targets=None, symmetric=True, auto=()):
    t = time.time()
    d, out_dir = design_mod.extract(src)
    print("%s: %d anchors (%s) in %.1f s" % (d["name"], len(d["anchors"]),
                                             ", ".join("%s %d" % kv for kv in d["stages"].items() if kv[1]), time.time() - t))
    try:
        xml, log = engine.build(d, fidelity, seed, stage_fidelity, targets, symmetric, auto)
    except engine.NotReleasable as e:
        print("  can't build at fidelity %.2f: %s" % (fidelity, e))
        return 2
    except engine.TargetsUnmet as e:
        print("  paused: " + str(e).replace("\n", "\n  "))
        return 3
    for stage, what in log:
        print("  %-10s %s" % (stage, what))
    tag = "fidelity-%.2f" % fidelity
    if targets or stage_fidelity:
        import hashlib
        tag += "-" + hashlib.sha1(repr((sorted((targets or {}).items()), sorted((stage_fidelity or {}).items()),
                                         symmetric, sorted(auto))).encode()).hexdigest()[:8]
    dest = os.path.join(out_dir, tag)
    os.makedirs(dest, exist_ok=True)
    bp = os.path.join(dest, "bp.sbc")
    open(bp, "wb").write(xml)
    src_bp = design_mod.source_blueprint(src, os.path.join(out_dir, "source"))
    if targets:
        from .stages import systems
        from . import design as design_mod2
        print("  targets (meeting targets changes the build: field matching against the source is skipped):")
        cats, diffs = {}, []
    else:
        cats, diffs = verify.compare(bp, src_bp)
    m, n, pct = verify.summary(cats) if cats else (0, 0, 100.0)
    for c, (cm, cn) in cats.items():
        print("  %-11s %6d / %-6d %7.2f%%" % (c, cm, cn, 100.0 * cm / cn if cn else 100.0))
    if cats:
        print("  %-11s %6d / %-6d %7.2f%%" % ("TOTAL", m, n, pct))
    for cat, what in diffs[:15]:
        print("   [%s] %s" % (cat, what))
    ok = m == n
    if check:
        good, text, problems = verify.check_bp(bp)
        if good is False:
            _, _, src_problems = verify.check_bp(src_bp)
            new = [p for p in problems if p not in src_problems]
            text = "%d problems" % len(problems)
            if not new:
                text = "%s, all of them the source's own" % text
                good = True
            else:
                text = "%s, %d new: %s" % (text, len(new), "; ".join(new[:3]))
        print("  check-bp: %s" % text)
        ok = ok and good is not False
    print("wrote", bp)
    return 0 if ok else 1
