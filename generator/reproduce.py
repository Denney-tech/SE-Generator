"""Reproduction and target builds (plan, phase 2): a source's design extracted (once), built, and checked.

  python -m generator reproduce <source> [--fidelity F] [--stage S=F] [--target T=SPEC] [--no-symmetry] [--auto OPT]
      (--auto layout:sort moves rooms standing against the layout before the build: autosort.py; --auto
       layout:KIND=DECK or layout:KIND=any widens a layout rule)
                                        [--dlcs all|none|owned|ID,..] [--style S] [--style-family FAMILY=S]
  build(src, ...) -> result dict            the same, for the viewer (/api/build)

A build writes build/designs/<name>/<tag>/bp.sbc (tag: the fidelity, and a hash of the targets, stage
fidelities and block preferences when there are any). blocks: the block style and DLC preferences
(blockstyle.Prefs: {dlcs, style, families}). Without targets it's verified field by field against the source (verify.py);
with targets, meeting them changes the build, so the result lists each target's source, wanted and built value
instead. The game's check-bp runs when asked (problems the source has too are the source's own).
Result: {status: built | paused | cant, name, bp, log [(stage, text)], targets [{target, source, wanted, built}],
verify {category: [matched, total]}, check {ok, text}, report (paused: lines, options)}.
"""
import collections
import hashlib
import json
import re
import os
import shutil
import sys
import time

import numpy as np

from . import blockstyle, blueprint, design as design_mod, engine, verify
from .stages import systems


def tag_of(fidelity, stage_fidelity, targets, symmetric, auto, blocks=None, placement=None, seed=1):
    from .stages import exposure
    tag = "fidelity-%.2f" % fidelity + ("-seed%d" % seed if seed != 1 else "")
    prefs = blockstyle.Prefs(blocks).spec()          # (the design's class and grids don't change the spec)
    rules = exposure.Rules(placement).spec()
    if targets or stage_fidelity or not symmetric or auto or prefs or rules:
        key = (sorted((targets or {}).items()), sorted((stage_fidelity or {}).items()), symmetric, sorted(auto or ()))
        if prefs:
            key += (json.dumps(prefs, sort_keys=True),)
        if rules:
            key += ("rules", json.dumps(rules, sort_keys=True))
        tag += "-" + hashlib.sha1(repr(key).encode()).hexdigest()[:8]
    return tag


def from_request(b, check=None):
    """A viewer build request (the Build panel's, as the server gets it or Export settings saves it) as build()'s
    keyword arguments: one mapping for the server and the CLI's replay."""
    return dict(src=b.get("src", ""), fidelity=float(b.get("fidelity", 1.0)), seed=int(b.get("seed", 1)),
                stage_fidelity={k: float(v) for k, v in (b.get("stages") or {}).items()} or None,
                targets=b.get("targets") or None, symmetric=bool(b.get("symmetric", True)),
                auto=tuple(b.get("auto") or ()), check=bool(b.get("check")) if check is None else check,
                blocks=b.get("blocks") or None, placement=b.get("placement") or None,
                stretch=b.get("stretch") or None, grow=b.get("grow") or None,
                compare=not b.get("live"))                 # a live step: checked on Validate, not at each step


def _carry_sidecars(src, dest):
    """A build's source's zones carried beside the built blueprint (grow.json: grown compartments and a stretch's zoned
    section; stretch.json's filler, its lines rejoined by now), so a build from this one (a live step, a generation
    chain) still knows them."""
    import json
    try:
        d = os.path.dirname(blueprint.file_of(blueprint.find(src)))
    except (OSError, ValueError, StopIteration):
        return
    if os.path.abspath(d) == os.path.abspath(dest):
        return
    # where this build came from (corrections.parent_of: the owner's corrections to that design apply to it too)
    json.dump({"from": src}, open(os.path.join(dest, "source.json"), "w", encoding="utf-8"), indent=1)
    g = os.path.join(d, "grow.json")
    if os.path.exists(g):
        shutil.copyfile(g, os.path.join(dest, "grow.json"))
    from . import edit                                     # zones painted on the parent (build mode): kept by a build
    zones = edit.zones_of(os.path.join(d, "bp.sbc"))       # from it, as a chain keeps its steps (the owner, 2026-11-15)
    if zones:
        json.dump({"zones": zones, "from": src}, open(os.path.join(dest, "zones.json"), "w", encoding="utf-8"), indent=1)
    manual = edit.manual_of(os.path.join(d, "bp.sbc"))     # and its hand-placed blocks, the same way
    if manual:
        json.dump({"manual": manual, "from": src}, open(os.path.join(dest, "manual.json"), "w", encoding="utf-8"), indent=1)
    s = os.path.join(d, "stretch.json")
    if os.path.exists(s):
        try:
            info = json.load(open(s, encoding="utf-8"))
        except ValueError:
            return
        json.dump({"fill": info.get("fill") or [], "rejoin": []}, open(os.path.join(dest, "stretch.json"), "w",
                                                                         encoding="utf-8"), indent=1)


def with_bay(stretch, bay):
    """--bay N joins the stretch request: {.., "bay": N} (a stretch of its own when there's no --stretch)."""
    if not bay:
        return stretch
    return dict(stretch or {"at": "auto", "by": 0, "moulded": True, "fit": 0}, bay=int(bay))


def with_decks(stretch, decks):
    """--decks N joins the stretch request: {.., "decks": N} (a stretch of its own when there's no --stretch)."""
    if not decks:
        return stretch
    return dict(stretch or {"at": "auto", "by": 0, "moulded": True, "fit": 0}, decks=int(decks))


def sun_zone_arg(items):
    out = []
    for x in items or ():
        k, _, v = x.strip().partition("=")
        try:
            float(v)
        except ValueError:
            raise SystemExit("--sun-zone takes NAME=WEIGHT (a zone's name, e.g. top-left, or all; WEIGHT 0 none, 1 its "
                             "share, 2 twice) (got %r)" % x)
        out.append("sunzone:%s=%s" % (k, v))
    return tuple(out)


def sun_wings_arg(n, ends=None, surfaces=(), places=(), points=(), edges=()):
    """--sun-wings N, --sun-wing-ends MODE, --sun-surfaces KIND=SURFACES, --sun-place KIND=PLACES ... -> auto
    entries."""
    out = ["sunwings:%d" % int(n)] if n else []
    if ends:
        if ends not in ("square", "angled", "stepped"):
            raise SystemExit("--sun-wing-ends takes square, angled or stepped (got %r)" % ends)
        out.append("sunends:" + ends)
    for x in surfaces or ():
        k, _, v = x.strip().lower().partition("=")
        parts = v.split("+")
        if k not in ("solar", "algae", "oxygen", "all") or not v or any(p not in ("top", "bottom", "sides", "ends")
                                                                          for p in parts):
            raise SystemExit("--sun-surfaces takes KIND=SURFACE[+SURFACE], KIND solar, algae, oxygen or all, SURFACE "
                             "top, bottom, sides or ends (got %r)" % x)
        out.append("sunsurf:%s=%s" % (k, v))
    for x in places or ():
        k, _, v = x.strip().lower().partition("=")
        parts = v.split("+")
        if k not in ("solar", "algae", "oxygen", "all") or not v or any(p.replace("not-", "", 1) not in SUN_PLACES
                                                                          for p in parts):
            raise SystemExit("--sun-place takes KIND=PLACE[+PLACE], KIND solar, algae, oxygen or all, PLACE %s (not-PLACE "
                             "never there), first preferred (got %r)" % (", ".join(SUN_PLACES), x))
        out.append("sunplace:%s=%s" % (k, v))
    for x in points or ():
        k, _, v = x.strip().lower().partition("=")
        if k not in ("solar", "algae", "oxygen", "all") or v not in ("out", "along"):
            raise SystemExit("--sun-point takes KIND=out|along, KIND solar, algae, oxygen or all (got %r)" % x)
        out.append("sunpoint:%s=%s" % (k, v))
    for x in edges or ():
        k, _, v = x.strip().lower().partition("=")
        if k not in ("solar", "algae", "oxygen", "all") or v not in ("take", "keep"):
            raise SystemExit("--sun-edges takes KIND=take|keep, KIND solar, algae, oxygen or all (got %r)" % x)
        out.append("sunedges:%s=%s" % (k, v))
    return tuple(out)


SUN_PLACES = ("neck", "flanges", "top", "bottom", "sides", "ends")   # (stages/furnish.PLACES)


def airlock_grow(grow, auto):
    """An airlock asked with a tank of its own (airlock:isolated in auto): its compartment takes the shape the tank
    needs (grow.make: tank). airlock-automation:<none|cycle|interlock> in auto: how it's automated (stages/airlock.py)."""
    mode = next((x.split(":", 1)[1] for x in (auto or ()) if x.startswith("airlock-automation:")), None)
    for g in (grow if isinstance(grow, list) else [grow] if grow else []):
        if g.get("zone") == "airlock":
            if "airlock:isolated" in (auto or ()):
                g.setdefault("tank", True)
            if mode:
                g.setdefault("automation", mode)
    return grow


def airlock_arg(tank, automation=None):
    """--airlock-tank, --airlock-automation -> auto entries: an added airlock's vent takes a tank of its own
    (furnish._own_tank); how the airlock is automated (stages/airlock.py)."""
    return (("airlock:isolated",) if tank else ()) + (("airlock-automation:" + automation,) if automation else ())


def symmetry_arg(items):
    """--symmetry GROUP=mirror|none ... -> auto entries "sym:GROUP=mode" (adjust.symmetry_for)."""
    from .stages.adjust import SYM_GROUPS
    out = []
    for x in items or ():
        g, _, m = x.strip().lower().partition("=")
        if g not in SYM_GROUPS or m not in ("mirror", "none"):
            raise SystemExit("--symmetry takes GROUP=mirror|none, GROUP one of %s (got %r)" % (", ".join(SYM_GROUPS), x))
        out.append("sym:%s=%s" % (g, m))
    return tuple(out)


def mirror_arg(items):
    """--mirror AXIS=on|off[@PLANE] ... -> auto entries "mirror:AXIS=MODE[@PLANE]" (adjust.mirror_knobs): this build's
    mirroring over the design's saved settings (build mode's Mirror panel, corrections "mirror")."""
    out = []
    for x in items or ():
        ax, _, rest = x.strip().lower().partition("=")
        mode, _, at = rest.partition("@")
        ok = ax in ("x", "y", "z") and mode in ("on", "off")
        if ok and at:
            try:
                ok = float(at) * 2 == int(float(at) * 2)
            except ValueError:
                ok = False
        if not ok:
            raise SystemExit("--mirror takes AXIS=on|off[@PLANE], AXIS x, y or z of the main grid, PLANE a cell "
                             "coordinate (a whole or half cell), e.g. x=off or x=on@4.5 (got %r)" % x)
        out.append("mirror:%s=%s%s" % (ax, mode, ("@" + at) if at else ""))
    return tuple(out)


def complement_cabins(auto=(), existing=0):
    """The private cabins the complement asks for, as zones by rank (berthing.cabin_zones: a captain's cabin, officers'
    cabins, crew cabins in the cabins tier) beyond the cabins the design has (existing: they serve the captain first),
    and a guest cabin for each luxury passenger: [zone ...]."""
    from .analyze.passes import berthing
    out = []
    for x in auto or ():
        who, _, rest = x.partition(":")
        if who in ("crew", "passengers") and rest:
            k, _, tier = rest.partition(":")
            if who == "crew" and tier in ("standard", "cabins", "hot bunk"):
                out += berthing.cabin_zones(int(k), tier, existing)
            elif berthing.TIERS[who].get(tier, {}).get("cabins"):
                out += [berthing.CABIN_ZONE["passengers"]] * int(k)
    return out


def cryo_room(auto=(), pods=0):
    """A cryo room for the crew's pods (the owner, 2026-11-18): ["cryo room"] when the crew asked for keeps more pods
    (berthing.crew_plan) than the design has (pods), else []."""
    from .analyze.passes import berthing
    for x in auto or ():
        who, _, rest = x.partition(":")
        if who == "crew" and rest:
            n, _, tier = rest.partition(":")
            if tier in ("standard", "cabins", "hot bunk") and berthing.crew_plan(int(n), tier)["cryo pods"] > pods:
                return ["cryo room"]
            if tier == "cryo" and int(n) > pods:
                return ["cryo room"]
    return []


def with_cabins(stretch, auto=(), existing=0, pods=0):
    """A moulded stretch's zones with a cabin for each the complement asks for, each walled beside the corridor (a side
    room: stretch._side_room), so the cabins tier and luxury passengers get private rooms: (stretch, note)."""
    cabins = complement_cabins(auto, existing) + cryo_room(auto, pods)
    n = len(cabins)
    what = ", ".join("%s %d" % kv for kv in collections.Counter(cabins).items())
    if not n or not stretch or not stretch.get("moulded"):
        return stretch, ("%d cabin%s wanted (%s): a moulded stretch makes them (--stretch AT:CELLS:moulded:fit)" % (
            n, "" if n == 1 else "s", what) if n else None)
    zones = list(stretch.get("zone") or [])
    walled = list(stretch.get("enclose") or (zones if stretch.get("rooms") == "enclosed" else []))
    out = dict(stretch, zone=zones + cabins, rooms="enclosed", enclose=sorted(set(walled) | set(cabins)))
    return out, "%d cabin%s walled in the stretch beside the corridor (%s)" % (n, "" if n == 1 else "s", what)


def complement_arg(crew=None, passengers=None):
    """--crew N[:TIER] and --passengers N[:TIER] -> auto entries "crew:N:TIER", "passengers:N:TIER" (complement_targets).
    Tiers: passes/berthing.TIERS (crew: cockpit only, cryo, standard, cabins; passengers: none, cryo transport, basic
    transport, luxury). A value "grid:G=N[:TIER]" is that grid's (a docked craft's: "grid:G:crew:N:TIER"); either may
    be given several times (a list), once per grid."""
    from .analyze.passes import berthing
    out = []
    for who, vs in (("crew", crew), ("passengers", passengers)):
        for v in ([vs] if isinstance(vs, (str, int)) else vs or ()):
            if not v:
                continue
            pre, v_ = "", str(v)
            if v_.startswith("grid:") and "=" in v_:
                g, _, v_ = v_[5:].partition("=")
                if not g.strip().isdigit():
                    raise SystemExit("--%s grid:G=N[:TIER] takes a grid index (got %r)" % (who, v))
                pre = "grid:%d:" % int(g)
            n, _, tier = v_.partition(":")
            tier = tier.strip() or ("standard" if who == "crew" else "basic transport")
            if not n.strip().isdigit() or tier not in berthing.TIERS[who]:
                raise SystemExit("--%s takes N[:TIER] or grid:G=N[:TIER], TIER one of %s (got %r)" % (
                    who, ", ".join(berthing.TIERS[who]), v))
            out.append("%s%s:%d:%s" % (pre, who, int(n), tier))
    return tuple(out)


def complement_targets(design, auto=(), targets=None):
    """The complement's facility targets (the owner's berthing tiers, passes/berthing.TIERS): for the crew and the
    passengers asked for ("crew:N:TIER", "passengers:N:TIER" in auto), each facility the tiers name, at least its ratio
    times the people (a flat "1": one at least), over what the design has: {target: "=N"} for those that rise, and the
    tiers' rooms the targets can't make (cabins, en-suite bathrooms, seats) as notes. The request's own targets win."""
    import math
    from .analyze.passes import berthing
    from .stages import systems
    asked = {}
    for x in auto or ():
        who, _, rest = x.partition(":")
        if who in ("crew", "passengers") and rest:
            n, _, tier = rest.partition(":")
            asked[who] = (int(n), tier)
    if not asked:
        return {}, []
    have = systems.measure(design, design["anchors"])
    want, notes = collections.Counter(), []
    if "crew" not in asked:                               # the crew as the design houses it: passengers come on top
        for fac in {f for t in berthing.TIERS["passengers"].values() for f in t}:
            want[fac] += int(have.get(fac, 0) or 0)
    for who, (n, tier) in asked.items():
        if who == "crew" and tier in ("standard", "cabins", "hot bunk"):
            plan = berthing.crew_plan(n, tier)            # the ranks' beds and pods (the per-rank schemes)
            want["beds"] += plan["beds"]
            want["cryo pods"] += plan["cryo pods"]
            notes += plan["notes"]
            notes.append("crew %d: captain %d, officers %d, crew %d (%s)" % (
                n, plan["ranks"]["captain"], plan["ranks"]["officers"], plan["ranks"]["crew"], plan["schemes"]["crew"]))
            for z in berthing.cabin_zones(n, tier):          # each rank's cabin kit (the owner, 2026-11-17)
                for fac, k in berthing.CABIN_ADDS[z].items():
                    want[fac] += k
        for fac, r in berthing.TIERS[who][tier].items():
            need = (1 if n else 0) if r == "1" else int(math.ceil(float(r) * n))
            if fac == "en-suite":                         # each cabin's own bathroom
                want["bathrooms"] += need
                continue
            if fac in ("cabins", "seats"):
                if need and fac == "seats":
                    notes.append("%s %d %s: %d seats wanted; seats aren't a target yet" % (who, n, tier, need))
                continue
            if r == "1":
                want[fac] = max(want[fac], need)          # a shared service: one on board serves crew and passengers
            else:
                want[fac] += need
    out = {}
    for fac, n in want.items():
        if (targets or {}).get(fac) is None and n > have.get(fac, 0):
            out[fac] = "=%d" % n
    return out, notes

def ships_arg(keep=None, remove=(), names=()):
    """--ships N, --remove-ship G, --ship-name G=NAME -> auto entries (ship_complement)."""
    out = []
    if keep is not None:
        out.append("ships:keep=%d" % int(keep))
    for g in remove or ():
        out.append("ships:remove=%d" % int(g))
    for x in names or ():
        g, _, name = x.partition("=")
        if not g.strip().isdigit() or not name.strip():
            raise SystemExit("--ship-name takes G=NAME, G a docked craft's grid index (got %r)" % x)
        out.append("ships:name=%d=%s" % (int(g), name.strip()))
    return tuple(out)


def docked_roots(design):
    """The docked craft (the ship complement): {root grid index: [its grids, the root's and what its joints carry]},
    from the design's grid tree (a docked craft's root has no parent and isn't the main grid)."""
    grids = design.get("grids") or []
    kids = collections.defaultdict(list)
    for g in grids:
        if g.get("parent") is not None:
            kids[g["parent"]].append(g["index"])
    out = {}
    for g in grids:
        if g["role"] == "docked" and g.get("parent") is None:
            tree, todo = [], [g["index"]]
            while todo:
                i = todo.pop()
                tree.append(i)
                todo += kids.get(i, [])
            out[g["index"]] = sorted(tree)
    return out


def ship_complement(design, xml, auto=()):
    """The ship complement's changes on a built blueprint (plan Phase 3: the number of ships and their names; adding
    ships is Phase 5): "ships:keep=N" keeps the N largest docked craft, "ships:remove=G" removes that one (its grids
    with it), "ships:name=G=NAME" renames one. (xml, note or None)."""
    import xml.etree.ElementTree as ET
    keep = remove = None
    names = {}
    for x in auto or ():
        if x.startswith("ships:keep="):
            keep = int(x.split("=", 1)[1])
        elif x.startswith("ships:remove="):
            remove = (remove or set()) | {int(x.split("=", 1)[1])}
        elif x.startswith("ships:name="):
            g, _, name = x[len("ships:name="):].partition("=")
            names[int(g)] = name
    if keep is None and remove is None and not names:
        return xml, None
    roots = docked_roots(design)
    size = collections.Counter(a["grid"] for a in design["anchors"])
    gone = set(remove or ()) & set(roots)
    if keep is not None:
        ranked = sorted(roots, key=lambda r: (-sum(size[i] for i in roots[r]), r))
        gone |= set(ranked[max(0, keep):])
    bad = [g for g in list(names) + list(remove or ()) if g not in roots]
    root = ET.fromstring(xml)
    grids = list(root.iter("CubeGrid"))
    holder = next(iter(root.iter("CubeGrids")), None)
    dropped = sorted({i for r in gone for i in roots[r]})
    renamed = []
    for g, name in names.items():
        if g in roots and g not in gone and g < len(grids):
            dn = grids[g].find("DisplayName")
            if dn is None:
                dn = ET.SubElement(grids[g], "DisplayName")
            dn.text = name
            renamed.append("%d \"%s\"" % (g, name))
    for i in sorted(dropped, reverse=True):
        if holder is not None and i < len(grids):
            holder.remove(grids[i])
    parts = []
    if gone:
        parts.append("%d docked craft removed (grids %s), %d kept" % (len(gone), ", ".join(map(str, sorted(gone))),
                                                                     len(roots) - len(gone)))
    if renamed:
        parts.append("renamed " + ", ".join(renamed))
    if bad:
        parts.append("not a docked craft's grid: %s (the complement lists %s)" % (
            ", ".join(map(str, bad)), ", ".join(map(str, sorted(roots))) or "none"))
    return ET.tostring(root, encoding="utf-8", xml_declaration=True), "; ".join(parts)

# ---- targets on the selected grid (the owner, 2026-10-01: "The selected grid is the one whose knobs, targets and
# rules the side panel edits"): a request's "grid:G:..." parts. A docked craft's are met by building it on its own
# (its grid tree as a design of its own, kept clear of the carrier) and splicing it back; the main grid's prefix is
# dropped; a joint's sub-grid can't take them yet.
CRAFT_MODES = ("most", "asymmetric")       # the request's modes a docked craft's own build takes too


def grid_of(x):
    """"grid:G:REST" -> (G, REST); anything else -> (None, x)."""
    if isinstance(x, str) and x.startswith("grid:"):
        g, _, rest = x[5:].partition(":")
        if g.isdigit() and rest:
            return int(g), rest
    return None, x


def grid_split(design, targets=None, auto=(), stage_fidelity=None):
    """A request split by grid: (the main grid's targets, its auto entries, the carrier's stage fidelity, {docked
    craft's root: {"targets", "auto", "stages"}}, problems). A craft is built on its own when a target or an entry
    names it, or a fidelity below 1 names a grid of its tree (its stage keys go with it, as its own build's grid
    keys); otherwise its fidelity stays with the carrier's build, as before."""
    grids = {g["index"]: g for g in design.get("grids") or ()}
    main = next((i for i, g in grids.items() if g["role"] == "main"), 0)
    roots = docked_roots(design)
    tree_of = {i: r for r, t in roots.items() for i in t}
    crafts, bad = {}, []

    def craft(g, what):
        if g not in grids:
            bad.append("%s: the design has no grid %d (grids 0-%d)" % (what, g, max(grids) if grids else 0))
            return None
        if g in roots:
            return crafts.setdefault(g, {"targets": {}, "auto": [], "stages": {}})
        p = grids[g].get("parent")
        bad.append("%s: grid %d is a sub-grid on a joint of grid %s; targets on a joint's sub-grid aren't built yet "
                   "(the main grid and docked craft take them: %s)" % (
                       what, g, p, ", ".join(map(str, [main] + sorted(roots)))))
        return None
    t_main, a_main = {}, []
    for k, v in (targets or {}).items():
        g, rest = grid_of(k)
        if g is None or g == main:
            t_main[rest] = v
        else:
            c = craft(g, "target %s" % k)
            if c is not None:
                c["targets"][rest] = v
    for x in auto or ():
        g, rest = grid_of(x)
        if g is None or g == main:
            a_main.append(rest)
        else:
            c = craft(g, "entry %s" % x)
            if c is not None:
                c["auto"].append(rest)
    by_root = collections.defaultdict(dict)
    for k, v in (stage_fidelity or {}).items():
        parts = str(k).split(":")
        if parts[0] == "grid" and len(parts) >= 2 and parts[1].isdigit() and int(parts[1]) in tree_of:
            by_root[tree_of[int(parts[1])]][k] = v
    for r, keys in by_root.items():
        if r in crafts or any(float(v) < 1.0 for v in keys.values()):
            c = crafts.setdefault(r, {"targets": {}, "auto": [], "stages": {}})
            for k, v in keys.items():                       # as the craft's own build numbers its grids
                parts = k.split(":")
                c["stages"][":".join(["grid", str(roots[r].index(int(parts[1])))] + parts[2:])] = v
    built = {i for r in crafts for i in roots[r]}
    stages = {}
    for k, v in (stage_fidelity or {}).items():
        parts = str(k).split(":")
        if parts[0] == "grid" and len(parts) >= 2 and parts[1].isdigit() and int(parts[1]) in built:
            continue                                       # (the craft's own build has them)
        stages[k] = v
    for c in crafts.values():                              # the stage overrides with no grid named cover every grid
        for k, v in stages.items():
            if not str(k).startswith("grid:"):
                c["stages"].setdefault(k, v)
    return t_main, tuple(a_main), stages, crafts, bad


def _box(a, pose, eps=0.0):
    """A block's world box ((lo, hi), metres) from its grid's pose."""
    import numpy as np
    from .stages.skin import cells_of
    R, p, s = pose
    cs = np.array(cells_of(a))
    mn, mx = (cs.min(axis=0) - 0.5) * s + eps, (cs.max(axis=0) + 0.5) * s - eps
    corners = np.array([[x, y, z] for x in (mn[0], mx[0]) for y in (mn[1], mx[1]) for z in (mn[2], mx[2])])
    w = (R @ corners.T).T + p
    return w.min(axis=0), w.max(axis=0)


def craft_build(src, design, root, tree, req, fidelity, seed, symmetric, auto, blocks, placement, keep_out, out_dir):
    """A docked craft built on its own: its grid tree taken out of the source blueprint as a blueprint of its own
    (craft_design), built with its own targets, entries and fidelity, kept out of keep_out (the carrier's blocks it
    may not reach into, boxes in the carrier's frame: engine.run). -> {"status", "xml" (its grids, in the tree's
    order), "anchors" and "added" (its blocks, and the ones the build added), "poses" (its grids'), "targets", "log",
    "warnings", "notes"}; "paused" or "cant" with the report."""
    from .stages.adjust import _pose
    name = next((g["name"] for g in design["grids"] if g["index"] == root), None) or "grid %d" % root
    who = "grid %d (%s)" % (root, name)
    dg, dg_dir = craft_design(src, root, tree, out_dir)
    if len(dg["grids"]) != len(tree):
        return {"status": "cant", "message": "%s: its blueprint read back with %d grids, not %d" % (
            who, len(dg["grids"]), len(tree))}
    comp, comp_notes = complement_targets(dg, req["auto"], req["targets"])
    targets = dict(comp, **req["targets"])
    auto_g = tuple(req["auto"]) + tuple(x for x in auto or () if x in CRAFT_MODES)
    try:
        placed, log, ctx = engine.run(dg, fidelity, seed, req["stages"], targets, symmetric, auto_g, blocks, placement,
                                      keep_out=keep_out)
    except engine.NotReleasable as e:
        return {"status": "cant", "message": "%s: %s" % (who, e)}
    except engine.TargetsUnmet as e:
        return {"status": "paused", "report": ["%s: %s" % (who, x) for x in e.report["lines"]],
                "options": e.report["options"]}
    xml = engine.export(dg, placed, ctx.get("grid_xml"))
    was = {(a["grid"], a["key"], tuple(a["min"]), a["fwd"], a["up"]) for a in dg["anchors"]}
    anchors = [a for blocks_ in placed.values() for a in blocks_]
    out = {"status": "built", "xml": xml, "name": name, "grid": root, "who": who,
           "anchors": anchors, "added": [a for a in anchors if (a["grid"], a["key"], tuple(a["min"]), a["fwd"], a["up"])
                                         not in was],
           "poses": {g["index"]: _pose(g["xml"]) for g in dg["grids"]},
           "log": [(s_, "%s: %s" % (who, t_)) for s_, t_ in log],
           "warnings": [dict(w, text="%s: %s" % (who, w.get("text", "")), fixes=[]) for w in ctx.get("warnings", [])],
           "notes": (["targets from its complement: " + ", ".join("%s %s" % kv for kv in sorted(comp.items()))]
                     if comp else []) + comp_notes}
    if targets:
        dest = os.path.join(dg_dir, tag_of(fidelity, req["stages"], targets, symmetric, auto_g, blocks, placement, seed))
        os.makedirs(dest, exist_ok=True)
        bp = os.path.join(dest, "bp.sbc")
        open(bp, "wb").write(xml)
        want = systems.targets(dg, targets)
        got = systems.measure_file(bp, dg)
        out["targets"] = [{"target": "grid:%d:%s" % (root, k), "source": s_, "wanted": w_, "built": got.get(k)}
                          for k, (s_, w_) in want.items()]
    return out


def make_room(src, d, crafts, carrier_all, fidelity, stage_fidelity, seed, symmetric, auto, blocks, placement,
              out_dir, stretch_ok=False):
    """The docked craft the request names, each built on its own (craft_build), and the carrier making room (the
    owner, 2026-11-17): the carrier's fittings in a grown craft's way (or in its way out) are given up at the carrier's
    swap tier (clearance.give_up); everything else of the carrier, and every other craft, is kept out of the craft's
    build. Then every craft's way out: one that had a straight way out keeps one (outward preferred), and the craft
    can still all leave, one after another (clearance.leave_order). -> {"status", "crafts": [craft_build results],
    "removed": [carrier anchors given up], "lines", "warnings"}; "paused" with the report, or "cant"."""
    from . import clearance
    from .stages.adjust import tier
    from .stages.skin import cells_of
    roots = docked_roots(d)
    sh = clearance.Shapes(d)
    in_craft = {i: r for r, t in roots.items() for i in t}
    carrier = [a for a in carrier_all if a["grid"] not in in_craft]
    craft_of = collections.defaultdict(list)
    for a in carrier_all:
        if a["grid"] in in_craft:
            craft_of[in_craft[a["grid"]]].append(a)
    fid = clearance.fid_fn(fidelity, stage_fidelity)
    rooms = clearance.room_cells(d, sh)
    occ = {c for a in carrier if a["grid"] == sh.main for c in cells_of(a)}
    can = {id(a): clearance.give_up(a, fid, rooms, occ, sh.main) for a in carrier}
    boxes = {id(a): sh.box(a) for a in carrier}
    pts = {r: np.concatenate([sh.points(a) for a in craft_of[r]]) for r in roots if craft_of[r]}
    carrier_obs = clearance.obstacles(sh, carrier)
    centre = np.concatenate([sh.points(a) for a in carrier if a["grid"] == sh.main][::7]).mean(axis=0)
    src_clear = {r: [k for k, h in clearance.exits(P, carrier_obs).items() if not h] for r, P in pts.items()}
    removed, moved, built, lines, warnings = {}, {}, [], [], []
    taken = _eids(carrier_all)                             # entity ids in use: the carrier's and every craft's
    gone_ = lambda x: id(x) in removed or id(x) in moved     # noqa: E731

    def near(b, lo, hi):
        return (b[1] > lo).all() and (b[0] < hi).all()

    def overlap(b, c, eps=0.05):
        return (b[1] - eps > c[0]).all() and (b[0] + eps < c[1]).all()
    for g, req in sorted(crafts.items()):
        lo, hi = pts[g].min(axis=0) - CRAFT_MARGIN_M, pts[g].max(axis=0) + CRAFT_MARGIN_M
        keep = [boxes[id(a)] for a in carrier if not can[id(a)] and not gone_(a) and near(boxes[id(a)], lo, hi)]
        keep += [sh.box(a) for r, aa in craft_of.items() if r != g for a in aa if near(sh.box(a), lo, hi)]
        c = craft_build(src, d, g, roots[g], req, fidelity, seed, symmetric, auto, blocks, placement,
                        {"frame": sh.frame(), "boxes": keep, "eids": taken}, out_dir)
        taken |= _eids(c.get("anchors") or [])
        if c["status"] != "built":
            return c
        short = [x for x in c.get("targets") or [] if x["built"] is not None and x["wanted"] is not None
                 and abs(x["built"] - x["wanted"]) > 0.02 * abs(x["wanted"]) + 1e-9]
        if short and stretch_ok and tier(fid(clearance.STRETCH_STAGE, sh.main)) in clearance.MOVE_TIERS:
            # short of its targets: what would it need without the carrier's hull kept out? where that reaches into the
            # hull, the bay is stretched (the whole build runs again on the stretched carrier)
            others_ = [sh.box(a) for r, aa in craft_of.items() if r != g for a in aa if near(sh.box(a), lo, hi)]
            c2 = craft_build(src, d, g, roots[g], req, fidelity, seed, symmetric, auto, blocks, placement,
                             {"frame": sh.frame(), "boxes": others_, "eids": taken}, out_dir)
            better = c2.get("status") == "built" and sum(
                abs(y["built"] - y["wanted"]) for y in c2.get("targets") or [] if y["built"] is not None) < sum(
                abs(y["built"] - y["wanted"]) for y in c.get("targets") or [] if y["built"] is not None) - 1e-9
            if better:
                kept_ = [(x, boxes[id(x)][0], boxes[id(x)][1]) for x in carrier if not can[id(x)] and not gone_(x)]
                spec = clearance.bay_stretch(sh, c2["added"], lambda a: c2["poses"][a["grid"]], kept_, pts[g])
                if spec:
                    return {"status": "stretch", "spec": spec, "who": c["who"],
                            "short": ", ".join("%s %.4g of %.4g" % (x["target"], x["built"], x["wanted"]) for x in short)}
        pose = lambda a: c["poses"][a["grid"]]    # noqa: E731  (the craft's own grids' poses)
        # the fittings its additions reach into: given up; anything else it reaches into is a clash (the keep-out's
        # cells are a grid's, so a craft turned against its carrier can still graze one)
        clashes = []
        for a in c["added"]:
            b = sh.box(a, pose(a))
            for x in carrier:
                if gone_(x) or not overlap(b, boxes[id(x)]):
                    continue
                if can[id(x)] == "fitting":
                    removed[id(x)] = x
                elif can[id(x)] == "machinery":
                    moved[id(x)] = x
                else:
                    clashes.append("%s at %s (the carrier's %s)" % (a["key"].split("/")[-1], list(a["min"]),
                                                                    x["key"].split("/")[-1]))
        if clashes:
            return {"status": "paused", "options": [], "report": [
                "%s: %d added block%s would reach into the carrier's blocks it keeps (%s); the carrier gives up its "
                "fittings at its swap tier (--stage grid:%d=0.8) and moves its machinery at its shift tier (0.6), never "
                "its hull; stretching the bay isn't built yet: lower the craft's targets" % (
                    c["who"], len(clashes), "" if len(clashes) == 1 else "s", "; ".join(clashes[:4]), sh.main)]}
        pts[g] = np.concatenate([sh.points(a, pose(a)) for a in c["anchors"]])
        # its way out: kept (it had one), else the fittings in the way of one given up (outward first, the fewest)
        obs = [o for o in carrier_obs if not gone_(o[0])]
        e = clearance.exits(pts[g], obs)
        clear = [k for k, h in e.items() if not h]
        if not clear and src_clear.get(g):
            opts = sorted(((not clearance.outward(k, pts[g], centre), len(h), k, h) for k, h in e.items()
                           if all(can[id(x)] for x in h)), key=lambda t: t[:2])
            if not opts:
                fams = collections.Counter(x["key"].split("/")[-1] for k in src_clear[g] for x in e[k])
                return {"status": "paused", "options": [], "report": [
                    "%s: grown, it has no straight way out any more (it had one %s); in the way: %s. The carrier gives up "
                    "its fittings at its swap tier (--stage grid:%d=0.8) and moves its machinery at its shift tier "
                    "(0.6), never its hull; stretching the bay isn't built yet: lower the craft's targets" % (
                        c["who"], " or ".join(sh.name(*k) for k in src_clear[g]),
                        ", ".join("%s %d" % kv for kv in fams.most_common(5)), sh.main)]}
            _, n, k, h = opts[0]
            for x in h:
                (removed if can[id(x)] == "fitting" else moved)[id(x)] = x
            clear = [k]
            lines.append("%s: its way out %s cleared: %d of the carrier's blocks given up or moved" % (
                c["who"], sh.name(*k), n))
        if clear and not any(clearance.outward(k, pts[g], centre) for k in clear) \
                and any(clearance.outward(k, pts[g], centre) for k in src_clear.get(g) or ()):
            warnings.append({"what": "way out", "fixes": [], "note": None, "text": "%s: its only straight way out now "
                             "leads across the ship (%s), not outward as before" % (c["who"], ", ".join(sh.name(*k) for k in clear))})
        built.append(c)
    # every craft leaving, one after another (a hangar's may need others out first); none that could leave stuck
    obs = [o for o in carrier_obs if not gone_(o[0])]
    order, stuck, any_order, clear = clearance.leave_order(pts, obs)
    stuck_new = [r for r in stuck if src_clear.get(r)]
    if stuck_new:
        return {"status": "paused", "options": [], "report": [
            "grid %d: can't leave any more: every straight way out is blocked by the other docked craft, whatever "
            "order they leave in; lower the craft's targets" % r for r in stuck_new]}
    for r in sorted(pts):
        name = next((x["name"] for x in d["grids"] if x["index"] == r), "")
        way = next((k for r2, k in order if r2 == r), None)
        if way is None:
            lines.append("grid %d (%s): no straight way out, as in the source" % (r, name))
            continue
        lines.append("grid %d (%s): way out %s%s%s" % (
            r, name, sh.name(*way), "" if clearance.outward(way, pts[r], centre) else " (across the ship)",
            "" if any_order.get(r) else ", once the craft in its way have left"))
    gone = collections.Counter(x["key"].split("/")[-1] for x in removed.values())
    if removed:
        lines.insert(0, "the carrier made room: %d fitting%s given up (%s)" % (
            len(removed), "" if len(removed) == 1 else "s", ", ".join("%s %d" % kv for kv in gone.most_common(6))))
    if moved:
        names = collections.Counter(x["key"].split("/")[-1] for x in moved.values())
        lines.insert(0, "the carrier moved %d machine%s out of the way (%s): built again without %s, placed again "
                        "where it fits (a warning says if one found no place)" % (len(moved), "" if len(moved) == 1 else "s",
                                              ", ".join("%s %d" % kv for kv in names.most_common()),
                            "them" if len(moved) > 1 else "it"))
    # where the carrier may not place anything again: the craft as built, and each one's way out
    allp = np.concatenate([sh.points(a) for a in carrier if a["grid"] == sh.main][::3])
    bounds = (allp.min(axis=0), allp.max(axis=0))
    keep_carrier = [sh.box(a, c["poses"][a["grid"]]) for c in built for a in c["anchors"]]
    keep_carrier += [sh.box(a) for r, aa in craft_of.items() if r not in {c["grid"] for c in built} for a in aa]
    keep_carrier += [clearance.corridor(pts[r], k, bounds) for r, k in order]
    return {"status": "built", "crafts": built, "removed": list(removed.values()), "moved": list(moved.values()),
            "kinds": sorted({clearance.kind_of(x) for x in moved.values()}), "keep_carrier": keep_carrier,
            "eids": taken,
            "frame": sh.frame(), "lines": lines, "warnings": warnings}


def _eids(anchors):
    """The entity ids of these blocks."""
    import re
    out = set()
    for a in anchors:
        m = re.search(r"<EntityId>(\d+)</EntityId>", a.get("xml") or "")
        if m:
            out.add(m.group(1))
    return out


def remove_blocks(xml, anchors):
    """The blueprint without these blocks (the carrier's fittings given up: by grid, entity id, else subtype and min)."""
    import xml.etree.ElementTree as ET
    rt = ET.fromstring(xml)
    grids = list(next(rt.iter("CubeGrids")))
    for a in anchors:
        cb = grids[a["grid"]].find("CubeBlocks")
        e0 = ET.fromstring(a["xml"])
        eid, sub = e0.findtext("EntityId"), e0.findtext("SubtypeName") or ""
        for b in list(cb):
            if eid and b.findtext("EntityId") == eid:
                cb.remove(b)
                break
            m = b.find("Min")
            if not eid and m is not None and (b.findtext("SubtypeName") or "") == sub and \
                    [int(m.get(k, 0)) for k in "xyz"] == list(a["min"]):
                cb.remove(b)
                break
    return ET.tostring(rt, encoding="utf-8", xml_declaration=True)


def craft_design(src, root, tree, out_dir):
    """A docked craft's own design: its grid tree taken out of the source blueprint (build/.../craft-G/bp.sbc,
    rewritten only when it changed, so its analysis stays cached). (design, its folder)."""
    import xml.etree.ElementTree as ET
    path = design_mod.source_blueprint(src, os.path.join(out_dir, "source"))
    rt = ET.parse(path).getroot()
    holder = next(rt.iter("CubeGrids"))
    for i, ge in enumerate(list(holder)):
        if i not in tree:
            holder.remove(ge)
    cdir = os.path.join(out_dir, "craft-%d" % root)
    os.makedirs(cdir, exist_ok=True)
    cpath = os.path.join(cdir, "bp.sbc")
    data = ET.tostring(rt, encoding="utf-8", xml_declaration=True)
    if not os.path.exists(cpath) or open(cpath, "rb").read() != data:
        open(cpath, "wb").write(data)
    return design_mod.cached("file:" + cpath)


def splice(xml, tree, craft_xml):
    """The carrier's blueprint with a craft's grids (its own build's, in the tree's order) in place of its own."""
    import xml.etree.ElementTree as ET
    rt = ET.fromstring(xml)
    holder = next(rt.iter("CubeGrids"))
    grids = list(holder)
    new = list(next(ET.fromstring(craft_xml).iter("CubeGrids")))
    for i, g in enumerate(tree):
        at = list(holder).index(grids[g])
        holder.remove(grids[g])
        holder.insert(at, new[i])
    return ET.tostring(rt, encoding="utf-8", xml_declaration=True)


CRAFT_MARGIN_M = 10.0     # metres around a docked craft its carrier's blocks are kept clear of (craft_build)

def machinery_hosts_arg(value):
    """--machinery-hosts a,b,c -> an auto entry (adjust.machine_hosts)."""
    hosts = [h.strip().lower() for h in (value or "").split(",") if h.strip()]
    return ("machinery-hosts:" + "+".join(hosts),) if hosts else ()


def vents_arg(rooms, airlocks):
    """--vents every|min=N|main|none, --airlock-vents each|none -> auto entries (adjust.vent_policy)."""
    out = ()
    if rooms:
        if not (rooms in ("every", "main", "none") or (rooms.startswith("min=") and rooms[4:].isdigit())):
            raise SystemExit("--vents takes every, min=N, main or none (got %r)" % rooms)
        out += ("vents:" + rooms,)
    if airlocks:
        out += ("airlock-vents:" + airlocks,)
    return out


def machinery_rooms_arg(value):
    """--machinery-rooms dead|walls|hidden|both -> an auto entry (adjust.machinery_mode); () for the default (both)."""
    if not value:
        return ()
    if value not in ("dead", "walls", "hidden", "both"):
        raise SystemExit("--machinery-rooms takes dead, walls, hidden or both (got %r)" % value)
    return ("machinery:" + value,)


def irrigation_arg(value):
    """--irrigation hidden|visible -> an auto entry: hidden (the default) places it as machinery (engineering, the
    hull's dead space); visible (the owner, 2026-11-21: "Move the irrigation to the production room where it's
    visible and put the 2 farm plots directly on top of it") furnishes it where the farm plots go, the plots on it."""
    if not value or value == "hidden":
        return ()
    if value != "visible":
        raise SystemExit("--irrigation takes hidden or visible (got %r)" % value)
    return ("irrigation:visible",)


def conveyor_outside_arg(value):
    """--conveyor-outside never|avoid|allow -> an auto entry (adjust.conveyor_policy); () for the class default."""
    if not value:
        return ()
    if value not in ("never", "avoid", "allow"):
        raise SystemExit("--conveyor-outside takes never, avoid or allow (got %r)" % value)
    return ("conveyors:" + value,)


def thrust_fill_arg(items):
    """--thrust-fill DIR=TYPE[+TYPE] ... -> auto entries "fill:DIR=TYPE+TYPE" (adjust.fill_kinds)."""
    dirs = ("forward", "back", "left", "right", "up", "down", "all")
    types = ("ion", "hydrogen", "atmospheric")
    out = []
    for x in items or ():
        d, _, ts = x.strip().lower().partition("=")
        if d not in dirs or not ts or any(t not in types for t in ts.split("+")):
            raise SystemExit("--thrust-fill takes DIR=TYPE[+TYPE], DIR one of %s, TYPE one of %s (got %r)" % (
                ", ".join(dirs), ", ".join(types), x))
        out.append("fill:%s=%s" % (d, ts))
    return tuple(out)


def conveyor_pieces_arg(items):
    """--conveyor-pieces CTX=SET ... | SET -> the auto entry "conveyorpieces:..." (routing.conveyor_pieces)."""
    from .stages import routing
    if not items:
        return ()
    if len(items) == 1 and "=" not in items[0]:
        if items[0] not in routing.PIECE_SETS or items[0] in routing.EXPOSED_SETS:
            raise SystemExit("--conveyor-pieces: one set for every context is one of source, junction, reinforced "
                             "(got %r; the industrial pipes can't be the hull: name the contexts, e.g. "
                             "inside=industrial outside=industrial)" % items[0])
        return ("conveyorpieces:" + items[0],)
    out = []
    for x in items:
        k, _, v = x.partition("=")
        if k not in routing.CONTEXTS or v not in routing.PIECE_SETS:
            raise SystemExit("--conveyor-pieces takes CTX=SET ..., CTX one of %s, SET one of %s (got %r)" % (
                ", ".join(routing.CONTEXTS), ", ".join(routing.PIECE_SETS), x))
        if k == "hull" and v in routing.EXPOSED_SETS:
            raise SystemExit("--conveyor-pieces: hull=%s: the %s pieces aren't airtight or a full cube, so they can't "
                             "stand in the hull (hull=reinforced|junction|source)" % (v, v))
        out.append("%s=%s" % (k, v))
    return ("conveyorpieces:" + ",".join(out),)


def bank_arg(items):
    """--bank DIR[.TYPE][:FIELD=VALUE]... -> auto entries "bank:..." (adjust.bank_knob): a direction's thrusters as
    banks, each growing beside its own, in its place (size=) or its shape, mirrored or not."""
    dirs = ("forward", "back", "left", "right", "up", "down", "all")
    types = ("ion", "hydrogen", "atmospheric")
    ways = ("out", "in", "up", "down")
    out = []
    for x in items or ():
        key, *fields = x.strip().lower().split(":")
        d, _, kind = key.partition(".")
        ok = d in dirs and (not kind or kind in types)
        for f_ in fields:
            k, _, v = f_.partition("=")
            ok = ok and ((k == "split" and v in ("type", "none"))
                         or (k == "shape" and v in ("keep", "linear", "rect", "square", "cluster"))
                         or (k == "max" and v.isdigit() and int(v) > 0) or (k == "mirror" and v in ("yes", "no"))
                         or (k == "size" and re.fullmatch(r"[1-9][0-9]*x[1-9][0-9]*", v) is not None)
                         or (k == "grow" and v in ways) or (k == "cover" and v in ("", "yes", "no", "cubes"))
                         or (k == "odd" and v in ("down", "up", "single"))
                         or (k == "beside" and v.partition("@")[0] in types and v.partition("@")[2] in ways + ("",)))
        if not ok:
            raise SystemExit(
                "--bank takes DIR[.TYPE][:FIELD=VALUE]..., DIR one of %s, TYPE one of %s (got %r). Fields: split=type|none "
                "(one bank a thruster type); shape=keep|linear|rect|square|cluster (how it grows); size=WxH (its place "
                "across the flame axis, W the horizontal way, H up) with grow=out|in|up|down or beside=TYPE@out|in|up|"
                "down (next to that type's bank); max=N; mirror=yes|no; cover (armour around the banks' open sides, faired; "
                "cover=cubes: plain cubes); "
                "odd=down|up|single (a mirrored bank short by one)" % (", ".join(dirs), ", ".join(types), x))
        out.append("bank:" + ":".join([key] + fields))
    return tuple(out)


FIT_PATIENCE = 2  # stretch-to-fit stops after this many longer tries in a row that place no more where they belong
FIT = 4          # stations a moulded stretch may add beyond CELLS so added sun blocks land on the design's sun rows


MANUAL_AFTER = ("stretch", "bulge", "cockpit", "decks", "build")


def _manual_step(item):
    """A manual step in a request's chain (the owner, 2026-11-19: "allow manual steps as if done through build-mode",
    so a minor issue is fixed and new build changes follow later in the chain): "edits=FILE[:after=STEP]", FILE a
    build-mode edit list (edit.apply's format; a list, or {"edits": [...]}), applied after STEP: stretch (the
    stretches), bulge (the bulges), cockpit, decks (every step that shapes the hull: the default) or build (the
    built blueprint, before its checks). Its blocks are manual anchors, as build mode's."""
    body = item[len("edits="):]
    after = "decks"
    if ":after=" in body:
        body, _, after = body.rpartition(":after=")
    if after not in MANUAL_AFTER:
        raise SystemExit("--stretch ...| edits=FILE:after=STEP takes a step of %s" % ", ".join(MANUAL_AFTER))
    path = os.path.abspath(body.strip())
    try:
        data = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SystemExit("--stretch ...| edits=%s: %s" % (body, e))
    edits = data.get("edits") if isinstance(data, dict) else data
    if not isinstance(edits, list):
        raise SystemExit("--stretch ...| edits=%s: a list of build-mode edits, or {\"edits\": [...]}" % body)
    return {"edits": edits, "file": path, "after": after}


def _rejoin_built(src, path):
    """A step on the built ship cut conveyor lines (path, from src): the blocks it cut off the main network joined
    again, as Validate build does (validate.rejoin). (the repaired blueprint's path, notes); the side files go along."""
    import shutil
    from . import edit, validate
    from .analyze.model import Model
    base = Model(src)
    lost, routed = validate.rejoin(base, "file:" + path, Model("file:" + path).main.index)
    if not lost:
        return path, []
    out = path
    if routed:
        out, _, _ = edit.apply("file:" + path, routed)
        for side in ("grow.json", "stretch.json"):
            a = os.path.join(os.path.dirname(path), side)
            if os.path.exists(a):
                shutil.copyfile(a, os.path.join(os.path.dirname(out), side))
    after = Model("file:" + out)
    still = lost - validate._main_eids(after)
    names = sorted(b.subtype or b.type for b in after.blocks() if b.eid in still)
    return out, ["%d block%s its removals cut off the conveyors: %d joined again (%d conveyor pieces)%s" % (
        len(lost), "" if len(lost) == 1 else "s", len(lost) - len(still),
        sum(1 for x in routed if x["op"] == "add"), "; no route for %s" % ", ".join(names) if names else "")]


def _apply_manual(src, step, notes):
    """A manual step applied (edit.apply) to src: the edited blueprint's path. The side files the chain carries
    (grow.json, stretch.json) go with it; edit.apply writes its own edits.json (the manual anchors, painted zones)."""
    import shutil
    from . import blueprint, edit
    path, enotes, manual = edit.apply(src, step["edits"])
    prev = os.path.dirname(blueprint.file_of(blueprint.find(src)))
    for side in ("grow.json", "stretch.json"):
        a, b = os.path.join(prev, side), os.path.join(os.path.dirname(path), side)
        if os.path.exists(a) and os.path.abspath(a) != os.path.abspath(b):
            shutil.copyfile(a, b)
    # the conveyor lines its removals cut (edit.py _parted_lines): rejoined at build as a stretch's parted lines are
    # (stretch.json "rejoin"; the main grid's: the one with the most blocks, as the stretch's)
    try:
        ej = json.load(open(os.path.join(os.path.dirname(path), "edits.json"), encoding="utf-8"))
    except (OSError, ValueError):
        ej = {}
    parted, backfilled = ej.get("parted") or [], ej.get("backfilled") or []
    if step["after"] == "build":                          # (no build comes after it: what it cut off is joined here)
        if parted:
            path, told = _rejoin_built(src, path)
            enotes = list(enotes) + told
    elif parted or backfilled:
        from .analyze.model import Model
        gi_main = Model("file:" + path).main.index
        side_f = os.path.join(os.path.dirname(path), "stretch.json")
        try:
            side = json.load(open(side_f, encoding="utf-8"))
        except (OSError, ValueError):
            side = {"fill": [], "rejoin": []}
        groups = [g_ for g_ in parted if g_["grid"] == gi_main]
        gone = {tuple(c): g_ for g_ in groups for c in g_["gone"]}

        def sub(c):                                       # a line's end the edit took out: the blocks left where the
            g_ = gone.get(tuple(c))                       # run it stood on was cut (None: nothing left there)
            return c if g_ is None else (g_["ends"][0] if g_["ends"] else None)
        rejoin = []
        for a_, b_ in side.get("rejoin") or []:           # (an end alone still marks its network a parted line's)
            a2, b2 = sub(a_), sub(b_)
            if a2 is not None or b2 is not None:
                rejoin.append([a2 or b2, b2 or a2])
        cut = [[a_, b_] for g_ in groups for a_, b_ in zip(g_["ends"], g_["ends"][1:])]
        side["rejoin"] = [p_ for i_, p_ in enumerate(rejoin + cut) if p_ not in (rejoin + cut)[:i_]]
        side["fill"] = (side.get("fill") or []) + [c for g_, c in backfilled if g_ == gi_main
                                                   and c not in (side.get("fill") or [])]   # (a duct may take it)
        json.dump(side, open(side_f, "w", encoding="utf-8"), indent=1)
        enotes = list(enotes) + ["%d conveyor line%s its removals cut, to rejoin at build" % (
            len(cut), "" if len(cut) == 1 else "s")]
    notes.append("a manual step after %s (%s): %d edits applied, %d blocks hand-placed%s" % (
        step["after"], os.path.basename(step["file"]), len(step["edits"]), len(manual),
        "; " + "; ".join(enotes) if enotes else ""))
    return path


def stretch_arg(text):
    """--stretch AT:CELLS[:moulded[:fit[=N]][:prop]] -> {"at", "by", "moulded", "fit"} (None without it). :prop grows
    to fit keeping the source's proportions: length and width alike (the owner, 2026-11-17; height by whole decks
    comes later), the width a cell each side at a time (_build_fit). With :fit a
    moulded stretch grows by up to N (FIT) more stations while any placement warns that it's off its preferred place
    (the owner, 2026-10-02: the hull may stretch so the farms sit on the flanges; without it, the build warns and
    names the knobs). zone=A+B splits the new section between zones bow to stern; rooms=enclosed walls them all in,
    rooms=A only those named. walls=side (the default) makes a walled zone a room beside the corridor
    (stretch._side_room), the hull's notch beside it filled to make it a cell wider (widen=1, the default; widen=0
    keeps the outline); walls=across walls the corridor itself, and such a zone takes a bulkhead station at each end
    facing open air as well as its floor (stretch._split), so the section must be long enough (stretch.min_cells):
    too short is refused, and :fit starts there.
    Several stretches join with "|" (the owner, 2026-11-19: the OFSV IV's production and living rooms each cut where
    the hull suits them): "A | B" is A, then B, each station read on the source's hull (a later cut's station moved
    past an earlier one's new cells: _build); the first is the main ({"then": [B ...]}); bulge, bulgeh act on each
    one's own zone; cockpit, decks and deckzones on the whole ship, from whichever names them; fit and prop are for a
    single stretch."""
    if not text:
        return None
    items = [t_.strip() for t_ in text.split("|") if t_.strip()]
    manual = [_manual_step(t_) for t_ in items if t_.startswith("edits=")]
    if manual:                                            # manual steps, as in build mode (_manual_step)
        rest = [t_ for t_ in items if not t_.startswith("edits=")]
        if not rest:
            raise SystemExit("--stretch ...| edits=FILE: a manual step needs a stretch to go with (AT:CELLS...)")
        out_ = stretch_arg(" | ".join(rest))
        out_["manual"] = manual
        return out_
    if "|" in text:
        parts_ = [stretch_arg(t_.strip()) for t_ in text.split("|") if t_.strip()]
        if len(parts_) > 1:
            if any(p_.get("fit") or p_.get("prop") for p_ in parts_):
                raise SystemExit("--stretch A | B: fit and prop are for a single stretch")
            first = dict(parts_[0])
            for p_ in parts_[1:]:
                for k_ in ("cockpit", "decks", "deckzones"):
                    if p_.get(k_) and not first.get(k_):
                        first[k_] = p_.pop(k_)
            first["then"] = parts_[1:]
            return first
        return parts_[0] if parts_ else None
    fit = None
    parts = text.split(":")
    zones = [z for p in parts if p.startswith("zone=") for z in p[5:].split("+") if z]
    floors = [p[6:] for p in parts if p.startswith("floor=")]
    enclosure = [p[6:] for p in parts if p.startswith("rooms=")]
    runs = [p[5:] for p in parts if p.startswith("runs=")]
    walls = [p[6:] for p in parts if p.startswith("walls=")]
    inner = [p[9:] for p in parts if p.startswith("interior=")]
    levels = [p[6:] for p in parts if p.startswith("level=")]
    smooths = [p[7:] for p in parts if p.startswith("smooth=")]
    drops = [p[5:] for p in parts if p.startswith("drop=")]   # fittings taken out before the fairing (fair.py)
    widen = [p[6:] for p in parts if p.startswith("widen=")]
    axes = [p[5:] for p in parts if p.startswith("axis=")]
    mirrors = [p[7:] for p in parts if p.startswith("mirror=")]
    deck_n = [p[6:] for p in parts if p.startswith("decks=")]
    bulge_n = [p[6:] for p in parts if p.startswith("bulge=") and "@" not in p]
    bulgeh_n = [p[7:] for p in parts if p.startswith("bulgeh=") and "@" not in p]
    # a station range grown (the owner, 2026-11-19: "stations 9-12 should grow and push the angled corners out"):
    # bulge=N@A..B (bulgeh too), the source's stations along the length, past the earlier cuts as a station is
    ranges = []
    for p in parts:
        m_ = re.match(r"(bulgeh?)=(\d+)@(-?\d+)\.\.(-?\d+)$", p) if p.startswith("bulge") and "@" in p else None
        if p.startswith("bulge") and "@" in p and not (m_ and 1 <= int(m_.group(2)) <= 3):
            raise SystemExit("--stretch ...:bulge=N@A..B takes N 1 to 3 and the source's stations A..B along the length "
                             "(the hull there grown N cells a side through its middle: bulge.py)")
        if m_:
            ranges.append({"axis": "height" if m_.group(1) == "bulgeh" else "width", "by": int(m_.group(2)),
                           "stations": sorted((int(m_.group(3)), int(m_.group(4))))})
    cockpit_n = [p[8:] for p in parts if p.startswith("cockpit=")]
    deck_z = [z for p in parts if p.startswith("deckzones=") for z in p[10:].split("+") if z]
    parts = [p for p in parts if not p.startswith(("zone=", "floor=", "rooms=", "runs=", "walls=", "widen=", "axis=",
                                                    "mirror=", "decks=", "bulge=", "bulgeh=", "cockpit=", "deckzones=",
                                                    "interior=", "level=", "smooth=", "drop="))]
    prop = "prop" in parts                                # grow to fit in the source's proportions (_build_fit)
    fair_ = "fair" in parts                               # the grown skin faired at the chain's end (fair.py)
    parts = [p for p in parts if p not in ("prop", "fair")]
    while parts and (parts[-1] == "fixed" or parts[-1].startswith("fit")):
        p = parts.pop()
        fit = 0 if p == "fixed" else int(p.partition("=")[2] or FIT)
    moulded = bool(parts) and parts[-1] == "moulded"
    if moulded:
        parts.pop()
    at, by = ":".join(parts[:-1]), parts[-1] if parts else ""
    try:
        out = {"at": at or "auto", "by": int(by), "moulded": moulded, "fit": (fit or 0) if moulded else 0}
        if bulge_n:
            if not bulge_n[-1].isdigit() or not 1 <= int(bulge_n[-1]) <= 3:
                raise SystemExit("--stretch ...:bulge=N takes 1 to 3 (the new section's production zone, else all its zones, "
                                 "bulged out N cells a side: bulge.py)")
            if not zones:
                raise SystemExit("--stretch ...:bulge=N needs a zone in the new section (zone=...)")
            out["bulge"] = int(bulge_n[-1])
        if cockpit_n:                                     # the cockpit's room widened (bulge.cockpit)
            if not cockpit_n[-1].isdigit() or not 1 <= int(cockpit_n[-1]) <= 15:
                raise SystemExit("--stretch ...:cockpit=N takes 1 to 15 (the cockpit's room N cells wide inside)")
            out["cockpit"] = int(cockpit_n[-1])
        if bulgeh_n:                                      # the same section grown up and down (bulge.py, axis height)
            if not bulgeh_n[-1].isdigit() or not 1 <= int(bulgeh_n[-1]) <= 3:
                raise SystemExit("--stretch ...:bulgeh=N takes 1 to 3 (the new section's zone grown N cells up and N "
                                 "down through the hull's middle layer: bulge.py)")
            if not zones:
                raise SystemExit("--stretch ...:bulgeh=N needs a zone in the new section (zone=...)")
            out["bulgeh"] = int(bulgeh_n[-1])
        if ranges:
            out["ranges"] = ranges
        if deck_n:
            if not deck_n[-1].isdigit() or not 0 <= int(deck_n[-1]) <= 4:
                raise SystemExit("--stretch ...:decks=N takes 0 to 4 (whole new decks on top: decks.py)")
            out["decks"] = int(deck_n[-1])
        if deck_z:                                        # the new deck's rooms (deckrooms.py)
            from . import deckrooms
            bad = [z for z in deck_z if z not in deckrooms.ZONES]
            if bad or not out.get("decks"):
                raise SystemExit("--stretch ...:deckzones=A+B zones the new deck (decks=N needed; zones: %s)"
                                 % ", ".join(deckrooms.ZONES))
            out["deckzones"] = deck_z
        if prop:
            if not (moulded and fit):
                raise SystemExit("--stretch ...:prop grows to fit in the source's proportions: it needs :moulded:fit")
            out["prop"] = True
        if floors:
            if floors[-1] not in ("fill", "copy"):
                raise SystemExit("--stretch ...:floor= takes fill (the design's floor block, conveyors rejoined at "
                                 "build) or copy (the cut's conveyors repeated)")
            out["floor"] = floors[-1]
        if runs:
            if runs[-1] not in ("auto", "carry", "profile"):
                raise SystemExit("--stretch ...:runs= takes auto (carry the hull's runs ahead of the cut when sun blocks "
                                 "are added), carry or profile (repeat the cut face's armour)")
            out["runs"] = runs[-1]
        if enclosure:
            only = [z for z in enclosure[-1].split("+") if z]
            if enclosure[-1] in ("open", "enclosed"):
                out["rooms"] = enclosure[-1]
            elif only and all(z in zones for z in only):   # rooms=office: only those zones walled (the rest open)
                out["rooms"], out["enclose"] = "enclosed", only
            else:
                raise SystemExit("--stretch ...:rooms= takes open (the new section's zones open to the hall), "
                                 "enclosed (each walled, a door where the walk crosses) or zone names joined by + "
                                 "(only those walled), e.g. zone=galley+farm+office:rooms=office")
        if walls:
            if walls[-1] not in ("side", "across"):
                raise SystemExit("--stretch ...:walls= takes side (a walled zone is a room beside the corridor, the "
                                 "default) or across (bulkheads across the section, a door each end)")
            out["walls"] = walls[-1]
        if smooths:                                       # the grown skin's smoothness (bulge.py: the Lormar's fit)
            if not smooths[-1].isdigit() or not 0 <= int(smooths[-1]) <= 3:
                raise SystemExit("--stretch ...:smooth=N takes 0 to 3 (the skin a bulge or a widened cockpit grows: 0 "
                                 "copies and cubes as before; 2 the default; from 1 the gaps fitted to the swept skin, the ends' "
                                 "chamfers N cells along a cell of step, 2 the 1:2 pieces; the nose widened with the "
                                 "cockpit)")
            out["smooth"] = int(smooths[-1])
        if fair_:
            out["fair"] = True
        if drops:
            dl_ = []
            for d_ in drops:
                t_, _, pl_ = d_.partition("@")
                pl_ = [x for x in pl_.split("+") if x]
                if not t_ or not pl_ or not fair_ or any(x not in ("top", "bottom", "sides", "ends") for x in pl_):
                    raise SystemExit("--stretch ...:drop=TYPE@PLACES takes a block type (Searchlight, CameraBlock ...) and "
                                     "the surfaces its blocks face out of, top, bottom, sides or ends joined by +, with "
                                     ":fair (the fittings taken out, their cells the skin's run: fair.py)")
                dl_.append((t_, pl_))
            out["drop"] = dl_
        if levels:                                        # living zones floored to the walk's level (stretch._level_zones)
            if levels[-1] != "walk" or not zones:
                raise SystemExit("--stretch ...:level=walk floors the new section's living zones to the walk's level "
                                 "(a cut through a two-level space); it needs zones (zone=...)")
            out["level"] = "walk"
        if inner:                                         # the new section's interior (stretch._make_one)
            if inner[-1] not in ("void", "fill", "open"):
                raise SystemExit("--stretch ...:interior= takes void (filler left out: dead space, the default), fill "
                                 "(the cut's filler repeated) or open (the zones opened out to the hull's skin on the "
                                 "walk's level: stretch._open_interior; walled zones walls=across)")
            if inner[-1] == "open" and not zones:
                raise SystemExit("--stretch ...:interior=open needs zones (zone=...)")
            out["interior"] = inner[-1]
        if axes:
            a_ = axes[-1].strip().lower()
            if len(a_) != 2 or a_[0] not in "xyz" or a_[1] not in "+-":
                raise SystemExit("--stretch ...:axis= takes an axis of the main grid and the way it grows: x+, x-, y+, "
                                 "y-, z+ or z- (default: the ship's length, forward)")
            out["axis"] = a_
        if mirrors:
            if mirrors[-1] not in ("both", "one"):
                raise SystemExit("--stretch ...:mirror= takes both (a cut on the design's mirrored axis made on the "
                                 "other side too: the default there) or one (this side only)")
            out["mirror"] = mirrors[-1]
        if widen:
            if widen[-1] not in ("0", "1"):
                raise SystemExit("--stretch ...:widen= takes 1 (side rooms fill the hull's notch beside them, both "
                                 "sides: the default) or 0 (the outline kept)")
            out["widen"] = int(widen[-1])
        if zones:
            if not moulded:
                raise SystemExit("--stretch ...:zone=Z needs :moulded (the new section's rooms are zoned)")
            out["zone"] = zones
        return out
    except ValueError:
        raise SystemExit("--stretch takes AT:CELLS[:moulded[:fit=N|:fixed]], e.g. auto:2, 0.5:3, 50%%:2 or "
                         "auto:3:moulded (got %r)" % text)


def _off_rows(res):
    """Pieces a build placed off their preferred place where a longer hull may help (Site.warn_off warnings that
    name :fit), machines no conveyor route reached (worked by hand), and targets left short."""
    import re
    n = 0
    for stage, what in res.get("log") or []:
        # a machine a conveyor route didn't reach (worked by hand) counts too: a longer section gives the router
        # other ways round (the III variant's irrigation at 5 cells, on the network at 6)
        if stage == "note" and ("no conveyor route to the main network" in what
                                or "no conveyor route through the hull's inside" in what):
            n += 1
            continue
        m = re.match(r"target .*: source [0-9.]+, wanted ([0-9.]+), built ([0-9.]+)$", what) if stage == "note" else None
        if m and float(m.group(2)) < float(m.group(1)):    # a target short (a cabin's bathroom with no room): a longer
            n += int(round(float(m.group(1)) - float(m.group(2))))   # section may give it room
            continue
        if stage != "warning" or ":fit" not in what:
            continue                                      # only what a longer hull can help
        m = re.search(r": (\d+) of \d+ off their preferred place", what)
        if m:
            n += int(m.group(1))
    return n


def build(src, fidelity=1.0, seed=1, stage_fidelity=None, targets=None, symmetric=True, auto=(), check=False,
          compare=True, blocks=None, placement=None, stretch=None, grow=None, keep=(), trace_level=None, trace_file=None,
          trace_echo=False):
    """trace_level: the build trace (trace.py): None leaves it as it is (GEN_TRACE, or a caller's start)."""
    from . import trace
    if trace_level is not None:
        trace.start(trace_level, trace_file, trace_echo)
    try:
        trace.t(1, "build", "%s (fidelity %.2f, stretch %s, grow %s)", src, fidelity, stretch, grow)
        return _build_fit(src, fidelity, seed, stage_fidelity, targets, symmetric, auto, check, compare, blocks,
                          placement, stretch, grow, keep)
    finally:
        if trace_level is not None:
            trace.stop()


def _build_fit(src, fidelity=1.0, seed=1, stage_fidelity=None, targets=None, symmetric=True, auto=(), check=False,
               compare=True, blocks=None, placement=None, stretch=None, grow=None, keep=()):
    """One build; a moulded stretch with :fit (stretch_arg) retries a station longer while pieces land off their
    preferred place, and keeps the first that has none (else the shortest with the fewest)."""
    if not (stretch and stretch.get("fit")):
        return _build(src, fidelity, seed, stage_fidelity, targets, symmetric, auto, check, compare, blocks,
                      placement, stretch, grow, keep)
    if stretch.get("prop"):
        return _build_prop(src, fidelity, seed, stage_fidelity, targets, symmetric, auto, check, compare, blocks,
                           placement, stretch, grow, keep)
    best, tried, stale = None, [], 0
    from . import stretch as stretch_mod
    lo = stretch_mod.min_cells(with_cabins(stretch, auto)[0])     # (with the complement's cabins: at most)
    raised = lo > stretch["by"]
    if raised:                               # its zones and their bulkheads need more: start there
        tried.append("started at %d cells: its zones and their bulkheads need them" % lo)
        stretch = dict(stretch, by=lo)
    for extra in range(stretch["fit"] + 1):
        s = dict(stretch, by=stretch["by"] + extra)
        from . import trace
        trace.t(1, "fit", "stretch-to-fit: building at %d cells (%d of %d tries)", s["by"], extra + 1, stretch["fit"] + 1)
        r = _build(src, fidelity, seed, stage_fidelity, targets, symmetric, auto, check, compare, blocks, placement,
                   s, grow, keep)
        if r.get("status") != "built":
            if best is None and extra == 0:
                return r
            continue
        off = _off_rows(r)
        tried.append("%d cells: %d off" % (s["by"], off))
        if best is None or off < best[0]:
            best, stale = (off, r, s["by"]), 0
        else:
            stale += 1
        trace.t(1, "fit", "%d cells: %d pieces off their preferred place (best %d at %d cells)", s["by"], off, best[0], best[2])
        if off == 0:
            break
        if stale >= FIT_PATIENCE:                         # longer hulls stopped helping: what's left isn't length's
            tried.append("stopped: %d longer tries in a row no better" % stale)
            break
    off, r, by = best
    if by != stretch["by"] or len(tried) > 1 or raised:
        r["stretch"] = (r.get("stretch") or "") + "; fitted to the preferred places: %d cells (%s)%s" % (
            by, ", ".join(tried), "" if off == 0 else ", still %d off at the most it may grow" % off)
    return r


def hull_dims(design):
    """(length, width, the left-right axis as "x+" ...) of the main grid's blocks, in cells along the ship's axes."""
    import numpy as np
    from .analyze.shell import ship_axes
    from .stages.skin import cells_of
    main = next((g["index"] for g in design["grids"] if g["role"] == "main"), 0)
    f, u, r = ship_axes(design["plan"]["frame"])
    pts = np.array([c for a in design["anchors"] if a["grid"] == main for c in cells_of(a)], float)
    span = pts.max(axis=0) - pts.min(axis=0) + 1
    fi, ri = int(np.argmax(np.abs(f))), int(np.argmax(np.abs(r)))
    return float(span[fi]), float(span[ri]), "xyz"[ri] + "+"


def hull_height(design):
    """The main grid's height in cells along the ship's up axis (its hull: armour and walls, not masts or turrets)."""
    import numpy as np
    from .analyze.shell import ship_axes
    from .stages.furnish import lib
    from .stages.skin import cells_of
    main = next((g["index"] for g in design["grids"] if g["role"] == "main"), 0)
    u = ship_axes(design["plan"]["frame"])[1]
    ui = int(np.argmax(np.abs(u)))
    hull = {"light armour", "heavy armour", "armour panels", "walls and pillars", "windows"}
    pts = np.array([c for a in design["anchors"] if a["grid"] == main and lib().get(a["key"], {}).get("family") in hull
                    for c in cells_of(a)], float)
    return float(pts[:, ui].max() - pts[:, ui].min() + 1) if len(pts) else 1.0


def _build_prop(src, fidelity, seed, stage_fidelity, targets, symmetric, auto, check, compare, blocks, placement,
                stretch, grow, keep):
    """Grow to fit in the source's proportions (the owner, 2026-11-17: "length, width and height all aim for roughly
    the same hull size ratio"): each try lengthens (the stretch's cut, its zones) or widens (the best cut along the
    left-right axis, mirrored: a cell each side), whichever lags the source's length-to-width ratio more, until no
    piece is off its preferred place or FIT_PATIENCE tries in a row are no better. Height, by whole decks, isn't built
    yet. A hull that can't be widened grows in length alone (said so)."""
    from . import stretch as stretch_mod
    from .decks import DECK
    L0, W0, lr = hull_dims(design_mod.cached(src)[0])
    H0 = hull_height(design_mod.cached(src)[0])
    bL = max(int(stretch["by"]), stretch_mod.min_cells(with_cabins(stretch, auto)[0]), 1)
    bW, can_widen, tried, best, stale = 0, True, [], None, 0
    nD, can_deck = int(stretch.get("decks") or 0), True
    def step():                                           # the axis lagging the proportions most grows
        nonlocal bL, bW, nD
        rl, rw, rh = (L0 + bL) / L0, (W0 + 2 * bW) / W0, (H0 + DECK * nD) / H0
        if can_deck and rh <= min(rl, rw) and abs(rh + DECK / H0 - rl) < abs(rh - rl):
            nD += 1                                       # height lags most, and a deck brings it closer
        elif can_widen and rw < rl:
            bW += 1
        else:
            bL += 1
    built, r = 0, None
    while built < int(stretch["fit"]) + 2:
        s = dict(stretch, by=bL, wide=bW, wide_axis=lr, decks=nD)
        r = _build(src, fidelity, seed, stage_fidelity, targets, symmetric, auto, check, compare, blocks, placement,
                   s, grow, keep)
        if r.get("status") != "built":
            # a deck or a widening no cut keeps whole: that axis is done; the next step chosen again (not counted)
            if nD and can_deck and r.get("status") == "cant" and (r.get("message") or "").startswith("a new deck:"):
                tried.append("%d deck%s more: %s" % (nD, "" if nD == 1 else "s", (r.get("message") or "")[:160]))
                can_deck, nD = False, nD - 1
                step()
                continue
            if bW and can_widen and r.get("status") == "cant":
                tried.append("widening +%d a side: %s" % (bW, (r.get("message") or "")[:160]))
                can_widen, bW = False, bW - 1
                step()
                continue
            if best is None and built == 0:
                return r
            break
        built += 1
        off = _off_rows(r)
        tried.append("%d long, %d a side wider, %d deck%s more: %d off" % (bL, bW, nD, "" if nD == 1 else "s", off))
        if best is None or off < best[0]:
            best, stale = (off, r, bL, bW, nD), 0
        else:
            stale += 1
        if off == 0 or stale >= FIT_PATIENCE:
            break
        step()
    if best is None:
        return r
    off, r, bL, bW, nD = best
    r["stretch"] = (r.get("stretch") or "") + "; grown to fit in the source's proportions (length %g, width %g, " \
        "height %g cells): %d cells longer, %d wider, %d deck%s more (%s)%s" % (
            L0, W0, H0, bL, 2 * bW, nD, "" if nD == 1 else "s", ", ".join(tried),
                                             "" if can_widen else "; it can't be widened: no cut across keeps what a "
                                             "stretch must")
    return r


def grow_arg(text):
    """--grow FLOOR[:SIDE[:SYMMETRY[:TWIN[:ZONE]]]] -> {"floor", "side", "symmetry", "twin", "zone"} (None without it)."""
    if not text:
        return None
    bits = text.split(":")
    try:
        spec = {"floor": int(bits[0])}
    except ValueError:
        raise SystemExit("--grow takes FLOOR[:SIDE[:SYMMETRY[:TWIN]]], e.g. 6, 6:starboard, 6:auto:none, 6:auto:mirror:spare:galley (got %r)" % text)
    for key, v in zip(("side", "symmetry", "twin", "zone", "how"), bits[1:]):
        spec[key] = v or ({"twin": "spare", "zone": None, "symmetry": "none", "how": "bolted"}.get(key, "auto"))
    return spec


KEEP = ("accel", "power", "storage", "h2", "solar")


def keep_targets(original, grown_src, keep):
    """Targets that keep the original design's ratios on a grown or stretched one (the III branch's growth rules as
    knobs: growth.py there): its acceleration in every direction it has thrust, and power, storage, hydrogen and solar
    panels scaled by the mass. Absolute ("=value"), so they hold against the original, not the heavier result."""
    from .stages import systems
    d0, _ = design_mod.cached(original)
    d1, _ = design_mod.cached(grown_src)
    s0, s1 = systems.measure(d0, d0["anchors"]), systems.measure(d1, d1["anchors"])
    ratio = s1["mass"] / max(s0["mass"], 1.0)
    out = {}
    for k in keep:
        if k == "accel":
            out.update({t: "=%.4f" % v for t, v in s0.items() if t.startswith("accel.") and v > 0})
        elif k in ("power", "storage", "h2"):
            if s0.get(k):
                out[k] = "=%.4f" % (s0[k] * ratio)
        elif k == "solar":
            if s0.get("solar panels"):
                # in quads, as the III places them (top and bottom, both sides)
                n = s0["solar panels"] * ratio
                out["solar panels"] = "=%d" % (4 * int(-(-n // 4)))
        else:
            raise ValueError("--keep takes %s (got %r)" % (", ".join(KEEP), k))
    return out, ratio


def _build(src, fidelity=1.0, seed=1, stage_fidelity=None, targets=None, symmetric=True, auto=(), check=False,
           compare=True, blocks=None, placement=None, stretch=None, grow=None, keep=(), _bay=None):
    """One build. _bay: the carrier's bay stretch make_room asked for (this build is its second run: no other)."""
    t = time.time()
    original, note = src, None
    have_pods = 0
    if stretch and (complement_cabins(auto) or cryo_room(auto)):   # (the design's cabins and pods count against them)
        from .analyze.passes import berthing as _berthing
        from .stages import furnish as _fm
        d0 = design_mod.cached(src)[0]
        have_cabins = _berthing.cabins_of_design(d0)
        have_pods = sum(1 for a in d0["anchors"] if _fm.counts_as(a, "cryo pods"))
    else:
        have_cabins = 0
    stretch, cabin_note = with_cabins(stretch, auto, have_cabins, have_pods)   # the complement's cabins: walled side rooms
    bay_skipped, rooms_stretch = [], 0
    if stretch:
        from . import stretch as stretch_mod
        # the main stretch (by cells at its cut), then the machinery bay (bay cells at the best cut through
        # machinery: dead space for batteries, tanks, reactors)
        from .stages.furnish import SUN as _SUN
        if any(k_ in _SUN for k_ in (targets or {})):       # sun blocks asked: their rows' runs carry through the cut
            stretch = dict(stretch, sun=True)
        # a compartment cut into the hull (--grow ...:hull, an airlock) needs the hull's thickness beside the walk: the
        # new section's interior filled, unless the request says (stretch.py: void by default, open space)
        hull_grow = any((g or {}).get("how") == "hull" for g in (grow if isinstance(grow, list) else [grow] if grow else []))
        if hull_grow and stretch.get("moulded") and not stretch.get("interior"):
            stretch = dict(stretch, interior="fill")
        wide = int(stretch.get("wide") or 0)             # grown to fit in proportion: widened first (_build_fit)
        cut_keys = ("decks", "wide", "wide_axis", "prop", "bulge", "bulgeh", "cockpit", "deckzones", "then", "smooth", "ranges",
                    "manual", "fair", "drop")
        parts_ = [stretch] + list(stretch.get("then") or [])       # (several stretches: "A | B", stretch_arg)
        steps = ([{"at": "auto", "by": wide, "moulded": True, "axis": stretch["wide_axis"]}] if wide else []) + [
            dict({kk: v for kk, v in p_.items() if kk not in cut_keys}, sun=stretch.get("sun"),
                 interior=p_.get("interior") or stretch.get("interior"), source_station=len(parts_) > 1)
            for p_ in parts_ if int(p_.get("by") or 0) > 0] + (
            [{"at": "bay", "by": int(stretch["bay"]), "moulded": True}] if int(stretch.get("bay") or 0) > 0 else [])
        for st_ in steps:                                 # (None values dropped: the stretch's own defaults)
            for kk in [kk for kk, v in st_.items() if v is None or v is False and kk == "source_station"]:
                del st_[kk]
        notes, cuts_done = [], []
        for p_ in parts_:                                 # each stretch's zone bulged out, before any deck (bulge.py)
            # (the production zone, else every zone of this stretch: its section bulged as one)
            z_ = "production" if "production" in (p_.get("zone") or []) else "+".join(p_.get("zone") or [])
            from .bulge import SMOOTH as _SM
            sm_ = int(p_.get("smooth", stretch.get("smooth", _SM)))  # (each stretch's own, else the main one's)
            if int(p_.get("bulge") or 0) > 0:
                steps += [{"bulge": int(p_["bulge"]), "bulge_zone": z_, "smooth": sm_}]
            if int(p_.get("bulgeh") or 0) > 0:          # and up and down (the owner, 2026-11-18: 1 up + 1 down)
                steps += [{"bulge": int(p_["bulgeh"]), "bulge_zone": z_, "axis": "height", "smooth": sm_}]
            for r_ in p_.get("ranges") or []:           # a station range, through the hull's middle (bulge.py)
                steps += [dict({"bulge": r_["by"], "bulge_zone": "", "range": r_["stations"], "smooth": sm_},
                               **({"axis": "height"} if r_["axis"] == "height" else {}))]
        manual_ = list(stretch.get("manual") or [])

        def manual_at(after):                             # (the request's manual steps after that step)
            return [{"manual": m_} for m_ in manual_ if m_["after"] == after]
        n_cuts = sum(1 for st_ in steps if "at" in st_)
        steps[n_cuts:n_cuts] = manual_at("stretch")      # (after the stretches, before the bay and the bulges)
        steps += manual_at("bulge")
        if int(stretch.get("cockpit") or 0) > 0:         # the cockpit's room widened (the owner: crew stations)
            from .bulge import SMOOTH as _SM
            steps += [{"cockpit": int(stretch["cockpit"]), "smooth": int(stretch.get("smooth", _SM))}]
        steps += manual_at("cockpit")
        steps += [{"decks": int(stretch["decks"]), "deckzones": stretch.get("deckzones") or []}] if int(
            stretch.get("decks") or 0) > 0 else []
        steps += manual_at("decks")
        if any(p_.get("fair") for p_ in parts_):          # the grown skin faired, last (fair.py)
            steps += [{"fair": True, "drop": [d_ for p_ in parts_ for d_ in p_.get("drop") or []]}]
        src0 = src                                        # (the chain's source: its own skin shapes and seams)
        for i, spec in enumerate(steps):
            if spec.get("manual"):                        # a manual step, as in build mode (_manual_step)
                try:
                    src = "file:" + _apply_manual(src, spec["manual"], notes)
                except (OSError, ValueError, KeyError, StopIteration) as e:
                    return {"name": src, "src": src, "status": "cant", "message": "a manual step: %s" % e,
                            "stages": {}, "anchors": 0}
                continue
            if spec.get("fair"):
                from . import fair as fair_mod
                try:
                    path, n = fair_mod.fair(src, orig=src0, drop=spec.get("drop") or ())
                except (ValueError, OSError) as e:
                    return {"name": src, "src": src, "status": "cant", "message": "the fairing: %s" % e, "stages": {},
                            "anchors": 0}
                notes.append(n)
                src = "file:" + path
                continue
            if spec.get("cockpit"):
                from . import bulge as bulge_mod
                try:
                    path, n = bulge_mod.cockpit(src, spec["cockpit"], smooth=spec["smooth"])
                except ValueError as e:
                    return {"name": src, "src": src, "status": "cant", "message": "the cockpit: %s" % e, "stages": {},
                            "anchors": 0}
                notes.append(n)
                src = "file:" + path
                continue
            if spec.get("bulge"):
                from . import bulge as bulge_mod
                rng = None
                if spec.get("range"):                     # the source's stations, past the cuts (as a station is)
                    rng = []
                    for t_ in spec["range"]:
                        for ax0, t0, by0, k0, s0 in cuts_done:
                            if ax0 == "" and (t_ - t0) * s0 > 0:
                                t_ += by0 * s0
                        rng.append(t_)
                try:
                    path, n = bulge_mod.bulge(src, spec["bulge_zone"] or None, spec["bulge"],
                                              axis=spec.get("axis", "width"), smooth=spec["smooth"], stations=rng)
                except ValueError as e:
                    return {"name": src, "src": src, "status": "cant", "message": "the bulge: %s" % e, "stages": {},
                            "anchors": 0}
                notes.append(n)
                src = "file:" + path
                continue
            if spec.get("decks"):                         # whole new decks on top (decks.py)
                from . import decks as decks_mod
                try:
                    path, n = decks_mod.deck(src, spec["decks"])
                    if spec.get("deckzones"):                 # its rooms (deckrooms.py)
                        from . import deckrooms
                        path, _, n_z = deckrooms.zone(path, spec["deckzones"])
                        n += "; " + n_z
                except ValueError as e:
                    return {"name": src, "src": src, "status": "cant", "message": "a new deck: %s" % e, "stages": {},
                            "anchors": 0}
                notes.append(n)
                src = "file:" + path
                try:                                      # the compartments the decks added (joined: none)
                    import json as _json
                    rooms_stretch += int(_json.load(open(os.path.join(os.path.dirname(path), "stretch.json"),
                                                         encoding="utf-8")).get("deck_rooms") or 0)
                except (OSError, ValueError):
                    pass
                continue
            spec = dict(spec)
            if spec.pop("source_station", False) and str(spec.get("at", "")).lstrip("-").isdigit():
                t_ = int(spec["at"])                      # a station on the source's hull: past the earlier cuts
                for ax0, t0, by0, k0, s0 in cuts_done:     # (the cells on the moving side of a cut moved on; cuts
                    if ax0 == (spec.get("axis") or "")[:1] and (t_ - t0) * s0 > 0:   # along the same axis)
                        t_ += by0 * s0
                spec["at"] = str(t_)
            info_ = {}
            try:
                path, n = stretch_mod.make(src, spec, info=info_)
                cuts_done += [((spec.get("axis") or "")[:1],) + tuple(c_) for c_ in info_.get("cuts") or []]
            except ValueError as e:
                if spec["at"] == "bay" and "no slice" in str(e):
                    # a bay that can't grow is skipped, said so (the build goes on: machinery in rooms may take it)
                    bay_skipped.append(str(e))
                    continue
                return {"name": src, "src": src, "status": "cant", "message": str(e), "stages": {}, "anchors": 0}
            notes.append(("the machinery bay: " if spec["at"] == "bay" else "") + n)
            src = "file:" + path
            try:                                            # zones walled into rooms of their own
                import json as _json
                rooms_stretch += int(_json.load(open(os.path.join(os.path.dirname(path), "stretch.json"),
                                                     encoding="utf-8")).get("rooms_added") or 0)
            except (OSError, ValueError):
                pass
        note = "; then ".join(notes) or None
    grown, rooms_added = None, 0
    grows = [g for g in (grow if isinstance(grow, list) else [grow] if grow else []) if g]
    airlock_grow(grows, auto)
    if grows:
        from . import grow as grow_mod
        notes_g = []
        for g in grows:                                    # one compartment after another (galley, then farm ...)
            try:
                path, n, added = grow_mod.make(src, g)
            except ValueError as e:
                z = g.get("zone") or "spare"
                fixes = [{"label": "Drop the %s compartment" % z, "patch": {"drop_grow": g.get("zone")},
                          "cli": "(leave out --grow ...%s)" % z, "recommended": not (stretch and stretch.get("moulded"))}]
                if g.get("zone"):
                    fixes.insert(0, {"label": "Make the stretch's new section the %s instead (no compartment bolted on)"
                                     % z, "patch": {"drop_grow": g.get("zone"), "stretch_zone": z},
                                     "cli": "--stretch AT:CELLS:moulded:zone=%s (and leave out --grow)" % z,
                                     "recommended": True})
                return {"name": src, "src": src, "status": "cant", "fixes": fixes, "stages": {}, "anchors": 0,
                        "message": "can't grow the %s compartment: %s" % (z, e)}
            notes_g.append(n)
            rooms_added += added
            src = "file:" + path
        grown = "; then ".join(notes_g)
    sorted_ = None
    if "layout:sort" in (auto or ()):                      # Auto-sort layout (autosort.py): rooms standing against the
        from . import autosort, edit                       # layout of the design this ship came from are moved first
        knobs = [x.split(":", 1)[1] for x in auto if x.startswith("layout:") and "=" in x]
        sorted_ = autosort.plan(src, base=autosort.root_of(src), allow=knobs,
                                enclose="layout:no-enclose" not in auto)      # (a knob: zones aren't walled in)
        if sorted_["edits"]:
            src = "file:" + edit.apply(src, sorted_["edits"])[0]
    kept = None
    if keep and src != original:
        extra, ratio = keep_targets(original, src, keep)
        targets = dict(extra, **(targets or {}))           # the user's own targets win
        kept = "kept the original's ratios on a %.0f %% heavier hull: %s" % (100 * (ratio - 1), ", ".join(
            "%s %s" % kv for kv in extra.items()))
    d, out_dir = design_mod.cached(src)
    res = {"name": d["name"], "src": src, "design_seconds": round(time.time() - t, 1), "stages": d["stages"],
           "anchors": len(d["anchors"])}
    request0 = (targets, auto, stage_fidelity)              # (the output's tag: the whole request)
    targets, auto_main, stage_main, crafts, bad = grid_split(d, targets, auto, stage_fidelity)
    if bad:
        res.update(status="cant", message="; ".join(bad))
        return res
    comp, comp_notes = complement_targets(d, auto_main, targets)      # the crew and passengers asked for: facility targets
    if comp:
        targets = dict(comp, **(targets or {}))
    comp_notes += [cabin_note] if cabin_note else []
    deck_z = (stretch or {}).get("deckzones") or [] if isinstance(stretch, dict) else []
    if deck_z:                                             # the deck's rooms' kits (deckrooms.ADDS): the request's win
        from . import deckrooms
        adds = deckrooms.adds(deck_z)
        targets = dict(adds, **(targets or {}))
        comp_notes.append("the deck's rooms ask for: " + ", ".join("%s %s" % kv for kv in sorted(adds.items())))
    if comp or comp_notes:
        parts = (["targets from it: " + ", ".join("%s %s" % kv for kv in sorted(comp.items()))] if comp else []) + comp_notes
        res["complement"] = "; ".join(parts)
    if sorted_ is not None:
        res["layout"] = {k: sorted_[k] for k in ("moved", "left", "before", "after")}
    if note:
        res["stretch"] = note
    if grown:
        res["grow"] = grown
    if kept:
        res["keep"] = kept
    try:
        xml, log, warnings, info = engine.build(d, fidelity, seed, stage_main, targets, symmetric, auto_main, blocks,
                                                placement)
    except engine.NotReleasable as e:
        res.update(status="cant", message=str(e))
        return res
    except engine.TargetsUnmet as e:
        res.update(status="paused", report=e.report["lines"], options=e.report["options"],
                   fixes=e.report.get("fixes") or [],
                   allow=e.report.get("allow") or [], stages_suggested=e.report.get("stages") or {})
        return res
    craft_rows = []
    if crafts:                                            # the docked craft named by the request: each built on its own
        roots = docked_roots(d)
        mr = make_room(src, d, crafts, info.get("anchors") or d["anchors"], fidelity, stage_main, seed, symmetric,
                       auto, blocks, placement, out_dir, stretch_ok=not stretch and not grow and not _bay)
        if mr["status"] == "stretch":
            # mirrored first where the axis is (the hull grows alike on both sides), else on the craft's side only
            for mirror_ in ("both", "one"):
                spec_ = dict(mr["spec"], mirror=mirror_)
                r2 = _build(original, fidelity, seed, request0[2], request0[0], symmetric, request0[1], check, compare,
                            blocks, placement, spec_, grow, keep, _bay=mr)
                if r2.get("status") != "cant":
                    break
            if r2.get("status") == "cant":
                res.update(status="paused", fixes=[], allow=[], stages_suggested={}, options=[], report=[
                    "%s is short of its targets with the carrier's hull kept (%s), and the bay can't be stretched for "
                    "it (+%d cells along %s at %s): %s" % (mr["who"], mr["short"], mr["spec"]["by"], mr["spec"]["axis"],
                                                         mr["spec"]["at"], r2.get("message"))])
                return res
            if r2.get("status") == "built":
                ax_, t_ = mr["spec"]["axis"], int(mr["spec"]["at"])
                r2["crafts"] = ["the carrier's bay stretched for %s (short of its targets with the carrier's hull kept: "
                                "%s): +%d cell%s along %s, cut between cells %d and %d%s" % (
                                    mr["who"], mr["short"], mr["spec"]["by"], "" if mr["spec"]["by"] == 1 else "s", ax_,
                                    t_, t_ + (1 if ax_.endswith("+") else -1),
                                    "" if spec_.get("mirror") == "both" else ", on the craft's side only (mirrored, it "
                                    "broke what a stretch must keep)")] + (r2.get("crafts") or [])
            return r2
        if mr["status"] == "cant":
            res.update(status="cant", message=mr["message"])
            return res
        if mr["status"] == "paused":
            res.update(status="paused", report=mr["report"], options=mr.get("options") or [], fixes=[], allow=[],
                       stages_suggested={})
            return res
        if mr["moved"]:
            gone = {(a["grid"], a["key"], tuple(a["min"])) for a in mr["moved"]}
            d2 = dict(d, anchors=[a for a in d["anchors"] if (a["grid"], a["key"], tuple(a["min"])) not in gone])
            had = systems.measure(d, info.get("anchors") or d["anchors"])
            want_ = systems.targets(d, targets) if targets else {}
            back = {k: ("=%.4f" % (want_[k][1] if k in want_ else had[k])).rstrip("0").rstrip(".") for k in mr["kinds"]}
            try:
                # a moved machine replaces one block: placed unpaired (unless the request sets machinery's mirroring)
                sym_ = () if any(x.startswith("sym:machinery=") for x in auto_main) else ("sym:machinery=none",)
                from .clearance import kind_of             # each moved machine placed again as that block, in full
                sym_ += tuple("move:%s=%s" % (kind_of(x), x["key"]) for x in mr["moved"])
                xml, log2, warnings2, info = engine.build(d2, fidelity, seed, stage_main, dict(targets or {}, **back),
                                                          symmetric, tuple(auto_main) + sym_, blocks, placement,
                                                          keep_out={"frame": mr["frame"], "boxes": mr["keep_carrier"],
                                                                    "eids": mr["eids"]})
            except engine.TargetsUnmet as e:
                res.update(status="paused", fixes=[], allow=[], stages_suggested={}, options=e.report["options"],
                           report=["moving the carrier's machinery out of the docked craft's way: " + x
                                   for x in e.report["lines"]])
                return res
            log = list(log2) + [("craft", "the carrier built again without the machinery in the craft's way: %s"
                                 % ", ".join("%s %s" % kv for kv in back.items()))]
            warnings = list(warnings2)
            now_ = systems.measure(d2, info.get("anchors") or [])
            for k, spec in back.items():
                want_k = float(spec[1:])
                if now_.get(k, 0) < want_k * 0.999:
                    text = ("machinery moved out of the docked craft's way: %s found no new place in the carrier (%.4g of "
                            "%.4g); a lower fidelity for the carrier's placement, a machinery bay (--bay N), or a lower "
                            "target for the craft" % (k, now_.get(k, 0), want_k))
                    warnings.append({"what": "machinery moved", "text": text, "note": None, "fixes": []})
                    log = list(log) + [("warning", text)]
        for c in mr["crafts"]:
            xml = splice(xml, roots[c["grid"]], c["xml"])
            log = list(log) + c["log"]
            warnings = list(warnings) + c["warnings"]
            craft_rows += c.get("targets") or []
        if mr["removed"]:
            xml = remove_blocks(xml, mr["removed"])
        warnings = list(warnings) + mr["warnings"]
        log = list(log) + [("warning", w["text"]) for w in mr["warnings"]]
        res["crafts"] = ["grid %d (%s): built on its own%s" % (c["grid"], c["name"], "".join("; " + n_ for n_ in c["notes"]))
                         for c in mr["crafts"]] + mr["lines"]
    xml, ships_note = ship_complement(d, xml, auto)     # the ship complement: fewer docked craft, their names
    if ships_note:
        res["ships"] = ships_note
    dest = os.path.join(out_dir, tag_of(fidelity, request0[2], dict(request0[0] or {}, **(targets or {})), symmetric,
                                         request0[1], blocks, placement, seed))
    os.makedirs(dest, exist_ok=True)
    bp = os.path.join(dest, "bp.sbc")
    open(bp, "wb").write(xml)
    _carry_sidecars(src, dest)
    # a fix the request already has (the stretch's fit at that or more) isn't offered again
    have_fit = int((stretch or {}).get("fit") or 0) if (stretch or {}).get("moulded") else 0
    for w in warnings or []:
        w["fixes"] = [f for f in w.get("fixes") or []
                      if not ((f.get("patch") or {}).get("stretch", {}).get("fit") and have_fit >= f["patch"]["stretch"]["fit"])]
    if bay_skipped:
        text = ("machinery bay: skipped; everything else was built as set. The bay lengthens the hull through a "
                "section where machinery sits in enclosed space behind the walls, and this hull has no such section "
                "(its machinery stands against the rooms), so there's nothing to repeat. For more batteries, tanks "
                "or reactors, let machinery stand in rooms instead: Machinery in rooms (--machinery-rooms) and the "
                "host rooms it may use (--machinery-hosts)")
        log = list(log) + [("warning", text)]
        warnings = list(warnings) + [{"what": "machinery bay", "text": text, "note": None, "fixes": [
            {"label": "Drop the machinery bay", "patch": {"bay": 0, "bay_set": True}, "cli": "--bay 0",
             "recommended": True}]}]
    if sorted_ is not None:
        log = list(log) + [("layout", "auto-sort: %d against the layout, %d after" % (sorted_["before"], sorted_["after"]))] + [
            ("layout", t) for t in sorted_["moved"]] + [("warning", "layout: not moved: " + t) for t in sorted_["left"]]
        from .stages.adjust import fix
        for it in sorted_.get("items") or []:               # each room left where it is: the knobs and the growth
            floor = max(1, min(64, int(it.get("floor") or 6)))     # that would settle it, as fixes
            fixes = [fix("Allow %s on deck %d" % (it["kind"], it["deck"]), {"layout_allow": "%s=%d" % (it["kind"], it["deck"])},
                         '--auto "layout:%s=%d"' % (it["kind"], it["deck"]), True),
                     fix("Allow %s on any deck" % it["kind"], {"layout_allow": "%s=any" % it["kind"]},
                         '--auto "layout:%s=any"' % it["kind"]),
                     fix("Grow a %s compartment onto the hull (bolted on, %d cells of floor: a new room for it, to "
                         "furnish; the old one stays)" % (it["kind"], floor),
                         {"grow": {"floor": floor, "side": "auto", "symmetry": "none", "twin": "spare", "zone": it["kind"]}},
                         "--grow %d:auto:none:spare:%s" % (floor, it["kind"]))]
            warnings = list(warnings) + [{"what": "layout", "text": "not moved: " + it["text"], "note": None, "fixes": fixes}]
        warnings = list(warnings) + [{"what": "layout", "text": "not moved: " + t, "note": None, "fixes": []}
                                     for t in sorted_["left"] if t not in {i["text"] for i in sorted_.get("items") or []}]
    post = [m_ for m_ in ((stretch or {}).get("manual") or []) if m_["after"] == "build"]
    for m_ in post:                                       # manual steps on the built blueprint, before its checks
        mnotes = []
        bp = _apply_manual("file:" + bp, m_, mnotes)
        log = list(log) + [("note", t_) for t_ in mnotes]
    res.update(status="built", bp=bp, log=log, warnings=warnings, room_taken=info.get("room_taken", 0))
    if targets:
        want = systems.targets(d, targets)
        built = systems.measure_file(bp, d)
        res["targets"] = [{"target": k, "source": s, "wanted": w, "built": built.get(k)} for k, (s, w) in want.items()]
    if craft_rows:                                         # the docked craft's own targets, by grid
        res["targets"] = list(res.get("targets") or []) + craft_rows
    elif compare and not stretch and not grow:
        src_bp = design_mod.source_blueprint(src, os.path.join(out_dir, "source"))
        cats, diffs = verify.compare(bp, src_bp)
        res["verify"] = {c: list(v) for c, v in cats.items()}
        res["diffs"] = [list(x) for x in diffs[:15]]
    if compare and (stretch or grow or min([fidelity] + list((stage_fidelity or {}).values())) < 1.0):
        _, orig_dir = design_mod.cached(original)
        src_bp = design_mod.source_blueprint(original, os.path.join(orig_dir, "source"))
        from .stages.adjust import FACILITIES
        furnished = sum(max(0, (x["built"] or 0) - x["source"]) for x in res.get("targets") or [] if x["target"] in FACILITIES)
        furnished += int(res.get("room_taken") or 0)        # machinery in rooms, false walls: room floor taken
        ok, lines = verify.variant_check(bp, src_bp, grow=bool(stretch or grow), furnished=int(furnished),
                                         rooms_added=rooms_added + rooms_stretch)
        gl_ = grow if isinstance(grow, (list, tuple)) else [grow] if grow else []
        n_tank = max(sum(1 for g_ in gl_ if isinstance(g_, dict) and g_.get("tank")),
                     1 if "airlock:isolated" in (auto or ()) else 0)
        ok_n, lines_n, cut_n = verify.network_check(bp, src_bp, apart=[{"gas"}] * n_tank)   # (every machine joined;
        # an airlock's own tank and vent on a network of their own, as asked)
        res["variant"] = {"ok": ok and ok_n, "lines": lines + lines_n}
        res["networks"] = {"ok": ok_n, "cut_off": [{"block": s_, "at": list(c_), "kinds": k_} for s_, c_, k_ in cut_n]}
        if not ok_n:
            res["warnings"] = list(res.get("warnings") or []) + [{
                "what": "conveyor networks", "note": "the build's warnings above name why each found no route",
                "fixes": verify.network_fixes({"auto": auto, "stage_fidelity": stage_fidelity, "fidelity": fidelity,
                                               "stretch": stretch}),
                "text": "conveyor networks: %d block%s that need%s the conveyors cut off from the main network (%s). To "
                        "allow a route: the fixes below, or move %s" % (
                            len(cut_n), "" if len(cut_n) == 1 else "s", "s" if len(cut_n) == 1 else "",
                            ", ".join("%s at %s" % (s_, c_) for s_, c_, _ in cut_n[:6]),
                            "it" if len(cut_n) == 1 else "them")}]
    if check:
        good, text, problems = verify.check_bp(bp)
        if good is False:
            src_bp = design_mod.source_blueprint(src, os.path.join(out_dir, "source"))
            _, _, src_problems = verify.check_bp(src_bp)
            new = [p for p in problems if p not in src_problems]
            text = "%d problems" % len(problems) + (", all of them the source's own" if not new else
                                                    ", %d new: %s" % (len(new), "; ".join(new[:3])))
            good = not new
        res["check"] = {"ok": good, "text": text}
    res["seconds"] = round(time.time() - t, 1)
    return res


def blocks_arg(dlcs=None, style=None, layers=()):
    """The CLI's block preferences: --dlcs all|none|owned|ID,.. (none: base game only; owned: those the Steam user
    owns, dlcowned.py, as a list so the build's settings replay anywhere), --style S (the global layer),
    --style-at LAYER:NAME=S (a more specific layer: class, size, grid, family, purpose, type, block)."""
    spec = {}
    if dlcs:
        if dlcs == "owned":
            from . import dlcowned
            spec["dlcs"] = dlcowned.owned_ids()
        else:
            spec["dlcs"] = ("all" if dlcs == "all" else [] if dlcs == "none" else
                            [x.strip() for x in dlcs.split(",") if x.strip()])
    st = {}
    if style:
        st["global"] = style
    for x in layers:
        at, v = x.rsplit("=", 1)
        lv, name = at.split(":", 1)
        if lv not in blockstyle.LEVELS or lv == "global":
            raise SystemExit("error: --style-at takes a layer of %s, not %r" % (", ".join(blockstyle.LEVELS[1:]), lv))
        st.setdefault(lv, {})[name] = v
    if st:
        spec["style"] = st
    return spec or None


def placement_arg(access=(), visibility=(), ceiling=()):
    """The CLI's placement rules over their defaults: --access LAYER:NAME=RULE or global=RULE (the same for
    --visibility), e.g. --access type:Assembler=pathable:1/hidden --visibility style:dlc=visible; and the rooms'
    ceilings, --ceiling global=2 or ZONE=N (source: as built)."""
    from .stages import exposure, space
    if not access and not visibility and not ceiling:
        return None
    spec = exposure.defaults()
    if ceiling:
        c = dict(space.ceiling_default())
        for x in ceiling:
            z, v = x.split("=", 1)
            if z == "global":
                c["global"] = v
            else:
                c["zone"] = dict(c.get("zone") or {}, **{z: v})
        try:
            space.parse_ceiling(c)
        except ValueError as e:
            raise SystemExit("error: --ceiling: %s" % e)
        spec["ceiling"] = c
    for knob, items in (("access", access), ("visibility", visibility)):
        layers = dict(spec.get(knob) or {"global": "any"})
        for x in items:
            at, v = x.rsplit("=", 1)
            if at == "global":
                layers["global"] = v
                continue
            lv, name = at.split(":", 1)
            lv = {"grid size": "size", "grid role": "grid"}.get(lv, lv)
            if lv not in exposure.LEVELS or lv == "global":
                raise SystemExit("error: --%s takes global=RULE or LAYER:NAME=RULE (layers: %s)" % (knob, ", ".join(exposure.LEVELS[1:])))
            exposure.parse(v, knob)
            layers[lv] = dict(layers.get(lv) or {}, **{name: v})
        spec[knob] = layers
    return spec


def run(src, fidelity=1.0, seed=1, check=True, stage_fidelity=None, targets=None, symmetric=True, auto=(), blocks=None,
        placement=None, stretch=None, grow=None, keep=(), verbose=0, trace_file=None, chain=None):
    """chain: (chain id or None, parent generation, the chain's source): a built result is recorded as the next
    generation (chains.py: --from-chain, --chain)."""
    if verbose or trace_file:
        print("trace: %s (level %d)" % (trace_file or "build/generator/trace.log", max(verbose, 1)))
    from . import shared
    why = shared.cli_claim(src)                             # a shared instance: one build at a time, shown as running
    if why:
        sys.stderr.write("error: %s\n" % why)
        return 2
    try:
        r = build(src, fidelity, seed, stage_fidelity, targets, symmetric, auto, check=check, blocks=blocks,
                  placement=placement, stretch=stretch, grow=grow, keep=keep,
                  trace_level=max(verbose, 1) if (verbose or trace_file) else None, trace_file=trace_file,
                  trace_echo=bool(verbose))
    finally:
        shared.cli_release()
    request = {"src": src, "fidelity": fidelity, "seed": seed, "stages": stage_fidelity or {},
               "targets": targets or {}, "symmetric": symmetric, "auto": list(auto or ()), "blocks": blocks,
               "placement": placement, "stretch": stretch, "grow": grow, "check": check}
    if r["status"] != "built":                              # a shared instance's pages show why (shared.py)
        from . import shared
        shared.publish_build(request, r)
    if r["status"] == "cant" and not r.get("stages"):
        print("can't %s %s: %s" % ("grow" if grow and not stretch else "stretch", src, r["message"]))
        return 2
    print("%s: %d anchors (%s)" % (r["name"], r["anchors"], ", ".join("%s %d" % kv for kv in r["stages"].items() if kv[1])))
    if r["status"] == "cant":
        print("  can't build at fidelity %.2f: %s" % (fidelity, r["message"]))
        return 2
    if r["status"] == "paused":
        print("  paused: " + "\n  ".join(r["report"]))
        return 3
    if chain is not None and r.get("status") == "built":
        from . import chains
        c = chains.record(chain[0], chain[1], r["bp"], request,
                          chain[2] or src, name=r.get("name"), warnings=len(r.get("warnings") or []))
        r["bp"] = c["gens"][-1]["bp"]
        print("  chain      %s: generation %d (%s)" % (c["id"], c["gens"][-1]["n"], c["gens"][-1]["bp"]))
    else:
        c = None
    from . import shared
    if shared.publish_build(request, r, c):                # a shared instance: every page shows this build
        print("  shared     shown in the shared instance's pages")
    if r.get("stretch"):
        print("  stretch    " + r["stretch"])
    if r.get("complement"):
        print("  complement " + r["complement"])
    if r.get("ships"):
        print("  ships      " + r["ships"])
    for line in r.get("crafts") or []:
        print("  craft      " + line)
    if r.get("grow"):
        print("  grow       " + r["grow"])
    if r.get("keep"):
        print("  keep       " + r["keep"])
    for stage, what in r["log"]:
        print("  %-10s %s" % (stage, what))
    warned = sum(1 for stage, _ in r["log"] if stage == "warning")
    if warned:
        print("  %d placement warning%s above: pieces off their preferred place, with the knobs that would allow it"
              % (warned, "s" if warned > 1 else ""))
        for w in r.get("warnings") or []:
            if w["fixes"]:
                print("    fixes for %s:" % w["what"])
                for f in w["fixes"]:
                    print("      %s %s   %s" % ("*" if f["recommended"] else "-", f["label"], f["cli"]))
        if any(f["recommended"] for w in r.get("warnings") or [] for f in w["fixes"]):
            print("    (* recommended)")
    ok = True
    if "targets" in r:
        print("  targets (meeting targets changes the build: field matching against the source is skipped):")
        for x in r["targets"]:
            print("    %-16s source %.4g, wanted %.4g, built %.4g" % (x["target"], x["source"], x["wanted"], x["built"] or 0))
    if "verify" in r:
        m, n, pct = verify.summary({k: tuple(v) for k, v in r["verify"].items()})
        for c, (cm, cn) in r["verify"].items():
            print("  %-11s %6d / %-6d %7.2f%%" % (c, cm, cn, 100.0 * cm / cn if cn else 100.0))
        print("  %-11s %6d / %-6d %7.2f%%" % ("TOTAL", m, n, pct))
        for cat, what in r.get("diffs", []):
            print("   [%s] %s" % (cat, what))
        ok = m == n
    if "variant" in r:
        print("  variant check (what a variant keeps from its source): %s" % ("ok" if r["variant"]["ok"] else "CHANGED"))
        for line in r["variant"]["lines"]:
            print("    " + line)
    if "check" in r:
        print("  check-bp: %s" % r["check"]["text"])
        ok = ok and r["check"]["ok"] is not False
    print("wrote", r["bp"])
    return 0 if ok else 1
