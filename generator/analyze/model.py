"""The analysis model: a read blueprint (blueprint.read) with every block placed in its grid's cells.

  Grid:  size, static, name, blocks [Block], occ {cell: Block}, lo/hi (cell bounds), the pose (R, pos)
         relative to the first grid, and the joint that carries it (Block on its parent, or None)
  Block: the reader's fields plus d (the block's definition, or None for a block neither the game nor a mod
         defines), lib (its block-library entry), R (local axes in grid axes), ext (cells it spans per grid
         axis), cells, centre (cell units)

Definitions (blockdefs.py; the owner, 2026-10-09): read from the installed game, with its size, airtightness and
per-face airtightness as the game computes them, over the stored dump (reference/blocks_ext.json, which keeps
what only a running game gives: mass, conveyor ports, dummies, stats). The game's files are checked whenever a
model is built, and read again when they changed. A blueprint's mods (blockdefs.blueprint_mods: a save's list
beside it, else the downloaded mods defining blocks the game doesn't) overlay the game's for that blueprint only;
Model.mods names them. A block known only from its definition (a mod nobody added to the library) gets its size
and air from it, with defaults for the rest (d["partial"]).

A block with no definition at all takes one cell and is listed in Model.unknown (with the partial ones), so an
analysis names what it couldn't read instead of guessing.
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
_DEFS_GAME = None                 # the game definitions _DEFS was built over (rebuilt when the game's files change)
_LIB = None
_OVERLAY = {}                     # while a model builds its grids: its mods' definitions of blocks the game has
_LIB_OVERLAY = {}                 # ... and its mods' library entries (mods.library)


def defs():
    """The block definitions: the dump and the added mods' (catalogue.add_mod), with the installed game's own
    reading over them. Built at first use; refresh_defs() checks the game's files again (each model build)."""
    if _DEFS is None:
        refresh_defs()
    return _DEFS


def refresh_defs():
    """Rebuild the definitions when the installed game's files changed since they were read (blockdefs.game())."""
    global _DEFS, _DEFS_GAME
    from .. import blockdefs
    live = blockdefs.game()
    if _DEFS is None or live is not _DEFS_GAME:
        d = json.load(open(os.path.join(paths.REFERENCE, "blocks_ext.json"), encoding="utf-8"))
        d.update(catalogue.mod_defs()[0])             # added mods' blocks (catalogue.add_mod)
        blockdefs.apply(d, live)
        _DEFS, _DEFS_GAME = d, live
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
        self.d = _OVERLAY.get(self.key) or defs().get(self.key)
        self.lib = _LIB_OVERLAY.get(self.key) or lib().get(self.key, catalogue.DEFAULT)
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

    def upgrade_ports(self):
        """Upgrade ports (the model's detector_upgrade_* dummies): [(cell, outward direction in grid axes)]. A dummy
        lies on (or just inside) the face its axis reaches furthest toward; its cell is the block's cell there."""
        out = []
        if not self.d:
            return out
        half = np.array(self.d["size"], float) * 1.25
        off = np.array(self.d.get("model_offset") or [0, 0, 0], float)
        for du in self.d.get("dummies") or []:
            if "upgrade" not in str(du.get("name", "")).lower():
                continue
            p = np.array(du["pos"], float) + off
            ax = int(np.argmax(np.abs(p) / half))
            sg = 1 if p[ax] > 0 else -1
            local = np.clip(np.floor(p / 2.5 + np.array(self.d["size"], float) / 2.0), 0, np.array(self.d["size"]) - 1)
            local[ax] = self.d["size"][ax] - 1 if sg > 0 else 0
            v = np.zeros(3)
            v[ax] = sg
            cell = tuple(np.rint(self.centre + self.R @ (local - (np.array(self.d["size"], float) - 1) / 2.0)).astype(int))
            out.append((cell, tuple(int(x) for x in np.rint(self.R @ v))))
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
        refresh_defs()                                 # the game updated since the last model: read it again
        self.mods = self._mods(raw)
        try:
            self.grids = [Grid(g, i) for i, g in enumerate(raw["grids"])]
        finally:
            _OVERLAY.clear()
            _LIB_OVERLAY.clear()
        # modded blocks: what the analysis knows of them (mods.library: a family from the game type, or unknown)
        self.modded = collections.Counter(b.key for g in self.grids for b in g.blocks if (b.lib or {}).get("mod"))
        self.unknown_kinds = sorted({b.key for g in self.grids for b in g.blocks
                                     if (b.lib or {}).get("family") == "unknown (modded)"})
        self.unknown = collections.Counter(b.key for g in self.grids for b in g.blocks if b.d is None or b.d.get("partial"))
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
    def _mods(raw):
        """The blueprint's mods, their definitions applied: a block the game doesn't have joins the definitions;
        one a mod redefines is this model's only (_OVERLAY, while its grids are built)."""
        from .. import blockdefs
        keys = {b["key"] for g in raw["grids"] for b in g["blocks"]}
        mods = blockdefs.blueprint_mods(raw.get("path"), keys)
        if not mods:
            return []
        from .. import mods as mods_mod
        d, g = defs(), blockdefs.game()
        for m in mods:
            # the mod as the game loads it (SEOffline: mass, ports, dummies, stats), over the definitions read from its
            # files; its blocks' library entries for this model only
            full, entries = mods_mod.library(m)
            for k, v in full.items():
                if k in keys:
                    _OVERLAY[k] = dict(v)
            for k, e in entries.items():
                if k in keys:
                    entry = dict(catalogue.DEFAULT)
                    entry.update(lib().get(k, {}))
                    entry.update(e)
                    _LIB_OVERLAY[k] = entry
            md = blockdefs.mod(m)
            blockdefs.apply(d, {k: v for k, v in md.items() if k not in g and (k not in d or d[k].get("partial"))})
            for k, v in md.items():
                if k in g and k in keys:
                    over = {k: dict(_OVERLAY.get(k) or d[k])}
                    blockdefs.apply(over, {k: v})
                    _OVERLAY[k] = over[k]
                elif k in keys and k in _OVERLAY:
                    over = {k: _OVERLAY[k]}
                    blockdefs.apply(over, {k: v})            # the file's airtightness over the dump's
        return mods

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
