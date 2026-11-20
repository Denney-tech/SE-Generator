"""Which of the game's DLCs this computer's Steam user owns, asked the way the game asks.

The game (MySessionComponentDLC -> MyGameService.IsDlcInstalled) calls Steam's ISteamApps::BIsDlcInstalled with each
DLC's app id (DLCs.sbc). This does the same through the game's own steam_api64.dll (Bin64), as app 244850, in a
child process so Steam's client library is loaded only for the check: while it runs, Steam shows its user playing
Space Engineers for a moment. Nothing about the user is kept but the answer:

  owned(refresh=False)   {"owned": [DLC ids], "not_owned": [...], "checked": ISO time} cached in build/generator/
                         dlcs-owned.json (local, never committed); refresh asks Steam again
  python -m generator dlcs owned [--refresh]

It needs Steam running and signed in; with the game itself running the check is skipped (the cache, else an error),
so the game's own Steam session is left alone.
"""
import ctypes
import json
import os
import subprocess
import sys
import time

from . import blockstyle, paths

CACHE = os.path.join(paths.BUILD, "dlcs-owned.json")
GAME_PROCS = ("SpaceEngineers.exe", "Interim.exe")


class NotAvailable(Exception):
    pass


def _probe(apps):
    """In the child: {app id: owned} from Steam, or an error string."""
    dll_path = os.path.join(paths.game_dir(), "Bin64", "steam_api64.dll")
    if not os.path.exists(dll_path):
        return "Space Engineers' steam_api64.dll wasn't found at " + dll_path
    os.environ["SteamAppId"] = paths.APP_ID
    os.environ["SteamGameId"] = paths.APP_ID
    os.add_dll_directory(os.path.dirname(dll_path))
    dll = ctypes.CDLL(dll_path)
    init = getattr(dll, "SteamAPI_InitSafe", None) or dll.SteamAPI_Init
    init.restype = ctypes.c_bool
    if not init():
        return "Steam didn't answer (is it running and signed in?)"
    try:
        dll.SteamAPI_SteamApps_v008.restype = ctypes.c_void_p
        h = dll.SteamAPI_SteamApps_v008()
        f = dll.SteamAPI_ISteamApps_BIsDlcInstalled
        f.restype = ctypes.c_bool
        f.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        return {a: bool(f(h, a)) for a in apps}
    finally:
        dll.SteamAPI_Shutdown()


def _game_running():
    if os.name != "nt":
        return False
    try:
        out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return any('"%s"' % p.lower() in out.lower() for p in GAME_PROCS)


def _ask():
    known = [d for d in blockstyle.data()["dlcs"] if str(d.get("app") or "").isdigit()]
    gating = {d["id"] for d in blockstyle.dlcs()}
    apps = sorted({int(d["app"]) for d in known})
    if not apps:
        raise NotAvailable("no DLC app ids in generator/data/dlcs.json (python -m generator gamedata refreshes them)")
    if _game_running():
        raise NotAvailable("Space Engineers is running; the check is left until it's closed")
    p = subprocess.run([sys.executable, "-m", "generator.dlcowned", "--child"] + [str(a) for a in apps],
                       capture_output=True, text=True, timeout=60, cwd=paths.ROOT)
    try:
        ans = json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise NotAvailable("the Steam check failed: " + (p.stderr.strip()[-300:] or "no answer"))
    if isinstance(ans, str):
        raise NotAvailable(ans)
    ans = {int(k): v for k, v in ans.items()}
    own = sorted(d["id"] for d in known if ans.get(int(d["app"])))
    return {"owned": own, "not_owned": sorted(d["id"] for d in known if d["id"] not in own),
            "gating": sorted(gating), "checked": time.strftime("%Y-%m-%dT%H:%M:%S"), "source": "steam"}


def owned(refresh=False):
    """The cached answer, else Steam's (refresh: Steam's now). Raises NotAvailable when neither can be had."""
    if not refresh and os.path.exists(CACHE):
        try:
            with open(CACHE, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            pass
    try:
        res = _ask()
    except NotAvailable:
        if refresh and os.path.exists(CACHE):         # the last answer stands
            with open(CACHE, encoding="utf-8") as f:
                return dict(json.load(f), stale=True)
        raise
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    return res


def owned_ids(refresh=False):
    """The owned DLC ids, for --dlcs owned (an error the CLI shows when Steam can't say)."""
    try:
        return owned(refresh)["owned"]
    except NotAvailable as e:
        raise SystemExit("error: --dlcs owned: " + str(e) + "; name them instead: --dlcs ID,..")


if __name__ == "__main__" and sys.argv[1:2] == ["--child"]:
    try:
        r = _probe([int(a) for a in sys.argv[2:]])
    except OSError as e:
        r = "couldn't load Steam's library: %s" % e
    print(json.dumps(r))
