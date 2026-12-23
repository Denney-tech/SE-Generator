"""Space Engineers Offline (SEOffline.exe) as the generator's game bridge: its commands run the game's own code
headless, and what they write is cached here (the owner, 2026-10-10: code that needs the game's definitions or
rules moves to SEOffline as it's touched; the dump is refreshed at launch and when the game or a mod changes).

Caching: one JSON a command and mod set under build/generator/cache/seoffline/, used only while its fingerprint
matches: SEOffline.exe itself, the game's binaries and Content/Data definitions, and the mods' Data, by each
file's size and modified time. A process checks at each call, so a game update, a rebuilt SEOffline or a mod
added, removed or updated runs the command again.

  run(command, mods=(), extra=())   the command's JSON (None when SEOffline or the game is missing, or it failed:
                                    the reason goes to stderr and last_error)
  fuel(mods=())                     dump-fuel: gases, converters, producers, reactors, generators, tanks
                                    (SEOffline's FuelDump.cs has the layout and the game's formulas)
  physics(mods=())                  dump-physics: speed and turning caps, gyro constants (PhysicsDump.cs)
  weapons(mods=())                  dump-weapons: weapon blocks, their ammo, fire rates, damage, capacitors
                                    (WeaponDump.cs)
  solar(mods=())                    dump-solar: panels' facing, sides, pivot offset, size, output (SolarDump.cs)
  events(mods=())                   dump-events: the event controller's events by selection id (EventDump.cs)
  wheel_bench(rig)                  wheel-bench: a rover in the game's physics, its springs' load and its acceleration,
                                    as set and at the settings' maximums (WheelBench.cs; cached by the rig)
"""
import glob
import hashlib
import json
import os
import subprocess
import sys
import tempfile

from . import paths

CACHE = os.path.join(paths.BUILD, "cache", "seoffline")
VERSION = 1                                       # the runner's own version: a change to it re-runs every command
TIMEOUT = 600
BINARIES = ("Sandbox.Game.dll", "SpaceEngineers.Game.dll", "Sandbox.Common.dll", "VRage.Game.dll")
last_error = None


def _mod_dir(m):
    from . import mods
    return mods.folder(m) or (str(m) if os.path.isdir(str(m)) else os.path.join(paths.WORKSHOP, str(m)))


def _fingerprint(command, mods):
    h = hashlib.sha1(("seoffline %d|%s|%s|" % (VERSION, command, ",".join(map(str, mods)))).encode("utf-8"))
    files = [paths.SE_OFFLINE]
    files += [os.path.join(paths.game_dir(), "Bin64", b) for b in BINARIES]
    files += sorted(glob.glob(os.path.join(paths.GAME_DATA, "**", "*.sbc"), recursive=True))
    from . import mods as mods_mod
    for m in mods:
        files += mods_mod.files(_mod_dir(m))
    for f in files:
        try:
            st = os.stat(f)
        except OSError:
            h.update(("%s|missing\n" % f).encode("utf-8"))
            continue
        h.update(("%s|%d|%d\n" % (f, st.st_size, st.st_mtime_ns)).encode("utf-8"))
    return h.hexdigest()


def _fail(why):
    global last_error
    last_error = why
    print("seoffline: " + why, file=sys.stderr)
    return None


_MEMO = {}


def run(command, mods=(), extra=(), text=None):
    """The JSON SEOffline's `command OUT.json [IN] [extra] [--mod M]...` writes, from the cache while nothing changed.
    text: the command's input file's content (IN, written for it; part of the cache's key)."""
    mods = sorted(str(m) for m in mods)
    if not paths.SE_OFFLINE or not os.path.exists(paths.SE_OFFLINE):
        return _fail("Space Engineers Offline isn't built (python -m generator doctor)")
    if not os.path.isdir(paths.GAME_DATA):
        return _fail("Space Engineers isn't installed where Steam says (python -m generator doctor)")
    fp = _fingerprint(command, mods)
    if extra:                                             # (the command's own arguments: another answer)
        eh = hashlib.sha1("|".join(map(str, extra)).encode("utf-8")).hexdigest()
        fp = hashlib.sha1((fp + eh).encode("utf-8")).hexdigest()
    name = command + ("-" + hashlib.sha1(",".join(mods).encode("utf-8")).hexdigest()[:10] if mods else "")
    if extra:
        name += "-x" + eh[:8]
    if text is not None:
        th = hashlib.sha1(text.encode("utf-8")).hexdigest()
        fp = hashlib.sha1((fp + th).encode("utf-8")).hexdigest()
        name += "-" + th[:12]
    hit = _MEMO.get(name)
    if hit and hit[0] == fp:
        return hit[1]
    cf = os.path.join(CACHE, name + ".json")
    try:
        c = json.load(open(cf, encoding="utf-8"))
        if c.get("fingerprint") == fp:
            _MEMO[name] = (fp, c["data"])
            return c["data"]
    except (OSError, ValueError, KeyError):
        pass
    fd, out = tempfile.mkstemp(suffix=".json", prefix="seoffline-")
    os.close(fd)
    inp = None
    if text is not None:
        fd, inp = tempfile.mkstemp(suffix=".txt", prefix="seoffline-in-")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
    args = [paths.SE_OFFLINE, command, out] + ([inp] if inp else []) + list(extra)
    for m in mods:
        args += ["--mod", _mod_dir(m)]
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=TIMEOUT,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            return _fail("%s failed (%d): %s" % (command, r.returncode, (r.stderr or r.stdout).strip()[-400:]))
        data = json.load(open(out, encoding="utf-8"))
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return _fail("%s failed: %s" % (command, e))
    finally:
        for f in (out, inp):
            try:
                if f:
                    os.remove(f)
            except OSError:
                pass
    os.makedirs(CACHE, exist_ok=True)
    tmp = cf + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"fingerprint": fp, "command": command, "mods": mods, "data": data}, fh)
    os.replace(tmp, cf)
    _MEMO[name] = (fp, data)
    return data


def fuel(mods=()):
    return run("dump-fuel", mods)


def physics(mods=()):
    return run("dump-physics", mods)


def weapons(mods=()):
    return run("dump-weapons", mods)


def solar(mods=()):
    return run("dump-solar", mods)


def events(mods=()):
    return run("dump-events", mods)


def wheel_bench(rig):
    """wheel-bench: a rover's wheels in the game's physics (rig: WheelBench.cs's IN.txt lines)."""
    return run("wheel-bench", (), (), rig)
