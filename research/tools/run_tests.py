"""Every test in one command, with the regression builds, compared with the last accepted results.

  python research/tools/run_tests.py                     the regression builds and every test
  python research/tools/run_tests.py --only wall edit    those whose name holds one of these words
  python research/tools/run_tests.py --browser           the build-mode browser tests (bm_*) too
  python research/tools/run_tests.py --no-builds         the tests alone
  python research/tools/run_tests.py --accept            keep this run's results as the ones later runs are compared with
  python research/tools/run_tests.py --list              what would run

A regression build passes when it is built, with its lines (warnings, checks, networks, sealed share) as accepted.
A test passes when it exits 0. A test that takes a work folder gets a fresh one, deleted afterwards. A build is a
weak control: it shows a change in what these requests give, not that the result is right in game.
Runs one at a time (two builds of one request write the same files). Logs: build/generator/tests/<name>.log.
Exit code: 0 all passed and as accepted, 1 otherwise."""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
OUT = os.path.join(ROOT, "build", "generator", "tests")
ACCEPTED = os.path.join(ROOT, "research", "tools", "accepted-results.json")      # (in git: a change to it is reviewed)
TIMEOUT = 1500
III = "corpus:3360816659"

FURNISH = ["--target", "food processors=+1", "--target", "farm plots=+1", "--target", "irrigation=+1", "--target",
           "algae farms=+4", "--target", "oxygen farms=+4", "--stage", "zoning=0.9", "--stage", "networks=0.7",
           "--auto", "most"]
LATERAL = ["--target", "solar panels=+4", "--target", "accel.left=x1.3", "--target", "accel.right=x1.3"]
VENT = ["--target", "air vents=+1", "--stage", "zoning=0.9"]
BUILDS = {                                                # name: the reproduce arguments
    "build-locked": [III, "--fidelity", "1"],
    "build-stretch-4": [III, "--stretch", "4:4:moulded"] + LATERAL,
    "build-stretch-9": [III, "--stretch", "9:4:moulded"] + LATERAL + ["--stage", "placement=0.9"],
    "build-airlock-hull": [III, "--stretch", "auto:2:moulded", "--grow", "2:auto:none:spare:airlock:hull"] + VENT,
    "build-airlock-tank": ["corpus:3608435872", "--grow", "10:auto:none:spare:airlock", "--airlock-tank",
                           "--airlock-automation", "interlock"] + VENT,
    "build-fit-office": [III, "--stretch", "4:4:moulded:fit:zone=galley+farm+office:rooms=office", "--target",
                         "desks=+1"] + FURNISH,
    "build-fit-suite": [III, "--stretch", "4:4:moulded:fit:zone=galley+farm+suite:rooms=suite", "--target", "desks=+1",
                        "--target", "beds=+1"] + FURNISH,
}
KEEP = re.compile(r"^  warning|variant check|check-bp|networks with|sealed share|TOTAL|interlock\)|can't", re.I)
FIT = re.compile(r"fitted to the preferred[^;]*|moulded \+[0-9]+ cells at station [-0-9]+")

WORKDIR = {"autosort_conveyor_test", "autosort_test", "mirror_settings_test", "review_fixes_test",
           "wall_test"}                                    # take a work folder
WORKFILE = {"pairing_test": "pairing.sbc"}                # take a file to write
# the browser tests take a small ship: (the script that writes it, its arguments, the blueprint in the work folder)
SHIP = {"bm_autosort_test": ("autosort_ship", ["{work}"], "bp.sbc"),
        "bm_slide_test": ("wall_test", ["{work}"], os.path.join("slide", "bp.sbc")),
        "bm_test": ("bm_test_wall", ["{work}/wall.sbc", "1"], "wall.sbc"),
        "bm_wall_test": ("wall_test", ["{work}"], "bp.sbc")}


def tests(browser):
    names = sorted(os.path.splitext(os.path.basename(f))[0] for f in glob.glob(os.path.join(ROOT, "research", "tools", "*_test.py")))
    names = [n for n in names if browser or not n.startswith("bm_")]
    return sorted(names, key=lambda n: n.startswith("ofsv_"))      # (the fleet's long build last)


def run(args, log):
    """The command run in the root, its output in log: (exit code or "timeout", output). Its whole process tree is
    ended on a timeout: a test's own server, browser and SE Offline too."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8", GEN_NO_SHARED="1")
    with open(log, "w", encoding="utf-8") as fh:
        p = subprocess.Popen([sys.executable] + args, cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT, env=env)
        try:
            code = p.wait(TIMEOUT)
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as e:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
            p.kill()
            if isinstance(e, KeyboardInterrupt):
                raise
            code = "timeout"
    return code, open(log, encoding="utf-8", errors="replace").read()


def one(name):
    """A build or test run: {"ok", "code", "seconds", "lines": what a later run is compared on, "last"}."""
    t = time.time()
    log = os.path.join(OUT, name + ".log")
    work = None
    if name in BUILDS:
        code, text = run(["-m", "generator", "reproduce"] + BUILDS[name], log)
        lines = [ln.strip()[:300] for ln in text.splitlines() if KEEP.search(ln)] + FIT.findall(text)[:2]
        ok = code == 0
    else:
        args = [os.path.join("research", "tools", name + ".py")]
        if name in WORKDIR or name in WORKFILE or name in SHIP:
            work = tempfile.mkdtemp(prefix="se-gen-test-")
        if name in WORKDIR:
            args.append(work)
        elif name in WORKFILE:
            args.append(os.path.join(work, WORKFILE[name]))
        try:
            if name in SHIP:
                script, its, out = SHIP[name]
                run([os.path.join("research", "tools", script + ".py")] + [x.replace("{work}", work) for x in its], log)
                args.append(os.path.join(work, out))
            code, text = run(args, log)
        finally:
            if work:
                shutil.rmtree(work, ignore_errors=True)
        lines = [ln.strip()[:300] for ln in text.splitlines() if ln.startswith("FAIL")]
        ok = code == 0
    last = next((ln.strip() for ln in reversed(text.splitlines()) if ln.strip()), "")
    return {"ok": ok, "code": code, "seconds": round(time.time() - t), "lines": lines, "last": last[:200]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", metavar="WORD")
    ap.add_argument("--browser", action="store_true")
    ap.add_argument("--no-builds", action="store_true")
    ap.add_argument("--accept", action="store_true")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    names = ([] if a.no_builds else list(BUILDS)) + tests(a.browser)
    if a.only:
        names = [n for n in names if any(w in n for w in a.only)]
    if a.list or not names:
        print("\n".join(names) or "nothing matches")
        return 0 if names else 1
    os.makedirs(OUT, exist_ok=True)
    try:
        accepted = json.load(open(ACCEPTED, encoding="utf-8"))
    except (OSError, ValueError):
        accepted = {}
    got, failed, changed = {}, [], []
    for n in names:
        r = got[n] = one(n)
        was = accepted.get(n)
        diff = [("- ", x) for x in (was or {}).get("lines", []) if x not in r["lines"]] + [
            ("+ ", x) for x in r["lines"] if x not in (was or {}).get("lines", [])] if was else []
        state = "ok" if r["ok"] else "FAIL"
        if not r["ok"]:
            failed.append(n)
        if diff:
            changed.append(n)
        print("%-4s %-28s %5d s  %s%s" % (state, n, r["seconds"], "" if r["ok"] else "exit %s: %s" % (r["code"], r["last"]),
                                          "changed from the accepted results" if diff else
                                          "" if was or n not in BUILDS else "(no accepted results yet)"), flush=True)
        for sign, x in diff:
            print("       %s%s" % (sign, x), flush=True)
    if a.accept:
        accepted.update({n: {"lines": r["lines"]} for n, r in got.items()})
        tmp = ACCEPTED + ".part"
        json.dump(accepted, open(tmp, "w", encoding="utf-8"), indent=1)
        os.replace(tmp, ACCEPTED)
        print("accepted: %d results" % len(got))
    print("%d run, %d failed%s; %d changed%s" % (
        len(got), len(failed), ": " + ", ".join(failed) if failed else "", len(changed),
        ": " + ", ".join(changed) if changed else ""))
    return 1 if failed or (changed and not a.accept) else 0


if __name__ == "__main__":
    sys.exit(main())
