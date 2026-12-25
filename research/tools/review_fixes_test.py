"""The faults the code review of 2026-12-23 found, each as a check: a swap onto a longer block, ladder links through a
wall, the walk handed on after a visible irrigation, lines cut by a step on the built ship, backfill's speed, "#" in a
folder's name, folder names Windows refuses, temporary copies, a design kept past a change, an unread mod's library, a
mod's folder without data, a library kept past a change of the game,
tuning's values, quotes in a name, an airlock's tank and vent put by hand. Four builds, about three minutes.
Run from the repository's root: python research/tools/review_fixes_test.py WORKDIR"""
import glob
import json
import os
import shutil
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

sys.path.insert(0, ".")
from generator import blockdefs, blockstyle, convert, design, edit, meshpack, mods, reproduce, seoffline, tuning, verify  # noqa: E402
from generator.analyze import networks, walk  # noqa: E402
from generator.analyze.model import Model  # noqa: E402
from generator.lib import sebp, walkmodel  # noqa: E402
from generator.stages import furnish  # noqa: E402

work = os.path.abspath(sys.argv[1])
III = "corpus:3360816659"
AR = "CubeBlock/LargeBlockArmorBlock"
STAGES = {"placement": 0.8, "zoning": 0.9, "networks": 0.7}
fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)[:500]), flush=True)
    if not ok:
        fails.append(name)


def guarded(name, fn):
    """A check that raises has failed; the others still run."""
    try:
        fn()
    except Exception as e:                                # noqa: BLE001
        check(name, False, "%s: %s" % (type(e).__name__, e))


def ship(name, blocks, display=None):
    bp = sebp.Blueprint("t")
    g = bp.grid("t")
    for key, cell, fwd, up in blocks:
        g.place(key, cell, fwd, up)
    p = os.path.join(work, name, "bp.sbc")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(bp.to_xml(display or "t", "t"))
    return p


def doubled(path):
    seen, twice = set(), set()
    for b in Model("file:" + path).main.blocks:
        for c in b.cells():
            (twice if c in seen else seen).add(c)
    return sorted(twice)


def swap():
    p = ship("swap", [(AR, (x, 0, z), "Forward", "Up") for x in range(4) for z in range(5)]
             + [(AR, (1, 1, 0), "Forward", "Up"), ("Assembler/LargeAssembler", (1, 1, 1), "Forward", "Up")])
    out, notes, _ = edit.apply("file:" + p, [{"op": "move", "grid": 0, "at": [1, 1, 0], "by": [0, 0, 1]}])
    check("a swap onto a longer block leaves no two blocks in a cell", not doubled(out), doubled(out))
    check("... and the refusal is said", any("can't swap" in n for n in notes), notes)


def backfill():
    blocks = [(AR, (x, y, z), "Forward", "Up") for x in range(30) for y in range(12) for z in range(30)]
    p = ship("big", blocks)
    ats = [[x, 5, 5] for x in range(5, 15)]
    t = time.time()
    edit.apply("file:" + p, [{"op": "remove", "grid": 0, "ats": ats}])
    plain = time.time() - t
    t = time.time()
    out, _, _ = edit.apply("file:" + p, [{"op": "remove", "grid": 0, "ats": ats, "fill": True}])
    filled = time.time() - t
    check("backfill on a big grid takes about as long as the removal", filled < 3 * plain + 1, (plain, filled))
    check("... and fills the cells", len(Model("file:" + out).main.blocks) == len(blocks))


def ladder():
    occ = {(x, 0, z): (AR, "Forward") for x in range(-2, 6) for z in range(-2, 7)}
    for y in (1, 2, 3):                                    # a ladder; on +x a closed corridor runs past it
        occ[(1, y, 2)] = ("Ladder2/", "Forward")
    for z in (1, 2, 3):
        occ[(2, 1, z)] = ("CubeBlock/Corridor", "Forward")
    for z in range(0, 5):
        occ[(3, 1, z)] = (AR, "Forward")
    occ[(2, 1, 0)] = occ[(2, 1, 4)] = (AR, "Forward")
    for x in range(-2, 6):                                 # a deck above, open over the ladder alone
        for z in range(-2, 7):
            if (x, z) != (1, 2):
                occ.setdefault((x, 3, z), (AR, "Forward"))

    def reached(occ_, name, start):
        g = Model("file:" + ship(name, [(k, c, f, "Up") for c, (k, f) in occ_.items()])).main
        w = walkmodel.Walk(g)
        walk._ladder_links(w, g)
        w.flood([start])
        return w.reached_cells()
    up, down = reached(occ, "ladder", (0, 1, 2)), reached(occ, "ladder", (1, 4, 2))
    check("a ladder still joins its decks, both ways", any(c[1] == 4 for c in up) and (0, 1, 2) in down)
    check("a ladder's links stop at a wall", (2, 1, 2) not in up and (2, 1, 2) not in down)
    lid = dict(occ)
    lid[(1, 4, 2)] = (AR, "Forward")
    check("a ladder under a closed ceiling leads nowhere above", not any(c[1] == 4 for c in reached(lid, "lid", (0, 1, 2))))


def handed_on():
    seen = []
    add = furnish.add

    def watched(site, target, *a, **k):
        r = add(site, target, *a, **k)
        real, _ = furnish._walk_state(site)
        seen.append((target, len(set(site.walk or ()) - set(real))))
        return r
    furnish.add = watched
    try:
        r = reproduce.build(III, stretch=reproduce.stretch_arg("4:6:moulded:zone=production:bulge=1:bulgeh=1"),
                            targets={"irrigation": "+1", "farm plots": "+2", "couches": "+1"},
                            auto=("most",) + tuple(reproduce.irrigation_arg("visible")), stage_fidelity=STAGES, check=False)
    finally:
        furnish.add = add
    check("the walk handed on after furnishing holds real walk cells alone", r.get("status") == "built" and len(seen) == 3
          and not any(n for _, n in seen), (r.get("status"), seen))


def cut_lines():
    _, od = design.cached(III)
    sp = design.source_blueprint(III, os.path.join(od, "source"))
    m = Model("file:" + sp)
    tried = cut = 0
    for b in m.main.blocks:
        if b.key.split("/")[0] not in ("Conveyor", "ConveyorConnector", "ConveyorTube") or cut >= 3:
            continue
        at = [int(v) for v in b.min]
        ed = [{"op": "remove", "grid": m.main.index, "ats": [at]}]
        if verify.network_check(edit.apply("file:" + sp, ed)[0], sp)[0]:
            continue                                      # (nothing hangs on this piece)
        cut += 1
        notes = []
        p = reproduce._apply_manual("file:" + sp, {"after": "build", "file": "t.json", "edits": ed}, notes)
        ok, _, off = verify.network_check(p, sp)
        said = notes[-1]
        tried += ok or "no route for" in said
        check("... removing %s at %s: joined again, or said" % (b.subtype, at), ok or "no route for" in said, (off, said))
        check("... and no block in another", not doubled(p))
    check("lines a step on the built ship cut are joined there", cut and tried == cut, (cut, tried))


def names():
    src = ship("Ship #1", [(AR, (x, 0, 0), "Forward", "Up") for x in range(3)])
    out, _, _ = edit.apply("file:" + src, [{"op": "remove", "grid": 0, "at": [2, 0, 0]}])
    check("a folder's name may hold a #", len(Model("file:" + out).main.blocks) == 2)
    got = {n: convert.safe(n) for n in ("..", ".", "CON", "nul.txt", "Ship.", " a ", "a/b", "Console", "OFSV III")}
    check("folder names are safe", got == {"..": "unnamed", ".": "unnamed", "CON": "_CON", "nul.txt": "_nul.txt",
                                           "Ship.": "Ship", " a ": "a", "a/b": "a_b", "Console": "Console",
                                           "OFSV III": "OFSV III"}, got)
    q = ship("quoted", [(AR, (0, 0, 0), "Forward", "Up")], display='The "Big" <One> & Co')
    i = ET.parse(q).getroot().find(".//ShipBlueprint/Id")
    check("quotes in a name", i is not None and i.get("Subtype") == 'The "Big" <One> & Co')


def prefab_file():
    bp = '<CubeGrid><SubtypeName/><GridSizeEnum>Large</GridSizeEnum><CubeBlocks>%s</CubeBlocks></CubeGrid>'
    one = ('<MyObjectBuilder_CubeBlock xsi:type="MyObjectBuilder_CubeBlock"><SubtypeName>LargeBlockArmorBlock</SubtypeName>'
           '<Min x="%d" y="0" z="0"/></MyObjectBuilder_CubeBlock>')
    pf = '<Prefab xsi:type="MyObjectBuilder_PrefabDefinition"><Id Type="MyObjectBuilder_PrefabDefinition" Subtype="%s"/><CubeGrids>%s</CubeGrids></Prefab>'
    text = ('<?xml version="1.0"?><Definitions xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><Prefabs>%s%s</Prefabs></Definitions>'
            % (pf % ("First", bp % (one % 0)), pf % ("Second", bp % (one % 0 + one % 1 + one % 2))))
    p = os.path.join(work, "prefabs.sbc")
    open(p, "w", encoding="utf-8").write(text)
    out, notes, _ = edit.apply("file:%s#Second" % p, [{"op": "remove", "grid": 0, "at": [2, 0, 0]}])
    check("an edit of a named prefab edits that one", len(Model("file:" + out).main.blocks) == 2, notes)


def copies():
    import gzip
    p = ship("zipped", [(AR, (0, 0, 0), "Forward", "Up")])
    z = os.path.join(work, "legacy.bin")
    with gzip.open(z, "wb") as fh:
        fh.write(open(p, "rb").read())
    tmp = os.path.join(tempfile.gettempdir(), "se-*")
    had = set(glob.glob(tmp))
    a, b = convert.readable(z), convert.readable(z)
    check("a converted copy is made once, not in a new temporary folder each time", a == b and set(glob.glob(tmp)) <= had,
          (a, b))


def kept_designs():
    src = "file:" + ship("kept", [(AR, (x, 0, 0), "Forward", "Up") for x in range(3)]
                         + [("Cockpit/LargeBlockCockpit", (0, 1, 0), "Forward", "Up")])
    _, d = design.cached(src)
    f = os.path.join(d, "design.json")
    later = time.time() - 3600
    os.utime(f, (later, later))
    os.utime(src[5:], (later - 60, later - 60))
    files = [os.path.normpath(x) for x in design._code_files()] if hasattr(design, "_code_files") else []
    here = os.path.dirname(os.path.abspath(design.__file__))
    check("a design is read again after a change to a pass or the walk model",
          os.path.join(here, "analyze", "passes", "plan.py") in files and os.path.join(here, "lib", "walkmodel.py") in files)
    old = tuning.FILE
    check("... or to the owner's tuning", old in files or not os.path.exists(old))


def unread_mod():
    d = os.path.join(work, "123456789")
    os.makedirs(os.path.join(d, "Data"), exist_ok=True)
    open(os.path.join(d, "Data", "a.sbc"), "w").write("<Definitions/>")
    run, folder = seoffline.run, mods.folder
    mods.folder = lambda m: d
    seoffline.run = lambda *a, **k: None
    try:
        got = mods.library("123456789")
        check("a mod that couldn't be read isn't kept as one with no blocks", got == ({}, {})
              and d not in mods._LIBRARIES)
    finally:
        seoffline.run, mods.folder = run, folder
    roots = mods.paths.WORKSHOP, mods.COPIES
    mods.paths.WORKSHOP, mods.COPIES = os.path.join(work, "shop"), os.path.join(work, "copies")
    try:
        for x in ("shop/987654321", "copies/987654321/Data"):
            os.makedirs(os.path.join(work, x), exist_ok=True)
        check("a Workshop folder without data doesn't hide the kept copy", mods.folder("987654321") == os.path.join(mods.COPIES, "987654321"),
              mods.folder("987654321"))
    finally:
        mods.paths.WORKSHOP, mods.COPIES = roots
    ask, one, two = blockdefs.mod, {}, {}
    mods._failed.clear()                                   # (the check above left it as one not to try for now)
    try:
        blockdefs.mod = lambda m: one
        first = mods.library(d)
        blockdefs.mod = lambda m: two                      # (what it gives once the game or SE Offline changed)
        check("a mod's library is read again when the game changed", first[0] is one and mods.library(d)[0] is two)
        before = mods.library(d)[1]
        os.makedirs(os.path.join(d, "Data", "Scripts"), exist_ok=True)
        open(os.path.join(d, "Data", "Scripts", "w%d.cs" % time.time_ns()), "w").write("// MountPointDef")
        check("and when its scripts changed", mods.library(d)[1] is not before)
        real = mods.glob.glob
        mods.glob.glob = lambda p, **k: real(p, **k) + ([os.path.join(d, "Data", "Scripts", "gone.cs")] if "Scripts" in p else [])
        try:
            check("a script that can't be read doesn't stop the mod", mods.library(d)[0] is two)
        except OSError as e:
            check("a script that can't be read doesn't stop the mod", False, str(e))
        finally:
            mods.glob.glob = real
    finally:
        blockdefs.mod = ask
        mods._LIBRARIES.pop(d, None)
        mods._failed.clear()
    game = {k for v in blockdefs.game().values() for k in v}
    for f in sorted(glob.glob(os.path.join(mods.COPIES, "*")))[:1]:         # (none kept: nothing to check)
        short = {k: sorted(game - set(v)) for k, v in mods.library(f)[0].items() if game - set(v)}
        check("a mod's blocks say all that the game's do", not short, dict(list(short.items())[:3]))


def unread_models():
    """A mod whose models can't be read: its scene isn't kept, so they're drawn once they can be."""
    from generator import server
    d, bp = os.path.join(work, "223456789"), "file:" + ship("scene", [("CubeBlock/LargeBlockArmorBlock", (0, 0, 0), "Forward", "Up")])
    os.makedirs(os.path.join(d, "Data"), exist_ok=True)
    open(os.path.join(d, "Data", "a%d.sbc" % time.time_ns()), "w").write("<Definitions/>")
    asked = blockdefs.blueprint_mods, mods.folder, mods.library, meshpack.subprocess.run
    runs = []

    def run(cmd, **k):                                     # SE Offline: fails, then reads a mod with no models
        if "--mod-only" not in cmd:
            return asked[3](cmd, **k)
        runs.append(cmd)
        if len(runs) > 1:
            json.dump({"blocks": {}, "materials": []}, open(os.path.join(cmd[2], "models.json"), "w"))
        return meshpack.subprocess.CompletedProcess(cmd, 1 if len(runs) == 1 else 0, "", "no game")
    blockdefs.blueprint_mods, mods.folder, mods.library = lambda *a: ["223456789"], lambda m: d, lambda *a: ({}, {})
    meshpack.subprocess.run = run
    retry, mods.RETRY = mods.RETRY, 0
    try:
        ask = lambda: server.app.test_client().get("/api/scene", query_string={"src": bp}).status_code  # noqa: E731
        real, mods.RETRY = server.look_mod.of, 300
        meshpack.unread_mods["223456789"] = (mods._fingerprint(d) + "|%d" % os.stat(meshpack.paths.SE_OFFLINE).st_mtime_ns, time.time())
        try:                                               # (another request reads them, and is done before this scene is)
            server.look_mod.of = lambda *a: meshpack.unread_mods.clear() or real(*a)
            check("a scene made while another request read a mod isn't kept", ask() == 200 and not server._scenes and not runs, len(runs))
        finally:
            server.look_mod.of, mods.RETRY = real, 0
        check("a scene is shown though a mod's models can't be read", ask() == 200 and len(runs) == 1, len(runs))
        check("... but isn't kept", not server._scenes and ask() == 200 and len(runs) == 2, len(runs))
        check("... until they're read", len(server._scenes) == 1 and ask() == 200 and len(runs) == 2, len(runs))
    finally:
        blockdefs.blueprint_mods, mods.folder, mods.library, meshpack.subprocess.run = asked
        mods.RETRY = retry
        meshpack.unread_mods.clear()
        server._scenes.clear()
        shutil.rmtree(os.path.join(meshpack.paths.BUILD, "cache", "mod-models", "223456789"), ignore_errors=True)


def tuned():
    old = tuning.FILE
    tuning.FILE = os.path.join(work, "tuning.json")
    knob = "layout.STRONG"
    now = tuning.current()[knob]
    try:
        bad = []
        for v in ("5", None, True, -1, float("nan"), [1]):
            try:
                tuning.apply(knob, v)
                bad.append(v)
            except ValueError:
                pass
        check("a tuned value is a number above 0", not bad and tuning.current()[knob] == now, bad)
        tuning.apply(knob, 5)
        check("... and is kept", json.load(open(tuning.FILE, encoding="utf-8")) == {knob: 5} and tuning.current()[knob] == 5)
    finally:
        setattr(tuning._module(knob), "STRONG", now)
        tuning.FILE = old


def own_tank():
    """An airlock's tank and vent on a network of their own, as if put there by hand, then a build on that ship."""
    a = reproduce.build("corpus:3608435872", grow={"floor": 10, "side": "auto", "symmetry": "none", "twin": "spare",
                                                   "zone": "airlock", "tank": True}, targets={"air vents": "+1"},
                        stage_fidelity={"zoning": 0.9}, check=False)

    def tanks(path):                                       # the networks a tank and a vent have to themselves
        m = Model("file:" + path)
        uf = networks._UF()
        for x, y, _ in networks._links(m):
            uf.union(id(x), id(y))
        groups = {}
        for b in m.main.blocks:
            if b.d and b.d.get("conveyor_ports") and b.lib.get("family") != "conveyors":
                groups.setdefault(uf.find(id(b)), []).append(b)
        return [g for g in groups.values() if {b.type for b in g} == {"OxygenTank", "AirVent"}]
    mine = tanks(a["bp"])
    check("the airlock's tank and vent stand apart to begin with", len(mine) == 1, len(mine))
    gi = Model("file:" + a["bp"]).main.index
    p, _, _ = edit.apply("file:" + a["bp"], [{"op": "anchor", "grid": gi, "ats": [[int(v) for v in b.min] for b in mine[0]]}])
    b = reproduce.build("file:" + p, targets={"couches": "+1"}, auto=("most",), stage_fidelity=STAGES, check=False)
    check("a tank and vent put on their own network by hand stay apart", b.get("status") == "built" and len(tanks(b["bp"])) == 1,
          b.get("status"))



def look_parts():
    """A block in another look keeps what it holds, and loses what only its old look has: the game can't load that."""
    xml = '<MyObjectBuilder_CubeBlock xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><SubtypeName>LargeHydrogenEngineReskin</SubtypeName>' \
          '<ComponentContainer><Components>%s</Components></ComponentContainer></MyObjectBuilder_CubeBlock>' % "".join(
              '<ComponentData><TypeId>%s</TypeId><Component xsi:type="MyObjectBuilder_%s" /></ComponentData>' % (t, c) for t, c in (
                  ("MyInventoryBase", "Inventory"), ("MyRotatingSubpartComponent", "RotatingSubpartComponent"),
                  ("MyMaintenancePanelComponent", "MaintenancePanelComponent")))
    e = ET.fromstring(blockstyle._swap_xml(xml, "HydrogenEngine/LargeHydrogenEngine"))
    left = [t.text for t in e.iter("TypeId")]
    check("a block in another look leaves its old look's parts behind", left == ["MyInventoryBase"], left)


for fn in (swap, look_parts, backfill, ladder, names, prefab_file, copies, kept_designs, unread_mod, unread_models, tuned, cut_lines, handed_on, own_tank):
    guarded(fn.__name__, fn)
shutil.rmtree(os.path.join(work, "modcache"), ignore_errors=True)
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
