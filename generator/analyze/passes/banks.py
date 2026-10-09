"""The banks pass: groups of blocks of one kind that stand together, each described (the owner, 2026-10-08: "an
analysis pass that can recognize and define banks of a given block type might be useful"; research/plan.md, "Queued:
banks").

A bank is a group of blocks of one kind, of the same or similar types, standing together:
  thrust bank   thrusters pushing the same way (ion, hydrogen and atmospheric mixed: the OFSV III's stern mixes
                ion and hydrogen), on the main grid
  power bank    batteries, reactors or hydrogen engines, one type a bank (the owner's IIIc 2: linear banks of
                reactors on the keel deck, beside its hydrogen engines). Banks of one kind standing together say so
                (beside), so a mixed bank (batteries with reactors) reads as two banks side by side. Solar panels
                and wind turbines aren't counted yet: whether sun rows are banks is an open question (the plan)
Blocks are in one bank when they're within GAP empty cells of each other (any way, edges and corners too), a thrust
bank's all pushing one way. Thrusters on joints are a module's, not a bank's.

Each bank says:
  members       its blocks by type and size; mixed when there's more than one type
  arrangement   single; a row (along the length, across, or up); a flat cluster (rectangular or square; irregular
                when it fills under FILLED of its bounding box: a ring, an oval, an L); a 3D cluster (a cube of
                batteries). Counted in its own blocks along the design's length, width and height
  spacing       a row's gaps between its blocks, in cells (0: touching)
  where         the side (port, starboard, centre: across the mirror plane), the stations along the length, the
                section and the deck it stands on (below the decks: a keel's machinery)
  beside        a power bank's: the power banks of other types within GAP cells of it (thrust banks pushing other
                ways meet at every corner, so they don't say)
  twin          the bank its mirror image matches (TWIN of its cells), when one does. How a twin is counted (one bank
                or two) is the owner's call (an open question in the plan); both are listed, each naming the other
They're listed in the plan as areas of type "bank", under "thrust banks" and "power banks", and as hypotheses (kind
"bank") a correction can answer.
"""
import collections

import numpy as np

from ..stats import ship_axes, ship_dir
from . import analysis_pass, hyp
from .plan import _ref

GAP = 1                            # empty cells between two blocks of one bank, at most
FILLED = 0.7                       # a flat cluster filling under this share of its box is irregular
TWIN = 0.8                         # a bank whose mirror image covers this share of another's cells is its twin
POWER = {"BatteryBlock": "battery", "Reactor": "reactor", "HydrogenEngine": "hydrogen engine"}
AXES = ("along the length", "up", "across")


def _size(b):
    """large or small: the block's own variant, from its subtype past the grid's prefix (LargeBlockSmallModularThruster
    is a small thruster)."""
    s = b.subtype
    for p in ("LargeBlock", "SmallBlock"):
        if s.startswith(p):
            s = s[len(p):]
    return "small" if "Small" in s else "large"


def _groups(blocks, key):
    """Blocks within GAP cells of each other and of one key, in connected groups."""
    at = {}
    for i, b in enumerate(blocks):
        for c in b.cells():
            at[tuple(c)] = i
    reach = range(-(GAP + 1), GAP + 2)
    offs = [(x, y, z) for x in reach for y in reach for z in reach if (x, y, z) != (0, 0, 0)]
    seen, out = set(), []
    for i in range(len(blocks)):
        if i in seen:
            continue
        part, todo = [], [i]
        seen.add(i)
        while todo:
            j = todo.pop()
            part.append(j)
            for c in blocks[j].cells():
                for d in offs:
                    k = at.get((c[0] + d[0], c[1] + d[1], c[2] + d[2]))
                    if k is not None and k not in seen and key(blocks[k]) == key(blocks[j]):
                        seen.add(k)
                        todo.append(k)
        out.append([blocks[j] for j in part])
    return out


def _arrangement(bs, axes):
    """(name, dims [length, height, width] in blocks, spacing [gaps in cells] for a row)."""
    dims, spans = [], []
    for a in axes:
        a = np.asarray(a)
        ext = max(1, max(int(np.ptp([int(np.dot(c, a)) for c in b.cells()])) + 1 for b in bs))
        pos = sorted({int(round(float(np.dot(b.centre, a)) / ext)) for b in bs})
        dims.append(len(pos))
        spans.append((ext, sorted(float(np.dot(b.centre, a)) for b in bs)))
    many = [i for i, n in enumerate(dims) if n > 1]
    if len(bs) == 1:
        return "single", dims, []
    if len(many) == 1:
        ext, cs = spans[many[0]]
        gaps = [max(0, int(round(cs[k + 1] - cs[k] - ext))) for k in range(len(cs) - 1)]
        return "row %s" % AXES[many[0]], dims, gaps
    if len(many) == 2:
        fill = len(bs) / float(dims[many[0]] * dims[many[1]])
        shape = "irregular" if fill < FILLED else "square" if dims[many[0]] == dims[many[1]] else "rectangular"
        return "%s cluster" % shape, dims, []
    return "3D cluster", dims, []


@analysis_pass("banks", reads=("zone",), produces=("bank",))
def banks(ctx):
    fr, pl = ctx.fact("frame"), getattr(ctx, "plan", None)
    if not fr or pl is None:
        return []
    g = ctx.model.main
    f, u, r = ship_axes(fr)
    ax = "xyz".index(fr["left_right_axis"])
    plane = fr["left_right_symmetry"]["plane"]
    found = []
    thr = [b for b in g.blocks if b.type == "Thrust"]
    push = {id(b): ship_dir(np.rint(-np.array(b.vec("Forward"), float)).astype(int), f, u, r) for b in thr}
    for part in _groups(thr, lambda b: push[id(b)]):
        found.append(("thrust", push[id(part[0])], part))
    for part in _groups([b for b in g.blocks if b.type in POWER], lambda b: b.type):
        found.append(("power", None, part))
    decks = sorted(pl.get("decks") or [], key=lambda d: d["level"])
    rows, count, hyps = [], collections.Counter(), []
    for kind, way, bs in found:
        cells = {tuple(c) for b in bs for c in b.cells()}
        name, dims, gaps = _arrangement(bs, (f, u, r))
        members = collections.Counter("%s %s" % (_size(b), POWER.get(b.type) or str(
            (b.d or {}).get("stats", {}).get("ThrusterType", "ion")).lower() + " thruster") for b in bs)
        st = sorted(int(np.dot(c, f)) for c in cells)
        mid = (st[0] + st[-1]) / 2.0
        lo = min(int(np.dot(c, u)) for c in cells)
        sides = {np.sign(c[ax] - plane) * np.sign(r[ax] or 1) for c in cells}
        side = "centre" if len(sides) > 1 or 0 in sides else "starboard" if sides == {1} else "port"
        deck = next((d["deck"] for d in reversed(decks) if d["level"] <= lo + 1), None)
        sec = next((s["name"] for s in pl.get("sections") or [] if s["stations"][0] - 0.5 <= mid <= s["stations"][1] + 0.5), None)
        label = "%s thrust bank" % way if kind == "thrust" else "power bank"
        count[label] += 1
        rows.append({"id": "%s %d" % (label, count[label]), "kind": label, "bank": kind, "push": way, "arrangement": name,
                     "dims": dims, "gaps": gaps, "members": dict(members.most_common()), "mixed": len(members) > 1,
                     "side": side, "stations": [st[0], st[-1]], "section": sec, "deck": deck,
                     "_cells": cells, "_blocks": bs})
    for b in rows:                                        # mirror twins: the reflected cells covering another bank's
        mirrored = {tuple(int(round(2 * plane - v)) if i == ax else v for i, v in enumerate(c)) for c in b["_cells"]}
        best = max((o for o in rows if o is not b and o["bank"] == b["bank"]), default=None,
                   key=lambda o: len(mirrored & o["_cells"]))
        b["twin"] = best["id"] if best is not None and len(mirrored & best["_cells"]) >= TWIN * max(len(b["_cells"]), len(best["_cells"])) else None
        if b["twin"] is None and len(mirrored & b["_cells"]) >= TWIN * len(b["_cells"]):
            b["twin"] = "itself"                          # on the centreline, its own mirror image
    reach = range(-(GAP + 1), GAP + 2)
    offs = [(x, y, z) for x in reach for y in reach for z in reach]
    near = {id(b): {(c[0] + d[0], c[1] + d[1], c[2] + d[2]) for c in b["_cells"] for d in offs} for b in rows}
    for b in rows:
        b["beside"] = [o["id"] for o in rows if o is not b and b["bank"] == o["bank"] == "power" and near[id(b)] & o["_cells"]]
    groups = collections.defaultdict(list)
    for b in rows:
        n = len(b["_blocks"])
        dims = "x".join(str(d) for d in b["dims"] if d > 1)
        where = ("deck %s" % b["deck"]) if b["deck"] else "below the decks"
        why = "%s%s of %d: %s; %s, stations %d to %d%s%s%s%s" % (
            b["arrangement"], " (%s)" % dims if dims and b["arrangement"] != "single" and "row" not in b["arrangement"] else "",
            n, ", ".join("%d %s" % (k, t) for t, k in b["members"].items()), b["side"], b["stations"][0], b["stations"][1],
            ", gaps %s cells" % "/".join(map(str, b["gaps"])) if b["gaps"] and any(b["gaps"]) else "",
            ", %s, %s" % (b["section"], where) if b["section"] else ", " + where,
            ", twin of %s" % b["twin"] if b["twin"] and b["twin"] != "itself" else ", its own mirror image" if b["twin"] else "",
            "; beside %s" % ", ".join(b["beside"]) if b["beside"] else "")
        grp = "thrust banks" if b["bank"] == "thrust" else "power banks"
        groups[grp].append(b["id"])
        pl["zones"].append({"id": b["id"], "kind": b["kind"], "level": "zone", "parent": grp, "type": "bank", "rooms": [],
                            "blocks": [_ref(x) for x in b["_blocks"]], "cells": len(b["_cells"]), "block_count": n,
                            "why": why, "overlaps": [], "deck": b["deck"],
                            "bank": {k: v for k, v in b.items() if not k.startswith("_") and k not in ("id", "kind")}})
        hyps.append(hyp("bank", b["id"], b["arrangement"], ctx.weight("banks.confidence", 0.8), [why]))
    for grp, members in groups.items():
        pl["zones"].append({"id": grp, "kind": grp, "level": "group", "parent": None, "type": "bank", "rooms": [],
                            "blocks": [], "cells": sum(z["cells"] for z in pl["zones"] if z["id"] in members),
                            "why": "every %s" % grp[:-1], "members": members, "overlaps": [], "block_count": 0})
    pl["banks"] = [{k: v for k, v in b.items() if not k.startswith("_")} for b in rows]
    return hyps
