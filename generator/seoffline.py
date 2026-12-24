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
  look(sbc, mods=(), powered=True)  grid-look: how the game draws a blueprint's grids (GridLook.cs), asked of a live
                                    SEOffline kept up for the next question
"""
import atexit
import collections
import glob
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading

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
    files = [paths.SE_OFFLINE, os.path.join(os.path.dirname(paths.SE_OFFLINE), "SEOffline.Engine.dll")]    # the program and its library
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


class _Live:
    """A Space Engineers Offline kept up (its serve command) for one set of mods: the game starts once, and each question
    after that takes a second or so. It ends with this process (its input closes), and is started anew once it has
    answered ROUNDS questions (its memory grows a little with each grid)."""
    ROUNDS = 40

    def __init__(self, mods):
        args = [paths.SE_OFFLINE, "serve"]
        for m in mods:
            args += ["--mod", _mod_dir(m)]
        self.log, self.rounds = collections.deque(maxlen=20), 0
        self.p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                  encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        atexit.register(self.close)
        self.answer()

    def answer(self):
        clock = threading.Timer(TIMEOUT, self.p.kill)
        clock.start()
        try:
            for line in self.p.stdout:
                if line.startswith("@ok"):
                    return
                if line.startswith("@error"):
                    raise RuntimeError(line[7:].strip())
                self.log.append(line)
        finally:
            clock.cancel()
        raise EOFError("it stopped: " + "".join(self.log).strip()[-400:])

    def ask(self, *fields):
        self.rounds += 1
        self.p.stdin.write("\t".join(fields) + "\n")
        self.p.stdin.flush()
        self.answer()

    def close(self):
        atexit.unregister(self.close)
        try:
            self.p.stdin.close()
            self.p.wait(10)
        except (OSError, subprocess.SubprocessError):
            self.p.kill()


_live, _live_lock = {}, threading.Lock()              # mods -> (the fingerprint it was started under, its _Live)
LOOKS = 60                                            # looks kept on disk


def _ask(mods, fp, *fields):
    """A question to the live SEOffline for these mods, started (again) when it isn't up or the game or a mod changed."""
    with _live_lock:
        for again in (False, True):
            had = _live.get(tuple(mods))
            if had and (had[0] != fp or had[1].p.poll() is not None or had[1].rounds >= _Live.ROUNDS):
                had[1].close()
                had = None
            if not had:
                for k in [k for k in _live if len(_live) > 1 or k == tuple(mods)]:       # (at most two at a time)
                    _live.pop(k)[1].close()
                had = _live[tuple(mods)] = (fp, _Live(mods))
            try:
                return had[1].ask(*fields)
            except (EOFError, OSError):
                _live.pop(tuple(mods))[1].close()
                if again:
                    raise


def warm(mods=()):
    """Starts the live SEOffline ahead of the first question (the viewer's server, in the background)."""
    if paths.SE_OFFLINE and os.path.exists(paths.SE_OFFLINE) and os.path.isdir(paths.GAME_DATA):
        mods = sorted(str(m) for m in mods)
        with _live_lock:
            if tuple(mods) not in _live:
                try:
                    _live[tuple(mods)] = (_fingerprint("serve", mods), _Live(mods))
                except (EOFError, OSError, RuntimeError) as e:
                    _fail("serve failed: %s" % e)


def look(sbc, mods=(), powered=True):
    """grid-look of a blueprint file's text: how the game draws its grids (GridLook.cs), kept while nothing changed."""
    mods = sorted(str(m) for m in mods)
    if not paths.SE_OFFLINE or not os.path.exists(paths.SE_OFFLINE):
        return _fail("Space Engineers Offline isn't built (python -m generator doctor)")
    if not os.path.isdir(paths.GAME_DATA):
        return _fail("Space Engineers isn't installed where Steam says (python -m generator doctor)")
    fp = _fingerprint("serve", mods)
    d = os.path.join(CACHE, "looks")
    out = os.path.join(d, hashlib.sha1(("%s|%d|" % (fp, bool(powered)) + sbc).encode("utf-8")).hexdigest() + ".json")
    if not os.path.exists(out):
        os.makedirs(d, exist_ok=True)
        inp, tmp = "%s.%d.sbc" % (out, os.getpid()), "%s.%d.tmp" % (out, os.getpid())
        with open(inp, "w", encoding="utf-8") as fh:
            fh.write(sbc)
        try:
            _ask(mods, fp, "look", tmp, inp, "1" if powered else "0")
            os.replace(tmp, out)
        except (EOFError, OSError, RuntimeError) as e:
            return _fail("grid-look failed: %s" % e)
        finally:
            os.remove(inp)
        for old in sorted(glob.glob(os.path.join(d, "*.json")), key=os.path.getmtime)[:-LOOKS]:
            os.remove(old)
    os.utime(out)
    with open(out, encoding="utf-8") as fh:
        return json.load(fh)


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
