"""Where things live.

The game and its Workshop items are found through Steam (the owner, 2026-10-09: the generator expects Space Engineers
installed and reads it directly): Steam's own folder (the registry's SteamPath, else the usual place), then its
library folders (steamapps/libraryfolders.vdf), the one holding app 244850's manifest being the game's. The
environment variables SE_GAME_DIR (the game's folder) and SE_WORKSHOP_DIR override; the usual Steam paths are the
fallback when nothing is found.
"""
import os
import re

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PKG = os.path.join(ROOT, "generator")
DATA = os.path.join(PKG, "data")
WEB = os.path.join(PKG, "web")
REFERENCE = os.path.join(ROOT, "reference")
BUILD = os.path.join(ROOT, "build", "generator")
CORPUS_SURVEY = os.path.join(ROOT, "research", "corpus", "survey.json")
SAMPLE_LIST = os.path.join(ROOT, "research", "corpus", "sample.json")     # the extra Workshop sample (research/tools/sample.py)
SAMPLE = os.path.join(ROOT, "build", "sample")                             # its blueprints, downloaded without subscribing
GAME_LIST = os.path.join(ROOT, "research", "corpus", "game.json")         # the game's own prefabs (research/tools/gameprefabs.py)
GAME_PREFABS = os.path.join(ROOT, "build", "game")                         # converted to blueprints
UPLOADS = os.path.join(ROOT, "build", "uploads")                          # files loaded in the viewer, converted
GAME_CONTENT = os.path.join(os.path.expanduser("~"), ".se-dev", "game-code", "Content", "Data")
LOCAL_BLUEPRINTS = os.path.join(os.environ.get("APPDATA", ""), "SpaceEngineers", "Blueprints", "local")
APP_ID = "244850"
_USUAL_STEAM = r"C:\Program Files (x86)\Steam"


def steam_dir():
    """Steam's folder: the registry's SteamPath (Windows), else the usual place."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            p = winreg.QueryValueEx(k, "SteamPath")[0]
            if p and os.path.isdir(p):
                return os.path.normpath(p)
    except (ImportError, OSError):
        pass
    for p in (_USUAL_STEAM, os.path.expanduser("~/.steam/steam"), os.path.expanduser("~/.local/share/Steam")):
        if os.path.isdir(p):
            return p
    return _USUAL_STEAM


def steam_libraries():
    """Steam's library folders (libraryfolders.vdf), its own first."""
    base = steam_dir()
    out = [base]
    vdf = os.path.join(base, "steamapps", "libraryfolders.vdf")
    try:
        for p in re.findall(r'"path"\s+"([^"]+)"', open(vdf, encoding="utf-8", errors="ignore").read()):
            p = os.path.normpath(p.replace("\\\\", "\\"))
            if p not in out:
                out.append(p)
    except OSError:
        pass
    return out


def _library():
    """The library holding the game (its app manifest), else Steam's own folder."""
    for lib in steam_libraries():
        if os.path.exists(os.path.join(lib, "steamapps", "appmanifest_%s.acf" % APP_ID)):
            return lib
    return steam_dir()


def game_dir():
    return os.environ.get("SE_GAME_DIR") or os.path.join(_library(), "steamapps", "common", "SpaceEngineers")


def workshop_dir():
    return os.environ.get("SE_WORKSHOP_DIR") or os.path.join(_library(), "steamapps", "workshop", "content", APP_ID)


GAME_DATA = os.path.join(game_dir(), "Content", "Data")
WORKSHOP = workshop_dir()
SE_OFFLINE_DIR = os.path.join(os.path.expanduser("~"), "Projects", "SE-Offline")


def se_offline():
    """Space Engineers Offline's program (it runs the game's own code headless; the generator depends on it, beside the
    game itself): SE_OFFLINE, else its build in ~/Projects/SE-Offline, else the build of its old self, OfflineBaker
    (SE-World-Tools/offline-baker), while that's still about."""
    home = os.path.expanduser("~")
    cands = [os.environ.get("SE_OFFLINE"),
             os.path.join(SE_OFFLINE_DIR, "bin", "Release", "SEOffline.exe"),
             os.path.join(home, "Projects", "SE-World-Tools", "offline-baker", "bin", "Release", "OfflineBaker.exe")]
    return next((c for c in cands if c and os.path.exists(c)), cands[1])


SE_OFFLINE = se_offline()
