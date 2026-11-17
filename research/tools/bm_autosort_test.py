"""Auto-sort layout in the viewer (the two-deck ship autosort_ship.py writes). Drive the viewer's build mode in a headless browser (Chrome DevTools protocol): group select, move, turn, remove,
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
PORT, DBG = 8794, 9334
SHOT = sys.argv[2] if len(sys.argv) > 2 else None
server = subprocess.Popen([sys.executable, "-m", "generator", "serve", "--port", str(PORT)], cwd=ROOT,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
profile = tempfile.mkdtemp(prefix="se-gen-bmsort-")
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

    # the closet on the upper deck painted galley (the design keeps galleys on the lower deck), then Auto-sort
    js("window.__bm.layout.allow(['cargo hold=any'])")
    js("window.__bm.room.set(true)")
    r = json.loads(js("window.__bm.room.fetch(0, [4, 5, 3]).then(r => JSON.stringify(r && {n: r.cells.length}))"))
    check("the closet selected", r and r["n"] == 7, r)
    js("document.getElementById('br2-label').value = 'galley'")
    js("document.getElementById('br2-zone').click()", wait=False)
    time.sleep(0.5); idle()
    js("document.getElementById('br2-layout').click()", wait=False)
    check("Check the layout: one against it", until("/1 against the layout/.test(document.getElementById('br2-layout-note').textContent)", 120),
          js("document.getElementById('br2-layout-note').textContent"))
    js("document.getElementById('br2-autosort').click()", wait=False)
    check("Auto-sort layout: it fits afterwards", until("/fits the layout/.test(document.getElementById('br2-layout-note').textContent)", 240),
          js("document.getElementById('br2-layout-note').textContent") + " | " + js("document.getElementById('br2-layout-list').textContent"))
    chest = json.loads(js("JSON.stringify(window.__bm.state.grids[0].blocks.find(b => b.name === 'Chest').min)"))
    check("the chest is on the lower deck, two edits (the paint, the move), the move reported",
          chest[1] == 1 and js("window.__bm.state.edits.length") == 2 and "moved from deck 2 to deck 1" in js("document.getElementById('br2-layout-list').textContent"),
          [chest, js("document.getElementById('br2-layout-list').textContent")])
    js("document.getElementById('build-undo').click()", wait=False)
    time.sleep(0.5); idle()
    chest = json.loads(js("JSON.stringify(window.__bm.state.grids[0].blocks.find(b => b.name === 'Chest').min)"))
    check("Undo takes the move back", chest[1] == 5 and js("window.__bm.state.edits.length") == 1, chest)
    # a zone painted on the open upper deck, walled in from the Zones panel
    js("window.__bm.room.set(false)")
    n_before = js("window.__bm.state.edits.length")
    js("window.__bm.apply({op: 'zone', grid: 0, cells: [[8, 5, 2], [9, 5, 2], [8, 5, 3], [9, 5, 3]], label: 'lounge'}, null)")
    idle()
    js("document.getElementById('build-zones-btn').click()", wait=False)
    js("[...document.querySelectorAll('#bz-list .row')].find(r => r.textContent.startsWith('lounge')).querySelector('button.wall').click()", wait=False)
    time.sleep(0.5); idle()
    r = json.loads(js("window.__bm.room.fetch(0, [8, 5, 2]).then(r => JSON.stringify(r && {n: r.cells.length, doors: r.doors.length}))"))
    check("Wall it in: the lounge is a closed room of its 4 cells with a door, two edits more",
          r and r["n"] == 4 and r["doors"] == 1 and js("window.__bm.state.edits.length") == n_before + 2,
          [r, js("document.getElementById('build-status').textContent")])
    js("document.getElementById('bz-close').click()", wait=False)
    check("the build panel's option is off by default", js("JSON.stringify(window.__bm.layout.request())") == "[]")
    js("document.getElementById('layout-sort').checked = true")
    req = json.loads(js("JSON.stringify(window.__bm.layout.request())"))
    check("on: the build asks for the sort, with the knobs set in build mode", req == ["layout:sort", "layout:cargo hold=any"], req)
    js("document.getElementById('layout-sort').checked = false")
    js("window.__bm.layout.allow([])")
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
