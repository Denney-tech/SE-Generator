"""The room kinds pass: what each air room is, as a scored judgement (layout.rooms' label rules, restated).

layout.rooms labels a room by the first rule it passes, in this order (layout.py's docstring has each in full):
  hangar     a big room with a craft door to space (or into a hangar that has one), or one a docked craft stands in
             with a craft door; the door a working one, not blast-door blocks in a wall
  exterior   leaky, with enough of its cells beside open space: a zone its blocks vote for, a docking bay, else an
             exterior deck
  airlock    a door out and a door in, small, no zone of its own, no helm seat, and a vent that works the room (set
             to depressurise, or automated in some way)
  manual airlock   the same pass-through at the typical size with no vent working it: the second choice
  hall       three doors or more, and mostly walkway
  own        its top vote, else a passage
A rule that fails by a hair hides what's behind it, and nothing says the call was close. Here every rule is scored
(0.5 at its threshold, towards 0 and 1 either side); the label is still the first rule that passes, exactly as
before, so the two agree by construction. What's new is beside it:
  confidence     how clear the call was: the smallest margin among the rule that won and the rules before it that
                 failed (a room 34 % beside open space, where 35 % makes it exterior, is a hall with confidence ~0.5)
  alternatives   what else it could be: every other rule's label with its score
  evidence       the numbers the rules read
A room with no votes at all is a passage with a middling confidence (0.75): nothing contests it, nothing backs it.
A prior (the overview's) or a correction decides the close ones in the refinement; the scores' widths are weights
(`rooms.*`) for tuning.
"""
import collections

from .. import layout as L
from ..model import DIRS, NEIGH
from . import analysis_pass, hyp


def _soft(x, t, width):
    """0.5 at the threshold t, 1 a width above it, 0 a width below."""
    return min(1.0, max(0.0, 0.5 + 0.5 * (x - t) / width)) if width else (1.0 if x >= t else 0.0)


def _measures(ctx, i, r, degree, transit, craft, onto, access):
    """What the rules read about room i (cells r)."""
    g, a = ctx.model.main, ctx.fact("air")
    walk = set((ctx.fact("walk") or {}).get("_cells") or ())
    voters = L._voters(g, r)
    votes, inside = collections.Counter(), collections.Counter()
    for _, z, w in voters:
        votes[z] += w
        if w == 2:
            inside[z] += w
    doors = L._wall_blocks(g, r)
    op = a["env"]["open"]
    near = sum(1 for c in r if any((c[0] + d[0], c[1] + d[1], c[2] + d[2]) in op for d in NEIGH))
    held = sum(1 for c in r if c in craft)
    docks = 0
    if held:
        for c in r:
            if any(craft.get((c[0] + dx, c[1] + dy, c[2] + dz)) for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)):
                docks += 1
    ranked = [kv for kv in votes.most_common() if kv[0] != "hangar"][:2]     # (layout.rooms: the hangar rule decides)
    own, nxt = L.own_vote(voters, votes, len(r) * g.size ** 3, L.shaft_kind(g, r, voters)
                          or ("lift shaft" if i in a.get("lift_shafts", ()) else None))   # layout.rooms' own
    vents, working, vent_why = L.room_vents(g, r, onto)
    return {"vents": len(vents), "vent_works": len(working), "vent_why": vent_why,
            "cells": len(r), "m3": len(r) * g.size ** 3, "sealed": bool(a["sealed"][i]), "votes": votes, "inside": inside,
            "top": ranked[0][1] if ranked else 0, "second": ranked[1][1] if len(ranked) > 1 else 0,
            "own": own, "next": nxt,
            "top_in": inside.most_common(1)[0] if inside else (None, 0),
            "hangar_door": access[i]["hangar_door"], "craft_door": access[i]["any"], "craft_out": access[i]["out"], "hangar_out": access[i]["hangar_out"],
            "craft_inner": access[i]["inner"], "clear": access[i]["clear"], "tall": access[i]["tall_columns"],
            "held": held, "docks": docks,
            "helm": any(z == "bridge" and w == 2 and b.type == "Cockpit" for b, z, w in voters),
            "open_share": near / max(len(r), 1), "open_near": near, "walk_share": sum(1 for c in r if c in walk) / max(len(r), 1),
            "doors": degree[i], "transit": i in transit}


def judge(m, w=lambda name, default: default):
    """(label, confidence, alternatives [(label, score)], evidence [text], the rule that won) from a room's measures.
    The pass/fail of each rule is layout.rooms' own, to the comparison; the scores say how near each was."""
    big_s = _soft(m["m3"], L.SPLIT_M3, w("rooms.big.width", L.SPLIT_M3 / 2))
    big = m["m3"] > L.SPLIT_M3
    rules = []                                             # (rule, passes, score, its label)
    small_bay = m["transit"] and m["m3"] > L.AIRLOCK_M3 and m["hangar_out"] and m["clear"]  # past an airlock's size
    way_in = (m["hangar_out"] or m["craft_inner"]) and m["clear"]                          # (and headroom for craft)
    rules.append(("hangar", (big and way_in) or (m["held"] > 0 and m["craft_door"]) or small_bay,
                  max(min(big_s, 1.0 if m["hangar_out"] else w("rooms.hangar.inner", 0.8)) if way_in else 0.0,
                      1.0 if (m["held"] and m["craft_door"]) else 0.0,
                      (w("rooms.hangar.small", 0.6) + (w("rooms.hangar.vent", 0.15) if m["vent_works"] else 0)
                       + (0.1 if m["hangar_door"] else 0)) if small_bay else 0.0), "hangar"))
    ext = (not m["sealed"]) and m["open_near"] >= L.EXTERIOR_SHARE * m["cells"]
    ext_lab = (m["top_in"][0] if m["top_in"][1] >= 4 else
               "docking bay" if (m["held"] and m["docks"] == m["cells"]) else "exterior deck")
    rules.append(("exterior", ext, 0.0 if m["sealed"] else
                  _soft(m["open_share"], L.EXTERIOR_SHARE, w("rooms.exterior.width", 0.2)), ext_lab))
    most = L.AIRLOCK_M3 * L.AIRLOCK_MOST
    lock = m["transit"] and m["m3"] <= most and m["top"] < L.STRONG and not m["helm"] and m["vent_works"] > 0
    # its size weighs: sure at half the typical air, 0.5 at the most it may have, fading between
    size_s = _soft(most - m["m3"], 0, w("rooms.airlock.size", most - L.AIRLOCK_M3 / 2))
    # no vent working the room: not an airlock, but how near it came is kept (an entry that only lacks one)
    rules.append(("airlock", lock, 0.0 if (not m["transit"] or m["helm"]) else
                  w("rooms.airlock.novent", 0.3) * min(size_s, _soft(L.STRONG - 0.5 - m["top"], 0, w("rooms.airlock.votes", 3.0)))
                  if not m["vent_works"] else
                  min(size_s, _soft(L.STRONG - 0.5 - m["top"], 0, w("rooms.airlock.votes", 3.0))), "airlock"))
    # the second choice: the same pass-through at the typical size with no vent working it, weighed against its votes
    typical = _soft(L.AIRLOCK_M3 - m["m3"], 0, w("rooms.airlock.size", L.AIRLOCK_M3 / 2))
    weak = _soft(L.STRONG - 0.5 - m["top"], 0, w("rooms.airlock.votes", 3.0))
    manual = m["transit"] and m["m3"] <= L.AIRLOCK_M3 and m["top"] < L.STRONG and not m["helm"]
    rules.append(("manual airlock", manual, 0.0 if (not m["transit"] or m["helm"]) else
                  0.5 + (min(typical, weak) - 0.5) * w("rooms.airlock.manual", 0.6), "manual airlock"))
    dens = m["top_in"][1] / max(m["cells"], 1)
    hall = m["doors"] >= 3 and (m["walk_share"] >= L.WALKWAY or dens < L.HALL_DENSITY)
    rules.append(("hall", hall, min(_soft(m["doors"], 2.5, w("rooms.hall.doors", 1.5)),
                                    max(_soft(m["walk_share"], L.WALKWAY, w("rooms.hall.walk", 0.3)),
                                        _soft(L.HALL_DENSITY - dens, 0, w("rooms.hall.density", 0.15)))), "hall"))
    lead = (m["top"] - m["second"]) / m["top"] if m["top"] else 0.0
    # a room nothing votes for is a passage by default: not a close call, only an unexplained one
    rules.append(("own", True, 0.5 + 0.5 * lead if m["top"] else 0.5 + 0.5 * w("rooms.passage.default", 0.5), m["own"]))
    k = next(n for n, x in enumerate(rules) if x[1])
    rule, _, score, label = rules[k]
    # how clear: the winner past its threshold, and every rule before it short of its own
    margins = [abs(score - 0.5) * 2] + [abs(s - 0.5) * 2 for _, _, s, _ in rules[:k]]
    conf = 0.5 + 0.5 * min(margins)
    alts = collections.OrderedDict()
    for n, (_, _, s, lab) in enumerate(rules):
        if n != k and lab != label and s > 0.05:
            alts[lab] = max(alts.get(lab, 0), round(s, 3))
    if rule == "manual airlock" and m["own"] != "passage":     # what its blocks vote for is the other reading
        alts[m["own"]] = max(alts.get(m["own"], 0), round(1.0 - score, 3))
    if m["transit"] and m["vent_works"] and m["m3"] > most and label != "hangar":
        # everything an airlock has, in a room too big to be one: it may be a pressurised hangar
        alts["hangar"] = max(alts.get("hangar", 0), round(w("rooms.pressurised_hangar", 0.3), 3))
    if rule == "own" and m["next"] and m["next"] != label:
        alts[m["next"]] = max(alts.get(m["next"], 0), round(0.5 - 0.5 * lead, 3))
    ev = ["%d cells (%.0f m3), %d door%s%s, %s" % (m["cells"], m["m3"], m["doors"], "" if m["doors"] == 1 else "s",
                                                  ", a door out and a door in" if m["transit"] else "",
                                                  "sealed" if m["sealed"] else "leaky, %.0f %% beside open space" % (100 * m["open_share"])),
          "votes: %s; %.0f %% walked" % (", ".join("%s %d" % kv for kv in m["votes"].most_common(3)) or "none",
                                         100 * m["walk_share"]),
          "rule: " + rule]
    if m["held"]:
        ev.append("a docked craft stands in %d of its cells" % m["held"])
    if m["craft_door"] and not m["clear"]:
        ev.append("little headroom for craft: %d columns %.1f m clear or taller" % (m["tall"], L.CLEAR_M))
    if m["craft_door"]:
        ev.append("craft door%s: %s" % ("" if m["hangar_door"] else " (no hangar door proper)",
                                        "a hangar door to space or a leaky room" if m["hangar_out"] else
                                        "to space or a leaky room (a Gate: not a hangar's without a craft inside)"
                                        if m["craft_out"] else
                                        "into a hangar that opens out (an interior hangar)" if m["craft_inner"] else
                                        "between rooms only, none out"))
    if m["transit"]:
        if m["vent_works"] and m["m3"] > most:
            ev.append("too big for an airlock (%.0f m3, at most %.0f): with a working vent it may be a pressurised hangar"
                      % (m["m3"], most))
        ev.append("vent: " + ("; ".join(m["vent_why"]) if m["vent_works"] else
                              "%d, none set to depressurise or worked by automation" % m["vents"] if m["vents"] else "none"))
    # an alternative is never surer than the winner leaves room for (a later rule's own score isn't on that scale)
    alts = {k: round(min(v, 1.0 - conf), 3) for k, v in alts.items()}
    return label, conf, sorted(alts.items(), key=lambda kv: -kv[1]), ev, rule


@analysis_pass("room kinds", reads=("air", "networks", "walk", "prior"), produces=("room kind",))
def room_kinds(ctx):
    a, net = ctx.fact("air"), ctx.fact("networks")
    if not a or not net:
        return []
    degree = collections.Counter()
    for d in a["doors"]:
        for s in d["sides"]:
            if s != "space":
                degree[s] += 1
    transit = {x["room"] for x in net["automation"]["airlocks"]}
    craft = L._craft_cells(ctx.model)
    from ..networks import targets
    onto = targets(ctx.model)[1]
    fr = ctx.fact("frame")
    access = L.craft_access(ctx.model.main, a, DIRS[fr["up"]] if fr else (0, 1, 0))
    out = []
    for i, r in enumerate(a["rooms"]):
        label, conf, alts, ev, _ = judge(_measures(ctx, i, r, degree, transit, craft, onto, access), ctx.weight)
        out.append(hyp("room kind", i, label, conf, ev, alts))
    return out
