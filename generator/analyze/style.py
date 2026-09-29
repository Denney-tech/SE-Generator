"""Style: the design's palette in layers, and its clutter.

Palette layers (the owner's palette roles, broad to granular; a narrower layer overrides a broader):
  grid      every colour and its share of all blocks (all grids); `size` = the colours that cover
            95 % of the blocks. The armour's colours in order are primary, secondary and accents.
  zone      per room (air.py): its blocks' main colour when it isn't the grid's primary
  purpose   per block purpose of the block library (hydrogen storage, power by kind, conveyors by
            style, thrust by kind, weapons, tools, cargo, glass, lights) with at least two blocks:
            its main colour, how consistently it's used, and which armour colour it `uses` (primary,
            secondary, accent) or `own` for a colour of its own (a granular rule, like hydrogen tanks
            in red)
  modules   the sub-grids' main colour against the main grid's
Skins: armour skins and how many blocks wear each.
Clutter: decorative and interior blocks (railings and trim, furniture, lights, screens, decor) per
room cell and per 100 envelope cells (the steadier measure: rooms can be tiny), a density knob.

Colours are the game's ColorMaskHSV, rounded to 3 places; `hex` is the renderer's display colour.
"""
import collections
import colorsys

from ..paint import hsv_to_rgb
from .shell import is_armour

CLUTTER = {"railings and trim", "furniture", "interior lights and inset decor", "screens", "neon",
           "lab screens and billboards", "laboratory decor", "entertainment", "couches", "desks",
           "command furniture", "damaged conduits", "planters", "kitchen", "bathrooms"}


def key(c):
    return tuple(round(v, 3) for v in c) if c is not None else None


def hexc(c):
    r, g, b = hsv_to_rgb(c)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))


def name(c):
    r, g, b = hsv_to_rgb(c)
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if s < 0.18:
        return "white" if v > 0.8 else "light grey" if v > 0.6 else "grey" if v > 0.35 else "dark grey" if v > 0.15 else "black"
    hue = h * 360
    for lim, nm in ((15, "red"), (40, "orange"), (65, "gold" if s < 0.75 else "yellow"), (160, "green"),
                    (200, "cyan"), (255, "blue"), (290, "purple"), (335, "magenta"), (361, "red")):
        if hue < lim:
            return ("dark " if v < 0.35 else "") + nm


def entry(c, n, total):
    return {"hsv": list(c), "hex": hexc(c), "name": name(c), "share": round(n / total, 3)}


def main_colour(blocks):
    cnt = collections.Counter(key(b.colour) for b in blocks if b.colour is not None)
    if not cnt:
        return None, 0.0
    c, n = cnt.most_common(1)[0]
    return c, n / sum(cnt.values())


def analyse(model, airres):
    blocks = [b for b in model.blocks()]
    painted = [b for b in blocks if b.colour is not None]
    total = max(len(painted), 1)
    cnt = collections.Counter(key(b.colour) for b in painted)
    covered, size = 0, 0
    for _, n in cnt.most_common():
        if covered >= 0.95 * total:
            break
        covered += n
        size += 1
    arm = [b for b in painted if is_armour(b)]
    acnt = collections.Counter(key(b.colour) for b in arm)
    aroles = []
    for i, (c, n) in enumerate(acnt.most_common(6)):
        if n / max(len(arm), 1) < 0.02:
            break
        aroles.append({"role": "primary" if i == 0 else "secondary" if i == 1 else "accent", **entry(c, n, max(len(arm), 1))})
    primary = tuple(aroles[0]["hsv"]) if aroles else None

    purposes = collections.defaultdict(list)
    for b in painted:
        for p in b.lib.get("purposes", []):
            purposes[p].append(b)
    purpose = {}
    for p, bs in sorted(purposes.items()):
        if len(bs) < 2:
            continue
        c, cons = main_colour(bs)
        role = next((a["role"] for a in aroles if tuple(a["hsv"]) == c), "own")
        purpose[p] = {**entry(c, 1, 1), "blocks": len(bs), "consistency": round(cons, 2), "uses": role}
        purpose[p].pop("share")

    g = model.main
    zone = []
    for i, r in enumerate(airres["rooms"]):
        rb = {id(g.occ[c]): g.occ[c] for c in r if c in g.occ}
        c, cons = main_colour(list(rb.values()))
        if c is not None and c != primary:
            zone.append({"room": i, **entry(c, 1, 1), "consistency": round(cons, 2)})
            zone[-1].pop("share")

    main_c, _ = main_colour(g.blocks)
    mods = []
    for s in model.grids:
        if s is g:
            continue
        c, cons = main_colour(s.blocks)
        if c is not None:
            mods.append({"grid": s.name, "name": name(c), "hex": hexc(c), "same_as_main": c == main_c})

    skins = collections.Counter(b.skin for b in blocks if b.skin)
    room_cells = sum(len(r) for r in airres["rooms"])
    clutter = sum(1 for b in g.blocks if b.lib.get("family") in CLUTTER)
    return {"palette": {"colours": len(cnt), "size": size,
                        "grid": [entry(c, n, total) for c, n in cnt.most_common(8)],
                        "armour": aroles, "zone": zone, "purpose": purpose, "modules": mods},
            "skins": dict(skins.most_common()),
            "clutter": {"blocks": clutter, "per_room_cell": round(clutter / room_cells, 2) if room_cells else None,
                        "per_100_envelope": round(100 * clutter / max(len(airres["env"]["volume"]), 1), 2)}}
