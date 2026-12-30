using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>False walls: what's behind one along a room's wall is dead space, where machines may stand unseen.</summary>
    public sealed partial class Targets
    {
        const int ClosetsMost = 3;                      // for one target
        const int RunsTried = 12;

        /// <summary>
        /// Walls off a strip along a wall of a room machines may stand in, from floor to ceiling, with the design's own armour cube: as
        /// deep as the machine is, as long as what's still to add needs, twice where changes are mirrored. It stands only where a machine
        /// fits behind it and people keep their way. Its cells, or null.
        /// </summary>
        HashSet<Vector3I> Closet(BlockDef machine, IReadOnlyList<MyBlockOrientation> poses, int copies)
        {
            var cube = m_site.Blocks.Where(b => b.Def != null && b.Extent == Vector3I.One && Analysis.Shell.IsArmour(b) && b.Subtype.EndsWith("ArmorBlock")).GroupBy(b => (b.Def, b.Data.ColorMaskHSV, b.Data.SkinSubtypeId))
                .OrderByDescending(g => g.Count()).FirstOrDefault()?.First();
            if (cube == null)
                return null;
            Direction up = m_design.Frame.Up, down = Base6Directions.GetFlippedDirection(up);
            var boxes = poses.Select(p => (pose: p, reach: Growth.Reach(machine, p) + 1)).ToList();
            var tried = new List<(int off, List<Vector3I> run, Direction wall, int deep, int length)>();
            foreach (var wall in Cells.Around.Where(d => Frame.Square(d, up)))
            {
                var along = Base6Directions.GetCross(wall, up);
                // the pose that takes least of the room's width, then of its length
                var box = boxes.Select(b => (deep: Size(b.reach, wall), wide: Size(b.reach, along), tall: Size(b.reach, up))).OrderBy(b => b.deep).ThenBy(b => b.wide).First();
                var out_ = Base6Directions.GetFlippedDirection(wall);
                bool IsFloor(Vector3I c) => IsHost(c) && m_first.Contains(c.Next(down));
                bool Starts(Vector3I c)
                {
                    if (!m_first.Contains(c.Next(wall)))
                        return false;
                    for (int k = 0; k <= box.deep; k++)          // (the wall stands on the last)
                        if (!IsFloor(c + Base6Directions.GetIntVector(out_) * k))
                            return false;
                    return true;
                }
                var starts = Hosts.Keys.Where(Starts).Set();
                foreach (var first in starts.Where(c => !starts.Contains(c.Next(Base6Directions.GetFlippedDirection(along)))).ToList())
                {
                    var run = new List<Vector3I> { first };
                    while (starts.Contains(run[run.Count - 1].Next(along)))
                        run.Add(run[run.Count - 1].Next(along));
                    int rows = Math.Max(1, run.Min(c => Column(c).Count) / box.tall);
                    int length = (copies + rows - 1) / rows * box.wide;
                    if (run.Count >= box.wide)
                        tried.Add((Math.Abs(run.Count - length) + (run.Count < length ? 1000 : 0), run, wall, box.deep, length));
                }
            }
            foreach (var (_, run, wall, deep, length) in tried.OrderBy(t => t.off).ThenBy(t => t.run[0].X).ThenBy(t => t.run[0].Y).ThenBy(t => t.run[0].Z).Take(RunsTried))
            {
                var into = -Base6Directions.GetIntVector(wall);
                var closet = run.Take(length).SelectMany(c => Enumerable.Range(0, deep).SelectMany(k => Column(c + into * k))).Set();
                if (Mirror is (int axis, double plane))
                {
                    var twin = closet.Select(c => { c[axis] = (int)Math.Round(2 * plane) - c[axis]; return c; }).Set();
                    if (twin.Overlaps(closet) || !twin.All(IsHost))
                        continue;
                    closet.UnionWith(twin);
                }
                int mark = m_site.Mark;
                if (WallOff(closet, cube, up) && Passage.Keeps(m_walls, closet) && boxes.Any(b => closet.Any(c => Holds(closet, c, b.reach))))
                {
                    var hosts = closet.Concat(m_walls.Select(w => w.Min)).Where(Hosts.ContainsKey).ToDictionary(c => c, c => Hosts[c], Vector3I.Comparer);
                    var kept = closet.Where(m_rooms.Kept.Contains).ToList();
                    foreach (var c in hosts.Keys)
                        Hosts.Remove(c);
                    m_rooms.Kept.ExceptWith(kept);
                    m_rooms.Closed.UnionWith(closet);
                    m_site.OnBack(() =>
                    {
                        foreach (var h in hosts)
                            Hosts[h.Key] = h.Value;
                        m_rooms.Kept.UnionWith(kept);
                        m_rooms.Closed.ExceptWith(closet);
                    });
                    Warnings.Add(string.Format("a false wall in the room ({0}) hides a closet of {1} cells for {2}: {3} blocks; --machinery-rooms walls does without", string.Join(", ", hosts.Values.Distinct()), closet.Count,
                        machine.Game.Id.SubtypeName == "" ? machine.Key : machine.Game.Id.SubtypeName, m_walls.Count));
                    return closet;
                }
                m_site.Back(mark);
            }
            return null;

            List<Vector3I> Column(Vector3I c)
            {
                var all = new List<Vector3I>();
                for (; IsHost(c); c = c.Next(up))
                    all.Add(c);
                return all;
            }
        }

        readonly List<Block> m_walls = new List<Block>();       // of the closet being tried

        bool IsHost(Vector3I c) => Hosts.ContainsKey(c) && m_site.IsFree(c) && !m_router.IsWorked(c);
        static int Size(Vector3I extent, Direction d) => Math.Abs(Vector3I.Dot(extent, Base6Directions.GetIntVector(d)));

        static bool Holds(HashSet<Vector3I> cells, Vector3I min, Vector3I extent)
        {
            var max = min + extent - 1;
            for (var it = new Vector3I_RangeIterator(ref min, ref max); it.IsValid(); it.MoveNext())
                if (!cells.Contains(it.Current))
                    return false;
            return true;
        }

        /// <summary>Closes some cells off from the room beside them; false where they'd stay open above or onto a doorway.</summary>
        bool WallOff(HashSet<Vector3I> closet, Block cube, Direction up)
        {
            m_walls.Clear();
            foreach (var c in closet.SelectMany(c => Cells.Around.Select(d => (cell: c.Next(d), d))).Where(n => !closet.Contains(n.cell) && m_site.IsFree(n.cell)).GroupBy(n => n.cell, Vector3I.Comparer)
                .OrderBy(g => Frame.Along(g.Key, up)))
            {
                if (!Hosts.ContainsKey(c.Key) || c.Any(n => !Frame.Square(n.d, up)))
                    return false;
                var wall = m_site.Like(cube, cube.Def, c.Key, cube.Orientation);
                m_site.Add(wall);
                m_walls.Add(wall);
                if (IsBurnt(wall) || !m_site.Holds(wall))
                    return false;
            }
            return m_walls.Count > 0;
        }
    }
}
