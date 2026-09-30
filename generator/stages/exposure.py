"""Placement rules: whether a block is reached by the player's walking path (access) or at least seen (visibility).

  Rules(spec, design)              the knobs (placement: access, visibility), in layers, over their defaults
  rules.access(key, grid), rules.visibility(key, grid) -> Rule(want, count, rest, require, scope)
  exposure(site, cells) -> (pathable, visible)
  Quota(rules, site)               how many blocks under each rule already meet it (a rule's count)
  measure(design) -> {key: {n, pathable, visible}}   what a design's blocks are, as placed (the "now" column, the
                                                     corpus statistics)

A block is pathable when a face of it opens onto the walk (the cells a character stands in, by the walk model;
small grid, not walked yet: every room's cells), visible when a face opens onto the open air the walk is in
(stages/space.py: a tall room's upper air included) or the outside (empty, or seen through: a window, a railing,
the walk pieces), and seen whole ("face") when a whole side of it does. Hidden is not pathable (it may be seen).

Most DLC blocks do what their base block does; what they add is their look, so a DLC block must at least be seen.
The defaults (knobs.json, placement): any DLC block must be visible, the industrial assembler and refinery prefer
pathable (their built-in catwalks). A vanilla assembler may sit anywhere, dead space included.

A rule's value, as the knob's shorthand: WANT[~LEAST][:COUNT][/REST][!]
  WANT   access: any | pathable | hidden;  visibility: any | visible | face (a whole side seen)
  ~LEAST required at least, while WANT is preferred ("face~visible": a whole side if it can, a face at least)
  COUNT  how many of the blocks the rule's layer entry covers must meet it (default: all); the rest take REST
  REST   what the rest prefer (access: any | hidden; default any)
  !      a requirement (a placement that can't meet it is refused, and the build pauses); else a preference
e.g. "pathable:1/hidden" (one assembler on the walk, the others tucked away), "visible!".
Layers, broad to specific: global, class, grid size, grid role, style (dlc: any DLC block; base; a DLC; a mod),
family, purpose, block type, block. The most specific set wins.

Applies where the engine places or moves a block (target additions, style swaps, and generation); blocks kept
from the source stay where the source put them.
"""
import collections
import json
import os
from dataclasses import dataclass

from .. import paths
from ..analyze.model import lib
from .skin import cells_of

LEVELS = ("global", "class", "size", "grid", "style", "family", "purpose", "type", "block")
WALK = {"catwalks", "stairs and ramps", "corridors and passages", "passages", "ladders"}
SEE = WALK | {"windows", "railings and trim"}
NEIGH = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
WANTS = {"access": ("any", "pathable", "hidden"), "visibility": ("any", "visible", "face")}
# the blocks the rules are about: not armour, structure, conveyors or the walk pieces themselves
NOT_RULED = {"light armour", "heavy armour", "armour panels", "conveyors", "floors and structural", "walls and pillars",
             "trusses, pipes and beams", "uncatalogued"} | SEE


@dataclass(frozen=True)
class Rule:
    want: str = "any"
    count: object = "all"
    rest: str = "any"
    require: bool = False
    scope: tuple = ("global", "")
    least: str = None                  # required at least ("face~visible": prefer a whole face, a face seen at least)

    def text(self):
        return self.want + ("~" + self.least if self.least else "") + ("" if self.count == "all" else ":%d" % self.count) + (
            "/" + self.rest if self.count != "all" and self.rest != "any" else "") + ("!" if self.require else "")


def parse(value, knob, scope=("global", "")):
    """A rule from the knob's shorthand (WANT[:COUNT][/REST][!]) or a dict."""
    if isinstance(value, Rule):
        return value
    if isinstance(value, dict):
        return Rule(value.get("want", "any"), value.get("count", "all"), value.get("rest", "any"),
                    bool(value.get("require")), scope)
    s = str(value).strip()
    require = s.endswith("!")
    s = s.rstrip("!")
    rest = "any"
    if "/" in s:
        s, rest = s.split("/", 1)
    count = "all"
    if ":" in s:
        s, c = s.split(":", 1)
        count = int(c)
    least = None
    if "~" in s:
        s, least = s.split("~", 1)
    if s not in WANTS[knob] or rest not in ("any", "hidden", "visible", "pathable") or (least and least not in WANTS[knob]):
        raise ValueError("a %s rule is %s[~LEAST][:COUNT][/REST][!], not %r" % (knob, " | ".join(WANTS[knob]), value))
    return Rule(s, count, rest, require, scope, least)


def defaults():
    k = json.load(open(os.path.join(paths.DATA, "knobs.json"), encoding="utf-8"))
    out = {}
    for x in k.get("placement", {}).get("knobs", []):
        if x["id"] in WANTS:
            out[x["id"]] = x["default"]
    return out


class Rules:
    """spec: {"access": {"global": v, level: {name: v}}, "visibility": {...}}; None takes the defaults. A spec's
    knob replaces that knob's default layers whole (the viewer sends what it shows, defaults included)."""

    def __init__(self, spec=None, design=None):
        d = defaults()
        spec = spec or {}
        self.layers = {}
        for knob in WANTS:
            src = spec.get(knob, d.get(knob, {"global": "any"}))
            if isinstance(src, str):
                src = {"global": src}
            L = {"global": parse(src.get("global", "any"), knob)}
            for lv in LEVELS[1:]:
                L[lv] = {n: parse(v, knob, (lv, n)) for n, v in (src.get(lv) or {}).items() if v not in (None, "", "inherit")}
            self.layers[knob] = L
        self.design_class = (design or {}).get("class")
        self.grid_of = {g["index"]: ("Large" if g["size"] == "large" else "Small", g["role"])
                        for g in (design or {}).get("grids", [])}
        from .space import ceiling_default
        self.ceiling = spec.get("ceiling") or ceiling_default()
        self._default = (spec == {} or all(spec.get(k, d.get(k)) == d.get(k) for k in WANTS)) and \
            self.ceiling == ceiling_default()

    def spec(self):
        """The canonical form (a build's tag hashes it); None for the defaults."""
        if self._default:
            return None
        out = {"ceiling": self.ceiling}
        for knob, L in self.layers.items():
            out[knob] = {"global": L["global"].text()}
            for lv in LEVELS[1:]:
                if L[lv]:
                    out[knob][lv] = {n: r.text() for n, r in sorted(L[lv].items())}
        return out

    def _resolve(self, knob, key, grid):
        from ..blockstyle import dlcs_of, style_of
        L = self.layers[knob]
        e = lib().get(key) or {}
        size, role = self.grid_of.get(grid, (e.get("grid"), None))
        for lv, n in (("block", key), ("type", key.split("/")[0])):
            if n in L[lv]:
                return L[lv][n]
        for p in e.get("purposes") or ():
            if p in L["purpose"]:
                return L["purpose"][p]
        if e.get("family") in L["family"]:
            return L["family"][e.get("family")]
        st = style_of(key)
        if st in L["style"]:
            return L["style"][st]
        if dlcs_of(key) and "dlc" in L["style"]:
            return L["style"]["dlc"]
        for lv, n in (("grid", role), ("size", size), ("class", self.design_class)):
            if n in L[lv]:
                return L[lv][n]
        return L["global"]

    def access(self, key, grid=None):
        return self._resolve("access", key, grid)

    def visibility(self, key, grid=None):
        return self._resolve("visibility", key, grid)

    def ruled(self, key):
        return (lib().get(key) or {}).get("family") not in NOT_RULED


def exposure(site, cells, ignore=()):
    """(pathable, visible, face) of a block with these cells in the site's grid: a face on the walk, a face seen
    (open air or the outside), a whole side seen; `ignore`: cells counted as empty (the block a swap replaces)."""
    cells = set(cells)

    def seen(n):
        if n in site.seen:                   # the open air the walk is in (the walk included)
            return True
        b = None if n in ignore else site.occ.get(n)
        fam = (lib().get(b["key"]) or {}).get("family") if b is not None else None
        return (b is None or fam in SEE) and not site.inside(n) and n not in site.others
    path = vis = face = False
    for d in NEIGH:
        side = [(c[0] + d[0], c[1] + d[1], c[2] + d[2]) for c in cells]
        side = [n for n in side if n not in cells]
        if not side:
            continue
        open_ = [seen(n) for n in side]
        vis = vis or any(open_)
        face = face or all(open_)
        path = path or any(n in site.walk for n in side)
    return path, vis, face


def meets(want, exp):
    path, vis, face = exp
    return {"any": True, "pathable": path, "hidden": not path, "visible": vis, "face": face}[want]


class Quota:
    """Blocks under each access rule's scope that already meet its want, so a count (e.g. one pathable assembler)
    counts what's there; .want(key, grid) -> (access want now, required), .took(key, grid, exp) after a placement."""

    def __init__(self, rules, site):
        self.rules, self.site = rules, site
        self.n = collections.Counter()
        for a in site.anchors:
            if a["grid"] != site.gi or not rules.ruled(a["key"]):
                continue
            r = rules.access(a["key"], a["grid"])
            if r.count != "all" and meets(r.want, exposure(site, cells_of(a))):
                self.n[r.scope] += 1

    def want(self, key, grid):
        r = self.rules.access(key, grid)
        if r.count == "all" or self.n[r.scope] < r.count:
            return r.want, r.require
        return r.rest, False

    def took(self, key, grid, exp):
        r = self.rules.access(key, grid)
        if r.count != "all" and meets(r.want, exp):
            self.n[r.scope] += 1


def judge(rules, quota, key, grid, exp):
    """(hard fail reason or None, penalty): the access want (from the quota) and the visibility fallback."""
    if not rules.ruled(key):
        return None, 0
    aw, areq = quota.want(key, grid)
    a = rules.access(key, grid)
    v = rules.visibility(key, grid)
    if (areq and not meets(aw, exp)) or (a.least and not meets(a.least, exp)):
        return "access", 0
    if (v.require and not meets(v.want, exp)) or (v.least and not meets(v.least, exp)):
        return "visibility", 0
    return None, (0 if meets(aw, exp) else 2) + (0 if meets(v.want, exp) else 1)


def why(kind, key, rules, grid):
    if kind == "access":
        r = rules.access(key, grid)
        return "it wouldn't be %s (the access rule %s, set at %s)" % (
            "reached by walking" if r.want == "pathable" else "hidden from the walk", r.text(), "/".join(x for x in r.scope if x))
    r = rules.visibility(key, grid)
    need = r.least if r.least and not r.require else r.want
    return "it wouldn't be seen%s (the visibility rule %s, set at %s)" % (
        " whole from a side" if need == "face" else ": no face open to a room's air or the outside", r.text(),
        "/".join(x for x in r.scope if x))


def measure(design, placed=None, ctx=None):
    """{key: {n, pathable, visible}} for the main grid's ruled blocks as placed (the source's, by default)."""
    from .adjust import Site
    if placed is None:
        placed = {}
        for a in design["anchors"]:
            placed.setdefault(a["stage"], []).append(a)
    ctx = ctx or {"seed": 1, "placed": placed, "envelope": design.get("envelope")}
    site = Site(design, placed, ctx, lambda s: 1.0)
    rules = Rules(None, design)
    out = collections.defaultdict(lambda: {"n": 0, "pathable": 0, "visible": 0, "face": 0})
    for a in site.anchors:
        if a["grid"] != site.gi or not rules.ruled(a["key"]):
            continue
        p, v, f = exposure(site, cells_of(a))
        e = out[a["key"]]
        e["n"] += 1
        e["pathable"] += p
        e["visible"] += v
        e["face"] += f
    return dict(out)
