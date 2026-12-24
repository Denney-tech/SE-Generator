"""The game's paint shader for the viewer: the functions that colour a painted surface, read from the installed game's own
shader source (Content/Shaders) and put into the browser's shading language. Nothing of them is kept in the generator.

  paint()    GLSL text defining ColorizeGray(texel, paint, how much) and RemoveMetalnessFromColoring(metalness, how much)
             and what they call, or None when the game isn't installed or its shader changed shape
"""
import os
import re
import sys

from . import paths

SHADERS = os.path.join(os.path.dirname(paths.GAME_DATA.rstrip("\\/")), "Shaders")
WANTED = (("Math/Color.hlsli", ("rgb_to_hsv", "hsv_to_rgb")),
          ("Geometry/Materials/PixelUtilsMaterials.hlsli", ("ColorizeGray", "RemoveMetalnessFromColoring")))
FRAME = "vec3(0.0, 0.8, -0.1)"            # the frame constant ColorizeGray adds to every paint (the renderer's default)
SRGB = """
vec3 rgb_to_srgb(vec3 c) { return mix(c * 12.92, pow(abs(c), vec3(1.0 / 2.4)) * 1.055 - 0.055, step(0.0031308, c)); }
vec3 srgb_to_rgb(vec3 c) { return mix(c / 12.92, pow((abs(c) + 0.055) / 1.055, vec3(2.4)), step(0.04045, c)); }
"""                                       # the sRGB standard's two curves


def _function(source, name):
    m = re.search(r"^[ \t]*float[234]?[ \t]+%s[ \t]*\(" % name, source, re.M)
    if not m:
        raise ValueError("the game's shaders define no " + name)
    depth, i = 0, source.index("{", m.end())
    for j in range(i, len(source)):
        depth += (source[j] == "{") - (source[j] == "}")
        if depth == 0:
            return source[m.start():j + 1]
    raise ValueError("the end of %s wasn't found" % name)


def _glsl(text):
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r"\bframe_\.[\w.]+", FRAME, text)
    text = re.sub(r"\bfloat([234])\b", r"vec\1", text)
    for a, b in (("lerp", "mix"), ("frac", "fract")):
        text = re.sub(r"\b%s\b" % a, b, text)

    def number(m):
        n = m.group(0).rstrip("fF")
        return n if re.search(r"[.eE]", n) else n + ".0"
    text = re.sub(r"(?<![\w.])\d+\.?\d*(?:[eE][-+]?\d+)?[fF]?", number, text)
    return re.sub(r"(\w+\.([xyzw]{2,4})) = ([\d.]+);", lambda m: "%s = vec%d(%s);" % (m.group(1), len(m.group(2)), m.group(3)), text)


def paint():
    out = [SRGB]
    try:
        for f, names in WANTED:
            with open(os.path.join(SHADERS, *f.split("/")), encoding="utf-8", errors="replace") as fh:
                source = fh.read()
            out += [_glsl(_function(source, n)) for n in names]
    except (OSError, ValueError) as e:
        print("viewer: painted blocks are drawn unpainted: %s" % e, file=sys.stderr)
        return None
    return "\n".join(out) + "\n"
