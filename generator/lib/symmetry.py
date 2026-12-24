"""The game's symmetry mode: the block a player gets on the far side of a mirror plane, as the game itself answers
(SEOffline dump-block-facts runs its MirrorGizmoSpace for every symmetry kind and pose; blockdefs.py keeps the answers)."""


def mirror_orientation(key, fwd, up, plane="X"):
    """(key, fwd, up, the block's symmetry kind) of the block symmetry mode places across a mirror plane normal to
    `plane`: some blocks are swapped for their mirrored twin."""
    from generator import blockdefs
    from generator.analyze.model import defs
    d = defs().get(key) or {}
    kind, poses = d.get("mirror"), blockdefs.mirrors()
    f, u = poses[kind][plane]["%s,%s" % (fwd, up)].split(",") if kind in poses else (fwd, up)
    twin = d.get("mirror_block")
    return key.split("/")[0] + "/" + twin if twin else key, f, u, kind
