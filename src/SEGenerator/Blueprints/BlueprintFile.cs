using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using Sandbox.Common.ObjectBuilders;
using VRage.Game;
using VRage.ObjectBuilders;
using VRage.ObjectBuilders.Private;

namespace SEGenerator.Blueprints
{
    /// <summary>
    /// Grids out of any file that holds them, read by the game's own deserializer: a blueprint (bp.sbc), a prefab file, the game's
    /// binary copies of either (.sbcB5), a zip (an old Workshop .bin), a world save, or a folder with one of these. One of several
    /// prefabs or world groups is named after a "#".
    /// </summary>
    public sealed class BlueprintFile
    {
        public string Name { get; private set; }
        public string Path { get; private set; }
        /// <summary>The mods a save lists beside its grids (mods.json: Workshop ids), or null: a blueprint names none.</summary>
        public IReadOnlyList<string> Mods { get; private set; }
        public IReadOnlyList<MyObjectBuilder_CubeGrid> Grids { get; private set; }

        public static BlueprintFile Read(string source)
        {
            string path = System.IO.Path.GetFullPath(source), want = null;
            if (!File.Exists(path) && !Directory.Exists(path))
            {
                int at = path.LastIndexOf('#');
                if (at > path.LastIndexOf('\\') && (File.Exists(path.Substring(0, at)) || Directory.Exists(path.Substring(0, at))))
                {
                    want = path.Substring(at + 1);
                    path = path.Substring(0, at);
                }
                else
                    throw new UserError("there is no " + source);
            }
            if (Directory.Exists(path))
                path = InFolder(path);
            var data = File.ReadAllBytes(path);
            string inside = System.IO.Path.GetFileName(path);
            if (data.Length > 3 && data[0] == 'P' && data[1] == 'K' && data[2] == 3)
                data = Unzip(path, data, out inside);
            var file = new BlueprintFile { Path = path };
            if (Xml(data, inside))
                file.Take(Load<MyObjectBuilder_Definitions>(data, false), Load<MyObjectBuilder_Sector>, data, false, want);
            else
                file.Take(Load<MyObjectBuilder_Definitions>(data, true), Load<MyObjectBuilder_Sector>, data, true, want);
            string side = System.IO.Path.Combine(System.IO.Path.GetDirectoryName(path), "mods.json");
            if (File.Exists(side))
                file.Mods = System.Text.RegularExpressions.Regex.Matches(File.ReadAllText(side), "\"([^\"]+)\"|(\\d+)")
                    .Cast<System.Text.RegularExpressions.Match>().Select(m => m.Value.Trim('"')).ToList();
            return file;
        }

        void Take(MyObjectBuilder_Definitions defs, Func<byte[], bool, MyObjectBuilder_Sector> sector, byte[] data, bool binary, string want)
        {
            if (defs?.ShipBlueprints?.Length > 0)
            {
                var bp = defs.ShipBlueprints[0];
                Name = bp.Id.SubtypeId ?? "";
                Grids = bp.CubeGrids ?? new[] { bp.CubeGrid };
            }
            else if (defs?.Prefabs?.Length > 0)
            {
                var pf = want == null ? defs.Prefabs[0] : defs.Prefabs.FirstOrDefault(p => p.Id.SubtypeId == want)
                    ?? throw new UserError("no prefab " + want + " in " + Path);
                Name = pf.Id.SubtypeId ?? "";
                Grids = pf.CubeGrids ?? new[] { pf.CubeGrid };
            }
            else
            {
                var groups = Groups(sector(data, binary)?.SectorObjects);
                if (groups.Count == 0)
                    throw new UserError(Path + " holds no blueprint, prefab or world with grids");
                var g = want == null ? groups[0] : groups.FirstOrDefault(x => x[0].DisplayName == want || want.EndsWith(" - " + x[0].DisplayName))
                    ?? throw new UserError("no grids named " + want + " in " + Path);
                Name = g[0].DisplayName ?? "";
                Grids = g;
            }
            Grids = Grids.Where(g => g != null).ToList();
        }

        /// <summary>A world's grids, those joined by mechanical joints together, the biggest of each group first, the biggest group first.</summary>
        static List<List<MyObjectBuilder_CubeGrid>> Groups(IEnumerable<MyObjectBuilder_EntityBase> objects)
        {
            var grids = (objects ?? new List<MyObjectBuilder_EntityBase>()).OfType<MyObjectBuilder_CubeGrid>().ToList();
            var owner = new Dictionary<long, int>();
            for (int i = 0; i < grids.Count; i++)
                foreach (var b in grids[i].CubeBlocks)
                    if (b.EntityId != 0)
                        owner[b.EntityId] = i;
            var parent = Enumerable.Range(0, grids.Count).ToArray();
            int Root(int a) { while (parent[a] != a) a = parent[a] = parent[parent[a]]; return a; }
            for (int i = 0; i < grids.Count; i++)
                foreach (var b in grids[i].CubeBlocks)
                    if (Block.TopOf(b) is long t && owner.TryGetValue(t, out int j))
                        parent[Root(i)] = Root(j);
            return grids.Select((g, i) => (g, root: Root(i))).GroupBy(x => x.root)
                .Select(x => x.Select(y => y.g).OrderByDescending(g => g.CubeBlocks.Count).ToList())
                .OrderByDescending(x => x.Sum(g => g.CubeBlocks.Count)).ToList();
        }

        static string InFolder(string folder)
        {
            foreach (var name in new[] { "bp.sbc", "bp.sbcB5" })
                if (File.Exists(System.IO.Path.Combine(folder, name)))
                    return System.IO.Path.Combine(folder, name);
            return Directory.GetFiles(folder, "*_legacy.bin").FirstOrDefault() ?? throw new UserError("no blueprint in " + folder);
        }

        static byte[] Unzip(string path, byte[] data, out string name)
        {
            using (var zip = new ZipArchive(new MemoryStream(data)))
            {
                var entry = zip.Entries.Where(e => e.Name.EndsWith(".sbc", StringComparison.OrdinalIgnoreCase) || e.Name.EndsWith(".sbcB5", StringComparison.OrdinalIgnoreCase))
                    .OrderBy(e => e.Name.Equals("bp.sbc", StringComparison.OrdinalIgnoreCase) ? 0 : 1).FirstOrDefault()
                    ?? throw new UserError(path + " is a zip with no .sbc in it");
                name = entry.Name;
                using (var s = entry.Open())
                using (var m = new MemoryStream())
                {
                    s.CopyTo(m);
                    return m.ToArray();
                }
            }
        }

        /// <summary>XML, or gzipped XML (the game's reader unpacks it); anything else is the game's binary form.</summary>
        static bool Xml(byte[] data, string name)
        {
            if (data.Length > 2 && data[0] == 0x1f && data[1] == 0x8b)
                return !name.EndsWith("B5", StringComparison.OrdinalIgnoreCase);
            int i = data.Length > 3 && data[0] == 0xef ? 3 : 0;
            while (i < data.Length && (data[i] == ' ' || data[i] == '\t' || data[i] == '\r' || data[i] == '\n'))
                i++;
            return i < data.Length && data[i] == '<';
        }

        static T Load<T>(byte[] data, bool binary) where T : MyObjectBuilder_Base
        {
            try
            {
                T ob;
                using (var s = new MemoryStream(data))
                    return (binary ? MyObjectBuilderSerializerKeen.DeserializePB(data, out ob, out _) : MyObjectBuilderSerializerKeen.DeserializeXML(data, out ob, out _)) ? ob : null;
            }
            catch (Exception) when (binary)
            {
                return null;                                 // another kind of file: a binary one doesn't say what it holds
            }
        }
    }
}
