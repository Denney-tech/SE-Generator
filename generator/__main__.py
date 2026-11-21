"""The generator's command line (every UI action has a headless command here).

  python -m generator serve [--port 8765] [--open] [--shared-instance] [--host 0.0.0.0]
                                                         the web UI; --shared-instance: every page (and the command
                                                         line) shares one state instead of each page its own
  python -m generator correct <source> [room INDEX LABEL | room INDEX --clear]
                                                         your corrections to a design's analysis (corrections.py)
  python -m generator shared [show <source>] [--json] [--settings FILE] [--copy DIR] [--clear-busy]
                                                         the shared instance: what's loaded, load a source in every
                                                         page, save its settings or its blueprint (shared.py)
  python -m generator info <source>                      a blueprint's grids and blocks
  python -m generator render <source> <out.png>          a headless render (the offline rasteriser)
  python -m generator shot <source> <out.png> [--zoom Z] [--space] [--detail N] [--tex N] [--gpu]
                                                         an in-game-look screenshot (the viewer, in a headless browser)
  python -m generator catalogue                          rebuild the block library (generator/data/blocks)
  python -m generator catalogue --add-mod <dir|workshop id> [--name N] [--dump FILE]
                                                         add a mod's blocks (read by SE Offline with the mod loaded)
  python -m generator suggest <Type/Subtype>             a modded block's suggested family and themes
  python -m generator analyse <source> [--json out]      reverse-engineer a blueprint (phase 1 analysis)
  python -m generator analyse --corpus [--only id,..]    every corpus and sample blueprint: build/generator/analysis/<id>.json
  python -m generator analyse --roomless [--only src,..] [--refresh]   the roomless corpus, apart (generator/roomless.py)
  python -m generator mods fetch <workshop id>            a Workshop blueprint and the mods it requires, downloaded
                                                         without subscribing and kept: source modded:<id> (mods.py)
  python -m generator mods show <workshop id | folder>   a mod's blocks as the generator reads them (families, unknown)
  python -m generator convert <file> [--out DIR]          any file with grids (prefab, .sbcB5, .bin, folder) as blueprints
  python -m generator gamedata refresh|check             the game's prefabs and world grids as blueprints (build/game)
  python -m generator reproduce <source> [--fidelity F] [--stage S=F] [--target T=SPEC] [--no-symmetry] [--auto OPT] [--no-check]
                                  [--dlcs all|none|owned|ID,..] [--style source|base|DLC|mod:NAME] [--style-at LAYER:NAME=STYLE]
                                  [--access LAYER:NAME=RULE] [--visibility LAYER:NAME=RULE] [--ceiling ZONE=N]
  python -m generator exposure <source>                  which blocks the walk reaches and which are seen, by type
  python -m generator rooms <source> | --corpus           rooms' walk, open air and ceiling heights (the ceiling knob's statistics)
                                                         extract its design, rebuild it, verify against the source
                                                         (and the game's check-bp): build/designs/<name>/
  python -m generator models [--lod N ...]               complete block models (subparts, materials) from the game install,
                                                         for the viewer: build/generator/models-lodN
  python -m generator calibrate [--write]                fit the analysis against the designs' titles (research/calibration.md)

A source is a path to a bp.sbc or prefab, 'corpus:<workshop id>', 'modded:<workshop id>' (mods fetch) or
'local:<blueprint folder>', or 'shared': the
blueprint a shared instance shows.
"""
import argparse
import json
import os
import sys

from . import blueprint, paths


def main():
    ap = argparse.ArgumentParser(prog="python -m generator")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--open", action="store_true")
    s.add_argument("--host", default="127.0.0.1",
                   help="the address to serve on: 127.0.0.1 (default) this computer only; 0.0.0.0 other computers on "
                        "its networks too (no sign-in: use on a network you trust, behind the firewall)")
    s.add_argument("--shared-instance", action="store_true",
                   help="one state for every page and the command line (shared.py); the default is a state a page")
    co = sub.add_parser("correct", help="the owner's corrections to a design's analysis (corrections.py)")
    co.add_argument("source")
    co.add_argument("what", nargs="?", choices=("room",))
    co.add_argument("index", nargs="?")
    co.add_argument("value", nargs="?")
    co.add_argument("--clear", action="store_true")
    sub.add_parser("doctor", help="check what the generator depends on: Space Engineers installed, Space Engineers "
                                  "Offline built (and the Workshop folder, for mods)")
    tu = sub.add_parser("tune", help="tune the analysis from the owner's corrections: a preview; --apply K=V, --reset [K]")
    tu.add_argument("--apply", metavar="KNOB=VALUE")
    tu.add_argument("--reset", nargs="?", const="", metavar="KNOB")
    tu.add_argument("--sample", type=int, default=12)
    dl = sub.add_parser("dlcs", help="the game's DLCs that gate blocks; owned: which this computer's Steam user owns, "
                                      "asked as the game asks (dlcowned.py; cached in build/, --refresh asks again)")
    dl.add_argument("action", nargs="?", choices=("owned",))
    dl.add_argument("--refresh", action="store_true")
    bd = sub.add_parser("blockdefs", help="read the installed game's block definitions (cached by their files); "
                                          "--check compares the computed airtightness with the stored dump")
    bd.add_argument("--check", action="store_true")
    sd = sub.add_parser("shared", help="the shared instance: what's loaded there; show SOURCE loads one in every page")
    sd.add_argument("action", nargs="?", choices=("show",))
    sd.add_argument("value", nargs="?", help="with show: the source")
    sd.add_argument("--room", type=int, help="with show: this room's zones selected, the rest cut away")
    sd.add_argument("--json", action="store_true", help="the whole state")
    sd.add_argument("--settings", metavar="FILE", help="write the panel's settings (replay runs them)")
    sd.add_argument("--copy", metavar="DIR", help="copy the shown blueprint there")
    sd.add_argument("--clear-busy", action="store_true", help="unmark a build as running (one that died)")
    i = sub.add_parser("info")
    i.add_argument("source")
    r = sub.add_parser("render")
    r.add_argument("source")
    r.add_argument("out")
    r.add_argument("--ppm", type=float, default=8)
    sh = sub.add_parser("shot", help="an in-game-look screenshot: the viewer in a headless browser (shot.py)")
    sh.add_argument("source")
    sh.add_argument("out")
    sh.add_argument("--zoom", type=float, default=1.0)
    sh.add_argument("--size", default="1600x1000")
    sh.add_argument("--space", action="store_true", help="the game's sky behind (else the studio)")
    sh.add_argument("--detail", type=int, default=0, choices=(0, 2, 3))
    sh.add_argument("--tex", type=int, default=512)
    sh.add_argument("--rooms", action="store_true", help="the analysis overlay too")
    sh.add_argument("--gpu", action="store_true", help="render on the GPU (else on the CPU, the same everywhere)")
    sh.add_argument("--view", help="where the camera looks from: front/back, left/right, top/bottom joined by '-', "
                                   "e.g. back-left-top (the default back-right-top)")
    rq = sub.add_parser("replay", help="rebuild a viewer build: an exported settings file, or the viewer's last")
    rq.add_argument("file", nargs="?", help="a settings .json (Export settings); default the viewer's last request "
                                            "(build/generator/viewer/last-request.json)")
    rq.add_argument("--check", action="store_true", help="run the game's check too")
    rq.add_argument("-v", "--verbose", action="count", default=0, help="trace: -v steps, -vv detail (build/generator/trace.log)")
    rq.add_argument("--trace-file", help="the trace's file (default build/generator/trace.log)")
    va = sub.add_parser("validate", help="check and repair a hand-edited blueprint against the one it was edited from")
    va.add_argument("base", help="the blueprint edits began from (a source: corpus:ID, file:PATH ...)")
    va.add_argument("edited", help="the edited one (build/generator/edits/.../bp.sbc, as a source)")
    va.add_argument("--apply", action="store_true", help="write the repaired blueprint too (its path printed)")
    cg = sub.add_parser("catalogue")
    cg.add_argument("--add-mod", help="a mod folder or Workshop id")
    cg.add_argument("--name", help="the mod's name in the library (default: its id)")
    cg.add_argument("--dump", help="an existing SE Offline dump-blocks-ext file with the mod loaded")
    sub.add_parser("convert", add_help=False)
    sub.add_parser("gamedata", add_help=False)
    rp = sub.add_parser("reproduce")
    rp.add_argument("source", nargs="?")
    rp.add_argument("--from-chain", metavar="CHAIN[:N]",
                    help="build from generation N (the last without N) of a generation chain "
                         "(build/generator/chains/CHAIN) instead of a source; the result becomes generation N+1, and "
                         "the generations after N are dropped")
    rp.add_argument("--chain", action="store_true",
                    help="start a generation chain from the source: the result is its generation 1")
    rp.add_argument("--fidelity", type=float, default=1.0)
    rp.add_argument("--seed", type=int, default=1)
    rp.add_argument("--no-check", action="store_true")
    rp.add_argument("--target", action="append", default=[], help="target=spec, e.g. accel.forward=x1.5, cargo=+20%%")
    rp.add_argument("--stage", action="append", default=[], help="stage=fidelity, e.g. placement=0.8")
    rp.add_argument("--no-symmetry", action="store_true")
    rp.add_argument("--stretch", help="lengthen the hull by repeating a cross-section: AT:CELLS, AT auto, a share "
                                      "of the length from the bow (0.5, 50%%) or a station; :moulded repairs what the cut "
                                      "breaks (walls, conveyor bridges) instead of refusing it (stretch.py); "
                                      ":moulded:fit[=N] grows up to N (4) more stations until no placement warns that "
                                      "it's off its preferred place")
    rp.add_argument("--grow", action="append", default=[], help="(repeatable: one compartment each) build a compartment onto the hull: FLOOR[:SIDE[:SYMMETRY[:TWIN[:ZONE[:HOW]]]]], SIDE "
                                   "auto, port, starboard, fore or aft; SYMMETRY auto, mirror or none; TWIN spare or "
                                   "match; ZONE the room it's for (galley, farm, quarters ...); HOW bolted (a room outside "
                                   "the hull) or hull (an airlock cut through the hull wall) (grow.py)")
    rp.add_argument("--keep", help="with --stretch or --grow: keep the original's ratios on the heavier hull, comma-"
                                   "separated: accel (thrust-to-weight every way), power, storage, h2, solar (panels "
                                   "per mass, in quads) -- the III branch's growth rules as knobs")
    rp.add_argument("--auto", action="append", default=[], help="an automatic adjustment a paused build offers")
    rp.add_argument("--bay", type=int, default=0,
                    help="grow the machinery bay by N cells: a moulded stretch at the best cut through machinery (dead "
                         "space for batteries, tanks, reactors), after any --stretch")
    rp.add_argument("--machinery-rooms", choices=("dead", "walls", "hidden", "both"),
                    help="machinery (batteries, tanks, reactors, cargo) with no dead space left: dead (none in rooms), "
                         "walls (against an engineering/production/cargo room's walls, off the walk), hidden (behind a "
                         "false wall there) or both (walls, then hidden: the default); each piece in a room warns")
    rp.add_argument("--vents", metavar="MODE",
                    help="air vents in rooms (adjust.vents): every, min=N (every room of N cells or more), main (the "
                         "largest room only) or none (none outside the airlocks); unset: as the design")
    rp.add_argument("--airlock-vents", choices=("each", "none"),
                    help="every airlock its own vent (it cycles the airlock), or none; unset: as the design")
    rp.add_argument("-v", "--verbose", action="count", default=0,
                    help="trace the build step by step to build/generator/trace.log (and the console): -v steps, -vv detail")
    rp.add_argument("--trace-file", help="the trace's file (default build/generator/trace.log)")
    rp.add_argument("--sun-wings", type=int, default=0,
                    help="N: sun rows may hang outward past the hull's sides by up to N cells, edge to edge in their "
                         "own plane (the IIIc's widened decks); 0 off")
    rp.add_argument("--sun-wing-ends", choices=("square", "angled", "stepped"),
                    help="a wing's ends: square (straight), angled (corner panels cut them on the diagonal, as the "
                         "IIIc's) or stepped (each column farther out a panel shorter at each end: a curved taper)")
    rp.add_argument("--sun-zone", action="append", default=[],
                    help="NAME=WEIGHT: a sun zone's share of additions (zones: the design's sun block clusters, named "
                         "SURFACE-SIDE, e.g. top-left, bottom-right; all for every zone); 1 its share, 0 none, 2 twice")
    rp.add_argument("--sun-surfaces", action="append", default=[],
                    help="KIND=SURFACE[+SURFACE]: where a kind of sun block may be added (KIND solar, algae, oxygen or "
                         "all; SURFACE top, bottom, sides, ends), e.g. solar=top")
    rp.add_argument("--sun-place", action="append", default=[],
                    help="KIND=PLACE[+PLACE]: where a kind of sun block goes first (KIND solar, algae, oxygen or all; "
                         "PLACE neck (the hull's waist: stations narrower than the hull fore and aft of them), top, "
                         "bottom, sides, ends, flanges (on top or underneath in the hull's two outermost columns); "
                         "the first preferred, the rest after, any other place last; not-PLACE never there), e.g. "
                         "algae=neck+sides, solar=flanges+not-neck")
    rp.add_argument("--sun-edges", action="append", default=[],
                    help="KIND=take: a sun block may take the hull's edge pieces it overlaps (a chamfer's slope or "
                         "corner on the outside, no room's air beside it), e.g. algae=take")
    rp.add_argument("--conveyor-pieces", nargs="+", default=None, metavar="CTX=SET",
                    help="the pieces conveyor routes end as, by where each runs: hull (in the hull's armour), inside "
                         "(within the hull; a piece beside a room's air is its wall, floor or ceiling and takes the "
                         "hull's set), outside (open space outside the hull). Sets: source (the routing style's, the "
                         "default), junction (the full junction), reinforced (the reinforced conveyor tubes: straight, "
                         "curved, T, where every face toward a room's air seals; a junction where none can), "
                         "industrial (the heavy industry pipes, large grid: straight, corner, T, cross, junction; "
                         "inside and outside only). E.g. --conveyor-pieces hull=reinforced inside=industrial "
                         "outside=industrial; one SET alone sets all three (reinforced: the tubes everywhere)")
    rp.add_argument("--sun-point", action="append", default=[],
                    help="KIND=out|along: a long sun block (a farm) lies with its length pointing out from the hull's "
                         "side, or along the ship")
    rp.add_argument("--airlock-tank", action="store_true",
                    help="an added airlock's air vent takes an oxygen tank of its own, on a conveyor network apart from "
                         "the ship's (else the vent joins the ship's conveyors)")
    rp.add_argument("--airlock-automation", choices=("none", "cycle", "interlock"),
                    help="an added airlock's automation: none (doors by hand), cycle (a sensor closes the doors and "
                         "toggles the vent; the vent opens the inner door when the room is full, the outer when it's "
                         "empty), interlock (default: cycle, and two event controllers so both doors are never open)")
    rp.add_argument("--symmetry", action="append", default=[],
                    help="GROUP=mirror|none: mirroring by kind of addition (rooms: furnishings, sun, thrust, machinery, "
                         "mounts); rooms default to none (one lopsided room), the rest follow --no-symmetry's master")
    rp.add_argument("--replace", action="append", default=[],
                    help="KIND=KEY: the design's machines of a kind (refineries, assemblers, h2, cargo ...) taken out and "
                         "the same capacity placed again as that block, a production zone first for refineries and "
                         "assemblers; e.g. refineries=Refinery/LargeRefineryIndustrial")
    rp.add_argument("--relocate", action="append", default=[],
                    help="TARGET: the design's pieces of a furnishing target (not in cabins or already in their zone) "
                         "taken out and placed again, their zone first, e.g. beds into a new deck's quarters "
                         "(the owner, round 8)")
    rp.add_argument("--mix", action="append", default=[],
                    help="TARGET=KEY+KEY...: a target's pieces dealt from these blocks in turn (furnish.mix_cycle), e.g. "
                         "\"cryo pods=CryoChamber/LargeBlockCryoChamber+CryoChamber/LargeBlockCryoRoom\"")
    rp.add_argument("--upgrades", action="append", default=[],
                    help="FAMILY=MOD[:SHARE]+...: upgrade modules on every upgrade port of the refineries, assemblers "
                         "or all, the kinds (productivity, effectiveness, energy) dealt out by their shares (stages/"
                         "upgrades.py); e.g. refineries=effectiveness+productivity")
    rp.add_argument("--decks", type=int, help="whole new decks on top, under the roof (decks.py: a floor layer and a "
                                               "cell of room each, the way up by stairs or a ladder shaft); with a "
                                               "stretch they're added after it")
    rp.add_argument("--ships", type=int, help="the ship complement: keep the N largest docked craft (the rest removed "
                                                "with their grids; more ships come with Phase 5)")
    rp.add_argument("--remove-ship", action="append", default=[], help="a docked craft's grid index to remove")
    rp.add_argument("--ship-name", action="append", default=[], help="G=NAME: rename a docked craft")
    rp.add_argument("--crew", action="append", default=[], help="N[:TIER] (or grid:G=N[:TIER], a docked craft's): the crew to house, TIER cockpit only, cryo, standard (default: a bed and "
                                   "a cryo pod each, a toilet and shower per 4, a galley per 8, a medbay) or cabins; "
                                   "its facilities become targets (passes/berthing.TIERS)")
    rp.add_argument("--passengers", action="append", default=[], help="N[:TIER] (or grid:G=N[:TIER]): passengers to house, TIER none, cryo transport, basic transport "
                                         "(default) or luxury; their facilities become targets")
    rp.add_argument("--mirror", action="append", default=[],
                    help="AXIS=on|off[@PLANE]: this build's mirroring on an axis of the main grid, over the design's "
                         "saved settings (build mode's Mirror panel): off makes additions one-sided, @PLANE moves the "
                         "plane (a cell coordinate). The generator pairs across the left-right axis")
    rp.add_argument("--machinery-hosts", help="the rooms machinery may stand in, comma-separated labels (default "
                                              "engineering,production,cargo,refinery,workshop,hangar,storage; hall, "
                                              "passage, quarters ... too)")
    rp.add_argument("--production-rows", action="append", default=[], metavar="SIDE.KIND=A..B",
                    help="the stations a production room's machine stands on (stages/production.py): SIDE port or "
                         "starboard, KIND refinery or assembler; e.g. port.assembler=-8..-7 (several)")
    rp.add_argument("--irrigation", choices=("hidden", "visible"),
                    help="where an added irrigation system goes: hidden (the default: as machinery, in engineering or "
                         "the hull's dead space) or visible (furnished where the farm plots go, the plots on top of it)")
    rp.add_argument("--conveyor-outside", choices=("never", "avoid", "allow"),
                    help="conveyor runs over the hull's outside: never, avoid (inside first; outside with a warning where "
                         "no inside route is found) or allow (normal: bases joining structures, side modules); the "
                         "default is avoid for ships and rovers, allow for stations and bases")
    rp.add_argument("--thrust-fill", action="append", default=[],
                    help="DIR=TYPE[+TYPE]: the thruster types an acceleration target scales in a direction (DIR: forward, "
                         "back, left, right, up, down or all; TYPE: ion, hydrogen, atmospheric, tried in order); the "
                         "default is the direction's own dominant type. Pin a type's count with --target "
                         "\"thrusters.DIR.TYPE==N\" (exactly N; the fill makes up the rest)")
    rp.add_argument("--bank", action="append", default=[],
                    help="DIR[.TYPE][:FIELD=VALUE]...: the thrusters pushing DIR (or all) as banks, those within a cell "
                         "of each other (split=type, or a .TYPE entry: one bank a thruster type); each thruster a "
                         "target adds goes beside a bank's own, in its nozzle plane, keeping its shape (shape=keep: "
                         "the design's own: a row lengthens, a rectangle fills its box then adds a row; linear, rect, "
                         "square; cluster: anywhere beside), at most max=N a bank, mirror=yes|no. size=WxH gives a "
                         "type's bank its place across the flame axis (W the horizontal way, H up), grown toward "
                         "grow=out|in|up|down or beside=TYPE@out|... another bank's place; its own outside it move "
                         "in. cover: armour around the banks' open sides up to the outer nozzle plane, faired into the hull's shapes "
                         "(cover=cubes: plain cubes). odd=down|up|"
                         "single: a mirrored bank one short (default down, warned). Where no bank has room, the row "
                         "rule places the rest and warns. E.g. --bank forward.ion:size=2x3:grow=out --bank "
                         "forward.hydrogen:size=1x3:beside=ion@out --bank forward:cover")
    rp.add_argument("--dlcs", help="DLCs the build may use: all (default), none, owned (those this computer's Steam "
                                   "user owns: python -m generator dlcs owned), or a comma-separated list of ids")
    rp.add_argument("--style", help="the global block style: source (default), base, a DLC id or mod:NAME")
    rp.add_argument("--access", action="append", default=[],
                    help="placement rule, global=RULE or LAYER:NAME=RULE; RULE: any|pathable|hidden[:COUNT][/REST][!], "
                         "e.g. type:Assembler=pathable:1/hidden")
    rp.add_argument("--visibility", action="append", default=[],
                    help="placement rule (the fallback), e.g. style:dlc=visible! (the default), global=visible")
    rp.add_argument("--ceiling", action="append", default=[],
                    help="rooms' open air kept over the walk: global=N or ZONE=N (cells; 'source': as built), e.g. hangar=4")
    ex = sub.add_parser("exposure")
    ex.add_argument("source")
    ro = sub.add_parser("rooms")
    ro.add_argument("source", nargs="?")
    ro.add_argument("--corpus", action="store_true", help="every design: research/corpus/rooms.json, the ceiling statistics")
    ro.add_argument("--only", help="comma-separated sources (with --corpus)")
    rp.add_argument("--style-at", action="append", default=[],
                    help="a more specific style layer, LAYER:NAME=STYLE (layers: class, size, grid, family, purpose, "
                         "type, block), e.g. family:thrusters=SparksOfTheFuture, grid:docked=base")
    ca = sub.add_parser("calibrate")
    ca.add_argument("--write", action="store_true")
    sub.add_parser("kits", help="learn the zone kits from the corpus analyses (kits.py)")
    mo = sub.add_parser("models", help="dump complete block models from the game install for the viewer (meshpack.py)")
    mo.add_argument("--lod", type=int, action="append", help="detail levels (default 0, 2 and 3)")
    an = sub.add_parser("analyse")
    an.add_argument("source", nargs="?")
    an.add_argument("--json")
    an.add_argument("--corpus", action="store_true")
    an.add_argument("--only", help="comma-separated workshop ids (with --corpus)")
    an.add_argument("--roomless", action="store_true", help="the roomless corpus, apart (generator/roomless.py)")
    an.add_argument("--refresh", action="store_true", help="with --roomless: remake its list of sources")
    su = sub.add_parser("suggest")
    su.add_argument("key", help="a modded block's Type/Subtype")
    sk = sub.add_parser("sketch", help="a hull from drawings: a spec's orthographic views armoured as a blueprint "
                                       "(sketch.py); shown as local:<out> when written to the local blueprints")
    sk.add_argument("spec")
    sk.add_argument("out", help="the output folder (bp.sbc is written there)")
    if len(sys.argv) > 2 and sys.argv[1] == "survey":            # counts of functional blocks by category
        from . import survey
        return survey.main(sys.argv[2:])
    if len(sys.argv) > 2 and sys.argv[1] == "mods":
        from . import mods
        if sys.argv[2] == "fetch" and len(sys.argv) > 3:
            r = mods.fetch(sys.argv[3])
            print("blueprint: %s (source modded:%s)" % (r["blueprint"], sys.argv[3]))
            print("mods: %s" % (", ".join(r["mods"]) or "none"))
            if r["missing"]:
                print("missing: " + ", ".join(r["missing"]))
            return 0
        if sys.argv[2] == "show" and len(sys.argv) > 3:
            import collections
            defs_, lib_ = mods.library(sys.argv[3])
            if not lib_:
                print("error: no blocks read from mod %s (is it on this machine?)" % sys.argv[3], file=sys.stderr)
                return 1
            print("%d blocks: %s" % (len(lib_), ", ".join("%s %d" % kv for kv in collections.Counter(
                e["family"] for e in lib_.values()).most_common())))
            for k, e in sorted(lib_.items()):
                print("  %-60s %-18s %s" % (k, e["family"], e.get("unknown") or e.get("suggested") or ""))
            return 0
        print("usage: python -m generator mods fetch|show <id>", file=sys.stderr)
        return 2
    if len(sys.argv) > 1 and sys.argv[1] == "convert":
        from . import convert
        return convert.main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "gamedata":
        from . import gamedata
        sys.exit(gamedata.main(sys.argv[2:]))
    a = ap.parse_args()
    for name in ("source", "base", "edited"):              # 'shared': the blueprint a shared instance shows
        if getattr(a, name, None) == "shared":
            from . import shared
            try:
                setattr(a, name, shared.source())
            except ValueError as e:
                sys.exit("error: %s" % e)
            print("shared: %s" % getattr(a, name))
    if a.cmd == "serve":
        from . import server
        server.serve(a.port, a.open, a.shared_instance, a.host)
    elif a.cmd == "correct":
        from . import corrections
        sys.exit(corrections.main(a))
    elif a.cmd == "shared":
        from . import shared
        sys.exit(shared.main(a))
    elif a.cmd == "doctor":
        from . import doctor
        sys.exit(doctor.main())
    elif a.cmd == "tune":
        from . import tuning
        sys.exit(tuning.main((["--apply", a.apply] if a.apply else []) + (["--reset", a.reset] if a.reset else
                                                                          ["--reset"] if a.reset == "" else [])
                             + ["--sample", str(a.sample)]))
    elif a.cmd == "dlcs":
        from . import blockstyle
        if a.action == "owned":
            from . import dlcowned
            try:
                r = dlcowned.owned(a.refresh)
            except dlcowned.NotAvailable as e:
                sys.exit("error: " + str(e))
            gate = {d["id"]: d for d in blockstyle.dlcs()}
            print("checked %s%s" % (r["checked"], " (Steam couldn't be asked now: the last answer)" if r.get("stale") else ""))
            for i in r["owned"]:
                print("  owned      %-22s %s" % (i, gate[i]["name"] if i in gate else "(gates no block)"))
            for i in r["not_owned"]:
                print("  not owned  %-22s %s" % (i, gate[i]["name"] if i in gate else "(gates no block)"))
        else:
            for d in blockstyle.dlcs():
                print("  %-22s %-28s %4d blocks %3d skins" % (d["id"], d["name"], d["blocks"], d["skins"]))
    elif a.cmd == "blockdefs":
        from . import blockdefs
        sys.exit(blockdefs.main(["--check"] if a.check else []))
    elif a.cmd == "info":
        m = blueprint.read(blueprint.find(a.source))
        print("%s by %s: %d grids" % (m["name"], m["author"], len(m["grids"])))
        for g in m["grids"]:
            print("  %-30s %s grid, %s, %d blocks" % (g["name"][:30], "large" if g["size"] == 2.5 else "small",
                                                    "static" if g["static"] else "dynamic", len(g["blocks"])))
    elif a.cmd == "catalogue" and (a.add_mod or a.dump):
        from . import blockstyle, catalogue
        name, entries = catalogue.add_mod(a.add_mod, a.name, a.dump)
        from .analyze import model
        model._DEFS = model._LIB = None
        swaps = {k: blockstyle.swaps(k) for k in entries}
        print("%s: %d blocks added (generator/data/blocks/mods/%s.json; check the suggested families)" % (
            name, len(entries), name))
        print("  %d swap with another style of the same block:" % sum(1 for v in swaps.values() if v))
        for k, v in sorted(swaps.items()):
            if v:
                print("    %s <-> %s" % (k.split("/", 1)[1], ", ".join(x.split("/", 1)[1] or x for x in v[:4])))
    elif a.cmd == "catalogue":
        from . import catalogue
        lib = catalogue.build()
        print("%d blocks; %d in a game variant group, %d with game tags, %d with build-menu categories, %d with palette purposes"
              % (len(lib), sum(1 for e in lib.values() if e["variant_group"]), sum(1 for e in lib.values() if e["tags"]),
                 sum(1 for e in lib.values() if e["categories"]), sum(1 for e in lib.values() if e["purposes"])))
    elif a.cmd == "suggest":
        from . import catalogue
        print(json.dumps(catalogue.suggest(a.key), indent=1))
    elif a.cmd == "sketch":
        from . import sketch
        spec = sketch.load(a.spec)
        info = sketch.write(spec, a.out)
        print("%s: %d armour blocks, %d x %d x %d cells (across, up, along), hull fills %.0f%% of its box" % (
            os.path.join(a.out, "bp.sbc"), info["armour_blocks"], *info["cells"], 100 * info["fill"]))
        if info.get("interior"):
            from . import interior, paths
            import json as _json
            for line in interior.summary(info["interior"]):
                print(line)
            rd = os.path.join(paths.BUILD, "sketch", "interior")
            os.makedirs(rd, exist_ok=True)
            rp = os.path.join(rd, spec["name"].replace(":", "-") + ".json")
            pp = interior.render_plans(info["interior"], rp[:-5] + " plans.png")
            for k in [k for k in info["interior"] if k.startswith("_")]:
                info["interior"].pop(k)
            with open(rp, "w", encoding="utf-8") as fh:
                _json.dump(info["interior"], fh, indent=1)
            print("layout report: " + rp)
            if pp:
                print("deck plans: " + pp)
        from . import survey                                       # the block survey beside the blueprint
        sp = os.path.join(a.out, "survey.md")
        with open(sp, "w", encoding="utf-8") as fh:
            md = survey.survey([os.path.join(a.out, "bp.sbc")], [spec["name"]])
            secs = [(x["name"], x["y"][0], x["y"][1], (x.get("r") or [0, 1e9])[0], (x.get("r") or [0, 1e9])[1])
                    for x in (spec.get("interior") or {}).get("sections", [])]
            try:
                md += "\n" + survey.audits(os.path.join(a.out, "bp.sbc"), secs)
            except Exception as e:                                 # the audits never stop a build's survey
                md += "\n\n(audits failed: %s: %s)" % (type(e).__name__, e)
            fh.write(md + "\n")
        print("block survey: " + sp)
    elif a.cmd == "analyse":
        from . import report
        if a.roomless:
            from . import roomless
            roomless.run(only=a.only.split(",") if a.only else None, refresh=a.refresh)
        elif a.corpus:
            report.corpus(only=a.only.split(",") if a.only else None)
        elif a.source:
            r = report.one(a.source, a.json)
            print(report.text(r))
        else:
            ap.error("analyse needs a source or --corpus")
    elif a.cmd == "kits":
        from . import kits
        k = kits.learn()
        print("wrote %s and %s: %d zone kinds" % (kits.OUT_JSON, kits.OUT_MD, len(k)))
    elif a.cmd == "models":
        from . import meshpack
        meshpack.dump_models(tuple(a.lod) if a.lod else meshpack.LODS)
    elif a.cmd == "reproduce":
        from . import reproduce
        chain = None
        if a.from_chain:                                   # build from a chain's generation: the next one of it
            from . import chains
            cid, _, n = a.from_chain.partition(":")
            try:
                row = chains.gen(cid, int(n) if n else None)
            except ValueError as e:
                sys.exit("error: %s" % e)
            a.source, chain = row["src"], (cid, row["n"], chains.load(cid)["source"])
        elif a.chain:                                      # a new chain from the source
            chain = (None, 0, a.source)
        if not a.source:
            sys.exit("error: reproduce takes a source, or --from-chain CHAIN[:N]")
        sys.exit(reproduce.run(a.source, a.fidelity, a.seed, check=not a.no_check, chain=chain,
                               stage_fidelity={k: float(v) for k, v in (s.split("=", 1) for s in a.stage)},
                               targets=dict(t.split("=", 1) for t in a.target), symmetric=not a.no_symmetry,
                               auto=tuple(a.auto) + reproduce.thrust_fill_arg(a.thrust_fill) + reproduce.bank_arg(a.bank)
                               + reproduce.conveyor_outside_arg(a.conveyor_outside)
                               + reproduce.irrigation_arg(a.irrigation)
                               + __import__("generator.stages.production", fromlist=["rows_arg"]).rows_arg(a.production_rows)
                               + reproduce.machinery_rooms_arg(a.machinery_rooms)
                               + reproduce.vents_arg(a.vents, a.airlock_vents)
                               + reproduce.machinery_hosts_arg(a.machinery_hosts)
                               + reproduce.airlock_arg(a.airlock_tank, a.airlock_automation) + reproduce.symmetry_arg(a.symmetry) + reproduce.mirror_arg(a.mirror) + reproduce.complement_arg(a.crew, a.passengers) + __import__("generator.stages.upgrades", fromlist=["arg"]).arg(a.upgrades) + tuple("replace:" + x for x in a.replace) + tuple("mix:" + x for x in a.mix) + tuple("relocate:" + x for x in a.relocate) + reproduce.ships_arg(a.ships, a.remove_ship, a.ship_name) + reproduce.sun_wings_arg(a.sun_wings, a.sun_wing_ends, a.sun_surfaces, a.sun_place, a.sun_point, a.sun_edges) + reproduce.conveyor_pieces_arg(a.conveyor_pieces)
                               + reproduce.sun_zone_arg(a.sun_zone),
                               blocks=reproduce.blocks_arg(a.dlcs, a.style, a.style_at),
                               placement=reproduce.placement_arg(a.access, a.visibility, a.ceiling),
                               stretch=reproduce.with_decks(reproduce.with_bay(reproduce.stretch_arg(a.stretch), a.bay), a.decks),
                               grow=[reproduce.grow_arg(g) for g in a.grow] or None,
                               keep=tuple(x.strip() for x in a.keep.split(",")) if a.keep else (),
                               verbose=a.verbose, trace_file=a.trace_file))
    elif a.cmd == "exposure":
        from . import design as design_mod
        from .stages import exposure
        d, _ = design_mod.cached(a.source)
        m = exposure.measure(d)
        rules = exposure.Rules(None, d)
        print("%s: %d kinds of block the placement rules cover (main grid, as the source placed them)" % (d["name"], len(m)))
        print("  %-48s %5s %9s %8s %6s   %s" % ("block", "n", "pathable", "visible", "face", "default rules (access; visibility)"))
        for k, v in sorted(m.items(), key=lambda kv: (-kv[1]["n"], kv[0])):
            print("  %-48s %5d %9d %8d %6d   %s; %s" % (k[:48], v["n"], v["pathable"], v["visible"], v["face"],
                                                       rules.access(k).text(), rules.visibility(k).text()))
    elif a.cmd == "rooms":
        from .stages import space
        if a.corpus:
            sys.exit(space.corpus(a.only.split(",") if a.only else None))
        from . import design as design_mod
        d, _ = design_mod.cached(a.source)
        print("%s: rooms (walk cells, open-air cells, ceiling height over the walk in cells: median, min-max)" % d["name"])
        for r in space.stats(d):
            h = r["heights"]
            print("  %-14s walk %4d  open %5d  ceiling %4.1f  (%d-%d)" % (r["label"], r["walk"], r["open"], h["median"],
                                                                         h["min"], h["max"]))
    elif a.cmd == "calibrate":
        from . import calibrate
        calibrate.run(write=a.write)
    elif a.cmd == "validate":
        import json
        from . import edit, validate
        r = validate.validate(a.base, a.edited)
        for c in r["checks"]:
            print("%-7s %-9s %s" % (c.get("state", "ok" if c["ok"] else "problem"), c["name"], c["detail"]))
        print("%d repair edit%s" % (len(r["repairs"]), "" if len(r["repairs"]) == 1 else "s"))
        if a.apply and r["repairs"]:
            p, notes, _ = edit.apply(a.edited, r["repairs"])
            print("wrote", p)
            for n in notes:
                print("  " + n)
        raise SystemExit(0 if all(c["ok"] for c in r["checks"]) else 1)
    elif a.cmd == "replay":
        import json
        from . import paths
        f = a.file or os.path.join(paths.BUILD, "viewer", "last-request.json")
        if not os.path.exists(f):
            sys.stderr.write("error: no settings file at %s (Export settings in the viewer, or build there once)\n" % f)
            raise SystemExit(2)
        req = json.load(open(f, encoding="utf-8"))
        req = req.get("request", req)                     # an exported file wraps it with a note
        from . import reproduce
        kw = reproduce.from_request(req, check=a.check or bool(req.get("check")))
        src = kw.pop("src")
        kw.pop("check")
        print("replaying %s: %s" % (f, json.dumps(req)[:300]))
        raise SystemExit(reproduce.run(src, check=a.check or bool(req.get("check")), verbose=a.verbose,
                                       trace_file=a.trace_file, **kw))
    elif a.cmd == "shot":
        from . import shot
        w, h = (int(x) for x in a.size.lower().split("x"))
        print("wrote", shot.shot(a.source, a.out, zoom=a.zoom, size=(w, h), space=a.space, detail=a.detail, tex=a.tex,
                                 rooms=a.rooms, gpu=a.gpu, view=a.view))
    elif a.cmd == "render":
        from . import render
        render.render(blueprint.find(a.source), a.out, a.ppm)
        print("wrote", a.out)


if __name__ == "__main__":
    main()
