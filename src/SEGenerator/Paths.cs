using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using Microsoft.Win32;

namespace SEGenerator
{
    /// <summary>
    /// Where things live. The game and its Workshop items are found through Steam: the registry's folder, then the library
    /// whose manifest names the game. SE_GAME_DIR and SE_WORKSHOP_DIR override.
    /// </summary>
    public static class Paths
    {
        const string AppId = "244850";

        public static readonly string Library = FindLibrary();
        public static readonly string GameDir = Environment.GetEnvironmentVariable("SE_GAME_DIR") ?? Path.Combine(Library, "steamapps", "common", "SpaceEngineers");
        public static readonly string Workshop = Environment.GetEnvironmentVariable("SE_WORKSHOP_DIR") ?? Path.Combine(Library, "steamapps", "workshop", "content", AppId);
        static readonly string User = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "SpaceEngineers");
        public static readonly string LocalBlueprints = Path.Combine(User, "Blueprints", "local");
        public static readonly string LocalMods = Path.Combine(User, "Mods");

        /// <summary>The project's folder: the one above that holds generator/ (SE_GENERATOR_DIR overrides).</summary>
        public static readonly string Root = Environment.GetEnvironmentVariable("SE_GENERATOR_DIR") ?? FindRoot();
        public static readonly string Build = Path.Combine(Root, "build");
        /// <summary>The generator's own data: what a block is for, the knobs, the roles.</summary>
        public static readonly string Data = Path.Combine(Root, "generator", "data");

        static string FindLibrary()
        {
            const string usual = @"C:\Program Files (x86)\Steam";
            string steam = Registry.GetValue(@"HKEY_CURRENT_USER\Software\Valve\Steam", "SteamPath", null) as string;
            steam = steam != null && Directory.Exists(steam) ? Path.GetFullPath(steam) : usual;
            var libraries = new List<string> { steam };
            string vdf = Path.Combine(steam, "steamapps", "libraryfolders.vdf");
            if (File.Exists(vdf))
                libraries.AddRange(Regex.Matches(File.ReadAllText(vdf), "\"path\"\\s+\"([^\"]+)\"").Cast<Match>()
                    .Select(m => Path.GetFullPath(m.Groups[1].Value.Replace(@"\\", @"\"))));
            return libraries.FirstOrDefault(l => File.Exists(Path.Combine(l, "steamapps", "appmanifest_" + AppId + ".acf"))) ?? steam;
        }

        static string FindRoot()
        {
            for (var d = new DirectoryInfo(AppDomain.CurrentDomain.BaseDirectory); d != null; d = d.Parent)
                if (Directory.Exists(Path.Combine(d.FullName, "generator")))
                    return d.FullName;
            return AppDomain.CurrentDomain.BaseDirectory;
        }

        /// <summary>Writes a file whole: whoever reads it finds the old one or the new.</summary>
        internal static void Write(string file, byte[] bytes)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            string part = file + "." + Guid.NewGuid().ToString("N").Substring(0, 8) + ".part";      // (its own: another program may write the same file)
            try
            {
                File.WriteAllBytes(part, bytes);
                Place(part, file);
            }
            finally
            {
                File.Delete(part);
            }
        }

        /// <summary>Puts a finished file in another's place, in one step.</summary>
        internal static void Place(string part, string file)
        {
            const int InUse = 32, CantGo = 1175;                        // (Windows' sharing violation, and its word for that where one file replaces another)
            for (int tries = 10; ; tries--)
                try
                {
                    if (File.Exists(file))
                        File.Replace(part, file, null);
                    else
                        File.Move(part, file);
                    return;
                }
                catch (IOException e) when (tries > 0 && ((e.HResult & 0xFFFF) == InUse || (e.HResult & 0xFFFF) == CantGo))
                {
                    System.Threading.Thread.Sleep(100);                 // (a file just written may be looked through by a virus scanner)
                }
        }

        /// <summary>
        /// The file or folder a source names: corpus:ID (subscribed), sample:ID, modded:ID, game:PREFAB, local:FOLDER, file:PATH or a
        /// path; a prefab in a file of several as PATH#NAME.
        /// </summary>
        public static string Find(string source)
        {
            int at = source.IndexOf(':');
            string rest = source.Substring(at + 1);
            switch (at > 1 ? source.Substring(0, at) : "")
            {
                case "corpus": return Path.Combine(Workshop, rest);
                case "sample": return Path.Combine(Build, "sample", rest);
                case "modded": return Path.Combine(Build, "modded", rest);
                case "game": return Path.Combine(Build, "game", rest.Replace('/', '\\'));
                case "local": return Path.Combine(LocalBlueprints, rest);
                case "file": return rest;
                default: return source;
            }
        }
    }
}
