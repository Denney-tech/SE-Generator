using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.Serialization;
using Sandbox.Game.Gui;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRage;
using VRage.Game;
using VRage.ObjectBuilders.Private;
using VRageMath;

namespace SEGenerator.Building
{
    /// <summary>The steps of a build, each with the blocks that are its own.</summary>
    public enum Stage
    {
        /// <summary>The hull's armour: its surface and its fill.</summary>
        Skin,
        /// <summary>Doors: what parts the rooms.</summary>
        Zoning,
        /// <summary>Conveyors, junctions and sorters.</summary>
        Networks,
        /// <summary>Lights, trim, screens, windows, armour panels and decor.</summary>
        Finish,
        /// <summary>The main grid's other blocks: its machines.</summary>
        Placement,
        /// <summary>Everything on the grids its joints carry.</summary>
        Modules,
        /// <summary>Everything on docked craft.</summary>
        Docked,
    }

    /// <summary>
    /// A design being built: it starts as its source, block for block, and the stages change it. A block itself never changes, so
    /// changing one is putting another in its place, and the source stays as it was read.
    /// </summary>
    public sealed class Build
    {
        public readonly Model Source;
        public readonly string Name;
        /// <summary>Each grid's blocks, in the order they're written: the source's as saved, then those added.</summary>
        public readonly IReadOnlyList<List<Block>> Grids;
        /// <summary>Each grid's terminal groups: a name and a cell of each block (the game saves the one its Center falls on). One is
        /// changed by putting another in its place.</summary>
        public readonly IReadOnlyList<List<MyObjectBuilder_BlockGroup>> Groups;
        readonly HashSet<long> m_ids;
        readonly Random m_random = new Random(1);           // (a request built twice gives the same blueprint)

        public Build(Model source)
        {
            Source = source;
            Name = source.File.Name;
            Grids = source.Grids.Select(g => g.Blocks.ToList()).ToList();
            Groups = source.Grids.Select(g => g.Data.BlockGroups?.ToList() ?? new List<MyObjectBuilder_BlockGroup>()).ToList();
            m_ids = new HashSet<long>(source.Blocks.Select(b => b.Data.EntityId).Concat(source.Grids.Select(g => g.Data.EntityId)));
        }

        public IEnumerable<Block> Blocks => Grids.SelectMany(g => g);
        /// <summary>{a grid's number: its new name}.</summary>
        internal readonly Dictionary<int, string> Names = new Dictionary<int, string>();

        /// <summary>Blocks of other grids that may be built through.</summary>
        internal readonly HashSet<Block> Yields = new HashSet<Block>();

        /// <summary>A grid's number in the file that's written: one with no block left isn't in it.</summary>
        internal int NumberOf(int grid) => Grids.Take(grid).Count(g => g.Count > 0);

        /// <summary>The build read back as a design of the same grid's: read by itself, its main one is its biggest, which a craft may have become.</summary>
        internal Model Main(Model written)
        {
            int main = written.Grids.Count == Grids.Count ? Source.Main.Index : NumberOf(Source.Main.Index);
            return written.Main.Index == main ? written : written.About(main);
        }

        /// <summary>The grids that stand elsewhere than in the source.</summary>
        readonly Dictionary<int, MatrixD> m_worlds = new Dictionary<int, MatrixD>();

        /// <summary>Where a grid stands, as saved.</summary>
        internal MatrixD WorldOf(Grid grid) => m_worlds.TryGetValue(grid.Index, out var world) ? world : Grid.World(grid.Data);
        internal void Stand(Grid grid, MatrixD world) => m_worlds[grid.Index] = world;

        /// <summary>An entity id nothing in the design has.</summary>
        public long NewId()
        {
            var bytes = new byte[8];
            while (true)
            {
                m_random.NextBytes(bytes);
                long id = MyEntityIdentifier.ConstructId(MyEntityIdentifier.ID_OBJECT_TYPE.ENTITY, BitConverter.ToInt64(bytes, 0) & 0xFFFFFFFFFFFFFF);
                if (m_ids.Add(id))
                    return id;
            }
        }

        static readonly HashSet<string> Finish = new HashSet<string>(Style.Clutters) { "exterior lights", "armour panels", "windows" };

        /// <summary>The stage a block belongs to.</summary>
        public Stage StageOf(Block b)
        {
            var root = b.Grid;
            while (root.Parent != null)
                root = root.Parent;
            if (root != Source.Main)
                return Stage.Docked;
            if (b.Grid != Source.Main)
                return Stage.Modules;
            if (Shell.IsArmour(b))
                return b.Subtype.Contains("Panel") ? Stage.Finish : Stage.Skin;             // (a panel is too thin to be hull)
            if (b.IsDoor)
                return Stage.Zoning;
            if (b.Family == "conveyors" || b.Type == "Conveyor" || b.Type == "ConveyorConnector" || b.Type == "ConveyorSorter")
                return Stage.Networks;
            return Finish.Contains(b.Family) ? Stage.Finish : Stage.Placement;
        }

        /// <summary>The build as the game's blueprint: the source's own fields, and a DLC list made from the blocks, as the game makes it.</summary>
        public MyObjectBuilder_ShipBlueprintDefinition ToBlueprint()
        {
            var bp = Copy(Source.File.Blueprint);
            bp.CubeGrid = null;                                          // (the oldest files' single grid)
            bp.CubeGrids = Source.Grids.Select((g, i) =>
            {
                var grid = Copy(g.Data);
                grid.CubeBlocks = Grids[i].Select(b => b.AsSaved).ToList();
                if (Names.TryGetValue(i, out string name))
                    grid.DisplayName = name;
                if (Groups[i].Count > 0)
                    grid.BlockGroups = Groups[i].ToList();
                if (m_worlds.TryGetValue(i, out var world))
                    grid.PositionAndOrientation = new MyPositionAndOrientation(world);
                return grid;
            }).ToArray();
            bp.DLCs = NecessaryDlcs(bp.CubeGrids);
            return bp;
        }

        /// <summary>Takes away the blueprint an earlier build left in a folder: one that's refused leaves nothing that could pass for it.</summary>
        /// <param name="but">A file that stays though it's one of them.</param>
        public static void Clear(string folder, string but = null)
        {
            var files = s_files.Select(name => Path.Combine(folder, name)).Where(f => File.Exists(f) && (but == null || !string.Equals(Path.GetFullPath(f), Path.GetFullPath(but), StringComparison.OrdinalIgnoreCase))).ToList();
            // (all of them or none: one that's in use stops it before the first is gone)
            foreach (string file in files)
                File.Open(file, FileMode.Open, FileAccess.Read, FileShare.None).Dispose();
            files.ForEach(File.Delete);
        }

        /// <summary>Takes away what a build that stopped halfway wrote: as much as can be, the blueprint first.</summary>
        internal static void Discard(string folder)
        {
            foreach (string file in s_files.Select(name => Path.Combine(folder, name)))
                try
                {
                    if (File.Exists(file))
                        File.Delete(file);
                }
                catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
                {
                    Console.Error.WriteLine("{0} isn't of a finished build, and can't be taken away: {1}", file, e.Message);
                }
        }

        // what a build's folder holds
        static readonly string[] s_files = { "bp.sbc", "bp.sbcB5", "mods.json", "edits.json", "manual.json", "zones.json", "source.json", Product.Faults };

        /// <summary>Writes the build as a blueprint's folder, and returns the file. The mods a world lists are kept beside it, as a blueprint can't name them.</summary>
        /// <param name="name">The blueprint's name, or null for its source's.</param>
        public string Save(string folder, string name = null)
        {
            Directory.CreateDirectory(folder);
            string path = Path.Combine(folder, "bp.sbc"), mods = Path.Combine(folder, "mods.json");
            var bp = ToBlueprint();
            bp.CubeGrids = bp.CubeGrids.Where(g => g.CubeBlocks.Count > 0).ToArray();
            if (name != null)
                bp.Id = new VRage.ObjectBuilders.SerializableDefinitionId(bp.Id.TypeId, name);
            var had = File.Exists(mods) ? File.ReadAllBytes(mods) : null;
            if (ModFinder.ListOf(Source.File.Mods, Blocks) is List<string> list)
                Paths.Write(mods, System.Text.Json.JsonSerializer.SerializeToUtf8Bytes(list));
            else
                File.Delete(mods);
            try
            {
                BlueprintFile.Write(bp, path);                          // (last: where it is, its mods are told)
            }
            catch
            {
                // (the blueprint that was there stays, with its own)
                try
                {
                    if (had != null)
                        Paths.Write(mods, had);
                    else
                        File.Delete(mods);
                }
                catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
                {
                    Console.Error.WriteLine("{0} isn't its blueprint's any more, and can't be put back: {1}", mods, e.Message);
                }
                throw;
            }
            return path;
        }

        /// <summary>A copy that shares everything it holds with the original: only fields of its own are set.</summary>
        internal static T Copy<T>(T of) where T : class => (T)Clone(of);

        static readonly Func<object, object> Clone = (Func<object, object>)Delegate.CreateDelegate(typeof(Func<object, object>),
            typeof(object).GetMethod("MemberwiseClone", BindingFlags.Instance | BindingFlags.NonPublic));

        // the game's own list, made when it saves a blueprint
        static readonly Func<MyObjectBuilder_CubeGrid[], string[]> NecessaryDlcs = (Func<MyObjectBuilder_CubeGrid[], string[]>)Delegate.CreateDelegate(
            typeof(Func<MyObjectBuilder_CubeGrid[], string[]>), FormatterServices.GetUninitializedObject(typeof(MyGuiBlueprintScreen_Reworked)),
            typeof(MyGuiBlueprintScreen_Reworked).GetMethod("GetNecessaryDLCs", BindingFlags.Instance | BindingFlags.NonPublic));
    }
}
