"""Verification: a built blueprint against its source, field by field (lib/verify.py's categories: blocks,
colour, names, settings, automation, state, inventory, grids, caches), with the names exact (the III
branch's replica renamed "OFSV III" to "OFSV IIIa"; a reproduction keeps every name) and no III loadout
rules; then the game's own check (SE Offline check-bp).

  compare(generated, reference) -> {category: (matched, total)}, diffs
  check_bp(path) -> (ok, text)
"""
import collections
import os
import subprocess

from .lib import bpdump, verify as lib_verify
from . import convert

CATEGORIES = ("blocks", "colour", "names", "settings", "automation", "state", "inventory", "grids", "caches")


def compare(generated, reference):
    """The reference's DLC list is the one the game writes from its blocks (engine.export writes it so): a source
    whose own list is missing or stale (a prefab, an old blueprint) is noted, not counted against the build."""
    from . import blockstyle
    keep = lib_verify.rename
    lib_verify.rename = lambda s: s                   # exact names
    gen, ref = bpdump.load(generated), bpdump.load(reference)
    need = blockstyle.blueprint_dlcs(["%s/%s" % (b["type"], b["subtype"]) for g in ref["grids"] for b in g["blocks"]],
                                     ref["meta"]["dlc"])
    notes = []
    if sorted(need) != sorted(ref["meta"]["dlc"]):
        notes.append(("note", "the source lists DLCs %s; its blocks need %s (the build lists those, as the game "
                      "would)" % (ref["meta"]["dlc"] or "none", need or "none")))
        ref["meta"]["dlc"] = need
    try:
        sc = lib_verify.compare(gen, ref, None)
    finally:
        lib_verify.rename = keep
    return {c: sc.cats.get(c, (0, 0)) for c in CATEGORIES}, notes + sc.diffs


def check_bp(path):
    """(clean, summary line, problem lines) from the game's own blueprint check."""
    if not os.path.exists(convert.OFFLINE_BAKER):
        return None, "Space Engineers Offline isn't built (python -m generator doctor)", []
    p = subprocess.run([convert.OFFLINE_BAKER, "check-bp", path], capture_output=True, text=True, timeout=900)
    # the verdict is on stdout; stderr can carry noise (a log file another SE Offline run holds)
    out = p.stdout.strip().splitlines()
    text = out + p.stderr.strip().splitlines()
    problems = sorted(line.strip() for line in text if line.strip().startswith("problem:"))
    lone = loose(path)
    problems = sorted(problems + lone)
    if lone:
        return False, "%d problems (%d blocks joining nothing)" % (len(problems), len(lone)), problems
    return p.returncode == 0, (out[-1] if out else text[-1] if text else ""), problems


def loose(path):
    """Problem lines for single-cell blocks that join nothing: no face of theirs with mount points meets a
    neighbour's face with mount points (blockfaces.coverage; the owner, 2026-11-19: a full armour block beside a
    45-degree slope's sloped face "does not have a valid connection point to the rest of the grid"). Every grid; a
    multi-cell neighbour counts as joined (its faces aren't read per cell)."""
    import numpy as np
    from . import blockfaces
    from .analyze.model import Model
    n6 = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))

    def mounted(b, d):
        loc = tuple(int(v) for v in np.rint(b.R.T @ np.array(d, float)))
        return blockfaces.coverage(b.key).get(loc, 0.0)
    out = []
    m = Model("file:" + path)
    for gi, g in enumerate(m.grids):
        if len(g.blocks) < 2:
            continue
        for b in g.blocks:
            cs = [tuple(int(v) for v in c) for c in b.cells()]
            if len(cs) != 1:
                continue
            c = cs[0]
            if not any((n := tuple(c[i] + d[i] for i in range(3))) in g.occ and mounted(b, d) > 0 and (
                    len(g.occ[n].cells()) > 1 or mounted(g.occ[n], tuple(-x for x in d)) > 0) for d in n6):
                out.append("problem: %s at %s (grid %d) joins nothing: no face with mount points meets another"
                           % (b.subtype, c, gi))
    return out


def summary(cats):
    m = sum(v[0] for v in cats.values())
    n = sum(v[1] for v in cats.values())
    return m, n, 100.0 * m / n if n else 100.0


SMALL_VOID = 4      # an unsealed pocket nobody walks this small is dead space (a big unreached open space stays a room)


def network_check(generated, reference, apart=()):
    """Everything that needs the conveyor network has it (the owner, 2026-11-20: "a conveyor network check that ensures
    everything that needs a route, has a route"): the build's conveyor networks against its source's. A network holding
    machines (analyze.networks' kinds: cargo, production, tools, gas, power, thrust, weapons, connectors, crew, food)
    besides the largest is one the source keeps apart too (the same kinds, matched one for one: a sorter's section,
    an isolated tank), or one the request asks for (apart: a set of kinds a network may hold alone, once each: an
    airlock's own tank and vent, {"gas"}), or its blocks are cut off. (ok, lines, [(subtype, cell, kinds)] cut off)."""
    from .analyze.model import Model
    from .analyze import networks as nets_

    def rows(path):
        m = Model("file:" + path)
        out = []
        for bs in nets_.conveyors(m)["_nets"]:
            kinds = collections.Counter(k for b in bs for k, t in nets_.SECTION_KINDS if t(b))
            out.append((bs, kinds))
        out.sort(key=lambda x: -len(x[0]))
        return out
    src, got = rows(reference), rows(generated)
    apart_ = collections.Counter(frozenset(k.items()) for _, k in src[1:] if k)
    wanted = [set(x) for x in apart]
    cut = []
    for bs, kinds in got[1:]:
        if not kinds:
            continue
        sig = frozenset(kinds.items())
        if apart_[sig] > 0:
            apart_[sig] -= 1
            continue
        asked = next((i for i, ks in enumerate(wanted) if set(kinds) <= set(ks)), None)
        if asked is not None:
            wanted.pop(asked)
            continue
        for b in bs:
            ks = [k for k, t in nets_.SECTION_KINDS if t(b)]
            if ks:
                cut.append((b.subtype, tuple(int(v) for v in b.min), ks))
    lines = ["conveyor networks        %d with machines (source %d)%s" % (
        sum(1 for _, k in got if k), sum(1 for _, k in src if k),
        "" if not cut else "; cut off: " + ", ".join("%s at %s" % (s_, c_) for s_, c_, _ in cut[:8]) + (
            " and %d more" % (len(cut) - 8) if len(cut) > 8 else ""))]
    return not cut, lines, cut


def network_fixes(request):
    """The fixes a cut-off block's warning offers (stages.adjust.fix): the knobs that let more routes through, those
    the request doesn't already set."""
    from .stages.adjust import fix
    out = []
    auto = tuple((request or {}).get("auto") or ())
    if not any(x == "conveyors:allow" for x in auto):
        out.append(fix("Let conveyor routes run over the hull's outside", {"conveyor_outside": "allow"},
                       "--conveyor-outside allow", True))
    nf = ((request or {}).get("stage_fidelity") or {}).get("networks", (request or {}).get("fidelity", 1.0))
    if nf is None or float(nf) > 0.7:
        out.append(fix("Let routes swap hull plating for armoured ducts (the networks stage at the swap tier)",
                       {"stages": {"networks": 0.7}}, "--stage networks=0.7", not out))
    st = (request or {}).get("stretch") or {}
    if st and any((s_ or {}).get("floor", "fill") == "fill" for s_ in [st] + list(st.get("then") or [])):
        out.append(fix("Copy each cut's conveyors into its new section instead of filling its floor",
                       {"stretch_floor": "copy"}, "--stretch AT:CELLS:moulded:floor=copy"))
    return out


def variant_check(generated, reference, grow=False, furnished=0, rooms_added=0, networks=True, walk=True):
    """A variant (built below fidelity 1, or stretched: grow=True lets its room and walk cells grow; furnished: pieces
    placed in rooms, which may take that many walk and room cells) checked against its source where it must not
    change: the rooms (how many,
    the share of their air that's sealed, their cells), the walk (cells reached, in-person blocks usable) and the conveyor networks (how
    many hold machines, and the largest). rooms_added: compartments a grown hull adds (grow.py: one each), each at
    least one room more (rooms within compartments, air.py, may part one: the 2026-10-09 change that broke this check
    for the frigate's airlock, found 2026-11-17).
    (ok, [lines])."""
    from . import analyze

    def facts(path, voids_as=None):
        r = analyze.analyse("file:" + path)
        a, w = r.get("air") or {}, r.get("walk") or {}
        nets = ((r.get("networks") or {}).get("conveyors") or {}).get("networks") or []
        working = [n for n in nets if n.get("contents")]
        rows = a.get("rooms") or []
        leak = {"leaking": sum(1 for x in rows if not x.get("sealed")),
                "sealed cells": sum(x.get("cells", 0) for x in rows if x.get("sealed"))}
        # air nobody can walk into is dead space, not a room (a stretch's void interior: the owner, 2026-11-17), sealed
        # or not (a pocket a replaced machine left that a conveyor duct laid beside lets out: the sealed share still
        # counts its air)
        reach = w.get("rooms_reached") or []
        voids = sum(1 for i, x in enumerate(rows) if i < len(reach) and not reach[i] and x.get("cells", 0) <= SMALL_VOID
                    or x.get("sealed") and i < len(reach) and not reach[i])
        if voids_as is not None:                           # (the walk not held here: the source's dead space)
            voids = voids_as
        return {"_voids": voids, "_leak": leak, "rooms": len(a.get("rooms") or []) - voids,
                "compartments": a.get("compartments", len(a.get("rooms") or [])) - voids, "sealed share": a.get("sealed_share"), "room cells": a.get("room_cells"),
                "walk cells": w.get("reached_cells"), "usable in person": w.get("usable"),
                "networks with machines": len(working), "largest network": max((n["blocks"] for n in working), default=0)}
    want = facts(reference)
    got = facts(generated, voids_as=None if walk else want["_voids"])
    got.pop("_voids")
    want.pop("_voids")
    gl, wl = got.pop("_leak"), want.pop("_leak")
    lines, ok = [], True
    for k, v in want.items():
        if not walk and k in ("walk cells", "usable in person"):
            lines.append("    %-24s %s   (source %s; not held here)" % (k, got.get(k), v))
            continue
        if not networks and k in ("networks with machines", "largest network"):
            continue                                       # parted on purpose: the build rejoins them (a filled floor)
        g = got.get(k)
        if g is None and v is None:
            same = True                                    # not measured on either (a design without a walk)
        elif k == "compartments" and rooms_added:          # a grown compartment is one air volume more
            same = g is not None and v is not None and g == v + rooms_added
        elif k == "rooms" and rooms_added:                 # (rooms within it: a vent or controllers may part it)
            same = g is not None and v is not None and g >= v + rooms_added
        elif k == "largest network":
            same = g is not None and v is not None and g >= v * 0.9
        elif k == "usable in person":
            same = g is not None and v is not None and g >= v          # more usable is fine; fewer never
        elif grow and k == "sealed share":
            # more sealed is fine; leaking never. A grown hull may also grow a room that was open already (the III's
            # aft room, widened): its share drops with nothing new leaking, so no more rooms leak than before and the
            # sealed air didn't shrink passes too
            same = g is not None and v is not None and (g >= v - 0.03 or (
                gl["leaking"] <= wl["leaking"] and gl["sealed cells"] >= wl["sealed cells"]))
        elif furnished and k == "networks with machines":
            # a furnished piece with ports that found no route stands alone (worked by hand): no more networks than that
            same = g is not None and v is not None and v <= g <= v + furnished
        elif furnished and k in ("walk cells", "room cells"):
            same = g is not None and v is not None and g >= v - furnished  # furniture takes its own floor
        elif furnished and k == "sealed share":
            same = g is not None and v is not None and abs(g - v) <= 0.01
        elif grow and k in ("room cells", "walk cells", "usable in person"):
            same = g is not None and v is not None and g >= v          # a stretch grows them, never shrinks them
        elif grow and k == "sealed share":
            same = g is not None and v is not None and g >= v - 0.03     # more sealed is fine; leaking never
        else:
            same = g == v
        if not same:
            ok = False
        lines.append("%-24s %s%s" % (k, g, "" if same else "   (source %s)" % v))
    return ok, lines
