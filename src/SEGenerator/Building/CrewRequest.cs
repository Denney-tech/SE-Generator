using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;

namespace SEGenerator.Building
{
    /// <summary>
    /// The people a build is to house, and how. That becomes targets (beds, cryo pods, bathrooms ...) where the design has fewer, and private cabins in the
    /// section a stretch adds. The ways are those the analysis tells a design's own people by (Complement), and hot bunks: beds slept in by turns.
    /// </summary>
    public sealed class CrewRequest
    {
        /// <summary>What each kind of people needs for each of them; and what one of serves all aboard.</summary>
        sealed class Tier
        {
            public (string target, double each)[] Each = new (string, double)[0];
            public string[] Shared = new string[0];
            public bool Ranks, Cabins;
            public double Seats;
        }

        static readonly Dictionary<string, Tier> s_crew = new Dictionary<string, Tier>
        {
            ["cockpit only"] = new Tier(),
            ["cryo"] = new Tier { Each = new[] { ("cryo pods", 1.0) } },
            ["standard"] = new Tier { Ranks = true, Each = new[] { ("bathrooms", 1 / 4.0), ("food processors", 1 / 8.0) }, Shared = new[] { "medical rooms" } },
            ["cabins"] = new Tier { Ranks = true, Each = new[] { ("bathrooms", 1 / 2.0), ("food processors", 1 / 8.0) }, Shared = new[] { "medical rooms" } },
            ["hot bunk"] = new Tier { Ranks = true, Each = new[] { ("bathrooms", 1 / 4.0), ("food processors", 1 / 8.0) }, Shared = new[] { "medical rooms" } },
        };
        static readonly Dictionary<string, Tier> s_passengers = new Dictionary<string, Tier>
        {
            ["none"] = new Tier(),
            ["cryo transport"] = new Tier { Each = new[] { ("cryo pods", 1.0), ("bathrooms", 1 / 10.0) } },
            ["basic transport"] = new Tier { Each = new[] { ("beds", 1.0), ("bathrooms", 1 / 6.0), ("food dispensers", 1 / 10.0) }, Seats = 1 },
            // (a bathroom to each cabin)
            ["luxury"] = new Tier { Cabins = true, Each = new[] { ("beds", 1.0), ("bathrooms", 1.0), ("couches", 1 / 6.0), ("entertainment", 1 / 6.0) }, Shared = new[] { "kitchens", "food dispensers", "medical rooms" } },
        };

        const int CaptainFrom = 2, OfficersFrom = 6, OfficersPer = 5;       // a crew of so many has a captain; ... officers, one for each so many
        const int RacksOver = 20;                                          // a bigger crew sleeps in racks
        const double HotSleepers = 1.5;                                    // to a bed
        const double RackPods = 0.25;                                      // cryo pods a head in racks; else one each
        /// <summary>What a cabin has besides its bed.</summary>
        static readonly Dictionary<string, string[]> s_cabins = new Dictionary<string, string[]> { ["captain cabin"] = new[] { "desks", "bathrooms" }, ["officer cabin"] = new[] { "desks", "bathrooms" }, ["cabin"] = new[] { "lockers" }, ["guest cabin"] = new[] { "bathrooms" } };

        (int count, string tier)? m_crew, m_passengers;
        public bool Any => m_crew != null || m_passengers != null;

        /// <param name="said">N[:TIER].</param>
        public void SetCrew(string said) => m_crew = Read("--crew", said, s_crew, "standard");
        public void SetPassengers(string said) => m_passengers = Read("--passengers", said, s_passengers, "basic transport");

        static (int, string) Read(string option, string said, Dictionary<string, Tier> tiers, string usual)
        {
            var parts = said.Split(new[] { ':' }, 2);
            string tier = parts.Length > 1 && parts[1].Trim() != "" ? parts[1].Trim() : usual;
            return int.TryParse(parts[0], NumberStyles.None, CultureInfo.InvariantCulture, out int n) && n <= 1000 && tiers.ContainsKey(tier) ? (n, tier)
                : throw new UserError(option + " takes N[:TIER], TIER one of " + string.Join(", ", tiers.Keys) + ", not \"" + said + "\"");
        }

        /// <summary>A crew's ranks, and what they sleep in.</summary>
        sealed class Ranks
        {
            public readonly int Captains, Officers, Others, Beds, Pods;
            public readonly string Sleep;

            public Ranks(int count, string tier)
            {
                Captains = count >= CaptainFrom ? 1 : 0;
                Officers = count >= OfficersFrom ? count / OfficersPer : 0;
                Others = count - Captains - Officers;
                // (one alone has a cabin too)
                Sleep = tier == "cabins" || count == 1 ? "private" : tier == "hot bunk" ? tier : count > RacksOver ? "racks" : "shared";
                Beds = Captains + Officers + (Sleep == "hot bunk" ? (int)Math.Ceiling(Others / HotSleepers) : Others);
                Pods = Captains + Officers + (Sleep == "racks" ? (int)Math.Ceiling(Others * RackPods) : Others);
            }

            public IEnumerable<string> Cabins => Enumerable.Repeat("captain cabin", Captains).Concat(Enumerable.Repeat("officer cabin", Officers)).Concat(Enumerable.Repeat("cabin", Sleep == "private" ? Others : 0));
        }

        /// <summary>The request with what the people of a design need put in; what else was asked for goes before it.</summary>
        /// <param name="rooms">A new section has rooms of their own.</param>
        internal Request For(Model source, Request request, List<string> notes, bool rooms = true)
        {
            if (!Any)
                return request;
            var design = new Design(source);
            var has = new Measures(new Build(source), design.Frame).Kinds;
            var wanted = new Dictionary<string, double>();
            var cabins = new List<string>();
            void Want(string target, double more) => wanted[target] = (wanted.TryGetValue(target, out double n) ? n : 0) + more;
            if (m_crew is (int crew, string how))
            {
                var tier = s_crew[how];
                if (tier.Ranks && crew > 0)
                {
                    var ranks = new Ranks(crew, how);
                    Want("beds", ranks.Beds);
                    Want("cryo pods", ranks.Pods);
                    foreach (string with in ranks.Cabins.SelectMany(z => s_cabins[z]))
                        Want(with, 1);
                    // (those the design has serve the captain first)
                    cabins.AddRange(ranks.Cabins.Skip(design.Judging.Complement.Cabins));
                    notes.Add(string.Format("a crew of {0}: captain {1}, officers {2}, others {3} ({4})", crew, ranks.Captains, ranks.Officers, ranks.Others, ranks.Sleep));
                    if (ranks.Sleep == "racks")
                        notes.Add("  their racks aren't stacked: each bed stands on a floor of its own");
                }
                foreach (var (target, each) in tier.Each)
                    Want(target, Math.Ceiling(each * crew));
            }
            else
                // (who's aboard already keeps what they have: passengers come on top)
                foreach (string target in s_passengers.Values.SelectMany(t => t.Each.Select(e => e.target).Concat(t.Shared)).Distinct())
                    Want(target, has[target]);
            if (m_passengers is (int guests, string class_))
            {
                var tier = s_passengers[class_];
                foreach (var (target, each) in tier.Each)
                    Want(target, Math.Ceiling(each * guests));
                if (tier.Cabins)
                    cabins.AddRange(Enumerable.Repeat("guest cabin", guests));
                if (tier.Seats * guests > 0)
                    notes.Add(string.Format("{0} passengers want {1} seats, which aren't furnished", guests, tier.Seats * guests));
            }
            foreach (string target in new[] { m_crew is (int c, string a) && c > 0 ? s_crew[a] : null, m_passengers is (int p, string b) && p > 0 ? s_passengers[b] : null }.Where(t => t != null).SelectMany(t => t.Shared))
                wanted[target] = Math.Max(1, wanted.TryGetValue(target, out double n) ? n : 0);
            var stretches = request.Stretches.ToList();
            int at = rooms ? stretches.FindIndex(s => s.By > 0 && s.Moulded) : -1;
            // (a new cabin has all of its own, whatever the design has elsewhere)
            if (at >= 0)
                foreach (var with in cabins.SelectMany(z => s_cabins[z].Append("beds")).GroupBy(t => t))
                    wanted[with.Key] = Math.Max(wanted.TryGetValue(with.Key, out double n) ? n : 0, has[with.Key] + with.Count());

            var more = wanted.Where(w => w.Value > has[w.Key] && !request.Targets.ContainsKey(w.Key)).ToDictionary(w => w.Key, w => "=" + w.Value.ToString(CultureInfo.InvariantCulture));
            if (more.Count > 0)
                notes.Add("they need " + string.Join(", ", more.Select(m => m.Key + " " + m.Value.Substring(1) + " (it has " + has[m.Key].ToString(CultureInfo.InvariantCulture) + ")")));
            // the pods of a crew stand in a room of their own
            if (m_crew != null && more.ContainsKey("cryo pods"))
                cabins.Add("cryo room");
            if (cabins.Count > 0 && rooms)
            {
                string what = string.Join(", ", cabins.GroupBy(c => c).Select(g => g.Count() + " x " + g.Key));
                if (at < 0)
                    notes.Add("no rooms of their own (" + what + "): a moulded stretch makes them (--stretch AT:CELLS:moulded:fit)");
                else
                {
                    stretches[at] = stretches[at].WithRooms(cabins);
                    notes.Add("rooms of their own in the new section, beside its corridor: " + what);
                }
            }
            return request.With(more, stretches);
        }
    }
}
