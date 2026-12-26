using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>Solar panels, oxygen farms and algae farms on the hull.</summary>
    public sealed partial class Targets
    {
        const int FeedMost = 25;                        // cells of conveyor through the inside to one
        const string Corner1 = "Corner", Corner2 = "CornerInverted";      // the triangular panels: a square one's name and this

        /// <summary>The block more of a kind are copies of, in the look asked for: the design's own it has most of (among), or the one designs without get; null and why.</summary>
        Block CopiedFor(Kind kind, IReadOnlyList<Block> own, out Block among, out string why)
        {
            why = null;
            among = own.GroupBy(b => b.Def).OrderByDescending(g => g.Count()).FirstOrDefault()?.First();
            if (among != null)
                return Styled(among, out why);
            var all = Furniture.Blocks(kind, m_site.Grid.Large).ToList();
            var def = all.Select(d => m_request.Looks.Choose(d, m_main)).FirstOrDefault(d => d != null);
            if (def == null)
            {
                why = all.Count == 0 ? "the game has no such block for a " + (m_site.Grid.Large ? "large" : "small") + " grid" : "they need a DLC the build may not use";
                return null;
            }
            var paint = m_site.Blocks.FirstOrDefault(b => s_furnished.Contains(b.Family)) ?? m_site.Blocks[0];
            return m_site.Like(paint, def, Vector3I.Zero, MyBlockOrientation.Identity, plain: true);
        }

        const double First = 1e15;                      // more than places differ by

        /// <summary>The mirrors across the axes besides left and right that were switched on: by the request, or the design's owner.</summary>
        List<(int axis, double plane)> AcrossToo() => (m_request.Mirrors.For(m_group) ?? m_request.Mirrored)
            ? Enumerable.Range(0, 3).Where(i => i != m_mirror.axis && (m_request.Mirrors.IsOn(i) ?? m_design.Judging.Symmetry[i].IsTold && m_design.Judging.Symmetry[i].Mirrored)).Select(i => (i, m_request.Mirrors.PlaneOf(i) ?? m_design.PlaneOf(i))).ToList()
            : new List<(int, double)>();

        /// <summary>Lays sun blocks on the hull, where its own rows go on first; those with ports are fed through the inside, or else as the design's conveyors may run, or stand unfed with a warning.</summary>
        string InSun(Kind kind, List<Block> own, double wanted, double have)
        {
            // (a triangular panel ends a row: the square one is what a row is made of)
            var square = own.Where(b => !b.Key.EndsWith(Corner1, StringComparison.Ordinal) && !b.Key.EndsWith(Corner2, StringComparison.Ordinal)).ToList();
            var like = CopiedFor(kind, square.Count > 0 ? square : own, out var among, out string why);
            if (like == null)
                return why;
            if (square.Count == 0 && among != null && BlockDef.Find(like.Key.Substring(0, like.Key.LastIndexOf(Corner1, StringComparison.Ordinal))) is BlockDef whole)
                like = m_site.Like(like, whole, like.Min, like.Orientation);
            if (like.Def.Panel == null)
                return "the game gives " + like.Key + " no side that works in the sun";
            var ask = m_request.Sun.For(kind);
            var places = new SunPlaces(m_site, m_design, like.Def, m_request.Sun, ask, m_rooms.Kept);
            foreach (var zone in m_request.Sun.Zones.Where(z => places.Zones.All(o => o.name != z)))
            {
                string none = "--sun-zone: the design has no zone " + zone + (places.Zones.Count == 0 ? "" : ", only " + string.Join(", ", places.Zones.Select(z => z.name + " (" + z.had + ")")));
                if (!Warnings.Contains(none))
                    Warnings.Add(none);
            }
            var poses = Base6Directions.EnumDirections.SelectMany(f => Base6Directions.EnumDirections.Where(u => Frame.Square(u, f)).Select(u => new MyBlockOrientation(f, u))).ToList();
            var net = like.Def.Ports.Count > 0 ? On(kind.Joins) : null;
            var ways = net == null || !m_site.Blocks.Any(net) ? new Func<Block, List<Block>>[] { null }
                : new Func<Block, List<Block>>[] { b => m_router.Feed(b, net, FeedMost), b => m_router.Connect(b, net), null };
            var added = new List<Block>();
            var across = AcrossToo();
            int astray = 0, loose = 0;
            string refusals = "";
            foreach (var way in ways)
                foreach (var mirror in PairsFirst)
                {
                    if (Growth.IsEnough(have, wanted))
                        continue;
                    var growth = Row(way, mirror);
                    why = growth.To(wanted);
                    refusals = places.Refusals();
                    have = growth.Have;
                    added.AddRange(growth.Added);
                    astray += growth.Astray;
                    if (way != null || like.Def.Ports.Count == 0)
                        continue;
                    loose += growth.Added.Count;
                    Unjoined.UnionWith(growth.Added);
                }
            string name = kind.Name + " (" + like.Subtype + ")";
            if (added.Count > 0)
            {
                int cut = kind.Name == "solar panels" ? CutWings(places, like.Def, added) : 0;
                Notes.Add(string.Format("placed {0} {1} on the hull: they get {2:0} % of the light an open sky would give them{3}{4}", added.Count, name, 100 * places.SkyOf(added),
                    places.OwnSky is double sky ? string.Format(", the design's own {0:0} %", 100 * sky) : "", cut > 0 ? "; " + cut + " at the wings' ends cut on the diagonal" : ""));
            }
            WarnMissed(kind.Name, added);
            Astray += loose + (places.HasPreferred ? astray : 0);
            if (astray > 0 && places.HasPreferred)
                Warnings.Add(string.Format("{0}: {1} of {2} added stand elsewhere than {3}; {4}", name, astray, added.Count,
                    ask.On.Count > 0 ? "on the " + ask.On[0] + ", where they were to go first" + (ask.On[0] == "neck" && !places.HasNeck ? " (the hull has none: no part of it is narrower than it is both fore and aft of it)" : "") : "in the design's own rows",
                    ask.On.Count > 0 ? "other places are named by --sun " + kind.Name.Split(' ')[0] + ":on=..." : "--sun-wings 2 lets the rows hang out past the hull's sides"));
            if (loose > 0)
                Warnings.Add(string.Format("{0}: {1} of {2} added join no conveyors, as no way reaches them{3}", name, loose, added.Count, (m_router.MaySwap ? "" : "; --stage networks=0.9 lets one run through the plating") + (m_router.Outside == Router.Over.Never ? "; --conveyor-outside avoid lets their first piece stand outside" : "")));
            return Growth.IsEnough(have, wanted) ? null : (why ?? "no more room") + " in the sun, flat on a solid face of the hull and clear of what works there" + refusals + ", after adding " + added.Count;

            Growth Row(Func<Block, List<Block>> way, (int, double)? mirror)
            {
                var edges = new Dictionary<Vector3I, Block>(Vector3I.Comparer);
                Growth growth = null;
                growth = new Growth(m_site, m_router, like, have, m_site.Mass)
                {
                    Among = among,
                    Each = 1,
                    Within = 0,
                    Mirror = mirror,
                    Joins = way == null ? null : net,
                    Choice = 0,
                    InRows = true,
                    Poses = poses,
                    PlacesOf = places.Starts,
                    Open = c => IsOutside(c) || places.IsEdge(c),
                    Score = (min, max) => 0,
                    Turned = (min, max, pose) => places.Rank(min, max, pose) - (across.Count == 0 ? 0 : First * Images(min, max, pose)),
                    Misses = (min, max) => Exposed.Misses(like.Def, min, max, false),
                    Bar = BarOf(like.Def),
                    Preferred = places.IsPreferred,
                    Displaces = b =>
                    {
                        var under = b.Cells().Where(m_site.Cells.ContainsKey).Select(c => m_site.Cells[c]).ToList();
                        under.ForEach(e => edges[e.Min] = e);
                        return under;
                    },
                    // (the game may not hold one that lies flat: some panels have mounts on their edges alone)
                    Fits = b => !IsBurnt(b) && (m_site.Holds(b) || way != null && places.GapOf(b.Min, b.Max) != null),
                    Accept = blocks =>
                    {
                        var gone = blocks.SelectMany(b => b.Cells()).Where(edges.ContainsKey).Select(c => edges[c]).ToList();
                        return (gone.Count == 0 || m_seal.Holds(gone.Select(e => e.Min))) && Passage?.Keeps(blocks, gone: gone) != false;
                    },
                    Refusal = "no place left leaves the rooms their air and people their way",
                };
                if (way != null)
                    growth.Join = way;
                return growth;

                // how good an image a place is, across another mirror, of one added: 2 as the game mirrors it, 1 facing out of the mirrored surface (its own mirror of a farm may turn that into the hull), 0 of none
                int Images(Vector3I min, Vector3I max, MyBlockOrientation pose)
                {
                    int best = 0;
                    foreach (var (axis, plane) in across)
                        foreach (var b in added.Concat(growth.Added))
                        {
                            Vector3I low = b.Min, high = b.Max;
                            int twice = (int)Math.Round(2 * plane);
                            (low[axis], high[axis]) = (twice - high[axis], twice - low[axis]);
                            if (b.Def != like.Def || low != min || high != max)
                                continue;
                            Direction Over(Direction d) => Math.Abs(Base6Directions.GetIntVector(d)[axis]) == 1 ? Base6Directions.GetFlippedDirection(d) : d;
                            if (b.Def.Across(axis, b.Orientation) is Mirrored m && m.Def == b.Def && m.Orientation == pose)
                                return 2;
                            if (Over(b.Orientation.Forward) == pose.Forward && Over(b.Orientation.Up) == pose.Up)
                                best = 1;
                        }
                    return best;
                }
            }
        }

        /// <summary>Makes the panels at the ends of the wings' columns triangular, cut on their outer corner; how many.</summary>
        /// <param name="added">The panels just added: one that's cut goes in place of what it was.</param>
        int CutWings(SunPlaces places, BlockDef def, List<Block> added)
        {
            if (m_request.Sun.Wings == 0 || m_request.Sun.WingEnds == "square" || !(BlockDef.Find(def.Key + Corner1) is BlockDef one) || !(BlockDef.Find(def.Key + Corner2) is BlockDef other) || !m_request.Looks.Allows(one.Game))
                return 0;
            int cut = 0;
            var fore = m_design.Frame.Forward;
            foreach (var column in places.WingColumns(b => b.Def == def).ToList())
                foreach (var (b, end) in new[] { (column[0], fore), (column[column.Count - 1], Base6Directions.GetFlippedDirection(fore)) }.Take(column.Count))
                {
                    var pose = new MyBlockOrientation(b.Orientation.Forward, end);
                    var inward = Vector3I.Zero;
                    inward[m_mirror.axis] = (b.Min[m_mirror.axis] + b.Max[m_mirror.axis]) / 2.0 > m_mirror.plane ? -1 : 1;
                    // (its one long side stays against the column nearer the hull: the left of the one, the right of the other)
                    var piece = pose.TransformDirection(Direction.Left) == Base6Directions.GetDirection(inward) ? one : other;
                    int mark = m_site.Mark;
                    var held = Mounts.Of(b, m_site.Cells).ToList();
                    var groups = m_site.GroupsOf(b);
                    var cornered = m_site.Restyled(b, piece, b.Min, pose);
                    m_site.Remove(b);
                    m_site.Add(cornered);
                    m_site.Group(cornered, groups);
                    if (cornered.Extent == b.Extent && m_site.Holds(cornered) && m_site.StillTogether(held))
                    {
                        cut++;
                        if (added.IndexOf(b) is int i && i >= 0)
                            added[i] = cornered;
                    }
                    else
                        m_site.Back(mark);
                }
            return cut;
        }
    }
}
