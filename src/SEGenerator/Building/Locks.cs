using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Common.ObjectBuilders;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRage.Game;
using VRage.ObjectBuilder;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>What works the airlocks that are built onto the hull.</summary>
    public sealed class LockRequest
    {
        public enum Way { None, Cycle, Interlock }

        /// <summary>Nothing; a sensor and the vent; or those and an event controller a door, so that one opens only while the other is shut.</summary>
        public Way Works { get; private set; } = Way.Interlock;
        /// <summary>The vent has a tank of its own, and draws on nothing else: the airlock's air goes to and fro between the two.</summary>
        public bool OwnTank { get; set; }

        /// <param name="said">none, cycle or interlock.</param>
        public void Set(string said)
        {
            if (!new[] { "none", "cycle", "interlock" }.Contains(said))
                throw new UserError("--airlock-automation takes none, cycle or interlock, not \"" + said + "\"");
            Works = (Way)Enum.Parse(typeof(Way), said, true);
        }

        /// <summary>The cells an airlock needs beside the way through it: for the vent, its tank and the controllers.</summary>
        internal int Beside => 1 + (OwnTank ? TankCells : 0) + (Works == Way.Interlock ? 2 : 0);
        internal const int TankCells = 2, Row = 1 + TankCells;
    }

    /// <summary>An airlock that was built onto the hull.</summary>
    internal sealed class Lock
    {
        public Vector3I Inner, Outer;
        public bool IsCut;
        /// <summary>It leads out of a room that holds air.</summary>
        public bool IsUseful;
        public HashSet<Vector3I> Cells;
        /// <summary>What it came out as.</summary>
        public LockRequest.Way Works;
        /// <summary>The vent and the tank that's its alone, if it has one.</summary>
        public Block Vent, Tank;
    }

    /// <summary>
    /// The airlocks' automation, without a script or a timer: the game's own triggers, each with its toolbar.
    ///   a sensor over the way through     somebody comes in: both doors close, the vent turns over; the last goes: both close
    ///   the vent                          the room is full: the inner door opens; it's empty: the outer one does
    ///   a controller each door            it opens: the other is switched off, and the vent set for this one's side; it closes: the other is switched on
    /// The controllers keep the vent's setting that of the door used last, which is what makes the sensor turn it over the right way. A door that's on opens
    /// by hand, too: with no oxygen to fill the room with, or no room for its air, the vent's actions never come.
    /// </summary>
    public sealed partial class Targets
    {
        const string SensorUsual = "SensorBlock/LargeBlockSensor", ControllerUsual = "EventControllerBlock/EventControllerLarge", TankUsual = "OxygenTank/", TankVent = "AirVent/AirVentFull";
        const double FieldMargin = 0.5, FieldLeast = 0.1;           // metres: the sensor's field ends this far inside the walls, so that a doorway isn't in it; the game's least

        /// <summary>The airlocks built onto the hull.</summary>
        internal IReadOnlyList<Lock> Locks => m_stretched?.Locks ?? new List<Lock>();

        /// <summary>Gives the airlocks built onto the hull their vents and what works their doors.</summary>
        void WorkLocks()
        {
            foreach (var l in Locks)
            {
                string where = "the airlock at " + l.Inner;
                Block inner = m_site.Cells[l.Inner], outer = m_site.Cells[l.Outer];
                var way = l.Cells.Where(c => IsBetween(c, l.Inner, l.Outer)).Set();
                if (!l.IsUseful)
                    Warnings.Add(where + " leads out of a room that holds no air, as none beside the hull does where one would go");
                if (m_request.Vents.Airlocks == false)
                    continue;
                if (m_request.Locks.OwnTank && !AddTank(l, way))
                    Warnings.Add(where + ": no place beside the way through takes a vent and a tank of its own, port to port: it draws on the design's oxygen; an airlock with more floor may have one");
                string why = null;
                if (l.Vent == null)
                    l.Vent = m_site.Blocks.FirstOrDefault(b => b.VentsAt != null && RoomUses.Serves(m_site.Cells, b, l.Cells)) ?? AddVent(l.Cells, Oxygen(), out why, way);
                if (l.Vent == null)
                {
                    Warnings.Add(where + " has no vent, and its doors work by hand: " + why);
                    continue;
                }
                var asked = m_request.Locks.Works;
                if (asked == LockRequest.Way.None)
                    continue;
                Block sensor = null;
                var controllers = new Block[0];
                foreach (var works in new[] { LockRequest.Way.Interlock, LockRequest.Way.Cycle }.Where(w => w <= asked))
                {
                    int mark = m_site.Mark;
                    controllers = works == LockRequest.Way.Interlock ? PutControllers(l, way) : new Block[0];
                    sensor = controllers == null ? null : PutSensor(l, way);
                    if (sensor != null)
                    {
                        l.Works = works;
                        break;
                    }
                    m_site.Back(mark);
                }
                if (sensor == null)
                {
                    Warnings.Add(where + " isn't automated, and its doors work by hand: no place in it for a sensor leaves people their way");
                    continue;
                }
                if (l.Works < asked)
                    Warnings.Add(where + " cycles without the interlock, so nothing stops both doors being opened by hand: there's no place for two event controllers beside the way through (one with " + (m_request.Locks.Beside + way.Count) + " cells of floor or more has it"
                        + (l.IsCut ? ", or one built onto the hull)" : ")"));
                Wire(l, inner, outer, sensor, controllers);
                Notes.Add(where + (l.Works == LockRequest.Way.Interlock ? " cycles, and one door opens only while the other is shut" : " cycles") + ": a sensor at " + sensor.Min
                    + (controllers.Length > 0 ? ", event controllers at " + string.Join(" and ", controllers.Select(b => b.Min)) : "") + ", a vent at " + l.Vent.Min + (l.Tank == null ? "" : " with a tank of its own at " + l.Tank.Min));
            }
        }

        /// <summary>A cell is in line between two others.</summary>
        static bool IsBetween(Vector3I c, Vector3I a, Vector3I b) => (c - a).RectangularLength() + (b - c).RectangularLength() == (b - a).RectangularLength();

        static IEnumerable<MyBlockOrientation> AllPoses => Base6Directions.EnumDirections.SelectMany(f => Base6Directions.EnumDirections.Where(u => Frame.Square(f, u)).Select(u => new MyBlockOrientation(f, u)));

        /// <summary>The design's own block of a type that takes one cell, or the game's usual one, in the look asked for.</summary>
        BlockDef KindOf(string usual)
        {
            string type = usual.Split('/')[0];
            var own = m_site.Blocks.Where(b => b.Type == type && b.Def != null && b.Extent == Vector3I.One).GroupBy(b => b.Def).OrderByDescending(g => g.Count()).FirstOrDefault()?.Key ?? BlockDef.Find(usual);
            return own == null ? null : m_request.Looks.Choose(own, m_main);
        }

        /// <summary>The air of an airlock is one, and the vent's grate is on it.</summary>
        bool IsWhole(Lock l) => Cells.Parts(l.Cells.Where(m_site.IsFree).Set()).Count <= 1 && (l.Vent == null || RoomUses.Serves(m_site.Cells, l.Vent, l.Cells) && m_site.IsFree(l.Vent.Min.Next(l.Vent.ToGrid(Direction.Forward))));

        /// <summary>Puts a block in the first of some cells, the way round that ranks first, where it hangs on something, and people keep their way and get at it.</summary>
        Block Put(Lock l, BlockDef def, IEnumerable<Vector3I> cells, Func<MyBlockOrientation, int> rank)
        {
            foreach (var c in cells.Where(m_site.IsFree))
                foreach (var pose in AllPoses.OrderBy(rank))
                {
                    var b = m_site.Like(l.Vent ?? m_site.Cells[l.Inner], def, c, pose, plain: true);
                    if (!m_site.Holds(b))
                        continue;
                    int mark = m_site.Mark;
                    m_site.Add(b);
                    if (IsWhole(l) && m_seal.Holds(b.Cells()) && Passage?.Keeps(new[] { b }, filled: true) != false && Passage?.IsUsable(b) != false)
                        return b;
                    m_site.Back(mark);
                }
            return null;
        }

        /// <summary>Two event controllers beside the way through, as far off it as they go; or null.</summary>
        Block[] PutControllers(Lock l, HashSet<Vector3I> way)
        {
            var def = KindOf(ControllerUsual);
            if (def == null)
                return null;
            var off = l.Cells.Where(c => !way.Contains(c) && m_site.IsFree(c)).OrderByDescending(c => way.Min(w => (w - c).RectangularLength())).ThenBy(c => c.X).ThenBy(c => c.Y).ThenBy(c => c.Z).ToList();
            foreach (var c in off)
            {
                int mark = m_site.Mark;
                if (Put(l, def, new[] { c }, p => 0) is Block one && Put(l, def, off.Where(o => o != c), p => 0) is Block other)
                    return new[] { one, other };
                m_site.Back(mark);
            }
            return null;
        }

        /// <summary>A sensor on the ceiling over the way through, or else wherever in the airlock it goes; or null.</summary>
        Block PutSensor(Lock l, HashSet<Vector3I> way)
        {
            var def = KindOf(SensorUsual);
            Direction up = m_design.Frame.Up;
            var middle = new Vector3D(l.Inner + l.Outer) / 2;
            // (what holds it is at its back)
            return def == null ? null : Put(l, def, l.Cells.OrderBy(c => way.Contains(c) ? 0 : 1).ThenBy(c => (new Vector3D(c) - middle).LengthSquared()).ThenBy(c => c.X).ThenBy(c => c.Y).ThenBy(c => c.Z),
                p => p.Up == Base6Directions.GetFlippedDirection(up) ? 0 : p.Forward == Base6Directions.GetFlippedDirection(up) ? 1 : p.Up == up || p.Forward == up ? 3 : 2);
        }

        /// <summary>
        /// Puts a vent and an oxygen tank in an airlock, a port of one on a port of the other and none of either's on anything else's: a conveyor network
        /// of their own. Whether they have a place beside the way through, their backs to the walls.
        /// </summary>
        bool AddTank(Lock l, HashSet<Vector3I> way)
        {
            var tank = BlockDef.Find(TankUsual);
            tank = tank == null ? null : m_request.Looks.Choose(tank, m_main);
            var vents = VentKinds(false).Concat(VentKinds(true)).Concat(new[] { BlockDef.Find(TankVent) }).Where(d => d != null && m_request.Looks.Allows(d.Game)).Distinct().ToList();
            if (tank == null)
                return false;
            var like = m_site.Cells[l.Inner];
            var off = l.Cells.Where(c => !way.Contains(c) && m_site.IsFree(c)).Set();
            int Walls(IEnumerable<Vector3I> cells) => cells.Sum(c => c.Neighbours().Count(n => !l.Cells.Contains(n)));
            var pairs = new List<(int, Block, Block)>();
            foreach (var c in off.Sorted())
                foreach (var def in vents)
                    foreach (var pose in AllPoses)
                    {
                        var vent = m_site.Sketch(like, def, c, pose);
                        var ahead = c.Next(vent.ToGrid(Direction.Forward));
                        if (!l.Cells.Contains(ahead) || !m_site.IsFree(ahead))
                            continue;
                        foreach (var p in vent.Ports)
                        {
                            var at = p.Cell.Next(p.Direction);
                            if (!off.Contains(at) || at == ahead)
                                continue;
                            foreach (var turned in AllPoses)
                            {
                                var reach = Growth.Reach(tank, turned);
                                foreach (var min in Box(at - reach, at))
                                {
                                    if (min + reach is Vector3I max && !Box(min, max).All(x => off.Contains(x) && x != c && x != ahead))
                                        continue;
                                    var its = m_site.Sketch(like, tank, min, turned);
                                    if (its.Ports.Any(q => q.Cell == at && q.Direction == Base6Directions.GetFlippedDirection(p.Direction)))
                                        pairs.Add((-Walls(its.Cells().Append(c)), vent, its));
                                }
                            }
                        }
                    }
            // (one for each two places: how they are turned in them tells little)
            foreach (var (_, vent, its) in pairs.OrderBy(p => p.Item1).GroupBy(p => (p.Item2.Min, p.Item3.Min, p.Item3.Max, p.Item2.ToGrid(Direction.Forward))).SelectMany(g => g.Take(4)))
            {
                int mark = m_site.Mark;
                Block a = m_site.Like(like, vent.Def, vent.Min, vent.Orientation, plain: true), b = m_site.Like(like, its.Def, its.Min, its.Orientation, plain: true);
                m_site.Add(a);
                m_site.Add(b);
                l.Vent = a;
                bool isRoomy = m_request.Locks.Works != LockRequest.Way.Interlock || l.Cells.Count(c => !way.Contains(c) && m_site.IsFree(c)) >= 2;
                if (isRoomy && m_site.Hang(new[] { a, b }) && IsWhole(l) && IsApart(a, b) && m_seal.Holds(a.Cells().Concat(b.Cells())) && Passage?.Keeps(new[] { a, b }, filled: true) != false)
                {
                    l.Tank = b;
                    return true;
                }
                l.Vent = null;
                m_site.Back(mark);
            }
            return false;
        }

        /// <summary>Two blocks are on a conveyor network that has nothing else.</summary>
        bool IsApart(Block a, Block b)
        {
            var nets = new Networks(m_site.Blocks);
            return nets.Of[a] == nets.Of[b] && nets.Of.Count(o => o.Value == nets.Of[a]) == 2;
        }

        /// <summary>Sets what works an airlock's doors, names it, and keeps it from then on.</summary>
        void Wire(Lock l, Block inner, Block outer, Block sensor, Block[] controllers)
        {
            var names = new HashSet<string>(m_site.Blocks.Select(b => (b.Data as MyObjectBuilder_TerminalBlock)?.CustomName).Where(n => n != null));
            // (in the order both kinds of trigger take them: every other one is for when it ends)
            MyObjectBuilder_Toolbar Bar(params (int index, string action, Block on)[] slots) => new MyObjectBuilder_Toolbar
            {
                ToolbarType = MyToolbarType.ButtonPanel,
                Slots = slots.OrderBy(s => s.index).Select(s => new MyObjectBuilder_Toolbar.Slot { Index = s.index, Item = "", Data = new MyObjectBuilder_ToolbarItemTerminalBlock { _Action = s.action, BlockEntityId = s.on.Data.EntityId } }).ToList(),
            };
            void Name(Block b, string name)
            {
                string one = name;
                for (int i = 2; !names.Add(one); i++)
                    one = name + " " + i;
                var data = (MyObjectBuilder_TerminalBlock)b.Data;
                data.CustomName = one;
                data.ShowOnHUD = false;
            }
            var (min, max) = FieldOf(l, sensor);
            var sees = (MyObjectBuilder_SensorBlock)sensor.Data;
            Name(sensor, "Airlock Sensor");
            (sees.FieldMin, sees.FieldMax) = (min, max);
            (sees.PlaySound, sees.DetectPlayers, sees.DetectOwner, sees.DetectFriendly, sees.DetectNeutral, sees.DetectEnemy) = (false, true, true, true, true, false);
            sees.DetectFloatingObjects = sees.DetectSmallShips = sees.DetectLargeShips = sees.DetectStations = sees.DetectSubgrids = sees.DetectAsteroids = sees.IsActive = false;
            sees.Toolbar = Bar((0, "Open_Off", inner), (2, "Open_Off", outer), (4, "Depressurize", l.Vent), (1, "Open_Off", inner), (3, "Open_Off", outer));

            var vent = (MyObjectBuilder_AirVent)l.Vent.Data;
            Name(l.Vent, "Airlock Vent");
            vent.IsDepressurizing = false;
            vent.OnFullAction = vent.OnEmptyAction = null;
            vent.Toolbar = Bar((0, "Open_On", inner), (1, "Open_On", outer));

            for (int i = 0; i < controllers.Length; i++)
            {
                var (its, other) = i == 0 ? (inner, outer) : (outer, inner);
                var data = (MyObjectBuilder_EventControllerBlock)controllers[i].Data;
                Name(controllers[i], i == 0 ? "Airlock Inner Interlock" : "Airlock Outer Interlock");
                data.SelectedEvent = AirlockWorks.IdOf("EventDoorOpened");
                data.SelectedBlocks = new MySerializableList<long> { its.Data.EntityId };
                (data.Threshold, data.ANDGate, data.ConditionInvert) = (0, false, false);
                data.Toolbar = Bar((0, "OnOff_Off", other), (2, i == 0 ? "Depressurize_Off" : "Depressurize_On", l.Vent), (1, "OnOff_On", other));
            }
            m_named.UnionWith(controllers.Concat(new[] { inner, outer, sensor, l.Vent }).Select(b => b.Data.EntityId));
        }

        /// <summary>A sensor's field, in its own axes from its middle: the biggest box of the airlock's cells round the way through, to a little inside its walls.</summary>
        (Vector3 min, Vector3 max) FieldOf(Lock l, Block sensor)
        {
            var way = l.Cells.Where(c => IsBetween(c, l.Inner, l.Outer)).ToList();
            Vector3I low = way.Aggregate(Vector3I.Min), high = way.Aggregate(Vector3I.Max);
            for (bool grows = true; grows;)
            {
                grows = false;
                foreach (var d in Cells.Around)
                {
                    Vector3I to = Base6Directions.GetIntVector(d), least = low + Vector3I.Min(to, Vector3I.Zero), most = high + Vector3I.Max(to, Vector3I.Zero);
                    if (!Box(least, most).All(l.Cells.Contains))
                        continue;
                    (low, high, grows) = (least, most, true);
                }
            }
            sensor.Orientation.GetMatrix(out Matrix pose);
            float cell = m_site.Grid.CellSize;
            var back = Matrix.Transpose(pose);
            Vector3 middle = sensor.Centre;
            Vector3 a = Vector3.TransformNormal(((Vector3)low - 0.5f - middle) * cell + (float)FieldMargin, back), b = Vector3.TransformNormal(((Vector3)high + 0.5f - middle) * cell - (float)FieldMargin, back);
            return (Vector3.Min(Vector3.Min(a, b), new Vector3(-(float)FieldLeast)), Vector3.Max(Vector3.Max(a, b), new Vector3((float)FieldLeast)));
        }
    }
}
