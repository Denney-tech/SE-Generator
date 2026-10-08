"""The overview pass: a cheap, rough reading of the whole design, from counts and gross geometry only. What it says
is a prior for the focused passes, not a finding: "nothing a craft could pass through, so a hangar is unlikely".

  class        the design's class and sub-class, from the roles stage (how sure: the sub-class's own score)
  count        docked craft (separate grids no joint of the design carries: its complement as saved), craft doors (a
               hangar door, or a door a craft passes), landing connectors (facing up with open sky over them),
               connectors (the main grid's and the ones its joints carry), connectors on joints, clamps (landing gear
               and magnetic plates on joints)
  prior        how likely the design has a hangar, a landing pad, a docking area at all, and is a carrier (0..1).
               Connectors only on joints make docking a maybe: a docking arm (the OFSV III's two, with a magnetic
               plate each: it could hold two small craft though none is docked), or an apparatus' own (the AD-09's
               drill string). The overview can't tell which; the connectors pass does

The prior values are starting points, set by reasoning rather than fitted: tuning (corrections, calibrate.py) owns
them through the weights `overview.*`.
"""
from ..layout import HEADROOM, _craft_cells, _craft_door
from ..model import DIRS
from . import analysis_pass, hyp


def _counts(ctx):
    m, g, fr = ctx.model, ctx.model.main, ctx.fact("frame")
    up = DIRS[fr["up"]] if fr else (0, 1, 0)
    occ = g.occ

    def sky(b):
        return all(not any((c[0] + up[0] * k, c[1] + up[1] * k, c[2] + up[2] * k) in occ and
                           occ[(c[0] + up[0] * k, c[1] + up[1] * k, c[2] + up[2] * k)] is not b
                           for k in range(1, HEADROOM + 1)) for c in b.cells())
    from ..modules import subtree
    conns = [b for b in g.blocks if b.type == "ShipConnector"]
    carried = [b for sg in subtree(g) if sg is not g for b in sg.blocks]          # what the design's joints carry
    craft = {i for ids in _craft_cells(m).values() for i in ids}
    on_joints = sum(1 for b in carried if b.type == "ShipConnector")
    return {"docked craft": len(craft),
            "craft doors": sum(1 for b in g.blocks if _craft_door(b)),
            "landing connectors": sum(1 for b in conns if b.vec("Forward") == tuple(up) and sky(b)),
            "connectors": len(conns) + on_joints,
            "connectors on joints": on_joints,
            "clamps on joints": sum(1 for b in carried if b.type in ("LandingGear", "MagneticPlate"))}


@analysis_pass("overview", reads=("frame", "roles"), produces=("class", "sub-class", "count", "prior"))
def overview(ctx):
    out = []
    r = ctx.fact("roles")
    if r:
        sig = r.get("class_signals") or {}
        out.append(hyp("class", "design", r["class"], ctx.weight("overview.class", 0.8),
                       ["%s grid, %s t, thrust %s N, %d wheels" % ("static" if sig.get("static") else "dynamic",
                                                                     sig.get("mass_t"), sig.get("thrust_n"), sig.get("wheels", 0))]))
        sc = r.get("sub_class") or {}
        if sc.get("name"):
            out.append(hyp("sub-class", "design", sc["name"], sc.get("score", 0.5),
                           ["size fit %s, role fit %s" % (sc.get("size_fit"), sc.get("role_fit"))]))
    n = _counts(ctx)
    for what, v in n.items():
        out.append(hyp("count", what, v, 0.9))
    doors, craft, land, conns = n["craft doors"], n["docked craft"], n["landing connectors"], n["connectors"]
    w = ctx.weight
    # a hangar needs a way in for a craft; a craft docked as well makes one likelier still
    p = w("overview.hangar.none", 0.1) if not doors else w("overview.hangar.door", 0.6) + (
        w("overview.hangar.craft", 0.2) if craft else 0)
    out.append(hyp("prior", "hangar", p, 1.0, ["%d craft door%s, %d docked craft" % (doors, "" if doors == 1 else "s", craft)]))
    p = w("overview.pad.none", 0.1) if not land else min(1.0, w("overview.pad.one", 0.6) + w("overview.pad.more", 0.1) * (land - 1))
    out.append(hyp("prior", "landing pad", p, 1.0, ["%d connector%s facing up under open sky" % (land, "" if land == 1 else "s")]))
    joints, clamps = n["connectors on joints"], n["clamps on joints"]
    why = ["%d connector%s (%d on joints), %d docked craft" % (conns, "" if conns == 1 else "s", joints, craft)]
    if craft:
        p = w("overview.docking.some", 0.5) + w("overview.docking.craft", 0.4)
    elif conns > joints:
        p = w("overview.docking.some", 0.5)
    elif joints:                                           # only on joints: a docking arm, or an apparatus' own
        p = w("overview.docking.joints", 0.4) + (w("overview.docking.clamps", 0.1) if clamps else 0)
        why.append("connectors only on joints: docking arms%s, or an apparatus' own (the connectors pass decides)"
                   % (" (with %d clamp%s beside them)" % (clamps, "" if clamps == 1 else "s") if clamps else ""))
    else:
        p = w("overview.docking.none", 0.05)
    out.append(hyp("prior", "docking", p, 1.0, why))
    # a carrier keeps craft: a complement docked as saved, and a way in for them
    p = min(1.0, w("overview.carrier.none", 0.05) + w("overview.carrier.craft", 0.25) * craft
            + (w("overview.carrier.door", 0.2) if doors else 0))
    out.append(hyp("prior", "carrier", p, 1.0, ["%d docked craft, %d craft door%s" % (craft, doors, "" if doors == 1 else "s")]))
    return out
