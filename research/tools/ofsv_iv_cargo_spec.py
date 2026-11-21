"""The OFSV IV's cargo room as two manual steps (the owner, 2026-11-21; plan.md round 17). This is blueprint input,
not a generator rule: the cells are the owner's, in the IV's grid (station z, bow at -z; waterline y; buttock x, port
at -x).

  decks: research/specs/ofsv-iv-cargo-edits.json, applied once the hull is shaped (--stretch "... | edits=FILE:
    after=decks"), so the build's routing joins what it adds:
    - every small cargo container taken out, the conveyor runs only it used pruned, embedded cells backfilled
    - two bulk cargo containers (Economy2, 6x3x3) at stations 1..6, waterlines -3..-1, buttocks -3..-1 and 1..3
  build: research/specs/ofsv-iv-cargo-room-edits.json, applied to the built blueprint (after=build): the hull under
    the neck still holds the source's refineries and assembler until the build moves them to the production room
    - the cargo room's aisle carved between the containers at buttock 0, waterlines -2..-1
    - a tunnel of square corridor blocks (the Signal pack's corridors, not Fieldwork's round ones: the owner's
      "corridor blocks") at waterline -2 through the neck to the production room, along buttock 1 (buttock 0 carries
      the ventral turret's feed at station -3), with a ladder up a one-cell shaft at its fore end onto the production
      room's walk

Every pose is chosen from the block's own shape (the walk model's voxels: a corridor open toward the cells it joins and
closed elsewhere) or its definition (the container's length along the ship, its open top up, its end ports at the
stations beyond its ends). Each step's cells are checked against the blueprint that step edits. Run from the
repository's root:
  python research/tools/ofsv_iv_cargo_spec.py decks CHAIN_BP   (the IV's hull chain after its last shaping step)
  python research/tools/ofsv_iv_cargo_spec.py build BUILT_BP   (the IV built with the decks step only)"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.getcwd())
from generator import clearance  # noqa: F401,E402  (lib/ on the path)
from generator import edit  # noqa: E402
from generator.analyze.model import Model  # noqa: E402
from generator.lib import armorfit  # noqa: E402
from generator.stages import routing  # noqa: E402
import walkmodel  # noqa: E402

OUT = os.path.join("research", "specs", "ofsv-iv-cargo-edits.json")
OUT_ROOM = os.path.join("research", "specs", "ofsv-iv-cargo-room-edits.json")
BULK = "CargoContainer/LargeBlockBulkContainerA"
CORRIDOR = {2: ("CubeBlock/Corridor", "CubeBlock/CorridorCorner"), 3: ("CubeBlock/CorridorT",),
            4: ("CubeBlock/CorridorX",)}
LADDER = "Ladder2/"
N6 = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
UP = (0, 1, 0)

SMALL = [(3, 0, -13), (-3, 0, -13), (2, 0, 9), (-2, 0, 9), (0, 0, -14), (0, 0, -13)]
BOXES = [[(x, y, z) for x in xs for y in (-3, -2, -1) for z in range(1, 7)] for xs in ((-3, -2, -1), (1, 2, 3))]
AISLE = [(0, y, z) for y in (-2, -1) for z in range(1, 7)]
TUNNEL = [(1, -2, z) for z in range(-6, 1)] + [(0, -2, 0)]
SHAFT = [(0, -2, -6), (0, -1, -6)]


def poses():
    for f, u, _ in armorfit.orientations():
        yield f, u


def open_faces(key, f, u):
    """The faces of a one-cell block a character passes through: the middle of the face empty in the walk model."""
    v = np.array(walkmodel.shape(key, f, u))
    n = int(v.max()) + 1 if len(v) else 10
    lo, hi = n // 2 - 2, n // 2 + 1
    out = set()
    for d in N6:
        i = next(k for k in range(3) if d[k])
        layer = n - 1 if d[i] > 0 else 0
        others = [k for k in range(3) if k != i]
        hit = len(v) and np.any((v[:, i] == layer) & (v[:, others[0]] >= lo) & (v[:, others[0]] <= hi)
                                & (v[:, others[1]] >= lo) & (v[:, others[1]] <= hi))
        if not hit:
            out.add(d)
    return out


def corridor_at(c, joins):
    """The corridor piece and pose open exactly toward the cells it joins (and the floor under it closed)."""
    want = {tuple(int(j[i] - c[i]) for i in range(3)) for j in joins}
    for key in CORRIDOR[len(want)]:
        for f, u in poses():
            if u != "Up":
                continue
            if open_faces(key, f, u) & set(N6) - {UP} == want:
                return key, f, u
    raise SystemExit("no corridor piece opens toward %s at %s" % (sorted(want), c))


def bulk_at(box):
    lo = tuple(min(c[i] for c in box) for i in range(3))
    for f, u in poses():
        if set(edit._cells(BULK, lo, f, u)) != set(box):
            continue
        ports = routing.ports_of({"key": BULK, "min": list(lo), "fwd": f, "up": u})
        ends = [v for _c, v, _ in ports if v[2]]
        if u == "Up" and len(ends) == 2:                    # (its open top up, its end ports along the ship)
            return lo, f, u
    raise SystemExit("no pose of %s fills %s..." % (BULK, lo))


def ladder_at(c, wall):
    """The ladder against the wall on that side (its voxels hugging that face)."""
    for f, u in poses():
        if u != "Up":
            continue
        v = np.array(walkmodel.shape(LADDER, f, u))
        if not len(v):
            continue
        i = next(k for k in range(3) if wall[k])
        if (wall[i] > 0 and v[:, i].min() >= 5) or (wall[i] < 0 and v[:, i].max() <= 4):
            return LADDER, f, u
    raise SystemExit("no ladder pose against %s" % (wall,))


def main(step, bp):
    g = Model("file:" + os.path.abspath(bp)).main
    occ = {tuple(int(v) for v in k): b for k, b in g.occ.items()}
    if step == "decks":
        carve = sorted(set(c for b in BOXES for c in b))
        out = OUT
    else:
        carve = sorted(set(AISLE) | set(TUNNEL) | set(SHAFT))
        out = OUT_ROOM
        top = (SHAFT[-1][0], SHAFT[-1][1] + 1, SHAFT[-1][2])
        if top in occ and occ[top].lib.get("family") not in ("catwalks", "floors and structural"):
            raise SystemExit("the shaft's top %s holds %s (the walk onto the production room)" % (top, occ[top].key))
    bad = [(c, occ[c].key) for c in carve if c in occ and not edit.is_fill(occ[c].key)]
    if bad:
        raise SystemExit("cells to carve hold more than fill: %s" % bad[:8])
    edits = []
    if step == "decks":
        for c in SMALL:
            if c not in occ or occ[c].subtype != "LargeBlockSmallContainer":
                raise SystemExit("no small cargo container at %s" % (c,))
        edits.append({"op": "remove", "grid": g.index, "ats": [list(c) for c in SMALL], "fill": True, "prune": True})
    edits.append({"op": "remove", "grid": g.index, "ats": [list(c) for c in carve if c in occ]})
    if step == "decks":
        for box in BOXES:
            lo, f, u = bulk_at(box)
            edits.append({"op": "add", "grid": g.index, "key": BULK, "min": list(lo), "fwd": f, "up": u, "like": None})
    else:
        path = [(0, -2, -6)] + TUNNEL + [(0, -2, 1)]       # the shaft's foot, the tunnel, the aisle's first cell
        for i, c in enumerate(TUNNEL):
            key, f, u = corridor_at(c, [path[i], path[i + 2]])
            edits.append({"op": "add", "grid": g.index, "key": key, "min": list(c), "fwd": f, "up": u, "like": None})
        for c in SHAFT:                                    # against the shaft's port wall (the tunnel enters to starboard)
            key, f, u = ladder_at(c, (-1, 0, 0))
            edits.append({"op": "add", "grid": g.index, "key": key, "min": list(c), "fwd": f, "up": u, "like": None})
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump({"edits": edits}, open(out, "w", encoding="utf-8"), indent=1)
    print("wrote %s: %d edits (%d cells carved)" % (out, len(edits), len(carve)))
    for e in edits:
        if e["op"] == "add":
            print("  add %s at %s fwd=%s up=%s" % (e["key"], tuple(e["min"]), e["fwd"], e["up"]))


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("decks", "build"):
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
