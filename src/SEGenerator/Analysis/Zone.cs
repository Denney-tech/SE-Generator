using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// How a kind of room gathers what works it, wherever that stands (generator/data/zone_schemes.json, whose _about says what each field
    /// means): an airlock is its room, the timers and buttons that work its doors, and its own oxygen.
    /// </summary>
    public sealed class Scheme
    {
        public string Kind, Plural;
        /// <summary>The kinds of room that start one.</summary>
        public HashSet<string> Rooms;
        /// <summary>The block types that make it work.</summary>
        public HashSet<string> Works;
        public bool Controls;
        /// <summary>A conveyor network apart from the main one that is part of it: what it feeds, and what it must hold.</summary>
        public List<(string name, HashSet<string> from, HashSet<string> needs)> Supply;
        /// <summary>What it's better with, by block family, unless such a room adjoins.</summary>
        public List<(string name, HashSet<string> families, HashSet<string> instead)> Optional;

        public static readonly IReadOnlyList<Scheme> All = Read();

        static List<Scheme> Read()
        {
            HashSet<string> Names(JsonElement e, string field) => new HashSet<string>(e.TryGetProperty(field, out var v) ? v.EnumerateArray().Select(x => x.GetString()) : new string[0]);
            IEnumerable<JsonElement> List(JsonElement e, string field) => e.TryGetProperty(field, out var v) ? v.EnumerateArray() : Enumerable.Empty<JsonElement>();
            using (var json = JsonDocument.Parse(File.ReadAllBytes(Path.Combine(Paths.Data, "zone_schemes.json"))))
                return json.RootElement.GetProperty("schemes").EnumerateArray().Select(s => new Scheme
                {
                    Kind = s.GetProperty("kind").GetString(), Plural = s.TryGetProperty("plural", out var p) ? p.GetString() : null, Rooms = Names(s.GetProperty("seed"), "rooms"),
                    Works = Names(s, "works"), Controls = s.TryGetProperty("controls", out var c) && c.GetBoolean(),
                    Supply = List(s, "supply").Select(x => (x.GetProperty("name").GetString(), Names(x, "from"), Names(x, "needs"))).ToList(),
                    Optional = List(s, "optional").Select(x => (x.GetProperty("name").GetString(), Names(x, "families"), Names(x, "instead"))).ToList(),
                }).ToList();
        }
    }

    /// <summary>What stands in a room, for its composition.</summary>
    public sealed class RoomParts
    {
        // set in a room's wall and the room's; a thruster or a conveyor there is the hull's or the network's
        static readonly HashSet<string> Fittings = new HashSet<string> { "inset storage", "interior lights and inset decor", "button panels", "control and access panels", "screens",
            "sensors", "neon", "furniture", "lab screens and billboards", "sound" };

        /// <summary>What's in it, its doors, and what's fitted in its walls; the other working blocks in its walls; and how many blocks of each family of structure make it.</summary>
        public readonly HashSet<Block> Blocks, Walls;
        public readonly Tally<string> Structure = new Tally<string>();

        internal RoomParts(RoomUse room, Air air)
        {
            Blocks = new HashSet<Block>(room.Votes.InIt.Where(b => !Placement.IsStructure(b)).Concat(air.Doors.Where(d => d.Value.Contains(room.Index)).Select(d => d.Key))
                .Concat(room.Votes.OnWalls.Where(b => Fittings.Contains(b.Family))));
            Walls = new HashSet<Block>(room.Votes.OnWalls.Where(b => !Placement.IsStructure(b) && !Blocks.Contains(b)));
            foreach (var b in room.Votes.InIt.Concat(room.Votes.OnWalls).Where(Placement.IsStructure))
                Structure.Add(b.Family);
        }
    }

    /// <summary>The design's air: its vents, gas generators, oxygen tanks and farms, and which rooms have a vent.</summary>
    public sealed class LifeSupport
    {
        // rooms no vent holds air in
        static readonly HashSet<string> Outside = new HashSet<string> { "exterior deck", "docking bay", "landing pad", "open hangar" };

        internal static bool IsInside(RoomUse r) => !Outside.Contains(r.Label);

        public readonly List<Block> Blocks;
        /// <summary>{room: its vents}, those with any.</summary>
        public readonly Dictionary<int, int> ByRoom;
        /// <summary>
        /// Where its vents are, the airlocks apart: none; every room; main, the largest room only; min, every room of MinCells or more
        /// and none smaller; some, none of those.
        /// </summary>
        public readonly string Policy;
        public readonly int? MinCells;
        /// <summary>The rooms a vent could hold air in, those with one, and the airlocks: all, and those with one.</summary>
        public readonly int Rooms, Airlocks, AirlocksVented;
        public readonly List<int> Vented;

        internal LifeSupport(Grid g, RoomUses uses)
        {
            Blocks = g.Blocks.Where(b => b.Type == "AirVent" || b.Type == "OxygenGenerator" || b.Type == "OxygenFarm" || b.Type == "OxygenTank" && !b.Subtype.Contains("Hydrogen")).ToList();
            ByRoom = uses.Rooms.Select(r => (r.Index, vents: uses.VentsOf(r.Room.Cells).Count)).Where(r => r.vents > 0).ToDictionary(r => r.Index, r => r.vents);
            var locks = uses.Rooms.Where(r => r.Kind == "airlock").ToList();
            var inner = uses.Rooms.Where(r => r.Kind != "airlock" && IsInside(r)).ToList();
            int Size(RoomUse r) => r.Room.Cells.Count;
            var vented = inner.Where(r => ByRoom.ContainsKey(r.Index)).ToList();
            Vented = vented.Select(r => r.Index).ToList();
            Rooms = inner.Count;
            Airlocks = locks.Count;
            AirlocksVented = locks.Count(r => ByRoom.ContainsKey(r.Index));
            if (vented.Count == 0 || vented.Count == inner.Count)
                Policy = vented.Count == 0 ? "none" : "every";
            else if (vented.Count == 1 && Size(vented[0]) == inner.Max(r => Size(r)))
                Policy = "main";
            else
            {
                int least = vented.Min(r => Size(r));
                Policy = inner.Where(r => Size(r) >= least).All(vented.Contains) ? "min" : "some";
                MinCells = least;
            }
        }

        public string Text => (Policy == "none" ? "none outside the airlocks" : Policy == "every" ? "every room" : Policy == "main" ? "the main room only" : Policy == "min" ? "every room of " + MinCells + " cells or more"
            : Vented.Count + " of " + Rooms + " rooms") + (Airlocks > 0 ? "; " + AirlocksVented + " of " + Plan.Count(Airlocks, "airlock") : "");
    }

    /// <summary>
    /// A part of the design that serves one purpose, wherever it stands: a use (what an area is for), a system (blocks that work together:
    /// an airlock with its controls, the automation, life support) or a kind of circulation; or a group over all of a kind. Zones overlap:
    /// an airlock's timer in the engineering bay is in both, and in the automation.
    /// </summary>
    public sealed class Zone
    {
        public string Id, Kind;
        /// <summary>use, system, circulation or bank.</summary>
        public string Type;
        /// <summary>The group it's in, or null; a group's own zones, or null.</summary>
        public string Parent;
        public List<Zone> Members;
        public readonly SortedSet<int> Rooms = new SortedSet<int>();
        public readonly HashSet<Block> Blocks = new HashSet<Block>();
        /// <summary>Its cells in the main grid, where it's an area; the size of one that's made of others is Size alone.</summary>
        public HashSet<Vector3I> Cells = new HashSet<Vector3I>(Vector3I.Comparer);
        public int Size;
        public int? Deck;
        public string Why;
        /// <summary>The area it's read from (Uses), or null.</summary>
        public Area Area;
        public Circulation.Way Way;
        /// <summary>The other zones it shares a block with, and how many of its cells are ways through it.</summary>
        public List<Zone> Overlaps = new List<Zone>();
        public int WayCells;
    }
}
