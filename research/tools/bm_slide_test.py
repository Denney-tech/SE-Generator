"""Rooms that move, the second slice, in the viewer: a room slid (the closet in a hall wall_test.py writes, WORK/slide/bp.sbc). Drive the viewer's build mode in a headless browser (Chrome DevTools protocol): group select, move, turn, remove,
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
PORT, DBG = 8795, 9335
SHOT = sys.argv[2] if len(sys.argv) > 2 else None
server = subprocess.Popen([sys.executable, "-m", "generator", "serve", "--port", str(PORT)], cwd=ROOT,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
profile = tempfile.mkdtemp(prefix="se-gen-bmslide-")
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

    js("window.__bm.room.set(true)")
    r = json.loads(js("window.__bm.room.fetch(0, [3, 1, 3]).then(r => JSON.stringify(r && {n: r.cells.length, blocks: r.blocks.map(b => b.name)}))"))
    check("the closet: 7 open cells, the chest", r and r["n"] == 7 and r["blocks"] == ["Chest"], r)
    js("(() => { const c = window.__view.camera; c.position.set(-20, 5, 10); c.up.set(0, 1, 0); c.lookAt(15, 5, 10); c.updateMatrixWorld(); })()")
    ax = json.loads(js("JSON.stringify((() => { const before = window.__bm.room.state.sel.seed.slice(); return before; })())"))
    n_before = js("window.__bm.state.edits.length")
    js("document.querySelector('#br2-slide button[data-dir=F]').click()", wait=False)
    time.sleep(0.5); idle()
    until("window.__bm.room.state.sel && window.__bm.room.state.sel.cells.length === 7 && !window.__bm.state.busy", 20)
    seed = json.loads(js("JSON.stringify(window.__bm.room.state.sel.seed)"))
    chest = json.loads(js("JSON.stringify(window.__bm.state.grids[0].blocks.find(b => b.name === 'Chest').min)"))
    d = [seed[i] - ax[i] for i in range(3)]
    check("Slide forward: one edit, the room selected at its new place, the chest with it",
          js("window.__bm.state.edits.length") == n_before + 1 and sorted(abs(v) for v in d) == [0, 0, 1]
          and chest == [3 + d[0], 1 + d[1], 4 + d[2]], [d, chest, js("document.getElementById('build-status').textContent")])
    for _ in range(12):                                # on until something is in the way: refused, the selection kept
        js("document.querySelector('#br2-slide button[data-dir=F]').click()", wait=False)
        time.sleep(0.4); idle()
        if "slide" in js("document.getElementById('build-status').textContent") and "(" in js("document.getElementById('build-status').textContent")[:2]:
            break
    st = js("document.getElementById('build-status').textContent")
    check("slid until refused: said why, the room still selected where it is",
          st.startswith("(slide") and js("window.__bm.room.state.sel && window.__bm.room.state.sel.cells.length") == 7, st)
    # Open it up: the closet's own walls and door go, the chest stays; Undo brings them back
    n_before = js("window.__bm.state.edits.length")
    doors = "window.__bm.state.grids[0].blocks.filter(b => b.name === 'Closet Door').length"
    js("document.getElementById('br2-open').click()", wait=False)
    time.sleep(0.5); idle()
    check("Open it up: one edit, the door gone, the chest still there",
          js("window.__bm.state.edits.length") == n_before + 1 and js(doors) == 0 and js("!!window.__bm.state.grids[0].blocks.find(b => b.name === 'Chest')"),
          js("document.getElementById('build-status').textContent"))
    js("document.getElementById('build-undo').click()", wait=False)
    time.sleep(0.5); idle()
    check("Undo brings the room back", js(doors) == 1)
    # Wall its zones in: part of the hall painted, then walled in from the hall's room panel
    js("window.__bm.apply({op: 'zone', grid: 0, cells: [[2, 1, 6], [3, 1, 6], [2, 1, 7], [3, 1, 7]], label: 'lounge'}, null)")
    idle()
    js("window.__bm.room.set(true)")
    js("window.__bm.room.fetch(0, [1, 1, 1])")
    n_before = js("window.__bm.state.edits.length")
    js("document.getElementById('br2-wallzones').click()", wait=False)
    time.sleep(0.5); idle()
    r = json.loads(js("window.__bm.room.fetch(0, [2, 1, 6]).then(r => JSON.stringify(r && {n: r.cells.length, doors: r.doors.length}))"))
    check("Wall its zones in: the lounge is a closed room of 4 cells with a door",
          js("window.__bm.state.edits.length") == n_before + 1 and r and r["n"] == 4 and r["doors"] == 1,
          [r, js("document.getElementById('build-status').textContent")])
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
