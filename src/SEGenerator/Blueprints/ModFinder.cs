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

        /// <summary>The folders of the mods to load. missing: those a world lists that aren't installed.</summary>
        public static List<string> For(BlueprintFile file, out List<string> missing)
        {
            missing = file.Mods?.Where(m => Folder(m) == null).ToList() ?? new List<string>();
            if (file.Mods != null)
                return file.Mods.Select(Folder).Where(f => f != null).ToList();
            var unknown = file.Grids.SelectMany(g => g.CubeBlocks).Select(b => b.GetId()).Distinct().Where(i => !Game.Blocks.Contains(i)).Select(BlockDef.KeyOf).ToList();
            if (unknown.Count == 0)
                return new List<string>();
            s_index = s_index ?? Index();
            return unknown.Select(k => s_index.TryGetValue(k, out var f) ? f : null).Where(f => f != null).Distinct().OrderBy(f => f, StringComparer.Ordinal).ToList();
        }

        /// <summary>An installed mod's folder by its Workshop id or folder name, or null. The name is the design's word: one that leads out
        /// of the mods' folders finds nothing.</summary>
        public static string Folder(string mod) => mod.Trim(' ', '.').Length == 0 || mod.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0 ? null : Roots.Select(r => Path.Combine(r, mod)).FirstOrDefault(d => Directory.Exists(Path.Combine(d, "Data")));

        // the Workshop's, which Steam keeps up to date; the generator's copies of what Steam has dropped; the user's own
        static IEnumerable<string> Roots => new[] { Paths.Workshop, Path.Combine(Paths.Build, "mods"), Paths.LocalMods }.Where(Directory.Exists);

        static Dictionary<string, string> Index()
        {
            var index = new Dictionary<string, string>();
            foreach (var mod in Roots.SelectMany(r => Directory.GetDirectories(r).OrderBy(d => d, StringComparer.Ordinal)).Where(d => Directory.Exists(Path.Combine(d, "Data"))))
                foreach (var key in Ids(Path.Combine(mod, "Data")))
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
