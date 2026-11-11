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


def build(recesses, g, hull, placed, report, N=8):
    """Fields, lintel and a vent at every hangar mouth (`recesses`: the lathe's cut boxes)."""
    from .sketch import _defs
    for key in FIELDS.values():
        _defs(key)
    rep = {"hangars": 0, "fields": 0, "lintel": 0, "vents": 0}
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
            c = cell(t, u_lo - 1, r_lo + 1)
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
        rep["hangars"] += 1
    report["hangar_fields"] = rep
    return rep
