"""Screens (LCD panels, cockpit, console and keyboard surfaces) as the game draws them (the owner, 2026-11-15: "render
their screen like it would in-game ... including offline textures if the grid would be unpowered").

What each screen shows is the game's own answer (look.py: SEOffline runs the blocks' screens, their built-in scripts too,
and passes on what they tell the renderer: ScreenLook.cs): a texture, or a drawing of sprites and strings. This draws those
drawings: the logical surface (texture size x aspect) stretched over the texture, sprites from the game's textures, strings
in the game's bitmap fonts.

  powered(model)              whether the blueprint has a working power source (see the function)
  listing(model, look, ...)   every screen of a blueprint: its model, placement, material and its two textures' ids
  image(id)                   a screen texture as a PNG file (cached by its content)
"""
import hashlib
import json
import math
import os
import threading

from . import paths

CACHE = os.path.join(paths.BUILD, "cache", "screens")
CONTENT = os.path.dirname(paths.GAME_DATA.rstrip("\\/"))
_lock = threading.Lock()
_specs = {}                                        # texture id -> what image() draws


class Font:
    """A game bitmap font (MyFont): glyphs, kerning pairs, line height, its atlas pages."""
    _cache = {}

    def __init__(self, rel):
        import xml.etree.ElementTree as ET
        from PIL import Image
        from . import textures
        path = os.path.join(CONTENT, rel.replace("\\", os.sep))
        root = ET.parse(path).getroot()
        ns = root.tag.split("}")[0] + "}" if root.tag.startswith("{") else ""
        self.line = int(root.get("height"))
        self.pages, self.glyphs, self.kern, self.scaled = {}, {}, {}, {}
        folder = os.path.dirname(rel)
        for bm in root.iter(ns + "bitmap"):
            f = textures.png(os.path.join(folder, bm.get("name")), 4096)
            self.pages[int(bm.get("id"))] = Image.open(f).convert("RGBA") if f else None
        for g in root.iter(ns + "glyph"):
            ch = g.get("ch")
            if not ch:
                continue
            x, y = (int(v) for v in (g.get("loc") or g.get("origin")).split(","))
            w, h = (int(v) for v in g.get("size").split("x"))
            self.glyphs[ch[0]] = (int(g.get("bm")), x, y, w, h, int(g.get("aw")), int(g.get("lsb")), int(g.get("ho") or 0))
        for k in root.iter(ns + "kernpair"):
            if k.get("left") and k.get("right"):
                self.kern[(k.get("left")[0], k.get("right")[0])] = int(k.get("adjust"))

    @classmethod
    def get(cls, rel):
        if rel not in cls._cache:
            cls._cache[rel] = cls(rel)
        return cls._cache[rel]

    def advance(self, c, last, scale):
        g = self.glyphs.get(c)
        return 0.0 if g is None else (self.kern.get((last, c), 0) + g[5]) * scale

    def line_length(self, text, at, scale):
        n, i = 0.0, at
        while i < len(text) and text[i] != "\n":
            n += self.advance(text[i], "\0", scale)
            i += 1
        return n + max(0, i - at - (1 if i == len(text) else 0)) * scale    # a pixel of spacing (as the game sums it)

    def glyph(self, c, scale, tint):
        """The glyph's image at this scale and tint (cached), or None."""
        from PIL import Image
        g = self.glyphs.get(c)
        if g is None or not g[3] or not g[4] or self.pages.get(g[0]) is None:
            return None
        k = (c, round(scale, 4), tint)
        im = self.scaled.get(k)
        if im is None:
            im = self.pages[g[0]].crop((g[1], g[2], g[1] + g[3], g[2] + g[4]))
            w, h = max(1, int(round(g[3] * scale))), max(1, int(round(g[4] * scale)))
            im = im.resize((w, h), Image.LANCZOS if scale < 1 else Image.BILINEAR)
            if tint != (255, 255, 255, 255):
                r, gr, b, a = im.split()
                lut = lambda v: [int(i * v / 255) for i in range(256)]
                im = Image.merge("RGBA", (r.point(lut(tint[0])), gr.point(lut(tint[1])), b.point(lut(tint[2])),
                                          a.point(lut(tint[3]))))
            if len(self.scaled) > 20000:
                self.scaled.clear()
            self.scaled[k] = im
        return im

    def draw(self, im, pos, text, scale, colour, mask, align, width):
        """MyRenderFont.DrawStringAligned onto im: pos the text's top-left (before alignment), width the texture's."""
        scale *= 0.7783783674240112
        tint = tuple(int(c * m / 255) for c, m in zip(colour[:3], mask or (255, 255, 255))) + (colour[3],)

        def start(at):
            free = width - self.line_length(text, at, scale)
            return pos[0] + (free / 2.0 if align == 2 else free if align == 1 else 0.0)
        x, line, last = start(0), 0, "\0"
        for j, c in enumerate(text):
            if c == "\n":
                x, line = start(j + 1), line + 1
                continue
            g = self.glyphs.get(c)
            if g is None:
                continue
            x += self.kern.get((last, c), 0) * scale
            last = c
            y = pos[1] + (g[6] + g[7] + 3.8333333 + line * self.line) * scale
            x += g[6] * scale
            white = c in ""
            gi = self.glyph(c, scale, (255, 255, 255, colour[3]) if white else tint)
            if gi is not None and -gi.width < x < im.width and -gi.height < y < im.height:
                im.alpha_composite(gi, (max(0, int(round(x))), max(0, int(round(y)))),
                                   (max(0, -int(round(x))), max(0, -int(round(y)))))
            x += (g[5] - g[6]) * scale
            if j < len(text) - 1:
                x += scale


# ---- power --------------------------------------------------------------------------------------------------------
def powered(model):
    """Whether the blueprint's grids have a working power source (a blueprint saves no live power state). The grids
    of one blueprint are taken as one network (joined by rotors, pistons, hinges or connectors). A source is an
    enabled block: a battery holding charge and not set to recharge only; a reactor with uranium in it; a solar
    panel or a wind turbine (given sun or air); a hydrogen engine (given fuel)."""
    for g in model["grids"]:
        for b in g["blocks"]:
            if not b.get("enabled", True):
                continue
            t = b["key"].split("/")[0]
            if t == "BatteryBlock":
                if (b.get("stored") or 0) > 0 and b.get("charge_mode") != 1:
                    return True
            elif t == "Reactor":
                if any("Uranium" in (i[0] if isinstance(i, (list, tuple)) else str(i)) for i in (b.get("items") or [])):
                    return True
            elif t in ("SolarPanel", "WindTurbine", "HydrogenEngine"):
                return True
    return False


# ---- every screen of a blueprint ------------------------------------------------------------------------------------
def _id(picture, fonts):
    spec = dict(picture)
    if spec.get("draw"):
        spec["fonts"] = {x[1]: fonts[x[1]] for x in spec["draw"] if x[0] == "text"}
    h = hashlib.sha1(json.dumps(spec, sort_keys=True).encode("utf-8")).hexdigest()[:20]
    _specs[h] = spec
    return h


def listing(model, seen, matrix_of):
    """Every screen of the blueprint: {"screens": [{model, m, material, able, on, off}], "materials": [the screen
    materials' names (hidden on the models while screens are drawn)], "powered": bool}. seen: its Look, or None;
    matrix_of(block) -> its 12 floats (as blueprint.instances gives)."""
    out = []
    if seen:
        ids = [_id(p, seen.fonts) for p in seen.pictures]
        for g in model["grids"]:
            for b in g["blocks"]:
                on, off = seen.screens(b)
                m = matrix_of(b) if on or off else None
                if m is None or b.get("build", 1.0) < 1.0:             # part built: drawn as its construction stage
                    continue
                for material in sorted(set(on) | set(off)):            # (a screen the game leaves dark has no picture)
                    out.append({"model": b["key"], "m": m, "material": material, "able": bool(b.get("enabled", True)),
                                "on": ids[on[material]] if material in on else None,
                                "off": ids[off[material]] if material in off else None,
                                "transparent": "Transparent" in material})
    return {"screens": out, "materials": seen.screen_materials if seen else [], "powered": powered(model)}


# ---- drawing ------------------------------------------------------------------------------------------------------
def _game_image(rel, size=1024):
    from PIL import Image
    from . import textures
    f = textures.png(rel, size) if rel else None
    return Image.open(f).convert("RGBA") if f else None


def _draw(spec):
    from PIL import Image, ImageChops
    if spec.get("empty"):
        return Image.new("RGBA", (64, 64), (0, 0, 0, 255))
    if "path" in spec:
        im = _game_image(spec["path"])                             # the material's texture itself: its alpha is the
        if im is None:                                             # material's metalness, not coverage
            return Image.new("RGBA", (64, 64), (0, 0, 0, 255))
        im.putalpha(255)
        return im
    tw, th = spec["size"]
    k = max(1, 1024 // max(tw, th))                                # small textures drawn larger, to stay crisp
    SW, SH = max(1, int(round(tw * spec["aspect"][0] * k))), max(1, int(round(th * spec["aspect"][1] * k)))
    im = Image.new("RGBA", (SW, SH), tuple(spec["background"][:3]) + (255,))
    clip = None
    for what, *a in spec["draw"]:
        if what == "clip":
            clip = tuple(v * k for v in a)
            continue
        if what == "unclip":
            clip = None
            continue
        layer = im if clip is None else Image.new("RGBA", im.size)
        if what == "sprite":
            path, x, y, hw, hh, rx, ry, tint = a
            src = _game_image(path)
            if src is None or hw <= 0 or hh <= 0:
                continue
            src = src.resize((max(1, int(round(2 * hw * k))), max(1, int(round(2 * hh * k)))), Image.LANCZOS)
            if tint != [255, 255, 255, 255]:
                src = ImageChops.multiply(src, Image.new("RGBA", src.size, tuple(tint)))
            if abs(ry) > 1e-5 or rx < 0:
                src = src.rotate(-math.degrees(math.atan2(ry, rx)), Image.BICUBIC, expand=True)
            left, top = int(round(x * k - src.width / 2.0)), int(round(y * k - src.height / 2.0))
            if left < im.width and top < im.height and left + src.width > 0 and top + src.height > 0:
                layer.alpha_composite(src, (max(0, left), max(0, top)), (max(0, -left), max(0, -top)))
        else:
            font, x, y, scale, width, align, colour, text = a
            f = spec["fonts"][font]
            Font.get(f["path"]).draw(layer, (x * k, y * k), text, scale * k, tuple(colour), f["mask"], align, width * k)
        if clip:
            x, y, w, h = (int(v) for v in clip)
            box = (max(0, x), max(0, y), min(im.width, x + w), min(im.height, y + h))
            if box[2] > box[0] and box[3] > box[1]:
                im.alpha_composite(layer.crop(box), box[:2])
    return im.resize((tw * k, th * k), Image.LANCZOS)


def image(tex_id):
    """The screen texture's PNG file (drawn once, kept by its content's id), or None for an id this server never
    listed."""
    spec = _specs.get(tex_id)
    cache = CACHE
    out = os.path.join(cache, tex_id + ".png")
    if os.path.exists(out):
        return out
    if spec is None:
        return None
    with _lock:
        if not os.path.exists(out):
            os.makedirs(cache, exist_ok=True)
            _draw(spec).save(out + ".tmp", "PNG")
            os.replace(out + ".tmp", out)
    return out
