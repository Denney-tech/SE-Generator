"""In-game-look screenshots: the web viewer itself, opened by a headless browser (Edge or Chrome).

  python -m generator shot <source> <out.png> [--zoom Z] [--size 1600x1000] [--space] [--detail N] [--tex N]
                                              [--rooms] [--gpu]

The viewer draws the complete models, the game's materials, skins, armour patterns and edges, construction stages
and poses, so a shot looks as the viewer does (render.py stays the quick flat-shaded rasteriser). A viewer already
running on the port is used; otherwise one is started for the shot and stopped after. The browser renders on the
CPU (SwiftShader) unless --gpu: slower, but the same everywhere.
"""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

from . import paths

BROWSERS = [os.environ.get("SE_GEN_BROWSER", ""),
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            shutil.which("msedge") or "", shutil.which("chrome") or "", shutil.which("chromium") or ""]


EXTRA = 160                       # headless Edge's page is ~125 px shorter than its window; asked for, then cropped


def browser():
    for b in BROWSERS:
        if b and os.path.exists(b):
            return b
    raise SystemExit("error: no Edge or Chrome found for headless shots (set SE_GEN_BROWSER to one)")


def _up(port):
    try:
        urllib.request.urlopen("http://127.0.0.1:%d/api/schema" % port, timeout=2).read()
        return True
    except OSError:
        return False


def serve(port):
    """The viewer's server, started: the C# generator's where SE_GENERATOR_EXE names its SEGenerator.exe."""
    exe = os.environ.get("SE_GENERATOR_EXE")
    return subprocess.Popen(([exe] if exe else [sys.executable, "-m", "generator"]) + ["serve", "--port", str(port)],
                            cwd=paths.ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            env=dict(os.environ, SE_GENERATOR_DIR=paths.ROOT))


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def close_browser(proc, profile):
    """Every process of a headless browser run stopped: the one started, its tree, and any left that name the run's
    profile folder on their command line (a browser's helpers outlive the process that started them: left running
    they pile up, gigabytes of them); then the profile folder removed."""
    import shutil
    if proc is not None:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    if profile and os.name == "nt":
        name = os.path.basename(os.path.normpath(profile)).replace("'", "''")
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*%s*' -and "
                        "$_.Name -match 'msedge|chrome|chromium' } | ForEach-Object { Stop-Process -Id $_.ProcessId "
                        "-Force -ErrorAction SilentlyContinue }" % name], capture_output=True)
    if profile:
        shutil.rmtree(profile, ignore_errors=True)


def shot(source, out, zoom=1.0, size=(1600, 1000), space=False, detail=0, tex=512, rooms=False, gpu=False,
         port=8765, timeout=600, view=None, screens=None):
    """Screenshot the viewer showing source into out (PNG). Returns out."""
    out = os.path.abspath(out)
    server = None
    if not _up(port):
        port = _free_port()
        server = serve(port)
        for _ in range(120):
            if _up(port):
                break
            time.sleep(0.5)
        else:
            server.kill()
            raise SystemExit("error: the viewer didn't start on port %d" % port)
    query = urllib.parse.urlencode({"src": source, "ui": "0", "rooms": "1" if rooms else "0", "frame": "0",
                                    "zoom": zoom, "surround": "space" if space else "studio", "detail": detail,
                                    "tex": tex, **({"view": view} if view else {}),
                                    **({"screens": screens} if screens else {})})    # off, auto, on, offline
    profile = tempfile.mkdtemp(prefix="se-gen-shot-")
    tmp = out + ".part.png"
    if os.path.exists(tmp):
        os.remove(tmp)
    args = [browser(), "--headless=new", "--no-first-run", "--hide-scrollbars", "--user-data-dir=" + profile,
            "--window-size=%d,%d" % (size[0], size[1] + EXTRA), "--virtual-time-budget=90000", "--screenshot=" + tmp,
            "http://127.0.0.1:%d/?%s" % (port, query)]
    if not gpu:
        args[1:1] = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        start = time.time()
        while not os.path.exists(tmp):
            if time.time() - start > timeout:
                raise SystemExit("error: no screenshot after %d s (the source may be too large for a CPU render; "
                                 "try --detail 3 or --gpu)" % timeout)
            time.sleep(1)
        last = -1
        while os.path.getsize(tmp) != last:          # written out in full
            last = os.path.getsize(tmp)
            time.sleep(0.5)
        from PIL import Image
        with Image.open(tmp) as im:                     # the page is shorter than the window: keep the top
            im.crop((0, 0, size[0], min(size[1], im.height))).save(out)
        os.remove(tmp)
    finally:
        close_browser(proc, profile)
        if server:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True)
        shutil.rmtree(profile, ignore_errors=True)
    return out
