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
        /// <summary>The mods a world lists, in its order (Workshop ids, or the folders of local ones); for grids taken out of a world
        /// before, the list kept beside them (mods.json). Null for a blueprint: it names none.</summary>
        public IReadOnlyList<string> Mods { get; private set; }
        public IReadOnlyList<MyObjectBuilder_CubeGrid> Grids { get; private set; }
        /// <summary>The designs in the file, each as it's named after a "#": two of one name are told apart by a number.</summary>
        public IReadOnlyList<string> Names { get; private set; }
        /// <summary>The blueprint itself; for a prefab or a world's grids, one made for them.</summary>
        public MyObjectBuilder_ShipBlueprintDefinition Blueprint { get; private set; }

        /// <summary>A blueprint in the game's own XML, as other programs take it.</summary>
        public bool IsPlain { get; private set; }
        /// <summary>"blueprint", "prefabs" or "world".</summary>
        public string Kind { get; private set; }

        /// <summary>A build as it stands, as if it had been written and read.</summary>
        internal static BlueprintFile Of(BlueprintFile source, MyObjectBuilder_ShipBlueprintDefinition build) => new BlueprintFile { Name = source.Name, Path = source.Path, Mods = source.Mods, Blueprint = build, Grids = build.CubeGrids };

        /// <summary>Which of a world's groups of grids it is, by the one of its grids that the save lists first.</summary>
        internal int At { get; private set; }

        /// <summary>All the designs in a file; none in a world without grids.</summary>
        internal static List<BlueprintFile> All(string path)
        {
            var (data, _, binary) = Open(path);
            var defs = Load<MyObjectBuilder_Definitions>(data, binary);
            var world = new World(path, () => Load<MyObjectBuilder_Sector>(data, binary));
            BlueprintFile Of(string want)
            {
                var one = new BlueprintFile { Path = path };
                one.Take(defs, world, want);
                return one;
            }
            if (!Holds(defs) && world.Groups.Count == 0)
                return new List<BlueprintFile>();
            var first = Of(null);
            return first.Names.Skip(1).Select(Of).Prepend(first).ToList();
        }

        static bool Holds(MyObjectBuilder_Definitions defs) => defs?.ShipBlueprints?.Length > 0 || defs?.Prefabs?.Length > 0;

        /// <summary>A world's save, read when it's asked for.</summary>
        sealed class World
        {
            readonly Lazy<List<MyObjectBuilder_EntityBase>> m_objects;
            readonly Lazy<List<List<MyObjectBuilder_CubeGrid>>> m_groups;
            readonly Lazy<List<string>> m_mods;

            public World(string path, Func<MyObjectBuilder_Sector> read)
            {
                m_objects = new Lazy<List<MyObjectBuilder_EntityBase>>(() => read()?.SectorObjects ?? new List<MyObjectBuilder_EntityBase>());
                m_groups = new Lazy<List<List<MyObjectBuilder_CubeGrid>>>(() => BlueprintFile.Groups(m_objects.Value));
                // as the game reads them: the world's settings file, else its checkpoint
                m_mods = new Lazy<List<string>>(() => Sandbox.Engine.Networking.MyLocalCache.LoadWorldConfiguration(System.IO.Path.GetDirectoryName(path))?.Mods
                    ?.Select(m => m.PublishedFileId != 0 ? m.PublishedFileId.ToString() : m.Name).Where(m => !string.IsNullOrEmpty(m)).ToList());
            }

            public List<MyObjectBuilder_EntityBase> Objects => m_objects.Value;
            public List<List<MyObjectBuilder_CubeGrid>> Groups => m_groups.Value;
            public List<string> Mods => m_mods.Value;
        }

        /// <summary>Writes a blueprint as the game does, whole or not at all.</summary>
        internal static void Write(MyObjectBuilder_ShipBlueprintDefinition blueprint, string path)
        {
            var defs = MyObjectBuilderSerializerKeen.CreateNewObject<MyObjectBuilder_Definitions>();
            defs.ShipBlueprints = new[] { blueprint };
            string part = path + ".part";
            if (!MyObjectBuilderSerializerKeen.SerializeXML(part, false, defs))
                throw new IOException("the game couldn't write " + path + " (its log says why)");
            File.Delete(path + "B5");                                   // (the game's binary copy of an older one: it would be read in this one's place)
            Paths.Place(part, path);
        }

        /// <summary>What a file holds, the name of it (a zip's: of the file in it), and whether that's the game's binary form.</summary>
        static (byte[] data, string inside, bool binary) Open(string path)
        {
            var data = File.ReadAllBytes(path);
            string inside = System.IO.Path.GetFileName(path);
            if (data.Length > 3 && data[0] == 'P' && data[1] == 'K' && data[2] == 3)
                data = Unzip(path, data, out inside);
            return (data, inside, !Xml(data, inside));
        }

        public static BlueprintFile Read(string source)
        {
            string path = FileOf(source, out string want);
            var (data, inside, binary) = Open(path);
            var file = new BlueprintFile { Path = path };
            file.Take(Load<MyObjectBuilder_Definitions>(data, binary), new World(path, () => Load<MyObjectBuilder_Sector>(data, binary)), want);
            file.IsPlain = !binary && inside == System.IO.Path.GetFileName(path) && file.Blueprint.CubeGrids != null;
            string side = System.IO.Path.Combine(System.IO.Path.GetDirectoryName(path), "mods.json");
            if (File.Exists(side))
                try
                {
                    using (var list = System.Text.Json.JsonDocument.Parse(File.ReadAllText(side)))
                        file.Mods = list.RootElement.EnumerateArray().Select(m => m.ToString()).ToList();   // (ids, as text or numbers)
                }
                catch (Exception e) when (e is System.Text.Json.JsonException || e is InvalidOperationException || e is IOException || e is UnauthorizedAccessException)
                {
                    Console.Error.WriteLine("{0} can't be read as a list of mods, so it's left out: {1}", side, e.Message);
                }
            return file;
        }

        /// <summary>The file a source is read from, and which of the designs in it.</summary>
        internal static string FileOf(string source, out string want)
        {
            string path = Split(source, out want);
            if (!File.Exists(path) && !Directory.Exists(path))
                throw new UserError("there is no " + source);
            return Directory.Exists(path) ? InFolder(path) : path;
        }

        /// <summary>The file or folder a source names, and which of the designs in it (after a "#", unless a file's own name has it).</summary>
        internal static string Split(string source, out string want)
        {
            string path;
            try
            {
                path = System.IO.Path.GetFullPath(source);
            }
            catch (Exception e) when (e is ArgumentException || e is NotSupportedException || e is PathTooLongException)
            {
                throw new UserError("\"" + source + "\" names no file or folder");
            }
            int at = path.LastIndexOf('#');
            want = null;
            if (File.Exists(path) || Directory.Exists(path) || at <= path.LastIndexOf('\\') || !File.Exists(path.Substring(0, at)) && !Directory.Exists(path.Substring(0, at)))
                return path;
            want = path.Substring(at + 1);
            return path.Substring(0, at);
        }

        void Take(MyObjectBuilder_Definitions defs, World world, string want)
        {
            if (defs?.ShipBlueprints?.Length > 0)
            {
                var bp = defs.ShipBlueprints[0];
                Name = bp.Id.SubtypeId ?? "";
                Names = new[] { Name };
                Kind = "blueprint";
                Blueprint = bp;
                Grids = bp.CubeGrids ?? new[] { bp.CubeGrid };
            }
            else if (defs?.Prefabs?.Length > 0)
            {
                Kind = "prefabs";
                Names = Apart(defs.Prefabs.Select(p => p.Id.SubtypeId));
                var pf = want == null ? defs.Prefabs[0] : defs.Prefabs.Zip(Names, (p, name) => (p, name)).FirstOrDefault(p => p.name == want).p
                    ?? throw new UserError("no prefab " + want + " in " + Path);
                Name = pf.Id.SubtypeId ?? "";
                Grids = pf.CubeGrids ?? new[] { pf.CubeGrid };
            }
            else
            {
                Kind = "world";
                var groups = world.Groups;
                if (groups.Count == 0)
                    throw new UserError(Path + " holds no blueprint, prefab or world with grids");
                Names = Apart(groups.Select(x => x[0].DisplayName));
                var g = want == null ? groups[0] : groups.Zip(Names, (x, name) => (x, name)).FirstOrDefault(x => x.name == want).x ?? groups.FirstOrDefault(x => want.EndsWith(" - " + x[0].DisplayName))
                    ?? throw new UserError("no grids named " + want + " in " + Path);
                Name = g[0].DisplayName ?? "";
                Grids = g;
                At = world.Objects.TakeWhile(o => !(o is MyObjectBuilder_CubeGrid grid && g.Contains(grid))).Count();
                Mods = world.Mods;
            }
            Grids = Grids.Where(g => g != null).ToList();
            if (Blueprint != null)
                return;
            Blueprint = MyObjectBuilderSerializerKeen.CreateNewObject<MyObjectBuilder_ShipBlueprintDefinition>();       // as the game makes one
            Blueprint.Id = new MyDefinitionId(typeof(MyObjectBuilder_ShipBlueprintDefinition), VRage.Utils.MyUtils.StripInvalidChars(Name));
        }

        static List<string> Apart(IEnumerable<string> names)
        {
            var all = new List<string>();
            foreach (string name in names.Select(n => n ?? ""))
                all.Add(Enumerable.Range(1, int.MaxValue).Select(i => i == 1 ? name : name + " (" + i + ")").First(n => !all.Contains(n)));
            return all;
        }

        /// <summary>A world's grids, those joined by mechanical joints together, the biggest of each group first, the biggest group first.</summary>
        static List<List<MyObjectBuilder_CubeGrid>> Groups(IEnumerable<MyObjectBuilder_EntityBase> objects)
        {
            var grids = objects.OfType<MyObjectBuilder_CubeGrid>().ToList();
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
            // (compared by hand: a *.sbc search finds .sbcB5 too)
            var files = Directory.GetFiles(folder).OrderBy(f => f, StringComparer.OrdinalIgnoreCase).ToList();
            string First(string end) => files.FirstOrDefault(f => f.EndsWith(end, StringComparison.OrdinalIgnoreCase));
            return First("_legacy.bin") ?? First(".sbc") ?? First(".sbcB5") ?? throw new UserError("no blueprint in " + folder);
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
                bool read = binary ? MyObjectBuilderSerializerKeen.DeserializePB(data, out ob, out _) : MyObjectBuilderSerializerKeen.DeserializeXML(data, out ob, out _);
                return read ? ob : null;
            }
            catch (Exception) when (binary)
            {
                return null;                                 // another kind of file: a binary one doesn't say what it holds
            }
        }
    }
}
