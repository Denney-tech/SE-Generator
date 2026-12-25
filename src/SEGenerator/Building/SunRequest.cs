using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace SEGenerator.Building
{
    /// <summary>Where on the hull solar panels and farms go, by kind: as rows of the design's own go on, unless it says otherwise.</summary>
    public sealed class SunRequest
    {
        /// <summary>What's asked of one kind.</summary>
        internal sealed class Ask
        {
            /// <summary>The places it goes to first, the best first; those it never goes to; the only surfaces it goes on, or null.</summary>
            public IReadOnlyList<string> On = new string[0], Off = new string[0], Only;
            /// <summary>A long block's length points out from the hull's side (true) or along the hull (false).</summary>
            public bool? Out;
            /// <summary>It may take the place of the hull's edge pieces: slopes and corners of armour with no room behind them.</summary>
            public bool TakesEdges;
        }

        internal static readonly IReadOnlyList<Kind> Kinds = new[]
        {
            new Kind { Name = "solar panels", Where = Kind.Place.Sun, Fallback = "SolarPanel/LargeBlockSolarPanel", Family = "solar", Has = "", Of = b => b.Type == "SolarPanel" ? 1 : 0 },
            new Kind { Name = "oxygen farms", Where = Kind.Place.Sun, Joins = Kind.Net.Main, Fallback = "OxygenFarm/LargeBlockOxygenFarm", Family = "farms", Has = "OxygenFarm", Of = b => b.Type == "OxygenFarm" ? 1 : 0 },
            new Kind { Name = "algae farms", Where = Kind.Place.Sun, Joins = Kind.Net.Main, Fallback = "FunctionalBlock/LargeBlockAlgaeFarm", Family = "farms", Has = "AlgaeFarm",
                Of = b => b.Def?.Panel != null && b.Key.Contains("AlgaeFarm") ? 1 : 0 },
        };

        internal static readonly IReadOnlyList<string> Surfaces = new[] { "top", "bottom", "sides", "ends" };
        static readonly IReadOnlyList<string> s_places = new[] { "neck", "flanges" }.Concat(Surfaces).ToList(), s_names = new[] { "solar", "oxygen", "algae", "all" };

        readonly Dictionary<string, Ask> m_asked = new Dictionary<string, Ask>();
        /// <summary>{zone: its share of what's added, 1 as it is}.</summary>
        readonly Dictionary<string, double> m_zones = new Dictionary<string, double>();
        /// <summary>The zones named.</summary>
        internal IEnumerable<string> Zones => m_zones.Keys.Where(z => z != "all");
        /// <summary>How many cells rows may hang out past the hull's sides; and how they end there: square, cut on the diagonal (angled), or a panel shorter with every column out (stepped).</summary>
        internal int Wings { get; private set; }
        internal string WingEnds { get; private set; } = "square";

        /// <summary>When a target's turn comes: 0 for what isn't in the sun.</summary>
        internal static int TurnOf(string target) => Enumerable.Range(0, Kinds.Count).Where(i => Kinds[i].Name == target).Select(i => i + 1).FirstOrDefault();

        /// <param name="said">KIND[:on=PLACE+not-PLACE][:only=SURFACE+SURFACE][:point=out|along][:edges=take|keep], KIND solar, oxygen, algae or all.</param>
        public void Set(string said)
        {
            UserError Wrong() => new UserError("--sun takes KIND[:on=PLACE+not-PLACE][:only=SURFACE+SURFACE][:point=out|along][:edges=take|keep], KIND " + string.Join(", ", s_names)
                + ", PLACE " + string.Join(", ", s_places) + ", SURFACE " + string.Join(", ", Surfaces) + ", not \"" + said + "\"");
            var parts = said.ToLowerInvariant().Split(':');
            if (parts.Length < 2 || !s_names.Contains(parts[0]))
                throw Wrong();
            var ask = new Ask();
            foreach (var part in parts.Skip(1).Select(p => p.Split('=')))
            {
                var names = part.Length == 2 ? part[1].Split('+') : new string[0];
                bool IsNot(string n) => n.StartsWith("not-", StringComparison.Ordinal);
                if (part[0] == "on" && names.Length > 0 && names.All(n => s_places.Contains(IsNot(n) ? n.Substring(4) : n)))
                    (ask.On, ask.Off) = (names.Where(n => !IsNot(n)).Distinct().ToList(), names.Where(IsNot).Select(n => n.Substring(4)).ToList());
                else if (part[0] == "only" && names.Length > 0 && names.All(Surfaces.Contains))
                    ask.Only = names;
                else if (part[0] == "point" && names.Length == 1 && (names[0] == "out" || names[0] == "along"))
                    ask.Out = names[0] == "out";
                else if (part[0] == "edges" && names.Length == 1 && (names[0] == "take" || names[0] == "keep"))
                    ask.TakesEdges = names[0] == "take";
                else
                    throw Wrong();
            }
            m_asked[parts[0]] = ask;
        }

        /// <param name="said">CELLS[:square|angled|stepped].</param>
        public void SetWings(string said)
        {
            var parts = said.ToLowerInvariant().Split(':');
            if (parts.Length > 2 || !int.TryParse(parts[0], NumberStyles.None, CultureInfo.InvariantCulture, out int cells) || parts.Length == 2 && !new[] { "square", "angled", "stepped" }.Contains(parts[1]))
                throw new UserError("--sun-wings takes CELLS[:square|angled|stepped], not \"" + said + "\"");
            (Wings, WingEnds) = (cells, parts.Length == 2 ? parts[1] : "square");
        }

        /// <param name="said">ZONE=WEIGHT, ZONE all for every one not named.</param>
        public void SetZone(string said)
        {
            var parts = said.ToLowerInvariant().Split('=');
            if (parts.Length != 2 || parts[0] == "" || !double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double w) || !(w >= 0) || double.IsInfinity(w))
                throw new UserError("--sun-zone takes NAME=WEIGHT (a zone's name, as top-left, or all; 0 adds none there, 2 twice its share), not \"" + said + "\"");
            m_zones[parts[0]] = w;
        }

        internal Ask For(Kind kind) => m_asked.TryGetValue(kind.Name.Split(' ')[0], out var ask) || m_asked.TryGetValue("all", out ask) ? ask : new Ask();
        internal double Weight(string zone) => m_zones.TryGetValue(zone, out double w) || m_zones.TryGetValue("all", out w) ? w : 1;
    }
}
