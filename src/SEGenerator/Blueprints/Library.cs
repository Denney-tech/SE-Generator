using System;
using System.Collections.Concurrent;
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
        /// <summary>The blocks it is another look of, by its mod's or the user's word.</summary>
        public IReadOnlyList<string> Restyles { get; internal set; } = new string[0];
    }

    /// <summary>
    /// What each block is for, which no game file says: from the generator's block library (generator/data/blocks: the rules that tell
    /// a block of the game's by its type and name, so that one an update adds is known at once, and the added mods' entry files over them).
    /// A mod's block the library doesn't know takes the family most of the game's blocks of its type have.
    /// </summary>
    public static class Library
    {
        public const string Uncatalogued = "uncatalogued", Unknown = "unknown (modded)";

        // game types that say little of what a block does when its mod's scripts run it
        static readonly HashSet<string> Vague = new HashSet<string> { "UpgradeModule", "TerminalBlock", "CubeBlock", "Decoy", "ConveyorSorter", "Beacon",
            "Collector", "Projector", "SensorBlock", "VirtualMass", "SpaceBall" };

        static readonly HashSet<string> Weapons = new HashSet<string> { "LargeGatlingTurret", "LargeMissileTurret", "InteriorTurret", "SmallGatlingGun",
            "SmallMissileLauncher", "SmallMissileLauncherReload", "TurretControlBlock" };

        /// <summary>The library's files, read when the first block is asked for: reading a design does without them.</summary>
        static class Known
        {
            public static readonly Dictionary<string, List<Rule>> Rules = Library.Rules(Path.Combine(Paths.Data, "blocks", "families.json"));
            public static readonly HashSet<string> Vanilla = new HashSet<string>(Game.Blocks.Select(BlockDef.KeyOf));
            public static readonly Dictionary<string, BlockUse> Added = Library.Added();
            public static readonly Dictionary<string, BlockUse> ByType = Vanilla.OrderBy(k => k, StringComparer.Ordinal).GroupBy(TypeOf).ToDictionary(t => t.Key, t =>
            {
                var most = t.Select(Ruled).GroupBy(u => u.Family).OrderByDescending(f => f.Count()).First();
                return new BlockUse { Family = most.Key, Themes = most.SelectMany(u => u.Themes).Distinct().ToList() };
            });
        }

        /// <summary>A family of blocks of one type: those whose subtype the pattern is found in, or all.</summary>
        sealed class Rule
        {
            public string Family;
            public Regex Named;
            public IReadOnlyList<string> Themes, Zones;
        }

        static readonly ConcurrentDictionary<string, BlockUse> s_ruled = new ConcurrentDictionary<string, BlockUse>();

        static readonly Dictionary<string, Scripts> s_scripts = new Dictionary<string, Scripts>();

        /// <summary>game: the block's definition as loaded, or null for a block nobody defines.</summary>
        public static BlockUse Of(MyCubeBlockDefinition game, string key)
        {
            if (Known.Added.TryGetValue(key, out var known))
                return known;
            if (Known.Vanilla.Contains(key))
                return Ruled(key);
            var use = new BlockUse { Purposes = Purposes(key) };
            if (game?.Context == null || game.Context.IsBaseGame)
                return use;
            var scripts = ScriptsOf(game.Context.ModPath);
            if (scripts.Weapons.TryGetValue(game.Id.SubtypeName, out var weapon))
            {
                use.Family = weapon;
                return use;
            }
            bool usual = Known.ByType.TryGetValue(TypeOf(key), out var type);
            use.Family = !usual || scripts.Any && Vague.Contains(TypeOf(key)) ? Unknown : type.Family;
            use.Themes = usual ? type.Themes : use.Themes;
            return use;
        }

        /// <summary>What the rules say of a block of the game's.</summary>
        static BlockUse Ruled(string key) => s_ruled.GetOrAdd(key, k =>
        {
            string type = TypeOf(k);
            var rule = Known.Rules.TryGetValue(type, out var rules) ? rules.Find(r => r.Named == null || r.Named.IsMatch(k.Substring(type.Length + 1))) : null;
            return rule == null ? new BlockUse { Purposes = Purposes(k) } : new BlockUse { Family = rule.Family, Themes = rule.Themes, Zones = rule.Zones, Purposes = Purposes(k) };
        });

        static Dictionary<string, List<Rule>> Rules(string file)
        {
            List<string> Texts(JsonElement of) => of.EnumerateArray().Select(x => x.GetString()).ToList();
            using (var json = JsonDocument.Parse(File.ReadAllBytes(file)))
            {
                var zones = json.RootElement.GetProperty("themes").EnumerateObject().ToDictionary(t => t.Name, t => Texts(t.Value));
                return json.RootElement.GetProperty("types").EnumerateObject().ToDictionary(t => t.Name, t => t.Value.EnumerateArray().Select(r =>
                {
                    var themes = Texts(r.GetProperty("themes"));
                    return new Rule
                    {
                        Family = r.GetProperty("family").GetString(), Themes = themes, Zones = themes.SelectMany(n => zones[n]).Distinct().OrderBy(z => z, StringComparer.Ordinal).ToList(),
                        Named = r.TryGetProperty("named", out var named) ? new Regex(named.GetString(), RegexOptions.CultureInvariant) : null,
                    };
                }).ToList());
            }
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
                    foreach (var e in Read(f, k => all.TryGetValue(k, out var had) ? had : Known.Vanilla.Contains(k) ? Ruled(k) : null))
                        all[e.Key] = e.Value;
            return all;
        }

        /// <summary>A file's blocks. under: what's known of one already, for what the file doesn't say of it.</summary>
        static Dictionary<string, BlockUse> Read(string file, Func<string, BlockUse> under)
        {
            IReadOnlyList<string> Names(JsonElement e, string field, IReadOnlyList<string> had) => !e.TryGetProperty(field, out var v) ? had ?? new List<string>()
                : v.ValueKind == JsonValueKind.Array ? v.EnumerateArray().Select(x => x.GetString()).ToList() : new List<string> { v.GetString() };
            using (var json = JsonDocument.Parse(File.ReadAllBytes(file)))
                return json.RootElement.EnumerateObject().Select(e => (e.Name, e.Value, had: under(e.Name))).ToDictionary(e => e.Name, e => new BlockUse
                {
                    Family = e.Value.TryGetProperty("family", out var f) ? f.GetString() : e.had?.Family ?? Uncatalogued,
                    Themes = Names(e.Value, "themes", e.had?.Themes), Zones = Names(e.Value, "zones", e.had?.Zones), Restyles = Names(e.Value, "restyles", e.had?.Restyles), Purposes = Purposes(e.Name),
                });
        }

        sealed class Scripts
        {
            public bool Any, Unread;
            /// <summary>WeaponCore's weapons by the blocks they're built on (conveyor sorters its scripts run): one with a part that turns is a turret.</summary>
            public readonly Dictionary<string, string> Weapons = new Dictionary<string, string>();
        }

        /// <summary>A mod whose scripts couldn't all be read is read again with the next set of mods.</summary>
        internal static void Forget()
        {
            foreach (var mod in s_scripts.Where(s => s.Value.Unread).Select(s => s.Key).ToList())
                s_scripts.Remove(mod);
        }

        /// <summary>What a file or folder of a mod's says, or null: it can't be read, and the mod goes on without it.</summary>
        static T Try<T>(string path, Func<T> read, Scripts scripts) where T : class
        {
            try
            {
                return read();
            }
            catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
            {
                Console.Error.WriteLine("{0} can't be read, so it's left out: {1}", path, e.Message);
                scripts.Unread = true;
                return null;
            }
        }

        /// <summary>A mod's script files; none without such a folder. (Directory.Exists also says no to one that can't be looked at.)</summary>
        static string[] FilesIn(string folder)
        {
            try
            {
                return Directory.GetFiles(folder, "*.cs", SearchOption.AllDirectories);
            }
            catch (DirectoryNotFoundException)
            {
                return new string[0];
            }
        }

        static Scripts ScriptsOf(string mod)
        {
            if (s_scripts.TryGetValue(mod, out var s))
                return s;
            s_scripts[mod] = s = new Scripts();
            string folder = Path.Combine(mod, "Data", "Scripts");
            foreach (var f in Try(folder, () => FilesIn(folder), s) ?? new string[0])
            {
                s.Any = true;
                string text = Try(f, () => File.ReadAllText(f), s);
                if (text == null)
                    continue;
                if (!text.Contains("MountPointDef"))
                    continue;
                foreach (Match m in Regex.Matches(text, "SubtypeId\\s*=\\s*\"([^\"]+)\"(?:(?!SubtypeId).){0,600}?AzimuthPartId\\s*=\\s*\"([^\"]*)\"", RegexOptions.Singleline))
                    s.Weapons[m.Groups[1].Value] = m.Groups[2].Value == "" || m.Groups[2].Value.Equals("none", StringComparison.OrdinalIgnoreCase) ? "fixed guns" : "turrets";
            }
            return s;
        }
    }
}
