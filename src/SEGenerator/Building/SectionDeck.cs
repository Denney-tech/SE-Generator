using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Common.ObjectBuilders;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRage.Game;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>
    /// A whole new deck: a floor and a cell of room over the top deck people walk, under the roof, which moves up with all that's on it.
    ///   the hull's wall     goes on up through both layers, in the wall's own pieces where they hold air
    ///   inside it           the design's floor, and air over it: one room
    ///   outside, or where the top deck's own pieces are the roof   nothing
    /// Stairs lead up from the walk, or a ladder shaft.
    /// </summary>
    sealed partial class Section
    {
        internal const int DeckHeight = 2;
        const int DeckLeast = 4;                // cells people get to, for a level to be a deck
        const double DeckReached = 0.5;         // of the new one's biggest part, at least
        const string PlainStairs = "CubeBlock/LargeStairsShort", Shaft = "Ladder2/LadderShaft";

        static readonly HashSet<string> Walling = new HashSet<string> { "walls and pillars", "armour panels", "windows" };

        /// <summary>What the new deck has over a cell of the old one: a Tall room goes on up through it.</summary>
        enum Over { Wall, Inside, Tall }

        public sealed class WayUp
        {
            public readonly List<(BlockDef def, Vector3I at, MyBlockOrientation pose)> Blocks = new List<(BlockDef, Vector3I, MyBlockOrientation)>();
            /// <summary>Where the new deck has no floor, for who climbs.</summary>
            public readonly HashSet<Vector3I> Holes = new HashSet<Vector3I>(Vector3I.Comparer);
            /// <summary>The piece of the hull's wall, or of the walk's floor, it takes the place of.</summary>
            public Block Gone;
            public string Note;
        }

        /// <summary>{a cell of the top deck: what's over it}; null for a section that's no deck.</summary>
        Dictionary<Vector3I, Over> m_columns;
        WayUp m_wayUp;
        /// <summary>Cells of the old hull to be walled, as what stood there went up.</summary>
        readonly HashSet<Vector3I> m_gaps = new HashSet<Vector3I>(Vector3I.Comparer);
        /// <summary>The cells of the top deck armour stands over, to hold what's on top.</summary>
        readonly HashSet<Vector3I> m_posts = new HashSet<Vector3I>(Vector3I.Comparer);
        /// <summary>Blocks that move by less than a deck, up or down.</summary>
        readonly Dictionary<Block, int> m_nudged = new Dictionary<Block, int>();
        /// <summary>What goes up halfway to the hull's new middle, and what stands on that: it's elsewhere in the hull then.</summary>
        readonly HashSet<Block> m_aside = new HashSet<Block>();
        int m_centred;
        /// <summary>Something on the hull's flanks rises by half the deck.</summary>
        public bool HasFlanks => m_centred > 0;

        int ShiftOf(Block b) => m_moves.Contains(b) ? m_by : m_nudged.TryGetValue(b, out int n) ? n : 0;
        IEnumerable<Direction> Sides => Cells.Around.Where(d => Frame.Square(d, m_way));
        Over? OverOf(Vector3I c) => m_columns.TryGetValue(InSlice(c), out var over) ? over : (Over?)null;
        static bool IsWallPiece(Block b) => b.Extent == Vector3I.One && (ArmourShapes.IsHull(b) || b.Family == "armour panels" || b.Family == "walls and pillars");

        /// <summary>The levels people walk, by their cells, the top one first.</summary>
        public static List<int> Levels(Slices slices)
        {
            var air = slices.Design.Air;
            var down = Base6Directions.GetFlippedDirection(slices.Way);
            return slices.Design.Walk.Reached.Where(c => air.RoomOf.ContainsKey(c) && slices.Grid.Cells.ContainsKey(c.Next(down))).GroupBy(c => c[slices.Axis]).Where(l => l.Count() >= DeckLeast)
                .Select(l => l.Key).OrderByDescending(l => l * slices.Sign).ToList();
        }

        /// <summary>Decides on what goes up, and what the new deck has where.</summary>
        /// <param name="centred">What's on the hull's flanks stays in their middle.</param>
        public void PlanDeck(bool centred)
        {
            var carriers = CarriedOver();
            bool IsOver(Block b) => b.Cells().All(c => Ahead(c) > 0);
            // (one across the cut on the hull's skin that the roof holds, a turret or a thruster set in it, is the roof's; one in a room, a door, or one that stands on the hull below stays)
            m_moves.UnionWith(m_grid.Blocks.Where(b => IsOver(b) || b.Cells().Any(c => Ahead(c) > 0) && (carriers.TryGetValue(b, out bool on) ? on
                : !b.IsDoor && b.Cells().Any(m_air.Envelope.Skin.Contains) && !b.Cells().Any(c => Ahead(c) <= 0 && m_air.RoomOf.ContainsKey(c)) && Mounts.Of(b, m_grid.Cells).Any(IsOver))));
            var edges = PlanColumns();
            m_moves.UnionWith(edges);
            Reunite();
            Lower();
            m_gaps.UnionWith(m_moves.SelectMany(b => b.Cells().Where(c => Ahead(c) <= 0 && (edges.Contains(b) || Slices.IsSolid(b) || c.Neighbours().Any(m_air.Envelope.Open.Contains)))));
            if (centred)
                Centre();
            foreach (var b in Kept)
                m_taken.UnionWith(b.Cells().Select(c => In(c, ShiftOf(b))));
        }

        /// <summary>Sees to what the cut parts from the rest: what stands on the old deck's walls and machines goes onto the new floor, on the roof there's a post put under it, and what hung from the roof alone goes with it.</summary>
        void Reunite()
        {
            IEnumerable<List<Block>> Rest(HashSet<Block> of)
            {
                var seen = new HashSet<Block>();
                var parts = new List<List<Block>>();
                foreach (var first in m_grid.Blocks.Where(b => of.Contains(b) && seen.Add(b)))
                {
                    var part = new List<Block> { first };
                    for (int i = 0; i < part.Count; i++)
                        part.AddRange(Mounts.Of(part[i], m_grid.Cells).Where(b => of.Contains(b) && seen.Add(b)));
                    parts.Add(part);
                }
                return parts.OrderByDescending(p => p.Count).Skip(1).ToList();
            }
            // the cells of the top deck that hold something over the cut, or hang from it
            List<Vector3I> Posts(List<Block> part, bool over) => part.SelectMany(b => b.Cells().Where(c => Ahead(c) == (over ? 1 : 0)).Select(c => (b, c, o: At(c.Next(over ? m_back : m_way)))))
                .Where(p => p.o != null && m_moves.Contains(p.o) != over && Mounts.Joined(p.b, p.o, over ? m_back : m_way)).Select(p => over ? p.c.Next(m_back) : p.c).Distinct().ToList();
            foreach (var part in Rest(m_moves))
            {
                var posts = Posts(part, over: true);
                if (posts.Count == 0)
                    continue;
                if (posts.Any(c => OverOf(c) == Over.Inside) && !part.SelectMany(b => b.Cells()).Any(m_air.Envelope.Skin.Contains))
                    foreach (var b in part)
                    {
                        m_moves.Remove(b);
                        m_nudged[b] = m_by - 1;                 // (onto the new floor, a cell lower than the roof it was under)
                    }
                else
                {
                    var post = posts.OrderBy(c => OverOf(c) == Over.Wall ? 0 : m_design.Walk.Reached.Contains(c) ? 2 : 1).ThenBy(c => c.X).ThenBy(c => c.Y).ThenBy(c => c.Z).First();
                    m_columns[post] = Over.Wall;
                    m_posts.Add(post);
                }
            }
            foreach (var part in Rest(new HashSet<Block>(m_grid.Blocks.Where(b => !m_moves.Contains(b)))))
                if (part.Any(b => Mounts.Of(b, m_grid.Cells).Any(m_moves.Contains)) && !Posts(part, over: false).Any(c => OverOf(c) == Over.Wall || OverOf(c) == Over.Inside))
                    m_moves.UnionWith(part);
        }

        /// <summary>What people use in the upper half of a room two cells high is the new deck's, a cell over its floor and no higher.</summary>
        void Lower()
        {
            foreach (var use in m_design.Walk.Uses.Where(u => !double.IsInfinity(u.Value)))
                if (m_moves.Contains(use.Key) && use.Key.Cells().All(c => Ahead(c) == 1 && OverOf(c) == Over.Inside && m_air.RoomOf.ContainsKey(c)))
                {
                    m_moves.Remove(use.Key);
                    m_nudged[use.Key] = m_by - 1;
                }
        }

        /// <summary>Tells the hull's wall from its inside, and both from where the deck doesn't go; gives the edge pieces of the top deck that go up with the roof.</summary>
        HashSet<Block> PlanColumns()
        {
            var open = m_air.Envelope.Open;
            var raw = new Dictionary<Vector3I, Over>(Vector3I.Comparer);
            foreach (var c in m_grid.Cells.Keys.Concat(m_air.RoomOf.Keys).Concat(m_air.Envelope.Enclosed).Where(c => Ahead(c) == 0))
                raw[c] = At(c) != null && Sides.Any(d => open.Contains(c.Next(d)) && !m_air.RoomOf.ContainsKey(c.Next(d))) ? Over.Wall : Over.Inside;
            // the roof over each: up through its room's air, the first cell that's something else
            HashSet<Vector3I> covered = new HashSet<Vector3I>(Vector3I.Comparer), leaky = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var c in raw.Keys)
            {
                var top = c.Next(m_way);
                while (m_air.RoomOf.ContainsKey(top) && At(top) == null)
                    top = top.Next(m_way);
                if (!(At(top) is Block roof) || roof == At(c) && !m_moves.Contains(roof) || Enumerable.Range(1, m_by).Any(i => IsBurnt(In(c, i))))
                    continue;
                covered.Add(c);
                bool holds = m_air.RoomOf.TryGetValue(c, out int r) && m_air.Rooms[r].Sealed && At(c)?.Seals(c, m_way) != true;
                if (!Slices.IsSolid(roof) && !roof.Seals(top, m_back) && !holds)
                    leaky.Add(c);
            }
            // the hull's top edge, where its sides meet a narrower roof, goes up with the roof and the side rises under it: the deck is as wide as the one below
            var edges = new HashSet<Block>();
            var roofed = covered.Set();
            foreach (var c in raw.Keys.Where(c => !roofed.Contains(c)).Sorted().ToList())
            {
                if (!(At(c) is Block b) || !ArmourShapes.IsHull(b) || !open.Contains(c.Next(m_way)))
                    continue;
                var inward = Sides.Where(d => roofed.Contains(c.Next(d)) && raw[c.Next(d)] == Over.Inside).ToList();
                if (inward.Count == 0 || !inward.All(d => Slices.IsSolid(b) || b.Seals(c, d)))
                    continue;
                edges.Add(b);
                covered.Add(c);
                raw[c] = Over.Wall;
            }
            var tall = m_old.Zoned.Where(z => StretchRequest.IsTall(z.label)).SelectMany(z => z.cells).Where(c => Ahead(c) == 0).Set();
            m_columns = new Dictionary<Vector3I, Over>(Vector3I.Comparer);
            foreach (var c in covered)
                m_columns[c] = raw[c] == Over.Wall || leaky.Contains(c) || Sides.Any(d => !covered.Contains(c.Next(d))) ? Over.Wall : tall.Contains(c) ? Over.Tall : Over.Inside;
            return edges;
        }

        /// <summary>A flame reaches into a cell of the new layers, from below the cut or from what went up.</summary>
        bool IsBurnt(Vector3I c) => m_site.FlamesIn(c).Any(e => e.Cells().All(x => Ahead(x) <= 0)) || m_site.FlamesIn(In(c, -m_by)).Any(e => e.Cells().Any(x => Ahead(x) > 0));

        /// <summary>Lets the thrusters and joints on the hull's flanks rise by half the deck, with what they carry: the wall's piece over each goes below it.</summary>
        void Centre()
        {
            const int Half = DeckHeight / 2;
            Direction right = m_design.Frame.Right, forward = m_design.Frame.Forward;
            bool IsOut(Vector3I c) => m_air.Envelope.Open.Contains(c);
            bool IsAside(Block b)
            {
                if (b.Family != "thrusters" && b.Family != "mechanisms" || m_moves.Contains(b) || b.Cells().Any(c => Ahead(c) > 0)
                    || !b.Cells().Any(c => IsOut(c.Next(right)) || IsOut(c.Next(Base6Directions.GetFlippedDirection(right)))))
                    return false;
                if (b.Type == "Thrust")
                    return !Frame.Square(b.ToGrid(Direction.Forward), right);
                // (a joint, where what it carries lies out to the side)
                return m_grid.Children.Any(g => g.Joint == b && MiddleOf(g) - new Vector3D(b.Centre) is Vector3D off && Math.Abs(off.Dot(Base6Directions.GetVector(right))) >= Math.Max(1, off.AbsMax() - 1e-6));
            }
            var rising = new HashSet<Block>(m_grid.Blocks.Where(IsAside));
            while (rising.RemoveWhere(b => b.Cells().Select(c => c.Next(m_way)).Any(c => Ahead(c) <= 0 && At(c) is Block o && o != b && !rising.Contains(o) && (m_moves.Contains(o) || !IsWallPiece(o)))) > 0) ;
            m_centred = rising.Count;
            foreach (var b in rising)
            {
                m_nudged[b] = Half;
                m_aside.Add(b);
                foreach (var c in b.Cells())
                {
                    var over = At(c.Next(m_way));
                    if (over != null && rising.Contains(over))
                        continue;
                    var foot = c;
                    while (At(foot.Next(m_back)) is Block next && rising.Contains(next))
                        foot = foot.Next(m_back);
                    if (over != null && Ahead(c) < 0)
                    {
                        m_nudged[over] = Ahead(foot) - Ahead(over.Min);
                        m_aside.Add(over);
                    }
                    else if (new[] { m_back, forward, Base6Directions.GetFlippedDirection(forward) }.Any(d => At(foot.Next(d)) is Block o && ArmourShapes.IsHull(o)))
                        m_gaps.Add(foot);                       // (it was set in the hull)
                }
            }
        }

        /// <summary>The places for a way up, the best first: beside the walk, not where it crosses.</summary>
        public List<WayUp> WaysUp()
        {
            var walk = m_design.Walk.Reached.Where(c => Ahead(c) <= 0 && (!m_taken.Contains(c) || Ahead(c) < 1 && At(c) is Block b && !m_moves.Contains(b)) && m_air.RoomOf.ContainsKey(c)).Set();
            List<WayUp> stairs = Spread(Stairs(walk), 3), shafts = Spread(Shafts(walk), 2), walls = Spread(WallShafts(walk), 1);
            // (a tall room's machines climb to the new deck themselves: a shaft leaves them more room)
            return (m_columns.ContainsValue(Over.Tall) ? walls.Concat(shafts).Concat(stairs) : stairs.Concat(shafts).Concat(walls)).ToList();
        }

        /// <summary>The first of some ways, and others not right beside those taken.</summary>
        static List<WayUp> Spread(IEnumerable<WayUp> ways, int most)
        {
            var taken = new List<WayUp>();
            foreach (var w in ways)
            {
                if (taken.Any(t => (t.Blocks[0].at - w.Blocks[0].at).RectangularLength() <= 2))
                    continue;
                taken.Add(w);
                if (taken.Count == most)
                    break;
            }
            return taken;
        }

        // what may give way to stairs or a shaft that lead on from the walk over it
        static readonly HashSet<string> Trodden = new HashSet<string> { "catwalks", "floors and structural" };
        /// <summary>A walked cell has room for a way up: it's empty, or has only a piece of floor in it.</summary>
        bool IsFoot(Vector3I c) => !m_taken.Contains(c) || At(c) is Block b && b.Extent == Vector3I.One && Trodden.Contains(b.Family) && !Slices.IsSolid(b) && ShiftOf(b) == 0;

        /// <summary>A level's walk stays as whole without a cell.</summary>
        static bool IsWhole(HashSet<Vector3I> level, Vector3I without) => Cells.Parts(level.Where(c => c != without).Set()).Count <= Cells.Parts(level).Count;

        /// <summary>Flights a cell along for each cell up, from the top deck, or from the floor of a tall room below it.</summary>
        IEnumerable<WayUp> Stairs(HashSet<Vector3I> walk)
        {
            var own = m_grid.Blocks.Where(b => b.Family == "stairs and ramps" && b.Extent == Vector3I.One && b.Def != null && !b.Subtype.Contains("Half")).GroupBy(b => b.Def).OrderByDescending(g => g.Count()).Select(g => g.Key);
            var (def, climbs) = own.Append(BlockDef.Find(PlainStairs)).Where(d => d != null).Select(d => (d, ClimbOf(d))).FirstOrDefault(d => d.Item2 != null);
            if (def == null)
                yield break;
            var middle = walk.Aggregate(Vector3D.Zero, (sum, c) => sum + new Vector3D(c)) / Math.Max(walk.Count, 1);
            var found = new List<(int beside, int steps, double off, Vector3I at, Direction way)>();
            for (int below = 0; below <= 1; below++)
            {
                int count = m_by + below;
                var level = walk.Where(c => Ahead(c) == -below).Set();
                foreach (var c in level.Where(c => IsFoot(c) && OverOf(c) != Over.Wall && (below == 0 || OverOf(c) == Over.Tall)))
                {
                    bool? stays = null;
                    foreach (var d in Sides.Where(d => level.Contains(c.Next(Base6Directions.GetFlippedDirection(d)))))
                    {
                        var on = Base6Directions.GetIntVector(d);
                        var landing = In(c + on * count, count);
                        if (OverOf(landing) != Over.Inside || m_taken.Contains(landing)
                            || Enumerable.Range(1, count - 1).Any(i => m_taken.Contains(In(c + on * i, i)) || !(OverOf(c + on * i) is Over over && over != Over.Wall)))
                            continue;
                        if (stays ?? (stays = IsWhole(level, c)).Value)
                            found.Add((Sides.Count(s => level.Contains(c.Next(s))), count, (new Vector3D(c) - middle).AbsMax(), c, d));
                    }
                }
            }
            foreach (var f in found.OrderBy(f => m_taken.Contains(f.at) ? 1 : 0).ThenBy(f => f.beside).ThenBy(f => f.steps).ThenBy(f => f.off).ThenBy(f => f.at.X).ThenBy(f => f.at.Y).ThenBy(f => f.at.Z).ThenBy(f => f.way))
            {
                var way = new WayUp { Gone = At(f.at), Note = f.steps + " stairs (" + def.Game.Id.SubtypeName + ") from " + f.at };
                var pose = Cells.Around.Where(o => Frame.Square(o, m_way)).Select(o => new MyBlockOrientation(o, m_way)).First(o => o.TransformDirection(climbs.Value) == f.way);
                for (int i = 0; i < f.steps; i++)
                {
                    var step = In(f.at + Base6Directions.GetIntVector(f.way) * i, i);
                    way.Blocks.Add((def, step, pose));
                    way.Holes.Add(step.Next(m_way));                // (headroom)
                }
                yield return way;
            }
        }

        /// <summary>The way a flight of stairs climbs, in its own axes, by what it fills; null for a block that doesn't.</summary>
        static Direction? ClimbOf(BlockDef def)
        {
            const int N = 6;
            double Point(int i) => (i + 0.5) / N - 0.5;
            var rise = Vector3D.Zero;
            for (int x = 0; x < N; x++)
                for (int z = 0; z < N; z++)
                {
                    double top = -0.5;
                    for (int y = N - 1; y >= 0 && top < -0.49; y--)
                    {
                        var p = new Vector3D(Point(x), Point(y), Point(z));
                        if (Bodies.Meets(def, p, p, 0.5 / N))
                            top = p.Y;
                    }
                    rise += new Vector3D(Point(x), 0, Point(z)) * top / (N * N);
                }
            const double Least = 0.03;                              // (a slope from corner to corner has 1/12)
            return rise.AbsMax() < Least ? (Direction?)null : Base6Directions.GetClosestDirection((Vector3)rise);
        }

        IEnumerable<WayUp> Shafts(HashSet<Vector3I> walk)
        {
            var def = BlockDef.Find(Shaft);
            var level = walk.Where(c => Ahead(c) == 0).Set();
            foreach (var c in level.OrderBy(c => m_taken.Contains(c) ? 1 : 0).ThenBy(c => Sides.Count(d => level.Contains(c.Next(d)))).ThenBy(c => c.X).ThenBy(c => c.Y).ThenBy(c => c.Z))
                if (def != null && IsFoot(c) && !m_taken.Contains(In(c, 1)) && OverOf(c) == Over.Inside && Sides.Any(d => level.Contains(c.Next(d))) && IsWhole(level, c))
                    yield return Rungs(def, c, m_by, Sides.First(d => level.Contains(c.Next(d))));
        }

        /// <summary>Shafts in the hull's own wall, which take none of the deck's room.</summary>
        IEnumerable<WayUp> WallShafts(HashSet<Vector3I> walk)
        {
            var def = BlockDef.Find(Shaft);
            var level = walk.Where(c => Ahead(c) == 0).Set();
            foreach (var c in m_columns.Where(c => c.Value == Over.Wall).Select(c => c.Key).Sorted())
            {
                if (def == null || !(At(c) is Block b) || !IsWallPiece(b) || ShiftOf(b) != 0 || Enumerable.Range(1, m_by).Any(i => m_taken.Contains(In(c, i))))
                    continue;
                foreach (var d in Sides.Where(d => level.Contains(c.Next(d)) && OverOf(c.Next(d)) == Over.Inside).Take(1))
                {
                    var way = Rungs(def, c, m_by + 1, d);
                    var shaft = m_site.Sketch(b, def, c, way.Blocks[0].pose);
                    if (Sides.Any(s => !shaft.Seals(c, s) && !IsHeld(c.Next(s)) && !Slices.IsSolid(At(c.Next(s)))) || !IsShut(shaft, m_way) || !IsShut(shaft, m_back))
                        continue;                               // (it would open the hull)
                    way.Note += " in the hull's wall";
                    yield return way;
                }
            }
        }

        /// <summary>No air gets past one of a shaft's ends into what isn't a room.</summary>
        bool IsShut(Block shaft, Direction end)
        {
            var next = shaft.Min.Next(end);
            return shaft.Seals(shaft.Min, end) || At(next) is Block o && (Slices.IsSolid(o) || o.Seals(next, Base6Directions.GetFlippedDirection(end))) || m_slices.AirAt(next) is int air && air != Slices.Open;
        }

        WayUp Rungs(BlockDef def, Vector3I at, int count, Direction opens)
        {
            var way = new WayUp { Gone = At(at), Note = "a ladder shaft at " + at };
            way.Holes.Add(In(at, 1));
            for (int i = 0; i < count; i++)
                way.Blocks.Add((def, In(at, i), new MyBlockOrientation(opens, m_way)));
            return way;
        }

        /// <summary>Makes the hull with the new deck; what it no longer has as the old one had it, each in a line.</summary>
        public List<string> BuildDeck(WayUp up, bool centred)
        {
            m_wayUp = up;
            if (up.Gone != null)
                m_gone.Add(up.Gone);
            PlanDeck(centred);
            if (m_moves.Count == 0)
                return new List<string> { "there's no roof over it to move" };
            foreach (var (def, at, pose) in up.Blocks)
                if (!Add(Floor.like, def, at, pose, plain: true))
                    return new List<string> { "something stands where the way up goes, at " + at };
            var armour = m_slices.At(m_station).Where(ArmourShapes.IsHull).ToList();
            void Cube(Vector3I at, Vector3I column)
            {
                var near = At(column) is Block b && ArmourShapes.IsHull(b) ? b : armour.OrderBy(a => (a.Min - column).Length()).FirstOrDefault() ?? Floor.like;
                if (Add(near, BlockDef.Find(CubeOf(near.Subtype.Contains("Heavy"))), at, MyBlockOrientation.Identity, plain: true))
                    m_walls++;
            }
            foreach (var c in m_columns.Keys.Sorted())
            {
                for (int i = 1; i <= m_by && m_columns[c] == Over.Wall; i++)
                    if (!m_posts.Contains(c) && At(c) is Block b && Rising(b, c, i) is (BlockDef def, MyBlockOrientation pose))
                        Add(b, def, In(c, i), pose, plain: b.Data is MyObjectBuilder_TerminalBlock);
                    else
                        Cube(In(c, i), c);
                if (m_columns[c] == Over.Inside && !up.Holes.Contains(In(c, 1)) && Add(Floor.like, Floor.def, In(c, 1), Floor.pose, plain: true))
                    Filler.Add(In(c, 1));
            }
            foreach (var c in m_gaps.Sorted())
                Cube(c, c);
            for (int i = 0; i < ClosesMost && IsSealed && CloseDeck(); i++) ;
            if (!Settle())
                return new List<string> { "the new deck doesn't hold together" };
            Note = "a new deck over level " + m_station + ": " + m_columns.Count(c => c.Value == Over.Inside) + " cells of floor, " + m_added.Count + " blocks added, " + m_moves.Count + " moved up; the way up: " + up.Note
                + (m_centred > 0 ? "; " + m_centred + " thrusters and joints on its flanks kept in their middle" : "");
            var faults = Faults();
            if (faults.Count == 0)
                faults = DeckFaults();
            if (faults.Count == 0 && m_request.DeckZones.Count > 0)
                faults = DeckRooms();
            if (faults.Count == 0)
            {
                var above = m_columns.Where(c => c.Value == Over.Tall).SelectMany(c => Enumerable.Range(1, m_by).Select(i => (at: c.Key, up: In(c.Key, i)))).ToList();
                Model.Zoned = Model.Zoned.Select(z => (z.label, StretchRequest.IsTall(z.label) ? z.cells.Concat(above.Where(a => z.cells.Contains(a.at)).Select(a => a.up)).Set() : z.cells)).ToList();
            }
            return faults;
        }

        /// <summary>The wall's own piece, some layers up, where that holds the air of what's inside; null where a cube must.</summary>
        (BlockDef def, MyBlockOrientation pose)? Rising(Block b, Vector3I c, int layer)
        {
            if (b.Def == null || b.Extent != Vector3I.One || m_moves.Contains(b) || !ArmourShapes.IsHull(b) && !Walling.Contains(b.Family) || b.Family == "windows" && layer == 1)
                return null;                                    // (a row of windows starts over the floor)
            var piece = ArmourShapes.IsHull(b) ? Held(b, m_way) : (b.Def, b.Orientation);
            if (!(piece is (BlockDef def, MyBlockOrientation pose)))
                return null;
            var sketch = m_site.Sketch(b, def, In(c, layer), pose);
            return Slices.IsSolid(sketch) || Sides.Where(d => OverOf(c.Next(d)) is Over over && over != Over.Wall).All(d => sketch.Seals(In(c, layer), d)) ? piece : null;
        }

        bool IsLayer(Vector3I c) => Ahead(c) >= 1 && Ahead(c) <= m_by;
        HashSet<int> m_sealed;
        /// <summary>Air that space didn't reach: a sealed room's, or a dead space's.</summary>
        bool IsTight(int? air) => air is int a && (Slices.IsDead(a) || (m_sealed = m_sealed ?? new HashSet<int>(m_air.Rooms.Where(r => r.Sealed).Select(r => r.Compartment))).Contains(a));
        /// <summary>A cell of the new hull has the new deck's air, or such air.</summary>
        bool IsHeld(Vector3I c) => IsLayer(c) ? OverOf(c) is Over over && over != Over.Wall : IsTight(m_slices.AirAt(Ahead(c) > 0 ? In(c, -m_by) : c));
        /// <summary>The top deck has a sealed room, so the new one is to be sealed too.</summary>
        bool IsSealed => m_air.Rooms.Any(r => r.Sealed && r.Cells.Any(c => Ahead(c) == 0));

        /// <summary>Closes what would let the new deck's air out, or that of the rooms at the cut: a piece of armour that isn't tight, a cell the wall doesn't fill, or else the cell the air is in.</summary>
        /// <returns>Whether there was anything to close.</returns>
        bool CloseDeck()
        {
            int before = m_walls;
            var cells = Written().Main.Cells;
            var open = new HashSet<Vector3I>(Vector3I.Comparer);
            var vacated = Vacated().Where(c => !cells.ContainsKey(c)).Set();
            foreach (var c in m_columns.Where(c => c.Value != Over.Wall).SelectMany(c => Enumerable.Range(1, m_by).Select(i => In(c.Key, i)))
                .Concat(m_air.RoomOf.Keys.Where(c => Ahead(c) == 0 || Ahead(c) == 1).Where(c => IsTight(m_slices.AirAt(c))).Select(c => Ahead(c) > 0 ? On(c) : c)).Concat(vacated))
                foreach (var n in Cells.Around.Where(d => Air.Passes(cells, c, d)).Select(d => c.Next(d)).Where(n => !IsHeld(n) && !vacated.Contains(n)))
                    open.Add(!vacated.Contains(c) && (cells.TryGetValue(n, out var b) ? ArmourShapes.IsHull(b) : IsLayer(n)) ? n : c);
            foreach (var c in open.Sorted())
                Close(c, cells);
            return m_walls > before;
        }

        /// <summary>The new deck's cells of room.</summary>
        HashSet<Vector3I> DeckCells => m_columns.Where(c => c.Value == Over.Inside).Select(c => In(c.Key, m_by)).Where(c => !Model.Main.Cells.TryGetValue(c, out var b) || !Slices.IsSolid(b)).Set();

        /// <summary>What's wrong with the new deck itself.</summary>
        List<string> DeckFaults()
        {
            Renew();
            var room = Cells.Parts(DeckCells).OrderByDescending(p => p.Count).FirstOrDefault();
            if (room == null || room.Count < DeckLeast)
                return new List<string> { "the new deck has no room" };
            var leak = room.Where(m_new.Air.Space.Contains).Take(1).ToList();
            if (leak.Count > 0 && IsSealed)
                return new List<string> { "the new deck is open to space" + LeakOf(m_new.Air, leak[0]) };
            int got = room.Count(m_new.Walk.Reached.Contains);
            return got >= Math.Max(DeckLeast, DeckReached * room.Count) ? new List<string>() : new List<string> { "people get to " + got + " of the new deck's " + room.Count + " cells by " + m_wayUp.Note };
        }

        // the zones of a deck that are walled in, and the floor a kind wants at least
        static readonly HashSet<string> Private = new HashSet<string> { "quarters" };
        static readonly Dictionary<string, int> s_deckFloors = new Dictionary<string, int> { ["quarters"] = 6, ["galley"] = 3, ["mess hall"] = 12 };
        static int DeckFloorOf(string zone) => s_deckFloors.TryGetValue(zone, out int cells) ? cells : 3;

        /// <summary>
        /// Makes the new deck's rooms along its length: the walled ones from the end that's widest, and farthest from the way up, never over
        /// a landing or the edge of a tall room; then the open ones, the last of which takes the rest. What came of it that shouldn't have,
        /// each in a line.
        /// </summary>
        List<string> DeckRooms()
        {
            var forward = m_design.Frame.Forward;
            int StationOf(Vector3I c) => Frame.Along(c, forward);
            var ways = m_wayUp.Blocks.Select(b => b.at).Concat(m_wayUp.Holes).Select(InSlice).Set();
            var floor = Cells.Parts(DeckCells.Where(c => IsLived(c) && m_new.Walk.Reached.Contains(c)).Set()).OrderByDescending(p => p.Count).First();
            var kept = new HashSet<int>(floor.Where(c => Sides.Select(d => c.Next(d)).Append(c).Any(n => ways.Contains(InSlice(n)) || OverOf(n) == Over.Tall)).Select(StationOf));
            var rows = floor.GroupBy(StationOf).OrderBy(r => r.Key).Select(r => (station: r.Key, cells: r.Set())).ToList();
            var walled = m_request.DeckZones.Where(Private.Contains).ToList();
            var opened = m_request.DeckZones.Where(z => !Private.Contains(z)).ToList();

            // each walled zone's rows from one end on: its floor, and one more for its wall
            List<(string label, int first, int wall)> From(List<(int station, HashSet<Vector3I> cells)> order)
            {
                var got = new List<(string, int, int)>();
                int i = 0;
                foreach (string z in walled)
                {
                    int first = i;
                    for (int cells = 0; cells < DeckFloorOf(z); cells += order[i++].cells.Count)
                        if (i >= order.Count - 1 || kept.Contains(order[i].station))
                            return null;
                    if (kept.Contains(order[i].station))
                        return null;
                    got.Add((z, first, i++));
                }
                return got;
            }
            double WidthOf((List<(int station, HashSet<Vector3I> cells)> order, List<(string label, int first, int wall)> zones) o) => o.zones.Count == 0 ? 0 : o.zones.Average(z => o.order.Skip(z.first).Take(z.wall - z.first).Average(r => r.cells.Count));
            double way = kept.Count == 0 ? 0 : kept.Average();
            var (order, zones) = new[] { rows, rows.AsEnumerable().Reverse().ToList() }.Select(o => (order: o, zones: From(o))).Where(o => o.zones != null)
                .OrderByDescending(WidthOf).ThenByDescending(o => Math.Abs(o.order[0].station - way)).FirstOrDefault();
            if (order == null)
                return new List<string> { "neither end of the new deck has the floor for its " + string.Join(" and ", walled) + ", clear of the way up" };
            foreach (var z in zones)
                if (WallOff(Cells.Parts(order[z.wall].cells), c => StationOf(c) == order[z.wall].station && Ahead(c) >= 1, forward, z.label) is string why)
                    return new List<string> { why };
            var made = new List<(string label, HashSet<Vector3I> cells)>();
            if (zones.Count > 0)
            {
                if (!Settle())
                    return Loose;
                var faults = Faults();
                if (faults.Count > 0)
                    return faults;
                Renew();
                int on = order[order.Count - 1].station >= order[0].station ? 1 : -1;
                // (a door's own cell is of the air on one side of it)
                var walls = new HashSet<int>(zones.Select(z => order[z.wall].station));
                foreach (var z in zones)
                {
                    var cells = order.Skip(z.first).Take(z.wall - z.first).SelectMany(r => r.cells).Set();
                    int from = z.first == 0 ? int.MinValue : on * order[z.first - 1].station, to = on * order[z.wall].station;
                    if (ClosedOff(z.label, cells, c => Ahead(c) >= 1 && (walls.Contains(StationOf(c)) || on * StationOf(c) > from && on * StationOf(c) < to), out _) is string why)
                        return new List<string> { why };
                    made.Add((z.label, cells));
                }
            }
            int next = zones.Count == 0 ? 0 : zones.Last().wall + 1;
            for (int i = 0; i < opened.Count; i++)
            {
                var cells = new HashSet<Vector3I>(Vector3I.Comparer);
                for (; next < order.Count && (i == opened.Count - 1 || cells.Count < DeckFloorOf(opened[i])); next++)
                    cells.UnionWith(order[next].cells);
                if (cells.Count == 0)
                    return new List<string> { "the new deck has no floor left for the " + opened[i] };
                made.Add((opened[i], cells));
            }
            Model.Zoned = Model.Zoned.Concat(made).ToList();
            Note += "; its rooms: " + string.Join(", ", made.Select(z => z.label + " (" + z.cells.Count + " cells" + (Private.Contains(z.label) ? ", walled in" : "") + ")"));
            return new List<string>();
        }
    }
}
