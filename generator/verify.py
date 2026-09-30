"""Verification: a built blueprint against its source, field by field (lib/verify.py's categories: blocks,
colour, names, settings, automation, state, inventory, grids, caches), with the names exact (the III
branch's replica renamed "OFSV III" to "OFSV IIIa"; a reproduction keeps every name) and no III loadout
rules; then the game's own check (OfflineBaker check-bp).

  compare(generated, reference) -> {category: (matched, total)}, diffs
  check_bp(path) -> (ok, text)
"""
import os
import subprocess

from .lib import bpdump, verify as lib_verify
from . import convert

CATEGORIES = ("blocks", "colour", "names", "settings", "automation", "state", "inventory", "grids", "caches")


def compare(generated, reference):
    keep = lib_verify.rename
    lib_verify.rename = lambda s: s                   # exact names
    try:
        sc = lib_verify.compare(bpdump.load(generated), bpdump.load(reference), None)
    finally:
        lib_verify.rename = keep
    return {c: sc.cats.get(c, (0, 0)) for c in CATEGORIES}, sc.diffs


def check_bp(path):
    """(clean, summary line, problem lines) from the game's own blueprint check."""
    if not os.path.exists(convert.OFFLINE_BAKER):
        return None, "OfflineBaker isn't built", []
    p = subprocess.run([convert.OFFLINE_BAKER, "check-bp", path], capture_output=True, text=True, timeout=900)
    text = (p.stdout + p.stderr).strip().splitlines()
    problems = sorted(line.strip() for line in text if line.strip().startswith("problem:"))
    return p.returncode == 0, text[-1] if text else "", problems


def summary(cats):
    m = sum(v[0] for v in cats.values())
    n = sum(v[1] for v in cats.values())
    return m, n, 100.0 * m / n if n else 100.0
