"""A warehouse hall (the owner, 2026-11-09: the Lormar's decks that share the hangars' height become one large room,
the cargo warehouse, reached from the four hangars by secondary inner hangar doors, "like a large warehouse with lots
of cargo-related greebling"; built first as a template, designs/warehouse, iterated in short passes and then used by
the Lormar's programme as it is).

A hall is a section's deck that rises to a later level (interior.py, a section's "halls"), its decks between
dropped; "use": "warehouse" lays it out from a template (designs/warehouse/warehouse.json, its knobs below). The
hall's stairwells stand in its corners, from the deck below to the deck above, with a landing every pitch between
(circulation.py); no elevator enters it (the owner, 2026-11-09).

  plan(tpl, cells, f, clear, keep, core, recesses, hull_at, hall)   the layout of one hall deck, by plan cell
  build(lay, f, g, hull, put, placed, report)                       its blocks, after the deck's floors and walls

Layout (each knob in the template):
  docks       at each recess (a hangar mouth) the hall's floor reaches: the back wall opened for a row of airtight
              hangar door segments (door_width of the mouth's width, 3 cells tall: the segments fold up into their
              top cells) and a personnel door either side; inside, a loading zone `depth` cells deep kept clear,
              its border floor striped (Hazard skin); cargo terminals either side of the door, rotating amber lights
              over it that spin while the door is open (an event controller on the door, the owner 2026-11-09),
              warning signs by the personnel doors
  pad         the middle kept clear for ships to land (pass 2: the core's stairs and elevators no longer stand in
              the hall), its edge striped
  aisles      the cross through the axis (aisle_half each side: hangar to pad), an apron round the stairwells,
              a ring aisle outside the yard
  yard        3 x 3 x 3 cargo containers in a band two containers deep round the pad, on a 3-cell lattice so that
              each touches its neighbours face to face: their conveyor ports meet, one connected cluster a quadrant
              (the owner, 2026-11-09: tight clusters, no mess of conveyors to join them later)
  racks       outside the ring: rows running out toward the walls, back to back, `period` cells a pair and its
              aisle, broken every `run` cells; shelves `rows` high (lower under a mezzanine), their open side to the
              aisle; some places pallet stacks instead (freight, crates, barrels, bins: `pallet_share`)
  mezzanine   at each of the stairwells' landings: a catwalk band `width` cells along every wall (and round the
              stairwells, so their landing doors open onto it), shelves along the wall side, railings on the open
              edge (the owner, 2026-11-09)
  control     at the top landing: a room hanging from the ceiling's middle, half size `half`, its floor ring of
              sloped windows facing down and out and a row of windows over it, a door on each side; bridges from
              the mezzanine along the axes to its doors; a hatch (a ladder shaft) up into the deck above
  gantries    beams along the top row every `every` cells across the hall, clear of the walkways
  lights      ceiling lights on a lattice `every` cells (the palette's warehouse light), and along the mezzanines
Every free floor cell is checked reachable from the docks; the report counts what isn't.
"""
import collections
import zlib

DIRS4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
NAME_OF = {(1, 0): "Right", (-1, 0): "Left", (0, 1): "Backward", (0, -1): "Forward"}
HANGAR_DOOR = "AirtightHangarDoor/"             # 1 wide, 3 tall: the door folds up into its top cell
# the Warfare 2 hangar doors (the owner, 2026-11-10: DLC variants first): the plain one at a row's ends, the windowed
# one over the middle third, "Warfare Hangar Door 2" between
HANGAR_END = "AirtightHangarDoor/AirtightHangarDoorWarfare2A"
HANGAR_WINDOWED = "AirtightHangarDoor/AirtightHangarDoorWarfare2B"
HANGAR_FILL = "AirtightHangarDoor/AirtightHangarDoorWarfare2C"


def hangar_pattern(n):
    """[key] for a row of n hangar door segments: ends, a centred middle third windowed (odd, so it stays
    centred in an odd row), the rest filler."""
    m = max(1, n // 3)
    if (n - m) % 2:
        m += 1
    lo = (n - m) // 2
    return [HANGAR_END if i in (0, n - 1) else HANGAR_WINDOWED if lo <= i < lo + m else HANGAR_FILL
            for i in range(n)]
DOOR = "Door/LargeBlockOffsetDoor"                  # the hangars' personnel doors: industrial (the owner's door themes)
CONTROL_DOOR = "Door/LargeBlockCentredDoorGlass"    # the control room: an office
CONTAINERS = ("CargoContainer/LargeBlockLargeContainer", "CargoContainer/LargeBlockLargeIndustrialContainer")
BULK = ("CargoContainer/LargeBlockBulkContainerA", "CargoContainer/LargeBlockBulkContainerB",
        "CargoContainer/LargeBlockBulkContainerC")     # Economy, 6 x 3 x 3, long along X
SHELVES = ("CubeBlock/StorageShelf1", "CubeBlock/StorageShelf2", "CubeBlock/StorageShelf3")   # open at Backward
PALLETS = ("CubeBlock/Freight1", "CubeBlock/Freight2", "CubeBlock/Freight3", "TerminalBlock/LargeCrate",
           "CubeBlock/LargeBarrelStack", "CubeBlock/LargeBarrelThree", "CubeBlock/LargeStorageBin3",
           "CubeBlock/LargeStorageBin2")
TERMINAL = "CargoContainer/LargeBlockCargoTerminal"
BEACON_LIGHT = "ReflectorLight/RotatingLightLarge"   # mounts on its Backward face
EVENTS = "EventControllerBlock/EventControllerLarge"
DOOR_EVENT = 9                                  # EventDoorOpened's UniqueSelectionId (EntityComponents.sbc): a
                                                # boolean event, raised as a door is told to open (slot 0) or close
SIGN_DOOR = "CubeBlock/LargeWarningSign2"           # "Access"; mounts on its Forward face
CEILING_LIGHT = "InteriorLight/SmallLight"          # mounts on its Backward face: Forward down, it hangs
BEAM = "CubeBlock/LargeGridBeamBlock"               # Heavy Industry; runs along its Forward axis (its mesh)
SLOPE_WINDOW = "CubeBlock/Window1x1Slope"           # its pane from its Forward face's bottom to its Backward face's
                                                    # top (its mesh): Forward inward, the glass faces down and out
WINDOW = "CubeBlock/LargeWindowSquare"              # a vertical pane at its Forward face
ARMOUR = "CubeBlock/LargeBlockArmorBlock"
LADDER = "Ladder2/LadderShaft"
DESK = "Cockpit/LargeBlockDesk"                     # mounts on its Forward face: its back to the window
HALF = "CubeBlock/LargeHalfArmorBlock"
HALF_POSE = ("Up", "Forward")                       # the half block in its cell's top half (its mesh)
PANEL = "CubeBlock/LargeArmorPanelLight"
PANEL_POSE = ("Left", "Forward")                    # the plate lying flat in its cell's bottom (its mesh)
# the control room's corners for the +x, +z corner, read from the meshes (the best of every 1 x 1 window in every
# pose against the shapes: a cone from the inner bottom corner for the domed lower corner, a quarter cylinder for
# the rounded upper one); the other corners turned about Up (_turn)
LOW_CORNER = ("CubeBlock/Window1x1Inv", "Forward", "Left")          # a triangle: y = u + w (the owner, pass 4)
HIGH_SLOPE = ("CubeBlock/BridgeWindow1x1Slope", "Left", "Up")       # Warfare 2, the +x side: Forward inward
HIGH_CORNER = ("CubeBlock/BridgeWindow1x1Face", "Forward", "Up")    # Warfare 2, a triangle: y = u + w
PANEL_TOP = ("Forward", "Left")                                      # the plate lying flat in its cell's top
# the triangle a lower corner window leaves open under the wider ring above (the outer half of the cell's floor,
# u + w >= 9 for the +x, +z corner): a triangle plate lying flat at the bottom of the cell over it (its mesh, exact)
CORNER_CAP = ("CubeBlock/LargeArmorSlopedSidePanelLight", "Backward", "Left")
QUAD_TURNS = {(1, 1): 0, (-1, 1): 1, (-1, -1): 2, (1, -1): 3}   # quarter turns about Up from the +x, +z corner
_TURN = {"Right": "Backward", "Backward": "Left", "Left": "Forward", "Forward": "Right", "Up": "Up", "Down": "Down"}


def _turn(name, k):
    """A direction turned k quarter turns about Up, (x, z) -> (-z, x): the +x, +z corner to the -x, +z one."""
    for _ in range(k):
        name = _TURN[name]
    return name
DEFAULTS = {
    "aisle_half": 2, "apron": 2, "ring_width": 2,
    "dock": {"depth": 6, "door_width": 0.65, "rows": 3},
    "pad": {"margin": 3},
    "yard": {"depth": 1, "zone_depth": 2, "gap": 2, "keys": list(CONTAINERS), "bulk": list(BULK), "bulk_share": 0.4,
             "corners": False},
    "racks": {"period": 4, "run": 6, "rows": 3, "shelves": list(SHELVES), "pallets": list(PALLETS),
              "pallet_share": 0.6},
    "mezzanine": {"width": 3, "shelf_rows": 2, "group": 3, "group_every": 10},
    # shelf stock levels (the owner, 2026-11-10): the share of full, half-stocked and empty shelves on the bottom,
    # middle and top rows (fuller low; overall about 40/40/20), never the bare frame
    "stock": {"bottom": [55, 35, 10], "middle": [40, 40, 20], "top": [25, 45, 30]},
    "control": {"half": 3, "half_tall": 5, "tall_from": 8, "bridge_half": 0, "bridge_half_tall": 1},
    "gantries": {"every": 0},                 # no ceiling beams (the owner, 2026-11-10); every N cells to bring them back
    "lights": {"every": 4, "colour": [235, 240, 255], "intensity": 3, "radius": 12},
    "beacon": {"colour": [255, 150, 20]},
    "floor": {"aisle": [72, 74, 78], "store": [46, 48, 52], "dock": [86, 88, 92], "stripe": [200, 160, 30],
              "stripe_skin": "Hazard_Armor", "skin": "Weldless"},
    "room": {"colour": [56, 60, 68], "skin": "SciFi_Armor"},
    "mezzanine_paint": {"colour": [62, 64, 70], "skin": "Weldless"},
    # the inner Imperial skin (the owner, 2026-11-11): GFA columns a cell inside the hull wherever it runs straight
    # and vertical; column styles by intent (imperial.py: w1a/w1b Interior Wall's lit strip / plain back, w2a/w2b
    # Interior Wall 2's faces): the field, a door's frame (and the lintel over it), an aisle's end, an axis; the
    # stairwells' own columns
    "skin": {"on": True, "colour": [150, 152, 158], "field": "w2a", "frame": "w1b", "aisle": "w1a", "axis": "w2b",
             "stairwell": {"field": "w1a", "frame": "w2b"},
             # the drum's diagonal faces (the owner, 2026-11-11: "squared off-ish with terracing"): past the docks'
             # mouths the hall's outline snaps to a `terrace`-cell lattice, so its walls run straight `terrace`
             # columns or more with square steps; the pockets cut off behind them stay closed (the docks' automation
             # hides there)
             "terrace": 4, "terrace_style": "w1a"},
    # the floor marking scheme (the interior samples, research/interior-surfaces.md): floor blocks with their faces
    # turned for intent instead of painted armour
    "markings": {"on": True},
}


def _knobs(tpl):
    k = {}
    for key, v in DEFAULTS.items():
        k[key] = dict(v, **(tpl.get(key) or {})) if isinstance(v, dict) else tpl.get(key, v)
    return k


def _h(*a):
    """A stable hash of a cell (the layout's variety, the same every build)."""
    return zlib.crc32(repr(a).encode()) & 0xFFFF


# a shelf's build ratio picks its model (MySlimBlock.CalculateCurrentModel; CubeBlocks_ScrapRacePack.sbc): up to 0.1
# the bare frame, up to 0.6 (0.5 for shelf 3) empty shelves, below 1 half stocked, 1 full
STOCK = {"full": None, "half": 0.8, "empty": 0.3}


def stock(kn, c, row, rows):
    """A shelf's props for its stock level: row 0 the bottom of `rows` (the knob's weights by row, a stable pick
    by cell and row)."""
    w = kn["stock"]["bottom" if row == 0 else "top" if row == rows - 1 else "middle"]
    pick = _h(c, row, "stock") % max(1, sum(w))
    level = "full" if pick < w[0] else "half" if pick < w[0] + w[1] else "empty"
    b = STOCK[level]
    return {"props": [("BuildPercent", b), ("IntegrityPercent", b)], "stock": level} if b else {"stock": level}


def _light_props(colour, intensity, radius):
    r, g, b = (c / 255.0 for c in colour)
    return [("Radius", radius), ("ColorRed", round(r, 3)), ("ColorGreen", round(g, 3)), ("ColorBlue", round(b, 3)),
            ("Intensity", intensity)]


def _hsv(rgb):
    import colorsys
    h, s, v = colorsys.rgb_to_hsv(*(c / 255.0 for c in rgb))
    return (h, s - 0.8, v - 0.45)


def docks(cells, f, recesses, hull_at, kn):
    """The hangar docks the hall's floor reaches: [{axis, sign, wall (x or z of the back wall), centre, half (the
    door's half width), mouth (the mouth's half width), cell(a, t) -> (x, z), rows}]."""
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


def markings(kn, cells, cheb, P, a, dk, dock_cells, pad, zone, ring1, shelf_cells, pallet_cells, passages, near):
    """The floor marking scheme (the owner, 2026-11-11; research/interior-surfaces.md): {(x, z): (key, fwd, up, rgb)}.
    The pad outlined in yellow lines (yellow outside) with corner marks; each dock's keep-clear zone edged in white
    bands, a divider down its middle and chevrons one lane in, one lane out; the cross aisles as Fieldwork lanes with
    white bands down the middle and yellow edges (yellow outside); the rack aisles grille; pallet spots corner
    marks; the rest plain plates."""
    from .interior_samples import tile
    fl = kn["floor"]
    out = {}

    from .interior_samples import _defs

    def put_(c, name, feat, rgb):
        key, fw, up = tile(name, feat)
        _defs(key)                                                 # (a mod's block: registered for the writer)
        out[c] = (key, fw, up, rgb)
    depth = int(kn["dock"]["depth"])
    dock_of = {}
    for d in dk:
        for i in range(1, depth + 1):
            for t in range(d["centre"] - d["half"] - 1, d["centre"] + d["half"] + 2):
                dock_of.setdefault(d["cell"](d["wall"] - d["sign"] * i, t), (d, i, t))
    for c in cells:
        x, z = c
        if c in passages:
            if passages[c] == 1:                                   # a personnel door's sill
                d = next(d for d in dk if c in [d["cell"](d["wall"] - d["sign"], t) for t in
                                                range(d["centre"] - d["mouth"], d["centre"] + d["mouth"] + 1)])
                put_(c, "hazard", d["cell"](d["sign"], 0), fl["dock"])
            else:
                put_(c, "g_plate", None, fl["dock"])
        elif c in dock_of:
            d, i, t = dock_of[c]
            along = "x" if d["axis"] == 0 else "z"
            across = "z" if d["axis"] == 0 else "x"
            w = d["half"] + 1
            inward = d["cell"](-d["sign"], 0)
            if i == depth:
                put_(c, "g_bands", across, fl["dock"])             # keep clear: the zone's inner edge
            elif abs(t - d["centre"]) == w:
                put_(c, "g_bands", along, fl["dock"])              # its sides
            elif t == d["centre"]:
                put_(c, "g_bands", along, fl["dock"])              # the divider
            elif i == depth - 1:                                   # one lane in, one out
                put_(c, "g_chevron", inward if t > d["centre"] else (-inward[0], -inward[1]), fl["dock"])
            else:
                put_(c, "g_plate", None, fl["dock"])
        elif c in pad:
            if cheb[c] == P:
                if abs(x) == abs(z):
                    put_(c, "g_corner", None, fl["dock"])
                else:
                    put_(c, "g_line", (1 if x > 0 else -1, 0) if abs(x) == P else (0, 1 if z > 0 else -1), fl["dock"])
            else:
                put_(c, "g_plate", None, fl["dock"])
        elif c in pallet_cells:
            put_(c, "g_corner", None, fl["store"])
        elif c in shelf_cells or zone.get(c) == "yard":
            put_(c, "plain", None, fl["store"])
        elif abs(x) <= a or abs(z) <= a:                           # the cross aisles: dock to pad
            run_x = abs(z) <= a and abs(x) >= abs(z)
            t = z if run_x else x
            if t == 0:
                put_(c, "g_bands", "x" if run_x else "z", fl["aisle"])
            elif abs(t) == a:
                put_(c, "g_line", (0, 1 if t > 0 else -1) if run_x else (1 if t > 0 else -1, 0), fl["aisle"])
            else:
                put_(c, "lane", "x" if run_x else "z", fl["aisle"])
        elif zone.get(c) == "aisle" and cheb[c] >= ring1 and c not in near:   # a rack aisle
            along_x = abs(x) >= abs(z)
            put_(c, "grille", (0, 1) if along_x else (1, 0), fl["store"])
        else:
            put_(c, "plain", None, fl["aisle"])
    return out


def plan(tpl, cells, f, clear, keep, core, recesses, hull_at, hall=None):
    """One hall deck's layout. cells: its walk cells (x, z), every quadrant; clear(x, z): clear rows over the
    floor; keep: the cells the circulation stands in; core: the plaza's half size; recesses: the hull's cuts;
    hull_at: the hull's cells; hall: circulation's entry for it ({landings, up_to, openings}). Returns {items:
    [(key, (x, y, z), fwd, up, extra)], floor: {(x, z): (rgb, skin)}, label, docks, open: cells kept free of floors,
    exclude: {floor row: plan cells kept out of the deck above}, report}."""
    kn = _knobs(tpl)
    a = int(kn["aisle_half"])
    out = {"items": [], "floor": {}, "label": {}, "docks": [], "open": set(), "exclude": collections.defaultdict(set),
           "beams": [], "report": collections.Counter()}
    if not cells:
        return out
    hall = hall or {}
    cheb = {c: max(abs(c[0]), abs(c[1])) for c in cells}
    height = max(clear(*c) for c in cells)
    tall = height >= int(kn["control"]["tall_from"])
    landings = sorted(L for L in hall.get("landings", []) if f + 1 < L < f + 1 + height)
    top_l = landings[-1] if landings else None
    apron = int(kn["apron"])
    near = set()
    for (x, z) in keep:
        for dx in range(-apron, apron + 1):
            for dz in range(-apron, apron + 1):
                near.add((x + dx, z + dz))
    R = int(kn["control"]["half_tall" if tall else "half"]) if top_l else 0
    P = max(R + int(kn["pad"]["margin"]), a + 2)                  # the pad's half size
    # docks: their zones are clear
    dk = docks(cells, f, recesses, hull_at, kn)
    sk = kn["skin"]
    terrace, pockets = {}, set()                                   # terrace wall cell -> its room sides; pockets
    S_ = int(sk.get("terrace") or 0)
    if sk.get("on") and S_ >= 3 and dk:
        m_ = max(d["mouth"] for d in dk) + 1                       # the diagonals: past every dock's mouth

        region = {c for c in cells if min(abs(c[0]), abs(c[1])) >= m_}
        # in each octant: u the outward coordinate, v the across one; bands of S_ along v, the wall at each band's
        # innermost reach of the hull (so a run is S_ long, the steps follow the hull), mirrored over the diagonal
        reach_ = collections.defaultdict(int)
        for c in cells:
            u, v = max(abs(c[0]), abs(c[1])), min(abs(c[0]), abs(c[1]))
            reach_[v] = max(reach_[v], u)
        lim = {}
        for v in sorted(reach_):
            if v < m_:
                continue
            k = (v - m_) // S_
            band = [w for w in range(m_ + k * S_, m_ + (k + 1) * S_) if w in reach_ and w <= reach_[w]]
            lim[v] = min(reach_[w] for w in band) if band else reach_[v]
        full = {c for c in region if max(abs(c[0]), abs(c[1])) <= lim.get(min(abs(c[0]), abs(c[1])), 10 ** 6)}
        kept_ = set(cells) - (region - full)
        seen_ = {c for c in kept_ if c not in region}             # only what still joins the hall's middle (a
        q_ = collections.deque(seen_)                              # stairwell can cut a pocket off behind it)
        while q_:
            c = q_.popleft()
            for n in DIRS4:
                nb = (c[0] + n[0], c[1] + n[1])
                if nb in kept_ and nb not in seen_:
                    seen_.add(nb)
                    q_.append(nb)
        kept_ = seen_
        removed = set(cells) - kept_
        for c in removed:
            sides = tuple(n for n in DIRS4 if (c[0] + n[0], c[1] + n[1]) in kept_)
            if sides:
                terrace[c] = sides
            elif any((c[0] + dx, c[1] + dz) in kept_ for dx in (1, -1) for dz in (1, -1)):
                terrace[c] = ()                                    # an inner step's corner (hidden: fills it)
            else:
                pockets.add(c)
        cells = kept_
        cheb = {c: max(abs(c[0]), abs(c[1])) for c in cells}
    out["pockets"] = pockets
    skin, passages = {}, {}                                        # skin cell -> its outward (hull) side
    if sk.get("on"):
        for d in dk:                                               # the openings before each dock's doors
            s_, cell_ = d["sign"], d["cell"]
            for t in range(d["centre"] - d["half"], d["centre"] + d["half"] + 1):
                passages[cell_(d["wall"] - s_, t)] = d["rows"]
            for side in (-1, 1):
                t = d["centre"] + side * (d["half"] + 2)
                if abs(t - d["centre"]) <= d["mouth"]:
                    passages[cell_(d["wall"] - s_, t)] = 1
        cand = {}
        for c in cells:
            outs = [n for n in DIRS4 if (c[0] + n[0], c[1] + n[1]) not in cells]
            if len(outs) != 1 or clear(*c) < height:               # a corner, or the hull not vertical over it
                continue
            n = outs[0]
            b = (c[0] + n[0], c[1] + n[1])
            if all((b[0], y, b[1]) in hull_at for y in range(f + 1, f + 1 + clear(*c))):
                cand[c] = n
        for c, n in cand.items():                                  # straight: a neighbour along it the same
            al = (n[1], n[0])
            if any(cand.get((c[0] + g_ * al[0], c[1] + g_ * al[1])) == n for g_ in (1, -1)) and c not in passages:
                skin[c] = n
        cells = set(cells) - set(skin)
        cheb = {c: max(abs(c[0]), abs(c[1])) for c in cells}
    out["skin"] = skin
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
    pad = {c for c in cells if cheb[c] <= P}
    stripe |= {c for c in pad if cheb[c] == P}
    # the mezzanine band: within `width` of the hall's edge (the hull, the stairwells)
    mz = kn["mezzanine"]
    mz_paint = kn["mezzanine_paint"]
    band, dist = set(), {}
    if landings:
        q = collections.deque()
        for c in cells:
            if any((c[0] + dx, c[1] + dz) not in cells for dx, dz in DIRS4):
                dist[c] = 1
                q.append(c)
        while q:
            c = q.popleft()
            if dist[c] >= int(mz["width"]):
                continue
            for dx, dz in DIRS4:
                nb = (c[0] + dx, c[1] + dz)
                if nb in cells and nb not in dist:
                    dist[nb] = dist[c] + 1
                    q.append(nb)
        band = set(dist)
    under = (min(landings) - 1) - (f + 1) if landings else 10 ** 6   # rows clear under the lowest mezzanine
    # zones
    yd = kn["yard"]
    m0 = -(-(P + int(yd["gap"]) - (a + 1)) // 3)                   # the yard's first lattice step past the pad
    m1 = m0 + int(yd["depth"])                                     # the containers' band
    ring0 = a + 1 + 3 * (m0 + int(yd.get("zone_depth", 2)))        # the yard's band (open where no container)
    ring1 = ring0 + int(kn["ring_width"])
    zone = {}
    for c in cells:
        x, z = c
        if c in pad or c in near or c in dock_cells or abs(x) <= a or abs(z) <= a:
            zone[c] = "aisle"
        elif ring0 <= cheb[c] < ring1:
            zone[c] = "aisle"
        elif cheb[c] < ring0:
            zone[c] = "yard"
        else:
            zone[c] = "racks"
    taken = set()
    # the yard: containers on a lattice anchored at the cross's edge, two deep round the pad, face to face
    keys = yd["keys"]
    bulk = yd.get("bulk") or []
    spots = {}                                                     # (i, j, sx, sz) -> its 3 x 3 footprint
    for i in range(0, m1 + 1):
        for j in range(0, m1 + 1):
            if not m0 <= max(i, j) < m1:
                continue
            for sx in (1, -1):
                for sz in (1, -1):
                    u0, v0 = a + 1 + 3 * i, a + 1 + 3 * j
                    foot = [(sx * (u0 + p), sz * (v0 + q_)) for p in range(3) for q_ in range(3)]
                    if not all(zone.get(p) == "yard" and p not in band for p in foot):
                        continue
                    if min(clear(*p) for p in foot) < 3:
                        continue
                    spots[(i, j, sx, sz)] = foot
    # bulk containers (Economy, 6 x 3 x 3: two lattice places end to end, the owner 2026-11-10): their conveyor
    # ports are at their end faces' middles, as a large container's are, so a cluster still joins up along the
    # bulk container's length; a pair is chosen by the hash, `bulk_share` of the places
    used = set()
    for sp in sorted(spots):
        if sp in used or not bulk or _h(sp, "bulk") % 100 >= float(yd.get("bulk_share", 0.4)) * 100:
            continue
        i, j, sx, sz = sp
        for nb, along_x in (((i + 1, j, sx, sz), True), ((i, j + 1, sx, sz), False)):
            if nb in spots and nb not in used:
                foot = spots[sp] + spots[nb]
                mn = (min(p[0] for p in foot), f + 1, min(p[1] for p in foot))
                out["items"].append((bulk[_h(sp, "b") % len(bulk)], mn, "Forward" if along_x else "Right", "Up", {}))
                taken |= set(foot)
                used |= {sp, nb}
                out["report"]["bulk containers"] += 1
                break
    for sp, foot in sorted(spots.items()):
        if sp in used:
            continue
        i, j, sx, sz = sp
        mn = (min(p[0] for p in foot), f + 1, min(p[1] for p in foot))
        out["items"].append((keys[_h(i, j, sx, sz) % len(keys)], mn, "Forward", "Up", {}))
        taken |= set(foot)
        out["report"]["containers"] += 1
    # the hall's corners at a large scale (the owner, 2026-11-10: at 1:4, large containers in the drum's corners,
    # even if only one fits without crowding the shelves): on each diagonal, the outermost 3 x 3 of the rack zone
    # with a free ring round it
    if yd.get("corners"):
        for sx in (1, -1):
            for sz in (1, -1):
                reach = max(cheb[c] for c in cells)
                for r0 in range(reach, ring1, -1):
                    foot = [(sx * (r0 - 3 + p), sz * (r0 - 3 + q_)) for p in range(3) for q_ in range(3)]
                    ring_ = {(c[0] + dx, c[1] + dz) for c in foot for dx in (-1, 0, 1) for dz in (-1, 0, 1)} - set(foot)
                    if all(zone.get(c) == "racks" and c not in taken and c not in band for c in foot) and                             all(c in cells and zone.get(c) in ("racks", "aisle") and c not in taken for c in ring_) and                             min(clear(*p) for p in foot) >= 3:
                        mn = (min(p[0] for p in foot), f + 1, min(p[1] for p in foot))
                        out["items"].append((keys[0], mn, "Forward", "Up", {}))
                        taken |= set(foot)
                        for c in ring_:
                            zone[c] = "aisle"
                            taken.discard(c)
                        out["report"]["corner containers"] += 1
                        corner_ring = ring_
                        out.setdefault("corner_rings", set()).update(ring_)
                        break
    for c in cells:                                                # lattice places no container took: aisle
        if zone[c] == "yard" and c not in taken:
            zone[c] = "aisle"
    # racks: rows running out toward the walls, back to back
    shelf_cells, pallet_cells = set(), set()
    rk = kn["racks"]
    per, run = int(rk["period"]), int(rk["run"])
    for c in sorted(cells):
        if zone[c] != "racks" or c in taken or c in out.get("corner_rings", ()):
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
        h = min(clear(x, z), under + 2) if c in band else clear(x, z)
        n = max(0, min(int(rk["rows"]), h - 2))                    # at most 3 on the floor (the owner, pass 4)
        sh = rk["shelves"]
        for y in range(n):
            st = stock(kn, c, y, n)
            out["items"].append((sh[_h(c, y) % len(sh)], (x, f + 1 + y, z), NAME_OF[fwd_v], "Up", st))
            out["report"]["shelves " + st["stock"]] += 1
        out["report"]["shelves"] += n
        if n:
            taken.add(c)
            shelf_cells.add(c)
    # pallets (crates, freight, barrels, bins), never stacked, never in a line of shelves (the owner, pass 4): one
    # at the dead end of an aisle between rows, against the wall
    pal = rk["pallets"]
    for c in sorted(cells):
        x, z = c
        if zone[c] != "aisle" or c in taken or c in near or c in dock_cells or c in pad:
            continue
        if cheb[c] < ring1 or not any((x + dx, z + dz) not in cells for dx, dz in DIRS4):
            continue
        along_x = abs(x) >= abs(z)
        t = (abs(z) if along_x else abs(x)) - (a + 1)
        if t % per != 2 or abs(abs(x) - abs(z)) <= 1:              # one of the aisle's two cells
            continue
        if _h(c, "p") % 100 >= rk["pallet_share"] * 100:
            continue
        out["items"].append((pal[_h(c) % len(pal)], (x, f + 1, z), "Forward", "Up", {}))
        taken.add(c)
        pallet_cells.add(c)
        out["report"]["pallets"] += 1
    # reachable from the docks (or the pad if there are none)
    free = {c for c in cells if c not in taken}
    start = [c for c in dock_cells if c in free] or [c for c in free if c in pad]
    seen, q = set(start), collections.deque(start)
    while q:
        c = q.popleft()
        for dx, dz in DIRS4:
            nb = (c[0] + dx, c[1] + dz)
            if nb in free and nb not in seen:
                seen.add(nb)
                q.append(nb)
    # dead pockets (a row's break against the wall, boxed in by its neighbours): a pallet in each, not stacked
    for c in sorted(free - seen):
        if c in pad or c in dock_cells or c in near:
            continue
        x, z = c
        out["items"].append((pal[_h(c) % len(pal)], (x, f + 1, z), "Forward", "Up", {}))
        taken.add(c)
        pallet_cells.add(c)
        free.discard(c)
        out["report"]["pallets"] += 1
    out["report"]["unreachable"] = len(free - seen)
    out["unreached"] = sorted(free - seen)
    walkway = set()                                                # (x, z) at the top landing that people walk
    # the mezzanines (the owner, 2026-11-09, pass 3): half blocks in the top half of the cell under each landing,
    # so the walkway is level with the stairwells' landings and shelves stand on it; railings on its open edges
    if landings:
        from .city import CATWALKS, RAILS, _pick
        bh = int(kn["control"]["bridge_half_tall" if tall else "bridge_half"])
        bridge = {c for c in cells if (abs(c[0]) <= bh or abs(c[1]) <= bh) and cheb[c] > R and c not in band}
        room = {c for c in cells if cheb[c] <= R}
        for L in landings:
            span = set(band) | (bridge if L == top_l else set())
            for c in sorted(band):
                x, z = c
                if clear(x, z) < L - f + 1:                         # the hull lower than the walkway's head room
                    continue
                out["items"].append((HALF, (x, L - 1, z), HALF_POSE[0], HALF_POSE[1], dict(mz_paint)))
                out["report"]["mezzanine"] += 1
                if L == top_l:
                    walkway.add(c)
                want = frozenset(d for d in DIRS4 if (x + d[0], z + d[1]) in cells and (x + d[0], z + d[1]) not in span)
                if want:                                           # the open edge: a railing
                    key, fw = _pick(RAILS, want)
                    out["items"].append((key, (x, L, z), fw, "Up", {}))
                    out["report"]["railings"] += 1
                elif dist.get(c) == 1 and c not in near:           # shelves on the wall side, standing on it
                    wall_d = next(((dx, dz) for dx, dz in DIRS4 if (x + dx, z + dz) not in cells), None)
                    along = (z if wall_d and wall_d[0] else x)
                    if wall_d and along % int(mz["group_every"]) < int(mz["group"]):   # short groups (pass 4)
                        top = f + clear(x, z)                      # the ceiling or the next mezzanine's floor
                        nxt = [M - 1 for M in landings if M > L]
                        top = min([top] + [y - 1 for y in nxt]) if nxt else top
                        ys = list(range(L, min(L + int(mz["shelf_rows"]), top + 1)))
                        for i, y in enumerate(ys):
                            st = stock(kn, c, i, len(ys))
                            out["items"].append((SHELVES[_h(c, y) % 3], (x, y, z), NAME_OF[wall_d], "Up", st))
                            out["report"]["shelves"] += 1
                            out["report"]["shelves " + st["stock"]] += 1
            # the bridges: catwalks a cell up from the old ones, their grating level with the half blocks' tops
            for c in sorted(bridge if L == top_l else ()):
                x, z = c
                want = frozenset(d for d in DIRS4 if (x + d[0], z + d[1]) in cells and (x + d[0], z + d[1])
                                 not in span and (x + d[0], z + d[1]) not in room)
                key, fw = _pick(CATWALKS, want)
                out["items"].append((key, (x, L, z), fw, "Up", {}))
                out["report"]["catwalks"] += 1
                walkway.add(c)
                # a catwalk mounts by its bottom only (and thin strips at its sides and ends, which hold the next
                # catwalk): its ends sit on a half block like the mezzanine's, or the bridge isn't fixed to anything
                # (the owner's paste of template 5, 2026-11-10: every bridge fell off)
                if any((x + dx, z + dz) in band or (x + dx, z + dz) in room for dx, dz in DIRS4):
                    out["items"].append((HALF, (x, L - 1, z), HALF_POSE[0], HALF_POSE[1], dict(mz_paint)))
                    out["report"]["mezzanine"] += 1
            for c in sorted(band):                                 # lights along it, hanging from what's over it
                x, z = c
                if dist.get(c) != 2 or (x + z) % 4:
                    continue
                nxt = [M - 1 for M in landings if M > L]
                top = (min(nxt) - 1) if nxt else f + clear(x, z)
                if top > L:
                    L_ = kn["lights"]
                    out["items"].append((CEILING_LIGHT, (x, top, z), "Down", "Forward",
                                         {"name": "Mezzanine Light",
                                          "props": _light_props(L_["colour"], max(1, L_["intensity"] - 1), 6)}))
                    out["report"]["lights"] += 1
        # the control room (pass 4, the owner's review): hanging from the ceiling's middle. Its floor light armour
        # panels lying in the top of the cell under the landing's row (level with the bridges and the mezzanine; the
        # room's own cells free for desks, doors and the hatch, each standing on a panel). Its sides one plane of
        # glass sloping down and in: in the landing's row sloped windows round half size R, over them bridge sloped
        # windows a cell further out (R + 1), so the panes line up; the corners triangles fitted to the slopes (base
        # corner windows below, bridge corner windows above, every piece and pose from the meshes), a panel capping
        # each lower corner's top where the wider ring above leaves it open (pass 5: a triangle plate, the owner).
        y0 = top_l                                                 # the row it stands in (the bridges' row)
        ceil = f + min(clear(*c) for c in cells if cheb[c] <= R + 1)   # its top row (the ceiling over it)
        hx, hz = -(R - 2), -(R - 2)
        desks = {(R - 1, -(R - 2)): (1, 0), (R - 2, R - 1): (0, 1), (-(R - 1), R - 2): (-1, 0),
                 (-(R - 2), -(R - 1)): (0, -1)}
        rc = kn["room"]
        ex = {"colour": rc["colour"], "skin": rc["skin"]}
        doors = {(R, 0): (1, 0), (-R, 0): (-1, 0), (0, R): (0, 1), (0, -R): (0, -1)}
        for x in range(-R, R + 1):                                 # the floor, a row down, plates at its top
            for z in range(-R, R + 1):
                if max(abs(x), abs(z)) < R or (x, z) in doors:
                    out["items"].append((PANEL, (x, y0 - 1, z), PANEL_TOP[0], PANEL_TOP[1], ex))
        for (x, z), ov in desks.items():                           # desks at the windows
            out["items"].append((DESK, (x, y0, z), NAME_OF[ov], "Up", {"name": "Warehouse Control Desk"}))
        up_to = hall.get("up_to")
        if up_to:                                                  # the hatch: through the ceiling into the deck above
            for y in range(y0, up_to + 1):
                out["items"].append((LADDER, (hx, y, hz), NAME_OF[(1, 0)], "Up", {"name": None}))
            out["open"].add((hx, up_to - 1, hz))
            out["exclude"][up_to - 1].add((hx, hz))

        def ring(r_, y, side, corner):
            for x in range(-r_, r_ + 1):
                for z in range(-r_, r_ + 1):
                    if max(abs(x), abs(z)) != r_:
                        continue
                    if abs(x) == r_ and abs(z) == r_:
                        k = QUAD_TURNS[(1 if x > 0 else -1, 1 if z > 0 else -1)]
                        out["items"].append((corner[0], (x, y, z), _turn(corner[1], k), _turn(corner[2], k), {}))
                        continue
                    out_v = (1 if x == r_ else -1, 0) if abs(x) == r_ else (0, 1 if z == r_ else -1)
                    if (x, z) in doors and y == y0:
                        out["items"].append((CONTROL_DOOR, (x, y, z), NAME_OF[out_v], "Up",
                                             {"name": "Warehouse Control Door %s" % NAME_OF[out_v]}))
                        continue
                    out["items"].append((side, (x, y, z), NAME_OF[(-out_v[0], -out_v[1])], "Up", {}))
        ring(R, y0, SLOPE_WINDOW, LOW_CORNER)                      # down and out, round the floor
        for y in range(y0 + 1, ceil + 1):
            if y == y0 + 1:
                ring(R + 1, y, HIGH_SLOPE[0], HIGH_CORNER)         # the same plane, a cell further out
                for sx in (1, -1):                                 # caps over the lower corners' gaps: a
                    for sz in (1, -1):                             # triangle plate, the windows' colour
                        k = QUAD_TURNS[(sx, sz)]
                        out["items"].append((CORNER_CAP[0], (sx * R, y, sz * R), _turn(CORNER_CAP[1], k),
                                             _turn(CORNER_CAP[2], k), {}))
            else:                                                  # (a taller hall's room: armour over the glass)
                for x in range(-(R + 1), R + 2):
                    for z in range(-(R + 1), R + 2):
                        if max(abs(x), abs(z)) == R + 1:
                            out["items"].append((ARMOUR, (x, y, z), "Forward", "Up", ex))
        out["items"].append((CEILING_LIGHT, (0, ceil, 0), "Down", "Forward",
                             {"name": "Warehouse Control Light", "props": _light_props([255, 244, 230], 2, 5)}))
        out["report"]["control_room"] = 2 * R + 1
        room = {c for c in cells if cheb[c] <= R + 1}
        walkway |= room
    # gantries: beams along x at the top row across the hall, clear of walkways, lights and the room
    gt = kn["gantries"]
    ev = int(gt["every"])
    L = kn["lights"]
    le = int(L["every"])
    lit = set()
    for c in sorted(free):
        x, z = c
        if (x - le // 2) % le or (z - le // 2) % le:
            continue
        h = clear(x, z)
        if h < 4 or c in walkway or (landings and c in band):
            continue
        out["items"].append((CEILING_LIGHT, (x, f + h, z), "Down", "Forward",
                             {"name": "Warehouse Light", "props": _light_props(L["colour"], L["intensity"], L["radius"])}))
        lit.add(c)
        out["report"]["lights"] += 1
    for c in sorted(cells):
        x, z = c
        if not ev or abs(z) <= R + 1 or (abs(z) - (R + 2)) % ev or c in lit or c in walkway or c in band:
            continue
        h = clear(x, z)
        if h < 4:
            continue
        out["items"].append((BEAM, (x, f + h, z), "Right", "Up", {}))
        out["report"]["beams"] += 1
    # the skin's columns: one block and pose top to bottom, the twins mirrored about each wall's middle; styled by
    # intent (a door's frame, the end of a rack aisle, an axis, the field)
    from . import imperial
    rack_aisle = {c for c in cells if zone.get(c) == "aisle" and cheb[c] >= ring1 and c not in taken}
    sk_col = sk.get("colour")
    for c, n in sorted(skin.items()):
        x, z = c
        al = (n[1], n[0])
        inner = (x - n[0], z - n[1])
        if any((x + g_ * al[0], z + g_ * al[1]) in passages for g_ in (1, -1)):
            style = sk["frame"]
        elif abs(x * al[0] + z * al[1]) <= a:
            style = sk["axis"]
        elif inner in rack_aisle:
            style = sk["aisle"]
        else:
            style = sk["field"]
        side = 1 if x * al[0] + z * al[1] >= 0 else -1
        key, fw, up = imperial.column(style, (-n[0], -n[1]), side)
        for y in range(f + 1, f + clear(x, z) + 1):
            out["items"].append((key, (x, y, z), fw, up, {"colour": sk_col}))
        out["report"]["skin columns"] += 1
    for c, sides in sorted(terrace.items()):                       # the terraces: straight runs, corners at steps
        x, z = c
        if len(sides) == 1:
            n = (-sides[0][0], -sides[0][1])                       # outward: toward the pocket
            al = (n[1], n[0])
            side = 1 if x * al[0] + z * al[1] >= 0 else -1
            key, fw, up = imperial.column(sk.get("terrace_style", sk["field"]), sides[0], side)
        else:
            nrm = [(-v[0], -v[1]) for v in sides] if sides else [(1 if x > 0 else -1, 0), (0, 1 if z > 0 else -1)]
            if len(nrm) == 1:
                nrm.append((nrm[0][1], nrm[0][0]))
            key, fw, up = imperial.corner(nrm[:2])
        for y in range(f + 1, f + clear(x, z) + 1):
            out["items"].append((key, (x, y, z), fw, up, {"colour": sk_col}))
        out["report"]["terrace columns"] += 1
    # each dock's automation (its beacons' event controller) hidden in the pocket nearest its doors (the owner)
    for d in dk:
        door_c = d["cell"](d["wall"], d["centre"])
        if pockets:
            out.setdefault("ec_spots", []).append(min(pockets, key=lambda c: (abs(c[0] - door_c[0]) +
                                                                             abs(c[1] - door_c[1]), c)))
        else:
            out.setdefault("ec_spots", []).append(None)
    for c, rows_ in sorted(passages.items()):                      # the lintels over the openings
        x, z = c
        outs = [m for m in DIRS4 if (x + m[0], z + m[1]) not in cells and (x + m[0], z + m[1]) not in skin]
        if not outs or c not in cells:
            continue
        n = outs[0]
        al = (n[1], n[0])
        side = 1 if x * al[0] + z * al[1] >= 0 else -1
        key, fw, up = imperial.column(sk["frame"], (-n[0], -n[1]), side)
        for y in range(f + 1 + rows_, f + clear(x, z) + 1):
            out["items"].append((key, (x, y, z), fw, up, {"colour": sk_col}))
    # floor paint and the plan's labels
    fl = kn["floor"]
    if kn["markings"].get("on"):
        out["floor_blocks"] = markings(kn, cells, cheb, P, a, dk, dock_cells, pad, zone, ring1, shelf_cells,
                                       pallet_cells, passages, near)
    for c in cells:
        if c in stripe:
            out["floor"][c] = (fl["stripe"], fl["stripe_skin"])
        elif c in dock_cells or c in pad:
            out["floor"][c] = (fl["dock"], fl["skin"])
        elif c in taken:
            out["floor"][c] = (fl["store"], fl["skin"])
        else:
            out["floor"][c] = (fl["aisle"], fl["skin"])
        out["label"][c] = ("loading dock" if c in dock_cells else "landing pad" if c in pad else
                           "warehouse" if c not in taken else "storage")
    out["kn"] = kn
    return out


def build(lay, f, g, hull, put, placed, report, no0=0):
    """The hall's blocks: the inner hangar doors (the back wall's cells taken out of the hull), the dock fittings
    and their beacons' automation, then the layout's items."""
    from .lib import sebp
    kn = lay.get("kn") or _knobs({})
    y0 = f + 1
    beacon = _light_props(kn["beacon"]["colour"], 2, 6)
    for k, d in enumerate(lay["docks"]):
        s, cell, wall, mid = d["sign"], d["cell"], d["wall"], d["centre"]
        inward = cell(-s, 0)
        fwd = NAME_OF[inward]
        no = no0 + k + 1
        group = "Hangar %d Inner Door" % no
        segs = []
        pattern = hangar_pattern(2 * d["half"] + 1)
        for t in range(mid - d["half"], mid + d["half"] + 1):     # the hangar door: segments side by side
            for y in range(y0, y0 + d["rows"]):
                c = cell(wall, t)
                hull.pop((c[0], y, c[1]))
            c = cell(wall, t)
            key_ = pattern[t - mid + d["half"]]
            segs.append(g.place(key_, (c[0], y0, c[1]), fwd, "Up", color=None,
                                name="%s %d" % (group, t - mid + d["half"] + 1), group=group))
            placed[key_] += 1
        beacons = []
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
            sg = cell(wall - (2 if lay.get("skin") else 1) * s, t)  # a sign over the personnel door, on the face
            put(SIGN_DOOR, (sg[0], y0 + 1, sg[1]), NAME_OF[cell(s, 0)], "Up")   # of the wall (the lintel), not in it
            # rotating amber lights over the door, on the hangar's side of the back wall (they warn the pilots; the
            # warehouse side over the door is the mezzanine's walkway)
            bl = cell(wall + s, mid + side * (d["half"] + 1))
            at = (bl[0], y0 + d["rows"], bl[1])
            if put(BEACON_LIGHT, at, NAME_OF[cell(s, 0)], "Up", name="Hangar %d Door Beacon %s" % (no, "AB"[side > 0]),
                   props=beacon + [("Enabled", "false")]):
                beacons.append(g.at(at))
        # the beacons spin while the door is open (the owner, 2026-11-09): an event controller on the door's
        # middle segment, its slot 0 (the door told to open) the beacons on, slot 1 (told to close) off
        spot = (lay.get("ec_spots") or [None] * (k + 1))[k]
        if spot:                                                   # hidden behind the terraced Imperial wall
            at = (spot[0], y0, spot[1])
        else:
            ec = cell(wall - s, mid + (d["half"] + 1))
            at = (ec[0], y0 + 1, ec[1])
        if beacons and segs and g.at(at) is None:
            bg = "Hangar %d Beacons" % no
            g.groups[bg] = list(beacons)
            ev = g.place(EVENTS, at, NAME_OF[cell(s, 0)], "Up", name="Hangar %d Beacon Events" % no)
            placed[EVENTS] += 1
            ev.xml = "\n".join([sebp.toolbar([{"index": 0, "action": "OnOff_On", "group": bg, "owner": ev},
                                              {"index": 1, "action": "OnOff_Off", "group": bg, "owner": ev}]),
                                "<Threshold>0</Threshold>", "<ANDGate>false</ANDGate>",
                                "<SelectedEvent>%d</SelectedEvent>" % DOOR_EVENT,
                                "<SelectedBlocks>", "  <long>%d</long>" % segs[len(segs) // 2].eid, "</SelectedBlocks>",
                                "<ConditionInvert>false</ConditionInvert>"])
    for key, at, fwd, up, extra in lay["items"]:
        col = extra.get("colour")
        put(key, at, fwd, up, name=extra.get("name"), props=extra.get("props"),
            colour=_hsv(col) if col else None, skin=extra.get("skin"))
