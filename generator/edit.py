"""Manual edits (phase 7, build mode): a list of edits applied to a blueprint, written as a new one.

  blocks(src) -> {"grids": [{index, size, R, pos, blocks: [{i, key, name, min, fwd, up, cells, settings}]}]}
  apply(src, edits) -> (path to the edited blueprint, [notes])

An edit names its block by grid index and the block's Min cell (its "at"), as the viewer saw it when the edit was made;
edits apply in order, each on the result of the ones before:
  {"op": "move", "grid": g, "at": [x, y, z], "by": [dx, dy, dz]}   one cell (or more) along the grid's axes; onto
        another block: the two swap (that block takes the moved one's place, when it fits there), else refused
  {"op": "rotate", "grid": g, "at": [...], "fwd": "Forward", "up": "Up"}    in place, when the new footprint fits
  {"op": "set", "grid": g, "at": [...], "fields": {"CustomName": "...", "Enabled": "false", ...}}
  {"op": "remove", "grid": g, "at": [...]}
  {"op": "add", "grid": g, "key": "Type/Subtype", "min": [...], "fwd": "...", "up": "...", "like": [x, y, z] | None}
        a new block; "like": a block whose paint and skin it takes (else the grid's most used paint)
Blocks the edits touched are listed in the output's edits.json as manual anchors (phase 7: a regeneration keeps them).
A refused edit is skipped and said so in the notes; the rest still apply.
"""
import copy
import hashlib
import json
import os
import random
import xml.etree.ElementTree as ET

import numpy as np

from . import blueprint, convert, paths
from .analyze.model import defs

XSI = "{http://www.w3.org/2001/XMLSchema-instance}type"
# what a block's settings popup leaves out: placement, identity, ownership, construction and state the game keeps
HIDDEN = {"SubtypeName", "EntityId", "Min", "BlockOrientation", "ColorMaskHSV", "SkinSubtypeId", "BuildPercent",
          "IntegrityPercent", "Owner", "BuiltBy", "ShareMode", "ComponentContainer", "DeformationRatio",
          "MultiBlockId", "MultiBlockDefinition", "MultiBlockIndex", "BlockGeneralDamageModifier", "ConstructionInventory",
          "ConstructionStockpile", "Inventory", "InventoryBase", "Toolbar", "BuildToolbar", "Program", "Storage",
          "TopBlockId", "ParentEntityId", "CurrentPosition", "Rotation", "Elevation"}


def _grids(root):
    holder = root.find(".//ShipBlueprint")
    return list((holder if holder is not None else root).iter("CubeGrid"))


def _cells(key, mn, fwd, up):
    d = defs().get(key)
    size = np.array(d["size"] if d else [1, 1, 1], float)
    ext = np.rint(np.abs(blueprint.block_basis(fwd, up)) @ size).astype(int)
    return [(mn[0] + i, mn[1] + j, mn[2] + k) for i in range(ext[0]) for j in range(ext[1]) for k in range(ext[2])]


def _block_of(e):
    t = e.get(XSI, "MyObjectBuilder_CubeBlock").replace("MyObjectBuilder_", "")
    mn = e.find("Min")
    m = tuple(int(round(float(mn.get(k, 0)))) for k in "xyz") if mn is not None else (0, 0, 0)
    o = e.find("BlockOrientation")
    f, u = (o.get("Forward", "Forward"), o.get("Up", "Up")) if o is not None else ("Forward", "Up")
    return "%s/%s" % (t, e.findtext("SubtypeName") or ""), m, f, u


def _settings(e):
    """The block's settings a player sets: its direct fields with a plain value (text, number, true/false)."""
    out = {}
    for x in e:
        if x.tag in HIDDEN or len(x) or x.attrib:
            continue
        if x.text is None or len(x.text) > 200:
            continue
        out[x.tag] = x.text
    return out


def _read(path):
    tree = ET.parse(convert.readable(path.split("#")[0]))
    return tree


def blocks(src):
    """Every grid's blocks as build mode picks them (cells in the grid, settings), with the grid's frame in the first
    grid's (as the scene draws it)."""
    path = blueprint.find(src)
    model = blueprint.read(path)
    root = _read(path).getroot()
    out = []
    for gi, (g, gx) in enumerate(zip(model["grids"], _grids(root))):
        cb = gx.find("CubeBlocks")
        elems = list(cb) if cb is not None else []
        rows = []
        for i, (b, e) in enumerate(zip(g["blocks"], elems)):
            rows.append({"i": i, "key": b["key"], "name": b.get("name"), "min": list(b["min"]), "fwd": b["fwd"],
                         "up": b["up"], "cells": [list(c) for c in _cells(b["key"], b["min"], b["fwd"], b["up"])],
                         "settings": _settings(e)})
        out.append({"index": gi, "size": g["size"], "R": np.asarray(g["R"]).tolist(),
                    "pos": [float(v) for v in g["pos"]], "blocks": rows})
    return {"grids": out}


def _occ(gx):
    occ = {}
    cb = gx.find("CubeBlocks")
    for e in (cb if cb is not None else []):
        key, mn, f, u = _block_of(e)
        for c in _cells(key, mn, f, u):
            occ[c] = e
    return occ


def _at(gx, at):
    """The block element whose Min is at (else the one covering that cell)."""
    at = tuple(int(v) for v in at)
    cb = gx.find("CubeBlocks")
    for e in (cb if cb is not None else []):
        if _block_of(e)[1] == at:
            return e
    return _occ(gx).get(at)


def _set_min(e, mn):
    m = e.find("Min")
    if m is None:
        m = ET.Element("Min")
        e.insert(1, m)
    for k, v in zip("xyz", mn):
        m.set(k, str(int(v)))


def _set_orient(e, f, u):
    o = e.find("BlockOrientation")
    if o is None:
        o = ET.SubElement(e, "BlockOrientation")
    o.set("Forward", f)
    o.set("Up", u)


def apply(src, edits):
    """The edits applied in order to src: (path of the edited blueprint, notes, manual anchors [{grid, min}])."""
    path = blueprint.find(src)
    tree = _read(path)
    root = tree.getroot()
    grids = _grids(root)
    notes, manual = [], {}
    used = {x.text for x in root.iter("EntityId") if x.text}
    rng = random.Random(len(used))

    def new_id():
        while True:
            x = str(rng.randrange(72057594037927936, 144115188075855872))
            if x not in used:
                used.add(x)
                return x
    for n, ed in enumerate(edits):
        op = ed.get("op")
        gi = int(ed.get("grid", 0))
        if not 0 <= gi < len(grids):
            notes.append("edit %d (%s): no grid %d" % (n + 1, op, gi))
            continue
        gx = grids[gi]
        cb = gx.find("CubeBlocks")
        if op == "add":
            key, mn = ed["key"], tuple(int(v) for v in ed["min"])
            f, u = ed.get("fwd", "Forward"), ed.get("up", "Up")
            if key not in defs():
                notes.append("edit %d (add): %s isn't a block the catalogue knows" % (n + 1, key))
                continue
            occ = _occ(gx)
            cells = _cells(key, mn, f, u)
            if any(c in occ for c in cells):
                notes.append("edit %d (add): %s at %s overlaps a block" % (n + 1, key.split("/")[1], mn))
                continue
            if not any((c[0] + d[0], c[1] + d[1], c[2] + d[2]) in occ for c in cells
                       for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))):
                notes.append("edit %d (add): %s at %s doesn't touch the grid" % (n + 1, key.split("/")[1], mn))
                continue
            like = _at(gx, ed["like"]) if ed.get("like") is not None else None
            t, sub = key.split("/", 1)
            e = ET.Element("MyObjectBuilder_CubeBlock", {XSI: "MyObjectBuilder_" + t})
            ET.SubElement(e, "SubtypeName").text = sub
            ET.SubElement(e, "EntityId").text = new_id()
            _set_min(e, mn)
            _set_orient(e, f, u)
            src_col = like.find("ColorMaskHSV") if like is not None else None
            if src_col is not None:
                ET.SubElement(e, "ColorMaskHSV", dict(src_col.attrib))
            if like is not None and like.find("SkinSubtypeId") is not None:
                ET.SubElement(e, "SkinSubtypeId").text = like.findtext("SkinSubtypeId")
            cb.append(e)
            manual[(gi, mn)] = "added"
            continue
        e = _at(gx, ed.get("at", (0, 0, 0)))
        if e is None:
            notes.append("edit %d (%s): no block at %s" % (n + 1, op, tuple(ed.get("at", ()))))
            continue
        key, mn, f, u = _block_of(e)
        if op == "remove":
            cb.remove(e)
            manual.pop((gi, mn), None)
            continue
        if op == "set":
            for tag, val in (ed.get("fields") or {}).items():
                if tag in HIDDEN:
                    continue
                x = e.find(tag)
                if x is None:
                    x = ET.SubElement(e, tag)
                x.text = str(val)
            if "colour" in ed:                              # [h, s, v] as the game's ColorMaskHSV
                c = e.find("ColorMaskHSV")
                if c is None:
                    c = ET.SubElement(e, "ColorMaskHSV")
                for k, v in zip("xyz", ed["colour"]):
                    c.set(k, repr(float(v)))
            manual[(gi, mn)] = "set"
            continue
        if op == "rotate":
            nf, nu = ed.get("fwd", f), ed.get("up", u)
            occ = {c: x for c, x in _occ(gx).items() if x is not e}
            cells = _cells(key, mn, nf, nu)
            if any(c in occ for c in cells):
                notes.append("edit %d (rotate): %s turned would overlap a block" % (n + 1, key.split("/")[1]))
                continue
            _set_orient(e, nf, nu)
            manual[(gi, mn)] = "rotated"
            continue
        if op == "move":
            by = tuple(int(v) for v in ed.get("by", (0, 0, 0)))
            to = tuple(mn[i] + by[i] for i in range(3))
            occ = {c: x for c, x in _occ(gx).items() if x is not e}
            cells = _cells(key, to, f, u)
            others = {id(occ[c]): occ[c] for c in cells if c in occ}
            if not others:
                _set_min(e, to)
                manual.pop((gi, mn), None)
                manual[(gi, to)] = "moved"
                continue
            if len(others) > 1:
                notes.append("edit %d (move): %s would land on %d blocks (a swap takes one)" % (
                    n + 1, key.split("/")[1], len(others)))
                continue
            o = next(iter(others.values()))                # a swap: the other block takes the moved one's place
            okey, omn, of, ou = _block_of(o)
            rest = {c: x for c, x in occ.items() if x is not o}
            if any(c in rest for c in _cells(okey, mn, of, ou)) or any(c in rest for c in cells):
                notes.append("edit %d (move): %s and %s can't swap: one doesn't fit the other's place" % (
                    n + 1, key.split("/")[1], okey.split("/")[1]))
                continue
            _set_min(e, to)
            _set_min(o, mn)
            manual.pop((gi, mn), None)
            manual[(gi, to)] = "moved"
            manual[(gi, mn)] = "swapped"
            continue
        notes.append("edit %d: unknown op %r" % (n + 1, op))
    h = hashlib.sha1((src + json.dumps(edits, sort_keys=True)).encode("utf-8")).hexdigest()[:10]
    dest = os.path.join(paths.BUILD, "edits", convert.safe(src.replace(":", "_").replace("/", "_"))[-80:], h)
    os.makedirs(dest, exist_ok=True)
    out = os.path.join(dest, "bp.sbc")
    tree.write(out, encoding="utf-8", xml_declaration=True)
    anchors = [{"grid": g, "min": list(m), "how": how} for (g, m), how in sorted(manual.items())]
    json.dump({"source": src, "edits": edits, "notes": notes, "manual": anchors},
              open(os.path.join(dest, "edits.json"), "w", encoding="utf-8"), indent=1)
    return out, notes, anchors
