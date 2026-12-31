using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Building
{
    /// <summary>
    /// Adds copies of a block, in mirrored pairs where asked, until a value is as near its target as whole blocks get. Of the places
    /// that bring it equally near, the one that joins the conveyors with the fewest pieces is taken, then the one that scores best.
    /// </summary>
    sealed class Growth
    {
        const int Routes = 30;                  // places tried for a way to the conveyors before giving up
        const int Compared = 8;
        const double OffBase = 0.001;           // less than a cell's step from the rules
        const int OutsidePiece = 20;            // a piece over the outside counts as this many more, where it's to be avoided
        public const double Tolerance = 0.02;   // a target this near is met
        const double Heaviest = 5;              // copies weighing so many times the design are no way to a target
        /// <summary>Why there's no use in adding any.</summary>
        public const string Hopeless = "even 5 times the design's own mass of them wouldn't be enough, as each has itself to move too";

        readonly Site m_site;
        readonly Router m_router;
        readonly Block m_like;
        readonly HashSet<(Vector3I, MyBlockOrientation)> m_refused = new HashSet<(Vector3I, MyBlockOrientation)>();

        /// <summary>The block whose terminal groups copies join: the one copied, or the design's own it is another look of.</summary>
        public Block Among;
        /// <summary>The poses a copy may take.</summary>
        public IReadOnlyList<MyBlockOrientation> Poses;
        /// <summary>The least cells copies may start at, and whether one may stand in a cell.</summary>
        public Func<IEnumerable<Vector3I>> Places;
        /// <summary>... in one pose; null where they're the same in all.</summary>
        public Func<MyBlockOrientation, IEnumerable<Vector3I>> PlacesOf;
        public Func<Vector3I, bool> Open;
        /// <summary>Whether a copy may stand where it does, all told.</summary>
        public Func<Block, bool> Fits;
        /// <summary>How far a place, by its least and most cell, is from a good one: less is better.</summary>
        public Func<Vector3I, Vector3I, double> Score;
        /// <summary>... with the block turned so in it; infinite where it can't stand so.</summary>
        public Func<Vector3I, Vector3I, MyBlockOrientation, double> Turned = (min, max, pose) => 0;
        /// <summary>How far a place is from the placement rules: less is better, and goes before the score; Exposure.Barred where they refuse it, for the reason after.</summary>
        public Func<Vector3I, Vector3I, double> Misses = (min, max) => 0;
        public string Bar;
        /// <summary>Whether the rules refuse some copies as they stand, joined: a twin, or the pieces that join them, may hide one that was seen.</summary>
        public Func<IEnumerable<Block>, bool> IsHidden = added => false;
        /// <summary>The share of its base that nothing would hold there, turned so: less goes before all but the rules.</summary>
        public Func<Vector3I, MyBlockOrientation, double> Unsound = (min, pose) => 0;
        /// <summary>Where the design would have it; others are used and counted (Astray).</summary>
        public Func<Block, bool> Preferred = b => true;
        /// <summary>The places compared for the fewest pieces once one has a way: 0 takes the best that has one, however long.</summary>
        public int Choice = Compared;
        /// <summary>What's added may hold the next, so every place is tried again after it.</summary>
        public bool InRows;
        /// <summary>What a copy takes the place of.</summary>
        public Func<Block, IEnumerable<Block>> Displaces = b => new Block[0];
        /// <summary>What a copy changes behind it to be held there: a block, and what takes its place.</summary>
        public Func<Block, IEnumerable<(Block was, Block now)>> Seats = b => new (Block, Block)[0];
        /// <summary>What the copies tried last changed so.</summary>
        public IReadOnlyList<(Block was, Block now)> Seated { get; private set; } = new (Block, Block)[0];
        /// <summary>The blocks one of whose networks a copy must join; null when it needs none.</summary>
        public Func<Block, bool> Joins;
        /// <summary>... and how: the pieces laid, or null when there's no way.</summary>
        public Func<Block, List<Block>> Join;
        /// <summary>Whether copies, placed and joined, may stay.</summary>
        public Func<IReadOnlyList<Block>, bool> Accept = b => true;
        /// <summary>What it says of places none of which it accepts.</summary>
        public string Refusal = "no place keeps the rooms' air";
        /// <summary>The mirror's axis and plane; null for single blocks.</summary>
        public (int axis, double plane)? Mirror;
        /// <summary>Whether a mirrored twin turned so counts toward the target too.</summary>
        public Func<MyBlockOrientation, bool> TwinCounts = p => true;
        /// <summary>What one copy adds, and the target's value from what's had and the mass.</summary>
        public double Each;
        public Func<double, double, double> Value = (have, mass) => have;
        public double Within = Tolerance;

        public readonly List<Block> Added = new List<Block>();
        public int Astray { get; private set; }
        public double Have { get; private set; }
        public double Mass { get; private set; }

        public Growth(Site site, Router router, Block like, double have, double mass)
        {
            m_site = site;
            m_router = router;
            m_like = like;
            Join = b => m_router.Connect(b, Joins);
            Have = have;
            Mass = mass;
        }

        /// <summary>Tries every place again: what it asks of one has changed.</summary>
        public void Forget() => m_refused.Clear();

        Action m_refusal;
        bool m_hidden;                                                  // a place is refused as what joined it hides it

        readonly struct Spot
        {
            public readonly Vector3I Min;
            public readonly int Pose;
            /// <summary>How far the target is with it, in hundredths; how far it is from the rules; the place's score.</summary>
            public readonly double Near, Misses, Score;

            public Spot(Vector3I min, int pose, double near, double misses, double score)
            {
                Min = min;
                Pose = pose;
                Near = near;
                Misses = misses;
                Score = score;
            }
        }

        /// <summary>Whether a count is as near a target as whole ones come: another would overshoot by as much.</summary>
        public static bool IsEnough(double have, double wanted) => have >= wanted * (1 - Tolerance) || Math.Abs(have + 1 - wanted) >= Math.Abs(have - wanted);

        /// <summary>Adds what brings the value to its target; why it stopped short, or null.</summary>
        public string To(double wanted)
        {
            double each = m_like.Def.Game.Mass;
            // (a thruster moves its own mass too: past some acceleration each brings it nearer, and none there)
            double most = Heaviest * Mass / Math.Max(each, 1);
            if (each > 0 && Value(Have, 2 * Mass) != Value(Have, Mass) && Value(Have + most * Each, Mass + most * each) < wanted * (1 - Within))
                return Hopeless;
            while (true)
            {
                double now = Value(Have, Mass);
                double Off(double v) => Math.Abs(v - wanted);
                if (now >= wanted * (1 - Within) || Off(Value(Have + Each, Mass + each)) >= Off(now))      // (even one more would overshoot by more)
                    return null;
                bool barred = false;                                    // places, all refused by the rules
                bool any = false;                                       // room, though every step from it overshoots
                var spots = new List<Spot>();
                var starts = PlacesOf == null ? Places().ToList() : null;
                for (int i = 0; i < Poses.Count; i++)
                {
                    var reach = Reach(m_like.Def, Poses[i]);
                    if (!Twin(Poses[i], out var twin))
                        continue;
                    foreach (var min in starts ?? PlacesOf(Poses[i]))
                    {
                        var max = min + reach;
                        if (m_refused.Contains((min, Poses[i])) || !AllOpen(min, max))
                            continue;
                        bool pair = Mirror is (int axis, double plane) && min[axis] + max[axis] != (int)Math.Round(2 * plane);
                        if (pair && !AllOpen(Image(min, max), Image(min, max) + reach))
                            continue;
                        double turned = Turned(min, max, Poses[i]);
                        if (double.IsInfinity(turned) || pair && double.IsInfinity(Turned(Image(min, max), Image(min, max) + reach, twin)))
                            continue;
                        double misses = Math.Max(Misses(min, max), pair ? Misses(Image(min, max), Image(min, max) + reach) : 0);
                        if (misses == Exposure.Barred)
                        {
                            barred = true;
                            continue;
                        }
                        misses += OffBase * Math.Max(Unsound(min, Poses[i]), pair ? Unsound(Image(min, max), twin) : 0);
                        any = true;
                        double after = Value(Have + (pair && TwinCounts(twin) ? 2 : 1) * Each, Mass + (pair ? 2 : 1) * each);
                        if (Off(after) < Off(now))
                            spots.Add(new Spot(min, i, Math.Round(Off(after) / Math.Max(Math.Abs(wanted) * 0.01, 1e-12)), misses, Score(min, max) + turned));
                    }
                }
                if (spots.Count == 0)
                    return any ? null : barred ? Bar : "no more room";
                int tried = 0;
                bool refused = false;                                   // joined, and still not accepted
                m_refusal = () => refused = true;
                m_hidden = false;
                var ways = new List<(int pieces, int rank, Spot spot)>();
                foreach (var s in spots.OrderBy(s => s.Near).ThenBy(s => s.Misses).ThenBy(s => s.Score))
                {
                    int mark = m_site.Mark;
                    var placed = Try(s, out int pieces, out bool stood);
                    m_site.Back(mark);
                    if (!stood)
                    {
                        m_refused.Add((s.Min, Poses[s.Pose]));
                        continue;
                    }
                    if (placed != null)
                        ways.Add((pieces, tried, s));
                    tried++;
                    if (placed != null && pieces == 0 || ways.Count > 0 && tried > Choice || tried >= Routes)
                        break;
                }
                if (tried == 0)
                    return "no more room";
                // (should one not stand the second time, the next best)
                var best = ways.OrderBy(w => w.spot.Misses).ThenBy(w => w.pieces).ThenBy(w => w.rank).Select(w =>
                {
                    int mark = m_site.Mark;
                    var placed = Try(w.spot, out _, out _);
                    if (placed == null)
                        m_site.Back(mark);
                    return placed;
                }).FirstOrDefault(p => p != null);
                if (best == null)
                    return m_hidden && Bar != null ? Bar : refused || Joins == null ? Refusal : "no place could be joined to its conveyor network";
                Added.AddRange(best);
                Astray += best.Count(b => !Preferred(b));
                if (InRows)
                    Forget();
            }
        }

        internal static Vector3I Reach(BlockDef def, MyBlockOrientation pose)
        {
            Vector3I min = Vector3I.Zero;
            Sandbox.Game.Entities.Cube.MySlimBlock.ComputeMax(def.Game, pose, ref min, out var max);
            return max;
        }

        bool AllOpen(Vector3I min, Vector3I max)
        {
            for (var it = new Vector3I_RangeIterator(ref min, ref max); it.IsValid(); it.MoveNext())
                if (!Open(it.Current))
                    return false;
            return true;
        }

        /// <summary>The pose a mirrored twin takes; whether it can have one that fills the mirrored cells.</summary>
        bool Twin(MyBlockOrientation pose, out MyBlockOrientation twin)
        {
            twin = pose;
            if (Mirror == null)
                return true;
            if (!(m_like.Def.Across(Mirror.Value.axis, pose) is Mirrored m))
                return false;
            twin = m.Orientation;
            return Reach(m.Def, twin) == Reach(m_like.Def, pose);
        }

        /// <summary>The least cell of a box's mirror image.</summary>
        Vector3I Image(Vector3I min, Vector3I max)
        {
            min[Mirror.Value.axis] = (int)Math.Round(2 * Mirror.Value.plane) - max[Mirror.Value.axis];
            return min;
        }

        /// <summary>Places a copy, and its twin after it, each joined to its network as it stands: a twin's way may join its sibling's.
        /// Null, and the site as far as it got, when they can't stay; stood tells whether they had room.</summary>
        List<Block> Try(Spot s, out int pieces, out bool stood)
        {
            pieces = 0;
            stood = false;
            var blocks = new List<Block>();
            var first = m_site.Sketch(m_like, m_like.Def, s.Min, Poses[s.Pose]);
            var twin = Mirror is (int axis, double plane) && first.Min[axis] + first.Max[axis] != (int)Math.Round(2 * plane) ? m_site.Mirror(first, axis, plane) : null;
            double weighed = m_site.Mass;                              // (before its seat changes too)
            Seated = new[] { first, twin }.Where(b => b != null).SelectMany(Seats).GroupBy(s => s.was).Select(g => g.First()).ToList();       // (a pair may stand on both sides of one)
            foreach (var (was, now) in Seated)
            {
                m_site.Remove(was);
                m_site.Add(now);
            }
            if (!Fits(first))
                return null;
            if (twin != null && !Fits(twin))
                return null;
            first = m_site.Like(m_like, first.Def, first.Min, first.Orientation);
            var pair = twin == null ? new[] { first } : new[] { first, twin };
            var added = new List<Block>();                              // (the pieces that join them too)
            var held = new List<Block>();                               // what hung on blocks they take the place of
            foreach (var b in pair)
            {
                if (b != first && !(b.Cells().All(Open) && Fits(b)))    // (the first stands in its way)
                    return null;
                var displaced = Displaces(b).ToList();
                held.AddRange(displaced.SelectMany(gone => Mounts.Of(gone, m_site.Cells)));
                foreach (var gone in displaced)
                    m_site.Remove(gone);
                m_site.Add(b, Among ?? m_like);
                blocks.Add(b);
                added.Add(b);
                stood = b == pair[pair.Length - 1];
                if (Joins == null)
                    continue;
                var way = Join(b);
                if (way == null)
                {
                    stood = true;
                    return null;
                }
                added.AddRange(way);
                pieces += way.Count + (m_router.Outside == Router.Over.Avoid ? OutsidePiece * way.Count(m_router.IsOutside) : 0);
            }
            if (!Accept(blocks))
            {
                m_refusal();
                return null;
            }
            if (IsHidden(Added.Concat(blocks)))
            {
                m_hidden = true;
                return null;
            }
            if (held.Distinct().Any(h => m_site.Cells.TryGetValue(h.Min, out var at) && at == h && !m_site.HoldsTogether(h, first)))
                return null;
            if (!m_site.Hang(added.Where(b => m_site.Cells[b.Min] == b)))       // (a piece may have made room for a junction)
                return null;
            double have = Have, mass = Mass;
            Have += Each * (pair.Length == 2 && TwinCounts(pair[1].Orientation) ? 2 : 1);
            Mass += m_site.Mass - weighed;
            m_site.OnBack(() => (Have, Mass) = (have, mass));
            return blocks;
        }
    }
}
