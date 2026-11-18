"""The Build panel's selected grid (plan Phase 3): the Grid picker's grid owns the target table and Crew and
passengers; each grid keeps its own and the request carries them as "grid:G:..." entries. On the Stellar Horizon
(docked craft 15 with its joint's sub-grid 16, 17, 25). Starts its own server and browser, and kills both (by
process and profile folder) at the end.
Run from the repository's root: python research/tools/grid_targets_ui_test.py"""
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

SRC = "corpus:3607699942"
PORT, DBG = 8798, 9338
server = subprocess.Popen([sys.executable, "-m", "generator", "serve", "--port", str(PORT)], cwd=ROOT,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
profile = tempfile.mkdtemp(prefix="se-gen-gridui-")
fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))
    if not ok:
        fails.append(name)


try:
    for _ in range(120):
        if shot._up(PORT):
            break
        time.sleep(0.5)
    url = "http://127.0.0.1:%d/?%s" % (PORT, urllib.parse.urlencode({"src": SRC, "detail": 1, "tex": 0}))
    subprocess.Popen([shot.browser(), "--headless=new", "--no-first-run", "--user-data-dir=" + profile,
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
    ws = websocket.create_connection(ws_url, timeout=300)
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

    def until(expr, secs=300):
        t = time.time()
        while time.time() - t < secs:
            if js(expr):
                return True
            time.sleep(0.5)
        return False

    def pick(g):
        js("(() => { const s = document.getElementById('sf-grid'); s.value = '%s'; s.dispatchEvent(new Event('change')); })()" % g)

    def row(target, mode, amount):
        js("(() => { const tr = document.querySelector('#targets tbody tr[data-target=\"%s\"]'); tr.querySelector('select').value = '%s';"
           " const i = tr.querySelector('input'); i.value = %s; i.dispatchEvent(new Event('input')); })()" % (target, mode, amount))

    def row_value(target):
        return js("(() => { const tr = document.querySelector('#targets tbody tr[data-target=\"%s\"]'); return tr ? tr.querySelector('select').value + tr.querySelector('input').value : null; })()" % target)

    scope = "document.getElementById('grid-scope').textContent"
    check("the design and its grid tree loaded", until("document.querySelectorAll('#sf-grid option').length > 5"),
          js("document.querySelectorAll('#sf-grid option').length"))
    check("the picker sits over the panel, outside Per-stage fidelity",
          js("!document.getElementById('sf-grid').closest('#stage-fid')"))
    main_cargo = js("document.querySelector('#targets tbody tr[data-target=\"cargo\"] td.num').textContent")
    row("cargo", "x", 1.5)
    pick(17)
    check("a docked craft picked: its own rows (measured on its own)",
          until("%s.includes('grid 17') && !%s.includes('Reading')" % (scope, scope), 600)
          and js("document.querySelector('#targets tbody tr[data-target=\"cargo\"] td.num').textContent") != main_cargo,
          [js(scope), main_cargo])
    check("its table starts unchanged", row_value("cargo") == "x1", row_value("cargo"))
    row("cargo", "+", 2)
    js("(() => { const set = (id, v) => { const e = document.getElementById(id); e.value = v; e.dispatchEvent(new Event('input')); };"
       " set('comp-crew', 1); set('comp-crew-tier', 'cryo'); })()")
    req = json.loads(js("JSON.stringify(window.__request())"))
    check("the request: the main grid's target as it was, the craft's under its grid",
          req["targets"].get("cargo") == "x1.5" and req["targets"].get("grid:17:cargo") == "+2", req["targets"])
    check("the craft's crew as its grid's entry", "grid:17:crew:1:cryo" in req["auto"]
          and not any(x.startswith("crew:") for x in req["auto"]), req["auto"])
    pick("")
    check("back on the main grid: its own values", row_value("cargo") == "x1.5" and js("document.getElementById('comp-crew').value") == "",
          [row_value("cargo"), js("document.getElementById('comp-crew').value")])
    check("the scope names the craft with targets", "17" in (js(scope) or ""), js(scope))
    pick(16)
    check("a joint's sub-grid: no targets table, said why", js("document.getElementById('targets').hidden")
          and "joint" in (js(scope) or ""), js(scope))
    pick(17)
    until("%s.includes('grid 17')" % scope, 60)
    check("the craft again: its values kept", row_value("cargo") == "+2"
          and js("document.getElementById('comp-crew').value") == "1", row_value("cargo"))
    js("window.__applySettings(Object.assign(window.__request(), {targets: {'grid:17:cargo': '=9'}, auto: ['grid:17:passengers:2:luxury']}))")
    check("a saved request back into the panel, by grid", row_value("cargo") == "=9"
          and js("document.getElementById('comp-pax').value") == "2" and js("document.getElementById('comp-crew').value") == "",
          [row_value("cargo"), js("document.getElementById('comp-pax').value")])
    pick("")
    check("and the main grid's cleared", row_value("cargo") == "x1", row_value("cargo"))
    print("page errors:", js("JSON.stringify((window.__errors || []).slice(0, 5))"))
    ws.close()
finally:
    name = os.path.basename(profile)
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*%s*' -and $_.Name -notin 'powershell.exe','python.exe','bash.exe' }" % name)
    subprocess.run(["powershell", "-NoProfile", "-Command", ps + " | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    left = subprocess.run(["powershell", "-NoProfile", "-Command", "(" + ps + " | Measure-Object).Count"], capture_output=True, text=True).stdout.strip()
    print("browser processes left with this profile:", left, "| server alive:", shot._up(PORT))
    shutil.rmtree(profile, ignore_errors=True)
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
