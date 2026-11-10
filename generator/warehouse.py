"""A warehouse hall (the owner, 2026-11-09: the Lormar's decks that share the hangars' height become one large room,
the cargo warehouse, reached from the four hangars by secondary inner hangar doors, "like a large warehouse with lots
of cargo-related greebling"; built first as a template, designs/warehouse, iterated in short passes and then used by
the Lormar's programme as it is).

A hall is a section's deck that rises to a later level (interior.py, a section's "halls"), its decks between
dropped; "use": "warehouse" lays it out from a template (designs/warehouse/warehouse.json, its knobs below).

  plan(tpl, ctx)    the layout of one hall deck, by plan cell: docks at the hangars, aisles, a container yard round
                    the core, shelving rows and pallet stacks beyond a ring aisle, ceiling lights, floor paint
  build(lay, ...)   its blocks, after the deck's floors and walls

Layout (each knob in the template):
  docks       at each recess (a hangar mouth) the hall's floor reaches: the back wall opened for a row of airtight
              hangar door segments (door_width of the mouth's width, 3 cells tall: the segments fold up into their
              top cells) and a personnel door either side; inside, a loading zone `depth` cells deep kept clear,
              its border floor striped (Hazard skin); cargo terminals either side of the door, rotating amber lights
              over it, warning signs by the personnel doors
  aisles      the cross through the axis (aisle_half each side: hangar to core), an apron round everything the
              circulation stands in (stairwells, elevator shafts), and a ring aisle (ring_at of the way out from the
              core apron to the walls)
  yard        inside the ring: 3 x 3 x 3 cargo containers (working cargo) on a lattice `gap` apart, mirrored
  racks       outside the ring: rows running out toward the walls, back to back, `period` cells a pair and its
              aisle, broken every `run` cells; shelves `rows` high, their open side to the aisle; some places pallet
              stacks instead (freight, crates, barrels, bins: `pallet_share`)
  lights      ceiling lights on a lattice `every` cells, off-white (the palette's warehouse light)
Every free cell is checked reachable from the docks; the report counts what isn't.
"""
import collections
import zlib

DIRS4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
NAME_OF = {(1, 0): "Right", (-1, 0): "Left", (0, 1): "Backward", (0, -1): "Forward"}
HANGAR_DOOR = "AirtightHangarDoor/"             # 1 wide, 3 tall: the door folds up into its top cell
DOOR = "Door/"
CONTAINERS = ("CargoContainer/LargeBlockLargeContainer", "CargoContainer/LargeBlockLargeIndustrialContainer")
SHELVES = ("CubeBlock/StorageShelf1", "CubeBlock/StorageShelf2", "CubeBlock/StorageShelf3")   # open at Backward
PALLETS = ("CubeBlock/Freight1", "CubeBlock/Freight2", "CubeBlock/Freight3", "TerminalBlock/LargeCrate",
           "CubeBlock/LargeBarrelStack", "CubeBlock/LargeBarrelThree", "CubeBlock/LargeStorageBin3",
           "CubeBlock/LargeStorageBin2")
TERMINAL = "CargoContainer/LargeBlockCargoTerminal"
BEACON_LIGHT = "ReflectorLight/RotatingLightLarge"   # mounts on its Backward face
SIGN = "CubeBlock/LargeWarningSign4"                # "Storage"; mounts on its Forward face
SIGN_DOOR = "CubeBlock/LargeWarningSign2"           # "Access"
CEILING_LIGHT = "InteriorLight/SmallLight"          # mounts on its Backward face: Forward down, it hangs
DEFAULTS = {
    "aisle_half": 2, "apron": 2, "ring_at": 0.45, "ring_width": 2,
    "dock": {"depth": 6, "door_width": 0.65, "rows": 3},
    "yard": {"gap": 2, "keys": list(CONTAINERS)},
    "racks": {"period": 4, "run": 6, "rows": 3, "shelves": list(SHELVES), "pallets": list(PALLETS),
              "pallet_share": 0.3, "pallet_rows": 2},
    "lights": {"every": 4, "colour": [235, 240, 255], "intensity": 3, "radius": 12},
    "beacon": {"colour": [255, 150, 20]},
    "floor": {"aisle": [72, 74, 78], "store": [46, 48, 52], "dock": [86, 88, 92], "stripe": [200, 160, 30],
              "stripe_skin": "Hazard_Armor", "skin": "Weldless"},
}


def _knobs(tpl):
    k = {}
    for key, v in DEFAULTS.items():
        k[key] = dict(v, **(tpl.get(key) or {})) if isinstance(v, dict) else tpl.get(key, v)
    return k


def _h(*a):
    """A stable hash of a cell (the layout's variety, the same every build)."""
    return zlib.crc32(repr(a).encode()) & 0xFFFF


def _light_props(colour, intensity, radius):
    r, g, b = (c / 255.0 for c in colour)
    return [("Radius", radius), ("ColorRed", round(r, 3)), ("ColorGreen", round(g, 3)), ("ColorBlue", round(b, 3)),
            ("Intensity", intensity)]


def docks(cells, f, recesses, hull_at, kn):
    """The hangar docks the hall's floor reaches: [{wall: x or z of the back wall, axis, sign, centre, half (door
    half width), mouth (half width of the mouth), inward}]."""
    out = []
    y = f + 1
    for b in recesses:
        x0, y0, z0, x1, y1, z1 = b
        if not y0 <= y + 0.5 <= y1:
            continue
        cx, cz = (x0 + x1) / 2.0, (z0 + z1) / 2.0
        axis = 0 if abs(cx) >= abs(cz) else 1
        s = 1 if (cx if axis == 0 else cz) > 0 else -1
        face = (x0 if s > 0 else x1) if axis == 0 else (z0 if s > 0 else z1)
        wall = int(round(face - s * 0.5))
        lo, hi = (z0, z1) if axis == 0 else (x0, x1)
        across = [t for t in range(int(lo) - 1, int(hi) + 2) if lo <= t <= hi]
        mid = int(round((lo + hi) / 2.0))
        mouth = (len(across) - 1) // 2
        half = max(1, min(mouth - 2, int(round(kn["dock"]["door_width"] * len(across) / 2.0 - 0.5))))

        def cell(a, t, axis=axis):                                 # (bound now: each dock its own axis)
            return (a, t) if axis == 0 else (t, a)
        w0 = cell(wall, mid)
        if (w0[0], y, w0[1]) not in hull_at:                       # the back wall: the hull's cells
            continue
        if cell(wall - s, mid) not in cells:
            continue
        out.append({"axis": axis, "sign": s, "wall": wall, "centre": mid, "half": half, "mouth": mouth,
                    "cell": cell, "rows": kn["dock"]["rows"]})
    return out


def plan(tpl, cells, f, clear, keep, core, recesses, hull_at):
    """One hall deck's layout. cells: its walk cells (x, z), every quadrant; clear(x, z): clear rows over the
    floor; keep: cells the circulation needs kept clear; core: the plaza's half size; recesses: the hull's cuts;
    hull_at: the hull's cells. Returns {items: [(key, (x, y, z), fwd, up, extra)], floor: {(x, z): (rgb, skin)},
    label: {(x, z): what}, docks, report}."""
    kn = _knobs(tpl)
    a = int(kn["aisle_half"])
    out = {"items": [], "floor": {}, "label": {}, "docks": [], "walls_open": [], "report": collections.Counter()}
    if not cells:
        return out
    cheb = {c: max(abs(c[0]), abs(c[1])) for c in cells}
    R = max(cheb.values())
    apron = int(kn["apron"])
    near = set()
    for (x, z) in keep:
        for dx in range(-apron, apron + 1):
            for dz in range(-apron, apron + 1):
                near.add((x + dx, z + dz))
    ring0 = int(round(core + apron + 1 + (R - core - apron - 1) * kn["ring_at"]))
    ring1 = ring0 + int(kn["ring_width"])
    # docks first: their zones are clear
    dk = docks(cells, f, recesses, hull_at, kn)
    dock_cells, stripe = set(), set()
    for d in dk:
        s, cell = d["sign"], d["cell"]
        depth = int(kn["dock"]["depth"])
        w = d["half"] + 1
        for i in range(1, depth + 1):
            for t in range(d["centre"] - w, d["centre"] + w + 1):
                c = cell(d["wall"] - s * i, t)
                if c in cells:
                    dock_cells.add(c)
                    if i == depth or abs(t - d["centre"]) == w:
                        stripe.add(c)
        out["docks"].append(d)
    zone = {}
    for c in cells:
        x, z = c
        if c in near or c in dock_cells or abs(x) <= a or abs(z) <= a or cheb[c] <= core + apron:
            zone[c] = "aisle"
        elif ring0 <= cheb[c] < ring1:
            zone[c] = "aisle"
        elif cheb[c] < ring0:
            zone[c] = "yard"
        else:
            zone[c] = "racks"
    taken = set()
    # the yard: 3 x 3 containers packed from the core out, each `gap` cells clear of the next (an aisle round
    # every one), the same in the four quadrants (each quadrant packed from its own corner of the cross)
    gap = int(kn["yard"]["gap"])
    keys = kn["yard"]["keys"]
    boxes = set()
    order = sorted((c for c in cells if c[0] > 0 and c[1] > 0 and zone.get(c) == "yard"),
                   key=lambda c: (cheb[c], c))
    for c in [m for c0 in order for m in ((c0[0], c0[1]), (-c0[0], c0[1]), (c0[0], -c0[1]), (-c0[0], -c0[1]))]:
        x, z = c
        sx, sz = (1 if x > 0 else -1), (1 if z > 0 else -1)
        foot = [(x + sx * i, z + sz * j) for i in range(3) for j in range(3)]
        if not all(zone.get(p) == "yard" and p not in taken for p in foot):
            continue
        if any((p[0] + i, p[1] + j) in boxes for p in foot for i in range(-gap, gap + 1) for j in range(-gap, gap + 1)):
            continue
        if min(clear(*p) for p in foot) < 3:
            continue
        mn = (min(p[0] for p in foot), f + 1, min(p[1] for p in foot))
        key = keys[_h(mn) % len(keys)]
        out["items"].append((key, mn, "Forward", "Up", {}))
        taken |= set(foot)
        boxes |= set(foot)
        out["report"]["containers"] += 1
    # racks: rows running out toward the walls, back to back
    rk = kn["racks"]
    per, run = int(rk["period"]), int(rk["run"])
    for c in sorted(cells):
        if zone[c] != "racks" or c in taken:
            continue
        x, z = c
        if abs(abs(x) - abs(z)) <= 1:                              # the seam where the two row directions meet
            zone[c] = "aisle"
            continue
        along_x = abs(x) >= abs(z)                                 # the band beside the x axis: rows along x
        t = (abs(z) if along_x else abs(x)) - (a + 1)
        s_ = cheb[c] - ring1
        if t % per >= 2 or (run and s_ % (run + 1) == run):
            zone[c] = "aisle"
            continue
        # the shelf's open side (Backward) to its aisle, its back (Forward) to the row's partner: the pair's first
        # row (t % per == 0) has its aisle at lower t, the second at higher t
        sgn = (1 if (z if along_x else x) > 0 else -1)
        f_ = sgn if t % per == 0 else -sgn                         # Forward: toward the partner row
        fwd_v = (0, f_) if along_x else (f_, 0)
        h = clear(x, z)
        if _h(c, "p") % 100 < rk["pallet_share"] * 100:
            n = max(0, min(int(rk["pallet_rows"]), h - 2))
            pal = rk["pallets"]
            for y in range(n):
                key = pal[_h(c, y) % len(pal)]
                out["items"].append((key, (x, f + 1 + y, z), NAME_OF[fwd_v], "Up", {}))
            out["report"]["pallets"] += n
        else:
            n = max(0, min(int(rk["rows"]), h - 2))
            sh = rk["shelves"]
            for y in range(n):
                out["items"].append((sh[_h(c, y) % len(sh)], (x, f + 1 + y, z), NAME_OF[fwd_v], "Up", {}))
            out["report"]["shelves"] += n
        taken.add(c)
    # reachable from the docks (or the core's apron if there are none)
    free = {c for c in cells if c not in taken}
    start = [c for c in dock_cells if c in free] or [c for c in free if cheb[c] <= core + apron + 1]
    seen, q = set(start), collections.deque(start)
    while q:
        c = q.popleft()
        for dx, dz in DIRS4:
            nb = (c[0] + dx, c[1] + dz)
            if nb in free and nb not in seen:
                seen.add(nb)
                q.append(nb)
    out["report"]["unreachable"] = len(free - seen)
    # ceiling lights on a lattice, over free cells, hanging from the ceiling
    L = kn["lights"]
    ev = int(L["every"])
    for c in sorted(free):
        x, z = c
        if (x - ev // 2) % ev or (z - ev // 2) % ev:
            continue
        h = clear(x, z)
        if h < 4:
            continue
        out["items"].append((CEILING_LIGHT, (x, f + h, z), "Down", "Forward",
                             {"name": "Warehouse Light", "props": _light_props(L["colour"], L["intensity"], L["radius"])}))
        out["report"]["lights"] += 1
    # floor paint and the plan's labels
    fl = kn["floor"]
    for c in cells:
        if c in stripe:
            out["floor"][c] = (fl["stripe"], fl["stripe_skin"])
        elif c in dock_cells:
            out["floor"][c] = (fl["dock"], fl["skin"])
        elif c in taken:
            out["floor"][c] = (fl["store"], fl["skin"])
        else:
            out["floor"][c] = (fl["aisle"], fl["skin"])
        out["label"][c] = "loading dock" if c in dock_cells else ("warehouse" if c not in taken else "storage")
    out["kn"] = kn
    return out


def build(lay, f, g, hull, put, placed, report, no0=0):
    """The hall's blocks: the inner hangar doors (the back wall's cells taken out of the hull), the dock fittings,
    then the layout's items."""
    kn = lay.get("kn") or _knobs({})
    y0 = f + 1
    beacon = _light_props(kn["beacon"]["colour"], 2, 6)
    for k, d in enumerate(lay["docks"]):
        s, cell, wall, mid = d["sign"], d["cell"], d["wall"], d["centre"]
        inward = cell(-s, 0)
        fwd = NAME_OF[inward]
        no = no0 + k + 1
        group = "Hangar %d Inner Door" % no
        for t in range(mid - d["half"], mid + d["half"] + 1):     # the hangar door: segments side by side
            for y in range(y0, y0 + d["rows"]):
                c = cell(wall, t)
                hull.pop((c[0], y, c[1]))
            c = cell(wall, t)
            b = g.place(HANGAR_DOOR, (c[0], y0, c[1]), fwd, "Up", color=None, name="%s %d" % (group, t - mid + d["half"] + 1),
                        group=group)
            placed[HANGAR_DOOR] += 1
        for side in (-1, 1):                                       # personnel doors either side
            t = mid + side * (d["half"] + 2)
            if abs(t - mid) > d["mouth"]:
                continue
            c = cell(wall, t)
            hull.pop((c[0], y0, c[1]))
            g.place(DOOR, (c[0], y0, c[1]), fwd, "Up", name="Hangar %d Personnel Door %s" % (no, "AB"[side > 0]))
            placed[DOOR] += 1
            inside = cell(wall - s, mid + side * (d["half"] + 1))  # a cargo terminal beside the hangar door
            put(TERMINAL, (inside[0], y0, inside[1]), NAME_OF[cell(s, 0)], "Up", name="Hangar %d Cargo Terminal %s"
                % (no, "AB"[side > 0]))
            sg = cell(wall - s, t)                                 # a sign by the personnel door, on the wall
            put(SIGN_DOOR, (sg[0], y0 + 1, sg[1]), NAME_OF[cell(s, 0)], "Up")
            bl = cell(wall - s, mid + side * (d["half"] + 1))      # rotating amber lights over the door
            put(BEACON_LIGHT, (bl[0], y0 + d["rows"], bl[1]), fwd, "Up",
                name="Hangar %d Door Beacon %s" % (no, "AB"[side > 0]), props=beacon + [("Enabled", "false")])
    for key, at, fwd, up, extra in lay["items"]:
        put(key, at, fwd, up, name=extra.get("name"), props=extra.get("props"))
