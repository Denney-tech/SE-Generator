"""Block style and DLC preferences (the "blocks" knob group).

  dlcs()               [{id, name, blocks, skins}]  the game's DLCs that gate blocks or armour skins
  style_of(key)        a block's style set: "mod:<name>", its DLC, or "base"
  swaps(key)           the same block in its other styles (below)
  styles()             [{id, name, blocks}]  the style sets some block comes in
  Prefs(spec)          a build's preferences: allowed(key), skin_ok(skin), choose(key)
  apply(design, placed, ctx, prefs, fidelity_of, generated, auto)   restyle and filter the placed blocks
  refresh()            re-read the game's DLC list and skin DLCs into generator/data/dlcs.json

Which DLCs this computer's Steam user owns: dlcowned.py (--dlcs owned). Every DLC is allowed by default: the game refuses to paste a
blueprint whose blocks need a DLC the player lacks, and the blueprint's <DLC> list (written from its blocks, as
the game does) says which. The DLC filter narrows what a build may use.

A swap (old -> new) keeps what the block does: the same type, grid size and function (every stat the game defines
for it that isn't a look: thrust, power, capacity, inventory, upgrades ...). And it's the same block:
  - by name, once the style words (SciFi, Industrial, Reskin, Warfare2, Offroad) are dropped: the sci-fi,
    industrial and reskinned thrusters, refineries, assemblers, containers, tanks, the Warfare 2 batteries and
    reactors, the reskinned turrets, tools, landing gear, jump drives, wind turbines ...;
  - conveyor pieces by their ports (exactly, and ducts stay ducts): the heavy industry pipes;
  - across styles, by function alone for types whose use doesn't hang on their shape (thrusters, power, tanks,
    production, weapons, tools: BY_FUNCTION) with the same cell count, within the game's variant group (the
    Warfare 2 modular thruster, the lab and bulk tanks), or for a mod's blocks, whatever their name (a mod's NPC
    thrusters and the game's);
  - or because a mod's entry says so ("restyles": the mod author's or user's word; function may differ then,
    and the build notes it).
The game's variant groups alone aren't enough: their siblings are often other shapes (inset, curved, full-block,
furniture) that the stats don't show. The size, conveyor ports and model facing may differ: a swap of the same
geometry is its subtype alone; any other is fitted where the block stands (stages/restyle.py: its facing, its
footprint, its conveyor connections), and what's in the way pauses the build, named, with the knobs that release
it (the skin's and networks' fidelity) or --auto most.

Mods (catalogue.add_mod) are style sets of their own ("mod:<name>"); their blocks' DLCs count for the filter.

Preferences: `style` in layers, broad to specific (Prefs: global, class, grid size, grid role, family, purpose,
block type, block), the most specific set winning; a style is "source" (keep each block's own), "base" (the base
game's look), a DLC's look or a mod's. A kept block changes only where its stage's fidelity allows swaps (the
swap tier, below 0.95); blocks the engine generates or adds follow the preferences at any fidelity. A kept block
that needs a DLC the filter excludes pauses the build at the keep tier; a swap that doesn't fit pauses it too.
"""
import collections
import difflib
import glob
import json
import os
import re
import xml.etree.ElementTree as ET

import numpy as np

from . import paths

DATA_FILE = os.path.join(paths.DATA, "dlcs.json")
STYLE_WORDS = re.compile(r"SciFi|Scifi|Industrial|Reskin|Warfare2|Offroad")
LOOK = re.compile(r"Flame|Propeller|Sound|Emissive|Effect|Glare|Flare|Particle|Model|Icon|Material|Animation|Light|"
                  r"Colou?r|Texture|Screen|Font|Skin|Subpart|Dummy|Offset|TopPart|Wheel", re.I)
CONVEYORS = ("Conveyor", "ConveyorConnector")
# stats that are a look for one type (the game's code): a drill head's render spin (MyShipDrill: Render.UpdateSpeed),
# a wind turbine's blade spin (MyWindTurbine.UpdateVisuals, MyRenderComponentWindTurbine)
LOOK_OF_TYPE = {"Drill": ("Speed",), "WindTurbine": ("TurbineRotationSpeed", "TurbineSpinUpSpeed")}
SKIN = re.compile(r"<SkinSubtypeId>([^<]*)</SkinSubtypeId>")
# types whose blocks swap across styles by function alone (no name match): where the block is used from doesn't
# hang on its shape. Cockpits, panels, terminals, doors, lights, screens and plain blocks need the name (or a mod
# entry's "restyles").
BY_FUNCTION = {"Thrust", "BatteryBlock", "Reactor", "HydrogenEngine", "SolarPanel", "WindTurbine", "OxygenTank",
               "OxygenGenerator", "CargoContainer", "Refinery", "Assembler", "Gyro", "JumpDrive", "UpgradeModule",
               "LargeGatlingTurret", "LargeMissileTurret", "InteriorTurret", "SmallGatlingGun", "SmallMissileLauncher",
               "SmallMissileLauncherReload", "Drill", "ShipWelder", "ShipGrinder", "RadioAntenna", "Beacon",
               "OreDetector", "ConveyorSorter", "Conveyor", "ConveyorConnector"}
PREFER = ("Seamless",)            # a tie among a style's pieces: the plain one

_DATA = None
_BUCKETS = None
_SWAPS = {}


def refresh():
    """The game's DLCs (id, display name, store id, order) and which DLC each armour skin needs."""
    root = os.path.dirname(paths.GAME_DATA.rstrip("\\/"))
    names = {}
    resx = os.path.join(paths.GAME_DATA, "Localization", "MyTexts.resx")
    if os.path.exists(resx):
        for d in ET.parse(resx).getroot().iter("data"):
            names[d.get("name")] = d.findtext("value")
    out = {"dlcs": [], "skins": {}}
    p = os.path.join(paths.GAME_DATA, "Game", "DLCs.sbc")
    for d in ET.parse(p).getroot().iter("DLC"):
        sid = d.findtext("Id/SubtypeId")
        if not sid:
            continue
        out["dlcs"].append({"id": sid, "name": names.get(d.findtext("DisplayNameStringId") or "", sid),
                            "app": d.findtext("AppId"), "order": int(d.findtext("Order") or 0)})
    for f in glob.glob(os.path.join(paths.GAME_DATA, "AssetModifiers", "*.sbc")):
        for m in ET.parse(f).getroot().iter("AssetModifier"):
            i = m.find("Id")
            dlc = m.findtext("DLC")
            if i is not None and dlc:
                out["skins"][i.get("Subtype")] = dlc
    out["source"] = os.path.relpath(p, root)
    with open(DATA_FILE, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    global _DATA
    _DATA = out
    return out


def data():
    global _DATA
    if _DATA is None:
        sbc = os.path.join(paths.GAME_DATA, "Game", "DLCs.sbc")
        if os.path.exists(DATA_FILE):
            _DATA = json.load(open(DATA_FILE, encoding="utf-8"))
            if os.path.exists(sbc):                       # a game update's new DLC: read the list again
                try:
                    with open(sbc, encoding="utf-8") as fh:
                        ids = set(re.findall(r"<SubtypeId>([^<]+)</SubtypeId>", fh.read()))
                except OSError:
                    ids = set()
                if ids - {d["id"] for d in _DATA["dlcs"]}:
                    refresh()
        elif os.path.exists(sbc):
            refresh()
        else:
            _DATA = {"dlcs": [], "skins": {}}
    return _DATA


def _defs():
    from .analyze.model import defs
    return defs()


def _lib():
    from .analyze.model import lib
    return lib()


def dlcs_of(key):
    return (_defs().get(key) or {}).get("dlcs") or []


def skin_dlc(skin):
    return data()["skins"].get(skin) if skin else None


def mod_of(key):
    src = (_lib().get(key) or {}).get("source")
    return src if src and src != "vanilla" else None


def style_of(key):
    """A block's style set: "mod:<name>" for a mod's block, its DLC for a DLC block, else "base"."""
    m = mod_of(key)
    if m:
        return "mod:" + m
    d = dlcs_of(key)
    return d[0] if d else "base"


def name_of(style):
    if style == "base":
        return "Base game"
    if style.startswith("mod:"):
        return "Mod: " + style[4:]
    return next((d["name"] for d in data()["dlcs"] if d["id"] == style), style)


def dlcs():
    """The DLCs that gate a block or a skin, in the game's order, with how many of each."""
    blocks = collections.Counter(x for k, d in _defs().items() if k in _lib() or d.get("partial")   # (or the game's,
                                 for x in (d.get("dlcs") or []))                                 # newer than the dump)
    skins = collections.Counter(data()["skins"].values())
    known = {d["id"]: d for d in data()["dlcs"]}
    ids = [d["id"] for d in sorted(data()["dlcs"], key=lambda d: (d["order"], d["id"]))]
    ids += sorted(x for x in set(blocks) | set(skins) if x not in known)
    return [{"id": i, "name": name_of(i), "blocks": blocks.get(i, 0), "skins": skins.get(i, 0)}
            for i in ids if blocks.get(i) or skins.get(i)]


def _ports(key):
    return frozenset((tuple(p["cell"]), p["dir"]) for p in (_defs().get(key) or {}).get("conveyor_ports") or [])


def _function(key):
    from .stages import systems
    st = (_defs().get(key) or {}).get("stats") or {}
    looks = LOOK_OF_TYPE.get(key.split("/")[0], ())
    out = {a: (json.dumps(b, sort_keys=True) if isinstance(b, (dict, list)) else b) for a, b in st.items()
           if not LOOK.search(a) and a not in looks}
    if key.startswith("CargoContainer/"):
        out["_inventory"] = systems.inventory_volumes().get(key.split("/", 1)[1])
    return out


def _same(a, b):
    if a.keys() != b.keys():
        return False
    for k, v in a.items():
        w = b[k]
        if isinstance(v, (int, float)) and isinstance(w, (int, float)) and not isinstance(v, bool):
            if abs(v - w) > 0.01 * max(abs(v), abs(w), 1e-9):
                return False
        elif v != w:
            return False
    return True


def _plain(key):
    t, s = key.split("/", 1)
    return STYLE_WORDS.sub("", s or t)


def declared(old, new):
    """A mod entry's own word that two blocks are one block in two looks ("restyles")."""
    lb = _lib()
    return new in ((lb.get(old) or {}).get("restyles") or []) or old in ((lb.get(new) or {}).get("restyles") or [])


def swappable(old, new):
    """`new` is `old` in another look: the same type, grid size and function, and the same block (below). Its size,
    conveyor ports and model facing may differ: stages/restyle.py fits each swap where the block stands."""
    d, lb = _defs(), _lib()
    a, b = d.get(old) or {}, d.get(new) or {}
    t = old.split("/")[0]
    if old == new or t != new.split("/")[0] or a.get("cube_size") != b.get("cube_size"):
        return False
    if not b.get("public", True) or (lb.get(new) or {}).get("excluded"):
        return False
    if declared(old, new):
        return True
    if t in CONVEYORS:                                # routing pieces: their ports are what they are
        if a.get("size") != b.get("size") or _ports(old) != _ports(new) or ("Duct" in old) != ("Duct" in new):
            return False
    if not _same(_function(old), _function(new)):
        return False
    if _plain(old) == _plain(new) or t in CONVEYORS:
        return True
    # another style's block needn't share the name: for a type whose use doesn't hang on its shape, the same type,
    # size, ports and function make it the same block
    if style_of(old) == style_of(new) or t not in BY_FUNCTION:
        return False
    # without a name to go by, the same cell count too (a model turned another way keeps it): a compact antenna,
    # a mast and a dish reach as far, but they're three blocks, not three looks of one
    if int(np.prod(a.get("size") or (1,))) != int(np.prod(b.get("size") or (1,))):
        return False
    if mod_of(old) or mod_of(new):
        return True
    # between the game's own styles, also the game's variant group, and no cargo furniture (lockers, bookshelves,
    # weapon racks and terminals are containers too)
    ga, gb = (lb.get(old) or {}).get("variant_group"), (lb.get(new) or {}).get("variant_group")
    return bool(ga) and ga == gb and t != "CargoContainer"


def swaps(key):
    """Every block `key` can be swapped for (another style of the same block), nearest name first."""
    global _BUCKETS
    if key in _SWAPS:
        return _SWAPS[key]
    if _BUCKETS is None:
        _BUCKETS = collections.defaultdict(list)
        for k, d in _defs().items():
            if k in _lib() and not k.startswith("_"):
                _BUCKETS[(k.split("/")[0], d.get("cube_size"))].append(k)
    d = _defs().get(key) or {}
    cands = [k for k in _BUCKETS.get((key.split("/")[0], d.get("cube_size")), [])
             if swappable(key, k)]
    sub = key.split("/", 1)[1]
    cands.sort(key=lambda k: (-any(w in k for w in PREFER),
                              -difflib.SequenceMatcher(None, sub, k.split("/", 1)[1]).ratio(), k))
    _SWAPS[key] = cands
    return cands


def styles():
    """The style sets a block can be swapped into: base, each DLC and each added mod with such a block."""
    count = collections.Counter()
    for k in _lib():
        if k in _defs():
            for x in swaps(k):
                count[style_of(x)] += 1
    order = [d["id"] for d in dlcs()]
    rank = lambda s: (s.startswith("mod:"), order.index(s) if s in order else 99, s)
    return [{"id": "base", "name": name_of("base"), "blocks": count["base"]}] + [
        {"id": s, "name": name_of(s), "blocks": n} for s, n in sorted(count.items(), key=lambda kv: rank(kv[0]))
        if s != "base"]


# the style layers, broad to specific: the most specific one set wins (like the palette's layers)
LEVELS = ("global", "class", "size", "grid", "family", "purpose", "type", "block")
GRID_ROLES = ("main", "module", "docked")        # the main grid, sub-grids on joints, docked craft


class Prefs:
    """A build's block preferences:
      {"dlcs": "all" | [allowed DLC ids],
       "style": {"global": style,                           the whole design
                 "class": {class: style},                   e.g. {"station": "HeavyIndustry"} (for fleets: per class)
                 "size": {"Large" | "Small": style},        per grid size
                 "grid": {"main" | "module" | "docked": style},   per grid role
                 "family": {family: style},                 e.g. {"thrusters": "SparksOfTheFuture"}
                 "purpose": {purpose: style},               the catalogue's purposes, e.g. {"thrust: hydrogen": ...}
                 "type": {TypeId: style},                   e.g. {"Thrust": ...}
                 "block": {"Type/Subtype": style}}}         one block
    A style is "source" (each block keeps its own), "base", a DLC id or "mod:<name>". A plain string for "style" is
    the global layer; "families" (the first form) is the family layer. design: the design being built (its class,
    and each grid's size and role)."""

    def __init__(self, spec=None, design=None):
        spec = spec or {}
        d = spec.get("dlcs", "all")
        self.dlcs = None if d in (None, "all") else set(d)
        style = spec.get("style") or {}
        if isinstance(style, str):
            style = {"global": style}
        self.layers = {lv: {} for lv in LEVELS if lv != "global"}
        for lv, v in style.items():
            if lv != "global" and lv in self.layers:
                self.layers[lv].update({k: x for k, x in (v or {}).items() if x and x != "default"})
        self.layers["family"].update({k: x for k, x in (spec.get("families") or {}).items() if x and x != "default"})
        self.global_ = style.get("global") or "source"
        self.design_class = (design or {}).get("class")
        self.grid_of = {g["index"]: ("Large" if g["size"] == "large" else "Small", g["role"])
                        for g in (design or {}).get("grids", [])}

    def spec(self):
        """The canonical form (a build's tag hashes it); None when everything is the default."""
        layers = {lv: dict(sorted(v.items())) for lv, v in self.layers.items() if v}
        if self.dlcs is None and self.global_ == "source" and not layers:
            return None
        return {"dlcs": "all" if self.dlcs is None else sorted(self.dlcs),
                "style": dict({"global": self.global_}, **layers)}

    def allowed_dlc(self, dlc):
        return self.dlcs is None or dlc in self.dlcs

    def allowed(self, key):
        return all(self.allowed_dlc(x) for x in dlcs_of(key))

    def skin_ok(self, skin):
        d = skin_dlc(skin)
        return self.dlcs is None or d is None or d in self.dlcs

    def wanted(self, key, grid=None):
        """The style the layers want for a block (on grid index `grid`), and the layer that set it."""
        e = _lib().get(key) or {}
        size, role = self.grid_of.get(grid, (e.get("grid"), None))
        L = self.layers
        for lv, k in (("block", key), ("type", key.split("/")[0])):
            if k in L[lv]:
                return L[lv][k], lv
        for p in e.get("purposes") or ():
            if p in L["purpose"]:
                return L["purpose"][p], "purpose"
        for lv, k in (("family", e.get("family")), ("grid", role), ("size", size), ("class", self.design_class)):
            if k in L[lv]:
                return L[lv][k], lv
        return self.global_, "global"

    def choose(self, key, grid=None):
        """The block to use for `key` (on grid index `grid`): itself, or another style of it the layers want; None
        when neither it nor any other style of it is allowed."""
        ok = [k for k in [key] + swaps(key) if self.allowed(k)]
        if not ok:
            return None
        want = self.wanted(key, grid)[0]
        if want != "source":
            if want == style_of(key) and key in ok:
                return key
            hit = [k for k in ok if style_of(k) == want]
            if hit:
                return hit[0]
        if key in ok:
            return key
        return min(ok, key=lambda k: (style_of(k) != "base", ok.index(k)))


# what a look's model turns, slides or gives off, saved with the block by name. The game makes a block's own anew where
# none is saved (EntityContainers.sbc, ForceCreate); one the block doesn't have stops it loading the grid
LOOK_PARTS = {"MyObjectBuilder_%sComponent" % p for p in (
    "RotatingSubpart", "RandomMovementSubpart", "ReciprocatingSubpart", "MaintenancePanel", "ParticleEntity",
    "MissileLauncherHatch", "AnimationSpeed")}


def rename(e, new_key):
    """A saved block (its XML element) as another block of its type, without the old look's parts."""
    e.find("SubtypeName").text = new_key.split("/", 1)[1]
    parts = e.find("ComponentContainer/Components")
    for p in list(parts) if parts is not None else ():
        c = p.find("Component")
        if c is not None and c.get("{http://www.w3.org/2001/XMLSchema-instance}type") in LOOK_PARTS:
            parts.remove(p)


def _swap_xml(xml, new_key):
    e = ET.fromstring(xml)
    rename(e, new_key)
    return ET.tostring(e, encoding="unicode")


def _drop_skin(xml):
    e = ET.fromstring(xml)
    s = e.find("SkinSubtypeId")
    if s is not None:
        e.remove(s)
    return ET.tostring(e, encoding="unicode")


def same_geometry(old, new):
    """The same size and conveyor ports: the swap is its subtype alone (the model's frame taken as the same)."""
    a, b = _defs().get(old) or {}, _defs().get(new) or {}
    return a.get("size") == b.get("size") and _ports(old) == _ports(new)


def apply(design, placed, ctx, prefs, fidelity_of, generated=frozenset(), auto=()):
    """Restyle and filter the placed blocks: the preferred style where the block's stage allows swaps (or the engine
    generated it), and nothing a disallowed DLC gates. A swap of the same geometry changes the subtype; one that
    changes size, conveyor ports or facing is fitted where the block stands (stages/restyle.py). What can't be
    changed pauses: the report names the blocks, what's in the way, and the knobs that would release it
    (auto "most": take the swaps that fit, keep the rest in their own style)."""
    from .stages.adjust import TargetsUnmet, tier
    if prefs.spec() is None:
        return
    generated = set(generated)
    restyled, skins = collections.Counter(), collections.Counter()
    held = collections.Counter()                     # restyles the keep tier held back: {stage: n}
    blocked = collections.defaultdict(collections.Counter)    # {stage: {key: n}} disallowed and kept
    stuck = collections.Counter()                    # disallowed with no allowed style: {key: n}
    stuck_skins = collections.Counter()
    fits = []                                        # (anchor, new key): swaps that change the geometry
    for stage, blocks in placed.items():
        for i, a in enumerate(blocks):
            free = (id(a) in generated or tier(fidelity_of(a.get("stage", stage), a.get("grid"))) != "keep") and not a.get("manual")
            key, xml = a["key"], a["xml"]
            m = SKIN.search(xml)
            if m and not prefs.skin_ok(m.group(1)):
                if free:
                    xml = _drop_skin(xml)
                    skins[m.group(1)] += 1
                else:
                    stuck_skins[(a.get("stage", stage), m.group(1))] += 1
            new = prefs.choose(key, a.get("grid"))
            later = None
            if new is None:
                stuck[key] += 1
            elif new != key:
                if not free:
                    if prefs.allowed(key):
                        held[a.get("stage", stage)] += 1
                    else:
                        blocked[a.get("stage", stage)][key] += 1
                elif same_geometry(key, new):
                    key, xml = new, _swap_xml(xml, new)
                    restyled[(a["key"], new)] += 1
                else:
                    later = new
            if xml is not a["xml"]:
                c = dict(a, key=key, xml=xml)                  # a copy: kept anchors are the design's own
                if id(a) in generated:
                    generated.add(id(c))
                blocks[i] = a = c
            if later:
                fits.append((a, later))
    unfit = []                                       # (line, stages, dlc-required)
    if fits:
        from .stages import restyle
        main = next(g["index"] for g in design["grids"] if g["role"] == "main")
        sw = restyle.Swapper(design, placed, ctx, fidelity_of, generated)
        for a, new in sorted(fits, key=lambda x: (x[0]["key"], x[0]["grid"], tuple(x[0]["min"]))):
            if a["grid"] != main:
                unfit.append(("%s on a sub-grid -> %s: a swap that changes the block's size, ports or facing is "
                              "fitted on the main grid only (sub-grids: not built yet)" % (
                                  a["key"].split("/", 1)[1], new.split("/", 1)[1]), set(), not prefs.allowed(a["key"])))
                continue
            r = sw.swap(a, new)
            if r is None:
                restyled[(a["key"], new)] += 1
            else:
                unfit.append((r[0], r[1], not prefs.allowed(a["key"])))
        pieces = sw.finish(placed)
        if sw.notes:
            ctx.setdefault("notes", []).append("blocks: %d swaps fitted where the block stood (%d moved or turned to fit)%s"
                                               % (sum(sw.notes.values()), sw.notes.get("moved", 0),
                                                  ", %d conveyor pieces rerouted" % pieces if pieces else ""))
    notes = ctx.setdefault("notes", [])
    changed = sum(n for (o, w), n in restyled.items() if not _same(_function(o), _function(w)))
    if changed:
        notes.append("blocks: %d restyles change what the block does (a mod's declared restyle): the targets step "
                     "measures the build after them" % changed)
    if restyled:
        by = collections.Counter()
        for (old, new), n in restyled.items():
            by[(style_of(old), style_of(new))] += n
        notes.append("blocks: %d restyled (%s)" % (sum(restyled.values()), ", ".join(
            "%d %s -> %s" % (n, name_of(o), name_of(w)) for (o, w), n in by.most_common())))
    if skins:
        notes.append("blocks: armour skins removed from %d blocks (%s: DLC not allowed)" % (
            sum(skins.values()), ", ".join(sorted(skins))))
    if held:
        notes.append("blocks: %d kept blocks left in their own style: %s at the keep tier (a stage fidelity below 0.95 "
                     "restyles them)" % (sum(held.values()), ", ".join("%s %d" % kv for kv in sorted(held.items()))))
    pref_unfit = [u for u in unfit if not u[2]]
    if pref_unfit and "most" in auto:
        notes.append("blocks: %d swaps didn't fit and keep their own style (--auto most): %s" % (
            len(pref_unfit), "; ".join(u[0] for u in pref_unfit[:6])))
        unfit = [u for u in unfit if u[2]]
    if not (blocked or stuck or stuck_skins or unfit):
        return
    lines, stages = [], {}
    if blocked or stuck or stuck_skins or any(u[2] for u in unfit):
        lines.append("blocks need DLCs the filter excludes:")
    for stage, keys in sorted(blocked.items()):
        stages[stage] = 0.9
        lines.append("  %s stage (keep tier): %s" % (stage, ", ".join(
            "%s x%d (%s)" % (k.split("/", 1)[1], n, ", ".join(dlcs_of(k))) for k, n in keys.most_common(8))))
    for (stage, skin), n in sorted(stuck_skins.items()):
        stages[stage] = 0.9
        lines.append("  %s stage (keep tier): armour skin %s on %d blocks (%s)" % (stage, skin, n, skin_dlc(skin)))
    if stuck:
        lines.append("  no allowed style of: %s" % ", ".join(
            "%s x%d (%s)" % (k.split("/", 1)[1], n, ", ".join(dlcs_of(k))) for k, n in stuck.most_common(8)))
    if unfit:
        lines.append("style swaps that don't fit where the block stands (what's in the way):")
        for line, st, _ in unfit[:12]:
            lines.append("  " + line)
            for k, v in st:
                stages[k] = min(stages.get(k, 1.0), v)
        if len(unfit) > 12:
            lines.append("  ... and %d more" % (len(unfit) - 12))
    fixes = []
    if blocked or stuck or stuck_skins or any(u[2] for u in unfit):
        fixes.append("allow those DLCs")
    if stages:
        fixes.append("release what's in the way or let the stages swap: %s" % " ".join(
            "--stage %s=%s" % kv for kv in sorted(stages.items())))
    if stuck:
        fixes.append("blocks with no allowed style need re-placing (not built yet)")
    if pref_unfit:
        fixes.append("keep those blocks' own style (a per-block or per-type style layer set to the source's)")
    opts = ["most"] if pref_unfit and "most" not in auto else []
    lines.append("you can: " + "; ".join(fixes) + ("; or apply an automatic adjustment:" if opts else "."))
    if opts:
        lines.append("  --auto most   take the swaps that fit; the rest keep their own style")
    allow = sorted({x for keys in blocked.values() for k in keys for x in dlcs_of(k) if not prefs.allowed_dlc(x)} |
                   {x for k in stuck for x in dlcs_of(k) if not prefs.allowed_dlc(x)} |
                   {skin_dlc(skin) for _, skin in stuck_skins})
    raise TargetsUnmet({"lines": lines, "unmet": [], "options": opts, "changes": 0, "allow": allow, "stages": stages})


def blueprint_dlcs(keys, before=()):
    """The blueprint's <DLC> list, as the game writes it: every DLC a block needs (the source's order kept)."""
    need = {x for k in keys for x in dlcs_of(k)}
    return [x for x in before if x in need] + sorted(need - set(before))
