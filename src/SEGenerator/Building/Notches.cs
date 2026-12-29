using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Building
{
    /// <summary>
    /// A cut that isn't flat: each column of the hull along the way is parted where that shows least, within a few cells of the station asked
    /// for. Between two of a kind, or in a room's open air, nothing shows; a corner, a gate or a bulkhead is left whole on one side. The
    /// cheapest such cut through the whole hull is a minimum cut, with each block on one side of it.
    /// </summary>
    sealed partial class Slices
    {
        const int NotchMost = 4;                // cells ahead of the station or behind it
        const double Worth = 0.8;               // of what the flat cut shows: a notched one shows less, or isn't made
        const double Roomy = 0.85;              // of the floor the flat cut adds: a notched one that goes round the rooms adds none
        const int Turns = 12;                   // that columns are held together more in
        const int Unit = 1000, Whole = 100000000;

        /// <summary>{a column, its cell at 0 along the way: the slice it's cut after}, where that isn't the cut's own; null where a flat cut does as well.</summary>
        /// <param name="floor">What a column costs that's parted beside the floor the station has there.</param>
        public Dictionary<Vector3I, int> Notched(Slice cut, int by, double floor, out string note) => Notched(cut, by, floor, out note, out _);

        /// <param name="shown">What shows of the cut it makes, or of the flat one.</param>
        public Dictionary<Vector3I, int> Notched(Slice cut, int by, double floor, out string note, out double shown)
        {
            note = null;
            shown = double.PositiveInfinity;
            int deep = 2 * NotchMost;                   // cells of a column that may go either way
            Vector3I min = Grid.Min, max = Grid.Max;
            int[] across = new[] { 0, 1, 2 }.Where(i => i != Axis).ToArray();
            int wide = max[across[0]] - min[across[0]] + 1, high = max[across[1]] - min[across[1]] + 1;
            Vector3I CellAt(int i, int j, int k)
            {
                var c = Vector3I.Zero;
                (c[across[0]], c[across[1]], c[Axis]) = (min[across[0]] + i, min[across[1]] + j, cut.Station + Sign * (k - NotchMost + 1));
                return c;
            }
            int Stay = wide * high * deep, Move = Stay + 1;
            int Node(int i, int j, int k) => k < 0 ? Stay : k >= deep ? Move : (i * high + j) * deep + k;
            int NodeOf(Vector3I c) => Node(c[across[0]] - min[across[0]], c[across[1]] - min[across[1]], (c[Axis] - cut.Station) * Sign + NotchMost - 1);

            // what stays or moves as one: a block's cells, and both sides of a hull that mirrors
            var same = Enumerable.Range(0, Move + 1).ToArray();
            int Root(int n)
            {
                while (same[n] != n)
                    n = same[n] = same[same[n]];
                return n;
            }
            var over = new HashSet<Block>();            // too long to be on one side
            foreach (var b in Grid.Blocks.Where(b => b.Extent != Vector3I.One))
            {
                var nodes = b.Cells().Select(NodeOf).Distinct().ToList();
                if (nodes.Contains(Stay) && nodes.Contains(Move))
                    over.Add(b);
                else
                    foreach (int n in nodes)
                        same[Root(n)] = Root(nodes[0]);
            }
            foreach (int i in across.Where(i => Design.Judging.Symmetry[i].Mirrored))
            {
                int twice = (int)Math.Round(2 * Design.PlaneOf(i));
                for (int n = 0; n < Stay; n++)
                {
                    var c = CellAt(n / deep / high, n / deep % high, n % deep);
                    c[i] = twice - c[i];
                    if (c[i] >= min[i] && c[i] <= max[i])
                        same[Root(n)] = Root(NodeOf(c));
                }
            }
            if (Root(Stay) == Root(Move))
                return null;

            double flat = 0;
            var ended = new int[wide, high, deep + 1];
            for (int i = 0; i < wide; i++)
                for (int j = 0; j < high; j++)
                    for (int k = -1; k < deep; k++)
                    {
                        Vector3I c = CellAt(i, j, k), next = c.Next(Way);
                        Block a = In(c), b = In(next);
                        double parted = a != null && a == b ? (over.Contains(a) ? Crossed : 0) : PeriodAt(c, by) > 0 ? 0 : Parted(a, b, c, next);
                        // (as near the station as is as good; and floor there is what the hull is lengthened for)
                        // (a bridge that the station is clear of moves on whole, and doesn't grow)
                        ended[i, j, k + 1] = !cut.InBridge && IsBridge(c) && IsBridge(next) ? Whole : (int)(Unit * (parted + 0.01 * Math.Abs(k - NotchMost + 1) + (IsWalked(CellAt(i, j, NotchMost - 1)) && !IsWalked(c) ? floor : 0)));
                        if (k == NotchMost - 1)
                            flat += a != null && a == b ? Crossed : parted;
                    }
            var beside = new List<(int one, int other, int sheared)>();
            for (int i = 0; i < wide; i++)
                for (int j = 0; j < high; j++)
                    foreach (var (x, y) in new[] { (i + 1, j), (i, j + 1) }.Where(o => o.Item1 < wide && o.Item2 < high))
                        for (int k = 0; k < deep; k++)
                        {
                            Vector3I c = CellAt(i, j, k), o = CellAt(x, y, k);
                            beside.Add((Node(i, j, k), Node(x, y, k), (int)(Unit * Sheared(In(c), In(o), c, o))));
                        }

            shown = flat;
            // each time the columns that would lie open to another's air beside them are held together more
            var stations = new int[wide, high];
            var held = new int[beside.Count];
            int strange = 0;
            double least = 0;
            for (int turn = 0; turn < Turns; turn++)
            {
                var flow = new Flow(Move + 1);
                for (int i = 0; i < wide; i++)
                    for (int j = 0; j < high; j++)
                        for (int k = -1; k < deep; k++)
                            flow.Join(Root(Node(i, j, k)), Root(Node(i, j, k + 1)), ended[i, j, k + 1], Whole);
                for (int n = 0; n < beside.Count; n++)
                    if (beside[n].sheared + held[n] is int sheared && sheared > 0)
                        flow.Join(Root(beside[n].one), Root(beside[n].other), sheared, sheared);
                least = flow.Between(Root(Stay), Root(Move)) / (double)Unit;
                if (least >= Whole / Unit || least > Worth * flat)
                    return null;
                var stays = flow.Reached(Root(Stay));
                for (int i = 0; i < wide; i++)
                    for (int j = 0; j < high; j++)
                        stations[i, j] = Enumerable.Range(0, deep).TakeWhile(k => stays[Root(Node(i, j, k))]).Count() - 1;
                strange = 0;
                int at0 = 0;
                for (int i = 0; i < wide; i++)
                    for (int j = 0; j < high; j++)
                        foreach (var (x, y) in new[] { (i + 1, j), (i, j + 1) }.Where(o => o.Item1 < wide && o.Item2 < high))
                        {
                            int one = stations[i, j], other = stations[x, y], first = at0;
                            at0 += deep;
                            if (one == other)
                                continue;
                            // (what stands at a place of the longer hull)
                            int Was(int k, int s) => k <= s ? k : k <= s + by ? s : k - by;
                            int open = Enumerable.Range(Math.Min(one, other) + 1, Math.Abs(one - other) + by).Count(k => IsStrange(CellAt(i, j, Was(k, one)), CellAt(x, y, Was(k, other))));
                            if (open == 0)
                                continue;
                            strange++;
                            for (int k = Math.Min(one, other) + 1; k <= Math.Max(one, other); k++)
                                held[first + k] += Unit;
                        }
                if (strange == 0)
                    break;
            }
            var at = new Dictionary<Vector3I, int>(Vector3I.Comparer);
            for (int i = 0; i < wide; i++)
                for (int j = 0; j < high; j++)
                    if (stations[i, j] != NotchMost - 1)
                        at[OfColumn(CellAt(i, j, 0))] = cut.Station + Sign * (stations[i, j] - NotchMost + 1);
            if (at.Count == 0)
                return null;
            int walked = 0, flatWalked = 0;
            for (int i = 0; i < wide; i++)
                for (int j = 0; j < high; j++)
                {
                    walked += IsWalked(CellAt(i, j, stations[i, j])) ? 1 : 0;
                    flatWalked += IsWalked(CellAt(i, j, NotchMost - 1)) ? 1 : 0;
                }
            if (walked < Roomy * flatWalked)
                return null;
            int from = at.Values.Append(cut.Station).Min(), to = at.Values.Append(cut.Station).Max();
            shown = least;
            note = string.Format(System.Globalization.CultureInfo.InvariantCulture, "a notched cut, stations {0} to {1}: it parts {2:0} % less of what shows", from, to, 100 * (1 - least / flat));
            return at;
        }

        bool IsWalked(Vector3I c) => Design.Walk.Reached.Contains(c) && Design.Air.RoomOf.ContainsKey(c);

        /// <summary>The cells of floor in a slice that people walk on, indoors.</summary>
        public int FloorAt(int station) => (m_floor ?? (m_floor = Design.Walk.Reached.Where(IsWalked).GroupBy(c => c[Axis]).ToDictionary(g => g.Key, g => g.Count()))).TryGetValue(station, out int cells) ? cells : 0;
        Dictionary<int, int> m_floor;

        Vector3I OfColumn(Vector3I c)
        {
            c[Axis] = 0;
            return c;
        }

        Block In(Vector3I c) => Grid.Cells.TryGetValue(c, out var b) ? b : null;

        // what a cut costs where it shows: a one-off piece repeated is the measure
        const double OneOff = 4, Crossed = 6, Line = 2, Bulkhead = 1.5, Hidden = 0.3, OnSkin = 0.4;

        const int PeriodMost = 4;

        /// <summary>
        /// How many cells the pattern is long that a column makes up to one of its cells: two to a few that differ, twice over or more (a lamp every other cell, panels
        /// by turns); 0 for none, or none that so many more cells go on with.
        /// </summary>
        public int PeriodAt(Vector3I c, int by)
        {
            var back = -Base6Directions.GetIntVector(Way);
            bool Alike(Block a, Block b) => a == null || b == null ? a == b : IsSame(a, b) && HasPaintOf(a, b);
            bool MayRepeat(Block b) => b == null || b.Def != null && b.Extent == Vector3I.One && (Structure.Contains(b.Family) && b.Family != "conveyors" || Laid.Contains(b.Family));
            for (int p = 2; p <= Math.Min(PeriodMost, by); p++)
            {
                var cells = Enumerable.Range(0, p).Select(i => c + back * i).ToList();
                var blocks = cells.Select(In).ToList();
                if (blocks.All(b => Alike(b, blocks[0])))
                    return 0;                           // (a run)
                if (!cells.All(Contains) || !blocks.All(MayRepeat) || blocks.Select(IsSolid).Distinct().Count() > 1 || !cells.All(x => Alike(In(x), In(x + back * p))))
                    continue;
                // (a part of it may only stand before something else)
                if (by % p == 0 || !Alike(In(c.Next(Way)), blocks[p - 1]))
                    return p;
            }
            return 0;
        }

        static bool HasPaintOf(Block a, Block b) => a.Data.SkinSubtypeId == b.Data.SkinSubtypeId && ((Vector3)a.Data.ColorMaskHSV - (Vector3)b.Data.ColorMaskHSV).AbsMax() < 0.02f;

        /// <summary>What's put on a wall or a hull and holds no air: a cut leaves it as it is, and goes on with the straight piece it ends in.</summary>
        public static bool IsTrim(Block b) => s_trim.Contains(b.Family) && !IsSolid(b);
        static readonly HashSet<string> s_trim = new HashSet<string> { "trusses, pipes and beams", "railings and trim", "interior lights and inset decor" };

        /// <summary>One of its kind in its column.</summary>
        public bool IsAlone(Block b) => !HasTwin(b);

        /// <summary>What shows of a column parted between two cells, the first of which is what's repeated.</summary>
        double Parted(Block a, Block b, Vector3I c, Vector3I next) => Ended(a, b, c, next) + (a != null && b != null && IsSeen(a, Share.Whole) ? Striped(a, b, c) : 0);

        /// <summary>A stripe across the hull stays as wide as it is: what's repeated has the paint of the two behind it, or ahead.</summary>
        double Striped(Block a, Block b, Vector3I c)
        {
            var before = In(c.Next(Base6Directions.GetFlippedDirection(Way)));
            bool Alike(Block x) => x != null && HasPaintOf(x, a);
            return Alike(b) ? 0 : Alike(before) ? 0.5 : 0.5 * OneOff;
        }

        double Ended(Block a, Block b, Vector3I c, Vector3I next)
        {
            if (a == null)
                return b == null && IsBridge(c) && IsBridge(next) ? 0.5 : 0;
            var share = Of(a, c[Axis]);
            double seen = IsSeen(a, Share.Whole) ? 1 : Hidden;
            bool isRun = In(c.Next(Base6Directions.GetFlippedDirection(Way))) is Block before && IsSame(a, before);
            if (a.Family == "conveyors" && b != null && a.Ports.Any(p => p.Cell == c && p.Direction == Way) && b.Ports.Any(p => p.Cell == next && p.Direction == Base6Directions.GetFlippedDirection(Way)))
                return Line;
            switch (share)
            {
                case Share.Whole:
                    return b != null && IsSame(a, b) ? 0 : isRun ? 0.5 * seen : (ArmourShapes.IsHull(a) || IsFloor(a)) && !IsOdd(a) ? 0.5 * seen : IsTrim(a) ? (Mates.Straight(a, Way) == null ? 0.2 : Mates.Meet(a, b, Way) ? 0.4 : 1) * seen : OneOff * seen;
                case Share.Section:
                    return IsOdd(a) ? 0.75 * OneOff * seen : ArmourShapes.Tapers(a, Way) ? seen : isRun || GoesOn(a, Way) ? 0.2 * seen : 0.6 * seen;
                default:
                    return IsSolid(a) ? Bulkhead : a.Ports.Any() ? 1 : 0.3;
            }
        }

        /// <summary>What shows where one of two cells beside each other stays and the other moves on.</summary>
        double Sheared(Block a, Block b, Vector3I c, Vector3I o)
        {
            if (a == b)
                return 0;
            if (a == null || b == null)
            {
                var one = a ?? b;
                return AirAt(a == null ? c : o) == Open ? OnSkin : IsAlong(one) ? 0 : 0.2;
            }
            var way = Base6Directions.GetDirection(o - c);
            var back = Base6Directions.GetFlippedDirection(way);
            if (a.Ports.Any(p => p.Cell == c && p.Direction == way) && b.Ports.Any(p => p.Cell == o && p.Direction == back))
                return Crossed;
            // (a step in the skin shows, whatever it's in)
            if (IsAlong(a) || IsAlong(b))
                return Design.Air.Envelope.Skin.Contains(c) || Design.Air.Envelope.Skin.Contains(o) ? OnSkin : 0.2;
            // (a pair that makes up one thing: two halves of a gate, a corner and its pipe; or what's bolted on and what holds it)
            return ArmourShapes.IsHull(a) && ArmourShapes.IsHull(b) ? 1 : Mounts.Joined(a, b, way) ? 0.5 * OneOff : 0.5;
        }

        /// <summary>Two cells that weren't beside each other let one kind of air into another, or leave a floor that's walked with nothing under it.</summary>
        bool IsStrange(Vector3I c, Vector3I o)
        {
            if (c[Axis] == o[Axis])
                return false;
            if (AirAt(c) is int a && AirAt(o) is int b && a != b && (a >= 0 || b >= 0) && !IsShut(c, o) && !IsShut(o, c))
                return true;
            var up = Design.Frame.Up;
            Vector3I low = Frame.Along(c, up) < Frame.Along(o, up) ? c : o, top = low == c ? o : c;
            return Frame.Along(low, up) != Frame.Along(top, up) && Design.Walk.Reached.Contains(top) && In(low) == null && In(top.Next(Base6Directions.GetFlippedDirection(up))) != null;
        }

        /// <summary>A block shuts its side toward a column beside it.</summary>
        bool IsShut(Vector3I c, Vector3I toward)
        {
            toward[Axis] = c[Axis];
            return In(c) is Block b && b.Seals(c, Base6Directions.GetDirection(toward - c));
        }

        /// <summary>One of a run along the way.</summary>
        bool IsAlong(Block b) => b.Extent == Vector3I.One && HasTwin(b);

        HashSet<Vector3I> m_helm;
        bool IsBridge(Vector3I c) => (m_helm ?? (m_helm = (Design.Air.Rooms.Count == 0 ? new Vector3I[0] : Design.Uses.Rooms.ZoneOf.Where(z => z.Value == "bridge").Select(z => z.Key)).Set())).Contains(c);

        /// <summary>The least that parts two nodes of a net (Dinic's way).</summary>
        sealed class Flow
        {
            readonly List<int> m_to = new List<int>(), m_left = new List<int>();
            readonly List<int>[] m_from;
            int[] m_depth, m_next;

            public Flow(int nodes) => m_from = Enumerable.Range(0, nodes).Select(_ => new List<int>(6)).ToArray();

            public void Join(int a, int b, int there, int back)
            {
                if (a == b)
                    return;
                m_from[a].Add(m_to.Count);
                m_to.Add(b);
                m_left.Add(there);
                m_from[b].Add(m_to.Count);
                m_to.Add(a);
                m_left.Add(back);
            }

            public long Between(int from, int to)
            {
                long all = 0;
                while (Level(from, to))
                {
                    m_next = new int[m_from.Length];
                    for (long more; (more = Push(from, to)) > 0;)
                        if ((all += more) >= Whole)
                            return all;
                }
                return all;
            }

            bool Level(int from, int to)
            {
                m_depth = Enumerable.Repeat(-1, m_from.Length).ToArray();
                m_depth[from] = 0;
                var todo = new Queue<int>(new[] { from });
                while (todo.Count > 0)
                {
                    int n = todo.Dequeue();
                    foreach (int e in m_from[n])
                        if (m_left[e] > 0 && m_depth[m_to[e]] < 0)
                        {
                            m_depth[m_to[e]] = m_depth[n] + 1;
                            todo.Enqueue(m_to[e]);
                        }
                }
                return m_depth[to] >= 0;
            }

            /// <summary>One more way through, each step a level on; without calls in calls, as one may be thousands of steps long.</summary>
            long Push(int from, int to)
            {
                var path = new List<int>();
                int n = from;
                while (n != to)
                {
                    bool any = false;
                    for (; m_next[n] < m_from[n].Count; m_next[n]++)
                    {
                        int e = m_from[n][m_next[n]];
                        if (m_left[e] <= 0 || m_depth[m_to[e]] != m_depth[n] + 1)
                            continue;
                        path.Add(e);
                        n = m_to[e];
                        any = true;
                        break;
                    }
                    if (any)
                        continue;
                    if (path.Count == 0)
                        return 0;
                    n = m_to[path[path.Count - 1] ^ 1];
                    path.RemoveAt(path.Count - 1);
                    m_next[n]++;
                }
                int least = path.Min(e => m_left[e]);
                foreach (int e in path)
                {
                    m_left[e] -= least;
                    m_left[e ^ 1] += least;
                }
                return least;
            }

            /// <summary>The nodes on the first one's side.</summary>
            public bool[] Reached(int from)
            {
                var on = new bool[m_from.Length];
                on[from] = true;
                var todo = new Queue<int>(new[] { from });
                while (todo.Count > 0)
                    foreach (int e in m_from[todo.Dequeue()].Where(e => m_left[e] > 0 && !on[m_to[e]]))
                    {
                        on[m_to[e]] = true;
                        todo.Enqueue(m_to[e]);
                    }
                return on;
            }
        }
    }
}
