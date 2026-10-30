"""The game's textures for the viewer, read from the local game install at runtime and never copied into the repo.

A model's material names its textures by path under the game's Content (Textures\\Models\\Cubes\\X_cm.dds). They're
DDS, mostly BC7 (with DXT1/5, BC4 and a few uncompressed); browsers can't read DDS, so each is decoded once and
cached as PNG in build/generator/textures/v2/<size>/. The decoding reads the DDS itself and takes the largest mip
level that fits the viewer's texture size (no full-size decode), with texture2ddecoder: Pillow's BC7 decoder gets
some of the game's blocks wrong (the Plastic skin came out as black and white noise). Formats it doesn't cover go
through Pillow. Channels are kept exactly as the game stores them (the viewer's shader reads them as the game does):
  _cm         RGB colour, A metalness
  _ng         RGB normal, A gloss
  _add        R ambient occlusion, G emissive, A paint mask
  _alphamask  the cut-out mask
Needs: Pillow, texture2ddecoder (pip).
"""
import os
import struct
import threading

from . import paths

SIZES = (256, 512, 1024, 2048, 4096)
CONTENT = os.path.dirname(paths.GAME_DATA)              # the game's Content directory
CACHE = os.path.join(paths.BUILD, "textures", "v2")     # v2: decoded from the mips, BC7 by texture2ddecoder
_lock = threading.Lock()

# block-compressed formats: (bytes a 4x4 block, texture2ddecoder function name)
_FOURCC = {b"DXT1": None, b"DXT3": None,             # (Pillow: it keeps DXT1's one-bit alpha) b"DXT5": (16, "decode_bc3"), b"DXT4": (16, "decode_bc3"),
           b"BC4U": (8, "decode_bc4"), b"ATI1": (8, "decode_bc4"), b"BC5U": (16, "decode_bc5"),
           b"ATI2": (16, "decode_bc5")}
_DXGI = {71: (8, "decode_bc1"), 72: (8, "decode_bc1"), 77: (16, "decode_bc3"), 78: (16, "decode_bc3"),
         80: (8, "decode_bc4"), 83: (16, "decode_bc5"), 98: (16, "decode_bc7"), 99: (16, "decode_bc7")}


def source(rel):
    """The game file for a material's texture path, or None (outside Content, or missing). "mod:<id>/<path>" is a
    mod's own texture (meshpack.mod_models), read from the mod's folder."""
    root = CONTENT
    if rel.startswith("mod:"):
        from . import mods
        mod_id, _, rel = rel[4:].partition("/")
        root = mods.folder(mod_id)
        if root is None:
            return None
    rel = rel.replace("/", "\\").lstrip("\\")
    full = os.path.normpath(os.path.join(root, rel))
    if not full.lower().startswith(os.path.normpath(root).lower() + os.sep) or not os.path.isfile(full):
        return None
    return full


def _decode(path, size):
    """The texture as a Pillow image, from the largest mip at most size a side (or None: not a format read here)."""
    import texture2ddecoder
    from PIL import Image
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"DDS ":
        return None
    height, width = struct.unpack("<II", data[12:20])
    mips = max(1, struct.unpack("<I", data[28:32])[0])
    fourcc = data[84:88]
    at = 128
    if fourcc == b"DX10":
        fmt = _DXGI.get(struct.unpack("<I", data[128:132])[0])
        at = 148
    else:
        fmt = _FOURCC.get(fourcc)
    if not fmt:
        return None
    block, fn = fmt
    w, h = width, height
    for _ in range(mips - 1):                         # skip the mips larger than wanted
        if max(w, h) <= size:
            break
        at += max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * block
        w, h = max(1, w // 2), max(1, h // 2)
    n = max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * block
    if at + n > len(data):
        return None
    bw, bh = max(4, (w + 3) // 4 * 4), max(4, (h + 3) // 4 * 4)
    raw = getattr(texture2ddecoder, fn)(data[at:at + n], bw, bh)
    im = Image.frombytes("RGBA", (bw, bh), raw, "raw", "BGRA")
    if fn == "decode_bc4":                            # one channel: grey, as Pillow gives it
        im = im.getchannel("R")
    return im.crop((0, 0, w, h)) if (bw, bh) != (w, h) else im


def png(rel, size=512):
    """A cached PNG of the texture at most size pixels a side: its path, or None when the game has no such file."""
    from PIL import Image
    size = min(SIZES, key=lambda s: abs(s - size))
    src = source(rel)
    if src is None:
        return None
    name = rel.replace("mod:", "mod_", 1) if rel.startswith("mod:") else rel     # a mod's: under mod_<id>
    out = os.path.join(CACHE, str(size), os.path.splitext(name.replace("/", "\\").lstrip("\\"))[0] + ".png")
    if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(src):
        return out
    with _lock:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        im = _decode(src, size)
        if im is None:                                # uncompressed, BC2 and the rest: Pillow
            im = Image.open(src)
            im.load()
        if im.mode not in ("RGBA", "RGB", "L"):
            im = im.convert("RGBA")
        if max(im.size) > size:
            im = im.resize((max(1, im.width * size // max(im.size)), max(1, im.height * size // max(im.size))),
                           Image.LANCZOS)
        tmp = out + ".tmp"
        im.save(tmp, "PNG", compress_level=1)
        os.replace(tmp, out)
    return out


def cube_face(rel, face, size=1024):
    """A cached PNG of one face (0..5: +X, -X, +Y, -Y, +Z, -Z) of a cube-map DDS (the game's sky,
    Textures/BackgroundCube/Final/BackgroundCube.dds), at most size a side; None when it isn't one read here."""
    import texture2ddecoder
    from PIL import Image
    size = min(SIZES, key=lambda s: abs(s - size))
    src = source(rel)
    if src is None or not 0 <= face < 6:
        return None
    out = os.path.join(CACHE, "cube", str(size), os.path.splitext(rel.replace("/", "\\").lstrip("\\"))[0] + "_%d.png" % face)
    if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(src):
        return out
    with open(src, "rb") as f:
        head = f.read(148)
        if head[:4] != b"DDS " or head[84:88] != b"DX10":
            return None
        height, width = struct.unpack("<II", head[12:20])
        mips = max(1, struct.unpack("<I", head[28:32])[0])
        fmt = _DXGI.get(struct.unpack("<I", head[128:132])[0])
        if not fmt or not struct.unpack("<I", head[136:140])[0] & 4:     # not a cube map
            return None
        block, fn = fmt
        sizes, w, h = [], width, height
        for _ in range(mips):                          # each face holds its whole mip chain
            sizes.append((w, h, max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * block))
            w, h = max(1, w // 2), max(1, h // 2)
        level = next((i for i, (w, h, _) in enumerate(sizes) if max(w, h) <= size), len(sizes) - 1)
        w, h, n = sizes[level]
        f.seek(148 + face * sum(s[2] for s in sizes) + sum(s[2] for s in sizes[:level]))
        data = f.read(n)
    raw = getattr(texture2ddecoder, fn)(data, max(4, w), max(4, h))
    im = Image.frombytes("RGBA", (max(4, w), max(4, h)), raw, "raw", "BGRA").crop((0, 0, w, h)).convert("RGB")
    with _lock:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        im.save(out + ".tmp", "PNG", compress_level=1)
        os.replace(out + ".tmp", out)
    return out
