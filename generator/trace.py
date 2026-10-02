"""The build trace: what a build is doing, step by step, as it does it (flushed line by line, so a stalled or looping
build shows where it is).

  start(level, path=None, echo=False)   level 0 off, 1 steps, 2 detail; path default build/generator/trace.log (the
                                        previous build's kept as trace.prev.log); echo: stderr too
  t(level, where, fmt, *args)           a line: seconds since start, where (stage or function), the message
  on(level) -> bool                     whether that level is traced (to skip costly detail)
  stop()

  level 1  stages, targets, each placement step (what was placed, how long it took)
  level 2  detail: candidates found, places tried and why they were refused, walk and air checks

Turned on by `reproduce`/`replay` -v / -vv (or --trace-file), GEN_TRACE=N, and for every viewer build at level 1
(build/generator/viewer/trace.log; the Build panel's "Build log detail" raises it).
"""
import os
import sys
import threading
import time

_lock = threading.Lock()
_state = {"level": 0, "file": None, "t0": 0.0, "echo": False}


def start(level=None, path=None, echo=False):
    from . import paths
    if level is None:
        try:
            level = int(os.environ.get("GEN_TRACE") or 0)
        except ValueError:
            level = 0
    stop()
    if level <= 0:
        return
    path = path or os.path.join(paths.BUILD, "trace.log")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        prev = os.path.splitext(path)[0] + ".prev.log"
        try:
            os.replace(path, prev)
        except OSError:
            pass
    with _lock:
        _state.update(level=level, file=open(path, "w", encoding="utf-8", buffering=1), t0=time.time(), echo=echo)
    t(1, "trace", "level %d, started %s, pid %d", level, time.strftime("%Y-%m-%d %H:%M:%S"), os.getpid())


def on(level):
    return _state["level"] >= level and _state["file"] is not None


def t(level, where, fmt, *args):
    if not on(level):
        return
    try:
        msg = fmt % args if args else fmt
    except (TypeError, ValueError):
        msg = "%s %r" % (fmt, args)
    line = "%8.2f  %-10s %s%s" % (time.time() - _state["t0"], where, "  " * (level - 1), msg)
    with _lock:
        f = _state["file"]
        if f is not None:
            f.write(line + "\n")
            f.flush()
    if _state["echo"]:
        sys.stderr.write(line + "\n")
        sys.stderr.flush()


def stop():
    with _lock:
        f = _state["file"]
        if f is not None:
            f.write("%8.2f  %-10s done\n" % (time.time() - _state["t0"], "trace"))
            f.close()
        _state.update(level=0, file=None)
