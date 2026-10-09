"""The interior pass: what the design's circulation says of it, weighed against its sub-class (the owner, 2026-10-09:
circulation "would help define the layout's structure and help identify top level classification of the grid").

  interior   walk-in       people walk about inside it: at least WALK_IN_M2 of walkable floor inside the hull
             cockpit       no walk-in space, but a seat that flies it (a fighter, a scout rover)
             exterior      walkable only outside (an open frame: walkways, platforms)
             none          nowhere to walk and nothing to sit in (a drone, a trailer)
             with how much: the walkable floor inside and out, the decks and sections, the vertical share
What a sub-class expects, read from its crew range in classes.json (no new data): none for a crew of 0, a cockpit
fits a crew of up to COCKPIT_CREW, walk-in for more (a crew that lives aboard needs room to walk). A sub-class whose
expectation the interior doesn't meet is listed for review ("against the interior"), with the class's best
sub-class that fits as the alternative: the same scores as the roles stage (size and role fit), only the ones whose
interior agrees.

It changes no label: the review list shows the disagreement, and a correction (or tuning the weights below) settles
it. Weights: interior.walk_in_m2, interior.cockpit_crew.
"""
from .. import roles as roles_mod
from . import analysis_pass, hyp

WALK_IN_M2 = 12.0                  # walkable floor inside, in m²: two large cells (2.5 m square), forty-eight small ones
COCKPIT_CREW = 2                   # a crew this small can do without walk-in space (a pilot and a gunner)
ALT_SIZE_FIT = 0.25                # an alternative sub-class fits the design's size at least this well (no capital ship for a pod)


def expects(sc, cockpit_crew=COCKPIT_CREW):
    """The interiors a sub-class's crew range fits."""
    lo, hi = sc.get("crew") or (0, 99)
    if hi == 0:
        return {"none", "exterior"}
    if lo <= cockpit_crew and hi <= cockpit_crew:
        return {"cockpit", "walk-in", "exterior"}
    return {"walk-in"} if lo > cockpit_crew else {"cockpit", "walk-in", "exterior"}


@analysis_pass("interior", reads=("roles", "zone", "sub-class"), produces=("interior",))
def interior(ctx):
    pl, ro = getattr(ctx, "plan", None), ctx.fact("roles")
    ci = ((pl or {}).get("circulation") or {}).get("summary")
    if not ci or not ro:
        return []                                          # not walked (too big to walk, or no air): nothing to say
    size = ctx.model.main.size
    area = size * size
    inside = (ci["walkable"] - ci["exterior"]) * area
    outside = ci["exterior"] * area
    helms = (ro.get("crew_range") or {}).get("helms", 0)
    if inside >= ctx.weight("interior.walk_in_m2", WALK_IN_M2):
        value = "walk-in"
    elif helms:
        value = "cockpit"
    elif outside:
        value = "exterior"
    else:
        value = "none"
    decks, sections = len(pl.get("decks") or ()), len(pl.get("sections") or ())
    why = "%.0f m² walkable inside, %.0f m² outside; %d deck%s, %d section%s; %.0f %% of the circulation vertical" % (
        inside, outside, decks, "" if decks == 1 else "s", sections, "" if sections == 1 else "s",
        100 * ci.get("vertical_share", 0))
    out = [hyp("interior", "design", value, 0.9, [why])]
    classes = roles_mod.load_classes()
    cls, sub = ro.get("class"), ctx.best("sub-class", "design")
    if cls not in classes or sub not in classes[cls]["sub_classes"]:
        return out
    crew = ctx.weight("interior.cockpit_crew", COCKPIT_CREW)
    want = expects(classes[cls]["sub_classes"][sub], crew)
    if value in want:
        return out
    fits = [r for r in roles_mod.sub_class_scores(cls, ro["blocks"], ro.get("roles") or {}, classes)
            if value in expects(classes[cls]["sub_classes"][r["name"]], crew)
            and r["size_fit"] >= ctx.weight("interior.alt_size_fit", ALT_SIZE_FIT)]
    alt = fits[0] if fits else None
    out.append(hyp("review", ["sub-class", "design"], "against the interior", 0.5,
                   ["the sub-class %s expects %s (crew %s), but the interior is %s: %s%s" % (
                       sub, " or ".join(sorted(want)), "-".join(map(str, classes[cls]["sub_classes"][sub].get("crew", ()))),
                       value, why, "; the best sub-class that fits it: %s (%.2f)" % (alt["name"], alt["score"]) if alt else "")],
                   [(alt["name"], alt["score"])] if alt else ()))
    return out
