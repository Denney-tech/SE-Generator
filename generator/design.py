"""A design: what the engine builds from (plan: "a class, a role mix, a sub-class, a profile, a plan,
anchors and a seed").

  extract(src) -> design dict, saved as build/designs/<name>/design.json

  class, sub_class, roles    from the analysis (analyze/roles.py)
  profile                    the design's measured knob values (aggregate.measures: hull ratios, armour mix,
                             heavy share, symmetry, palette, clutter ...) and its armour poses and palette
  plan                       its frame (forward, up, mirror plane) and rooms (cells and labels)
  blueprint, grids           the blueprint's and each grid's own fields (name, pose, flags, groups, the
                             conveyor and oxygen caches), as saved: the frame the anchors are placed in
  envelope                   the hull's surface: for each armour cell of the main grid, which of its N^3 sample
                             points the armour fills (the piece's real mesh, lib/armorfit), packed; the hull
                             volume at sub-cell resolution, which the envelope stage keeps until fidelity 0.25
  anchors                    every block, exactly as saved (its whole element: settings, toolbars,
                             inventory), owned by the stage that places it:
                               skin       armour (the hull's surface and fill; armour panels are plating
                                          and go with the finish)
                               zoning     doors (the room graph)
                               networks   conveyors, junctions, sorters
                               finish     lights, trim, screens, decor
                               placement  every other block of the main grid (the functional blocks)
                               modules    blocks of the grids joints carry
                               docked     blocks of docked craft
At fidelity 1 the engine keeps every anchor (an exact reproduction); lower fidelity releases the anchors of
stage after stage for the engine to regenerate from the profile (engine.py).
"""
import glob
import json
import os
import xml.etree.ElementTree as ET

from . import aggregate, analyze, blueprint, convert, paths
from .analyze import model as model_mod
from .analyze.shell import is_armour
from .analyze.style import CLUTTER

DESIGNS = os.path.join(paths.BUILD, "designs")
FINISH = CLUTTER | {"exterior lights", "armour panels", "windows"}


def source_blueprint(src, work):
    """The source as a blueprint file (prefabs, worlds and binaries converted)."""
    path = blueprint.find(src)
    want = None
    if "#" in os.path.basename(path):
        path, want = path.rsplit("#", 1)
    kind = convert.detect(path)
    if kind == "blueprint":
        return path
    got = convert.to_blueprints(path, work, want)
    return got[0][1]


def stage_of(b, g, model):
    if g is not model.main:
        root = g
        while root.parent is not None:
            root = root.parent
        return "modules" if root is model.main else "docked"
    fam = b.lib.get("family")
    if is_armour(b) and "Panel" in b.subtype:
        return "finish"                   # plating over a frame, too thin to be hull volume
    if is_armour(b):
        return "skin"
    if b.type in ("Door", "AdvancedDoor", "AirtightSlideDoor", "AirtightHangarDoor"):
        return "zoning"
    if fam == "conveyors" or b.type in ("Conveyor", "ConveyorConnector", "ConveyorSorter"):
        return "networks"
    if fam in FINISH:
        return "finish"
    return "placement"


def mirror_settings(report):
    """{axis: {plane (cells), on, owner (the owner set it), skin, role}} from an analysis report's mirror hypotheses,
    the owner's (corrections "mirror") over the pass's; on is the pass's "mirrored" (its skin at 80 %) unless the
    owner said."""
    out = {}
    hs = [h for h in report.get("hypotheses") or [] if h.get("kind") == "mirror" and isinstance(h.get("value"), dict)]
    for h in sorted(hs, key=lambda h: h.get("by") == "owner"):          # the owner's last: it wins
        v = h["value"]
        out[str(h["subject"])] = {"plane": v.get("plane"), "on": bool(v.get("mirrored")), "owner": h.get("by") == "owner",
                                  "skin": v.get("skin"), "role": v.get("role")}
    return out


def extract(src, out_dir=None):
    name = convert.work_name(src)
    out_dir = out_dir or os.path.join(DESIGNS, name)
    os.makedirs(out_dir, exist_ok=True)
    path = source_blueprint(src, os.path.join(out_dir, "source"))
    # (the owner's corrections are kept under the source's name, not the file it resolves to: without it no
    # correction reached the generator, room kinds and mirroring alike)
    report = analyze.analyse(path, keep_overlay=True, owner=src)
    overlay = report.pop("overlay", None)
    root = ET.parse(path).getroot()
    bp = root.find(".//ShipBlueprint")
    xml_grids = list(bp.find("CubeGrids"))
    m = model_mod.Model(path)                       # the same grids and blocks, in the same order
    assert len(m.grids) == len(xml_grids), "grid order differs between the reader and the XML"
    anchors, grids = [], []
    from . import edit                                      # the hand-placed blocks (build mode): anchors no stage
    manual = {(int(x.get("grid", 0)), tuple(int(v) for v in x["min"])): x.get("how", "manual")     # regenerates
              for x in edit.manual_of(path)}
    for gi, (ge, g) in enumerate(zip(xml_grids, m.grids)):
        cb = ge.find("CubeBlocks")
        elems = list(cb) if cb is not None else []
        assert len(elems) == len(g.blocks), "block order differs in grid %d" % gi
        for bi, (be, b) in enumerate(zip(elems, g.blocks)):
            anchors.append({"grid": gi, "order": bi, "stage": stage_of(b, g, m), "key": b.key,
                            "min": [int(v) for v in b.min], "fwd": b.fwd, "up": b.up,
                            "xml": ET.tostring(be, encoding="unicode")})
            if (gi, tuple(anchors[-1]["min"])) in manual:
                anchors[-1]["manual"] = manual[(gi, tuple(anchors[-1]["min"]))]
        children = list(ge)
        at = children.index(cb) if cb is not None else len(children)
        head = ET.Element(ge.tag, ge.attrib)
        for c in children:
            if c is not cb:
                head.append(c)
        role = "main" if g is m.main else ("module" if g.parent is not None else "docked")
        grids.append({"index": gi, "role": role, "name": g.name, "size": "large" if g.large else "small",
                      "parent": g.parent.index if g.parent is not None else None,     # the grid tree (a joint's)
                      "blocks_at": at, "xml": ET.tostring(head, encoding="unicode")})
    bp_head = ET.Element(bp.tag, bp.attrib)
    grids_at = 0
    for i, c in enumerate(bp):
        if c.tag == "CubeGrids":
            grids_at = i
        else:
            bp_head.append(c)
    ro = report.get("roles") or {}
    envelope = hull_surface(m, anchors)
    design = {"source": src, "name": report["name"], "class": ro.get("class"), "grid": ro.get("grid"),
              "sub_class": (ro.get("sub_class") or {}).get("name"), "roles": ro.get("roles"),
              "profile": {"measures": aggregate.measures(report),
                          "armour_poses": ((report.get("shell") or {}).get("armour") or {}).get("pose_list"),
                          "palette": (report.get("style") or {}).get("palette")},
              "plan": {"frame": report.get("frame"),
                       # each axis's mirroring (the mirroring pass, the owner's setting first): {axis: {plane, on,
                       # owner, skin, role}}; the generator's pairs follow the owner's where it set one (adjust.Site)
                       "mirror": mirror_settings(report),
                       # the air's zones; a sub-grid's or machinery zone (blocks, not air) isn't kept clear
                       "rooms": [r for r in (overlay or {}).get("rooms") or []
                                 if r.get("grid") is None and not r.get("machinery") and not r.get("open")]
                                if overlay else None,
                       "walk": (overlay or {}).get("walk"),
                       "labels": [x["label"] for x in (report.get("layout") or {}).get("rooms", [])],
                       # where its vents stand (plan.life_support): the vent knobs' "as the design" for rooms it gains
                       "vents": {k: ((report.get("plan") or {}).get("life_support") or {}).get(k)
                                 for k in ("policy", "min_cells")}},
              "blueprint": {"root": dict(root.attrib), "grids_at": grids_at, "xml": ET.tostring(bp_head, encoding="unicode")},
              "grids": grids, "anchors": anchors, "envelope": envelope,
              "stages": {s: sum(1 for a in anchors if a["stage"] == s) for s in
                         ("skin", "zoning", "networks", "finish", "placement", "modules", "docked")}}
    json.dump(design, open(os.path.join(out_dir, "design.json"), "w", encoding="utf-8"), default=_default)
    return design, out_dir


def hull_surface(m, anchors):
    """{grid, n, cells, occ}: each main-grid armour cell's filled sample points (N^3 bits, hex), from the piece
    in it (stages/shapes.py: its mesh's occupancy in its orientation; a full cell for armour the library has
    no single-cell mesh for)."""
    import numpy as np
    from .lib import armorfit
    from .stages.shapes import shapes
    gi = m.grids.index(m.main)
    ss = shapes("Large" if m.main.large else "Small")
    full = np.ones(armorfit.N ** 3, bool)
    cells, occ = [], []
    from .stages.skin import cells_of
    for a in anchors:
        if a["grid"] != gi or a["stage"] != "skin":
            continue
        cs = cells_of(a)
        o = ss.occ(a["key"].split("/", 1)[1], a["fwd"], a["up"]) if len(cs) == 1 else None
        for c in cs:
            cells.append(list(c))
            occ.append(np.packbits(o if o is not None else full).tobytes().hex())
    return {"grid": gi, "n": armorfit.N, "cells": cells, "occ": occ}


def _default(o):
    try:
        import numpy as np
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.floating):
            return float(o)
        if isinstance(o, np.ndarray):
            return o.tolist()
    except ImportError:
        pass
    if isinstance(o, (set, tuple)):
        return list(o)
    raise TypeError(type(o))


def load(path):
    return json.load(open(path, encoding="utf-8"))


def _code_files():
    """The files a design depends on besides its source: the analysis (its passes too), the library modules it reads
    blocks with, its data, and the owner's tuning."""
    here = os.path.dirname(os.path.abspath(__file__))
    out = [os.path.join(here, f) for f in ("design.py", "aggregate.py", "blueprint.py")]
    out += glob.glob(os.path.join(here, "analyze", "**", "*.py"), recursive=True)
    out += glob.glob(os.path.join(here, "lib", "*.py"))
    out += [os.path.join(paths.DATA, f) for f in ("roles.json", "classes.json", "zone_schemes.json", "tuning.json")]
    return [f for f in out if os.path.exists(f)]


def cached(src):
    """The design of a source, extracted once: re-extracted only when the source file or the generator's own
    analysis, its data, tuning or design code changed since."""
    name = convert.work_name(src)
    out_dir = os.path.join(DESIGNS, name)
    path = os.path.join(out_dir, "design.json")
    if os.path.exists(path):
        src_path = blueprint.file_of(blueprint.find(src))
        code = _code_files()
        from . import corrections                           # the owner's corrections change what the design is
        code += [f for f in [corrections.path(src)] if os.path.exists(f)]
        code += [f for f in [os.path.join(os.path.dirname(src_path), n) for n in ("edits.json", "manual.json", "zones.json")]
                 if os.path.exists(f)]                      # the hand-placed blocks marked in it
        newest = max([os.path.getmtime(src_path)] + [os.path.getmtime(f) for f in code]) if os.path.exists(src_path) else 0
        if os.path.getmtime(path) >= newest:
            return load(path), out_dir
    return extract(src, out_dir)
