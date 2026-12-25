using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Building
{
    /// <summary>A design whose hull was lengthened: a source of its own, and what of the first one is where in it.</summary>
    public sealed class Stretched
    {
        public readonly Model Source;
        public Model Model { get; internal set; }
        /// <summary>{a block of the source's main grid: the same in the new one}.</summary>
        public Dictionary<Block, Block> Now { get; internal set; }
        /// <summary>Cells filled with armour that conveyors may take the place of.</summary>
        public HashSet<Vector3I> Filler { get; internal set; } = new HashSet<Vector3I>(Vector3I.Comparer);
        public readonly List<string> Notes = new List<string>();

        Stretched(Model source)
        {
            Source = Model = source;
            Now = source.Main.Blocks.ToDictionary(b => b, b => b);
        }

        /// <summary>Lengthens a design by each stretch asked for, one after the other. A station is the source's own, wherever those before moved it.</summary>
        public static Stretched Of(Model source, IReadOnlyList<StretchRequest> requests, bool addsSun)
        {
            var hull = new Stretched(source);
            foreach (var r in requests.Where(r => r.By > 0))
                try
                {
                    hull.Apply(r, addsSun);
                }
                catch (UserError e) when (r.IsWidening)
                {
                    throw new Fitting.NoRoom(e.Message, isDeck: false);
                }
            foreach (var r in requests)
                foreach (var b in r.Bulges)
                    hull.Bulge(r, b);
            int decks = requests.Select(r => r.Decks).DefaultIfEmpty(0).Max();
            for (int i = 1; i <= decks; i++)
                hull.Deck(i == decks ? requests.SelectMany(r => r.DeckZones).ToList() : new List<string>());
            return hull;
        }

        /// <summary>Builds a section, again with what nothing holds on the side that has what held it.</summary>
        internal static Section Built(Func<HashSet<Block>, Section> plan, Func<Section, List<string>> build, out List<string> faults)
        {
            var switched = new HashSet<Block>();
            while (true)
            {
                var section = plan(switched);
                faults = build(section);
                var stranded = section.Stranded.Except(switched).ToList();
                if (stranded.Count == 0)
                    return section;
                switched.UnionWith(stranded);
            }
        }

        /// <summary>Goes on with the hull a section made.</summary>
        internal void Take(Section section, string more = "")
        {
            Model = section.Model;
            Now = Now.Where(n => section.Now.ContainsKey(n.Value)).ToDictionary(n => n.Key, n => section.Now[n.Value]);
            Filler = Filler.Select(c => section.Inserted.Moved(c)).Concat(section.Filler).Set();
            Notes.Add(section.Note + more);
        }

        const int LevelsTried = 3;

        /// <summary>Puts a new deck on the top one people walk, or on the next where that takes none: the first way up is taken that leaves the design as it was.</summary>
        void Deck(IReadOnlyList<string> zones)
        {
            var design = new Design(Model);
            if (!Model.Main.Large)
                throw new Fitting.NoRoom("a new deck is for large grids: nobody stands in a small one's", isDeck: true);
            var slices = new Slices(design, design.Frame.Up);
            var tried = new List<string>();
            var request = StretchRequest.Deck(design.Frame.Up, zones);
            foreach (int level in Section.Levels(slices).Take(LevelsTried))
                if (Deck(slices, slices.CutAt(level), request, tried))
                    return;
            throw new Fitting.NoRoom("a new deck: " + (tried.Count == 0 ? "the design has no deck people walk to put one on" : "none leaves the design as it was:\n  " + string.Join("\n  ", tried)), isDeck: true);
        }

        bool Deck(Slices slices, Slices.Slice cut, StretchRequest request, List<string> tried)
        {
            var plan = new Section(Model, slices, cut, request, false, new HashSet<Block>());
            plan.PlanDeck(centred: true);
            var ways = plan.WaysUp();
            if (ways.Count == 0)
                tried.Add("over level " + cut.Station + ": there's no place for a way up, stairs or a ladder shaft, that leaves the walk whole");
            foreach (var up in ways)
                foreach (bool centred in plan.HasFlanks ? new[] { true, false } : new[] { false })
                {
                    var section = Built(s => new Section(Model, slices, cut, request, false, s), s => s.BuildDeck(up, centred), out var faults);
                    if (faults.Count == 0)
                    {
                        Take(section, plan.HasFlanks && !centred ? "; what's on its flanks stays where it was (" + tried.Last() + ")" : "");
                        return true;
                    }
                    tried.Add("over level " + cut.Station + ", " + up.Note + (centred ? ", with what's on the flanks" : "") + ": " + string.Join(", ", faults.Take(3)));
                }
            return false;
        }

        /// <summary>Makes the hull bulge at some stations of its length, on both sides or up and down: each side is a cut of its own, as far out as the zone's room goes, or through the hull's middle.</summary>
        void Bulge(StretchRequest r, StretchRequest.Bulge b)
        {
            var design = new Design(Model);
            var way = b.Up ? design.Frame.Up : design.Frame.Right;
            int AxisOf(Base6Directions.Direction d) => Enumerable.Range(0, 3).First(i => Base6Directions.GetIntVector(d)[i] != 0);
            int along = AxisOf(design.Frame.Forward), across = AxisOf(way), sign = Base6Directions.GetIntVector(way)[across];
            // the zone's cells, or the rooms' where a part of the hull grows up and down: their floor stays level with the deck beyond
            var labels = r.Zones.Contains("production") ? new[] { "production" } : r.Zones.ToArray();
            var cells = b.Stations == null ? Model.Zoned.Where(z => labels.Contains(z.label)).SelectMany(z => z.cells).Set() : new HashSet<Vector3I>(Vector3I.Comparer);
            Stations within;
            if (b.Stations is (int from, int to))
            {
                int Now(int t) => Model.Inserted.Where(i => i.Axis == along).Aggregate(t, (at, i) => i.Moved(at));
                within = new Stations(along, Now(from), Now(to));
                if (b.Up)
                    cells = design.Air.Rooms.Where(x => x.Sealed && x.Cells.Any(design.Walk.Reached.Contains)).SelectMany(x => x.Cells).Where(within.Contains).Set();
            }
            else
                within = new Stations(along, cells.Min(c => c[along]), cells.Max(c => c[along]));
            var hull = Model.Main.Cells.Keys.Where(within.Contains).ToList();
            if (hull.Count == 0)
                throw new UserError("bulge: there's no hull at stations " + within.From + " to " + within.To);
            int middle = (int)Math.Floor((hull.Min(c => c[across]) + hull.Max(c => c[across])) / 2.0);
            int low = middle, high = middle;                            // the rows that stay, each copied out on its side
            if (cells.Count > 0 && b.Up && labels.Contains("production"))
                low = high = (int)Math.Floor((cells.Min(c => c[across]) + cells.Max(c => c[across])) / 2.0);
            else if (cells.Count > 0)
                (low, high) = (cells.Min(c => c[across]) - (b.Up && sign > 0 ? 1 : 0), cells.Max(c => c[across]) + (b.Up && sign < 0 ? 1 : 0));
            if (b.Stations != null)
                // (no step where nothing beyond would stand lower: the hull's tail, a mast on its middle)
                foreach (int end in new[] { 1, -1 })
                {
                    var past = Model.Main.Cells.Keys.Where(c => end > 0 ? c[along] > within.To : c[along] < within.From).ToList();
                    if (past.Count > 0 && past.All(c => c[across] >= low && c[across] <= high))
                        within = end > 0 ? new Stations(along, within.From, past.Max(c => c[along])) : new Stations(along, past.Min(c => c[along]), within.To);
                }
            string Out(int side, int row, bool exact, Func<int, string> then = null, bool orThrow = false)
            {
                var step = Vector3I.Zero;
                step[across] = side;
                var cut = r.Outward(b.By, Base6Directions.GetDirection(step));
                return new Stretch(this, new Slices(new Design(Model), cut.Way.Value, within), cut, false).Make(row, exact, then, orThrow);
            }
            // (as far out on one side as on the other, where the hull can)
            if (Out(sign, sign > 0 ? high : low, false, at => Out(-sign, low + high - at, true)) != null)
            {
                Out(sign, sign > 0 ? high : low, false, orThrow: true);
                Out(-sign, sign > 0 ? low : high, false, orThrow: true);
            }
            Widen(within);
        }

        /// <summary>Gives the zones the room they gained.</summary>
        void Widen(Stations within)
        {
            if (Model.Zoned.Count == 0)
                return;
            var air = new Design(Model).Air;
            var taken = Model.Zoned.SelectMany(z => z.cells).Set();
            Model.Zoned = Model.Zoned.Select(z =>
            {
                var cells = z.cells.Set();
                foreach (var c in z.cells.Where(within.Contains))
                    if (air.RoomOf.TryGetValue(c, out int room))
                        cells.UnionWith(Cells.Reach(c, n => within.Contains(n) && (n == c || !taken.Contains(n)) && air.RoomOf.TryGetValue(n, out int at) && at == room, air.Passes));
                return (z.label, cells);
            }).ToList();
        }

        void Apply(StretchRequest r, bool addsSun)
        {
            var design = new Design(Model);
            var slices = new Slices(design, r.Way ?? design.Frame.Forward);
            int? station = StretchRequest.Station(r.At);
            foreach (var i in Model.Inserted.Where(i => i.Axis == slices.Axis))
                station = station is int t ? i.Moved(t) : (int?)null;
            bool twice = r.Way != null && r.BothSides && design.Judging.Symmetry[slices.Axis].Mirrored;
            if (r.Way != null && r.MustMirror && !twice)
                throw new UserError("mirror=both: the design doesn't mirror across " + "xyz"[slices.Axis]);
            new Stretch(this, slices, r, addsSun).Make(station, exact: false, then: at =>
            {
                if (!twice)
                    return null;
                // (the cut between a slice and the one ahead of it, seen in the mirror: the other side grows the other way, and the plane stays)
                int twin = (int)Math.Round(2 * design.PlaneOf(slices.Axis)) - at;
                var other = r.Opposite(twin);
                return new Stretch(this, new Slices(new Design(Model), other.Way.Value), other, addsSun).Make(twin, exact: true) is string why ? "on the other side, " + why : null;
            }, orThrow: true);
        }
    }

    /// <summary>
    /// One cut: the best ones are made, and the first kept that leaves every room, way and block as it was. Nothing is taken on trust.
    /// </summary>
    sealed class Stretch
    {
        const int Tries = 6;                    // cuts made before giving up

        readonly Stretched m_hull;
        readonly Slices m_slices;
        readonly StretchRequest m_request;
        readonly bool m_carriesAhead;

        public Stretch(Stretched hull, Slices slices, StretchRequest request, bool addsSun)
        {
            m_hull = hull;
            m_slices = slices;
            m_request = request;
            m_carriesAhead = request.CarriesRuns ?? addsSun;
        }

        /// <summary>Makes the best cut that breaks nothing; or says why there's none.</summary>
        /// <param name="station">Where it's wanted.</param>
        /// <param name="exact">There or nowhere.</param>
        /// <param name="then">What goes with a cut made at a station; what's wrong where it doesn't, so that the cut isn't kept either.</param>
        public string Make(int? station, bool exact, Func<int, string> then = null, bool orThrow = false)
        {
            bool bay = m_request.At == "bay";
            var cuts = m_slices.Ranked(bay, m_request.Moulded, m_slices.Within != null);
            if (cuts.Count == 0)
                return !orThrow ? "no slice has anything to stretch" : throw new UserError("no slice of the hull has " + (bay ? "machines in dead space" : "a room's air") + " to stretch");
            if (StretchRequest.Share(m_request.At) is double share)
                cuts = cuts.OrderBy(c => Math.Round(Math.Abs(m_slices.ShareOf(c.Station) - share), 2)).ToList();
            else if (station is int t)
                cuts = cuts.OrderBy(c => Math.Abs(c.Station - t)).Where(c => !exact || c.Station == t).ToList();
            var tried = new List<string>();
            foreach (var cut in cuts.Take(Tries))
            {
                var section = Stretched.Built(s => new Section(m_hull.Model, m_slices, cut, m_request, m_carriesAhead, s), s => s.Build(), out var faults);
                if (faults.Count == 0)
                {
                    var (model, now, filler, notes) = (m_hull.Model, m_hull.Now, m_hull.Filler, m_hull.Notes.Count);
                    m_hull.Take(section, cut.Issues.Count > 0 && !m_request.Moulded ? "; not a clean cut (" + string.Join("; ", cut.Issues) + "), but nothing came of it" : "");
                    if (!(then?.Invoke(cut.Station) is string fault))
                        return null;
                    (m_hull.Model, m_hull.Now, m_hull.Filler) = (model, now, filler);
                    m_hull.Notes.RemoveRange(notes, m_hull.Notes.Count - notes);
                    faults.Add(fault);
                }
                tried.Add("station " + cut.Station + ": " + string.Join(", ", faults.Take(3)));
            }
            if (!orThrow)
                return tried.Count == 0 ? "the hull can't be cut at station " + station : string.Join("; ", tried);
            throw new UserError("no cut leaves the design as it was:\n  " + string.Join("\n  ", tried));
        }
    }
}
