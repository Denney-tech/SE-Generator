"""Placement rules: whether a block is reached by the player's walking path (access) or at least seen (visibility).

  Rules(spec, design)              the knobs (placement: access, visibility), in layers, over their defaults
  rules.access(key, grid), rules.visibility(key, grid) -> Rule(want, count, rest, require, scope)
  exposure(site, cells) -> (pathable, visible)
  Quota(rules, site)               how many blocks under each rule already meet it (a rule's count)
  measure(design) -> {key: {n, pathable, visible}}   what a design's blocks are, as placed (the "now" column, the
                                                     corpus statistics)

A block is pathable when a face of it opens onto the walk space (the cells a character stands in, by the walk
model: empty, or walked on, a catwalk, stairs, a corridor; small grid, not walked yet: every room's cells), visible
when a face opens onto a room the walk enters or the outside (empty, or seen through: a window, a railing, the walk
pieces). Hidden is not pathable (it may still be seen).

Most DLC blocks do what their base block does; what they add is their look, so a DLC block must at least be seen.
The defaults (knobs.json, placement): any DLC block must be visible, the industrial assembler and refinery prefer
pathable (their built-in catwalks). A vanilla assembler may sit anywhere, dead space included.

A rule's value, as the knob's shorthand: WANT[:COUNT][/REST][!]
  WANT   access: any | pathable | hidden;  visibility: any | visible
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
WANTS = {"access": ("any", "pathable", "hidden"), "visibility": ("any", "visible")}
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

    def text(self):
        return self.want + ("" if self.count == "all" else ":%d" % self.count) + (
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
    if s not in WANTS[knob] or rest not in ("any", "hidden", "visible", "pathable"):
        raise ValueError("a %s rule is %s[:COUNT][/REST][!], not %r" % (knob, " | ".join(WANTS[knob]), value))
    return Rule(s, count, rest, require, scope)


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
        self._default = spec == {} or all(spec.get(k) == d.get(k) for k in WANTS)

    def spec(self):
        """The canonical form (a build's tag hashes it); None for the defaults."""
        if self._default:
            return None
        out = {}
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
    """(pathable, visible) of a block with these cells in the site's grid; `ignore`: cells counted as empty (the
    block a swap replaces)."""
    cells = set(cells)
    path = vis = False
    for c in cells:
        for d in NEIGH:
            n = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            if n in cells or n in site.others:
                continue
            if n in site.rooms:              # the walk space, whatever passable piece is in it
                path = vis = True
                continue
            b = None if n in ignore else site.occ.get(n)
            fam = (lib().get(b["key"]) or {}).get("family") if b is not None else None
            if b is not None and fam not in SEE:
                continue
            if n in site.seen or not site.inside(n):
                vis = True                    # a room the walk enters, or the outside: open or seen through
            if path:
                return True, True
    return path, vis


def meets(want, exp):
    path, vis = exp
    return {"any": True, "pathable": path, "hidden": not path, "visible": vis}[want]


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
    v = rules.visibility(key, grid)
    if areq and not meets(aw, exp):
        return "access", 0
    if v.require and not meets(v.want, exp):
        return "visibility", 0
    return None, (0 if meets(aw, exp) else 2) + (0 if meets(v.want, exp) else 1)


def why(kind, key, rules, grid):
    if kind == "access":
        r = rules.access(key, grid)
        return "it wouldn't be %s (the access rule %s, set at %s)" % (
            "reached by walking" if r.want == "pathable" else "hidden from the walk", r.text(), "/".join(x for x in r.scope if x))
    r = rules.visibility(key, grid)
    return "it would be hidden: no face open to a room or the outside (the visibility rule %s, set at %s)" % (
        r.text(), "/".join(x for x in r.scope if x))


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
    out = collections.defaultdict(lambda: {"n": 0, "pathable": 0, "visible": 0})
    for a in site.anchors:
        if a["grid"] != site.gi or not rules.ruled(a["key"]):
            continue
        p, v = exposure(site, cells_of(a))
        e = out[a["key"]]
        e["n"] += 1
        e["pathable"] += p
        e["visible"] += v
    return dict(out)
