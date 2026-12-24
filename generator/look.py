"""How the game draws a blueprint: asked of the game itself (SEOffline grid-look: GridLook.cs), nothing worked out here.

The blueprint's grids are brought up as live grids in Space Engineers Offline, and what the game's own code settled on is
read off them: the armour's visible face tiles with their pattern, its visible edges, a part-built block's construction
model, moving parts' places, and the emissive materials' colours and glow (as the blueprint stands, with everything on, and
with no power).

  of(path, mods, powered)      a Look, or None when SEOffline isn't built or failed (the reason goes to stderr)
    .tiles(model, resolve)     the armour's rows, as blueprint.instances' ({key: rows}, ids of the blocks they replace)
    .stage(b)                  (model path, (fwd, up)) of a part-built block, else None
    .lit(b)                    (auto, on, offline) {material: [r, g, b, emissivity]} or None each
    .screens(b)                (on, offline) {screen material: index in .pictures}
    .corrections(b, subparts, offset)   {subpart path: 4x4 correction in the packed model's space} or None
  skins()                      the game's skins: which textures each swaps (Content/Data/AssetModifiers)
"""
import glob
import os
import xml.etree.ElementTree as ET

import numpy as np

from . import paths, seoffline

SLOTS = {"ColorMetal": "ColorMetalTexture", "NormalGloss": "NormalGlossTexture", "Extensions": "AddMapsTexture",
         "Alphamask": "AlphamaskTexture"}
_skins = None


def skins():
    """{skin: {"metal": paint covers metal, "textures": {material name: {texture slot: path}}}}."""
    global _skins
    if _skins is None:
        _skins = {}
        for f in sorted(glob.glob(os.path.join(paths.GAME_DATA, "AssetModifiers", "*.sbc"))):
            for am in ET.parse(f).getroot().iter("AssetModifier"):
                idn = am.find("Id")
                name = idn.get("Subtype") if idn is not None else None
                if not name:
                    continue
                tex = {}
                for t in am.iter("Texture"):
                    loc, slot = t.get("Location"), SLOTS.get(t.get("Type"))
                    if loc and slot and t.get("Filepath"):
                        tex.setdefault(loc, {})[slot] = t.get("Filepath")
                _skins[name] = {"metal": (am.findtext("MetalnessColorable") or "").strip().lower() == "true",
                                "textures": tex}
    return _skins


def _shift(v):
    m = np.eye(4)
    m[:3, 3] = v
    return m


def _matrix(m16):
    """The game's row-vector 4x4 as a column-vector numpy matrix."""
    return np.array(m16, float).reshape(4, 4).T


class Look:
    def __init__(self, data, model):
        self.grids, self.pictures, self.fonts = data["grids"], data["pictures"], data["fonts"]
        self.screen_materials = data["screen_materials"]
        self._of = {}
        for g, l in zip(model["grids"], self.grids):
            for b in g["blocks"]:
                f = l["blocks"].get("%d,%d,%d" % tuple(b["min"]))
                if f:
                    self._of[id(b)] = f

    def tiles(self, model, resolve):
        """({key: [(3x4 matrix as 12 floats, rgb, grid size, paint, skin, pattern offset [u, v] or None)]}, the ids of
        the blocks they replace). resolve(key) names the packed model, None when it isn't packed."""
        from .paint import hsv_to_rgb
        out = {}
        for g, l in zip(model["grids"], self.grids):
            keys = [resolve("Model/" + m.replace("\\", "/")) or resolve("Model/" + m) for m in l["models"]]
            for r in l["tiles"] + l["edges"]:
                key = keys[r[0]]
                if key is None:
                    continue
                M = g["R"] @ np.array(r[2:11], float).reshape(3, 3).T
                T = g["R"] @ np.array(r[11:14], float) + g["pos"]
                paint = r[14:17]
                uv = [round(r[17] / r[19], 5), round(r[18] / r[20], 5)] if len(r) > 17 and r[19] and r[20] else None
                out.setdefault(key, []).append((
                    [round(float(v), 4) for v in np.column_stack([M, T]).reshape(-1)],
                    [round(float(v), 3) for v in hsv_to_rgb(paint)], g["size"], [round(float(v), 4) for v in paint],
                    l["skins"][r[1]], uv))
        return out, {k for k, f in self._of.items() if f.get("tiles")}

    def stage(self, b):
        s = self._of.get(id(b), {}).get("stage")
        return (s[0], (s[1], s[2])) if s else None

    def lit(self, b):
        s = self._of.get(id(b), {}).get("lit") or {}
        return tuple(s.get(m) for m in ("auto", "on", "offline"))

    def screens(self, b):
        """({material: index in pictures} with everything on, the same with no power)."""
        s = self._of.get(id(b), {}).get("screens") or {}
        return s.get("on") or {}, s.get("offline") or {}

    def corrections(self, b, subparts, offset):
        """Each moved subpart's posed placement times the inverse of its model's own, both in the block's model space
        (the parts under it move along)."""
        moved = self._of.get(id(b), {}).get("parts")
        if not moved:
            return None
        rest, now, out, off = {"": np.eye(4)}, {"": np.eye(4)}, {}, np.asarray(offset, float)
        for s in subparts:                                 # parents come before their children
            path = s["path"]
            parent = path.rsplit("/", 1)[0] if "/" in path else ""
            own = _matrix(s["matrix"])
            rest[path] = rest[parent] @ own
            now[path] = now[parent] @ (_matrix(moved[path]) if path in moved else own)
            c = now[path] @ np.linalg.inv(rest[path])
            if not np.allclose(c, np.eye(4), atol=1e-4):
                out[path] = _shift(off) @ c @ _shift(-off)
        return out or None


def of(path, model, mods=(), powered=True):
    """The Look of the blueprint at a path (blueprint.find's), whose model blueprint.read gave."""
    from . import blueprint
    data = seoffline.look(blueprint.plain(path), mods, powered)
    if data is None or len(data["grids"]) != len(model["grids"]):
        return None
    return Look(data, model)
