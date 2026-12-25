"""Drive the viewer's build mode in a headless browser (Chrome DevTools protocol): group select, move, turn, remove,
mirrored edits, undo. Starts its own server and browser, and kills both (by process and profile folder) at the end.

  python research/tools/bm_test.py <blueprint>   the screen test wall (research/tools/bm_test_wall.py writes it): an
                                                 armour wall x -1..8, y 0..3 at z 1 with panels on its -z face"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

import websocket

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from generator import shot  # noqa: E402

SRC = sys.argv[1]
gsrc = [None]                                # the generation the mirroring test saves on (cleaned up)
PORT, DBG = 8797, 9337
SHOT = sys.argv[2] if len(sys.argv) > 2 else None
server = shot.serve(PORT)
profile = tempfile.mkdtemp(prefix="se-gen-bmtest-")
browser = None
fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    if not ok:
        fails.append(name)


try:
    for _ in range(120):
        if shot._up(PORT):
            break
        time.sleep(0.5)
    url = "http://127.0.0.1:%d/?%s" % (PORT, urllib.parse.urlencode({"src": SRC, "detail": 3, "tex": 0}))
    browser = subprocess.Popen([shot.browser(), "--headless=new", "--no-first-run", "--user-data-dir=" + profile,
                                "--remote-debugging-port=%d" % DBG, "--remote-allow-origins=*", "--window-size=1400,900",
                                "--use-angle=swiftshader", "--enable-unsafe-swiftshader", url],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ws_url = None
    for _ in range(60):
        try:
            tabs = json.load(urllib.request.urlopen("http://127.0.0.1:%d/json" % DBG, timeout=2))
            ws_url = next(t["webSocketDebuggerUrl"] for t in tabs if t.get("type") == "page")
            break
        except Exception:
            time.sleep(0.5)
    ws = websocket.create_connection(ws_url, timeout=120)
    n = [0]

    def js(expr, wait=True):
        n[0] += 1
        ws.send(json.dumps({"id": n[0], "method": "Runtime.evaluate",
                            "params": {"expression": expr, "awaitPromise": wait, "returnByValue": True}}))
        while True:
            m = json.loads(ws.recv())
            if m.get("id") == n[0]:
                r = m.get("result", {})
                if "exceptionDetails" in r:
                    raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description") or str(r["exceptionDetails"]))
                return r.get("result", {}).get("value")

    def until(expr, secs=120):
        t = time.time()
        while time.time() - t < secs:
            if js(expr):
                return True
            time.sleep(0.4)
        return False

    check("page loaded", until("!!window.__bm && document.getElementById('info').textContent.includes('blocks')"))
    js("document.getElementById('build-mode').click()", wait=False)
    check("build mode read the blocks", until("window.__bm.state.grids.length > 0 && !window.__bm.state.busy"))
    blk = lambda at: "window.__bm.state.cellOf[0].get('%s')" % ",".join(str(v) for v in at)
    has = lambda at, key: js("(%s || {}).key" % blk(at)) == key
    idle = lambda: until("!window.__bm.state.busy")
    key = lambda code: js("document.body.dispatchEvent(new KeyboardEvent('keydown', {code: '%s', key: '%s', bubbles: true}))" % (code, code), wait=False)

    js("window.__bm.select({g: 0, b: %s})" % blk((7, 0, 0)))
    js("window.__bm.select({g: 0, b: %s}, 'toggle')" % blk((7, 2, 0)))
    check("ctrl-click adds: 2 selected", js("window.__bm.state.sels.length") == 2, js("document.getElementById('pop-title').textContent"))
    js("window.__bm.select({g: 0, b: %s}, 'toggle')" % blk((7, 2, 0)))
    check("ctrl-click again removes: 1 selected", js("window.__bm.state.sels.length") == 1)
    js("window.__bm.select({g: 0, b: %s}, 'box')" % blk((7, 2, 0)))
    check("shift-click boxes the line between: 2 panels (the cell between is empty)", js("window.__bm.state.sels.length") == 2)

    js("window.__view.camera.position.set(0, 0, -60); window.__view.camera.lookAt(0, 0, 0); window.__view.controls.update && 0")
    key("Space")
    time.sleep(0.5); idle()
    moved = js("JSON.stringify(window.__bm.state.sels.map(s => s.b.min))")
    check("group moved one step, still selected", js("window.__bm.state.sels.length") == 2 and js("window.__bm.state.edits.length") == 1, moved)
    check("one edit with ats", js("JSON.stringify(window.__bm.state.edits[0])"), js("JSON.stringify(window.__bm.state.edits[0])"))

    key("Home")
    time.sleep(0.5); idle()
    check("group turned, still selected", js("window.__bm.state.sels.length") == 2 and js("window.__bm.state.edits.length") == 2,
          js("JSON.stringify(window.__bm.state.sels.map(s => [s.b.min, s.b.fwd, s.b.up]))") + " " + js("document.getElementById('build-status').textContent"))

    js("document.getElementById('build-undo').click()", wait=False)
    time.sleep(0.5); idle()
    js("document.getElementById('build-undo').click()", wait=False)
    time.sleep(0.5); idle()
    check("two undos: no edits, panels back", js("window.__bm.state.edits.length") == 0 and has((7, 0, 0), "TextPanel/LargeLCDPanel") and has((7, 2, 0), "TextPanel/LargeLCDPanel"))

    # mirrored editing: X at 3.5 and Y at 1.5; removing one wall corner takes all four
    js("document.getElementById('build-mirror-btn').click()", wait=False)
    js("(() => { const m = window.__bm.state.mirror; m.x = {on: true, at: 3.5}; m.y = {on: true, at: 1.5}; })()")
    js("window.__bm.select({g: 0, b: %s})" % blk((8, 3, 1)))
    js("document.getElementById('pop-remove').click()", wait=False)
    time.sleep(0.5); idle()
    gone = [not js("!!%s" % blk(c)) for c in ((8, 3, 1), (-1, 3, 1), (8, 0, 1), (-1, 0, 1))]
    check("mirrored remove: four corners gone in one edit", all(gone) and js("window.__bm.state.edits.length") == 1, gone)
    # a mirrored edit with no counterpart: kept, and said so
    js("window.__bm.select({g: 0, b: %s})" % blk((7, 0, 0)))
    key("Space")
    time.sleep(0.5); idle()
    check("mirror image missing: the edit is kept and the status says so", js("window.__bm.state.edits.length") == 2,
          js("document.getElementById('build-status').textContent"))
    # group remove
    js("(() => { const m = window.__bm.state.mirror; m.x.on = false; m.y.on = false; })()")
    js("window.__bm.select({g: 0, b: %s})" % blk((4, 2, 0)))
    js("window.__bm.select({g: 0, b: %s}, 'toggle')" % blk((7, 2, 0)))
    js("document.getElementById('pop-remove').click()", wait=False)
    time.sleep(0.5); idle()
    check("group remove: both gone, one edit", not js("!!%s" % blk((4, 2, 0))) and not js("!!%s" % blk((7, 2, 0))) and js("window.__bm.state.edits.length") == 3)
    # pick and place: the plain LCD picked up (G), dropped where the pointer is over the wall
    js("window.__bm.select({g: 0, b: %s})" % blk((7, 1, 0)))    # (moved up a cell above)
    n_before = js("window.__bm.state.edits.length")
    key("KeyG")
    check("G picks the selection up", js("window.__bm.place.state.on") is True)
    js("(() => { const c = window.__view.camera, o = window.__view.controls; c.position.set(8, 6.25, -40); o.target.set(8, 6.25, 2.5); o.update(); c.updateMatrixWorld(); })()")
    time.sleep(0.5)                                          # (the view settles: the drop looks from where the target did)
    spot = "(() => { const r = document.querySelector('canvas').getBoundingClientRect(); return {clientX: r.left + r.width / 2, clientY: r.top + r.height / 2, shiftKey: %s}; })()"
    t = js("JSON.stringify(window.__bm.place.target(%s))" % (spot % "false"))
    check("a target under the pointer, onto the face", t and json.loads(t) and json.loads(t)["ok"], t)
    by = json.loads(t)["by"]
    js("window.__bm.place.drop(%s)" % (spot % "false"), wait=False)
    time.sleep(0.5); idle()
    to = (7 + by[0], 1 + by[1], by[2])
    check("dropped: the panel is at its new cell, selected, one edit more", has(to, "TextPanel/LargeLCDPanel") and
          js("window.__bm.state.edits.length") == n_before + 1 and js("window.__bm.state.sels.length") == 1 and not js("window.__bm.place.state.on"),
          [to, js("JSON.stringify(window.__bm.state.edits[window.__bm.state.edits.length - 1])")])
    key("KeyG")
    t2 = js("JSON.stringify(window.__bm.place.target(%s))" % (spot % "true"))
    check("Shift: into the block clicked", t2 and json.loads(t2), t2)
    key("Escape")
    check("Esc puts it down", js("window.__bm.place.state.on") is False)
    # copy and paste: the panel at `to` copied, pasted where Shift points (into the wall block under the pointer)
    js("window.__bm.select({g: 0, b: %s})" % blk(to))
    n_before = js("window.__bm.state.edits.length")
    js("document.body.dispatchEvent(new KeyboardEvent('keydown', {code: 'KeyC', key: 'c', ctrlKey: true, bubbles: true}))", wait=False)
    check("Ctrl+C keeps a copy", js("!!window.__bm.place.state.clip && window.__bm.place.state.clip.ats.length") == 1)
    js("document.body.dispatchEvent(new KeyboardEvent('keydown', {code: 'KeyV', key: 'v', ctrlKey: true, bubbles: true}))", wait=False)
    js("(() => { const c = window.__view.camera; c.position.set(15, 3.75, -40); c.lookAt(15, 3.75, 2.5); c.updateMatrixWorld(); })()")
    t3 = js("JSON.stringify(window.__bm.place.target(%s))" % (spot % "false"))
    check("Ctrl+V: a paste target", js("window.__bm.place.state.paste") is True and t3 and json.loads(t3) and json.loads(t3)["ok"], t3)
    by3 = json.loads(t3)["by"]
    js("window.__bm.place.drop(%s)" % (spot % "false"), wait=False)
    time.sleep(0.5); idle()
    to3 = tuple(to[i] + by3[i] for i in range(3))
    check("pasted: the copy at its cell, the original still there, one edit more, the copy selected",
          has(to3, "TextPanel/LargeLCDPanel") and has(to, "TextPanel/LargeLCDPanel") and js("window.__bm.state.edits.length") == n_before + 1
          and js("JSON.stringify(window.__bm.state.sels.map(s => s.b.min))") == json.dumps([list(to3)], separators=(",", ":")),
          [to3, js("document.getElementById('build-status').textContent"), has(to3, "TextPanel/LargeLCDPanel"), has(to, "TextPanel/LargeLCDPanel"),
           js("window.__bm.state.edits.length"), n_before, js("JSON.stringify(window.__bm.state.sels.map(s => s.b.min))"), js("JSON.stringify(window.__bm.state.edits.slice(-1))")])
    js("document.body.dispatchEvent(new KeyboardEvent('keydown', {code: 'KeyX', key: 'x', ctrlKey: true, bubbles: true}))", wait=False)
    time.sleep(0.5); idle()
    check("Ctrl+X: the copy is cut away (kept to paste)", not js("!!%s" % blk(to3)) and js("!!window.__bm.place.state.clip"))
    # the zone painter: a stroke over the wall's face, then the selection, then release
    n_before = js("window.__bm.state.edits.length")
    js("document.getElementById('build-zones-btn').click()", wait=False)
    js("document.getElementById('bz-label').value = 'galley'")
    js("document.getElementById('bz-paint').click()", wait=False)
    check("paint mode on", js("window.__bm.zones.state.mode") == "paint")
    c1 = js("JSON.stringify(window.__bm.zones.cell(%s))" % (spot % "false"))
    check("the pointer paints the open cell before the face", c1 and json.loads(c1), c1)
    ev = "(() => { const cv = document.querySelector('canvas'), r = cv.getBoundingClientRect(); const at = (dx) => ({clientX: r.left + r.width / 2 + dx, clientY: r.top + r.height / 2, button: 0, bubbles: true}); cv.dispatchEvent(new PointerEvent('pointerdown', at(0))); cv.dispatchEvent(new PointerEvent('pointermove', at(-120))); cv.dispatchEvent(new PointerEvent('pointermove', at(-240))); window.dispatchEvent(new PointerEvent('pointerup', at(-240))); })()"
    js(ev, wait=False)
    time.sleep(0.5); idle()
    painted = json.loads(js("JSON.stringify([...window.__bm.zones.painted()])"))
    check("a dragged stroke: one zone edit, several cells painted galley", js("window.__bm.state.edits.length") == n_before + 1 and len(painted) >= 2
          and all(v == "galley" for _k, v in painted), painted)
    js("document.getElementById('bz-paint').click()", wait=False)
    js("window.__bm.select({g: 0, b: %s})" % blk(to))
    js("document.getElementById('bz-label').value = 'bridge'")
    js("document.getElementById('bz-selection').click()", wait=False)
    time.sleep(0.5); idle()
    p2 = dict(json.loads(js("JSON.stringify([...window.__bm.zones.painted()])")))
    check("Paint the selection: the block's cell is bridge", p2.get("0:%d,%d,%d" % to) == "bridge", p2)
    js("document.querySelector('#bz-list button').click()", wait=False)
    time.sleep(0.5); idle()
    p3 = dict(json.loads(js("JSON.stringify([...window.__bm.zones.painted()])")))
    check("Release takes a zone's cells back (the other stays)", len(p3) < len(p2) and len(p3) >= 1, [js("document.getElementById('bz-list').textContent"), p3])
    js("document.getElementById('build-undo').click()", wait=False)
    time.sleep(0.5); idle()
    check("Undo brings the released zone back", len(json.loads(js("JSON.stringify([...window.__bm.zones.painted()])"))) == len(p2))
    # the palette painter and colour picker: a brush, a stroke over the wall, the selection, the picker
    js("document.getElementById('bz-close').click()", wait=False)
    js("document.getElementById('build-paint-btn').click()", wait=False)
    check("the palette lists the ship's colours and the game's skins",
          js("window.__bm.state.palette.length") >= 1 and js("document.getElementById('bc-skin').options.length") > 5,
          [js("window.__bm.state.palette.length"), js("document.getElementById('bc-skin').options.length")])
    mask = json.loads(js("JSON.stringify(window.__bm.paint.mask('#bf7200'))"))
    check("a display colour as the game's mask", abs(mask[0] - 0.0995) < 0.002 and abs(mask[1] - 0.2) < 0.01 and abs(mask[2] - 0.299) < 0.01, mask)
    js("(() => { const i = document.getElementById('bc-new'); i.value = '#bf7200'; i.dispatchEvent(new Event('input', {bubbles: true})); })()")
    js("(() => { const i = document.getElementById('bc-skin'); i.value = 'Rusty_Armor'; i.dispatchEvent(new Event('change', {bubbles: true})); })()")
    js("document.getElementById('bc-add').click()", wait=False)
    check("Add to the palette keeps the colour and skin", js("window.__bm.paint.state.mine.length") == 1 and js("window.__bm.paint.state.brush.skin") == "Rusty_Armor",
          js("JSON.stringify(window.__bm.paint.state.mine)"))
    n_before = js("window.__bm.state.edits.length")
    js("document.getElementById('bc-paint').click()", wait=False)
    check("brush out", js("window.__bm.paint.state.mode") == "brush")
    js(ev, wait=False)
    time.sleep(0.5); idle()
    worn = json.loads(js("JSON.stringify(window.__bm.state.grids[0].blocks.filter(b => b.skin === 'Rusty_Armor').map(b => [b.min, b.colour]))"))
    check("a dragged stroke: one paint edit, several blocks in the colour and skin",
          js("window.__bm.state.edits.length") == n_before + 1 and len(worn) >= 2 and all(abs(c[0] - mask[0]) < 0.001 for _m, c in worn), worn)
    check("the ship's palette now offers it", js("window.__bm.state.palette.some(p => p.skin === 'Rusty_Armor')"))
    if SHOT:
        ws.send(json.dumps({"id": 99999, "method": "Page.captureScreenshot", "params": {"format": "png"}}))
        while True:
            m = json.loads(ws.recv())
            if m.get("id") == 99999:
                import base64
                open(SHOT, "wb").write(base64.b64decode(m["result"]["data"]))
                break
    js("document.getElementById('bc-paint').click()", wait=False)
    # the picker: an unpainted-by-us block's colour taken, then painted on the selection, colour only
    plain = json.loads(js("JSON.stringify(window.__bm.state.grids[0].blocks.find(b => b.skin === '' && b.colour).min)"))
    js("window.__bm.paint.mode('pick')")
    js("window.__bm.paint.take({g: 0, b: %s})" % blk(plain))
    check("the picker takes a block's colour and skin, then is put away",
          js("window.__bm.paint.state.brush.skin") == "" and js("window.__bm.paint.state.mode") is None, js("JSON.stringify(window.__bm.paint.state.brush)"))
    js("window.__bm.select({g: 0, b: %s})" % blk(worn[0][0]))
    js("document.getElementById('bc-what').value = 'colour'")
    js("document.getElementById('bc-selection').click()", wait=False)
    time.sleep(0.5); idle()
    got = json.loads(js("JSON.stringify((b => [b.colour, b.skin])(%s))" % blk(worn[0][0])))
    check("Paint the selection, colour only: the colour changes, the skin stays, still selected",
          got[1] == "Rusty_Armor" and abs(got[0][0] - mask[0]) > 0.01 and js("window.__bm.state.sels.length") == 1, got)
    js("document.getElementById('build-undo').click()", wait=False)
    time.sleep(0.5); idle()
    got = json.loads(js("JSON.stringify((b => [b.colour, b.skin])(%s))" % blk(worn[0][0])))
    check("Undo takes the repaint back", abs(got[0][0] - mask[0]) < 0.001, got)
    # block-model ghosts: the chosen block's ghost, and a picked-up block's, are the blocks' own meshes
    js("document.getElementById('bc-close').click()", wait=False)
    js("window.__bm.select(null)")
    js("window.__bm.ghost.choose({key: 'TextPanel/LargeLCDPanel', size: [1, 1, 1], name: 'LCD'})")
    js("window.__bm.ghost.draw(window.__bm.ghost.target(%s))" % (spot % "false"))
    shared = "(g => { let n = 0; g && g.traverse(o => { if (o.isMesh && o.userData.shared) n++; }); return n; })"
    check("placing: the ghost becomes the block's model", until("%s(window.__bm.ghost.bp.ghost) === 1" % shared, 20),
          js("!!window.__bm.ghost.bp.target"))
    if SHOT:
        ws.send(json.dumps({"id": 99998, "method": "Page.captureScreenshot", "params": {"format": "png"}}))
        while True:
            m = json.loads(ws.recv())
            if m.get("id") == 99998:
                import base64
                open(SHOT.replace(".png", "-ghost.png"), "wb").write(base64.b64decode(m["result"]["data"]))
                break
    key("Escape")
    check("Esc puts the ghost away", js("window.__bm.ghost.bp.ghost") is None)
    js("window.__bm.select({g: 0, b: %s})" % blk(to))
    js("window.__bm.place.set(true)")
    js("(() => { const p = window.__bm.place; p.target(%s); })()" % (spot % "false"))
    js("(() => { const cv = document.querySelector('canvas'), r = cv.getBoundingClientRect(); cv.dispatchEvent(new PointerEvent('pointermove', {clientX: r.left + r.width / 2, clientY: r.top + r.height / 2, bubbles: true})); })()")
    check("pick and place: the ghost is the picked block's model", until("%s(window.__bm.place.state.ghost) === 1" % shared, 20))
    key("Escape")
    # per-grid fidelity: the picker lists the grid; its own fidelity and a stage override go out as grid keys
    ok = until("document.querySelectorAll('#sf-grid option').length > 1", 120)
    check("the grid picker lists the design's grids", ok, js("[...document.querySelectorAll('#sf-grid option')].map(o => o.textContent)"))
    js("(() => { const s = document.getElementById('sf-grid'); s.value = s.options[1].value; s.dispatchEvent(new Event('change')); })()")
    check("a grid selected: its own fidelity row shows", js("!document.getElementById('sf-gridmaster').hidden"))
    js("(() => { const go = document.getElementById('sfgo'); go.checked = true; go.dispatchEvent(new Event('change')); const g = document.getElementById('sfg'); g.value = 0.8; g.dispatchEvent(new Event('input')); const cb = document.getElementById('sfo-skin'); cb.checked = true; cb.dispatchEvent(new Event('change')); const r = document.getElementById('sf-skin'); r.value = 0.9; r.dispatchEvent(new Event('input')); })()")
    gid = js("document.getElementById('sf-grid').value")
    st = json.loads(js("JSON.stringify(window.__request().stages)"))
    check("the request carries the grid's fidelity and its stage override", st.get("grid:%s" % gid) == 0.8 and st.get("grid:%s:skin" % gid) == 0.9, st)
    js("(() => { const s = document.getElementById('sf-grid'); s.value = ''; s.dispatchEvent(new Event('change')); })()")
    check("back to every grid: its rows are its own (skin not overridden there)", js("!document.getElementById('sfo-skin').checked") and js("document.getElementById('sf-gridmaster').hidden"))
    js("window.__request && 0")
    # the design's mirroring: the Mirror panel saved as the design's (corrections "mirror"), then taken back
    from generator import corrections as corr_mod
    note = "document.getElementById('bmi-note').textContent"
    js("document.getElementById('build-mirror').hidden = false")
    ok = until("(document.getElementById('bmi-analysis').click(), %s.startsWith(\"the design's mirroring:\"))" % note, 120)
    check("the panel takes the design's mirroring from the analysis", ok, js(note))
    js("(() => { const m = window.__bm.state.mirror; m.x.on = false; m.x.at = 3.5; })()")
    js("document.getElementById('bmi-save').click()", wait=False)
    ok = until("%s.startsWith('saved as')" % note, 120)
    gsrc[0] = js("window.__bm.src()")                # the generation build mode is on (the edits made it)
    rows = [r for r in corr_mod.load(gsrc[0]) if r["kind"] == "mirror"]
    x = next((r for r in rows if r["subject"] == "x"), None)
    check("Save as the design's: the corrections hold X off at 3.5", ok and x and x["value"] == {"plane": 3.5, "on": False},
          [rows, js(note)])
    js("document.getElementById('bmi-analysis').click()")
    check("the analysis shows it as yours", "X at 3.5 (yours, off)" in (js(note) or ""), js(note))
    js("document.getElementById('bmi-reset').click()", wait=False)
    ok = until("%s.startsWith(\"the design's mirroring is the analysis\")" % note, 120)
    check("Back to the analysis's: no mirror settings left", ok and not [r for r in corr_mod.load(gsrc[0]) if r["kind"] == "mirror"],
          [js(note), corr_mod.load(gsrc[0])])
    # crew and passengers: the counts and tiers go out as complement entries and come back into the panel
    js("(() => { const set = (id, v) => { const e = document.getElementById(id); e.value = v; e.dispatchEvent(new Event('input')); };"
       " set('comp-crew', 8); set('comp-crew-tier', 'cabins'); set('comp-pax', 4); set('comp-pax-tier', 'luxury'); })()")
    auto = json.loads(js("JSON.stringify(window.__request().auto)"))
    check("the request carries the crew and passengers", "crew:8:cabins" in auto and "passengers:4:luxury" in auto, auto)
    check("the summary names them", js("document.getElementById('comp-sum').textContent") == "crew 8, passengers 4",
          js("document.getElementById('comp-sum').textContent"))
    js("window.__applySettings(Object.assign(window.__request(), {auto: ['crew:3:hot bunk']}))")
    check("a request's complement comes back into the panel", js("[document.getElementById('comp-crew').value, document.getElementById('comp-crew-tier').value, document.getElementById('comp-pax').value].join('|')") == "3|hot bunk|",
          js("[document.getElementById('comp-crew').value, document.getElementById('comp-crew-tier').value, document.getElementById('comp-pax').value].join('|')"))
    js("window.__applySettings(Object.assign(window.__request(), {auto: []}))")
    check("the analysis's reading shows (or says it needs one)", bool(js("document.getElementById('comp-read').textContent")))
    errs = js("JSON.stringify((window.__errors || []).slice(0, 5))")
    print("page errors:", errs)
    ws.close()
finally:
    name = os.path.basename(profile)
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*%s*' -and $_.Name -notin 'powershell.exe','python.exe','bash.exe' }" % name)
    subprocess.run(["powershell", "-NoProfile", "-Command", ps + " | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if server is not None:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    left = subprocess.run(["powershell", "-NoProfile", "-Command", "(" + ps + " | Measure-Object).Count"], capture_output=True, text=True).stdout.strip()
    print("browser processes left with this profile:", left, "| server alive:", shot._up(PORT))
    shutil.rmtree(profile, ignore_errors=True)
    try:                                       # the test wall's corrections (the mirroring test's): not kept
        from generator import corrections as corr_mod
        for s_ in [SRC] + [x for x in gsrc if x]:
            if os.path.exists(corr_mod.path(s_)):
                os.remove(corr_mod.path(s_))
    except OSError:
        pass
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
