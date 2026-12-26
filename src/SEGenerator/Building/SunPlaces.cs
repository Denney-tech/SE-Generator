using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Engine.Utils;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>
    /// Where a block that works in the sun may stand on a hull, and how good each place is (research/sun-blocks.md: builders lay them flat on a surface, facing out of it, in
    /// rows, and mostly on one surface). It needs open sky ahead, solid faces of the hull's structure behind half its cells, and to shade no other. The best places go on with
    /// the design's own rows.
    /// </summary>
    sealed class SunPlaces
    {
        const int Shade = 6;                            // cells of open sky ahead of one
        const double Support = 0.5;                     // the share of its cells with a solid face behind them
        const double LeastSky = 0.25, GoodSky = 0.5;    // the share of an open sky's light it must get, and should: designs' own average 30 to 100 %
        const int Suns = 128;                           // sun directions, all round
        const double Grazing = 0.05, Far = 100;         // a sun lower than that gives next to nothing; the metres the game looks for shade

        // what one may stand on: structure, never a machine, a mechanism or a weapon
        static readonly HashSet<string> s_structure = new HashSet<string> { "light armour", "heavy armour", "armour panels", "walls and pillars", "floors and structural", "corridors and passages",
            "catwalks", "trusses, pipes and beams" };
        // how many designs have some facing each way (research/corpus/sun_blocks.json)
        static readonly Dictionary<string, int> s_usual = new Dictionary<string, int> { ["up"] = 130, ["down"] = 114, ["forward"] = 67, ["back"] = 62, ["right"] = 53, ["left"] = 40 };

        /// <summary>One cell of a place on a surface.</summary>
        sealed class CellState
        {
            /// <summary>Why nothing may stand there, or null.</summary>
            public string Bar;
            /// <summary>A solid face is behind it.</summary>
            public bool Backed;
            /// <summary>The share of an open sky's light it gets, once asked.</summary>
            public double? Sky;
        }

        /// <summary>A cluster of the design's own, side by side and facing one way.</summary>
        sealed class Zone
        {
            public string Name;
            public int Had, Added;
            public double Along;
        }

        readonly Site m_site;
        readonly Design m_design;
        readonly BlockDef m_def;
        readonly SunRequest m_request;
        readonly SunRequest.Ask m_ask;
        readonly HashSet<Vector3I> m_first, m_hull, m_kept;
        readonly Dictionary<Vector3I, string> m_keep;
        readonly int m_right, m_fore;                   // the axes across the ship and along it
        readonly double m_plane;
        readonly Dictionary<int, int> m_side;           // {-1, 1: how far out the hull's side is}
        readonly HashSet<int> m_neck;
        readonly Dictionary<(int station, int side), int> m_edge = new Dictionary<(int, int), int>();
        readonly HashSet<Block> m_own;
        readonly HashSet<(int axis, int level)> m_ownPlanes;
        readonly Dictionary<Direction, int> m_ownOn = new Dictionary<Direction, int>();
        readonly Dictionary<Direction, int> m_ownFronts = new Dictionary<Direction, int>();       // on a surface: those whose front looks out, less those whose back does
        readonly Dictionary<Block, Zone> m_zoneOf = new Dictionary<Block, Zone>();
        readonly List<Zone> m_zones = new List<Zone>();
        readonly bool m_hanging;                        // most of its own have nothing behind them
        readonly int m_off;                             // ... the cells one may hang off the hull
        readonly int m_wide, m_long;                    // the cells one takes across and along the ship, lying flat
        readonly Dictionary<Direction, List<(double weight, Vector3I[] cells)>> m_rays = new Dictionary<Direction, List<(double, Vector3I[])>>();

        // as the site stands
        int m_asOf = -1;
        readonly Dictionary<Vector3I, Block> m_sunny = new Dictionary<Vector3I, Block>(Vector3I.Comparer);
        readonly HashSet<Vector3I> m_sky = new HashSet<Vector3I>(Vector3I.Comparer);              // the open cells ahead of what's in the sun
        readonly Dictionary<(Vector3I, Direction), CellState> m_cells = new Dictionary<(Vector3I, Direction), CellState>();
        readonly Dictionary<Direction, List<Vector3I>> m_solid = new Dictionary<Direction, List<Vector3I>>();     // the cells on a solid face, by surface
        readonly Dictionary<Direction, int> m_addedOn = new Dictionary<Direction, int>();
        readonly HashSet<(int axis, int level)> m_planes = new HashSet<(int, int)>();
        readonly Dictionary<(int axis, int level, int side), (int low, int high)> m_rows = new Dictionary<(int, int, int), (int, int)>();

        /// <summary>The names of the design's own clusters, with how many each has.</summary>
        public IReadOnlyList<(string name, int had)> Zones => m_zones.Select(z => (z.Name, z.Had)).ToList();
        /// <summary>Places were asked for, or the design has some of its own: one added elsewhere is astray.</summary>
        public bool HasPreferred => m_ask.On.Count > 0 || Sources.Any();
        /// <summary>The design's own, but for what was added before this.</summary>
        IEnumerable<Block> Sources => m_own.Where(new HashSet<Block>(m_site.Grid.Blocks).Contains);
        public bool HasNeck => m_neck.Count > 0;

        /// <param name="kept">The cells its rooms need.</param>
        public SunPlaces(Site site, Design design, BlockDef def, SunRequest request, SunRequest.Ask ask, HashSet<Vector3I> kept)
        {
            m_site = site;
            m_design = design;
            m_def = def;
            m_request = request;
            m_ask = ask;
            m_kept = kept;
            m_hull = design.Air.Envelope.Volume;
            m_keep = KeepOut.Of(site, design);
            m_right = AxisOf(design.Frame.Right);
            m_fore = AxisOf(design.Frame.Forward);
            m_plane = design.PlaneOf(m_right);
            m_own = new HashSet<Block>(site.Blocks.Where(IsSunny));
            m_first = site.Blocks.Where(b => !IsSunny(b)).SelectMany(b => b.Cells()).Set();
            m_side = new[] { -1, 1 }.ToDictionary(s => s, s => m_first.Select(c => c[m_right] * s).DefaultIfEmpty(0).Max());
            m_neck = Waist();
            foreach (var c in m_first)
            {
                var at = (c[m_fore], SideOf(c));
                m_edge[at] = Math.Max(m_edge.TryGetValue(at, out int most) ? most : int.MinValue, Out(c));
            }
            foreach (var b in m_own)
            {
                var n = Outward(b);
                Count(m_ownOn, n, 1);
                Count(m_ownFronts, n, PanelOf(b) == n ? 1 : -1);
            }
            m_ownPlanes = new HashSet<(int, int)>(m_own.Select(PlaneOf));
            m_hanging = m_own.Count(b => !IsOnHull(b)) * 2 > m_own.Count;
            var spans = Enumerable.Range(0, 3).Where(i => i != AxisOf(def.Panel.Face)).Select(i => def.Game.Size[i]).ToList();
            (m_wide, m_long) = (spans.Min(), spans.Max());
            if (m_hanging)
                m_off = Math.Max(m_own.Max(b => b.Cells().Min(OffHull)) + m_long, request.Wings);
            FindZones();
        }

        public static bool IsSunny(Block b) => b.Def?.Panel != null;
        static int AxisOf(Direction d) => Enumerable.Range(0, 3).First(i => Base6Directions.GetIntVector(d)[i] != 0);
        static void Count<T>(Dictionary<T, int> to, T key, int by) => to[key] = Get(to, key) + by;
        static int Get<T>(Dictionary<T, int> of, T key) => of.TryGetValue(key, out int n) ? n : 0;
        static Direction PanelOf(Block b) => b.ToGrid(b.Def.Panel.Face);
        static (int axis, int level) PlaneOf(Block b) => (AxisOf(PanelOf(b)), b.Min[AxisOf(PanelOf(b))]);
        static Direction Back(Direction d) => Base6Directions.GetFlippedDirection(d);
        static IEnumerable<Vector3I> Beside(IEnumerable<Vector3I> cells, Direction face) => cells.SelectMany(c => Cells.Around.Where(d => Frame.Square(d, face)).Select(d => c.Next(d)));

        /// <summary>The side of the ship a cell is on, and how far out it is there.</summary>
        int SideOf(Vector3I c) => c[m_right] > m_plane ? 1 : -1;
        int Out(Vector3I c) => c[m_right] * SideOf(c);

        /// <summary>A surface by its normal: top, bottom, sides or ends.</summary>
        string SurfaceOf(Direction n)
        {
            string way = m_design.Frame.Named(n);
            return way == "up" ? "top" : way == "down" ? "bottom" : way == "left" || way == "right" ? "sides" : "ends";
        }

        /// <summary>Away from the surface one is on: its front, unless only that has something against it and its back works too.</summary>
        Direction Outward(Block b)
        {
            var d = PanelOf(b);
            bool Has(Direction to) => b.Cells().Any(c => m_site.Cells.ContainsKey(c.Next(to)));
            return b.Def.Panel.TwoSided && !Has(Back(d)) && Has(d) ? Back(d) : d;
        }

        bool IsOnHull(Block b) => new[] { PanelOf(b), Back(PanelOf(b)) }.Any(d => b.Cells().Any(c => m_site.Cells.TryGetValue(c.Next(d), out var o) && !IsSunny(o)));

        /// <summary>The stations of the hull narrower than it is both somewhere fore and somewhere aft of them.</summary>
        HashSet<int> Waist()
        {
            var width = m_first.GroupBy(c => c[m_fore]).ToDictionary(g => g.Key, g => g.Max(c => c[m_right]) - g.Min(c => c[m_right]));
            return new HashSet<int>(width.Where(w => width.Any(o => o.Key < w.Key && o.Value > w.Value) && width.Any(o => o.Key > w.Key && o.Value > w.Value)).Select(w => w.Key));
        }

        /// <summary>The design's own in clusters, named by where each is: its surface, and left, right or centre; numbered fore to aft where a name would come twice.</summary>
        void FindZones()
        {
            var at = new Dictionary<Vector3I, Block>(Vector3I.Comparer);
            foreach (var b in m_own)
                foreach (var c in b.Cells())
                    at[c] = b;
            foreach (var first in m_own)
            {
                if (m_zoneOf.ContainsKey(first))
                    continue;
                var zone = m_zoneOf[first] = new Zone();
                var members = new List<Block> { first };
                for (int i = 0; i < members.Count; i++)
                    foreach (var o in Beside(members[i].Cells(), PanelOf(first)).Where(at.ContainsKey).Select(c => at[c]).Where(o => PanelOf(o) == PanelOf(first) && !m_zoneOf.ContainsKey(o)).Distinct().ToList())
                    {
                        m_zoneOf[o] = zone;
                        members.Add(o);
                    }
                var middle = members.Aggregate(Vector3.Zero, (s, b) => s + b.Centre) / members.Count;
                double off = (middle.GetDim(m_right) - m_plane) * Base6Directions.GetIntVector(m_design.Frame.Right)[m_right];
                zone.Had = members.Count;
                zone.Name = SurfaceOf(Outward(first)) + (off > 0.5 ? "-right" : off < -0.5 ? "-left" : "-centre");
                zone.Along = middle.GetDim(m_fore) * Base6Directions.GetIntVector(m_design.Frame.Forward)[m_fore];
                m_zones.Add(zone);
            }
            foreach (var same in m_zones.GroupBy(z => z.Name).Where(g => g.Count() > 1).Select(g => g.OrderByDescending(z => z.Along).ToList()).ToList())
                for (int i = 0; i < same.Count; i++)
                    same[i].Name += "-" + (i + 1);
        }

        bool IsOpen(Vector3I c) => m_site.IsFree(c) && !m_hull.Contains(c);

        /// <summary>A shaped piece of armour on the hull's edge, with no room beside it, that one may take the place of.</summary>
        public bool IsEdge(Vector3I c) => m_ask.TakesEdges && m_first.Contains(c) && m_site.Cells.TryGetValue(c, out var b) && b.Def != null && b.Extent == Vector3I.One && Analysis.Shell.IsArmour(b)
            && !b.Subtype.EndsWith("BlockArmorBlock", StringComparison.Ordinal) && !c.Neighbours().Any(m_kept.Contains) && c.Neighbours().Any(IsOpen);

        /// <summary>Takes up what changed: what's in the sun now, its rows and its zones; what was known of the cells is asked again.</summary>
        void Follow()
        {
            if (m_asOf == m_site.Version)
                return;
            m_asOf = m_site.Version;
            m_cells.Clear();
            m_solid.Clear();
            m_sunny.Clear();
            m_sky.Clear();
            m_addedOn.Clear();
            m_planes.Clear();
            m_rows.Clear();
            m_zones.ForEach(z => z.Added = 0);
            var all = m_site.Blocks.Where(IsSunny).ToList();
            foreach (var b in all)
                foreach (var c in b.Cells())
                    m_sunny[c] = b;
            foreach (var gone in m_zoneOf.Keys.Where(b => !m_own.Contains(b)).ToList())
                m_zoneOf.Remove(gone);
            foreach (var b in all)
            {
                var n = Outward(b);
                var plane = PlaneOf(b);
                m_planes.Add(plane);
                foreach (var c in b.Cells())
                {
                    Vector3I ahead = Base6Directions.GetIntVector(n);
                    int clear = 0, clearBehind = 0;
                    while (clear < Shade && IsOpen(c + ahead * (clear + 1)))
                        clear++;
                    while (b.Def.Panel.TwoSided && clearBehind < Shade && IsOpen(c - ahead * (clearBehind + 1)))
                        clearBehind++;
                    for (int k = 1; k <= clear; k++)
                        m_sky.Add(c + ahead * k);
                    for (int k = 1; k <= clearBehind && clearBehind == Shade; k++)              // (a gap behind one isn't sky)
                        m_sky.Add(c - ahead * k);
                    if (Out(c) > m_side[SideOf(c)])
                        continue;                               // (a wing's: the rows are what the hull holds)
                    var key = (plane.axis, plane.level, SideOf(c));
                    var (low, high) = m_rows.TryGetValue(key, out var row) ? row : (c[m_fore], c[m_fore]);
                    m_rows[key] = (Math.Min(low, c[m_fore]), Math.Max(high, c[m_fore]));
                }
                if (m_own.Contains(b))
                    continue;
                Count(m_addedOn, n, 1);
                if (Beside(b.Cells(), n).Where(m_sunny.ContainsKey).Select(c => m_sunny[c]).Where(m_zoneOf.ContainsKey).Select(o => m_zoneOf[o]).FirstOrDefault() is Zone zone)
                {
                    m_zoneOf[b] = zone;
                    zone.Added++;
                }
            }
        }

        CellState At(Vector3I c, Direction n)
        {
            if (!m_cells.TryGetValue((c, n), out var state))
                m_cells[(c, n)] = state = new CellState { Bar = BarOf(c, n), Backed = IsBacked(c, n) };
            return state;
        }

        string BarOf(Vector3I c, Direction n)
        {
            var ahead = Base6Directions.GetIntVector(n);
            if (!IsOpen(c) && !IsEdge(c))
                return "not free";
            if (m_keep.TryGetValue(c, out string why))
                return why;
            if (m_site.FlamesIn(c).Count > 0)
                return "in a thruster's flame";
            if (m_site.Cells.TryGetValue(c - ahead, out var behind) && behind.Family == "windows")
                return "over a window";
            if (m_sky.Contains(c))
                return "before another in the sun";
            for (int k = 1; k <= Shade; k++)
                if (!IsOpen(c + ahead * k))
                    return "in the shade";
            return null;
        }

        bool IsBacked(Vector3I c, Direction n)
        {
            var at = c.Next(Back(n));
            return m_site.Cells.TryGetValue(at, out var b) && s_structure.Contains(b.Family) && b.Seals(at, n);
        }

        /// <summary>The share of an open sky's light a cell facing a way gets, over every place the sun may be, by the game's rays (MySolarGameLogicComponent): any block in the way shades it.</summary>
        double SkyAt(Vector3I c, Direction n)
        {
            var state = At(c, n);
            if (state.Sky is double known)
                return known;
            if (!m_rays.TryGetValue(n, out var rays))
                m_rays[n] = rays = RaysTo(n);
            int level = Frame.Along(c, n);
            bool others = m_site.Others.Count > 0;
            Vector3I low = m_site.Grid.Min - 1, high = m_site.Grid.Max + 1;
            double lit = 0, all = 0;
            foreach (var (weight, cells) in rays)
            {
                all += weight;
                bool clear = true;
                foreach (var o in cells)
                {
                    var at = c + o;
                    if (!others && !at.IsInsideInclusiveEnd(low, high))
                        break;
                    // (panels in one plane don't shade each other)
                    if (others && m_site.Others.Contains(at) || m_site.Cells.TryGetValue(at, out var b) && !(Frame.Along(at, n) == level && IsSunny(b)))
                    {
                        clear = false;
                        break;
                    }
                }
                lit += clear ? weight : 0;
            }
            state.Sky = lit / all;
            return state.Sky.Value;
        }

        /// <summary>The rays to the suns a surface sees: what each gives it, and the cells it goes through from the cell it starts in.</summary>
        List<(double, Vector3I[])> RaysTo(Direction n)
        {
            double far = Math.Min(Far / m_site.Grid.CellSize, (m_site.Grid.Max - m_site.Grid.Min + 3).Length());
            var most = new Vector3I((int)far + 1);
            var from = new Vector3D(0.5);
            var rays = new List<(double, Vector3I[])>();
            for (int i = 0; i < Suns; i++)
            {
                // (a spiral from pole to pole, as the statistics' suns)
                double z = 1 - (2 * i + 1.0) / Suns, turn = Math.PI * (1 + Math.Sqrt(5)) * (i + 0.5), r = Math.Sqrt(1 - z * z);
                var sun = new Vector3D(r * Math.Cos(turn), r * Math.Sin(turn), z);
                double weight = sun.Dot(Base6Directions.GetVector(n));
                if (weight < Grazing)
                    continue;
                var cells = new List<Vector3I>();
                MyGridIntersection.Calculate(cells, 1, from + sun / 4, from + sun * far, -most, most);
                rays.Add((weight, cells.Where(c => c != Vector3I.Zero).ToArray()));
            }
            return rays;
        }

        /// <summary>The least cells one may start at in a pose: where some of it lies on a solid face, or beside what's in the sun where it may hang there.</summary>
        public IEnumerable<Vector3I> Starts(MyBlockOrientation pose)
        {
            Follow();
            var face = pose.TransformDirection(m_def.Panel.Face);
            var under = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var n in Normals(face))
            {
                if (!m_solid.TryGetValue(n, out var solid))
                    m_solid[n] = solid = m_site.Cells.Keys.Select(c => c.Next(n)).Where(c => At(c, n) is var s && s.Backed && s.Bar == null).ToList();
                under.UnionWith(solid);
                if (m_hanging || m_request.Wings > 0)
                    under.UnionWith(Beside(m_sunny.Where(s => PlaneOf(s.Value).axis == AxisOf(face)).Select(s => s.Key), face).Where(c => At(c, n).Bar == null));
                if (m_ask.Out == true)
                    under.UnionWith(m_site.Cells.Keys.SelectMany(c => Cells.Around.Where(d => AxisOf(d) == m_right).SelectMany(d => new[] { c.Next(d), c.Next(d).Next(d) })).Where(c => At(c, n).Bar == null));    // (against the side, or a feed's cell off it)
            }
            var starts = new HashSet<Vector3I>(Vector3I.Comparer);
            Vector3I none = Vector3I.Zero, reach = Growth.Reach(m_def, pose);
            for (var it = new Vector3I_RangeIterator(ref none, ref reach); it.IsValid(); it.MoveNext())
                starts.UnionWith(under.Select(c => c - it.Current));
            return starts;
        }

        IEnumerable<Direction> Normals(Direction face) => (m_def.Panel.TwoSided ? new[] { face, Back(face) } : new[] { face }).Where(n => m_ask.Only?.Contains(SurfaceOf(n)) != false);

        /// <summary>How good a place is for one turned so: less is better, infinite where it can't lie there.</summary>
        public double Rank(Vector3I min, Vector3I max, MyBlockOrientation pose)
        {
            Follow();
            var face = pose.TransformDirection(m_def.Panel.Face);
            return Normals(face).Select(n => Rank(n, min, max, pose, face)).DefaultIfEmpty(double.PositiveInfinity).Min();
        }

        double Rank(Direction n, Vector3I min, Vector3I max, MyBlockOrientation pose, Direction face)
        {
            var cells = new List<Vector3I>();
            int backed = 0;
            for (var it = new Vector3I_RangeIterator(ref min, ref max); it.IsValid(); it.MoveNext())
            {
                var state = At(it.Current, n);
                if (state.Bar != null)
                    return double.PositiveInfinity;
                backed += state.Backed ? 1 : 0;
                cells.Add(it.Current);
            }
            string surface = SurfaceOf(n);
            if (m_ask.Off.Any(p => IsOn(p, cells, surface, any: true)))
                return double.PositiveInfinity;
            var plane = (axis: AxisOf(n), level: min[AxisOf(n)]);
            var touching = Beside(cells, n).Where(m_sunny.ContainsKey).Select(c => m_sunny[c]).Where(o => PlaneOf(o).axis == plane.axis).ToList();
            var row = touching.Where(o => o.Def == m_def && PanelOf(o) == face).ToList();
            bool held = backed >= Support * cells.Count || EndHeld(min, max, cells, n) || GapOf(min, max) != null;
            if (!held && (row.Count == 0 || !Hangs(cells) && !IsWing(cells, plane)))
                return double.PositiveInfinity;
            var zone = touching.Select(o => m_zoneOf.TryGetValue(o, out var z) ? z : null).FirstOrDefault(z => z != null);
            double weight = zone == null ? 1 : m_request.Weight(zone.Name), sky = cells.Average(c => SkyAt(c, n));
            if (weight == 0 || sky < LeastSky)
                return double.PositiveInfinity;
            // shared as the design shares its own: the next where the fewest were added for what it had; last on a surface with none of its own
            double share = zone != null ? (zone.Added + 1) / (zone.Had * weight) : m_ownOn.TryGetValue(n, out int own) ? (Get(m_addedOn, n) + 1.0) / own : double.PositiveInfinity;
            // in a row as its blocks lie, beside another kind's along with it
            int lies = row.Any(o => o.Orientation.Up == pose.Up) ? 0 : row.Any(o => AxisOf(o.Orientation.Up) == AxisOf(pose.Up)) || touching.Any(o => LongAxis(o.Min, o.Max) is int a && a == LongAxis(min, max)) ? 1 : 2;
            int asked = Enumerable.Range(0, m_ask.On.Count).Where(i => IsOn(m_ask.On[i], cells, surface)).DefaultIfEmpty(m_ask.On.Count).First();
            int across = max[m_right] - min[m_right], along = max[m_fore] - min[m_fore];
            // the hull's middle first, where nothing is in the sun yet
            double off = m_sunny.Count > 0 ? 0 : ((new Vector3(min + max) - new Vector3(m_site.Grid.Min + m_site.Grid.Max)) / 2).Length();

            // the first of these that differs decides
            double rank = 0;
            void Then(int mark, int most) => rank = rank * most + Math.Min(mark, most - 1);
            void ThenBool(bool good) => Then(good ? 0 : 1, 2);
            Then(asked, 8);
            ThenBool(m_ask.Out == null || across == along || across > along == m_ask.Out);
            ThenBool(m_ownPlanes.Contains(plane) && touching.Count > 0);
            ThenBool(held);
            ThenBool(sky >= GoodSky);
            ThenBool(face == n == Get(m_ownFronts, n) >= 0);        // (its front out, or in, as the design's own on that surface)
            Then(double.IsInfinity(share) ? 511 : (int)(510 * share / (1 + share)), 512);
            Then(63 - Math.Min(63, row.Count), 64);
            Then(lies, 3);
            Then(63 - 63 * backed / cells.Count, 64);
            ThenBool(touching.Count > 0);
            ThenBool(m_planes.Contains(plane));
            Then(9 - 9 * s_usual[m_design.Frame.Named(n)] / 130, 10);
            Then(20 - (int)(20 * sky), 21);
            Then((int)off, 64);
            return rank;
        }

        static int? LongAxis(Vector3I min, Vector3I max)
        {
            var span = max - min;
            return span.X == span.Y && span.Y == span.Z ? (int?)null : span.X >= span.Y && span.X >= span.Z ? 0 : span.Y >= span.Z ? 1 : 2;
        }

        /// <summary>Whether a place is on one asked for by name: the hull's neck, its flanges (its two outermost columns, on top or underneath), or a surface.</summary>
        /// <param name="any">Some of its cells are enough.</param>
        bool IsOn(string place, IReadOnlyList<Vector3I> cells, string surface, bool any = false)
        {
            if (place == "neck")
                return any ? cells.Any(c => m_neck.Contains(c[m_fore])) : cells.All(c => m_neck.Contains(c[m_fore]));
            if (place == "flanges")
                return (surface == "top" || surface == "bottom") && cells.All(c => m_edge.TryGetValue((c[m_fore], SideOf(c)), out int edge) && Out(c) >= edge - 1);
            return place == surface;
        }

        /// <summary>For one asked to point out that lies across the ship: its cell nearest the middle, and the way in from there.</summary>
        (Vector3I cell, Direction into)? InnerEnd(Vector3I min, Vector3I max)
        {
            if (m_ask.Out != true || max[m_right] - min[m_right] <= max[m_fore] - min[m_fore])
                return null;
            bool plus = (min[m_right] + max[m_right]) / 2.0 > m_plane;
            var way = Vector3I.Zero;
            way[m_right] = plus ? -1 : 1;
            return (plus ? min : max, Base6Directions.GetDirection(way));
        }

        /// <summary>One that stands out from the hull's side as a fin is held by its inner end: against a solid face, or on one.</summary>
        bool EndHeld(Vector3I min, Vector3I max, IReadOnlyList<Vector3I> cells, Direction n) => InnerEnd(min, max) is (Vector3I cell, Direction into)
            && (cells.Any(c => c[m_right] == cell[m_right] && At(c, n).Backed) || m_site.Cells.TryGetValue(cell.Next(into), out var b) && s_structure.Contains(b.Family) && b.Seals(cell.Next(into), Back(into)));

        /// <summary>The free cell between such a one's inner end and the hull, which the conveyor that feeds it fills, and so holds it; null where there's none.</summary>
        public Vector3I? GapOf(Vector3I min, Vector3I max)
        {
            if (m_def.Ports.Count == 0 || !(InnerEnd(min, max) is (Vector3I cell, Direction into)))
                return null;
            var gap = cell.Next(into);
            return IsOpen(gap) && gap.Neighbours().Any(c => m_site.Cells.TryGetValue(c, out var b) && !IsSunny(b)) ? gap : (Vector3I?)null;
        }

        int OffHull(Vector3I c) => m_first.Count == 0 ? 0 : m_first.Min(o => (o - c).AbsMax());

        /// <summary>Whether one may hang in a row of the design's that does, no farther off the hull than a block's length past its own.</summary>
        bool Hangs(IEnumerable<Vector3I> cells) => m_hanging && cells.Min(OffHull) <= m_off;

        /// <summary>Whether a place goes on with one of the design's rows out past the hull's side, as far as wings may go: each of its cells next to the row, the hull or another of its own.</summary>
        bool IsWing(IReadOnlyList<Vector3I> cells, (int axis, int level) plane)
        {
            if (m_request.Wings == 0 || !m_ownPlanes.Contains(plane))
                return false;
            foreach (var c in cells)
            {
                int side = SideOf(c), past = Out(c) - m_side[side];
                if (past > m_request.Wings)
                    return false;
                if (m_request.WingEnds == "stepped" && past > m_wide)
                {
                    int less = (past - 1) / m_wide * m_long;
                    if (!m_rows.TryGetValue((plane.axis, plane.level, side), out var row) || c[m_fore] < row.low + less || c[m_fore] > row.high - less)
                        return false;
                }
                var inward = c;
                inward[m_right] -= side;
                if (!m_sunny.ContainsKey(inward) && !cells.Contains(inward) && !m_first.Contains(inward))
                    return false;
            }
            return true;
        }

        /// <summary>The columns of a kind out past the hull's sides that lie along the ship, each fore to aft: a wing's.</summary>
        public IEnumerable<List<Block>> WingColumns(Func<Block, bool> of) => m_site.Blocks.Where(b => IsSunny(b) && of(b) && AxisOf(b.Orientation.Up) == m_fore && b.Cells().All(c => Out(c) > m_side[SideOf(c)]))
            .GroupBy(b => (PlaneOf(b), PanelOf(b), SideOf(b.Min), b.Min[m_right])).Select(g => g.OrderByDescending(b => Frame.Along(b.Max + b.Min, m_design.Frame.Forward)).ToList());

        /// <summary>Whether one that stands is where it was asked to go first, or in one of the design's own rows.</summary>
        public bool IsPreferred(Block b)
        {
            Follow();
            var n = Outward(b);
            var cells = b.Cells().ToList();
            if (m_ask.On.Count > 0)
                return IsOn(m_ask.On[0], cells, SurfaceOf(n));
            return m_own.Count == 0 || m_ownPlanes.Contains(PlaneOf(b)) && Beside(cells, n).Any(c => m_sunny.TryGetValue(c, out var o) && o != b);
        }

        /// <summary>The share of an open sky's light some that stand get, on average.</summary>
        public double SkyOf(IEnumerable<Block> blocks)
        {
            Follow();
            return blocks.Select(b => b.Cells().Average(c => b.Def.Panel.TwoSided ? Math.Max(SkyAt(c, PanelOf(b)), SkyAt(c, Back(PanelOf(b)))) : SkyAt(c, PanelOf(b)))).DefaultIfEmpty(0).Average();
        }

        /// <summary>... and the design's own; null where it has none.</summary>
        public double? OwnSky => Sources.Any() ? SkyOf(Sources) : (double?)null;

        /// <summary>Why places on solid faces were turned down, the usual reasons first.</summary>
        public string Refusals()
        {
            Follow();
            var why = m_cells.Values.Where(s => s.Backed && s.Bar != null && s.Bar != "not free").GroupBy(s => s.Bar).OrderByDescending(g => g.Count()).Take(3).Select(g => g.Key).ToList();
            return why.Count == 0 ? "" : " (others are " + string.Join(", ", why) + ")";
        }
    }
}
