using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Editing
{
    public sealed partial class Editor
    {
        /// <summary>A room as an edit takes it: its open cells, what stands in it, the doors in its walls, and how many cells of wall it has each way.</summary>
        internal sealed class RoomSeen
        {
            public HashSet<Vector3I> Cells;
            public IReadOnlyList<Block> Blocks, Doors;
            public Dictionary<string, int> Walls;
        }

        /// <summary>The room at an open cell of a grid.</summary>
        internal RoomSeen Look(int grid, Vector3I cell)
        {
            if (grid < 0 || grid >= m_sites.Length)
                throw new UserError("there's no grid " + grid);
            try
            {
                var site = SiteOf(grid);
                var cells = RoomAt(AirOf(site), cell);
                var faces = cells.SelectMany(c => SEGenerator.Analysis.Cells.Around.Select(d => (way: d, block: At(site, c.Next(d))))).Where(f => f.block != null && IsShell(f.block)).ToList();
                string Way(Base6Directions.Direction d) => Base6Directions.GetIntVector(d) is var v && v.X + v.Y + v.Z > 0 ? "+" + "xyz"[v.X != 0 ? 0 : v.Y != 0 ? 1 : 2] : "-" + "xyz"[v.X != 0 ? 0 : v.Y != 0 ? 1 : 2];
                IReadOnlyList<Block> InTurn(IEnumerable<Block> blocks) => blocks.Distinct().OrderBy(b => b.Min.X).ThenBy(b => b.Min.Y).ThenBy(b => b.Min.Z).ToList();
                return new RoomSeen { Cells = cells, Blocks = InTurn(Standing(site, cells)), Doors = InTurn(faces.Where(f => f.block.IsDoor).Select(f => f.block)), Walls = faces.GroupBy(f => Way(f.way)).OrderBy(g => g.Key).ToDictionary(g => g.Key, g => g.Count()) };
            }
            catch (Refused e)
            {
                throw new UserError(e.Message);
            }
        }
    }
}
