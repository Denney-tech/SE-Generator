using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Text.RegularExpressions;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Building
{
    /// <summary>How a block stands to people: from the most asked to the least.</summary>
    public enum Reach
    {
        Any,
        /// <summary>One of its sides is on the walk; none is (it may be seen).</summary>
        Pathable, Hidden,
        /// <summary>A bit of a side is seen, from a room's open air or from outside; a whole side is.</summary>
        Visible, Face,
    }

    /// <summary>
    /// How the blocks a setting covers should stand: WANT[~LEAST][:COUNT][/REST][!], as "pathable:1/hidden" (one on the walk, the others
    /// tucked away), "visible!" (refused elsewhere) or "face~visible" (a whole side seen if it can be, a bit of one at least).
    /// </summary>
    public sealed class Rule
    {
        static readonly Regex s_form = new Regex(@"^(?<want>[a-z]+)(~(?<least>[a-z]+))?(:(?<count>[0-9]{1,6}))?(/(?<rest>[a-z]+))?(?<must>!)?$");

        public readonly Reach Want, Rest;
        /// <summary>What it must be all the same, where the want is only preferred.</summary>
        public readonly Reach Least;
        /// <summary>How many must be as wanted, the rest being as Rest; null for all.</summary>
        public readonly int? Count;
        public readonly bool Must;
        readonly string m_text, m_at;

        public Rule(string text, string at, IReadOnlyList<Reach> wants)
        {
            var m = s_form.Match(text);
            Reach Read(string part, IReadOnlyList<Reach> of)
            {
                var g = m.Groups[part];
                return !g.Success ? Reach.Any : Enum.TryParse(g.Value, true, out Reach r) && of.Contains(r) ? r : throw Wrong();
            }
            UserError Wrong() => new UserError("a rule is " + string.Join(" | ", wants).ToLowerInvariant() + ", then [~LEAST][:COUNT][/REST][!], not \"" + text + "\"");
            if (!m.Success)
                throw Wrong();
            Want = Read("want", wants);
            Least = Read("least", wants);
            Rest = Read("rest", (Reach[])Enum.GetValues(typeof(Reach)));
            Count = m.Groups["count"].Success ? int.Parse(m.Groups["count"].Value) : (int?)null;
            if (Rest != Reach.Any && Count == null)
                throw Wrong();                          // (there's no rest of all)
            Must = m.Groups["must"].Success;
            m_text = text;
            m_at = at;
        }

        public override string ToString() => m_text + ", set at " + m_at;
    }

    /// <summary>
    /// The rules for where what's added stands: whether the walk reaches it (access), and else whether it's seen (visibility). The
    /// defaults are the generator's knobs (generator/data/knobs.json, placement): a DLC's block, whose worth is its look, must be seen.
    /// </summary>
    public sealed class PlacementRules
    {
        static readonly IReadOnlyDictionary<string, Reach[]> s_wants = new Dictionary<string, Reach[]>
        {
            ["access"] = new[] { Reach.Any, Reach.Pathable, Reach.Hidden },
            ["visibility"] = new[] { Reach.Any, Reach.Visible, Reach.Face },
        };

        // armour, structure, conveyors, and what's walked on or seen through: no rule is about them
        static readonly HashSet<string> s_unruled = new HashSet<string>(RoomSpace.SeenThrough)
        {
            "light armour", "heavy armour", "armour panels", "conveyors", "floors and structural", "walls and pillars", "trusses, pipes and beams", "windows", Library.Uncatalogued,
        };

        readonly Dictionary<string, Layered<Rule>> m_rules = s_wants.ToDictionary(w => w.Key, w => new Layered<Rule>(new Rule("any", Layered<Rule>.Global, w.Value)));

        public PlacementRules()
        {
            using (var json = JsonDocument.Parse(File.ReadAllBytes(Path.Combine(Paths.Data, "knobs.json"))))
                foreach (var knob in json.RootElement.GetProperty("placement").GetProperty("knobs").EnumerateArray().Where(k => m_rules.ContainsKey(k.GetProperty("id").GetString())))
                    foreach (var layer in knob.GetProperty("default").EnumerateObject())
                        if (layer.Value.ValueKind == JsonValueKind.String)
                            Set(knob.GetProperty("id").GetString(), layer.Name, layer.Value.GetString());
                        else
                            foreach (var rule in layer.Value.EnumerateObject())
                                Set(knob.GetProperty("id").GetString(), layer.Name + ":" + rule.Name, rule.Value.GetString());
        }

        /// <param name="knob">"access" or "visibility".</param>
        /// <param name="at">"global" or LAYER:NAME.</param>
        public void Set(string knob, string at, string rule) => m_rules[knob].Set(at, new Rule(rule, at, s_wants[knob]));

        internal static bool IsRuled(BlockDef block) => !s_unruled.Contains(block.Use.Family);

        /// <summary>A block's rules, those that ask for something: access, then visibility.</summary>
        internal IReadOnlyList<Rule> Of(BlockDef block, GridKind grid) => !IsRuled(block) ? new Rule[0]
            : new[] { "access", "visibility" }.Select(k => m_rules[k].Of(block, grid)).Where(r => r.Want != Reach.Any || r.Least != Reach.Any).ToArray();
    }

    /// <summary>How places stand to where people walk and see, as the design is now, and what the rules make of them.</summary>
    sealed class Exposure
    {
        /// <summary>What a place no rule allows is worth.</summary>
        public const double Barred = double.PositiveInfinity;

        readonly Site m_site;
        readonly RoomSpace m_rooms;
        readonly PlacementRules m_rules;
        readonly GridKind m_grid;
        readonly HashSet<Vector3I> m_hull;
        readonly Func<Vector3I, bool> m_stands;
        readonly Dictionary<BlockDef, IReadOnlyList<Rule>> m_of = new Dictionary<BlockDef, IReadOnlyList<Rule>>();
        readonly Dictionary<Rule, int> m_met = new Dictionary<Rule, int>();
        int m_asOf = -1;

        /// <param name="stands">Whether people still walk in a cell they did.</param>
        public Exposure(Site site, RoomSpace rooms, Design design, PlacementRules rules, Func<Vector3I, bool> stands)
        {
            m_site = site;
            m_rooms = rooms;
            m_rules = rules;
            m_grid = new GridKind(design.Model, site.Grid, design.Signals.Class);
            m_hull = design.Air.Envelope.Volume;
            m_stands = stands;
        }

        public IReadOnlyList<Rule> RulesOf(BlockDef block) => m_of.TryGetValue(block, out var rules) ? rules : m_of[block] = m_rules.Of(block, m_grid);

        bool IsSeen(Vector3I c)
        {
            bool stands = m_site.Cells.TryGetValue(c, out var b);
            if (stands && b.Family != "windows" && !RoomSpace.SeenThrough.Contains(b.Family) || m_site.Others.Contains(c))
                return false;
            return m_hull.Contains(c) ? m_rooms.Open.Contains(c) && !m_rooms.Closed.Contains(c) : true;
        }

        bool IsWalked(Vector3I c) => m_rooms.Walk.Contains(c) && m_stands(c);

        /// <summary>Whether a box of cells is as asked.</summary>
        bool Is(Reach asked, Vector3I min, Vector3I max)
        {
            switch (asked)
            {
                case Reach.Any: return true;
                case Reach.Pathable: return Beside(min, max).Any(side => side.Any(IsWalked));
                case Reach.Hidden: return !Is(Reach.Pathable, min, max);
                case Reach.Visible: return Beside(min, max).Any(side => side.Any(IsSeen));
                default: return Beside(min, max).Any(side => side.All(IsSeen));
            }
        }

        /// <summary>Whether a box of cells has a side on the walk, and a bit of one that's seen.</summary>
        public (bool walked, bool seen) Of(Vector3I min, Vector3I max) => (Is(Reach.Pathable, min, max), Is(Reach.Visible, min, max));

        /// <summary>Whether a whole side of a box is seen.</summary>
        public bool HasSeenSide(Vector3I min, Vector3I max) => Is(Reach.Face, min, max);

        /// <summary>The cells against each side of a box.</summary>
        static IEnumerable<IEnumerable<Vector3I>> Beside(Vector3I min, Vector3I max) => Cells.Around.Select(d =>
        {
            Vector3I to = Base6Directions.GetIntVector(d), low = Vector3I.Max(min, min + (max - min) * to) + to, high = Vector3I.Min(max, max + (max - min) * to) + to;
            return Within(low, high);
        });

        static IEnumerable<Vector3I> Within(Vector3I low, Vector3I high)
        {
            for (var it = new Vector3I_RangeIterator(ref low, ref high); it.IsValid(); it.MoveNext())
                yield return it.Current;
        }

        /// <summary>How many blocks a rule covers stand as it wants.</summary>
        int Met(Rule rule)
        {
            if (m_asOf != m_site.Version)
                m_met.Clear();
            m_asOf = m_site.Version;
            return m_met.TryGetValue(rule, out int n) ? n : m_met[rule] = m_site.Blocks.Count(b => b.Def != null && RulesOf(b.Def).Contains(rule) && Is(rule.Want, b.Min, b.Max));
        }

        /// <summary>What a rule asks of the next block.</summary>
        (Reach want, bool must) Now(Rule rule) => rule.Count is int most && Met(rule) >= most ? (rule.Rest, false) : (rule.Want, rule.Must);

        /// <summary>How far the next block of a kind would be from its rules in a box: 0 as they want, Barred where they refuse it.</summary>
        /// <param name="strict">What's only wanted is refused too.</param>
        public double Misses(BlockDef block, Vector3I min, Vector3I max, bool strict)
        {
            double misses = 0;
            var rules = RulesOf(block);
            for (int i = 0; i < rules.Count; i++)
            {
                var (want, must) = Now(rules[i]);
                if (!Is(rules[i].Least, min, max))
                    return Barred;
                if (Is(want, min, max))
                    continue;
                if (must || strict)
                    return Barred;
                misses += rules.Count - i;              // (access before visibility)
            }
            return misses;
        }

        /// <summary>Whether a rule refuses a block in a box however many others stand as it wants: those that ask for a number are asked once all are in place.</summary>
        public bool IsBarred(BlockDef block, Vector3I min, Vector3I max) => RulesOf(block).Any(r => !Is(r.Least, min, max) || r.Must && r.Count == null && !Is(r.Want, min, max));

        /// <summary>Whether a block on the site stands where a rule refuses it.</summary>
        public bool IsBarred(Block b) => Broken(b).Any();
        /// <summary>The rules that refuse a block on the site where it stands.</summary>
        public IEnumerable<Rule> Broken(Block b) => RulesOf(b.Def).Where(r => !Is(r.Least, b.Min, b.Max) || r.Must && !Is(r.Want, b.Min, b.Max) && !(r.Count is int most && Met(r) >= most));

        /// <summary>Whether a rule may refuse a block where nobody sees it.</summary>
        public bool MustBeSeen(BlockDef block) => RulesOf(block).Any(r => r.Least > Reach.Hidden || r.Least == Reach.Pathable || Now(r) is var now && now.must && now.want != Reach.Any && now.want != Reach.Hidden);

        /// <summary>The rules some blocks were placed against, and how many.</summary>
        public IEnumerable<(Rule rule, int blocks)> Missed(IReadOnlyList<Block> added) => added.SelectMany(b => RulesOf(b.Def)).Distinct().Select(r => (r, Missed(r, added.Where(b => RulesOf(b.Def).Contains(r)).ToList()))).Where(r => r.Item2 > 0);

        int Missed(Rule rule, IReadOnlyList<Block> added)
        {
            var not = added.Where(b => !Is(rule.Want, b.Min, b.Max)).ToList();
            if (!(rule.Count is int most))
                return not.Count;
            // those too few to be as wanted, or as the rest should be; and those as wanted past the count, where the rest should be otherwise
            int more = Met(rule) - most;
            return Math.Max(Math.Min(not.Count, -more), not.Count(b => !Is(rule.Rest, b.Min, b.Max))) + (more > 0 ? Math.Min(more, added.Except(not).Count(b => !Is(rule.Rest, b.Min, b.Max))) : 0);
        }
    }
}
