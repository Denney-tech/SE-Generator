using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// The ways through a design, inside and out: each walked cell by what kind of way it is, whatever use it also has. The first that fits:
    ///   doorway
    ///   trunk, ladder        by a ladder: walled in on every side across, or not
    ///   stairs               on stairs or a ramp
    ///   gallery              on a section's gallery
    ///   exterior walkway     outside the hull, or with nothing overhead
    ///   corridor, hall       in a hall or passage: no more than CorridorMost cells across, or wider. Another use's part of a hall is its
    ///                        own floor, but where a way between the hall's doors crosses it
    ///   route                in a room of another use, on the way between two of its doors
    ///   room floor           in a room
    ///   walkway              in the hull but in no room
    /// and what isn't walked: maintenance access (ducts, crawled through) and the path of a lift that joins two places.
    /// </summary>
    public sealed class Circulation
    {
        const int CorridorMost = 2;             // cells across
        const int UseCost = 3;                  // steps a way through another use's floor costs: it goes round where it can

        static readonly HashSet<string> Passages = new HashSet<string> { "hall", "passage", "ladder shaft", "lift shaft" };
        static readonly HashSet<string> Climbs = new HashSet<string> { "ladder", "trunk", "stairs", "lift" };

        /// <summary>A connected way of one kind.</summary>
        public sealed class Way
        {
            public string Tag;
            public bool Vertical;
            public HashSet<Vector3I> Cells;
            public IReadOnlyList<int> Rooms;
        }

        /// <summary>A lift, the rooms (-1 for outside) and levels at each of its positions, and whether it joins two places.</summary>
        public sealed class Ride
        {
            public Lift Lift;
            public List<List<int>> Ends, Levels;
            public bool Joins;
        }

        public readonly Dictionary<Vector3I, string> Tags = new Dictionary<Vector3I, string>(Vector3I.Comparer);
        public readonly List<Way> Ways = new List<Way>();
        public readonly List<Ride> Rides = new List<Ride>();

        /// <summary>Cells tagged; those that are ways, not a room's floor; and of these, the ones up and down.</summary>
        public int Walkable => Tags.Count;
        public int Total => Tags.Count - Count("room floor");
        public int Vertical => Climbs.Sum(Count);
        public int Count(string tag) => Tags.Values.Count(t => t == tag);

        readonly Air m_air;
        readonly List<Vector3I> m_steps, m_flat;

        public Circulation(Frame frame, Air air, RoomUses uses, HashSet<Vector3I> walked, List<Section> sections, List<Lift> lifts)
        {
            var g = air.Grid;
            m_air = air;
            m_steps = Cells.Steps(frame.Up);
            var down = Base6Directions.GetFlippedDirection(frame.Up);
            var sides = Cells.Around.Where(d => Frame.Square(d, frame.Up)).ToList();
            m_flat = sides.Select(d => Base6Directions.GetIntVector(d)).ToList();
            var sky = new Sky(g, frame.Up);
            var galleries = sections.SelectMany(s => s.Levels).Where(l => l.IsGallery).SelectMany(l => l.Cells).Set();
            string Family(Vector3I c) => g.Cells.TryGetValue(c, out var b) ? b.Family : null;
            bool On(Vector3I c, string family) => Family(c) == family || Family(c.Next(down)) == family;
            bool InPassage(Vector3I c) => air.RoomOf.TryGetValue(c, out int r) && Passages.Contains(uses.Rooms[r].Label);

            foreach (var c in walked)
            {
                string tag = g.Cells.TryGetValue(c, out var b) && b.IsDoor ? "doorway"
                    : On(c, "ladders") ? sides.All(d => g.Cells.ContainsKey(c.Next(d))) ? "trunk" : "ladder"
                    : On(c, "stairs and ramps") ? "stairs" : galleries.Contains(c) ? "gallery"
                    : air.Envelope.Open.Contains(c) || sky.IsOver(c) ? "exterior walkway" : null;
                if (tag != null)
                    Tags[c] = tag;
            }
            var hall = walked.Where(c => !Tags.ContainsKey(c) && InPassage(c)).Set();
            var own = hall.Where(c => !Passages.Contains(Zones.KindOf(uses.ZoneOf[c]))).Set();
            var crossed = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var room in walked.Where(InPassage).GroupBy(c => air.RoomOf[c]).Where(r => r.Any(own.Contains)))
                crossed.UnionWith(Between(room.Key, room.Set(), c => own.Contains(c) ? UseCost : 1).Where(own.Contains));
            foreach (var c in hall)
                Tags[c] = own.Contains(c) && !crossed.Contains(c) ? "room floor" : Across(c, hall, sides) <= CorridorMost ? "corridor" : "hall";
            foreach (var room in walked.Where(c => !Tags.ContainsKey(c) && air.RoomOf.ContainsKey(c)).GroupBy(c => air.RoomOf[c]).ToList())
            {
                var routes = Between(room.Key, room.Set(), c => 1);
                foreach (var c in room)
                    Tags[c] = routes.Contains(c) ? "route" : "room floor";
            }
            foreach (var c in walked.Where(c => !Tags.ContainsKey(c)))
                Tags[c] = "walkway";
            foreach (var c in uses.Rooms.Where(r => r.Label == "maintenance access").SelectMany(r => r.Room.Cells).Where(c => !Tags.ContainsKey(c)))
                Tags[c] = "maintenance access";
            foreach (var lift in lifts)
            {
                var ride = Read(lift, frame, walked);
                Rides.Add(ride);
                if (ride.Joins)
                    foreach (var c in lift.Swept.Where(c => !g.Cells.ContainsKey(c)))
                        Tags[c] = lift.Kind == "horizontal" ? "horizontal lift" : "lift";
            }
            foreach (var kind in Tags.Where(t => t.Value != "room floor" && t.Value != "doorway").GroupBy(t => t.Value, t => t.Key).OrderBy(k => k.Key, StringComparer.Ordinal))
                foreach (var part in Cells.Parts(kind.Set(), m_steps))
                    Ways.Add(new Way
                    {
                        Tag = kind.Key, Cells = part, Vertical = Climbs.Contains(kind.Key) || kind.Key == "maintenance access" && IsUpright(part, frame),
                        Rooms = part.Where(air.RoomOf.ContainsKey).Select(c => air.RoomOf[c]).Distinct().OrderBy(r => r).ToList(),
                    });
        }

        /// <summary>How wide the floor is at a cell: the shorter of its two runs across.</summary>
        static int Across(Vector3I c, HashSet<Vector3I> floor, List<Direction> sides) => sides.GroupBy(Base6Directions.GetAxis).Min(axis => 1 + axis.Sum(d =>
        {
            int n = 0;
            for (var at = c.Next(d); floor.Contains(at); at = at.Next(d))
                n++;
            return n;
        }));

        static bool IsUpright(HashSet<Vector3I> part, Frame frame)
        {
            int Span(Direction d) => part.Max(c => Frame.Along(c, d)) - part.Min(c => Frame.Along(c, d));
            return Span(frame.Up) > Math.Max(Span(frame.Forward), Span(frame.Right));
        }

        /// <summary>The cells on a way between each two of a room's doors.</summary>
        HashSet<Vector3I> Between(int room, HashSet<Vector3I> cells, Func<Vector3I, int> cost)
        {
            var ends = EndsOf(room, cells);
            var on = new HashSet<Vector3I>(Vector3I.Comparer);
            for (int i = 0; i < ends.Count; i++)
                for (int j = i + 1; j < ends.Count; j++)
                    on.UnionWith(Path(ends[i], ends[j], cells, cost));
            return on;
        }

        /// <summary>
        /// The floor of the rooms that people pass over between any two of their ways in and out (doors, stairs, ladders and passage frames), and before
        /// each of these: what's furnished stands clear of it.
        /// </summary>
        public HashSet<Vector3I> Through(HashSet<Vector3I> walked)
        {
            const string Frames = "corridors and passages";
            const int GateMost = 2;                             // cells: a longer run of them is a corridor's lining
            var on = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var room in walked.Where(m_air.RoomOf.ContainsKey).GroupBy(c => m_air.RoomOf[c]))
            {
                var cells = room.Set();
                var framed = cells.Where(c => m_air.Grid.Cells.TryGetValue(c, out var b) && b.Family == Frames).Set();
                var climbs = cells.Where(c => Tags.TryGetValue(c, out string tag) && Climbs.Contains(tag)).Set();
                var ends = EndsOf(room.Key, cells).Concat(Cells.Parts(framed, m_steps).Where(p => p.Count <= GateMost).Concat(Cells.Parts(climbs, m_steps)).Select(p => p.SelectMany(c => m_steps.Select(s => c + s).Append(c)).Where(cells.Contains).Set())).ToList();
                ends.ForEach(on.UnionWith);
                // (they share their way where they can, and keep off the walls, which furniture stands against)
                var middle = cells.Where(c => m_flat.All(s => cells.Contains(c + s))).Set();
                for (int i = 0; i < ends.Count; i++)
                    for (int j = i + 1; j < ends.Count; j++)
                        on.UnionWith(Path(ends[i], ends[j], cells, c => on.Contains(c) ? 2 : middle.Contains(c) ? 3 : 4));
            }
            return on;
        }

        /// <summary>The floor at each of a room's doors.</summary>
        List<HashSet<Vector3I>> EndsOf(int room, HashSet<Vector3I> cells) => m_air.Doors.Where(d => d.Value.Contains(room)).Select(d => d.Key.Cells().SelectMany(c => m_steps.Select(s => c + s).Concat(new[] { c })).Where(cells.Contains).Set())
            .Where(e => e.Count > 0).ToList();

        /// <summary>The cells of a cheapest walk from one set to another; none when there's no way.</summary>
        IEnumerable<Vector3I> Path(HashSet<Vector3I> from, HashSet<Vector3I> to, HashSet<Vector3I> cells, Func<Vector3I, int> cost)
        {
            var best = from.ToDictionary(c => c, c => 0, Vector3I.Comparer);
            var before = new Dictionary<Vector3I, Vector3I>(Vector3I.Comparer);
            var todo = new SortedDictionary<int, Queue<Vector3I>> { [0] = new Queue<Vector3I>(from.Sorted()) };
            while (todo.Count > 0)
            {
                var nearest = todo.First();
                if (nearest.Value.Count == 0)
                {
                    todo.Remove(nearest.Key);
                    continue;
                }
                var c = nearest.Value.Dequeue();
                if (best[c] < nearest.Key)
                    continue;
                if (to.Contains(c))
                {
                    var way = new List<Vector3I> { c };
                    while (before.TryGetValue(c, out c))
                        way.Add(c);
                    return way;
                }
                foreach (var n in m_steps.Select(s => c + s).Where(cells.Contains))
                {
                    int far = nearest.Key + cost(n);
                    if (best.TryGetValue(n, out int known) && known <= far)
                        continue;
                    best[n] = far;
                    before[n] = c;
                    if (!todo.TryGetValue(far, out var queue))
                        todo[far] = queue = new Queue<Vector3I>();
                    queue.Enqueue(n);
                }
            }
            return new Vector3I[0];
        }

        /// <summary>Where a lift's platform lets people off. It joins two places when two positions reach other rooms or levels, or one a room and another the outside.</summary>
        Ride Read(Lift lift, Frame frame, HashSet<Vector3I> walked)
        {
            var near = lift.Positions.Select(p => p.SelectMany(c => c.Neighbours().Concat(new[] { c })).Where(c => walked.Contains(c) || m_air.RoomOf.ContainsKey(c)).Set()).ToList();
            var rooms = near.Select(n => n.Where(m_air.RoomOf.ContainsKey).Select(c => m_air.RoomOf[c]).Distinct().OrderBy(r => r).ToList()).ToList();
            var levels = near.Select(n => n.Where(walked.Contains).Select(c => Frame.Along(c, frame.Up)).Distinct().OrderBy(l => l).ToList()).ToList();
            var outside = lift.Positions.Select((p, i) => near[i].Count == 0 && p.Any(c => m_air.Envelope.Open.Contains(c.Next(frame.Up)))).ToList();
            int reached = near.Select((n, i) => n.Count == 0 ? null : string.Join(",", rooms[i]) + "|" + string.Join(",", levels[i])).Where(r => r != null).Distinct().Count();
            // (a swung flap that meets a walkway at one end is no way out, but for one named a ramp)
            bool leaves = reached > 0 && outside.Contains(true) && (lift.Kind != "arc" || lift.IsNamed);
            return new Ride { Lift = lift, Ends = rooms.Select((r, i) => r.Count == 0 && outside[i] ? new List<int> { -1 } : r).ToList(), Levels = levels, Joins = reached >= 2 || leaves };
        }
    }
}
