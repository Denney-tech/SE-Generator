using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>A grid's conveyor networks as they stand: blocks a port of which faces a port of another.</summary>
    public sealed class Networks
    {
        /// <summary>Each block's network: two blocks of one have the same.</summary>
        public readonly Dictionary<Block, Block> Of = new Dictionary<Block, Block>();
        /// <summary>The block with a port at a cell's side.</summary>
        public readonly Dictionary<(Vector3I cell, Direction way), Block> At = new Dictionary<(Vector3I, Direction), Block>();

        public Networks(IEnumerable<Block> blocks)
        {
            foreach (var b in blocks.Where(b => b.Def?.Ports.Count > 0))
            {
                Of[b] = b;
                foreach (var p in b.Ports)
                    At[(p.Cell, p.Direction)] = b;
            }
            Block Root(Block b)
            {
                while (Of[b] != b)
                    b = Of[b] = Of[Of[b]];
                return b;
            }
            foreach (var p in At)
                if (At.TryGetValue((p.Key.cell.Next(p.Key.way), Base6Directions.GetFlippedDirection(p.Key.way)), out var other))
                    Of[Root(p.Value)] = Root(other);
            foreach (var b in Of.Keys.ToList())
                Of[b] = Root(b);
        }
    }

    /// <summary>
    /// Joins blocks to the conveyors: the cheapest way from a block's ports to a port of the network it needs, through dead space, or
    /// the hull's plating where ducts may take its place, or over the outside where that's allowed. Never through a room, another block,
    /// a flame or another grid's cells, and never longer than a share of the grid: rather no way than a volume full of conveyors.
    /// </summary>
    public sealed partial class Router
    {
        /// <summary>Where a piece runs: in dead space, in place of the hull's plating, or in the open outside.</summary>
        public enum Run { Inside, Hull, Outside }
        /// <summary>Whether conveyors may run over the hull: never, where there's no way inside, or as good as any.</summary>
        public enum Over { Never, Avoid, Allow }

        const double InsideCost = 1, HullCost = 1.5, ShapedCost = 3, OutsideCost = 20, OutsideAllowed = 1.5, Turn = 0.5;    // (a slope a duct replaces shows, a cube doesn't)
        const double LongestShare = 0.6;                // of the grid's longest side
        const int LongestLeast = 6, Margin = 3;         // cells: a way's longest at least, and how far off the hull it may stand
        const int Tries = 4;

        static readonly HashSet<string> Walls = new HashSet<string> { "walls and pillars", "corridors and passages", "passages" };

        readonly Site m_site;
        readonly RoomSpace m_rooms;
        readonly Seal m_seal;
        readonly HashSet<Vector3I> m_hull;
        readonly HashSet<Block> m_laid = new HashSet<Block>();
        readonly HashSet<Vector3I> m_behind = new HashSet<Vector3I>(Vector3I.Comparer);     // the cells before the ports of the block being joined
        readonly HashSet<Vector3I> m_leaks = new HashSet<Vector3I>(Vector3I.Comparer);      // plating on the ways that failed for the block being joined
        HashSet<Vector3I> m_worked;                     // what's worked in ahead of the design's tools
        readonly HashSet<Vector3I> m_feeds = new HashSet<Vector3I>(Vector3I.Comparer);
        readonly Dictionary<Run, (BlockDef straight, BlockDef bend)> m_style = new Dictionary<Run, (BlockDef, BlockDef)>();
        readonly BlockDef m_junction;
        internal BlockDef Junction => m_junction;
        readonly Func<BlockDef, BlockDef> m_prefer;
        readonly Block m_paint;

        /// <summary>Ducts may take the place of the hull's plating.</summary>
        public bool MaySwap = true;
        public Over Outside = Over.Avoid;
        /// <summary>Whether pieces laid leave people their way.</summary>
        internal Func<IReadOnlyList<Block>, bool> Accept = pieces => true;
        /// <summary>Plating ducts may take whatever MaySwap says: a stretch's floor filler.</summary>
        public readonly HashSet<Vector3I> Filler = new HashSet<Vector3I>(Vector3I.Comparer);

        /// <param name="prefer">The build's own choice for a piece, or the piece.</param>
        public Router(Site site, RoomSpace rooms, Seal seal, Design design, Func<BlockDef, BlockDef> prefer = null)
        {
            m_site = site;
            m_rooms = rooms;
            m_seal = seal;
            m_hull = design.Air.Envelope.Volume;
            SeeWorked();
            prefer = m_prefer = prefer ?? (d => d);
            bool large = site.Grid.Large;
            m_junction = prefer(BlockDef.Find(large ? "Conveyor/LargeBlockConveyor" : "Conveyor/SmallBlockConveyor"));
            var pieces = site.Blocks.Where(IsPiece).ToList();
            foreach (Run run in Enum.GetValues(typeof(Run)))
            {
                var used = pieces.Where(b => RunOf(b.Min) == run).GroupBy(b => b.Def).OrderByDescending(g => g.Count()).Select(g => g.Key).ToList();
                BlockDef straight = used.FirstOrDefault(IsStraight), bend = used.FirstOrDefault(d => d.Ports.Count == 2 && !IsStraight(d));
                // a junction the design uses more than either stands for both; the hull has armoured pieces where the design shows none
                if (used.Count > 0 && used[0].Ports.Count > 2)
                    straight = bend = used[0];
                if (run == Run.Hull)
                {
                    straight = straight ?? BlockDef.Find(large ? "ConveyorConnector/ConveyorTubeDuct" : "ConveyorConnector/ConveyorTubeDuctSmall");
                    bend = bend ?? BlockDef.Find(large ? "ConveyorConnector/ConveyorTubeDuctCurved" : "ConveyorConnector/ConveyorTubeDuctSmallCurved");
                }
                m_style[run] = (prefer(straight ?? m_junction), prefer(bend ?? m_junction));
            }
            m_paint = (pieces.Count > 0 ? pieces : site.Blocks).GroupBy(b => (b.Data.ColorMaskHSV.ToString(), b.Data.SkinSubtypeId)).OrderByDescending(g => g.Count()).First().First();
        }

        static bool IsStraight(BlockDef d) => d.Ports.Count == 2 && d.Ports[0].Direction == Base6Directions.GetFlippedDirection(d.Ports[1].Direction);
        /// <summary>A conveyor block of one cell.</summary>
        public static bool IsPiece(Block b) => (b.Type == "Conveyor" || b.Type == "ConveyorConnector") && b.Extent == Vector3I.One && b.Def != null;

        /// <summary>Takes in what the tools on the site work in as they stand.</summary>
        internal void SeeWorked() => m_worked = KeepOut.Worked(m_site);
        /// <summary>Whether a tool, a connector or the like works in a cell.</summary>
        internal bool IsWorked(Vector3I c) => m_worked.Contains(c);
        bool IsOpenOutside(Vector3I c) => m_site.IsFree(c) && !m_hull.Contains(c);
        internal bool IsOutside(Block piece) => !m_hull.Contains(piece.Min);
        Run RunOf(Vector3I c) => !m_hull.Contains(c) ? Run.Outside : c.Neighbours().Any(IsOpenOutside) ? Run.Hull : Run.Inside;

        /// <summary>
        /// Joins a block on the site to a network that holds one of those wanted. Returns the pieces laid (none, when it was joined already),
        /// or null when there's no way, and then the site is as it was.
        /// </summary>
        public List<Block> Connect(Block b, Func<Block, bool> wanted, int? longest = null)
        {
            if (Outside == Over.Allow)
                return Connect(b, wanted, longest, OutsideAllowed) ?? Connect(b, wanted, longest, null);      // (inside, through the wall behind a port)
            var pieces = Connect(b, wanted, longest, null);
            return pieces == null && Outside == Over.Avoid ? Connect(b, wanted, longest, OutsideCost) : pieces;
        }

        /// <summary>... through the inside alone, but for the one cell outside that a port of the block opens on, where any may run outside.</summary>
        internal List<Block> Feed(Block b, Func<Block, bool> wanted, int longest)
        {
            if (Outside != Over.Never)
                m_feeds.UnionWith(b.Ports.Select(p => p.Cell.Next(p.Direction)).Where(IsOpenOutside));
            try
            {
                return Connect(b, wanted, longest, null);
            }
            finally
            {
                m_feeds.Clear();
            }
        }

        List<Block> Connect(Block b, Func<Block, bool> wanted, int? longest, double? outside)
        {
            m_behind.Clear();
            m_leaks.Clear();                                    // (what didn't do for another block may for this one)
            var nets = new Networks(m_site.Blocks);
            var goals = new HashSet<Block>(nets.Of.Where(o => o.Key != b && wanted(o.Key)).Select(o => o.Value));
            if (goals.Count == 0)
                return null;
            var starts = new List<(Vector3I cell, Direction way)>();
            foreach (var p in b.Ports)
            {
                var at = p.Cell.Next(p.Direction);
                if (m_site.Cells.TryGetValue(at, out var o))
                {
                    if (o == b)
                        continue;
                    bool there = nets.Of.TryGetValue(o, out var net) && goals.Contains(net);
                    if (there && nets.At.TryGetValue((at, Base6Directions.GetFlippedDirection(p.Direction)), out var facing) && facing == o)
                        return new List<Block>();
                    if (there && m_laid.Contains(o) && o.Def != m_junction)             // a way laid before runs past the port
                    {
                        var junction = m_site.Like(o, m_junction, at, MyBlockOrientation.Identity, plain: true);
                        int before = m_site.Mark;
                        Swap(o, junction);
                        if (Accept(new[] { junction }))
                            return new List<Block> { junction };
                        m_site.Back(before);
                    }
                }
                starts.Add((at, p.Direction));
                m_behind.Add(at);
            }
            var ends = new Dictionary<Vector3I, List<Direction>>(Vector3I.Comparer);
            foreach (var p in nets.At.Where(p => goals.Contains(nets.Of[p.Value])))
            {
                var at = p.Key.cell.Next(p.Key.way);
                if (!ends.TryGetValue(at, out var ways))
                    ends[at] = ways = new List<Direction>();
                ways.Add(Base6Directions.GetFlippedDirection(p.Key.way));
            }
            var barred = new HashSet<Vector3I>(Vector3I.Comparer);          // for this block: it, or a way laid later, may do with them again
            for (int i = 0; i < Tries; i++)
            {
                int mark = m_site.Mark;
                var way = Search(starts, ends, longest, outside, barred);
                if (way == null)
                    return null;
                // (what hung on the armour must still hang together: a pair of pipes there may hold only each other)
                var held = way.Where(c => m_site.Cells.ContainsKey(c.cell)).Select(c => (c.cell, c.run, on: Mounts.Of(m_site.Cells[c.cell], m_site.Cells).ToList())).ToList();
                var pieces = Lay(way);
                var loose = pieces == null ? null : held.Where(h => !m_site.StillTogether(h.on)).ToList();
                if (loose?.Count == 0 && m_site.Hang(pieces) && m_seal.Holds(way.Where(c => c.run == Run.Hull).Select(c => c.cell)))
                {
                    if (Accept(pieces))
                        return pieces;
                    // (some stand in people's way: another way round those, or round them all where no one of them does it)
                    bool IsWrong(Block p)
                    {
                        int laid = m_site.Mark;
                        bool accepted = Accept(new[] { p });
                        m_site.Back(laid);
                        return !accepted;
                    }
                    var wrong = pieces.Where(IsWrong).ToList();
                    m_site.Back(mark);
                    barred.UnionWith((wrong.Count > 0 ? wrong : pieces).Select(p => p.Min));
                    if (pieces.Count == 0)
                        return null;
                    continue;
                }
                // (a pipe between two ports that hold nothing falls out of them)
                var falling = loose?.Count == 0 && !m_site.Hang(pieces) ? pieces.Where(p => !m_site.Holds(p)).DefaultIfEmpty(pieces[0]).Select(p => p.Min).ToList() : null;
                m_site.Back(mark);
                if (falling != null || loose?.Any(h => h.run != Run.Hull) == true)
                {
                    barred.UnionWith(falling ?? loose.Select(h => h.cell));
                    continue;
                }
                var plating = way.Where(c => c.run == Run.Hull).Select(c => c.cell).ToList();
                if (plating.Count == 0)
                    return null;
                m_leaks.UnionWith(plating);                     // (a duct there lets a room's air out: another way round)
            }
            return null;
        }

        /// <summary>What a piece in a cell would cost, and where it would run; null where none may stand.</summary>
        (double cost, Run run)? Cost(Vector3I c, double? outside)
        {
            bool isLining = MaySwap && outside == null && m_behind.Contains(c) && m_site.Cells.TryGetValue(c, out var wall) && IsLining(wall);
            if (m_rooms.Kept.Contains(c) && !isLining && !Filler.Contains(c) || m_worked.Contains(c) || m_apart.Contains(c) || m_site.Others.Contains(c) || m_site.FlamesIn(c).Count > 0)     // (a junction fills its cell, so any flame in it burns it)
                return null;
            if (m_site.Cells.TryGetValue(c, out var b))
            {
                if (m_leaks.Contains(c) || m_laid.Contains(b) || b.Extent != Vector3I.One || !Filler.Contains(c) && !isLining && !(MaySwap && IsPlating(b)))
                    return null;
                return (Shell.Shape(b.Subtype) == "cube" ? HullCost : ShapedCost, Run.Hull);
            }
            if (m_hull.Contains(c))
                return (InsideCost, Run.Inside);
            if (outside == null && !m_feeds.Contains(c))
                return null;
            return (outside ?? OutsideAllowed, Run.Outside);
        }

        /// <summary>A wall that does nothing else: where a block stands before it with a port, nobody sees it go. (Not for a way over the outside, which is seen.)</summary>
        static bool IsLining(Block b) => b.Hand == null && b.Type == "CubeBlock" && s_lining.Contains(b.Family) && !b.Ports.Any();
        static readonly HashSet<string> s_lining = new HashSet<string> { "walls and pillars", "trusses, pipes and beams", "light armour", "heavy armour", "armour panels" };

        bool IsPlating(Block b) => b.Hand == null && (m_site.Build.StageOf(b) == Stage.Skin || Walls.Contains(b.Family) && b.Min.Neighbours().Any(IsOpenOutside));

        sealed class Step
        {
            public Vector3I Cell;
            public Direction In;
            public Run Run;
            public double Cost;
            public int Count;
            public Step Before;
        }

        /// <summary>The cheapest way from a start to an end, by A*: the cells, each with the way in and the way out.</summary>
        List<(Vector3I cell, Direction into, Direction outOf, Run run)> Search(List<(Vector3I cell, Direction way)> starts, Dictionary<Vector3I, List<Direction>> ends, int? longest, double? outside, HashSet<Vector3I> barred)
        {
            var g = m_site.Grid;
            int most = longest ?? Math.Max(LongestLeast, (int)(LongestShare * (g.Max - g.Min).AbsMax()));
            Vector3I low = g.Min - Margin, high = g.Max + Margin;
            double least = Math.Min(InsideCost, outside ?? InsideCost);
            var costs = new Dictionary<Vector3I, (double cost, Run run)?>(Vector3I.Comparer);
            (double cost, Run run)? At(Vector3I c)
            {
                if (!costs.TryGetValue(c, out var k))
                    costs[c] = k = c.IsInsideInclusiveEnd(low, high) && !barred.Contains(c) ? Cost(c, outside) : null;
                return k;
            }
            var goals = ends.Keys.Where(c => At(c) != null).ToArray();
            if (goals.Length == 0)
                return null;
            var away = new Dictionary<Vector3I, int>(Vector3I.Comparer);
            int Away(Vector3I c)
            {
                if (!away.TryGetValue(c, out int d))
                    away[c] = d = goals.Min(e => (e - c).RectangularLength());
                return d;
            }
            var todo = new SortedDictionary<(double, int), Step>();
            int order = 0;                                      // (equal ways in the order they're found)
            void Try(Step s) => todo.Add((s.Cost + least * Away(s.Cell), order++), s);
            var best = new Dictionary<(Vector3I, Direction), int>();       // the fewest pieces a place was reached with: they come cheapest first, and a dearer way there is of use only when shorter
            foreach (var (cell, way) in starts)
                if (At(cell) is (double cost, Run run))
                    Try(new Step { Cell = cell, In = way, Run = run, Cost = cost, Count = 1 });
            while (todo.Count > 0)
            {
                var first = todo.First();
                todo.Remove(first.Key);
                var s = first.Value;
                if (best.TryGetValue((s.Cell, s.In), out int known) && known <= s.Count)
                    continue;
                best[(s.Cell, s.In)] = s.Count;
                var back = Base6Directions.GetFlippedDirection(s.In);
                if (ends.TryGetValue(s.Cell, out var outs) && outs.Any(o => o != back))
                {
                    var way = new List<(Vector3I, Direction, Direction, Run)>();
                    var next = outs.Contains(s.In) ? s.In : outs.First(o => o != back);
                    for (var at = s; at != null; at = at.Before)
                    {
                        way.Add((at.Cell, at.In, next, at.Run));
                        next = at.In;
                    }
                    way.Reverse();
                    return way;
                }
                if (s.Count >= most)
                    continue;
                foreach (var d in Cells.Around)
                {
                    var c = s.Cell.Next(d);
                    if (d == back || !(At(c) is (double cost, Run run)) || s.Count + 1 + Away(c) > most + 1 || Passed(s, c))
                        continue;
                    double total = s.Cost + cost + (d == s.In ? 0 : Turn);
                    if (!best.TryGetValue((c, d), out known) || known > s.Count + 1)
                        Try(new Step { Cell = c, In = d, Run = run, Cost = total, Count = s.Count + 1, Before = s });
                }
            }
            return null;
        }

        static bool Passed(Step s, Vector3I c)
        {
            for (; s != null; s = s.Before)
                if (s.Cell == c)
                    return true;
            return false;
        }

        /// <summary>Puts a way's pieces on the site, in place of what stands there; null when one can't stand.</summary>
        List<Block> Lay(List<(Vector3I cell, Direction into, Direction outOf, Run run)> way)
        {
            var route = way.Select(w => w.cell).Set();
            var pieces = new List<Block>();
            foreach (var (cell, into, outOf, run) in way)
            {
                var ports = new[] { Base6Directions.GetFlippedDirection(into), outOf };
                m_site.Cells.TryGetValue(cell, out var there);
                var piece = into == outOf ? m_style[run].straight : m_style[run].bend;
                if (run == Run.Hull && cell.Neighbours().Any(m_rooms.Kept.Contains))
                    piece = m_junction;                         // (beside a room: airtight all round, where a duct seals three faces)
                var laid = Posed(piece, cell, ports, there ?? m_paint, route) ?? Posed(m_junction, cell, ports, there ?? m_paint, route);
                if (laid == null)
                    return null;
                if (there != null)
                    Swap(there, laid);
                else
                    Put(laid);
                pieces.Add(laid);
            }
            return pieces;
        }

        // the cells some blocks' ports open on, where a piece would join them
        readonly HashSet<Vector3I> m_apart = new HashSet<Vector3I>(Vector3I.Comparer);

        /// <summary>Lays nothing at some blocks' ports from now on: they're a network by themselves.</summary>
        internal void KeepApart(params Block[] blocks)
        {
            var cells = blocks.SelectMany(b => b.Ports.Select(p => p.Cell.Next(p.Direction))).Where(m_apart.Add).ToList();
            m_site.OnBack(() => m_apart.ExceptWith(cells));
        }

        void Put(Block piece)
        {
            m_site.Add(piece);
            m_laid.Add(piece);
            m_site.OnBack(() => m_laid.Remove(piece));
        }

        void Swap(Block was, Block piece)
        {
            m_site.Remove(was);
            Put(piece);
        }

        /// <summary>A piece in a cell with ports where they're needed, turned so that its armour shows; null when no pose has them, or would hold what stands beside it.</summary>
        Block Posed(BlockDef piece, Vector3I cell, IReadOnlyCollection<Direction> ports, Block paint, HashSet<Vector3I> route)
        {
            Block best = null;
            int most = int.MinValue;
            foreach (var pose in Poses(piece, ports))
            {
                var b = m_site.Like(paint, piece, cell, pose, plain: true);
                int score = Shows(b, ports);
                if (score > most && !Strands(b, route))
                    (best, most) = (b, score);
            }
            return best;
        }

        /// <summary>The poses that give a one-cell piece ports to all of some sides, and to no other when it has just two.</summary>
        static IEnumerable<MyBlockOrientation> Poses(BlockDef piece, IReadOnlyCollection<Direction> ports)
        {
            foreach (var f in Base6Directions.EnumDirections)
                foreach (var u in Base6Directions.EnumDirections.Where(u => Frame.Square(u, f)))
                {
                    var pose = new MyBlockOrientation(f, u);
                    var has = new HashSet<Direction>(piece.Ports.Select(p => pose.TransformDirection(p.Direction)));
                    if (ports.All(has.Contains) && (has.Count > 2 || has.Count == ports.Count))
                        yield return pose;
                }
        }

        /// <summary>How well a piece's armoured faces look out: at open space outside, the nearer the better, then at air inside, which they hold.</summary>
        int Shows(Block b, IReadOnlyCollection<Direction> ports)
        {
            int score = 0;
            foreach (var d in Cells.Around.Where(d => !ports.Contains(d) && b.Seals(b.Min, d)))
                for (int k = 1; k <= 3; k++)
                {
                    var c = b.Min + Base6Directions.GetIntVector(d) * k;
                    if (m_site.Others.Contains(c))
                        break;
                    if (IsOpenOutside(c))
                    {
                        score += 4 - k;
                        break;
                    }
                    if (k == 1 && m_site.IsFree(c))
                    {
                        score++;
                        break;
                    }
                }
            return score;
        }

        /// <summary>Whether a piece in the place of a block leaves another held by nothing.</summary>
        bool Strands(Block piece, HashSet<Vector3I> route)
        {
            if (!m_site.Cells.TryGetValue(piece.Min, out var was))
                return false;
            foreach (var d in Cells.Around)
            {
                var c = piece.Min.Next(d);
                if (route.Contains(c) || !m_site.Cells.TryGetValue(c, out var b) || !Mounts.Joined(was, b, d) || Mounts.Joined(piece, b, d))
                    continue;
                if (!Mounts.Of(b, m_site.Cells).Any(o => o != was))
                    return true;
            }
            return false;
        }
    }
}
