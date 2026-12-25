using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Xml;
using System.Xml.Linq;
using VRage.Game;

namespace SEGenerator.Blueprints
{
    /// <summary>
    /// The game's own grids as designs (game:prefabs/NAME, game:worlds/NAME): its prefabs, and the grids its worlds start with, those joined by mechanical
    /// joints together. They're kept as blueprints under build/game, as they're the game's content, with a list (game.json) that says what each is and which files
    /// they were read from, so that it's known when an update of the game changed them.
    /// </summary>
    static class GameGrids
    {
        static readonly string s_folder = Path.Combine(Paths.Build, "game"), s_list = Path.Combine(s_folder, "game.json");
        static readonly string s_content = Path.Combine(Paths.GameDir, "Content"), s_data = Path.Combine(s_content, "Data");

        // the definition files that name a prefab say what the game does with it
        static readonly Dictionary<string, string> Uses = new Dictionary<string, string>
        {
            ["SpawnGroups_CargoShips"] = "cargo ship", ["SpawnGroups_RandomEncounters"] = "random encounter", ["SpawnGroups_GlobalEncounters"] = "global encounter",
            ["SpawnGroups_PlanetaryEncounters"] = "planetary encounter", ["SpawnGroups_Drones"] = "drone", ["SpawnGroups_Contracts"] = "contract", ["SpawnGroups_Misc"] = "misc spawn",
            ["RespawnShips"] = "respawn ship", ["Stations_Economy"] = "economy station", ["FactionTypes"] = "faction ship", ["DropContainers"] = "drop container", ["ContractTypes_Economy"] = "contract",
        };
        static readonly string[] Worlds = { "CustomWorlds", "Scenarios", "QuickStarts", "InventoryScenes", "Data" };

        // what makes grids a design; without any they're scenery
        static readonly HashSet<string> Working = new HashSet<string> { "Reactor", "BatteryBlock", "SolarPanel", "HydrogenEngine", "WindTurbine", "Thrust", "MotorSuspension", "Cockpit", "RemoteControl" };

        sealed class Listed
        {
            public string src { get; set; }
            public string name { get; set; }
            public string source { get; set; }
            public List<string> categories { get; set; }
            public string file { get; set; }
            public string kind { get; set; }
            public int grids { get; set; }
            public int blocks { get; set; }
            public string grid_size { get; set; }
        }

        sealed class ReadFrom
        {
            public long size { get; set; }
            public string sha1 { get; set; }
        }

        sealed class Kept
        {
            public string content { get; set; }
            public int refreshed_sources { get; set; }
            public int entries { get; set; }
            public int designs { get; set; }
            public int props { get; set; }
            public List<Listed> blueprints { get; set; }
            public Dictionary<string, ReadFrom> sources { get; set; }
        }

        /// <summary>SEGenerator gamedata [--check]: the game's grids read anew, or whether they need to be.</summary>
        public static int Run(List<string> args)
        {
            if (args.Count > 1 || args.Count == 1 && args[0] != "--check")
                throw new UserError("gamedata takes --check, or nothing");
            return args.Count == 1 ? Check() : Refresh();
        }

        static int Refresh()
        {
            Game.Use(new string[0]);
            var rows = new List<Listed>();
            var uses = Named(out var namers);
            var prefabs = Prefabs().ToList();
            var worlds = Saves().ToList();
            var had = new HashSet<string>();
            foreach (string file in prefabs)
                foreach (var one in In(file).Where(o => o.Name != "" && had.Add(o.Name)))
                {
                    var its = uses.TryGetValue(one.Name, out var known) ? known.OrderBy(u => u, StringComparer.Ordinal).ToList()
                        : new List<string> { "unspawned (" + Below(Path.GetDirectoryName(file), Path.Combine(s_data, "Prefabs")) + ")" };
                    rows.Add(Keep(one, "prefabs", one.Name, "game prefab", its, file));
                }
            rows = rows.OrderBy(r => r.name, StringComparer.Ordinal).ToList();
            foreach (string file in worlds)
            {
                string world = string.Join(" - ", Below(Path.GetDirectoryName(file), s_content).Split('/').Where(p => p != "PC" && p != "XBox" && p != "Worlds"));
                var alike = new Dictionary<string, int>();
                foreach (var one in In(file).OrderBy(o => o.At))
                {
                    string name = world + " - " + (one.Name == "" ? "grid" : one.Name);
                    alike[name] = alike.TryGetValue(name, out int n) ? n + 1 : 1;
                    rows.Add(Keep(one, "worlds", alike[name] == 1 ? name : name + " " + alike[name], world, new List<string> { "world start: " + world }, file));
                }
            }
            var from = prefabs.Concat(namers).Concat(worlds).Distinct().ToDictionary(f => Below(f, s_content), f => new ReadFrom { size = new FileInfo(f).Length, sha1 = Sha1(f) });
            var kept = new Kept { content = s_content, refreshed_sources = from.Count, entries = rows.Count, designs = rows.Count(r => r.kind == "design"), props = rows.Count(r => r.kind == "prop"), blueprints = rows, sources = from };
            Paths.Write(s_list, JsonSerializer.SerializeToUtf8Bytes(kept, new JsonSerializerOptions { WriteIndented = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping }));
            Console.WriteLine("{0} entries ({1} designs, {2} props) from {3} files of the game's", kept.entries, kept.designs, kept.props, from.Count);
            foreach (var g in rows.SelectMany(r => r.categories.Select(c => (what: Regex.Replace(c, @"^world start: .*| \(.*", m => m.Value[0] == ' ' ? "" : "world start"), r.kind))).GroupBy(r => r).OrderBy(g => g.Key.what, StringComparer.Ordinal).ThenBy(g => g.Key.kind))
                Console.WriteLine("  {0,-22} {1,-7} {2}", g.Key.what, g.Key.kind, g.Count());
            return 0;
        }

        static int Check()
        {
            if (!File.Exists(s_list))
            {
                Console.WriteLine("the game's grids haven't been read yet: SEGenerator gamedata");
                return 1;
            }
            var had = JsonSerializer.Deserialize<Kept>(File.ReadAllBytes(s_list)).sources;
            Named(out var namers);
            var now = Prefabs().Concat(namers).Concat(Saves()).Distinct().ToDictionary(f => Below(f, s_content));
            var lines = now.Where(f => had.TryGetValue(f.Key, out var was) && (was.size != new FileInfo(f.Value).Length || was.sha1 != Sha1(f.Value))).Select(f => ("changed", f.Key))
                .Concat(now.Keys.Except(had.Keys).Select(f => ("new", f))).Concat(had.Keys.Except(now.Keys).Select(f => ("gone", f))).ToList();
            foreach (var (what, file) in lines)
                Console.WriteLine("{0,-8} {1}", what, file);
            Console.WriteLine(lines.Count == 0 ? "the game's grids are as they were read (" + had.Count + " files)" : string.Join(", ", lines.GroupBy(l => l.Item1).Select(g => g.Count() + " " + g.Key)) + ": SEGenerator gamedata reads them anew");
            return lines.Count == 0 ? 0 : 1;
        }

        /// <summary>Writes one as a blueprint, and says what it is.</summary>
        static Listed Keep(BlueprintFile one, string group, string name, string origin, List<string> categories, string file)
        {
            string folder = Path.Combine(s_folder, group, Safe(name)), mods = Path.Combine(folder, "mods.json");
            var bp = one.Blueprint;
            bp.Id = new VRage.ObjectBuilders.SerializableDefinitionId(bp.Id.TypeId, name);
            (bp.DisplayName, bp.CubeGrids) = ("Keen Software House (" + origin + ")", one.Grids.ToArray());
            Directory.CreateDirectory(folder);
            BlueprintFile.Write(bp, Path.Combine(folder, "bp.sbc"));
            if (one.Mods?.Count > 0)
                Paths.Write(mods, JsonSerializer.SerializeToUtf8Bytes(one.Mods));
            else
                File.Delete(mods);
            return new Listed
            {
                src = "game:" + group + "/" + Safe(name), name = name, source = group == "worlds" ? "world" : "prefab", categories = categories, file = Below(file, s_content),
                kind = one.Grids.Any(g => g.CubeBlocks.Any(b => Working.Contains(b.TypeId.ToString().Replace("MyObjectBuilder_", "")))) ? "design" : "prop", grids = one.Grids.Count,
                blocks = one.Grids.Sum(g => g.CubeBlocks.Count), grid_size = one.Grids.GroupBy(g => g.GridSizeEnum).OrderByDescending(g => g.Count()).First().Key.ToString(),
            };
        }

        /// <summary>The designs in a file of the game's; one that can't be read is told of and left out.</summary>
        static IEnumerable<BlueprintFile> In(string file)
        {
            try
            {
                return BlueprintFile.All(file).Where(f => f.Grids.Count > 0).ToList();
            }
            catch (Exception e) when (e is UserError || e is IOException || e is UnauthorizedAccessException || e is XmlException || e is InvalidOperationException)
            {
                Console.Error.WriteLine("left out {0}: {1}", file, e.Message);
                return new BlueprintFile[0];
            }
        }

        /// <summary>The files prefabs are in: a folder's own before those of the folders in it, and of the game's binary copies those there's no other of.</summary>
        static IEnumerable<string> Prefabs(string folder = null)
        {
            folder = folder ?? Path.Combine(s_data, "Prefabs");
            var files = Directory.GetFiles(folder);
            return files.Where(f => f.EndsWith(".sbc") || f.EndsWith(".sbcB5") && !File.Exists(f.Substring(0, f.Length - 2))).OrderBy(f => f, StringComparer.Ordinal)
                .Concat(Directory.GetDirectories(folder).OrderBy(d => d, StringComparer.OrdinalIgnoreCase).SelectMany(Prefabs));
        }

        /// <summary>The worlds' saves; of a world made for PC and for Xbox, the PC's.</summary>
        static IEnumerable<string> Saves() => Worlds.Select(w => Path.Combine(s_content, w)).Where(Directory.Exists).SelectMany(w => Directory.GetFiles(w, "*", SearchOption.AllDirectories))
            .Where(f => f.EndsWith(".sbs", StringComparison.OrdinalIgnoreCase) && !(f.Contains(@"\XBox\") && File.Exists(f.Replace(@"\XBox\", @"\PC\")))).OrderBy(f => f, StringComparer.Ordinal);

        /// <summary>All that's named in the files that say what the game does with prefabs: {name: uses}.</summary>
        static Dictionary<string, HashSet<string>> Named(out List<string> files)
        {
            var named = new Dictionary<string, HashSet<string>>();
            files = Uses.Keys.Select(u => Path.Combine(s_data, u + ".sbc")).Where(File.Exists).ToList();
            foreach (string file in files)
                foreach (var e in XDocument.Load(file).Descendants())
                    foreach (string name in e.Attributes().Select(a => a.Value).Concat(e.Nodes().OfType<XText>().Select(t => t.Value.Trim())).Where(n => n != ""))
                    {
                        if (!named.TryGetValue(name, out var uses))
                            named[name] = uses = new HashSet<string>();
                        uses.Add(Uses[Path.GetFileNameWithoutExtension(file)]);
                    }
            return named;
        }

        static string Below(string path, string folder) => path.Length == folder.Length ? "." : path.Substring(folder.Length + 1).Replace('\\', '/');

        /// <summary>A name as a folder's: nothing in it that Windows refuses or drops.</summary>
        static string Safe(string name)
        {
            string safe = Regex.Replace(name, "[<>:\"/\\\\|?*\\x00-\\x1f]", "_").Trim().TrimEnd('.', ' ');
            return safe == "" ? "unnamed" : Regex.IsMatch(safe, @"^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$", RegexOptions.IgnoreCase) ? "_" + safe : safe;
        }

        static string Sha1(string file)
        {
            using (var sha = System.Security.Cryptography.SHA1.Create())
            using (var from = File.OpenRead(file))
                return string.Concat(sha.ComputeHash(from).Select(b => b.ToString("x2")));
        }
    }
}
