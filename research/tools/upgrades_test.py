"""Upgrade modules (the owner, 2026-11-18; stages/upgrades.py): every upgrade port a module fits with all its own ports
aligned, the kinds dealt from the mix knob. On a stand-in site: one machine in open space.
Run from the repository's root: python research/tools/upgrades_test.py"""
import sys

sys.path.insert(0, ".")
from generator.stages import upgrades as U  # noqa: E402
from generator.stages.skin import cells_of  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else " | " + str(detail)))
    if not ok:
        fails.append(name)


class Site:
    """The parts of adjust.Site the module fitting reads."""

    def __init__(self, machine, blocked=()):
        self.gi = 0
        self.anchors = [machine]
        self.occ = {c: machine for c in cells_of(machine)}
        for c in blocked:
            self.occ[c] = {"key": "CubeBlock/LargeBlockArmorBlock"}
        self.others, self.walk, self.n = set(), set(), 0

    def new_eid(self):
        self.n += 1
        return str(100 + self.n)

    def add(self, a, changes):
        self.anchors.append(a)
        for c in cells_of(a):
            self.occ[c] = a
        changes.append(("add", a))


def machine(key):
    return {"grid": 0, "key": key, "min": [0, 0, 0], "fwd": "Forward", "up": "Up",
            "xml": '<MyObjectBuilder_CubeBlock><SubtypeName>%s</SubtypeName><EntityId>1</EntityId><Min x="0" y="0" z="0" />'
                   '<BlockOrientation Forward="Forward" Up="Up" /><ColorMaskHSV x="0" y="0" z="0" /></MyObjectBuilder_CubeBlock>'
                   % key.split("/")[1]}


def aligned(m, mods):
    """Every module port faces one of the machine's (the cell in front of it, the opposite way)."""
    want = {(tuple(int(c[i]) + int(d[i]) for i in range(3)), tuple(-int(v) for v in d))
            for c, d in U._ports_of(m["key"], m["fwd"], m["up"], m["min"])}
    for a in mods:
        for c, d in U._ports_of(a["key"], a["fwd"], a["up"], a["min"]):
            if (tuple(int(v) for v in c), tuple(int(v) for v in d)) not in want:
                return False
    return True


for key, mix in (("Refinery/LargeRefineryIndustrial", "effectiveness+productivity"),
                 ("Assembler/LargeAssemblerIndustrial", "productivity+energy")):
    m = machine(key)
    site, changes = Site(m), []
    fam = "refineries" if key.startswith("Refinery") else "assemblers"
    notes = U.fit(site, ("upgrades:%s=%s" % (fam, mix),), changes)
    mods = [a for k, a in changes]
    kinds = sorted(a["key"].split("/")[1] for a in mods)
    print("  ", key.split("/")[1], notes)
    check("%s: 4 modules on its 8 ports, the mix dealt 2 and 2" % key.split("/")[1],
          len(mods) == 4 and len(set(kinds)) == 2 and kinds.count(kinds[0]) == 2, kinds)
    check("%s: every module's ports aligned with the machine's, nothing in the machine" % key.split("/")[1],
          aligned(m, mods) and not any(c in cells_of(m) for a in mods for c in cells_of(a)))
# a block in front of one pair of ports: that module place is lost, the rest fit
m = machine("Refinery/LargeRefineryIndustrial")
front = sorted({tuple(int(c[i]) + int(d[i]) for i in range(3)) for c, d in U._ports_of(m["key"], "Forward", "Up", (0, 0, 0))})
site, changes = Site(m, blocked=[front[0]]), []
U.fit(site, ("upgrades:refineries=productivity",), changes)
check("a port blocked: the module there left out, the others placed", len(changes) == 3, len(changes))
check("no knob, no modules", U.fit(Site(machine("Refinery/LargeRefineryIndustrial")), (), []) == [])
print("FAILED: %s" % fails if fails else "all passed")
sys.exit(1 if fails else 0)
