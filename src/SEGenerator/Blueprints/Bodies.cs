using System;
using System.Collections.Generic;
using System.Linq;
using Havok;
using Sandbox.Engine.Physics;
using Sandbox.Game.Entities;
using SEOffline;
using VRage.Game;
using VRage.ObjectBuilders.Private;
using VRageMath;

namespace SEGenerator.Blueprints
{
    /// <summary>What blocks are made of to the game's physics: one of each asked for stands alone, far from any scene.</summary>
    static class Bodies
    {
        const double Away = 1e6;                // metres
        const double Apart = 200;               // ... more than any flame is long
        const int Row = 10;

        static readonly Dictionary<BlockDef, MyCubeGrid> s_known = new Dictionary<BlockDef, MyCubeGrid>();
        static readonly List<HkBodyCollision> s_found = new List<HkBodyCollision>();

        /// <summary>Whether a capsule meets a block: in cells from the block's middle, in its own axes.</summary>
        public static bool Meets(BlockDef def, Vector3D from, Vector3D to, double radius)
        {
            if (!s_known.TryGetValue(def, out var grid))
                s_known[def] = grid = Stand(def, s_known.Count);
            if (grid?.Physics == null)
            {
                // (one the game can't place alone: its cells are all that's known)
                var box = new BoundingBoxD(new Vector3D(def.Game.Size) / -2 - radius, new Vector3D(def.Game.Size) / 2 + radius);
                var line = new LineD(from, to);
                return box.Contains(from) != ContainmentType.Disjoint || line.Length > 1e-6 && box.Intersects(ref line);
            }
            var block = grid.CubeBlocks.First();
            var middle = new Vector3D(block.Min + block.Max) / 2;
            Vector3D a = Vector3D.Transform((from + middle) * grid.GridSize, grid.WorldMatrix), b = Vector3D.Transform((to + middle) * grid.GridSize, grid.WorldMatrix);
            float r = (float)(radius * grid.GridSize);
            var shape = Vector3D.DistanceSquared(a, b) < 1e-9 ? (HkShape)new HkSphereShape(r) : (HkShape)new HkCapsuleShape(Vector3.Zero, b - a, r);
            try
            {
                s_found.Clear();
                var turn = Quaternion.Identity;
                MyPhysics.GetPenetrationsShape(shape, ref a, ref turn, s_found, MyPhysics.CollisionLayers.DefaultCollisionLayer);     // (as MyThrust looks for what it burns)
                return s_found.Count > 0;
            }
            finally
            {
                shape.RemoveReference();
            }
        }

        static MyCubeGrid Stand(BlockDef def, int place)
        {
            if (def.Fault != null)
                return null;
            var block = (MyObjectBuilder_CubeBlock)MyObjectBuilderSerializerKeen.CreateNewObject(def.Game.Id);
            block.BlockOrientation = MyBlockOrientation.Identity;
            var at = new Vector3D(Away + place % Row * Apart, place / Row % Row * Apart, place / Row / Row * Apart);
            // (without a paste's new ids: there are none, and the game trips over a timer that has no toolbar yet)
            var grid = GridScene.Load(new MyObjectBuilder_CubeGrid
            {
                GridSizeEnum = def.Game.CubeSize, IsStatic = true, DisplayName = "body", CubeBlocks = new List<MyObjectBuilder_CubeBlock> { block },
                PositionAndOrientation = new VRage.MyPositionAndOrientation(at, Vector3.Forward, Vector3.Up),
            }, true);
            MyEntities.Add(grid, true);
            return grid;
        }

        /// <summary>The definitions were loaded anew, and every grid is gone.</summary>
        internal static void Forget() => s_known.Clear();
    }
}
