"""Scores a generated blueprint against the reference, field by field.

  python verify.py <generated bp.sbc> <reference bp.sbc> [--show N] [--category C]

Both are parsed with bpdump (entity IDs become stable keys). The reference is then renamed, so
every "OFSV III" / "OFSV_III" reads "OFSV IIIa" / "OFSV_IIIa" (the owner's rule for the
replica's name). Every checked field is scored in one of these categories:

  blocks      each block present with the same type, subtype and orientation (keyed by grid and min)
  colour      paint (ColorMaskHSV) and skin
  names       CustomName
  settings    every other configured field of a block
  automation  toolbars, button captions, timer and event-controller setup
  state       stored state: charge, fill, piston travel, door and gear state, turret aim, ...
  inventory   inventory contents, checked against the loadout rules (loadouts.py) when present;
              the III's own contents must satisfy the same rules
  grids       grid names, sizes, flags, sub-grid poses relative to the main grid, groups
  caches      conveyor lines and oxygen rooms the game stores with the grid
  rules       (when the generator wrote a manifest.json beside the blueprint) every block placed
              on its own states why, and its rule's companion rules placed something

Not compared (they cannot or must not match, see notes/verify-exclusions.md): entity IDs (mapped
to keys), Owner and BuiltBy (the player's identity), NumberInGrid (the game's placement counter),
the main grid's world position, and the blueprint's author metadata (DisplayName, WorkshopId,
OwnerSteamId). Exit code 0 only when every checked field matches.
"""

import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))            # the repository root (generator/lib -> ../..)
sys.path.insert(0, HERE)
import bpdump  # noqa: E402

EXCLUDED = {"Owner", "BuiltBy", "NumberInGrid"}
# changes the owner made to the replica on purpose: (block type, field) -> why; listed, not failed
APPROVED = {("GravityGenerator", "FieldSize"): "the field reaches the stern catwalks (owner's rule, 2026-09-28)"}
NAMES = {"CustomName"}
AUTOMATION = {"Toolbar", "BuildToolbar", "OnLockedToolbar", "CustomButtonNames", "Delay", "Silent", "SelectedEvent",
              "SelectedBlocks", "Threshold", "ANDGate", "ConditionInvert", "AnyoneCanUse"}
STATE = {"CurrentStoredPower", "FilledRatio", "CurrentPosition", "OxygenLevel", "CurrOpening", "Open", "IsLocked",
         "CurrentProgress", "RemainingAmmo", "IsShooting", "IsShootingFromTerminal", "Elevation", "Rotation",
         "IsCountingDown", "CurrentTime", "Storage", "Capacity", "IsActive", "AttachedEntityId", "MasterToSlave",
         "GearPivotPosition", "OtherPivot", "FirstLockAttempt", "IsApproaching", "IsConnecting", "IsMaster",
         "MasterToSlaveGrid", "MasterToSlaveTransform", "TimeOfConnection", "Target", "PreviousControlledEntityId",
         "PreviousIdleRotationState", "Opening", "PilotRelativeWorld", "SelectedGunId", "PilotGunDefinition",
         "IsInFirstPersonView", "TargetData", "SteamId", "SerialId", "SteamUserId", "WardrobeUserId"}
NUM = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")


def rename(s):
    return re.sub(r"OFSV([ _])III(?![a-zA-Z])", r"OFSV\1IIIa", s) if isinstance(s, str) else s


def same(a, b):
    """Equal texts, or equal but for number formatting (relative tolerance 1e-5)."""
    if a == b:
        return True
    if a is None or b is None:
        return False
    if NUM.sub("#", a) != NUM.sub("#", b):
        return False
    for x, y in zip(NUM.findall(a), NUM.findall(b)):
        fx, fy = float(x), float(y)
        if abs(fx - fy) > 1e-5 * max(1.0, abs(fx), abs(fy)):
            return False
    return True


INV_RE = re.compile(r"(?:<Items>.*?</Items>|<Items />)<nextItemId>\d+</nextItemId>")


def split_inventory(text):
    """(component container without its inventory contents, the contents) of a ComponentContainer.
    The contents are the items and the inventory's item counter (nextItemId), which counts every
    item ever stowed, so it belongs with the items."""
    items = INV_RE.findall(text)
    rest = INV_RE.sub("<Items/>", text)
    return rest, "".join(items)


LINE_RE = re.compile(r'<StartPosition x="(-?\d+)" y="(-?\d+)" z="(-?\d+)" /><StartDirection>(\w+)</StartDirection>'
                     r'<EndPosition x="(-?\d+)" y="(-?\d+)" z="(-?\d+)" /><EndDirection>(\w+)</EndDirection>'
                     r'(<Sections />|<Sections>.*?</Sections>)<ConveyorLineType>(\w+)</ConveyorLineType>')
OPPOSITE = {"Forward": "Backward", "Backward": "Forward", "Left": "Right", "Right": "Left", "Up": "Down", "Down": "Up"}


def line_key(text):
    """A conveyor line as an undirected path: the line and its reverse are the same line (which end
    the game calls the start depends only on the order the blocks were built in)."""
    m = LINE_RE.search(text)
    if not m:
        return text
    a = (tuple(map(int, m.group(1, 2, 3))), m.group(4))
    b = (tuple(map(int, m.group(5, 6, 7))), m.group(8))
    secs = re.findall(r'<Section Direction="(\w+)" Length="(\d+)" />', m.group(9))
    rev = [(OPPOSITE[d], n) for d, n in reversed(secs)]
    return min((a, b, tuple(secs), m.group(10)), (b, a, tuple(rev), m.group(10)))


def category(tag):
    base = tag.split("#")[0]
    if base in NAMES:
        return "names"
    if base in AUTOMATION:
        return "automation"
    if base in STATE:
        return "state"
    return "settings"


class Score:
    def __init__(self):
        self.cats = {}
        self.diffs = []
        self.approved = []

    def add(self, cat, ok, what):
        m, n = self.cats.get(cat, (0, 0))
        self.cats[cat] = (m + (1 if ok else 0), n + 1)
        if not ok:
            self.diffs.append((cat, what))


def compare(gen, ref, loadouts=None):
    sc = Score()
    ref_grids = {g["label"]: g for g in ref["grids"]}
    gen_grids = {g["label"]: g for g in gen["grids"]}
    for label, rg in ref_grids.items():
        gg = gen_grids.get(label)
        sc.add("grids", gg is not None, "grid %s (%s) missing" % (label, rename(rg["name"])))
        if gg is None:
            for b in rg["blocks"]:
                sc.add("blocks", False, "%s %s missing (grid missing)" % (b["subtype"] or b["type"], b["key"]))
            continue
        sc.add("grids", same(gg["name"], rename(rg["name"])) or (re.fullmatch(r"Large Grid \d+", rg["name"]) and re.fullmatch(r"Large Grid \d+", gg["name"] or "")),
               "grid %s name %r, expected %r" % (label, gg["name"], rename(rg["name"])))
        sc.add("grids", gg["size"] == rg["size"], "grid %s size %s, expected %s" % (label, gg["size"], rg["size"]))
        for k, v in rg["header"].items():
            sc.add("grids", same(gg["header"].get(k), rename(v)), "grid %s %s: %s, expected %s" % (label, k, gg["header"].get(k), v))
        if label != "main":
            for k in ("pos", "fwd", "up"):
                ok = all(abs(a - b) < 0.01 for a, b in zip(gg["pose"][k], rg["pose"][k]))
                sc.add("grids", ok, "grid %s pose %s %s, expected %s" % (label, k, gg["pose"][k], rg["pose"][k]))
        rgroups = {rename(n): sorted(map(tuple, c)) for n, c in rg["groups"]}
        ggroups = {n: sorted(map(tuple, c)) for n, c in gg["groups"]}
        for n, cells in rgroups.items():
            sc.add("grids", ggroups.get(n) == cells, "grid %s group %r: %s, expected %s" % (label, n, ggroups.get(n), cells))
        for n in ggroups:
            if n not in rgroups:
                sc.add("grids", False, "grid %s extra group %r" % (label, n))
        for key in ("conveyor_lines", "oxygen_rooms"):
            r, g = rg[key] or [], gg[key] or []
            if key == "conveyor_lines":
                r, g = sorted(map(line_key, r)), sorted(map(line_key, g))
            else:
                r, g = sorted(r), sorted(g)
            sc.add("caches", r == g, "grid %s %s: %d entries, expected %d; %d differ" % (
                label, key, len(g), len(r), len(set(map(str, g)) ^ set(map(str, r)))))
        # blocks
        gb = {tuple(b["min"]) + (b["type"], b["subtype"]): b for b in gg["blocks"]}
        seen = set()
        for rb in rg["blocks"]:
            k = tuple(rb["min"]) + (rb["type"], rb["subtype"])
            b = gb.get(k)
            what = "%s %s %s" % (label, rb["subtype"] or rb["type"], tuple(rb["min"]))
            if b is None:
                sc.add("blocks", False, what + " missing")
                continue
            seen.add(k)
            sc.add("blocks", (b["fwd"], b["up"]) == (rb["fwd"], rb["up"]),
                   what + " orientation %s/%s, expected %s/%s" % (b["fwd"], b["up"], rb["fwd"], rb["up"]))
            sc.add("colour", b["color"] == rb["color"] or (b["color"] and rb["color"] and all(abs(x - y) < 1e-5 for x, y in zip(b["color"], rb["color"]))),
                   what + " colour %s, expected %s" % (b["color"], rb["color"]))
            for tag, rv in rb["fields"].items():
                base = tag.split("#")[0]
                if base in EXCLUDED:
                    continue
                gv = b["fields"].get(tag)
                rv = rename(rv)
                if base == "ComponentContainer":
                    rrest, ritems = split_inventory(rv)
                    grest, gitems = split_inventory(gv) if gv else (None, None)
                    sc.add("settings", same(grest, rrest), what + " ComponentContainer (non-inventory) differs")
                    if loadouts is not None:
                        ok, why = loadouts.check(b, gitems or "")
                        rok, rwhy = loadouts.check(rb, ritems, reference=True)
                        sc.add("inventory", ok and rok, what + " inventory: " + (why if not ok else "the III breaks the rule: " + rwhy))
                    else:
                        sc.add("inventory", same(gitems, ritems), what + " inventory differs")
                    continue
                if (rb["type"], base) in APPROVED and not same(gv, rv):
                    sc.approved.append("%s %s: %s (the III: %s) - %s" % (what, tag, gv, rv, APPROVED[(rb["type"], base)]))
                    continue
                sc.add(category(tag), same(gv, rv), what + " %s: %s, expected %s" % (tag, (gv or "(missing)")[:160], rv[:160]))
            for tag in b["fields"]:
                if tag not in rb["fields"] and tag.split("#")[0] not in EXCLUDED:
                    sc.add(category(tag), False, what + " extra field %s" % tag)
        for k, b in gb.items():
            if k not in seen:
                sc.add("blocks", False, "%s %s %s extra" % (label, b["subtype"] or b["type"], tuple(b["min"])))
    for label in gen_grids:
        if label not in ref_grids:
            sc.add("grids", False, "extra grid %s" % label)
    sc.add("grids", sorted(gen["meta"]["dlc"]) == sorted(ref["meta"]["dlc"]),
           "DLC list %s, expected %s" % (gen["meta"]["dlc"], ref["meta"]["dlc"]))
    sc.add("grids", gen["meta"]["subtype"] == rename(ref["meta"]["subtype"]),
           "blueprint name %r, expected %r" % (gen["meta"]["subtype"], rename(ref["meta"]["subtype"])))
    return sc


def check_manifest(sc, path):
    """The anti-cheat rules on the generator's manifest, when it wrote one: a block placed on its own
    states why, and the companion rules its rule names placed or configured something."""
    if not os.path.exists(path):
        return
    import json
    m = json.load(open(path, encoding="utf-8"))
    rules = m["rules"]
    for p in m["placements"]:
        what = "%s %s %s" % (p["grid"], p["key"], tuple(p["min"]))
        r = rules.get(p["rule"])
        sc.add("rules", r is not None, what + ": rule %r is not registered" % p["rule"])
        if p["how"] == "single":
            sc.add("rules", bool(p["why"]), what + ": placed on its own with no reason")
        for c in (r or {}).get("companions", []):
            sc.add("rules", c in rules and rules[c]["used"] > 0, what + ": companion rule %r of %r placed nothing" % (c, p["rule"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("generated")
    ap.add_argument("reference")
    ap.add_argument("--show", type=int, default=25)
    ap.add_argument("--category")
    a = ap.parse_args()
    loadouts = None
    try:
        import loadouts as lo            # the replica's inventory rules, when they exist
        loadouts = lo
    except ImportError:
        pass
    sc = compare(bpdump.load(a.generated), bpdump.load(a.reference), loadouts)
    check_manifest(sc, os.path.join(os.path.dirname(a.generated), "manifest.json"))
    total_m = total_n = 0
    for cat in ("blocks", "colour", "names", "settings", "automation", "state", "inventory", "grids", "caches", "rules"):
        m, n = sc.cats.get(cat, (0, 0))
        total_m += m
        total_n += n
        print("  %-11s %5d / %-5d %6.2f%%" % (cat, m, n, 100.0 * m / n if n else 100.0))
    print("  %-11s %5d / %-5d %6.2f%%" % ("TOTAL", total_m, total_n, 100.0 * total_m / total_n if total_n else 100.0))
    for x in sc.approved:
        print("  approved change: " + x)
    shown = [d for d in sc.diffs if not a.category or d[0] == a.category]
    for cat, what in shown[:a.show]:
        print("   [%s] %s" % (cat, what))
    if len(shown) > a.show:
        print("   ... %d more" % (len(shown) - a.show))
    sys.exit(0 if total_m == total_n else 1)


if __name__ == "__main__":
    main()
