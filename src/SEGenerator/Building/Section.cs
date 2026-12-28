using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Sandbox.Common.ObjectBuilders;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRage;
using VRage.Game;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>
    /// The section a cut puts in the hull: the slice's blocks repeated, everything ahead moved on, and, moulded, what the cut breaks
    /// mended as a builder lengthening a ship by hand would:
    ///   the slice's conveyors     floored over with the design's own floor; their lines are joined again once the hull stands (Targets.Rejoin)
    ///   the hull's runs           a flange or a wall that ends at the cut goes on, and its end pieces move to the far end
    ///   a hole in the repeats     left as open space, with armour only where it would let one room's air into another or out
    ///   a block across the cut    goes whole to the side most of it is on, and what it leaves open is closed as such a hole
    /// </summary>
    sealed partial class Section
    {
        const int EndsMost = 3;                 // end pieces of a run (a cap, an end wall)
        const double RoomLoses = 0.2;           // of the cells a room was walked in: more, and a part of it is cut off
        const int ClosesMost = 4;
        const int DropsMost = 4;                // times that pieces nothing holds are taken away

        static readonly HashSet<string> Floors = new HashSet<string> { "light armour", "heavy armour", "floors and structural" };
        static readonly HashSet<string> Runs = new HashSet<string> { "light armour", "heavy armour", "walls and pillars", "floors and structural", "catwalks", "railings and trim", "corridors and passages", "passages", "windows", "trusses, pipes and beams" };

        readonly Model m_old;
        readonly Slices m_slices;
        readonly Slices.Slice m_cut;
        readonly StretchRequest m_request;
        readonly bool m_carriesAhead;
        readonly HashSet<Block> m_switched;
        readonly Design m_design;
        readonly Grid m_grid;
        readonly Air m_air;
        readonly Direction m_way, m_back;
        readonly int m_axis, m_station, m_by;
        /// <summary>The blocks that stand where the cut is.</summary>
        readonly IReadOnlyList<Block> m_slice;
        readonly Site m_site;
        /// <summary>The blocks that move on.</summary>
        readonly HashSet<Block> m_moves = new HashSet<Block>();
        /// <summary>The cells of the slice that something stands for in the repeats.</summary>
        readonly HashSet<Vector3I> m_repeated = new HashSet<Vector3I>(Vector3I.Comparer);
        /// <summary>The blocks added, and the design's own whose terminal groups each joins, or null.</summary>
        readonly List<(Block block, Block among)> m_added = new List<(Block, Block)>();
        readonly HashSet<Vector3I> m_taken = new HashSet<Vector3I>(Vector3I.Comparer);          // in the new hull
        readonly Dictionary<(BlockDef, MyBlockOrientation), int> m_used;
        /// <summary>The ends of rows of sun blocks: what they leave open is for more of the row.</summary>
        readonly HashSet<Block> m_rowEnds = new HashSet<Block>();
        int m_carried, m_walls, m_voids;

        public readonly Inserted Inserted;
        public Model Model { get; private set; }
        /// <summary>{a block of the old main grid: the same in the new one}.</summary>
        public Dictionary<Block, Block> Now { get; private set; }
        /// <summary>Cells filled with armour that conveyors may take the place of.</summary>
        public readonly HashSet<Vector3I> Filler = new HashSet<Vector3I>(Vector3I.Comparer);
        /// <summary>The old blocks nothing holds where they went, as what does went the other way.</summary>
        public HashSet<Block> Stranded { get; private set; } = new HashSet<Block>();
        public string Note { get; private set; }

        public Section(Model old, Slices slices, Slices.Slice cut, StretchRequest request, bool carriesAhead, HashSet<Block> switched, IReadOnlyDictionary<Vector3I, int> notches = null)
        {
            m_old = old;
            m_slices = slices;
            m_cut = cut;
            m_request = request;
            m_carriesAhead = carriesAhead;
            m_switched = switched;
            m_design = slices.Design;
            m_grid = slices.Grid;
            m_air = m_design.Air;
            m_way = slices.Way;
            m_back = Base6Directions.GetFlippedDirection(m_way);
            m_axis = slices.Axis;
            m_station = cut.Station;
            m_by = request.By;
            Inserted = new Inserted(m_axis, slices.Sign, m_station, m_by, slices.Within, notches);
            m_slice = notches == null ? slices.At(m_station) : m_grid.Blocks.Where(b => b.Cells().Any(c => Ahead(c) == 0)).ToList();
            m_site = new Site(new Build(old), m_grid);
            m_used = m_grid.Blocks.Where(ArmourShapes.IsHull).GroupBy(b => (b.Def, b.Orientation)).ToDictionary(g => g.Key, g => g.Count());
        }

        /// <summary>How far ahead of the slice a cell is; far behind it, where the cut doesn't reach.</summary>
        int Ahead(Vector3I c) => m_slices.Contains(c) ? (c[m_axis] - Inserted.AtOf(c)) * m_slices.Sign : -1000000;
        /// <summary>What a repeat of the slice has of one of its blocks.</summary>
        Slices.Share ShareOf(Block b)
        {
            if (Inserted.Notches == null)
                return m_slices.Of(b, m_station);
            var ahead = b.Cells().Select(Ahead).ToList();
            return ahead.Any(k => k > 0) && ahead.Any(k => k <= 0) ? Slices.Share.Crosses : ahead.All(k => k == 0) ? m_slices.Of(b, b.Min[m_axis]) : Slices.Share.None;
        }
        /// <summary>A cell of the slice in one of its repeats: the first is beside it.</summary>
        Vector3I In(Vector3I c, int repeat) => c + Base6Directions.GetIntVector(m_way) * repeat;
        Vector3I On(Vector3I c) => In(c, m_by);
        Block At(Vector3I c) => m_grid.Cells.TryGetValue(c, out var b) ? b : null;
        (BlockDef def, MyBlockOrientation pose)? Held(Block b, Direction face) => ArmourShapes.Held(b, face, Used);

        /// <summary>Makes the new hull; what it no longer has as the old one had it, each in a line.</summary>
        public List<string> Build()
        {
            if (m_request.Clears != null)
                m_gone.UnionWith(m_grid.Blocks.Where(b => (b.Family == "corridors and passages" || b.Subtype.Contains("Corridor")) && b.Cells().All(m_request.Clears.Contains)));
            var carriers = CarriedOver();
            m_moves.UnionWith(m_grid.Blocks.Where(b => carriers.TryGetValue(b, out bool on) ? on : 2 * b.Cells().Count(c => Ahead(c) > 0) > b.Extent.Volume()));
            foreach (var b in m_switched)
                if (!m_moves.Remove(b))
                    m_moves.Add(b);
            if (m_slices.Within != null)
                m_moves.UnionWith(Fins());
            var runs = m_request.Moulded ? RunsThrough() : new List<Run>();
            foreach (var r in runs)
                if (r.Ahead)
                    m_moves.ExceptWith(r.Ends);
                else
                    m_moves.UnionWith(r.Ends);
            m_rowEnds.UnionWith(runs.Where(r => r.Of == null).SelectMany(r => r.Ends));
            GiveWay();
            if (m_moves.Count == 0)
                return new List<string> { "nothing lies beyond it to move" };
            foreach (var b in Kept)
                m_taken.UnionWith(m_moves.Contains(b) ? b.Cells().Select(On) : b.Cells());
            foreach (var r in runs)
                Carry(r);
            Repeat(new HashSet<Block>(runs.SelectMany(r => r.Ends)));
            if (m_request.Moulded)
                Mould();
            if (m_slices.Within != null)
            {
                Wedges();
                for (int i = 0; i < ClosesMost && CloseGaps(); i++) ;
            }
            if (!Settle())
                return new List<string> { "what's repeated doesn't hold together" };
            Note = m_slices.Within is Stations w ? string.Format("{0} cells put in at stations {1} to {2}, {3} of row {4}: {5} blocks added, {6} moved out, {7} of them wedges at the ends", m_by, w.From, w.To, m_design.Frame.Named(m_way), m_station, m_added.Count, m_moves.Count, m_wedges)
                : string.Format(CultureInfo.InvariantCulture, "{0} cells put in at station {1} ({2:0} % from the {3}): {4} blocks added, {5} moved on", m_by, m_station, 100 * m_slices.ShareOf(m_station),
                m_request.Way == null ? "bow" : "side that grows", m_added.Count, m_moves.Count) + (m_carried > 0 ? ", " + m_carried + " runs carried through" : "") + (m_patterned > 0 ? ", " + m_patterned + " columns go on with their patterns" : "") + (m_mated > 0 ? ", " + m_mated + " pipes and beams carried on straight" : "") + (m_walls > 0 ? ", " + m_walls + " cells closed" : "")
                + (m_voids > 0 ? ", " + m_voids + " cubes of the slice's filler not repeated" : "");
            var faults = Faults();
            return faults.Count > 0 || m_request.Zones.Count == 0 ? faults : Furnish();
        }

        /// <summary>Writes the new hull without what would fall off or burn; whether that leaves it whole.</summary>
        bool Settle()
        {
            var kept = Kept.ToList();
            for (int i = 0; ; i++)
            {
                Model = Written();
                var useless = new HashSet<Block>(Useless(Model.Main.Blocks.Skip(kept.Count).ToList()));
                if (useless.Count == 0)
                    break;
                if (i == DropsMost)
                    return false;
                Filler.ExceptWith(useless.Select(b => b.Min));
                m_added.RemoveAll(a => useless.Any(b => b.Min == a.block.Min));
            }
            var parts = Mounts.Parts(Model.Main.Blocks, Model.Main.Cells);
            var old = Model.Main.Blocks.Select((b, i) => (b, i)).ToDictionary(x => x.b, x => x.i);
            // (thin things on the cut's two faces: a screen, a lamp)
            Stranded = new HashSet<Block>(parts.Skip(1).SelectMany(p => p).Select(b => old[b]).Where(i => i < kept.Count).Select(i => kept[i])
                .Where(b => m_columns == null && b.Min[m_axis] == b.Max[m_axis] && !Slices.IsSolid(b) && Ahead(b.Min) is int k && (k == 0 || k == 1)));
            Now = kept.Select((b, i) => (b, i)).ToDictionary(x => x.b, x => Model.Main.Blocks[x.i]);
            return true;
        }

        /// <summary>The bases across the cut that carry a grid go with it, wherever most of the base is: {base: whether it moves on}.</summary>
        Dictionary<Block, bool> CarriedOver()
        {
            var on = new Dictionary<Block, bool>();
            foreach (var g in m_grid.Children.Where(g => Inserted.Notches == null ? m_cut.Crossing.Contains(g.Joint) : ShareOf(g.Joint) == Slices.Share.Crosses))
                on[g.Joint] = Ahead(Vector3I.Round(MiddleOf(g))) > 0;
            return on;
        }

        /// <summary>The middle of a grid and all it carries, in the main grid's cells.</summary>
        Vector3D MiddleOf(Grid g)
        {
            var back = MatrixD.Invert(m_grid.Pose);
            var sum = Vector3D.Zero;
            foreach (var b in g.Tree.SelectMany(x => x.Blocks))
                sum += Vector3D.Transform(b.World, back) / m_grid.CellSize;
            return sum / Math.Max(g.TreeBlocks, 1);
        }

        /// <summary>A run of the hull's that ends at the cut.</summary>
        sealed class Run
        {
            /// <summary>What it goes on with: a block of it, or one of its end's own section; null where a row of sun blocks is to go on instead.</summary>
            public Block Of;
            public BlockDef Def;
            public MyBlockOrientation Pose;
            /// <summary>Its end pieces, the one at the cut first.</summary>
            public List<Block> Ends;
            /// <summary>It comes from ahead of the cut.</summary>
            public bool Ahead;
        }

        static bool IsRun(Block b) => b?.Def != null && b.Extent == Vector3I.One && Runs.Contains(b.Family);

        /// <summary>
        /// The hull's runs that end at the cut in a few end pieces with two of a kind behind them (or ahead). Where a row of sun blocks
        /// ends, its end moves too and leaves the row's cells for more of them. Armour between two ends that changes along the way
        /// itself, a corner, is an end as they are, and leaves its own section behind.
        /// </summary>
        List<Run> RunsThrough()
        {
            var runs = new Dictionary<Vector3I, Run>(Vector3I.Comparer);
            foreach (bool ahead in m_carriesAhead ? new[] { false, true } : new[] { false })
            {
                var step = Base6Directions.GetIntVector(ahead ? m_way : m_back);
                foreach (var first in m_slice.Where(IsRun))
                {
                    var c = first.Min;
                    if (runs.ContainsKey(c) || !m_air.Envelope.Skin.Contains(c) && !m_air.Envelope.Skin.Contains(c + step))     // (inside, it would carve the room that's gained)
                        continue;
                    var ends = new List<Block> { first };
                    if (At(c + step) is Block sunny && SunPlaces.IsSunny(sunny))
                    {
                        runs[c] = new Run { Ends = ends, Ahead = ahead };
                        continue;
                    }
                    for (int n = 1; n <= EndsMost; n++)
                    {
                        Block one = At(c + step * n), next = At(c + step * (n + 1));
                        if (!IsRun(one) || !IsRun(next))
                            break;
                        if (Slices.IsSame(one, next))
                        {
                            // (pieces fuller than the run are no end of it but something that stands on the hull there: moved, they would leave the rest of it behind)
                            if (!Slices.IsSame(one, ends[ends.Count - 1]) && !ends.Any(e => IsFuller(e, one)))
                                runs[c] = new Run { Of = one, Def = one.Def, Pose = one.Orientation, Ends = ends, Ahead = ahead };
                            break;
                        }
                        ends.Add(one);
                    }
                }
            }
            if (m_slices.Within == null)
                foreach (var b in m_slice.Where(b => !runs.ContainsKey(b.Min) && m_air.Envelope.Skin.Contains(b.Min) && IsBump(b)))
                {
                    // (cut at its crest: it stays whole, and the hull it stands on goes on bare)
                    var ends = new List<Block> { b };
                    while (ends.Count <= EndsMost && FaceOf(ends[ends.Count - 1], m_way) > 0 && At(ends[ends.Count - 1].Min.Next(m_way)) is Block next && next.Extent == Vector3I.One && ArmourShapes.IsHull(next))
                        ends.Add(next);
                    if (FaceOf(ends[ends.Count - 1], m_way) == 0)
                        runs[b.Min] = new Run { Ends = ends, Ahead = true };
                }
            var todo = new Queue<Vector3I>(runs.Where(r => r.Value.Of != null && !r.Value.Ahead && ArmourShapes.IsHull(r.Value.Ends[0])).Select(r => r.Key).Sorted());
            while (todo.Count > 0)
                foreach (var c in m_slices.Beside(todo.Dequeue()))
                    if (!runs.ContainsKey(c) && At(c) is Block b && ArmourShapes.IsHull(b) && ArmourShapes.Tapers(b, m_way) && Held(b, m_back) is (BlockDef def, MyBlockOrientation pose))
                    {
                        runs[c] = new Run { Of = b, Def = def, Pose = pose, Ends = new List<Block> { b } };
                        todo.Enqueue(c);
                    }
            return runs.Keys.Sorted().Select(c => runs[c]).ToList();
        }

        /// <summary>How much of a face of its cell a piece of armour fills.</summary>
        static int FaceOf(Block b, Direction d) => ArmourShapes.Bits(ArmourShapes.PieceOf(b).Faces[(int)d]);

        /// <summary>A piece of armour fills more of the cut than another.</summary>
        bool IsFuller(Block b, Block than) => ArmourShapes.IsHull(b) && ArmourShapes.IsHull(than) && Math.Max(FaceOf(b, m_way), FaceOf(b, m_back)) > Math.Max(FaceOf(than, m_way), FaceOf(than, m_back));

        /// <summary>A piece on the hull that rises toward the cut and falls again beyond it, with open space over it and hull under it all the way.</summary>
        bool IsBump(Block b)
        {
            if (b.Extent != Vector3I.One || !ArmourShapes.IsHull(b) || FaceOf(b, m_way) <= FaceOf(b, m_back) || !(At(b.Min.Next(m_way)) is Block next) || !ArmourShapes.IsHull(next) || FaceOf(next, m_way) >= FaceOf(next, m_back))
                return false;
            return Cells.Around.Where(d => Frame.Square(d, m_way) && m_air.Envelope.Open.Contains(b.Min.Next(d))).Select(Base6Directions.GetFlippedDirection)
                .Any(d => Enumerable.Range(0, EndsMost).All(i => Slices.IsSolid(At(In(b.Min, i).Next(d)))));
        }

        /// <summary>Fills the cells between a run and its ends, which stand apart now.</summary>
        void Carry(Run r)
        {
            m_carried++;
            var cut = r.Ends[0].Min;
            m_repeated.Add(cut);
            for (int i = 0; i < m_by && r.Of != null; i++)
                Add(r.Of, r.Def, In(cut, i + (r.Ahead ? r.Ends.Count : 1 - r.Ends.Count)), r.Pose);
        }

        /// <summary>Goes on with the patterns the hull's columns make up to the cut, where they do.</summary>
        void Patterns(HashSet<Block> ends)
        {
            int columns = 0;
            foreach (var c in m_grid.Cells.Keys.Select(InSlice).Set().Sorted())
            {
                var here = At(c);
                if (here != null && (ends.Contains(here) || m_gone.Contains(here)) || !(m_slices.PeriodAt(c, m_by) is int period && period > 0))
                    continue;
                if (here != null && m_request.Moulded && !m_request.FillsInterior && IsFiller(here))
                    continue;                                   // (left out, whatever its paint)
                for (int i = 1; i <= m_by; i++)
                    if (At(In(c, (i - 1) % period + 1 - period)) is Block b)
                        Add(b, b.Def, In(c, i), b.Orientation);
                m_repeated.Add(c);
                if (here != null)
                    ends.Add(here);
                columns++;
            }
            m_patterned = columns;
        }

        int m_patterned, m_mated;

        /// <summary>Puts a block in the new hull unless something stands there.</summary>
        /// <param name="plain">Only its colour is the other's.</param>
        bool Add(Block like, BlockDef def, Vector3I min, MyBlockOrientation pose, bool plain = false)
        {
            var b = m_site.Like(like, def, min, pose, plain);
            if (b.Cells().Any(m_taken.Contains))
                return false;
            m_taken.UnionWith(b.Cells());
            m_added.Add((b, plain ? null : like));
            return true;
        }

        void Repeat(HashSet<Block> ends)
        {
            if (Inserted.Notches != null)
                Patterns(ends);
            foreach (var b in m_slice.Where(b => !ends.Contains(b) && !m_gone.Contains(b)))
            {
                if (m_slices.Within != null && b.Min[m_axis] == b.Max[m_axis] && StraightOf(b, m_grid) is BlockDef straight)
                {
                    for (int i = 1; i <= m_by; i++)
                        Add(b, straight, In(b.Min, i), b.Orientation, plain: true);
                    m_repeated.UnionWith(b.Cells());
                    continue;
                }
                var share = ShareOf(b);
                if (share == Slices.Share.None || share == Slices.Share.Crosses)
                    continue;
                if (m_request.Moulded && !m_request.FillsInterior && IsFiller(b))
                {
                    m_voids++;
                    continue;                                   // (dead space, for machines and conveyors)
                }
                var (like, def, pose) = (b, b.Def, b.Orientation);
                bool floored = m_request.Moulded && m_request.CopiesFloor != true && b.Family == "conveyors" && b.Extent == Vector3I.One && (m_slices.AirAt(b.Min) is int air ? Slices.IsDead(air) : true);     // (pipes in a room are its look)
                if (floored)
                    (like, def, pose) = Floor;
                if (share == Slices.Share.Section)
                {
                    if (!(Held(b, m_way) is (BlockDef held, MyBlockOrientation turned)))
                        continue;
                    (def, pose) = (held, turned);
                }
                if (m_request.Moulded && m_slices.Within == null && share == Slices.Share.Whole && !floored && Slices.IsTrim(b) && m_slices.IsAlone(b))
                {
                    // (a corner of a pipe isn't followed by more corners: by the pipe, where there's one to carry it on, or by nothing)
                    if (Mates.Straight(b, m_way) is (BlockDef on, MyBlockOrientation along))
                    {
                        m_mated += def == on ? 0 : 1;
                        (def, pose) = (on, along);
                    }
                    // (one people stand on is floor, and one that fills a hole in the hull or a wall is that)
                    else if (!m_design.Walk.Reached.Contains(b.Min) && !m_design.Walk.Reached.Contains(b.Min.Next(m_design.Frame.Up)) && m_slices.IsInOneAir(b.Min))
                        continue;
                }
                for (int i = 1; i <= m_by; i++)
                    if (Add(like, def, In(b.Min, i), pose, floored) && floored)
                        Filler.Add(In(b.Min, i));
                m_repeated.UnionWith(b.Cells());
            }
        }

        const string Bridge = "LargeBlockModularBridge";
        /// <summary>The straight piece of a helm's own set, which goes on beside it: with a floor, or without where the set's corners have none; null for a helm of no set.</summary>
        internal static BlockDef StraightOf(Block helm, Grid grid)
        {
            if (!helm.IsHelm || !helm.Subtype.StartsWith(Bridge))
                return null;
            var set = grid.Blocks.Where(b => b.Type == "CubeBlock" && b.Subtype.StartsWith(Bridge)).ToList();
            return BlockDef.Find("CubeBlock/" + Bridge + (set.Count > 0 && set.All(b => b.Subtype.Contains("Floorless")) ? "Empty" : "Floor"));
        }

        /// <summary>An armour cube with solid blocks all round.</summary>
        bool IsFiller(Block b) => ArmourShapes.IsHull(b) && Shell.Shape(b.Subtype) == "cube" && Slices.IsSolid(b) && b.Min.Neighbours().All(n => Slices.IsSolid(At(n)));

        (Block like, BlockDef def, MyBlockOrientation pose)? m_floor;
        /// <summary>What most of the design's floors are made of, airtight all round; an armour cube, for one with none such.</summary>
        (Block like, BlockDef def, MyBlockOrientation pose) Floor
        {
            get
            {
                if (m_floor != null)
                    return m_floor.Value;
                var down = Base6Directions.GetFlippedDirection(m_design.Frame.Up);
                bool IsFloor(Block b) => b?.Def != null && b.Extent == Vector3I.One && Floors.Contains(b.Family) && Slices.IsSolid(b);
                var floors = m_air.RoomOf.Keys.Select(c => At(c.Next(down))).Where(IsFloor).ToList();
                if (floors.Count == 0)
                    floors = m_grid.Blocks.Where(b => IsFloor(b) && Shell.Shape(b.Subtype) == "cube").ToList();
                var floor = floors.GroupBy(b => (b.Key, b.Data.ColorMaskHSV.ToString(), b.Data.SkinSubtypeId)).OrderByDescending(g => g.Count()).FirstOrDefault()?.OrderBy(b => b.Min.X).ThenBy(b => b.Min.Y).ThenBy(b => b.Min.Z).First();
                return (m_floor = floor == null ? (m_grid.Blocks.First(b => b.Def != null), BlockDef.Find(CubeOf(false)), MyBlockOrientation.Identity) : (floor, floor.Def, floor.Orientation)).Value;
            }
        }

        string CubeOf(bool heavy) => "CubeBlock/" + (m_grid.Large ? "Large" : "Small") + (heavy ? "Heavy" : "") + "BlockArmorBlock";

        /// <summary>
        /// Decides on what the slice's blocks that aren't repeated leave open in the new hull, and closes what would let air through.
        /// Each open place takes one kind of air: a room's, else dead space's, with armour where it meets another's or the outside.
        /// </summary>
        void Mould()
        {
            var slice = m_slice.SelectMany(b => b.Cells()).Where(c => Ahead(c) == 0).Set();
            var holes = slice.Where(c => !m_repeated.Contains(c)).Set();
            var floors = m_request.FillsInterior ? new HashSet<Vector3I>(Vector3I.Comparer) : m_slices.Runs(holes).SelectMany(BelowFloor).Set();
            foreach (var at in floors.Sorted().SelectMany(c => Enumerable.Range(1, m_by).Select(i => In(c, i))).Concat(Lines()))
                if (Add(Floor.like, Floor.def, at, Floor.pose, plain: true))
                    Filler.Add(at);
            if (Inserted.Notches != null)
                Seam(false);
            var open = holes.SelectMany(c => Enumerable.Range(1, m_by).Select(i => In(c, i))).Concat(Vacated()).Where(c => !m_taken.Contains(c)).Set();
            var cells = Written().Main.Cells;
            var joined = new Dictionary<int, int>();                    // dead space opened onto a room, or onto more of it
            int Root(int air)
            {
                while (joined.TryGetValue(air, out int to))
                    air = to;
                return air;
            }
            var armour = m_slice.Where(ArmourShapes.IsHull).ToList();
            var cubes = new Dictionary<Vector3I, Func<Block, bool>>(Vector3I.Comparer);       // where nothing ahead or behind goes on; and whether another piece would be tight there
            foreach (var part in Cells.Parts(open))
            {
                var met = part.ToDictionary(c => c, c => Cells.Around.Where(d => !part.Contains(c.Next(d)) && AirNow(c.Next(d)) != null && Air.Passes(cells, c, d)).Select(d => (way: d, air: AirNow(c.Next(d)).Value)).ToList(), Vector3I.Comparer);
                var kinds = met.Values.SelectMany(m => m).Select(m => Root(m.air)).Distinct().OrderBy(k => k).ToList();
                List<Vector3I> closed;
                int keep = kinds.Where(k => k >= 0).DefaultIfEmpty(kinds.Where(Slices.IsDead).DefaultIfEmpty(Slices.Open).First()).First();
                if (keep == Slices.Open)
                    // a gap in the hull's skin (a duct, a light set into it): the hull goes on over it where it stands ahead or behind; what stands proud of it leaves nothing
                    closed = part.Where(c => (IsRun(At(InSlice(c).Next(m_way))) || IsRun(At(InSlice(c).Next(m_back)))) && (m_request.FillsInterior || met[c].Any(m => Frame.Square(m.way, m_way)))).ToList();
                else
                {
                    foreach (int k in kinds.Where(k => k != keep && Slices.IsDead(k)))
                        joined[k] = keep;
                    closed = part.Where(c => kinds.Count > 1 && m_request.FillsInterior || met[c].Any(m => Root(m.air) != keep)).ToList();
                }
                foreach (var c in closed.Sorted())
                {
                    var column = InSlice(c);
                    // (a lamp or a tube bolted onto the hull leaves nothing: a cube there would stand out of it)
                    if (keep == Slices.Open && !m_request.FillsInterior && !IsRecess(column) && !new[] { (column.Next(m_way), m_back), (column.Next(m_back), m_way) }.Any(n => At(n.Item1) is Block on && ArmourShapes.IsHull(on) && Held(on, n.Item2) != null))
                        continue;
                    bool IsTightThere(Block b, bool nooks)
                    {
                        // (one kind of air at most gets into a piece that isn't tight)
                        var into = met[c].Where(m => !b.Seals(c, m.way)).Select(m => Root(m.air)).Concat(Cells.Around.Any(d => part.Contains(c.Next(d)) && !b.Seals(c, d)) ? new[] { keep } : new int[0]);
                        return !into.Where(a => !nooks || !m_slices.IsNook(a)).Distinct().Skip(1).Any();
                    }
                    var (like, def, pose) = Wall(column, armour.OrderBy(b => (b.Min - column).Length()).FirstOrDefault() ?? Floor.like, b => IsTightThere(b, false));
                    if (!Add(like, def, c, pose, plain: true))
                        continue;
                    if (def.Key == CubeOf(ArmourShapes.IsHeavy(def)))
                        cubes[c] = b => IsTightThere(b, true);
                    m_walls++;
                    if (At(column)?.Family == "conveyors")
                        Filler.Add(c);
                }
            }
            if (Inserted.Notches != null)
                Seam(true);
            Shape(cubes);
        }

        /// <summary>
        /// Walls off what a notched cut lays side by side that wasn't: two kinds of air, one of them in the section, whose columns were cut at
        /// different stations. A cell nobody would stand in is closed rather than one of a room's floor.
        /// </summary>
        /// <param name="all">What's left open by blocks that aren't repeated too.</param>
        void Seam(bool all)
        {
            const int Passes = 4;
            var fill = m_slice.SelectMany(b => b.Cells()).Concat(m_air.RoomOf.Keys).Where(c => Ahead(c) == 0).Set().SelectMany(c => Enumerable.Range(1, m_by).Select(i => In(c, i))).ToList();
            var armour = m_slice.Where(ArmourShapes.IsHull).ToList();
            var down = Base6Directions.GetFlippedDirection(m_design.Frame.Up);
            for (int pass = 0; pass < Passes; pass++)
            {
                var cells = Written().Main.Cells;
                var free = fill.Where(c => !m_taken.Contains(c) && (all || At(InSlice(c)) == null)).Set();
                // (what's walked last, and a floor before what stands on it)
                int Rank(Vector3I c) => m_design.Walk.Reached.Contains(InSlice(c)) ? 2 : AirNow(c) >= 0 ? 1 : 0;
                bool any = false;
                foreach (var c in free.OrderBy(Rank).ThenBy(c => Frame.Along(c, m_design.Frame.Up)).ThenBy(c => c.X).ThenBy(c => c.Y).ThenBy(c => c.Z))
                {
                    if (!(AirNow(c) is int own))
                        continue;
                    var strange = Cells.Around.Select(d => (way: d, at: c.Next(d))).Where(n => !m_taken.Contains(n.at) || cells.ContainsKey(n.at)).Where(n => AirNow(n.at) is int air && air != own && (air >= 0 || own >= 0) && Air.Passes(cells, c, n.way)).ToList();
                    if (strange.Count == 0 || strange.All(n => free.Contains(n.at) && Rank(n.at) < Rank(c)))
                        continue;
                    var column = InSlice(c);
                    var (like, def, pose) = Wall(column, armour.OrderBy(b => (b.Min - column).Length()).FirstOrDefault() ?? Floor.like, b => strange.All(n => b.Seals(c, n.way)));
                    if (strange.Any(n => n.way == down) || strange.Any(n => n.way == m_design.Frame.Up))
                        (like, def, pose) = Floor;
                    if (Add(like, def, c, pose, plain: true))
                    {
                        m_walls++;
                        any = true;
                    }
                }
                if (!any)
                    break;
            }
        }

        /// <summary>Gives the cubes that closed the hull's skin the shape of what stands beside them, where that shuts the air out as well: the same all along the section.</summary>
        void Shape(Dictionary<Vector3I, Func<Block, bool>> cubes)
        {
            const int Passes = 3;                                       // (each goes by its neighbours, which change too)
            const double Proud = 0.5;                                   // what stands out into the open counts, against a step between two pieces
            var at = m_added.Select((a, i) => (a.block, i)).Where(a => cubes.ContainsKey(a.block.Min)).ToDictionary(a => a.block.Min, a => a.i, Vector3I.Comparer);
            var cells = new Dictionary<Vector3I, Block>(Written().Main.Cells, Vector3I.Comparer);
            var columns = at.Keys.GroupBy(InSlice, Vector3I.Comparer).Where(g => g.Count() == m_by).OrderBy(g => g.Key.X).ThenBy(g => g.Key.Y).ThenBy(g => g.Key.Z).ToList();
            var sides = Cells.Around.Where(d => Frame.Square(d, m_way)).ToList();
            for (int pass = 0; pass < Passes; pass++)
            {
                bool any = false;
                foreach (var column in columns)
                {
                    var c = column.OrderBy(Ahead).First();
                    // (in the skin only: inside, a wall is a wall)
                    if (!column.Any(x => sides.Any(d => !cells.ContainsKey(x.Next(d)) && AirNow(x.Next(d)) == Slices.Open)))
                        continue;
                    // (all along, as a notched cut puts other things beside each of its cells)
                    double Off(ArmourPiece p) => column.Sum(x => OffAt(x, p)) / m_by;
                    double OffAt(Vector3I x, ArmourPiece p)
                    {
                        double off = 0;
                        foreach (var d in sides)
                        {
                            ulong face = p.Faces[(int)d];
                            if (!cells.TryGetValue(x.Next(d), out var b))
                                off += AirNow(x.Next(d)) == Slices.Open ? Proud * ArmourShapes.Bits(face) : 0;
                            else if (ArmourShapes.IsHull(b))
                                off += ArmourShapes.Bits(face ^ ArmourShapes.PieceOf(b).Faces[(int)Base6Directions.GetFlippedDirection(d)]);
                        }
                        return off;
                    }
                    var was = m_added[at[c]].block;
                    var now = ArmourShapes.PieceOf(was);
                    double least = Off(now);
                    foreach (var p in ArmourShapes.Straight(was.Def, m_way).Select(p => (p, off: Off(p))).Where(p => p.off < least).OrderBy(p => p.off).ThenByDescending(p => Used(p.p.Def, p.p.Pose)).Select(p => p.p))
                    {
                        if (column.Any(x => !cubes[x](m_site.Sketch(was, p.Def, x, p.Pose))))
                            continue;
                        foreach (var x in column)
                        {
                            var (block, among) = m_added[at[x]];
                            m_added[at[x]] = (cells[x] = m_site.Restyled(block, p.Def, x, p.Pose), among);
                            Filler.Remove(x);
                        }
                        any = true;
                        break;
                    }
                }
                if (!any)
                    break;
            }
        }

        /// <summary>The hull stands on two opposite sides of a cell of the slice.</summary>
        bool IsRecess(Vector3I c) => Cells.Around.Any(d => Frame.Square(d, m_way) && IsRun(At(c.Next(d))) && IsRun(At(c.Next(Base6Directions.GetFlippedDirection(d)))));

        /// <summary>The slice's cell that stands for one of the new hull's, in the section or beyond it.</summary>
        Vector3I InSlice(Vector3I c)
        {
            c[m_axis] = Inserted.AtOf(c);
            return c;
        }

        /// <summary>The air ahead of a notched cut's cell with a door or such in it that isn't repeated: the room goes on from there.</summary>
        int? GoesOnInto(Vector3I c) => Inserted.Notches != null && !m_repeated.Contains(c) && At(c) is Block b && (b.IsDoor || Slices.IsSolid(b)) && m_slices.AirAt(c.Next(m_way)) is int air && air >= 0 ? air : (int?)null;

        /// <summary>The air that should be at a cell of the new hull: what's repeated has the slice's.</summary>
        int? AirNow(Vector3I c) => Ahead(c) <= 0 ? m_slices.AirAt(c) : Ahead(c) <= m_by ? GoesOnInto(InSlice(c)) ?? m_slices.AirAt(InSlice(c)) : m_slices.AirAt(In(c, -m_by));

        /// <summary>The cells of the new hull that blocks leave open by going to the other side: those across the cut, and what's held there.</summary>
        IEnumerable<Vector3I> Vacated() => Kept.Where(b => !m_rowEnds.Contains(b)).SelectMany(b => b.Cells().Where(c => Ahead(c) > 0 != m_moves.Contains(b)).Select(c => Ahead(c) > 0 ? On(c) : c));

        /// <summary>The cells of a run under the floor of the room it's beside: floor, not a pit.</summary>
        IEnumerable<Vector3I> BelowFloor(HashSet<Vector3I> run)
        {
            var up = m_design.Frame.Up;
            if (!Frame.Square(up, m_way))
                return new Vector3I[0];
            var beside = run.SelectMany(m_slices.Beside).Where(c => !run.Contains(c) && m_slices.AirAt(c) >= 0).Select(c => Frame.Along(c, up)).ToList();
            return beside.Count == 0 ? new Vector3I[0] : run.Where(c => Frame.Along(c, up) < beside.Min() && !(m_slices.AirAt(c) >= 0)
                // (a door in a passage is no pit: the room goes on past it)
                && (Inserted.Notches == null || !(m_slices.AirAt(c.Next(m_way)) >= 0) && !(m_slices.AirAt(c.Next(m_back)) >= 0)));
        }

        /// <summary>What closes a cell: the hull beside it along the way goes on, its section held and its paint taken, where that's tight; else a cube, as the nearest armour's.</summary>
        /// <param name="c">The slice's cell in line with it.</param>
        (Block like, BlockDef def, MyBlockOrientation pose) Wall(Vector3I c, Block near, Func<Block, bool> isTight)
        {
            Block paint = null;
            foreach (var (at, face) in new[] { (c.Next(m_way), m_back), (c.Next(m_back), m_way) })
            {
                if (!(At(at) is Block b) || b.Family == "conveyors")
                    continue;
                if (m_slices.IsSheet(b) && isTight(m_site.Sketch(b, b.Def, c, b.Orientation)))
                    return (b, b.Def, b.Orientation);
                if (ArmourShapes.IsHull(b) && Held(b, face) is (BlockDef def, MyBlockOrientation pose) && isTight(m_site.Sketch(b, def, c, pose)))
                    return (b, def, pose);
                paint = paint ?? b;
            }
            return (paint ?? near, BlockDef.Find(CubeOf(near.Subtype.Contains("Heavy"))), MyBlockOrientation.Identity);
        }

        /// <summary>The cells of the new hull between the two ends of each conveyor line the cut parts, for as many lines as hold every network together: those clear of rooms first.</summary>
        List<Vector3I> Lines()
        {
            var nets = new Networks(m_grid.Blocks);
            var parted = nets.At.Where(p => p.Key.way == m_way && !m_moves.Contains(p.Value) && nets.At.TryGetValue((p.Key.cell.Next(m_way), m_back), out var o) && m_moves.Contains(o))
                .Select(p => (from: p.Value, to: nets.At[(p.Key.cell.Next(m_way), m_back)], cells: Enumerable.Range(1, m_by).Select(i => In(p.Key.cell, i)).ToList())).ToList();
            // (each side's own parts, which the lines join)
            var root = nets.Of.Keys.ToDictionary(b => b, b => b);
            Block Root(Block b)
            {
                while (root[b] != b)
                    b = root[b];
                return b;
            }
            foreach (var p in nets.At)
                if (nets.At.TryGetValue((p.Key.cell.Next(p.Key.way), Base6Directions.GetFlippedDirection(p.Key.way)), out var o) && m_moves.Contains(o) == m_moves.Contains(p.Value))
                    root[Root(p.Value)] = Root(o);
            var laid = new List<Vector3I>();
            foreach (var line in parted.OrderBy(l => l.cells.Count(c => AirNow(c) >= 0)).ThenBy(l => l.cells[0].X).ThenBy(l => l.cells[0].Y).ThenBy(l => l.cells[0].Z))
            {
                if (Root(line.from) == Root(line.to))
                    continue;
                root[Root(line.from)] = Root(line.to);
                laid.AddRange(line.cells);
            }
            m_lines.UnionWith(laid);
            return laid;
        }

        /// <summary>Of the blocks added, those that would fall off, burn, or stand in another grid.</summary>
        IEnumerable<Block> Useless(List<Block> added)
        {
            var fresh = new HashSet<Block>(added);
            var site = new Site(new Build(Model), Model.Main);
            return Mounts.Parts(Model.Main.Blocks, Model.Main.Cells).Skip(1).Where(p => p.All(fresh.Contains)).SelectMany(p => p)
                .Concat(added.Where(b => b.Cells().Any(site.Others.Contains) || b.Cells().SelectMany(site.FlamesIn).Distinct().Any(e => e.Burns(b)))).ToList();
        }

        /// <summary>Where air gets out of a room that was shut, as near to a cell of it as can be.</summary>
        string LeakOf(Air air, Vector3I from) => WayOf(air, from, air.Envelope.Open.Contains, c => m_columns != null ? IsHeld(c) : IsTight(AirNow(c)));

        /// <summary>Where air first gets to a cell that's strange to it, on its way to some others.</summary>
        string WayOf(Air air, Vector3I from, Func<Vector3I, bool> isThere, Func<Vector3I, bool> isKnown)
        {
            var before = new Dictionary<Vector3I, Vector3I>(Vector3I.Comparer) { [from] = from };
            var todo = new Queue<Vector3I>(new[] { from });
            while (todo.Count > 0)
            {
                var c = todo.Dequeue();
                if (isThere(c))
                {
                    var gap = c;
                    for (var at = before[c]; ; at = before[at])
                    {
                        if (!isKnown(at))
                            gap = at;
                        if (at == from)
                            break;
                    }
                    return ", by " + gap + (Model.Main.Cells.TryGetValue(gap, out var b) ? " (" + b.Key + ")" : "") + ", from " + before[gap] + (Model.Main.Cells.TryGetValue(before[gap], out b) ? " (" + b.Key + ")" : "");
                }
                foreach (var d in Cells.Around.Where(d => !before.ContainsKey(c.Next(d)) && air.Passes(c, d)))
                {
                    before[c.Next(d)] = c;
                    todo.Enqueue(c.Next(d));
                }
            }
            return "";
        }

        Design m_judged;
        /// <summary>What the new hull no longer has as the old one had it, each in a line.</summary>
        List<string> Faults()
        {
            var wrong = new List<string>();
            var main = Model.Main;
            int Shared(Grid g) => g.Blocks.Sum(b => b.Extent.Volume()) - g.Cells.Count;
            if (Shared(main) > Shared(m_grid))
                wrong.Add("blocks stand in each other");
            var parts = Mounts.Parts(main.Blocks, main.Cells);
            int before = Mounts.Parts(m_grid.Blocks, m_grid.Cells).Count;
            if (parts.Count > before)
                wrong.Add("the grid falls into " + parts.Count + " pieces, " + before + " before (one of " + parts.Last().Count + ", with " + parts.Last().First() + ")");
            int met = new Site(new Build(Model), main).Others.Count(main.Cells.ContainsKey), were = m_site.Others.Count(m_grid.Cells.ContainsKey);
            if (met > were)
                wrong.Add(met - were + " cells of the hull meet another grid's blocks");
            // (one goes with its side of the hull, or with the new deck where it's what that has on its floor: a cell lower)
            if (m_grid.Blocks.FirstOrDefault(b => b.Hand != null && (m_gone.Contains(b) || m_aside.Contains(b))) is Block placed)
                wrong.Add(placed + ", put there by hand, would " + (m_gone.Contains(placed) ? "go" : "stand elsewhere in the hull"));
            if (PulledOff() is Block off)
                wrong.Add("grid " + off.Grid.Index + " (" + off.Grid.Name + ") would come off its connector");
            if (wrong.Count > 0)
                return wrong;
            var now = m_judged = new Design(Model);
            // (a shut-off nook too small for a room is nothing to keep)
            var lost = m_air.Rooms.Where(r => r.Sealed && (r.Cells.Count >= Air.RoomLeast || r.Cells.Any(m_design.Walk.Reached.Contains))).SelectMany(r => r.Cells).Where(c => now.Air.Space.Contains(Inserted.Moved(c))).ToList();
            if (lost.Count > 0)
                wrong.Add(lost.Count + " cells of sealed rooms open to space, one at " + Inserted.Moved(lost[0]) + LeakOf(now.Air, Inserted.Moved(lost[0])));
            if (m_air.Rooms.Count == 0 || wrong.Count > 0)
                return wrong;
            // the rooms people walk stay as many: none runs into another
            int? AirOf(Air air, Vector3I c) => air.RoomOf.TryGetValue(c, out int r) ? air.Rooms[r].Compartment : (int?)null;
            // (what's over the floor of a deck's own rooms, where one stands on their furniture, is the new deck's)
            var stood = m_design.Walk.Reached.Where(c => m_columns == null || Ahead(c) <= 0).ToList();
            var walked = stood.Select(c => (was: AirOf(m_air, c), now: AirOf(now.Air, Inserted.Moved(c)), at: c)).Where(c => c.was != null && c.now != null);
            if (walked.GroupBy(c => c.now).FirstOrDefault(g => g.Any(c => c.was != g.First().was)) is var run && run != null)
            {
                Vector3I one = run.First().at, other = run.First(c => c.was != run.First().was).at;
                wrong.Add("two rooms run into one" + WayOf(now.Air, Inserted.Moved(one), Inserted.Moved(other).Equals, c => m_columns != null && IsLayer(c) || AirNow(c) == AirOf(m_air, one)));
            }
            var down = Base6Directions.GetFlippedDirection(now.Frame.Up);
            var inside = stood.Where(m_air.Envelope.Volume.Contains).ToList();
            var cut = inside.Where(c => Inserted.Moved(c) is var at && !now.Walk.Reached.Contains(at) && !now.Walk.Reached.Contains(at.Next(down))).ToList();      // (on a slimmer floor their feet are in the cell below)
            // (the top of a desk that's no step any more is no loss: a room is, or less floor than there was)
            if (now.Walk.Reached.Count(now.Air.Envelope.Volume.Contains) < inside.Count || cut.GroupBy(c => m_air.RoomOf.TryGetValue(c, out int r) ? r : -1).Any(g => g.Key >= 0 && g.Count() > RoomLoses * inside.Count(c => m_air.RoomOf.TryGetValue(c, out int r) && r == g.Key)))
                wrong.Add(cut.Count + " cells people walked in are cut off, one at " + Inserted.Moved(cut.FirstOrDefault()));
            var unused = m_design.Walk.Uses.Where(u => !double.IsInfinity(u.Value) && now.Walk.Uses.TryGetValue(Now[u.Key], out double away) && double.IsInfinity(away)).Select(u => u.Key).ToList();
            if (unused.Count > 0)
                wrong.Add(unused.Count + " blocks can't be used any more, like " + unused[0]);
            return wrong;
        }

        /// <summary>The new hull as the game would read it: its blocks in the old order, then those added.</summary>
        Model Written()
        {
            var blueprint = Building.Build.Copy(m_old.File.Blueprint);
            blueprint.Id = new MyDefinitionId(blueprint.Id.TypeId, blueprint.Id.SubtypeId + (m_old.Inserted.Count > 0 ? "" : " (stretched)"));
            blueprint.CubeGrid = null;
            var on = Carried();
            blueprint.CubeGrids = m_old.Grids.Select(g =>
            {
                int shift = 0;
                if (g != m_grid && !on.TryGetValue(g, out shift))
                    return g.Data;
                var data = Building.Build.Copy(g.Data);
                if (g == m_grid)
                {
                    Fill(data);
                    return data;
                }
                var at = data.PositionAndOrientation ?? MyPositionAndOrientation.Default;
                at.Position = (Vector3D)at.Position + Vector3D.TransformNormal(Base6Directions.GetVector(m_way), Grid.World(m_grid.Data)) * shift * m_grid.CellSize;
                data.PositionAndOrientation = at;
                return data;
            }).ToArray();
            var model = Model.Of(m_old, blueprint, Inserted);
            foreach (var g in m_old.Grids)
                Model.Mark(model.Grids[g.Index], g == m_grid ? Kept.ToList() : g.Blocks);
            return model;
        }

        void Fill(MyObjectBuilder_CubeGrid data)
        {
            data.CubeBlocks = Kept.Select(b =>
            {
                int shift = ShiftOf(b);
                if (shift == 0)
                    return b.AsSaved;
                var moved = Building.Build.Copy(b.AsSaved);
                moved.Min = In(b.AsSaved.Min, shift);
                return moved;
            }).Concat(m_added.Select(a => a.block.AsSaved)).ToList();
            var copies = m_added.Where(a => a.among != null).ToLookup(a => a.among, a => a.block);
            data.BlockGroups = data.BlockGroups?.Select(g => new MyObjectBuilder_BlockGroup
            {
                Name = g.Name,
                Blocks = g.Blocks.SelectMany(c => At(c) is Block b ? copies[b].Select(x => x.Position).Prepend(In(c, ShiftOf(b))) : new[] { Inserted.Moved(c) }).ToList(),
            }).ToList();
            // (what the game works out again; and dents, whose corners the cut parts)
            data.ConveyorLines = null;
            data.OxygenRooms = null;
            data.Skeleton = null;
            SerializableVector3I? Moved(SerializableVector3I? plane) => plane is SerializableVector3I p ? m_slices.Within != null ? p : Inserted.Moved((Vector3I)p) : (SerializableVector3I?)null;
            data.XMirroxPlane = Moved(data.XMirroxPlane);
            data.YMirroxPlane = Moved(data.YMirroxPlane);
            data.ZMirroxPlane = Moved(data.ZMirroxPlane);
        }

        /// <summary>The grids that go with what moves on, and how far: those on its joints, and the craft docked to it, or else beside it.</summary>
        Dictionary<Grid, int> Carried()
        {
            var on = new Dictionary<Grid, int>();
            void Go(Grid with, int shift)
            {
                foreach (var g in with.Tree.Where(g => shift != 0))
                    on[g] = shift;
            }
            foreach (var g in m_grid.Children)
                Go(g, ShiftOf(g.Joint));
            // (one docked to another craft goes with that)
            var left = m_old.Grids.Where(g => g.Parent == null && g != m_grid && g.TreeBlocks > 0).ToList();
            var docks = Docks.OrderBy(d => d.locked ? 0 : 1).ToList();
            var held = m_grid.Tree.Select(g => (g, by: (int?)null)).ToDictionary(x => x.g, x => x.by);        // (the hull's own blocks go each its way)
            var craft = left.SelectMany(g => g.Tree.Select(x => (x, g))).ToDictionary(x => x.x, x => x.g);
            // (one craft at a time, so that none goes by a connector it's only near while a locked one may still say where it goes)
            while (docks.SelectMany(d => new[] { (at: d.a, from: d.b), (at: d.b, from: d.a) }).FirstOrDefault(d => held.ContainsKey(d.at.Grid) && !held.ContainsKey(d.from.Grid) && craft.ContainsKey(d.from.Grid)) is var next && next.at != null)
            {
                var (at, g) = (next.at, craft[next.from.Grid]);
                int shift = held[at.Grid] ?? (at.Grid == m_grid ? ShiftOf(at) : on.TryGetValue(at.Grid, out int by) ? by : 0);
                Go(g, shift);
                foreach (var x in g.Tree)
                    held[x] = shift;
                left.Remove(g);
            }
            foreach (var g in left)
                Go(g, Ahead(Vector3I.Round(MiddleOf(g))) > 0 ? m_by : 0);
            return on;
        }

        List<(Block a, Block b, bool locked)> m_docks;
        /// <summary>The connectors that hold each other, or are near enough to: the game saves which, and how they stand to each other once they're locked.</summary>
        List<(Block a, Block b, bool locked)> Docks => m_docks ?? (m_docks = m_old.Blocks.Where(b => b.Data is MyObjectBuilder_ShipConnector c && c.ConnectedEntityId != 0 && m_old.ById.ContainsKey(c.ConnectedEntityId))
            .Select(b => (b, m_old.ById[((MyObjectBuilder_ShipConnector)b.Data).ConnectedEntityId], ((MyObjectBuilder_ShipConnector)b.Data).MasterToSlaveTransform != null || ((MyObjectBuilder_ShipConnector)b.Data).Connected)).ToList());

        /// <summary>A docked craft that what moves on would pull off one of its connectors, as another holds it to the other side of the cut.</summary>
        Block PulledOff()
        {
            var on = Carried();
            int Shift(Block b) => b.Grid == m_grid ? ShiftOf(b) : on.TryGetValue(b.Grid, out int by) ? by : 0;
            return Docks.Where(d => d.locked && Shift(d.a) != Shift(d.b)).Select(d => d.a.Grid == m_grid ? d.b : d.a).FirstOrDefault();
        }
    }
}
