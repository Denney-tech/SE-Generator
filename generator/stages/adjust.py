"""Target adjustment: bend the anchors, as little as the fidelity allows, until the build meets its targets
(plan, "Targets and flexibility").

  adjust(design, placed, ctx, spec, symmetric=True, auto=()) -> changes   (raises TargetsUnmet)

Each changed target is met by the least flexible action its owning stage's fidelity allows, on the ladder:
keep (add or remove only) >= 0.95, swap >= 0.7, shift >= 0.5, re-place >= 0.3, style only below. Built so
far, at the keep tier:

  thrust    accel.<dir> / thrust.<dir>: more of the thrusters that already push that way (the most common
            subtype of the most common type among them), each outside the hull and clear of other grids,
            mounted by its back face on the design's own blocks (mounting on an addition would be growing the
            hull: the owner's call), out of every thruster's flame path and with its own clear for FLAME cells,
            placed where it clusters with its siblings and sticks out least; mirrored pairs across the design's
            mirror plane when symmetry is on. Blocks come in whole steps: it stops at the count closest to the
            target. A copy takes a sibling's settings and joins its groups, so the controls that work the group
            work it. Hydrogen thrusters need a conveyor connection: routing added blocks isn't built yet, so a
            hydrogen-only direction pauses (auto option: 'ion' adds ion thrusters there instead). Lowering
            thrust isn't built yet.
Anything else pauses: the report says what's unmet and why, what the user can adjust, and which automatic
adjustments (`auto`) apply: 'most' (take the most that fits), 'asymmetric' (allow unpaired additions),
'ion' (ion thrusters where hydrogen would need routing).
"""
import collections
import random
import xml.etree.ElementTree as ET

import numpy as np

from .. import blueprint
from ..analyze.model import defs
from ..analyze.shell import ship_axes, ship_dir
from ..lib import armorfit, symmetry
from . import systems
from .skin import _volume, cells_of

TOLERANCE = 0.02                   # a target counts as met within 2 %
TIERS = [(0.95, "keep"), (0.7, "swap"), (0.5, "shift"), (0.3, "re-place"), (0.0, "style only")]
FLAME = 3                          # cells ahead of a thruster's flame face that must be clear
OWNER = {"accel": "placement", "thrust": "placement", "cargo": "placement", "power": "placement",
         "storage": "placement", "h2": "placement", "o2": "placement", "turrets": "placement",
         "weapons": "placement", "drills": "modules", "welders": "modules", "grinders": "modules",
         "refineries": "placement", "assemblers": "placement", "crew": "placement"}


class TargetsUnmet(Exception):
    def __init__(self, report):
        super().__init__("\n".join(report["lines"]))
        self.report = report


def tier(f):
    return next(name for lim, name in TIERS if f >= lim)


def _new_eid(rng, used):
    while True:
        e = str(rng.randrange(72057594037927936, 144115188075855872))
        if e not in used:
            used.add(e)
            return e


class Site:
    """The main grid as placed so far: occupancy, the hull volume, the mirror plane, groups."""

    def __init__(self, design, placed, ctx):
        self.design = design
        self.gi = next(g["index"] for g in design["grids"] if g["role"] == "main")
        self.anchors = [a for blocks in placed.values() for a in blocks]
        self.occ = {}
        for a in self.anchors:
            if a["grid"] == self.gi:
                for c in cells_of(a):
                    self.occ[c] = a
        self.volume, self.lo = _volume(self.gi, ctx, [])
        # other grids' blocks (rigs on joints, docked craft) in the main grid's cells: nothing may be placed in
        # them or fire a flame through them
        poses = {g["index"]: _pose(g["xml"]) for g in design["grids"]}
        R0, p0, s0 = poses[self.gi]
        self.others = set()
        for a in self.anchors:
            if a["grid"] == self.gi:
                continue
            R, p, s = poses[a["grid"]]
            for c in cells_of(a):
                w = R @ (np.array(c, float) * s) + p
                m = R0.T @ (w - p0) / s0
                self.others.add(tuple(int(v) for v in np.rint(m)))
        fr = design["plan"]["frame"]
        self.f, self.u, self.r = ship_axes(fr)
        self.axis = "xyz".index(fr["left_right_axis"])
        self.plane = float(fr["left_right_symmetry"]["plane"])
        # every thruster's flame path: nothing may be placed in it (FLAME cells ahead of its flame face)
        self.flame = set()
        for a in self.anchors:
            if a["grid"] == self.gi and a["key"].startswith("Thrust/"):
                self.flame |= flame_cells(a)
        self.original = set(self.occ)                                # the design's own cells: what may be mounted on
        self.used_eids = set()
        for a in self.anchors:
            e = ET.fromstring(a["xml"]).findtext("EntityId")
            if e:
                self.used_eids.add(e)
        self.header = ctx.setdefault("grid_xml", {}).get(self.gi) or design["grids"][self.gi]["xml"]

    def inside(self, c):
        v = np.array(c) - self.lo
        return all(0 <= v[k] < self.volume.shape[k] for k in range(3)) and bool(self.volume[tuple(v)])

    def free(self, c):
        return c not in self.occ and c not in self.others and not self.inside(c)

    def mirror_cell(self, c):
        m = list(c)
        m[self.axis] = int(round(2 * self.plane - c[self.axis]))
        return tuple(m)

    def ship(self, v):
        return ship_dir(np.array(v), self.f, self.u, self.r)

    def groups_of(self, cell):
        root = ET.fromstring(self.header)
        out = []
        for g in root.iter("MyObjectBuilder_BlockGroup"):
            cells = [tuple(int(v.findtext(k) or 0) for k in "XYZ") for v in g.iter("Vector3I")]
            if tuple(cell) in cells:
                out.append(g.findtext("Name"))
        return out

    def edit_groups(self, add=(), remove=()):
        """add: [(group names, cell)], remove: [cell]: the grid's block groups updated."""
        root = ET.fromstring(self.header)
        for g in root.iter("MyObjectBuilder_BlockGroup"):
            name = g.findtext("Name")
            blocks = g.find("Blocks")
            if blocks is None:
                continue
            for v in list(blocks):
                if tuple(int(v.findtext(k) or 0) for k in "XYZ") in {tuple(c) for c in remove}:
                    blocks.remove(v)
            for names, cell in add:
                if name in names:
                    v = ET.SubElement(blocks, "Vector3I")
                    for k, x in zip("XYZ", cell):
                        ET.SubElement(v, k).text = str(int(x))
        self.header = ET.tostring(root, encoding="unicode")


def _pose(grid_xml):
    """(R, position, cell size) of a grid from its saved fields: axes in world, metres."""
    g = ET.fromstring(grid_xml)
    po = g.find("PositionAndOrientation")

    def vec(tag, default):
        e = po.find(tag) if po is not None else None
        return np.array([float(e.get(k, 0)) for k in "xyz"]) if e is not None else np.array(default, float)
    pos = vec("Position", (0, 0, 0))
    fwd = vec("Forward", (0, 0, -1))
    up = vec("Up", (0, 1, 0))
    fwd, up = fwd / np.linalg.norm(fwd), up / np.linalg.norm(up)
    R = np.column_stack([np.cross(fwd, up), up, -fwd])
    return R, pos, 0.5 if (g.findtext("GridSizeEnum") or "Large") == "Small" else 2.5


def _block_xml(template, sub, mn, fwd, up, eid):
    e = ET.fromstring(template["xml"])
    e.find("SubtypeName").text = sub
    m = e.find("Min")
    m.set("x", str(mn[0]))
    m.set("y", str(mn[1]))
    m.set("z", str(mn[2]))
    o = e.find("BlockOrientation")
    o.set("Forward", fwd)
    o.set("Up", up)
    if e.find("EntityId") is not None:
        e.find("EntityId").text = eid
    return ET.tostring(e, encoding="unicode")


def _thruster_cells(key, mn, fwd, up):
    return cells_of({"key": key, "min": list(mn), "fwd": fwd, "up": up})


def flame_cells(a):
    """The cells ahead of a thruster's flame face (FLAME deep), in its grid."""
    cells = cells_of(a)
    R = blueprint.block_basis(a["fwd"], a["up"])
    front = tuple(int(x) for x in np.rint(R @ np.array(armorfit.DIRS["Forward"], float)))
    cs = set(cells)
    out = set()
    for c in cells:
        for k in range(1, FLAME + 1):
            n = (c[0] + front[0] * k, c[1] + front[1] * k, c[2] + front[2] * k)
            if n not in cs:
                out.add(n)
    return out


def _fits(site, key, mn, fwd, up):
    """The thruster's cells if it fits at the keep tier: free cells outside the hull and out of every flame,
    mounted by its back face on the design's own blocks (not on another addition: that would be growing the
    hull), its own flame path clear."""
    cells = _thruster_cells(key, mn, fwd, up)
    if not all(site.free(c) and c not in site.flame for c in cells):
        return None
    R = blueprint.block_basis(fwd, up)
    front = tuple(int(x) for x in np.rint(R @ np.array(armorfit.DIRS["Forward"], float)))
    back = tuple(-x for x in front)
    cs = set(cells)
    mount = any((c[0] + back[0], c[1] + back[1], c[2] + back[2]) in site.original for c in cells
                if (c[0] + back[0], c[1] + back[1], c[2] + back[2]) not in cs)
    if not mount:
        return None
    for c in cells:
        for k in range(1, FLAME + 1):
            n = (c[0] + front[0] * k, c[1] + front[1] * k, c[2] + front[2] * k)
            if n in cs:
                continue
            if n in site.occ or n in site.others or site.inside(n):
                return None
    return cells


def _add_thrust(site, dname, wanted_force, now_force, symmetric, auto, rng, changes):
    siblings = [a for a in site.anchors if a["grid"] == site.gi and a["key"].startswith("Thrust/")
                and site.ship(-np.array(armorfit.DIRS[a["fwd"]])) == dname]
    if not siblings:
        return "no thrusters push %s to copy (placing a new kind of thruster is the systems stage's choice below fidelity 0.5)" % dname
    by_type = collections.Counter()
    for a in siblings:
        by_type[(defs().get(a["key"]) or {}).get("stats", {}).get("ThrusterType", "Ion")] += 1
    kind = by_type.most_common(1)[0][0]
    if kind == "Hydrogen":
        others = [a for a in siblings if (defs().get(a["key"]) or {}).get("stats", {}).get("ThrusterType") != "Hydrogen"]
        if others and "ion" in auto:
            siblings, kind = others, "other"
        elif "ion" in auto:
            return "no non-hydrogen thrusters push %s to copy" % dname
        else:
            return ("the thrusters pushing %s are hydrogen: an added one needs a conveyor connection, and routing "
                    "added blocks isn't built yet" % dname)
    else:
        siblings = [a for a in siblings if (defs().get(a["key"]) or {}).get("stats", {}).get("ThrusterType", "Ion") == kind]
    template = collections.Counter(a["key"] for a in siblings).most_common(1)[0][0]
    tmpl = next(a for a in siblings if a["key"] == template)
    force = float(defs()[template]["stats"]["ForceMagnitude"])
    mass_each = float(defs()[template].get("mass") or 0)
    fwd = tmpl["fwd"]
    up = tmpl["up"]
    sib_cells = np.array([c for a in siblings for c in cells_of(a)], float)
    occ_pts = np.array(list(site.occ), float)
    lo, hi = occ_pts.min(0), occ_pts.max(0)
    added = 0
    total_mass = site.mass
    want = wanted_force / max(site.mass, 1)                          # the wanted acceleration, on the growing mass
    goal = want * (1 - TOLERANCE)
    step = 1 if not symmetric else 2                                 # blocks per addition (a mirrored pair)
    while now_force / max(total_mass, 1) < goal:
        # blocks come in whole steps: stop when the next one would land farther from the target than now
        after = (now_force + step * force) / (total_mass + step * mass_each)
        if abs(after - want) >= abs(now_force / total_mass - want):
            site.granular = True
            break
        # candidate minimum cells: every free cell beside the hull
        best = None
        shell = set()
        for c in site.occ:
            for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
                n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                if n not in site.occ and not site.inside(n):
                    shell.add(n)
        for mn in shell:
            cells = _fits(site, template, mn, fwd, up)
            if cells is None:
                continue
            pair = None
            if symmetric:
                mk, mf, mu, _ = symmetry.mirror_orientation(template, fwd, up, "XYZ"[site.axis])
                mcells = sorted(site.mirror_cell(c) for c in cells)
                if set(mcells) == set(cells):
                    pair = ()                                             # on the mirror plane: one block
                else:
                    mmin = tuple(int(v) for v in np.array(mcells).min(0))
                    mc = _fits(site, mk, mmin, mf, mu)
                    if mc is None or set(mc) & set(cells):
                        continue
                    pair = (mk, mmin, mf, mu)
            p = np.array(cells, float)
            dist = np.min(np.linalg.norm(sib_cells[:, None, :] - p[None, :, :], axis=2)) if len(sib_cells) else 0
            stick = np.maximum(p.max(0) - hi, 0).sum() + np.maximum(lo - p.min(0), 0).sum()
            score = dist + 2.0 * stick
            if best is None or score < best[0]:
                best = (score, mn, cells, pair)
        if best is None:
            break
        _, mn, cells, pair = best
        todo = [(template, mn, fwd, up)] + ([pair] if pair else [])
        for key, bmn, bf, bu in todo:
            eid = _new_eid(rng, site.used_eids)
            a = {"grid": site.gi, "order": 2_000_000 + len(changes), "stage": "placement", "key": key,
                 "min": list(bmn), "fwd": bf, "up": bu, "xml": _block_xml(tmpl, key.split("/", 1)[1], bmn, bf, bu, eid)}
            for c in cells_of(a):
                site.occ[c] = a
            site.flame |= flame_cells(a)
            site.anchors.append(a)
            site.edit_groups(add=[(site.groups_of(cells_of(tmpl)[0]), tuple(bmn))])
            changes.append(("add", a))
            now_force += force
            total_mass += mass_each
            added += 1
    if now_force / total_mass >= goal or getattr(site, "granular", False):
        return None
    return "no more room outside the hull for %s%s thrusters after adding %d: %.2f of %.2f m/s²" % (
        "mirrored " if symmetric else "", template.split("/")[1], added, now_force / total_mass, goal / (1 - TOLERANCE))


def adjust(design, placed, ctx, spec, symmetric=True, auto=(), fidelity_of=lambda stage: 1.0):
    if not spec:
        return []
    now = systems.measure(design, [a for blocks in placed.values() for a in blocks])
    want = systems.targets(design, spec)
    rng = random.Random(ctx.get("seed", 1))
    site = Site(design, placed, ctx)
    site.mass = now["mass"]
    changes, unmet = [], []
    for target, (src, wanted) in want.items():
        fam = target.split(".")[0]
        stage = OWNER.get(fam, "placement")
        t = tier(fidelity_of(stage))
        have = now.get(target, 0)
        if abs(have - wanted) <= max(TOLERANCE * abs(wanted), 1e-9):
            continue
        if fam in ("accel", "thrust") and t in ("keep", "swap", "shift", "re-place"):
            dname = target.split(".")[1]
            force_now = now["thrust." + dname]
            wanted_force = wanted * now["mass"] if fam == "accel" else wanted
            if wanted_force > force_now:
                why = _add_thrust(site, dname, wanted_force, force_now, symmetric and "asymmetric" not in auto,
                                  auto, rng, changes)
            else:
                why = "removing thrusters to lower a target isn't built yet"
            if why:
                unmet.append((target, src, wanted, why, stage, t))
            continue
        unmet.append((target, src, wanted, "adjusting %s at the %s tier isn't built yet" % (target, t), stage, t))
    if unmet:
        lines = ["targets not met:"]
        opts = set()
        for target, src, wanted, why, stage, t in unmet:
            lines.append("  %s: source %.2f, wanted %.2f: %s (%s stage, %s tier)" % (target, src, wanted, why, stage, t))
            if "hydrogen" in why:
                opts.add("ion")
            if "room" in why:
                opts.update(["most", "asymmetric"] if symmetric else ["most"])
                lines.append("    (at the keep tier additions mount on the design's own blocks; growing the hull to make "
                             "room, or a lower placement fidelity to swap in bigger thrusters, is yours to allow)")
        lines.append("you can: lower a target; lower the owning stage's fidelity (a later tier may swap or move "
                     "blocks, as those tiers are built)" + ("; or apply an automatic adjustment:" if opts else "."))
        for o in sorted(opts):
            lines.append("  --auto %s   %s" % (o, {"ion": "add ion thrusters where hydrogen would need routing",
                                                  "most": "take the most that fits and report the shortfall",
                                                  "asymmetric": "allow unpaired additions"}[o]))
        report = {"lines": lines, "unmet": unmet, "options": sorted(opts), "changes": len(changes)}
        if "most" not in auto:
            raise TargetsUnmet(report)
        ctx.setdefault("notes", []).extend(lines)
    placed.setdefault("placement", [])
    for kind, a in changes:
        if kind == "add":
            placed["placement"].append(a)
    ctx.setdefault("grid_xml", {})[site.gi] = site.header
    after = systems.measure(design, [a for blocks in placed.values() for a in blocks])
    for target, (src, wanted) in want.items():
        ctx.setdefault("notes", []).append("target %s: source %.2f, wanted %.2f, built %.2f" % (
            target, src, wanted, after.get(target, 0)))
    return changes
