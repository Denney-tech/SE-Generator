"""The analysis in passes (plan, phase 1b): judgements made as hypotheses, weighed against each other.

The stages before this (frame, air, walk, networks, modules ...) measure: they give facts. A pass judges: it reads
facts and the hypotheses of the passes before it, and proposes hypotheses. Nothing a pass says is final; the
refinement weighs them, and a correction from the owner outranks them all.

  A hypothesis: {kind, subject, value, confidence 0..1, evidence [text], alternatives [{value, confidence}], by}
    kind      what is judged ("class", "room kind", "bank" ...)
    subject   what it's about: "design", a room's index, a tuple of cells, a block's cell
    value     the judgement; alternatives: what else it could be, with how sure (the runner-up and its margin are
              where a prior or a correction decides)
    by        the pass that made it ("owner": a correction)

  A pass: a function taking the Context and returning hypotheses, registered with what it reads and produces:
    @analysis_pass("overview", reads=("roles", "modules"), produces=("class", "prior"))
    def overview(ctx): ...
  reads names facts (the stages' results) and hypothesis kinds; a pass runs after every pass producing a kind it
  reads. Adding a pass is one module in this package, imported below.

  run(ctx) runs them in order and returns {"hypotheses": [...], "passes": {name: {seconds, made, error}}}. A pass
  that fails records its error and the rest still run, as the stages do.

Corrections ({kind, subject, value}, kept with a design) are hypotheses by "owner" with confidence 1. A pass's own
answer for a corrected subject is kept beside it, marked `corrected`: the pairs are what tuning fits the weights to.
"""
import time
import traceback

PASSES = {}
OWNER = "owner"


def analysis_pass(name, reads=(), produces=(), rerun=False):
    """Register a pass. rerun: the refinement may run it again when a prior it reads changes."""
    def deco(fn):
        PASSES[name] = {"name": name, "fn": fn, "reads": tuple(reads), "produces": tuple(produces), "rerun": rerun}
        return fn
    return deco


def hyp(kind, subject, value, confidence, evidence=(), alternatives=()):
    """A hypothesis (the module docstring). alternatives: (value, confidence) pairs, best first."""
    return {"kind": kind, "subject": subject, "value": value, "confidence": round(min(1.0, max(0.0, float(confidence))), 3),
            "evidence": list(evidence),
            "alternatives": [{"value": v, "confidence": round(min(1.0, max(0.0, float(c))), 3)} for v, c in alternatives]}


def _key(subject):
    return tuple(_key(x) for x in subject) if isinstance(subject, (list, tuple)) else subject


class Context:
    """What a pass works from: the model, the stages' facts, the hypotheses so far, the weights (a pass's own
    thresholds, overridable: tuning and the refinement change them), the owner's corrections."""

    def __init__(self, model, facts, corrections=(), weights=None):
        self.model = model
        self.facts = facts
        self.hyps = []
        self.weights = dict(weights or {})
        self.corrections = {(c["kind"], _key(c["subject"])): c for c in corrections if "subject" in c}

    def fact(self, name):
        return self.facts.get(name)

    def weight(self, name, default):
        return self.weights.get(name, default)

    def of(self, kind, subject=None):
        """The hypotheses of a kind (about a subject), the surest first; the owner's is always first."""
        hs = [h for h in self.hyps if h["kind"] == kind and (subject is None or _key(h["subject"]) == _key(subject))
              and "corrected" not in h]
        return sorted(hs, key=lambda h: (h["by"] != OWNER, -h["confidence"]))

    def best(self, kind, subject, default=None):
        hs = self.of(kind, subject)
        return hs[0]["value"] if hs else default

    def add(self, by, hs):
        for h in hs or ():
            h["by"] = by
            # a pass may complete the owner's value (what follows from it: the mirror plane in metres and in the
            # viewer's frame), handed over as "owner_value" and kept out of the pass's own reading
            full = h["value"].pop("owner_value", None) if isinstance(h.get("value"), dict) else None
            c = self.corrections.get((h["kind"], _key(h["subject"])))
            if c is not None:                              # the owner said otherwise: both kept, the owner's wins
                h["corrected"] = c["value"]
                if not any(o["by"] == OWNER and o["kind"] == h["kind"] and _key(o["subject"]) == _key(h["subject"])
                           for o in self.hyps):
                    o = hyp(h["kind"], h["subject"], full if full is not None else c["value"], 1.0,
                            ["corrected by the owner"])
                    o["by"] = OWNER
                    self.hyps.append(o)
            self.hyps.append(h)


def order(names=None):
    """The passes in running order: each after the passes producing what it reads (registration order otherwise)."""
    todo = [PASSES[n] for n in (names or PASSES)]
    made = {k: p["name"] for p in todo for k in p["produces"]}
    out, seen = [], set()

    def visit(p, path=()):
        if p["name"] in seen:
            return
        if p["name"] in path:
            raise ValueError("analysis passes read each other in a ring: %s" % " -> ".join(path + (p["name"],)))
        for k in p["reads"]:
            if k in made and made[k] != p["name"]:
                visit(PASSES[made[k]], path + (p["name"],))
        seen.add(p["name"])
        out.append(p)
    for p in todo:
        visit(p)
    return out


def run(ctx, names=None):
    stats = {}
    for p in order(names):
        t = time.time()
        row = {"made": 0}
        try:
            before = len(ctx.hyps)
            ctx.add(p["name"], p["fn"](ctx))
            row["made"] = len(ctx.hyps) - before
        except Exception as e:                # noqa: BLE001 - one pass's failure is reported, not fatal
            row["error"] = "%s: %s" % (type(e).__name__, e)
            row["trace"] = traceback.format_exc(limit=4)
        row["seconds"] = round(time.time() - t, 3)
        stats[p["name"]] = row
    return {"hypotheses": ctx.hyps, "passes": stats}


from . import automation, banks, berthing, craft, interior, mirroring, overview, plan, refine, roomless, rooms  # noqa: E402,F401 - the passes register themselves
