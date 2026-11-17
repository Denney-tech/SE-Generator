"""Docking arms and their waiting rooms (the owner, 2026-11-10).

The lathe draws each arm as a rounded box (rounded armour along its edges) ending in a pod rounded on every edge;
the interior's corridor section carves its walkway. This fits them out:

  - window runs along the arm (the arm spec's "windows": [windows, armour], 3 to 1 at 1:8, 5 to 3 at 1:4), laid
    from the pod inward: in a window slice the rounded corner pieces become rounded windows (WindowRound, its pose
    the one whose mesh best matches the armour's) and the side and roof cells flat panes (Window1x1Flat, the pane
    outward); the floor stays armour (the walkway needs it), as does any cell with hull outside it (a web, the
    drum's top);
  - a gate at every support (the owner: odd-width doors, centred): a door on the walkway at 1:8, the 5-wide gate
    (LargeBlockGate) across the arm at 1:4; open by default, closed and locked on decompression;
  - sensor doors (closed by default, opened for characters) between the arm and the neck, the arm and the waiting
    room, the waiting room and the airlock chamber;
  - every space pressurised by its own air vent; the vent turns a flag timer on at full pressure and off when the
    room is empty (the vent's own toolbar: slot 0 full, slot 1 empty); each door's event controller watches the
    flags on its two sides (block on/off, AND): both on, the door is switched on (a gate also opens); either off,
    the door closes and a lock timer switches it off a moment later (a door switched off can't be opened, and one
    switched off while moving stops where it is, so the lock waits for it to close);
  - the pod: the CR90's airlock connector (AQD_LG_AirlockConnector_Large, airtight) in its outer end, the airlock
    chamber behind it (vent, buttons to pressurise or cycle out), the waiting room (seats facing the aisle, a
    departures panel, lights, buttons by the chamber door).
"""
import numpy as np
from scipy.spatial import cKDTree

from .lib import sebp, walkmodel

NAME = {(1, 0, 0): "Right", (-1, 0, 0): "Left", (0, 1, 0): "Up", (0, -1, 0): "Down", (0, 0, 1): "Backward",
        (0, 0, -1): "Forward"}
DIRS = list(NAME)
ROUND_WINDOW = "CubeBlock/WindowRound"
INV_CORNER = "LargeRoundArmor_CornerInv"            # where the arm's rounded floor edges meet the pod's end face
FLAT_WINDOW = "CubeBlock/Window1x1Flat"
GATE5 = "Door/LargeBlockGate"
VENT_FULL = "AirVent/AirVentFanFull"   # Automatons (the owner, 2026-11-10: DLC variants first): a full cube
VENT_HALF = "AirVent/AirVentFan"       # Automatons: half depth (its cell's back half), like the base game's vent
TIMER = "TimerBlock/TimerBlockLarge"
EVENTS = "EventControllerBlock/EventControllerLarge"
SENSOR = "SensorBlock/LargeBlockSensor"
BUTTONS = "ButtonPanel/ButtonPanelLarge"
LCD = "TextPanel/LargeTextPanel"
SEAT = "Cockpit/PassengerSeatLarge"
CONNECTOR = "ShipConnector/AQD_LG_AirlockConnector_Large"
LIGHT = "InteriorLight/SmallLight"
WALL = "CubeBlock/LargeBlockArmorBlock"
ONOFF_EVENT = 14                       # EventBlockOnOff (EntityComponents.sbc)
POSES = [(NAME[f], NAME[u]) for f in DIRS for u in DIRS if np.dot(f, u) == 0]
_WIN = {}


def _round_pose(sub, fw, up, new=None):
    """The pose of `new` (the rounded window) whose mesh best matches a piece's (both sampled, voxel sets)."""
    new = new or ROUND_WINDOW
    k = (sub, fw, up, new)
    if k not in _WIN:
        a = walkmodel.shape("CubeBlock/" + sub, fw, up).astype(float)
        ta = cKDTree(a)
        best = None
        for f2, u2 in POSES:
            w = walkmodel.shape(new, f2, u2).astype(float)
            d = ta.query(w)[0].mean() + cKDTree(w).query(a)[0].mean()
            if best is None or d < best[0]:
                best = (d, f2, u2)
        _WIN[k] = best[1:]
    return _WIN[k]


def _flat_pose(out):
    """The flat window's pose with its pane (the model's +X face) on the cell's outer face."""
    for f2, u2 in POSES:
        if tuple(int(v) for v in np.rint(sebp.basis(f2, u2)[:, 0])) == tuple(out):
            return f2, u2


def _reach(key, fw, up, mn, c, f):
    """How far a block's model reaches across cell c from the side opposite f toward f (0..1), from its mesh."""
    from .sketch import _defs
    d = _defs(key)                                                 # a mod's armour piece: its definition first,
    walkmodel.sebp.DEFS.setdefault(key, d)                         # in walkmodel's own copy of sebp too
    v = walkmodel.shape(key, fw, up)
    off = (np.array(c) - np.array(mn)) * walkmodel.N
    v = v[np.all((v >= off) & (v < off + walkmodel.N), axis=1)] - off
    if not len(v):
        return 0.0
    a = int(np.flatnonzero(f)[0])
    return float((v[:, a].max() + 1) / walkmodel.N if f[a] > 0 else (walkmodel.N - v[:, a].min()) / walkmodel.N)


def vent_for(c, facing, hull, g):
    """The DLC air vent for cell c facing `facing` (a unit vector into its room), sized to the blocks beside it in
    its wall (the owner, 2026-11-10: full-size next to full-size, half next to half, the best fit by transitions):
    each neighbour's reach across its cell toward the room, averaged; the full vent from three quarters."""
    f = np.array(facing)
    reach = []
    for d in DIRS:
        if abs(np.dot(d, f)):
            continue
        n = tuple(int(a + b) for a, b in zip(c, d))
        if n in hull.at:
            sub, fw, up, cells, occs = hull.blocks[hull.at[n]]
            if walkmodel.points("CubeBlock/" + sub) is None and occs:   # no mesh (a mod's piece): the fitter's
                N_ = int(round(len(np.ravel(occs[0])) ** (1 / 3.0)))      # occupancy of that cell (grid axes)
                o = np.asarray(occs[cells.index(n)], bool).reshape(N_, N_, N_)
                ax_ = int(np.flatnonzero(f)[0])
                idx = np.flatnonzero(o.any(axis=tuple(i for i in range(3) if i != ax_)))
                reach.append(0.0 if not len(idx) else float((idx.max() + 1) / N_ if f[ax_] > 0 else (N_ - idx.min()) / N_))
            else:
                reach.append(_reach("CubeBlock/" + sub, fw, up, hull.at[n], n, f))
        elif g.at(n) is not None:
            b = g.at(n)
            if b.key.startswith("AirVent/"):
                continue
            reach.append(_reach(b.key, b.fwd, b.up, tuple(b.min), n, f))
    return VENT_FULL if not reach or np.mean(reach) >= 0.75 else VENT_HALF


def _xml_fields(**kw):
    return "\n".join("<%s>%s</%s>" % (k, v, k) for k, v in kw.items())


def build(arms, g, hull, put, placed, report, door_key="Door/", light_props=None, marks=None):
    """Fit out every docking arm of the lathe spec's `arms` (already scaled). Returns a report."""
    rep = {"arms": 0, "windows": 0, "gates": 0, "doors": 0, "vents": 0, "seats": 0, "warnings": []}
    from .sketch import _defs
    for key in (CONNECTOR, GATE5, ROUND_WINDOW, FLAT_WINDOW, SEAT, SENSOR, BUTTONS, LCD, VENT_FULL, VENT_HALF):
        _defs(key)                                                 # the mod's connector registered with the rest
    for spec in arms or []:
        if not spec.get("round") or not spec.get("pod"):
            continue
        for ax, sg in ((0, 1), (0, -1), (2, 1), (2, -1))[:spec.get("count", 4)]:
            _arm(spec, ax, sg, g, hull, put, placed, rep, door_key, light_props, marks or {})
            rep["arms"] += 1
    report["docks"] = rep
    for w in rep.pop("warnings"):
        report["warnings"].append(w)
    return rep


def _arm(spec, ax, sg, g, hull, put, placed, rep, door_key, light_props, marks=None):
    y0, y1 = spec["y"]
    yf, top = int(round(y0)), int(round(y1)) - 1                   # floor row, roof row
    U = int(round(spec["half_width"] - 0.5))                       # the arm's outer |u|
    t_a = int(round(spec["reach"] - 0.5))                          # its last cell
    pw, py0, py1, pr0, pr1 = spec["pod"]
    PU = int(round(pw - 0.5))
    pt = int(round(py1)) - 1                                       # the pod's roof row
    t_p0, t_p1 = int(round(pr0 + 0.5)), int(round(pr1 - 0.5))      # the pod's first and last cells
    nw, ns = spec.get("windows", [3, 1] if U == 1 else [5, 3])
    n_ch = 1 if U == 1 else 2                                      # the airlock chamber's length
    wy = yf + 1                                                    # the walking row
    walk_rows = list(range(wy, top))
    side = {"+x": (0, 1), "-x": (0, -1), "+z": (2, 1), "-z": (2, -1)}
    tag = "%s %s" % ("Upper" if "upper" in spec.get("name", "") else "Lower",
                     next(k for k, v in side.items() if v == (ax, sg)).upper())
    out = (sg, 0, 0) if ax == 0 else (0, 0, sg)
    acr = (0, 0, 1) if ax == 0 else (1, 0, 0)
    OUT, IN = NAME[out], NAME[tuple(-v for v in out)]

    def cell(t, u, y):
        return (sg * t, y, u) if ax == 0 else (u, y, sg * t)

    def free(c):
        return c not in hull.at and g.at(c) is None

    def occ(c):
        return c in hull.at or g.at(c) is not None

    def clear(c):                                                  # empty a cell of hull and placed blocks
        hull.pop(c)
        b = g.at(c)
        if b is not None:
            g.remove(b)

    def place(key, c, fw, up, name=None, props=None, xml=None):
        for cc in sebp.Block(g, key, c, fw, up, None, None, None, None, 0).cells():
            clear(cc)
        b = g.place(key, c, fw, up, name=name, props=props, xml=xml)
        placed[key] += 1
        return b

    # where the arm's tube starts: its walkway open, open space beside its walls, from there to the pod
    t_w = None
    for t in range(1, t_a + 1):
        if all(not (cell(s, 0, wy) in hull.at) and occ(cell(s, -U, wy)) and not occ(cell(s, -U - 1, wy))
               and not occ(cell(s, U + 1, wy)) for s in range(t, t_a + 1)):   # out of the hull from here on
            t_w = t
            break
    if t_w is None:
        rep["warnings"].append("dock %s: no walkway found along the arm" % tag)
        return
    # the slices: from the pod inward, windows then supports
    kind = {}
    k = 0
    for t in range(t_a, t_w + 1, -1):
        kind[t] = "window" if k % (nw + ns) < nw else "support"
        k += 1
    groups, cur = [], []
    for t in sorted(kind):
        if kind[t] == "support":
            cur.append(t)
        elif cur:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    gates = [grp[len(grp) // 2] for grp in groups if len(grp) == ns]
    gates = [t for t in gates if t - t_w > 2]                      # none hard by the neck's door
    for t in list(kind):                                           # a support without its gate: plain armour
        if kind[t] == "support" and not any(abs(t - gt) <= ns // 2 for gt in gates):
            kind[t] = "plain"
    # windows
    for t, kd in kind.items():
        if kd != "window":
            continue
        for u in range(-U, U + 1):
            for y in range(yf, top + 1):
                if abs(u) < U and yf < y < top:
                    continue                                       # the walkway
                if y == yf and abs(u) < U:
                    continue                                       # the floor
                outs = []
                if abs(u) == U:
                    outs.append(tuple(int(np.sign(u)) * v for v in acr))
                if y in (yf, top):
                    outs.append((0, 1 if y == top else -1, 0))
                c = cell(t, u, y)
                if c not in hull.at or not all(free(tuple(a + b for a, b in zip(c, o))) for o in outs):
                    continue
                sub, fw, up, cells, _ = hull.blocks[hull.at[c]]
                if len(cells) != 1:
                    continue
                if len(outs) == 2:
                    if "Round" not in sub:
                        continue
                    f2, u2 = _round_pose(sub, fw, up)
                    hull.pop(c)
                    g.place(ROUND_WINDOW, c, f2, u2)
                    placed[ROUND_WINDOW] += 1
                else:
                    f2, u2 = _flat_pose(outs[0])
                    hull.pop(c)
                    g.place(FLAT_WINDOW, c, f2, u2)
                    placed[FLAT_WINDOW] += 1
                rep["windows"] += 1
    # slots for the automation (timers and event controllers are airtight): shell cells that stay armour
    used = set()

    def slot(ts):
        for t in ts:
            for y in list(walk_rows) + [top]:
                for u in range(-U, U + 1):
                    if y == top and abs(u) >= U:
                        continue
                    if y != top and abs(u) != U:
                        continue
                    c = cell(t, u, y)
                    if c in used or c not in hull.at:
                        continue
                    sub = hull.blocks[hull.at[c]][0]
                    if sub != "LargeBlockArmorBlock" or len(hull.blocks[hull.at[c]][3]) != 1:
                        continue
                    used.add(c)
                    face = tuple(-int(np.sign(u)) * v for v in acr) if y != top else (0, -1, 0)
                    return c, NAME[face], ("Up" if y != top else OUT)
        return None

    def wall_slot(t, inner_u, inner_rows, door_cells):
        for y in inner_rows:
            for u in inner_u:
                c = cell(t, u, y)
                if c not in door_cells and c not in used:
                    used.add(c)
                    return c
        return None
    if U > 1:                                                      # the wide gates' cells, kept for them
        for gt in gates:
            for u in range(-U, U + 1):
                for y in walk_rows[:2]:
                    used.add(cell(gt, u, y))

    def flag(name, c_fw_up):
        c, fw, up = c_fw_up
        return place(TIMER, c, fw, up, name="%s %s Pressure" % (tag, name))

    def vent(name, c, fw, up, fl):
        key = vent_for(c, sebp.basis(fw, up) @ np.array([0, 0, -1]), hull, g)
        b = place(key, c, fw, up, name="%s %s Vent" % (tag, name))
        b.xml = "\n".join([sebp.toolbar([{"index": 0, "action": "OnOff_On", "block": fl},
                                         {"index": 1, "action": "OnOff_Off", "block": fl}]),
                           "<IsDepressurizing>false</IsDepressurizing>"])
        rep["vents"] += 1
        return b

    def lock(door, fa, fb, c_ec, c_lt, gate=False, name=""):
        lt = place(TIMER, c_lt[0], c_lt[1], c_lt[2], name="%s %s Lock" % (tag, name),
                   props=[("Delay", 4000 if gate else 2000)])
        lt.xml = sebp.toolbar([{"index": 0, "action": "OnOff_Off", "block": door}])
        ec = place(EVENTS, c_ec[0], c_ec[1], c_ec[2], name="%s %s Pressure Lock" % (tag, name))
        on = [{"index": 0, "action": "OnOff_On", "block": door}]
        if gate:
            on.append({"index": 2, "action": "Open_On", "block": door})
        on.append({"index": 4, "action": "Stop", "block": lt})
        ec.xml = "\n".join([sebp.toolbar(on + [{"index": 1, "action": "Open_Off", "block": door},
                                               {"index": 3, "action": "Start", "block": lt}]),
                            "<Threshold>0</Threshold>", "<ANDGate>true</ANDGate>",
                            "<SelectedEvent>%d</SelectedEvent>" % ONOFF_EVENT,
                            "<SelectedBlocks>", "  <long>%d</long>" % fa.eid, "  <long>%d</long>" % fb.eid,
                            "</SelectedBlocks>", "<ConditionInvert>false</ConditionInvert>"])

    def sensor(c, door, along, name, fwd=None):
        # the sensor's model sits on its Backward face: Backward against the wall it hangs on (the owner,
        # 2026-11-10: wall-mounted blocks back to the wall, read from the mesh)
        s = place(SENSOR, c, fwd or IN, "Up", name="%s %s Sensor" % (tag, name))
        a, h = 1.25 * (2 * max(U, 1) - 1) / 2 + 0.5, 2.5
        s.xml = "\n".join(['<FieldMin x="%s" y="%s" z="%s" />' % (-a, -h, -along),
                           '<FieldMax x="%s" y="%s" z="%s" />' % (a, h, along),
                           sebp.toolbar([{"index": 0, "action": "Open_On", "block": door},
                                         {"index": 1, "action": "Open_Off", "block": door}]),
                           _xml_fields(PlaySound="false", DetectPlayers="true", DetectFloatingObjects="false",
                                       DetectSmallShips="false", DetectLargeShips="false", DetectStations="false",
                                       DetectSubgrids="false", IsActive="false", DetectAsteroids="false",
                                       DetectOwner="true", DetectFriendly="true", DetectNeutral="true",
                                       DetectEnemy="true")])
        return s

    def door_at(t, name, open_=False):
        c = cell(t, 0, wy)
        b = place(door_key, c, OUT, "Up", name="%s %s" % (tag, name),
                  props=[("State", "true")] if open_ else [("State", "false")])
        rep["doors"] += 1
        return b

    # compartments along the arm: the root (neck door to the first gate), the runs between gates, the last run
    bounds = [t_w] + gates + [t_p0]
    flags, light = [], light_props or (lambda *a: [])
    for i in range(len(bounds) - 1):
        a, b = bounds[i], bounds[i + 1]
        run = [t for t in range(a + 1, b) if kind.get(t) == "window"]
        vt = run[0] if run else a + 1
        used.add(cell(vt, 0, top))                                 # the vent's cell, and the light's
        if len(run) >= 3:
            used.add(cell(run[len(run) // 2], 0, top))
        near_ = [s for s in range(a + 1, b) if kind.get(s) in ("plain", None)] +             [s for s in (a, b) if s != t_p0 and (i or s != a)] +             [s for s in range(a + 1, b) if kind.get(s) == "support"]
        sl = slot(near_)                                           # (not the pod's wall: the pod refills it)
        if sl is None:
            rep["warnings"].append("dock %s: no slot for section %d's pressure flag (slices %d..%d)" % (tag, i + 1, a, b))
            return
        fl = flag("Section %d" % (i + 1), sl)
        flags.append(fl)
        c = cell(vt, 0, top)
        if g.at(c) is not None and g.at(c).key in (ROUND_WINDOW, FLAT_WINDOW):
            g.remove(g.at(c))
        vent("Section %d" % (i + 1), c, "Down", OUT, fl)
        if len(run) >= 3:                                          # a light from the middle window slice's roof
            mt = run[len(run) // 2]
            c = cell(mt, 0, top)
            if g.at(c) is not None:
                g.remove(g.at(c))
            hull.pop(c)
            g.place(WALL, c)
            placed[WALL] += 1
            put(LIGHT, cell(mt, 0, top - 1), "Down", OUT, name="%s Section %d Light" % (tag, i + 1),
                props=light([235, 240, 255], 1.5, 4))
    # the gates
    for i, t in enumerate(gates):
        if U == 1:
            gd = door_at(t, "Gate %d" % (i + 1), open_=True)
        else:
            for u in (-U, U):
                for y in walk_rows[:2]:
                    clear(cell(t, u, y))
            for u in range(-U + 1, U):
                for y in walk_rows[:2]:
                    clear(cell(t, u, y))
            lo = tuple(min(p, q) for p, q in zip(cell(t, -U, wy), cell(t, U, wy)))
            gd = place(GATE5, lo, OUT, "Up", name="%s Gate %d" % (tag, i + 1), props=[("State", "true")])
            for u in range(-U + 1, U):                             # over the gate up to the roof: wall
                for y in walk_rows[2:]:
                    place(WALL, cell(t, u, y), "Forward", "Up")
        rep["gates"] += 1
        around = [t] + list(range(t - ns // 2, t + ns // 2 + 1)) + [t - ns // 2 - k for k in range(1, 4)]
        se = slot(around)
        sl = slot(around)
        if se is None or sl is None:
            rep["warnings"].append("dock %s: no slots for gate %d's lock" % (tag, i + 1))
            continue
        lock(gd, flags[i], flags[i + 1], se, sl, gate=True, name="Gate %d" % (i + 1))
    # the neck's door, its side's vent and flag, its sensor in the neck corridor
    dn = door_at(t_w, "Neck Door")
    # the corridor's end wall round the door (the owner, 2026-11-11): flush wall over the whole height the neck's
    # corridor has there (above the arm's roof too, where an open pocket was left), nothing but the door in it; the
    # vent in its top row; the door's automation in the arm's own walls past it, not in the end wall
    neck_rows = []
    y = wy
    while free(cell(t_w - 1, 0, y)) and y < wy + 12:
        neck_rows.append(y)
        y += 1
    for u in range(-U, U + 1):
        for y in neck_rows:
            c = cell(t_w, u, y)
            if c != cell(t_w, 0, wy) and free(c):
                place(WALL, c, "Forward", "Up")
    neck_cells = [cell(t_w, u, y) for y in neck_rows for u in range(-U, U + 1)
                  if occ(cell(t_w, u, y)) and cell(t_w, u, y) != cell(t_w, 0, wy) and free(cell(t_w - 1, u, y))
                  and cell(t_w, u, y) not in used and (g.at(cell(t_w, u, y)) is None
                                                       or g.at(cell(t_w, u, y)).key.startswith("CubeBlock/"))]
    neck_cells.sort(key=lambda c: (-c[1], -abs(c[2] if ax == 0 else c[0])))   # the top row first, its corners first
    near = [t_w + 1, t_w + 2, t_w + 3, t_w + 4]
    if neck_cells:
        used.add(neck_cells[0])                                    # the neck side's vent
    others = [slot(near) for _ in range(3)]
    if not neck_cells or None in others:
        rep["warnings"].append("dock %s: the neck wall (t %d) has no room for its door's automation" % (tag, t_w))
    else:
        used.add(neck_cells[0])
        fn = flag("Neck Side", others[0])
        vent("Neck Side", neck_cells[0], IN, "Up", fn)
        lock(dn, fn, flags[0], others[1], others[2], name="Neck Door")
    # the sensor: hanging from the corridor's ceiling in the cell in front of the door (its model on its Backward
    # face, so Backward up), else lower on the end wall's face
    for y in sorted(neck_rows, reverse=True):
        c = cell(t_w - 1, 0, y)
        if free(c) and y > wy:
            ceiling = y == neck_rows[-1] and not free(cell(t_w - 1, 0, y + 1))
            sensor(c, dn, 2.5 * 3, "Neck Door", fwd="Down" if ceiling else IN)
            break
    else:
        rep["warnings"].append("dock %s: no cell for the neck door's sensor" % tag)
    # where the arm meets the pod's end face: its bottom corners inverted round corners (the owner, 2026-11-10: the
    # pod's rounded end curved away from the arm). The cell's shape is the union of the pod's rounded end edge and
    # the arm's rounded floor edge; both inverted corners in every pose are scored against it, the best placed
    from .sketch import pieces, N as SN
    ps = pieces("Large")
    hw, ay0, ay1 = spec["half_width"], spec["y"][0], spec["y"][1]
    for u in (-U, U):
        c = cell(t_p0, u, yf)
        if c not in hull.at or len(hull.blocks[hull.at[c]][3]) != 1:
            continue
        g_ = (np.indices((SN, SN, SN)).reshape(3, -1).T + 0.5) / SN - 0.5 + np.array(c, float)   # world x, y, z
        g_[:, 1] = c[1] + (g_[:, 1] - c[1] + 0.5)                  # rows run y .. y + 1
        tt = sg * (g_[:, 0] if ax == 0 else g_[:, 2])
        uu = g_[:, 2] if ax == 0 else g_[:, 0]
        yy = g_[:, 1]
        d_t = np.maximum(pr0 + 1 - tt, 0)
        d_u = np.maximum(np.abs(uu) - (pw - 1), 0)
        d_y = np.maximum(np.maximum(py0 + 1 - yy, yy - (py1 - 1)), 0)
        pod_in = d_t ** 2 + d_u ** 2 + d_y ** 2 <= 1
        a_u = np.maximum(np.abs(uu) - (hw - 1), 0)
        a_y = np.maximum(np.maximum(ay0 + 1 - yy, yy - (ay1 - 1)), 0)
        arm_in = (np.abs(uu) <= hw) & (a_u ** 2 + a_y ** 2 <= 1)
        target = (pod_in | arm_in).reshape(SN, SN, SN).reshape(-1)
        best = None
        for sub in (INV_CORNER, "LargeBlockArmorRoundCornerInv"):
            for f2, u2 in POSES:
                o = ps.occ(sub, f2, u2)
                if o is None:
                    continue
                m = float((np.asarray(o).reshape(-1) ^ target).mean())
                if best is None or m < best[0]:
                    best = (m, sub, f2, u2)
        if best:
            hull.put(c, (best[1], best[2], best[3], [c], [np.ones((SN, SN, SN), bool)]))
            rep.setdefault("junction", []).append("%s %.3f" % (best[1], best[0]))
    # the pod: its inside emptied, its walls, doors, connector, chamber and room. The connector stands out past the
    # pod's flat outer end (the owner, 2026-11-10: armour flush round it would block a docking ship), a cell down so
    # its inner platform is level with the floor; the chamber is the pod's end slice, opened over the connector's
    # footprint, and the cell behind it
    pin_u = range(-(PU - 1), PU)
    pin_rows = list(range(int(round(py0)) + 1, pt))
    for t in range(t_p0, t_p1):
        for u in pin_u:
            for y in pin_rows:
                clear(cell(t, u, y))
    for u in (-1, 0, 1):                                           # the end slice's opening to the connector
        for y in (wy, wy + 1):
            clear(cell(t_p1, u, y))
    t_in = t_p1 - n_ch
    dr = door_at(t_p0, "Waiting Room Door")
    di = door_at(t_in, "Airlock Door")
    for t in (t_p0, t_in):
        for u in pin_u:
            for y in pin_rows:
                c = cell(t, u, y)
                if c != cell(t, 0, wy):
                    place(WALL, c, "Forward", "Up")
    lo = tuple(min(p, q) for p, q in zip(cell(t_p1 + 1, -1, wy - 1), cell(t_p1 + 2, 1, wy - 1)))
    con = place(CONNECTOR, lo, OUT, "Up", name="%s Airlock Connector" % tag)
    # the room's and the chamber's flags and vents, the doors' locks (in the walls: timers and controllers are
    # airtight)

    def wall_block(t, kind_, name, props=None):
        c = wall_slot(t, list(pin_u), pin_rows, {cell(t, 0, wy)})
        if c is None:
            return None
        return place(kind_, c, OUT if t == t_in else IN, "Up", name="%s %s" % (tag, name), props=props)
    f_room = wall_block(t_in, TIMER, "Waiting Room Pressure")
    f_ch = wall_block(t_in, TIMER, "Airlock Pressure")
    vent("Waiting Room", cell(t_p0 + 1, 0, pt), "Down", OUT, f_room)
    v_ch = vent("Airlock", cell(t_in + 1, 0, pt), "Down", OUT, f_ch)
    c1, c2 = wall_slot(t_in, list(pin_u), pin_rows, {cell(t_in, 0, wy)}), \
        wall_slot(t_in, list(pin_u), pin_rows, {cell(t_in, 0, wy)})
    if c1 and c2:
        lock(di, f_room, f_ch, (c1, OUT, "Up"), (c2, OUT, "Up"), name="Airlock Door")
    c1, c2 = wall_slot(t_p0, list(pin_u), pin_rows, {cell(t_p0, 0, wy)}), \
        wall_slot(t_p0, list(pin_u), pin_rows, {cell(t_p0, 0, wy)})
    if c1 and c2:
        lock(dr, flags[-1], f_room, (c1, IN, "Up"), (c2, IN, "Up"), name="Waiting Room Door")
    # cycling the airlock: close the door, then draw the air out (a timer waits for the door)
    t2 = wall_block(t_p0, TIMER, "Airlock Cycle Vent", props=[("Delay", 2000)])
    t1 = wall_block(t_p0, TIMER, "Airlock Cycle Out")
    if t1 is not None and t2 is not None:
        t2.xml = sebp.toolbar([{"index": 0, "action": "Depressurize_On", "block": v_ch}])
        t1.xml = sebp.toolbar([{"index": 0, "action": "Open_Off", "block": di},
                               {"index": 1, "action": "Start", "block": t2}])
    up_row = pin_rows[-1]
    sensor(cell(t_p0 + 1, PU - 1, up_row), dr, 2.5 * 2.5, "Waiting Room Door", fwd=OUT)  # on the door's wall
    sensor(cell(t_in - 1, -(PU - 1), up_row), di, 2.5 * 1.5, "Airlock Door")
    # buttons: in the room by the door, in the chamber, against the side wall: the console is on the model's
    # Forward face, so Forward goes into the wall (the owner, 2026-11-10: they stood in the airlock's walkway)
    for t, u in ((t_in - 1, PU - 1), (t_in + 1, PU - 1)):
        bp_ = place(BUTTONS, cell(t, u, wy), NAME[acr] if u > 0 else NAME[tuple(-v for v in acr)], "Up",
                    name="%s Airlock Controls" % tag)
        if t1 is not None:
            bp_.xml = sebp.toolbar([{"index": 0, "action": "Depressurize_Off", "block": v_ch},
                                    {"index": 1, "action": "TriggerNow", "block": t1}])
    # the room: seats along the sides facing the aisle, a departures panel, lights
    for t in range(t_p0 + 1, t_in):
        for u in [v for v in pin_u if v != 0 and (abs(v) == PU - 1 or (PU > 2 and abs(v) == 1))]:
            c = cell(t, u, wy)
            if not free(c):
                continue
            face = tuple(-int(np.sign(u)) * v for v in acr) if abs(u) == PU - 1 else tuple(int(np.sign(u)) * v
                                                                                           for v in acr)
            if put(SEAT, c, NAME[face], "Up", name="%s Waiting Room Seat" % tag):
                rep["seats"] += 1
    c = cell(t_in - 1, 0, up_row)
    if free(c):
        b = place(LCD, c, OUT, "Up", name="%s Departures" % tag)   # its screen's back on the airlock wall
    for t in range(t_p0 + 2, t_in, 3):
        put(LIGHT, cell(t, 0, up_row), "Down", OUT, name="%s Waiting Room Light" % tag,
            props=light([255, 244, 230], 2, 5))
    put(LIGHT, cell(t_in + 1, -(PU - 1), up_row), "Down", OUT, name="%s Airlock Light" % tag,
        props=light([255, 244, 230], 1.5, 3))
    _dock_marks(tag, marks or {}, cell, free, put, g, rep, acr, OUT, IN, t_w, t_p0, t_p1, PU, wy, top, up_row,
                py1)


SYMBOL = "CubeBlock/LargeSymbol%d"              # the glyph lies on its Down face, read from Up, its top at Forward
DOCK_ORDER = ("+X", "+Z", "-X", "-Z")


def dock_number(tag):
    """The dock's number (the owner, 2026-11-11): the upper docks 1-4, the lower 5-8, each level in +X, +Z, -X, -Z
    order."""
    level, side = tag.split()
    return (0 if level == "Upper" else 4) + DOCK_ORDER.index(side) + 1


def _dock_marks(tag, marks, cell, free, put, g, rep, acr, OUT, IN, t_w, t_p0, t_p1, PU, wy, top, up_row, py1):
    """The dock's number and its turret (the owner, 2026-11-11): number blocks on both sides of the pod; a "DOCK n"
    sign in the waiting room, in the arm by the room's door and on the neck's side of the neck door; a small turret
    on the pod's top (point defence and the dock's security)."""
    from . import lcdart
    from .lib import sebp
    no = dock_number(tag)
    tm = (t_p0 + t_p1) // 2
    # number blocks on the pod's two sides, at the walking row's height, read from outside
    for su in (1, -1):
        outv = tuple(su * v for v in acr)
        for u in range(PU, PU + 4):
            c = cell(tm, su * u, wy + 1)
            if free(c) and not free(cell(tm, su * (u - 1), wy + 1)):
                if put(SYMBOL % no, c, "Up", NAME[outv], name="Dock %d Number" % no):
                    rep["numbers"] = rep.get("numbers", 0) + 1
                break
    # the pod's turret, on its roof's middle
    tk = marks.get("pod_turret")
    if tk:
        from .sketch import _defs
        _defs(tk)
        for y in range(int(py1) + 4, wy, -1):
            if not free(cell(tm, 0, y)):
                if put(tk, cell(tm, 0, y + 1), "Forward", "Up", name="Dock %d Turret" % no):
                    rep["turrets"] = rep.get("turrets", 0) + 1
                break
    # signs: the screen's back on the wall it faces away from
    xml = lcdart.sign_xml("DOCK %d" % no, font_size=float(marks.get("sign_font", 4.0)))
    spots = [(t_p0 + 1, IN, (up_row, up_row - 1), "Waiting Room"),   # in the room, over its door
             (t_p0 - 1, OUT, (top - 1, top - 2, wy + 1), "Arm"),    # in the arm, by the room's door
             (t_w - 1, OUT, (wy + 1, wy + 2, top - 1), "Neck")]     # the neck's side of the neck door
    for t, fw, ys, where in spots:
        done = False
        for y in ys:
            for u in (0, 1, -1):
                c = cell(t, u, y)
                if free(c) and put(LCD, c, fw, "Up", name="Dock %d Sign, %s" % (no, where)):
                    g.at(c).xml = xml
                    done = True
                    break
            if done:
                break
        if done:
            rep["signs"] = rep.get("signs", 0) + 1
        else:
            rep["warnings"].append("dock %d: no cell for its %s sign" % (no, where.lower()))
