using System;
using System.Collections.Generic;
using Sandbox.Game.Entities;
using Sandbox.Game.Entities.Cube;
using SEOffline;
using VRageMath;

namespace SEGenerator.Blueprints
{
    /// <summary>The block a player gets on the far side of a mirror plane, as the game's symmetry mode turns it.</summary>
    public readonly struct Mirrored
    {
        /// <summary>The block itself, or its mirrored twin.</summary>
        public readonly BlockDef Def;
        public readonly MyBlockOrientation Orientation;

        Mirrored(BlockDef def, MyBlockOrientation orientation)
        {
            Def = def;
            Orientation = orientation;
        }

        /// <summary>What a block becomes across a plane normal to an axis (0 X, 1 Y, 2 Z); null for one the game can't place alone.</summary>
        internal static Mirrored? Ask(BlockDef def, MyBlockOrientation orientation, int axis)
        {
            const int Away = 40;                    // cells to the plane: clear of any block
            if (def.Fault != null)
                return null;
            var grid = GridScene.Single(def.Game);
            try
            {
                var plane = Vector3I.Zero;
                plane[axis] = Away;
                grid.XSymmetryPlane = axis == 0 ? plane : (Vector3I?)null;
                grid.YSymmetryPlane = axis == 1 ? plane : (Vector3I?)null;
                grid.ZSymmetryPlane = axis == 2 ? plane : (Vector3I?)null;
                var gizmo = new MyCubeBuilderGizmo();
                var here = gizmo.SpaceDefault;
                var there = gizmo.Spaces[1 + axis];
                orientation.GetMatrix(out here.m_localMatrixAdd);
                here.m_blockDefinition = def.Game;
                here.m_addDir = Vector3I.Zero;                      // (building off a face shifts a block; one already placed isn't)
                gizmo.EnableGizmoSpaces(def.Game, grid, true);
                var block = there.m_blockDefinition;
                if (block == null)
                    return null;
                Matrix pose = there.m_localMatrixAdd;
                return new Mirrored(BlockDef.Of(block), new MyBlockOrientation(Base6Directions.GetClosestDirection(pose.Forward), Base6Directions.GetClosestDirection(pose.Up)));
            }
            finally
            {
                GridScene.Close(grid);
            }
        }
    }
}
