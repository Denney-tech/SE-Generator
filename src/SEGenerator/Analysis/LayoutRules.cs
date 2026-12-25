using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using VRageMath;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// Which kinds of room go on which decks: the decks a design puts each on itself, and what's allowed besides. A report, not a law: what stands elsewhere is
    /// told of, with what would allow it.
    /// </summary>
    public sealed class LayoutRules
    {
        /// <summary>A room or area on a deck its kind has no place on.</summary>
        public sealed class Stray
        {
            public Zone Zone;
            public int Deck;
            public IReadOnlyList<int> Allowed;

            /// <summary>What would let it stand there.</summary>
            internal string Allows => "--layout \"" + Zone.Kind + "=" + Deck + "\" or --layout \"" + Zone.Kind + "=any\"";

            public override string ToString() => Told + "; " + Allows + " allows it";
            internal string Told => Zone.Id + " (" + Zone.Kind + (Zone.Area?.IsPainted == true ? ", painted" : "") + ") is on deck " + Deck + ", and the layout keeps " + Zone.Kind + " on deck" + (Allowed.Count == 1 ? " " : "s ") + string.Join(", ", Allowed);
        }

        /// <summary>{a kind of room: the decks it goes on, or null for any}.</summary>
        internal IReadOnlyDictionary<string, IReadOnlyCollection<int>> Decks => m_decks.ToDictionary(d => d.Key, d => m_any.Contains(d.Key) ? null : (IReadOnlyCollection<int>)d.Value);

        readonly Dictionary<string, SortedSet<int>> m_decks;
        readonly HashSet<string> m_any;
        readonly Frame m_frame;
        /// <summary>{deck: its lowest level}, and {deck: the level most of its floor is on}, in cells along up.</summary>
        public readonly IReadOnlyList<KeyValuePair<int, int>> Levels, Floors;

        /// <param name="design">The design whose layout it is.</param>
        /// <param name="allowed">KIND=DECK or KIND=any, which only ever widen it.</param>
        /// <param name="since">What was put into its hull since: a deck is where that moved it.</param>
        public LayoutRules(Design design, IEnumerable<string> allowed, IEnumerable<Blueprints.Inserted> since)
        {
            m_frame = design.Frame;
            m_decks = design.Plan.DecksOf.ToDictionary(d => d.Key, d => new SortedSet<int>(d.Value));
            Vector3I up = Base6Directions.GetIntVector(m_frame.Up);
            var put = since.Where(i => i.Within == null && up[i.Axis] != 0).ToList();
            var decks = design.Plan.Decks;
            int Now(int level) => Frame.Along(put.Aggregate(up * level, (c, i) => i.Moved(c)), m_frame.Up);
            Levels = decks.Levels.Select(l => new KeyValuePair<int, int>(l.Key, Now(l.Value))).OrderBy(l => l.Value).ToList();
            // (a room is told of by the deck it's stood on in, so the design's own count for that one too)
            foreach (var z in Ruled(design))
                m_decks[z.Kind].Add(DecksUnder(design, z, decks.Of)[0]);
            var most = design.Walk.Reached.GroupBy(c => Frame.Along(c, m_frame.Up)).GroupBy(l => decks.Of(l.Key)).ToDictionary(d => d.Key, d => d.OrderByDescending(l => l.Count()).ThenBy(l => l.Key).First().Key);
            Floors = decks.Levels.Select(l => new KeyValuePair<int, int>(l.Key, Now(most.TryGetValue(l.Key, out int at) ? at : l.Value))).ToList();
            var said = allowed.Select(Read).ToList();
            m_any = new HashSet<string>(said.Where(a => a.deck == null).Select(a => a.kind));
            foreach (var (kind, deck) in said.Where(a => a.deck != null && m_decks.ContainsKey(a.kind)))
                m_decks[kind].Add(deck.Value);
        }

        /// <summary>KIND=DECK or KIND=any (null).</summary>
        internal static (string kind, int? deck) Read(string said)
        {
            int at = said.LastIndexOf('=');
            string value = said.Substring(at + 1).Trim();
            if (at < 1 || value != "any" && !int.TryParse(value, NumberStyles.None, CultureInfo.InvariantCulture, out _))
                throw new UserError("--layout takes sort, KIND=DECK or KIND=any, not \"" + said + "\"");
            return (said.Substring(0, at).Trim(), value == "any" ? (int?)null : int.Parse(value, CultureInfo.InvariantCulture));
        }

        /// <summary>The deck of the design a level is on.</summary>
        int DeckAt(int level) => Levels.Where(l => l.Value <= level).Select(l => l.Key).DefaultIfEmpty(Levels[0].Key).Last();

        /// <summary>The rooms and areas of a design there's a rule for.</summary>
        IEnumerable<Zone> Ruled(Design d) => d.Plan.Zones.Where(z => z.Members == null && z.Type != "circulation" && z.Type != "bank" && z.Deck != null && z.Cells.Count > 0 && m_decks.ContainsKey(z.Kind));

        const double Standing = 0.25;           // of a room's walked cells: with so many on a deck, it stands on that one too

        /// <summary>The decks a room stands on, that with most of its walk first; where nobody walks, the one its lowest cell is on.</summary>
        /// <param name="of">The deck a level is on.</param>
        List<int> DecksUnder(Design d, Zone z, Func<int, int> of)
        {
            var walked = z.Cells.Where(d.Walk.Reached.Contains).ToList();
            return walked.Count == 0 ? new List<int> { of(z.Cells.Min(c => Frame.Along(c, m_frame.Up))) }
                : walked.GroupBy(c => of(Frame.Along(c, m_frame.Up))).OrderByDescending(g => g.Count()).ThenBy(g => g.Key).Where((g, i) => i == 0 || g.Count() >= Standing * walked.Count).Select(g => g.Key).ToList();
        }

        /// <summary>The rooms and areas of a design, or of one made from it, that stand on a deck the layout doesn't put them on.</summary>
        public List<Stray> Check(Design now)
        {
            var strays = new List<Stray>();
            if (Levels.Count == 0)
                return strays;
            foreach (var z in Ruled(now).Where(z => !m_any.Contains(z.Kind)))
            {
                var decks = DecksUnder(now, z, DeckAt);
                if (!decks.Any(m_decks[z.Kind].Contains))
                    strays.Add(new Stray { Zone = z, Deck = decks[0], Allowed = m_decks[z.Kind].Where(d => Levels.Any(l => l.Key == d)).ToList() });
            }
            return strays.OrderBy(s => s.Deck).ThenBy(s => s.Zone.Id, StringComparer.Ordinal).ToList();
        }
    }
}
