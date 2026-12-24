using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using SEGenerator.Blueprints;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// The people a design is for, and how it houses them. Each of the crew takes a bed where there are beds and a cryo pod where there are
    /// pods; the berths beyond the crew's are passengers'.
    ///   crew         cockpit only, cryo (pods alone), standard, cabins (each a room with one bed)
    ///   passengers   none, cryo transport, basic transport (bunks or seats), luxury (cabins and a lounge)
    /// The rules for berths hold only for a design people live aboard.
    /// </summary>
    public sealed class Complement
    {
        const int CabinSeats = 4;               // passenger seats in one room that make it a passenger cabin; fewer are posts
        const int SharedMost = 4;               // beds in a shared room; a room with more is racks
        const int CrewShare = 2;                // berths a work station (and one more) that are the crew's

        static readonly HashSet<string> CrewRooms = new HashSet<string> { "galley", "lounge", "bridge", "office", "mess" }, CabinRooms = new HashSet<string> { "quarters", "suite", "office", "cabin", "bedroom" };
        static readonly HashSet<string> Services = new HashSet<string> { "bathrooms", "kitchen", "food processors", "food dispensers", "medical", "couches", "entertainment" };
        static readonly HashSet<string> Pilots = new HashSet<string> { "BasicMissionBlock", "FlightMovementBlock", "DefensiveCombatBlock", "OffensiveCombatBlock", "PathRecorderBlock" };

        /// <summary>live-aboard (room to walk, and berths), day crew (no berths), cockpit (a pilot), or uncrewed.</summary>
        public readonly string Crewing;
        /// <summary>It can be flown from afar, or flies itself.</summary>
        public readonly bool Remote, Automatic;
        public readonly int Crew, Passengers;
        public readonly string CrewTier, PassengerTier;
        /// <summary>Seats in passenger cabins; rooms with one bed, and those with a bathroom.</summary>
        public readonly int Seats, Cabins, EnSuite;
        /// <summary>{private, open (a lone bed in a common room), shared, racks: the beds in rooms like that}, and {a service's family: its blocks}.</summary>
        public readonly Dictionary<string, int> Beds = new Dictionary<string, int>(), Serves = new Dictionary<string, int>();

        /// <param name="interior">What the interior is: walk-in, cockpit, exterior or none.</param>
        public Complement(Design d, string interior)
        {
            var main = d.Model.Main;
            var blocks = main.Tree.SelectMany(g => g.Blocks).ToList();
            // the room a block serves: one it stands in, else one beside it (a bed set in the wall)
            int? RoomOf(Block b) => b.Grid != main ? null : b.Cells().Concat(b.Cells().SelectMany(c => c.Neighbours())).Where(d.Air.RoomOf.ContainsKey).Select(c => (int?)d.Air.RoomOf[c]).FirstOrDefault();
            string LabelOf(int room) => d.Uses.Rooms.Rooms[room].Label;
            Dictionary<int, int> ByRoom(IEnumerable<Block> some) => some.Select(RoomOf).Where(r => r != null).GroupBy(r => r.Value).ToDictionary(r => r.Key, r => r.Count());

            var beds = ByRoom(blocks.Where(b => b.Type == "CryoChamber" && b.Subtype.Contains("Bed")));
            var baths = ByRoom(blocks.Where(b => b.Family == "bathrooms"));
            foreach (var family in blocks.Where(b => Services.Contains(b.Family)).GroupBy(b => b.Family))
                Serves[family.Key] = family.Count();
            foreach (var kind in beds.GroupBy(r => r.Value == 1 ? CabinRooms.Contains(LabelOf(r.Key)) ? "private" : "open" : r.Value <= SharedMost ? "shared" : "racks"))
                Beds[kind.Key] = kind.Sum(r => r.Value);
            var cabins = beds.Where(r => r.Value == 1 && CabinRooms.Contains(LabelOf(r.Key))).ToList();
            Seats = ByRoom(blocks.Where(Analysis.Crew.IsPassengers)).Where(r => r.Value >= CabinSeats && !CrewRooms.Contains(LabelOf(r.Key))).Sum(r => r.Value);
            Cabins = cabins.Count;
            EnSuite = cabins.Count(r => baths.ContainsKey(r.Key));
            Remote = blocks.Any(b => b.Type == "RemoteControl");
            Automatic = blocks.Any(b => Pilots.Contains(b.Type));

            int bunks = d.Crew.Beds, pods = d.Crew.Pods, posts = Math.Max(d.Crew.Stations, d.Crew.Helms > 0 ? 1 : 0);
            // a bed and a pod each where there are both; the crew's, unless they far outnumber the posts (a colony ship's sleepers)
            int sleepers = bunks > 0 && pods > 0 ? Math.Max(bunks, pods) : bunks + pods;
            Crew = sleepers > 0 && (sleepers <= CrewShare * posts + 1 || posts == 0) ? sleepers : posts;
            CrewTier = sleepers == 0 ? d.Crew.Helms > 0 ? "cockpit only" : "none" : bunks == 0 ? "cryo" : Cabins >= Math.Max(1, Math.Min(Crew, bunks)) && Cabins >= Crew ? "cabins" : "standard";
            int spareBunks = Math.Max(0, bunks - Crew), sparePods = Math.Max(0, pods - Crew);
            Passengers = spareBunks + sparePods > 0 ? spareBunks + sparePods : Seats;
            bool lounge = Serves.ContainsKey("couches") || Serves.ContainsKey("entertainment");
            PassengerTier = Passengers == 0 ? "none" : spareBunks > 0 ? Cabins > (CrewTier == "cabins" ? Crew : 0) && lounge ? "luxury" : "basic transport" : sparePods > 0 ? "cryo transport" : "basic transport";

            Crewing = interior == "walk-in" ? sleepers > 0 ? "live-aboard" : "day crew" : d.Crew.Helms > 0 ? "cockpit" : "uncrewed";
            if (Crewing != "live-aboard")
                CrewTier = Crewing == "cockpit" ? "cockpit only" : Crewing == "day crew" ? "none (day crew)" : "none";
            foreach (var r in d.Corrections.Of("complement").Where(r => r.Value.ValueKind == JsonValueKind.Object))
            {
                int count = r.Value.TryGetProperty("count", out var n) && n.TryGetInt32(out int told) ? told : -1;
                string tier = r.Value.TryGetProperty("tier", out var t) ? t.GetString() : null;
                if (r.Subject == "crew")
                    (Crew, CrewTier) = (count < 0 ? Crew : count, tier ?? CrewTier);
                else if (r.Subject == "passengers")
                    (Passengers, PassengerTier) = (count < 0 ? Passengers : count, tier ?? PassengerTier);
            }
        }
    }
}
