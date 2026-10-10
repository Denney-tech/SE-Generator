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

The interior counts in the sub-class (Phase 1b, 2026-10-10): a sub-class whose interior the design doesn't have scores
INTERIOR_MISS of its roles score. When a size-plausible sub-class that fits the interior then scores higher, the pass
names it the sub-class (a hypothesis just above the roles stage's, its evidence saying why); the review row stays,
and a correction settles it either way. Weights: interior.walk_in_m2, interior.cockpit_crew, interior.miss,
interior.alt_size_fit.
"""
from .. import roles as roles_mod
from . import analysis_pass, hyp

WALK_IN_M2 = 12.0                  # walkable floor inside, in m²: two large cells (2.5 m square), forty-eight small ones
COCKPIT_CREW = 2                   # a crew this small can do without walk-in space (a pilot and a gunner)
INTERIOR_MISS = 0.5                 # a sub-class the interior doesn't fit keeps this share of its score
ALT_SIZE_FIT = 0.25                # an alternative sub-class fits the design's size at least this well (no capital ship for a pod)


def expects(sc, cockpit_crew=COCKPIT_CREW):
    """The interiors a sub-class's crew range fits."""
    lo, hi = sc.get("crew") or (0, 99)
    if hi == 0:
        return {"none", "exterior"}
    if lo <= cockpit_crew and hi <= cockpit_crew:
        return {"cockpit", "walk-in", "exterior"}
    return {"walk-in"} if lo > cockpit_crew else {"cockpit", "walk-in", "exterior"}


@analysis_pass("interior", reads=("roles", "zone", "sub-class"), produces=("interior",))   # (and a sub-class: after the overview's)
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
            and r["size_fit"] >= ctx.weight("interior.alt_size_fit", ALT_SIZE_FIT)
            # a walk-in interior is somewhere people move about: a crew of two or more aboard (not a lone fighter pilot)
            and (value != "walk-in" or (classes[cls]["sub_classes"][r["name"]].get("crew") or (0, 99))[1] >= 2)]
    alt = fits[0] if fits else None
    scores = {r["name"]: r["score"] for r in roles_mod.sub_class_scores(cls, ro["blocks"], ro.get("roles") or {}, classes)}
    held = scores.get(sub, 0.0) * ctx.weight("interior.miss", INTERIOR_MISS)
    # it names the sub-class only with evidence of its own (a role it fits, or a size it fits well); else it suggests
    if alt and alt["score"] > held and (alt["role_fit"] > 0 or alt["size_fit"] >= ctx.weight("interior.alt_name_fit", 0.5)):
        top = max((h["confidence"] for h in ctx.of("sub-class", "design")), default=0.0)
        out.append(hyp("sub-class", "design", alt["name"], min(1.0, top + 0.001),
                       ["the interior is %s: %s scores %.2f (%.2f, halved as its crew of %s expects %s), %s %.2f" % (
                           value, sub, held, scores.get(sub, 0.0),
                           "-".join(map(str, classes[cls]["sub_classes"][sub].get("crew", ()))),
                           " or ".join(sorted(want)), alt["name"], alt["score"])],
                       [(sub, held)]))
    out.append(hyp("review", ["sub-class", "design"], "against the interior", 0.5,
                   ["the sub-class %s expects %s (crew %s), but the interior is %s: %s%s" % (
                       sub, " or ".join(sorted(want)), "-".join(map(str, classes[cls]["sub_classes"][sub].get("crew", ()))),
                       value, why, "; the best sub-class that fits it: %s (%.2f)" % (alt["name"], alt["score"]) if alt else "")],
                   [(alt["name"], alt["score"])] if alt else ()))
    return out
