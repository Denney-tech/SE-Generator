using System;
using System.Collections.Generic;
using System.Linq;
using Havok;
using Sandbox.Engine.Physics;
using Sandbox.Game.Entities;
using SEGenerator.Blueprints;
using SEOffline;
using VRage.Game;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// How a design's docked craft leave: each slid straight along one of the carrier's axes, in the game's physics. What's in the way are the blocks the
    /// columns ahead of its own body meet; doors are open.
    /// </summary>
    public sealed class WaysOut
    {
        const double Column = 0.5, Thin = 0.1;          // metres: the columns' spacing (a small grid's cell), and their radius
        const double Beyond = 5;                        // ... past everything

        /// <summary>{a craft's root grid: {a way in the carrier's axes: the blocks in it}}.</summary>
        public readonly Dictionary<int, Dictionary<Direction, HashSet<Block>>> Craft = new Dictionary<int, Dictionary<Direction, HashSet<Block>>>();
        readonly Dictionary<Grid, Grid> m_roots;

        public WaysOut(Model model)
        {
            var standing = model.Grids.Where(g => g.Blocks.Count > 0).ToList();
            m_roots = standing.ToDictionary(g => g, RootOf);
            var roots = standing.Where(g => g.Parent == null && g != model.Main).ToList();
            if (roots.Count == 0)
                return;
            var live = new List<MyCubeGrid>();
            try
            {
                GridScene.Scene(standing.Select(g =>
                {
                    var saved = (MyObjectBuilder_CubeGrid)g.Data.Clone();
                    saved.IsStatic = true;
                    return saved;
                }).ToArray(), live);
                var its = live.Select((g, i) => (g, i)).ToDictionary(g => (VRage.ModAPI.IMyEntity)g.g, g => standing[g.i]);
                var main = live[standing.IndexOf(model.Main)].WorldMatrix;
                var middles = roots.ToDictionary(r => r, r => PointsOf(r, live, standing, main));
                var all = standing.SelectMany(g => PointsOf(g, live, standing, main, own: true)).ToList();
                var box = BoundingBoxD.CreateFromPoints(all);
                foreach (var root in roots)
                    Craft[root.Index] = Base6Directions.EnumDirections.ToDictionary(d => d, d => InTheWay(root, middles[root], d, box, main, its));
            }
            finally
            {
                GridScene.Leave(live);
            }
        }

        static Grid RootOf(Grid g)
        {
            while (g.Parent != null)
                g = g.Parent;
            return g;
        }

        // points a column apart all through the cells of a craft's blocks, in the carrier's own metres
        static List<Vector3D> PointsOf(Grid root, List<MyCubeGrid> live, List<Grid> standing, MatrixD main, bool own = false)
        {
            var inverse = MatrixD.Invert(main);
            var points = new List<Vector3D>();
            foreach (var g in own ? new[] { root } : root.Tree.Where(standing.Contains))
            {
                var turn = live[standing.IndexOf(g)].WorldMatrix * inverse;
                int n = own ? 1 : Math.Max(1, (int)Math.Round(g.CellSize / Column));
                foreach (var c in g.Cells.Keys)
                    for (int x = 0; x < n; x++)
                        for (int y = 0; y < n; y++)
                            for (int z = 0; z < n; z++)
                                points.Add(Vector3D.Transform((new Vector3D(c) + (new Vector3D(x, y, z) + 0.5) / n - 0.5) * g.CellSize, turn));
            }
            return points;
        }

        HashSet<Block> InTheWay(Grid root, List<Vector3D> points, Direction way, BoundingBoxD all, MatrixD main, Dictionary<VRage.ModAPI.IMyEntity, Grid> grids)
        {
            var ahead = new Vector3D(Base6Directions.GetVector(way));
            int axis = Enumerable.Range(0, 3).First(i => Base6Directions.GetIntVector(way)[i] != 0), a = (axis + 1) % 3, b = (axis + 2) % 3;
            double end = (ahead.Dot(all.Center) + all.HalfExtents.GetDim(axis)) + Beyond;
            var found = new HashSet<Block>();
            var hits = new List<HkBodyCollision>();
            foreach (var column in points.GroupBy(p => ((int)Math.Floor(p.GetDim(a) / Column), (int)Math.Floor(p.GetDim(b) / Column))))
            {
                var from = column.OrderBy(p => p.Dot(ahead)).First();
                double length = end - from.Dot(ahead);
                Vector3D start = Vector3D.Transform(from, main), along = Vector3D.TransformNormal(ahead * length, main);
                var shape = (HkShape)new HkCapsuleShape(Vector3.Zero, (Vector3)along, (float)Thin);
                try
                {
                    hits.Clear();
                    var turn = Quaternion.Identity;
                    MyPhysics.GetPenetrationsShape(shape, ref start, ref turn, hits, MyPhysics.CollisionLayers.DefaultCollisionLayer);
                }
                finally
                {
                    shape.RemoveReference();
                }
                var met = new List<Block>();
                bool any = false;                               // (its cells are fuller than its blocks: nothing of it may be in the column)
                foreach (var h in hits)
                {
                    var entity = h.GetCollisionEntity();
                    if (entity == null || Scene.IsDoorLeaf(entity) || !(entity.GetTopMostParent() is MyCubeGrid top) || !grids.TryGetValue(top, out var grid))
                        continue;
                    if (m_roots[grid] == root)
                        any = true;
                    else if (BlockOf(h, entity, top, grid) is Block block)
                        met.Add(block);
                }
                if (any)
                    found.UnionWith(met);
            }
            return found;
        }

        static Block BlockOf(HkBodyCollision hit, VRage.ModAPI.IMyEntity entity, MyCubeGrid live, Grid grid)
        {
            // (a part of a block that moves is that block's)
            for (var e = entity; e != null; e = e.Parent)
                if (e is MyCubeBlock fat)
                    return grid.Cells.TryGetValue(fat.Position, out var of) ? of : null;
            var slim = live.Physics.Shape.GetBlockFromShapeKey(hit.ShapeKey);
            return slim != null && grid.Cells.TryGetValue(slim.Position, out var b) ? b : null;
        }

        /// <summary>The ways a craft has clear of all but other craft.</summary>
        public IEnumerable<Direction> ClearOf(int craft) => Craft[craft].Where(w => w.Value.All(b => Craft.ContainsKey(m_roots[b.Grid].Index))).Select(w => w.Key);

        /// <summary>The craft that leave one after another, each with its way; those not there can't.</summary>
        public List<(int craft, Direction way)> Order()
        {
            var left = new SortedSet<int>(Craft.Keys);
            var order = new List<(int, Direction)>();
            while (true)
            {
                var next = left.Select(c => (craft: c, ways: ClearOf(c).Where(w => Craft[c][w].All(b => !left.Contains(m_roots[b.Grid].Index))).ToList())).FirstOrDefault(c => c.ways?.Count > 0);
                if (next.ways == null)
                    return order;
                order.Add((next.craft, next.ways[0]));
                left.Remove(next.craft);
            }
        }
    }
}
