"""The refinement pass: the other passes' hypotheses weighed against each other and the overview, and what's worth a
second look listed.

It changes no label yet. The owner's corrections already win (analyze/passes: a hypothesis by "owner"); the rest
stand as their passes gave them. What it adds is the review list, kind "review", one row a thing to look at:
  close call     a hypothesis under CLOSE: what it is, and what else it could be
  against        a finding the overview makes unlikely (a hangar where nothing a craft could pass through was
                 counted), or one the overview expects that no pass found (a carrier with no hangar or bay)
  corrected      what the owner corrected, with what the pass had said (the tuning data, in view)
Reruns with shifted weights, and labels flipped by a prior, come once the passes carry enough evidence to flip on:
today's close calls are mostly ties in the block votes, which a hangar or pad prior doesn't speak to.
"""
from . import OWNER, analysis_pass, hyp

CLOSE = 0.6
UNLIKELY = 0.2
EXPECTED = 0.6
JUDGED = ("room kind", "bridge", "craft space", "connector")


def _what(h):
    s = h["subject"]
    return "%s %s" % ({"room kind": "room", "bridge": "the bridge at", "craft space": "the craft space at",
                       "connector": "the connector at"}.get(h["kind"], h["kind"]), s)


@analysis_pass("refinement", reads=("room kind", "bridge", "craft space", "connector", "capacity", "mirror", "prior"),
               produces=("review",))
def refinement(ctx):
    out = []
    prior = {h["subject"]: h["value"] for h in ctx.of("prior")}
    close = ctx.weight("refine.close", CLOSE)
    for h in ctx.hyps:
        if h["kind"] not in JUDGED:
            continue
        if "corrected" in h:
            out.append(hyp("review", [h["kind"], h["subject"]], "corrected", 1.0,
                           ["%s: the owner says %s; the pass said %s (%.2f)" % (_what(h), h["corrected"], h["value"], h["confidence"])]))
        elif h["by"] != OWNER and h["confidence"] < close:
            alt = h["alternatives"][0]["value"] if h["alternatives"] else None
            out.append(hyp("review", [h["kind"], h["subject"]], "close call", 1.0 - h["confidence"],
                           ["%s: %s (%.2f)%s" % (_what(h), h["value"], h["confidence"], ", or %s" % alt if alt else "")]))
    final = {}
    for h in ctx.hyps:
        if h["kind"] in JUDGED and "corrected" not in h:
            final.setdefault(h["kind"], []).append(h)
    hangars = [h for h in final.get("room kind", []) if h["value"] == "hangar"] + \
              [h for h in final.get("craft space", []) if h["value"] == "open hangar"]
    pads = [h for h in final.get("craft space", []) if h["value"] == "landing pad"]
    unlikely = ctx.weight("refine.unlikely", UNLIKELY)
    for found, name in ((hangars, "hangar"), (pads, "landing pad")):
        if found and prior.get(name, 1.0) <= unlikely:
            for h in found:
                if h["by"] != OWNER:
                    out.append(hyp("review", [h["kind"], h["subject"]], "against the overview", 0.5,
                                   ["%s is a %s, but the overview makes one unlikely (%.2f)" % (_what(h), h["value"], prior[name])]))
    bays = hangars + pads + [h for h in final.get("craft space", []) if h["value"] == "docking bay"]
    if prior.get("carrier", 0.0) >= ctx.weight("refine.expected", EXPECTED) and not bays:
        out.append(hyp("review", ["prior", "carrier"], "against the overview", 0.5,
                       ["the overview makes this a likely carrier (%.2f), but no hangar, pad or bay was found" % prior["carrier"]]))
    return out
