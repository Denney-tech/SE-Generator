using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Definitions;
using Sandbox.Game.Entities;
using Sandbox.Game.Entities.Cube;
using Sandbox.Game.EntityComponents;
using Sandbox.Game.Weapons.Guns;
using Sandbox.Game.GameSystems;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// Whether a design browns out: what its producers give, fuelled and in full sun, and its batteries, against what its blocks draw
    /// (megawatts, as each live block asks for it). Thrusters draw by their strength where they are, so each budget is for the place
    /// that asks the most. Jump drives' charging counts on its own.
    /// </summary>
    public sealed class Power
    {
        public enum State { Covered, Batteries, BrownOut }

        /// <summary>A draw against the output.</summary>
        public sealed class Budget
        {
            public string Name, What;
            public double Draw;
            /// <summary>What the producers leave uncovered, and what's still short with the batteries at full output.</summary>
            public double Deficit, Short;
            public State State;
            /// <summary>How long full batteries make up the rest, and how long they'd carry it all (seconds); null when they needn't or can't.</summary>
            public double? Lasts, Alone;
            /// <summary>What's left over to charge them with.</summary>
            public double Recharge;
        }

        public readonly Tally<string> Sources = new Tally<string>();
        public double Sustained => Sources.Total;
        /// <summary>The batteries: what they hold (MWh), give and take, and the share of what they take that they keep.</summary>
        public readonly double Stored, BatteryOut, BatteryIn;
        public readonly double? Kept;
        /// <summary>What each system draws at rest and at its most. Only the way that draws the most counts among the thrusters.</summary>
        public readonly Tally<string> Idle = new Tally<string>(), Most = new Tally<string>();
        /// <summary>The thrusters' draw each way.</summary>
        public readonly Dictionary<Stats.Place, Tally<string>> Thrust = Stats.Places.ToDictionary(p => p, p => new Tally<string>());
        public readonly List<Budget> Budgets = new List<Budget>();
        /// <summary>Each block's draw at rest and at its most, by type.</summary>
        internal readonly SortedDictionary<string, (double idle, double most)> Each = new SortedDictionary<string, (double, double)>();

        internal Power(List<Stats.Part> parts, List<Stats.Thruster> thrusters)
        {
            var electricity = MyResourceDistributorComponent.ElectricityId;
            var kept = new List<double>();
            double charging = 0;
            int drives = 0;
            foreach (var p in parts.Where(p => p.Fat != null && !(p.Fat is MyThrust)))
            {
                var source = p.Fat.Components.Get<MyResourceSourceComponent>();
                bool gives = source != null && source.ResourceTypes.Contains(electricity);
                if (p.Fat is MyBatteryBlock battery)
                {
                    Stored += battery.BlockDefinition.MaxStoredPower;
                    BatteryOut += source.DefinedOutputByType(electricity);
                    BatteryIn += battery.ResourceSink.MaxRequiredInputByType(electricity);
                    kept.Add(battery.BlockDefinition.RechargeMultiplier);
                    continue;
                }
                if (p.Fat is MyGyro gyro)                        // (its grid draws for it, turning or not)
                {
                    Each[p.Block.Key] = (gyro.RequiredPowerInput, gyro.RequiredPowerInput);
                    Idle.Add("gyros", gyro.RequiredPowerInput);
                    Most.Add("gyros", gyro.RequiredPowerInput);
                    continue;
                }
                if (gives)
                    Sources.Add(KindOf(p.Block.Type), source.DefinedOutputByType(electricity));
                if (!p.Fat.Components.TryGet<MyResourceSinkComponent>(out var sink) || !sink.AcceptedResources.Contains(electricity))
                    continue;
                double most = sink.MaxRequiredInputByType(electricity);
                if (p.Fat is MyJumpDrive)
                {
                    charging += most;
                    drives++;
                    continue;
                }
                sink.Update();
                if (p.Fat is MyBeacon)                           // (it states its most in kilowatts for megawatts; it draws steadily, by its range)
                    most = sink.RequiredInputByType(electricity);
                // (a capacitor charged up asks for nothing)
                double idle = p.Fat.Components.Has<MyEntityCapacitorComponent>() ? 0 : Math.Min(sink.RequiredInputByType(electricity), most);
                Each[p.Block.Key] = (idle, most);
                string system = SystemOf(p);
                Idle.Add(system, idle);
                Most.Add(system, most);
            }
            double systems = Most.Total;
            Kept = kept.Count > 0 ? kept.Average() : (double?)null;
            var resting = new Tally<string>();
            foreach (var t in thrusters.Where(t => t.Gas == null))
            {
                Idle.Add("thrusters", t.Idle);
                resting.Add(t.Way, t.Idle);
                foreach (var place in Stats.Places)
                    Thrust[place].Add(t.Way, t.Draw[place]);
            }

            // (those that burn no longer idle)
            double Burning((double draw, string[] ways, Stats.Place place) worst) => worst.draw - worst.ways.Sum(w => resting[w]);
            (double draw, string[] ways, Stats.Place place) Worst(IEnumerable<string[]> choices, Func<(double draw, string[] ways, Stats.Place place), double> by) =>
                (from place in Stats.Places from ways in choices select (draw: ways.Sum(w => Thrust[place][w]), ways, place)).OrderByDescending(by).First();
            string In(Stats.Place place) => place == Stats.Place.Space ? "in space" : "in air";
            var each = Stats.Ways.Select(w => new[] { w }).ToList();
            var one = Worst(each, Burning);
            var three = Worst(Stats.Diagonals, Burning);
            var peak = Worst(each, w => w.draw);
            double rest = Idle.Total;
            if (peak.draw > 0)
                Most.Add("thrusters (" + peak.ways[0] + " at full burn)", peak.draw);
            string burn = three.draw > 0 ? string.Join(" + ", three.ways) + " at full burn " + In(three.place) : "no thrusters";
            Add("idle", "every block idle", rest);
            Add("one direction", one.draw > 0 ? one.ways[0] + " at full burn " + In(one.place) : "no thrusters", rest + (one.draw > 0 ? Burning(one) : 0));
            Add("three directions", burn, rest + (three.draw > 0 ? Burning(three) : 0));
            Add("everything", "every system at its most, and " + burn, systems + resting.Total + (three.draw > 0 ? Burning(three) : 0));
            if (drives > 0)
                Add("jump charging", drives + (drives == 1 ? " jump drive" : " jump drives") + " charging", rest + charging);
        }

        void Add(string name, string what, double draw)
        {
            double deficit = Math.Max(0, draw - Sustained);
            Budgets.Add(new Budget
            {
                Name = name, What = what, Draw = draw, Deficit = deficit, Short = Math.Max(0, deficit - BatteryOut),
                State = deficit <= 0 ? State.Covered : deficit <= BatteryOut ? State.Batteries : State.BrownOut,
                Lasts = deficit > 0 && deficit <= BatteryOut ? Stored / deficit * 3600 : (double?)null,
                Alone = draw > 0 && draw <= BatteryOut ? Stored / draw * 3600 : (double?)null,
                Recharge = Math.Max(0, Math.Min(Sustained - draw, BatteryIn)),
            });
        }

        static string KindOf(string type)
        {
            switch (type)
            {
                case "Reactor": return "reactors";
                case "HydrogenEngine": return "hydrogen engines";
                case "SolarPanel": return "solar";
                case "WindTurbine": return "wind";
                default: return "other";
            }
        }

        static string SystemOf(Stats.Part p)
        {
            if (Arms.Kinds.ContainsKey(p.Block.Family))
                return "weapons";
            switch (p.Block.Family)
            {
                case "production": return "production";
                case "air": case "gas": case "medical": case "farms": return "life support";
                default: return "other";
            }
        }
    }

    /// <summary>The jump drives together (MyGridJumpDriveSystem): each stores its input times its efficiency till it holds a jump's power.</summary>
    public sealed class Jumps
    {
        public readonly int Drives;
        /// <summary>What they draw charging, and what's left for it after the idle draw (MW).</summary>
        public readonly double Input, Spare;
        /// <summary>Seconds to charge one of them, and all at once: the game shares power evenly, so they fill together. Null without power.</summary>
        public readonly double? One, All;
        /// <summary>The shortest jump, and the longest under each load (metres). The mass they're rated for (kilograms).</summary>
        public readonly double Shortest, Rated;
        public readonly List<(Stats.Load load, double metres)> Longest;

        internal Jumps(List<Stats.Part> parts, Stats stats)
        {
            var drives = parts.Select(p => p.Fat).OfType<MyJumpDrive>().Select(d => d.BlockDefinition).ToList();
            Drives = drives.Count;
            Input = drives.Sum(d => (double)d.RequiredPowerInput);
            Spare = Math.Max(0, stats.Power.Sustained + stats.Power.BatteryOut - stats.Power.Idle.Total);
            double share = Math.Min(1, Spare / Input);
            if (Spare > 0)
            {
                One = drives[0].PowerNeededForJump / (Math.Min(drives[0].RequiredPowerInput, Spare) * drives[0].PowerEfficiency) * 3600;
                All = drives.Max(d => d.PowerNeededForJump / (d.RequiredPowerInput * share * d.PowerEfficiency)) * 3600;
            }
            Shortest = drives.Min(d => d.MinJumpDistance);
            Rated = drives.Sum(d => (double)d.MaxJumpMass);
            Longest = stats.Loads.Select(l => (l, Math.Min(drives.Sum(d => d.MaxJumpDistance), drives.Sum(d => d.MaxJumpDistance * (d.MaxJumpMass / l.Mass))))).ToList();
        }
    }
}
