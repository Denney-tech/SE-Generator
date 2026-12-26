using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>
    /// What the new section's floor is for: zones, one after the other from the end that grows, each with a share of its length. One can be
    /// walled in: a room beside the corridor, made of the section's own filler and dead space, or the corridor itself between bulkheads.
    /// </summary>
    sealed partial class Section
    {
        const int CorridorLeast = 3;            // cells wide at its floor, for a wall to take one of them

        // what a room beside the corridor may take the place of, and what a wall across it may
        static readonly HashSet<string> Lining = new HashSet<string> { "light armour", "heavy armour", "walls and pillars", "floors and structural", "interior lights and inset decor" };

        sealed class Zone
        {
            public string Label;
            public bool Walled;
            /// <summary>Its first and last repeat of the slice, counted from the cut; and which of them are bulkheads.</summary>
            public int From, To;
            public readonly List<int> Bulkheads = new List<int>();
            /// <summary>A room beside the corridor has them from when it's made.</summary>
            public HashSet<Vector3I> Cells;
        }

        // the new hull as it stands, and what's been decided on since
        Design m_new;
        Site m_newSite;
        HashSet<int> m_lived;
        Dictionary<Vector3I, Block> m_addedAt;
        /// <summary>The cells conveyor lines need to stay whole.</summary>
        readonly HashSet<Vector3I> m_lines = new HashSet<Vector3I>(Vector3I.Comparer);
        readonly HashSet<Vector3I> m_shut = new HashSet<Vector3I>(Vector3I.Comparer), m_opened = new HashSet<Vector3I>(Vector3I.Comparer);

        Direction Up => m_design.Frame.Up;
        Direction Down => Base6Directions.GetFlippedDirection(Up);

        /// <summary>The section's length shared between its zones: a bulkhead at each end of one walled across that no walled one has already, the floor each kind needs at least, and the rest as evenly as it goes.</summary>
        List<Zone> Split()
        {
            var zones = m_request.Zones.Select(z => new Zone { Label = z, Walled = m_request.IsWalled(z) }).ToList();
            int spare = m_by - m_request.Shortest, end = m_by;
            for (int i = 0; i < zones.Count; i++)
            {
                var z = zones[i];
                z.To = end;
                if (z.Walled && m_request.Across && (i == 0 || !zones[i - 1].Walled))
                    z.Bulkheads.Add(end--);
                end -= StretchRequest.FloorOf(z.Label) + spare / zones.Count + (i < spare % zones.Count ? 1 : 0);
                if (z.Walled && m_request.Across)
                    z.Bulkheads.Add(end--);
                z.From = end + 1;
            }
            return zones;
        }

        /// <summary>Makes the zones in the section as it stands; what came of it that shouldn't have, each in a line.</summary>
        List<string> Furnish()
        {
            var zones = Split();
            int added = m_added.Count;
            Renew();
            if (m_request.OpensInterior)
            {
                int opened = OpenInterior();
                Note += ", its interior opened beside the walk (" + opened + " cells)";
                if (opened > 0 && !Settle())
                    return Loose;
                Renew();
            }
            if (m_request.Levels)
            {
                int filled = zones.Where(z => !StretchRequest.IsTall(z.Label)).Sum(Level);
                Note += ", " + filled + " cells below the walk's level made floor";
                if (filled > 0 && !Settle())
                    return Loose;
                Renew();
            }
            foreach (var z in zones.Where(z => z.Walled))
                if ((m_request.Across ? Bulkhead(z) : Beside(z)) is string why)
                    return new List<string> { why };
            if (!Settle())
                return Loose;
            var faults = Faults();
            if (faults.Count > 0)
                return faults;
            Renew();
            var walls = new HashSet<int>(zones.SelectMany(z => z.Bulkheads));
            foreach (var z in zones)
            {
                // (a door's own cell is of the air on one side of it)
                bool IsIts(Vector3I c) => Ahead(c) >= z.From && Ahead(c) <= z.To || walls.Contains(Ahead(c));
                if (z.Cells == null)
                    z.Cells = m_new.Air.RoomOf.Keys.Where(c => IsIts(c) && !walls.Contains(Ahead(c)) && IsLived(c)).Set();
                if (z.Cells.Count == 0)
                    return new List<string> { "the " + z.Label + " has no floor in the section" };
                if (!z.Walled)
                    continue;
                if (ClosedOff(z.Label, z.Cells, IsIts, out var cells) is string why)
                    return new List<string> { why };
                z.Cells = cells.Where(c => !walls.Contains(Ahead(c))).Set();
            }
            Model.Zoned = Model.Zoned.Concat(zones.Select(z => (z.Label, z.Cells))).ToList();
            Note += "; zoned from the end that grows: " + string.Join(", ", zones.Select(z => z.Label + " (" + z.Cells.Count + " cells" + (z.Walled ? ", walled in" : "") + ")"));
            return faults;
        }

        /// <summary>What keeps a zone from being a room of its own that people get into, or null; and that room's cells.</summary>
        /// <param name="isIts">Where it may be.</param>
        string ClosedOff(string label, HashSet<Vector3I> zone, Func<Vector3I, bool> isIts, out HashSet<Vector3I> cells)
        {
            var air = m_new.Air;
            var compartments = new HashSet<int>(zone.Where(air.RoomOf.ContainsKey).Select(c => air.Rooms[air.RoomOf[c]].Compartment));
            var rooms = air.Rooms.Where(r => compartments.Contains(r.Compartment)).ToList();
            cells = rooms.SelectMany(r => r.Cells).Set();
            if (rooms.Count == 0 || rooms.Any(r => !r.Sealed) || !cells.All(isIts))
            {
                var gap = cells.Where(isIts).SelectMany(c => Cells.Around.Where(d => !isIts(c.Next(d)) && air.Passes(c, d)).Select(d => c.Next(d))).Sorted().ToList();
                return "the " + label + " isn't closed off from the rest" + (gap.Count > 0 ? ", at " + gap[0] + (Model.Main.Cells.TryGetValue(gap[0], out var b) ? " by " + b.Key : "") : "");
            }
            return cells.Any(m_new.Walk.Reached.Contains) ? null : "nobody gets into the " + label;
        }

        static List<string> Loose => new List<string> { "the rooms' walls don't hold together" };

        void Renew()
        {
            m_new = m_judged?.Model == Model ? m_judged : new Design(Model);
            m_newSite = new Site(new Build(Model), Model.Main);
            m_lived = new HashSet<int>(m_new.Walk.Reached.Where(m_new.Air.RoomOf.ContainsKey).Select(c => m_new.Air.Rooms[m_new.Air.RoomOf[c]].Compartment));
            m_addedAt = new Dictionary<Vector3I, Block>(Vector3I.Comparer);
            foreach (var a in m_added)
                foreach (var c in a.block.Cells())
                    m_addedAt[c] = a.block;
            m_shut.Clear();
            m_opened.Clear();
        }

        /// <summary>A cell of the air people walk in.</summary>
        bool IsLived(Vector3I c) => m_new.Air.RoomOf.TryGetValue(c, out int r) && m_lived.Contains(m_new.Air.Rooms[r].Compartment);
        bool IsInside(Vector3I c) => Ahead(c) >= 1 && Ahead(c) <= m_by;
        /// <summary>Air nobody gets to, shut off from outside.</summary>
        bool IsDead(Vector3I c) => !m_new.Model.Main.Cells.ContainsKey(c) && !m_new.Air.Space.Contains(c) && !IsLived(c) && !m_newSite.Others.Contains(c);
        /// <summary>A cell of the section a room can take: dead space or the section's own lining, off the hull's skin and the ways conveyors need.</summary>
        bool IsSpare(Vector3I c, HashSet<Vector3I> covered) => IsInside(c) && !m_lines.Contains(c) && !m_shut.Contains(c) && !m_opened.Contains(c)
            && (IsDead(c) || m_addedAt.TryGetValue(c, out var b) && b.Extent == Vector3I.One && Lining.Contains(b.Family) && !m_new.Air.Space.Contains(c) && !IsLived(c))
            && !c.Neighbours().Any(n => m_new.Air.Space.Contains(n) && !covered.Contains(n));
        /// <summary>A walked cell with nobody standing below it.</summary>
        bool IsFloor(Vector3I c) => IsLived(c) && m_new.Walk.Reached.Contains(c) && !m_new.Walk.Reached.Contains(c.Next(Down));

        /// <summary>The corridors' floor at a repeat: walked cells side by side.</summary>
        List<HashSet<Vector3I>> Strips(int repeat) => Cells.Parts(m_new.Walk.Reached.Where(c => Ahead(c) == repeat && IsFloor(c)).Set(), (c, d) => Frame.Square(d, m_way) && Frame.Square(d, Up));

        /// <summary>
        /// Of some cells to be opened, those that can be with armour round them; and where that armour goes. A face onto other air is closed
        /// in the dead space beyond it, or else the cell itself stays shut.
        /// </summary>
        /// <param name="ownAir">Air they are to join.</param>
        /// <param name="joined">Those of the cells that hang together with what they are opened from.</param>
        (HashSet<Vector3I> open, HashSet<Vector3I> shut) Tight(HashSet<Vector3I> cells, Func<Vector3I, bool> ownAir, Func<HashSet<Vector3I>, HashSet<Vector3I>> joined)
        {
            var blocks = m_new.Model.Main.Cells;
            while (true)
            {
                var open = cells.Set();
                var shut = new HashSet<Vector3I>(Vector3I.Comparer);
                foreach (var c in cells.Sorted())
                    foreach (var d in Cells.Around)
                    {
                        var n = c.Next(d);
                        if (open.Contains(n) || shut.Contains(n) || m_shut.Contains(n) || ownAir(n))
                            continue;
                        if (!m_opened.Contains(n) && (blocks.TryGetValue(n, out var b) ? b.Seals(n, Base6Directions.GetFlippedDirection(d)) || Slices.IsSolid(b) : IsInside(n) && IsDead(n) && shut.Add(n)))
                            continue;
                        open.Remove(c);
                        shut.Add(c);
                        break;
                    }
                var keep = joined(open);
                if (keep.Count == cells.Count || keep.Count == 0)
                    return (keep, shut.Where(c => c.Neighbours().Any(keep.Contains)).Set());
                if (keep.Count == open.Count)
                    return (open, shut.Where(c => c.Neighbours().Any(open.Contains)).Set());
                cells = keep;
            }
        }

        /// <summary>Opens and shuts cells of the section.</summary>
        void Carve(HashSet<Vector3I> open, HashSet<Vector3I> shut)
        {
            foreach (var c in open)
                TakeOut(c);
            m_opened.UnionWith(open);
            foreach (var c in shut.Sorted())
                Shut(c, Floor);
        }

        /// <summary>Takes one of the section's own blocks out.</summary>
        void TakeOut(Vector3I c)
        {
            if (!m_addedAt.TryGetValue(c, out var b))
                return;
            m_added.RemoveAll(a => a.block == b);
            foreach (var cell in b.Cells())
            {
                m_addedAt.Remove(cell);
                m_taken.Remove(cell);
                Filler.Remove(cell);
            }
        }

        void Shut(Vector3I c, (Block like, BlockDef def, MyBlockOrientation pose) with)
        {
            m_shut.Add(c);
            if (m_addedAt.TryGetValue(c, out var b) && Slices.IsSolid(b))
                return;
            TakeOut(c);
            Add(with.like, with.def, c, with.pose, plain: true);
        }

        (Block like, BlockDef def, MyBlockOrientation pose)? m_partition;
        /// <summary>What walls a room off: the design's interior walls, or what its floors are of.</summary>
        (Block like, BlockDef def, MyBlockOrientation pose) Partition
        {
            get
            {
                if (m_partition == null)
                {
                    var wall = m_grid.Blocks.Where(b => b.Def != null && b.Extent == Vector3I.One && b.Subtype.EndsWith("InteriorWall") && Slices.IsSolid(b)).GroupBy(b => b.Def).OrderByDescending(g => g.Count()).FirstOrDefault()?.First();
                    m_partition = wall == null ? Floor : (wall, wall.Def, wall.Orientation);
                }
                return m_partition.Value;
            }
        }

        /// <summary>Puts the design's usual door in a wall; whether there's one that fits.</summary>
        bool PutDoor(Vector3I c, Direction through)
        {
            var own = m_grid.Blocks.Where(b => (b.Type == "Door" || b.Type == "AirtightSlideDoor") && b.Extent == Vector3I.One && b.Def != null).GroupBy(b => b.Def).OrderByDescending(g => g.Count()).FirstOrDefault()?.First();
            var def = own?.Def ?? (m_grid.Large ? BlockDef.Find("AirtightSlideDoor/LargeBlockSlideDoor") : null);
            if (def == null)
                return false;
            TakeOut(c);
            m_shut.Add(c);
            return Add(own ?? Floor.like, def, c, new MyBlockOrientation(through, Up), plain: true);
        }

        /// <summary>What can go for a wall: air, or a piece of the section's people walk past.</summary>
        bool CanWall(Vector3I c) => IsLived(c) && (m_addedAt.TryGetValue(c, out var b) ? b.Extent == Vector3I.One : !m_new.Model.Main.Cells.ContainsKey(c));

        /// <summary>Makes a zone a room beside the corridor, whose edge becomes its wall and door: on the side with the most room. What stands in the way, or null.</summary>
        string Beside(Zone z)
        {
            (int stations, int size, Direction side, HashSet<Vector3I> open, HashSet<Vector3I> shut, List<Vector3I> edges, List<(Vector3I at, Block skin)> notches)? best = null;
            var right = Frame.Cross(m_design.Frame.Forward, Up) is var r && Frame.Square(r, m_way) ? r : Frame.Cross(m_way, Up);
            var repeats = Enumerable.Range(z.From, z.To - z.From + 1).ToList();
            foreach (var strip in Strips((z.From + z.To) / 2).Where(s => s.Count >= CorridorLeast))
            {
                var notches = m_request.Widens ? repeats.SelectMany(i => Notches(strip, i, right)).ToList() : new List<(Vector3I, Block)>();
                var covered = notches.Select(n => n.Item1).Set();
                foreach (var side in new[] { right, Base6Directions.GetFlippedDirection(right) })
                {
                    var edge = strip.OrderByDescending(c => Frame.Along(c, side)).First();
                    int floor = Frame.Along(edge, Up);
                    var edges = repeats.Select(i => At(edge, i)).Where(e => IsFloor(e) && Column(e).All(CanWall)).Set();
                    var walls = edges.SelectMany(Column).Set();
                    int ceiling = walls.Count == 0 ? floor : walls.Max(c => Frame.Along(c, Up));            // (as high as the corridor's side)
                    var from = edges.Select(e => e.Next(side)).Where(c => IsSpare(c, covered)).Set();
                    var cells = new HashSet<Vector3I>(Vector3I.Comparer);
                    foreach (var c in from)
                        if (!cells.Contains(c))
                            cells.UnionWith(Cells.Reach(c, n => Ahead(n) >= z.From && Ahead(n) <= z.To && Frame.Along(n, Up) >= floor && Frame.Along(n, Up) <= ceiling && IsSpare(n, covered)));
                    var (open, shut) = Tight(cells, walls.Contains, left => Hanging(left, from));
                    var used = edges.Where(e => open.Contains(e.Next(side))).Sorted().ToList();
                    var got = (used.Count, open.Count, side, open, shut, used, notches);
                    if (used.Count > 0 && (best == null || (got.Item1, got.Item2).CompareTo((best.Value.stations, best.Value.size)) > 0))
                        best = got;
                }
            }
            if (best == null)
                return "the " + z.Label + " finds no space for a room beside the corridor, " + CorridorLeast + " cells wide at least (walls=across walls the corridor itself)";
            var b = best.Value;
            foreach (var (at, skin) in b.notches)
                Add(skin, skin.Def, at, skin.Orientation);
            Carve(b.open, b.shut);
            double middle = (z.From + z.To) / 2.0;
            var door = b.edges.OrderBy(e => Math.Abs(Ahead(e) - middle)).First();
            foreach (var e in b.edges.SelectMany(Column).Where(e => e != door))
                Shut(e, Partition);
            z.Cells = b.open;
            return PutDoor(door, b.side) ? null : "the design has no door a room of its can have";
        }

        /// <summary>A cell of the section in line with another, at another repeat.</summary>
        Vector3I At(Vector3I c, int repeat) => In(InSlice(c), repeat);

        /// <summary>A cell and the room's air above it.</summary>
        IEnumerable<Vector3I> Column(Vector3I c)
        {
            for (; IsLived(c); c = c.Next(Up))
                yield return c;
        }

        static HashSet<Vector3I> Hanging(HashSet<Vector3I> cells, HashSet<Vector3I> from)
        {
            var all = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var c in from.Where(cells.Contains))
                if (!all.Contains(c))
                    all.UnionWith(Cells.Reach(c, cells.Contains));
            return all;
        }

        /// <summary>The hull's notches beside a corridor, with hull above and below: filled as the skin beside them, a room is a cell wider.</summary>
        IEnumerable<(Vector3I at, Block skin)> Notches(HashSet<Vector3I> strip, int repeat, Direction right)
        {
            var hull = m_new.Model.Main.Cells;
            foreach (var side in new[] { right, Base6Directions.GetFlippedDirection(right) })
            {
                var c = At(strip.OrderByDescending(s => Frame.Along(s, side)).First(), repeat).Next(side);
                var first = c;
                while (IsDead(c) || m_addedAt.TryGetValue(c, out var b) && ArmourShapes.IsHull(b))
                    c = c.Next(side);
                if (c != first && m_new.Air.Envelope.Open.Contains(c) && m_newSite.IsFree(c) && !m_newSite.FlamesIn(c).Any() && !hull.ContainsKey(c.Next(side)) && hull.ContainsKey(c.Next(Up)) && hull.ContainsKey(c.Next(Down))
                    && m_addedAt.TryGetValue(c.Next(Base6Directions.GetFlippedDirection(side)), out var skin))
                    yield return (c, skin);
            }
        }

        /// <summary>Walls a zone off across the corridor, with a door wherever the walk goes through. What stands in the way, or null.</summary>
        string Bulkhead(Zone z)
        {
            foreach (int at in z.Bulkheads)
                if (WallOff(Strips(at), c => Ahead(c) == at, m_way, z.Label) is string why)
                    return why;
            return null;
        }

        /// <summary>Puts a wall across the walk, with a door wherever it goes through. What stands in the way, or null.</summary>
        /// <param name="floors">The walked cells it's to stand on.</param>
        /// <param name="isAt">Whether a cell is in its plane.</param>
        string WallOff(IEnumerable<HashSet<Vector3I>> floors, Func<Vector3I, bool> isAt, Direction through, string label)
        {
            var back = Base6Directions.GetFlippedDirection(through);
            var doors = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var strip in Cells.Parts(floors.SelectMany(s => s).Where(c => m_new.Walk.Reached.Contains(c.Next(through)) && m_new.Walk.Reached.Contains(c.Next(back))).Set()))
            {
                var middle = strip.Aggregate(Vector3.Zero, (sum, c) => sum + new Vector3(c)) / strip.Count;
                doors.Add(strip.Sorted().OrderBy(c => (new Vector3(c) - middle).LengthSquared()).First());
            }
            if (doors.Count == 0)
                return "nobody walks through where the " + label + "'s wall goes";
            foreach (var c in m_new.Air.RoomOf.Keys.Where(c => isAt(c) && !doors.Contains(c) && CanWall(c)).Sorted().ToList())
                Shut(c, Partition);
            return doors.All(c => CanWall(c) && PutDoor(c, through)) ? null : "the design has no door the " + label + "'s wall can have";
        }

        /// <summary>Opens the section's interior at the walk's level, out to the hull's skin; how many cells.</summary>
        int OpenInterior()
        {
            var none = new HashSet<Vector3I>(Vector3I.Comparer);
            var floors = Enumerable.Range(1, m_by).SelectMany(Strips).SelectMany(s => s).Set();
            var cells = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var side in Cells.Around.Where(d => Frame.Square(d, m_way) && Frame.Square(d, Up)))
                foreach (var f in floors)
                    for (var c = f.Next(side); IsSpare(c, none); c = c.Next(side))
                        cells.Add(c);
            var from = cells.Where(c => c.Neighbours().Any(floors.Contains)).Set();
            var own = new HashSet<int>(floors.Select(c => m_new.Air.RoomOf[c]));
            var (open, shut) = Tight(cells, c => m_new.Air.RoomOf.TryGetValue(c, out int r) && own.Contains(r), left => Hanging(left, from));
            Carve(open, shut);
            return open.Count;
        }

        /// <summary>Makes the pit beside a zone's highest walk floor; how many cells.</summary>
        int Level(Zone z)
        {
            var floors = Enumerable.Range(z.From, z.To - z.From + 1).SelectMany(Strips).SelectMany(s => s).GroupBy(c => Frame.Along(c, Up)).ToList();
            if (floors.Count == 0)
                return 0;
            int level = floors.Where(f => f.Count() > 1).DefaultIfEmpty(floors.OrderByDescending(f => f.Count()).First()).Max(f => f.Key);
            int filled = 0;
            foreach (var top in m_new.Air.RoomOf.Keys.Where(c => Frame.Along(c, Up) == level && Ahead(c) >= z.From && Ahead(c) <= z.To && IsLived(c)).Sorted().ToList())
                for (var c = top.Next(Down); IsLived(c); c = c.Next(Down))
                    if (!m_new.Model.Main.Cells.ContainsKey(c) && Add(Floor.like, Floor.def, c, Floor.pose, plain: true))
                        filled++;
            return filled;
        }
    }
}
