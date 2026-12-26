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
        /// <param name="others">Designs whose blocks are to be put in it: the mods those need come after its own.</param>
        public static List<string> For(BlueprintFile file, IEnumerable<string> others, out List<string> missing)
        {
            missing = file.Mods?.Where(m => Folder(m) == null).ToList() ?? new List<string>();
            var more = Lacked((others ?? new string[0]).Distinct().SelectMany(GridsOf));
            if (file.Mods == null)
                return Defining(Lacked(file.Grids).Union(more));
            var its = file.Mods.Select(Folder).Where(f => f != null).ToList();
            if (more.Count > 0)
                more.ExceptWith(its.SelectMany(f => Ids(Path.Combine(f, "Data"))).ToList());
            return its.Concat(Defining(more)).ToList();
        }

        /// <summary>The mods that blocks come from beside those listed, as a list names them.</summary>
        internal static IEnumerable<string> Others(IEnumerable<string> listed, IEnumerable<Block> blocks)
        {
            var its = new HashSet<string>(listed.Select(Folder).Where(f => f != null).Select(Path.GetFileName), StringComparer.OrdinalIgnoreCase);
            return blocks.Select(b => b.Def).Where(d => d != null).Distinct().Where(d => !Game.Blocks.Contains(d.Game.Id) && d.Game.Context?.IsBaseGame == false).Select(d => Path.GetFileName(d.Game.Context.ModPath.TrimEnd('\\', '/')))
                .Distinct().Where(m => !its.Contains(m)).OrderBy(m => m, StringComparer.Ordinal).ToList();
        }

        /// <summary>The blocks of some grids that the game has only with mods.</summary>
        static HashSet<string> Lacked(IEnumerable<MyObjectBuilder_CubeGrid> grids) => new HashSet<string>(grids.SelectMany(g => g.CubeBlocks).Select(b => b.GetId()).Distinct().Where(i => !Game.Blocks.Contains(i)).Select(BlockDef.KeyOf));

        // (one that can't be read is told of where its blocks are asked for)
        static IEnumerable<MyObjectBuilder_CubeGrid> GridsOf(string source)
        {
            try
            {
                return BlueprintFile.Read(Paths.Find(source)).Grids;
            }
            catch (UserError)
            {
                return new MyObjectBuilder_CubeGrid[0];
            }
        }

        static List<string> Defining(IEnumerable<string> blocks)
        {
            var some = blocks.ToList();
            if (some.Count == 0)
                return new List<string>();
            s_index = s_index ?? Index();
            return some.Select(k => s_index.TryGetValue(k, out var f) ? f : null).Where(f => f != null).Distinct().OrderBy(f => f, StringComparer.Ordinal).ToList();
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
