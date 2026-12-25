"""Rooms that move, the first slice, in the viewer (the box wall_test.py writes). Drive the viewer's build mode in a headless browser (Chrome DevTools protocol): group select, move, turn, remove,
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
PORT, DBG = 8796, 9336
SHOT = sys.argv[2] if len(sys.argv) > 2 else None
server = shot.serve(PORT)
profile = tempfile.mkdtemp(prefix="se-gen-bmwall-")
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

    # room select: room A (x 1..4) holds the screen; its door; painted as a zone, its blocks selected
    js("document.getElementById('build-room-btn').click()", wait=False)
    check("Rooms on: the panel shows", js("window.__bm.room.state.on") is True and js("document.getElementById('build-room').hidden") is False)
    r = json.loads(js("window.__bm.room.fetch(0, [2, 2, 3]).then(r => JSON.stringify(r && {n: r.cells.length, size: r.size, blocks: r.blocks.map(b => b.name), doors: r.doors.length, walls: r.walls}))"))
    open_ = r["n"] if r else 0                              # (the C# generator counts the air round the flat screen too)
    check("room A: 59 or 60 open cells (4 x 3 x 5, less the screen), the screen in it, one door",
          r and open_ in (59, 60) and r["size"] == [4, 3, 5] and r["blocks"] == ["Screen"] and r["doors"] == 1, r)
    check("the panel describes it", "%d open cells" % open_ in js("document.getElementById('br2-body').textContent") and "Screen" not in js("document.getElementById('br2-title').textContent"),
          js("document.getElementById('br2-body').textContent"))
    js("document.getElementById('br2-label').value = 'galley'")
    js("document.getElementById('br2-zone').click()", wait=False)
    time.sleep(0.5); idle()
    until("window.__bm.room.state.sel && window.__bm.room.state.sel.zones.galley === %d" % open_, 20)
    check("Paint the room: one zone edit, the room reads galley",
          js("window.__bm.state.edits.length") == 1 and js("window.__bm.room.state.sel.zones.galley") == open_ and "galley" in js("document.getElementById('br2-title').textContent"),
          js("document.getElementById('br2-body').textContent"))
    js("document.getElementById('br2-blocks').click()", wait=False)
    check("Select its blocks: the screen is the selection, clicks select again",
          js("window.__bm.state.sels.length") == 1 and js("window.__bm.state.sel.b.name") == "Screen" and js("window.__bm.room.state.on") is False)
    js("window.__bm.room.set(true)")
    js("window.__bm.room.fetch(0, [2, 2, 3])")
    n_before = js("window.__bm.state.edits.length")
    js("document.getElementById('br2-anchor').click()", wait=False)
    time.sleep(0.5); idle()
    check("Anchor it: the room's block and door are anchors, said in the panel",
          js("window.__bm.state.edits.length") == n_before + 1 and until("/Anchors: 2 of its 2/.test(document.getElementById('br2-body').textContent)", 20),
          js("document.getElementById('br2-body').textContent"))
    js("document.getElementById('br2-unanchor').click()", wait=False)
    time.sleep(0.5); idle()
    check("Release it: none are", until("/Anchors: 0 of its 2/.test(document.getElementById('br2-body').textContent)", 20),
          js("document.getElementById('br2-body').textContent"))
    js("document.getElementById('br2-reads').click()", wait=False)
    check("Ask the analysis: its reading in the panel", until("/The analysis (reads it as|failed)/.test(document.getElementById('br2-body').textContent)", 90),
          js("document.getElementById('br2-body').textContent"))
    js("document.getElementById('build-undo').click()", wait=False)
    time.sleep(0.5); idle()
    js("document.getElementById('build-undo').click()", wait=False)
    time.sleep(0.5); idle()
    js("window.__bm.room.set(true)")
    js("document.getElementById('br2-layout').click()", wait=False)
    check("Check the layout: an answer in the panel", until("/layout/.test(document.getElementById('br2-layout-note').textContent)", 90),
          js("document.getElementById('br2-layout-note').textContent"))
    bad = js("window.__bm.room.fetch(0, [-3, 2, 3]).then(r => document.getElementById('build-status').textContent)")
    check("outside the hull: no room, said why", "no room there" in bad, bad)
    js("window.__bm.room.set(false)")
    js("document.getElementById('build-undo').click()", wait=False)
    time.sleep(0.5); idle()
    check("Undo takes the room's zone back", js("window.__bm.state.edits.length") == 0 and js("window.__bm.zones.painted().size") == 0)
    # the dividing wall at x = 5, seen from room A's side (the camera at -x looks along +x: through the hull, cut away
    # by hand here: the camera stands inside room A)
    js("(() => { const c = window.__view.camera; c.position.set(2.5 * 2.5, 2 * 2.5, 3 * 2.5); c.lookAt(12 * 2.5, 2 * 2.5, 3 * 2.5); c.updateMatrixWorld(); })()")
    js("window.__bm.select({g: 0, b: %s})" % blk((5, 2, 4)))
    check("a wall piece selected: the wall buttons show", js("document.getElementById('pop-wall').hidden") is False)
    w = json.loads(js("JSON.stringify(window.__bm.wall.edit(1))"))
    check("the room is the open cell on the camera's side", w.get("edit", {}).get("room") == [4, 2, 4] and w["edit"]["at"] == [5, 2, 4], w)
    js("document.getElementById('pop-wall-out').click()", wait=False)
    time.sleep(0.5); idle()
    check("Push away: the wall is at x = 6, the piece still selected, one edit",
          has((6, 2, 4), "CubeBlock/LargeBlockInteriorWall") and not js("!!%s" % blk((5, 2, 4))) and js("window.__bm.state.edits.length") == 1
          and js("JSON.stringify(window.__bm.state.sel && window.__bm.state.sel.b.min)") == "[6,2,4]", js("document.getElementById('build-status').textContent"))
    js("document.getElementById('pop-wall-in').click()", wait=False)
    time.sleep(0.5); idle()
    js("document.getElementById('pop-wall-in').click()", wait=False)
    time.sleep(0.5); idle()
    check("Pull closer twice: the wall is at x = 4", has((4, 2, 4), "CubeBlock/LargeBlockInteriorWall") and js("window.__bm.state.edits.length") == 3,
          js("document.getElementById('build-status').textContent"))
    js("window.__bm.select({g: 0, b: %s})" % blk((0, 2, 3)))
    js("(() => { const c = window.__view.camera; c.position.set(2.5 * 2.5, 2 * 2.5, 3 * 2.5); c.lookAt(-5, 2 * 2.5, 3 * 2.5); c.updateMatrixWorld(); })()")
    js("document.getElementById('pop-wall-out').click()", wait=False)
    time.sleep(0.5); idle()
    check("the hull's wall: refused, said why, no edit kept", js("window.__bm.state.edits.length") == 3 and "hull" in js("document.getElementById('build-status').textContent"),
          js("document.getElementById('build-status').textContent"))
    js("window.__bm.select({g: 0, b: window.__bm.state.grids[0].blocks.find(b => b.name === 'Battery')})")
    check("a machine selected: no wall buttons", js("document.getElementById('pop-wall').hidden") is True)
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
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
