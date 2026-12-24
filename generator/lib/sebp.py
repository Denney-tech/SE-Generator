"""A small library for building Space Engineers blueprints (bp.sbc) from Python.

Block data (size, centre, conveyor ports, stats) is the installed game's (generator/blockdefs.py).

Conventions (SE): grid cell i is centred at i * gridSize; block axes X=Right, Y=Up, Z=Backward;
Right = Forward x Up; <Min> is the block's min corner cell. The ship faces -Z.

Mechanical tops (measured from working blueprints and the game code, see README):
  piston  : top block centre = base box centre + Up * (0.157 + CurrentPosition) m
  rotors  : rotor block centre = stator box centre + R * (ModelOffset + electric_motor dummy
            + Up * Displacement)   (MyMotorBase.DummyPosition)
The top grid takes the base block's orientation, with the top block at cell (0,0,0).
"""

import random
import xml.sax.saxutils as su

import numpy as np

from generator import blockdefs

DEFS = dict(blockdefs.game())

DIRS = {"Forward": (0, 0, -1), "Backward": (0, 0, 1), "Left": (-1, 0, 0), "Right": (1, 0, 0),
        "Up": (0, 1, 0), "Down": (0, -1, 0)}
VEC2DIR = {v: k for k, v in DIRS.items()}

OWNER = 144115188075855895          # the III's owner identity; pasting reassigns ownership anyway
PISTON_TOP_OFFSET = 0.157           # metres, top centre above base centre at CurrentPosition 0

WHITE = (0.0, -0.8, 0.4)
GREY = (0.0, -0.95, 0.4)
GOLD = (0.122222222, -0.1, 0.26)
DARK = (0.0, -0.8, -0.15)

_rng = random.Random(4)


def new_id():
    return _rng.randrange(72057594037927936, 144115188075855872)


def basis(fwd, up):
    f = np.array(DIRS[fwd], float)
    u = np.array(DIRS[up], float)
    return np.column_stack([np.cross(f, u), u, -f])


def key_type(key):
    return key.split("/", 1)


class Block:
    def __init__(self, grid, key, mn, fwd, up, color, name, props, xml, eid):
        self.grid, self.key = grid, key
        self.type, self.subtype = key_type(key)
        self.min = np.array(mn, int)
        self.fwd, self.up = fwd, up
        self.color = color
        self.name = name
        self.props = props or []
        self.xml = xml or ""
        self.eid = eid
        d = DEFS.get(key)
        if d is None:
            raise KeyError("unknown block " + key)
        self.d = d
        self.R = basis(fwd, up)
        self.size = np.array(d["size"], int)
        self.ext = np.rint(np.abs(self.R) @ self.size).astype(int)
        self.top = None          # for mechanical bases: (grid, top block)
        self.parent = None       # for tops: base block

    def centre(self):
        """Box centre in grid cells."""
        return self.min + (self.ext - 1) / 2.0

    def local_to_cell(self, c):
        """Block-local cell index (0..size-1) -> grid cell."""
        return tuple(np.rint(self.centre() + self.R @ (np.array(c, float) - (self.size - 1) / 2.0)).astype(int))

    def cells(self):
        return [(self.min[0] + i, self.min[1] + j, self.min[2] + k)
                for i in range(self.ext[0]) for j in range(self.ext[1]) for k in range(self.ext[2])]

    def ports(self):
        out = []
        for p in self.d["conveyor_ports"]:
            c = np.array(p["cell"]) + np.array(self.d["center"])
            cell = self.local_to_cell(c)
            v = tuple(int(x) for x in np.rint(self.R @ np.array(DIRS[p["dir"]], float)))
            out.append((cell, v, p["small"]))
        return out

    def vec(self, local_dir):
        return tuple(int(x) for x in np.rint(self.R @ np.array(DIRS[local_dir], float)))


class Grid:
    def __init__(self, name, pos=(0, 0, 0), R=None, size="Large"):
        self.name = name
        self.pos = np.array(pos, float)
        self.R = np.eye(3) if R is None else np.array(R, float)
        self.size = size
        self.gs = 2.5 if size == "Large" else 0.5
        self.blocks = []
        self.occ = {}
        self.groups = {}

    def fits(self, key, at, fwd="Forward", up="Up"):
        b = Block(self, key, at, fwd, up, None, None, None, None, 0)
        return all(c not in self.occ for c in b.cells())

    def place(self, key, at, fwd="Forward", up="Up", color=WHITE, name=None, props=None, xml=None,
              group=None, replace=False, skin=None):
        terminal = not key.startswith("CubeBlock/")
        b = Block(self, key, at, fwd, up, color, name, props, xml, new_id() if terminal or name else 0)
        b.skin = skin
        for c in b.cells():
            if c in self.occ:
                if replace:
                    self.remove(self.occ[c])
                else:
                    o = self.occ[c]
                    raise ValueError("%s at %s overlaps %s (min %s) in cell %s" % (key, tuple(at), o.key, tuple(o.min), c))
        for c in b.cells():
            self.occ[c] = b
        self.blocks.append(b)
        if group:
            for gname in ([group] if isinstance(group, str) else group):
                self.groups.setdefault(gname, []).append(b)
        return b

    def remove(self, b):
        for c in b.cells():
            if self.occ.get(c) is b:
                del self.occ[c]
        self.blocks.remove(b)
        for g in self.groups.values():
            if b in g:
                g.remove(b)

    def at(self, cell):
        return self.occ.get(tuple(cell))


class Blueprint:
    def __init__(self, name):
        self.name = name
        self.grids = []

    def grid(self, name, **kw):
        g = Grid(name, **kw)
        self.grids.append(g)
        return g

    # ---- mechanical tops -------------------------------------------------------------
    def attach_top(self, base, top_key, name, cur=0.0, displacement=0.0, color=None):
        """Creates the top grid of a piston or rotor base and places its top block at (0,0,0)."""
        g = base.grid
        c = base.centre() * g.gs
        if base.type == "ExtendedPistonBase":
            local = c + base.R @ np.array([0.0, PISTON_TOP_OFFSET + cur, 0.0])
        else:
            dummy = next(np.array(x["pos"]) for x in base.d["dummies"] if x.get("name", "").lower().startswith("electric_motor"))
            off = np.array(base.d["model_offset"]) + dummy + np.array([0.0, displacement, 0.0])
            local = c + base.R @ off
        R = g.R @ base.R
        pos = g.pos + g.R @ local
        tg = self.grid(name, pos=pos, R=R)
        top = tg.place(top_key, (0, 0, 0), color=color)
        top.parent = base
        base.top = (tg, top)
        return tg, top

    # ---- checks ----------------------------------------------------------------------
    def budget(self):
        mass = 0.0
        thrust = {}
        power = 0.0
        store = 0.0
        gyro = 0.0
        h2 = 0.0
        cargo = 0
        g0 = self.grids[0]
        for g in self.grids:
            for b in g.blocks:
                mass += b.d["mass"]
                st = b.d["stats"]
                if b.type == "Thrust":
                    # thrust pushes opposite to the flame (block Forward), in the main grid frame
                    v = g0.R.T @ g.R @ -np.array(b.vec("Forward"), float)
                    k = VEC2DIR[tuple(int(x) for x in np.rint(v))]
                    thrust[k] = thrust.get(k, 0) + st.get("ForceMagnitude", 0)
                if b.type in ("Reactor",):
                    power += st.get("MaxPowerOutput", 0)
                if b.type == "BatteryBlock":
                    power += st.get("MaxPowerOutput", 0)
                    store += st.get("MaxStoredPower", 0)
                if b.type == "Gyro":
                    gyro += st.get("ForceMagnitude", 0)
                if b.type == "OxygenTank" and "Hydrogen" in b.subtype:
                    h2 += st.get("Capacity", 0)
                if b.type == "CargoContainer":
                    cargo += 1
        return dict(mass_kg=mass, thrust_N=thrust, power_MW=power, battery_MWh=store, gyro_Nm=gyro, h2_L=h2)

    def dlcs(self):
        return sorted({d for g in self.grids for b in g.blocks for d in b.d.get("dlcs", [])})

    def to_xml(self, subtype, display):
        out = ['<?xml version="1.0"?>',
               '<Definitions xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">',
               '  <ShipBlueprints>',
               '    <ShipBlueprint xsi:type="MyObjectBuilder_ShipBlueprintDefinition">',
               '      <Id Type="MyObjectBuilder_ShipBlueprintDefinition" Subtype="%s" />' % su.escape(subtype, {'"': "&quot;"}),
               '      <DisplayName>%s</DisplayName>' % su.escape(display)]
        out += ['      <DLC>%s</DLC>' % d for d in self.dlcs()]
        out += ['      <CubeGrids>']
        for g in self.grids:
            out += grid_xml(g)
        out += ['      </CubeGrids>',
                '      <EnvironmentType>None</EnvironmentType>',
                '      <WorkshopId>0</WorkshopId>',
                '      <OwnerSteamId>0</OwnerSteamId>',
                '      <Points>0</Points>',
                '    </ShipBlueprint>',
                '  </ShipBlueprints>',
                '</Definitions>', '']
        return "\n".join(out)


def quat(R):
    """(x, y, z, w) of the rotation whose columns are R (column-vector convention)."""
    m = R
    t = m[0, 0] + m[1, 1] + m[2, 2]
    if t > 0:
        s = np.sqrt(t + 1.0) * 2
        return ((m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, 0.25 * s)
    if m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = np.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        return (0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s, (m[2, 1] - m[1, 2]) / s)
    if m[1, 1] > m[2, 2]:
        s = np.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        return ((m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s, (m[0, 2] - m[2, 0]) / s)
    s = np.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
    return ((m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s, (m[1, 0] - m[0, 1]) / s)


def f(x):
    x = float(x)
    if abs(x) < 1e-9:
        x = 0.0
    return repr(round(x, 9))


def grid_xml(g):
    fwd = -g.R[:, 2]
    up = g.R[:, 1]
    q = quat(g.R)
    o = ['        <CubeGrid>',
         '          <SubtypeName />',
         '          <EntityId>%d</EntityId>' % new_id(),
         '          <PersistentFlags>CastShadows InScene</PersistentFlags>',
         '          <PositionAndOrientation>',
         '            <Position x="%s" y="%s" z="%s" />' % tuple(f(v) for v in g.pos),
         '            <Forward x="%s" y="%s" z="%s" />' % tuple(f(v) for v in fwd),
         '            <Up x="%s" y="%s" z="%s" />' % tuple(f(v) for v in up),
         '            <Orientation>',
         '              <X>%s</X>' % f(q[0]), '              <Y>%s</Y>' % f(q[1]),
         '              <Z>%s</Z>' % f(q[2]), '              <W>%s</W>' % f(q[3]),
         '            </Orientation>',
         '          </PositionAndOrientation>',
         '          <LocalPositionAndOrientation xsi:nil="true" />',
         '          <GridSizeEnum>%s</GridSizeEnum>' % g.size,
         '          <CubeBlocks>']
    for b in g.blocks:
        o += block_xml(b)
    o.append('          </CubeBlocks>')
    if g.groups:
        o.append('          <BlockGroups>')
        for name, bl in g.groups.items():
            if not bl:
                continue
            o.append('            <MyObjectBuilder_BlockGroup>')
            o.append('              <Name>%s</Name>' % su.escape(name))
            o.append('              <Blocks>')
            for b in bl:
                pos = b.local_to_cell(b.d["center"])
                o.append('                <Vector3I><X>%d</X><Y>%d</Y><Z>%d</Z></Vector3I>' % pos)
            o.append('              </Blocks>')
            o.append('            </MyObjectBuilder_BlockGroup>')
        o.append('          </BlockGroups>')
    o += ['          <DisplayName>%s</DisplayName>' % su.escape(g.name),
          '          <DestructibleBlocks>true</DestructibleBlocks>',
          '          <IsRespawnGrid>false</IsRespawnGrid>',
          '          <LocalCoordSys>0</LocalCoordSys>',
          '        </CubeGrid>']
    return o


TOOLBAR_REQUIRED = {"SensorBlock", "ButtonPanel", "TimerBlock", "EventControllerBlock", "TurretControlBlock"}


def block_xml(b):
    t = '            '
    o = [t + '<MyObjectBuilder_CubeBlock xsi:type="MyObjectBuilder_%s">' % b.type]
    o.append(t + ('  <SubtypeName>%s</SubtypeName>' % b.subtype if b.subtype else '  <SubtypeName />'))
    if b.eid:
        o.append(t + '  <EntityId>%d</EntityId>' % b.eid)
    o.append(t + '  <Min x="%d" y="%d" z="%d" />' % tuple(int(v) for v in b.min))
    if (b.fwd, b.up) != ("Forward", "Up"):
        o.append(t + '  <BlockOrientation Forward="%s" Up="%s" />' % (b.fwd, b.up))
    if b.color is not None:
        o.append(t + '  <ColorMaskHSV x="%s" y="%s" z="%s" />' % tuple(f(v) for v in b.color))
    if getattr(b, "skin", None):                     # an armour skin (AssetModifiers), after the colour as the game writes it
        o.append(t + '  <SkinSubtypeId>%s</SkinSubtypeId>' % su.escape(b.skin))
    if b.eid:
        o.append(t + '  <Owner>%d</Owner>' % OWNER)
    o.append(t + '  <BuiltBy>%d</BuiltBy>' % OWNER)
    if b.eid:
        o.append(t + '  <ShareMode>Faction</ShareMode>')
    if b.parent is not None:
        o.append(t + '  <ParentEntityId>%d</ParentEntityId>' % b.parent.eid)
    if b.name:
        o.append(t + '  <CustomName>%s</CustomName>' % su.escape(b.name))
    if b.top is not None:
        o.append(t + '  <TopBlockId>%d</TopBlockId>' % b.top[1].eid)
    for k, v in b.props:
        if "np." in str(v):      # NumPy 2 reprs ("np.float64(1.5)") are not numbers to the game's deserializer
            raise ValueError("%s %s: property %s=%r is a NumPy repr" % (b.key, b.name, k, v))
        o.append(t + '  <%s>%s</%s>' % (k, su.escape(str(v)), k))
    xml = b.xml
    if b.type in TOOLBAR_REQUIRED and "<Toolbar>" not in xml:
        # their object builders' Remap dereferences Toolbar unchecked; pasting a blueprint remaps
        # every block, so a missing toolbar breaks the clipboard (NullReferenceException)
        xml = toolbar([]) + ("\n" + xml if xml else "")
    if xml:
        o += [t + '  ' + line for line in xml.strip("\n").split("\n")]
    o.append(t + '</MyObjectBuilder_CubeBlock>')
    return o


def toolbar(slots):
    """slots: list of dicts {index, action, block | (group, owner), params: [float...]}."""
    o = ['<Toolbar>', '  <ToolbarType>Character</ToolbarType>', '  <SelectedSlot xsi:nil="true" />', '  <Slots>']
    for s in slots:
        o.append('    <Slot>')
        o.append('      <Index>%d</Index>' % s["index"])
        o.append('      <Item />')
        kind = "TerminalBlock" if "block" in s else "TerminalGroup"
        o.append('      <Data xsi:type="MyObjectBuilder_ToolbarItem%s">' % kind)
        o.append('        <Action>%s</Action>' % s["action"])
        if s.get("params"):
            o.append('        <Parameters>')
            for v in s["params"]:
                o.append('          <MyObjectBuilder_ToolbarItemActionParameter>')
                o.append('            <TypeCode>Single</TypeCode>')
                o.append('            <Value>%s</Value>' % repr(float(v)))
                o.append('          </MyObjectBuilder_ToolbarItemActionParameter>')
            o.append('        </Parameters>')
        if "block" in s:
            o.append('        <BlockEntityId>%d</BlockEntityId>' % s["block"].eid)
        else:
            o.append('        <GridEntityId>0</GridEntityId>')
            o.append('        <BlockEntityId>%d</BlockEntityId>' % s["owner"].eid)
            o.append('        <GroupName>%s</GroupName>' % su.escape(s["group"]))
        o.append('      </Data>')
        o.append('    </Slot>')
    o += ['  </Slots>', '  <SlotsGamepad />', '</Toolbar>']
    return "\n".join(o)
