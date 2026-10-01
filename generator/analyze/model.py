"""The analysis model: a read blueprint (blueprint.read) with every block placed in its grid's cells.

  Grid:  size, static, name, blocks [Block], occ {cell: Block}, lo/hi (cell bounds), the pose (R, pos)
         relative to the first grid, and the joint that carries it (Block on its parent, or None)
  Block: the reader's fields plus d (the block's definition from blocks_ext, or None for modded
         blocks the library doesn't know), lib (its block-library entry), R (local axes in grid
         axes), ext (cells it spans per grid axis), cells, centre (cell units)

A block the library doesn't know takes one cell and is listed in Model.unknown, so an analysis
names what it couldn't read instead of guessing.
"""
import collections
import json
import os

import numpy as np

from .. import blueprint, catalogue, paths

DIRS = blueprint.DIRS
VEC2DIR = {v: k for k, v in DIRS.items()}
NEIGH = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
_DEFS = None
_LIB = None


def defs():
    global _DEFS
    if _DEFS is None:
        _DEFS = json.load(open(os.path.join(paths.REFERENCE, "blocks_ext.json"), encoding="utf-8"))
        _DEFS.update(catalogue.mod_defs()[0])         # added mods' blocks (catalogue.add_mod)
    return _DEFS


def lib():
    global _LIB
    if _LIB is None:
        _LIB = catalogue.load()
    return _LIB


class Block:
    def __init__(self, grid, raw):
        self.__dict__.update(raw)
        self.grid = grid
        self.d = defs().get(self.key)
        self.lib = lib().get(self.key, catalogue.DEFAULT)
        self.R = blueprint.block_basis(self.fwd, self.up)
        self.size = np.array(self.d["size"] if self.d else (1, 1, 1), int)
        self.ext = np.rint(np.abs(self.R) @ self.size).astype(int)
        self.min = np.array(self.min, int)
        self.centre = self.min + (self.ext - 1) / 2.0

    def cells(self):
        m, e = self.min, self.ext
        return [(m[0] + i, m[1] + j, m[2] + k) for i in range(e[0]) for j in range(e[1]) for k in range(e[2])]

    def vec(self, local_dir):
        """A local direction (Forward, Up, ...) in grid axes."""
        return tuple(int(x) for x in np.rint(self.R @ np.array(DIRS[local_dir], float)))

    def local_dir(self, v):
        """A grid direction in the block's own terms (Forward, Up, ...)."""
        return VEC2DIR[tuple(int(x) for x in np.rint(self.R.T @ np.array(v, float)))]

    def local_cell(self, cell):
        return tuple(np.rint(self.R.T @ (np.array(cell, float) - self.centre) + (self.size - 1) / 2.0).astype(int))

    def ports(self):
        """Conveyor ports: [(cell, outward direction in grid axes, small port)]."""
        out = []
        if not self.d:
            return out
        for p in self.d.get("conveyor_ports") or []:
            c = np.array(p["cell"], float) + np.array(self.d["center"], float)
            cell = tuple(np.rint(self.centre + self.R @ (c - (self.size - 1) / 2.0)).astype(int))
            out.append((cell, self.vec(p["dir"]), p["small"]))
        return out

    def __repr__(self):
        return "<%s at %s>" % (self.key, tuple(self.min))


class Grid:
    def __init__(self, raw, index):
        self.index = index
        self.name, self.size, self.static = raw["name"], raw["size"], raw["static"]
        self.R, self.pos, self.groups = raw["R"], raw["pos"], raw.get("groups", {})
        self.blocks = [Block(self, b) for b in raw["blocks"]]
        self.occ = {}
        for b in self.blocks:
            for c in b.cells():
                self.occ[c] = b
        cells = np.array(list(self.occ)) if self.occ else np.zeros((1, 3), int)
        self.lo, self.hi = cells.min(0), cells.max(0)
        self.joint = None         # the block on the parent grid that carries this grid
        self.parent = None
        self.children = []

    @property
    def large(self):
        return self.size > 1


class Model:
    def __init__(self, src, raw=None):
        """src: a source (blueprint.find); raw: its blueprint.read, when the caller has read it already."""
        self.src = src
        raw = raw if raw is not None else blueprint.read(blueprint.find(src))
        self.name, self.author, self.path = raw["name"], raw["author"], raw["path"]
        self.grids = [Grid(g, i) for i, g in enumerate(raw["grids"])]
        self.unknown = collections.Counter(b.key for g in self.grids for b in g.blocks if b.d is None)
        by_eid = {b.eid: b for g in self.grids for b in g.blocks if b.eid}
        # joints: a mechanical base's TopBlockId names the top block, whose grid it carries
        for g in self.grids:
            for b in g.blocks:
                t = by_eid.get(b.top) if b.top else None
                if t is not None and t.grid is not g and t.grid.parent is None and not self._ancestor(t.grid, g):
                    t.grid.parent, t.grid.joint = g, b
                    g.children.append(t.grid)
        self.by_eid = by_eid
        # the main grid: the root (a grid no joint carries) of the biggest design, counting what its joints
        # carry (a rover's wheels, a ship's rigs), so a trailer or a docked craft never outranks it
        roots = [g for g in self.grids if g.parent is None]

        def tree_blocks(g):
            return len(g.blocks) + sum(tree_blocks(c) for c in g.children)
        self.main = max(roots, key=tree_blocks) if roots else self.grids[0]

    @staticmethod
    def _ancestor(a, g):
        """Whether grid a already carries grid g (so a link from g to a would close a loop: two grids
        whose joints each hold the other, as some designs save)."""
        while g is not None:
            if g is a:
                return True
            g = g.parent
        return False

    def blocks(self):
        for g in self.grids:
            yield from g.blocks
