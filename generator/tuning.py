"""Tuning the analysis from the owner's corrections (Phase 1b; the owner, 2026-10-10: preview, I apply).

The analysis keeps each pass's own answer beside the owner's correction (analyze/passes: `corrected`); the pairs are
the data. A preview tries each tunable knob's candidates on the corrected designs, counts the corrections the
analysis would then agree with, and for the knobs that gain any, counts the room labels that would flip on a fixed
sample of designs (what the change costs elsewhere). Nothing changes until the owner applies one: applied values are
kept in data/tuning.json and set over the analysis's own at import (analyze/__init__.py); reset drops them.

  KNOBS        "module.NAME": (label, candidates): the analysis's thresholds (layout.py, passes/interior.py)
  current()    {knob: value now (tuned or default)}
  preview(sample=SAMPLE, progress=None) -> {corrections: n, agree: n, rows: [{knob, label, now, value, agree,
               gain, flips, examples}], seconds}
  apply(knob, value) / reset(knob=None)

  python -m generator tune                 the preview
  python -m generator tune --apply K=V     set a knob (--reset [K] drops tuned values)
"""
import importlib
import json
import os
import subprocess
import sys
import time

from . import paths

FILE = os.path.join(paths.DATA, "tuning.json")
KNOBS = {
    "layout.BED_OUTWEIGH": ("another use outweighs a room's beds by this many times their votes", (1.5, 2, 3, 4)),
    "layout.STRONG": ("a vote this strong is a use of its own", (4, 5, 6, 8)),
    "layout.LOCKER_W": ("lockers' storage vote outside a locker room", (0.25, 0.5, 1)),
    "layout.LOCKER_ROOM_M3": ("a locker room's least air (m3)", (3 * 15.625, 6 * 15.625, 10 * 15.625)),
    "layout.CREW_MODULE_M3": ("a crew module's most air (m3)", (16 * 15.625, 32 * 15.625, 64 * 15.625)),
    "layout.MAINTENANCE_M3": ("a maintenance space's most air (m3)", (4 * 15.625, 8 * 15.625, 16 * 15.625)),
    "layout.HALL_DENSITY": ("a hub is a hall under this many votes a cell", (0.1, 0.15, 0.25)),
    "layout.AIRLOCK_MOST": ("an airlock's air, at most, in typical airlocks", (1.5, 2.0, 3.0)),
    "layout.CLEAR_M": ("headroom a hangar needs for craft (m)", (3.5, 4.5, 6.0)),
    "passes.interior.INTERIOR_MISS": ("a sub-class the interior doesn't fit keeps this share", (0.25, 0.5, 0.75)),
}
SAMPLE = 12                        # designs the flips are counted on (the first of the corpus list: small and quick)
_DEFAULTS = {}


def _module(knob):
    mod, _ = knob.rsplit(".", 1)
    return importlib.import_module("generator.analyze." + mod)


def load():
    try:
        return json.load(open(FILE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def install():
    """Set the tuned values over the analysis's own (at import); the defaults are kept for reset and the preview."""
    for knob in KNOBS:
        m = _module(knob)
        name = knob.rsplit(".", 1)[1]
        _DEFAULTS.setdefault(knob, getattr(m, name))
    for knob, v in load().items():
        if knob in KNOBS:
            setattr(_module(knob), knob.rsplit(".", 1)[1], v)


def current():
    return {k: getattr(_module(k), k.rsplit(".", 1)[1]) for k in KNOBS}


def _set(knob, value):
    setattr(_module(knob), knob.rsplit(".", 1)[1], value)


def _corrected_sources():
    from . import corrections
    out = []
    if os.path.isdir(corrections.DIR):
        for f in sorted(os.listdir(corrections.DIR)):
            if f.endswith(".json"):
                rows = json.load(open(os.path.join(corrections.DIR, f), encoding="utf-8"))
                if any(r["kind"] == "room kind" for r in rows):
                    out.append(f[:-5])
    return out


def _source_of(work_name):
    """A corrections file's source (its work name back to a source the analysis reads)."""
    from . import convert, report
    for kind, i in report.sources():
        src = "%s:%s" % (kind, i)
        if convert.work_name(src) == work_name:
            return src
    return None


def _pairs(src):
    """[(subject, the analysis's answer, the owner's)] of a source's room-kind corrections."""
    from . import analyze
    r = analyze.analyse(src)
    return [(h["subject"], h["value"], h["corrected"]) for h in r["hypotheses"]
            if h["kind"] == "room kind" and "corrected" in h]


def _labels(src):
    from . import analyze
    r = analyze.analyse(src)
    return [x["label"] for x in (r.get("layout") or {}).get("rooms", [])]


def preview(sample=SAMPLE, progress=None):
    from . import report
    t0 = time.time()
    srcs = [s for s in (_source_of(w) for w in _corrected_sources()) if s]
    base = {s: _pairs(s) for s in srcs}
    n = sum(len(v) for v in base.values())
    agree0 = sum(1 for v in base.values() for _, a, o in v if a == o)
    rows = []
    sample_srcs = ["%s:%s" % s for s in report.sources()[:sample]]
    base_labels = None
    for knob, (label, cands) in KNOBS.items():
        now = getattr(_module(knob), knob.rsplit(".", 1)[1])
        for v in cands:
            if v == now:
                continue
            if progress:
                progress("%s = %s" % (knob, v))
            _set(knob, v)
            try:
                agree = sum(1 for s in srcs for _, a, o in _pairs(s) if a == o)
                flips, examples = None, []
                if agree > agree0:
                    if base_labels is None:
                        _set(knob, now)
                        base_labels = {s: _labels(s) for s in sample_srcs}
                        _set(knob, v)
                    flips = 0
                    for s in sample_srcs:
                        new = _labels(s)
                        for i, (x, y) in enumerate(zip(base_labels[s], new)):
                            if x != y:
                                flips += 1
                                if len(examples) < 4:
                                    examples.append("%s room %d: %s -> %s" % (s, i, x, y))
            finally:
                _set(knob, now)
            if agree != agree0:
                rows.append({"knob": knob, "label": label, "now": now, "value": v, "agree": agree,
                             "gain": agree - agree0, "flips": flips, "examples": examples})
    rows.sort(key=lambda r: (-r["gain"], r["flips"] if r["flips"] is not None else 10 ** 6))
    return {"corrections": n, "agree": agree0, "sources": srcs, "rows": rows, "seconds": round(time.time() - t0, 1)}


def preview_apart():
    """preview() in a process of its own: it sets the analysis's thresholds while it runs, which the viewer's other
    requests would read meanwhile (and keep the results of)."""
    r = subprocess.run([sys.executable, "-m", "generator", "tune", "--json"], cwd=paths.ROOT, capture_output=True,
                       text=True, encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise ValueError("the preview failed: %s" % ((r.stderr or r.stdout).strip()[-400:] or "exit %d" % r.returncode))
    return json.loads(r.stdout.strip().splitlines()[-1])


def _save(t):
    tmp = FILE + ".part"
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(t, fh, indent=1)
    os.replace(tmp, FILE)


def apply(knob, value):
    if knob not in KNOBS:
        raise ValueError("no tunable knob %r (tunable: %s)" % (knob, ", ".join(KNOBS)))
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value < float("inf"):
        raise ValueError("%s takes a number above 0 (got %r)" % (knob, value))
    t = load()
    t[knob] = value
    _save(t)
    _set(knob, value)
    return t


def reset(knob=None):
    t = load()
    for k in ([knob] if knob else list(t)):
        t.pop(k, None)
        if k in _DEFAULTS:
            _set(k, _DEFAULTS[k])
    _save(t)
    return t


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="python -m generator tune")
    ap.add_argument("--apply", metavar="KNOB=VALUE")
    ap.add_argument("--reset", nargs="?", const="", metavar="KNOB")
    ap.add_argument("--sample", type=int, default=SAMPLE)
    ap.add_argument("--json", action="store_true", help="the preview as one line of JSON")
    a = ap.parse_args(argv)
    install()
    if a.apply:
        k, v = a.apply.split("=", 1)
        try:
            apply(k, float(v))
        except ValueError as e:
            print("error: %s" % e, file=sys.stderr)
            return 2
        print("%s = %s (tuned; data/tuning.json)" % (k, v))
        return 0
    if a.reset is not None:
        reset(a.reset or None)
        print("tuned values dropped: %s" % (a.reset or "all"))
        return 0
    p = preview(a.sample, progress=lambda s: print("  trying " + s, file=sys.stderr))
    if a.json:
        print(json.dumps(p))
        return 0
    print("%d corrections in %d source%s; the analysis agrees with %d (%.0f s)" % (
        p["corrections"], len(p["sources"]), "" if len(p["sources"]) == 1 else "s", p["agree"], p["seconds"]))
    if not p["rows"]:
        print("no knob's candidates change the agreement: nothing to tune")
    for r in p["rows"]:
        print("  %-34s %s -> %s: agrees with %d (%+d)%s" % (
            r["knob"], r["now"], r["value"], r["agree"], r["gain"],
            "; %d labels flip on the sample: %s" % (r["flips"], "; ".join(r["examples"])) if r["flips"] is not None else ""))
    return 0
