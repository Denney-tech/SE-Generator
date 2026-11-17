"""The interior: a room programme laid into a hull (the owner, 2026-11-05: "SE Generator should be able to fill the
interior with rooms and all we need to do is specify what and where those rooms need to be (as well as what goes
in those rooms, including mods)"; build mode and manual edits for the nitty-gritty).

The owner's choices (2026-11-05):
  - block-out first: decks, circulation and empty labelled rooms over the whole design, furnished later section by
    section (as "proportions first" for the hull);
  - decks 3 cells apart by default (a floor and a room 2 cells tall); any section may set its own pitch;
  - rooms keep their real size at every scale (a studio is a studio at 1:8 and 1:4): shares fill each section, so a
    larger build holds more rooms; fixed counts stay fixed. Positions (sections, levels, rings) scale with the hull;
  - hand edits survive a rebuild as an overlay (edits.py, not built yet).

fill(prog, interior, W, hull, g) lays a programme into a hull's interior: `interior` the cells inside the hull and
not in its skin ([x + W, y, z + W]), `hull` sketch._Hull (its doors replace skin blocks), `g` the grid it places in.

A programme (JSON, a spec's "interior"; distances in cells from the vertical axis, heights in cells up; positions
scale with the hull, sizes and widths don't):
  pitch                  the deck pitch (3: a floor and a room 2 cells tall)
  floor, wall, door, ladder   block keys (light armour, a plain door, a ladder)
  corridor {colour}, wall_colour   the block-out's colours
  kinds {name: {colour, size_m: [along, deep], where: "rim", min_cells, count}}   room kinds
  sections [{name, y: [y0, y1], r: [r0, r1], level, pitch, use: "rooms" | "corridor" | "void",
             core, cross, rings, room_width, rooms: [{kind, share | count}], deck_rooms: {level: rooms}}]
    count: rooms of that kind in each quadrant of each deck; deck_rooms: a deck's own list, by its level
    a cell belongs to the first section holding its height (y0 <= y < y1, cell rows) and its distance from the axis
    (r0 <= r < r1); level: one walking level (a cell edge: the floor is the row below it), the others every pitch
    up and down within the section; core: the ladder column's half width at the axis (a plaza that size round it);
    cross: the corridors along x and z through the axis (their width); rings: [{r, width}] square ring corridors
    (Chebyshev distance), or "auto" (spaced by two rooms' depth); use "corridor": every cell a corridor (an arm);
    "void": no decks (left for later)

Layout, each deck of a section:
  - the usable plan: the cells inside at the walking row (the row above the floor);
  - corridors: the core, the cross, the rings; the rest is cut into quadrants (x > 0, z > 0, mirrored to the other
    three: the hull is mirror-symmetric on both planes);
  - each connected region of a quadrant: the cells against a corridor are its wall (doors go in it); the room
    cells behind are cut into rooms along that frontage (straight runs split every room_width cells), each cell to
    the frontage it's nearest; a wall goes between two rooms on the side farther from its own frontage; a region
    too shallow for a room stays open (part of the corridor);
  - kinds by share of the room area: "rim" kinds take the rooms against the hull, largest first; the rest go to
    whichever kind is furthest behind its share, so kinds spread out; "count" kinds come first;
  - blocks: floors under every cell inside at the floor row (coloured by what stands on them), walls from the
    floor up to the next floor or the hull, a door in each room's wall at its frontage's middle (named for its
    room), a ladder column up the core through every floor;
  - a corridor that ends at the hull where a recess lies beyond (`recesses`: the hull's cuts, a hangar mouth)
    opens into it with a door.
"""
import collections

import numpy as np

DIRS4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
VEC2NAME = {(1, 0, 0): "Right", (-1, 0, 0): "Left", (0, 1, 0): "Up", (0, -1, 0): "Down",
            (0, 0, 1): "Backward", (0, 0, -1): "Forward"}
DEFAULT_KINDS = {
    "corridor": [70, 74, 80],
}
PALETTE = [[196, 120, 64], [86, 140, 196], [120, 172, 92], [200, 176, 80], [160, 104, 172], [80, 168, 160],
           [196, 92, 104], [140, 140, 140], [108, 92, 64], [220, 200, 160], [64, 96, 140], [172, 196, 120]]
TERMINAL_FREE = ("CubeBlock/",)
NAME_OF4 = {(1, 0): "Right", (-1, 0): "Left", (0, 1): "Backward", (0, -1): "Forward"}
EXIT_LIGHT = "InteriorLight/LargeBlockInsetLight"   # Automatons; a wall block lit on its Backward face
CEILING_LIGHT = "InteriorLight/SmallLight"      # mounts on its Backward face: Forward down, it hangs from the ceiling
LOGO_TURN = 0                                   # degrees clockwise the picture is turned first: the game draws a
                                                # panel's text upright with the block; the viewer shows the panel's
                                                # mesh texture, not its text (the owner, 2026-11-09: what looked turned)
LOGO_PANEL = "TextPanel/LargeLCDPanel3x3"       # Sparks of the Future; its screen on its Backward face (it mounts on
                                                # its Forward face, as the game's wall panels and signs do)


def light_props(colour, intensity, radius):
    """An interior or reflector light's colour (0-1 a channel), intensity and radius, as the game saves them
    (MyObjectBuilder_LightingBlock)."""
    r, g_, b = (c / 255.0 for c in colour)
    return [("Radius", radius), ("ColorRed", round(r, 3)), ("ColorGreen", round(g_, 3)), ("ColorBlue", round(b, 3)),
            ("Intensity", intensity)]


def _logos(lay, f, g, hull, placed, report):
    """The hall's logo (the owner's KDY emblem, lcdart.py) on a 3 x 3 LCD in each hangar, on the back wall over
    the inner hangar door, its screen out toward the mouth: the hangar side of the back wall is open (the cut)."""
    import os
    from . import lcdart
    lg = lay["logo"]
    if not os.path.exists(lg["image"]):
        report["warnings"].append("logo: no image at %s (the owner's source images aren't committed)" % lg["image"])
        return 0
    art = lcdart.text(lg["image"], ink=tuple(lg.get("ink", (170, 30, 36))), paper=tuple(lg.get("paper", (92, 94, 98))),
                      turn=lg.get("turn", LOGO_TURN))
    xml = lcdart.panel_xml(art, background=tuple(lg.get("paper", (92, 94, 98))))
    n_ = 0
    for k, d in enumerate(lay["docks"]):
        s, cell, wall, mid = d["sign"], d["cell"], d["wall"], d["centre"]
        top = f + 1 + d["rows"]                                    # the wall over the door
        # the back wall's rows over the door that are open on the hangar side (the owner's test, 2026-11-09: a
        # panel centred on every wall row ran up into the hangar's ceiling, where the hull is thicker)
        rows = []
        for y in range(top, top + 12):
            w_, fr = cell(wall, mid), cell(wall + s, mid)
            if (w_[0], y, w_[1]) not in hull.at or (fr[0], y, fr[1]) in hull.at:
                break
            rows.append(y)
        if len(rows) < 3:
            report["warnings"].append("logo: no 3 x 3 of wall over hangar %d's inner door" % (k + 1))
            continue
        y0 = rows[0] + (len(rows) - 3) // 2
        c0 = cell(wall + s, mid - 1)
        c1 = cell(wall + s, mid + 1)
        mn = (min(c0[0], c1[0]), y0, min(c0[1], c1[1]))
        fwd = NAME_OF4[cell(-s, 0)]                                # Forward against the wall, the screen outward
        # its screen's top is the model's +Y at rotation 0 (hangars.py: the -X reading of 2026-11-09 was the viewer
        # drawing all four quarter-turn placeholders at once), so it stands upright: its local Y up
        import numpy as np
        from .lib import sebp
        up = next(u for u in ("Up", "Down", "Forward", "Backward", "Left", "Right")
                  if u not in (fwd,) and abs(np.dot(sebp.DIRS[fwd], sebp.DIRS[u])) < 0.5
                  and tuple(int(round(v)) for v in sebp.basis(fwd, u)[:, 1]) == (0, 1, 0))   # top: the model's +Y
        if not g.fits(LOGO_PANEL, mn, fwd, up):
            report["warnings"].append("logo: hangar %d's panel cells are taken" % (k + 1))
            continue
        g.place(LOGO_PANEL, mn, fwd, up, color=None, name="Hangar %d Logo" % (k + 1), xml=xml)
        placed[LOGO_PANEL] += 1
        n_ += 1
    return n_


def _across(v, k):
    return float(np.sign(v)) * (abs(v) * k + (k - 1) / 2.0) if v else 0.0


def scaled(prog, k):
    """The programme for a hull k times larger: heights and levels times k, distances from the axis kept on cell
    edges (sketch._across); pitch, widths and room sizes unchanged (real sizes)."""
    import json
    p = json.loads(json.dumps(prog))
    p["scale"] = p.get("scale", 1) * k                            # city buildings grow with it (city.size)
    for s in p.get("sections", []):
        s["y"] = [v * k for v in s["y"]]
        if "r" in s:
            s["r"] = [_across(v, k) if v < 1e8 else v for v in s["r"]]
        if "level" in s:
            s["level"] = s["level"] * k
        if s.get("deck_rooms"):
            s["deck_rooms"] = {str(int(round(float(lv) * k))): v for lv, v in s["deck_rooms"].items()}
        if s.get("engineering_decks"):
            s["engineering_decks"] = [v * k for v in s["engineering_decks"]]
        if s.get("halls"):
            s["halls"] = {str(int(round(float(lv) * k))): dict(h, up_to=int(round(h["up_to"] * k)))
                          for lv, h in s["halls"].items()}
        if isinstance(s.get("rings"), list):
            for r in s["rings"]:
                r["r"] = int(round(_across(r["r"], k)))
    return p


def merged(prog, merge):
    """A programme with per-section overrides ({section name: {key: value}}) and top-level keys over it."""
    import json
    p = json.loads(json.dumps(prog))
    for key, v in (merge or {}).items():
        if key == "sections":
            for name, over in v.items():
                s = next((s for s in p["sections"] if s["name"] == name), None)
                if s is None:
                    raise SystemExit("interior_merge: no section %r" % name)
                s.update(over)
        else:
            p[key] = v
    return p


def _hsv(rgb):
    import colorsys
    h, s, v = colorsys.rgb_to_hsv(*(c / 255.0 for c in rgb))
    return (h, s - 0.8, v - 0.45)


def _levels(sec, pitch, rows):
    """The section's floor rows (the row under each walking level), bottom up, within its rows; a hall's decks
    between its level and the level it rises to dropped (its ceiling is that level's floor)."""
    y0, y1 = int(np.floor(sec["y"][0])), int(np.ceil(sec["y"][1]))
    lv = int(round(sec.get("level", y0 + 1)))
    first = lv - 1
    while first - pitch >= y0:
        first -= pitch
    skip = set()
    for at, h in (sec.get("halls") or {}).items():
        skip |= set(range(int(at), int(h["up_to"]) - 1))
    return [f for f in range(first, y1 - 1, pitch) if f + 1 < y1 and 0 <= f < rows - 1 and f not in skip]


def resolve(prog, here, only=None):
    """A programme as loaded from its file: halls' templates read (paths from the programme's folder) and kept
    whole in it; `only`: the sections kept (a template build of one part of a station, designs/warehouse)."""
    import json
    import os
    for s in prog.get("sections", []):
        for h in (s.get("halls") or {}).values():
            if isinstance(h.get("template"), str):
                h["template"] = json.load(open(os.path.join(here, h["template"]), encoding="utf-8"))
            lg = h.get("logo")
            if lg and lg.get("image") and not os.path.isabs(lg["image"]):
                lg["image"] = os.path.normpath(os.path.join(here, lg["image"]))
    if only:
        prog["sections"] = [s for s in prog["sections"] if s["name"] in only or s.get("use") == "void"]
        prog["_only"] = list(only)                                 # (its exterior: only its own sections', below)
    return prog


def _section_masks(prog, n, W):
    xs = np.arange(n) - W
    X, Z = np.meshgrid(xs, xs, indexing="ij")
    R = np.hypot(X, Z)
    out = []
    for s in prog["sections"]:
        r0, r1 = s.get("r", [0, 1e9])
        out.append((R >= r0) & (R < r1))
    return out, X, Z


def _region_rooms(region, corr, room_w, min_cells, room_d=3):
    """Cut one quadrant region (a set of (x, z)) into rooms along its frontage: (rooms [{cells, front, door,
    facing}], walls set, open set (cells left as corridor))."""
    front_wall = {c for c in region if any((c[0] + dx, c[1] + dz) in corr for dx, dz in DIRS4)}
    inner = region - front_wall
    if not front_wall:
        return [], set(), set(), set(region)                        # no corridor reaches it: cut off
    if len(inner) < min_cells:
        return [], set(), set(region), set()
    # the front row: room cells behind the wall, grouped by the corridor they face (a straight run each)
    groups = collections.defaultdict(list)
    for c in sorted(inner):
        for dx, dz in DIRS4:
            w = (c[0] + dx, c[1] + dz)
            if w in front_wall and (c[0] + 2 * dx, c[1] + 2 * dz) in corr:
                line = c[0] if dx else c[1]                         # the run's fixed coordinate
                groups[(dx, dz, line)].append(c)
                break
    runs_all = []                                                  # [(front cells in a row, (dx, dz))]
    for (dx, dz, line), cells in sorted(groups.items()):
        cells.sort(key=lambda c: c[0] if dz else c[1])
        run = [cells[0]]
        runs = []
        for c in cells[1:]:
            prev = run[-1]
            if abs((c[0] - prev[0]) + (c[1] - prev[1])) == 1:
                run.append(c)
            else:
                runs.append(run)
                run = [c]
        runs.append(run)
        for run in runs:
            runs_all.append((run, (dx, dz)))
    if not runs_all:
        return [], set(front_wall), set(inner), set()
    # each run owns a band of the cells in front of it, room_d deep (the longest run first, so a corner goes whole
    # to one band, not split on a diagonal); cells no band reaches join the nearest band. A zone is cut across its
    # run every room_w cells (and a wall), by each cell's position along the run, so the walls between rooms run
    # straight back from the corridor
    zone, dist = {}, {}
    q = collections.deque()
    for i in sorted(range(len(runs_all)), key=lambda i: -len(runs_all[i][0])):
        run, (fx, fz) = runs_all[i]
        fixed = (lambda c: c[0]) if fx else (lambda c: c[1])
        along = (lambda c: c[1]) if fx else (lambda c: c[0])
        line, sign = fixed(run[0]), fx or fz
        t0, t1 = min(along(c) for c in run), max(along(c) for c in run)
        for c in inner:
            if c in zone or not t0 <= along(c) <= t1:
                continue
            depth = (line - fixed(c)) * sign                       # behind the run, away from its corridor
            if 0 <= depth < room_d:
                zone[c], dist[c] = i, depth
    for c in zone:
        q.append(c)
    while q:
        c = q.popleft()
        for dx, dz in DIRS4:
            nb = (c[0] + dx, c[1] + dz)
            if nb in inner and nb not in zone:
                zone[nb], dist[nb] = zone[c], dist[c] + 1
                q.append(nb)
    segs, label = [], {}
    first_seg = []
    for i, (run, facing) in enumerate(runs_all):
        along = (lambda c: c[1]) if facing[0] else (lambda c: c[0])
        t0 = min(along(c) for c in run)
        k = max(1, int(round(len(run) / float(room_w + 1))))       # rooms of room_w cells and a wall between
        size = len(run) / float(k)
        first_seg.append(len(segs))
        for j in range(k):
            segs.append(([c for c in run if j <= (along(c) - t0) / size < j + 1 or (j == k - 1 and
                                                                                   (along(c) - t0) / size >= k)],
                         facing))
        for c in [c for c, zi in zone.items() if zi == i]:
            j = int(np.clip(np.floor((along(c) - t0) / size), 0, k - 1))
            label[c] = first_seg[i] + j
    walls = set(front_wall)
    for c in inner:
        if c not in label:
            walls.add(c)                                           # cut off from every frontage: solid
    for c in sorted(label, key=lambda c: (-dist[c], -label[c])):
        if c in walls:
            continue
        mine = (dist[c], label[c])
        for dx, dz in DIRS4:
            nb = (c[0] + dx, c[1] + dz)
            if nb in label and nb not in walls and label[nb] != label[c] and (dist[nb], label[nb]) < mine:
                walls.add(c)
                break
    rooms = []
    for i, (cells, facing) in enumerate(segs):
        own = {c for c, l in label.items() if l == i and c not in walls}
        if not own:
            continue
        front = [c for c in cells if c in own]
        if not front:
            walls |= own
            continue
        mid = front[len(front) // 2]
        door = (mid[0] + facing[0], mid[1] + facing[1])
        rooms.append({"cells": own, "front": front, "door": door, "facing": facing})
    return rooms, walls, set(), set()


def _assign(rooms, kinds, wanted, rim_cells):
    """Each room's kind: count kinds first, then rim kinds on rim rooms (largest first), then the kind furthest
    behind its share of the area (the docstring)."""
    total = float(sum(len(r["cells"]) for r in rooms)) or 1.0
    share = {k["kind"]: k.get("share", 0.0) for k in wanted}
    norm = sum(share.values()) or 1.0
    target = {k: v / norm * total for k, v in share.items()}
    got = collections.Counter()
    for r in rooms:
        r["rim"] = bool(r["cells"] & rim_cells)
    free = list(rooms)
    for w in wanted:                                               # fixed counts (per quadrant)
        if "count" in w:
            need = int(w["count"])
            for r in sorted(free, key=lambda r: -len(r["cells"]))[:need]:
                r["kind"] = w["kind"]
                free.remove(r)
    for w in wanted:
        kd = kinds.get(w["kind"], {})
        if kd.get("where") != "rim" or w["kind"] not in target:
            continue
        for r in sorted([r for r in free if r["rim"]], key=lambda r: -len(r["cells"])):
            if got[w["kind"]] >= target[w["kind"]]:
                break
            if len(r["cells"]) >= kd.get("min_cells", 1):
                r["kind"] = w["kind"]
                got[w["kind"]] += len(r["cells"])
                free.remove(r)
    for r in free:
        ok = [k for k in target if len(r["cells"]) >= kinds.get(k, {}).get("min_cells", 1)
              and (kinds.get(k, {}).get("where") != "rim" or r["rim"])] or list(target)
        if not ok:
            r["kind"] = "room"
            continue
        k = max(ok, key=lambda k: (target[k] - got[k]) / max(target[k], 1e-9))
        r["kind"] = k
        got[k] += len(r["cells"])


def _mirror4(c):
    x, z = c
    return [(x, z), (-x, z), (x, -z), (-x, -z)]


def fill(prog, interior, W, hull, g, recesses=(), bp=None, arms=None, ghost_arms=None):
    """Lay the programme into the hull (the docstring). Returns the layout report."""
    from .lib import sebp
    from . import variants
    n, H, _ = interior.shape
    pitch0 = prog.get("pitch", 3)
    kinds = dict(prog.get("kinds", {}))
    floor_key = prog.get("floor", "CubeBlock/LargeBlockArmorBlock")
    wall_key = prog.get("wall", "CubeBlock/LargeBlockArmorBlock")
    door_key = prog.get("door", "Door/")
    ladder_key = prog.get("ladder", "Ladder2/")
    corr_col = _hsv(prog.get("corridor_colour", [70, 74, 80]))
    wall_col = _hsv(prog.get("wall_colour", [150, 150, 146]))
    colour_of = {}
    for i, (k, kd) in enumerate(sorted(kinds.items())):
        colour_of[k] = _hsv(kd.get("colour", PALETTE[i % len(PALETTE)]))
    masks, X, Z = _section_masks(prog, n, W)
    # which section owns each cell (first match by height and distance)
    owner = -np.ones((n, H, n), np.int16)
    for i, s in enumerate(prog["sections"]):
        y0, y1 = int(np.floor(s["y"][0])), int(np.ceil(s["y"][1]))
        for y in range(max(0, y0), min(H, y1)):
            free = (owner[:, y, :] < 0) & masks[i]
            owner[:, y, :][free] = i
    # every section's floors first: walls stop at the next floor up
    decks = []                                                     # (section index, floor row)
    floor3 = np.zeros((n, H, n), bool)
    for i, s in enumerate(prog["sections"]):
        if s.get("use") == "void":
            continue
        for f in _levels(s, s.get("pitch", pitch0), H):
            decks.append((i, f))
            floor3[:, f, :] |= interior[:, f, :] & (owner[:, f, :] == i)
    report = {"sections": [], "warnings": [], "rooms": collections.Counter(), "room_cells": collections.Counter()}
    from . import circulation
    circ = circulation.plan(prog, decks, interior, floor3, W, report)
    for e in circ["elevators"]:                                    # a pit's cells kept out of the rooms it crosses
        for (x, y, z) in e["pit_walls"]:
            circ["exclude"][y - 1].add((x, z))
    plan_label = {}                                                # (x, y_floor, z) -> what stands on that floor
    walls3, doors, corridors3 = set(), [], set()
    room_no = collections.Counter()
    sec_rep = {s["name"]: {"decks": [], "rooms": collections.Counter()} for s in prog["sections"]}
    city_built, room_list = [], []
    core_cells = set()
    door_kind = {}                                                 # a room door's cell -> its room's kind
    halls_built = []                                               # (floor row, warehouse layout)
    floor_paint = {}                                               # (x, floor row, z) -> (rgb, skin)
    floor_blocks = {}                                              # (x, floor row, z) -> (key, fwd, up, rgb)
    rim_style = {"field": "w2a", "frame": "w1b"}                   # the hall stairwells' columns
    for i, f in decks:
        s = prog["sections"][i]
        hall = (s.get("halls") or {}).get(str(f + 1))
        use = hall.get("use", "warehouse") if hall else s.get("use", "rooms")
        walk = interior[:, f + 1, :] & (owner[:, f + 1, :] == i) & ~floor3[:, f + 1, :]
        if not walk.any():
            continue
        kept = set(circ["exclude"].get(f, set()))
        if kept:
            km = np.zeros(walk.shape, bool)
            for (x, z) in kept:
                if 0 <= x + W < n and 0 <= z + W < n:
                    km[x + W, z + W] = True
            walk = walk & ~km
        cw = int(s.get("cross", 1))
        half = cw // 2
        core = int(circ["core"].get(i, s.get("core", 1)))
        ax, az = np.abs(X), np.abs(Z)
        cheb = np.maximum(ax, az)
        if f + 1 in [int(round(v)) for v in s.get("engineering_decks", [])]:
            # an engineering hall (the owner, 2026-11-10: an auxiliary engineering zone in the lower section; at 1:8
            # the plazas leave the rooms too shallow for reactors, gyros and the jump drive): the whole deck one
            # room, fitted with an aisle beside everything, entered from the plaza's middle
            cells = {(int(X[a, b]), int(Z[a, b])) for a, b in zip(*np.nonzero(walk))}
            if cells:
                entr = min(cells, key=lambda c: (max(abs(c[0]), abs(c[1])), c))
                kind_h = s.get("engineering_kind", "engineering hall")
                room_list.append({"kind": kind_h, "cells": cells, "door": entr, "facing": (0, 0), "floor": f,
                                  "name": "Engineering Hall %d" % (f + 1)})
                for (x, z) in cells:
                    plan_label[(x, f, z)] = kind_h
                report["rooms"][kind_h] += 1
                sec_rep[s["name"]]["rooms"][kind_h] += 1
                sec_rep[s["name"]]["decks"].append({"floor": f, "level": f + 1, "walk_cells": len(cells),
                                                    "engineering hall": True})
            continue
        if use == "warehouse":                                     # one hall (warehouse.py): no rooms, no corridors
            from . import warehouse
            cells = {(int(X[a, b]), int(Z[a, b])) for a, b in zip(*np.nonzero(walk))}
            hs = next((e for e in circ.get("hall_stairs", []) if e["section"] == i and e["level"] == f + 1), None)
            tpl = dict(hall.get("template") or {})
            if prog.get("scale", 1) >= 2:                          # large containers in the corners (the owner)
                tpl["yard"] = dict(tpl.get("yard") or {}, corners=True)
            lay = warehouse.plan(tpl, cells, f,
                                 lambda x, z, f=f: _clear(interior, floor3, W, (x, f + 1, z)), kept, core,
                                 recesses, hull.at, hall=dict(hs or {}, up_to=int(hall["up_to"])))
            circ["open"] |= lay["open"]                            # the control room's hatch through the ceiling
            for row, cs in lay["exclude"].items():
                circ["exclude"][row] |= cs
            lay["logo"] = hall.get("logo")
            halls_built.append((f, lay))
            for c, what in lay["label"].items():
                plan_label[(c[0], f, c[1])] = what
            for c, paint in lay["floor"].items():
                floor_paint[(c[0], f, c[1])] = paint
            for c, fb in lay.get("floor_blocks", {}).items():
                floor_blocks[(c[0], f, c[1])] = fb
            rim_style.update(lay.get("kn", {}).get("skin", {}).get("stairwell", {}))
            rep = dict(lay["report"], docks=len(lay["docks"]), cells=len(cells))
            report.setdefault("warehouses", []).append(dict(rep, section=s["name"], level=f + 1,
                                                            height=int(hall["up_to"]) - (f + 1) - 1))
            if rep.get("unreachable"):
                report["warnings"].append("%s, level %d warehouse: %d free cells not reached from the docks, e.g. %s"
                                          % (s["name"], f + 1, rep["unreachable"], lay["unreached"][:8]))
            sec_rep[s["name"]]["decks"].append({"floor": f, "level": f + 1, "walk_cells": int(walk.sum()),
                                                "warehouse": rep})
            sec_rep[s["name"]]["rooms"]["warehouse"] += 1
            report["rooms"]["warehouse"] += 1
            continue
        if use == "corridor":
            corr = walk.copy()
        else:
            corr = walk & ((cheb <= core) | (ax <= half) | (az <= half))
            rings = s.get("rings", [])
            if rings == "auto":
                deep = max([kinds.get(w["kind"], {}).get("size_m", [5, 5])[1] for w in s.get("rooms", [])] or [5])
                rw = int(prog.get("ring_width", 1))
                step = 2 * int(round(deep / 2.5)) + 2 + rw          # two rooms back to back, their walls, the ring
                reach = int(np.max(np.where(walk, cheb, 0)))
                rings = [{"r": r, "width": rw} for r in range(core + 1 + step, reach - 2, step)]
            for rg in rings:
                corr |= walk & (cheb >= rg["r"]) & (cheb < rg["r"] + rg.get("width", 1))
        # spurs: a corridor from each door of a hall's corner stairwell on this deck to the nearest corridor (the
        # owner, 2026-11-09: the levels above and below the warehouse take its stairwells' entrances), found for the
        # x > 0, z > 0 door and mirrored, so the rooms are still cut the same in the four quadrants
        for seed in sorted(c for c in circ.get("spur", {}).get(f, ()) if c[0] > 0 and c[1] > 0):
            if use == "corridor" or not (0 <= seed[0] + W < n and 0 <= seed[1] + W < n) or not walk[seed[0] + W, seed[1] + W]:
                continue
            prev, q_ = {seed: None}, collections.deque([seed])
            hit = None
            while q_ and hit is None:
                c = q_.popleft()
                if corr[c[0] + W, c[1] + W]:
                    hit = c
                    break
                for dx, dz in DIRS4:
                    nb = (c[0] + dx, c[1] + dz)
                    if nb not in prev and 0 <= nb[0] + W < n and 0 <= nb[1] + W < n and walk[nb[0] + W, nb[1] + W]:
                        prev[nb] = c
                        q_.append(nb)
            c = hit
            while c is not None:
                for (mx, mz) in _mirror4(c):
                    if 0 <= mx + W < n and 0 <= mz + W < n and walk[mx + W, mz + W]:
                        corr[mx + W, mz + W] = True
                c = prev[c]
            if hit is None:
                report["warnings"].append("%s, level %d: no corridor reaches the hall stairwell's door at %s"
                                          % (s["name"], f + 1, seed))
        # the quadrant x > half, z > half, cut into rooms
        q = walk & ~corr & (X > half) & (Z > half)
        cells = {(int(X[a, b]), int(Z[a, b])) for a, b in zip(*np.nonzero(q))}
        corr_set = {(int(X[a, b]), int(Z[a, b])) for a, b in zip(*np.nonzero(corr))}
        hull_side = {(int(X[a, b]), int(Z[a, b])) for a, b in zip(*np.nonzero(~walk))}
        rim_cells = {c for c in cells if any((c[0] + dx, c[1] + dz) in hull_side and (c[0] + dx, c[1] + dz)
                                             not in corr_set for dx, dz in DIRS4)}
        if use == "city":
            from . import city
            s = dict(s, room_width=city.size(prog, s)[0], room_depth=city.size(prog, s)[1])
        room_w = int(s.get("room_width", 2))
        room_d = int(s.get("room_depth") or max([int(round(kinds.get(w["kind"], {}).get("size_m", [5, 5])[1] / 2.5))
                                                 for w in s.get("rooms", [])] or [2]))
        rooms, walls, opened, cut_off = [], set(), set(), set()
        if use != "corridor":
            seen = set()
            for c in sorted(cells):
                if c in seen:
                    continue
                comp, stack = set(), [c]
                while stack:
                    a = stack.pop()
                    if a in comp:
                        continue
                    comp.add(a)
                    for dx, dz in DIRS4:
                        nb = (a[0] + dx, a[1] + dz)
                        if nb in cells and nb not in comp:
                            stack.append(nb)
                seen |= comp
                rr, ww, oo, cut = _region_rooms(comp, corr_set, room_w, int(s.get("min_cells", 2)), room_d)
                rooms += rr
                walls |= ww
                opened |= oo
                if cut:
                    cut_off |= cut
                    report["warnings"].append("%s, level %d: %d cells no corridor reaches (left empty), e.g. %s"
                                              % (s["name"], f + 1, 4 * len(cut), min(cut)))
            # rim: a room against the hull (its cells' rim, or its walls' when the wall is all that touches it)
            rim_rooms = set(rim_cells)
            for r in rooms:
                edge = {(c[0] + dx, c[1] + dz) for c in r["cells"] for dx, dz in DIRS4}
                if edge & (walls & rim_cells):
                    rim_rooms |= r["cells"]
            wanted = (s.get("deck_rooms") or {}).get(str(f + 1)) or s.get("rooms", []) or [{"kind": "room", "share": 1}]
            _assign(rooms, kinds, wanted, rim_rooms)
        if use == "city":
            corr_set |= opened
        else:
            opened = {c for c in opened if c not in corr_set}
        deck_rep = collections.Counter()
        if use == "city":                                          # buildings on the street level (city.py)
            from . import city
            st = None
            cz_ = ((prog.get("palette") or {}).get("sections") or {}).get(s["name"], {}).get("buildings")
            if cz_:                                                # the palette's city (city.lay's style)
                st = {"walls": [_hsv(c) for c in cz_.get("colours", [[90, 92, 96]])], "wall_skin": cz_.get("skin"),
                      "accent_skin": cz_.get("accent_skin")}
            built = city.lay(prog, s, f, rooms, walls, corr_set | {m for c in corr_set for m in _mirror4(c)},
                             interior, floor3, W, circ, city.admin_half(prog, s), colour_of,
                             st["walls"][0] if st else wall_col, report, style=st)
            city_built.append(built)
            for (x, z), what in built["label"].items():
                plan_label[(x, f, z)] = what
            for (x, z) in {m for c in corr_set for m in _mirror4(c)}:
                plan_label.setdefault((x, f, z), "corridor")
                corridors3.add((x, f + 1, z))
            for b in built["buildings"]:
                deck_rep[b["kind"]] += 1
            report["rooms"].update(deck_rep)
            report.setdefault("buildings", []).extend(built["buildings"])
            sec_rep[s["name"]]["decks"].append({"floor": f, "level": f + 1, "walk_cells": int(walk.sum()),
                                                "buildings": len(built["buildings"])})
            sec_rep[s["name"]]["rooms"].update(deck_rep)
            continue
        # mirror into all four quadrants and lay blocks
        for r in rooms:
            for qi, (sx, sz) in enumerate(((1, 1), (-1, 1), (1, -1), (-1, -1))):
                room_no[r["kind"]] += 1
                no = room_no[r["kind"]]
                own = {(sx * x, sz * z) for (x, z) in r["cells"]} - kept
                for (x, z) in own:
                    plan_label[(x, f, z)] = r["kind"]
                dx, dz = r["facing"]
                dc = (sx * r["door"][0], sz * r["door"][1])
                if dc in kept or not own:
                    continue
                room_list.append({"kind": r["kind"], "cells": own, "door": dc, "facing": (sx * dx, sz * dz),
                                  "floor": f, "name": "%s %d" % (r["kind"].title(), no)})
                doors.append(((dc[0], f + 1, dc[1]), (sx * dx, 0, sz * dz), "%s %d" % (r["kind"].title(), no)))
                door_kind[(dc[0], f + 1, dc[1])] = r["kind"]
                deck_rep[r["kind"]] += 1
                report["room_cells"][r["kind"]] += len(r["cells"])
        for c in walls | opened:                                   # shallow regions walled (2c), not opened
            for (x, z) in _mirror4(c):
                if (x, z) not in kept:
                    walls3.add((x, f, z))
        for (x, z) in {m for c in corr_set for m in _mirror4(c)} - kept:
            plan_label[(x, f, z)] = "corridor"
            corridors3.add((x, f + 1, z))
        report["rooms"].update(deck_rep)
        sec_rep[s["name"]]["decks"].append({"floor": f, "level": f + 1, "walk_cells": int(walk.sum()),
                                            "rooms": dict(deck_rep), "corridor_cells": len(corr_set) * 4})
        sec_rep[s["name"]]["rooms"].update(deck_rep)
    # ---- blocks ----------------------------------------------------------------------------------------------
    placed = collections.Counter()
    deck_of = {f: i for i, f in decks}
    pal = prog.get("palette")

    def zone(sec_i, part):
        """The palette's entry for a part (floor, corridor, wall, accent, light, ...) in a section: the section's
        own keys over the default's (the owner, 2026-11-06: palettes by zone)."""
        if not pal:
            return {}
        d = dict((pal.get("default") or {}).get(part) or {})
        name = prog["sections"][sec_i]["name"] if sec_i is not None and sec_i >= 0 else None
        d.update(((pal.get("sections") or {}).get(name) or {}).get(part) or {})
        return d

    def paint(sec_i, part, fallback):
        zd = zone(sec_i, part)
        if "colour" in zd:
            return _hsv(zd["colour"]), zd.get("skin")
        return fallback, None

    def sec_at(c):
        x, y, z = c
        return int(owner[x + W, y, z + W]) if 0 <= x + W < n and 0 <= y < H and 0 <= z + W < n else -1

    def put(key, at, fwd="Forward", up="Up", colour=None, name=None, props=None, skin=None):
        if g.at(at) is not None or not g.fits(key, at, fwd, up):
            return False
        g.place(key, at, fwd, up, **({"color": colour} if colour is not None else {}), name=name, props=props,
                skin=skin)
        placed[key] += 1
        return True
    # stairs, ladders and elevators first (an elevator's doors, panels, timers and controllers), then floors
    circulation.build(bp, g, circ, put, placed, report)
    exit_l = zone(None, "exit") or {"colour": [255, 24, 24], "intensity": 1.5, "radius": 2.5}
    exits = 0
    for c, face in circ.get("exits", []):                          # red exit lights over the stairwells' openings
        # Automatons' inset light, lit on its Backward face: the Signal inset wall light (its handrail) belongs at
        # floor level, not over an opening (the owner, 2026-11-11)
        if put(EXIT_LIGHT, c, NAME_OF4[(-face[0], -face[1])], "Up", name="Exit Light",
               props=light_props(exit_l["colour"], exit_l.get("intensity", 1.5), exit_l.get("radius", 2.5))):
            exits += 1
    for built in city_built:                                       # the city's buildings
        for c, (key, fwd, up, col) in sorted(built["block"].items()):
            if c not in circ["open"] and c not in built["open"]:
                put(key, c, fwd, up, colour=col, skin=built.get("skin", {}).get(c))
        for cell, fwd, name, kind, fc in built["door"]:
            key = variants.door_for(kind, seed=cell[0] * 7 + cell[2])
            if key in variants.ANGLED:                             # the slope to the street, armour to match
                fwd_a = NAME_OF4[(-fc[0], -fc[1])]
                put(key, cell, fwd_a, "Up", name=name)
                sf, su = variants.angled_side(key, fwd_a)
                for t in (-1, 1):
                    side = (cell[0] + t * fc[1], cell[1], cell[2] + t * fc[0])
                    b_ = g.at(side)
                    if b_ is not None and b_.key == "CubeBlock/LargeBlockArmorBlock":
                        col_, skin_ = b_.color, getattr(b_, "skin", None)
                        g.remove(b_)
                        placed["CubeBlock/LargeBlockArmorBlock"] -= 1
                        put(variants.SLOPE_SIDE, side, sf, su, colour=col_, skin=skin_)
                        report["angled_sides"] = report.get("angled_sides", 0) + 1
            else:
                put(key, cell, fwd, "Up", name=name)
    for a, y, b in zip(*np.nonzero(floor3)):
        x, z = int(a) - W, int(b) - W
        y = int(y)
        if (x, y, z) in circ["open"]:
            continue
        if (x, y, z) in floor_blocks:                              # a hall's floor block, its face chosen (the
            key_, fw_, up_, rgb_ = floor_blocks[(x, y, z)]         # warehouse's marking scheme)
            put(key_, (x, y, z), fw_, up_, colour=_hsv(rgb_))
            continue
        what = plan_label.get((x, y, z))
        skin = None
        if (x, y, z) in floor_paint:
            rgb, skin = floor_paint[(x, y, z)]
            col = _hsv(rgb)
        elif pal:
            sec_i = deck_of.get(y, sec_at((x, y, z)))
            part = "floor" if what and what not in ("corridor", "stairs", "ladder", "elevator") else "corridor"
            col, skin = paint(sec_i, part, wall_col)
        else:
            col = colour_of.get(what) if what and what != "corridor" else (corr_col if what == "corridor" else wall_col)
        put(floor_key, (x, y, z), colour=col, skin=skin)
    # walls: from the walking row up to the next floor or the hull; over a room's door its lintel in the room
    # kind's colour (the owner, 2026-11-06: colour-coding an accent only)
    door_at = {d[0]: d for d in doors}
    # the industrial rooms' wide gates (the owner, 2026-11-10: any of the wide gates where they fit, the offset door
    # elsewhere): the Frostbite gate, 5 wide and 2 tall, centred on the door, where the wall runs straight 5 cells
    # with the room behind and the corridor in front of each, and the room is at least 2 tall
    gates = 0
    for r in room_list:
        if r["kind"] not in variants.INDUSTRIAL:
            continue
        dc, fc, f = r["door"], r["facing"], r["floor"]
        along = (fc[1], fc[0])
        cols = [(dc[0] + t * along[0], dc[1] + t * along[1]) for t in range(-2, 3)]
        ok = all((x, f, z) in walls3 and (x - fc[0], z - fc[1]) in r["cells"]
                 and plan_label.get((x + fc[0], f, z + fc[1])) == "corridor"
                 and all(_inside(interior, W, (x, y, z)) and not floor3[x + W, y, z + W] for y in (f + 1, f + 2))
                 for (x, z) in cols)
        if not ok:
            continue
        mn = (min(c[0] for c in cols), f + 1, min(c[1] for c in cols))
        fwd = VEC2NAME[(fc[0], 0, fc[1])]
        if put(variants.GATE, mn, fwd, "Up", name="%s Gate" % r["name"]):
            door_at.pop((dc[0], f + 1, dc[1]), None)
            gates += 1
    report["gates"] = gates
    for (x, f, z) in walls3:
        y = f + 1
        wc, ws = paint(deck_of.get(f), "wall", wall_col)
        while y < H and interior[x + W, y, z + W] and not floor3[x + W, y, z + W]:
            if (x, y, z) in door_at:
                at, fv, name = door_at[(x, y, z)]
                fwd = VEC2NAME[tuple(int(v) for v in fv)]
                key = variants.door_for(door_kind.get(at), seed=at[0] * 7 + at[2]) if door_key == "Door/" else door_key
                if key in variants.ANGLED:                         # (a shop in a rooms section: plain centred)
                    key = variants.CENTRED_GLASS
                if not put(key, at, fwd, "Up", name=name):
                    report["warnings"].append("no door for %s: its cell is taken" % name)
            elif pal and (x, y - 1, z) in door_kind:
                ac = zone(deck_of.get(f), "accent")
                put(wall_key, (x, y, z), colour=colour_of.get(door_kind[(x, y - 1, z)], wc), skin=ac.get("skin"))
            else:
                put(wall_key, (x, y, z), colour=wc, skin=ws)
            y += 1
    from . import imperial
    rim = circ.get("rim") or {}
    for c in sorted(circ["wall"]):                                 # stairwells', shafts' and pits' walls
        if c not in circ["open"]:
            wc, ws = paint(sec_at(c), "wall", wall_col)
            if (c[0], c[2]) in rim:                                # a hall's stairwell: Imperial columns, the
                nrm, opening = rim[(c[0], c[2])]                   # owner 2026-11-11 (no hull inside it)
                if len(nrm) >= 2:
                    key, fw, up = imperial.corner(nrm)
                else:
                    side = 1 if (c[0] if nrm[0][0] == 0 else c[2]) >= 0 else -1
                    key, fw, up = imperial.column(rim_style["frame" if opening else "field"], nrm[0], side)
                put(key, c, fw, up, colour=wc)
                continue
            put(wall_key, c, colour=wc, skin=ws)
    # alcoves (2c): over a deck's walking row the hull may widen; such space beside a corridor is walled off from
    # it (it stays part of the rooms beside it, which can use it when furnished)
    alcove = 0
    for (x, y1, z) in sorted(corridors3):
        f = y1 - 1
        if prog["sections"][deck_of.get(f, 0)].get("use") == "city":
            continue
        wc, ws = paint(deck_of.get(f), "wall", wall_col)
        for dx, dz in DIRS4:
            nx, nz = x + dx, z + dz
            if (nx, f, nz) in plan_label:
                continue
            y = y1 + 1
            while y < H and _inside(interior, W, (x, y, z)) and not floor3[x + W, y, z + W]:
                if _inside(interior, W, (nx, y, nz)) and not floor3[nx + W, y, nz + W]:
                    if put(wall_key, (nx, y, nz), colour=wc, skin=ws):
                        alcove += 1
                y += 1
    report["alcove_walls"] = alcove
    # the warehouse halls (warehouse.py): inner hangar doors, dock fittings, containers, shelving, lights
    for k, (f, lay) in enumerate(halls_built):
        from . import warehouse
        warehouse.build(lay, f, g, hull, put, placed, report, no0=4 * k)
    # the docking arms and their waiting rooms (docks.py): windows, gates, doors, vents, pressure locks, the
    # airlock connector and the room's fittings
    if arms:
        from . import docks
        docks.build(arms, g, hull, put, placed, report, door_key=door_key, light_props=light_props,
                    marks=prog.get("dock_marks"))
    # the hangar mouths closed by force fields (hangars.py; the programme's "hangar_fields")
    if prog.get("hangar_fields") and recesses:
        from . import hangars
        from .lib import armorfit
        logo = next((lay.get("logo") for _f, lay in halls_built if lay.get("logo")), None)
        hangars.build(recesses, g, hull, placed, report, N=armorfit.N, logo=logo, put=put,
                      marks=prog.get("hangar_marks") or {}, scale=int(prog.get("scale", 1)))
    # each exterior feature belongs to a section ("section" in its knobs): a template (one part of the station)
    # builds only its own sections' (the owner, 2026-11-12: the underside's engines and the mast's antennas had
    # landed on the warehouse template's carved-off bottom and the neck's disc)
    def owned(name):
        k_ = prog.get(name)
        return bool(k_) and (not prog.get("_only") or k_.get("section") in prog["_only"])
    # the underside (underside.py): the hydrogen tank ring and the engines under the lower section
    if owned("underside"):
        from . import underside
        underside.build(prog, g, hull, put, placed, report, W)
    from . import exterior                                         # the hull's level platforms, radially symmetric
    if owned("drum_top"):                                          # turrets, farms and tanks on the drum's top (a
        exterior.topside(prog, g, hull, put, placed, report, arms=arms or ghost_arms)   # template: the arms' places)
    if owned("saucer_top"):                                        # laser antennas on the saucer's top
        exterior.saucer_top(prog, g, hull, put, placed, report)
    if owned("mast"):                                              # the tower's antenna array
        exterior.mast(prog, g, hull, put, placed, report)
    # fitting out (fitout.py): each room kind's blocks, engineering first (the owner, 2026-11-06); the items sized
    # by the budget (reactors, batteries, repulsors: the owner, 2026-11-10) after everything else, from what was
    # placed (power.py)
    from . import fitout, power
    fitted = collections.Counter()

    def fit_room(r, fit):
        hgt = min(_clear(interior, floor3, W, (x, r["floor"] + 1, z)) for (x, z) in r["cells"])
        n_ = fitout.room(r, fit, hgt, put, report, g=g)
        fitted[r["kind"]] += n_
        return n_
    deferred = collections.defaultdict(list)
    for r in room_list:
        fit = kinds.get(r["kind"], {}).get("fit")
        if not fit:
            continue
        fit_room(r, [it for it in fit if not it.get("budget")])
        for it in fit:
            if it.get("budget"):
                deferred[it["budget"]].append((r, it))
    grids = bp.grids if bp is not None else [g]
    pk = prog.get("power") or {}
    got_b = collections.Counter()
    need = {"jump drives": int(pk.get("jump_drives", 1)), "gyros": int(pk.get("gyros", 2))}

    def spread(what):
        """`need[what]` of an item over the rooms that take it: the regular rooms evenly first, then the overflow
        ("greedy": the engineering hall) whatever is left."""
        lst = sorted(deferred.get(what, []), key=lambda ri: bool(ri[1].get("greedy")))
        left = need.get(what, 0)
        regular = sum(1 for _r, it in lst if not it.get("greedy"))
        for i, (r, it) in enumerate(lst):
            if left <= 0:
                break
            share = left if it.get("greedy") else -(-left // max(1, regular - i))
            n_ = fit_room(r, [dict(it, count=share, fill=False)])
            got_b[what] += n_
            left -= n_
    for what in ("jump drives", "gyros"):                          # first: the jump drive's charge is in the budget
        spread(what)
    pw = power.budget(grids, pk)
    m_kg = power.mass(grids, ["CubeBlock/" + v[0] for v in hull.blocks.values()])
    per_dir = power.repulsors(m_kg, pk.get("repulsors"))
    need.update({"reactors": pw["reactors"], "batteries": pw["batteries"], "repulsors": 6 * per_dir})
    for what in ("reactors", "batteries", "repulsors"):
        spread(what)
    pw["mass_t"] = round(m_kg / 1000.0)
    pw["repulsors_per_direction"] = per_dir
    pw["need"], pw["placed"] = need, dict(got_b)
    for what, n_ in need.items():
        if got_b.get(what, 0) < n_:
            report["warnings"].append("power: %d of %d %s placed (room for the rest: the auxiliary engineering zone)"
                                      % (got_b.get(what, 0), n_, what))
    report["power"] = pw
    report["fitted"] = dict(fitted)
    # lights (the palette's, by zone; off-white by default, the owner 2026-11-06): hanging from the ceiling over
    # corridors and rooms, spaced `every` cells; elevator machinery rooms dim (maintenance)
    lights = collections.Counter()
    if pal:
        spots = collections.defaultdict(set)

        def hang(x, y1, z, L, name):
            ev = int(L.get("every", 4))
            f = y1 - 1
            if any((x + i, z + j) in spots[f] for i in range(1 - ev, ev) for j in range(1 - ev, ev)):
                return False
            h = _clear(interior, floor3, W, (x, y1, z))
            if h < 2:
                return False
            if put(CEILING_LIGHT, (x, y1 + h - 1, z), "Down", "Forward", name=name,
                   props=light_props(L["colour"], L.get("intensity", 2), L.get("radius", 6))):
                spots[f].add((x, z))
                return True
            return False
        for (x, y1, z) in sorted(corridors3):
            L = zone(deck_of.get(y1 - 1), "light")
            if L and hang(x, y1, z, L, "Corridor Light"):
                lights["corridor"] += 1
        for r in room_list:
            L = dict(zone(deck_of.get(r["floor"]), "light"), **(kinds.get(r["kind"], {}).get("light") or {}))
            if not L:
                continue
            cx = sum(c[0] for c in r["cells"]) / float(len(r["cells"]))
            cz = sum(c[1] for c in r["cells"]) / float(len(r["cells"]))
            for (x, z) in sorted(r["cells"], key=lambda c: (c[0] - cx) ** 2 + (c[1] - cz) ** 2):
                if hang(x, r["floor"] + 1, z, L, "%s Light" % r["name"]):
                    lights["room"] += 1
        M = zone(None, "maintenance")
        for e in circ["elevators"] if M else []:
            cx, cz = e["centre"]
            sx, sz = e["corner"]
            y = e["base_row"]
            lx, lz = cx - sx, cz - sz                              # the light's column (the pit's corner): it hangs
            while _inside(interior, W, (lx, y + 1, lz)) and not floor3[lx + W, y + 1, lz + W] and y + 1 < e["stops"][0] - 1:
                y += 1                                             # from what is over it there (the owner's paste,
            if g.at((lx, y + 1, lz)) is None:                      # 2026-11-10: one hung from the open shaft and fell)
                continue
            if put(CEILING_LIGHT, (lx, y, lz), "Down", "Forward", name="Elevator %d Machinery Light" % e["no"],
                   props=light_props(M["colour"], M.get("intensity", 1), M.get("radius", 4))):
                lights["maintenance"] += 1
    lights["exit"] = exits
    report["lights"] = dict(lights)
    for at, fv, name in doors:
        if g.at(at) is None and not name.endswith("Gate"):
            report["warnings"].append("%s has no door: its wall cell isn't inside the hull" % name)
    # recesses: a corridor that ends at the hull with a recess beyond (a hangar mouth) opens into it with a door
    recess_doors = 0
    for (x, y, z) in sorted(corridors3):
        for dx, dz in DIRS4:
            hc = (x + dx, y, z + dz)
            if hc in hull.at and (x - dx, y, z - dz) in corridors3:
                b2 = (x + 2 * dx, y, z + 2 * dz)
                if b2 in hull.at or _inside(interior, W, b2):
                    continue
                if not any(b[0] <= b2[0] <= b[3] and b[1] <= b2[1] + 0.5 <= b[4] and b[2] <= b2[2] <= b[5]
                           for b in recesses) or (b2[0], y - 1, b2[2]) not in hull.at:
                    continue                                       # a recess, with its floor under the door
                hull.pop(hc)                                       # a multi-cell piece is refitted round it
                fwd = VEC2NAME[(-dx, 0, -dz)]                         # facing the corridor it opens from
                put(door_key, hc, fwd, "Up", name="Recess Door %d" % (recess_doors + 1))
                recess_doors += 1
    report["recess_doors"] = recess_doors
    # DLC variants first (variants.py, the owner 2026-11-10), then the palette on the non-armour blocks: each zone's
    # fixture shade (a darker shade of its wall) for machines and fittings, its accent (KDY red by default) for
    # doors; windows, LCDs and blocks given a colour keep theirs (the owner's card, 2026-11-10)
    variants.apply(bp if bp is not None else type("B", (), {"grids": [g]})(), report)
    report["painted"] = _palette_pass(bp.grids if bp is not None else [g], zone, sec_at, wall_col, pal)
    report["placed"] = dict(placed)
    report["blocks"] = sum(placed.values())
    report["sections"] = [{"name": k, "decks": v["decks"], "rooms": dict(v["rooms"])} for k, v in sec_rep.items()]
    # deck plans for review (render_plans): what stands on each deck's floor, by cell
    by_deck = collections.defaultdict(dict)
    for (x, f, z), what in plan_label.items():
        by_deck[f][(x, z)] = what
    for (x, f, z) in walls3:
        by_deck[f][(x, z)] = "wall"
    for at, _fv, _name in doors:
        by_deck[at[1] - 1][(at[0], at[2])] = "door"
    for (x, f, z), what in circ["label"].items():
        by_deck[f][(x, z)] = what
    names = collections.defaultdict(list)                          # sections sharing a floor share its plan
    for i, f in decks:
        names[f].append(prog["sections"][i]["name"])
    report["_plans"] = [{"section": " + ".join(names[f]), "level": f + 1, "cells": by_deck[f]}
                        for f in sorted(names) if by_deck.get(f)]
    report["_colours"] = {k: kd.get("colour", PALETTE[j % len(PALETTE)]) for j, (k, kd) in enumerate(sorted(kinds.items()))}
    report["_colours"].update(corridor=prog.get("corridor_colour", [70, 74, 80]), wall=[40, 40, 44], door=[255, 255, 255],
                              stairs=[230, 230, 120], ladder=[200, 200, 60], elevator=[240, 120, 240],
                              warehouse=[96, 100, 108], storage=[150, 120, 80], **{"loading dock": [220, 180, 40],
                                                                                      "landing pad": [130, 140, 150]})
    report["rooms"] = dict(report["rooms"])
    report["room_cells"] = dict(report["room_cells"])
    report["elevators"] = [{k: v for k, v in e.items() if k != "pit_walls"} for e in circ["elevators"]]
    report["stairwells"] = circ["stairwells"]
    for s in report["sections"]:
        if not s["decks"] and prog["sections"][[t["name"] for t in prog["sections"]].index(s["name"])].get("use") != "void":
            report["warnings"].append("%s: no deck fits (nothing inside at its levels)" % s["name"])
    # dead space: inside cells no deck reaches (under a section's first floor, a void section, past every section)
    cov = np.zeros_like(interior)
    for y in range(H):
        cov[:, y, :] = floor3[:, y, :] | ((cov[:, y - 1, :] if y else False) & interior[:, y, :])
    dead = interior & ~cov
    report["dead_cells"] = int(dead.sum())
    report["dead_by_section"] = {s["name"]: int((dead & (owner == i)).sum()) for i, s in enumerate(prog["sections"])}
    report["dead_by_section"]["(no section)"] = int((dead & (owner < 0)).sum())
    return report


DOOR_TYPES = ("Door", "AirtightHangarDoor", "AirtightSlideDoor")
KDY_RED = [150, 28, 32]


def _palette_pass(grids, zone, sec_at, wall_col, pal):
    """Paint every unpainted (the game's default mask) non-armour block by its zone: doors the zone's "door"
    colour (its accent, KDY red by default), the rest the zone's "fixture" colour (a darker shade of its wall by
    default). Windows, LCD faces and armour are left alone."""
    from .lib import sebp
    if not pal:
        return {}
    done = collections.Counter()
    cache = {}
    for gr in grids:
        for b in gr.blocks:
            if b.color is None or tuple(b.color) != tuple(sebp.WHITE):
                continue
            sub = b.subtype
            if b.type in ("TextPanel", "LCDPanelsBlock") or "Window" in sub or "Armor" in sub or "Glass" in sub:
                continue
            si = sec_at(tuple(int(v) for v in b.min)) if gr is grids[0] else -1
            part = "door" if b.type in DOOR_TYPES else "fixture"
            if (si, part) not in cache:
                zd = zone(si, part)
                if "colour" in zd:
                    cache[(si, part)] = (_hsv(zd["colour"]), zd.get("skin"))
                elif part == "door":
                    cache[(si, part)] = (_hsv(KDY_RED), None)
                else:
                    wd = zone(si, "wall")
                    rgb = [int(c * 0.55) for c in wd.get("colour", [150, 152, 156])]
                    cache[(si, part)] = (_hsv(rgb), None)
            b.color, skin = cache[(si, part)]
            if skin:
                b.skin = skin
            done[part] += 1
    return dict(done)


def _clear(interior, floor3, W, c):
    """Clear rows from c up to the next floor or the hull."""
    x, y, z = c
    n = 0
    while _inside(interior, W, (x, y + n, z)) and not floor3[x + W, y + n, z + W]:
        n += 1
    return n


def _inside(interior, W, c):
    x, y, z = c
    n, H, _ = interior.shape
    if not (0 <= x + W < n and 0 <= y < H and 0 <= z + W < n):
        return False
    return bool(interior[x + W, y, z + W])


def render_plans(report, path, px=None):
    """Every deck's plan on one sheet (PNG): each cell coloured by the room kind on it, corridors grey, walls dark,
    doors white; a legend of the kinds. The review view of a block-out (a real deckplan's look)."""
    from PIL import Image, ImageDraw
    plans, colours = report["_plans"], report["_colours"]
    if not plans:
        return None
    span = max(max(abs(c[0]), abs(c[1])) for p in plans for c in p["cells"]) + 1
    size = 2 * span + 1
    px = px or max(2, min(6, 520 // size))
    tile = size * px
    cols = min(5, len(plans))
    rows = (len(plans) + cols - 1) // cols
    used = sorted({w for p in plans for w in p["cells"].values()} - {"corridor", "wall", "door"})
    legend_h = 18 * ((len(used) + 3) // 4 + 1)
    img = Image.new("RGB", (cols * (tile + 10) + 10, rows * (tile + 28) + 10 + legend_h), (24, 26, 30))
    d = ImageDraw.Draw(img)
    for i, p in enumerate(plans):
        ox, oy = 10 + (i % cols) * (tile + 10), 10 + (i // cols) * (tile + 28)
        d.text((ox, oy), "%s, level %d" % (p["section"], p["level"]), fill=(220, 220, 220))
        oy += 16
        d.rectangle([ox, oy, ox + tile - 1, oy + tile - 1], fill=(12, 12, 14))
        for (x, z), what in p["cells"].items():
            col = tuple(colours.get(what, [255, 0, 255]))
            X0, Y0 = ox + (x + span) * px, oy + (z + span) * px
            d.rectangle([X0, Y0, X0 + px - 1, Y0 + px - 1], fill=col)
    ly = 10 + rows * (tile + 28)
    for j, k in enumerate(used + ["corridor", "wall", "door"]):
        lx, yy = 10 + (j % 4) * 220, ly + (j // 4) * 18
        d.rectangle([lx, yy + 2, lx + 12, yy + 14], fill=tuple(colours.get(k, [255, 0, 255])))
        d.text((lx + 18, yy + 2), k, fill=(220, 220, 220))
    img.save(path)
    return path


def summary(report):
    """The report as lines for the console."""
    out = ["interior: %d blocks (%s)" % (report["blocks"], ", ".join("%s %d" % (k.split("/")[-1] or k, v)
                                                                     for k, v in sorted(report["placed"].items())))]
    for s in report["sections"]:
        if not s["decks"]:
            out.append("  %s: no decks" % s["name"])
            continue
        out.append("  %s: %d decks (levels %s): %s" % (
            s["name"], len(s["decks"]), ", ".join(str(d["level"]) for d in s["decks"]),
            ", ".join("%s %d" % (k, v) for k, v in sorted(s["rooms"].items(), key=lambda kv: -kv[1])) or "corridor only"))
    out.append("  recess doors %d" % report["recess_doors"])
    for st in report.get("stairwells", []):
        out.append("  %s: %s beside the %s, levels %s" % (st["section"], "ladders" if st.get("ladder") else "stairwells",
                                                           st["beside"], st["levels"]))
    for e in report.get("elevators", []):
        out.append("  elevator %d (%s, corner %s): stops %s, %d pistons" % (e["no"], e["section"], e["corner"],
                                                                            e["stops"], e["pistons"]))
    for w in report["warnings"][:20]:
        out.append("  warning: " + w)
    if len(report["warnings"]) > 20:
        out.append("  ... %d more warnings" % (len(report["warnings"]) - 20))
    return out
