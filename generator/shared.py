"""The shared instance: one viewer state for every page and for the command line.

  python -m generator serve --shared-instance     every page open on the server shows the same thing
  python -m generator shared                       what's loaded there (--json: the whole state)
  python -m generator shared show <source>         load a source in every page
  python -m generator shared show <source> --room N    ... with room N's zones selected and everything else cut away
  python -m generator shared --settings FILE       the panel's settings, as Export settings saves them (replay runs it)
  python -m generator shared --copy DIR            the shown blueprint, copied
  python -m generator <command> shared ...         'shared' as a source: the blueprint shown there

Without --shared-instance each page keeps a state of its own (the default) and none of this applies.

The state is a set of sections, each replaced whole by whoever changes it (the last writer wins):
  design   the source, the panel's settings, the generation chain, the blueprint shown
  view     the cutaway, the analysis overlay and its zone selection, the render settings, the camera
  build    build mode: on or off, the hand edits, the selected block
  live     live mode: on or off, the ship the steps apply to, the steps taken (Undo step works from any page)
  result   the last build's outcome (its message, targets and log)
  busy     a build is running (who started it, when): every page shows it and none starts another
A page posts a section when the user changes something in it and applies the sections others post (a post made
without having seen the section's latest change is refused, so the newer change stands); a build from the
command line posts design and result, so the pages show it. The server keeps the state in memory and in
build/generator/viewer/shared.json (with its port: how the command line finds it), so it survives a restart.
"""
import json
import os
import sys
import threading
import time

from . import paths

FILE = os.path.join(paths.BUILD, "viewer", "shared.json")
SECTIONS = ("design", "view", "build", "live", "result", "busy")
WAIT = 20                          # seconds a page's request for changes is held open
BUSY_STALE = 15 * 60               # seconds: a build marked running longer ago than this is taken as dead

ON = False
_cond = threading.Condition()
_state = {"rev": 0, "sections": {}}
_port = None
_timer = None


# ---- the server's side
def start(port):
    """Shared mode on: the last shared state (if the file has one) is what the pages open on."""
    global ON, _port
    ON, _port = True, port
    try:
        old = json.load(open(FILE, encoding="utf-8"))
        _state["rev"] = int(old.get("rev", 0))
        _state["sections"] = {k: v for k, v in (old.get("sections") or {}).items() if k in SECTIONS}
    except (OSError, ValueError):
        pass
    if (_state["sections"].get("busy") or {}).get("data", {}).get("on"):
        update("server", {"busy": {"on": False}})         # a build the last server left marked running
    _save()


def _save():
    global _timer
    with _cond:
        _timer = None
        body = json.dumps({"port": _port, "rev": _state["rev"], "sections": _state["sections"]})
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    tmp = FILE + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(body)
    os.replace(tmp, FILE)


def update(client, sections, bases=None):
    """Sections replaced: {name: data}. bases: {name: the section's revision the poster last saw}; a section someone
    else has changed since is left as it is (a page's late follow-up mustn't undo a newer change: the page takes the
    newer one instead). Returns (the new revision, the names refused)."""
    global _timer
    refused = []
    with _cond:
        for name, data in sections.items():
            if name not in SECTIONS:
                continue
            now = _state["sections"].get(name)
            if bases and name in bases and now and now["by"] != client and now["rev"] > bases[name]:
                refused.append(name)
                continue
            _state["rev"] += 1
            _state["sections"][name] = {"rev": _state["rev"], "by": client, "data": data}
        _cond.notify_all()
        if _timer is None:                                # written a moment later: a moving camera posts often
            _timer = threading.Timer(0.5, _save)
            _timer.daemon = True
            _timer.start()
        return _state["rev"], refused


def changes(rev, wait=False):
    """The sections newer than rev: {rev, sections}. wait: held until there are some (WAIT seconds at most). A rev
    ahead of the server's (it restarted without its file) gets everything."""
    with _cond:
        if wait and 0 <= rev == _state["rev"]:
            _cond.wait(WAIT)
        if rev > _state["rev"]:
            rev = -1
        return {"shared": True, "rev": _state["rev"],
                "sections": {k: v for k, v in _state["sections"].items() if v["rev"] > rev}}


def _fresh(b):
    return b if b and b.get("on") and time.time() - b.get("since", 0) / 1000.0 < BUSY_STALE else None


def busy_now():
    """The running build's record ({on, src, from, since}), or None (the server's side)."""
    with _cond:
        return _fresh((_state["sections"].get("busy") or {}).get("data"))


def set_busy(on, src=None, who=None):
    update("server", {"busy": {"on": True, "src": src, "from": who, "since": int(time.time() * 1000)} if on
                      else {"on": False}})


def busy_text(b):
    return "a build is already running (started from %s, %d s ago): wait for it to finish" % (
        b.get("from") or "elsewhere", max(0, time.time() - b.get("since", 0) / 1000.0))


# ---- the command line's side: the server is asked over HTTP (the file says which port)
_claimed = False


def cli_claim(src):
    """A command-line build about to start: marked running in a shared instance. Returns why it can't (another build
    is running there), or None."""
    global _claimed
    st = state()
    if st is None:
        return None
    b = _fresh(section("busy", st))
    if b:
        return busy_text(b) + " (python -m generator shared --clear-busy if it died)"
    _claimed = push({"busy": {"on": True, "src": src, "from": "the command line", "since": int(time.time() * 1000)}})
    return None


def cli_release():
    global _claimed
    if _claimed:
        _claimed = False
        push({"busy": {"on": False}})


def _file():
    try:
        return json.load(open(FILE, encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _call(path, body=None, timeout=5):
    import urllib.request
    f = _file()
    if not f or not f.get("port"):
        return None
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (f["port"], path),
                                 data=json.dumps(body, default=_plain).encode("utf-8") if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8"))
    except (OSError, ValueError):
        return None


def _plain(o):
    from . import report
    return report._default(o)


def state():
    """The shared state as the server has it now; None when no shared server answers."""
    r = _call("/api/shared?rev=-1")
    return r if r and r.get("shared") else None


def push(sections):
    """Sections posted to a running shared server (every page shows them). False when there's none: nothing done.
    GEN_NO_SHARED=1 in the environment keeps a run's builds off the shared pages (test runs while the owner looks)."""
    import os
    if os.environ.get("GEN_NO_SHARED"):
        return False
    r = _call("/api/shared", {"client": "cli", "sections": sections})
    return bool(r and r.get("shared"))


def section(name, st=None):
    st = st or state()
    return ((st or {}).get("sections", {}).get(name) or {}).get("data")


def source():
    """The blueprint the shared instance shows, as a source; raises ValueError with why there's none."""
    st = state()
    if st is None:
        raise ValueError("no shared instance answers (start one: python -m generator serve --shared-instance)")
    d = section("design", st) or {}
    b = section("build", st) or {}
    src = (b.get("src") if b.get("on") else None) or d.get("shownSrc") or d.get("src")
    if not src:
        raise ValueError("the shared instance has nothing loaded")
    return src


def _key(cell):
    """A cell's key as the viewer makes it (app.js cellKey: quarter metres, joined)."""
    return ",".join("%g" % (round(x * 4) / 4.0 + 0.0) for x in cell)


def show(src, room=None):
    """A source loaded in every page. room: an air room's index (as the analysis lists it): its zones selected and
    everything outside them cut away, so the room is what's looked at."""
    now = int(time.time() * 1000)
    sections = {"design": {"src": src, "panelSrc": src, "request": None, "chain": None, "gens": 0, "bp": None,
                           "working": None, "shown": 0, "base": 0, "shownSrc": src, "stamp": now, "key": src},
                "build": {"on": False}}
    if room is not None:
        from . import analyze
        r = analyze.analyse(src, keep_overlay=True)
        zones = [{"label": z["label"], "keys": [_key(c) for c in z["cells"]]}
                 for z in (r.get("overlay") or {}).get("rooms", []) if z.get("room") == room]
        if not zones:
            raise ValueError("%s has no room %s" % (src, room))
        view = dict(section("view") or {})
        view.pop("cam", None)                              # each page frames the new design itself
        view.update(cut={a: {"on": False, "pos": 0, "flip": False} for a in "xyz"}, fade=view.get("fade", 0.1),
                    follow=view.get("follow", True), planes=view.get("planes", True), rooms=True, frame=False,
                    zoneCut=True, zones=zones, surround=view.get("surround", "studio"))
        sections["view"] = view
    return push(sections)


def publish_build(request, r, chain=None):
    """A command-line build shown in every page: its outcome, and (built) its settings and the ship. chain: the
    chain's record when the build became a generation of one."""
    now = int(time.time() * 1000)
    sections = {"result": {"n": now, "req": request, "r": r, "from": "the command line"}}
    if r.get("status") == "built":
        src = request.get("src", "")
        d = {"src": src, "panelSrc": src, "request": request, "chain": None, "gens": 0, "bp": "file:" + r["bp"],
             "working": None, "shown": -1, "base": 0, "shownSrc": "file:" + r["bp"], "stamp": now,
             "key": "file:%s#%d" % (r["bp"], now)}
        if chain:                                            # a generation: shown, the panel on its parent
            g = chain["gens"][-1]
            parent = chain["gens"][g["parent"] - 1]["src"] if g.get("parent") else chain["source"]
            d.update(src=chain["source"], panelSrc=parent, chain=chain["id"], gens=len(chain["gens"]), bp=g["src"],
                     shown=g["n"], base=g["n"], shownSrc=g["src"], key="%s#%s" % (g["src"], g["time"]))
        sections["design"] = d
        sections["build"] = {"on": False}
    return push(sections)


def main(a):
    """python -m generator shared [show SOURCE] [--json] [--settings FILE] [--copy DIR] [--clear-busy]"""
    if a.clear_busy:
        if not push({"busy": {"on": False}}):
            sys.exit("error: no shared instance answers")
        print("cleared: no build is marked running")
        return 0
    if a.action == "show":
        if not a.value:
            sys.exit("error: shared show takes a source")
        try:
            ok = show(a.value, a.room)
        except ValueError as e:
            sys.exit("error: %s" % e)
        if not ok:
            sys.exit("error: no shared instance answers (start one: python -m generator serve --shared-instance)")
        print("shown in every page: %s%s" % (a.value, "" if a.room is None else ", room %d cut out" % a.room))
        return 0
    st = state()
    if st is None:
        f = _file()
        if not f or not f.get("sections"):
            sys.exit("error: no shared instance answers, and none has run (python -m generator serve --shared-instance)")
        sys.stderr.write("note: no shared instance answers; this is its last state (%s)\n" % FILE)
        st = f
    if a.json:
        print(json.dumps(st, indent=1))
        return 0
    d, v, b = section("design", st) or {}, section("view", st) or {}, section("build", st) or {}
    req = d.get("request") or {}
    print("source     %s" % (d.get("src") or "(nothing loaded)"))
    shown = d.get("shown", 0)
    print("shown      %s%s" % ((b.get("src") if b.get("on") else None) or d.get("shownSrc") or "-",
                               "  (the source)" if shown == 0 else "  (generation %d)" % shown if shown > 0
                               else "  (a working copy)"))
    if d.get("chain"):
        print("chain      %s, %d generation%s" % (d["chain"], d.get("gens", 0), "" if d.get("gens") == 1 else "s"))
    if req:
        bits = ["fidelity %s" % req.get("fidelity", 1)]
        if (req.get("stretch") or {}).get("by"):
            bits.append("stretch %s" % req["stretch"]["by"])
        if req.get("targets"):
            bits.append("targets " + ", ".join("%s %s" % kv for kv in req["targets"].items()))
        if req.get("grow"):
            bits.append("%d grown compartment(s)" % len(req["grow"]))
        if req.get("auto"):
            bits.append("auto " + ", ".join(req["auto"]))
        print("settings   " + "; ".join(bits))
    lv = section("live", st) or {}
    if lv.get("on"):
        print("live mode  on, %d step%s (undo: %d)" % (lv.get("steps", 0), "" if lv.get("steps") == 1 else "s",
                                                      len(lv.get("history") or [])))
    bz = _fresh(section("busy", st))
    if bz:
        print("building   " + busy_text(bz))
    if b.get("on"):
        print("build mode on, %d hand edit%s" % (len(b.get("edits") or []), "" if len(b.get("edits") or []) == 1 else "s"))
    cut = [k for k, c in (v.get("cut") or {}).items() if c.get("on")]
    if cut or v.get("zones"):
        print("view       %s" % "; ".join(x for x in ("cutaway " + ",".join(cut) if cut else "",
                                                       "%d zone(s) selected" % len(v["zones"]) if v.get("zones") else "") if x))
    if a.settings:
        if not req:
            sys.exit("error: the shared instance has no settings yet (nothing loaded)")
        out = dict(req)
        out.setdefault("src", d.get("src"))
        with open(a.settings, "w", encoding="utf-8") as f:
            json.dump({"note": "the shared instance's settings (python -m generator replay FILE)", "request": out}, f, indent=1)
        print("wrote", a.settings)
    if a.copy:
        import shutil
        from . import blueprint
        try:
            p = blueprint.find(source())
        except ValueError as e:
            sys.exit("error: %s" % e)
        os.makedirs(a.copy, exist_ok=True)
        print("wrote", shutil.copy2(p, os.path.join(a.copy, os.path.basename(p))))
    return 0
