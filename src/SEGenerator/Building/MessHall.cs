using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>What a mess hall is laid out with.</summary>
    public sealed class MessRequest
    {
        public int Tables { get; private set; } = 2;
        public int Desks { get; private set; } = 4;
        /// <summary>The desks look out through windows set in the hull; and the block those are, where not the design's own flat pane.</summary>
        public bool HasWindows { get; private set; } = true;
        public string Window { get; private set; }

        /// <param name="said">tables=N, desks=N, windows=yes|no or window=TYPE/SUBTYPE.</param>
        public void Set(string said)
        {
            string name = said.Split('=')[0], value = said.Substring(Math.Min(said.Length, name.Length + 1));
            bool isCount = int.TryParse(value, NumberStyles.None, CultureInfo.InvariantCulture, out int n) && n <= 99;
            if (name == "tables" && isCount)
                Tables = n;
            else if (name == "desks" && isCount)
                Desks = n;
            else if (name == "windows" && (value == "yes" || value == "no"))
                HasWindows = value == "yes";
            else if (name == "window" && value.Contains('/'))
                Window = value;
            else
                throw new UserError("--mess takes tables=N, desks=N, windows=yes|no or window=TYPE/SUBTYPE, not \"" + said + "\"");
        }
    }

    public sealed partial class Targets
    {
        const string TableDesk = "Cockpit/LargeBlockDeskCorner", WindowDesk = "Cockpit/LargeBlockDesk";
        static readonly string[] s_panes = { "CubeBlock/Window1x1Flat", "CubeBlock/Window1x1FlatInv" };        // (flat: the others are for corners and slopes)

        /// <summary>
        /// Lays out the mess halls that were added. The game has no dining table, so four corner desks with their chairs make one, each with its corner of the
        /// top to the middle, in the middle of the room. More desks stand at the hull's wall and look out through a window set in it.
        /// </summary>
        void LayMess()
        {
            var halls = m_design.Model.Zoned.Where(z => z.label == "mess hall").ToList();
            if (halls.Count == 0 || Passage == null || !m_site.Grid.Large)
                return;
            Direction up = m_design.Frame.Up, down = Base6Directions.GetFlippedDirection(up);
            var flat = Cells.Around.Where(d => Frame.Square(d, up)).ToList();
            var ask = m_request.Mess;
            BlockDef Pick(string key) => BlockDef.Find(key) is BlockDef def ? m_request.Looks.Choose(def, m_main) : null;
            BlockDef corner = Pick(TableDesk), desk = Pick(WindowDesk);
            string pane = ask.Window ?? m_site.Blocks.Where(b => s_panes.Contains(b.Key)).GroupBy(b => b.Key).OrderByDescending(g => g.Count()).ThenBy(g => g.Key, StringComparer.Ordinal).FirstOrDefault()?.Key ?? s_panes[0];
            if (BlockDef.Find(pane) == null)
                throw new UserError("--mess window=" + pane + ": the game has no such block");
            var window = Pick(pane);
            foreach (var (def, wanted, what) in new[] { (corner, ask.Tables, "tables"), (desk, ask.Desks, "desks") })
                if (def == null && wanted > 0)
                    Warnings.Add("the mess hall has no " + what + ": they need a DLC the build may not use");
            var like = m_site.Blocks.FirstOrDefault(b => s_furnished.Contains(b.Family)) ?? m_site.Blocks[0];
            var fronts = m_site.Blocks.Where(b => b.IsDoor).SelectMany(b => b.Cells()).SelectMany(c => c.Neighbours()).Set();
            int tables = 0, desks = 0, windows = 0;
            m_group = "rooms";
            var mirror = Mirror;
            Vector3I? Twin(Vector3I c)
            {
                if (!(mirror is (int axis, double plane)))
                    return null;
                c[axis] = (int)Math.Round(2 * plane) - c[axis];
                return c;
            }
            foreach (var (_, hall) in halls)
            {
                bool IsFloor(Vector3I c) => hall.Contains(c) && m_site.IsFree(c) && Passage.Stands(c) && !fronts.Contains(c);
                // (at a drop, one step back)
                bool IsEdge(Vector3I c) => flat.Any(d => m_site.IsFree(c.Next(d)) && m_site.IsFree(c.Next(d).Next(down)));
                var round = new HashSet<Vector3I>(Vector3I.Comparer);               // the floor round the tables
                if (corner != null && ask.Tables > 0)
                {
                    var middle = new Vector3D(hall.Average(c => c.X), hall.Average(c => c.Y), hall.Average(c => c.Z));
                    Vector3I a = Base6Directions.GetIntVector(flat[0]), b = Base6Directions.GetIntVector(flat.First(d => Frame.Square(d, flat[0])));
                    var places = new List<(double score, Vector3I[] square, List<Vector3I> ring)>();
                    foreach (var c in hall.Sorted())
                    {
                        var square = new[] { c, c + a, c + b, c + a + b };
                        if (!square.All(x => IsFloor(x) && !IsEdge(x)) || !square.All(x => flat.Any(d => !square.Contains(x.Next(d)) && Passage.Stands(x.Next(d)))))
                            continue;
                        var ring = square.SelectMany(x => flat.Select(d => x.Next(d))).Where(x => !square.Contains(x)).Distinct(Vector3I.Comparer).ToList();
                        places.Add((Vector3D.DistanceSquared(middle, new Vector3D(square[0] + square[3]) / 2) - 2 * ring.Count(Passage.Stands), square, ring));
                    }
                    int its = 0;
                    // (after each its twin on the other side, where the hull has two)
                    var order = new LinkedList<(double, Vector3I[] square, List<Vector3I> ring)>(places.OrderBy(p => p.score));
                    while (order.Count > 0 && its < ask.Tables)
                    {
                        var (_, square, ring) = order.First.Value;
                        order.RemoveFirst();
                        if (square.Any(round.Contains) || !square.All(IsFloor))
                            continue;
                        var centre = new Vector3D(square[0] + square[3]) / 2;
                        var four = square.Select(c => (c, pose: TopTo(corner, centre - new Vector3D(c)))).ToList();
                        if (four.Any(f => f.pose == null) || !Put(four.Select(f => m_site.Like(like, corner, f.c, f.pose.Value, plain: true)).ToList()))
                            continue;
                        round.UnionWith(ring);
                        its++;
                        if (order.FirstOrDefault(p => p.square.All(x => Twin(x) is Vector3I t && square.Contains(t))) is var twin && twin.square != null)
                        {
                            order.Remove(twin);
                            order.AddFirst(twin);
                        }
                    }
                    tables += its;
                }
                int stand = 0;
                // (where a window can be first)
                bool views = ask.HasWindows && window != null;
                var free = desk == null ? new List<Vector3I>() : hall.Sorted().ToList();
                var spots = new LinkedList<Vector3I>(views ? free.Concat(free) : free);
                int looks = views ? free.Count : 0;
                while (spots.Count > 0 && stand < ask.Desks)
                {
                    bool mustView = looks-- > 0;
                    var c = spots.First.Value;
                    spots.RemoveFirst();
                    if (!IsFloor(c) || round.Contains(c) || IsEdge(c))
                        continue;
                    foreach (var d in flat)
                    {
                        var wall = c.Next(d);
                        if (!m_site.Cells.TryGetValue(wall, out var was) || was.Family != "light armour" && was.Family != "heavy armour" || !Air.IsSolid(m_site.Cells, wall) || was.Extent != Vector3I.One || Stay(was)
                            || !m_site.IsFree(wall.Next(d)) || m_design.Air.Envelope.Volume.Contains(wall.Next(d)) || !Passage.Stands(c.Next(Base6Directions.GetFlippedDirection(d))))
                            continue;
                        int mark = m_site.Mark;
                        if (!Put(new List<Block> { m_site.Like(like, desk, c, new MyBlockOrientation(d, up), plain: true) }))
                            continue;
                        bool isGlazed = views && Glaze(was, d);
                        if (mustView && !isGlazed)
                        {
                            m_site.Back(mark);
                            continue;
                        }
                        stand++;
                        windows += isGlazed ? 1 : 0;
                        if (Twin(c) is Vector3I twin && spots.Remove(twin))
                            spots.AddFirst(twin);
                        break;
                    }
                }
                desks += stand;
            }
            Notes.Add(tables + desks == 0 ? "the mess hall has no floor for tables, or for desks at the hull's wall" : string.Format("the mess hall: {0} tables of four corner desks, {1} desks at the hull's wall, {2} of them at a window", tables, desks, windows));

            bool Put(List<Block> blocks)
            {
                int mark = m_site.Mark;
                foreach (var b in blocks)
                    m_site.Add(b);
                if (!blocks.Any(IsBurnt) && m_site.Hang(blocks) && Passage.Keeps(blocks) && blocks.All(Passage.IsUsable))
                    return true;
                m_site.Back(mark);
                return false;
            }

            // a window for a block of the hull, its pane outward, where that holds the air in and all it held up
            bool Glaze(Block was, Direction outward)
            {
                var held = Mounts.Of(was, m_site.Cells).ToList();
                foreach (var pose in Base6Directions.EnumDirections.SelectMany(f => Base6Directions.EnumDirections.Where(u => Frame.Square(f, u)).Select(u => new MyBlockOrientation(f, u))).Where(p => IsPane(window, p, outward)).OrderBy(p => p.Up == up ? 0 : 1))
                {
                    int mark = m_site.Mark;
                    var glass = m_site.Like(was, window, was.Min, pose, plain: true);
                    m_site.Remove(was);
                    m_site.Add(glass);
                    if (m_site.Holds(glass) && m_site.StillTogether(held) && !IsBurnt(glass) && m_seal.Holds(new[] { was.Min }))
                        return true;
                    m_site.Back(mark);
                }
                return false;
            }
        }

        /// <summary>The upright pose in which a corner desk's top reaches into one corner of its cell and its chair is at the other; null for a block that has none.</summary>
        MyBlockOrientation? TopTo(BlockDef def, Vector3D corner)
        {
            const double Out = 0.42, Low = -0.4, High = 0;                          // cells from its middle: to a corner, and up a desk's height
            var up = m_design.Frame.Up;
            var high = new Vector3D(Base6Directions.GetVector(up));
            var toward = Vector3D.Sign(corner);
            bool Has(MyBlockOrientation pose, Vector3D way)
            {
                pose.GetMatrix(out Matrix turn);
                MatrixD back = MatrixD.Transpose(turn);
                return Bodies.Meets(def, Vector3D.TransformNormal(way * Out + high * Low, back), Vector3D.TransformNormal(way * Out + high * High, back), 0.02);
            }
            return Base6Directions.EnumDirections.Where(f => Frame.Square(f, up)).Select(f => new MyBlockOrientation(f, up)).Where(p => Has(p, toward) && !Has(p, -toward)).Select(p => (MyBlockOrientation?)p).FirstOrDefault();
        }

        /// <summary>Whether a block of one cell is a sheet on one of its faces, posed so.</summary>
        static bool IsPane(BlockDef def, MyBlockOrientation pose, Direction face)
        {
            const double Edge = 0.35, Wide = 0.25;
            Direction own = pose.TransformDirectionInverse(face);
            Vector3D way = Base6Directions.GetVector(own), a = Base6Directions.GetVector(Base6Directions.GetPerpendicular(own)), b = Vector3D.Cross(way, a);
            return new[] { (Wide, Wide), (-Wide, Wide), (Wide, -Wide), (-Wide, -Wide) }.All(s =>
                Bodies.Meets(def, way * Edge + a * s.Item1 + b * s.Item2, way * 0.52 + a * s.Item1 + b * s.Item2, 0.01) && !Bodies.Meets(def, way * -0.5 + a * s.Item1 + b * s.Item2, way * 0.2 + a * s.Item1 + b * s.Item2, 0.01));
        }
    }
}
