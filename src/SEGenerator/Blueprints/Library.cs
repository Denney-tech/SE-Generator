using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Text.RegularExpressions;
using Sandbox.Definitions;

namespace SEGenerator.Blueprints
{
    /// <summary>What a block is for.</summary>
    public sealed class BlockUse
    {
        /// <summary>"catwalks", "light armour", "doors" ...</summary>
        public string Family { get; internal set; } = Library.Uncatalogued;
        /// <summary>The looks it belongs with ("domestic") and the zones it suits ("lab").</summary>
        public IReadOnlyList<string> Themes { get; internal set; } = new string[0];
        public IReadOnlyList<string> Zones { get; internal set; } = new string[0];
        /// <summary>What a palette colours it as ("hydrogen storage", "thrust: ion").</summary>
        public IReadOnlyList<string> Purposes { get; internal set; }
    }

    /// <summary>
    /// What each block is for, which no game file says: from the generator's block library (generator/data/blocks: the game's blocks,
    /// and the added mods' entry files over them). A mod's block the library doesn't know takes the family most of the game's blocks
    /// of its type have.
    /// </summary>
    public static class Library
    {
        public const string Uncatalogued = "uncatalogued", Unknown = "unknown (modded)";

        // game types that say little of what a block does when its mod's scripts run it
        static readonly HashSet<string> Vague = new HashSet<string> { "UpgradeModule", "TerminalBlock", "CubeBlock", "Decoy", "ConveyorSorter", "Beacon",
            "Collector", "Projector", "SensorBlock", "VirtualMass", "SpaceBall" };

        static readonly HashSet<string> Weapons = new HashSet<string> { "LargeGatlingTurret", "LargeMissileTurret", "InteriorTurret", "SmallGatlingGun",
            "SmallMissileLauncher", "SmallMissileLauncherReload", "TurretControlBlock" };

        static readonly Dictionary<string, BlockUse> s_vanilla = Read(Path.Combine(Paths.Data, "blocks", "vanilla.json"));
        static readonly Dictionary<string, BlockUse> s_added = Added();
        static readonly Dictionary<string, BlockUse> s_byType = s_vanilla.GroupBy(e => TypeOf(e.Key)).ToDictionary(t => t.Key, t =>
        {
            var most = t.GroupBy(e => e.Value.Family).OrderByDescending(f => f.Count()).First();
            return new BlockUse { Family = most.Key, Themes = most.SelectMany(e => e.Value.Themes).Distinct().ToList() };
        });
        static readonly Dictionary<string, Scripts> s_scripts = new Dictionary<string, Scripts>();

        /// <summary>game: the block's definition as loaded, or null for a block nobody defines.</summary>
        public static BlockUse Of(MyCubeBlockDefinition game, string key)
        {
            if (s_added.TryGetValue(key, out var known) || s_vanilla.TryGetValue(key, out known))
                return known;
            var use = new BlockUse { Purposes = Purposes(key) };
            if (game?.Context == null || game.Context.IsBaseGame)
                return use;
            var scripts = ScriptsOf(game.Context.ModPath);
            if (scripts.Weapons.TryGetValue(game.Id.SubtypeName, out var weapon))
            {
                use.Family = weapon;
                return use;
            }
            bool usual = s_byType.TryGetValue(TypeOf(key), out var type);
            use.Family = !usual || scripts.Any && Vague.Contains(TypeOf(key)) ? Unknown : type.Family;
            use.Themes = usual ? type.Themes : use.Themes;
            return use;
        }

        static string TypeOf(string key) => key.Substring(0, key.IndexOf('/'));

        static List<string> Purposes(string key)
        {
            string type = TypeOf(key), sub = key.Substring(type.Length + 1);
            bool Has(string part) => sub.Contains(part);
            var all = new List<string>();
            switch (type)
            {
                case "OxygenTank": all.Add(Has("Hydrogen") ? "hydrogen storage" : "oxygen storage"); break;
                case "OxygenGenerator": all.Add("gas generation"); break;
                case "Reactor": all.Add("power: reactor"); break;
                case "HydrogenEngine": all.Add("power: hydrogen engine"); break;
                case "BatteryBlock": all.Add("power: battery"); break;
                case "SolarPanel": all.Add("power: solar"); break;
                case "WindTurbine": all.Add("power: wind"); break;
                case "ConveyorSorter": all.Add("conveyor: sorter"); break;
                case "Conveyor":
                case "ConveyorConnector":
                    if (!Has("Tube") && !Has("Pipe"))
                        all.Add("conveyor: base");
                    if (Has("Duct"))
                        all.Add("conveyor: armoured");
                    if (Has("Tube") && !Has("Duct"))
                        all.Add("conveyor: tube");
                    if (Has("Pipe"))
                        all.Add("conveyor: pipe");
                    break;
                case "Thrust": all.Add(Has("Hydrogen") ? "thrust: hydrogen" : Has("Atmospheric") ? "thrust: atmospheric" : "thrust: ion"); break;
                case "Drill":
                case "ShipWelder":
                case "ShipGrinder": all.Add("tool"); break;
                case "CargoContainer": all.Add("cargo"); break;
                case "InteriorLight":
                case "ReflectorLight":
                case "Searchlight": all.Add("light"); break;
            }
            if (Weapons.Contains(type) || Has("Railgun"))
                all.Add("weapon");
            if (Has("Window") || Has("Glass"))
                all.Add("glass");
            return all;
        }

        static Dictionary<string, BlockUse> Added()
        {
            var all = new Dictionary<string, BlockUse>();
            string mods = Path.Combine(Paths.Data, "blocks", "mods");
            if (Directory.Exists(mods))
                foreach (var f in Directory.GetFiles(mods, "*.json").Where(f => !f.EndsWith(".ext.json")).OrderBy(f => f, StringComparer.Ordinal))
                    foreach (var e in Read(f))
                        all[e.Key] = e.Value;
            return all;
        }

        static Dictionary<string, BlockUse> Read(string file)
        {
            IReadOnlyList<string> Names(JsonElement e, string field) => !e.TryGetProperty(field, out var v) ? new List<string>()
                : v.ValueKind == JsonValueKind.Array ? v.EnumerateArray().Select(x => x.GetString()).ToList() : new List<string> { v.GetString() };
            using (var json = JsonDocument.Parse(File.ReadAllBytes(file)))
                return json.RootElement.EnumerateObject().ToDictionary(e => e.Name, e => new BlockUse
                {
                    Family = e.Value.TryGetProperty("family", out var f) ? f.GetString() : Uncatalogued,
                    Themes = Names(e.Value, "themes"), Zones = Names(e.Value, "zones"), Purposes = Purposes(e.Name),
                });
        }

        sealed class Scripts
        {
            public bool Any;
            /// <summary>WeaponCore's weapons by the blocks they're built on (conveyor sorters its scripts run): one with a part that turns is a turret.</summary>
            public readonly Dictionary<string, string> Weapons = new Dictionary<string, string>();
        }

        static Scripts ScriptsOf(string mod)
        {
            if (s_scripts.TryGetValue(mod, out var s))
                return s;
            s_scripts[mod] = s = new Scripts();
            string folder = Path.Combine(mod, "Data", "Scripts");
            if (!Directory.Exists(folder))
                return s;
            foreach (var f in Directory.GetFiles(folder, "*.cs", SearchOption.AllDirectories).OrderBy(f => f, StringComparer.Ordinal))
            {
                s.Any = true;
                string text = File.ReadAllText(f);
                if (!text.Contains("MountPointDef"))
                    continue;
                foreach (Match m in Regex.Matches(text, "SubtypeId\\s*=\\s*\"([^\"]+)\"(?:(?!SubtypeId).){0,600}?AzimuthPartId\\s*=\\s*\"([^\"]*)\"", RegexOptions.Singleline))
                    s.Weapons[m.Groups[1].Value] = m.Groups[2].Value == "" || m.Groups[2].Value.Equals("none", StringComparison.OrdinalIgnoreCase) ? "fixed guns" : "turrets";
            }
            return s;
        }
    }
}
