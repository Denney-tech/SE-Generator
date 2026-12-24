using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using Sandbox.Definitions;
using SEOffline;
using VRage.Game;

namespace SEGenerator
{
    /// <summary>The installed game, brought up headless by SE Offline, with the mods a design needs loaded as the game loads them.</summary>
    public static class Game
    {
        static bool s_started;
        static string s_mods = "";

        /// <summary>The loaded mods' folders.</summary>
        public static IReadOnlyList<string> Mods { get; private set; } = new string[0];

        /// <summary>The blocks the game has without mods.</summary>
        public static HashSet<MyDefinitionId> Blocks { get; private set; }

        /// <summary>Brings the game up with exactly these mods (folders). The game holds one set of definitions at a time, so
        /// another set replaces them, and everything asked of the old ones is dropped (Blueprints.BlockDef).</summary>
        public static void Use(IEnumerable<string> modFolders)
        {
            var mods = modFolders.Select(Path.GetFullPath).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
            string key = string.Join("|", mods);
            if (s_started && key == s_mods)
                return;
            if (!s_started)
                Engine.Start(Path.Combine(Path.GetTempPath(), "SEGenerator"), new MyObjectBuilder_SessionSettings());
            else
                MyDefinitionManager.Static.UnloadData();
            Engine.LoadDefinitions(mods.Select(d =>
            {
                var c = new MyModContext();
                c.Init(Path.GetFileName(d), null, d);
                return c;
            }).ToList());
            if (!s_started)
                Engine.CreateRealSession(GridLook.Settings());
            else                                            // (a new session does the same)
                typeof(MyDefinitionManager).GetMethod("LoadPostProcess", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public)
                    .Invoke(MyDefinitionManager.Static, null);
            Blueprints.BlockDef.Forget();
            if (mods.Count == 0)
                Blocks = Blocks ?? new HashSet<MyDefinitionId>(MyDefinitionManager.Static.GetAllDefinitions().OfType<MyCubeBlockDefinition>().Select(d => d.Id), MyDefinitionId.Comparer);
            s_started = true;
            s_mods = key;
            Mods = mods;
        }
    }
}
