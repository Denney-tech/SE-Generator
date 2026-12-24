using System;
using System.Collections.Generic;
using System.Linq;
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
        /// <summary>Open cells walled off since.</summary>
        public readonly HashSet<Vector3I> Closed = new HashSet<Vector3I>(Vector3I.Comparer);
        /// <summary>How many cells each open one is over the walk.</summary>
        public readonly Dictionary<Vector3I, int> Height = new Dictionary<Vector3I, int>(Vector3I.Comparer);

        /// <param name="ceiling">The height in cells a zone keeps clear, the walk's own cell counted (null: all of it); with none given every room stays as it was built.</param>
        public RoomSpace(Site site, Design design, Func<string, int?> ceiling = null)
        {
            var hull = design.Air.Envelope.Volume;
            var up = design.Frame.Up;
            Walk = design.Walk.Reached.Where(hull.Contains).Set();
            Open = Walk.Set();
            var todo = new Queue<Vector3I>(Walk);
            while (todo.Count > 0)
                foreach (var n in todo.Dequeue().Neighbours())
                    if (hull.Contains(n) && !site.Others.Contains(n) && (!site.Cells.TryGetValue(n, out var b) || SeenThrough.Contains(b.Family)) && Open.Add(n))
                        todo.Enqueue(n);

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
            if (ceiling == null)
            {
                Kept = Open.Concat(design.Air.Rooms.SelectMany(r => r.Cells).Where(c => !site.Cells.ContainsKey(c))).Set();     // (a nook nobody walks isn't dead space either)
                return;
            }
            var zones = design.Uses.Rooms.ZoneOf;
            string Zone(Vector3I c) => zones.TryGetValue(c, out var zone) || zones.TryGetValue(c - over * Height[c], out zone) ? zone : null;
            Kept = Open.Where(c => Walk.Contains(c) || !(ceiling(Zone(c)) is int most) || Height[c] < most).Set();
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
            m_low = site.Grid.Min - 1;
            m_high = site.Grid.Max + 1;
        }

        /// <summary>... of a grid nobody walks: its sealed rooms.</summary>
        public Seal(Site site, Air air)
        {
            m_site = site;
            m_kept = air.Rooms.Where(r => r.Sealed).SelectMany(r => r.Cells).Set();
            m_space = air.Space.Set();
            m_low = site.Grid.Min - 1;
            m_high = site.Grid.Max + 1;
        }

        bool IsSpace(Vector3I c) => !c.IsInsideInclusiveEnd(m_low, m_high) || m_space.Contains(c);

        /// <summary>Whether the rooms keep their air with the blocks in some cells changed. If they do, that's how it is from now on.</summary>
        public bool Holds(IEnumerable<Vector3I> changed)
        {
            var grown = new List<Vector3I>();
            var seen = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var c in changed)
                if (!Air.IsSolid(m_site.Cells, c) && Cells.Around.Any(d => IsSpace(c.Next(d)) && Air.Passes(m_site.Cells, c, d)) && seen.Add(c))
                    grown.Add(c);
            for (int i = 0; i < grown.Count; i++)
            {
                if (m_kept.Contains(grown[i]) && !IsSpace(grown[i]))
                    return false;
                foreach (var d in Cells.Around)
                {
                    var n = grown[i].Next(d);
                    if (!IsSpace(n) && !Air.IsSolid(m_site.Cells, n) && Air.Passes(m_site.Cells, grown[i], d) && seen.Add(n))
                        grown.Add(n);
                }
            }
            var news = grown.Where(m_space.Add).ToList();
            m_site.OnBack(() => m_space.ExceptWith(news));
            return true;
        }
    }
}
