using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Analysis
{
    /// <summary>The uses a part of a design can have, and what each block says of the place it stands in.</summary>
    public static class Zones
    {
        static readonly Dictionary<string, string> ByFamily = new Dictionary<string, string[]>
        {
            ["bridge"] = new[] { "command furniture", "turret control", "comms control", "remote control" },
            ["quarters"] = new[] { "beds and cryo", "couches" },
            ["medbay"] = new[] { "medical", "survival kits" },
            ["galley"] = new[] { "kitchen", "food processors", "food dispensers" },
            ["bathroom"] = new[] { "bathrooms" },
            ["farm"] = new[] { "farms", "irrigation" },             // (planters are decor)
            ["lab"] = new[] { "laboratory decor", "lab screens and billboards" },
            ["engineering"] = new[] { "power generation", "power storage", "gas", "gravity", "jump drives", "attitude" },
            ["production"] = new[] { "production" },
            ["cargo hold"] = new[] { "cargo", "freight", "inset storage" },
            ["hangar"] = new[] { "hangar doors" },
            ["armory"] = new[] { "interior turrets" },
            ["office"] = new[] { "desks", "programmable blocks" },
        }.SelectMany(z => z.Value.Select(f => (f, z.Key))).ToDictionary(x => x.f, x => x.Key);

        /// <summary>Which of two uses with as many votes a place has: the one fewer things make.</summary>
        static readonly List<string> Order = new List<string> { "bridge", "medbay", "quarters", "galley", "bathroom", "washroom", "locker room", "farm", "lab", "office", "production",
            "engineering", "cargo hold", "armory", "hangar" };

        static readonly Dictionary<string, string> Rigs = new Dictionary<string, string> { ["Drill"] = "drilling rig", ["ShipWelder"] = "welding rig", ["ShipGrinder"] = "grinding rig" };

        /// <summary>A label that is one of a kind: its kind.</summary>
        static readonly Dictionary<string, string> Kinds = new Dictionary<string, string> { ["auxiliary controls"] = "bridge", ["open hangar"] = "hangar",
            ["manual airlock"] = "airlock", ["drilling rig"] = "tool rig", ["welding rig"] = "tool rig", ["grinding rig"] = "tool rig" };

        /// <summary>Zones only a room can be.</summary>
        static readonly HashSet<string> RoomOnly = new HashSet<string> { "hangar", "armory" };

        // what a name its builder gave a block can say of its room
        static readonly (string zone, string[] words)[] Words =
        {
            ("quarters", new[] { "quarters", "cabin", "bunk", "berth", "bedroom", "dormitory" }), ("bathroom", new[] { "bathroom", "toilet", "shower", "washroom", "lavatory" }),
            ("office", new[] { "office", "study" }), ("galley", new[] { "galley", "kitchen", "mess hall", "canteen" }),
            ("medbay", new[] { "medbay", "med bay", "infirmary", "sickbay", "sick bay" }), ("engineering", new[] { "engineering", "engine room", "reactor room" }),
            ("armory", new[] { "armory", "armoury" }), ("farm", new[] { "hydroponics", "greenhouse" }), ("lab", new[] { "laboratory" }),
        };

        static readonly (string sign, string[] words)[] Signs =
        {
            ("women's", new[] { "women", "womens", "female", "ladies", "girls" }), ("men's", new[] { "men", "mens", "male", "gents", "boys" }),
            ("mixed", new[] { "unisex", "mixed", "all gender", "all-gender" }),
        };

        /// <summary>Its place in Order; what isn't there comes last.</summary>
        public static int Rank(string zone) => Order.IndexOf(zone) is int i && i >= 0 ? i : Order.Count;

        public static string KindOf(string label) => label != null && Kinds.TryGetValue(label, out var kind) ? kind : label;

        /// <summary>
        /// The zone a block makes of the place it's in, or null. A toilet makes a bathroom whatever its family; showers ("washroom") and
        /// lockers ("lockers") say what they are only with the rest of their room (Votes).
        /// </summary>
        public static string Of(Block b) => b.IsHelm ? "bridge" : b.Subtype.Contains("Toilet") || b.Subtype.Contains("Bathroom") ? "bathroom"
            : b.Subtype.Contains("Shower") ? "washroom" : b.Subtype.Contains("Locker") ? "lockers" : ByFamily.TryGetValue(b.Family, out var z) ? z : null;

        /// <summary>... outside any room: a tool's rig too. A hangar door out there is a door, and an interior turret on the hull is point defence.</summary>
        public static string Outside(Block b)
        {
            string z = Rigs.TryGetValue(b.Type, out var rig) ? rig : Of(b);
            return z != null && RoomOnly.Contains(z) ? null : z;
        }

        public static bool IsBed(Block b) => b.Family == "beds and cryo" && (b.Subtype.Contains("Bed") || b.Subtype.Contains("Bunk"));

        /// <summary>The use a block's builder named it for, or null. A word the block's usual name has says nothing, nor its long form ("Laboratory" of a "Lab" generator: an older default).</summary>
        public static string Named(Block b)
        {
            string name = b.OwnName, usual = b.Def?.Game.DisplayNameText?.ToLowerInvariant() ?? "";
            if (name == null)
                return null;
            var its = Regex.Matches(usual, "[a-z]{3,}").Cast<Match>().Select(m => m.Value).ToList();
            return Words.FirstOrDefault(z => z.words.Any(w => Says(name, w) && !usual.Contains(w) && !its.Any(w.StartsWith))).zone;
        }

        /// <summary>Whom a name says a room is for: men's, women's, mixed; or null.</summary>
        public static string Sign(Block b) => b.OwnName is string name ? Signs.FirstOrDefault(s => s.words.Any(w => Says(name, w))).sign : null;

        static bool Says(string name, string word) => Regex.IsMatch(name, @"\b" + Regex.Escape(word) + @"\b", RegexOptions.IgnoreCase);
    }

    /// <summary>A block's say in what a room is.</summary>
    public readonly struct Vote
    {
        public readonly Block Block;
        public readonly string Zone;
        public readonly double Weight;
        /// <summary>It stands in the room, and is more than its storage; else in its walls, or it's only the block's name that says so.</summary>
        public readonly bool Inside;

        public Vote(Block block, string zone, double weight, bool inside)
        {
            Block = block;
            Zone = zone;
            Weight = weight;
            Inside = inside;
        }
    }

    /// <summary>
    /// A room's votes: InRoom from a block in it, OnWall from one in its walls, Hint more for a name that says what the room is.
    ///   Where people live, the machines in the walls don't vote: they serve the space on their other side.
    ///   Lockers alone are the room's storage. With showers or toilets, no bed and space to change in, it's a locker room.
    ///   A wall block that's used from another side, or only from its own space across an airtight wall, doesn't vote.
    /// </summary>
    public sealed class Votes
    {
        const double InRoom = 2, OnWall = 1, Hint = 1, Lockers = 0.5;
        const double LivingMost = 24 * 15.625, ChangingLeast = 6 * 15.625;       // m³ (a large cell has 15.625)

        static readonly HashSet<string> Living = new HashSet<string> { "quarters", "bathroom", "washroom", "galley", "office", "locker room" };

        // faces a block is used from that its model doesn't tell: the bar counter is served from its back, and the captain's desk has its chair on its left
        static readonly Dictionary<string, Base6Directions.Direction[]> UsedFrom = new Dictionary<string, Base6Directions.Direction[]>
        {
            ["CubeBlock/LargeBlockBarCounter"] = new[] { Base6Directions.Direction.Backward }, ["Cockpit/LargeBlockCaptainDesk"] = new[] { Base6Directions.Direction.Left },
        };

        public readonly IReadOnlyList<Block> InIt, OnWalls;
        public readonly List<Vote> All = new List<Vote>();
        /// <summary>{zone: its votes}; from the blocks in the room only.</summary>
        public readonly Tally<string> Sum = new Tally<string>(), Inside = new Tally<string>();

        public Votes(Air air, HashSet<Vector3I> cells)
        {
            var g = air.Grid;
            // (rooms of one compartment share their air: there's an opening between them somewhere)
            int compartment = air.Rooms[air.RoomOf[cells.First()]].Compartment;
            bool IsApart(Block b)
            {
                var rooms = b.Cells().Where(air.RoomOf.ContainsKey).Select(c => air.Rooms[air.RoomOf[c]].Compartment).ToList();
                return rooms.Count > 0 && !rooms.Contains(compartment);
            }
            Block At(Vector3I c) => g.Cells.TryGetValue(c, out var b) ? b : null;
            var sorted = cells.Sorted().ToList();
            var inside = new HashSet<Block>(sorted.Select(At).Where(b => b != null));
            InIt = inside.ToList();
            OnWalls = sorted.SelectMany(c => c.Neighbours()).Select(At).Where(b => b != null && !inside.Contains(b)).Distinct().ToList();
            double volume = cells.Count * Math.Pow(g.CellSize, 3);
            bool lives = volume <= LivingMost && InIt.Any(b => Zones.Of(b) is string z && Living.Contains(z));
            bool changing = volume >= ChangingLeast && !InIt.Any(Zones.IsBed) && InIt.Concat(OnWalls).Any(b => Zones.Of(b) == "lockers")
                && InIt.Any(b => Zones.Of(b) is string z && (z == "bathroom" || z == "washroom"));
            foreach (var (b, isIn) in InIt.Select(b => (b, true)).Concat(OnWalls.Where(b => IsUsedFrom(b, cells) && !(b.Def?.UsedInside == true && IsApart(b))).Select(b => (b, false))))
            {
                string z = Zones.Of(b);
                double votes = isIn ? InRoom : OnWall;
                if (z == "lockers" && !changing)
                    votes = Lockers;
                if (z == "lockers" || z == "washroom" && changing)
                    z = changing ? "locker room" : "cargo hold";
                if (z != null && !(lives && !isIn && (z == "engineering" || z == "production")))
                    All.Add(new Vote(b, z, votes, isIn && votes == InRoom));
                if (Zones.Named(b) is string named && named != z)
                    All.Add(new Vote(b, named, Hint, false));
            }
            foreach (var v in All.OrderBy(v => Zones.Rank(v.Zone)))
            {
                Sum.Add(v.Zone, v.Weight);
                if (v.Inside)
                    Inside.Add(v.Zone, v.Weight);
            }
        }

        /// <summary>The most votes any zone has.</summary>
        public double Most => Sum.Count > 0 ? Sum[Sum.Best] : 0;

        static bool IsUsedFrom(Block b, HashSet<Vector3I> room)
        {
            if (!UsedFrom.TryGetValue(b.Key, out var faces))
                faces = b.Def?.UseFaces.ToArray();
            return faces == null || faces.Length == 0 || faces.Any(f => b.Cells().Any(c => room.Contains(c.Next(b.ToGrid(f)))));
        }

        const double Strong = 6, Outweigh = 2;      // votes; another use has this many times the beds' to be more than theirs
        const double CrewModuleMost = 32 * 15.625;  // m³
        static readonly string[] Bedroom = { "quarters", "bathroom", "washroom", "office", "locker room", "cargo hold" };
        static readonly HashSet<string> CrewUses = new HashSet<string> { "bathroom", "washroom", "galley", "locker room", "cargo hold", "office" };

        /// <summary>
        /// The room's use by its votes, or null with none, and the runner-up. A hangar isn't theirs to call.
        ///   A small craft's one room where its crew flies, sleeps and washes is its crew module.
        ///   A bed makes quarters, with what its occupant uses, unless another use clearly outweighs it.
        ///   A toilet makes a bathroom, its showers with it; showers alone are a washroom.
        ///   A locker room's toilets are its own.
        /// </summary>
        public (string use, string next) Use(double volume)
        {
            var ranked = Sum.Where(z => z != "hangar");
            bool helm = All.Any(v => v.Inside && v.Zone == "bridge" && v.Block.Type == "Cockpit"), berth = InIt.Any(b => b.Family == "beds and cryo");
            if (helm && berth && volume <= CrewModuleMost && Inside.Ranked.Any(z => CrewUses.Contains(z.Key)))
                return ("crew module", ranked.Where(z => z != "bridge" && !Bedroom.Contains(z)).Ranked.FirstOrDefault().Key ?? "quarters");
            if (All.Any(v => v.Inside && Zones.IsBed(v.Block)))
            {
                string rest = ranked.Where(z => !Bedroom.Contains(z)).Ranked.FirstOrDefault().Key;
                return rest != null && ranked[rest] >= Strong && ranked[rest] >= Outweigh * Sum["quarters"] ? (rest, "quarters") : ("quarters", rest);
            }
            var merged = new Tally<string>();
            bool changing = Sum.Has("locker room"), toilet = Sum.Has("bathroom");
            foreach (var z in ranked.Ranked.OrderBy(z => changing && (z.Key == "locker room" || z.Key == "bathroom")))      // (last: a tie is the room's other use)
                merged.Add(changing && z.Key == "bathroom" ? "locker room" : !changing && toilet && z.Key == "washroom" ? "bathroom" : z.Key, z.Value);
            var two = merged.Ranked.Take(2).Select(z => z.Key).ToList();
            return (two.FirstOrDefault(), two.Skip(1).FirstOrDefault());
        }
    }
}
