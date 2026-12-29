using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Common.ObjectBuilders;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRage.Game;
using VRage.ObjectBuilders.Private;
using VRageMath;

namespace SEGenerator.Building
{
    /// <summary>A grid being altered: what stands in each cell, what mustn't be built on, and every change with its way back.</summary>
    public sealed class Site
    {
        public readonly Build Build;
        public readonly Grid Grid;
        /// <summary>The block in each cell (the last, where two claim one).</summary>
        public readonly Dictionary<Vector3I, Block> Cells;
        /// <summary>The cells blocks of the design's other grids reach into, as saved: what its joints carry, docked craft, a carrier.</summary>
        public readonly HashSet<Vector3I> Others;
        // the thrusters whose flames reach into a cell
        readonly Dictionary<Vector3I, List<Block>> m_flames = new Dictionary<Vector3I, List<Block>>(Vector3I.Comparer);
        // the blocks beneath another in one cell
        readonly Dictionary<Vector3I, List<Block>> m_beneath = new Dictionary<Vector3I, List<Block>>(Vector3I.Comparer);
        readonly Stack<Action> m_back = new Stack<Action>();

        public Site(Build build, Grid grid)
        {
            Build = build;
            Grid = grid;
            Cells = new Dictionary<Vector3I, Block>(Vector3I.Comparer);
            foreach (var b in Blocks)
                Stand(b);
            Others = Reached(build, grid);
        }

        /// <summary>What its blocks weigh, empty.</summary>
        internal double Mass { get; private set; }

        /// <summary>Another number after every change, those undone too.</summary>
        internal int Version { get; private set; }

        public IReadOnlyList<Block> Blocks => Build.Grids[Grid.Index];

        /// <summary>No block of any grid stands in a cell.</summary>
        public bool IsFree(Vector3I c) => !Cells.ContainsKey(c) && !Others.Contains(c);

        /// <summary>The thrusters of the grid whose flames reach into a cell: what stands there may be burnt, or clear of them.</summary>
        public IReadOnlyList<Block> FlamesIn(Vector3I c) => m_flames.TryGetValue(c, out var engines) ? engines : (IReadOnlyList<Block>)new Block[0];

        /// <summary>
        /// A block like another, for a place on this grid: its settings, colour and name, whole, with an id of its own. It carries
        /// nothing and is joined to nothing, as a rotor's top or a docked craft stays the other's.
        /// </summary>
        /// <param name="plain">Only its colour, skin and owner are the other's.</param>
        public Block Like(Block like, BlockDef def, Vector3I min, MyBlockOrientation orientation, bool plain = false)
        {
            var id = def.Game.Id;
            var data = (MyObjectBuilder_CubeBlock)like.Data.Clone();
            if (plain || id.TypeId != data.TypeId)
            {
                var other = MyObjectBuilder_CubeBlock.Upgrade(data, id.TypeId, id.SubtypeName);     // (what any two kinds share)
                if (!plain && other is MyObjectBuilder_TerminalBlock named && like.OwnName != null)
                    named.CustomName = like.OwnName;
                other.ComponentContainer = null;                    // (one kind's inventory isn't another's)
                data = other;
            }
            else
            {
                data.SubtypeName = id.SubtypeName;
                data.ComponentContainer = BlockDef.PartsFor(data.ComponentContainer, like.Def, def);
            }
            data.Min = min;
            data.BlockOrientation = orientation;
            data.EntityId = id.TypeId == typeof(MyObjectBuilder_CubeBlock) ? 0 : Build.NewId();     // (the game saves none for armour)
            data.Name = null;
            data.IntegrityPercent = data.BuildPercent = 1;
            data.DeformationRatio = 0;
            data.ConstructionStockpile = null;
            data.SubBlocks = null;
            data.MultiBlockId = 0;
            data.MultiBlockDefinition = null;
            data.MultiBlockIndex = -1;
            if (data is MyObjectBuilder_MechanicalConnectionBlock joint)
            {
                joint.TopBlockId = null;
                joint.MasterToSlaveTransform = null;
                joint.IsWelded = false;
            }
            if (data is MyObjectBuilder_MotorBase motor)
                motor.RotorEntityId = motor.WeldedEntityId = null;
            if (data is MyObjectBuilder_AttachableTopBlockBase top)
                top.ParentEntityId = 0;
            if (data is MyObjectBuilder_ShipConnector dock)
            {
                dock.Connected = false;
                dock.ConnectedEntityId = 0;
                dock.MasterToSlaveTransform = null;
                dock.MasterToSlaveGrid = null;
                dock.IsMaster = null;
            }
            return new Block(Grid, data);
        }

        /// <summary>A block in another look, with all that's its own: its id, settings, name and what it holds.</summary>
        /// <param name="bare">Without its armour skin.</param>
        internal Block Restyled(Block b, BlockDef def, Vector3I min, MyBlockOrientation orientation, bool bare = false)
        {
            var data = Build.Copy(b.Data);
            if (def != null && def != b.Def)
            {
                data.SubtypeName = def.Game.Id.SubtypeName;
                data.ComponentContainer = BlockDef.PartsFor(data.ComponentContainer, b.Def, def);
            }
            data.Min = min;
            data.BlockOrientation = orientation;
            if (bare)
                data.SkinSubtypeId = null;
            return new Block(Grid, data) { Hand = b.Hand, Origin = b.Origin ?? b };
        }

        /// <summary>A block for trying a place with: quick to make, and not to be built.</summary>
        internal Block Sketch(Block like, BlockDef def, Vector3I min, MyBlockOrientation orientation)
        {
            var data = def.Game.Id.TypeId == like.Data.TypeId ? Build.Copy(like.Data) : (MyObjectBuilder_CubeBlock)MyObjectBuilderSerializerKeen.CreateNewObject(def.Game.Id);
            data.SubtypeName = def.Game.Id.SubtypeName;
            data.Min = min;
            data.BlockOrientation = orientation;
            data.IntegrityPercent = data.BuildPercent = 1;
            return new Block(Grid, data);
        }

        /// <summary>The block that mirrors another across a plane normal to an axis (a cell's middle or face), as the game's symmetry
        /// mode turns it; null for one it can't place, or that doesn't take the image of the cells it stands in.</summary>
        public Block Mirror(Block b, int axis, double plane)
        {
            if (!(b.Def?.Across(axis, b.Orientation) is Mirrored m))
                return null;
            var min = b.Min;
            min[axis] = (int)Math.Round(2 * plane) - b.Max[axis];
            var image = Like(b, m.Def, min, m.Orientation);
            return image.Extent == b.Extent ? image : null;
        }

        /// <summary>Whether a block has room: free cells, clear of every flame, its own flames burning nothing and reaching no other grid.</summary>
        public bool Clear(Block b) => b.Cells().All(IsFree) && !b.Cells().SelectMany(FlamesIn).Distinct().Any(e => e.Burns(b))
            && !b.FlameCells.Any(Others.Contains) && !Burnt(b).Any();

        /// <summary>The grid's blocks a block's flames burn.</summary>
        public IEnumerable<Block> Burnt(Block engine) => engine.FlameCells.Where(Cells.ContainsKey).Select(c => Cells[c]).Distinct().Where(engine.Burns);

        /// <summary>Whether a block on this grid, or about to be, joins one that stands.</summary>
        public bool Holds(Block b) => Mounts.Of(b, Cells).Any();

        /// <summary>Whether each of some new blocks hangs on one that stood before them, by way of the others at most: a pair may hold only each other.</summary>
        internal bool Hang(IEnumerable<Block> added)
        {
            var loose = new HashSet<Block>(added);
            var todo = new Queue<Block>(loose.Where(b => Mounts.Of(b, Cells).Any(o => !loose.Contains(o))).ToList());
            loose.ExceptWith(todo);
            while (todo.Count > 0 && loose.Count > 0)
                foreach (var o in Mounts.Of(todo.Dequeue(), Cells))
                    if (loose.Remove(o))
                        todo.Enqueue(o);
            return loose.Count == 0;
        }

        /// <summary>Whether two blocks on the grid still hang together, one way or another.</summary>
        internal bool HoldsTogether(Block a, Block b)
        {
            var seen = new HashSet<Block> { a };
            var todo = new Queue<Block>(seen);
            while (todo.Count > 0)
                foreach (var o in Mounts.Of(todo.Dequeue(), Cells))
                    if (o == b)
                        return true;
                    else if (seen.Add(o))
                        todo.Enqueue(o);
            return a == b;
        }

        /// <summary>Whether those of some blocks that still stand hang together.</summary>
        internal bool StillTogether(IEnumerable<Block> blocks)
        {
            var left = blocks.Where(b => Cells.TryGetValue(b.Min, out var at) && at == b).ToList();
            return left.Skip(1).All(b => HoldsTogether(b, left[0]));
        }

        /// <summary>Puts a block on the grid, in the terminal groups another is in.</summary>
        public void Add(Block b, Block grouped = null)
        {
            var blocks = Build.Grids[Grid.Index];
            blocks.Add(b);
            Stand(b);
            m_back.Push(() =>
            {
                blocks.RemoveAt(blocks.Count - 1);
                Leave(b);
            });
            if (grouped != null)
                Regroup(cells => cells.Any(c => IsOf(c, grouped)) ? cells.Append(b.Position) : null);
        }

        /// <summary>The terminal groups a block is in, and puts one in them.</summary>
        internal IReadOnlyList<int> GroupsOf(Block b) => Build.Groups[Grid.Index].Select((g, i) => (g, i)).Where(g => g.g.Blocks.Any(c => IsOf(c, b))).Select(g => g.i).ToList();
        internal void Group(Block b, IReadOnlyList<int> groups)
        {
            int i = 0;
            Regroup(cells => groups.Contains(i++) ? cells.Append(b.Position) : null);
        }

        /// <summary>Takes a block off the grid, and out of its terminal groups.</summary>
        public void Remove(Block b)
        {
            var blocks = Build.Grids[Grid.Index];
            int at = blocks.IndexOf(b);
            if (at < 0)
                throw new ArgumentException(b + " isn't on the grid");
            Regroup(cells => cells.Any(c => IsOf(c, b)) ? cells.Where(c => !IsOf(c, b)) : null);
            blocks.RemoveAt(at);
            var beneath = Leave(b);
            m_back.Push(() =>
            {
                blocks.Insert(at, b);
                Stand(b, beneath);
            });
        }

        /// <summary>How many steps the changes made so far take; Back(it) undoes those made since.</summary>
        public int Mark => m_back.Count;

        public void Back(int mark)
        {
            while (m_back.Count > mark)
                m_back.Pop()();
        }

        /// <summary>Something else to undo along with the changes made last.</summary>
        internal void OnBack(Action undo) => m_back.Push(undo);

        bool IsOf(Vector3I c, Block b) => Cells.TryGetValue(c, out var at) && at == b;

        /// <summary>Changes the groups the change answers for with new cells.</summary>
        void Regroup(Func<IReadOnlyList<Vector3I>, IEnumerable<Vector3I>> change)
        {
            var groups = Build.Groups[Grid.Index];
            for (int i = 0; i < groups.Count; i++)
            {
                if (!(change(groups[i].Blocks) is IEnumerable<Vector3I> cells))
                    continue;
                int at = i;
                var was = groups[i];
                groups[i] = new MyObjectBuilder_BlockGroup { Name = was.Name, Blocks = cells.ToList() };
                m_back.Push(() => groups[at] = was);
            }
        }

        /// <param name="beneath">The cells it stood beneath another in, and how many were under it there.</param>
        void Stand(Block b, Dictionary<Vector3I, int> beneath = null)
        {
            Version++;
            Mass += b.Def?.Game.Mass ?? 0;
            foreach (var c in b.Cells())
            {
                if (beneath != null && beneath.TryGetValue(c, out int at))
                {
                    if (!m_beneath.TryGetValue(c, out var others))
                        m_beneath[c] = others = new List<Block>();
                    others.Insert(at, b);
                    continue;
                }
                if (Cells.TryGetValue(c, out var there))
                {
                    if (!m_beneath.TryGetValue(c, out var under))
                        m_beneath[c] = under = new List<Block>();
                    under.Add(there);
                }
                Cells[c] = b;
            }
            foreach (var c in b.FlameCells)
            {
                if (!m_flames.TryGetValue(c, out var engines))
                    m_flames[c] = engines = new List<Block>();
                engines.Add(b);
            }
        }

        Dictionary<Vector3I, int> Leave(Block b)
        {
            Dictionary<Vector3I, int> beneath = null;
            Version++;
            Mass -= b.Def?.Game.Mass ?? 0;
            foreach (var c in b.Cells())
            {
                m_beneath.TryGetValue(c, out var under);
                if (Cells[c] != b)
                {
                    (beneath = beneath ?? new Dictionary<Vector3I, int>(Vector3I.Comparer))[c] = under.IndexOf(b);
                    under.Remove(b);
                }
                else if (under?.Count > 0)
                {
                    Cells[c] = under[under.Count - 1];
                    under.RemoveAt(under.Count - 1);
                }
                else
                    Cells.Remove(c);
            }
            foreach (var c in b.FlameCells)
            {
                m_flames[c].Remove(b);
                if (m_flames[c].Count == 0)
                    m_flames.Remove(c);
            }
            return beneath;
        }

        static HashSet<Vector3I> Reached(Build build, Grid grid)
        {
            var cells = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var other in build.Source.Grids.Where(g => g != grid))
                cells.UnionWith(Reached(build.Grids[other.Index].Where(b => !build.Yields.Contains(b)), other, grid).Select(r => r.cell));
            return cells;
        }

        /// <summary>Those of some blocks of other grids that a grid's new blocks, or their flames, reach into.</summary>
        /// <param name="sparesBurnt">Not those that only flames reach, where the grid's own flames did before: a flame more changes nothing for them.</param>
        internal static List<Block> Met(Build build, Grid grid, IEnumerable<Block> others, bool sparesBurnt = false)
        {
            var was = new HashSet<Block>(grid.Blocks);
            var added = build.Grids[grid.Index].Where(b => !was.Contains(b)).ToList();
            HashSet<Vector3I> stands = added.SelectMany(b => b.Cells()).Set(), burns = added.SelectMany(b => b.FlameCells).Set(), burnt = sparesBurnt ? grid.Blocks.SelectMany(b => b.FlameCells).Set() : new HashSet<Vector3I>(Vector3I.Comparer);
            return others.GroupBy(b => b.Grid).SelectMany(g => Reached(g, g.Key, grid)).GroupBy(r => r.block, r => r.cell)
                .Where(r => r.Any(stands.Contains) || r.Any(burns.Contains) && !r.Any(burnt.Contains)).Select(r => r.Key).ToList();
        }

        /// <summary>The cells of a grid that another's blocks reach into.</summary>
        static IEnumerable<(Block block, Vector3I cell)> Reached(IEnumerable<Block> blocks, Grid other, Grid grid)
        {
            const double Touch = 0.05;              // metres: docked craft and joints touch, or sit a little into each other
            const int Near = 8;                     // cells round the grid that are looked at
            var bounds = new BoundingBoxD(new Vector3D(grid.Min - Near), new Vector3D(grid.Max + Near));
            double size = other.CellSize / (double)grid.CellSize;
            MatrixD pose = other.Pose * MatrixD.Invert(grid.Pose);
            pose.Translation /= grid.CellSize;
            foreach (var b in blocks)
            {
                var half = new Vector3D(b.Extent) * size / 2 - Touch / grid.CellSize;
                var middle = Vector3D.Transform(new Vector3D(b.Centre) * size, pose);
                if (bounds.Distance(middle) > half.Length())
                    continue;
                var box = new MyOrientedBoundingBoxD(middle, half, Quaternion.CreateFromRotationMatrix(pose));
                var about = box.GetAABB();
                Vector3I low = Vector3I.Max(Vector3I.Round(about.Min), grid.Min - Near), high = Vector3I.Min(Vector3I.Round(about.Max), grid.Max + Near);
                if (low.X > high.X || low.Y > high.Y || low.Z > high.Z)
                    continue;
                for (var it = new Vector3I_RangeIterator(ref low, ref high); it.IsValid(); it.MoveNext())
                {
                    var cell = new BoundingBoxD(new Vector3D(it.Current) - 0.5, new Vector3D(it.Current) + 0.5);
                    if (box.Intersects(ref cell))
                        yield return (b, it.Current);
                }
            }
        }
    }
}
