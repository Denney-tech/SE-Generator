using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;
using Sandbox.Common.ObjectBuilders;
using Sandbox.Definitions;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>What a stage may do to the design, by its fidelity.</summary>
    public enum Freedom
    {
        /// <summary>Only the design's look is kept.</summary>
        StyleOnly,
        /// <summary>Its blocks may be placed anew.</summary>
        RePlace,
        /// <summary>... moved.</summary>
        Shift,
        /// <summary>... swapped for others in their place.</summary>
        Swap,
        /// <summary>What's there stays, and things are only added.</summary>
        Keep,
    }

    /// <summary>What a build is asked for.</summary>
    public sealed class Request
    {
        /// <summary>{target: "x1.5", "+20%", "+2", "-1" or "=12.5"}.</summary>
        public Dictionary<string, string> Targets { get; private set; } = new Dictionary<string, string>();
        /// <summary>How true each stage stays to the source, 1 (all of it) to 0.</summary>
        public Dictionary<Stage, double> Fidelity { get; private set; } = new Dictionary<Stage, double>();
        /// <summary>{a grid's number: what's asked of it alone}.</summary>
        public readonly Dictionary<int, GridRequest> Grids = new Dictionary<int, GridRequest>();
        /// <summary>What's added or taken away comes in mirrored pairs; and what else was asked of that.</summary>
        public bool Mirrored = true;
        public readonly MirrorRequest Mirrors = new MirrorRequest();
        /// <summary>Whether conveyors may run over the hull; null: where there's no way inside, or anywhere on a station.</summary>
        public Router.Over? ConveyorsOutside;
        /// <summary>A network with no oxygen may be joined to one that has it, where that's how a vent gets any.</summary>
        public bool JoinsNetworks;
        public readonly CeilingRequest Ceilings = new CeilingRequest();
        /// <summary>The machines of a kind that go for as much by another block: the kind and the block.</summary>
        public readonly List<(string kind, string key)> Replaced = new List<(string, string)>();
        /// <summary>Where a production room's machines stand.</summary>
        public readonly RowsRequest Rows = new RowsRequest();
        public readonly MessRequest Mess = new MessRequest();
        /// <summary>The kinds of furniture that move to rooms of their own.</summary>
        public readonly List<string> Relocated = new List<string>();
        /// <summary>{a target of what rooms are furnished with: the blocks its pieces are dealt from}.</summary>
        public readonly Dictionary<string, IReadOnlyList<string>> Mix = new Dictionary<string, IReadOnlyList<string>>();
        /// <summary>Irrigation stands in a room, under the farm plots, not hidden with the machines.</summary>
        public bool ShowsIrrigation;
        /// <summary>A target that can't be met is met as far as it goes.</summary>
        public bool Most;
        /// <summary>The chain's generation it's built from (CHAIN[:N]), or nothing for the first of a new one; null for in no chain.</summary>
        public string Chain;
        /// <summary>Machines the hull has no dead space for stand against the walls of these rooms, by what's in their names; none keeps them out of rooms.</summary>
        public IReadOnlyList<string> Hosts = DefaultHosts;
        /// <summary>... against their walls, or behind false ones: the first, where both.</summary>
        public bool AgainstWalls = true, InClosets = true;
        /// <summary>Whether what's added is reached by walking, or seen.</summary>
        public PlacementRules Placement = new PlacementRules();
        /// <summary>The looks its blocks come in, and the DLCs it may need.</summary>
        public LookPreferences Looks { get; private set; } = new LookPreferences();
        /// <summary>Which thrusters are added, and how they stand.</summary>
        public ThrustRequest Thrust { get; private set; } = new ThrustRequest();
        /// <summary>What the conveyors laid are made of.</summary>
        public PieceSets Pieces { get; private set; } = new PieceSets();
        public readonly UpgradeRequest Upgrades = new UpgradeRequest();
        public readonly VentRequest Vents = new VentRequest();
        /// <summary>Where on the hull sun blocks go.</summary>
        public readonly SunRequest Sun = new SunRequest();
        /// <summary>How the hull is lengthened before anything else, one after the other.</summary>
        public List<StretchRequest> Stretches { get; private set; } = new List<StretchRequest>();
        /// <summary>Rooms built onto the hull once it has its shape, one after the other.</summary>
        public readonly List<GrowRequest> Rooms = new List<GrowRequest>();
        /// <summary>Which docked craft stay.</summary>
        public readonly CraftRequest Craft = new CraftRequest();
        /// <summary>The people it's to house.</summary>
        public readonly CrewRequest Crew = new CrewRequest();
        /// <summary>What works the airlocks among them.</summary>
        public readonly LockRequest Locks = new LockRequest();
        /// <summary>Which decks its rooms go on.</summary>
        public readonly Editing.LayoutRequest Layout = new Editing.LayoutRequest();
        /// <summary>Machines the design no longer has, which more may be copied from where it has no other: a carrier gave them up for its craft.</summary>
        internal IReadOnlyList<Block> Spare { get; private set; } = new Block[0];
        /// <summary>Changes made by hand between the steps that shape the hull, or to what's built.</summary>
        internal readonly List<Editing.HandStep> Hand = new List<Editing.HandStep>();
        /// <summary>The other designs a build of one reads: those that blocks are pasted from, and the one whose layout its rooms go by.</summary>
        internal List<string> Beside(string source)
        {
            var others = Hand.SelectMany(s => Editing.Edit.Pasted(s.Edits)).ToList();
            try
            {
                if (Layout.Sorts)
                    others.Add(Corrections.First(source, new Inserted[0]).source);
            }
            catch (UserError)
            {
                // (a source that names nothing is told of when it's read)
            }
            return others.Where(s => s != source).Distinct().ToList();
        }
        /// <summary>What a longer hull keeps in the source's proportion to its mass.</summary>
        public readonly HashSet<string> Kept = new HashSet<string>();
        static readonly Dictionary<string, string> s_keeps = new Dictionary<string, string> { ["accel"] = null, ["power"] = "power", ["storage"] = "storage", ["h2"] = "h2", ["solar"] = "solar panels" };

        /// <param name="said">Names with + or commas between.</param>
        public void Keep(string said)
        {
            foreach (string k in said.Split('+', ','))
                if (!s_keeps.ContainsKey(k.Trim()) || !Kept.Add(k.Trim()))
                    throw new UserError("--keep takes " + string.Join(", ", s_keeps.Keys) + " with + between, not \"" + said + "\"");
        }

        /// <summary>The targets that keep a hull that has grown as able as the source was: its accelerations, and the rest by mass.</summary>
        internal IEnumerable<(string target, double value)> KeptOf(Measures was, Measures now)
        {
            double more = now.Mass / Math.Max(was.Mass, 1);
            foreach (string k in s_keeps.Keys.Where(Kept.Contains))
                if (k == "accel")
                    foreach (var t in was.Thrust.Where(t => t.Value > 0))
                        yield return ("accel." + t.Key, t.Value / Math.Max(was.Mass, 1));
                else if (was.Kinds[s_keeps[k]] is double has && has > 0)
                    // (panels in fours, as many on each side and above as below)
                    yield return (s_keeps[k], k == "solar" ? 4 * Math.Ceiling(has * more / 4 - 1e-9) : has * more);
        }

        /// <summary>Another number gives other places where machines move.</summary>
        public int Seed = 1;
        /// <summary>The same, met as far as it goes.</summary>
        internal Request AsFarAsItGoes()
        {
            var other = (Request)MemberwiseClone();
            other.Most = true;
            return other;
        }

        /// <summary>The same for a carrier that gave up some machines: the targets their kinds are to be brought to, and the machines to copy.</summary>
        internal Request Without(IEnumerable<KeyValuePair<string, string>> back, IEnumerable<Block> gone)
        {
            var other = With(new KeyValuePair<string, string>[0], Stretches);
            foreach (var t in back)
                other.Targets[t.Key] = t.Value;
            other.Spare = Spare.Concat(gone).ToList();
            return other;
        }

        /// <summary>The same with more targets, and other stretches.</summary>
        internal Request With(IEnumerable<KeyValuePair<string, string>> targets, List<StretchRequest> stretches)
        {
            var other = (Request)MemberwiseClone();
            other.Targets = Targets.Concat(targets).ToDictionary(t => t.Key, t => t.Value);
            other.Stretches = stretches;
            return other;
        }

        /// <summary>What a docked craft is asked for: its own, and what's asked of the whole build.</summary>
        internal Request ForGrid(GridRequest ask)
        {
            var one = new Request { Fidelity = Fidelity.ToDictionary(f => f.Key, f => f.Value), Master = Master, Mirrored = Mirrored, Most = Most, Seed = Seed, Looks = Looks, Pieces = Pieces, Placement = Placement };
            one.Take(ask);
            return one;
        }

        /// <summary>Goes by what's asked of its own grid by number.</summary>
        void Take(GridRequest ask)
        {
            if (ask.Master is double master)
            {
                Master = master;
                Fidelity.Clear();
            }
            foreach (var f in ask.Fidelity)
                Fidelity[f.Key] = f.Value;
            foreach (var t in ask.Targets)
                Targets[t.Key] = t.Value;
            Thrust = Thrust.With(ask.Thrust);
        }

        /// <summary>The same, with what was asked of the main grid by its number among the rest.</summary>
        internal Request OfMain(int main)
        {
            if (!Grids.TryGetValue(main, out var ask))
                return this;
            var other = With(new KeyValuePair<string, string>[0], Stretches);
            other.Fidelity = Fidelity.ToDictionary(f => f.Key, f => f.Value);
            other.Take(ask);
            return other;
        }

        /// <summary>Nothing is to be changed.</summary>
        public bool IsPlain => !Craft.Any && !Crew.Any && Grids.Count == 0 && !Layout.Sorts && Stretches.Count == 0 && Hand.Count == 0 && Rooms.Count == 0 && Replaced.Count == 0 && Relocated.Count == 0 && Of(Stage.Placement) >= Freedom.Swap && Targets.Count == 0 && Looks.IsDefault && !Thrust.Lays && !Upgrades.Any && !Vents.Any;
        /// <summary>How true the stages stay that Fidelity doesn't name.</summary>
        public double Master = 1;
        public static readonly IReadOnlyList<string> DefaultHosts = new[] { "engineering", "production", "cargo", "refinery", "workshop", "hangar", "storage" };

        internal double FidelityOf(Stage s) => Fidelity.TryGetValue(s, out double f) ? f : Master;
        public Freedom Of(Stage s) => FidelityOf(s) is double f && f >= 0.95 ? Freedom.Keep : f >= 0.7 ? Freedom.Swap : f >= 0.5 ? Freedom.Shift : f >= 0.3 ? Freedom.RePlace : Freedom.StyleOnly;

        /// <summary>A target's value from the design's own.</summary>
        public static double Apply(double value, string spec)
        {
            var m = Regex.Match(spec.Trim(), @"^(?<op>[x*+=-])?(?<n>[0-9]*\.?[0-9]+)(?<share>%)?$");
            if (!m.Success)
                throw new UserError("a target is x1.5, +20%, +2, -1 or =12.5, not \"" + spec + "\"");
            double n = double.Parse(m.Groups["n"].Value, CultureInfo.InvariantCulture), by = m.Groups["share"].Success ? value * n / 100 : n;
            switch (m.Groups["op"].Value)
            {
                case "x":
                case "*": return value * n;
                case "+": return value + by;
                case "-": return value - by;
                default: return n;
            }
        }
    }

    /// <summary>What a kind of block gives a design, and where more of it goes.</summary>
    sealed class Kind
    {
        /// <summary>In the hull's dead space; on the hull, clear all round to turn; on the hull, clear ahead to fire; in a room; flat on the hull, in the sun.</summary>
        public enum Place { Inside, Turret, Gun, Room, Sun }
        /// <summary>The network it must join.</summary>
        public enum Net { None, Main, Hydrogen }

        public string Name, Unit = "";
        public Place Where;
        public Net Joins;
        /// <summary>What a block counts for toward the target, 0 for another kind; and whether more may be copied from it.</summary>
        public Func<Block, double> Of;
        public Func<Block, bool> Copied = b => true;
        /// <summary>What's furnished: its blocks' family and a part of their name, the zone it belongs to, and the block where nothing says which.</summary>
        public string Family, Has, Zone, Fallback;
        /// <summary>Nobody works it by hand, so it goes where machines do before it takes a room's floor.</summary>
        public bool Stowed;

        /// <summary>The group its mirroring is asked for by (MirrorRequest).</summary>
        public string Group => Where == Place.Room ? "rooms" : Where == Place.Sun ? "sun" : Where == Place.Inside ? "machinery" : "mounts";

        /// <summary>The same kind, where machines go.</summary>
        public Kind AsMachine()
        {
            var kind = (Kind)MemberwiseClone();
            kind.Where = Place.Inside;
            return kind;
        }

        static T Def<T>(Block b) where T : MyCubeBlockDefinition => b.Def?.Game as T;
        static double Tank(Block b, bool hydrogen) => Def<MyGasTankDefinition>(b) is MyGasTankDefinition t && (t.StoredGasId.SubtypeName == "Hydrogen") == hydrogen ? t.Capacity : 0;
        static double One(bool counts) => counts ? 1 : 0;

        static readonly Dictionary<BlockDef, List<(Kind kind, double amount)>> s_given = new Dictionary<BlockDef, List<(Kind, double)>>();

        /// <summary>What a block gives, of each kind it gives any of.</summary>
        public static IReadOnlyList<(Kind kind, double amount)> Given(Block b)
        {
            List<(Kind, double)> given = null;
            if (b.Def == null || !s_given.TryGetValue(b.Def, out given))
            {
                given = All.Select(k => (k, k.Of(b))).Where(k => k.Item2 > 0).ToList();
                if (b.Def != null)
                    s_given[b.Def] = given;
            }
            return given;
        }

        public static readonly IReadOnlyList<Kind> All = new[]
        {
            new Kind { Name = "cargo", Unit = "m3", Joins = Net.Main, Of = b => b.Type == "CargoContainer" ? b.Def?.Holds ?? 0 : 0,
                Copied = b => b.Family == "cargo" && b.Def.Ports.Count > 0 },       // (not lockers and racks)
            new Kind { Name = "power", Unit = "MW", Joins = Net.Main, Of = b => Def<MyBatteryBlockDefinition>(b) == null ? Def<MyPowerProducerDefinition>(b)?.MaxPowerOutput ?? 0 : 0,
                Copied = b => b.Type == "Reactor" || b.Type == "HydrogenEngine" },
            new Kind { Name = "storage", Unit = "MWh", Of = b => Def<MyBatteryBlockDefinition>(b)?.MaxStoredPower ?? 0 },
            new Kind { Name = "h2", Unit = "L", Joins = Net.Hydrogen, Of = b => Tank(b, true) },
            new Kind { Name = "o2", Unit = "L", Joins = Net.Main, Of = b => Tank(b, false) },
            new Kind { Name = "refineries", Joins = Net.Main, Of = b => One(b.Type == "Refinery") },
            new Kind { Name = "assemblers", Joins = Net.Main, Of = b => One(b.Type == "Assembler" && b.Family != "food processors") },
            new Kind { Name = "turrets", Where = Place.Turret, Joins = Net.Main, Of = b => One(b.Family == "turrets") },
            new Kind { Name = "weapons", Where = Place.Gun, Joins = Net.Main, Of = b => One(b.Family == "fixed guns" || b.Family == "launchers") },
        }.Concat(SunRequest.Kinds).Concat(Furniture.All).ToList();

        /// <summary>Hydrogen comes from it, or is kept in it.</summary>
        public static bool HasHydrogen(Block b) => b.Type == "OxygenGenerator" && b.Family != "irrigation" || Tank(b, true) > 0;
    }

    /// <summary>What a build gives, its docked craft aside: its mass, each kind's sum, and its thrust each way.</summary>
    sealed class Measures
    {
        public readonly double Mass;
        public readonly Dictionary<string, double> Kinds = Kind.All.ToDictionary(k => k.Name, k => 0.0);
        public readonly Dictionary<string, double> Thrust = Stats.Ways.ToDictionary(w => w, w => 0.0);
        /// <summary>{(way, type): thrusters}.</summary>
        public readonly Dictionary<(string, string), int> Thrusters = new Dictionary<(string, string), int>();

        public int Count(string way, string type) => Thrusters.TryGetValue((way, type), out int n) ? n : 0;

        /// <param name="more">Mass that's still to come.</param>
        public Measures(Build build, Frame frame, double more = 0)
        {
            Mass = more;
            var main = build.Source.Main;
            foreach (var g in main.Tree)
            {
                var turn = g.Pose * MatrixD.Invert(main.Pose);
                foreach (var b in build.Grids[g.Index])
                {
                    Mass += b.Def?.Game.Mass ?? 0;
                    foreach (var (kind, amount) in Kind.Given(b))
                        Kinds[kind.Name] += amount;
                    if (!(b.Def?.Game is MyThrustDefinition t))
                        continue;
                    var push = Vector3D.TransformNormal(Base6Directions.GetVector(b.ToGrid(Direction.Backward)), turn);     // (its flame leaves its front)
                    if (push.AbsMax() < 0.9)
                        continue;                       // (turned aside: it pushes no one way)
                    string way = frame.Named(Base6Directions.GetClosestDirection((Vector3)push));
                    Thrust[way] += t.ForceMagnitude;
                    var key = (way, t.ThrusterType.ToString());
                    Thrusters[key] = Thrusters.TryGetValue(key, out int n) ? n + 1 : 1;
                }
            }
        }
    }

    /// <summary>
    /// Brings a build to its targets: adds copies of the design's own blocks where the design would have them, or takes blocks away.
    ///   accel.WAY (m/s2), thrust.WAY (N)    thrusters pushing forward, back, left, right, up or down
    ///   thrusters.WAY.TYPE (a count)           ... ion, hydrogen or atmospheric ones
    ///   cargo, power, storage, h2, o2, refineries, assemblers, turrets, weapons
    ///   solar panels, oxygen farms, algae farms   on the hull, in the sun
    ///   what rooms are furnished with (Furniture): beds, kitchens, medical rooms, farm plots ...
    /// </summary>
    public sealed partial class Targets
    {
        const int ThrustPasses = 8, MassRounds = 3;
        const double Corner = 3;                        // cells nearer its own kind that a side against a wall is worth

        readonly Build m_build;
        readonly Design m_design;
        readonly Request m_request;
        readonly Site m_site;
        readonly RoomSpace m_rooms;
        readonly Seal m_seal;
        readonly Router m_router;
        readonly HashSet<Vector3I> m_hull;
        readonly HashSet<long> m_named;                 // blocks a toolbar names, one by one
        readonly HashSet<string> m_namedGroups;         // ... and the groups of the grid's terminal
        readonly List<Grid> m_terminal;                 // the grids that share it
        readonly HashSet<Vector3I> m_first;             // the cells the design's own blocks stand in
        readonly (int axis, double plane) m_mirror;
        readonly Stretched m_stretched;
        Passage m_passage;
        Exposure m_exposed;
        Dictionary<Vector3I, string> m_hosts;

        /// <summary>What was done, what stands where the design wouldn't have it, and the targets not met, each in a line.</summary>
        public readonly List<string> Notes = new List<string>(), Warnings = new List<string>(), Unmet = new List<string>();
        /// <summary>What each target came to.</summary>
        public readonly List<Outcome> Outcomes = new List<Outcome>();
        /// <summary>How far the targets not met are from it, each as a share of what's wanted; and how many added blocks stand where a longer hull might spare them.</summary>
        internal double Shortfall { get; private set; }
        internal int Astray { get; private set; }
        public Site Site => m_site;
        internal Design Design => m_design;
        /// <summary>The walk was asked about what was added.</summary>
        internal bool Walked => m_passage != null;

        /// <param name="stretched">How the design came by its hull, where that was lengthened.</param>
        public Targets(Build build, Design design, Request request, Stretched stretched = null)
        {
            m_stretched = stretched;
            m_build = build;
            m_design = design;
            m_request = request;
            m_site = new Site(build, design.Model.Main);
            m_rooms = new RoomSpace(m_site, design, request.Ceilings.Of, request.Of(Stage.Zoning) < Freedom.Keep);
            m_seal = new Seal(m_site, m_rooms, design);
            m_main = new GridKind(design.Model, m_site.Grid, design.Signals.Class);
            m_router = new Router(m_site, m_rooms, m_seal, design, d => request.Looks.IsDefault ? d : request.Looks.Choose(d, m_main) ?? d)
            {
                MaySwap = request.Of(Stage.Networks) < Freedom.Keep,
                Outside = request.ConveyorsOutside ?? (design.Signals.Class == "station" || design.Signals.Class == "base" ? Router.Over.Allow : Router.Over.Avoid),
            };
            m_router.Accept = pieces => !pieces.Any(p => Near(p.Min)) || Passage?.Keeps(pieces) != false;
            if (m_router.MaySwap)
                m_router.InRooms = c => Passage?.Stands(c) == false;
            m_router.Filler.UnionWith(stretched?.Filler ?? Enumerable.Empty<Vector3I>());
            m_hull = design.Air.Envelope.Volume;
            m_first = m_site.Cells.Keys.Set();
            m_named = new HashSet<long>(design.Model.Blocks.SelectMany(b => Automation.Items(b.Data)).OfType<MyObjectBuilder_ToolbarItemTerminalBlock>().Select(i => i.BlockEntityId));
            var groups = Automation.Groups(design.Model);
            m_terminal = design.Model.Grids.Where(g => groups[g] == groups[m_site.Grid]).ToList();
            m_namedGroups = new HashSet<string>(m_terminal.SelectMany(g => g.Blocks).SelectMany(b => Automation.Items(b.Data)).OfType<MyObjectBuilder_ToolbarItemTerminalGroup>().Select(i => i.GroupName ?? ""));
            int side = Bank.MirrorAxis(design);
            m_mirror = (side, request.Mirrors.PlaneOf(side) ?? design.PlaneOf(side));
        }

        double m_later;                                 // what the armour and conveyor pieces weigh that come after the thrusters
        Measures Measured => new Measures(m_build, m_design.Frame, m_later);
        string m_group;                                 // what's being added, as MirrorRequest names it
        /// <summary>The mirrors to add in: pairs, then single pieces for what's left where nothing else was asked.</summary>
        IEnumerable<(int axis, double plane)?> PairsFirst => Mirror == null ? new (int, double)?[] { null } : m_request.Mirrors.For(m_group) == true ? new[] { Mirror } : new[] { Mirror, null };

        /// <summary>The mirror's axis and plane where changes come in pairs, or null.</summary>
        (int axis, double plane)? Mirror => !m_single && (m_request.Mirrors.For(m_group) ?? m_request.Mirrored) && (m_request.Mirrors.IsOn(m_mirror.axis) ?? m_design.Judging.Symmetry[m_mirror.axis].Mirrored) ? m_mirror : ((int, double)?)null;

        /// <summary>Works through the request's targets. Thrust comes last, as everything placed before it is mass, and again while that changes any, as each way's thrusters are mass for the others.</summary>
        public void Meet()
        {
            var source = Measured;
            var wanted = m_request.Targets.Select(t => (target: t.Key, value: Request.Apply(Value(source, t.Key), t.Value))).ToList();
            if (m_request.Kept.Count > 0 && m_stretched != null)
            {
                var kept = m_request.KeptOf(new Measures(new Build(m_stretched.Source), m_design.Frame), source).Where(t => !m_request.Targets.ContainsKey(t.target)).ToList();
                wanted.AddRange(kept);
                Notes.Add("kept as the source has them, for the hull's mass: " + string.Join(", ", kept.Select(t => string.Format(CultureInfo.InvariantCulture, "{0} {1:0.##}", t.target, t.value))));
            }
            Rejoin();
            Move();
            Restyle();
            m_router.SeeWorked();                                  // (a mod's look of a tool may reach farther)
            Replace();
            Relocate();
            LayMess();
            if (m_locked.Count > 0)
                throw new DlcsNeeded(m_locked, m_needed.OrderBy(d => d, StringComparer.Ordinal).ToList());
            bool IsMet(double have, double value) => Math.Abs(have - value) <= Math.Max(Growth.Tolerance * Math.Abs(value), 1e-9);
            bool IsThrust(string t) => t.StartsWith("accel.") || t.StartsWith("thrust.") || t.StartsWith("thrusters.");
            // (sun blocks after what's inside, the wide panels before the farms that fit round them; vents after what makes and keeps their oxygen)
            var order = wanted.Where(t => !IsThrust(t.target)).OrderBy(t => t.target == "air vents" ? int.MaxValue : SunRequest.TurnOf(t.target)).ThenBy(t => m_request.ShowsIrrigation && t.target == "irrigation" ? 0 : 1).ThenBy(t => t.target, StringComparer.Ordinal).ToList();
            var thrust = wanted.Where(t => IsThrust(t.target)).OrderBy(t => t.target.StartsWith("thrusters.") ? 0 : 1).ThenBy(t => t.target, StringComparer.Ordinal).ToList();
            var failed = new Dictionary<string, string>();                      // {target: what's said of it}
            void Bring(string target, double value)
            {
                if (failed.ContainsKey(target))
                    return;
                var now = Measured;
                double have = Value(now, target);
                if (IsMet(have, value) || have > value && m_rounded.Contains(target))
                    return;
                m_group = IsThrust(target) ? "thrust" : Kind.All.First(k => k.Name == target).Group;
                string why = m_request.Of(Stage.Placement) == Freedom.StyleOnly ? "the placement stage keeps only the design's style, so there's nothing to add to"
                    : IsThrust(target) ? Thrust(target, value, now) : Machines(Kind.All.First(k => k.Name == target), value, now);
                if (why != null)
                    Fail(target, value, why);
            }
            void Fail(string target, double value, string why)
            {
                failed[target] = string.Format(CultureInfo.InvariantCulture, "{0}: {1:0.##}, wanted {2:0.##}: {3}", target, Value(Measured, target), value, why);
                Unmet.Add(failed[target]);
            }
            foreach (var (target, value) in order.Where(t => t.target != "air vents"))
                Bring(target, value);
            Upgrade();
            WorkLocks();
            Vent();
            foreach (var (target, value) in order.Where(t => t.target == "air vents"))      // (after the rooms --vents names have theirs, or none)
                Bring(target, value);
            m_group = "thrust";
            LayBanks();
            for (int round = 1; ; round++)
            {
                BringThrust();
                // what comes after weighs too: where that takes an acceleration off its target, the thrust is brought there again with it counted
                int mark = m_site.Mark, notes = Notes.Count, warnings = Warnings.Count;
                double weighed = m_site.Mass;
                Finish();
                double came = m_site.Mass - weighed;
                bool isOff = thrust.Any(t => t.target.StartsWith("accel.") && !failed.ContainsKey(t.target) && !IsMet(Value(new Measures(m_build, m_design.Frame), t.target), t.value));
                if (!isOff || round == MassRounds || Math.Abs(came - m_later) < 1)
                    break;
                m_site.Back(mark);
                Notes.RemoveRange(notes, Notes.Count - notes);
                Warnings.RemoveRange(warnings, Warnings.Count - warnings);
                m_later = came;
            }
            m_later = 0;
            var built = Measured;
            foreach (var (target, value) in wanted)
            {
                double have = Value(built, target);
                Outcomes.Add(new Outcome(target, Value(source, target), value, have));
                Notes.Add(string.Format(CultureInfo.InvariantCulture, "{0}: {1:0.##} {4}, {2:0.##} wanted, {3:0.##} built", target, Value(source, target), value, have, m_stretched == null ? "in the source" : m_stretched.IsLonger ? "on the longer hull" : m_request.Rooms.Count > 0 ? "on the hull with its new rooms" : "in the design as changed by hand"));
                if (failed.TryGetValue(target, out string said) && IsMet(have, value))
                    Unmet.Remove(said);                         // (what came after it weighs, too)
                else if (said != null)
                    Shortfall += Math.Min(1, Math.Abs(have - value) / Math.Max(Math.Abs(value), 1e-9));
                else if (!m_short.Contains(target) && !IsMet(have, value))
                    Warnings.Add(string.Format(CultureInfo.InvariantCulture, "{0}: {1:0.##} is as near to {2:0.##} as whole blocks{3} come", target, have, value, Mirror != null ? ", in mirrored pairs," : ""));
            }
            if (!m_request.Most)
                Demand();

            void BringThrust()
            {
                for (int pass = 1, mark = -1; mark != m_site.Mark; pass++)
                {
                    mark = m_site.Mark;
                    var changed = new HashSet<string>();
                    var left = new Dictionary<string, double>();                        // how far each target was from met as its own turn left it
                    var movers = thrust.ToDictionary(t => t.target, t => new List<string>());       // ... and those whose turn moved it since
                    double Off((string target, double value) t, Measures m) => Math.Abs(Value(m, t.target) - t.value);
                    var now = Measured;
                    foreach (var t in thrust)
                    {
                        int before = m_site.Mark;
                        Bring(t.target, t.value);
                        if (m_site.Mark != before)
                        {
                            changed.Add(t.target);
                            var then = now;
                            now = Measured;
                            foreach (var o in left.Keys.Where(o => Value(now, o) != Value(then, o)))
                                movers[o].Add(t.target);
                        }
                        left[t.target] = Off(t, now);
                    }
                    if (pass < ThrustPasses)
                        continue;
                    // (one whole blocks came no nearer to, and nothing moved since, isn't undone)
                    foreach (var t in thrust.Where(t => !failed.ContainsKey(t.target) && !IsMet(Value(now, t.target), t.value) && Off(t, now) > left[t.target]).ToList())
                        Fail(t.target, t.value, changed.Contains(t.target) ? "it and " + string.Join(", ", movers[t.target]) + " undo each other" : "what was changed for " + string.Join(", ", movers[t.target]) + " undid it");
                    break;
                }
            }

            void Finish()
            {
                m_group = null;
                var (dressed, bare) = m_router.Dress(m_request.Pieces, d => m_request.Looks.Allows(d.Game), Mirror, (now, was) => !Near(now.Min) || Passage?.Keeps(new[] { now }, gone: new[] { was }) != false);
                if (dressed != null)
                    Notes.Add(dressed);
                Warnings.AddRange(bare);
                DressRooms();
                CoverBanks();
            }
        }

        /// <summary>Refuses what isn't as asked.</summary>
        internal void Demand()
        {
            if (Unmet.Count > 0)
                throw new NotMet(Unmet);
        }

        /// <summary>Some blocks mustn't go: one was put there by hand, or a toolbar would have nothing left to act on, as it names one of them, or a group with no other.</summary>
        bool Stay(params Block[] blocks)
        {
            if (blocks.Any(b => b.Hand != null))
                return true;
            var groups = m_site.Build.Groups;
            string NameOf(VRage.Game.MyObjectBuilder_BlockGroup g) => g.Name ?? "";
            // {a group's name: the blocks of it that would go}
            var going = blocks.SelectMany(b => m_site.GroupsOf(b)).GroupBy(i => NameOf(groups[m_site.Grid.Index][i])).Where(g => m_namedGroups.Contains(g.Key));
            return blocks.Any(b => m_named.Contains(b.Data.EntityId)) || going.Any(g => m_terminal.Sum(t => groups[t.Index].Where(x => NameOf(x) == g.Key).Sum(x => x.Blocks.Count)) <= g.Count());
        }

        /// <summary>A person in the rooms may brush past what's in a cell, or stand on it.</summary>
        bool Near(Vector3I c)
        {
            Vector3I low = c - 1, high = c + 1;
            for (var it = new Vector3I_RangeIterator(ref low, ref high); it.IsValid(); it.MoveNext())
                if (m_rooms.Kept.Contains(it.Current))
                    return true;
            return false;
        }

        internal static double Value(Measures m, string target)
        {
            if (m.Kinds.TryGetValue(target, out double v))
                return v;
            var parts = target.Split('.');
            if (parts.Length == 2 && m.Thrust.TryGetValue(parts[1], out v) && (parts[0] == "accel" || parts[0] == "thrust"))
                return parts[0] == "thrust" ? v : v / Math.Max(m.Mass, 1);
            if (parts.Length == 3 && parts[0] == "thrusters" && m.Thrust.ContainsKey(parts[1]))
                return m.Count(parts[1], ThrustRequest.TypeOf(parts[2]));
            throw new UserError("no target \"" + target + "\": " + string.Join(", ", m.Kinds.Keys.Concat(m.Thrust.Keys.SelectMany(w => new[] { "accel." + w, "thrust." + w, "thrusters." + w + ".TYPE" }))));
        }

        static double Distance(Vector3I min, Vector3I max, IReadOnlyList<Vector3I> to)
        {
            if (to.Count == 0)
                return 0;
            double least = double.MaxValue;
            foreach (var c in to)
            {
                var away = Vector3I.Clamp(c, min, max) - c;
                least = Math.Min(least, Vector3I.Dot(away, away));
            }
            return Math.Sqrt(least);
        }

        /// <summary>How far a box sticks out of the bounds the grid had.</summary>
        double SticksOut(Vector3I min, Vector3I max)
        {
            var g = m_site.Grid;
            return Vector3I.Max(max - g.Max, Vector3I.Zero).RectangularLength() + Vector3I.Max(g.Min - min, Vector3I.Zero).RectangularLength();
        }

        /// <summary>Free cells next to what stands, in the open outside.</summary>
        IEnumerable<Vector3I> Shell() => m_site.Cells.Keys.SelectMany(c => c.Neighbours()).Distinct(Vector3I.Comparer).Where(IsOutside);
        bool IsOutside(Vector3I c) => m_site.IsFree(c) && !m_hull.Contains(c);
        /// <summary>Dead space: the hull's empty cells no room needs.</summary>
        bool IsDead(Vector3I c) => m_site.IsFree(c) && m_hull.Contains(c) && !m_rooms.Kept.Contains(c) && !m_router.IsWorked(c);
        /// <summary>Where people walk, which everything added is asked about; null for a design with no rooms.</summary>
        Passage Passage => m_passage ?? (m_passage = m_design.Air.Rooms.Count > 0 ? new Passage(m_site, m_design) : null);

        Exposure Exposed => m_exposed ?? (m_exposed = new Exposure(m_site, m_rooms, m_design, m_request.Placement, c => Passage?.Stands(c) != false));
        static string BarredBy(IEnumerable<Rule> rules) => string.Join(", ", rules.Select(r => r.ToString()));
        string BarOf(BlockDef block) => "the places left aren't as the placement rules want (" + BarredBy(Exposed.RulesOf(block)) + ")";

        /// <summary>Whether the blocks added stand as the placement rules want; warns of those that don't.</summary>
        bool WarnMissed(string target, IReadOnlyList<Block> added)
        {
            var missed = Exposed.Missed(added).ToList();
            Astray += missed.Sum(m => m.Item2);
            foreach (var (rule, blocks) in missed)
                Warnings.Add(string.Format("{0}: {1} of {2} added stand where the rule {3} would rather not have them; --access and --visibility set other rules", target, blocks, added.Count, rule));
            return missed.Count == 0;
        }

        /// <summary>{free cell: its zone} of the rooms and parts of rooms machines may stand in, but for those in front of doors.</summary>
        Dictionary<Vector3I, string> Hosts
        {
            get
            {
                if (m_hosts != null)
                    return m_hosts;
                m_hosts = new Dictionary<Vector3I, string>(Vector3I.Comparer);
                var doors = m_site.Blocks.Where(b => b.IsDoor).SelectMany(b => b.Cells()).SelectMany(c => c.Neighbours()).Set();
                foreach (var z in m_design.Uses.Rooms.ZoneOf.Where(z => m_request.Hosts.Any(h => z.Value?.Contains(h) == true) && m_design.Air.RoomOf.ContainsKey(z.Key) && m_site.IsFree(z.Key) && !doors.Contains(z.Key)))
                    m_hosts[z.Key] = z.Value;
                return m_hosts;
            }
        }

        /// <summary>How many of a box's sides stand against the design's own blocks, every cell of them; -1 where it doesn't rest on some all over.</summary>
        int Against(Vector3I min, Vector3I max)
        {
            bool Backed(Direction d)
            {
                Vector3I to = Base6Directions.GetIntVector(d), low = Vector3I.Max(min, min + (max - min) * to), high = Vector3I.Min(max, max + (max - min) * to);
                low += to;
                high += to;
                for (var it = new Vector3I_RangeIterator(ref low, ref high); it.IsValid(); it.MoveNext())
                    if (!m_first.Contains(it.Current))
                        return false;
                return true;
            }
            var down = Base6Directions.GetFlippedDirection(m_design.Frame.Up);
            return Backed(down) ? Base6Directions.EnumDirections.Count(d => Frame.Square(d, down) && Backed(d)) : -1;
        }

        bool IsBurnt(Block b) => b.Cells().SelectMany(m_site.FlamesIn).Distinct().Any(e => e.Burns(b));

        /// <summary>The main network, by the block of it with the most cargo on it; or the hydrogen's.</summary>
        Func<Block, bool> On(Kind.Net net)
        {
            if (net == Kind.Net.None || m_alone)
                return null;
            if (m_onto != null)
                return m_onto;
            if (net == Kind.Net.Hydrogen)
                return Kind.HasHydrogen;
            var nets = new Networks(m_site.Blocks);
            var most = m_site.Blocks.Where(b => b.Type == "CargoContainer" && nets.Of.ContainsKey(b)).GroupBy(b => nets.Of[b]).OrderByDescending(g => g.Count()).FirstOrDefault()?.First();
            return b => b == most;
        }

        /// <summary>Where a machine goes: in the hull's dead space or mounted on it; against a room's walls; behind a false wall in one; in the stead of those it's for.</summary>
        enum Where { Usual, Walls, Closet, Stead }

        /// <summary>Brings a kind of machine to its target, by copies of the model the design has most of, the others where that finds no place.</summary>
        string Machines(Kind kind, double wanted, Measures now)
        {
            double have = now.Kinds[kind.Name];
            var own = m_site.Blocks.Where(b => kind.Of(b) > 0 && kind.Copied(b)).ToList();
            if (wanted < have)
                return Take(own, kind.Of, have, wanted, now.Mass, (v, m) => v, "", b => Mirror);
            if (kind.Where == Kind.Place.Room)
                return kind.Stowed && !m_request.ShowsIrrigation && own.Count > 0 && Machines(kind.AsMachine(), wanted, now) == null ? null : Furnish(kind, wanted, Measured.Kinds[kind.Name]);
            if (kind.Where == Kind.Place.Sun)
                return InSun(kind, own, wanted, have);
            if (own.Count == 0)
                own = m_request.Spare.Where(b => kind.Of(b) > 0 && kind.Copied(b)).ToList();
            if (own.Count == 0)
                return "the design has none to copy";
            var models = own.GroupBy(b => b.Def).OrderByDescending(g => g.Count()).Select(g => g.ToList()).ToList();
            return Place(kind, models, own, PlacesOf(kind), wanted);
        }

        /// <summary>Where machines of a kind go, the first first.</summary>
        List<Where> PlacesOf(Kind kind)
        {
            var places = new List<Where> { Where.Usual };
            if (kind.Where == Kind.Place.Inside && m_request.Hosts.Count > 0)
                places.AddRange(new[] { Where.Walls, Where.Closet }.Where(w => w == Where.Walls ? m_request.AgainstWalls : m_request.InClosets));
            return places;
        }

        /// <summary>Adds copies of the first of some models till there's as much of a kind as wanted, the others where that finds no place; or why not.</summary>
        string Place(Kind kind, List<List<Block>> models, List<Block> own, List<Where> places, double wanted)
        {
            // as the placement rules want first, again while that adds some (a rule for so many of them asks something else of the next); then as they allow
            bool ruled = models.Any(m => Exposed.RulesOf(m[0].Def).Count > 0);
            for (bool strict = ruled; ; )
            {
                string why = null;
                int added = m_site.Blocks.Count;
                foreach (var place in places)
                {
                    if ((place == Where.Walls || place == Where.Closet) && Hosts.Count == 0)
                    {
                        why += "; no room is one machines stand in (" + string.Join(", ", m_request.Hosts) + ")";
                        break;
                    }
                    double refused = double.PositiveInfinity;           // the least a model gives that found no place
                    foreach (var model in models)
                    {
                        string unmet = place == Where.Closet ? InClosets(kind, model, own, wanted, strict) : Machines(kind, model, own, place, wanted, Measured, strict);
                        // (one too big to come nearer says nothing of a smaller one that found no place)
                        if (unmet == null && kind.Of(model[0]) <= refused)
                            return null;
                        refused = unmet == null ? refused : Math.Min(refused, kind.Of(model[0]));
                        if (model == models[0])
                            why = why == null ? unmet : why + "; " + unmet;
                    }
                }
                if (!strict)
                    return why;
                strict = m_site.Blocks.Count > added;
            }
        }

        /// <summary>Behind false walls, one closet after another while each takes some; one that takes none goes again.</summary>
        string InClosets(Kind kind, List<Block> model, List<Block> own, double wanted, bool strict)
        {
            var like = Styled(model[0], out string locked);
            if (like == null)
                return locked;
            if (Exposed.MustBeSeen(like.Def))
                return "nobody sees them behind a false wall (" + BarredBy(Exposed.RulesOf(like.Def)) + ")";
            string why = "no closet has room";
            for (int i = 0; i < ClosetsMost && Passage != null; i++)
            {
                double have = Measured.Kinds[kind.Name], each = kind.Of(like);
                int copies = Math.Max(1, (int)Math.Round((wanted - have) / each)), mark = m_site.Mark, notes = Notes.Count, warnings = Warnings.Count;
                var closet = Closet(like.Def, Upright(like), Mirror != null ? (copies + 1) / 2 : copies);
                if (closet == null)
                    break;
                why = Machines(kind, model, own, Where.Closet, wanted, Measured, strict);
                if (Measured.Kinds[kind.Name] <= have)
                {
                    m_site.Back(mark);
                    Notes.RemoveRange(notes, Notes.Count - notes);
                    Warnings.RemoveRange(warnings, Warnings.Count - warnings);
                    break;
                }
                if (why == null)
                    return null;
            }
            return why;
        }

        /// <summary>A machine's poses that stand as it does, its own first.</summary>
        static List<MyBlockOrientation> Upright(Block like) => Base6Directions.EnumDirections.Where(f => Frame.Square(f, like.Orientation.Up)).Select(f => new MyBlockOrientation(f, like.Orientation.Up))
            .OrderBy(p => p.Forward == like.Orientation.Forward ? 0 : 1).ToList();

        /// <summary>model: the design's own of one model, whose looks and poses the copies take; own: all of the kind.</summary>
        string Machines(Kind kind, List<Block> model, List<Block> own, Where where, double wanted, Measures now, bool strict)
        {
            bool rooms = where == Where.Walls, stead = where == Where.Stead;
            double have = now.Kinds[kind.Name];
            var like = Styled(model[0], out string locked);
            if (like == null)
                return locked;
            var near = own.SelectMany(b => b.Cells()).ToList();
            bool inside = kind.Where == Kind.Place.Inside;
            var side = MountedBy(model[0]);
            var growth = new Growth(m_site, m_router, like, have, now.Mass)
            {
                Among = model[0],
                Each = kind.Of(like),
                Within = m_within,
                Mirror = Mirror,
                Joins = like.Def.Ports.Count > 0 ? On(like.Type == "HydrogenEngine" ? Kind.Net.Hydrogen : kind.Joins) : null,
                // (a machine nobody turns to: any way round, upright as it is)
                Poses = stead && s_turnsFreely.Contains(like.Type) && like.Def.Base != null ? Upright(like).Concat(AllPoses).Distinct().ToList() : inside ? Upright(like) : model.GroupBy(b => b.Orientation).OrderByDescending(g => g.Count()).Select(g => g.Key).ToList(),
                Places = stead ? () => m_freed.Concat(m_hull.Where(IsDead)).Where(m_site.IsFree).Distinct(Vector3I.Comparer) : inside ? (Func<IEnumerable<Vector3I>>)(() => rooms ? Hosts.Keys.Where(IsHost) : m_hull.Where(IsDead)) : Shell,
                Open = stead ? c => m_site.IsFree(c) && (m_freed.Contains(c) || IsDead(c)) : rooms ? IsHost : inside ? (Func<Vector3I, bool>)IsDead : IsOutside,
                // (in a room: into its corners and nooks)
                Score = (min, max) => stead ? -Box(min, max).Count(m_freed.Contains) : Distance(min, max, near) + (rooms ? -Corner * Against(min, max) : 2 * SticksOut(min, max)),
                // (in another's place: on its base, whatever pieces its conveyors take)
                Unsound = (min, pose) => stead ? OffBase(m_site.Sketch(like, like.Def, min, pose), m_site.Cells) : 0,
                Misses = (min, max) => Exposed.Misses(like.Def, min, max, strict),
                Bar = BarOf(like.Def),
                IsHidden = added => strict && Exposed.Missed(added.ToList()).Any(),
                // (a room's walls are asked for, by the rules or as --machinery-rooms allows them: no reason for a longer hull)
                Preferred = b => stead || rooms || SticksOut(b.Min, b.Max) == 0,
                Fits = b =>
                {
                    if (IsBurnt(b))
                        return false;
                    if (stead)
                        return b.Cells().Any(m_freed.Contains);
                    if (rooms)
                        return Against(b.Min, b.Max) > 0;
                    if (inside)
                        return true;
                    var foot = b.ToGrid(side);
                    return b.Cells().Any(c => m_first.Contains(c.Next(foot)) && m_site.Cells.TryGetValue(c.Next(foot), out var under) && Mounts.Joined(b, under, foot))
                        && (kind.Where == Kind.Place.Turret ? IsClearRound(b, foot) : IsClearAhead(b));
                },
            };
            if (Passage != null)
            {
                growth.Accept = b => Passage.Keeps(b);
                growth.Refusal = "no place leaves people their way and what they use";
            }
            string why = growth.To(wanted);
            if (growth.Added.Count > 0)
                Notes.Add(string.Format("{0}: {1} x {2} added", kind.Name, growth.Added.Count, like.Subtype == "" ? like.Type : like.Subtype));
            Astray += growth.Astray;
            bool asRuled = WarnMissed(kind.Name, growth.Added);
            if (growth.Added.Count > 0 && rooms)
            {
                string by = string.Join(", ", growth.Added.Select(b => Hosts[b.Min]).Distinct());
                if (asRuled && Exposed.RulesOf(like.Def).Any(r => r.Want != Reach.Hidden))
                    Notes.Add(string.Format("{0}: {1} added stand against the walls of rooms ({2}), where the placement rules want them", kind.Name, growth.Added.Count, by));
                else
                    Warnings.Add(string.Format("{0}: {1} added stand against the walls of rooms ({2}), as the hull has no dead space left for them; --machinery-hosts names other rooms, --machinery-rooms dead keeps them out", kind.Name, growth.Added.Count, by));
            }
            else if (growth.Astray > 0)
                Warnings.Add(string.Format("{0}: {1} of {2} added stand out of the hull's bounds: a longer hull (--stretch AT:CELLS:moulded:fit) or a lower target would keep them in", kind.Name, growth.Astray, growth.Added.Count));
            return why == null ? null : why + (stead ? " where they stood" : rooms ? " against the rooms' walls" : where == Where.Closet ? " behind a false wall" : inside ? " in the hull's dead space" : " on the hull") + (growth.Mirror != null ? " for mirrored " : " for ") + like.Key + ", after adding " + growth.Added.Count;
        }

        /// <summary>The side of its own a block is held by most.</summary>
        Direction MountedBy(Block b) => Cells.Around.OrderByDescending(d => b.Cells().Count(c => m_first.Contains(c.Next(d)) && m_site.Cells.TryGetValue(c.Next(d), out var o) && o != b && Mounts.Joined(b, o, d)))
            .Select(b.ToOwn).First();

        /// <summary>The share of the side a block is made to stand on that nothing but conveyors, or nothing at all, holds it by: 0 also where it has none such.</summary>
        static double OffBase(Block b, IReadOnlyDictionary<Vector3I, Block> cells)
        {
            if (!(b.Def?.Base is Direction own))
                return 0;
            var foot = b.ToGrid(own);
            var soles = b.Cells().Where(c => !c.Next(foot).IsInsideInclusiveEnd(b.Min, b.Max)).ToList();
            return 1 - soles.Count(c => cells.TryGetValue(c.Next(foot), out var under) && !Router.IsPiece(under) && Mounts.Joined(b, under, foot)) / (double)soles.Count;
        }

        /// <summary>A turret turns on its base: nothing stands beside or over what's above the base's own layer.</summary>
        bool IsClearRound(Block b, Direction foot)
        {
            var down = Base6Directions.GetIntVector(foot);
            int Depth(Vector3I c) => Vector3I.Dot(c, down);
            int lowest = b.Cells().Max(Depth), layers = lowest - b.Cells().Min(Depth) + 1;
            return b.Cells().Where(c => layers == 1 || Depth(c) < lowest).All(c => Cells.Around.Where(d => d != foot).Select(d => c.Next(d)).All(n => n.IsInsideInclusiveEnd(b.Min, b.Max) || m_site.IsFree(n)));
        }

        /// <summary>A gun fires ahead: its line is clear for a way.</summary>
        bool IsClearAhead(Block b)
        {
            const int Line = 6;
            var ahead = Base6Directions.GetIntVector(b.ToGrid(Direction.Forward));
            return b.Cells().All(c => Enumerable.Range(1, Line).Select(k => c + ahead * k).All(n => n.IsInsideInclusiveEnd(b.Min, b.Max) || IsOutside(n)));
        }

        /// <summary>
        /// Takes blocks away, a mirrored pair at a time where theirs come in pairs, until a value is as near its target as it gets: of
        /// those that come equally near, the farthest from the rest first. Never one a toolbar names, nor one that carries others'
        /// conveyors, and a hole that would let a room's air out is plugged with armour.
        /// </summary>
        string Take(List<Block> from, Func<Block, double> each, double have, double wanted, double mass, Func<double, double, double> value, string what, Func<Block, (int axis, double plane)?> mirrorOf)
        {
            var middle = from.Count == 0 ? Vector3.Zero : from.Aggregate(Vector3.Zero, (s, b) => s + b.Centre) / from.Count;
            int taken = 0;
            double closest = double.PositiveInfinity;                   // what keeping some leaves out of reach
            while (value(have, mass) > wanted * (1 + Growth.Tolerance))
            {
                double now = value(have, mass);
                var steps = new List<(double off, double far, Block[] blocks, double less, double lighter)>();
                var seen = new HashSet<Block>();
                closest = double.PositiveInfinity;
                foreach (var b in from.Where(seen.Add))
                {
                    var blocks = new[] { b };
                    bool alone = false;
                    if (mirrorOf(b) is (int axis, double plane) && b.Min[axis] + b.Max[axis] != (int)Math.Round(2 * plane))
                    {
                        var min = b.Min;
                        min[axis] = (int)Math.Round(2 * plane) - b.Max[axis];
                        var twin = m_site.Cells.TryGetValue(min, out var t) && t.Min == min && t.Extent == b.Extent && t != b && (from.Contains(t) || IsImage(b, t)) ? t : null;     // (a side thruster's twin pushes the other way)
                        alone = twin == null;
                        if (twin != null && seen.Add(twin))
                            blocks = new[] { b, twin };
                    }
                    int n = alone ? 2 : 1;
                    double less = n * blocks.Where(from.Contains).Sum(each), lighter = n * blocks.Sum(x => (double)x.Def.Game.Mass), off = Math.Abs(value(have - less, mass - lighter) - wanted);
                    if (off >= Math.Abs(now - wanted))
                        continue;
                    if (alone || Stay(blocks) || TakesLastVent(blocks))
                        closest = Math.Min(closest, off);
                    else
                        steps.Add((off, (b.Centre - middle).Length(), blocks, less, lighter));
                }
                double weighed = m_site.Mass;
                var step = steps.OrderBy(s => s.off).ThenByDescending(s => s.far).FirstOrDefault(s => Remove(s.blocks));
                if (step.blocks == null)
                {
                    closest = steps.Select(s => s.off).DefaultIfEmpty(closest).Min();
                    break;
                }
                from = from.Except(step.blocks).ToList();
                have -= step.less;
                mass += m_site.Mass - weighed;                          // (with the armour that plugs its holes)
                taken += step.blocks.Length;
                if (closest >= step.off)
                    closest = double.PositiveInfinity;
            }
            if (taken > 0)
                Notes.Add(string.Format("{0}{1} blocks taken away", what, taken));
            return closest < Math.Abs(value(have, mass) - wanted) ? "after taking " + taken + " away, those a closer step needs were put there by hand, are named by toolbars, carry others' conveyors, hold the grid, people or a room's air, or have no twin" : null;
        }

        bool IsImage(Block b, Block twin) => b.Type == twin.Type && m_site.Mirror(b, m_mirror.axis, m_mirror.plane) is Block image && image.Key == twin.Key && image.Orientation.Equals(twin.Orientation);

        /// <summary>Removes blocks unless that parts others' conveyors or the grid, lets a room's air out past plugging, or takes people's way or footing.</summary>
        internal bool Give(Block b) => !Stay(b) && Remove(new[] { b });

        bool Remove(IReadOnlyList<Block> blocks)
        {
            int mark = m_site.Mark;
            var before = new Networks(m_site.Blocks);
            var holes = blocks.SelectMany(b => b.Cells()).ToList();
            var on = blocks.Select(b => Mounts.Of(b, m_site.Cells).ToList()).ToList();
            if (blocks.Count == 2 && on[0].Contains(blocks[1]))
                on = new List<List<Block>> { on[0].Union(on[1]).ToList() };
            var held = on.Select(o => o.Where(b => !blocks.Contains(b)).ToList()).ToList();
            foreach (var b in blocks)
                m_site.Remove(b);
            var after = new Networks(m_site.Blocks);
            if (after.Of.GroupBy(o => before.Of[o.Key]).Any(net => net.Select(o => o.Value).Distinct().Skip(1).Any()) || held.Any(h => h.Skip(1).Any(b => !m_site.HoldsTogether(h[0], b))))
            {
                m_site.Back(mark);
                return false;
            }
            var plugs = new List<Block>();
            if (!m_seal.Holds(holes))
            {
                foreach (var c in holes)
                    if (Plug(c) is Block plug)
                        plugs.Add(plug);
                if (!m_seal.Holds(holes))
                {
                    m_site.Back(mark);
                    return false;
                }
            }
            if (Passage?.Keeps(plugs, gone: blocks) != false)
                return true;
            m_site.Back(mark);
            return false;
        }

        /// <summary>An armour cube in a cell, as the armour beside it is painted.</summary>
        Block Plug(Vector3I c)
        {
            var beside = c.Neighbours().Where(m_site.Cells.ContainsKey).Select(n => m_site.Cells[n]).FirstOrDefault(b => b.Def != null && Analysis.Shell.IsArmour(b) && !b.Subtype.Contains("Panel"));
            if (beside == null)
                return null;
            string cube = (m_site.Grid.Large ? "Large" : "Small") + (beside.Subtype.Contains("Heavy") ? "Heavy" : "") + "BlockArmorBlock";
            var plug = m_site.Like(beside, BlockDef.Find("CubeBlock/" + cube), c, MyBlockOrientation.Identity, plain: true);
            m_site.Add(plug);
            return plug;
        }
    }
}
