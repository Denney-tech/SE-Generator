"""Upgrade modules on production machines (the owner, 2026-11-18): every upgrade port a module fits, from a mix that's
a knob, not a rule ("the numbers are a spec for the OFSV series, but the implementation must be an abstract function
of the generator so that the numbers can be tuned on a whim ... aside from ensuring upgrade ports align").

Upgrade ports are the game's model dummies `detector_upgrade_*` (analyze.model.Block.upgrade_ports: a cell and the
face it's on). A module (1 x 1 x 2, two ports of its own) fits where each of its ports faces one of a machine's
across the face they share: the module's port cell is the machine's port cell plus the port's direction, the
directions opposite. A module is only placed with all its ports aligned.

The knob: auto entries "upgrades:FAMILY=MOD[:SHARE]+MOD[:SHARE]..." (FAMILY: refineries, assemblers or all; MOD:
productivity, effectiveness or energy; SHARE a weight, 1 by default): each machine's module places are filled in turn
from the mix, the kinds dealt out by their shares. No entry, no modules.
"""
import collections

import numpy as np

from .. import blueprint

MODULES = {"productivity": "UpgradeModule/LargeProductivityModule",
           "effectiveness": "UpgradeModule/LargeEffectivenessModule",
           "energy": "UpgradeModule/LargeEnergyModule"}
FAMILIES = {"refineries": lambda key: key.startswith("Refinery/"),
            "assemblers": lambda key: key.startswith("Assembler/") and "Food" not in key,
            "all": lambda key: key.startswith(("Refinery/", "Assembler/"))}


def knob(auto=()):
    """{family: [(module kind, share) ...]} from the request's entries; later entries win for a family."""
    out = {}
    for x in auto or ():
        if not x.startswith("upgrades:") or "=" not in x:
            continue
        fam, _, mix = x[len("upgrades:"):].partition("=")
        parts = []
        for p in mix.split("+"):
            kind, _, share = p.partition(":")
            if kind in MODULES:
                parts.append((kind, max(1, int(share or 1))))
        if fam in FAMILIES and parts:
            out[fam] = parts
    return out


def arg(values):
    """--upgrades FAMILY=MOD[:SHARE]+... (several) -> auto entries; SystemExit on a bad one."""
    out = []
    for v in values or ():
        fam, _, mix = v.partition("=")
        kinds = [p.partition(":")[0] for p in mix.split("+") if p]
        if fam not in FAMILIES or not kinds or any(k not in MODULES for k in kinds):
            raise SystemExit("--upgrades takes FAMILY=MOD[:SHARE]+..., FAMILY one of %s, MOD one of %s (got %r)" % (
                ", ".join(FAMILIES), ", ".join(MODULES), v))
        out.append("upgrades:" + v)
    return tuple(out)


def _deal(mix):
    """The kinds in turn by their shares: effectiveness:1+productivity:1 -> e, p, e, p ..."""
    left = {k: s for k, s in mix}
    total = sum(left.values())
    taken = collections.Counter()
    while True:
        k = max(left, key=lambda kk: (left[kk] / total - taken[kk] / max(1, sum(taken.values())), -list(left).index(kk)))
        taken[k] += 1
        yield k


def _ports_of(key, fwd, up, mn):
    """A block's upgrade ports at a pose: [(cell, direction)] in grid axes."""
    from ..analyze.model import Block, defs
    d = defs().get(key)
    if not d:
        return []
    b = Block.__new__(Block)
    b.d, b.R = d, blueprint.block_basis(fwd, up)
    b.size = np.array(d["size"], int)
    b.ext = np.rint(np.abs(b.R) @ b.size).astype(int)
    b.min = np.array(mn, int)
    b.centre = b.min + (b.ext - 1) / 2.0
    return b.upgrade_ports()


def fit(site, auto, changes):
    """Modules on the main grid's machines from the knob: every port pair a module fits, aligned. A list of notes."""
    from ..lib import armorfit
    from . import furnish
    mixes = knob(auto)
    if not mixes:
        return []
    walk = set(site.walk or ())
    placed = collections.Counter()
    machines = [a for a in site.anchors if a["grid"] == site.gi and any(FAMILIES[f](a["key"]) for f in mixes)]
    poses = [(f, u) for f, u, _ in armorfit.orientations()]
    free_ports = 0
    for a in machines:
        fam = next(f for f in ("refineries", "assemblers", "all") if f in mixes and FAMILIES[f](a["key"]))
        deal = _deal(mixes[fam])
        ports = {(tuple(int(v) for v in c), tuple(int(v) for v in d)) for c, d in _ports_of(a["key"], a["fwd"], a["up"], a["min"])}
        # the cells in front of the ports: where a module's own ports must stand, facing back
        want = {(tuple(c[i] + d[i] for i in range(3)), tuple(-v for v in d)) for c, d in ports}
        used = set()
        for kind in deal:
            if len(used) >= len(want):
                break
            key = MODULES[kind]
            best = None
            for front, back in sorted(want - used):
                for f, u in poses:
                    mp = _ports_of(key, f, u, (0, 0, 0))
                    for mc, md in mp:
                        if tuple(int(v) for v in md) != back:
                            continue
                        mn = tuple(front[i] - int(mc[i]) for i in range(3))
                        mine = [(tuple(int(c[i]) + mn[i] for i in range(3)), tuple(int(v) for v in d)) for c, d in mp]
                        if not all(p in want and p not in used for p in mine):
                            continue                      # every port of the module aligned with a free one
                        cells = furnish.cells_of({"key": key, "min": list(mn), "fwd": f, "up": u})
                        if any(c in site.occ or c in site.others or c in walk for c in cells):
                            continue
                        best = (key, mn, f, u, mine, cells)
                        break
                    if best:
                        break
                if best:
                    break
            if best is None:
                break
            key, mn, f, u, mine, cells = best
            m = furnish._place(furnish._template(site, key, a), key, mn, f, u, site, fresh_id=True)
            m["order"] = 2_700_000 + len(changes)
            site.add(m, changes)
            used |= set(mine)
            placed[kind] += 1
        free_ports += len(want) - len(used)
    if not placed and not machines:
        return ["upgrade modules: no refinery or assembler on the main grid for the mix (%s)" % ", ".join(mixes)]
    return ["upgrade modules: %s on %d machine%s (%d upgrade port%s left free: blocked, or no module fits them aligned)"
            % (", ".join("%d %s" % (n, k) for k, n in placed.most_common()) or "none", len(machines),
               "" if len(machines) == 1 else "s", free_ports, "" if free_ports == 1 else "s")]
