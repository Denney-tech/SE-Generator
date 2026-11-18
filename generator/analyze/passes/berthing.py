"""The berthing pass: a design's complement, the crew and the passengers it houses, and how it houses them (the owner,
2026-11-17: "Ships may [be] tourist ships and need luxury rooms and services for passenger guests, others might be
cheap/long-distance transport ships with bare essentials or even just cryopods for passengers. Most may have no
passengers at all. Some blueprints may only need crew complement, or even just a single cockpit").

The tiers (the owner's defaults, 2026-11-17; each a knob of ratios for generation, `TIERS`; the crew's berths by
rank and scheme, `crew_plan`):
  crew        cockpit only   one pilot, no berths (a fighter, a drone, small craft)
              cryo           a cryo pod each, nothing else
              standard       a bed and a cryo pod each, a toilet and shower per 4, a galley per 8, one medbay (the III)
              cabins         standard, each in a private cabin (a room with one bed), a bathroom per 2
  passengers  none           most ships
              cryo transport a cryo pod each, a toilet per 10
              basic transport a bunk and a seat each, a washroom per 6, a food dispenser per 10
              luxury         a private cabin each with its own bathroom, a lounge (couches, entertainment) per 6, a
                             galley with kitchen and dispensers, a medbay

What it reads (the design and what its joints carry, never docked craft):
  the crew      the work stations (roles.crew_range), held within the crew range the berths give
  berths        each crew member takes a bed (where there are beds) and a cryo pod (where there are pods); the
                rest are passengers' berths
  seats         passenger seats (roles.crew_range's "passengers"), but not those in a crew room (a galley, a lounge,
                the bridge: "a mess hall full of seats is the crew's", the plan)
  cabins        private rooms (quarters, a suite, an office, a cabin) holding exactly one bed (a block in the room's
                air or set in its wall); en-suite with a toilet or shower in the same room
  services      bathrooms, galley (food processors, kitchens, dispensers), medbay (medical blocks), lounge (couches,
                entertainment)
One hypothesis each for "crew" and "passengers": {count, tier, ...counts}; the owner's correction (kind "complement")
sets either.
"""
import collections

from .. import roles as roles_mod
from . import analysis_pass, hyp

TIERS = {
    # the crew's beds, cryo pods and cabins come from its ranks and schemes (crew_plan) for standard, cabins and hot
    # bunk; here only what scales with the head count
    "crew": {
        "cockpit only": {"beds": 0, "cryo pods": 0},
        "cryo": {"cryo pods": 1.0},
        "standard": {"bathrooms": 1 / 4, "food processors": 1 / 8, "medical rooms": "1"},
        "cabins": {"bathrooms": 1 / 2, "food processors": 1 / 8, "medical rooms": "1"},
        "hot bunk": {"bathrooms": 1 / 4, "food processors": 1 / 8, "medical rooms": "1"},
    },
    "passengers": {
        "none": {},
        "cryo transport": {"cryo pods": 1.0, "bathrooms": 1 / 10},
        "basic transport": {"beds": 1.0, "seats": 1.0, "bathrooms": 1 / 6, "food dispensers": 1 / 10},
        "luxury": {"beds": 1.0, "cabins": 1.0, "en-suite": 1.0, "couches": 1 / 6, "entertainment": 1 / 6,
                   "kitchens": "1", "food dispensers": "1", "medical rooms": "1"},
    },
}
# the per-rank schemes (research/berthing.md; the owner's defaults, 2026-11-17): who's captain and officer, how each
# rank sleeps, and the cryo pods each scheme keeps (a logout point: per scheme, the owner's choice)
CAPTAIN_FROM = 2                   # a captain from a crew of this many
OFFICERS_FROM, OFFICERS_PER = 6, 5     # officers from a crew of 6, one per 5
SHARED_UP_TO, RACKS_OVER = 4, 20   # crew shared up to 4 a room; a crew over 20 in racks
HOT_SLEEPERS = 1.5                 # hot bunk: sleepers a bed
PODS = {"private": 1.0, "shared": 1.0, "racks": 0.25, "hot bunk": 1.0}     # cryo pods a person, by scheme


def crew_plan(n, tier="standard"):
    """The crew's ranks and berthing for n people (tier: standard by crew size, cabins: everyone private, hot bunk):
    {ranks: {captain, officers, crew}, schemes: {rank: scheme}, private, shared, racks, beds, cryo pods, cabins,
    notes}. Up to 4: the captain private, the crew shared; 5 to 20: officers private too, the crew shared (4 a room);
    over 20: the crew in racks (stacked beds, rooms 2 cells tall)."""
    import math
    captain = 1 if n >= CAPTAIN_FROM else 0
    officers = n // OFFICERS_PER if n >= OFFICERS_FROM else 0
    crew = max(0, n - captain - officers)
    if n == 1:
        captain, crew = 0, 1                              # one aboard: their own room
    schemes = {"captain": "private", "officers": "private"}
    schemes["crew"] = ("private" if tier == "cabins" or n == 1 else "hot bunk" if tier == "hot bunk"
                       else "racks" if n > RACKS_OVER else "shared")
    ranks = {"captain": captain, "officers": officers, "crew": crew}
    by = collections.Counter()
    for rank, k in ranks.items():
        by[schemes[rank]] += k
    beds = by["private"] + by["shared"] + by["racks"] + int(math.ceil(by["hot bunk"] / HOT_SLEEPERS))
    pods = sum(int(math.ceil(PODS[sch] * k)) for sch, k in by.items() if k)
    notes = []
    if by["racks"]:
        notes.append("%d crew in racks: beds stacked two high in rooms 2 cells tall (stacking isn't generated yet: "
                     "placed singly)" % by["racks"])
    return {"ranks": ranks, "schemes": schemes, "private": by["private"], "shared": by["shared"], "racks": by["racks"],
            "hot bunk": by["hot bunk"], "beds": beds, "cryo pods": pods, "cabins": by["private"], "notes": notes}


# the cabin each rank gets when its scheme is private (the owner, 2026-11-17: "the captain's cabin has an office or
# day room; an officer's has its own bathroom and a desk; a crew cabin is a bed and a locker"); luxury passengers a
# guest cabin (its own bathroom). The zone's kit is furnish.ZONE_KITS'; what each adds to the targets, CABIN_ADDS
CABIN_ZONE = {"captain": "captain cabin", "officers": "officer cabin", "crew": "cabin", "passengers": "guest cabin"}
CABIN_ADDS = {"captain cabin": {"desks": 1, "bathrooms": 1}, "officer cabin": {"desks": 1, "bathrooms": 1},
              "cabin": {"lockers": 1}, "guest cabin": {}}           # (a guest's bathroom: the luxury tier's en-suite)


def cabin_zones(n, tier="standard", existing=0):
    """The cabins the crew's private ranks take (crew_plan), as zones, captain first: the design's own cabins
    (existing) serve the captain, then the officers, then the crew."""
    plan = crew_plan(n, tier)
    out = []
    for rank in ("captain", "officers", "crew"):
        if plan["schemes"][rank] == "private":
            out += [CABIN_ZONE[rank]] * plan["ranks"][rank]
    return out[existing:]


CREW_ROOMS = {"galley", "lounge", "bridge", "office", "mess"}
CABIN_ROOMS = {"quarters", "suite", "office", "cabin", "bedroom"}
CABIN_SEATS = 4                    # passenger seats in one room that make a passenger cabin
SHARED_MAX = 4                     # beds in a room up to this many: a shared room; more: a berthing compartment (racks)
AI_TYPES = {"BasicMissionBlock", "FlightMovementBlock", "DefensiveCombatBlock", "OffensiveCombatBlock",
            "PathRecorderBlock"}
CREW_SHARE = 2                     # berths up to this many per work station (and one more) are the crew's     # a private room (the hall's one bed isn't a cabin)


def cabins_of_design(design):
    """The private cabins a design has (rooms labelled private holding one bed), from its plan: the generator's count
    of what's there before it adds more."""
    import numpy as np
    from ...stages.adjust import _pose
    from ...stages.skin import cells_of
    # the plan lists areas within rooms too (an office corner of the hall): a whole room, its label its largest area's
    by_room = collections.defaultdict(list)
    for r in (design.get("plan") or {}).get("rooms") or []:
        by_room[r.get("room")].append(r)
    rooms = []
    for k_, parts in by_room.items():
        main_ = max(parts, key=lambda x: len(x.get("cells") or ()))
        if main_.get("label") in CABIN_ROOMS:
            rooms.append({"label": main_["label"], "cells": [c for x in parts for c in x.get("cells") or ()]})
    main = next((g for g in design["grids"] if g["role"] == "main"), design["grids"][0])
    beds = [a for a in design.get("anchors") or () if a["key"].startswith("CryoChamber/") and "Bed" in a["key"]
            and a["grid"] == main["index"]]
    # the plan's cells are as the viewer draws them: metres in the first grid's frame; to the main grid's cells
    poses = {g["index"]: _pose(g["xml"]) for g in design["grids"]}
    Rf, pf, _ = poses[min(poses)]
    R0, p0, s0 = poses[main["index"]]

    def cell(w):
        world = Rf @ np.array(w, float) + pf
        return tuple(int(v) for v in np.rint(R0.T @ (world - p0) / s0))
    n = 0
    for r in rooms:
        cs = {cell(c) for c in r.get("cells") or ()}
        near = cs | {(c[0] + d[0], c[1] + d[1], c[2] + d[2]) for c in cs
                     for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))}
        k = sum(1 for a in beds if any(tuple(int(v) for v in c) in near for c in cells_of(a)))
        n += k == 1
    return n


def _room_of_block(b, room_of):
    """The room a block serves: one of its cells in a room's air, else a room beside it (an inset bed in the wall)."""
    for c in b.cells():
        if c in room_of:
            return room_of[c]
    for c in b.cells():
        for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            if n in room_of:
                return room_of[n]
    return None


def measure(model, airres, layout):
    """The complement's counts: crew range, beds and pods, seats, cabins, services."""
    from ..modules import subtree
    cr = roles_mod.crew_range(model)
    room_of = (airres or {}).get("room_of") or {}
    labels = {r["room"]: r.get("label") for r in (layout or {}).get("rooms") or []}
    beds_in, baths_in = collections.Counter(), collections.Counter()
    services = collections.Counter()
    crew_seats = 0
    seats_in = collections.Counter()                       # passenger-type seats, by room
    screens = roles_mod.screened()
    for g in subtree(model.main):
        for b in g.blocks:
            fam = b.lib.get("family")
            room = _room_of_block(b, room_of) if g is model.main else None
            if b.type == "CryoChamber" and "Bed" in b.subtype:
                beds_in[room] += 1
            if fam == "bathrooms":
                baths_in[room] += 1
                services["bathrooms"] += 1
            elif fam in ("kitchen", "food processors", "food dispensers", "medical", "couches", "entertainment"):
                services[fam] += 1
            if b.type == "Cockpit" and fam not in ("bathrooms", "desks"):
                st = (b.d or {}).get("stats", {})
                helm = bool(b.d) and st.get("EnableShipControl", True) is not False
                seated = st.get("CharacterAnimation") not in roles_mod.STANDING
                if not (helm or (seated and b.subtype in screens)):
                    if labels.get(room) in CREW_ROOMS:
                        crew_seats += 1                   # a passenger-type seat in a crew room: the crew's
                    else:
                        seats_in[room] += 1
    cabins = [r for r, n in beds_in.items() if r is not None and n == 1 and labels.get(r) in CABIN_ROOMS]
    # how the beds are arranged, room by room (research/berthing.md: rank decides privacy, size the scheme): a room
    # of one bed is private, 2 to 4 shared, more a berthing compartment (racks)
    rooms_by = collections.Counter()
    for r, n in beds_in.items():
        if r is None:
            continue
        rooms_by[("private" if labels.get(r) in CABIN_ROOMS else "open") if n == 1      # (open: a lone bed in a
                 else "shared" if n <= SHARED_MAX else "racks"] += n                     # common room: the III's hall)
    remote = ai = 0
    for g in subtree(model.main):
        for b in g.blocks:
            remote += b.type == "RemoteControl"
            ai += b.type in AI_TYPES
    ensuite = [r for r in cabins if baths_in.get(r)]
    return {"crew_range": cr, "beds": cr["beds"], "cryo": cr["cryo"], "stations": cr["stations"],
            # seats alone don't make passengers (the plan): only a cabin of them (CABIN_SEATS or more in a room that
            # isn't a crew room); the rest are crew posts (a gunner's seat, a jump seat)
            "helms": cr["helms"], "seats": sum(n for r, n in seats_in.items() if r is not None and n >= CABIN_SEATS),
            "cabins": len(cabins),
            "en-suite": len(ensuite), "bathrooms": services["bathrooms"], "kitchens": services["kitchen"],
            "food processors": services["food processors"], "food dispensers": services["food dispensers"],
            "beds by room": dict(rooms_by), "remote": remote, "ai": ai,
            "medical rooms": services["medical"], "couches": services["couches"],
            "entertainment": services["entertainment"]}


def read(m):
    """(crew {count, tier, why}, passengers {count, tier, why}) from measure()'s counts."""
    cr = m["crew_range"]
    beds, cryo = m["beds"], m["cryo"]
    # people the berths sleep: a bed and a pod each where there are both (the III: 2 and 2, a crew of 2), else one each;
    # the crew's unless they far outnumber the work stations (a colony ship's cryo pods: its colonists)
    people = max(beds, cryo) if beds and cryo else beds + cryo
    st = max(m["stations"], 1 if m["helms"] else 0)
    if not people:
        crew = st if st else 0
    elif people <= CREW_SHARE * st + 1 or not st:
        crew = people
    else:
        crew = st
    if not beds and not cryo:
        ct = "cockpit only" if m["helms"] else "none"
        cwhy = "no beds or cryo pods" + (": a seat that flies it" if m["helms"] else "")
    elif not beds:
        ct, cwhy = "cryo", "cryo pods only"
    elif m["cabins"] >= max(1, min(crew, beds)) and m["cabins"] >= crew:
        ct, cwhy = "cabins", "%d private cabin%s (a room with one bed)" % (m["cabins"], "" if m["cabins"] == 1 else "s")
    else:
        ct, cwhy = "standard", "%d bed%s and %d cryo pod%s" % (beds, "" if beds == 1 else "s", cryo, "" if cryo == 1 else "s")
    spare_beds = max(0, beds - (min(beds, crew) if beds else 0))
    spare_cryo = max(0, cryo - (min(cryo, crew) if cryo else 0))
    seats = m["seats"]
    pax = max(spare_beds + spare_cryo, seats if not (spare_beds or spare_cryo) else 0)
    lounge = m["couches"] + m["entertainment"]
    if not pax:
        pt, pwhy = "none", "no berths beyond the crew's and no passenger seats"
    elif spare_beds and m["cabins"] > (crew if ct == "cabins" else 0) and lounge:
        pt, pwhy = "luxury", "%d spare bed%s in private cabins, a lounge (%d couches and entertainment)" % (
            spare_beds, "" if spare_beds == 1 else "s", lounge)
    elif spare_beds:
        pt, pwhy = "basic transport", "%d bunk%s beyond the crew's" % (spare_beds, "" if spare_beds == 1 else "s")
    elif spare_cryo:
        pt, pwhy = "cryo transport", "%d cryo pod%s beyond the crew's" % (spare_cryo, "" if spare_cryo == 1 else "s")
    else:
        pt, pwhy = "basic transport", "%d passenger seat%s, no berths (short trips)" % (seats, "" if seats == 1 else "s")
    return ({"count": crew, "tier": ct, "why": cwhy + "; %d work station%s" % (
                m["stations"], "" if m["stations"] == 1 else "s")},
            {"count": pax, "tier": pt, "why": pwhy})


def crewing(m, interior):
    """Whether berthing applies at all (the owner, 2026-11-17: "many grids may have no place for a character to sit or
    operate the grid locally (perhaps remotely instead, or it could be AI-controlled/automated like a drone). So the
    analysis needs to understand when traditional berthing rules apply, and when it doesn't"):
      live-aboard   walk-in space with berths: the berthing rules apply
      day crew      walk-in space, no berths: people work aboard and sleep elsewhere (a shuttle, a docked module)
      cockpit       a seat that flies it, no walk-in space: a pilot, no berthing (a fighter, a scout)
      uncrewed      no seat that flies it and no walk-in space: remote-controlled, AI-automated or neither (a drone,
                    a trailer, a module)
    interior: the interior pass's reading (walk-in, cockpit, exterior, none), else from the walk. {kind, remote, ai,
    why}."""
    berths = m["beds"] + m["cryo"]
    walk_in = interior == "walk-in"
    flags = [w for w, n in (("remote control", m["remote"]), ("AI automation", m["ai"])) if n]
    if walk_in and berths:
        kind, why = "live-aboard", "walk-in space and %d berth%s" % (berths, "" if berths == 1 else "s")
    elif walk_in:
        kind, why = "day crew", "walk-in space but no berths: the crew sleeps elsewhere"
    elif m["helms"]:
        kind, why = "cockpit", "a seat that flies it, no walk-in space: a pilot, no berthing"
    else:
        kind, why = "uncrewed", "no seat that flies it and no walk-in space"
    if flags:
        why += " (%s aboard)" % " and ".join(flags)
    return {"kind": kind, "remote": bool(m["remote"]), "ai": bool(m["ai"]), "why": why}


@analysis_pass("berthing", reads=("air", "layout", "room kind", "interior"), produces=("complement",))
def berthing(ctx):
    a, lay = ctx.fact("air"), ctx.fact("layout")
    if not a:
        return []
    m = measure(ctx.model, a, lay)
    inter = ctx.best("interior", "design")              # (the interior pass: walk-in, cockpit, exterior, none)
    cw = crewing(m, inter)
    crew, pax = read(m)
    if cw["kind"] != "live-aboard":                       # no berthing rules here: the crew is who works it
        crew = dict(crew, tier={"cockpit": "cockpit only", "day crew": "none (day crew)"}.get(cw["kind"], "none"),
                    why=cw["why"])
    counts = {k: v for k, v in m.items() if k != "crew_range"}
    return [hyp("complement", "crewing", cw, 0.7, [cw["why"]]),
            hyp("complement", "crew", dict(crew, counts=counts), 0.7, [crew["why"]]),
            hyp("complement", "passengers", dict(pax, counts=counts), 0.6, [pax["why"]])]
