"""Hangar mouths closed by force fields (the owner, 2026-11-05 and 2026-11-10: GFA Hangar Force Fields, mod 3680348514;
a field holds air across an open mouth, so craft fly in and out without a door cycle).

The mod's fields come in three fixed sizes, each framed on all four sides (a post a cell wide at each end, a thin
rail along the top and bottom, corner brackets); fields side by side don't merge into one opening:

    GFA_LG_IMP_FieldSmall         6 x 4 cells   opening 4 cells (about 9.5 m) x about 9.3 m
    GFA_LG_IMP_FieldSmall_Uneven  7 x 4 cells   opening 5 cells (about 12 m)
    GFA_LG_REB_Field13           13 x 4 cells   opening 11 cells (about 26.8 m)

A mouth `w` cells wide takes a symmetric row of fields `w + 2` cells long (the outer posts set into the wall either
side), on its floor (the owner, 2026-11-10: the field low, an armour lintel closing the rest of the mouth's height):
11 wide (1:8) one 13 x 4; 23 wide (1:4) 6 + 13 + 6. Each hangar gets an air vent (it stays a compartment).
"""
import itertools

import numpy as np

from .lib import sebp

FIELDS = {6: "AdvancedDoor/GFA_LG_IMP_FieldSmall", 7: "AdvancedDoor/GFA_LG_IMP_FieldSmall_Uneven",
          13: "AdvancedDoor/GFA_LG_REB_Field13"}
ROWS = 4
NAME = {(1, 0, 0): "Right", (-1, 0, 0): "Left", (0, 0, 1): "Backward", (0, 0, -1): "Forward"}


def row_of(width):
    """The fields along a mouth `width` cells wide: a symmetric sequence of sizes adding to width + 2 (fewest
    blocks, then the widest middle), or None."""
    total = width + 2
    best = None
    for n in range(1, 6):
        for seq in itertools.product(sorted(FIELDS), repeat=n):
            if sum(seq) != total or list(seq) != list(reversed(seq)):
                continue
            key = (n, -max(seq))
            if best is None or key < best[0]:
                best = (key, list(seq))
        if best:
            return best[1]
    return None


# Its screen's top is the model's +Y at rotation 0 (the model's UVs, and the viewer's screens drawn as the game
# draws them, 2026-11-15). The model carries four screen materials on the same face, one a quarter turn (ScreenArea,
# 90, 180, 270); the game shows only the saved rotation's. The viewer used to draw all four placeholders at once,
# which is how the -X reading of 2026-11-09 came about: sketches up to 18 have the logo on its side.
LOGO_PANEL = "TextPanel/LargeLCDPanel3x3"
BEACON = "Beacon/LargeBlockBeaconReskin"        # DecorativeBlocks3, 1 x 2 x 1, stands on its Down face
SYMBOL = "CubeBlock/LargeSymbol%d"              # the glyph lies on its Down face, read from Up, its top at Forward


def _marks(k, cell, sg, ax, u_lo, u_hi, r_lo, r_hi, t_f, t_in, g, hull, put, placed, rep, report, logo, marks,
           scale):
    """A hangar's number and logo (the owner, 2026-11-11): over the mouth on the fill above the force fields, seen
    from outside the logo (the 3 x 3 KDY panel) on the left and the number block on the right; the number again on
    the back wall over the inner door, facing in; a short-range beacon named for the hangar on its floor."""
    no = k + 1
    out = (sg, 0, 0) if ax == 0 else (0, 0, sg)
    inward = tuple(-v for v in out)
    right = tuple(int(v) for v in np.cross(np.array(inward), np.array([0, 1, 0])))
    uvec = (0, 0, 1) if ax == 0 else (1, 0, 0)
    rs = int(np.dot(right, uvec))                                  # +1: right is +u
    mid = (u_lo + u_hi) // 2
    occ = lambda c: c in hull.at or g.at(c) is not None

    def flat(c):                                                   # a full armour cube (no slope: nothing overhangs)
        k_ = hull.at.get(c)
        return k_ is not None and "BlockArmorBlock" in hull.blocks[k_][0]
    # the owner, 2026-11-12: the logo and the number toward the left and right edges of the flat face, one cell in
    # from each, never over the angled armour
    rows, u_logo, u_num = None, None, None
    for y0 in range(r_lo + ROWS, r_hi + 6):                        # the lowest three rows with a flat face behind
        ok_ = lambda u: all(flat(cell(t_f, u, y)) and not occ(cell(t_f + 1, u, y)) for y in range(y0, y0 + 3))
        face = [u for u in range(u_lo - 8, u_hi + 9) if all(flat(cell(t_f, u, y)) for y in range(y0, y0 + 3))]
        if len(face) < 7:                                          # margin, 3 for the logo, a gap, the number, margin
            continue
        left_edge, right_edge = (min(face), max(face)) if rs > 0 else (max(face), min(face))   # left from outside: -rs
        u_logo = [left_edge + rs * (1 + j) for j in range(3)]
        u_num = right_edge - rs
        if not all(ok_(u) for u in u_logo) or not ok_(u_num):     # (something standing in front, e.g. a rib)
            continue
        rows = y0
        break
    if rows is None:
        report["warnings"].append("hangar %d: no face over the mouth for its logo and number" % no)
    else:
        nb = SYMBOL % no if no <= 9 else None
        if nb and put(nb, cell(t_f + 1, u_num, rows + 1), "Up", NAME[out], name="Hangar %d Number" % no):
            rep["numbers"] += 1
        if logo and logo.get("image"):
            import os
            from . import lcdart
            from .lib import sebp
            if os.path.exists(logo["image"]):
                art = lcdart.text(logo["image"], ink=tuple(logo.get("ink", (170, 30, 36))),
                                  paper=tuple(logo.get("paper", (92, 94, 98))), turn=logo.get("turn", 0))
                xml = lcdart.panel_xml(art, background=tuple(logo.get("paper", (92, 94, 98))))
                fwd = NAME[inward]
                up = next(u for u in ("Up", "Down", "Forward", "Backward", "Left", "Right")
                          if abs(np.dot(sebp.DIRS[fwd], sebp.DIRS[u])) < 0.5
                          and tuple(int(round(v)) for v in sebp.basis(fwd, u)[:, 1]) == (0, 1, 0))
                cs = [cell(t_f + 1, u, rows + i) for u in u_logo for i in range(3)]
                mn = tuple(min(c[d] for c in cs) for d in range(3))
                if g.fits(LOGO_PANEL, mn, fwd, up):
                    g.place(LOGO_PANEL, mn, fwd, up, color=None, name="Hangar %d Logo" % no, xml=xml)
                    placed[LOGO_PANEL] += 1
                    rep["logos"] += 1
            else:
                report["warnings"].append("hangar %d: no logo image at %s" % (no, logo["image"]))
    # the back wall, over the inner door (the warehouse's hangar doors fill the mouth's lowest 3 rows there)
    t_w = int(round(t_in - 0.5))
    for y in range(r_lo + 3, r_hi + 1):
        c = cell(t_w + 1, mid, y)
        if occ(cell(t_w, mid, y)) and not occ(c):
            if no <= 9 and put(SYMBOL % no, c, "Up", NAME[out], name="Hangar %d Number, Inside" % no):
                rep["numbers"] += 1
            break
    # the beacon: on the hangar's floor in a back corner
    radius = float(marks.get("beacon_m", 100)) * scale
    for u in (u_lo, u_hi):
        c = cell(t_w + 1, u, r_lo)
        if occ(c) or occ((c[0], c[1] + 1, c[2])):
            continue
        if put(BEACON, c, "Forward", "Up", name="Hangar %d Beacon" % no,
               props=[("BroadcastRadius", radius), ("EnableBroadcasting", "true"), ("HudText", "Hangar %d" % no)]):
            rep["beacons"] += 1
            break
    else:
        report["warnings"].append("hangar %d: no floor corner for its beacon" % no)


def build(recesses, g, hull, placed, report, N=8, logo=None, put=None, marks=None, scale=1):
    """Fields, lintel and a vent at every hangar mouth (`recesses`: the lathe's cut boxes), and each hangar's marks
    (_marks) when `put` is given."""
    from .sketch import _defs
    for key in FIELDS.values():
        _defs(key)
    rep = {"hangars": 0, "fields": 0, "lintel": 0, "vents": 0, "numbers": 0, "logos": 0, "beacons": 0}
    for k, b in enumerate(recesses or []):
        x0, y0, z0, x1, y1, z1 = b
        ax = 0 if abs(x0 + x1) > abs(z0 + z1) else 2               # the mouth faces out along this axis
        sg = 1 if (x0 + x1 if ax == 0 else z0 + z1) > 0 else -1
        a0, a1 = (z0, z1) if ax == 0 else (x0, x1)
        u_lo, u_hi = int(np.ceil(a0 + 0.5)), int(np.floor(a1 - 0.5))
        width = u_hi - u_lo + 1
        r_lo, r_hi = int(round(y0)), int(round(y1)) - 1
        t_in, t_out = sorted((abs(x0), abs(x1)) if ax == 0 else (abs(z0), abs(z1)))

        def cell(t, u, y):
            return (sg * t, y, u) if ax == 0 else (u, y, sg * t)
        # the wall's outermost column beside the mouth: the fields' plane
        t_f = None
        for t in range(int(t_out), int(t_in), -1):
            if all(cell(t, u, y) in hull.at for u in (u_lo - 1, u_hi + 1) for y in range(r_lo, r_lo + ROWS)):
                t_f = t
                break
        seq = row_of(width)
        if t_f is None or not seq or r_hi - r_lo + 1 < ROWS:
            report["warnings"].append("hangar %d: no force field fits its mouth (%d wide, %d tall)"
                                      % (k + 1, width, r_hi - r_lo + 1))
            continue
        inward = tuple(-v for v in ((sg, 0, 0) if ax == 0 else (0, 0, sg)))
        u = u_lo - 1
        group = "Hangar %d Force Fields" % (k + 1)
        for i, w in enumerate(seq):
            cells = [cell(t_f, u + j, y) for j in range(w) for y in range(r_lo, r_lo + ROWS)]
            for c in cells:
                hull.pop(c)
                blk = g.at(c)
                if blk is not None:
                    g.remove(blk)
            lo = tuple(int(min(c[d] for c in cells)) for d in range(3))
            # the frame's half-cell depth on the outer side: its model's +Z (Backward) half, so Forward points in
            g.place(FIELDS[w], lo, NAME[inward], "Up", name="Hangar %d Force Field %d" % (k + 1, i + 1),
                    props=[("State", "false")], group=group)
            placed[FIELDS[w]] += 1
            rep["fields"] += 1
            u += w
        for y in range(r_lo + ROWS, r_hi + 1):                     # the lintel over the fields: hull armour
            for uu in range(u_lo, u_hi + 1):
                c = cell(t_f, uu, y)
                if c not in hull.at and g.at(c) is None:
                    hull.put(c, ("LargeBlockArmorBlock", "Forward", "Up", [c], [np.ones((N, N, N), bool)]))
                    rep["lintel"] += 1
        # the hangar's vent: in its side wall, two cells in from the mouth, facing across the hangar
        for t in range(t_f - 2, int(t_in), -1):
            c = cell(t, u_lo - 1, r_hi)                            # at the top of the wall (the owner, 2026-11-11)
            if c in hull.at:
                from .docks import vent_for
                face = (0, 0, 1) if ax == 0 else (1, 0, 0)
                key = vent_for(c, face, hull, g)
                hull.pop(c)
                g.place(key, c, NAME[face], "Up", name="Hangar %d Vent" % (k + 1),
                        xml="<IsDepressurizing>false</IsDepressurizing>")
                placed[key] += 1
                rep["vents"] += 1
                break
        if put is not None:
            _marks(k, cell, sg, ax, u_lo, u_hi, r_lo, r_hi, t_f, t_in, g, hull, put, placed, rep, report, logo,
                   marks or {}, scale)
        rep["hangars"] += 1
    report["hangar_fields"] = rep
    return rep
