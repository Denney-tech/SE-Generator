using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Definitions;
using VRage.Game;

namespace SEGenerator.Analysis
{
    /// <summary>What a design burns: the gases of its thrusters and engines, and its reactors' items; and how long they last.</summary>
    public sealed class Fuel
    {
        /// <summary>A rate of burning, and how long full tanks last at it.</summary>
        public sealed class Rate
        {
            public string Name, What;
            /// <summary>Litres a second; null when it can't be done.</summary>
            public double? Litres;
            /// <summary>Seconds on the tanks alone, and with the generators fed ice; null for no tanks, or no end.</summary>
            public double? Lasts, WithGenerators;
            /// <summary>The generators make all of it.</summary>
            public bool Sustained;
        }

        public sealed class Gas
        {
            public string Name;
            public int Tanks;
            /// <summary>Litres the tanks and the engines hold; litres a second the generators make, and the engines burn at full output.</summary>
            public double Stored, Buffer, Made, Engines;
            /// <summary>Litres a second at full thrust each way, where the thrusters burn the most.</summary>
            public Tally<string> Thrust;
            public readonly List<Rate> Rates = new List<Rate>();
        }

        /// <summary>A reactor's fuel: what they burn an hour at full output, and hold in their own inventories (kilograms).</summary>
        public sealed class Item
        {
            public int Reactors;
            public double Output, PerHour, Held;
            public double? Lasts => PerHour > 0 ? Held / PerHour * 3600 : (double?)null;
        }

        public readonly List<Gas> Gases = new List<Gas>();
        public readonly SortedDictionary<string, Item> Items = new SortedDictionary<string, Item>(StringComparer.Ordinal);

        internal Fuel(List<Stats.Part> parts, List<Stats.Thruster> thrusters, Stats stats)
        {
            var defs = parts.Select(p => p.Block.Def.Game).ToList();
            var engines = defs.OfType<MyGasFueledPowerProducerDefinition>().Where(d => d.FuelProductionToCapacityMultiplier > 0).ToList();
            foreach (var name in thrusters.Select(t => t.Gas).Concat(engines.Select(e => e.Fuel.FuelId.SubtypeName)).Where(n => !string.IsNullOrEmpty(n)).Distinct().OrderBy(n => n, StringComparer.Ordinal))
            {
                var tanks = defs.OfType<MyGasTankDefinition>().Where(d => d.StoredGasId.SubtypeName == name).ToList();
                var its = engines.Where(d => d.Fuel.FuelId.SubtypeName == name).ToList();
                var burn = Stats.Places.ToDictionary(p => p, p => new Tally<string>());
                foreach (var t in thrusters.Where(t => t.Gas == name))
                    foreach (var place in Stats.Places)
                        burn[place].Add(t.Way, t.Draw[place]);
                var most = burn.Values.OrderByDescending(b => b.Total).First();
                var gas = new Gas
                {
                    Name = name, Tanks = tanks.Count, Stored = tanks.Sum(d => (double)d.Capacity), Buffer = its.Sum(d => (double)d.FuelCapacity), Thrust = most,
                    Engines = its.Sum(d => (double)d.MaxPowerOutput / d.FuelProductionToCapacityMultiplier),      // (MyGasFueledPowerProducer)
                    Made = defs.OfType<MyOxygenGeneratorDefinition>().Where(d => d.ProducedGases != null).Sum(d => d.ProducedGases.Where(g => g.Id.SubtypeName == name).Sum(g => (double)g.IceToGasRatio) * d.IceConsumptionPerSecond),
                };
                Gases.Add(gas);
                if (most.Total > 0)
                {
                    string way = Stats.Ways.OrderByDescending(w => most[w]).First();
                    Add(gas, "one direction", way + " at full burn", most[way]);
                    var three = Stats.Diagonals.OrderByDescending(d => d.Sum(w => most[w])).First();
                    if (three.Sum(w => most[w]) > most[way])
                        Add(gas, "three directions", string.Join(" + ", three) + " at full burn", three.Sum(w => most[w]));
                    foreach (var place in new[] { Stats.Place.Air, Stats.Place.Space }.Where(p => burn[p]["up"] > 0))
                        foreach (var load in new[] { stats.Loads[0], stats.Loads[2] })
                        {
                            // (the game gives every thruster facing one way the same share of its thrust)
                            string where = place == Stats.Place.Air ? "with air" : "airless", name1 = "hover, " + where + ", " + load.Name;
                            double share = 1 / stats.Holds(place, load);
                            if (share <= 1)
                                Add(gas, name1, string.Format("hovering at 1 g {0}, {1}: the up thrusters at {2:0} %", where, load.Name, 100 * share), share * burn[place]["up"]);
                            else
                                gas.Rates.Add(new Rate { Name = name1, What = string.Format("can't hover at 1 g {0}, {1} ({2:0} % of the thrust needed)", where, load.Name, 100 / share) });
                        }
                }
                if (gas.Engines > 0)
                    Add(gas, "engines", "the engines at full output", gas.Engines);
            }
            foreach (var d in defs.OfType<MyReactorDefinition>().Where(d => d.FuelInfos != null))
                foreach (var f in d.FuelInfos)
                {
                    string key = Blueprints.BlockDef.KeyOf(f.FuelId);
                    if (!Items.TryGetValue(key, out var item))
                        Items[key] = item = new Item();
                    item.Reactors++;
                    item.Output += d.MaxPowerOutput;
                    item.PerHour += (double)f.ConsumptionPerSecond_Items * f.FuelDefinition.Mass * 3600;
                    if (f.FuelDefinition.Volume > 0)
                        item.Held += (double)d.InventoryMaxVolume / f.FuelDefinition.Volume * f.FuelDefinition.Mass;
                }
        }

        static void Add(Gas gas, string name, string what, double rate)
        {
            double net = rate - gas.Made;
            gas.Rates.Add(new Rate
            {
                Name = name, What = what, Litres = rate, Lasts = gas.Stored > 0 && rate > 0 ? gas.Stored / rate : (double?)null,
                WithGenerators = gas.Stored > 0 && net > 0 ? gas.Stored / net : (double?)null, Sustained = gas.Made > 0 && net <= 0,
            });
        }
    }
}
