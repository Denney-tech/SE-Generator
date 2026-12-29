using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRage.Game.Models;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>
    /// The slices a cell thick a hull can be cut at, along the way it is to grow: builders repeat cross-sections along a hull (a
    /// corridor, a cargo deck, a run of plating), so repeating one again invents nothing. The cut is between a slice and the one ahead
    /// of it, and the slice is what's repeated.
    /// </summary>
    sealed partial class Slices
    {
        const double Spans = 0.95;              // a model that reaches this much of its cell along the way is laid in runs

        // structure, never systems: a stretch doesn't change what the design can do by itself
        static readonly HashSet<string> Structure = new HashSet<string> { "light armour", "heavy armour", "armour panels", "conveyors", "windows", "interior lights and inset decor" };
        static readonly HashSet<string> Laid = new HashSet<string> { "walls and pillars", "floors and structural", "catwalks", "railings and trim", "corridors and passages", "passages", "windows", "trusses, pipes and beams" };

        /// <summary>What a repeat of the slice has of a block in it: the block, which the design repeats itself or lays in runs; the hull's armour, its section held; nothing; or nothing as it reaches past the cut.</summary>
        public enum Share { Whole, Section, None, Crosses }

        public sealed class Slice
        {
            public int Station;
            /// <summary>Cells of rooms' air in it, and of the dead space a repeat of it has.</summary>
            public int Room, Bay;
            public int LeftOut, Sections;
            /// <summary>Of its blocks in sight that are repeated, the share the hull doesn't go on with as the cut leaves them: a crest, a corner, one odd panel. Repeated, each is a box or a rib.</summary>
            public double Odd;
            /// <summary>It parts the bridge itself, which would grow instead of moving on.</summary>
            public bool InBridge;
            /// <summary>The blocks that reach past the cut.</summary>
            public List<Block> Crossing;
            /// <summary>What a repeat of it would break.</summary>
            public readonly List<string> Issues = new List<string>();
            public int Joins, Lines;
        }

        /// <summary>The air at a cell: the compartment's number of rooms people walk, the open outside, or one of the hull's dead spaces from Dead down.</summary>
        public const int Open = -1, Dead = -2;
        public static bool IsDead(int air) => air <= Dead;

        public readonly Design Design;
        public readonly Grid Grid;
        /// <summary>The way the hull grows, and its axis (0 X, 1 Y, 2 Z).</summary>
        public readonly Direction Way;
        public readonly int Axis, Sign;
        /// <summary>The part of the hull that's cut, where not all of it is.</summary>
        public readonly Stations? Within;
        public bool Contains(Vector3I c) => Within?.Contains(c) != false;
        /// <summary>{cell: its air}, of rooms and dead space.</summary>
        readonly Dictionary<Vector3I, int> m_air = new Dictionary<Vector3I, int>(Vector3I.Comparer);
        readonly Dictionary<int, List<Block>> m_at = new Dictionary<int, List<Block>>();
        readonly Dictionary<(BlockDef, int), bool> m_spans = new Dictionary<(BlockDef, int), bool>();

        public Slices(Design design, Direction way, Stations? within = null)
        {
            Within = within;
            Design = design;
            Grid = design.Model.Main;
            Way = way;
            var v = Base6Directions.GetIntVector(way);
            Axis = Enumerable.Range(0, 3).First(i => v[i] != 0);
            Sign = v[Axis];
            foreach (var b in Grid.Blocks.Where(b => within == null || b.Min[within.Value.Axis] <= within.Value.To && b.Max[within.Value.Axis] >= within.Value.From))
                for (int t = b.Min[Axis]; t <= b.Max[Axis]; t++)
                {
                    if (!m_at.TryGetValue(t, out var blocks))
                        m_at[t] = blocks = new List<Block>();
                    blocks.Add(b);
                }
            var air = design.Air;
            var walked = new HashSet<int>(air.Rooms.Count == 0 ? new int[0] : design.Walk.Reached.Where(air.RoomOf.ContainsKey).Select(c => air.Rooms[air.RoomOf[c]].Compartment));
            int dead = Dead;
            foreach (var c in air.Rooms.GroupBy(r => r.Compartment))
            {
                bool isRoom = walked.Count == 0 || walked.Contains(c.Key);
                foreach (var cell in c.SelectMany(r => r.Cells))
                    m_air[cell] = isRoom ? c.Key : c.First().Sealed ? dead : Open;
                if (!isRoom)
                    dead--;
            }
            foreach (var pocket in Cells.Parts(air.Envelope.Volume.Where(c => !m_air.ContainsKey(c) && !air.Space.Contains(c) && !IsSolid(Grid.Cells.TryGetValue(c, out var b) ? b : null)).Set(), air.Passes))
            {
                foreach (var cell in pocket)
                    m_air[cell] = dead;
                dead--;
            }
        }

        public IReadOnlyList<Block> At(int station) => m_at.TryGetValue(station, out var blocks) ? blocks : (IReadOnlyList<Block>)new Block[0];

        /// <summary>A station as a share of the length, from the end it grows toward (0) to the other.</summary>
        public double ShareOf(int station) => (Sign > 0 ? Grid.Max[Axis] - station : station - Grid.Min[Axis]) / (double)Math.Max(Grid.Max[Axis] - Grid.Min[Axis], 1);

        internal static bool IsSolid(Block b) => b != null && (b.Def == null ? b.IsDoor : b.Airtight == true);

        /// <summary>The air at a cell; null where a block fills it.</summary>
        public int? AirAt(Vector3I c)
        {
            if (m_air.TryGetValue(c, out int air))
                return air;
            return Grid.Cells.TryGetValue(c, out var b) && IsSolid(b) ? (int?)null : Open;
        }

        Dictionary<int, int> m_size;
        /// <summary>Dead space too small for a room, which nothing is lost with where air gets into it.</summary>
        public bool IsNook(int air) => IsDead(air) && (m_size ?? (m_size = m_air.Values.GroupBy(a => a).ToDictionary(g => g.Key, g => g.Count()))).TryGetValue(air, out int cells) && cells < Air.RoomLeast;

        public Share Of(Block b, int station)
        {
            int ahead = station + Sign;
            if (b.Min[Axis] <= Math.Min(station, ahead) && b.Max[Axis] >= Math.Max(station, ahead))
                return Share.Crosses;
            if (!Contains(b.Min) || !Contains(b.Max))
                return Share.None;
            if (b.Def != null && b.Min[Axis] == b.Max[Axis] && (Structure.Contains(b.Family) && HasTwin(b) || Laid.Contains(b.Family) && (HasTwin(b) || IsLaid(b))))
                return Share.Whole;
            return ArmourShapes.IsHull(b) ? Share.Section : IsFloor(b) ? Share.Whole : Share.None;
        }

        /// <summary>A solid piece of a deck that people walk on, a slice thick, whatever stands ahead of it and behind: left out, it would leave a pit in their way.</summary>
        bool IsFloor(Block b)
        {
            var up = Design.Frame.Up;
            return Frame.Square(up, Way) && b.Def != null && b.Min[Axis] == b.Max[Axis] && IsSolid(b) && (Structure.Contains(b.Family) || Laid.Contains(b.Family))
                && b.Cells().Any(c => IsWalked(c.Next(up)) && !Design.Walk.Reached.Contains(c));
        }

        /// <summary>The same block, turned the same, stands beside it along the way.</summary>
        bool HasTwin(Block b) => new[] { Way, Base6Directions.GetFlippedDirection(Way) }.Any(d => Grid.Cells.TryGetValue(b.Min.Next(d), out var o) && IsSame(b, o) && o.Min == b.Min.Next(d));
        public static bool IsSame(Block a, Block b) => a.Key == b.Key && a.Orientation.Equals(b.Orientation) && a.Extent == b.Extent;

        /// <summary>The hull goes on, that way, with the section a block has at its face there.</summary>
        bool GoesOn(Block b, Direction d)
        {
            if (!Grid.Cells.TryGetValue(b.Min.Next(d), out var next))
                return false;
            if (!ArmourShapes.IsHull(next))
                return IsSolid(next) && Shell.Shape(b.Subtype) == "cube";
            return !ArmourShapes.Tapers(next, Way) && ArmourShapes.PieceOf(next).Faces[(int)Base6Directions.GetFlippedDirection(d)] == ArmourShapes.PieceOf(b).Faces[(int)d];
        }

        /// <summary>A repeated block is in sight, from outside or from a room.</summary>
        bool IsSeen(Block b, Share share) => (share == Share.Whole || share == Share.Section) && b.Cells().Any(c => Beside(c).Any(n => AirAt(n) is int air && !IsDead(air)));

        /// <summary>A block's repeats would be of a kind with nothing beside them.</summary>
        bool IsOdd(Block b)
        {
            if (!ArmourShapes.IsHull(b))
                return !HasTwin(b) && !IsFloor(b);
            if (ArmourShapes.PieceOf(b).Faces[(int)Way] == 0)
                return false;
            return !GoesOn(b, Way) && (ArmourShapes.Tapers(b, Way) || !GoesOn(b, Base6Directions.GetFlippedDirection(Way)));
        }

        HashSet<int> m_bridge;
        /// <summary>The stations that a bridge has room in.</summary>
        HashSet<int> Bridge => m_bridge ?? (m_bridge = new HashSet<int>(Design.Air.Rooms.Count == 0 ? new int[0] : Design.Uses.Rooms.ZoneOf.Where(z => z.Value == "bridge").Select(z => z.Key[Axis])));

        bool IsLaid(Block b)
        {
            int own = Base6Directions.GetIntVector(b.ToOwn(Way)) is var v && v.X != 0 ? 0 : v.Y != 0 ? 1 : 2;
            if (!m_spans.TryGetValue((b.Def, own), out bool spans))
                m_spans[(b.Def, own)] = spans = !string.IsNullOrEmpty(b.Def.Game.Model) && MyModels.GetModelOnlyData(b.Def.Game.Model) is MyModel m && m.BoundingBoxSize.GetDim(own) >= Spans * b.Def.Game.Size[own] * Grid.CellSize;
            return spans;
        }

        /// <summary>A flat panel that covers all of its cell's side along the way: too thin for a section, it goes on as it is.</summary>
        public bool IsSheet(Block b)
        {
            const double Thin = 0.3;                // of a cell
            if (b.Def == null || b.Extent != Vector3I.One || !b.Subtype.Contains("Panel") || !ArmourShapes.IsHull(b) && b.Family != "armour panels" || !IsLaid(b) || !(MyModels.GetModelOnlyData(b.Def.Game.Model) is MyModel m))
                return false;
            var size = m.BoundingBoxSize / Grid.CellSize;
            return Math.Min(size.X, Math.Min(size.Y, size.Z)) < Thin && new[] { size.X, size.Y, size.Z }.Count(s => s >= Spans) == 2;
        }

        /// <summary>The slices with something to gain from being repeated, the best first.</summary>
        /// <param name="bay">Dead space is to be gained, not rooms' air.</param>
        /// <param name="moulded">What's mended doesn't count against a cut.</param>
        /// <param name="any">Those with nothing to gain, too: it's for the hull's outside.</param>
        public List<Slice> Ranked(bool bay, bool moulded, bool any = false)
        {
            double middle = (Grid.Min[Axis] + Grid.Max[Axis]) / 2.0;
            double Score(Slice s)
            {
                int gain = bay ? s.Bay : s.Room;
                return moulded ? gain * (1 - s.Odd) - 10 * Math.Abs(ShareOf(s.Station) - 0.5) - 0.25 * s.LeftOut - 3 * s.Crossing.Count
                    : (s.Issues.Count == 0 ? 1000 : 0) + gain - 2 * s.LeftOut - 0.25 * s.Sections - 3 * (s.Crossing.Count + s.Lines) - 5 * s.Joins - 0.5 * Math.Abs(s.Station - middle);
            }
            var rooms = m_air.Where(c => c.Value >= 0 && Contains(c.Key)).Select(c => c.Key).GroupBy(c => c[Axis]).ToDictionary(g => g.Key, g => g.Count());
            var dead = Design.Air.Envelope.Enclosed.Where(c => Contains(c) && m_air.TryGetValue(c, out int air) && IsDead(air)).GroupBy(c => c[Axis]).ToDictionary(g => g.Key, g => g.Count());
            return Enumerable.Range(Grid.Min[Axis] + 1, Math.Max(Grid.Max[Axis] - Grid.Min[Axis] - 1, 0)).Select(t => Look(t, rooms.TryGetValue(t, out int r) ? r : 0, dead.TryGetValue(t, out int d) ? d : 0))
                .Where(s => any ? At(s.Station).Count > 0 : (bay ? s.Bay : s.Room) > 0).OrderBy(s => Within == null && s.InBridge ? 1 : 0).ThenByDescending(Score).ToList();
        }

        /// <summary>The cut between a slice and the one ahead of it, whatever it would gain.</summary>
        public Slice CutAt(int station) => Look(station, 0, 0);

        Slice Look(int station, int room, int dead)
        {
            string Named(IEnumerable<Block> blocks) => string.Join(", ", blocks.Select(b => b.Subtype == "" ? b.Type : b.Subtype).Distinct().OrderBy(n => n, StringComparer.Ordinal).Take(6));
            var by = At(station).ToLookup(b => Of(b, station));
            var s = new Slice { Station = station, Room = room, Bay = dead, LeftOut = by[Share.None].Count(), Sections = by[Share.Section].Count(), Crossing = by[Share.Crosses].ToList() };
            if (Within == null)
            {
                var seen = by.SelectMany(g => g.Where(b => IsSeen(b, g.Key))).ToList();
                s.Odd = seen.Count == 0 ? 0 : (double)seen.Count(IsOdd) / seen.Count;
                s.InBridge = Bridge.Contains(station) && Bridge.Contains(station + Sign);
            }
            if (s.Crossing.Count > 0)
                s.Issues.Add("crossed by " + Named(s.Crossing));
            var lines = by[Share.None].Where(b => b.Ports.Any()).ToList();
            s.Lines = lines.Count;
            if (lines.Count > 0)
                s.Issues.Add("conveyors that don't repeat (" + Named(lines) + ")");
            // a hole in the repeats may open onto one kind of air at most
            foreach (var run in Runs(by[Share.None].SelectMany(b => b.Cells()).Where(c => c[Axis] == station && Contains(c)).Set()))
            {
                var onto = Onto(run);
                if (onto.All(a => a == Dead))
                    s.Bay += run.Count(c => !Grid.Cells[c].Ports.Any());
                if (onto.Count < 2)
                    continue;
                s.Joins++;
                s.Issues.Add("left out of the repeats, " + Named(run.Select(c => Grid.Cells[c])) + " would no longer part two kinds of air");
            }
            return s;
        }

        /// <summary>The parts of some cells of a slice that hang together in it.</summary>
        public List<HashSet<Vector3I>> Runs(HashSet<Vector3I> cells) => Cells.Parts(cells, (c, d) => Frame.Square(d, Way));

        /// <summary>The kinds of air a run of cells left empty would open onto: beside it in the slice, ahead of the last repeat and behind the first.</summary>
        HashSet<int> Onto(HashSet<Vector3I> run)
        {
            return new HashSet<int>(run.SelectMany(c => Beside(c).Where(n => !run.Contains(n)).Append(c).Append(c.Next(Way))).Select(AirAt).Where(a => a != null).Select(a => Math.Max(a.Value, Dead)));
        }

        /// <summary>All round a cell there's one kind of air that's breathed or open, or something solid.</summary>
        public bool IsInOneAir(Vector3I c) => Onto(new HashSet<Vector3I>(new[] { c }, Vector3I.Comparer)) is var onto && onto.Count == 1 && !onto.Contains(Dead);

        public IEnumerable<Vector3I> Beside(Vector3I c) => Cells.Around.Where(d => Frame.Square(d, Way)).Select(d => c.Next(d));
    }
}
