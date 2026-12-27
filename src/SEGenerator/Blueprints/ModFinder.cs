using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Xml;
using VRage.Game;

namespace SEGenerator.Blueprints
{
    /// <summary>
    /// The mods a design needs. A blueprint doesn't name its mods, so they are the installed ones that define its blocks the game
    /// lacks; a save's own list is taken as it is. Only the ids in the mods' files are read here: the game loads the mods.
    /// </summary>
    public static class ModFinder
    {
        static Dictionary<string, string> s_index;             // block -> the folder of the first mod that defines it
        static readonly Dictionary<string, HashSet<string>> s_ids = new Dictionary<string, HashSet<string>>(StringComparer.OrdinalIgnoreCase);        // a mod's folder -> the blocks it defines

        /// <summary>The folders of the mods to load. missing: those a world lists that aren't installed.</summary>
        /// <param name="others">Designs read beside it, whose blocks may be put in it: the mods those need are loaded before its own, as the game takes a block from the last that has it.</param>
        public static List<string> For(BlueprintFile file, IEnumerable<string> others, out List<string> missing)
        {
            missing = file.Mods?.Where(m => Folder(m) == null).ToList() ?? new List<string>();
            var its = file.Mods == null ? Lacked(file.Grids).Select(DefinedBy).Where(f => f != null).Distinct().OrderBy(f => f, StringComparer.Ordinal).ToList() : file.Mods.Select(Folder).Where(f => f != null).ToList();
            var orders = new List<List<string>>();
            foreach (var other in (others ?? new string[0]).Distinct().Select(FileOf).Where(f => f != null))
            {
                // (its own list says whose block it is, where several mods have one, and stays in its order)
                var listed = other.Mods?.Select(Folder).Where(f => f != null).ToList() ?? new List<string>();
                var needed = Lacked(other.Grids).Where(b => !its.Any(f => Blocks(f).Contains(b))).Select(b => listed.LastOrDefault(f => Blocks(f).Contains(b)) ?? DefinedBy(b)).Where(f => f != null).Distinct().ToList();
                orders.Add(needed.Except(listed).OrderBy(f => f, StringComparer.Ordinal).Concat(listed.Where(needed.Contains)).Except(its).ToList());
            }
            return InOrder(orders).Concat(its).ToList();
        }

        /// <summary>What some lists hold, in an order that keeps to each of theirs; where they contradict each other, to the first one's.</summary>
        static List<string> InOrder(List<List<string>> orders)
        {
            var all = new List<string>();
            for (var left = orders.SelectMany(o => o).Distinct().ToList(); left.Count > 0;)
            {
                string next = left.FirstOrDefault(m => orders.All(o => !o.Contains(m) || o.TakeWhile(b => b != m).All(all.Contains))) ?? left[0];
                all.Add(next);
                left.Remove(next);
            }
            return all;
        }

        /// <summary>The list of mods to keep beside a build: its source's, with those its blocks come from besides. Null where it needs none: its source has none, and its
        /// blocks are found without.</summary>
        internal static List<string> ListOf(IReadOnlyList<string> listed, IEnumerable<Block> blocks)
        {
            // (the game's own blocks among them, where a mod has changed those)
            var used = blocks.Select(b => b.Def).Where(d => d != null).Distinct().Where(d => d.Game.Context?.IsBaseGame == false).Select(d => (block: d.Key, mod: d.Game.Context.ModPath.TrimEnd('\\', '/'), isOwn: !Game.Blocks.Contains(d.Game.Id))).ToList();
            bool Same(string a, string b) => string.Equals(Path.GetFileName(a), Path.GetFileName(b), StringComparison.OrdinalIgnoreCase);
            if (listed == null)
            {
                // (as For finds them)
                var found = used.Where(u => u.isOwn).Select(u => DefinedBy(u.block)).Where(f => f != null).Distinct().OrderBy(f => f, StringComparer.Ordinal).ToList();
                if (used.All(u => found.LastOrDefault(f => Blocks(f).Contains(u.block)) is string last && Same(last, u.mod)))
                    return null;
            }
            var its = (listed ?? new string[0]).Select(Folder).Where(f => f != null).ToList();
            return Game.Mods.Where(m => used.Any(u => Same(u.mod, m)) && !its.Any(f => Same(f, m))).Select(m => Path.GetFileName(m.TrimEnd('\\', '/'))).Concat(listed ?? new string[0]).ToList();
        }

        /// <summary>The blocks of some grids that the game has only with mods.</summary>
        static HashSet<string> Lacked(IEnumerable<MyObjectBuilder_CubeGrid> grids) => new HashSet<string>(grids.SelectMany(g => g.CubeBlocks).Select(b => b.GetId()).Distinct().Where(i => !Game.Blocks.Contains(i)).Select(BlockDef.KeyOf));

        // (one that can't be read is told of where its blocks are asked for)
        static BlueprintFile FileOf(string source)
        {
            try
            {
                return BlueprintFile.Read(Paths.Find(source));
            }
            catch (UserError)
            {
                return null;
            }
        }

        /// <summary>The first installed mod that has a block, or null.</summary>
        static string DefinedBy(string block) => (s_index = s_index ?? Index()).TryGetValue(block, out string mod) ? mod : null;

        static HashSet<string> Blocks(string mod) => s_ids.TryGetValue(mod, out var ids) ? ids : s_ids[mod] = Ids(Path.Combine(mod, "Data"));

        /// <summary>An installed mod's folder by its Workshop id or folder name, or null. The name is the design's word: one that leads out
        /// of the mods' folders finds nothing.</summary>
        public static string Folder(string mod) => mod.Trim(' ', '.').Length == 0 || mod.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0 ? null : Roots.Select(r => Path.Combine(r, mod)).FirstOrDefault(d => Directory.Exists(Path.Combine(d, "Data")));

        // the Workshop's, which Steam keeps up to date; the generator's copies of what Steam has dropped; the user's own
        static IEnumerable<string> Roots => new[] { Paths.Workshop, Path.Combine(Paths.Build, "mods"), Paths.LocalMods }.Where(Directory.Exists);

        static Dictionary<string, string> Index()
        {
            var index = new Dictionary<string, string>();
            foreach (var mod in Roots.SelectMany(r => Directory.GetDirectories(r).OrderBy(d => d, StringComparer.Ordinal)).Where(d => Directory.Exists(Path.Combine(d, "Data"))))
                foreach (var key in Blocks(mod))
                    if (!index.ContainsKey(key))
                        index[key] = mod;
            return index;
        }

        /// <summary>The ids of the block definitions in a Data folder.</summary>
        static HashSet<string> Ids(string data)
        {
            var ids = new HashSet<string>();
            foreach (var file in Directory.EnumerateFiles(data, "*.sbc", SearchOption.AllDirectories))
            {
                string text = File.ReadAllText(file);
                if (text.IndexOf("<CubeBlocks", StringComparison.Ordinal) < 0)
                    continue;
                try
                {
                    var doc = new XmlDocument();
                    doc.LoadXml(text);
                    foreach (XmlElement d in doc.SelectNodes("//CubeBlocks/Definition"))
                        if (d["Id"] is XmlElement id)
                            ids.Add(((id["TypeId"]?.InnerText ?? id.GetAttribute("Type")).Trim().Replace("MyObjectBuilder_", "")) + "/"
                                + (id["SubtypeId"]?.InnerText ?? id.GetAttribute("Subtype")).Trim());
                }
                catch (XmlException)
                {
                    // a broken file: the game can't load it either
                }
            }
            return ids;
        }
    }
}
