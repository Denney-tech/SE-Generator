using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRage.Game;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>
    /// Builds a room onto a face of the hull, on a level people walk: a wall block beside them becomes the design's own door, a way is cut
    /// on through a thicker hull, and armour closes the room outside, its edges sloped as the hull's are. It keeps clear of what works out there.
    /// An airlock has a second door, and may be cut into the hull instead. Of the best places the first is taken that people reach, that
    /// holds its air and that leaves the design as it was.
    /// </summary>
    sealed partial class Compartments
    {
        const int Tries = 4;                    // places built and looked at before giving up
        const int Height = 1;                   // cells
        const int Beside = 4;                   // cells from a room that the hull it takes its paint from is
        const int PassageMost = 3;              // cells of hull a way in is cut through
        // an airlock in the hull: how thick a hull it's cut through, the hull cleared before its outer door, and the slopes made cubes to seal it
        const int RunMost = 6, ClearMost = 2, SquareMost = 4;
        static readonly (int, int)[] s_shapes = { (1, 1), (1, 2), (2, 2), (2, 3), (3, 3), (2, 4), (3, 4), (2, 5), (4, 4), (3, 5), (3, 6), (4, 5), (4, 6), (5, 6), (6, 6), (6, 7), (7, 7), (7, 8), (8, 8) };
        static readonly HashSet<string> s_level = new HashSet<string> { "catwalks", "corridors and passages", "passages", "floors and structural" };       // walked in, with a level floor

        sealed class Room
        {
            public Vector3I Door;
            public Direction Way;
            public string Side, Zone;
            public int Depth, Span;
            public double Score;
            public bool IsSpare;
            /// <summary>Its air; the cells cut through the hull to it; the armour round it.</summary>
            public List<Vector3I> Cells = new List<Vector3I>(), Passage = new List<Vector3I>(), Shell = new List<Vector3I>();
            /// <summary>An airlock's other door; the hull cleared before that, and its slopes that are made cubes.</summary>
            public Vector3I? Outer;
            public List<Vector3I> Clear = new List<Vector3I>(), Square = new List<Vector3I>();
        }

        readonly LockRequest m_locks;
        readonly Stretched m_hull;
        readonly GrowRequest m_request;
        readonly string m_zone;
        readonly Design m_design;
        readonly Site m_site;
        readonly Direction m_up;
        readonly Dictionary<Vector3I, string> m_kept;
        readonly HashSet<Vector3I> m_volume;
        readonly Tally<string> m_why = new Tally<string>();
        readonly (int axis, double plane) m_mirror;
        readonly List<Block> m_armour;

        /// <param name="zone">What it's for, where the request doesn't say.</param>
        public Compartments(Stretched hull, GrowRequest request, string zone, LockRequest locks)
        {
            m_locks = locks;
            m_hull = hull;
            m_request = request;
            m_zone = request.Zone ?? zone;
            m_design = new Design(hull.Model);
            m_site = new Site(new Build(hull.Model), hull.Model.Main);
            m_up = m_design.Frame.Up;
            m_volume = m_design.Air.Envelope.Volume;
            m_kept = KeepOut.Of(m_site, m_design);
            int side = Enumerable.Range(0, 3).First(i => Base6Directions.GetIntVector(m_design.Frame.Right)[i] != 0);
            m_mirror = (side, m_design.PlaneOf(side));
            m_armour = hull.Model.Main.Blocks.Where(b => ArmourShapes.IsHull(b) && b.Extent == Vector3I.One).ToList();
            var skin = m_armour.Where(b => m_design.Air.Envelope.Skin.Contains(b.Min)).ToList();
            if (skin.Count > 0)
                m_armour = skin;
            m_style = new HullStyle(hull.Model.Main.Cells, m_design.Air.Envelope);
            m_isPlain = request.IsPlain || request.IsCut;
        }

        Block At(Vector3I c) => m_site.Cells.TryGetValue(c, out var b) ? b : null;
        bool IsWall(Vector3I c) => At(c) is Block b && Targets.IsWall(b);
        string KeptFor(Vector3I c) => m_kept.TryGetValue(c, out string why) ? why : m_site.FlamesIn(c).Count > 0 ? "a thruster's flame" : null;
        bool IsOpen(Vector3I c) => At(c) == null && !m_volume.Contains(c);

        /// <summary>Builds the room.</summary>
        public void Make()
        {
            if (!m_site.Grid.Large)
                throw new UserError(m_request + ": rooms are built onto large grids only, as people don't walk in a small one");
            if (m_armour.Count == 0)
                throw new UserError(m_request + ": the design has no armour to build it of");
            bool mirrors = !m_request.IsCut && (m_request.Mirrored ?? m_design.Judging.Symmetry[m_mirror.axis].Mirrored);
            var groups = new List<List<Room>>();
            foreach (var r in (m_request.IsCut ? InHull() : Outside()).Where(r => m_request.Side == "auto" || r.Side == m_request.Side).OrderByDescending(r => IsAirtight(r) ? 1 : 0).ThenByDescending(r => r.Score).ThenBy(r => r.Door.X).ThenBy(r => r.Door.Y).ThenBy(r => r.Door.Z))
            {
                r.Zone = m_zone;
                if (!mirrors)
                    groups.Add(new List<Room> { r });
                else if (r.Side == "fore" || r.Side == "aft")
                {
                    if (Math.Abs((r.Cells.Min(c => c[m_mirror.axis]) + r.Cells.Max(c => c[m_mirror.axis])) / 2.0 - m_mirror.plane) < 0.01)
                        groups.Add(new List<Room> { r });
                }
                else if (TwinOf(r) is Room twin)
                    groups.Add(new List<Room> { r, twin });
            }
            if (groups.Count == 0)
                throw new UserError(m_request + ": " + (m_request.IsCut ? "no place in the hull takes an airlock: beside the walk it needs a wall block, two cells of hull or more behind it in a line that opens onto clear space, and a cell beside that for a vent"
                    : "no place on the hull takes one" + (mirrors ? " in mirrored pairs, or fore or aft on the mirror's plane" : "")) + (m_why.Ranked.Any() ? ": " + string.Join("; ", m_why.Ranked.Take(5).Select(w => w.Value + " x " + w.Key)) : ""));
            var tried = new List<string>();
            var doors = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var group in groups.Where(g => doors.Add(g[0].Door)).Take(Tries))         // (another shape at a door would meet the same)
            {
                string fault = null, styled = null;
                foreach (bool plain in m_request.IsPlain || m_request.IsCut ? new[] { true } : new[] { false, true })
                {
                    m_isPlain = plain;
                    fault = Build(group, turned: false);
                    if (fault == Leaks)                                 // (some doors' leaves stand at one side of their cell, and leave the cell to the other)
                        fault = Build(group, turned: true);
                    if (fault == null)
                    {
                        if (styled != null)
                            m_hull.Notes.Add("warning: " + m_request + ": built as a plain box, as finished like the hull " + styled);
                        return;
                    }
                    styled = fault;
                    if (!m_hasFoot)
                        break;                                          // (paint is all it would do without)
                }
                tried.Add(group[0].Side + " at " + group[0].Door + ": " + fault);
            }
            throw new UserError(m_request + ": none of the best places leaves the design as it was:\n  " + string.Join("\n  ", tried));
        }

        /// <summary>The room an airlock leads out of holds air: else it keeps none in. Other rooms do well anywhere.</summary>
        bool IsAirtight(Room r) => !m_request.IsAirlock || m_design.Air.RoomOf.TryGetValue(r.Door.Next(Base6Directions.GetFlippedDirection(r.Way)), out int i) && m_design.Air.Rooms[i].Sealed;

        /// <summary>The wall blocks beside people on a level floor, that a door may take the place of.</summary>
        IEnumerable<(Vector3I door, Direction way, string side)> Doors()
        {
            var frame = m_design.Frame;
            var sides = new[] { (frame.Right, "starboard"), (Base6Directions.GetFlippedDirection(frame.Right), "port"), (frame.Forward, "fore"), (Base6Directions.GetFlippedDirection(frame.Forward), "aft") };
            var down = Base6Directions.GetFlippedDirection(m_up);
            foreach (var w in m_design.Walk.Reached.Where(m_design.Air.RoomOf.ContainsKey).Sorted())
            {
                if (At(w) is Block here ? !s_level.Contains(here.Family) : At(w.Next(down)) == null)
                {
                    m_why.Add("people don't stand on a level floor");
                    continue;
                }
                foreach (var (way, side) in sides)
                    if (IsWall(w.Next(way)) && !m_design.Walk.StandsBefore(w, way))
                        m_why.Add("something before the wall, where one would go through");
                    else if (IsWall(w.Next(way)))
                        yield return (w.Next(way), way, side);
                    else
                        m_why.Add("no wall block beside the walk");
            }
        }

        double Midship(Vector3I c) => Math.Abs(Frame.Along(c, m_design.Frame.Forward) - (Frame.Along(m_site.Grid.Min, m_design.Frame.Forward) + Frame.Along(m_site.Grid.Max, m_design.Frame.Forward)) / 2.0);

        /// <summary>The rooms that go outside: those that lie snug against the hull, stand out of its bounds little and are near midship score best.</summary>
        IEnumerable<Room> Outside()
        {
            var shapes = s_shapes.SelectMany(s => new[] { s, (s.Item2, s.Item1) }).Distinct().Where(s => s.Item1 * s.Item2 >= m_request.Floor && s.Item1 * s.Item2 <= 2 * m_request.Floor + 2)
                .Where(s => !m_request.IsAirlock || s.Item1 * (s.Item2 - 1) >= m_locks.Beside).ToList();
            foreach (var (door, way, side) in Doors())
            {
                Vector3I on = Base6Directions.GetIntVector(way), up = Base6Directions.GetIntVector(m_up), along = Base6Directions.GetIntVector(Base6Directions.GetCross(way, m_up));
                var passage = new List<Vector3I>();
                var c = door + on;
                bool isBarred = false;
                for (; !isBarred && !IsOpen(c); c += on)
                {
                    isBarred = passage.Count == PassageMost || !IsWall(c) || new[] { along, -along, up, -up }.Any(n => At(c + n) == null);
                    if (isBarred)
                        m_why.Add(At(c) == null ? "enclosed space behind the wall" : "machines behind the wall, or too thick a hull");
                    else
                        passage.Add(c);
                }
                if (isBarred)
                    continue;
                if (KeptFor(c) is string why)
                {
                    m_why.Add(why);
                    continue;
                }
                foreach (var (depth, span) in shapes)
                    for (int shift = 0; shift < span; shift++)
                    {
                        // (the vent and its tank stand in a line)
                        if (m_request.IsAirlock && m_locks.OwnTank && !(span > 1 && depth >= LockRequest.Row) && Math.Max(shift, span - 1 - shift) < LockRequest.Row)
                            continue;
                        var r = RoomAt(door, passage, on, along, up, depth, span, shift);
                        if (r == null)
                            continue;
                        (r.Way, r.Side, r.Depth, r.Span) = (way, side, depth, span);
                        int proud = r.Cells.Concat(r.Shell).Count(x => !x.IsInsideInclusiveEnd(m_site.Grid.Min, m_site.Grid.Max));
                        r.Score = 2 * r.Shell.Count(x => x.Neighbours().Any(m_site.Cells.ContainsKey)) - proud - 0.5 * Midship(door) - 2 * (depth * span - m_request.Floor) - 3 * passage.Count - 0.5 * r.Square.Count;
                        if (m_request.IsAirlock)
                        {
                            // (in line with the door in)
                            var outer = door + on * (passage.Count + depth + 1);
                            if (!IsOpen(outer + on) || KeptFor(outer + on) != null)
                            {
                                m_why.Add("no clear space before its outer door");
                                continue;
                            }
                            r.Outer = outer;
                            r.Score -= Math.Abs(shift - (span - 1) / 2.0);         // (what works it stands on both sides of the way through)
                        }
                        yield return r;
                    }
            }
        }

        /// <summary>A piece of armour that could be a cube.</summary>
        bool CanSquare(Vector3I c) => At(c) is Block b && ArmourShapes.IsHull(b) && b.Extent == Vector3I.One && b.Hand == null;

        /// <summary>A room against the hull's face; null where something stands, or the hull there wouldn't hold its air.</summary>
        Room RoomAt(Vector3I door, List<Vector3I> passage, Vector3I on, Vector3I along, Vector3I up, int depth, int span, int shift)
        {
            var r = new Room { Door = door, Passage = passage };
            var face = door + on * passage.Count;
            for (int i = 0; i <= depth + 1; i++)
                for (int j = -shift - 1; j <= span - shift; j++)
                    for (int k = -1; k <= Height; k++)
                    {
                        var c = face + on * i + along * j + up * k;
                        if (i == 0 && At(c) != null)
                            continue;                               // (the hull is the wall)
                        if (!IsOpen(c) || KeptFor(c) != null)
                        {
                            m_why.Add(At(c) != null ? "blocks where the room would be" : KeptFor(c) ?? "enclosed space where the room would be");
                            return null;
                        }
                        (i > 0 && i <= depth && j >= -shift && j < span - shift && k >= 0 && k < Height ? r.Cells : r.Shell).Add(c);
                    }
            var own = r.Cells.Concat(passage).Concat(r.Shell).Append(door).Set();
            var gaps = r.Cells.Concat(passage).SelectMany(c => Cells.Around.Where(d => !own.Contains(c.Next(d)) && At(c.Next(d))?.Seals(c.Next(d), Base6Directions.GetFlippedDirection(d)) != true).Select(d => c.Next(d))).Set();
            if (gaps.Count > SquareMost || !gaps.All(CanSquare))
            {
                m_why.Add("the hull round the room doesn't seal");
                return null;
            }
            r.Square = gaps.Sorted().ToList();
            return r;
        }

        /// <summary>A room's image on the other side; null where it can't stand.</summary>
        Room TwinOf(Room r)
        {
            Vector3I M(Vector3I c)
            {
                c[m_mirror.axis] = (int)Math.Round(2 * m_mirror.plane) - c[m_mirror.axis];
                return c;
            }
            var twin = new Room
            {
                Door = M(r.Door), Way = Base6Directions.GetFlippedDirection(r.Way), Side = r.Side == "port" ? "starboard" : "port", Depth = r.Depth, Span = r.Span, IsSpare = !m_request.TwinMatches, Zone = m_request.TwinMatches ? r.Zone : Furniture.Suggested(m_design, r.Zone),
                Cells = r.Cells.Select(M).ToList(), Passage = r.Passage.Select(M).ToList(), Shell = r.Shell.Select(M).ToList(), Square = r.Square.Select(M).ToList(), Outer = r.Outer is Vector3I o && m_request.TwinMatches ? M(o) : (Vector3I?)null,
            };
            var mine = r.Cells.Concat(r.Shell).Set();
            var stands = twin.Cells.Concat(twin.Shell).ToList();
            if (IsWall(twin.Door) && twin.Passage.All(IsWall) && stands.All(c => IsOpen(c) && KeptFor(c) == null && !mine.Contains(c)) && twin.Square.All(CanSquare)
                && !(twin.Outer is Vector3I last && (!IsOpen(last.Next(twin.Way)) || KeptFor(last.Next(twin.Way)) != null)))
                return twin;
            m_why.Add("its image on the other side has no room");
            return null;
        }

        /// <summary>Airlocks cut into the hull: the way through is as deep as the hull seals round it, with cells beside it for what works it.</summary>
        IEnumerable<Room> InHull()
        {
            foreach (var (door, way, side) in Doors())
            {
                var run = new List<Vector3I>();
                var c = door.Next(way);
                for (; run.Count <= RunMost && IsWall(c); c = c.Next(way))
                    run.Add(c);
                if (run.Count < 2 || !IsOpen(c) || KeptFor(c) != null)
                {
                    m_why.Add("the hull behind the wall is too thin, or opens onto nothing clear");
                    continue;
                }
                Room best = null;
                for (int k = run.Count - 1; k > 0 && run.Count - k - 1 <= ClearMost; k--)
                    if (LockAt(door, way, run, k) is Room r)
                    {
                        r.Side = side;
                        if (best == null || r.Score > best.Score)
                            best = r;
                    }
                if (best != null)
                    yield return best;
                else
                    m_why.Add("the hull round the way through doesn't seal, or has no cell beside it to cut");
            }
        }

        /// <summary>An airlock whose way through is the first cells of a run through the hull; null where the hull doesn't seal round it.</summary>
        Room LockAt(Vector3I door, Direction way, List<Vector3I> run, int deep)
        {
            var outer = run[deep];
            var clear = run.Skip(deep + 1).ToList();
            var air = run.Take(deep).Set();
            var square = new HashSet<Vector3I>(Vector3I.Comparer);
            bool IsOf(Vector3I x) => air.Contains(x) || x == door || x == outer;

            // the cells round one that let its air out; null where one of them can't be made a cube
            List<Vector3I> Gaps(Vector3I x)
            {
                var gaps = new List<Vector3I>();
                foreach (var d in Cells.Around)
                {
                    var n = x.Next(d);
                    if (IsOf(n))
                        continue;
                    if (clear.Contains(n) || !(At(n) is Block b))
                        return null;
                    if (b.Seals(n, Base6Directions.GetFlippedDirection(d)))
                        continue;
                    if (!CanSquare(n))
                        return null;
                    gaps.Add(n);
                }
                return gaps;
            }

            foreach (var x in run.Take(deep))
            {
                var gaps = Gaps(x);
                if (gaps == null)
                    return null;
                square.UnionWith(gaps);
            }
            var along = Base6Directions.GetCross(way, m_up);
            var beside = new List<Vector3I>();
            var todo = new Queue<Vector3I>(run.Take(deep));
            while (todo.Count > 0 && beside.Count < m_locks.Beside)
            {
                var x = todo.Dequeue();
                foreach (var d in new[] { along, Base6Directions.GetFlippedDirection(along), way, Base6Directions.GetFlippedDirection(way) })
                {
                    var n = x.Next(d);
                    if (beside.Count == m_locks.Beside || IsOf(n) || clear.Contains(n) || square.Contains(n) || !IsWall(n))
                        continue;
                    air.Add(n);
                    if (Gaps(n) is List<Vector3I> gaps)
                    {
                        square.UnionWith(gaps);
                        beside.Add(n);
                        todo.Enqueue(n);
                    }
                    else
                        air.Remove(n);
                }
            }
            if (beside.Count == 0 || square.Count > SquareMost)
                return null;
            return new Room
            {
                Door = door, Way = way, Depth = deep, Span = 1, Cells = air.Sorted().ToList(), Outer = outer, Clear = clear, Square = square.Sorted().ToList(),
                Score = 3 * beside.Count - deep - clear.Count - 0.5 * square.Count - 0.25 * Midship(door),
            };
        }

        bool m_hasFoot;                         // a room's foot was eased into the hull
        string m_finish;                        // what was done to a room's hull, for the notes

        Block Armour(BlockDef def, Vector3I c, MyBlockOrientation pose, Block like) => m_site.Like(like, def, c, pose, plain: true);
        static BlockDef Shape(string name, Block like) => BlockDef.Find("CubeBlock/Large" + (ArmourShapes.IsHeavy(like.Def) ? "Heavy" : "") + "BlockArmor" + name);
        Block Cube(Vector3I c, Block like) => Armour(Shape("Block", like), c, MyBlockOrientation.Identity, like);

        /// <summary>The armour round a room, all in one paint of the hull's there: cubes, and slopes along its outer edges with corners where those meet, if the design has any slopes.</summary>
        void Close(Room r)
        {
            if (r.Shell.Count == 0)
                return;                                 // (cut into the hull, which is round it already)
            // (of the skin beside it, as most is; an accent counts for as little as the hull wears of it)
            (string, string, bool) PaintOf(Block b) => (b.Data.ColorMaskHSV.ToString(), b.Data.SkinSubtypeId, ArmourShapes.IsHeavy(b.Def));
            var worn = m_armour.GroupBy(PaintOf).ToDictionary(g => g.Key, g => g.Count());
            int Away(Block b) => r.Shell.Min(c => (b.Min - c).RectangularLength());
            var beside = m_armour.Select(b => (block: b, away: Away(b))).OrderBy(b => b.away).ThenBy(b => b.block.Min.X).ThenBy(b => b.block.Min.Y).ThenBy(b => b.block.Min.Z).ToList();
            var like = beside.TakeWhile(b => b.away <= Math.Max(Beside, beside[0].away)).Select(b => b.block)
                .GroupBy(PaintOf).OrderByDescending(g => (double)g.Count() * worn[g.Key]).First().First();
            var shell = r.Shell.Where(c => c != r.Outer).ToList();
            var air = r.Cells.Concat(r.Passage).Set();
            var walls = r.Shell.Where(c => c.Neighbours().Any(air.Contains)).Set();
            var edges = shell.Where(c => !walls.Contains(c)).Set();
            bool bevels = m_armour.Any(b => !b.Subtype.EndsWith("BlockArmorBlock"));
            BlockDef slope = Shape("Slope", like), corner = Shape("Corner", like);
            var slopes = new Dictionary<Vector3I, ArmourPiece>(Vector3I.Comparer);
            bool IsFull(ulong[] faces, Direction d) => ArmourShapes.Bits(faces[(int)d]) == ArmourShapes.N * ArmourShapes.N;
            // (nothing stands on its outer sides)
            bool IsFree(Vector3I c, IEnumerable<Direction> inward) => inward.All(d => IsOpen(c.Next(Base6Directions.GetFlippedDirection(d))));
            if (bevels && slope != null && corner != null)
            {
                foreach (var c in edges)
                {
                    var on = Cells.Around.Where(d => walls.Contains(c.Next(d))).ToList();
                    if (on.Count == 2 && Frame.Square(on[0], on[1]) && IsFree(c, on) && ArmourShapes.Turns(slope).FirstOrDefault(t => on.All(d => IsFull(t.Faces, d))) is ArmourPiece piece)
                        slopes[c] = piece;
                }
                foreach (var c in edges.Where(c => !slopes.ContainsKey(c)).ToList())
                {
                    var on = Cells.Around.Where(d => slopes.TryGetValue(c.Next(d), out var o) && o.Def == slope).ToList();
                    if (on.Count == 3 && IsFree(c, on))
                        slopes[c] = ArmourShapes.Turns(corner).OrderBy(t => on.Sum(d => ArmourShapes.Bits(t.Faces[(int)d] ^ slopes[c.Next(d)].Faces[(int)Base6Directions.GetFlippedDirection(d)]))).First();
                }
            }
            var box = BoxOf(r);
            var foot = m_isPlain || !bevels ? new List<(Vector3I cell, (BlockDef def, MyBlockOrientation pose) piece)>() : Foot(r, box, like);
            m_hasFoot |= foot.Count > 0;
            var its = foot.ToDictionary(f => f.cell, f => f.piece, Vector3I.Comparer);
            var bands = m_isPlain ? new Dictionary<Vector3I, Block>(Vector3I.Comparer) : Bands(r, box, its.Keys, like);
            foreach (var c in shell.Concat(its.Keys.Where(c => !r.Shell.Contains(c))))
            {
                bool isShaped = slopes.TryGetValue(c, out var p) || its.ContainsKey(c);
                var piece = its.TryGetValue(c, out var fitted) ? Armour(fitted.def, c, fitted.pose, like) : p != null ? Armour(p.Def, c, p.Pose, like) : Cube(c, like);
                var painted = bands.TryGetValue(c, out var band) ? band : isShaped && !m_isPlain ? m_style.Edge : null;
                if (painted != null)
                    (piece.Data.ColorMaskHSV, piece.Data.SkinSubtypeId) = (painted.Data.ColorMaskHSV, painted.Data.SkinSubtypeId);
                m_site.Add(piece);
            }
            if (!m_isPlain && (bands.Count > 0 || its.Count > 0 || m_style.Edge != null))
                m_finish = string.Join(", ", new[] { its.Count > 0 ? "its foot eased into the hull with " + its.Count + " pieces" : null, bands.Count > 0 ? "the hull's band of colour carried round it" : null, m_style.Edge != null ? "its edges in the hull's edge paint" : null }.Where(s => s != null));
        }

        /// <summary>Builds the rooms and looks at what came of it: null, and the hull has them, or what's wrong.</summary>
        string Build(IReadOnlyList<Room> rooms, bool turned)
        {
            m_site.Back(0);
            m_finish = null;
            m_hasFoot = false;
            var door = m_site.Blocks.Where(b => (b.Type == "Door" || b.Type == "AirtightSlideDoor") && b.Extent == Vector3I.One && b.Def != null).GroupBy(b => b.Def).OrderByDescending(g => g.Count()).FirstOrDefault()?.First();
            var def = door?.Def ?? BlockDef.Find("Door/");
            int cut = 0, armour = 0;
            void TakeOut(Vector3I c)
            {
                if (!(At(c) is Block b))
                    return;
                m_site.Remove(b);
                cut++;
            }
            var hung = new List<Block>();
            void Hang(Vector3I c, Direction way, string name, Block like)
            {
                var b = m_site.Like(door ?? like, def, c, new MyBlockOrientation(turned ? Base6Directions.GetFlippedDirection(way) : way, m_up), plain: true);
                if (name != null && b.Data is MyObjectBuilder_TerminalBlock named)
                    named.CustomName = name;
                m_site.Add(b);
                hung.Add(b);
            }
            foreach (var r in rooms)
            {
                var was = At(r.Door);
                foreach (var c in r.Square)
                {
                    var b = At(c);
                    m_site.Remove(b);
                    m_site.Add(Cube(c, b));
                }
                foreach (var c in r.Passage.Concat(r.Cells).Concat(r.Clear).Append(r.Door))
                    TakeOut(c);
                if (r.Outer is Vector3I there)
                    TakeOut(there);
                int before = m_site.Blocks.Count;
                Close(r);
                armour += m_site.Blocks.Count - before;
                Hang(r.Door, r.Way, r.Outer == null ? null : "Airlock Inner Door", was);
                if (r.Outer is Vector3I outer)
                    Hang(outer, r.Way, "Airlock Outer Door", was);
            }
            if (hung.FirstOrDefault(b => !m_site.Holds(b)) is Block loose)
                return "nothing would hold " + loose;
            var model = Model.Of(m_site.Build);
            if (FaultOf(new Design(model), rooms) is string fault)
                return fault;
            m_hull.Take(m_site.Build, model);
            m_hull.Model.Zoned = m_hull.Model.Zoned.Concat(rooms.Where(r => r.Zone != null).Select(r => (r.Zone, r.Cells.Concat(r.Passage).Set()))).ToList();
            m_hull.Locks.AddRange(rooms.Where(r => m_request.IsAirlock && r.Outer != null).Select(r => new Lock { Inner = r.Door, Outer = r.Outer.Value, Cells = r.Cells.Concat(r.Passage).Set(), IsCut = m_request.IsCut, IsUseful = IsAirtight(r) }));
            if (!m_isPlain)
                m_hull.Grown.AddRange(rooms.Select(r => new Grown { Door = r.Door, Outer = r.Outer, Way = r.Way, Cells = r.Cells.Set(), Shell = r.Shell.Set(), Style = m_style }));
            var first = rooms[0];
            m_hull.Notes.Add((first.Zone == null ? "a room" : m_request.IsAirlock ? "an airlock" : "a room for " + first.Zone) + (m_request.IsCut ? " cut into the hull, " : " built onto the hull, ") + string.Join(" and ", rooms.Select(r => r.Side)) + ": "
                + first.Cells.Count / Height + " cells of floor" + (rooms.Count > 1 ? " each" : "") + (m_request.IsCut ? "" : " (" + first.Depth + " out, " + first.Span + " along)") + ", a door (" + def.Key + ") at " + string.Join(" and ", rooms.Select(r => r.Door))
                + (first.Outer == null ? "" : ", another out at " + first.Outer) + "; " + (armour > 0 ? armour + " blocks of armour added, " : "") + cut + " of the hull's taken out" + (first.Square.Count > 0 ? ", " + first.Square.Count + (first.Square.Count == 1 ? " piece made a cube to seal it" : " pieces made cubes to seal it") : "")
                + (rooms.FirstOrDefault(r => r.IsSpare) is Room spare ? "; its image on the other side is a spare room" + (spare.Zone == null ? "" : ", suggested for: " + spare.Zone) : "") + (m_finish == null ? "" : "; " + m_finish));
            return null;
        }

        const string Leaks = "it wouldn't hold air";

        string FaultOf(Design now, IReadOnlyList<Room> rooms)
        {
            if (Stretched.Faults(m_design, now) is string fault)
                return fault;
            foreach (var r in rooms)
            {
                if (!r.Cells.All(c => now.Air.RoomOf.TryGetValue(c, out int i) && now.Air.Rooms[i].Sealed))
                    return Leaks;
                if (!r.Cells.Any(now.Walk.Reached.Contains))
                    return "people wouldn't get into it";
                // (from inside: an airlock is reached from space too)
                var inside = m_design.Walk.Reached.Where(c => m_design.Air.RoomOf.ContainsKey(c)).Set();
                if (!now.Walk.Joins(r.Cells.Set(), inside, r.Outer is Vector3I outer ? new HashSet<Vector3I>(new[] { outer }, Vector3I.Comparer) : new HashSet<Vector3I>(Vector3I.Comparer)))
                    return "people inside wouldn't get to its door";
            }
            var at = now.Model.Main.Cells;
            var unused = m_design.Walk.Uses.Where(u => !double.IsInfinity(u.Value) && at.TryGetValue(u.Key.Min, out var b) && b.Key == u.Key.Key && now.Walk.Uses.TryGetValue(b, out double away) && double.IsInfinity(away)).Select(u => u.Key).FirstOrDefault();
            return unused == null ? null : unused + " couldn't be used any more";
        }
    }
}
