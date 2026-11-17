"""The moulded stretch's zone split (stretch._split): a walled zone takes a bulkhead station at each end facing open
air besides its floor; a stretch too short for its zones and bulkheads is refused. Run: python research/tools/stretch_split_test.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from generator.stretch import _split, _walled, min_cells  # noqa: E402

fails = []


def check(what, ok, got=None):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else "  got %r" % (got,)))
    if not ok:
        fails.append(what)


Z = ["galley", "farm", "office"]
check("open zones split as before (4 cells: 2, 1, 1)", _split(Z, set(), 4) == [[0, 1], [2], [3]], _split(Z, set(), 4))
check("open zones, 5 cells: 2, 2, 1", _split(Z, set(), 5) == [[0, 1], [2, 3], [4]], _split(Z, set(), 5))
check("the office walled: its floor between two bulkheads (5 cells)",
      _split(Z, {"office"}, 5) == [[0], [1], [2, 3, 4]], _split(Z, {"office"}, 5))
check("two walled zones side by side share a bulkhead (6 cells)",
      _split(Z, {"galley", "farm"}, 6) == [[0, 1, 2], [3, 4], [5]], _split(Z, {"galley", "farm"}, 6))
check("every zone walled: 7 cells", _split(Z, set(Z), 7) == [[0, 1, 2], [3, 4], [5, 6]], _split(Z, set(Z), 7))
try:
    _split(Z, {"office"}, 4)
    check("too short for the office's bulkheads: refused", False)
except ValueError as e:
    check("too short for the office's bulkheads: refused, naming 5 cells", "5 cells" in str(e), str(e))
check("rooms=office walls only the office", _walled({"zone": Z, "rooms": "enclosed", "enclose": ["office"]}) == {"office"})
check("rooms=enclosed walls every zone", _walled({"zone": Z, "rooms": "enclosed"}) == set(Z))
check("open rooms wall none", _walled({"zone": Z}) == set())
check("a side room takes no bulkheads (4 cells: 2, 1, 1)", _split(Z, {"office"}, 4, across=False) == [[0, 1], [2], [3]],
      _split(Z, {"office"}, 4, across=False))
check("min_cells: side rooms 3, across 5",
      min_cells({"zone": Z, "rooms": "enclosed", "enclose": ["office"]}) == 3
      and min_cells({"zone": Z, "rooms": "enclosed", "enclose": ["office"], "walls": "across"}) == 5)
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
