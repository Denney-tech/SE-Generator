"""Reading any blueprint (bp.sbc) or prefab (Data/Prefabs/*.sbc) into a neutral model.

  Model:  {name, author, grids: [grid]}
  grid:   {name, size (metres per cell: 2.5 or 0.5), static, pos, R (3x3, grid axes in the first grid's
           frame), blocks: [block]}
  block:  {key "Type/Subtype", type, subtype, min (cell), fwd, up, colour (ColorMaskHSV) or None, name}

Grids other than the first are placed relative to the first by their saved world pose, so sub-grids
(turrets, rigs, wheels) sit where the game has them. Parsed with a real XML parser: an empty subtype
(`<SubtypeName />`, e.g. the O2/H2 generator) is kept.
"""
import os
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

XSI = "{http://www.w3.org/2001/XMLSchema-instance}type"
DIRS = {"Forward": (0, 0, -1), "Backward": (0, 0, 1), "Left": (-1, 0, 0), "Right": (1, 0, 0),
        "Up": (0, 1, 0), "Down": (0, -1, 0)}


def block_basis(fwd, up):
    """Columns: the block's local X (Right), Y (Up), Z (Backward) in grid axes."""
    f = np.array(DIRS[fwd], float)
    u = np.array(DIRS[up], float)
    r = np.cross(f, u)
    return np.column_stack([r, u, -f])


def _vec(e, default=(0.0, 0.0, 0.0)):
    if e is None:
        return np.array(default, float)
    return np.array([float(e.get(k, 0)) for k in ("x", "y", "z")])


def read(path):
    """The model of a bp.sbc, a prefab .sbc, or a zip holding one (a legacy Workshop .bin)."""
    if zipfile.is_zipfile(path):
        z = zipfile.ZipFile(path)
        name = next(n for n in z.namelist() if n.lower().endswith(".sbc"))
        root = ET.fromstring(z.read(name))
    else:
        root = ET.parse(path).getroot()
    holder = root.find(".//ShipBlueprint")
    if holder is None:
        holder = root.find(".//Prefab")
    name = author = ""
    if holder is not None:
        i = holder.find("Id")
        name = (i.get("Subtype") if i is not None and i.get("Subtype") else (i.findtext("SubtypeId") if i is not None else "")) or ""
        author = holder.findtext("DisplayName") or ""
    grids = []
    raw = list(root.iter("CubeGrid"))
    base = None
    for g in raw:
        po = g.find("PositionAndOrientation")
        pos = _vec(po.find("Position")) if po is not None else np.zeros(3)
        fwd = _vec(po.find("Forward"), (0, 0, -1)) if po is not None else np.array([0.0, 0, -1])
        up = _vec(po.find("Up"), (0, 1, 0)) if po is not None else np.array([0.0, 1, 0])
        if np.linalg.norm(fwd) < 0.5 or np.linalg.norm(up) < 0.5:
            fwd, up = np.array([0.0, 0, -1]), np.array([0.0, 1, 0])
        fwd, up = fwd / np.linalg.norm(fwd), up / np.linalg.norm(up)
        Rw = np.column_stack([np.cross(fwd, up), up, -fwd])       # grid axes in world
        if base is None:
            base = (pos, Rw)
        R = base[1].T @ Rw
        rel = base[1].T @ (pos - base[0])
        size = 0.5 if (g.findtext("GridSizeEnum") or "Large") == "Small" else 2.5
        blocks = []
        cb = g.find("CubeBlocks")
        for b in (cb if cb is not None else []):
            t = b.get(XSI, "MyObjectBuilder_CubeBlock").replace("MyObjectBuilder_", "")
            st = b.findtext("SubtypeName") or ""
            mn = b.find("Min")
            m = tuple(int(round(float(mn.get(k, 0)))) for k in "xyz") if mn is not None else (0, 0, 0)
            o = b.find("BlockOrientation")
            f, u = (o.get("Forward", "Forward"), o.get("Up", "Up")) if o is not None else ("Forward", "Up")
            c = b.find("ColorMaskHSV")
            col = tuple(float(c.get(k, 0)) for k in "xyz") if c is not None else None
            blocks.append({"key": "%s/%s" % (t, st), "type": t, "subtype": st, "min": m, "fwd": f, "up": u,
                           "colour": col, "name": b.findtext("CustomName")})
        grids.append({"name": g.findtext("DisplayName") or "", "size": size, "static": g.findtext("IsStatic") == "true",
                      "pos": rel, "R": R, "blocks": blocks})
    return {"name": name, "author": author, "path": path, "grids": grids}


def instances(model, defs):
    """Every block's placement in the first grid's frame: {key: [(3x4 matrix as 12 floats, rgb)]}.
    The matrix maps the block's mesh (model-offset applied, metres) into the first grid's frame."""
    from .paint import hsv_to_rgb
    out = {}
    for g in model["grids"]:
        S = g["size"]
        for b in g["blocks"]:
            d = defs.get(b["key"])
            size = np.array(d["size"], float) if d else np.ones(3)
            Rb = block_basis(b["fwd"], b["up"])
            ext = np.abs(Rb) @ size
            centre = (np.array(b["min"], float) + (ext - 1) / 2.0) * S
            M = g["R"] @ Rb
            T = g["R"] @ centre + g["pos"]
            mat = [M[0, 0], M[0, 1], M[0, 2], T[0], M[1, 0], M[1, 1], M[1, 2], T[1], M[2, 0], M[2, 1], M[2, 2], T[2]]
            rgb = hsv_to_rgb(b["colour"]) if b["colour"] is not None else (0.6, 0.6, 0.6)
            out.setdefault(b["key"], []).append(([round(float(v), 4) for v in mat], [round(float(v), 3) for v in rgb], S))
    return out


def find(src):
    """A source: 'corpus:<workshop id>', 'local:<blueprint folder>', or a path."""
    from . import paths
    if src.startswith("corpus:"):
        d = os.path.join(paths.WORKSHOP, src.split(":", 1)[1])
        for f in os.listdir(d):
            if f.lower() == "bp.sbc":
                return os.path.join(d, f)
        for f in os.listdir(d):
            if f.endswith("_legacy.bin"):
                return os.path.join(d, f)
        raise FileNotFoundError("no blueprint in %s" % d)
    if src.startswith("local:"):
        return os.path.join(paths.LOCAL_BLUEPRINTS, src.split(":", 1)[1], "bp.sbc")
    return src
