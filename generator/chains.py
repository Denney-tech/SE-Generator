"""Generation chains: iterative growth, a build from a build (the owner, 2026-10-02).

A chain starts at a source. Each generation is built from the one before it (generation 1 from the source), with its
own request: fidelity and targets are relative to its parent, not to the source. Generating from a generation in the
middle drops the ones after it: the chain continues from there, no branches are kept.

  build/generator/chains/<chain>/chain.json      {id, source, created, gens: [{n, parent, bp, src, request, time,
                                                  name, warnings}]}
  build/generator/chains/<chain>/gen-<n>/        bp.sbc and what travels with it (grow.json, stretch.json,
                                                  edits.json), request.json

  record(chain, parent, bp, request, source)     a built blueprint as generation parent + 1 (a new chain without an
                                                  id, or when parent is 0 and none is named): the chain
  load(chain)                                    the chain
  gen(chain, n=None)                             a generation's row (the last without n)

The viewer's two buttons (Generate from source, Generate from this generation) and `reproduce --from-chain
CHAIN[:N]` both record through here.
"""
import json
import os
import re
import shutil
import time

from .paths import BUILD

ROOT = os.path.join(BUILD, "chains")
SIDECARS = ("grow.json", "stretch.json", "edits.json", "zones.json", "manual.json")


def _dir(chain):
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", chain or ""):
        raise ValueError("not a chain id: %r" % (chain,))
    return os.path.join(ROOT, chain)


def load(chain):
    try:
        return json.load(open(os.path.join(_dir(chain), "chain.json"), encoding="utf-8"))
    except OSError:
        raise ValueError("no chain %r under %s" % (chain, ROOT))


def _save(c):
    d = _dir(c["id"])
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, "chain.json.part")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(c, f, indent=1)
    os.replace(tmp, os.path.join(d, "chain.json"))


def gen(chain, n=None):
    c = load(chain)
    if not c["gens"]:
        raise ValueError("chain %s has no generation yet" % chain)
    if n is None:
        return c["gens"][-1]
    row = next((g for g in c["gens"] if g["n"] == int(n)), None)
    if row is None:
        raise ValueError("chain %s has generations 1 to %d (asked: %s)" % (chain, len(c["gens"]), n))
    return row


def _new_id(source):
    name = re.sub(r"[^A-Za-z0-9]+", "-", str(source).split(":", 1)[-1])[-40:].strip("-") or "design"
    base = time.strftime("%Y%m%d-%H%M%S-") + name
    cid, i = base, 1
    while os.path.exists(os.path.join(ROOT, cid)):
        i += 1
        cid = "%s-%d" % (base, i)
    return cid


def record(chain, parent, bp, request, source, name=None, warnings=0):
    """The built blueprint `bp` as generation parent + 1 of `chain` (None, or parent 0 with no chain: a new chain from
    `source`). Generations after `parent` are dropped. The blueprint and its sidecars are copied into the chain, so a
    later build of the same settings elsewhere can't change it. Returns the chain."""
    parent = int(parent or 0)
    c = None
    if chain:
        try:
            c = load(chain)
        except ValueError:
            c = None
    if c is None or parent == 0 and c.get("source") != source:
        c = {"id": _new_id(source), "source": source, "created": time.strftime("%Y-%m-%d %H:%M:%S"), "gens": []}
        parent = 0
    if parent > len(c["gens"]):
        raise ValueError("chain %s has %d generations: none to build generation %d from" % (
            c["id"], len(c["gens"]), parent + 1))
    d = _dir(c["id"])
    for g in c["gens"][parent:]:                           # generating mid-chain: what came after is dropped
        shutil.rmtree(os.path.join(d, "gen-%d" % g["n"]), ignore_errors=True)
    c["gens"] = c["gens"][:parent]
    n = parent + 1
    dest = os.path.join(d, "gen-%d" % n)
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    out = os.path.join(dest, "bp.sbc")
    shutil.copyfile(bp, out)
    for side in SIDECARS:
        p = os.path.join(os.path.dirname(bp), side)
        if os.path.exists(p):
            shutil.copyfile(p, os.path.join(dest, side))
    req = {k: v for k, v in (request or {}).items() if k != "chain"}
    with open(os.path.join(dest, "request.json"), "w", encoding="utf-8") as f:
        json.dump(req, f, indent=1, default=str)
    c["gens"].append({"n": n, "parent": parent, "bp": out, "src": "file:" + out,
                      "request": json.loads(json.dumps(req, default=str)),
                      "time": time.strftime("%Y-%m-%d %H:%M:%S"), "name": name, "warnings": int(warnings or 0)})
    _save(c)
    return c
