"""Which of the game's DLCs this computer's Steam user owns, asked as the game asks, by Space Engineers Offline.

The game (MySessionComponentDLC -> MyGameService.IsDlcInstalled) calls Steam's ISteamApps::BIsDlcInstalled with each
DLC definition's app id (DLCs.sbc). `SEOffline dlcs-owned` does the same with the game's own definitions and Steam
library (DlcCheck.cs), as app 244850, so while it runs Steam shows its user playing Space Engineers for a moment.
Nothing about the user is kept but the answer (Steam's own console lines, which name the account, are dropped):

  owned(refresh=False)   {"owned": [DLC ids], "not_owned": [...], "checked": ISO time} cached in build/generator/
                         dlcs-owned.json (local, never committed); refresh asks Steam again
  python -m generator dlcs owned [--refresh]

It needs Steam running and signed in; with the game itself running SE Offline refuses (the game's own Steam session
is left alone) and the cache answers, else an error.
"""
import json
import os
import subprocess
import tempfile
import time

from . import paths

CACHE = os.path.join(paths.BUILD, "dlcs-owned.json")
TIMEOUT = 300


class NotAvailable(Exception):
    pass


def _ask():
    if not paths.SE_OFFLINE or not os.path.exists(paths.SE_OFFLINE):
        raise NotAvailable("Space Engineers Offline isn't built (python -m generator doctor)")
    fd, out = tempfile.mkstemp(suffix=".json", prefix="seoffline-dlcs-")
    os.close(fd)
    try:
        r = subprocess.run([paths.SE_OFFLINE, "dlcs-owned", out], capture_output=True, text=True, timeout=TIMEOUT,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode == 4:
            raise NotAvailable("Space Engineers is running; the check is left until it's closed")
        if r.returncode == 3:
            raise NotAvailable("Steam didn't answer (is it running and signed in?)")
        if r.returncode != 0:
            why = [ln for ln in (r.stderr or "").splitlines() if "steam id" not in ln.lower()]
            raise NotAvailable("SE Offline's DLC check failed (%d): %s" % (r.returncode, " ".join(why)[-300:]))
        data = json.load(open(out, encoding="utf-8"))
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        raise NotAvailable("SE Offline's DLC check failed: %s" % e)
    finally:
        try:
            os.remove(out)
        except OSError:
            pass
    rows = data.get("dlcs") or []
    return {"owned": sorted(d["name"] for d in rows if d.get("owned")),
            "not_owned": sorted(d["name"] for d in rows if not d.get("owned")),
            "checked": time.strftime("%Y-%m-%dT%H:%M:%S"), "source": "steam (SE Offline dlcs-owned)"}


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
