"""The engine: a design in, a blueprint out, stage by stage.

  build(design, fidelity=1.0) -> blueprint XML (bytes)

Stages run in the pipeline's order (plan: envelope, zoning, systems, placement, networks, skin, finish,
modules, docked, stock, export). Each stage places the blocks it owns: its anchors (exact placements from
the design) while the fidelity keeps them, else what it generates from the design's profile. Fidelity
releases stages in the plan's order, skin first, then fittings, then rooms, then the hull (RELEASE: a
stage's anchors are kept at or above its threshold). At fidelity 1 every anchor is kept: an exact
reproduction. A released stage that can't generate yet says so (NotReleasable) instead of guessing, when its own
fidelity was set below its threshold; released only by the master fidelity, it keeps its anchors and the log
says so (a master fidelity of 0.6 moves the machines without asking the modules stage for what it can't do).
Placement regenerates after every stage has placed (stages/placement.py: machines shift within their zone, or are
re-placed anywhere the rules allow; their conveyors rerouted at the networks stage's tier), before the style
swaps and the targets.

Stock (inventories), toolbars and settings travel inside each block's anchor; they are released with it.
"""
import collections
import xml.etree.ElementTree as ET

from . import blockstyle, convert  # noqa: F401  (convert registers the xsi and xsd prefixes for writing)

ORDER = ["envelope", "zoning", "systems", "placement", "networks", "skin", "finish", "modules", "docked", "stock"]
# a stage keeps its anchors while fidelity >= its threshold
RELEASE = {"skin": 1.0, "finish": 0.75, "placement": 0.75, "networks": 0.75, "modules": 0.75, "docked": 0.75,
           "zoning": 0.5, "envelope": 0.25, "systems": 0.25, "stock": 0.75}
GENERATORS = {}          # stage -> fn(design, released anchors, context) -> [anchor-like dicts]


def _register():
    from .stages import skin
    GENERATORS["skin"] = skin.generate
    return skin.NotReleasable


class NotReleasable(Exception):
    """A stage asked to regenerate what it can't generate yet."""


def _tier(f):
    from .stages.adjust import tier
    return tier(f)


def keeps(stage, fidelity):
    return fidelity >= RELEASE.get(stage, 0.0)


class TargetsUnmet(Exception):
    """The targets can't be met within the allowed flexibility: .report says what and offers adjustments."""
    def __init__(self, report):
        super().__init__("\n".join(report["lines"]))
        self.report = report


_stage_errors = (_register(),)


def run(design, fidelity=1.0, seed=1, stage_fidelity=None, targets=None, symmetric=True, auto=(), blocks=None,
        placement=None, keep_out=None):
    """The stages in order: {stage: [anchor dicts placed]}, and a log of what each stage did. fidelity is the
    master; stage_fidelity overrides it per stage; targets ({target: spec}) are met after the stages place
    their blocks, by the least flexible action each owning stage's fidelity allows (stages/adjust.py).
    blocks: the block style and DLC preferences (blockstyle.Prefs spec), applied before the targets so that
    additions copy the restyled blocks and follow the same preferences. placement: the placement rules
    (stages/exposure.Rules spec: access and visibility), for every block the engine places or moves. keep_out:
    {"frame": (R, p) a frame's axes and origin in the world, "boxes": [(lo, hi) in it, metres]} nothing may be added
    in: a docked craft built on its own keeps clear of its carrier (reproduce.make_room, the carrier's frame)."""
    placed, log = {}, []
    prefs = blockstyle.Prefs(blocks, design)
    from .stages import exposure
    rules = exposure.Rules(placement, design)
    ctx = {"seed": seed, "fidelity": fidelity, "placed": placed, "prefs": prefs, "rules": rules,
           "ceiling": rules.ceiling, "auto": tuple(auto or ()), "keep_out": keep_out or {}}
    stage_fidelity = stage_fidelity or {}
    # per-grid fidelity (the owner, 2026-10-01: "fidelity is set at three levels"): "grid:G" a grid's own master,
    # "grid:G:STAGE" a stage within it, beside the stage overrides and the master. The most specific wins: grid and
    # stage, then grid, then stage, then master. No grid named: the main grid's (the targets work on it)
    main_gi = next((g["index"] for g in design.get("grids") or () if g.get("role") == "main"), 0)
    stage_only = {k: v for k, v in stage_fidelity.items() if not str(k).startswith("grid:")}

    def fid(stage, grid=None):
        g = main_gi if grid is None else int(grid)
        for key in ("grid:%d:%s" % (g, stage), "grid:%d" % g):
            if key in stage_fidelity:
                return float(stage_fidelity[key])
        return float(stage_only.get(stage, fidelity))
    ctx["fidelity_of"] = fid
    by_stage = {}
    for a in design["anchors"]:
        by_stage.setdefault(a["stage"], []).append(a)
    n_hand = sum(1 for a in design["anchors"] if a.get("manual"))
    if n_hand and min([fidelity] + list(stage_fidelity.values())) < 1.0:
        log.append(("note", "%d hand-placed block%s kept as placed: not regenerated, moved, restyled or removed to "
                            "meet a target" % (n_hand, "" if n_hand == 1 else "s")))
    regen = []
    from . import trace
    for stage in ORDER:
        mine = by_stage.get(stage, [])
        # the grids other than the main one, each at its own fidelity (a docked craft regenerated while the carrier
        # is kept, or the reverse); the main grid's anchors go on as below
        others = collections.defaultdict(list)
        for a in mine:
            if a["grid"] != main_gi:
                others[a["grid"]].append(a)
        mine = [a for a in mine if a["grid"] == main_gi]
        kept_others = []
        for gi, theirs in sorted(others.items()):
            f = fid(stage, gi)
            gen = GENERATORS.get(stage)
            if keeps(stage, f) or stage in ("placement", "networks"):
                kept_others += theirs                     # (placement and networks move the main grid's blocks only)
                continue
            if gen is None:
                kept_others += theirs
                if any(k.startswith("grid:%d" % gi) for k in stage_fidelity):
                    log.append((stage, "grid %d: kept %d anchors: its fidelity %.2f releases it below %.2f, but it "
                                       "can't regenerate yet" % (gi, len(theirs), f, RELEASE[stage])))
                continue
            hand = [a for a in theirs if a.get("manual")]
            try:
                kept_others += gen(design, [a for a in theirs if not a.get("manual")], ctx) + hand
            except _stage_errors as e:
                raise NotReleasable("grid %d: %s" % (gi, e))
            log.append((stage, "grid %d: generated at fidelity %.2f (released %d anchors)" % (gi, f, len(theirs))))
        trace.t(1, stage, "stage: %d anchors on the main grid, %d on %d other grid%s", len(mine), len(kept_others),
                len(others), "" if len(others) == 1 else "s")
        try:
            trace.t(1, stage, "stage: %d anchors, fidelity %.2f", len(mine), fid(stage))
            if stage == "placement" and not keeps(stage, fid(stage)) and fid(stage) >= 0.3:
                placed[stage] = list(mine)                     # moved once every stage has placed (below)
                regen.append(stage)
                continue
            if stage == "networks" and not keeps(stage, fid(stage)) and fid(stage) >= 0.3:
                placed[stage] = list(mine)                     # its pieces stay; what moves is rerouted at its tier
                log.append((stage, "kept %d pieces; moved blocks are rerouted at the %s tier" % (
                    len(mine), _tier(fid(stage)))))
                continue
            if keeps(stage, fid(stage)):
                if stage == "envelope" and design.get("envelope"):
                    ctx["envelope"] = design["envelope"]          # the hull's surface, for the skin
                placed[stage] = list(mine)
                log.append((stage, "kept %d anchors" % len(mine)))
                continue
            gen = GENERATORS.get(stage)
            if gen is None:
                if not mine:
                    placed[stage] = []
                    log.append((stage, "nothing to place"))
                    continue
                if stage not in stage_fidelity:
                    placed[stage] = list(mine)
                    log.append((stage, "kept %d anchors: the master fidelity %.2f releases it below %.2f, but it can't "
                                       "regenerate yet" % (len(mine), fidelity, RELEASE[stage])))
                    continue
                raise NotReleasable("the %s stage can't regenerate its %d blocks yet (fidelity %.2f releases it below %.2f)"
                                    % (stage, len(mine), fid(stage), RELEASE[stage]))
            hand = [a for a in mine if a.get("manual")]         # hand-placed (build mode): kept as they are, their
            mine = [a for a in mine if not a.get("manual")]     # cells left out of what's regenerated
            try:
                placed[stage] = gen(design, mine, ctx) + hand
            except _stage_errors as e:
                raise NotReleasable(str(e))
            log.append((stage, "generated %d blocks (released %d anchors%s)" % (
                len(placed[stage]) - len(hand), len(mine), "; kept %d hand-placed" % len(hand) if hand else "")))
        finally:                                          # the other grids' anchors, kept or regenerated above
            placed.setdefault(stage, []).extend(kept_others)
    from .stages import adjust
    if regen:
        trace.t(1, "placement", "regenerating (moving released blocks)")
        from .stages import placement as placement_mod
        for note in placement_mod.regenerate(design, placed, ctx, fid, symmetric):
            log.append(("placement", note))
    own = {id(a) for a in design["anchors"]}
    generated = {id(a) for blocks in placed.values() for a in blocks if id(a) not in own}
    try:
        trace.t(1, "style", "block styles")
        blockstyle.apply(design, placed, ctx, prefs, fid, generated, auto)
        vent_knobs = adjust.vent_policy(auto) != (None, 0, None)      # air vents by room asked (adjust.vents)
        if targets or vent_knobs or adjust.stretch_side(design).get("rejoin") or any(
                x.startswith(("upgrades:", "replace:")) for x in auto or ()):
            trace.t(1, "adjust", "targets: %s", ", ".join("%s %s" % kv for kv in (targets or {}).items()) or "none")
            adjust.adjust(design, placed, ctx, targets or {}, symmetric, auto, fid)
    except adjust.TargetsUnmet as e:
        raise TargetsUnmet(e.report)
    for note in ctx.get("notes", []):
        log.append(("note", note))
    for w in ctx.get("warnings", []):
        log.append(("warning", w["text"]))
    ctx["log"] = log
    return placed, log, ctx


def export(design, placed, grid_xml=None):
    """The placed blocks written as a blueprint: the design's blueprint and grid fields, and each grid's
    blocks in their saved order (anchors) or after them (generated). The <DLC> list is the blocks' own, as the
    game writes it (the game refuses a paste by it)."""
    bp = ET.fromstring(design["blueprint"]["xml"])
    grids = ET.Element("CubeGrids")
    bp.insert(design["blueprint"].get("grids_at", len(bp)), grids)          # where the blueprint had it
    old = [e for e in bp.findall("DLC")]
    for e in old:
        bp.remove(e)
    at = list(bp).index(grids)
    for i, d in enumerate(blockstyle.blueprint_dlcs([a["key"] for blocks in placed.values() for a in blocks],
                                                    [e.text for e in old])):
        e = ET.Element("DLC")
        e.text = d
        bp.insert(at + i, e)
    per_grid = {}
    for blocks in placed.values():
        for a in blocks:
            per_grid.setdefault(a["grid"], []).append(a)
    for g in design["grids"]:
        ge = ET.fromstring((grid_xml or {}).get(g["index"]) or g["xml"])
        cb = ET.Element("CubeBlocks")
        for a in sorted(per_grid.get(g["index"], []), key=lambda a: (a.get("order", 1 << 30), a.get("key", ""))):
            cb.append(ET.fromstring(a["xml"]))
        ge.insert(g["blocks_at"], cb)
        grids.append(ge)
    root = ET.Element("Definitions")
    ET.SubElement(root, "ShipBlueprints").append(bp)
    return b'<?xml version="1.0"?>\n' + ET.tostring(root, encoding="utf-8")


def build(design, fidelity=1.0, seed=1, stage_fidelity=None, targets=None, symmetric=True, auto=(), blocks=None,
          placement=None, keep_out=None):
    placed, log, ctx = run(design, fidelity, seed, stage_fidelity, targets, symmetric, auto, blocks, placement,
                           keep_out)
    return export(design, placed, ctx.get("grid_xml")), log, ctx.get("warnings", []), {
        "room_taken": ctx.get("room_taken", 0), "anchors": [a for blocks in placed.values() for a in blocks]}
