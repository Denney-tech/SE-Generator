using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Definitions;
using Sandbox.Game.Entities;
using Sandbox.Game.GameSystems;
using Sandbox.Game.GameSystems.Conveyors;
using SEOffline;
using VRage.Game;
using VRage.Game.Components;
using VRage.Game.Components.Interfaces;
using VRage.Game.Entity.UseObject;
using VRage.Game.Models;
using VRage.Game.ObjectBuilders.ComponentSystem;
using VRageMath;

namespace SEGenerator.Blueprints
{
    /// <summary>A face of a block's cell where something joins: the cell from the block's Center, both in the block's own axes.</summary>
    public readonly struct Port
    {
        public readonly Vector3I Cell;
        public readonly Base6Directions.Direction Direction;
        public readonly bool Small;

        public Port(Vector3I cell, Base6Directions.Direction direction, bool small)
        {
            Cell = cell;
            Direction = direction;
            Small = small;
        }
    }

    /// <summary>
    /// A block as the game defines it, with what only a placed block tells (asked once, of a live block alone on a grid).
    /// </summary>
    public sealed class BlockDef
    {
        static readonly Dictionary<MyDefinitionId, BlockDef> s_known = new Dictionary<MyDefinitionId, BlockDef>(MyDefinitionId.Comparer);

        public readonly MyCubeBlockDefinition Game;
        public readonly string Key;
        /// <summary>Where conveyors join: a machine's ports, a tube's two ends.</summary>
        public readonly IReadOnlyList<Port> Ports = new Port[0];
        /// <summary>Where upgrade modules join.</summary>
        public readonly IReadOnlyList<Port> UpgradePorts = new Port[0];
        // the faces that hold air, a door closed: {cell from the block's Center: a bit per direction}
        readonly Dictionary<Vector3I, int> m_seals = new Dictionary<Vector3I, int>(Vector3I.Comparer);
        BlockUse m_use;
        /// <summary>What it's for: looked up on asking, as reading a design doesn't need the generator's own catalogue.</summary>
        public BlockUse Use => m_use ?? (m_use = Library.Of(Game, Key));
        /// <summary>The faces a character uses it from, in its own directions: where its model has something to use, but for its conveyor
        /// ports (they open its inventory too).</summary>
        public readonly IReadOnlyList<Base6Directions.Direction> UseFaces = new Base6Directions.Direction[0];
        /// <summary>What a character reaches for to use it, in metres from its middle in its own axes, and from how far; its conveyor ports where it has nothing else.</summary>
        public readonly IReadOnlyList<(Vector3D at, double range)> UsePoints = new (Vector3D, double)[0];
        /// <summary>It's used from its own space only, as a medical room is.</summary>
        public readonly bool UsedInside;
        /// <summary>The m3 its inventories hold, in a world that doesn't enlarge them.</summary>
        public readonly double Holds;
        /// <summary>The side it's made to stand on: the one the game builds it onto unless it's turned (its default mount point); null where the game names none, or several.</summary>
        public Base6Directions.Direction? Base => m_base.Value;
        readonly Lazy<Base6Directions.Direction?> m_base;
        /// <summary>It can hold items.</summary>
        public readonly bool HasInventory;
        /// <summary>The cell an air vent takes its air from and gives it to, as a port's; null for one that does neither.</summary>
        public readonly Vector3I? Vents;
        /// <summary>Its side that works in the sun, or null.</summary>
        public readonly SunPanel Panel;
        /// <summary>What its flames burn at full thrust, a thruster.</summary>
        public readonly IReadOnlyList<Flame> Flames = new Flame[0];
        readonly Dictionary<(MyBlockOrientation, int), Mirrored?> m_mirrored = new Dictionary<(MyBlockOrientation, int), Mirrored?>();
        /// <summary>Why the live block couldn't be asked, or null.</summary>
        public readonly string Fault;

        BlockDef(MyCubeBlockDefinition game)
        {
            Game = game;
            Key = KeyOf(game.Id);
            m_base = new Lazy<Base6Directions.Direction?>(() => game.MountPoints?.Where(p => p.Default && p.Enabled).Select(p => p.Normal).Distinct().ToList() is List<Vector3I> on && on.Count == 1 ? Base6Directions.GetDirection(on[0]) : (Base6Directions.Direction?)null);
            try
            {
                var grid = GridScene.Single(game);
                try
                {
                    var block = grid.CubeBlocks.First();
                    Port From(ConveyorLinePosition p, bool small) => new Port(p.LocalGridPosition - block.Position, p.Direction, small);
                    bool Small(MyConveyorLine line) => line != null && line.Type == MyObjectBuilder_ConveyorLine.LineType.SMALL_LINE;
                    HasInventory = block.FatBlock?.HasInventory == true;
                    if (HasInventory)
                        Holds = Enumerable.Range(0, block.FatBlock.InventoryCount).Sum(i => (double)(block.FatBlock.GetInventoryBase(i)?.MaxVolume ?? 0)) / Sandbox.Game.World.MySession.Static.BlocksInventorySizeMultiplier;
                    // a machine's conveyors are the block's own or a component's (the farms'), as MyCubeGridSystems registers them
                    var machine = block.FatBlock as IMyConveyorEndpointBlock;
                    if (machine == null)
                        block.FatBlock?.Components.TryGet(out machine);
                    if (machine?.ConveyorEndpoint != null)
                        Ports = Enumerable.Range(0, machine.ConveyorEndpoint.GetLineCount())
                            .Select(i => From(machine.ConveyorEndpoint.GetPosition(i), Small(machine.ConveyorEndpoint.GetConveyorLine(i)))).ToList();
                    else if (block.FatBlock is IMyConveyorSegmentBlock tube && tube.ConveyorSegment?.ConveyorLine != null)
                        Ports = new[] { tube.ConveyorSegment.ConnectingPosition1, tube.ConveyorSegment.ConnectingPosition2 }
                            .Select(p => From(p.GetConnectingPosition(), Small(tube.ConveyorSegment.ConveyorLine))).ToList();   // (kept on the neighbours' side)
                    for (var it = new Vector3I_RangeIterator(ref block.Min, ref block.Max); it.IsValid(); it.MoveNext())
                        m_seals[it.Current - block.Position] = Base6Directions.EnumDirections
                            .Where(d => MyGridGasSystem.IsAirtightBlock(block, it.Current, Base6Directions.GetVector(d))).Aggregate(0, (bits, d) => bits | 1 << (int)d);
                    Panel = SunPanel.Of(block.FatBlock);
                    if (block.FatBlock is MyThrust engine)
                        Flames = Flame.Of(engine);
                    if (game is MyAirVentDefinition && !string.IsNullOrEmpty(game.Model) && MyModels.GetModelOnlyDummies(game.Model).Dummies.TryGetValue("vent_001", out var vent))     // (as MyAirVent finds its room)
                        Vents = grid.WorldToGridInteger((MatrixD.Normalize(vent.Matrix) * block.FatBlock.WorldMatrix).Translation) - block.Position;
                    UseFaces = FacesUsed(block.FatBlock, out UsedInside, out UsePoints);
                    if (block.FatBlock != null && !string.IsNullOrEmpty(game.Model))
                        UpgradePorts = MyMultilineConveyorEndpoint.GetLinePositions(block.FatBlock, "detector_upgrade")
                            .Select(p => new Port(p.LocalGridPosition, p.Direction, false)).ToList();
                }
                finally
                {
                    GridScene.Close(grid);
                }
            }
            catch (Exception e)
            {
                while (e.InnerException != null)
                    e = e.InnerException;
                Fault = e.GetType().Name + ": " + e.Message;
            }
        }

        IReadOnlyList<MyObjectBuilder_ComponentContainer.ComponentData> m_parts;

        /// <summary>The parts (inventories, screens, what turns) the game saves with one newly built.</summary>
        IReadOnlyList<MyObjectBuilder_ComponentContainer.ComponentData> Parts
        {
            get
            {
                if (m_parts != null)
                    return m_parts;
                if (Fault != null)
                    return m_parts = new MyObjectBuilder_ComponentContainer.ComponentData[0];
                var grid = GridScene.Single(Game);
                try
                {
                    return m_parts = grid.CubeBlocks.First().GetObjectBuilder().ComponentContainer?.Components?.ToList() ?? new List<MyObjectBuilder_ComponentContainer.ComponentData>();
                }
                finally
                {
                    GridScene.Close(grid);
                }
            }
        }

        /// <summary>A block's saved parts for another definition of its type: one only the old block has stops the game loading the new, and
        /// one only the new has isn't made unless it's saved.</summary>
        internal static MyObjectBuilder_ComponentContainer PartsFor(MyObjectBuilder_ComponentContainer saved, BlockDef was, BlockDef now)
        {
            if (saved?.Components == null || was == null || was == now)
                return saved;
            // (as MyComponentContainer.Deserialize finds them: by kind, and by name where a block has several of one)
            string Named(MyObjectBuilder_ComponentContainer.ComponentData p) => p.Component == null ? null
                : p.Component.TypeId + (typeof(IMySubtypedComponent).IsAssignableFrom(MyComponentFactory.Static.TryGetCreatedInstanceType(p.Component.TypeId)) ? "/" + p.Component.SubtypeName : "");
            bool Has(IEnumerable<MyObjectBuilder_ComponentContainer.ComponentData> all, MyObjectBuilder_ComponentContainer.ComponentData p) => all.Any(o => Named(o) == Named(p));
            return new MyObjectBuilder_ComponentContainer
            {
                Components = saved.Components.Where(p => Has(now.Parts, p) || !Has(was.Parts, p)).Concat(now.Parts.Where(p => !Has(saved.Components, p))).ToList(),
            };
        }

        static List<Base6Directions.Direction> FacesUsed(MyCubeBlock block, out bool inside, out IReadOnlyList<(Vector3D, double)> reached)
        {
            const double OnFace = 0.7;                          // of the way from the middle to the face; deeper, it's used from the block's own space
            var points = new List<IMyUseObject>();
            var uses = block?.Components.Get<MyUseObjectsComponentBase>();
            uses?.LoadDetectorsFromModel();                     // (the game does only on a grid with physics)
            uses?.GetInteractiveObjects(points);
            var faces = new List<Base6Directions.Direction>();
            var all = points.ToList();
            points.RemoveAll(p => p.Dummy == null || p.Dummy.Name.IndexOf("conveyor", StringComparison.OrdinalIgnoreCase) >= 0);
            reached = (points.Count > 0 ? points : all).Select(p => (Vector3D.Transform(p.ActivationMatrix.Translation, block.PositionComp.WorldMatrixInvScaled),
                Math.Min(MyConstants.DEFAULT_INTERACTIVE_DISTANCE, (double)p.InteractiveDistance))).ToList();
            foreach (var p in points)
            {
                var half = new Vector3(block.BlockDefinition.Size) * block.CubeGrid.GridSize / 2;
                var at = (Vector3)Vector3D.Transform(p.ActivationMatrix.Translation, block.PositionComp.WorldMatrixInvScaled) / half;
                if (at.AbsMax() >= OnFace)
                    faces.Add(Base6Directions.GetClosestDirection(at));
            }
            inside = points.Count > 0 && faces.Count == 0;
            return faces.Distinct().OrderBy(f => f).ToList();
        }

        /// <summary>Whether a face holds air, a door closed: the cell from the block's Center, both in the block's own axes.</summary>
        public bool Seals(Vector3I cell, Base6Directions.Direction face) => m_seals.TryGetValue(cell, out int bits) && (bits >> (int)face & 1) != 0;

        /// <summary>The block symmetry mode places across a plane normal to an axis (0 X, 1 Y, 2 Z), or null.</summary>
        public Mirrored? Across(int axis, MyBlockOrientation orientation)
        {
            lock (m_mirrored)
            {
                if (!m_mirrored.TryGetValue((orientation, axis), out var m))
                    m_mirrored[(orientation, axis)] = m = Mirrored.Ask(this, orientation, axis);
                return m;
            }
        }

        /// <summary>A block of the loaded game or its mods by its key, or null.</summary>
        public static BlockDef Find(string key) => MyDefinitionId.TryParse("MyObjectBuilder_" + key, out var id) && MyDefinitionManager.Static.TryGetCubeBlockDefinition(id, out var game) ? Of(game) : null;

        public static BlockDef Of(MyCubeBlockDefinition game)
        {
            if (game == null)
                return null;
            lock (s_known)
            {
                if (!s_known.TryGetValue(game.Id, out var d))
                    s_known[game.Id] = d = new BlockDef(game);
                return d;
            }
        }

        public static string KeyOf(MyDefinitionId id) => id.TypeId.ToString().Replace("MyObjectBuilder_", "") + "/" + id.SubtypeName;

        /// <summary>The definitions were loaded anew.</summary>
        internal static void Forget()
        {
            lock (s_known)
                s_known.Clear();
            Library.Forget();
            Bodies.Forget();
            ArmourShapes.Forget();
            Mates.Forget();
            Looks.Forget();
        }
    }
}
