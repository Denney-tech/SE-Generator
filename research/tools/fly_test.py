"""The viewer's flying camera (the owner, 2026-11-20: "use asdwc and the space bar to move the camera around the same way
I would as a character or spectator camera in the game"), in a headless browser (Chrome DevTools protocol): W along
the view, S back, A and D sideways, Space up, C down, Shift faster; the orbit's centre moves with the camera; keys
typed in a field don't fly; Space doesn't scroll or press a focused button. Starts its own server and browser, and
kills both (by process and profile folder) at the end.

  python research/tools/fly_test.py [SOURCE]   (default corpus:3360816659)"""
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

SRC = sys.argv[1] if len(sys.argv) > 1 else "corpus:3360816659"
PORT, DBG = 8796, 9336
server = subprocess.Popen([sys.executable, "-m", "generator", "serve", "--port", str(PORT)], cwd=ROOT,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
profile = tempfile.mkdtemp(prefix="se-gen-fly-")
browser = None
fails = []
VERBOSE = os.environ.get("FLY_VERBOSE")


def check(name, ok, detail=""):
    if VERBOSE:
        print("     ", detail)
    print(("ok   " if ok else "FAIL ") + name + (" | " + str(detail) if detail and not ok else ""))
    if not ok:
        fails.append(name)


try:
    for _ in range(120):
        if shot._up(PORT):
            break
        time.sleep(0.5)
    url = "http://127.0.0.1:%d/?%s" % (PORT, urllib.parse.urlencode({"src": SRC, "detail": 3, "tex": 0}))
    browser = subprocess.Popen([shot.browser(), "--headless=new", "--no-first-run", "--user-data-dir=" + profile,
                                "--remote-debugging-port=%d" % DBG, "--remote-allow-origins=*", "--window-size=1200,800",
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

    def state():
        return json.loads(js("JSON.stringify((() => { const v = window.__view, d = new v.camera.constructor().position; "
                             "v.camera.getWorldDirection(d); return {p: v.camera.position.toArray(), "
                             "t: v.controls.target.toArray(), d: d.toArray()}; })())"))

    def hold(code, secs, shift=False, target="document.body"):
        ev = "{code: '%s', key: '%s', shiftKey: %s, bubbles: true, cancelable: true}" % (
            code, " " if code == "Space" else code[-1].lower(), "true" if shift else "false")
        if shift:
            js("%s.dispatchEvent(new KeyboardEvent('keydown', {code: 'ShiftLeft', key: 'Shift', bubbles: true}))" % target)
        down = js("%s.dispatchEvent(new KeyboardEvent('keydown', %s))" % (target, ev))
        time.sleep(secs)
        js("%s.dispatchEvent(new KeyboardEvent('keyup', %s))" % (target, ev))
        if shift:
            js("%s.dispatchEvent(new KeyboardEvent('keyup', {code: 'ShiftLeft', key: 'Shift', bubbles: true}))" % target)
        time.sleep(0.1)
        return down                                     # (false: the page prevented the key's default)

    def moved(a, b):
        return [b["p"][i] - a["p"][i] for i in range(3)], [b["t"][i] - a["t"][i] for i in range(3)]

    def dot(u, v):
        return sum(x * y for x, y in zip(u, v))

    def norm(u):
        return dot(u, u) ** 0.5

    if not until("!!window.__view && document.getElementById('info').textContent.includes('blocks')", 400):
        check("page loaded", False)
        raise SystemExit(1)
    # distances: 10 m/s, each frame's step capped at 0.1 s, so a slow headless renderer covers less than 6 m in 0.6 s
    s0 = state()
    hold("KeyW", 0.6)
    s1 = state()
    dp, dt = moved(s0, s1)
    check("W: forward along the view", norm(dp) > 0.5 and dot(dp, s0["d"]) > 0.95 * norm(dp), [dp, s0["d"]])
    check("the orbit's centre moves with it", all(abs(dp[i] - dt[i]) < 1e-6 for i in range(3)), [dp, dt])
    hold("KeyS", 0.6)
    dp, _ = moved(s1, state())
    check("S: back", dot(dp, s0["d"]) < -0.95 * norm(dp) and norm(dp) > 0.5, dp)
    s2 = state()
    hold("KeyD", 0.6)
    dp, _ = moved(s2, state())
    d_side = dp
    check("D: sideways, level with the view (no climb)", norm(dp) > 0.5 and abs(dot(dp, s0["d"])) < 0.05 * norm(dp)
          and abs(dp[1]) < 0.05 * norm(dp), dp)
    s3 = state()
    down = hold("Space", 0.6)
    dp, _ = moved(s3, state())
    check("Space: up", dp[1] > 0.5 and abs(dp[0]) + abs(dp[2]) < 0.05 * dp[1], dp)
    check("Space's default prevented (no scroll, no button)", down is False, down)
    s4 = state()
    hold("KeyC", 0.6)
    dp, _ = moved(s4, state())
    check("C: down", dp[1] < -0.5 and abs(dp[0]) + abs(dp[2]) < 0.05 * -dp[1], dp)
    s5 = state()
    hold("KeyA", 0.6)
    slow, _ = moved(s5, state())
    s5 = state()
    hold("KeyA", 0.6, shift=True)
    fast, _ = moved(s5, state())
    check("A: sideways, opposite D (Shift too)", dot(slow, d_side) < -0.95 * norm(slow) * norm(d_side)
          and dot(slow, fast) > 0.95 * norm(slow) * norm(fast), [slow, fast, d_side])
    check("Shift: faster (5x; at least 2.5x allowing for frame rate)", norm(fast) > 2.5 * norm(slow), [norm(slow), norm(fast)])
    s6 = state()
    js("(() => { const i = document.querySelector('input[type=number], input[type=text]'); i.focus(); window.__flyField = i; })()")
    hold("KeyW", 0.4, target="window.__flyField")
    dp, _ = moved(s6, state())
    check("typing in a field doesn't fly", norm(dp) < 1e-6, dp)
    errs = js("JSON.stringify((window.__errors || []).slice(0, 5))")
    print("page errors:", errs)
    ws.close()
finally:
    if browser is not None:
        shot.close_browser(browser, profile)
    else:
        shutil.rmtree(profile, ignore_errors=True)
    if server is not None:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0)
    name = os.path.basename(profile)
    ps = ("(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*%s*' -and $_.Name -notin "
          "'powershell.exe','python.exe','bash.exe' } | Measure-Object).Count" % name)
    left = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.strip()
    print("browser processes left with this profile:", left, "| server alive:", shot._up(PORT),
          "| profile folder left:", os.path.exists(profile))
print("FAILED: %s" % fails if fails else "all passed")
