using System.Collections.Generic;
using System.IO;
using System.Linq;
using Sandbox.Definitions;
using SEOffline;
using VRage.Game;

namespace SEGenerator
{
    /// <summary>The installed game, brought up headless by SE Offline, with the mods a design needs loaded as the game loads them.</summary>
    public static class Game
    {
        /// <summary>The loaded mods' folders.</summary>
        public static IReadOnlyList<string> Mods => Headless.Mods;

        /// <summary>The blocks the game has without mods.</summary>
        public static HashSet<MyDefinitionId> Blocks { get; private set; }

        /// <summary>The game with exactly these mods (folders). It holds one set of definitions at a time, so another set replaces them
        /// and everything asked of the old ones is dropped (Blueprints.BlockDef).</summary>
        public static void Use(IEnumerable<string> mods)
        {
            if (!Headless.Use(mods, logDir: Path.Combine(Path.GetTempPath(), "SEGenerator")))
                return;
            Blueprints.BlockDef.Forget();
            if (Mods.Count == 0 && Blocks == null)
                Blocks = new HashSet<MyDefinitionId>(MyDefinitionManager.Static.GetAllDefinitions().OfType<MyCubeBlockDefinition>().Select(d => d.Id), MyDefinitionId.Comparer);
        }
    }
}
