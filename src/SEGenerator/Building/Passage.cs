using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Building
{
    /// <summary>
    /// Where people walk in a design being built, kept up with what's put in its rooms: the places the walk found a character to
    /// stand in, less those the new blocks' own shapes take, and what's still reached of the rest.
    /// </summary>
    public sealed class Passage
    {
        const double RoomKeeps = 0.5;           // of the cells a room was walked in: less, and it's a store cupboard

        readonly Site m_site;
        Walk m_walk;
        readonly Air m_air;
        readonly HashSet<Vector3I> m_inside;            // (a walk over the hull may be built on)
        HashSet<Vector3I> m_places, m_standing;         // (never changed: another takes its place); and their cells, once asked for
        Dictionary<Vector3I, int> m_was;       // how many places each cell had
        Dictionary<int, int> m_rooms;          // how many cells of each room were walked
        Dictionary<Block, List<(Vector3I place, Vector3D eyes, Vector3D point)>> m_ways;     // to look at each block people use, those of the walk and those of blocks added
        Dictionary<(Block, int), List<Block>> m_blind = new Dictionary<(Block, int), List<Block>>();       // the ways to look at blocks that something was put in, and what
        readonly HashSet<Block> m_gone = new HashSet<Block>();                      // the blocks nobody needs to get at any more

        public Passage(Site site, Design design)
        {
            m_site = site;
            m_walk = design.Walk;
            m_air = design.Air;
            m_inside = design.Air.Envelope.Volume;
            m_places = m_walk.Places.Set();
            m_ways = new Dictionary<Block, List<(Vector3I, Vector3D, Vector3D)>>(m_walk.Ways);
            m_was = m_places.GroupBy(m_walk.CellOf, Vector3I.Comparer).ToDictionary(g => g.Key, g => g.Count(), Vector3I.Comparer);
            m_rooms = RoomsOf(m_was.Keys);
        }

        /// <summary>The walk it goes by: another once a shut-off space is opened.</summary>
        internal Walk Walk => m_walk;

        /// <summary>Whether people still stand in a cell.</summary>
        public bool Stands(Vector3I c) => (m_standing ?? (m_standing = m_places.Select(m_walk.CellOf).Set())).Contains(c);

        (Walk of, Dictionary<Vector3I, List<Vector3I>> places) m_byCell;                // the walk's places as it was made: people may stand on fewer since

        /// <summary>The places people stand at in a box of cells.</summary>
        IEnumerable<Vector3I> PlacesIn(Vector3I low, Vector3I high)
        {
            if (m_byCell.of != m_walk)
                m_byCell = (m_walk, m_walk.Places.GroupBy(m_walk.CellOf, Vector3I.Comparer).ToDictionary(g => g.Key, g => g.ToList(), Vector3I.Comparer));
            for (var it = new Vector3I_RangeIterator(ref low, ref high); it.IsValid(); it.MoveNext())
                if (m_byCell.places.TryGetValue(it.Current, out var at))
                    foreach (var p in at.Where(m_places.Contains))
                        yield return p;
        }

        Dictionary<int, int> RoomsOf(IEnumerable<Vector3I> cells) => cells.Where(m_air.RoomOf.ContainsKey).GroupBy(c => m_air.RoomOf[c]).ToDictionary(g => g.Key, g => g.Count());

        /// <summary>Whether people still get everywhere in the hull they did but for the cells the blocks stand in, still use every block they did, and
        /// every room stays one. If so, that's how it is from now on.</summary>
        /// <param name="closed">Cells they needn't get to any more.</param>
        /// <param name="gone">Blocks taken away: nobody stands on them now, but where something else holds them up as high.</param>
        /// <param name="moved">What's gone may stand elsewhere since, and isn't used from where it was.</param>
        /// <param name="filled">The room may be left with little floor, as an airlock is.</param>
        public bool Keeps(IReadOnlyList<Block> added, HashSet<Vector3I> closed = null, IReadOnlyList<Block> gone = null, bool moved = false, bool filled = false)
        {
            if (added.Any(b => b.Cells().Any(m_walk.LadderEnds.Contains)))
                return false;
            int tall = (int)Math.Ceiling(m_walk.Height / m_site.Grid.CellSize) + 1;
            var taken = new HashSet<Vector3I>(added.SelectMany(b =>
            {
                Vector3I low = b.Min - tall, high = b.Max + tall;
                return PlacesIn(low, high).Where(p => Meets(b, m_walk.BodyAt(p))).ToList();
            }), Vector3I.Comparer);
            foreach (var g in gone ?? new Block[0])
            {
                Vector3I low = g.Min - tall, high = g.Max + tall;
                taken.UnionWith(PlacesIn(low, high).Where(p => Meets(g, SoleAt(p)) && !StandsOn(p)).ToList());
            }
            if (closed != null)
                taken.UnionWith(m_places.Where(p => closed.Contains(m_walk.CellOf(p))));
            var left = taken.Count == 0 ? m_places : m_walk.Again(m_places, taken);
            if (taken.Count > 0)
            {
                var stands = left.Select(m_walk.CellOf).Set();
                if (m_places.Select(m_walk.CellOf).Distinct(Vector3I.Comparer).Any(c => m_inside.Contains(c) && !stands.Contains(c) && !m_site.Cells.ContainsKey(c) && closed?.Contains(c) != true))
                    return false;
                var rooms = RoomsOf(stands);
                if (!filled && m_rooms.Any(r => (rooms.TryGetValue(r.Key, out int n) ? n : 0) < RoomKeeps * r.Value))
                    return false;
            }
            // (another look of a block is still the one people use)
            var went = (gone ?? new Block[0]).Where(g => m_ways.ContainsKey(g) && (moved || !added.Any(b => IsSame(b, g) || g.Data.EntityId == 0 && b.Type == g.Type))).Where(g => !m_gone.Contains(g)).ToList();
            var blind = new List<((Block, int) way, Block by)>();
            foreach (var w in m_ways.Where(w => !m_gone.Contains(w.Key) && !went.Contains(w.Key)))
            {
                bool any = false;
                for (int i = 0; i < w.Value.Count; i++)
                {
                    var (place, eyes, point) = w.Value[i];
                    if (!left.Contains(place))
                        continue;
                    int before = blind.Count;
                    blind.AddRange(added.Where(b => !IsSame(b, w.Key) && IsNear(b, eyes, point) && Meets(b, (eyes, point, 0.01))).Select(b => ((w.Key, i), b)));
                    any |= blind.Count == before && !(m_blind.TryGetValue((w.Key, i), out var by) && by.Any(b => m_site.Cells.TryGetValue(b.Min, out var there) && there == b));     // (what was put there may have gone again)
                }
                if (!any)
                    return false;
            }
            foreach (var (way, by) in blind)
            {
                if (!m_blind.TryGetValue(way, out var all))
                    m_blind[way] = all = new List<Block>();
                all.Add(by);
            }
            m_gone.UnionWith(went);
            var were = (m_places, m_standing);
            (m_places, m_standing) = (left, left == m_places ? m_standing : null);
            m_site.OnBack(() =>
            {
                (m_places, m_standing) = were;
                foreach (var (way, by) in blind)
                    m_blind[way].Remove(by);
                m_gone.ExceptWith(went);
            });
            return true;
        }

        /// <summary>Nobody needs to get at some blocks any more.</summary>
        internal void Forget(IEnumerable<Block> blocks)
        {
            var went = blocks.Where(b => m_ways.ContainsKey(b) && !m_gone.Contains(b)).ToList();
            m_gone.UnionWith(went);
            m_site.OnBack(() => m_gone.ExceptWith(went));
        }

        /// <summary>Goes by another walk of the site as it stands, where that reaches some cells and everything people did before; whether it does.</summary>
        /// <param name="but">A cell something now stands in.</param>
        public bool Follow(Walk walk, HashSet<Vector3I> reached, Vector3I but)
        {
            var ways = walk.Ways.Where(w => m_site.Cells.ContainsKey(w.Key.Min)).GroupBy(w => m_site.Cells[w.Key.Min]).ToDictionary(g => g.Key, g => g.First().Value);
            var places = walk.Places.Set();
            var stands = places.Select(walk.CellOf).Set();
            if (!stands.Overlaps(reached) || m_places.Select(m_walk.CellOf).Distinct(Vector3I.Comparer).Any(c => c != but && !stands.Contains(c)) || m_ways.Keys.Any(b => !m_gone.Contains(b) && !ways.ContainsKey(b) && !ways.Keys.Any(o => IsSame(o, b))))
                return false;
            var were = (m_walk, m_ways, m_places, m_standing, m_was, m_rooms, m_blind);
            (m_walk, m_ways, m_places, m_standing, m_blind) = (walk, ways, places, stands, new Dictionary<(Block, int), List<Block>>());
            m_was = places.GroupBy(walk.CellOf, Vector3I.Comparer).ToDictionary(g => g.Key, g => g.Count(), Vector3I.Comparer);
            m_rooms = RoomsOf(m_was.Keys);
            m_site.OnBack(() => (m_walk, m_ways, m_places, m_standing, m_was, m_rooms, m_blind) = were);
            return true;
        }

        /// <summary>The cells people stand in.</summary>
        public IReadOnlyCollection<Vector3I> Standing => m_standing ?? (m_standing = m_places.Select(m_walk.CellOf).Set());

        /// <summary>Whether people can use a block added, from where they stand now; if so, what's added after it must leave them that. One with nothing to use is only for show.</summary>
        public bool IsUsable(Block b)
        {
            const int Kept = 12, Tried = 60;
            if (!(b.Def?.UsePoints.Count > 0))
                return true;
            b.Orientation.GetMatrix(out Matrix pose);
            var middle = new Vector3D(b.Centre) * m_site.Grid.CellSize;
            int near = (int)Math.Ceiling(b.Def.UsePoints.Max(p => p.range) / m_site.Grid.CellSize);
            Vector3I low = b.Min - near, high = b.Max + near;
            var from = m_places.Where(p => m_walk.CellOf(p).IsInsideInclusiveEnd(low, high)).Select(p => (place: p, eyes: m_walk.EyesAt(p))).ToList();
            var ways = new List<(Vector3I, Vector3D, Vector3D)>();
            foreach (var (at, range) in b.Def.UsePoints)
            {
                var point = middle + Vector3D.TransformNormal(at, pose);
                ways.AddRange(from.Where(f => Vector3D.Distance(f.eyes, point) <= range).OrderBy(f => Vector3D.DistanceSquared(f.eyes, point)).Take(Tried).Where(f => IsInSight(f.eyes, point, b)).Take(Kept)
                    .Select(f => (f.place, f.eyes, point)));
            }
            if (ways.Count == 0)
                return false;
            m_ways[b] = ways;
            m_site.OnBack(() => m_ways.Remove(b));
            return true;
        }

        /// <summary>Whether nothing but doors, which open, stands between somebody's eyes and a point of a block's.</summary>
        bool IsInSight(Vector3D eyes, Vector3D point, Block of)
        {
            double cell = m_site.Grid.CellSize;
            Vector3I low = Vector3I.Round(Vector3D.Min(eyes, point) / cell) - 1, high = Vector3I.Round(Vector3D.Max(eyes, point) / cell) + 1;
            var seen = new HashSet<Block> { of };
            for (var it = new Vector3I_RangeIterator(ref low, ref high); it.IsValid(); it.MoveNext())
                if (m_site.Cells.TryGetValue(it.Current, out var b) && seen.Add(b) && !b.IsDoor && IsNear(b, eyes, point) && Meets(b, (eyes, point, 0.01)))
                    return false;
            return true;
        }

        /// <summary>What holds a character up at a place: a little below its feet, as wide as they are.</summary>
        (Vector3D from, Vector3D to, double radius) SoleAt(Vector3I p)
        {
            const double Under = 0.25;                  // metres: a place stands no more than a step over its floor
            var (feet, head, radius) = m_walk.BodyAt(p);
            var under = Vector3D.Normalize(feet - head) * Under;
            return (feet + under, feet + under, radius);
        }

        bool StandsOn(Vector3I p)
        {
            var sole = SoleAt(p);
            Vector3I low = m_walk.CellOf(p) - 1, high = low + 2;
            for (var it = new Vector3I_RangeIterator(ref low, ref high); it.IsValid(); it.MoveNext())
                if (m_site.Cells.TryGetValue(it.Current, out var b) && Meets(b, sole))
                    return true;
            return false;
        }

        /// <summary>A block in another look is still the one people use.</summary>
        static bool IsSame(Block a, Block b) => a == b || a.Data.EntityId != 0 && a.Data.EntityId == b.Data.EntityId;

        /// <summary>Whether a line in the grid's metres comes by a block's cells.</summary>
        bool IsNear(Block b, Vector3D from, Vector3D to)
        {
            double cell = m_site.Grid.CellSize;
            Vector3D low = (new Vector3D(b.Min) - 1) * cell, high = (new Vector3D(b.Max) + 1) * cell, least = Vector3D.Min(from, to), most = Vector3D.Max(from, to);
            return least.X <= high.X && least.Y <= high.Y && least.Z <= high.Z && most.X >= low.X && most.Y >= low.Y && most.Z >= low.Z;
        }

        /// <summary>Whether a capsule in the grid's metres meets a block's shape.</summary>
        bool Meets(Block b, (Vector3D from, Vector3D to, double radius) capsule)
        {
            double cell = m_site.Grid.CellSize;
            b.Orientation.GetMatrix(out Matrix pose);
            var back = Matrix.Transpose(pose);
            var middle = new Vector3D(b.Centre);
            return b.Def?.Game.HasPhysics != false && (b.Def == null || Bodies.Meets(b.Def, Vector3D.TransformNormal(capsule.from / cell - middle, back), Vector3D.TransformNormal(capsule.to / cell - middle, back), capsule.radius / cell));
        }
    }
}
