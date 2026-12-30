using System;
using System.Collections.Generic;
using System.Linq;
using Havok;
using Sandbox.Definitions;
using Sandbox.Engine.Physics;
using Sandbox.Game;
using Sandbox.Game.Entities.Character;
using SEGenerator.Blueprints;
using VRage.Game.Components;
using VRage.Game.Entity.UseObject;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// Where a character can walk on the main grid, from its flying seats, its doors to the outside and its spawn points: the game's own
    /// character in the game's own physics, every door open. It's tried at places a stride apart: it stands where it fits and wouldn't a
    /// little lower, and steps to a place beside no steeper than the game lets it climb, so stairs, ramps and the walkways built into
    /// machines need no rules. Ladders join the floors they pass.
    /// </summary>
    public sealed class Walk
    {
        const double Stride = 0.25, Rise = 0.125;               // metres between places, across and up
        const float Touch = 0.05f;                              // metres it's lifted, so that the floor it stands on doesn't touch it
        const double EyeHeight = 1.6;

        // used in person, not through a terminal or a conveyor
        static readonly HashSet<string> InPerson = new HashSet<string> { "cockpits and seats", "beds and cryo", "medical", "survival kits", "button panels",
            "food processors", "kitchen", "food dispensers", "desks", "couches", "bathrooms", "entertainment", "inset storage", "command furniture",
            "control and access panels", "farms", "planters" };

        public readonly Grid Grid;
        /// <summary>The cells it stands in, any part of it.</summary>
        public readonly HashSet<Vector3I> Reached = new HashSet<Vector3I>(Vector3I.Comparer);
        /// <summary>The blocks used in person (those the game gives something to use), and how near their use point its eyes come with nothing between (metres); infinite when they never do.</summary>
        public readonly Dictionary<Block, double> Uses = new Dictionary<Block, double>();
        public readonly int Starts, Ladders;
        /// <summary>Every place it stands, in places along right, up and forward from the grid's origin.</summary>
        readonly HashSet<Vector3I> m_stood = new HashSet<Vector3I>(Vector3I.Comparer);

        /// <summary>The blocks it can use, and some of the places it uses each from: its eyes there and what it reaches for, in the grid's metres.</summary>
        internal readonly Dictionary<Block, List<(Vector3I place, Vector3D eyes, Vector3D point)>> Ways = new Dictionary<Block, List<(Vector3I, Vector3D, Vector3D)>>();
        /// <summary>The empty cells a ladder leads into, over its top and under its foot.</summary>
        internal readonly HashSet<Vector3I> LadderEnds = new HashSet<Vector3I>(Vector3I.Comparer);
        const int WaysKept = 12;
        readonly List<Vector3I> m_from = new List<Vector3I>();
        readonly Dictionary<Vector3I, List<Vector3I>> m_columns;

        readonly Scene m_scene;
        readonly Vector3I m_right, m_up, m_forward;
        readonly Vector3I m_low, m_high;                        // the bounds, in places
        readonly HkShape m_shape;
        readonly float m_middle, m_radius;                      // its middle over its feet; half its width
        readonly int m_climb;                                   // places up or down in one step
        readonly Quaternion m_turn;
        readonly MatrixD m_world;
        readonly Dictionary<Vector3I, bool> m_fits = new Dictionary<Vector3I, bool>(Vector3I.Comparer);
        readonly List<HkBodyCollision> m_hits = new List<HkBodyCollision>();
        readonly HashSet<Vector3I> m_solid;

        public Walk(Model model, Frame frame, Air air, Scene scene)
        {
            Grid = model.Main;
            m_scene = scene;
            m_right = Base6Directions.GetIntVector(frame.Right);
            m_up = Base6Directions.GetIntVector(frame.Up);
            m_forward = Base6Directions.GetIntVector(frame.Forward);
            m_solid = Grid.Blocks.Where(b => b.Def == null).SelectMany(b => b.Cells()).Set();
            Vector3I a = Along(Grid.Min), b0 = Along(Grid.Max);
            m_low = PlaceAt(Vector3I.Min(a, b0) - 1);
            m_high = PlaceAt(Vector3I.Max(a, b0) + 2);

            // as MyCharacter.InitCharacterPhysics makes it
            var body = MyDefinitionManager.Static.Characters.First(c => c.Name == "Default_Astronaut");
            float width = body.CharacterCollisionWidth * body.CharacterCollisionScale;
            float height = body.CharacterCollisionHeight - width - 2 * MyPerGameSettings.PhysicsConvexRadius - 0.03f;
            m_shape = MyCharacterProxy.CreateCharacterShape(height, width, height + body.CharacterHeadHeight, body.CharacterHeadSize * body.CharacterCollisionScale, 0, 0,
                -1.5f * MyPerGameSettings.PhysicsConvexRadius);
            m_middle = body.CharacterCollisionHeight / 2;
            m_radius = width / 2;
            m_climb = (int)Math.Ceiling(Math.Tan(MathHelper.ToRadians(body.MaxSlope)) * Stride / Rise);
            m_world = scene.MainGrid.WorldMatrix;
            m_turn = Quaternion.CreateFromRotationMatrix(MatrixD.CreateWorld(Vector3D.Zero, Vector3D.TransformNormal(new Vector3D(m_forward), m_world), Vector3D.TransformNormal(new Vector3D(m_up), m_world)));
            try
            {
                m_columns = LadderColumns();
                Ladders = m_columns.Select(c => c.Value).Distinct().Count();
                var starts = StartsOf(air).ToList();
                Starts = starts.Count;
                Flood(starts, m_columns);
                FindUses();
            }
            finally
            {
                m_shape.RemoveReference();
            }
        }

        /// <summary>The share of a room's cells it stands in.</summary>
        public double ShareOf(Room room) => (double)room.Cells.Count(Reached.Contains) / room.Cells.Count;

        Vector3I Along(Vector3I cell) => new Vector3I(Vector3I.Dot(cell, m_right), Vector3I.Dot(cell, m_up), Vector3I.Dot(cell, m_forward));
        int PerCell => (int)Math.Round(Grid.CellSize / Stride);
        int RisePerCell => (int)Math.Round(Grid.CellSize / Rise);
        /// <summary>A cell's first place (its least corner along right, up and forward).</summary>
        Vector3I PlaceAt(Vector3I along) => new Vector3I(along.X * PerCell, along.Y * RisePerCell, along.Z * PerCell);

        static int Floor(int a, int b) => a >= 0 ? a / b : -((b - 1 - a) / b);

        internal Vector3I CellOf(Vector3I place)
        {
            int r = Floor(place.X, PerCell), u = Floor(place.Y, RisePerCell), f = Floor(place.Z, PerCell);
            return m_right * r + m_up * u + m_forward * f;
        }

        internal IReadOnlyCollection<Vector3I> Places => m_stood;
        internal double Height => 2 * m_middle;
        /// <summary>The room it takes up at a place, in the grid's metres: a capsule from its feet to its head.</summary>
        internal Vector3D EyesAt(Vector3I p) => FeetAt(p) + new Vector3D(m_up) * EyeHeight;
        internal (Vector3D from, Vector3D to, double radius) BodyAt(Vector3I p)
        {
            var feet = FeetAt(p);
            var up = new Vector3D(m_up);
            return (feet + up * m_radius, feet + up * (Height - m_radius), m_radius);
        }

        // {places: whether each is reached from where it starts, through them alone}
        readonly System.Runtime.CompilerServices.ConditionalWeakTable<HashSet<Vector3I>, object> m_whole = new System.Runtime.CompilerServices.ConditionalWeakTable<HashSet<Vector3I>, object>();

        /// <summary>What it still reaches of the places it stood in, once some are taken.</summary>
        internal HashSet<Vector3I> Again(HashSet<Vector3I> places, HashSet<Vector3I> taken)
        {
            bool isWhole = (bool)m_whole.GetValue(places, all => Walked(all, new HashSet<Vector3I>()).Count == all.Count);
            HashSet<Vector3I> left;
            if (isWhole && IsRoundAbout(places, taken))
            {
                left = new HashSet<Vector3I>(places, Vector3I.Comparer);
                left.ExceptWith(taken);
            }
            else
                left = Walked(places, taken);
            m_whole.Add(left, true);
            return left;
        }

        /// <summary>
        /// Whether one gets round the places taken close by: from each place beside them to every other, so that nothing beyond is cut off either. False
        /// where that isn't sure, as it starts in one, or climbs a ladder there.
        /// </summary>
        bool IsRoundAbout(HashSet<Vector3I> places, HashSet<Vector3I> taken)
        {
            const int Most = 20000;                             // places looked at: past that, all of them may as well be
            if (m_from.Any(taken.Contains) || taken.Any(p => m_columns.ContainsKey(CellOf(p))))
                return false;
            IEnumerable<Vector3I> Beside(Vector3I p)
            {
                for (int dy = -m_climb; dy <= m_climb; dy++)
                {
                    yield return p + new Vector3I(1, dy, 0);
                    yield return p + new Vector3I(-1, dy, 0);
                    yield return p + new Vector3I(0, dy, 1);
                    yield return p + new Vector3I(0, dy, -1);
                }
            }
            bool IsLeft(Vector3I p) => places.Contains(p) && !taken.Contains(p);
            var edge = new HashSet<Vector3I>(taken.SelectMany(Beside).Where(IsLeft), Vector3I.Comparer);
            if (edge.Count == 0)
                return false;
            var first = edge.First();
            var seen = new HashSet<Vector3I>(Vector3I.Comparer) { first };
            var todo = new Queue<Vector3I>(seen);
            edge.Remove(first);
            while (todo.Count > 0 && edge.Count > 0 && seen.Count < Most)
                foreach (var n in Beside(todo.Dequeue()))
                    if (IsLeft(n) && seen.Add(n))
                    {
                        edge.Remove(n);
                        todo.Enqueue(n);
                    }
            return edge.Count == 0;
        }

        HashSet<Vector3I> Walked(HashSet<Vector3I> places, HashSet<Vector3I> taken)
        {
            var left = new HashSet<Vector3I>(Vector3I.Comparer);
            var todo = new Queue<Vector3I>();
            void Reach(Vector3I p)
            {
                if (places.Contains(p) && !taken.Contains(p) && left.Add(p))
                    todo.Enqueue(p);
            }
            m_from.ForEach(Reach);
            var byCell = m_columns.Count == 0 ? null : places.Where(p => m_columns.ContainsKey(CellOf(p))).ToLookup(CellOf, Vector3I.Comparer);
            var climbed = new HashSet<Vector3I>(Vector3I.Comparer);
            while (todo.Count > 0)
            {
                var p = todo.Dequeue();
                for (int dy = -m_climb; dy <= m_climb; dy++)
                {
                    Reach(p + new Vector3I(1, dy, 0));
                    Reach(p + new Vector3I(-1, dy, 0));
                    Reach(p + new Vector3I(0, dy, 1));
                    Reach(p + new Vector3I(0, dy, -1));
                }
                if (byCell != null && m_columns.TryGetValue(CellOf(p), out var column))
                    foreach (var c in column.Where(climbed.Add))
                        foreach (var q in byCell[c])
                            Reach(q);
            }
            return left;
        }

        /// <summary>Whether it stands in a cell right before one of its sides, in the middle: where one goes through a door there.</summary>
        internal bool StandsBefore(Vector3I cell, Direction side)
        {
            const double Near = 0.75, Beside = 0.5;             // metres from that side, and from its middle
            var on = Base6Directions.GetIntVector(side);
            var way = Along(on);
            var first = PlaceAt(Along(cell));
            double half = Grid.CellSize / 2.0;
            for (int x = 0; x < PerCell; x++)
                for (int z = 0; z < PerCell; z++)
                {
                    double right = (x + 0.5) * Stride - half, ahead = (z + 0.5) * Stride - half;
                    double to = right * way.X + ahead * way.Z, off = right * way.Z - ahead * way.X;
                    if (half - to <= Near && Math.Abs(off) <= Beside && Enumerable.Range(0, RisePerCell).Any(y => m_stood.Contains(first + new Vector3I(x, y, z))))
                        return true;
                }
            return false;
        }

        /// <summary>Whether it gets from some cells to others without going through a third lot.</summary>
        internal bool Joins(HashSet<Vector3I> from, HashSet<Vector3I> to, HashSet<Vector3I> but)
        {
            var seen = new HashSet<Vector3I>(m_stood.Where(p => from.Contains(CellOf(p))), Vector3I.Comparer);
            var todo = new Queue<Vector3I>(seen);
            var climbed = new HashSet<Vector3I>(Vector3I.Comparer);
            var byCell = m_columns.Count == 0 ? null : m_stood.Where(p => m_columns.ContainsKey(CellOf(p))).ToLookup(CellOf, Vector3I.Comparer);
            void Reach(Vector3I p)
            {
                if (m_stood.Contains(p) && !but.Contains(CellOf(p)) && seen.Add(p))
                    todo.Enqueue(p);
            }
            while (todo.Count > 0)
            {
                var p = todo.Dequeue();
                var cell = CellOf(p);
                if (to.Contains(cell))
                    return true;
                for (int dy = -m_climb; dy <= m_climb; dy++)
                    foreach (var side in new[] { new Vector3I(1, dy, 0), new Vector3I(-1, dy, 0), new Vector3I(0, dy, 1), new Vector3I(0, dy, -1) })
                        Reach(p + side);
                if (m_columns.TryGetValue(cell, out var column))
                    foreach (var q in column.Where(climbed.Add).SelectMany(c => byCell[c]))
                        Reach(q);
            }
            return false;
        }

        /// <summary>A place's feet, in the grid's metres.</summary>
        Vector3D FeetAt(Vector3I p)
        {
            double corner = -Grid.CellSize / 2.0;
            return new Vector3D(m_right) * (corner + (p.X + 0.5) * Stride) + new Vector3D(m_up) * (corner + p.Y * Rise + Touch) + new Vector3D(m_forward) * (corner + (p.Z + 0.5) * Stride);
        }

        bool Fits(Vector3I p)
        {
            if (m_fits.TryGetValue(p, out bool fits))
                return fits;
            if (m_solid.Contains(CellOf(p)))
                return m_fits[p] = false;
            var at = Vector3D.Transform(FeetAt(p) + new Vector3D(m_up) * m_middle, m_world);
            var turn = m_turn;
            m_hits.Clear();
            MyPhysics.GetPenetrationsShape(m_shape, ref at, ref turn, m_hits, MyPhysics.CollisionLayers.CharacterCollisionLayer);
            return m_fits[p] = m_hits.All(h => Scene.IsDoorLeaf(h.GetCollisionEntity()));
        }

        bool Stands(Vector3I p) => Vector3I.Max(p, m_low) == p && Vector3I.Min(p, m_high) == p && Fits(p) && !Fits(p + new Vector3I(0, -1, 0));

        IEnumerable<Vector3I> StandsIn(Vector3I cell)
        {
            var first = PlaceAt(Along(cell));
            for (int x = 0; x < PerCell; x++)
                for (int z = 0; z < PerCell; z++)
                    for (int y = 0; y < RisePerCell; y++)
                        if (Stands(first + new Vector3I(x, y, z)))
                            yield return first + new Vector3I(x, y, z);
        }

        /// <summary>Whether a character gets from a cell to the next: no face between holds air, a door's aside.</summary>
        bool Open(Vector3I cell, Direction d)
        {
            var next = cell.Next(d);
            Grid.Cells.TryGetValue(cell, out var a);
            Grid.Cells.TryGetValue(next, out var b);
            return a != null && a == b || !(a != null && !a.IsDoor && a.Seals(cell, d)) && !(b != null && !b.IsDoor && b.Seals(next, Base6Directions.GetFlippedDirection(d)));
        }

        IEnumerable<Direction> Sides => Cells.Around.Where(d => Vector3I.Dot(Base6Directions.GetIntVector(d), m_up) == 0);

        /// <summary>{cell: its ladder}: the ladders' cells and those beside them, from the one below its foot (a character takes a ladder overhead) to the one over its top.</summary>
        Dictionary<Vector3I, List<Vector3I>> LadderColumns()
        {
            var up = Base6Directions.GetDirection(m_up);
            var down = Base6Directions.GetFlippedDirection(up);
            var rungs = Grid.Blocks.Where(b => b.Type == "Ladder2" || b.Subtype.Contains("Ladder")).SelectMany(b => b.Cells()).Set();
            var at = new Dictionary<Vector3I, List<Vector3I>>(Vector3I.Comparer);
            foreach (var foot in rungs.Where(c => !rungs.Contains(c.Next(down))))
            {
                var column = new List<Vector3I> { foot };
                while (rungs.Contains(column[column.Count - 1].Next(up)))
                    column.Add(column[column.Count - 1].Next(up));
                if (Open(column[column.Count - 1], up))
                    column.Add(column[column.Count - 1].Next(up));
                if (Open(foot, down))
                    column.Insert(0, foot.Next(down));
                LadderEnds.UnionWith(column.Where(c => !Grid.Cells.ContainsKey(c)));
                var cells = column.SelectMany(c => new[] { c }.Concat(Sides.Where(d => Open(c, d)).Select(d => c.Next(d)))).Distinct().ToList();
                foreach (var c in cells)
                    at[c] = at.TryGetValue(c, out var other) ? other.Union(cells).ToList() : cells;
            }
            return at;
        }

        /// <summary>The cells it comes from: the seats that fly the design, the doors that lead outside, and beside the spawn points.</summary>
        IEnumerable<Vector3I> StartsOf(Air air)
        {
            foreach (var b in Grid.Blocks)
            {
                bool entrance = air.Doors.TryGetValue(b, out var rooms) && rooms.Any(r => r < 0 || !air.Rooms[r].Sealed);
                bool spawn = b.Type == "MedicalRoom" || b.Type == "SurvivalKit";
                if (b.IsHelm || entrance || spawn)
                    foreach (var c in b.Cells())
                    {
                        yield return c;
                        if (b.IsHelm || spawn)
                            foreach (var d in Sides.Where(d => Open(c, d)))
                                yield return c.Next(d);
                    }
            }
        }

        void Flood(IEnumerable<Vector3I> starts, Dictionary<Vector3I, List<Vector3I>> ladders)
        {
            var todo = new Queue<Vector3I>();
            void Reach(Vector3I p)
            {
                if (m_stood.Add(p))
                    todo.Enqueue(p);
            }
            m_from.AddRange(starts.Distinct().SelectMany(StandsIn));
            m_from.ForEach(Reach);
            HashSet<Vector3I> tried = new HashSet<Vector3I>(Vector3I.Comparer), climbed = new HashSet<Vector3I>(Vector3I.Comparer);
            while (todo.Count > 0)
            {
                var p = todo.Dequeue();
                foreach (var side in new[] { new Vector3I(1, 0, 0), new Vector3I(-1, 0, 0), new Vector3I(0, 0, 1), new Vector3I(0, 0, -1) })
                    for (int dy = -m_climb; dy <= m_climb; dy++)
                        if (Stands(p + side + new Vector3I(0, dy, 0)))
                            Reach(p + side + new Vector3I(0, dy, 0));
                int wide = (int)(m_radius / Stride);
                foreach (var part in new[] { new Vector3I(wide, 0, 0), new Vector3I(-wide, 0, 0), new Vector3I(0, 0, wide), new Vector3I(0, 0, -wide) })
                    Reached.Add(CellOf(p + part));
                var cell = CellOf(p);
                Reached.Add(cell);
                if (tried.Add(cell) && ladders.TryGetValue(cell, out var column))
                    foreach (var q in column.Where(climbed.Add).SelectMany(StandsIn))
                        Reach(q);
            }
        }

        void FindUses()
        {
            double farthest = VRage.Game.MyConstants.DEFAULT_INTERACTIVE_DISTANCE;
            var byCell = m_stood.GroupBy(CellOf, Vector3I.Comparer).ToDictionary(g => g.Key, g => g.ToList(), Vector3I.Comparer);
            int near = (int)Math.Ceiling(farthest / Grid.CellSize);
            var hits = new List<MyPhysics.HitInfo>();
            foreach (var b in Grid.Blocks.Where(b => InPerson.Contains(b.Family) && b.Type != "CubeBlock" && b.Type != "OxygenFarm" && b.Def != null))
            {
                double best = double.PositiveInfinity;
                var live = m_scene.Of(b);
                var points = new List<IMyUseObject>();
                live?.Components.Get<MyUseObjectsComponentBase>()?.GetInteractiveObjects(points);
                if (live != null && points.Count == 0)
                    continue;                                   // (only for show, as planters are)
                foreach (var point in points)
                {
                    var target = point.ActivationMatrix.Translation;
                    double reach = Math.Min(farthest, point.InteractiveDistance);
                    var from = new List<(double, Vector3D, Vector3I)>();
                    Vector3I low = b.Min - near, high = b.Max + near;
                    for (var it = new Vector3I_RangeIterator(ref low, ref high); it.IsValid(); it.MoveNext())
                        if (byCell.TryGetValue(it.Current, out var places))
                            foreach (var p in places)
                            {
                                var eyes = Vector3D.Transform(FeetAt(p) + new Vector3D(m_up) * EyeHeight, m_world);
                                double away = Vector3D.Distance(eyes, target);
                                if (away <= reach)
                                    from.Add((away, eyes, p));
                            }
                    int kept = 0;
                    foreach (var (away, eyes, place) in from.OrderBy(f => f.Item1))
                    {
                        // the first thing in the way but for doors, which open
                        hits.Clear();
                        MyPhysics.CastRay(eyes, target, hits, MyPhysics.CollisionLayers.CharacterCollisionLayer);
                        var first = hits.Where(h => !Scene.IsDoorLeaf(h.HkHitInfo.GetHitEntity())).OrderBy(h => Vector3D.DistanceSquared(h.Position, eyes)).Take(1).ToList();
                        if (first.Count > 0 && !IsIts(first[0], live, away, eyes))
                            continue;
                        best = Math.Min(best, away);
                        if (!Ways.TryGetValue(b, out var ways))
                            Ways[b] = ways = new List<(Vector3I, Vector3D, Vector3D)>();
                        var home = MatrixD.Invert(m_world);
                        ways.Add((place, Vector3D.Transform(eyes, home), Vector3D.Transform(target, home)));
                        if (++kept == WaysKept)
                            break;
                    }
                }
                Uses[b] = best;
            }
        }

        /// <summary>Whether a ray stopped at the block itself.</summary>
        bool IsIts(MyPhysics.HitInfo hit, VRage.Game.Entity.MyEntity block, double away, Vector3D from)
        {
            if (hit.HkHitInfo.GetHitEntity() == block)
                return true;
            var inside = Vector3D.Transform(hit.Position + Vector3D.Normalize(hit.Position - from) * 0.05, MatrixD.Invert(m_world)) / Grid.CellSize;
            return Grid.Cells.TryGetValue(Vector3I.Round((Vector3)inside), out var at) && m_scene.Of(at) == block;
        }
    }
}
