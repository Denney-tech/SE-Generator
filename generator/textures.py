"""The game's textures for the viewer, read from the local game install at runtime and never copied into the repo.

A model's material names its textures by path under the game's Content (Textures\\Models\\Cubes\\X_cm.dds). They're
DDS, mostly BC7 (with DXT5 and BC4); browsers can't read DDS, so each is decoded (Pillow) once, scaled down to the
viewer's texture size and cached as PNG in build/generator/textures/<size>/. Channels are kept exactly as the game
stores them (the viewer's shader reads them as the game's does: analyze nothing here):
  _cm         RGB colour, A metalness
  _ng         RGB normal, A gloss
  _add        R ambient occlusion, G emissive, A paint mask
  _alphamask  the cut-out mask
"""
import os
import threading

from . import paths

SIZES = (256, 512, 1024, 2048, 4096)
CONTENT = os.path.dirname(paths.GAME_DATA)              # the game's Content directory
CACHE = os.path.join(paths.BUILD, "textures")
_lock = threading.Lock()


def source(rel):
    """The game file for a material's texture path, or None (outside Content, or missing)."""
    rel = rel.replace("/", "\\").lstrip("\\")
    full = os.path.normpath(os.path.join(CONTENT, rel))
    if not full.lower().startswith(os.path.normpath(CONTENT).lower() + os.sep) or not os.path.isfile(full):
        return None
    return full


def png(rel, size=512):
    """A cached PNG of the texture at most size pixels a side: its path, or None when the game has no such file."""
    from PIL import Image
    size = min(SIZES, key=lambda s: abs(s - size))
    src = source(rel)
    if src is None:
        return None
    out = os.path.join(CACHE, str(size), os.path.splitext(rel.replace("/", "\\").lstrip("\\"))[0] + ".png")
    if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(src):
        return out
    with _lock:
        os.makedirs(os.path.dirname(out), exist_ok=True)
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
