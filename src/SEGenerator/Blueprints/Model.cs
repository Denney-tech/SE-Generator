using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Runtime.Serialization;
using System.Text.RegularExpressions;
using Sandbox.Common.ObjectBuilders;
using Sandbox.Definitions;
using Sandbox.Game.Entities;
using Sandbox.Game.Entities.Cube;
using VRage.Game;
using VRage.Game.ObjectBuilders.ComponentSystem;
using VRageMath;

namespace SEGenerator.Blueprints
{
    /// <summary>A block as saved, upgraded as the game upgrades it on loading, in its grid's cells.</summary>
    public sealed class Block
    {
        public readonly Grid Grid;
        /// <summary>The block's saved data: its settings are read here.</summary>
        public readonly MyObjectBuilder_CubeBlock Data;
        /// <summary>... as the file has it: Data is what the game makes of an old block, and it does that again on every load.</summary>
        public readonly MyObjectBuilder_CubeBlock AsSaved;
        /// <summary>Its definition, or null: neither the game nor a loaded mod has the block, so it takes one cell.</summary>
        public readonly BlockDef Def;
        public readonly string Key;
        public readonly Vector3I Min, Max;
        /// <summary>The cell its definition's Center falls on.</summary>
        public readonly Vector3I Position;
        public readonly MyBlockOrientation Orientation;
        /// <summary>How it was put in place by hand, or null. A build leaves such a block where and as it is.</summary>
        public string Hand { get; internal set; }
        /// <summary>The block this one was before it was changed, or null: the first of them.</summary>
        internal Block Origin { get; set; }

        public Block(Grid grid, MyObjectBuilder_CubeBlock data)
        {
            Grid = grid;
            AsSaved = data;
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

        /// <summary>The two halves of its key.</summary>
        public string Type => Key.Substring(0, Key.IndexOf('/'));
        public string Subtype => Key.Substring(Key.IndexOf('/') + 1);

        public string Name => (Data as MyObjectBuilder_TerminalBlock)?.CustomName;

        /// <summary>The name its builder gave it, or null: not the block's own, which the game numbers.</summary>
        public string OwnName
        {
            get
            {
                string name = Name?.Trim(), usual = Def?.Game.DisplayNameText?.Trim();
                return string.IsNullOrEmpty(name) || !string.IsNullOrEmpty(usual) && Regex.Replace(name, @"\s*\d+$", "").Equals(usual, StringComparison.OrdinalIgnoreCase) ? null : name;
            }
        }

        /// <summary>What it's for.</summary>
        public BlockUse Use => Def?.Use ?? Library.Of(null, Key);
        public string Family => Use.Family;

        /// <summary>Everything its inventories hold.</summary>
        public IEnumerable<MyObjectBuilder_InventoryItem> Items => Saved.Of<MyObjectBuilder_InventoryBase>(Data).SelectMany(Saved.Items).Where(i => i.PhysicalContent != null);

        /// <summary>Its middle, in cells.</summary>
        public Vector3 Centre => new Vector3(Min + Max) / 2f;
        public Vector3I Extent => Max - Min + 1;
        /// <summary>Its middle in the first grid's axes (metres), and how far it reaches from there: half its longest side.</summary>
        public Vector3D World => Vector3D.Transform(new Vector3D(Centre) * Grid.CellSize, Grid.Pose);
        public double Reach => 0.5 * Extent.AbsMax() * Grid.CellSize;

        /// <summary>A direction of the block's own as one of its grid's, and the other way round.</summary>
        public Base6Directions.Direction ToGrid(Base6Directions.Direction own) => Orientation.TransformDirection(own);
        public Base6Directions.Direction ToOwn(Base6Directions.Direction grid) => Orientation.TransformDirectionInverse(grid);

        /// <summary>Whether it holds air as a whole, true or false, or by the face (null). A block built too little holds none.</summary>
        public bool? Airtight => Def == null ? null : AirtightAsBuilt(Def.Game, Data.BuildPercent);

        /// <summary>Whether a face in one of its cells holds air, a door closed. A door nobody defines does.</summary>
        public bool Seals(Vector3I cell, Base6Directions.Direction face)
        {
            if (Def == null)
                return IsDoor;
            if (Airtight is bool whole)
                return whole;
            return Def.Seals(FromCentre(cell), ToOwn(face));
        }

        /// <summary>Whether its definition seals a face with a door open too. A cell with no marks opens at its front and back.</summary>
        public bool AlwaysSeals(Vector3I cell, Base6Directions.Direction face)
        {
            if (Def?.Game.IsCubePressurized != null && Def.Game.IsCubePressurized.TryGetValue(FromCentre(cell) + Def.Game.Center, out var faces)
                && faces.Values.Any(m => m != MyCubeBlockDefinition.MyCubePressurizationMark.NotPressurized))
                return faces[Base6Directions.GetIntVector(ToOwn(face))] == MyCubeBlockDefinition.MyCubePressurizationMark.PressurizedAlways;
            return Base6Directions.GetAxis(ToOwn(face)) != Base6Directions.Axis.ForwardBackward;
        }

        /// <summary>The cell whose air an air vent works; null for one that works none.</summary>
        public Vector3I? VentsAt => Def?.Vents is Vector3I own ? InGrid(new Port(own, Base6Directions.Direction.Forward, false)).Cell : (Vector3I?)null;

        /// <summary>One of its cells from the one its definition's Center falls on, in its own axes.</summary>
        Vector3I FromCentre(Vector3I cell)
        {
            var from = cell - Position;
            var pose = new MatrixI(ToOwn(Base6Directions.Direction.Forward), ToOwn(Base6Directions.Direction.Up));   // (the grid's axes in its own)
            Vector3I.TransformNormal(ref from, ref pose, out var own);
            return own;
        }

        /// <summary>A seat that flies the design.</summary>
        public bool IsHelm => Type == "Cockpit" && (Def?.Game as MyCockpitDefinition)?.EnableShipControl == true;

        public bool IsDoor => Doors.Contains(Type);

        static readonly HashSet<string> Doors = new HashSet<string> { "Door", "AdvancedDoor", "AirtightSlideDoor", "AirtightHangarDoor" };

        // the game's own rule, which a half-built block fails
        static readonly Func<MyCubeBlockDefinition, float, bool?> AirtightAsBuilt = (Func<MyCubeBlockDefinition, float, bool?>)Delegate.CreateDelegate(
            typeof(Func<MyCubeBlockDefinition, float, bool?>), typeof(Sandbox.Game.GameSystems.MyGridGasSystem).GetMethod("IsAirtightFromDefinition", BindingFlags.Static | BindingFlags.NonPublic));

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

        /// <summary>The cells its flames reach into at full thrust, its own left out: none but a thruster's.</summary>
        public IEnumerable<Vector3I> FlameCells
        {
            get
            {
                Vector3I min = Min, max = Max;
                return (Def?.Flames ?? new Flame[0]).SelectMany(f => f.Reach(Centre, Orientation)).Distinct(Vector3I.Comparer).Where(c => !c.IsInsideInclusiveEnd(min, max));
            }
        }

        /// <summary>Whether its flames burn a block of its grid at full thrust.</summary>
        public bool Burns(Block b) => b != this && Def?.Flames.Count > 0 && Def.Flames.Any(f => f.Burns(this, b));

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

        /// <summary>This grid and every grid it carries, in turn.</summary>
        public IEnumerable<Grid> Tree => new[] { this }.Concat(Children.SelectMany(c => c.Tree));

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

    /// <summary>Some of a hull's length, from a slice to another.</summary>
    public readonly struct Stations
    {
        public readonly int Axis, From, To;

        public Stations(int axis, int from, int to)
        {
            Axis = axis;
            From = Math.Min(from, to);
            To = Math.Max(from, to);
        }

        public bool Contains(Vector3I c) => c[Axis] >= From && c[Axis] <= To;
    }

    /// <summary>Cells put into a design's main grid at a slice of it: what lay ahead of that moved on.</summary>
    public readonly struct Inserted
    {
        /// <summary>0 X, 1 Y, 2 Z; and which way along it is ahead.</summary>
        public readonly int Axis, Sign;
        /// <summary>The slice, and how many cells there are after it.</summary>
        public readonly int At, By;
        /// <summary>The stations of the hull that took them, where not all did.</summary>
        public readonly Stations? Within;

        /// <summary>{a column of cells along the axis, its cell at 0: the slice it was cut after}, where that isn't At; null for a flat cut.</summary>
        public readonly IReadOnlyDictionary<Vector3I, int> Notches;

        public Inserted(int axis, int sign, int at, int by, Stations? within = null, IReadOnlyDictionary<Vector3I, int> notches = null)
        {
            Notches = notches;
            Within = within;
            Axis = axis;
            Sign = sign;
            At = at;
            By = by;
        }

        /// <summary>Where a slice is now; where it was, if only a part of the hull moved.</summary>
        public int Moved(int station) => Within == null && (station - At) * Sign > 0 ? station + Sign * By : station;

        /// <summary>The slice a cell's column was cut after.</summary>
        public int AtOf(Vector3I c)
        {
            c[Axis] = 0;
            return Notches != null && Notches.TryGetValue(c, out int at) ? at : At;
        }

        public Vector3I Moved(Vector3I c)
        {
            if (Within?.Contains(c) != false && (c[Axis] - AtOf(c)) * Sign > 0)
                c[Axis] += Sign * By;
            return c;
        }

        /// <summary>Where some cells are now, with those put in between two of them.</summary>
        public HashSet<Vector3I> Moved(IEnumerable<Vector3I> cells)
        {
            var were = new HashSet<Vector3I>(cells, Vector3I.Comparer);
            var now = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var c in were)
            {
                now.Add(Moved(c));
                var next = c;
                next[Axis] += Sign;
                for (int i = 1; i <= By && c[Axis] == AtOf(c) && Within?.Contains(c) != false && were.Contains(next); i++)
                {
                    var put = c;
                    put[Axis] += Sign * i;
                    now.Add(put);
                }
            }
            return now;
        }
    }

    /// <summary>A design: its grids with every block placed, and which grid carries which.</summary>
    public sealed class Model
    {
        /// <summary>The name it was asked for by (Paths.Find).</summary>
        public string Source { get; private set; }
        public readonly BlueprintFile File;
        public readonly IReadOnlyList<Grid> Grids;
        /// <summary>The design's own grid: the root of the biggest tree, counting what its joints carry, so a trailer or a docked
        /// craft never outranks it.</summary>
        public readonly Grid Main;

        /// <summary>Its blocks by their entity ids.</summary>
        public readonly Dictionary<long, Block> ById = new Dictionary<long, Block>();

        readonly int? m_main;                          // it's looked at as this grid's

        Model(BlueprintFile file, int? main = null)
        {
            File = file;
            m_main = main;
            if (file.Grids.Count == 0)
                throw new UserError(file.Path + " holds no grid");
            var first = Grid.World(file.Grids[0]);
            Grids = file.Grids.Select((g, i) => new Grid(i, g, first)).ToList();
            var byId = ById;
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
            Main = main is int its ? Grids[its] : Grids.Where(g => g.Parent == null).OrderByDescending(g => g.TreeBlocks).First();
        }

        /// <summary>Mods the design's world lists that aren't installed, so their blocks and changes aren't seen.</summary>
        public IReadOnlyList<string> MissingMods { get; private set; }

        /// <summary>What was put into its hull since it was read, in turn: what's said of the source's cells holds for where they are now.</summary>
        public IReadOnlyList<Inserted> Inserted { get; private set; } = new Inserted[0];

        /// <summary>What parts put into its hull are for.</summary>
        public IReadOnlyList<(string label, HashSet<Vector3I> cells)> Zoned { get; internal set; } = new (string, HashSet<Vector3I>)[0];
        /// <summary>Its zones were painted anew since it was read: Zoned has them all.</summary>
        internal bool IsRepainted { get; set; }
        /// <summary>The zones painted on its other grids, where that was changed since it was read; else null.</summary>
        internal IReadOnlyList<KeyValuePair<(int grid, Vector3I cell), string>> ZonedElsewhere { get; set; }

        public IEnumerable<Block> Blocks => Grids.SelectMany(g => g.Blocks);

        /// <summary>Blocks neither the game nor a loaded mod has: {block: how many}.</summary>
        public Dictionary<string, int> Unknown => Blocks.Where(b => b.Def == null).GroupBy(b => b.Key).ToDictionary(g => g.Key, g => g.Count());

        /// <summary>Reads a design (Paths.Find), with the mods it needs loaded into the game.</summary>
        /// <param name="others">Designs to be read beside it: with the mods they need, too.</param>
        public static Model Read(string source, IEnumerable<string> others = null)
        {
            string path = Paths.Find(source);
            var t = System.Diagnostics.Stopwatch.StartNew();
            if (Game.Blocks == null)                       // (the game must be up before it can read)
                Game.Use(new string[0]);
            Trace(t, "engine");
            var file = BlueprintFile.Read(path);
            Trace(t, "file");
            var mods = ModFinder.For(file, others, out var missing);
            Trace(t, "mods found");
            Game.Use(mods);
            Trace(t, "mods loaded");
            var m = new Model(file) { Source = source, MissingMods = missing };
            Trace(t, "model");
            return m;
        }

        /// <summary>Reads another design beside one that's being built, with the mods that one has loaded: the game holds one set at a time.</summary>
        internal static Model Beside(string source) => new Model(BlueprintFile.Read(Paths.Find(source))) { Source = source };

        /// <summary>A build as it stands, with the mods its source has loaded.</summary>
        internal static Model Of(Building.Build build)
        {
            var from = build.Source;
            var m = new Model(BlueprintFile.Of(from.File, build.ToBlueprint()), from.m_main) { Source = from.Source, MissingMods = from.MissingMods, Inserted = from.Inserted, Zoned = from.Zoned, IsRepainted = from.IsRepainted, ZonedElsewhere = from.ZonedElsewhere };
            foreach (var g in m.Grids)
                Mark(g, build.Grids[g.Index]);
            return m;
        }

        /// <summary>The design as one of its docked craft's, with nothing said of it: the others stand beside it.</summary>
        internal Model About(int grid)
        {
            var m = new Model(File, grid) { MissingMods = MissingMods };
            foreach (var g in m.Grids)
                Mark(g, Grids[g.Index].Blocks);
            return m;
        }

        /// <summary>This design with the blocks another has, where that came of it by changes that put no cells in the hull.</summary>
        internal Model With(Model changed)
        {
            var m = new Model(changed.File, Main.Index) { Source = Source, MissingMods = MissingMods, Inserted = Inserted, Zoned = Zoned, IsRepainted = IsRepainted, ZonedElsewhere = ZonedElsewhere };
            foreach (var g in m.Grids)
                Mark(g, changed.Grids[g.Index].Blocks);
            return m;
        }

        /// <summary>Marks a grid's first blocks as those they came from are.</summary>
        internal static void Mark(Grid g, IReadOnlyList<Block> from)
        {
            for (int i = 0; i < from.Count; i++)
                g.Blocks[i].Hand = from[i].Hand;
        }

        /// <summary>A design made of another by putting cells in its hull.</summary>
        internal static Model Of(Model source, MyObjectBuilder_ShipBlueprintDefinition blueprint, Inserted inserted) => new Model(BlueprintFile.Of(source.File, blueprint), source.m_main)
        {
            Source = source.Source, MissingMods = source.MissingMods, Inserted = source.Inserted.Append(inserted).ToList(), Zoned = source.Zoned.Select(z => (z.label, inserted.Moved(z.cells))).ToList(), IsRepainted = source.IsRepainted,
            ZonedElsewhere = source.ZonedElsewhere,
        };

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
