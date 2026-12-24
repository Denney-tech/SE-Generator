using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;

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

        /// <summary>A file's or folder's one full path, whatever links, short names or mapped drives it was reached by; null for one that isn't there.</summary>
        public static string Real(string path)
        {
            const int Shared = 7, Existing = 3, Folders = 0x02000000;
            if (!File.Exists(path) && !Directory.Exists(path))
                return null;
            using (var file = CreateFile(Path.GetFullPath(path), 0, Shared, IntPtr.Zero, Existing, Folders, IntPtr.Zero))
            {
                var name = new StringBuilder(short.MaxValue);
                int length = file.IsInvalid ? 0 : GetFinalPathNameByHandle(file, name, name.Capacity, 0);
                if (length == 0 || length >= name.Capacity)
                    throw new IOException("can't tell where " + path + " is", new Win32Exception());
                return name.ToString().TrimEnd('\\');
            }
        }

        [DllImport("kernel32", CharSet = CharSet.Unicode, SetLastError = true)]
        static extern SafeFileHandle CreateFile(string name, int access, int share, IntPtr security, int creation, int flags, IntPtr template);
        [DllImport("kernel32", CharSet = CharSet.Unicode, SetLastError = true)]
        static extern int GetFinalPathNameByHandle(SafeFileHandle file, StringBuilder name, int length, int flags);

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
