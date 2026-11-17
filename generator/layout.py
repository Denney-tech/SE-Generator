"""Layout rules as knobs (plan Step 3; the owner, 2026-10-03: "a layout decides which rooms may go in which areas ...
knobs with defaults per layout, not engine rules: a room placed against one still places, and the build warns with
the knob that would allow it").

  rules(report, allow=()) -> {kind: {"decks": [deck numbers], "from": "the design" | "the design and your knob" |
                                     "your knob", "any": bool}}
        the defaults are read off a design's analysis: each room and use kind, and the decks the design itself puts
        it on (plan.decks). allow: the knobs, "kind=any" or "kind=2" (that deck too), which only ever widen a rule.
  check(report, rules) -> [{"kind", "id", "deck", "allowed", "painted", "text", "fixes": [{"label", "allow"}]}]
        the rooms and use areas of an analysed ship (an edited one: its painted zones are use areas) that stand on a
        deck their kind's rule doesn't name. A kind the rules don't know has no rule, so no warning. Each warning
        carries the knobs that would allow it.

Nothing here stops a placement: it's a report. Build mode shows it for the ship as edited against its source's
rules (server /api/layout); the generator placing rooms by these rules comes with rooms relocated by a build.
"""


def parse_allow(items):
    """["galley=any", "quarters=2"] -> {"galley": "any", "quarters": {2}}."""
    out = {}
    for it in items or ():
        kind, _, val = str(it).partition("=")
        kind, val = kind.strip(), val.strip().lower()
        if not kind or not val:
            continue
        if val == "any":
            out[kind] = "any"
        elif out.get(kind) != "any":
            try:
                out.setdefault(kind, set()).add(int(val))
            except ValueError:
                continue
    return out


def rules(report, allow=()):
    knobs = parse_allow(allow)
    out = {}
    for d in ((report or {}).get("plan") or {}).get("decks") or []:
        for kind in d.get("kinds") or {}:
            out.setdefault(kind, {"decks": set(), "from": "the design", "any": False})["decks"].add(int(d["deck"]))
    for kind, val in knobs.items():
        r = out.setdefault(kind, {"decks": set(), "from": "your knob", "any": False})
        if r["from"] == "the design":
            r["from"] = "the design and your knob"
        if val == "any":
            r["any"] = True
        else:
            r["decks"] |= val
    return {k: {"decks": sorted(v["decks"]), "from": v["from"], "any": v["any"]} for k, v in sorted(out.items())}


def check(report, rules_, base=None):
    """base: the design the rules were read from. Its decks name the heights: an edited ship is analysed afresh, and
    a deck that lost its rooms may no longer be counted there, so each room and area is put on the base's deck at
    its height (a use area's cell; a room's lowest cell, when the report has its overlay)."""
    pl = (report or {}).get("plan") or {}
    deck_at = None
    levels = {int(d["deck"]): int(d["level"]) for d in ((base or {}).get("plan") or {}).get("decks") or []
              if d.get("level") is not None}
    if levels:
        from .analyze.model import DIRS
        up = DIRS[((base or {}).get("frame") or {}).get("up") or "Up"]

        def deck_at(cell):
            h = sum(int(round(cell[i])) * int(up[i]) for i in range(3))
            under = [d for d, lv in levels.items() if lv <= h]
            return max(under, key=lambda d: levels[d]) if under else min(levels, key=lambda d: levels[d])
    ov = (report or {}).get("overlay") or {}
    size = float(ov.get("cell") or 0) or None
    low = {}
    if deck_at and size:
        for x in ov.get("rooms") or []:
            if x.get("grid") is None and x.get("cells"):
                hgt = lambda c: sum(c[i] * int(up[i]) for i in range(3))
                c = [v / size for v in min(x["cells"], key=hgt)]
                if x.get("room") not in low or hgt(c) < hgt(low[x.get("room")]):     # (a room may be drawn in parts)
                    low[x.get("room")] = c
    rows = []
    for r in pl.get("rooms") or []:
        if r.get("kind") and r.get("deck") is not None:
            deck = deck_at(low[r["index"]]) if deck_at and r.get("index") in low else int(r["deck"])
            rows.append((r["kind"], r.get("id") or "room %s" % r.get("index"), deck, False))
    for z in pl.get("zones") or []:
        if z.get("kind") and z.get("deck") is not None:
            deck = deck_at(z["cell"]) if deck_at and z.get("cell") else int(z["deck"])
            rows.append((z["kind"], z.get("id") or z["kind"], deck, bool(z.get("painted"))))
    out, seen = [], set()
    for kind, name, deck, painted in rows:
        rule = rules_.get(kind)
        if rule is None or rule["any"] or deck in rule["decks"] or (kind, name, deck) in seen:
            continue
        seen.add((kind, name, deck))
        allowed = ", ".join(str(d) for d in rule["decks"]) or "none"
        out.append({"kind": kind, "id": name, "deck": deck, "allowed": rule["decks"], "painted": bool(painted),
                    "text": "%s (%s%s) is on deck %d; the layout keeps %s on deck%s %s" % (
                        name, kind, ", painted" if painted else "", deck, kind,
                        "" if len(rule["decks"]) == 1 else "s", allowed),
                    "fixes": [{"label": "Allow %s on deck %d" % (kind, deck), "allow": "%s=%d" % (kind, deck)},
                              {"label": "Allow %s on any deck" % kind, "allow": "%s=any" % kind}]})
    return sorted(out, key=lambda w: (w["deck"], w["kind"], w["id"]))
