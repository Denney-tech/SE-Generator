"""Which faces of a block are exposed (the owner, 2026-11-11: "if one side of a block is missing a mounting face or
otherwise has greebles exposed, that is more likely meant to face the exposed side of the block": into a room
inside, toward space outside; blocks exposed on their sides like an angled armour piece are transitions, placed
between other blocks, never at a run's end or a corner).

coverage(key)   {local face vector: mounted area 0..1} from the block's MountPoints (the game's definitions and the
                mods' on this machine); a block without a MountPoints list is mounted on every face (1.0)
exposed(key)    [local face vectors] whose coverage is below `full`, the least covered first
transition(key) whether its side faces (across its exposed face) are part exposed too
"""
import collections
import glob
import os
import re

SIDE = {"Front": (0, 0, -1), "Back": (0, 0, 1), "Left": (-1, 0, 0), "Right": (1, 0, 0), "Top": (0, 1, 0),
        "Bottom": (0, -1, 0)}
_COV = None


def _load():
    global _COV
    if _COV is not None:
        return _COV
    from . import paths
    roots = [os.path.join(paths.GAME_DATA, "CubeBlocks")]
    ws = os.path.join(os.path.dirname(os.path.dirname(paths.GAME_DATA.rstrip("\\/"))), "..", "..", "workshop",
                      "content", "244850")
    files = []
    for r in roots:
        files += glob.glob(os.path.join(r, "*.sbc"))
    ws = os.path.normpath(os.path.join(paths.GAME_DATA, "..", "..", "..", "..", "workshop", "content", "244850"))
    files += glob.glob(os.path.join(ws, "*", "Data", "**", "*.sbc"), recursive=True)
    out = {}
    for f in files:
        try:
            t = open(f, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        if "<MountPoint" not in t and "CubeBlocks" not in f:
            continue
        for d in re.findall(r"<Definition[^>]*>(.*?)</Definition>", t, re.S):
            ty = re.search(r"<TypeId>(.*?)</TypeId>", d)
            su = re.search(r"<SubtypeId>(.*?)</SubtypeId>", d)
            if not ty:
                continue
            key = "%s/%s" % (ty.group(1).replace("MyObjectBuilder_", ""), su.group(1) if su else "")
            if not re.search(r"<MountPoints>", d):
                out[key] = None
                continue
            cov = collections.Counter()
            for mp in re.findall(r"<MountPoint\s([^>]*?)/?>", d):   # (self-closing, or closed: the Contact pack's)
                a = dict(re.findall(r'(\w+)="([^"]*)"', mp))
                if a.get("Enabled") == "false" or a.get("Side") not in SIDE:
                    continue
                try:
                    # the game orders each range itself (Window1x1Flat's strips run StartX 1.0 to EndX 0.9)
                    cov[SIDE[a["Side"]]] += abs(float(a["EndX"]) - float(a["StartX"])) * abs(float(a["EndY"]) -
                                                                                          float(a["StartY"]))
                except (KeyError, ValueError):
                    continue
            out[key] = cov
    _COV = out
    return out


def coverage(key):
    c = _load().get(key, None)
    if c is None:
        return {v: 1.0 for v in SIDE.values()}
    return {v: min(1.0, float(c.get(v, 0.0))) for v in SIDE.values()}


def exposed(key, full=0.95):
    cov = coverage(key)
    return sorted((v for v, a in cov.items() if a < full), key=lambda v: cov[v])


def transition(key, full=0.95):
    """Exposed on a face and part exposed on the faces beside it across: a piece that bridges others."""
    ex = exposed(key, full)
    if not ex:
        return False
    cov = coverage(key)
    main = ex[0]
    sides = [v for v in SIDE.values() if v != main and v != tuple(-a for a in main) and v[1] == 0]
    return any(cov[v] < full for v in sides)
