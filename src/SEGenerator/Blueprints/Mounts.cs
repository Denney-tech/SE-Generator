using System.Collections.Generic;
using System.Linq;
using Sandbox.Game.Entities;
using VRageMath;

namespace SEGenerator.Blueprints
{
    /// <summary>What holds a grid together: mount points that meet, by the game's own test. A block that joins nothing falls off on pasting.</summary>
    public static class Mounts
    {
        /// <summary>Whether a block's side holds the one beyond it, both built as far as they are. One nobody defines holds on every side.</summary>
        public static bool Joined(Block a, Block b, Base6Directions.Direction side)
        {
            if (a.Def == null || b.Def == null)
                return true;
            MyBlockOrientation turnA = a.Orientation, turnB = b.Orientation;
            Vector3I atA = a.Position, atB = b.Position, way = Base6Directions.GetIntVector(side);
            return MyCubeGrid.CheckMountPointsForSide(a.Def.Game, a.Def.Game.GetBuildProgressModelMountPoints(a.Data.BuildPercent), ref turnA, ref atA, ref way,
                b.Def.Game, b.Def.Game.GetBuildProgressModelMountPoints(b.Data.BuildPercent), ref turnB, ref atB);
        }

        /// <summary>The blocks that hold a block, each once.</summary>
        public static IEnumerable<Block> Of(Block b, IReadOnlyDictionary<Vector3I, Block> cells)
        {
            var seen = new HashSet<Block> { b };
            foreach (var c in b.Cells())
                foreach (var side in Base6Directions.EnumDirections)
                    if (cells.TryGetValue(c + Base6Directions.GetIntVector(side), out var other) && !seen.Contains(other) && Joined(b, other, side))
                    {
                        seen.Add(other);
                        yield return other;
                    }
        }

        /// <summary>The pieces a grid's blocks hold together in, the biggest first: one, for a grid that stays whole.</summary>
        public static List<List<Block>> Parts(IEnumerable<Block> blocks, IReadOnlyDictionary<Vector3I, Block> cells)
        {
            var seen = new HashSet<Block>();
            var parts = new List<List<Block>>();
            foreach (var first in blocks)
            {
                if (!seen.Add(first))
                    continue;
                var part = new List<Block> { first };
                for (int i = 0; i < part.Count; i++)
                    part.AddRange(Of(part[i], cells).Where(seen.Add));
                parts.Add(part);
            }
            return parts.OrderByDescending(p => p.Count).ToList();
        }
    }
}
