using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using SEGenerator.Editing;
using VRageMath;

namespace SEGenerator.Building
{
    /// <summary>A design whose hull was lengthened, or that was changed by hand: a source of its own, and what of the first one is where in it.</summary>
    public sealed class Stretched
    {
        public readonly Model Source;
        public Model Model { get; internal set; }
        /// <summary>{a block of the source's main grid: the same in the new one}.</summary>
        public Dictionary<Block, Block> Now { get; internal set; }
        /// <summary>Cells filled with armour that conveyors may take the place of.</summary>
        public HashSet<Vector3I> Filler { get; internal set; } = new HashSet<Vector3I>(Vector3I.Comparer);
        public readonly List<string> Notes = new List<string>();
        /// <summary>The airlocks that were built onto it.</summary>
        internal readonly List<Lock> Locks = new List<Lock>();
        /// <summary>The rooms bolted onto it that are to be finished as the hull is.</summary>
        internal readonly List<Grown> Grown = new List<Grown>();
        /// <summary>More than a hand changed it.</summary>
        public bool IsLonger => Model.Inserted.Count > Source.Inserted.Count;

        Stretched(Model source)
        {
            Source = Model = source;
            Now = source.Main.Blocks.ToDictionary(b => b, b => b);
        }

        /// <summary>Lengthens a design by each stretch asked for, one after the other. A station is the source's own, wherever those before moved it.</summary>
        internal static Stretched Of(Model source, IReadOnlyList<StretchRequest> requests, IReadOnlyList<HandStep> byHand, IReadOnlyList<GrowRequest> rooms, string zone, LockRequest locks, LayoutRequest layout, bool addsSun)
        {
            var hull = new Stretched(source);
            if (layout.Sorts)
                hull.Sort(layout);
            void Hand(HandStep.When after)
            {
                foreach (var step in byHand.Where(s => s.After == after))
                    hull.Change(step);
            }
            foreach (var r in requests.Where(r => r.By > 0))
                try
                {
                    hull.Apply(r, addsSun);
                }
                catch (UserError e) when (r.IsWidening)
                {
                    throw new Fitting.NoRoom(e.Message, isDeck: false);
                }
            Hand(HandStep.When.Stretch);
            foreach (var r in requests)
                foreach (var b in r.Bulges)
                    hull.Bulge(r, b);
            Hand(HandStep.When.Bulge);
            if (requests.LastOrDefault(r => r.Cockpit > 0) is StretchRequest widened)
                hull.Cockpit(widened);
            Hand(HandStep.When.Cockpit);
            int decks = requests.Select(r => r.Decks).DefaultIfEmpty(0).Max();
            for (int i = 1; i <= decks; i++)
                hull.Deck(i == decks ? requests.SelectMany(r => r.DeckZones).ToList() : new List<string>());
            Hand(HandStep.When.Decks);
            if (requests.Any(r => r.Fair))
                hull.Fair(requests.SelectMany(r => r.Drops).ToList());
            foreach (var r in rooms)
                new Compartments(hull, r, zone, locks).Make();
            return hull;
        }

        /// <summary>A build changed by hand.</summary>
        internal static Stretched ByHand(Model built, IEnumerable<HandStep> steps)
        {
            var hull = new Stretched(built);
            foreach (var step in steps)
                hull.Change(step);
            return hull;
        }

        /// <summary>Goes on with a changed build of the hull as it was.</summary>
        internal void Take(Build build, Model model)
        {
            var now = new Dictionary<Block, Block>();
            var blocks = build.Grids[model.Main.Index];
            for (int i = 0; i < blocks.Count; i++)
                now[blocks[i].Origin ?? blocks[i]] = model.Main.Blocks[i];
            Now = Now.Where(n => now.ContainsKey(n.Value)).ToDictionary(n => n.Key, n => now[n.Value]);
            Model = model;
        }

        /// <summary>Makes the edits of a list. What's put in place stays as it is from then on; what a removal was filled with, conveyors may take the place of.</summary>
        void Change(HandStep step)
        {
            var editor = Edited(e => e.Apply(step.Edits), step.ToString(), byHand: true);
            Notes.Add(step + ": " + editor.Made + " edits made of " + step.Edits.Count);
            Notes.AddRange(editor.Notes.Select(n => "  " + n));
        }

        /// <summary>Moves the rooms that stand against the layout of the design this one was made from, its own else, to decks they go on.</summary>
        void Sort(LayoutRequest layout)
        {
            var (from, since) = Corrections.First(Model);
            var rules = new LayoutRules(new Design(from == Model.Source ? Model : Model.Beside(from)), layout.Allowed, from == Model.Source ? new Inserted[0] : since);
            Edited(e => Notes.AddRange(Sorting.Sort(e, rules).Notes), "--layout sort", byHand: false);
        }

        /// <summary>Goes on with the hull an editor made of it.</summary>
        /// <param name="byHand">What it puts in place stays there from then on.</param>
        Editor Edited(Action<Editor> edit, string what, bool byHand)
        {
            var main = Model.Main;
            var editor = new Editor(Model);
            var painted = new Corrections(Model).Painted.SelectMany(z => z.cells.Select(c => new KeyValuePair<(int, Vector3I), string>((main.Index, c), z.label))).ToList();
            var hands = Model.Blocks.Where(b => b.Hand != null).Select(b => new KeyValuePair<(int, Vector3I), string>((b.Grid.Index, b.Min), b.Hand)).ToList();
            editor.Carry(hands, painted);
            editor.Carry(new KeyValuePair<(int, Vector3I), string>[0], HandWork.Elsewhere(Model));
            edit(editor);
            var model = editor.Result;
            if (model.Main.Index != main.Index)
                throw new UserError(what + ": the edits leave another grid the design's biggest");
            foreach (var b in model.Blocks)
                b.Hand = byHand && editor.Placed.TryGetValue((b.Grid.Index, b.Min), out string how) ? how : null;
            if (!byHand)
                foreach (var h in hands)
                    if (model.Grids[h.Key.Item1].Cells.TryGetValue(h.Key.Item2, out var same) && same.Min == h.Key.Item2)
                        same.Hand = h.Value;
            var first = new HashSet<Block>(main.Blocks);
            var blocks = editor.Build.Grids[main.Index];
            for (int i = 0; i < blocks.Count && byHand; i++)
                if (!first.Contains(blocks[i].Origin ?? blocks[i]) && model.Main.Blocks[i].Hand == null)
                    Filler.Add(blocks[i].Min);
            Filler.RemoveWhere(c => model.Main.Cells.TryGetValue(c, out var b) && b.Hand != null);
            if (editor.Painted.Count(p => p.Key.grid == main.Index) != painted.Count || painted.Any(p => !editor.Painted.TryGetValue(p.Key, out string label) || label != p.Value))
                editor.Paint(model);
            model.ZonedElsewhere = editor.Painted.Where(p => p.Key.grid != main.Index).ToList();
            Take(editor.Build, model);
            return editor;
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
            Outward(r.Outward(b.By, way), within, low, high);
        }

        /// <summary>Moves both sides of the hull out at some stations, each from the last row that stays: as far out on one side as on the other, where the hull can.</summary>
        void Outward(StretchRequest cut, Stations within, int low, int high)
        {
            var way = cut.Way.Value;
            bool ahead = Vector3I.Dot(Base6Directions.GetIntVector(way), Vector3I.One) > 0;
            string Out(bool other, int row, bool exact, Func<int, string> then = null, bool orThrow = false)
            {
                var one = other ? cut.Outward(cut.By, Base6Directions.GetFlippedDirection(way)) : cut;
                return new Stretch(this, new Slices(new Design(Model), one.Way.Value, within), one, false).Make(row, exact, then, orThrow);
            }
            int here = ahead ? high : low, there = ahead ? low : high;
            if (Out(false, here, false, at => Out(true, low + high - at, true)) != null)
            {
                Out(false, here, false, orThrow: true);
                Out(true, there, false, orThrow: true);
            }
            Widen(within);
        }

        /// <summary>Makes the foremost cockpit's room so many cells wide inside, the hull going out with its walls; the nose ahead of it too, where the skin is to be smooth.</summary>
        void Cockpit(StretchRequest r)
        {
            var design = new Design(Model);
            Base6Directions.Direction forward = design.Frame.Forward, up = design.Frame.Up, right = design.Frame.Right;
            var helm = Model.Main.Blocks.Where(b => b.IsHelm).OrderByDescending(b => b.Cells().Max(c => Frame.Along(c, forward))).FirstOrDefault() ?? throw new UserError("cockpit: the design has none to widen");
            var beside = helm.Cells().SelectMany(c => c.Neighbours().Append(c)).Set();
            var room = design.Air.Rooms.FirstOrDefault(x => x.Cells.Overlaps(beside))?.Cells ?? throw new UserError("cockpit: " + helm + " has no room of its own to widen");
            int AxisOf(Base6Directions.Direction d) => Enumerable.Range(0, 3).First(i => Base6Directions.GetIntVector(d)[i] != 0);
            int across = AxisOf(right), along = AxisOf(forward), level = Frame.Along(helm.Min, up);
            var floor = room.Where(c => Frame.Along(c, up) == level).DefaultIfEmpty(room.First()).ToList();
            int low = floor.Min(c => c[across]), high = floor.Max(c => c[across]), by = (r.Cockpit - (high - low + 1) + 1) / 2;
            if (by <= 0)
            {
                Notes.Add("the cockpit's room is " + (high - low + 1) + " cells wide already");
                return;
            }
            var span = room.Concat(helm.Cells()).Set();
            if (r.Smooth > 0)
                foreach (var c in helm.Cells())
                    for (var at = c.Next(forward); Model.Main.Cells.ContainsKey(at); at = at.Next(forward))
                        span.Add(at);
            var within = new Stations(along, span.Min(c => c[along]), span.Max(c => c[along]));
            // (between a helm and its set's corners goes the set's own straight piece; beside another its walls go on)
            bool fromHelm = Section.StraightOf(helm, Model.Main) != null && helm.Extent[across] == 1;
            var cut = r.Outward(by, right);
            int was = high - low + 1, notes = Notes.Count;
            var ways = new[] { room, null }.SelectMany(clears => (fromHelm ? new[] { true, false } : new[] { false }).Select(f => (clears, f))).ToList();
            foreach (var (clears, f) in ways)
            {
                var (model, now, filler) = (Model, Now, Filler);
                try
                {
                    cut.Clears = clears;
                    Outward(cut, within, f ? helm.Min[across] : low, f ? helm.Min[across] : high);
                    Notes.Insert(notes, "the cockpit's room widened from " + was + " to " + (was + 2 * by) + " cells:");
                    return;
                }
                catch (UserError) when (!(clears == null && f == ways.Last().f))
                {
                    (Model, Now, Filler) = (model, now, filler);
                    Notes.RemoveRange(notes, Notes.Count - notes);
                }
            }
        }

        /// <summary>Smooths the steps growing left in the hull's skin; without some fittings, where that's asked.</summary>
        void Fair(IReadOnlyList<(string type, string[] places)> drops)
        {
            var design = new Design(Model);
            var build = new Build(Model);
            var site = new Site(build, Model.Main);
            var dropped = new Dictionary<Vector3I, Block>(Vector3I.Comparer);
            foreach (var (type, places) in drops)
            {
                int before = dropped.Count;
                foreach (var b in Model.Main.Blocks.Where(b => b.Hand == null && b.Type.Equals(type, StringComparison.OrdinalIgnoreCase) && b.Extent == Vector3I.One && Cells.Around.Any(d => places.Contains(PlaceOf(design.Frame, d)) && LooksOut(design.Air.Envelope, b.Min, d))))
                    if (b.Min.Neighbours().Select(n => Model.Main.Cells.TryGetValue(n, out var o) ? o : null).FirstOrDefault(o => o != null && ArmourShapes.IsHull(o)) is Block like)
                        dropped[b.Min] = site.Like(like, BlockDef.Find("CubeBlock/" + (Model.Main.Large ? "Large" : "Small") + (ArmourShapes.IsHeavy(like.Def) ? "Heavy" : "") + "BlockArmorBlock"), b.Min, MyBlockOrientation.Identity, plain: true);
                if (dropped.Count == before)
                    throw new UserError("drop: no " + type + " is set in armour that faces out of the hull's " + string.Join(" or ", places));
            }
            foreach (var d in dropped)
            {
                site.Remove(Model.Main.Cells[d.Key]);
                site.Add(d.Value);
            }
            int right = Enumerable.Range(0, 3).First(i => Base6Directions.GetIntVector(design.Frame.Right)[i] != 0);
            var skin = new Envelope(Source.Main).Skin;
            var style = Source.Main.Blocks.Where(b => Fairing.IsPiece(b) && skin.Contains(b.Min)).Select(b => b.Def).ToList();
            var fairing = new Fairing(site, design.Air.Envelope, Fairing.AirOf(design.Air), c => design.Walk.Reached.Contains(c) && design.Air.RoomOf.ContainsKey(c), style, design.Judging.Symmetry[right].Mirrored ? (right, design.PlaneOf(right)) : ((int, double)?)null);
            string note = fairing.Fair(Source.Main, dropped.Keys.Set());
            if (dropped.Count + fairing.Changed.Count > 0)
            {
                // (each in the place of the one it was)
                var blocks = build.Grids[Model.Main.Index];
                var was = Model.Main.Blocks;
                blocks.Clear();
                blocks.AddRange(was.Select(b => b.Extent != Vector3I.One || Model.Main.Cells[b.Min] != b ? b : fairing.Changed.TryGetValue(b.Min, out var n) || dropped.TryGetValue(b.Min, out n) ? n : b));
                var model = Model.Of(build);
                if (Faults(design, new Design(model)) is string fault)
                {
                    if (dropped.Count > 0)
                        throw new UserError("fair: " + fault);
                    Notes.Add("the skin isn't faired: " + fault);
                    return;
                }
                var at = was.Select((b, i) => (b, i)).ToDictionary(x => x.b, x => x.i);
                Now = Now.Where(n => !dropped.ContainsKey(n.Value.Min)).ToDictionary(n => n.Key, n => model.Main.Blocks[at[n.Value]]);
                Model = model;
            }
            Notes.Add((dropped.Count > 0 ? dropped.Count + " fittings taken out; " : "") + note);
        }

        static string PlaceOf(Frame frame, Base6Directions.Direction d) => d == frame.Up ? "top" : d == Base6Directions.GetFlippedDirection(frame.Up) ? "bottom" : Base6Directions.GetAxis(d) == Base6Directions.GetAxis(frame.Right) ? "sides" : "ends";

        /// <summary>Open space lies that way, past fittings bolted over it at most.</summary>
        bool LooksOut(Envelope envelope, Vector3I c, Base6Directions.Direction d)
        {
            const int Past = 3;
            for (int i = 0; i < Past; i++)
            {
                c = c.Next(d);
                if (envelope.Open.Contains(c))
                    return true;
                if (!Model.Main.Cells.TryGetValue(c, out var b) || Shell.IsArmour(b))
                    return false;
            }
            return false;
        }

        /// <summary>What a hull whose cells are as they were no longer has; or null.</summary>
        internal static string Faults(Design old, Design now)
        {
            int Parts(Design d) => Mounts.Parts(d.Model.Main.Blocks, d.Model.Main.Cells).Count;
            if (Parts(now) > Parts(old))
                return "the grid would fall into " + Parts(now) + " pieces";
            if (old.Air.Rooms.Where(r => r.Sealed).SelectMany(r => r.Cells).Where(now.Air.Space.Contains).Take(1).ToList() is var lost && lost.Count > 0)
                return "a sealed room would open to space at " + lost[0];
            if (old.Walk.Reached.Where(c => old.Air.RoomOf.ContainsKey(c) && !now.Walk.Reached.Contains(c)).Take(1).ToList() is var cut && cut.Count > 0)
                return "a cell people walk in would be cut off, at " + cut[0];
            return null;
        }

        /// <summary>Gives the zones the room they gained: what two could have goes to the nearer.</summary>
        void Widen(Stations within)
        {
            if (Model.Zoned.Count == 0)
                return;
            var air = new Design(Model).Air;
            var taken = Model.Zoned.SelectMany(z => z.cells).Set();
            var zones = Model.Zoned.Select(z => (z.label, cells: z.cells.Set())).ToList();
            var next = new Queue<(Vector3I at, int zone)>(zones.SelectMany((z, i) => z.cells.Where(within.Contains).Where(air.RoomOf.ContainsKey).Sorted().Select(c => (c, i))));
            while (next.Count > 0)
            {
                var (c, zone) = next.Dequeue();
                foreach (var d in Cells.Around)
                {
                    var n = c.Next(d);
                    if (!within.Contains(n) || !air.RoomOf.TryGetValue(n, out int room) || room != air.RoomOf[c] || !air.Passes(c, d) || !taken.Add(n))
                        continue;
                    zones[zone].cells.Add(n);
                    next.Enqueue((n, zone));
                }
            }
            Model.Zoned = zones;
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
        // a place said as a share of the length is about there: a cut farther off by these shares is as good, where that one leaves nothing but odd ends, or parts the bridge
        const int NotchedTries = 3, NotchedMost = 5;        // of them, before a flat cut is made; and builds in all
        const int Compared = 12;                // cuts, by what shows of them
        const double FloorShare = 0.5;           // of the most floor that one of them adds
        const double OddShare = 0.06, BridgeShare = 0.15;
        static readonly double[] s_floorCosts = { 0, 1, 4 };        // what floor missed costs a notched cut, tried in turn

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
            var cuts = m_slices.Ranked(bay, m_request.Moulded, m_slices.Within != null || m_request.Among != null);
            if (cuts.Count == 0)
                return !orThrow ? "no slice has anything to stretch" : throw new UserError("no slice of the hull has " + (bay ? "machines in dead space" : "a room's air") + " to stretch");
            if (StretchRequest.Share(m_request.At) is double share)
                cuts = cuts.OrderBy(c => Math.Round(Math.Abs(m_slices.ShareOf(c.Station) - share) + OddShare * c.Odd + (c.InBridge ? BridgeShare : 0), 2)).ToList();
            else if (station is int t)
                cuts = cuts.OrderBy(c => Math.Abs(c.Station - t)).Where(c => !exact || c.Station == t).ToList();
            if (m_request.Among is (int from, int to) && !exact)
                cuts = cuts.Where(c => c.Station >= from && c.Station <= to).ToList();
            bool notches = m_request.Moulded && m_request.Notches && m_slices.Within == null, isFree = station == null && StretchRequest.Share(m_request.At) == null && m_request.Among == null;
            var roomy = new List<Slices.Slice>();       // with floor enough
            if (notches && isFree)
            {
                // (of the best, those first that show least for the floor they add)
                double Shows(Slices.Slice c)
                {
                    m_slices.Notched(c, m_request.By, 0, out _, out double shown);
                    return shown / Math.Max(m_slices.FloorAt(c.Station), 1);
                }
                var best = cuts.Where(c => !c.InBridge).Take(Compared).ToList();
                int most = best.Select(c => m_slices.FloorAt(c.Station)).DefaultIfEmpty(0).Max();
                best = best.Where(c => m_slices.FloorAt(c.Station) >= FloorShare * most).OrderBy(Shows).ToList();
                cuts = best.Concat(cuts.Except(best)).ToList();
                roomy = best;
            }
            var tried = new List<string>();
            // (through the bridge where nowhere else does)
            var tries = cuts.Where(c => !c.InBridge || exact || StretchRequest.Station(m_request.At) != null).Take(Tries).Concat(cuts.Where(c => c.InBridge).Take(Tries)).Distinct().ToList();
            // (each column where that shows least; flat, where something comes of it: at the same station, or after a few others where any will do)
            var ways = tries.SelectMany(c => notches ? s_floorCosts.Select(f => (cut: c, floor: (double?)f)).Append((c, null)) : new[] { (cut: c, floor: (double?)null) });
            if (notches && isFree)
                ways = tries.Where(roomy.Contains).Take(NotchedTries).SelectMany(c => s_floorCosts.Select(f => (c, (double?)f)).Append((c, null))).Concat(tries.Select(c => (c, (double?)null)));
            string refused = null;
            int notchedBuilds = 0;
            // (where no notched cut is better than the flat one, that has its turn before the next station's)
            HashSet<int> notchedAt = new HashSet<int>(), flatAt = new HashSet<int>();
            int inTurn = notches && isFree ? tries.Where(roomy.Contains).Take(NotchedTries).Count() * (s_floorCosts.Length + 1) : 0, turn = 0;
            (int station, Dictionary<Vector3I, int> at) last = (0, null);
            foreach (var (cut, floor) in ways.ToList())
            {
                string how = null;
                bool notched = floor != null, isInTurn = turn++ < inTurn;
                if (!notched && (isInTurn && notchedAt.Contains(cut.Station) || !flatAt.Add(cut.Station)))
                    continue;
                if (notched && notchedBuilds == NotchedMost)
                    continue;
                var at = notched ? m_slices.Notched(cut, m_request.By, floor.Value, out how) : null;
                if (at != null)
                    notchedAt.Add(cut.Station);
                // (one that comes out as the last did fails as it did)
                if (notched && (at == null || last.at != null && last.station == cut.Station && last.at.Count == at.Count && at.All(a => last.at.TryGetValue(a.Key, out int s) && s == a.Value)))
                    continue;
                last = (cut.Station, at);
                notchedBuilds += notched ? 1 : 0;
                var section = Stretched.Built(s => new Section(m_hull.Model, m_slices, cut, m_request, m_carriesAhead, s, at), s => s.Build(), out var faults);
                if (notched && faults.Count > 0)
                {
                    refused = "station " + cut.Station + ": " + string.Join(", ", faults.Take(2));
                    continue;
                }
                if (!notched && refused != null)
                    how = "a notched cut isn't made (" + refused + ")";
                if (faults.Count == 0)
                {
                    var (model, now, filler, notes) = (m_hull.Model, m_hull.Now, m_hull.Filler, m_hull.Notes.Count);
                    m_hull.Take(section, cut.Issues.Count > 0 && !m_request.Moulded ? "; not a clean cut (" + string.Join("; ", cut.Issues) + "), but nothing came of it" : "" + (how == null ? "" : "; " + how));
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
            throw new UserError(tried.Count == 0 ? "the hull has no slice there to stretch" : "no cut leaves the design as it was:\n  " + string.Join("\n  ", tried));
        }
    }
}
