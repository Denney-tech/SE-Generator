"""Colours: the game's ColorMaskHSV to display RGB (the same mapping the renderer uses)."""
import colorsys


def hsv_to_rgb(c):
    h, so, vo = c
    s = min(max(so + 0.8, 0.0), 1.0)
    v = min(max(vo + 0.55 - 0.1, 0.0), 1.0)
    return colorsys.hsv_to_rgb(h % 1.0, s, v)
