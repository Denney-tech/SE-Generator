"""What the generator depends on, checked (the owner, 2026-10-10): Space Engineers itself, and Space Engineers Offline
(formerly OfflineBaker), which runs the game's own code headless for what only the game can answer (its models and
armour tiles, mods' blocks, blueprint checks, binary blueprints). The Workshop folder is optional: mods' blocks are
read from it.

  python -m generator doctor      each dependency: found or not, where, and how to fix it; exit 1 when one is missing
"""
import os
import subprocess
import sys

from . import paths


def checks():
    """[(name, ok, detail, fix)]: required first, then optional (fix None when it's fine)."""
    out = []
    game, data = paths.game_dir(), paths.GAME_DATA
    bin64 = os.path.join(game, "Bin64")
    ok = os.path.isdir(os.path.join(data, "CubeBlocks")) and os.path.isdir(bin64)
    out.append(("Space Engineers", ok, game,
                None if ok else "install the game through Steam, or set SE_GAME_DIR to its folder"))
    exe = paths.SE_OFFLINE
    ok = os.path.exists(exe)
    detail = exe
    fix = None
    if not ok:
        fix = "dotnet build -c Release in %s (it needs the .NET SDK and the game installed)" % paths.SE_OFFLINE_DIR
    else:
        try:
            r = subprocess.run([exe], capture_output=True, text=True, timeout=60)
            if "usage" not in (r.stderr + r.stdout).lower():
                ok, fix = False, "it didn't start (%s): rebuild it" % (r.stderr or r.stdout).strip()[-200:]
        except (OSError, subprocess.TimeoutExpired) as e:
            ok, fix = False, "it didn't start (%s): rebuild it" % e
        if ok and os.path.basename(exe).lower() == "offlinebaker.exe":
            detail += " (its old name: build ~/Projects/SE-Offline to use the new one)"
    out.append(("Space Engineers Offline", ok, detail, fix))
    ws = paths.WORKSHOP
    out.append(("Workshop folder (optional: mods' blocks)", os.path.isdir(ws), ws,
                None if os.path.isdir(ws) else "subscribe to a mod once in Steam, or set SE_WORKSHOP_DIR"))
    return out


def main():
    bad = False
    for i, (name, ok, detail, fix) in enumerate(checks()):
        print("%s %-40s %s" % ("ok " if ok else "NO ", name, detail))
        if not ok:
            print("    fix: %s" % fix, file=sys.stderr)
            bad = bad or i < 2                         # the first two are required
    return 1 if bad else 0
