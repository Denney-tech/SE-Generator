using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Common.ObjectBuilders;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// The conveyors, over every grid: two blocks join where a port of one faces a port of the other; a joint passes items when its base and
    /// its top both have ports. A sorter passes items one way, in at its back and out at its front: cut at the sorters, a network falls
    /// into sections, each with what's on it, so a design's way of keeping ore from ingots, or fuel from cargo, can be read.
    /// </summary>
    public sealed class Conveyors
    {
        static readonly (string name, Func<Block, bool> test)[] Kinds =
        {
            ("cargo", b => b.Type == "CargoContainer"),
            ("refinery", b => b.Type == "Refinery"),
            ("assembler", b => b.Type == "Assembler" || b.Type == "SurvivalKit"),
            ("tools", b => b.Type == "Drill" || b.Type == "ShipWelder" || b.Type == "ShipGrinder"),
            ("gas", b => b.Type == "OxygenTank" || b.Type == "OxygenGenerator" || b.Type == "OxygenFarm" || b.Type == "AirVent"),
            ("hydrogen engine", b => b.Type == "HydrogenEngine"),
            ("reactor", b => b.Type == "Reactor"),
            ("thrust", b => b.Type == "Thrust"),
            ("weapons", b => b.Family == "turrets" || b.Family == "fixed guns" || b.Family == "launchers" || b.Family == "interior turrets"),
            ("connector", b => b.Type == "ShipConnector"),
            ("crew", b => b.Type == "Cockpit" || b.Type == "CryoChamber" || b.Type == "MedicalRoom"),
            ("food", b => b.Family == "farms" || b.Family == "food processors" || b.Family == "irrigation" || b.Family == "kitchen"),
        };

        public sealed class Set
        {
            public readonly IReadOnlyList<Block> Blocks;
            public readonly Tally<string> Contents = new Tally<string>();

            public Set(IReadOnlyList<Block> blocks)
            {
                Blocks = blocks;
                foreach (var b in blocks)
                    foreach (var k in Kinds.Where(k => k.test(b)))
                        Contents.Add(k.name);
            }
        }

        public sealed class Sorter
        {
            public Block Block;
            /// <summary>The sections it takes from and gives to, or null.</summary>
            public int? From, To;
            public MyObjectBuilder_ConveyorSorter Settings => Block.Data as MyObjectBuilder_ConveyorSorter;
        }

        /// <summary>The networks, and the sections the sorters cut them into, the biggest first.</summary>
        public readonly IReadOnlyList<Set> Networks, Sections;
        public readonly IReadOnlyList<Sorter> Sorters;
        /// <summary>Joined pairs, and those joined by a small port.</summary>
        public readonly IReadOnlyList<(Block a, Block b)> Links;
        public readonly int SmallLinks;

        public Conveyors(Model model)
        {
            var blocks = model.Blocks.Where(b => b.Def != null && b.Def.Ports.Count > 0).ToList();
            var links = new List<(Block a, Block b)>();
            var sides = blocks.Where(b => b.Type == "ConveyorSorter").ToDictionary(b => b, b => new Sorter { Block = b });
            var beyond = new List<(Sorter sorter, bool front, Block other)>();
            foreach (var g in model.Grids)
            {
                var ports = new Dictionary<(Vector3I, Direction), (Block block, bool small)>();
                foreach (var b in g.Blocks)
                    foreach (var p in b.Ports)
                        ports[(p.Cell, p.Direction)] = (b, p.Small);
                foreach (var p in ports)
                {
                    var (cell, way) = p.Key;
                    if (!ports.TryGetValue((cell.Next(way), Base6Directions.GetFlippedDirection(way)), out var other) || other.block == p.Value.block)
                        continue;
                    if (sides.TryGetValue(p.Value.block, out var sorter) && !sides.ContainsKey(other.block))
                        beyond.Add((sorter, way == p.Value.block.ToGrid(Direction.Forward), other.block));
                    if ((int)way % 2 != 0)                                  // (each pair once)
                        continue;
                    links.Add((p.Value.block, other.block));
                    if (p.Value.small || other.small)
                        SmallLinks++;
                }
                if (g.Joint?.Def?.Ports.Count > 0 && Block.TopOf(g.Joint.Data) is long id && model.ById.TryGetValue(id, out var top) && top.Def?.Ports.Count > 0)
                    links.Add((g.Joint, top));
            }
            Links = links;
            Networks = Joined(blocks, links).Select(s => new Set(s)).ToList();
            Sections = Joined(blocks.Where(b => !sides.ContainsKey(b)).ToList(), links.Where(l => !sides.ContainsKey(l.a) && !sides.ContainsKey(l.b))).Select(s => new Set(s)).ToList();
            var section = Sections.SelectMany((s, i) => s.Blocks.Select(b => (b, i))).ToDictionary(x => x.b, x => x.i);
            foreach (var (sorter, front, other) in beyond)
                if (front)
                    sorter.To = section[other];
                else
                    sorter.From = section[other];
            Sorters = sides.Values.ToList();
        }

        /// <summary>The sets of blocks the links join, the biggest first.</summary>
        static List<List<Block>> Joined(List<Block> blocks, IEnumerable<(Block a, Block b)> links)
        {
            var next = blocks.ToDictionary(b => b, b => new List<Block>());
            foreach (var (a, b) in links)
            {
                next[a].Add(b);
                next[b].Add(a);
            }
            var sets = new List<List<Block>>();
            var seen = new HashSet<Block>();
            foreach (var first in blocks.Where(seen.Add))
            {
                var set = new List<Block> { first };
                for (int i = 0; i < set.Count; i++)
                    set.AddRange(next[set[i]].Where(seen.Add));
                sets.Add(set);
            }
            return sets.OrderByDescending(s => s.Count).ToList();
        }
    }

    /// <summary>
    /// The sealed rooms that let people in without the air going out: a door to space or to a leaky room, and another to a sealed one
    /// whose air is its own.
    /// </summary>
    public sealed class Airlock
    {
        const int SideSpace = 8;                // cells: a room this small that shares its air is a nook of it

        public int Room;
        public IReadOnlyList<Block> Outer, Inner;
        /// <summary>What works its doors ("sensor", "timer" ...); none: by hand.</summary>
        public IReadOnlyList<string> By;
        public int Vents;

        public static List<Airlock> Find(Air air, Automation automation)
        {
            var doors = new SortedDictionary<int, List<Block>>();
            foreach (var d in air.Doors)
                foreach (int r in d.Value.Where(r => r >= 0))
                {
                    if (!doors.TryGetValue(r, out var of))
                        doors[r] = of = new List<Block>();
                    of.Add(d.Key);
                }
            bool Outside(int r) => r < 0 || !air.Rooms[r].Sealed;
            var locks = new List<Airlock>();
            foreach (var room in doors.Where(d => air.Rooms[d.Key].Sealed))
            {
                int r = room.Key, compartment = air.Rooms[r].Compartment;
                // a room with doors of its own into the ship vents with it when they share their air
                bool Interior(int i) => air.Rooms[i].Cells.Count > SideSpace && doors.TryGetValue(i, out var its)
                    && its.Any(d => air.Doors[d].Any(s => !Outside(s) && s != i && air.Rooms[s].Compartment != compartment));
                if (Enumerable.Range(0, air.Rooms.Count).Any(i => i != r && air.Rooms[i].Compartment == compartment && Interior(i)))
                    continue;
                var outer = room.Value.Where(d => air.Doors[d].Any(s => s != r && Outside(s))).ToList();
                var inner = room.Value.Where(d => air.Doors[d].Any(s => s != r && !Outside(s))).ToList();
                if (!outer.Any(o => inner.Any(i => i != o)))                // (one door that opens on both is no airlock)
                    continue;
                locks.Add(new Airlock
                {
                    Room = r, Outer = outer, Inner = inner, By = outer.Concat(inner).SelectMany(automation.KindsOn).Distinct().OrderBy(k => k, StringComparer.Ordinal).ToList(),
                    Vents = air.Rooms[r].Cells.Count(c => air.Grid.Cells.TryGetValue(c, out var b) && b.Type == "AirVent"),
                });
            }
            return locks;
        }
    }
}
