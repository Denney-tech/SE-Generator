using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>Where along the hull a production room's machines are to stand.</summary>
    public sealed class RowsRequest
    {
        readonly Dictionary<(string side, string kind), (int from, int to)> m_rows = new Dictionary<(string, string), (int, int)>();

        /// <param name="said">SIDE.KIND=A[..B]: port or starboard, refinery or assembler, and the stations it stands on, in the hull as it's built.</param>
        public void Set(string said)
        {
            var m = Regex.Match(said, @"^(port|starboard)\.(refinery|assembler)=(-?\d{1,5})(\.\.(-?\d{1,5}))?$");
            if (!m.Success)
                throw new UserError("--production-rows takes SIDE.KIND=A..B, SIDE port or starboard, KIND refinery or assembler, A..B the stations it stands on, not \"" + said + "\"");
            int from = int.Parse(m.Groups[3].Value, CultureInfo.InvariantCulture), to = m.Groups[5].Success ? int.Parse(m.Groups[5].Value, CultureInfo.InvariantCulture) : from;
            m_rows[(m.Groups[1].Value, m.Groups[2].Value)] = (Math.Min(from, to), Math.Max(from, to));
        }

        internal bool Any(string side) => m_rows.Keys.Any(k => k.side == side);
        /// <summary>A block stands where it was asked to, if anywhere.</summary>
        internal bool Allows(string side, string kind, Block b, int axis) => !m_rows.TryGetValue((side, kind), out var r) || b.Min[axis] == r.from && b.Max[axis] == r.to;
    }

    public sealed partial class Targets
    {
        /// <summary>Machines that a room was laid out with, for those they stand for.</summary>
        readonly List<Block> m_laid = new List<Block>();

        // interior structure a new section or a deck's floor put in the room, which may go
        static readonly HashSet<string> s_clearable = new HashSet<string> { "armour panels", "walls and pillars", "catwalks", "railings and trim", "interior lights and inset decor", "floors and structural", "light armour", "heavy armour" };

        /// <summary>A refinery and an assembler on one side of the aisle.</summary>
        sealed class Pair
        {
            public Block Refinery, Assembler;
            /// <summary>They meet port to port; the assembler lies along the room; and what of theirs upgrade modules go on faces the aisle.</summary>
            public bool Joined, Turned;
            public int Inboard, Row;
            public IEnumerable<Block> Both => new[] { Refinery, Assembler };
        }

        /// <summary>
        /// Lays a production room out with refineries and assemblers, a pair on each side of an aisle along its middle: the refineries face each other
        /// across it, with an assembler beside each, port on port where that goes, and their upgrade ports outboard. Interior structure in
        /// their way goes. The levels over the aisle get a catwalk, with railings where it drops, if people get onto it. Or nothing, and why.
        /// </summary>
        string LayProduction(BlockDef refinery, BlockDef assembler, int sides)
        {
            var up = m_design.Frame.Up;
            var zone = m_design.Model.Zoned.Where(z => z.label == "production").SelectMany(z => z.cells).Set();
            // (a zone may take in several decks: the widest first)
            string first = null;
            foreach (int floor in zone.GroupBy(c => Frame.Along(c, up)).OrderByDescending(g => g.Count()).ThenBy(g => g.Key).Select(g => g.Key))
            {
                int mark = m_site.Mark;
                string why = LayProduction(refinery, assembler, sides, zone, floor);
                if (why == null)
                    return null;
                first = first ?? why;
                m_site.Back(mark);
                m_laid.Clear();
            }
            return first ?? "there's no production room";
        }

        string LayProduction(BlockDef refinery, BlockDef assembler, int sides, HashSet<Vector3I> zone, int floor)
        {
            const int Tall = 4, Tried = 12;
            var frame = m_design.Frame;
            Direction up = frame.Up, right = frame.Right, ahead = frame.Forward;
            int Up(Vector3I c) => Frame.Along(c, up);
            int Across(Vector3I c) => Frame.Along(c, right);
            int Ahead(Vector3I c) => Frame.Along(c, ahead);
            Vector3I At(int across, int height, int along) => Base6Directions.GetIntVector(right) * across + Base6Directions.GetIntVector(up) * height + Base6Directions.GetIntVector(ahead) * along;
            int axis = Enumerable.Range(0, 3).First(i => Base6Directions.GetIntVector(ahead)[i] != 0);
            var ground = zone.Where(c => Up(c) == floor).ToList();
            int aisle = (int)Math.Round((ground.Min(Across) + ground.Max(Across)) / 2.0);
            var columns = new HashSet<(int, int)>(zone.Where(c => Up(c) >= floor && Up(c) < floor + Tall).Select(c => (Across(c), Ahead(c))));
            bool InRoom(Vector3I c) => columns.Contains((Across(c), Ahead(c))) && Up(c) >= floor && Up(c) < floor + Tall;
            // (never what shuts the room off)
            bool Clears(Block b) => s_clearable.Contains(b.Family) && !Stay(b) && b.Cells().All(c => InRoom(c) && !m_seal.Shuts(c));
            bool Fits(Block b) => b.Cells().All(c => InRoom(c) && Across(c) != aisle && !m_site.Others.Contains(c) && (!m_site.Cells.TryGetValue(c, out var there) || Clears(there)));
            var like = m_site.Blocks.FirstOrDefault(b => b.Type == "Refinery" || b.Type == "Assembler") ?? m_site.Blocks[0];

            // a block over some of the room, upright, its least corner there
            Block Pose(BlockDef def, Direction faces, int across, int along)
            {
                var pose = new MyBlockOrientation(faces, up);
                var reach = Growth.Reach(def, pose);
                Vector3I a = At(across, floor, along), far = At(across + Math.Abs(Across(reach)), floor + Math.Abs(Up(reach)), along + Math.Abs(Ahead(reach)));
                return m_site.Sketch(like, def, Vector3I.Min(a, far), pose);
            }

            bool Meet(Block a, Block b) => a.Ports.Any(p => b.Ports.Any(q => q.Cell == p.Cell.Next(p.Direction) && q.Direction == Base6Directions.GetFlippedDirection(p.Direction)));

            IEnumerable<Pair> PairsOn(string side, bool asked)
            {
                bool port = side == "port";
                Direction inward = port ? right : Base6Directions.GetFlippedDirection(right);
                int Wide(BlockDef d, Direction faces) => Math.Abs(Across(Growth.Reach(d, new MyBlockOrientation(faces, up)))) + 1;
                int Long(BlockDef d, Direction faces) => Math.Abs(Ahead(Growth.Reach(d, new MyBlockOrientation(faces, up)))) + 1;
                int wide = Wide(refinery, inward);
                foreach (int row in ground.Select(Ahead).Distinct().OrderBy(r => r))
                {
                    var one = Pose(refinery, inward, port ? aisle - wide : aisle + 1, row);
                    if (!Fits(one) || asked && !m_request.Rows.Allows(side, "refinery", one, axis))
                        continue;
                    foreach (var faces in new[] { inward, ahead, Base6Directions.GetFlippedDirection(ahead) })
                    {
                        int w = Wide(assembler, faces), l = Long(assembler, faces);
                        var rows = asked && m_request.Rows.Any(side) ? ground.Select(Ahead).Distinct().OrderBy(r => r).ToList() : new List<int> { row - l, row + Long(refinery, inward) };
                        for (int off = 0; off <= Math.Max(0, wide - w); off++)
                            foreach (int at in rows)
                            {
                                var other = Pose(assembler, faces, port ? aisle - w - off : aisle + 1 + off, at);
                                if (!Fits(other) || other.Cells().Any(c => c.IsInsideInclusiveEnd(one.Min, one.Max)) || asked && !m_request.Rows.Allows(side, "assembler", other, axis))
                                    continue;
                                yield return new Pair { Refinery = one, Assembler = other, Row = row, Joined = Meet(one, other), Turned = faces != inward, Inboard = new[] { one, other }.Sum(b => b.UpgradePorts.Count(p => p.Direction == inward)) };
                            }
                    }
                }
            }

            List<Pair> OnSide(string side)
            {
                var its = PairsOn(side, true).ToList();
                if (its.Count > 0 || !m_request.Rows.Any(side))
                    return its;
                Warnings.Add("--production-rows: the machines have no place there on the " + side + " side, and stand where they fit");
                return PairsOn(side, false).ToList();
            }

            List<Pair> ports = OnSide("port"), stars = OnSide("starboard");
            var plans = (sides < 2 ? ports.Concat(stars).Select(p => new[] { p }) : ports.SelectMany(p => stars.Select(s => new[] { p, s })))
                .OrderByDescending(p => p.Count(x => x.Joined)).ThenBy(p => p.Sum(x => x.Inboard)).ThenBy(p => p.Select(x => x.Row).Distinct().Count()).ThenBy(p => p.Count(x => x.Turned)).ThenBy(p => p.Min(x => x.Row)).ThenBy(p => p.Max(x => x.Row)).ToList();
            if (plans.Count == 0)
            {
                int tall = new[] { refinery, assembler }.Max(d => Math.Abs(Up(Growth.Reach(d, new MyBlockOrientation(ahead, up)))) + 1);
                int clear = ground.Count(c => Enumerable.Range(0, tall).Select(h => At(0, h, 0) + c).All(x => InRoom(x) && !m_site.Others.Contains(x) && (!m_site.Cells.TryGetValue(x, out var there) || Clears(there))));
                return string.Format("the room has no space for {0}: {1} of its {2} floor cells are clear {3} cells up", sides < 2 ? "a refinery with an assembler" : "a pair on each side of an aisle", clear, ground.Count, tall);
            }
            var main = On(Kind.Net.Main);
            string why = null;
            foreach (var plan in plans.Take(Tried))
            {
                int mark = m_site.Mark;
                why = Put(plan);
                if (why == null)
                {
                    Notes.Add(string.Format("the production room: {0} refineries and {0} assemblers on {1} of an aisle, {2} of the pairs port on port", plan.Length, sides < 2 ? "one side" : "both sides", plan.Count(p => p.Joined)));
                    Bridge(plan);
                    return null;
                }
                m_site.Back(mark);
            }
            return why;

            string Put(Pair[] plan)
            {
                var sketches = plan.SelectMany(p => p.Both).ToList();
                var gone = sketches.SelectMany(b => b.Cells()).Where(m_site.Cells.ContainsKey).Select(c => m_site.Cells[c]).Distinct().ToList();
                var held = gone.SelectMany(b => Mounts.Of(b, m_site.Cells)).Distinct().Where(b => !gone.Contains(b)).ToList();
                foreach (var b in gone)
                    m_site.Remove(b);
                m_laid.Clear();
                foreach (var s in sketches)
                {
                    var b = m_site.Like(like, s.Def, s.Min, s.Orientation, plain: true);
                    if (IsBurnt(b))
                        return "a thruster's flame reaches in";
                    m_site.Add(b);
                    m_laid.Add(b);
                }
                foreach (var b in m_laid)
                    if (main != null && new Networks(m_site.Blocks) is var nets && !m_site.Blocks.Any(o => main(o) && nets.Of.TryGetValue(o, out var its) && nets.Of[b] == its) && m_router.Connect(b, main) == null)
                        return "no way for their conveyors" + (m_router.MaySwap ? "" : " (--stage networks=0.9 lets them through plating)");
                if (!m_site.Hang(m_laid) || !m_site.StillTogether(held))
                    return Loose;
                if (!m_seal.Holds(gone.Concat(m_laid).SelectMany(b => b.Cells()).Distinct(Vector3I.Comparer)))
                    return Leaks;
                return Passage?.Keeps(m_laid, gone: gone, filled: true) == false ? Cuts : null;
            }

            // a catwalk over the aisle a level up and two, where people get onto it
            void Bridge(Pair[] plan)
            {
                var def = m_request.Looks.Choose(BlockDef.Find("CubeBlock/Catwalk"), m_main);
                if (def == null || Passage == null)
                    return;
                int first = plan.SelectMany(p => p.Both).SelectMany(b => b.Cells()).Min(Ahead), last = plan.SelectMany(p => p.Both).SelectMany(b => b.Cells()).Max(Ahead);
                var along = columns.Where(c => c.Item1 == aisle).Select(c => c.Item2).ToList();
                foreach (var (level, rows) in new[] { (1, Enumerable.Range(first, last - first + 1).ToList()), (2, along) })
                {
                    int mark = m_site.Mark;
                    var cells = rows.Select(r => At(aisle, floor + level, r)).Where(c => m_site.IsFree(c) && InRoom(c)).Sorted().ToList();
                    foreach (var c in cells)
                        m_site.Add(m_site.Like(like, def, c, new MyBlockOrientation(ahead, up), plain: true));
                    var added = cells.Select(c => m_site.Cells[c]).ToList();
                    if (cells.Count == 0 || !m_site.Hang(added))
                    {
                        m_site.Back(mark);
                        continue;
                    }
                    Rail(added, up);
                    if (Passage.Follow(new Design(Model.Of(m_build)).Walk, cells.Set(), new Vector3I(int.MinValue)))
                        Notes.Add("  a catwalk over the aisle, " + level + (level == 1 ? " level" : " levels") + " up: " + cells.Count + " pieces");
                    else
                        m_site.Back(mark);
                }
            }
        }

        static readonly string[] s_railed = { "CubeBlock/Catwalk", "CubeBlock/CatwalkStraight", "CubeBlock/CatwalkCorner", "CubeBlock/CatwalkRailingEnd" };
        const string EdgeRail = "CubeBlock/RailingStraight";

        /// <summary>Turns catwalk pieces into those with railings where people would step off into the air, and only there; a drop no such piece has a railing for gets one that stands in the open cell beside it.</summary>
        void Rail(IReadOnlyList<Block> catwalks, Direction up)
        {
            var sides = Cells.Around.Where(d => Frame.Square(d, up)).ToList();
            var down = Base6Directions.GetFlippedDirection(up);
            var poses = sides.Select(d => new MyBlockOrientation(d, up)).ToList();
            var drops = catwalks.ToDictionary(b => b, b => new HashSet<Direction>(sides.Where(d => m_site.IsFree(b.Min.Next(d)) && m_site.IsFree(b.Min.Next(d).Next(down)))));      // (all found first: a railing is no floor)
            HashSet<Direction> RailsOf(BlockDef def, MyBlockOrientation pose) => new HashSet<Direction>(sides.Where(d => HasRail(def, pose.TransformDirectionInverse(d), pose.TransformDirectionInverse(up))));
            var kinds = s_railed.Select(BlockDef.Find).Where(d => d != null && m_request.Looks.Allows(d.Game)).SelectMany(d => poses.Select(p => (def: d, pose: p, rails: RailsOf(d, p)))).ToList();
            var edge = BlockDef.Find(EdgeRail);
            var edges = edge == null || !m_request.Looks.Allows(edge.Game) ? new List<(MyBlockOrientation pose, HashSet<Direction> rails)>() : poses.Select(p => (pose: p, rails: RailsOf(edge, p))).ToList();
            foreach (var b in catwalks)
            {
                // (one where nobody would fall is in the way)
                var (def, pose, rails) = kinds.OrderBy(k => 3 * k.rails.Count(r => !drops[b].Contains(r)) + drops[b].Count(d => !k.rails.Contains(d))).First();
                if (rails.Count > 0)
                {
                    var railed = m_site.Like(b, def, b.Min, pose, plain: true);
                    m_site.Remove(b);
                    m_site.Add(railed);
                }
                foreach (var d in drops[b].Where(d => !rails.Contains(d)))
                {
                    var at = b.Min.Next(d);
                    int i = edges.FindIndex(e => e.rails.SetEquals(new[] { Base6Directions.GetFlippedDirection(d) }));
                    if (i < 0 || !m_site.IsFree(at))
                        continue;
                    var rail = m_site.Like(b, edge, at, edges[i].pose, plain: true);
                    if (m_site.Holds(rail))
                        m_site.Add(rail);
                }
            }
        }

        /// <summary>Whether a block of one cell stops people half a metre to a metre over its floor at one of its sides, in its own directions.</summary>
        static bool HasRail(BlockDef def, Direction side, Direction up)
        {
            const double Edge = 0.45, High = -0.2, Wide = 0.35, Thin = 0.03;          // cells from its middle: out to the side, up, and along that
            Vector3D way = Base6Directions.GetVector(side), high = Base6Directions.GetVector(up), along = Vector3D.Cross(way, high);
            return new[] { -Wide, 0, Wide }.All(a => Bodies.Meets(def, way * (Edge - 0.12) + high * High + along * a, way * (Edge + 0.04) + high * High + along * a, Thin)
                || Bodies.Meets(def, way * (Edge - 0.12) + high * (High + 0.12) + along * a, way * (Edge + 0.04) + high * (High + 0.12) + along * a, Thin));
        }
    }
}
