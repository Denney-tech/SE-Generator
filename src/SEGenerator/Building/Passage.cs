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
        readonly Walk m_walk;
        readonly Air m_air;
        readonly HashSet<Vector3I> m_inside;            // (a walk over the hull may be built on)
        HashSet<Vector3I> m_places, m_standing;         // (never changed: another takes its place); and their cells, once asked for
        readonly Dictionary<Vector3I, int> m_was;       // how many places each cell had
        readonly Dictionary<int, int> m_rooms;          // how many cells of each room were walked

        public Passage(Site site, Design design)
        {
            m_site = site;
            m_walk = design.Walk;
            m_air = design.Air;
            m_inside = design.Air.Envelope.Volume;
            m_places = m_walk.Places.Set();
            m_was = m_places.GroupBy(m_walk.CellOf, Vector3I.Comparer).ToDictionary(g => g.Key, g => g.Count(), Vector3I.Comparer);
            m_rooms = RoomsOf(m_was.Keys);
        }

        /// <summary>Whether people still stand in a cell.</summary>
        public bool Stands(Vector3I c) => (m_standing ?? (m_standing = m_places.Select(m_walk.CellOf).Set())).Contains(c);

        Dictionary<int, int> RoomsOf(IEnumerable<Vector3I> cells) => cells.Where(m_air.RoomOf.ContainsKey).GroupBy(c => m_air.RoomOf[c]).ToDictionary(g => g.Key, g => g.Count());

        /// <summary>Whether people still get everywhere in the hull they did but for the cells the blocks stand in, still use every block they did, and
        /// every room stays one. If so, that's how it is from now on.</summary>
        /// <param name="closed">Cells they needn't get to any more.</param>
        public bool Keeps(IReadOnlyList<Block> added, HashSet<Vector3I> closed = null)
        {
            int tall = (int)Math.Ceiling(m_walk.Height / m_site.Grid.CellSize) + 1;
            var taken = new HashSet<Vector3I>(added.SelectMany(b =>
            {
                Vector3I low = b.Min - tall, high = b.Max + tall;
                return m_places.Where(p => m_walk.CellOf(p).IsInsideInclusiveEnd(low, high)).Where(p => Meets(b, m_walk.BodyAt(p))).ToList();
            }), Vector3I.Comparer);
            if (closed != null)
                taken.UnionWith(m_places.Where(p => closed.Contains(m_walk.CellOf(p))));
            var left = taken.Count == 0 ? m_places : m_walk.Again(m_places, taken);
            if (taken.Count > 0)
            {
                var stands = left.Select(m_walk.CellOf).Set();
                if (m_places.Select(m_walk.CellOf).Distinct(Vector3I.Comparer).Any(c => m_inside.Contains(c) && !stands.Contains(c) && !m_site.Cells.ContainsKey(c) && closed?.Contains(c) != true))
                    return false;
                var rooms = RoomsOf(stands);
                if (m_rooms.Any(r => (rooms.TryGetValue(r.Key, out int n) ? n : 0) < RoomKeeps * r.Value))
                    return false;
            }
            if (!m_walk.Ways.All(w => w.Value.Any(way => left.Contains(way.place) && !added.Any(b => b != w.Key && Meets(b, (way.eyes, way.point, 0.01))))))
                return false;
            var were = (m_places, m_standing);
            (m_places, m_standing) = (left, left == m_places ? m_standing : null);
            m_site.OnBack(() => (m_places, m_standing) = were);
            return true;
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
