"""Seams on a hull's skin (the owner, 2026-11-19: the Lormar's practice for the growth's angled armour, the IV's item
6): two touching single-cell armour pieces on the skin whose shared faces differ in more than SEAM of the face, a
visible step or ridge. The Lormar's hull has none to speak of because every skin cell is fitted to one continuous
surface; growth that copies, sweeps and chamfers pieces cell by cell can leave them where its pieces meet. A measure
for tests and notes (the III has 19 of its own, by design: its bow's and stern's 1:2 corners).

  seams(grid) -> [(cell, neighbour cell, mismatch share)]
"""
import numpy as np

SEAM = 0.25          # a face mismatch above this share of the face is a seam


def seams(g):
    """The skin's seams of grid g (analyze.model's): [(cell, the neighbour along +x, +y or +z, mismatch share)]."""
    from .analyze import air
    from .analyze.shell import is_armour
    from .lib import armorfit
    from .stages.shapes import shapes
    N = armorfit.N
    ss = shapes("Large" if g.large else "Small")
    skin = air.envelope(g)["skin"]
    occ = {}

    def o(b):
        if id(b) not in occ:
            x = ss.occ(b.subtype, b.fwd, b.up)
            occ[id(b)] = (np.ones(N ** 3, bool) if x is None else np.asarray(x, bool)).reshape(N, N, N)
        return occ[id(b)]
    out = []
    for c, b in g.occ.items():
        if c not in skin or not is_armour(b) or len(b.cells()) != 1:
            continue
        for k in range(3):
            n = list(c)
            n[k] += 1
            n = tuple(n)
            nb = g.occ.get(n)
            if nb is None or n not in skin or not is_armour(nb) or len(nb.cells()) != 1:
                continue
            m = float((np.take(o(b), N - 1, axis=k) != np.take(o(nb), 0, axis=k)).mean())
            if m > SEAM:
                out.append((c, n, m))
    return out
