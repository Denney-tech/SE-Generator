using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Common.ObjectBuilders;
using Sandbox.Game.Entities;
using Sandbox.Game.Entities.Cube;
using SEGenerator.Blueprints;
using SEOffline;
using VRage.Game;
using VRage.Game.Entity;

namespace SEGenerator.Analysis
{
    /// <summary>A design's own grids (its main grid and what its joints carry) alive in the game, with physics. One at a time; Dispose empties it.</summary>
    public sealed class Scene : IDisposable
    {
        readonly List<MyCubeGrid> m_grids = new List<MyCubeGrid>();

        public readonly Grid Main;
        public MyCubeGrid MainGrid => m_grids[0];
        /// <summary>The live grids by the design's.</summary>
        public readonly Dictionary<Grid, MyCubeGrid> Live = new Dictionary<Grid, MyCubeGrid>();

        /// <param name="running">Every block on and no grid a station: what the design can do, rather than how it was saved.</param>
        public Scene(Model model, bool running = false)
        {
            Main = model.Main;
            var tree = model.Main.Tree.ToList();
            var saved = tree.Select(g => (MyObjectBuilder_CubeGrid)g.Data.Clone()).ToArray();
            if (running)
                foreach (var g in saved)
                {
                    g.IsStatic = false;
                    foreach (var b in g.CubeBlocks.OfType<MyObjectBuilder_FunctionalBlock>())
                        b.Enabled = true;
                }
            try
            {
                GridScene.Scene(saved, m_grids);
                for (int i = 0; i < tree.Count; i++)
                    Live[tree[i]] = m_grids[i];
            }
            catch
            {
                Dispose();
                throw;
            }
        }

        /// <summary>A block as the game placed it, or null: it has no such block, or another took its cells first.</summary>
        public MySlimBlock Placed(Block b) => b.Def != null && Live[b.Grid].GetCubeBlock(b.Position) is MySlimBlock live && live.Min == b.Min && live.BlockDefinition.Id == b.Def.Game.Id ? live : null;

        /// <summary>A block alive, or null: one the game didn't place, or that is only armour.</summary>
        public MyCubeBlock Of(Block b) => Placed(b)?.FatBlock;

        /// <summary>Whether an entity is a door's moving leaf.</summary>
        public static bool IsDoorLeaf(VRage.ModAPI.IMyEntity e)
        {
            for (var leaf = e as MyEntitySubpart; leaf != null; leaf = leaf.Parent as MyEntitySubpart)
                if (leaf.Parent is MyDoorBase)
                    return true;
            return false;
        }

        public void Dispose()
        {
            GridScene.Leave(m_grids);
            m_grids.Clear();
        }
    }
}
