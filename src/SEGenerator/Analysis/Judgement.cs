using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Analysis
{
    /// <summary>A call the analysis makes: how sure it is (0 to 1), why, and what else it could be. The owner's word outranks it.</summary>
    public sealed class Judgement
    {
        /// <summary>What is judged, and about what: "design", a room's number, a cell as [x,y,z], a block as [grid,[x,y,z]].</summary>
        public readonly string Kind, About;
        public readonly string Value;
        public readonly double Sure;
        /// <summary>The best first.</summary>
        public readonly IReadOnlyList<(string value, double sure)> Others;
        public readonly IReadOnlyList<string> Why;
        /// <summary>What the analysis had made of it, where the owner says otherwise; or null.</summary>
        public readonly string Read;
        public readonly double ReadSure;

        public Judgement(string kind, string about, string value, double sure, IEnumerable<string> why, IEnumerable<(string value, double sure)> others = null, string told = null)
        {
            (Kind, About, Value, Sure) = (kind, about, value, Limit(sure));
            Others = (others ?? new (string, double)[0]).Select(o => (o.value, Limit(o.sure))).ToList();
            Why = why.ToList();
            if (told == null)
                return;
            (Read, ReadSure) = (Value, Sure);
            (Value, Sure) = (told, 1);
        }

        public static string At(Vector3I c) => "[" + c.X + "," + c.Y + "," + c.Z + "]";
        public static string At(Block b) => "[" + b.Grid.Index + "," + At(b.Min) + "]";

        public static double Limit(double share) => Math.Max(0, Math.Min(1, share));

        /// <summary>How well a measure passes a line: 0.5 on it, 1 a width above, 0 a width below.</summary>
        public static double Past(double measure, double line, double width) => Limit(0.5 + 0.5 * (measure - line) / width);

        public override string ToString() => Kind + " " + About + ": " + Value + " (" + Sure.ToString("0.00") + ")";
    }

    /// <summary>Something worth a second look: a close call, a call the overview speaks against, or one the owner corrected.</summary>
    public sealed class Review
    {
        public readonly string About, Why, Text;

        public Review(string about, string why, string text) => (About, Why, Text) = (about, why, text);
    }

    /// <summary>
    /// A rough reading of the whole design from counts alone: what kinds of place it's likely to have (0 to 1). It's weighed against what
    /// the closer readings find.
    /// </summary>
    public sealed class Overview
    {
        /// <summary>Docked craft; doors a craft fits through; connectors that face up under open sky; connectors, and those on joints; and the clamps on joints.</summary>
        public readonly int Craft, CraftDoors, Landings, Connectors, OnJoints, Clamps;
        public readonly double Hangar, Pad, Docking, Carrier;

        internal static bool IsClamp(Block b) => b.Type == "LandingGear" || b.Type == "MagneticPlate";

        public Overview(Design d)
        {
            var g = d.Model.Main;
            var up = Base6Directions.GetIntVector(d.Frame.Up);
            bool UnderSky(Block b) => b.Cells().All(c => !Enumerable.Range(1, CraftSpace.Sky).Any(k => g.Cells.TryGetValue(c + up * k, out var over) && over != b));
            var carried = g.Tree.Skip(1).SelectMany(s => s.Blocks).ToList();
            var connectors = g.Blocks.Where(b => b.Type == "ShipConnector").ToList();
            Craft = Overlay.Parked(d.Model).Values.SelectMany(c => c).Distinct().Count();
            CraftDoors = g.Blocks.Count(CraftAccess.IsCraftDoor);
            Landings = connectors.Count(b => b.ToGrid(Base6Directions.Direction.Forward) == d.Frame.Up && UnderSky(b));
            OnJoints = carried.Count(b => b.Type == "ShipConnector");
            Connectors = connectors.Count + OnJoints;
            Clamps = carried.Count(IsClamp);
            Hangar = CraftDoors == 0 ? 0.1 : Craft > 0 ? 0.8 : 0.6;                                 // (a way in, and a craft that uses it)
            Pad = Landings == 0 ? 0.1 : Math.Min(1, 0.6 + 0.1 * (Landings - 1));
            Docking = Craft > 0 ? 0.9 : Connectors > OnJoints ? 0.5 : OnJoints == 0 ? 0.05 : Clamps > 0 ? 0.5 : 0.4;      // (on joints alone: docking arms, or an apparatus' own)
            Carrier = Math.Min(1, 0.05 + 0.25 * Craft + (CraftDoors > 0 ? 0.2 : 0));
        }
    }

    /// <summary>
    /// The analysis's calls about a design and how sure each is, with what's worth a second look. The rooms, bridges, craft spaces and
    /// connectors are called where they're found (RoomUses, CraftSpace, Connector); here each call is weighed.
    /// </summary>
    public sealed class Judging
    {
        const double Close = 0.6;                       // a call less sure than this is a close one
        const double Unlikely = 0.2, Expected = 0.6;    // the overview's
        const int ClampReach = 4;                       // cells: a clamp this near a joint's connector holds a craft there
        const int PairReach = 2;                        // cells between two connectors a craft docks at together
        const double WalkInLeast = 12;                  // m² of floor inside that people walk about on
        const int CockpitCrew = 2;                      // a crew this small does without
        const double Misfit = 0.5;                      // of its score a sub-class keeps whose crew the interior doesn't suit
        const double OtherSizeLeast = 0.25, OtherSizeGood = 0.5;

        public readonly Overview Overview;
        public readonly Judgement Class, SubClass, Interior;
        public readonly List<Judgement> Rooms, Bridges, Spaces, Connectors;
        /// <summary>How many craft it could hold at its connectors, and how sure that is.</summary>
        public readonly int Docks;
        public readonly double DocksSure;
        public readonly List<Review> Review = new List<Review>();
        public readonly Complement Complement;
        public readonly List<AirlockWorks> Airlocks;
        public readonly List<Symmetry> Symmetry;
        /// <summary>What a design without rooms is; else null.</summary>
        public readonly Roomless Roomless;

        readonly Design m_design;

        public Judging(Design d)
        {
            m_design = d;
            Overview = new Overview(d);
            int blocks = d.Model.Blocks.Count();
            string cls = d.Signals.Class;
            var subs = d.Roles.SubClasses(cls, blocks).ToList();
            Class = new Judgement("class", "design", cls, 0.8, new[] { (d.Signals.Static ? "static" : "dynamic") + " grid, " + (d.Signals.Mass / 1000).ToString("0") + " t, thrust " + (d.Signals.Thrust / 1000).ToString("0")
                + " kN, " + Plan.Count(d.Signals.Suspensions, "wheel") }, told: Told("class", "design"));
            string judged = Told("sub-class", "design") ?? subs[0].name;
            var told = d.Corrections.Rooms(d.Air);
            Rooms = d.Uses.Rooms.Rooms.Select(r => Weigh(r, told.TryGetValue(r.Index, out var label) ? label : null)).ToList();
            Bridges = WeighBridges();
            Spaces = d.Uses.Areas.Where(a => a.Space != null && a.Cells.Count > 0).Select(Weigh).ToList();
            (Connectors, Docks, DocksSure) = WeighConnectors();
            Interior = ReadInterior();
            SubClass = WeighSubClass(cls, judged, subs);
            Complement = new Complement(d, Interior.Value);
            Airlocks = AirlockWorks.Find(d);
            Symmetry = Enumerable.Range(0, 3).Select(a => new Symmetry(d, a)).ToList();
            Roomless = d.Air.Rooms.Count == 0 ? new Roomless(d) : null;
            Look();
        }

        string Told(string kind, string about) => m_design.Corrections.Of(kind).FirstOrDefault(r => r.Subject == about)?.Text;

        /// <summary>
        /// A room's rules, each scored by how near its line the room is. The call is the first rule's that holds; it's as sure as the smallest
        /// margin among that rule and those before it, which failed.
        /// </summary>
        Judgement Weigh(RoomUse r, string told)
        {
            double Past(double x, double line, double width) => Judgement.Past(x, line, width);
            var uses = m_design.Uses.Rooms;
            double air = r.Room.Cells.Count * uses.Volume;
            var votes = r.Votes.Sum.Where(z => z != "hangar").Ranked.Select(v => v.Value).Take(2).ToList();
            double top = votes.FirstOrDefault(), lead = top > 0 ? (top - votes.Skip(1).FirstOrDefault()) / top : 0;
            double inside = r.Votes.Inside.Count > 0 ? r.Votes.Inside[r.Votes.Inside.Best] : 0;
            bool wayIn = (r.Access.HangarOut || r.InnerHangar) && r.Access.Clear, vented = r.WorkingVents > 0;

            double hangar = Math.Max(wayIn ? Math.Min(Past(air, RoomUses.Big, RoomUses.Big / 2), r.Access.HangarOut ? 1 : 0.8) : 0, Math.Max(r.Held > 0 && r.Access.Any ? 1 : 0, r.SmallBay ? vented ? 0.85 : 0.7 : 0));
            double exterior = r.Room.Sealed ? 0 : Past(r.OpenShare, RoomUses.ExteriorShare, 0.2);
            bool entry = r.Transit && !r.Helm;
            double weak = Past(RoomUses.Strong - 0.5 - top, 0, 3);          // (no use of its own)
            double airlock = !entry ? 0 : Math.Min(Past(RoomUses.AirlockMost - air, 0, RoomUses.AirlockMost - RoomUses.AirlockUsual / 2), weak) * (vented ? 1 : 0.3);
            double manual = !entry ? 0 : 0.5 + (Math.Min(Past(RoomUses.AirlockUsual - air, 0, RoomUses.AirlockUsual / 2), weak) - 0.5) * 0.6;
            double hall = Math.Min(Past(r.Doors, 2.5, 1.5), Math.Max(Past(r.WalkShare, RoomUses.Walkway, 0.3), Past(RoomUses.Thin - inside / r.Room.Cells.Count, 0, 0.15)));
            // (a room nothing votes for is a passage: unexplained, not close)
            double own = top > 0 ? 0.5 + 0.5 * lead : 0.75;
            var rules = new[] { ("hangar", hangar), (r.AsExterior, exterior), ("airlock", airlock), ("manual airlock", manual), ("hall", hall), (r.Own ?? "passage", own) };

            int won = (int)r.Rule;
            double score = rules[won].Item2, sure = 0.5 + rules.Take(won + 1).Min(x => Math.Abs(x.Item2 - 0.5));
            var others = rules.Where((x, i) => i != won && x.Item1 != r.Read && x.Item2 > 0.05).ToList();
            if (r.Rule == RoomRule.ManualAirlock && r.Own != null)
                others.Add((r.Own, 1 - score));
            if (r.Transit && vented && air > RoomUses.AirlockMost && r.Read != "hangar")
                others.Add(("hangar", 0.3));                                 // (all an airlock has, but too big: it may be a hangar under pressure)
            if (r.Rule == RoomRule.Own && r.Next != null && r.Next != r.Read)
                others.Add((r.Next, 0.5 - 0.5 * lead));
            var why = new List<string>
            {
                r.Room.Cells.Count + " cells (" + air.ToString("0") + " m3), " + Plan.Count(r.Doors, "door") + (r.Transit ? ", one out and one in" : "") + ", " + (r.Room.Sealed ? "sealed" : "leaky, " + (100 * r.OpenShare).ToString("0")
                    + " % beside open space"),
                "votes: " + (r.Votes.Sum.Count == 0 ? "none" : string.Join(", ", r.Votes.Sum.Ranked.Take(3).Select(v => v.Key + " " + v.Value))) + "; " + (100 * r.WalkShare).ToString("0") + " % walked",
            };
            if (r.Held > 0)
                why.Add("a docked craft stands in " + r.Held + " of its cells");
            if (r.Access.Any)
                why.Add("a door for craft: " + (r.Access.HangarOut ? "a hangar door to space or a leaky room" : r.InnerHangar ? "into a hangar that opens out" : "none that opens out")
                    + (r.Access.Clear ? "" : "; little height for craft: " + Plan.Count(r.Access.Tall, "column")));
            if (r.Transit)
                why.Add(r.Vents == 0 ? "no vent" : vented ? Plan.Count(r.WorkingVents, "vent") + " set to work it" : Plan.Count(r.Vents, "vent") + ", none set to depressurise or worked by automation");
            // (no other call is surer than this one leaves room for)
            return new Judgement("room kind", r.Index.ToString(), r.Read, sure, why, others.GroupBy(o => o.Item1).Select(o => (o.Key, Math.Min(o.Max(x => x.Item2), 1 - sure))).OrderByDescending(o => o.Item2), told);
        }

        /// <summary>The main bridge has the most command; it's as sure as its lead on the next.</summary>
        List<Judgement> WeighBridges()
        {
            var ranked = m_design.Uses.Rooms.Bridges.OrderByDescending(b => b.Score).ThenByDescending(b => b.Cells.Count).ToList();
            return ranked.Select((b, i) =>
            {
                int most = ranked[0].Score;
                double lead = ranked.Count == 1 ? 1 : (double)(most - (i < 2 ? ranked[1].Score : b.Score)) / Math.Max(most, 1), sure = ranked.Count == 1 ? 0.95 : 0.5 + 0.5 * lead;
                string about = Judgement.At(b.Cells.Sorted().First());
                return new Judgement("bridge", about, b.Label, sure, new[] { Plan.Count(b.Helms, "helm seat") + " (" + b.Ahead + " facing the bow), " + Plan.Count(b.Command, "other command block") + ": " + b.Score + " to the main bridge's " + most },
                    ranked.Count == 1 ? null : new[] { (b.Label == "bridge" ? "auxiliary controls" : "bridge", 1 - sure) }, Told("bridge", about));
            }).ToList();
        }

        /// <summary>An open hangar is roofed and big, else it's a docking bay: how far the space is from both lines.</summary>
        Judgement Weigh(Area a)
        {
            int cells = a.Space.Cells.Count;
            double open = Math.Abs(a.Space.Open - CraftSpace.OpenAbove) / CraftSpace.OpenAbove, big = (double)(cells - CraftSpace.RoofedLeast) / CraftSpace.RoofedLeast;
            bool pad = a.Label == "landing pad", hangar = a.Label == "open hangar";
            double sure = pad ? 0.9 : 0.5 + 0.5 * Judgement.Limit(hangar ? Math.Min(open, big) : big >= 0 ? open : -big);
            string about = Judgement.At(a.Cells.Sorted().First());
            return new Judgement("craft space", about, a.Label, sure, new[] { cells + " cells, " + (100 * a.Space.Open).ToString("0") + " % open above, " + Plan.Count(a.Space.Connectors.Count, "connector") + ", "
                + Plan.Count(a.Space.Positions, "landing position") }, pad || !hangar && 2 * cells <= CraftSpace.RoofedLeast ? null : new[] { (hangar ? "docking bay" : "open hangar", 1 - sure) }, Told("craft space", about));
        }

        (List<Judgement>, int docks, double sure) WeighConnectors()
        {
            var g = m_design.Model.Main;
            var clamps = g.Tree.SelectMany(s => s.Blocks).Where(Overview.IsClamp).Select(b => g.CellAt(b.World)).ToList();
            var all = new List<Judgement>();
            var docks = new List<List<(Connector at, double sure)>>();
            bool Near(Vector3I a, Connector c, int reach) => c.Front.Any(f => (f - a).AbsMax() <= reach);
            foreach (var c in m_design.Uses.Connectors)
            {
                bool clamp = clamps.Any(x => Near(x, c, ClampReach));
                var (sure, why, others) = Weigh(c, clamp);
                string about = Judgement.At(c.Block);
                all.Add(new Judgement("connector", about, c.Purpose, sure, new[] { (c.OnJoint ? "on a joint (grid " + c.Block.Grid.Index + ")" : "on the main grid") + (c.Block.OwnName is string name ? ", named \"" + name + "\"" : ""), why },
                    others, Told("connector", about)));
                if (c.Purpose != "port" && c.Purpose != "docking" && c.Purpose != "craft")
                    continue;
                var beside = docks.FirstOrDefault(d => d.Any(x => x.at.Front.Any(f => Near(f, c, PairReach))));     // (a craft docks at a pair as at one)
                if (beside == null)
                    docks.Add(beside = new List<(Connector, double)>());
                beside.Add((c, sure));
            }
            return (all, docks.Count, all.Count == 0 ? 1 : docks.Count == 0 ? 0.8 : docks.Min(d => d.Max(x => x.sure)));
        }

        static (double sure, string why, (string, double)[] others) Weigh(Connector c, bool clamp)
        {
            switch (c.Purpose)
            {
                case "craft": return (0.95, "a docked craft is at it", null);
                case "docking": return (0.85, "it's in a docking area or opens on one", null);
                case "link": return (0.8, "it faces another connector of its own grid", new[] { ("port", 0.2) });
                case "apparatus": return c.OnRig ? (0.85, "it's on a tool rig", new[] { ("port", 0.15) }) : (0.7, "it meets the design's own blocks", new[] { ("port", 0.3) });
                case "port" when c.OnJoint: return clamp ? (0.8, "a docking arm: a clamp beside it holds a craft", new[] { ("apparatus", 0.2) }) : (0.6, "a docking arm, with no clamp near it", new[] { ("apparatus", 0.4) });
                case "port": return (0.7, "it faces open space with room to approach", new[] { ("link", 0.15) });
                default: return (0.3, "nothing explains it: blocked ahead, by no docking area, on no rig", new[] { ("port", 0.3), ("apparatus", 0.3) });
            }
        }

        /// <summary>Whether people walk about in it, sit in it, walk only on it, or none of these.</summary>
        Judgement ReadInterior()
        {
            var ways = m_design.Plan.Circulation;
            double cell = Math.Pow(m_design.Model.Main.CellSize, 2), outside = ways.Count("exterior walkway") * cell, inside = ways.Walkable * cell - outside;
            return new Judgement("interior", "design", inside >= WalkInLeast ? "walk-in" : m_design.Crew.Helms > 0 ? "cockpit" : outside > 0 ? "exterior" : "none", 0.9, new[] { inside.ToString("0") + " m2 to walk on inside, "
                + outside.ToString("0") + " m2 outside; " + Plan.Count(m_design.Plan.Decks.Levels.Count, "deck") + ", " + Plan.Count(m_design.Plan.Sections.Count, "section") + "; " + (100.0 * ways.Vertical / Math.Max(1, ways.Total)).ToString("0")
                + " % of the ways go up and down" }, told: Told("interior", "design"));
        }

        /// <summary>
        /// The sub-class nearest in size and emphasis, if the interior suits its crew: none lives in a crew of nobody's, a small crew needs
        /// only a cockpit, a bigger one room to walk. Else the best that it suits takes its place, where that has more for it.
        /// </summary>
        Judgement WeighSubClass(string cls, string judged, List<(string name, double score, double size, double role)> subs)
        {
            string told = Told("sub-class", "design"), interior = Interior.Value;
            var now = subs.FirstOrDefault(s => s.name == judged);
            var why = new List<string> { "size " + now.size.ToString("0.00") + ", emphasis " + now.role.ToString("0.00") };
            bool Suits(string sub)
            {
                var (low, high) = Roles.CrewOf(cls, sub);
                return high == 0 ? interior == "none" || interior == "exterior" : low > CockpitCrew ? interior == "walk-in" : interior != "none";
            }
            if (now.name == null || Suits(judged))
                return new Judgement("sub-class", "design", subs[0].name, subs[0].score, why, told: told);
            var other = subs.FirstOrDefault(s => Suits(s.name) && s.size >= OtherSizeLeast && (interior != "walk-in" || Roles.CrewOf(cls, s.name).high >= 2));      // (people move about in it: no lone pilot's)
            string line = "a " + judged + "'s crew of " + Roles.CrewOf(cls, judged).low + " to " + Roles.CrewOf(cls, judged).high + " doesn't suit its interior (" + interior + ": " + Interior.Why[0] + ")"
                + (other.name == null ? "" : "; the best sub-class it suits: " + other.name);
            Review.Add(new Review("sub-class design", "against the interior", line));
            double held = now.score * Misfit;
            if (other.name == null || other.score <= held || other.role <= 0 && other.size < OtherSizeGood)
                return new Judgement("sub-class", "design", subs[0].name, subs[0].score, why, told: told);
            why.Add(line);
            return new Judgement("sub-class", "design", other.name, now.score, why, new[] { (judged, held) }, told);
        }

        void Look()
        {
            var judged = Rooms.Concat(Bridges).Concat(Spaces).Concat(Connectors).ToList();
            foreach (var j in judged)
                if (j.Read != null)
                    Review.Add(new Review(j.Kind + " " + j.About, "corrected", "the owner says " + j.Value + ", the analysis " + j.Read + " (" + j.ReadSure.ToString("0.00") + ")"));
                else if (j.Sure < Close)
                    Review.Add(new Review(j.Kind + " " + j.About, "close call", j + (j.Others.Count > 0 ? ", or " + j.Others[0].value : "")));
            var hangars = Rooms.Where(j => j.Value == "hangar").Concat(Spaces.Where(j => j.Value == "open hangar")).ToList();
            var pads = Spaces.Where(j => j.Value == "landing pad").ToList();
            foreach (var (found, likely) in new[] { (hangars, Overview.Hangar), (pads, Overview.Pad) })
                foreach (var j in found.Where(j => likely <= Unlikely && j.Read == null))
                    Review.Add(new Review(j.Kind + " " + j.About, "against the overview", j + ", but the overview makes one unlikely (" + likely.ToString("0.00") + ")"));
            if (Overview.Carrier >= Expected && hangars.Count + pads.Count == 0 && !Spaces.Any(j => j.Value == "docking bay"))
                Review.Add(new Review("design", "against the overview", "it's likely a carrier (" + Overview.Carrier.ToString("0.00") + "), but no hangar, pad or bay was found"));
        }
    }
}
