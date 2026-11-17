"""Analysis reports: one blueprint as text, and the corpus pass.

  one(src, json_path=None)   analyse a source, optionally writing its report as JSON
  text(report)               a readable summary of one report
  corpus(only=None)          every corpus and sample blueprint -> build/generator/analysis/<id>.json (per-block
                             detail of other creators' work stays in build/, which git ignores), then
                             aggregate.build() writes the committed corpus summary
"""
import json
import os
import sys

from . import analyze, paths

OUT = os.path.join(paths.BUILD, "analysis")


def _default(o):
    try:
        import numpy as np
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.floating):
            return float(o)
        if isinstance(o, np.ndarray):
            return o.tolist()
    except ImportError:
        pass
    if isinstance(o, (set, tuple)):
        return list(o)
    raise TypeError(type(o))


def one(src, json_path=None):
    r = analyze.analyse(src)
    if json_path:
        os.makedirs(os.path.dirname(os.path.abspath(json_path)), exist_ok=True)
        json.dump(r, open(json_path, "w", encoding="utf-8"), indent=1, default=_default)
    return r


def text(r):
    L = ["%s (%s): %d grids, read and analysed in %.1f s" % (r["name"], r["src"], r["grids"], r["seconds"])]
    md = r.get("mods") or {}
    if md.get("ids"):
        L.append("  mods: %s; %d modded block kinds (%d blocks): %s" % (
            ", ".join(md["ids"]), len(md["kinds"]), sum(md["kinds"].values()),
            ", ".join("%s x%d" % kv for kv in md["families"].items())))
        if md.get("unknown"):
            L.append("    unknown kinds (what they do is their mod's; to identify later): %s" % "; ".join(
                "%s (%s)" % (u["key"], u["why"]) for u in md["unknown"][:8]))
    if r["unknown_blocks"]:
        L.append("  blocks the library doesn't know (modded): %s" % ", ".join("%s x%d" % kv for kv in r["unknown_blocks"].items()))
    for k, v in r["errors"].items():
        if not k.endswith("_trace"):
            L.append("  ERROR in %s: %s" % (k, v))
    ro = r.get("roles")
    if ro:
        cr = ro.get("crew_range") or {}
        L.append("  class %s, %s grid, %d blocks, crew %s; sub-class %s (fit %.2f)" % (
            ro["class"], ro["grid"], ro["blocks"],
            ("%s likely (%s)" % ("%d-%d" % (cr["low"], cr["high"]) if cr["high"] != cr["low"] else cr["low"], ", ".join(
                "%d %s" % (n, w if n == 1 else w + "s") for n, w in ((cr["beds"], "bed"), (cr["cryo"], "cryo pod"),
                                                                      (cr["stations"], "work station"),
                                                                      (cr["passengers"], "passenger seat")))))
             if cr else ro["crew"],
            ro["sub_class"]["name"], ro["sub_class"]["score"]))
        L.append("  roles: " + ", ".join("%s %.2f" % kv for kv in ro["roles"].items()))
    fr = r.get("frame")
    if fr:
        L.append("  frame: forward %s, up %s (%s); mirror across %s %.2f (score %.2f)" % (
            fr["forward"], fr["up"], fr["signal"], fr["left_right_axis"], fr["left_right_symmetry"]["plane"],
            fr["left_right_symmetry"]["score"]))
    from .analyze import stats as stats_mod
    L += stats_mod.text(r.get("stats"))
    hy = r.get("hypotheses") or []
    comp = {h["subject"]: h["value"] for h in hy if h["kind"] == "complement" and isinstance(h.get("value"), dict)
            and h.get("by") == "owner"}                       # (the owner's correction first, else the pass's)
    for h in hy:
        if h["kind"] == "complement" and isinstance(h.get("value"), dict):
            comp.setdefault(h["subject"], h["value"])
    if comp:                                   # the berthing pass: crew and passengers, and their berthing tiers
        cr_, px, cw = comp.get("crew") or {}, comp.get("passengers") or {}, comp.get("crewing") or {}
        L.append("  complement: %s; crew %s (%s: %s); passengers %s (%s%s)" % (
            cw.get("kind", "?"), cr_.get("count"), cr_.get("tier"), cr_.get("why", ""), px.get("count"), px.get("tier"),
            ": " + px["why"] if px.get("count") else ""))
        bb = (cr_.get("counts") or {}).get("beds by room")
        if bb:
            L.append("    beds by room: " + ", ".join("%s %d" % kv for kv in sorted(bb.items())))
    mir = [h for h in hy if h["kind"] == "mirror"]
    if mir:                                    # the mirroring pass: each axis, the skin apart from the inside
        L.append("  mirroring (skin / inside): " + "; ".join(
            "%s (%s) at %s m: %.0f %% / %.0f %%%s" % (h["subject"].upper(), h["value"]["role"] or "?", ("%g" % h["value"]["plane_m"]),
                                                   100 * h["value"]["skin"], 100 * h["value"]["inside"],
                                                   "" if h["value"]["mirrored"] else " (not mirrored)") for h in mir))
    ov = r.get("overview")
    if ov and ov.get("counts"):
        c, pr = ov["counts"], ov.get("priors") or {}
        L.append("  overview: %d docked craft, %d craft door%s, %d connector%s (%d on joints, %d landing); likely: %s" % (
            c.get("docked craft", 0), c.get("craft doors", 0), "" if c.get("craft doors") == 1 else "s",
            c.get("connectors", 0), "" if c.get("connectors") == 1 else "s", c.get("connectors on joints", 0),
            c.get("landing connectors", 0), ", ".join("%s %.2f" % kv for kv in pr.items())))
    inn = next((h for h in hy if h["kind"] == "interior"), None)
    if inn:                                    # what the circulation says of the design (passes/interior.py)
        L.append("  interior: %s (%s)" % (inn["value"], inn["evidence"][0]))
    cap =[h for h in hy if h["kind"] == "capacity"]
    conn = [h for h in hy if h["kind"] == "connector"]
    if conn:                                   # the connectors pass: each one's purpose, and what the design could hold
        import collections
        n = collections.Counter(h["value"] for h in conn)
        L.append("  connectors: %s%s" % (", ".join("%d %s" % (v, k) for k, v in n.most_common()),
                                         "; " + cap[0]["evidence"][0] if cap else ""))
    pl = r.get("plan")
    if pl:                                     # the plan: rooms; uses, systems, circulation, banks (they overlap and nest)
        zs = pl["zones"]
        groups = [z for z in zs if z["level"] == "group"]
        n = lambda t: sum(1 for z in zs if z["level"] == "zone" and z.get("type") == t)
        L.append("  plan: %d room%s, %d use%s, %d system%s, %d circulation, %d group%s (%s)" % (
            len(pl["rooms"]), "s"[:len(pl["rooms"]) != 1], n("use"), "s"[:n("use") != 1], n("system"),
            "s"[:n("system") != 1], n("circulation"), len(groups), "s"[:len(groups) != 1],
            "; ".join("%s: %s" % (z["id"], ", ".join(z["members"])) for z in groups[:6]) or "none"))
        for z in zs:
            if z["level"] == "zone" and (z["why"].startswith("room ") or z["kind"].endswith(" controls") or z["kind"] == "automation"):
                L.append("    %s: %d blocks%s%s" % (z["id"], z["block_count"], "; " + z["why"] if z["why"] else "",
                                                   "; overlaps " + ", ".join(z["overlaps"][:5]) if z["overlaps"] else ""))
    if pl and pl.get("banks"):                    # banks: blocks of one kind standing together (passes/banks.py)
        import collections
        bk = pl["banks"]
        alike = collections.Counter("%s %s, %s" % (
            b["kind"].replace(" bank", ""), b["arrangement"], " + ".join("%d %s" % (n, t) for t, n in b["members"].items()))
            for b in bk if sum(b["members"].values()) > 1)
        singles = sum(1 for b in bk if sum(b["members"].values()) == 1)
        L.append("  banks (%d): " % len(bk) + "; ".join(k + (" (x%d)" % n if n > 1 else "") for k, n in alike.items())
                 + ("; %d single block%s" % (singles, "" if singles == 1 else "s") if singles else ""))
    ls = (pl or {}).get("life_support")
    if ls:                                        # the air: where the vents stand (the vent knobs' "as the design")
        L.append("  life support: %d vent%s; vents in %s (%s)" % (
            ls["vents"], "" if ls["vents"] == 1 else "s", ls["policy_text"],
            "no single --vents setting says it: leave --vents unset to keep it" if ls["policy"] == "some" else
            "as --vents %s" % ("min=%s" % ls["min_cells"] if ls["policy"] == "min" else ls["policy"])))
    if pl and pl.get("sections"):                 # the general arrangement: sections fore to aft, their levels
        L.append("  sections (bow to stern): " + "; ".join("%s [%s]" % (s["name"], ", ".join(
            "%s %g m" % (l["name"], l["metres"]) for l in reversed(s["levels"]))) for s in pl["sections"]))
    ci = (pl or {}).get("circulation") or {}
    if ci.get("summary"):                      # circulation: the navigable part, every walkable cell by kind
        sm = ci["summary"]
        L.append("  circulation: %d of %d walkable cells (%.0f %% vertical, %.0f %% outside, %.0f %% routes through rooms): %s" % (
            sm["circulation"], sm["walkable"], 100 * sm["vertical_share"], 100 * sm["exterior_share"], 100 * sm["route_share"],
            ", ".join("%s %d" % kv for kv in ci["cells"].items())))
    for lf in ci.get("lifts") or []:            # lifts (lifts.py): what they join
        L.append("  lift: %s, %s (%.0f deg from up), travel %g-%g %s%s; ends: rooms %s / %s%s" % (
            lf["name"] or "unnamed", lf["kind"], lf["angle"], lf["travel"][0], lf["travel"][1],
            "deg" if lf["kind"] == "arc" else "m",
            " (automated: its whole range)" if lf["automated"] else "", lf["ends"][0], lf["ends"][1],
            "" if lf["circulation"] else " (joins nothing: a mechanism only)"))
    rr = (pl or {}).get("role_rules") or {}
    if rr:                                     # the layout rules by deck role: each kind and the levels it stands on
        L.append("  rooms by deck role: " + "; ".join("%s: %s" % (k, ", ".join("%s x%d" % kv if kv[1] > 1 else kv[0]
                                                                              for kv in v.items()))
                                                    for k, v in list(rr.items())[:12]))
    if pl and pl.get("decks"):
        L.append("  decks (bottom up): " + "; ".join("%d: %s" % (d["deck"], ", ".join(
            "%s%s" % (k, " x%d" % n if n > 1 else "") for k, n in d["kinds"].items())) for d in pl["decks"]))
    rv = r.get("review") or []
    if rv:                                     # the refinement: what a prior or a correction should decide
        L.append("  to review (%d):" % len(rv))
        for x in rv[:10]:
            L.append("    %s: %s" % (x["why"], x["text"]))
        if len(rv) > 10:
            L.append("    ... %d more" % (len(rv) - 10))
    sh = r.get("shell")
    if sh:
        p, a = sh["profile"], sh["armour"]
        L.append("  hull: %d x %d x %d cells (L/W %.2f, L/H %.2f), fill %.2f, section %.2f, bow %.2f, stern %.2f" % (
            p["length"], p["width"], p["height"], p["length_width"], p["length_height"], p["fill"], p["section_fill"],
            p["bow"], p["stern"]))
        L.append("  armour: %d blocks (%.0f %% of the grid), heavy %.2f; mix %s; %d poses" % (
            a["blocks"], 100 * a["share"], a["heavy_share"], ", ".join("%s %.2f" % kv for kv in a["mix"].items()), a["poses"]))
    ai = r.get("air")
    lay = r.get("layout")
    if ai:
        L.append("  air: envelope %d cells, %d rooms (%d cells, %.0f %% of the envelope; %.0f %% of it sealed), %d pockets, %d doors" % (
            ai["envelope_cells"], len(ai["rooms"]), ai["room_cells"], 100 * ai["room_share"], 100 * ai["sealed_share"],
            ai["pockets"], len(ai["doors"])))
    if lay:
        def room(x):
            z = x.get("zones")
            return "%s%s (%d%s)" % (x["label"], " (%s)" % x["signage"] if x.get("signage") else "", x["cells"],
                                    ": " + ", ".join("%s %d" % kv for kv in list(z.items())[:5]) if z else "")
        L.append("  rooms: " + ", ".join(room(x) for x in sorted(lay["rooms"], key=lambda x: -x["cells"])[:12]))
        if lay.get("subgrids"):
            import collections
            L.append("  sub-grids (what the joints carry): " + ", ".join(
                "%s x%d" % kv for kv in collections.Counter(z["label"] for z in lay["subgrids"]).most_common()))
        if lay.get("craft_spaces"):
            L.append("  craft spaces (open to space): " + ", ".join(
                "%s (%d cells, %.0f %% open above, %d connectors%s)" % (
                    x["label"], x["cells"], 100 * x["open_above"], x["connectors"],
                    ", %d landing positions" % x["positions"] if x.get("positions") else "")
                for x in lay["craft_spaces"]))
        co = lay.get("connectors") or {}
        if co.get("purposes"):
            L.append("  connectors: " + ", ".join("%s %d" % kv for kv in co["purposes"].items()) + (
                "; unexplained (review): " + ", ".join("%s on grid %d at %s" % (x["subtype"], x["grid"], tuple(x["cell"]))
                                                     for x in co["unexplained"][:6]) if co.get("unexplained") else ""))
        if lay.get("machinery"):
            import collections
            L.append("  machinery (outside rooms): " + ", ".join(
                "%s x%d" % kv for kv in collections.Counter(z["label"] for z in lay["machinery"]).most_common()))
    w = r.get("walk")
    if w:
        if "skipped" in w:
            L.append("  walk: skipped, %s" % w["skipped"])
        else:
            st = w["starts"]
            L.append("  walk: %d cells reached from %d helm%s, %d entrance%s and %d spawn point%s%s%s; %d in-person blocks usable, %d not" % (
                w["reached_cells"], st["helms"], "" if st["helms"] == 1 else "s", st["entrances"], "" if st["entrances"] == 1 else "s",
                st["spawns"], "" if st["spawns"] == 1 else "s",
                ", %d ladder columns" % w["ladder_columns"] if w.get("ladder_columns") else "",
                ", turned upright (up is the grid's %s)" % w["turned"] if w.get("turned") else "",
                w["usable"], len(w["blocked"])))
    mo = r.get("modules")
    if mo and mo["modules"]:
        L.append("  modules: %s; joints %s%s" % (", ".join("%s x%d" % kv for kv in mo["kinds"].items()),
                                                 ", ".join("%s x%d" % kv for kv in mo["joints"].items()),
                                                 "; %d mixed-size" % mo["mixed"] if mo["mixed"] else ""))
    dk = (mo or {}).get("docked")
    if dk and (dk["count"] or dk["loose"]):
        L.append("  docked craft: %d (%s; %s%s)%s" % (
            dk["count"], ", ".join("%s x%d" % kv for kv in dk["methods"].items()) or "none held",
            ", ".join("%s x%d" % kv for kv in dk["classes"].items()) or "-",
            ", %s roles" % dk["roles"] if dk["roles"] else "",
            "; %d loose grids" % dk["loose"] if dk["loose"] else "") + ("; %d loose parts" % dk["parts"] if dk.get("parts") else ""))
    st = r.get("style")
    if st:
        pal = st["palette"]
        L.append("  palette: %d colours, %d cover 95 %%; armour %s" % (
            pal["colours"], pal["size"], ", ".join("%s %s %.2f" % (x["role"], x["name"], x["share"]) for x in pal["armour"])))
        own = [k for k, v in pal["purpose"].items() if v["uses"] == "own"]
        if own:
            L.append("  own colours by purpose: " + ", ".join("%s %s" % (k, pal["purpose"][k]["name"]) for k in own))
        L.append("  clutter: %d blocks, %s per room cell" % (st["clutter"]["blocks"], st["clutter"]["per_room_cell"]))
    ne = r.get("networks")
    if ne:
        c, au = ne["conveyors"], ne["automation"]
        L.append("  conveyors: %d networks (largest %d blocks), %d sorters, %d sections" % (
            len(c["networks"]), c["networks"][0]["blocks"] if c["networks"] else 0, len(c["sorters"]), len(c["sections"])))
        L.append("  doors: %d, %d entrances (to space or a leaky room), %d worked by sensors; airlocks: %s" % (
            au["doors"], au["entrances"], au["sensor_doors"],
            "; ".join("%d cells, %s, %d vents" % (x["cells"], "+".join(x["automation"]), x["vents"]) for x in au["airlocks"]) or "none"))
        for h in r.get("hypotheses") or []:            # what each airlock's automation is set to do (passes/automation.py)
            if h["kind"] == "airlock automation":
                v = h["value"]
                L.append("    airlock (room %s): %s; %d configured command%s%s%s" % (
                    h["subject"], ", ".join(v["works"]), v["commands"], "" if v["commands"] == 1 else "s",
                    " (%s)" % ", ".join("%d by %s" % (n, k) for k, n in v["triggers"].items()) if v["triggers"] else "",
                    "; events: " + ", ".join(v["events"]) if v["events"] else ""))
    sk = r.get("stock")
    if sk:
        L.append("  stock: %d of %d inventories hold items; %s" % (
            sk["stocked_blocks"], sk["inventory_blocks"], ", ".join(sorted(sk["categories"]))))
    return "\n".join(L)


def sources():
    """Every blueprint the corpus pass reads: the subscribed corpus, then the extra sample (when fetched), then the game
    set. Never the owner's local blueprints: the OFSV IV-VI and IIIa-e aren't the desired state and don't calibrate the
    generator (plan, Decisions: calibration data)."""
    out = [("corpus", b["id"]) for b in json.load(open(paths.CORPUS_SURVEY, encoding="utf-8"))["blueprints"]]
    if os.path.exists(paths.SAMPLE_LIST):
        for b in json.load(open(paths.SAMPLE_LIST, encoding="utf-8"))["blueprints"]:
            if os.path.exists(os.path.join(paths.SAMPLE, b["id"], "bp.sbc")):
                out.append(("sample", b["id"]))
    for b in game_designs():
        out.append(("game", b["src"].split(":", 1)[1]))
    return out


def game_designs():
    """The game set: prefabs the game spawns (cargo ships, encounters, respawn ships, stations ...) that are
    designs (gamedata.py). World-start grids and unspawned prefabs stay references, not corpus."""
    if not os.path.exists(paths.GAME_LIST):
        return []
    return [b for b in json.load(open(paths.GAME_LIST, encoding="utf-8"))["blueprints"]
            if b["source"] == "prefab" and b["kind"] == "design" and not b["categories"][0].startswith("unspawned")]


def out_name(kind, i):
    return (i if kind != "game" else "game-" + i.replace("/", "-")) + ".json"


def corpus(only=None):
    from . import aggregate
    ids = sources()
    if only:
        ids = [(k, i) for k, i in ids if i in only or k in only]
    os.makedirs(OUT, exist_ok=True)
    for kind, i in ids:
        try:
            r = one("%s:%s" % (kind, i), os.path.join(OUT, out_name(kind, i)))
            errs = [k for k in r["errors"] if not k.endswith("_trace")]
            print("%-12s %-34.34s %6.1f s %s" % (i, r["name"], r["seconds"], ("errors: " + ", ".join(errs)) if errs else ""))
        except Exception as e:           # noqa: BLE001 - an unreadable blueprint is reported, not fatal
            print("%-12s unreadable: %s" % (i, e), file=sys.stderr)
    if not only:
        aggregate.build()
