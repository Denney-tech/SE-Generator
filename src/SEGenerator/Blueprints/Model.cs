using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Runtime.Serialization;
using Sandbox.Common.ObjectBuilders;
using Sandbox.Definitions;
using Sandbox.Game.Entities;
using Sandbox.Game.Entities.Cube;
using VRage.Game;
using VRageMath;

namespace SEGenerator.Blueprints
{
    /// <summary>A block as saved, upgraded as the game upgrades it on loading, in its grid's cells.</summary>
    public sealed class Block
    {
        public readonly Grid Grid;
        /// <summary>The block's saved data: its settings are read here.</summary>
        public readonly MyObjectBuilder_CubeBlock Data;
        /// <summary>Its definition, or null: neither the game nor a loaded mod has the block, so it takes one cell.</summary>
        public readonly BlockDef Def;
        public readonly string Key;
        public readonly Vector3I Min, Max;
        /// <summary>The cell its definition's Center falls on.</summary>
        public readonly Vector3I Position;
        public readonly MyBlockOrientation Orientation;

        public Block(Grid grid, MyObjectBuilder_CubeBlock data)
        {
            Grid = grid;
            var up = Upgrade(data, out var def);
            Data = up ?? data;
            Def = up == null ? null : BlockDef.Of(def);
            Key = BlockDef.KeyOf(Def?.Game.Id ?? data.GetId());
            Orientation = Data.BlockOrientation;
            Min = Max = Position = Data.Min;
            if (Def == null)
                return;
            MySlimBlock.ComputeMax(Def.Game, Orientation, ref Min, out Max);
            Position = MySlimBlock.ComputePositionInGrid(new MatrixI(Orientation), Def.Game, Min);
        }

        public string Name => (Data as MyObjectBuilder_TerminalBlock)?.CustomName;

        public bool Enabled => (Data as MyObjectBuilder_FunctionalBlock)?.Enabled ?? true;

        /// <summary>A mechanical base's top block (its entity id), or null.</summary>
        public static long? TopOf(MyObjectBuilder_CubeBlock b) => b is MyObjectBuilder_MechanicalConnectionBlock m && m.TopBlockId is long t && t != 0 ? t : (long?)null;

        public IEnumerable<Vector3I> Cells()
        {
            for (int x = Min.X; x <= Max.X; x++)
                for (int y = Min.Y; y <= Max.Y; y++)
                    for (int z = Min.Z; z <= Max.Z; z++)
                        yield return new Vector3I(x, y, z);
        }

        /// <summary>A port of the definition's in the grid's cells and directions.</summary>
        public Port InGrid(Port p)
        {
            var pose = new MatrixI(Orientation);
            var cell = p.Cell;
            Vector3I.TransformNormal(ref cell, ref pose, out var at);
            return new Port(Position + at, Orientation.TransformDirection(p.Direction), p.Small);
        }

        public IEnumerable<Port> Ports => (Def?.Ports ?? new Port[0]).Select(InGrid);
        public IEnumerable<Port> UpgradePorts => (Def?.UpgradePorts ?? new Port[0]).Select(InGrid);

        public override string ToString() => Key + " at " + Min;

        delegate MyObjectBuilder_CubeBlock Upgrader(MyObjectBuilder_CubeBlock block, out MyCubeBlockDefinition definition);

        // the game's own step on loading a grid: an old block's present id, a renamed one's definition, null for one it doesn't know
        static readonly Upgrader Upgrade = (Upgrader)Delegate.CreateDelegate(typeof(Upgrader), FormatterServices.GetUninitializedObject(typeof(MyCubeGrid)),
            typeof(MyCubeGrid).GetMethod("UpgradeCubeBlock", BindingFlags.Instance | BindingFlags.NonPublic));
    }

    public sealed class Grid
    {
        public readonly int Index;
        public readonly MyObjectBuilder_CubeGrid Data;
        public readonly IReadOnlyList<Block> Blocks;
        /// <summary>The block in each cell (the last saved, where two claim one).</summary>
        public readonly Dictionary<Vector3I, Block> Cells = new Dictionary<Vector3I, Block>(Vector3I.Comparer);
        /// <summary>The bounds of its blocks' cells.</summary>
        public readonly Vector3I Min, Max;
        /// <summary>The grid's place in the first grid's axes (metres): where a sub-grid sits as saved.</summary>
        public readonly MatrixD Pose;
        /// <summary>The grid that carries this one, and the joint it hangs on; null for a grid of its own.</summary>
        public Grid Parent { get; internal set; }
        public Block Joint { get; internal set; }
        public readonly List<Grid> Children = new List<Grid>();

        public Grid(int index, MyObjectBuilder_CubeGrid data, MatrixD first)
        {
            Index = index;
            Data = data;
            Pose = World(data) * MatrixD.Invert(first);
            Blocks = data.CubeBlocks.Select(b => new Block(this, b)).ToList();
            foreach (var b in Blocks)
                foreach (var c in b.Cells())
                    Cells[c] = b;
            if (Blocks.Count == 0)
                return;
            Min = Vector3I.MaxValue;
            Max = Vector3I.MinValue;
            foreach (var b in Blocks)
            {
                Min = Vector3I.Min(Min, b.Min);
                Max = Vector3I.Max(Max, b.Max);
            }
        }

        public string Name => Data.DisplayName ?? "";
        public bool Large => Data.GridSizeEnum == MyCubeSize.Large;
        public float CellSize => MyDefinitionManager.Static.GetCubeSize(Data.GridSizeEnum);

        /// <summary>Blocks on this grid and on every grid it carries.</summary>
        public int TreeBlocks => Blocks.Count + Children.Sum(c => c.TreeBlocks);

        internal static MatrixD World(MyObjectBuilder_CubeGrid g)
        {
            var at = g.PositionAndOrientation ?? VRage.MyPositionAndOrientation.Default;
            Vector3 f = at.Forward, u = at.Up;
            if (f.Length() < 0.5f || u.Length() < 0.5f)              // (never saved: a grid at rest)
            {
                f = Vector3.Forward;
                u = Vector3.Up;
            }
            return MatrixD.CreateWorld(at.Position, f, u);
        }
    }

    /// <summary>A design: its grids with every block placed, and which grid carries which.</summary>
    public sealed class Model
    {
        public readonly BlueprintFile File;
        public readonly IReadOnlyList<Grid> Grids;
        /// <summary>The design's own grid: the root of the biggest tree, counting what its joints carry, so a trailer or a docked
        /// craft never outranks it.</summary>
        public readonly Grid Main;

        Model(BlueprintFile file)
        {
            File = file;
            if (file.Grids.Count == 0)
                throw new UserError(file.Path + " holds no grid");
            var first = Grid.World(file.Grids[0]);
            Grids = file.Grids.Select((g, i) => new Grid(i, g, first)).ToList();
            var byId = new Dictionary<long, Block>();
            foreach (var b in Blocks)
                if (b.Data.EntityId != 0)
                    byId[b.Data.EntityId] = b;
            foreach (var b in Blocks)
                if (Block.TopOf(b.Data) is long id && byId.TryGetValue(id, out var top) && top.Grid != b.Grid && top.Grid.Parent == null && !Carries(top.Grid, b.Grid))
                {
                    top.Grid.Parent = b.Grid;
                    top.Grid.Joint = b;
                    b.Grid.Children.Add(top.Grid);
                }
            Main = Grids.Where(g => g.Parent == null).OrderByDescending(g => g.TreeBlocks).First();
        }

        /// <summary>Mods the design's world lists that aren't installed, so their blocks and changes aren't seen.</summary>
        public IReadOnlyList<string> MissingMods { get; private set; }

        public IEnumerable<Block> Blocks => Grids.SelectMany(g => g.Blocks);

        /// <summary>Blocks neither the game nor a loaded mod has: {block: how many}.</summary>
        public Dictionary<string, int> Unknown => Blocks.Where(b => b.Def == null).GroupBy(b => b.Key).ToDictionary(g => g.Key, g => g.Count());

        /// <summary>Reads a design (Paths.Find), with the mods it needs loaded into the game.</summary>
        public static Model Read(string source)
        {
            string path = Paths.Find(source);
            var t = System.Diagnostics.Stopwatch.StartNew();
            if (Game.Blocks == null)                       // (the game must be up before it can read)
                Game.Use(new string[0]);
            Trace(t, "engine");
            var file = BlueprintFile.Read(path);
            Trace(t, "file");
            var mods = ModFinder.For(file, out var missing);
            Trace(t, "mods found");
            Game.Use(mods);
            Trace(t, "mods loaded");
            var m = new Model(file) { MissingMods = missing };
            Trace(t, "model");
            return m;
        }

        static void Trace(System.Diagnostics.Stopwatch t, string step)
        {
            if (SEOffline.Engine.Trace)
                Console.Error.WriteLine("[time] {0}: {1} ms", step, t.ElapsedMilliseconds);
            t.Restart();
        }

        /// <summary>Whether grid a already carries grid g: two grids whose joints each hold the other, as some designs save.</summary>
        static bool Carries(Grid a, Grid g)
        {
            for (; g != null; g = g.Parent)
                if (g == a)
                    return true;
            return false;
        }
    }
}
