"""Sample blueprints of interior surface sets: templates of how the Lormar's interiors could be finished (the owner,
2026-11-11). Rebuilt from scratch after the owner's notes of 2026-11-11 (round 3); research/interior-surfaces.md
holds the block faces and the floor-marking research.

The owner's rules applied here:
  - tall rooms and halls take the Imperial (GFA) walls, never mixed with vanilla wall blocks;
  - an Imperial column has one block orientation top to bottom; columns turn (Interior Wall's lit strip, or its
    plain back) only with intent: framing an entrance, a frontage, a storage edge, a bay. Opposite walls match;
    the twins mirror about a run's middle, the plain side out at an open end;
  - no zig-zags anywhere (Interior Wall 2's lit face never on a wall; its grating top and light-bar bottom are fine);
  - no Passage walls in rooms or halls (greebles and tight spaces only);
  - the Sci-Fi wall is a lab block: floor (its top), ceiling (its bottom), and now and then a wall block at floor
    level (any of its four sides, one in four each; never all the walls, never stacked). Elsewhere it only breaks a
    run of one wall style where the zone changes, at floor level;
  - the Signal inset walls (handrails) only at the walking row; vanilla rooms layer a different block above;
  - transitions (the Automatons angled wall) sit between other blocks, never at a run's end or a corner;
  - floors with intent: lanes with mirrored yellow edges (yellow outside), chevrons one lane in and one out, white
    hazard bands between the lanes, hatched sills, corner marks for pallet spots, grating or grille inside a
    sectioned area; modded and DLC floors mixed, now and then an interior block's top face;
  - palette colours; doors by room theme in the KDY accent.

The template: a corridor 3 wide and 2 rows tall (the Lormar's deck), closed at one end; a room off it (an office,
a lab or a workshop) with a door and a sign; the corridor opens into a tall hall (6 rows) laid out as a small
warehouse: two lanes from the corridor, storage strips either side with shelves at mixed stock levels. The shell
round it is light armour (the hull).

  python -m generator.interior_samples OUT_DIR [--open]   one blueprint per set, OUT_DIR/<set>[-open]/bp.sbc
"""
import os
import random
import sys

import numpy as np

from . import blockfaces
from .lib import sebp

ARMOUR = "CubeBlock/LargeBlockArmorBlock"
NAMES = ("Forward", "Backward", "Left", "Right", "Up", "Down")
X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
NX, NY, NZ = (-1, 0, 0), (0, -1, 0), (0, 0, -1)
D4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


def _hsv(rgb):
    import colorsys
    h, s, v = colorsys.rgb_to_hsv(*(c / 255.0 for c in rgb))
    return (h, s - 0.8, v - 0.45)


# the palette (the Lormar's: Imperial greys, KDY red accents; labs a cleaner white)
COL = {"wall": _hsv((168, 170, 174)), "wall_low": _hsv((128, 130, 136)), "band": _hsv((92, 96, 104)),
       "floor": _hsv((70, 72, 78)), "store": _hsv((52, 54, 58)), "ceiling": _hsv((196, 198, 202)),
       "accent": _hsv((150, 28, 32)), "shell": _hsv((110, 112, 116)), "lab": _hsv((214, 218, 222))}

GW, GWM = "CubeBlock/GFA_LG_IMP_InteriorWall", "CubeBlock/GFA_LG_IMP_InteriorWall_Mirror"
GW2, GW2M = "CubeBlock/GFA_LG_IMP_InteriorWall2", "CubeBlock/GFA_LG_IMP_InteriorWall2_Mirror"
HALF, HALF_LIT = "CubeBlock/GFA_LG_IMP_InteriorWall_Half", "CubeBlock/GFA_LG_IMP_InteriorWall_Half_Inv"
HALF2 = "CubeBlock/GFA_LG_IMP_InteriorWall2_Half"
ARCH = "CubeBlock/GFA_LG_IMP_CorridorArc"       # 3 x 1: posts in the side cells, a lit beam over the middle
LIT, PLAIN = NZ, Z                              # Interior Wall: its straight lit strip (-Z), its plain back (+Z)
PLAIN_SIDE = {GW: X, GWM: NX, GW2: NX, GW2M: X}  # the side without the dark inset panel
MIRROR = {GW: GWM, GWM: GW, GW2: GW2M, GW2M: GW2}
# the column styles: (twin keys or one key, the face to the room). Half walls are recessed half a cell: their open
# (-Z) face to the room, their full back (+Z) seals
STYLES = {"w1a": ((GW, GWM), LIT), "w1b": ((GW, GWM), PLAIN), "w2a": ((GW2, GW2M), Z), "w2b": ((GW2, GW2M), NZ),
          # the half walls: only beside a transition or another half wall (the owner), so no column style uses them
          "half": ((HALF,), NZ), "half_lit": ((HALF_LIT,), NZ), "half_w2": ((HALF2,), NZ)}

INSET = "CubeBlock/LargeBlockInsetWall"
INSET_LIGHT = "InteriorLight/LargeBlockInsetWallLight"
INSET_PILLAR = "CubeBlock/LargeBlockInsetWallPillar"
INSET_IN = "CubeBlock/LargeBlockInsetWallCorner"
INSET_OUT = "CubeBlock/LargeBlockInsetWallCornerInverted"
SCIFI = "CubeBlock/LargeBlockSciFiWall"
SCIFI_SIDES = (X, NX, Z, NZ)                    # its four sides (grille, panel, two handlebars)
HANDLEBAR = NZ
WINDOW = "CubeBlock/ExtendedWindowRailing"      # its rail on -Z
INTERIOR = "CubeBlock/LargeBlockInteriorWall"   # the base game's: one panel on all four sides
ANGLED = "CubeBlock/AngledInteriorWallA"        # Automatons: a transition, its exposed face to the room
INSET_CEIL_LIGHT = "InteriorLight/LargeBlockInsetLight"     # Automatons: lit on its Backward (+Z) face
SHELVES = ("CubeBlock/StorageShelf1", "CubeBlock/StorageShelf2", "CubeBlock/StorageShelf3")

# floor faces: (key, local face up, {feature: quarter turns}) from the face and turn renders
FW = "CubeBlock/LargeBlockFloor"
GF = "CubeBlock/GFA_LG_IMP_HangarFloor"
FACES = {
    "plain": (FW + "Center", Y, {None: 0}),
    "grille": (FW + "Center", X, {(1, 0): 0, (0, 1): 1, (-1, 0): 2, (0, -1): 3}),
    "hazard": (FW + "Decal", Y, {(1, 0): 0, (0, 1): 1, (-1, 0): 2, (0, -1): 3}),     # hatched, on that edge
    "border": (FW + "Edge", X, {(0, 1): 0, (-1, 0): 1, (0, -1): 2, (1, 0): 3}),
    "corner": (FW + "Edge", Z, {(1, 1): 0, (-1, 1): 1, (-1, -1): 2, (1, -1): 3}),
    "lane": (FW + "Passage", Y, {"z": 0, "x": 1}),
    "u_end": (FW + "Passage", X, {(0, -1): 0, (1, 0): 1, (0, 1): 2, (-1, 0): 3}),
    "g_plate": (GF, Y, {None: 0}),
    "g_chevron": (GF, Z, {(1, 0): 0, (0, 1): 1, (-1, 0): 2, (0, -1): 3}),             # the way they point
    "g_line": (GF, NX, {(0, 1): 0, (-1, 0): 1, (0, -1): 2, (1, 0): 3}),               # the side the yellow is on
    "g_bands": (GF, NZ, {"x": 0, "z": 1}),                                            # white hazard bands
    "g_corner": (GF, X, {None: 0}),                                                   # corner marks: a pallet spot
    "grating": (GW2, Y, {None: 0}),                                                   # Interior Wall 2's top
    "scifi_top": (SCIFI, Y, {None: 0}),                                               # labs
}
CEIL = {   # ceiling faces, turned down
    "c_plain": (FW + "Center", Y), "c_grille": (FW + "Center", X),
    "c_bars": (GW2, NY),                         # Interior Wall 2's light bars
    "c_scifi": (SCIFI, NY),                      # the Sci-Fi wall's dim strips: labs
}

# a 2-row room's floor row: themed inset blocks first, by wall and position (back wall by x, side walls by z, both
# sides mirrored); the base Interior Wall backfills, plain painted armour above it (the owner, 2026-11-11)
LOCKERS, LOCKER_ROOM = "CargoContainer/LargeBlockLockers", "CargoContainer/LargeBlockLockerRoom"
LAB_CABINET = "CargoContainer/LargeBlockLabCabinet"
ACCESS1, ACCESS2 = "TerminalBlock/LargeBlockAccessPanel1", "TerminalBlock/LargeBlockAccessPanel2"
FULL_LCD = "TextPanel/LargeFullBlockLCDPanel"
FRONT = {FULL_LCD: X}                           # the face to the room (the detectors'); the others' is -Z
THEMED = {
    "office": {"back": {3: LOCKERS, 7: LOCKERS}, "side": {4: LOCKER_ROOM, 6: FULL_LCD}},
    "lab": {"back": {5: LAB_CABINET, 7: LAB_CABINET}, "side": {4: LAB_CABINET, 6: LAB_CABINET}},
    "workshop": {"back": {3: ACCESS1, 7: ACCESS1}, "side": {4: LOCKERS, 6: ACCESS2}},
}

ROOMS = {   # door (by theme), sign, furniture
    "office": ("Door/LargeBlockCentredDoorGlass", "DOCK OFFICE"),
    "lab": ("Door/LargeBlockLabDoor", "LAB"),
    "workshop": ("Door/LargeBlockOffsetDoor", "WORKSHOP"),
}

# the sets. Every hall is Imperial (tall); the 2-row corridor and room take `walls` (gfa, or the Signal walking row
# under `upper`)
SETS = {
    # accents (Interior Wall: w1a lit strip, w1b plain back; Interior Wall 2: w2a, w2b its two faces), by intent:
    # field, a shelf run's centre column, the pallet bays, the lanes' axis, the storage edges, a room's frontage
    "A": dict(title="Imperial throughout - GFA corridor, office and hall", walls="gfa", room="office",
              hall_floor="gfa", aisle="grating", light="c_bars",
              accent=dict(field="w1a", center="w2b", bay="w1b", axis="w2a", edge="w2b", frontage="w1b")),
    "B": dict(title="Signal corridor and office, Imperial hall", walls="signal", upper="interior", room="office",
              hall_floor="fieldwork", aisle="grille", light="inset",
              accent=dict(field="w2a", center="w1a", bay="w2b", axis="w1b", edge="w1a")),
    "C": dict(title="Signal corridor, Sci-Fi lab in an alcove, Imperial hall", walls="signal", upper="interior",
              room="lab", hall_floor="gfa", aisle="grille", light="inset", alcove=True,
              accent=dict(field="w1b", center="w2a", bay="w1a", axis="w2b", edge="w2a")),
    "D": dict(title="Industrial - Signal corridor with angled band, workshop in an alcove, Imperial hall",
              walls="signal", upper="angled", room="workshop", hall_floor="fieldwork", aisle="grating",
              light="inset", alcove=True,
              accent=dict(field="w2b", center="w1a", bay="w1b", axis="w2a", edge="w1b")),
}


def _defs(key):
    from .sketch import _defs as d
    return d(key)


def _poses():
    for f in NAMES:
        for u in NAMES:
            if abs(np.dot(sebp.DIRS[f], sebp.DIRS[u])) < 0.5:
                yield f, u, sebp.basis(f, u)


def _v(R, a):
    return tuple(int(v) for v in np.rint(R @ np.array(a, float)))


def face_pose(face, world, ref=Y, world_ref=(0, 1, 0)):
    """(fwd, up) turning the block's `face` onto `world` and its `ref` onto `world_ref`."""
    for f, u, R in _poses():
        if _v(R, face) == tuple(world) and _v(R, ref) == tuple(world_ref):
            return f, u
    for f, u, R in _poses():
        if _v(R, face) == tuple(world):
            return f, u
    return "Forward", "Up"


def finished(key):
    return (blockfaces.exposed(key) or [NZ])[0]


def tile(name, feature=None):
    key, face, turns = FACES[name]
    j = turns.get(feature, 0)
    for f, u, R in _poses():
        if _v(R, face) == (0, 1, 0):
            fv, uv = sebp.DIRS[f], sebp.DIRS[u]
            for _ in range(j):
                fv, uv = (-fv[2], fv[1], fv[0]), (-uv[2], uv[1], uv[0])
            return key, sebp.VEC2DIR[tuple(fv)], sebp.VEC2DIR[tuple(uv)]


def build(tag, out_dir, open_top=False, seed=11):
    s = SETS[tag]
    rng = random.Random(seed)
    bp = sebp.Blueprint("Lormar Interior Sample %s" % tag)
    g = bp.grid(bp.name)
    placed = {}

    def put(key, c, fwd="Forward", up="Up", colour=None, name=None, props=None, xml=None):
        if key is None or g.at(c) is not None:
            return False
        _defs(key)
        if not g.fits(key, c, fwd, up):
            return False
        g.place(key, c, fwd, up, **({"color": colour} if colour else {}), name=name, props=props, xml=xml)
        placed[key] = placed.get(key, 0) + 1
        return True
    # ---- the spaces: (x, z) -> (height in rows, what) ----------------------------------------------------------
    room = s["room"]
    space = {}
    for x in range(0, 12):
        for z in range(-1, 2):
            space[(x, z)] = (2, "corridor")
    for x in range(-4, 0):                                         # a 1-row passage off the corridor's end: the
        for z in range(-1, 2):                                     # Imperial arch's place (1 cell tall)
            space[(x, z)] = (1, "passage")
    for x in range(3, 8):
        for z in range(3, 7):
            space[(x, z)] = (2, room)
    door = (6, 2)
    if s.get("alcove"):                                            # the door set back a cell: an alcove before it,
        space[door] = (1, "alcove")                                # flush walls beside it
        door = (6, 3)
        for c in ((5, 3), (7, 3)):
            del space[c]
    space[door] = (1, "door")
    CIRCULATION = {"corridor", "alcove", "hall", "passage"}
    for x in range(12, 21):
        for z in range(-4, 5):
            space[(x, z)] = (6, "hall")

    def what(c):
        return space.get(c, (0, None))[1]

    def is_open(x, y, z):
        w = space.get((x, z))
        return w is not None and 1 <= y <= w[0]
    # ---- the wall cells, per row: which spaces each faces --------------------------------------------------------
    wall = {}                                                      # (x, y, z) -> {"into": {dir}, "whats": {what}}
    for (x, z), (h, wk) in space.items():
        if wk == "door":
            continue                                               # its frame fills its cell
        for y in range(1, h + 1):
            for dx, dz in D4:
                c = (x + dx, y, z + dz)
                if is_open(*c):
                    continue
                w = wall.setdefault(c, {"into": set(), "whats": set()})
                w["into"].add((-dx, -dz))
                w["whats"].add(wk)
    for (x, z), (h, wk) in space.items():                          # a room's corners (only diagonal to it)
        if wk == "door":
            continue
        for y in range(1, h + 1):
            for dx in (1, -1):
                for dz in (1, -1):
                    c = (x + dx, y, z + dz)
                    if c in wall or is_open(*c) or is_open(x + dx, y, z) or is_open(x, y, z + dz):
                        continue
                    wall[c] = {"into": set(), "whats": {wk}, "diag": (-dx, -dz)}
    # columns: the space each wall column belongs to (the tallest it faces; a shared wall belongs to the corridor)
    cols = {}
    for (x, y, z), w in wall.items():
        col = cols.setdefault((x, z), {"ys": [], "into": set(), "whats": set()})
        col["ys"].append(y)
        col["into"] |= w["into"]
        col["whats"] |= w["whats"]
        if w.get("diag"):
            col["diag"] = w["diag"]
    for (x, z), col in cols.items():
        best = None
        for d in col["into"]:
            sp = space[(x + d[0], z + d[1])]
            rank = (sp[0], sp[1] == "corridor")
            if best is None or rank > best[0]:
                best = (rank, d, sp[1])
        col["d"], col["owner"] = (best[1], best[2]) if best else (None, next(iter(col["whats"])))

    def run_of(c, d, same):
        """(index, length, along) of column c in the straight run of columns `same` accepts, across d."""
        along = (1, 0) if d[0] == 0 else (0, 1)
        lo = c
        while same((lo[0] - along[0], lo[1] - along[1])):
            lo = (lo[0] - along[0], lo[1] - along[1])
        hi = c
        while same((hi[0] + along[0], hi[1] + along[1])):
            hi = (hi[0] + along[0], hi[1] + along[1])
        return (c[0] - lo[0]) + (c[1] - lo[1]), (hi[0] - lo[0]) + (hi[1] - lo[1]) + 1, along
    # ---- the Imperial columns: lit strip or plain back, by intent ------------------------------------------------

    acc = s["accent"]

    def gfa_style(c, owner, d):
        """The column's style, by intent: the field lit; accents on the lanes' axis, the storage edges, the pallet
        bays and a room's frontage (both sides of a corridor, so opposite walls match)."""
        x, z = c
        if owner == "hall":
            if d[0]:                                               # the end walls (over the mouth, the far one)
                return acc["axis"] if abs(z) <= 1 else acc["edge"] if abs(z) == 2 else acc["field"]
            return acc["bay"] if x % 4 == 0 else acc["center"] if x % 4 == 2 else acc["field"]   # the long walls
        if owner == "corridor" and d[0] == 0 and 3 <= x <= 7:
            return acc.get("frontage", acc["field"])
        return acc["field"]

    def gfa_pose(c):
        """(key, fwd, up) for Imperial column c: one orientation top to bottom."""
        col = cols[c]
        if col.get("diag"):                                        # a hidden corner: plain back, plain sides out
            dg = col["diag"]
            front, side = (dg[0], 0, 0), (0, 0, dg[1])
            f, u = face_pose(PLAIN, front)
            R = sebp.basis(f, u)
            for key in (GW, GWM):
                if _v(R.T, side) == PLAIN_SIDE[key]:
                    return key, f, u
            return GW, f, u
        d = col["d"]
        keys, face = STYLES[gfa_style(c, col["owner"], d)]
        f, u = face_pose(face, (d[0], 0, d[1]))
        if len(keys) == 1:
            return keys[0], f, u
        ka, kb = keys
        R = sebp.basis(f, u)
        others = [o for o in col["into"] if o != d and o != (-d[0], -d[1])]
        if others:                                                 # a corner seen from a second space: plain
            o = others[0]                                          # side toward it
            for key in (ka, kb):
                if _v(R.T, (o[0], 0, o[1])) == PLAIN_SIDE[key]:
                    return key, f, u
        same = lambda n: n in cols and cols[n].get("d") == d and not cols[n].get("diag")
        i, n, along = run_of(c, d, same)
        key = ka if i < n / 2.0 else kb                           # the twins mirror about the run's middle
        for end, sgn in ((0, -1), (n - 1, 1)):                     # an open end: the plain side out
            nb = (c[0] + sgn * along[0], c[1] + sgn * along[1])
            if i == end and nb not in cols:
                e = (sgn * along[0], 0, sgn * along[1])
                if _v(R.T, e) != PLAIN_SIDE[key]:
                    key = MIRROR[key]
        return key, f, u
    # ---- floors with intent --------------------------------------------------------------------------------------
    gfa_hall = s["hall_floor"] == "gfa"
    for (x, z), (h, wk) in space.items():
        c = (x, z)
        colour = COL["floor"]
        if wk == "door":
            name, feat = "hazard", (0, -1)                         # the sill: its stripe on the corridor's side
        elif wk == "alcove":
            name, feat = "plain", None
        elif wk == "passage":                                      # the lane runs on to a U at the end
            if z == 0:
                name, feat = ("u_end", (1, 0)) if x == -4 else ("lane", "x")
            elif x == -4:
                name, feat = "corner", (-1, z)
            else:
                name, feat = "border", (0, z)
        elif wk == "corridor":
            if x == 11:
                name, feat = "hazard", (1, 0)                      # the mouth into the hall
            elif z == 0:
                name, feat = "lane", "x"
            elif (x, z + 1) == door:
                name, feat = "plain", None                         # the door's approach
            else:
                name, feat = "border", (0, z)
        elif wk == "hall":
            if abs(z) >= 2:                                        # the storage strips, sectioned off the lanes
                colour = COL["store"]
                if abs(z) == 2:                                    # the edge: yellow outside / a hatched stripe
                    name, feat = ("g_line", (0, 1 if z > 0 else -1)) if gfa_hall else \
                        ("hazard", (0, -1 if z > 0 else 1))
                elif abs(z) == 4 and x % 4 == 0:
                    name, feat = "g_corner", None                  # a pallet spot between the shelf runs
                elif abs(z) == 3:
                    name, feat = s["aisle"], (1, 0)                # the storage aisle
                else:
                    name, feat = "plain", None                     # under the shelves
            elif z == 0:
                name, feat = "g_bands", "x"                        # white bands between the lanes
            elif x == 12:
                name, feat = "g_chevron", (1, 0) if z > 0 else (-1, 0)    # one lane in, one out
            else:
                name, feat = ("g_plate", None) if gfa_hall else ("lane", "x")
        elif wk == "lab":
            name, feat = "scifi_top", None
            colour = COL["lab"]
        else:                                                      # office, workshop
            w = [d for d in D4 if what((x + d[0], z + d[1])) not in (wk, "door", "alcove")]
            wx, wz = [d for d in w if d[0]], [d for d in w if d[1]]
            if wx and wz:
                name, feat = "corner", (wx[0][0], wz[0][1])
            elif w:
                name, feat = "border", w[0]
            elif c == (5, 5):
                name, feat = "grille", (0, 1)
            else:
                name, feat = "plain", None
        key, f, u = tile(name, feat)
        put(key, (x, 0, z), f, u, colour=colour)
    # ---- walls ---------------------------------------------------------------------------------------------------
    lab_scifi = set()
    alcove_sides = {(5, 3), (7, 3)} if s.get("alcove") else set()   # flush beside the set-back door

    def signal_cell(c3, w, col):
        """The vanilla rows of a 2-row room: the Signal walking row (row 1), `upper` above."""
        x, y, z = c3
        into = sorted(w["into"])
        if not (w["whats"] & CIRCULATION):                         # inside a room: no handrail walls (they are for
            if y == 1:                                             # circulation). The floor row: themed blocks,
                t = themed(c3, w)                                  # the Sci-Fi wall now and then in a lab, the
                if t:                                              # base Interior Wall as backfill
                    return t
                if c3 in lab_scifi:
                    d = into[0]
                    return SCIFI, face_pose(rng.choice(SCIFI_SIDES), (d[0], 0, d[1])), COL["lab"]
                return INTERIOR, ("Forward", "Up"), COL["wall"]
            below = g.at((x, y - 1, z))                            # never an Interior Wall on an Interior Wall:
            if below is not None and below.key == INTERIOR:        # plain armour in the room's palette over it
                return ARMOUR, ("Forward", "Up"), COL["lab"] if room == "lab" else COL["wall"]
            return INTERIOR, ("Forward", "Up"), COL["wall"]
        if y == 1:
            if w.get("diag"):
                return INSET_OUT, corner_pose(INSET_OUT, [(0, 0, w["diag"][1]), (w["diag"][0], 0, 0)]), COL["wall_low"]
            if len(into) == 2 and into[0] != (-into[1][0], -into[1][1]):
                return INSET_IN, corner_pose(INSET_IN, [(a[0], 0, a[1]) for a in into]), COL["wall_low"]
            if len(into) == 2:                                     # the frontage: railed windows onto the corridor
                d = next(v for v in into if what((x + v[0], z + v[1])) == "corridor")
                return WINDOW, face_pose(NZ, (d[0], 0, d[1])), COL["wall_low"]
            d = into[0]
            same = lambda n: (n[0], 1, n[1]) in wall and wall[(n[0], 1, n[1])]["into"] == w["into"]
            i, n, along = run_of((x, z), d, same)
            if i % 4 == 2:                                         # (no pillars: the owner saw one break the rail)
                key = INSET_LIGHT
            else:
                key = INSET
            return key, face_pose(finished(key), (d[0], 0, d[1])), COL["wall_low"]
        # row 2
        if s["upper"] == "angled" and len(into) == 1 and not w.get("diag"):
            d = into[0]
            same = lambda n: (n[0], y, n[1]) in wall and wall[(n[0], y, n[1])]["into"] == w["into"]
            i, n, along = run_of((x, z), d, same)
            if 0 < i < n - 1:                                      # a transition: between other blocks only
                return ANGLED, face_pose(finished(ANGLED), (d[0], 0, d[1])), COL["band"]
        return INTERIOR, ("Forward", "Up"), COL["wall"]

    def themed(c3, w):
        x, y, z = c3
        into = sorted(w["into"])
        if len(into) != 1 or w.get("diag") or (x, z) in alcove_sides:
            return None
        d = into[0]
        table = THEMED.get(room, {})
        key = table.get("back", {}).get(x) if d == (0, -1) else table.get("side", {}).get(z) if d[0] else None
        if key is None:
            return None
        return key, face_pose(FRONT.get(key, NZ), (d[0], 0, d[1])), COL["band"]

    def corner_pose(key, want):
        fr = blockfaces.exposed(key)[:2]
        for order in (want, want[::-1]):
            for f, u, R in _poses():
                if _v(R, Y) == (0, 1, 0) and all(_v(R, a) == tuple(b) for a, b in zip(fr, order)):
                    return f, u
        return "Forward", "Up"
    if room == "lab":                                              # a few Sci-Fi walls at floor level, sides at random
        cand = sorted(c for c, w in wall.items() if c[1] == 1 and w["whats"] == {"lab"} and len(w["into"]) == 1
                      and (c[0], c[2]) not in alcove_sides and themed(c, w) is None)
        lab_scifi = {c for c in cand if rng.random() < 0.3}
        if len(lab_scifi) >= len(cand):
            lab_scifi.discard(cand[0])
    for c3, w in sorted(wall.items()):
        x, y, z = c3
        col = cols[(x, z)]
        imperial = s["walls"] == "gfa" or col["owner"] == "hall"
        if s["walls"] != "gfa" and y == 1 and not imperial and w["whats"] == {"corridor"} and \
                any(cols.get((x + a, z + b), {}).get("owner") == "hall" for a, b in D4):
            d = sorted(w["into"])[0]                               # the zone change, beside the Imperial column:
            put(SCIFI, c3, *face_pose(HANDLEBAR, (d[0], 0, d[1])), colour=COL["band"])   # its handlebar caps the
            continue                                               # walking row's handrail
        if imperial:
            key, f, u = gfa_pose((x, z))
            put(key, c3, f, u, colour=COL["wall"])
        else:
            key, (f, u), colour = signal_cell(c3, w, col)
            put(key, c3, f, u, colour=colour)
    # ---- ceilings ------------------------------------------------------------------------------------------------
    vents = {(4, 0), (5, 5), (16, 0)}
    for (x, z), (h, wk) in space.items():
        c = (x, h + 1, z)
        if open_top or c in wall:
            continue
        if (x, z) in vents:
            key, face = CEIL["c_grille"]
        elif wk == "lab":
            key, face = CEIL["c_scifi"]
        elif wk == "hall":
            key, face = CEIL["c_bars"] if abs(z) == 2 else CEIL["c_plain"]   # light over the storage edges
        elif (wk == "corridor" and z == 0 and x % 3 == 1) or (x, z) == (5, 4):
            if s["light"] == "inset":
                put(INSET_CEIL_LIGHT, c, *face_pose(Z, (0, -1, 0), X, (1, 0, 0)), colour=COL["ceiling"])
                continue
            key, face = CEIL["c_bars"]
        else:
            key, face = CEIL["c_plain"]
        f, u = face_pose(face, (0, -1, 0), X if face in (Y, NY) else Y, (1, 0, 0))
        put(key, c, f, u, colour=COL["lab"] if wk == "lab" else COL["ceiling"])
    # ---- the shell: armour under the walls and over them ---------------------------------------------------------
    for (x, z), col in cols.items():
        put(ARMOUR, (x, 0, z), colour=COL["shell"])
        if not open_top:
            put(ARMOUR, (x, max(col["ys"]) + 1, z), colour=COL["shell"])
    # ---- the room: its door (accent), a sign, furniture, a vent high on its wall ----------------------------------
    put(ARCH, (-2, 1, -1), "Right", "Up", colour=COL["wall"], name="Passage Arch")   # floor to ceiling, 1 row
    door_key, sign_text = ROOMS[room]
    put(door_key, (door[0], 1, door[1]), "Backward", "Up", colour=COL["accent"], name=sign_text.title() + " Door")
    from . import lcdart
    put("TextPanel/LargeTextPanel", (door[0] - 1, 2, 1), "Backward", "Up", name=sign_text.title() + " Sign",
        xml=lcdart.sign_xml(sign_text, font_size=2.5))
    if room == "lab":
        put("OxygenTank/LargeBlockOxygenTankLab", (3, 1, 6), "Forward", "Up", name="Lab Oxygen Tank")
        put("Cockpit/LargeBlockDesk", (6, 1, 6), *face_pose(Z, (0, 0, -1)), name="Lab Desk")
    else:
        put("Cockpit/LargeBlockDesk", (4, 1, 6), *face_pose(Z, (0, 0, -1)), name=room.title() + " Desk")
        put("Cockpit/LargeBlockDesk", (5, 1, 6), *face_pose(Z, (0, 0, -1)), name=room.title() + " Desk 2")
    put("AirVent/AirVentFanFull", (7, 2, 6), *face_pose(NZ, (-1, 0, 0)), name=room.title() + " Vent")
    # ---- the hall's storage: shelves against the long walls, open to the aisle, at mixed stock levels -------------
    from .warehouse import STOCK
    for x in range(13, 20):
        if x % 4 == 0:
            continue                                               # the pallet bays
        for z in (4, -4):
            to_aisle = (0, 0, -1 if z > 0 else 1)
            for y in (1, 2):
                level = rng.choices(("full", "half", "empty"), (5, 4, 1) if y == 1 else (3, 4, 3))[0]
                b = STOCK[level]
                props = [("BuildPercent", b), ("IntegrityPercent", b)] if b else None
                put(SHELVES[(x + y) % 3], (x, y, z), *face_pose(Z, to_aisle), props=props)
    path = os.path.join(out_dir, tag + ("-open" if open_top else ""))
    os.makedirs(path, exist_ok=True)
    with open(os.path.join(path, "bp.sbc"), "w", encoding="utf-8") as fh:
        fh.write(bp.to_xml(bp.name, bp.name))
    return os.path.join(path, "bp.sbc"), placed


def main(argv):
    out = next((a for a in argv if not a.startswith("--")), os.path.join("build", "generator", "interior-samples"))
    for tag, s in SETS.items():
        p, placed = build(tag, out, open_top="--open" in argv)
        print("%s %s: %s (%d blocks)" % (tag, s["title"], p, sum(placed.values())))


if __name__ == "__main__":
    main(sys.argv[1:])
