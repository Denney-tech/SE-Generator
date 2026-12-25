using System.Collections.Generic;
using System.IO;
using System.Linq;
using Sandbox.Definitions;
using Sandbox.Game.Gui;
using SEOffline;
using VRage;
using VRage.Game;
using VRage.Input;

namespace SEGenerator
{
    /// <summary>The installed game, brought up headless by SE Offline, with the mods a design needs loaded as the game loads them.</summary>
    public static class Game
    {
        /// <summary>The loaded mods' folders.</summary>
        public static IReadOnlyList<string> Mods => Headless.Mods;

        /// <summary>The blocks the game has without mods.</summary>
        public static HashSet<MyDefinitionId> Blocks { get; private set; }

        static string s_logs;

        /// <summary>A folder for the game's log that no other running SEGenerator writes to.</summary>
        static string Logs()
        {
            for (int n = 1; ; n++)
            {
                string dir = Path.Combine(Path.GetTempPath(), n == 1 ? "SEGenerator" : "SEGenerator-" + n);
                Directory.CreateDirectory(dir);
                try
                {
                    using (File.Open(Path.Combine(dir, "SEOffline.log"), FileMode.OpenOrCreate, FileAccess.Write, FileShare.None))
                        return dir;
                }
                catch (IOException) when (n < 100)
                {
                }
            }
        }

        /// <summary>Another number for every set of definitions the game has held: what was made of others isn't what the game knows now.</summary>
        internal static int Definitions { get; private set; }

        /// <summary>The game with exactly these mods (folders). It holds one set of definitions at a time, so another set replaces them
        /// and everything asked of the old ones is dropped (Blueprints.BlockDef).</summary>
        public static void Use(IEnumerable<string> mods)
        {
            // a survival world's rooms: vents and farms draw nothing in a session without oxygen
            var settings = GridLook.Settings();
            settings.EnableOxygen = settings.EnableOxygenPressurization = true;
            if (!Headless.Use(mods, settings, s_logs ?? (s_logs = Logs())))
                return;
            // the names of blocks and what screens say, in English: the program's own start loads them, which a headless game hasn't had
            if (Blocks == null)
                MyTexts.LoadTexts(Path.Combine(VRage.FileSystem.MyFileSystem.ContentPath, "Data", "Localization"));
            // where the game says that a grid has more shapes than physics takes: made as MyHud.LoadData makes it, with a server's input
            if (MyInput.Static == null)
                MyInput.Initialize(new MyNullInput());
            if (MyHud.Notifications == null)
                MyHud.Notifications = new MyHudNotifications();
            Blueprints.BlockDef.Forget();
            Definitions++;
            if (Mods.Count == 0 && Blocks == null)
                Blocks = new HashSet<MyDefinitionId>(MyDefinitionManager.Static.GetAllDefinitions().OfType<MyCubeBlockDefinition>().Select(d => d.Id), MyDefinitionId.Comparer);
        }
    }
}
