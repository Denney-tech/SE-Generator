using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Definitions;
using SEGenerator.Analysis;
using VRageMath;

namespace SEGenerator.Building
{
    /// <summary>
    /// Where people are: the cells they walk, the open air those are in (a tall room's upper air, a hall's headroom), and what of it stays
    /// clear. What's left of the hull's empty cells is dead space, where machinery and conveyors may go.
    /// </summary>
    public sealed class RoomSpace
    {
        // what doesn't close a room's air off to the eye
        internal static readonly HashSet<string> SeenThrough = new HashSet<string> { "catwalks", "stairs and ramps", "corridors and passages", "passages", "ladders", "railings and trim" };

        public readonly HashSet<Vector3I> Walk, Open;
        /// <summary>The cells nothing is built in: the walk, and the open air up to its zone's ceiling.</summary>
        public readonly HashSet<Vector3I> Kept;
        /// <summary>The empty cells of the rooms that are none, where rooms may change: nobody walks in, no door opens onto them and nobody sits there.</summary>
        public readonly HashSet<Vector3I> Voids = new HashSet<Vector3I>(Vector3I.Comparer);
        /// <summary>Open cells walled off since.</summary>
        public readonly HashSet<Vector3I> Closed = new HashSet<Vector3I>(Vector3I.Comparer);
        /// <summary>How many cells each open one is over the walk.</summary>
        public readonly Dictionary<Vector3I, int> Height = new Dictionary<Vector3I, int>(Vector3I.Comparer);

        readonly HashSet<Vector3I> m_hull;

        /// <summary>Opens the air round some cells, as far as nothing closes it off to the eye; the cells it adds.</summary>
        List<Vector3I> Spread(Site site, IEnumerable<Vector3I> from)
        {
            var added = new List<Vector3I>();
            var todo = new Queue<Vector3I>(from);
            while (todo.Count > 0)
                foreach (var n in todo.Dequeue().Neighbours())
                    if (m_hull.Contains(n) && !site.Others.Contains(n) && (!site.Cells.TryGetValue(n, out var b) || SeenThrough.Contains(b.Family)) && Open.Add(n))
                    {
                        added.Add(n);
                        todo.Enqueue(n);
                    }
            return added;
        }

        /// <summary>Takes in where people have come to walk since.</summary>
        internal void Reach(Site site, Passage passage)
        {
            var walked = passage.Standing.Where(c => m_hull.Contains(c) && Walk.Add(c)).ToList();
            var open = walked.Where(Open.Add).ToList();
            open.AddRange(Spread(site, walked));
            var kept = open.Where(Kept.Add).ToList();
            site.OnBack(() =>
            {
                Walk.ExceptWith(walked);
                Open.ExceptWith(open);
                Kept.ExceptWith(kept);
            });
        }

        /// <param name="ceiling">The height in cells a zone keeps clear, the walk's own cell counted (null: all of it); with none given every room stays as it was built.</param>
        /// <param name="mayChange">Rooms may change: a void nobody gets into is dead space.</param>
        public RoomSpace(Site site, Design design, Func<string, int?> ceiling = null, bool mayChange = false)
        {
            var hull = design.Air.Envelope.Volume;
            var up = design.Frame.Up;
            m_hull = hull;
            Walk = design.Walk.Reached.Where(hull.Contains).Set();
            Open = Walk.Set();
            Spread(site, Walk);

            Vector3I over = Base6Directions.GetIntVector(up);
            Vector3I Column(Vector3I c) => c - over * Frame.Along(c, up);
            var levels = Walk.GroupBy(Column, Vector3I.Comparer).ToDictionary(g => g.Key, g => g.Select(c => Frame.Along(c, up)).OrderBy(l => l).ToList(), Vector3I.Comparer);
            var decks = Walk.Select(c => Frame.Along(c, up)).Distinct().OrderBy(l => l).ToList();
            foreach (var c in Open)
            {
                int at = Frame.Along(c, up);
                int? Under(List<int> of) => of.Any(l => l <= at) ? of.Last(l => l <= at) : (int?)null;
                Height[c] = at - ((levels.TryGetValue(Column(c), out var own) ? Under(own) : null) ?? Under(decks) ?? at);      // (over machinery: from the nearest deck below)
            }
            if (mayChange && Walk.Count > 0)
            {
                var entered = new HashSet<int>(design.Air.Doors.Values.SelectMany(d => d));
                bool IsLived(Vector3I c) => Open.Contains(c) || site.Cells.TryGetValue(c, out var b) && b.Def?.Game is MyCockpitDefinition;
                Voids.UnionWith(design.Air.Rooms.Where((r, i) => !entered.Contains(i) && !r.Cells.Any(IsLived)).SelectMany(r => r.Cells).Where(c => !site.Cells.ContainsKey(c)));
            }
            var nooks = design.Air.Rooms.SelectMany(r => r.Cells).Where(c => !site.Cells.ContainsKey(c) && !Open.Contains(c) && !Voids.Contains(c));     // (another nobody walks isn't dead space either)
            if (ceiling == null)
            {
                Kept = Open.Concat(nooks).Set();
                return;
            }
            var zones = design.Uses.Rooms.ZoneOf;
            string Zone(Vector3I c) => zones.TryGetValue(c, out var zone) || zones.TryGetValue(c - over * Height[c], out zone) ? zone : null;
            Kept = Open.Where(c => Walk.Contains(c) || !(ceiling(Zone(c)) is int most) || Height[c] < most).Concat(nooks).Set();
        }
    }

    /// <summary>The air a design's rooms hold, kept up with what's built: whether a change would let it out.</summary>
    public sealed class Seal
    {
        readonly Site m_site;
        readonly HashSet<Vector3I> m_kept;              // what holds air: where people are, and every sealed room beside
        readonly HashSet<Vector3I> m_space;             // what the air outside reaches
        readonly Vector3I m_low, m_high;

        public Seal(Site site, RoomSpace rooms, Design design)
        {
            m_site = site;
            m_kept = rooms.Open.Concat(design.Air.Rooms.Where(r => r.Sealed).SelectMany(r => r.Cells)).Set();
            m_space = design.Air.Space.Set();
            m_kept.ExceptWith(m_space);
            m_low = site.Grid.Min - 1;
            m_high = site.Grid.Max + 1;
        }

        /// <summary>... of a grid nobody walks: its sealed rooms.</summary>
        public Seal(Site site, Air air)
        {
            m_site = site;
            m_kept = air.Rooms.Where(r => r.Sealed).SelectMany(r => r.Cells).Set();
            m_space = air.Space.Set();
            m_kept.ExceptWith(m_space);
            m_low = site.Grid.Min - 1;
            m_high = site.Grid.Max + 1;
        }

        bool IsSpace(Vector3I c) => !c.IsInsideInclusiveEnd(m_low, m_high) || m_space.Contains(c);

        /// <summary>Whether air from outside would come into a cell with nothing in it.</summary>
        public bool Shuts(Vector3I c) => Cells.Around.Any(d => c.Next(d) is var n && IsSpace(n) && !(m_site.Cells.TryGetValue(n, out var b) && b.Seals(n, Base6Directions.GetFlippedDirection(d))));

        /// <summary>Whether the rooms keep their air with the blocks in some cells changed. If they do, that's how it is from now on.</summary>
        public bool Holds(IEnumerable<Vector3I> changed)
        {
            // (a cell that was open to space and is filled isn't any more: opened again, the air must be followed through it anew)
            var now = changed.ToList();
            var were = now.Where(m_space.Remove).ToList();
            var grown = new List<Vector3I>();
            var seen = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var c in now)
                if (!Air.IsSolid(m_site.Cells, c) && Cells.Around.Any(d => IsSpace(c.Next(d)) && Air.Passes(m_site.Cells, c, d)) && seen.Add(c))
                    grown.Add(c);
            for (int i = 0; i < grown.Count; i++)
            {
                if (m_kept.Contains(grown[i]))
                {
                    m_space.UnionWith(were);
                    return false;
                }
                foreach (var d in Cells.Around)
                {
                    var n = grown[i].Next(d);
                    if (!IsSpace(n) && !Air.IsSolid(m_site.Cells, n) && Air.Passes(m_site.Cells, grown[i], d) && seen.Add(n))
                        grown.Add(n);
                }
            }
            var news = grown.Where(m_space.Add).ToList();
            m_site.OnBack(() =>
            {
                m_space.ExceptWith(news);
                m_space.UnionWith(were);
            });
            return true;
        }
    }
}
