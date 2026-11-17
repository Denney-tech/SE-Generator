"""The mirroring pass: how mirrored the design is across each of its three axes, the outside apart from the inside.

The frame stage scores one thing: of all the grid's cells, how many have a block of the same type across the plane
(the OFSV III: x 0.95, y 0.71, z 0.53), and keeps the best axis as left-right. That misses how designs are built
(the owner, 2026-10-04):
  - the outside mirrors more closely than the inside, so the two are scored apart: the skin (the cells that touch the
    open space outside) and everything behind it;
  - the hull's skin isn't all armour: a wall, floor, window or passage piece standing in the hull does armour's job
    there. Across the plane, any hull piece matches any other (HULL); other blocks match by type.
Per axis, the plane (searched in half cells about the middle, PLANES cells either way) that mirrors the skin best:
  skin        the share of skin cells whose mirror cell is a skin cell too, hull for hull or type for type
  inside      the same for the cells behind the skin
  strict      the frame stage's measure (type for type over every cell), for comparison
One hypothesis an axis: kind "mirror", subject "x" / "y" / "z", value {role (left-right, up-down, fore-aft, from
the frame), plane (cells), plane_m (metres, as the cutaway shows it), skin, inside, strict, mirrored (skin at or over
MIRRORED)}; its confidence is the skin's share. The blueprint's own mirror planes (the builder's symmetry mode, saved
with the grid) are evidence when it has them; most don't.
"""
import re

import numpy as np

from ..model import DIRS
from ..shell import is_armour
from . import _key, analysis_pass, hyp

HULL = {"light armour", "heavy armour", "armour panels", "walls and pillars", "floors and structural", "windows",
        "corridors and passages", "passages"}
PLANES = 3                         # cells either side of the middle searched for the plane
MIRRORED = 0.8                     # a skin mirrored this much is a mirrored axis


def _kind(b):
    return "hull" if (is_armour(b) or b.lib.get("family") in HULL) else b.type


def _saved_planes(model):
    """{axis: text} for the mirror planes saved in the blueprint (the game's spelling: XMirroxPlane)."""
    try:
        s = open(model.path, encoding="utf-8", errors="replace").read()
    except (OSError, AttributeError, TypeError):
        return {}
    out = {}
    for ax in "XYZ":
        m = re.search(r"<%sMirroxPlane\b([^>]*)/?>" % ax, s)
        if m:
            out[ax.lower()] = " ".join(m.group(1).split()) or "set"
    return out


def score(g, skin, axis, plane):
    """{skin, inside, strict} across one plane of one axis ("x" / "y" / "z"; plane in cells): what measure() reports
    for its best plane, here for a given one (the owner's)."""
    a = "xyz".index(axis)
    kind = {c: _kind(b) for c, b in g.occ.items()}
    types = {c: b.type for c, b in g.occ.items()}

    def across(c):
        m = list(c)
        m[a] = int(round(2 * plane - c[a]))
        return tuple(m)
    outer = [c for c in kind if c in skin]
    inner = [c for c in kind if c not in skin]
    return {"skin": round(sum(1 for c in outer if kind.get(across(c)) == kind[c] and across(c) in skin)
                          / max(len(outer), 1), 3),
            "inside": round(sum(1 for c in inner if kind.get(across(c)) == kind[c]) / max(len(inner), 1), 3),
            "strict": round(sum(1 for c in types if types.get(across(c)) == types[c]) / max(len(types), 1), 3)}


def measure(g, skin, planes=PLANES):
    """{axis: {plane, skin, inside, strict}}: each axis at the plane that mirrors the skin best."""
    kind = {c: _kind(b) for c, b in g.occ.items()}
    types = {c: b.type for c, b in g.occ.items()}
    outer = [c for c in kind if c in skin]
    inner = [c for c in kind if c not in skin]
    cells = np.array(list(kind))
    out = {}
    for a, name in enumerate("xyz"):
        mid = round((cells[:, a].min() + cells[:, a].max())) / 2.0
        best = None
        for p in np.arange(mid - planes, mid + planes + 0.01, 0.5):
            def across(c):
                m = list(c)
                m[a] = int(round(2 * p - c[a]))
                return tuple(m)
            s = sum(1 for c in outer if kind.get(across(c)) == kind[c] and across(c) in skin)
            row = (s / max(len(outer), 1), -abs(p - mid), float(p))
            if best is None or row > best:
                best = row
        p = best[2]

        def across(c):
            m = list(c)
            m[a] = int(round(2 * p - c[a]))
            return tuple(m)
        out[name] = {"plane": p, "skin": round(best[0], 3),
                     "inside": round(sum(1 for c in inner if kind.get(across(c)) == kind[c]) / max(len(inner), 1), 3),
                     "strict": round(sum(1 for c in types if types.get(across(c)) == types[c]) / max(len(types), 1), 3),
                     "skin_cells": len(outer), "inside_cells": len(inner)}
    return out


def _in_view(g, name, plane):
    """The plane in the viewer's frame (the first grid's): {axis, at (metres)}; None when the main grid lies askew
    in it (no single cutaway axis is its mirror axis)."""
    a = "xyz".index(name)
    R, e = np.asarray(g.R, float), np.zeros(3)
    e[a] = 1.0
    n = R @ e
    k = int(np.argmax(np.abs(n)))
    if abs(abs(n[k]) - 1.0) > 1e-3:
        return None
    return {"axis": "xyz"[k], "at": round(float((R @ (e * plane * g.size) + np.asarray(g.pos, float))[k]), 3)}


@analysis_pass("mirroring", reads=("frame", "air"), produces=("mirror",))
def mirroring(ctx):
    a, fr, g = ctx.fact("air"), ctx.fact("frame"), ctx.model.main
    if not a:
        return []
    role = {}
    if fr:
        for r, d in (("fore-aft", fr["forward"]), ("up-down", fr["up"]), ("left-right", fr["right"])):
            role["xyz"[int(np.argmax(np.abs(DIRS[d])))]] = r
    saved = _saved_planes(ctx.model)
    limit = ctx.weight("mirroring.mirrored", MIRRORED)
    out = []
    for name, v in measure(g, a["env"]["skin"]).items():
        ev = ["skin %.0f %% of %d cells, inside %.0f %% of %d, type for type over all %.0f %%"
              % (100 * v["skin"], v["skin_cells"], 100 * v["inside"], v["inside_cells"], 100 * v["strict"])]
        if name in saved:
            ev.append("the blueprint has a mirror plane saved on this axis (%s)" % saved[name])
        value = {"role": role.get(name), "plane": v["plane"],
                 "plane_m": round(float(v["plane"] * g.size), 3),             # in the main grid's own frame
                 "view": _in_view(g, name, v["plane"]),                       # where the viewer's cutaway puts it
                 "skin": v["skin"], "inside": v["inside"], "strict": v["strict"], "mirrored": v["skin"] >= limit}
        c = ctx.corrections.get(("mirror", _key(name)))
        if c is not None and isinstance(c.get("value"), dict):
            # the owner's setting (corrections "mirror": {plane, on}), completed: where that plane lies and how well
            # the hull mirrors across it; "on" is whether the axis mirrors (build mode's planes, the generator's pairs)
            p = float(c["value"].get("plane", v["plane"]))
            on = bool(c["value"].get("on", True))
            sc = score(g, a["env"]["skin"], name, p)
            value["owner_value"] = {"role": role.get(name), "plane": p, "plane_m": round(p * g.size, 3),
                                    "view": _in_view(g, name, p), "skin": sc["skin"], "inside": sc["inside"],
                                    "strict": sc["strict"], "mirrored": on, "on": on, "owner": True}
        out.append(hyp("mirror", name, value, v["skin"], ev))
    return out
