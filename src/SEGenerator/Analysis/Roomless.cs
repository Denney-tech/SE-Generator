using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Common.ObjectBuilders;
using Sandbox.Definitions;
using SEGenerator.Blueprints;
using VRageMath;
using VRage.Game;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// What a design without rooms is, by how its blocks are set: a missile, a drone, a container, a satellite, a module, a prop ... Who
    /// flies it, what moves it, what it carries, how it parts from another grid, and what powers it, over all its grids.
    /// </summary>
    public sealed class Roomless
    {
        static readonly Dictionary<string, string> Pilots = new Dictionary<string, string> { ["FlightMovementBlock"] = "flight", ["BasicMissionBlock"] = "mission", ["OffensiveCombatBlock"] = "offensive",
            ["DefensiveCombatBlock"] = "defensive", ["PathRecorderBlock"] = "recorder" };
        static readonly HashSet<string> Movers = new HashSet<string> { "Thrust", "Gyro", "MotorSuspension", "Warhead", "RemoteControl", "FlightMovementBlock" }, Triggers = new HashSet<string> { "TimerBlock", "SensorBlock", "EventControllerBlock" },
            PowerTypes = new HashSet<string> { "Reactor", "BatteryBlock", "SolarPanel", "HydrogenEngine", "WindTurbine" }, SignalTypes = new HashSet<string> { "RadioAntenna", "LaserAntenna", "Beacon", "BroadcastController" },
            ToolTypes = new HashSet<string> { "Drill", "ShipWelder", "ShipGrinder" }, WeaponFamilies = new HashSet<string> { "turrets", "fixed guns", "launchers", "interior turrets" },
            Heads = new HashSet<string> { "MotorRotor", "MotorAdvancedRotor", "PistonTop" };
        static readonly HashSet<string> Structure = new HashSet<string> { "light armour", "heavy armour", "armour panels", "windows", "trusses, pipes and beams", "walls and pillars", "floors and structural", "railings and trim",
            "interior lights and inset decor", "neon", "catwalks", "stairs and ramps", "corridors and passages", "passages", "uncatalogued" };
        static readonly string[] Guides = { "missile", "torpedo", "guidance", "target" };      // (words of a script that flies a missile)
        const int SmallMost = 200;              // blocks of a missile

        /// <summary>Seats that fly it, those of them in a closed cockpit; remote controls, those that fly by themselves; programs; and what its automation does to its movers.</summary>
        public readonly int Seats, Cockpits, Remotes, Autopilots, Scripts, Acts;
        public readonly bool Guided;
        /// <summary>The AI blocks it has: flight, mission ...</summary>
        public readonly IReadOnlyList<string> Ai;
        public readonly int Pushes, Suspensions, Rolling;
        public readonly int Warheads, Armed, Weapons, Tools, Cargo, Signals, Parachutes, Merges, Connectors, OwnHeads, Working;
        public readonly IReadOnlyList<string> Power;
        public readonly bool Moves, IsRover;
        /// <summary>What it is, the surest first, and why.</summary>
        public readonly IReadOnlyList<(string kind, double sure, string why)> Kinds;

        public Roomless(Design d)
        {
            var blocks = d.Model.Blocks.ToList();
            int Count(string type) => blocks.Count(b => b.Type == type);
            Seats = blocks.Count(b => b.IsHelm);
            Cockpits = blocks.Count(b => b.IsHelm && ((MyCockpitDefinition)b.Def.Game).IsPressurized);
            var remotes = blocks.Select(b => b.Data).OfType<MyObjectBuilder_RemoteControl>().ToList();
            Remotes = remotes.Count;
            Autopilots = remotes.Count(r => r.AutoPilotEnabled || r.Waypoints?.Count > 0);
            Ai = blocks.Where(b => Pilots.ContainsKey(b.Type)).Select(b => Pilots[b.Type]).Distinct().ToList();
            var programs = blocks.Select(b => (b.Data as MyObjectBuilder_MyProgrammableBlock)?.Program).Where(p => !string.IsNullOrEmpty(p)).ToList();
            Scripts = programs.Count;
            Guided = programs.Any(p => Guides.Any(w => p.IndexOf(w, StringComparison.OrdinalIgnoreCase) >= 0));
            Acts = d.Automation.Targets.Where(t => Triggers.Contains(t.Key.Type)).Sum(t => t.Value.Count(b => Movers.Contains(b.Type)));
            var toMain = MatrixD.Transpose(d.Model.Main.Pose);
            Pushes = blocks.Where(b => b.Type == "Thrust").Select(b => Base6Directions.GetClosestDirection((Vector3)Vector3D.TransformNormal(
                Vector3D.TransformNormal(Base6Directions.GetVector(b.ToGrid(Direction.Forward)), b.Grid.Pose), toMain))).Distinct().Count();
            Suspensions = Count("MotorSuspension");
            Rolling = (int)d.Signals.Wheels["rotor"];
            var warheads = blocks.Select(b => b.Data).OfType<MyObjectBuilder_Warhead>().ToList();
            (Warheads, Armed) = (warheads.Count, warheads.Count(w => w.IsArmed));
            Weapons = blocks.Count(b => WeaponFamilies.Contains(b.Family));
            Tools = blocks.Count(b => ToolTypes.Contains(b.Type));
            Cargo = Count("CargoContainer");
            Signals = blocks.Count(b => SignalTypes.Contains(b.Type));
            Parachutes = Count("Parachute");
            (Merges, Connectors) = (Count("MergeBlock"), Count("ShipConnector"));
            OwnHeads = d.Model.Main.Blocks.Count(b => Heads.Contains(b.Type));          // (its base is elsewhere)
            Power = blocks.Where(b => PowerTypes.Contains(b.Type)).Select(b => b.Type).Distinct().ToList();
            Working = blocks.Count(b => !Structure.Contains(b.Family));
            // thrust one way alone brakes a drop pod's fall; a static grid goes nowhere, whatever it carries
            Moves = !d.Signals.Static && (Pushes >= 2 || Suspensions > 0 || Rolling >= 3);
            IsRover = Suspensions >= 3 && d.Signals.OnWheels && (d.Signals.Lift ?? 0) < 1 || Rolling >= 3 && Pushes < 2;
            Kinds = Judge(d.Signals.Static, blocks.Count).OrderByDescending(k => k.sure).ToList();
        }

        IEnumerable<(string kind, double sure, string why)> Judge(bool isStatic, int blocks)
        {
            bool powered = Power.Count > 0, manned = Seats > 0, flown = Ai.Contains("flight") || Ai.Contains("mission"), itself = Autopilots > 0 || Ai.Count > 0 || Scripts > 0 || Acts > 0, any = false;
            (string, double, string) Is(string kind, double sure, string why)
            {
                any = true;
                return (kind, sure, why);
            }
            double If(bool holds, double weight) => holds ? weight : 0;

            if (Cargo > 0 && Parachutes > 0 && !manned)
                yield return Is("container (drop pod)", flown ? 0.6 : 0.85, Plan.Count(Cargo, "cargo container") + " and parachutes");
            if (Warheads > 0 && Moves && !manned)
            {
                string why = Plan.Count(Warheads, "warhead") + " (" + Armed + " armed) on a " + (IsRover ? "rover" : "flier") + " with no pilot's seat";
                // a missile leaves a carrier by a merge block (a drone docks at a connector as well), its script guides it, and its warhead is all it carries
                bool launched = Merges > 0, bare = Weapons == 0 && Tools == 0 && Cargo == 0;
                yield return Is("missile", Math.Min(launched || bare ? 0.95 : 0.65, 0.45 + If(launched, 0.2) + If(Connectors > 0, 0.05) + If(Guided, 0.15) + If(blocks < SmallMost, 0.1) + If(bare, 0.1) + If(itself, 0.05)),
                    why + (launched ? "; it parts from a carrier" : "") + (Guided ? "; its script guides it" : ""));
                yield return Is("drone (kamikaze)", Math.Min(0.92, 0.55 + If(Remotes > 0 || flown, 0.15) + If(Armed > 0, 0.22) + If(Weapons > 0, 0.05) - If(launched, 0.3)), why);
            }
            if (Moves && (!manned || flown) && (Remotes > 0 || itself))
            {
                string kind = Weapons > 0 ? "drone (combat)" : Tools > 0 ? "drone (work)" : Cargo > 0 ? "drone (cargo)" : "drone";
                double sure = kind == "drone" && Warheads > 0 ? 0.6 : Math.Min(0.95, 0.6 + If(itself, 0.2) + If(powered, 0.1));      // (a warhead alone: the rules above say what it is)
                yield return Is(kind, sure - If(manned, 0.1), (manned ? "a seat could fly it, but it's" : "no pilot's seat:") + " flown by " + (Autopilots > 0 ? "autopilot" : Ai.Count > 0 ? "AI blocks (" + string.Join(", ", Ai) + ")" : Scripts > 0 ? "a script"
                    : Acts > 0 ? "automation" : "remote control only"));
                if (Cargo > 0)
                    yield return Is(Weapons > 0 ? "container (armed, self-flying)" : "container (self-flying)", 0.5, "cargo" + (Weapons > 0 ? " and weapons" : "") + ", and it flies itself");
                if (Remotes > 0 && !itself)
                    yield return Is("remote craft", 0.7, "a remote control, and nothing to fly it by itself");
            }
            if (manned)
                yield return Is("piloted " + (IsRover ? "rover" : Moves ? "flier" : "craft") + (Cockpits > 0 ? " (in a cockpit)" : " (in the open)"), (Moves ? 0.75 : 0.4) - If(flown, 0.2), Plan.Count(Seats, "seat") + " to fly it from");
            if (!Moves && Cargo > 0 && !manned)
                yield return Is("container" + (Parachutes > 0 || Signals > 0 ? " (drop pod)" : ""), 0.6 + If(Parachutes > 0, 0.2) + If(Signals > 0, 0.1), Plan.Count(Cargo, "cargo container") + (Parachutes > 0 ? ", parachutes" : ""));
            if ((!Moves || Pushes <= 1) && Signals > 0 && powered && !manned && Cargo == 0 && Weapons == 0 && Tools == 0)
                yield return Is("satellite or relay", 0.65 + If(Power.Contains("SolarPanel"), 0.1), "antennas or beacons, power, and little else");
            if (Suspensions > 0 && !manned && Remotes == 0 && !itself)
                yield return Is("trailer", 0.7, "wheels, and nothing to drive or steer it");
            if (isStatic && (Weapons > 0 || powered))
                yield return Is("station platform", 0.55 + If(Weapons > 0, 0.2), "a static grid with " + (Weapons > 0 ? "weapons" : "power"));
            if (!powered && !manned && Remotes == 0 && Working > 0 && (Merges > 0 || Connectors > 0 || OwnHeads > 0))
                yield return Is("module", 0.55, "working blocks, no power or control of its own, and a way to attach it");
            if (!powered && !Moves && !manned && Remotes == 0)
                yield return Is("prop", 0.6 + If(Working == 0, 0.2), "no power, nothing that moves it, nobody to fly it");
            if (powered && !Moves && !manned && Weapons == 0 && Cargo == 0 && Signals == 0)
                yield return Is("powered decor", 0.45, "power, and nothing to do with it");
            if (!any)
                yield return ("other", 0.3, "no rule fits");
        }
    }
}
