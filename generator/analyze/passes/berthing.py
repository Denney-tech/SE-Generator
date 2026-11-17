"""The berthing pass: a design's complement, the crew and the passengers it houses, and how it houses them (the owner,
2026-11-17: "Ships may [be] tourist ships and need luxury rooms and services for passenger guests, others might be
cheap/long-distance transport ships with bare essentials or even just cryopods for passengers. Most may have no
passengers at all. Some blueprints may only need crew complement, or even just a single cockpit").

The tiers (the owner's defaults, 2026-11-17; each a knob of ratios for generation, `TIERS`):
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
    "crew": {
        "cockpit only": {"beds": 0, "cryo pods": 0},
        "cryo": {"cryo pods": 1.0},
        "standard": {"beds": 1.0, "cryo pods": 1.0, "bathrooms": 1 / 4, "food processors": 1 / 8, "medical rooms": "1"},
        "cabins": {"beds": 1.0, "cryo pods": 1.0, "cabins": 1.0, "bathrooms": 1 / 2, "food processors": 1 / 8,
                   "medical rooms": "1"},
    },
    "passengers": {
        "none": {},
        "cryo transport": {"cryo pods": 1.0, "bathrooms": 1 / 10},
        "basic transport": {"beds": 1.0, "seats": 1.0, "bathrooms": 1 / 6, "food dispensers": 1 / 10},
        "luxury": {"beds": 1.0, "cabins": 1.0, "en-suite": 1.0, "couches": 1 / 6, "entertainment": 1 / 6,
                   "kitchens": "1", "food dispensers": "1", "medical rooms": "1"},
    },
}
CREW_ROOMS = {"galley", "lounge", "bridge", "office", "mess"}
CABIN_ROOMS = {"quarters", "suite", "office", "cabin", "bedroom"}
CABIN_SEATS = 4                    # passenger seats in one room that make a passenger cabin
CREW_SHARE = 2                     # berths up to this many per work station (and one more) are the crew's     # a private room (the hall's one bed isn't a cabin)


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
    ensuite = [r for r in cabins if baths_in.get(r)]
    return {"crew_range": cr, "beds": cr["beds"], "cryo": cr["cryo"], "stations": cr["stations"],
            # seats alone don't make passengers (the plan): only a cabin of them (CABIN_SEATS or more in a room that
            # isn't a crew room); the rest are crew posts (a gunner's seat, a jump seat)
            "helms": cr["helms"], "seats": sum(n for r, n in seats_in.items() if r is not None and n >= CABIN_SEATS),
            "cabins": len(cabins),
            "en-suite": len(ensuite), "bathrooms": services["bathrooms"], "kitchens": services["kitchen"],
            "food processors": services["food processors"], "food dispensers": services["food dispensers"],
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


@analysis_pass("berthing", reads=("air", "layout", "room kind"), produces=("complement",))
def berthing(ctx):
    a, lay = ctx.fact("air"), ctx.fact("layout")
    if not a:
        return []
    m = measure(ctx.model, a, lay)
    crew, pax = read(m)
    counts = {k: v for k, v in m.items() if k != "crew_range"}
    return [hyp("complement", "crew", dict(crew, counts=counts), 0.7, [crew["why"]]),
            hyp("complement", "passengers", dict(pax, counts=counts), 0.6, [pax["why"]])]
