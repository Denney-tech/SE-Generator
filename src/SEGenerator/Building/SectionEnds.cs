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
    /// Where a section that only some stations of the hull take ends: the side that moved out steps up from the one that didn't. The step
    /// is filled with a wedge of the hull's armour, and what the two would let through between them is closed.
    /// </summary>
    sealed partial class Section
    {
        /// <summary>The old blocks something that moves needs the place of.</summary>
        readonly HashSet<Block> m_gone = new HashSet<Block>();
        int m_wedges;

        IEnumerable<Block> Kept => m_grid.Blocks.Where(b => !m_gone.Contains(b));

        /// <summary>Lets the hull's armour give way to what moves onto it; anything else in the way keeps the block that would move there where it is.</summary>
        void GiveWay()
        {
            for (bool changed = true; changed;)
            {
                changed = false;
                foreach (var b in m_moves.Where(b => !m_gone.Contains(b)).ToList())
                {
                    var met = b.Cells().Select(c => At(On(c))).Where(o => o != null && o != b && !m_moves.Contains(o) && !m_gone.Contains(o)).Distinct().ToList();
                    if (met.Count == 0)
                        continue;
                    if (met.All(ArmourShapes.IsHull))
                        m_gone.UnionWith(met);
                    else if (ArmourShapes.IsHull(b))
                        m_gone.Add(b);
                    else
                        m_moves.Remove(b);
                    changed = true;
                }
            }
        }

        /// <summary>What sticks out of the hull on the cut itself, a flange with open space on both sides of it, goes with the side of the hull it's on, as its twin does.</summary>
        IEnumerable<Block> Fins()
        {
            bool IsOut(Vector3I c) => At(c) == null && m_air.Space.Contains(c);
            var cells = m_grid.Cells.Keys.Where(m_slices.Contains).ToList();
            double middle = cells.Count == 0 ? 0 : cells.Average(c => (double)c[m_axis]);
            if ((m_station - middle) * m_slices.Sign <= 0.25)
                return new Block[0];
            return m_slices.At(m_station).Where(b => b.Cells().All(c => Ahead(c) == 0 && IsOut(c.Next(m_way)) && IsOut(c.Next(m_back))) && !b.Cells().SelectMany(c => c.Neighbours()).Any(m_air.RoomOf.ContainsKey));
        }

        /// <summary>The section's two ends along the hull: the last station it has, and the way out of it.</summary>
        IEnumerable<(int station, Direction outward)> Ends()
        {
            var w = m_slices.Within.Value;
            foreach (int side in new[] { 1, -1 })
            {
                var out_ = Vector3I.Zero;
                out_[w.Axis] = side;
                yield return (side > 0 ? w.To : w.From, Base6Directions.GetDirection(out_));
            }
        }

        /// <summary>Fills the steps outside with wedges, a few cells along for each cell out, in the shape and paint of the armour that moved.</summary>
        void Wedges()
        {
            int along = m_slices.Within.Value.Axis, run = Math.Max(1, m_request.Smooth * m_by);
            foreach (var (station, outward) in Ends())
                foreach (var b in m_moves.Where(b => ArmourShapes.IsHull(b) && b.Min[along] == station && !m_gone.Contains(b)).OrderBy(b => b.Min.X).ThenBy(b => b.Min.Y).ThenBy(b => b.Min.Z).ToList())
                {
                    if (At(b.Min.Next(m_way)) != null)
                        continue;                               // (not the hull's outer face)
                    for (int j = 1; j <= run; j++)
                    {
                        var under = b.Min + Base6Directions.GetIntVector(outward) * j;
                        if (!(At(under) is Block o) || m_moves.Contains(o))
                            break;                              // (the old side goes on that far)
                        for (int i = 1; i <= m_by; i++)
                        {
                            var c = In(under, i);
                            if (m_taken.Contains(c) || !m_air.Space.Contains(c))
                                continue;
                            // (from the new side's height at the end down to the old one's, a run farther on)
                            int up = i, far = j;
                            var shape = ArmourShapes.Fitting(b, m_way, outward, (h, a) => up - 1 + h <= m_by * (1 - (far - 1 + a) / run), i == m_by, Used);
                            if (shape is (BlockDef def, MyBlockOrientation pose) && Add(b, def, c, pose, plain: true))
                                m_wedges++;
                        }
                    }
                }
        }

        /// <summary>
        /// Closes what would let air through between the section, what moved, and the hull beyond its ends that didn't: where a shut room's air now
        /// meets an empty cell of other air, that's filled, and where it meets a piece of the hull that isn't tight, a slope, that's made a cube.
        /// </summary>
        /// <returns>Whether there was anything to close: what does may meet the next piece that isn't tight.</returns>
        bool CloseGaps()
        {
            int before = m_walls;
            var cells = Written().Main.Cells;
            var open = new HashSet<Vector3I>(Vector3I.Comparer);
            var tight = new HashSet<int>(m_air.Rooms.Where(r => r.Sealed).Select(r => r.Compartment));
            var w = m_slices.Within.Value;
            // (no farther than the hull goes: the stations asked for may)
            for (int station = Math.Max(w.From, m_grid.Min[w.Axis]) - 1; station <= Math.Min(w.To, m_grid.Max[w.Axis]) + 1; station++)
                foreach (var c in Across(station))
                    if (AirNow(c) is int air && tight.Contains(air))
                        open.UnionWith(Cells.Around.Where(d => Air.Passes(cells, c, d)).Select(d => c.Next(d)).Where(n => AirNow(n) is int other && other != air));
            foreach (var c in open.Sorted())
                Close(c, cells);
            return m_walls > before;
        }

        /// <summary>Fills a cell of the new hull, or makes a cube of its armour there.</summary>
        void Close(Vector3I c, Dictionary<Vector3I, Block> cells)
        {
            if (!cells.TryGetValue(c, out var b))
            {
                if (Add(Floor.like, Floor.def, c, Floor.pose, plain: true))
                    m_walls++;
                return;
            }
            if (!ArmourShapes.IsHull(b))
                return;
            var was = Ahead(c) > m_by ? At(In(c, -m_by)) : At(c);
            if (m_added.RemoveAll(a => a.block.Min == c && a.block.Extent == Vector3I.One) == 0 && (was == null || !m_gone.Add(was)))
                return;
            m_taken.Remove(c);
            if (Add(b, BlockDef.Find(CubeOf(b.Subtype.Contains("Heavy"))), c, MyBlockOrientation.Identity, plain: true))
                m_walls++;
        }

        /// <summary>The cells of the hull's box at a station, as far out as it now goes.</summary>
        IEnumerable<Vector3I> Across(int station)
        {
            Vector3I min = m_grid.Min - m_by, max = m_grid.Max + m_by;
            min[m_slices.Within.Value.Axis] = max[m_slices.Within.Value.Axis] = station;
            for (var it = new Vector3I_RangeIterator(ref min, ref max); it.IsValid(); it.MoveNext())
                yield return it.Current;
        }

        int Used(BlockDef def, MyBlockOrientation pose) => m_used.TryGetValue((def, pose), out int n) ? n : 0;
    }
}
