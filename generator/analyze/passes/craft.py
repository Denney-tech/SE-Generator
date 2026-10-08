"""The bridges, craft spaces and connectors passes: layout.py's calls about command stations and docking, restated
as hypotheses. As with the room kinds, the value is the old chain's own (they agree by construction); what's new is
how sure each is, what else it could be, and the evidence.

  bridge       one a bridge zone, subject its lowest cell: "bridge" (the main one) or "auxiliary controls". The
               main bridge scores most (a helm seat facing the bow 2, facing aside 1, another command block 1); the
               confidence is its lead over the runner-up. A single bridge is sure.
  craft space  one a space in the open, subject its lowest cell: landing pad, open hangar, docking bay. A sheltered
               space is an open hangar when roofed and big, else a docking bay: the confidence is how far it stands
               from both of those lines (OPEN_ABOVE, MIN_BAY).
  connector    one a connector, subject [grid, cell]: craft, docking, link, apparatus, port, unexplained. A connector
               on a joint with nothing to tell it apart is a `port` in the old chain; here that's the open question
               the overview left: a docking arm (a clamp beside it, open space ahead) or an apparatus' own (a tool
               rig's, or one that mates with the design's own blocks). Both are scored and both are kept.
  capacity     subject "docking": how many craft the design could hold at its connectors (pairs counted once: a craft
               docks at one), beside what's docked now. The OFSV III: none docked, two it could hold.
The confidences here are starting points set by reasoning (the weights `craft.*`), not fitted.
"""
import numpy as np

from .. import layout as L
from . import analysis_pass, hyp

CLAMP_REACH = 4                    # cells: a landing gear or magnetic plate this near a joint's connector is its clamp


@analysis_pass("bridges", reads=("layout",), produces=("bridge",))
def bridges(ctx):
    rows = (ctx.fact("layout") or {}).get("_bridge") or []
    ranked = sorted(rows, key=lambda r: (-r["score"], -r["cells"]))
    out = []
    for n, r in enumerate(ranked):
        ev = ["%d helm seat%s (%d facing the bow), %d other command block%s: score %d" % (
            r["helms"], "" if r["helms"] == 1 else "s", r["ahead"], r["command"], "" if r["command"] == 1 else "s", r["score"])]
        if len(ranked) == 1:
            out.append(hyp("bridge", r["cell"], r["label"], ctx.weight("craft.bridge.only", 0.95), ev + ["the only bridge"]))
            continue
        top, second = ranked[0]["score"], ranked[1]["score"]
        lead = (top - second) / max(top, 1)
        ev.append("the main bridge leads the next by %d (%d against %d)" % (top - second, top, second))
        other = "auxiliary controls" if r["label"] == "bridge" else "bridge"
        # the main one and its runner-up are as sure as the lead; the rest are further behind
        sure = 0.5 + 0.5 * lead if n < 2 else 0.5 + 0.5 * (top - r["score"]) / max(top, 1)
        out.append(hyp("bridge", r["cell"], r["label"], sure, ev, [(other, 1.0 - sure)]))
    return out


@analysis_pass("craft spaces", reads=("layout", "prior"), produces=("craft space",))
def craft_spaces(ctx):
    out = []
    for z in (ctx.fact("layout") or {}).get("_zones") or []:
        if not z.get("open"):
            continue
        cells, above, lab = len(z.get("_all") or z["cells"]), z.get("open_above", 0.0), z["label"]
        ev = ["%d cells, %.0f %% open above, %d connector%s, %d landing position%s" % (
            cells, 100 * above, z.get("connectors", 0), "" if z.get("connectors") == 1 else "s",
            z.get("positions", 0), "" if z.get("positions") == 1 else "s")]
        if lab == "landing pad":                           # a connector facing up under open sky, on a deck
            sure, alts = ctx.weight("craft.pad", 0.9), []
        elif lab == "open hangar":
            m = min(abs(above - L.OPEN_ABOVE) / L.OPEN_ABOVE, (cells - L.MIN_BAY) / L.MIN_BAY)
            sure, alts = 0.5 + 0.5 * min(1.0, max(0.0, m)), [("docking bay", 0.5 - 0.5 * min(1.0, max(0.0, m)))]
        else:                                              # a docking bay: a clamp's or a port's, or a small or open space
            big = cells >= L.MIN_BAY
            m = abs(above - L.OPEN_ABOVE) / L.OPEN_ABOVE if big else (L.MIN_BAY - cells) / L.MIN_BAY
            sure = 0.5 + 0.5 * min(1.0, max(0.0, m))
            alts = [("open hangar", 1.0 - sure)] if cells > L.MIN_BAY / 2 else []
        if not z["cells"]:
            continue
        out.append(hyp("craft space", [int(v) for v in min(z["cells"])], lab, sure, ev, alts))
    return out


def _clamps(model):
    """The main-grid cells of every landing gear and magnetic plate the design's joints carry or its hull holds."""
    from ..modules import subtree, world
    g = model.main
    R, pos = np.asarray(g.R, float), np.asarray(g.pos, float)
    out = []
    for sg in subtree(g):
        for b in sg.blocks:
            if b.type in ("LandingGear", "MagneticPlate"):
                out.append(tuple(int(v) for v in np.rint(R.T @ (world(b) - pos) / g.size)))
    return out


@analysis_pass("connectors", reads=("layout", "prior", "craft space"), produces=("connector", "capacity"))
def connectors(ctx):
    rows = (ctx.fact("layout") or {}).get("_connectors") or []
    clamps = _clamps(ctx.model)
    w = ctx.weight
    out, could = [], []
    for r in rows:
        near_clamp = any(max(abs(c[i] - r["main_cell"][i]) for i in range(3)) <= CLAMP_REACH for c in clamps)
        p, ev, alts = r["purpose"], [], []
        where = "on a joint (sub-grid %d)" % r["grid"] if r["on_joint"] else "on the main grid"
        if r.get("name"):
            where += ', named "%s"' % r["name"]
        ev.append(where)
        if p == "craft":
            sure = w("craft.connector.craft", 0.95)
            ev.append("a docked craft is at it")
        elif p == "docking":
            sure = w("craft.connector.docking", 0.85)
            ev.append("it's in or opens onto a docking area")
        elif p == "link":
            sure, alts = w("craft.connector.link", 0.8), [("port", 0.2)]
            ev.append("it faces another connector of its own grid")
        elif p == "apparatus":
            sure = w("craft.connector.rig", 0.85) if r["rig"] else w("craft.connector.mates", 0.7)
            ev.append("it's on a tool rig's sub-grids" if r["rig"] else "it mates with the design's own blocks")
            alts = [("port", 1.0 - sure)]
        elif p == "port" and r["on_joint"]:
            # the overview's maybe: a docking arm, or an apparatus' own. A clamp beside it says a craft is held there
            sure = w("craft.connector.arm", 0.6) + (w("craft.connector.clamp", 0.2) if near_clamp else 0)
            ev.append("a docking arm: nothing it could mate with on the design, no tool rig"
                      + (", and a clamp (landing gear or magnetic plate) within %d cells to hold a craft" % CLAMP_REACH
                         if near_clamp else "; no clamp near it"))
            alts = [("apparatus", 1.0 - sure)]
        elif p == "port":
            sure, alts = w("craft.connector.port", 0.7), [("link", 0.15)]
            ev.append("it faces open space with room to approach")
        else:
            sure = 0.3
            ev.append("nothing explains it: blocked ahead, no docking area, no rig")
            alts = [("port", 0.3), ("apparatus", 0.3)]
        out.append(hyp("connector", [r["grid"], r["cell"]], p, sure, ev, alts))
        if p in ("port", "docking", "craft"):
            could.append((tuple(r["main_cell"]), sure, p))
    # craft the design could hold: connectors a craft docks at, neighbours (a craft's pair) counted once
    groups = []
    for c, sure, p in could:
        g_ = next((x for x in groups if any(max(abs(c[i] - y[0][i]) for i in range(3)) <= 2 for y in x)), None)
        (g_.append((c, sure, p)) if g_ is not None else groups.append([(c, sure, p)]))
    docked = sum(1 for x in groups if any(p == "craft" for _, _, p in x))
    if rows:
        sure = min((max(s for _, s, _ in x) for x in groups), default=0.9)
        out.append(hyp("capacity", "docking", len(groups), sure if groups else 0.8,
                       ["%d place%s a craft could dock at (%d connector%s; a pair side by side is one place), %d with a "
                        "craft docked" % (len(groups), "" if len(groups) == 1 else "s", len(could),
                                          "" if len(could) == 1 else "s", docked)]))
    return out
