using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using Sandbox.Definitions;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>How a bank of thrusters grows: as the design has it; as a row; as a rectangle; as near a square as it gets; or any way beside its own; or in a ring round its biggest thruster.</summary>
    public enum BankShape { Keep, Linear, Rect, Square, Cluster, Ring }

    /// <summary>
    /// The thrusters asked for, each way they push: which types a target adds, and how they stand in banks. A setting for one way goes
    /// before one for all of them, and one for a type of thruster before both.
    /// </summary>
    public sealed class ThrustRequest
    {
        public static readonly IReadOnlyList<string> Types = new[] { "Ion", "Hydrogen", "Atmospheric" };
        const string All = "all";
        static readonly Regex s_bank = new Regex(@"^(?<way>[a-z]+)(\.(?<type>[a-z]+))?(:(?<field>cover)(?<value>)(?=:|$)|:(?<field>[a-z]+)=(?<value>[a-z0-9@]+))*$");

        public enum Cover { None, Cubes, Faired }

        /// <summary>One bank's settings, those given.</summary>
        public sealed class Bank
        {
            public BankShape? Shape;
            public int? Most;
            public bool? Mirrored;
            /// <summary>Each type of thruster has banks of its own.</summary>
            public bool? ByType;
            /// <summary>Its place across the flames, in cells: the horizontal way, and up.</summary>
            public (int wide, int high)? Size;
            /// <summary>Where it grows to that size: out, away from the mirror plane, in, up or down; or the type whose bank it stands beside, and on which side.</summary>
            public string Grow;
            public (string type, string side)? Beside;
            /// <summary>What a mirrored bank one thruster short does: down, stay short; up, a pair more; single, one on the mirror plane.</summary>
            public string Odd;
            /// <summary>Armour goes round it, in cubes or then faired into the hull.</summary>
            public Cover? Cover;

            internal Bank Over(Bank under) => under == null ? this : new Bank
            {
                Shape = Shape ?? under.Shape, Most = Most ?? under.Most, Mirrored = Mirrored ?? under.Mirrored, ByType = ByType ?? under.ByType, Size = Size ?? under.Size, Grow = Grow ?? under.Grow, Beside = Beside ?? under.Beside,
                Odd = Odd ?? under.Odd, Cover = Cover ?? under.Cover,
            };
        }

        readonly Dictionary<(string way, string type), Bank> m_banks = new Dictionary<(string, string), Bank>();
        static readonly string[] s_sides = { "out", "in", "up", "down" };
        /// <summary>Banks were asked for a place or a cover of their own, whatever the targets.</summary>
        public bool Lays => m_banks.Values.Any(b => b.Size != null || b.Cover > Cover.None);

        readonly Dictionary<string, IReadOnlyList<string>> m_fill = new Dictionary<string, IReadOnlyList<string>>();

        static string WayOf(string said) => said == All || Stats.Ways.Contains(said) ? said : throw new UserError("thrusters push " + string.Join(", ", Stats.Ways) + ", or all, not \"" + said + "\"");
        internal static string TypeOf(string said) => Types.FirstOrDefault(t => t.Equals(said, StringComparison.OrdinalIgnoreCase)) ?? throw new UserError("a thruster is one of " + string.Join(", ", Types).ToLowerInvariant() + ", not \"" + said + "\"");

        /// <param name="said">WAY[.TYPE][:split=type|none][:shape=...][:max=N][:mirror=yes|no][:size=WxH][:grow=SIDE][:beside=TYPE[@SIDE]][:odd=down|up|single][:cover[=cubes|no]]</param>
        public void SetBank(string said)
        {
            var m = s_bank.Match(said.ToLowerInvariant());
            UserError Wrong() => new UserError("a bank is WAY[.TYPE] with :split=type|none, :shape=" + string.Join("|", Enum.GetNames(typeof(BankShape))).ToLowerInvariant() + ", :max=N, :mirror=yes|no, :size=WxH, :grow=out|in|up|down, :beside=TYPE@out|in|up|down, :odd=down|up|single or :cover[=cubes|no], not \"" + said + "\"");
            if (!m.Success)
                throw Wrong();
            var bank = new Bank();
            for (int i = 0; i < m.Groups["field"].Captures.Count; i++)
            {
                string field = m.Groups["field"].Captures[i].Value, value = m.Groups["value"].Captures[i].Value;
                if (field == "split" && (value == "type" || value == "none"))
                    bank.ByType = value == "type";
                else if (field == "shape" && !char.IsDigit(value[0]) && Enum.TryParse(value, true, out BankShape shape))
                    bank.Shape = shape;
                else if (field == "max" && int.TryParse(value, out int most) && most > 0)
                    bank.Most = most;
                else if (field == "mirror" && (value == "yes" || value == "no"))
                    bank.Mirrored = value == "yes";
                else if (field == "size" && value.Split('x') is var by && by.Length == 2 && int.TryParse(by[0], out int wide) && int.TryParse(by[1], out int high) && wide > 0 && high > 0)
                    bank.Size = (wide, high);
                else if (field == "grow" && s_sides.Contains(value))
                    bank.Grow = value;
                else if (field == "beside" && value.Split('@') is var its && its.Length <= 2 && s_sides.Contains(its.ElementAtOrDefault(1) ?? "out"))
                    bank.Beside = (TypeOf(its[0]), its.ElementAtOrDefault(1) ?? "out");
                else if (field == "odd" && (value == "down" || value == "up" || value == "single"))
                    bank.Odd = value;
                else if (field == "cover" && (value == "" || value == "cubes" || value == "no"))
                    bank.Cover = value == "" ? Cover.Faired : value == "cubes" ? Cover.Cubes : Cover.None;
                else
                    throw Wrong();
            }
            var at = (WayOf(m.Groups["way"].Value), m.Groups["type"].Success ? TypeOf(m.Groups["type"].Value) : null);
            m_banks[at] = Checked(bank.Over(m_banks.TryGetValue(at, out var before) ? before : null));
        }

        /// <summary>A ring stands round a thruster, and not in a rectangle.</summary>
        static Bank Checked(Bank bank) => bank?.Shape == BankShape.Ring && bank.Size != null ? throw new UserError("a bank takes :shape=ring or :size=WxH, not both") : bank;

        /// <summary>Takes over another's settings, over its own.</summary>
        internal ThrustRequest With(ThrustRequest over)
        {
            var both = new ThrustRequest();
            foreach (var b in m_banks.Concat(over.m_banks))
                both.m_banks[b.Key] = b.Value.Over(both.m_banks.TryGetValue(b.Key, out var before) ? before : null);
            foreach (var f in m_fill.Concat(over.m_fill))
                both.m_fill[f.Key] = f.Value;
            return both;
        }

        /// <param name="types">TYPE[+TYPE]: what's added, the next where the last finds no more room.</param>
        public void SetFill(string way, string types) => m_fill[WayOf(way)] = types.Split('+').Select(TypeOf).ToList();

        /// <summary>The types a way's target adds; null for the design's own.</summary>
        public IReadOnlyList<string> Fill(string way) => m_fill.TryGetValue(way, out var types) || m_fill.TryGetValue(All, out types) ? types : null;

        /// <summary>How thrusters of a type stand that push one way; null where nothing was asked.</summary>
        public Bank For(string way, string type)
        {
            Bank bank = null;
            foreach (var at in new[] { (All, null), (way, null), (All, type), (way, type) })
                if (m_banks.TryGetValue(at, out var own))
                    bank = own.Over(bank);
            if (bank != null && bank.ByType == null && m_banks.Keys.Any(k => k.type != null && (k.way == way || k.way == All)))
                bank = new Bank { ByType = true }.Over(bank);
            return Checked(bank);
        }
    }

    /// <summary>The thrusters that fire one way as they stand, in banks: those within a cell's gap of each other.</summary>
    sealed class ThrustBanks
    {
        const int Gap = 1;
        const double Filled = 0.7;              // a bank that fills less of its rectangle is a cluster (Analysis.Bank)

        sealed class Group
        {
            public List<Block> Blocks;
            /// <summary>Its cells across the flame's axis, their place along it 0; and the rectangle they span.</summary>
            public HashSet<Vector3I> Foot;
            public Vector3I Low, High;
            public HashSet<int> Nozzles;
            public BankShape Shape;
            /// <summary>The axis a row runs along; null for one alone, which may go on either way.</summary>
            public int? Along;
        }

        readonly int m_axis;
        readonly int[] m_across;
        readonly Direction m_flame;
        readonly List<Group> m_groups = new List<Group>();
        readonly IReadOnlyList<Targets.BankPlace> m_places;

        public IEnumerable<IReadOnlyList<Block>> Groups => m_groups.Select(g => g.Blocks);

        /// <param name="engines">The thrusters whose flames go that way.</param>
        /// <param name="places">Where the banks of the type asked about stand, for those with a size: anywhere in one, and nowhere else.</param>
        public ThrustBanks(IReadOnlyList<Block> engines, Direction flame, ThrustRequest.Bank asked, IReadOnlyList<Targets.BankPlace> places = null)
        {
            m_places = places ?? new Targets.BankPlace[0];
            m_flame = flame;
            m_axis = Enumerable.Range(0, 3).First(i => Base6Directions.GetIntVector(flame)[i] != 0);
            m_across = new[] { 0, 1, 2 }.Where(i => i != m_axis).ToArray();
            bool Near(Block a, Block b) => (Vector3I.Max(a.Min, b.Min) - Vector3I.Min(a.Max, b.Max)).IsInsideInclusiveEnd(new Vector3I(int.MinValue), new Vector3I(Gap + 1));
            foreach (var blocks in CraftSpace.Groups(engines.ToList(), Near))
            {
                var g = new Group { Blocks = blocks, Foot = blocks.SelectMany(b => Foot(b.Min, b.Max)).Set(), Nozzles = new HashSet<int>(blocks.Select(b => Nozzle(b.Min, b.Max))) };
                g.Low = g.Foot.Aggregate(Vector3I.Min);
                g.High = g.Foot.Aggregate(Vector3I.Max);
                ShapeOf(g, asked.Shape ?? BankShape.Keep);
                m_groups.Add(g);
            }
        }

        int Nozzle(Vector3I min, Vector3I max) => Base6Directions.GetIntVector(m_flame)[m_axis] > 0 ? max[m_axis] : min[m_axis];

        IEnumerable<Vector3I> Foot(Vector3I min, Vector3I max)
        {
            min[m_axis] = max[m_axis] = 0;
            for (var it = new Vector3I_RangeIterator(ref min, ref max); it.IsValid(); it.MoveNext())
                yield return it.Current;
        }

        void ShapeOf(Group g, BankShape asked)
        {
            g.Shape = asked;
            if (asked != BankShape.Keep && asked != BankShape.Linear)
                return;
            // the axis its thrusters all span alike: they stand in a row along the other
            int kept = Array.FindIndex(m_across, i => g.Blocks.All(b => b.Min[i] == g.Blocks[0].Min[i] && b.Max[i] == g.Blocks[0].Max[i]));
            if (kept >= 0)
            {
                g.Shape = BankShape.Linear;
                g.Along = g.Blocks.Count == 1 ? (int?)null : m_across[1 - kept];
            }
            else
            {
                var size = g.High - g.Low + 1;
                int a = size[m_across[0]], b = size[m_across[1]];
                g.Shape = asked == BankShape.Linear || g.Foot.Count < Filled * a * b ? BankShape.Cluster : a == b ? BankShape.Square : BankShape.Rect;       // (a bank that's no row grows any way)
            }
        }

        /// <summary>How well a thruster goes in the ring round a bank's biggest: beside that, its nozzle in line, the side with the fewest first.</summary>
        (int off, double away)? Round(Group g, List<Vector3I> foot, int nozzle)
        {
            int Size(Block b) => Foot(b.Min, b.Max).Count();
            int most = g.Blocks.Max(Size);
            (int, double)? best = null;
            foreach (var hub in g.Blocks.Where(b => Size(b) == most && Nozzle(b.Min, b.Max) == nozzle && most > foot.Count))
            {
                var middle = (new Vector3(hub.Min) + hub.Max) / 2;
                int Off(Vector3I c) => m_across.Max(i => Math.Max(hub.Min[i] - c[i], c[i] - hub.Max[i]));
                int Side(IEnumerable<Vector3I> cells)
                {
                    var at = cells.Aggregate(Vector3.Zero, (s, c) => s + c) / cells.Count() - middle;
                    int i = Math.Abs(at.GetDim(m_across[0])) >= Math.Abs(at.GetDim(m_across[1])) ? 0 : 1;
                    return 2 * i + (at.GetDim(m_across[i]) > 0 ? 1 : 0);
                }
                if (foot.Min(Off) != 1)
                    continue;
                int side = Side(foot), there = g.Blocks.Count(b => b != hub && Foot(b.Min, b.Max).Any(c => Off(c) == 1) && Side(Foot(b.Min, b.Max).ToList()) == side);
                var fit = (foot.Max(Off) - 1 + there, (double)foot.Min(c => m_across.Sum(i => Math.Abs(c[i] - middle.GetDim(i)))));
                if (best == null || fit.CompareTo(best.Value) < 0)
                    best = fit;
            }
            return best;
        }

        /// <summary>How well a thruster in a box would go on a bank, beside its own with its nozzle in line: how far from its shape, then from its middle; null off every bank.</summary>
        public (int off, double away)? Fits(Vector3I min, Vector3I max, int? most)
        {
            (int off, double away)? best = null;
            var foot = Foot(min, max).ToList();
            int nozzle = Nozzle(min, max);
            double From(Vector3 middle) => foot.Min(c => m_across.Sum(i => Math.Abs(c[i] - middle.GetDim(i))));
            if (m_places.Count > 0)
                return m_places.Where(p => p.Nozzle == nozzle && p.Holds(min, max, m_axis)).Select(p => ((int, double)?)(0, From(new Vector3(p.Low + p.High) / 2))).OrderBy(p => p.Value.Item2).FirstOrDefault();
            foreach (var g in m_groups)
            {
                if (g.Shape == BankShape.Ring)
                {
                    if (g.Blocks.Count < (most ?? int.MaxValue) && !foot.Any(g.Foot.Contains) && Round(g, foot, nozzle) is (int, double) round && (best == null || round.CompareTo(best.Value) < 0))
                        best = round;
                    continue;
                }
                if (!g.Nozzles.Contains(nozzle) || g.Blocks.Count >= most || foot.Any(g.Foot.Contains) || !foot.Any(c => c.Neighbours().Any(g.Foot.Contains)))
                    continue;
                int off = 0;
                if (g.Shape == BankShape.Linear)
                {
                    // a row keeps its width
                    if (g.Along is int along && m_across.First(i => i != along) is int width && (min[width] < g.Low[width] || max[width] > g.High[width]))
                        continue;
                }
                else if (g.Shape != BankShape.Cluster && m_across.Any(i => min[i] < g.Low[i] || max[i] > g.High[i]))
                {
                    var size = Vector3I.Max(g.High, max) - Vector3I.Min(g.Low, min) + 1;
                    off = 1 + (g.Shape == BankShape.Square ? Math.Abs(size[m_across[0]] - size[m_across[1]]) : 0);
                }
                var middle = g.Foot.Aggregate(Vector3.Zero, (s, c) => s + c) / g.Foot.Count;
                double away = From(middle);
                if (best == null || (off, away).CompareTo(best.Value) < 0)
                    best = (off, away);
            }
            return best;
        }
    }
}
