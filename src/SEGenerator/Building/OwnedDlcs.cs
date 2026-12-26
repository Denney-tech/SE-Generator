using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text.Json;
using SEOffline;

namespace SEGenerator.Building
{
    /// <summary>
    /// The DLCs this computer's Steam user owns, as the game asks Steam (SE Offline's DlcCheck). It's asked in a process of its own, whose
    /// words are thrown away, as Steam's library prints the account's number; only the names are kept, under build/.
    /// </summary>
    public static class OwnedDlcs
    {
        public const string Command = "dlcs-owned";
        const int NoSteam = 3, GameRuns = 4, Patience = 300000;

        static readonly string Kept = Path.Combine(Paths.Build, "generator", "dlcs-owned.json");

        /// <summary>The names, and when Steam said so. Asked anew, what it said last stands where it can't be heard.</summary>
        public static (string[] owned, string asked) Get(bool anew = false) => Get(anew, out _);

        /// <param name="isStale">Steam couldn't be asked: it's the last answer.</param>
        public static (string[] owned, string asked) Get(bool anew, out bool isStale)
        {
            isStale = false;
            var known = Read();
            if (!anew && known != null)
                return known.Value;
            try
            {
                return Heard();
            }
            catch (UserError) when (known != null)
            {
                isStale = true;
                return known.Value;
            }
        }

        static (string[] owned, string asked) Heard()
        {
            string part = Path.Combine(Path.GetTempPath(), "SEGenerator-dlcs-" + Guid.NewGuid().ToString("N") + ".json");
            try
            {
                Ask(part);
                using (var json = JsonDocument.Parse(File.ReadAllBytes(part)))
                {
                    var all = json.RootElement.GetProperty("dlcs").EnumerateArray().ToLookup(d => d.GetProperty("owned").GetBoolean(), d => d.GetProperty("name").GetString());
                    var (owned, asked) = (all[true].OrderBy(n => n, StringComparer.Ordinal).ToArray(), DateTime.Now.ToString("s"));
                    Directory.CreateDirectory(Path.GetDirectoryName(Kept));
                    File.WriteAllText(Kept, JsonSerializer.Serialize(new { owned, not_owned = all[false].OrderBy(n => n, StringComparer.Ordinal), @checked = asked, source = "steam" }));
                    return (owned, asked);
                }
            }
            finally
            {
                File.Delete(part);
            }
        }

        static (string[], string)? Read()
        {
            try
            {
                if (File.Exists(Kept))
                    using (var json = JsonDocument.Parse(File.ReadAllBytes(Kept)))
                        return (json.RootElement.GetProperty("owned").EnumerateArray().Select(d => d.GetString()).ToArray(), json.RootElement.TryGetProperty("checked", out var at) ? at.GetString() : "");
            }
            catch (Exception e) when (e is IOException || e is JsonException || e is InvalidOperationException || e is System.Collections.Generic.KeyNotFoundException)
            {
                // (asked again)
            }
            return null;
        }

        static void Ask(string file)
        {
            var how = new ProcessStartInfo(typeof(OwnedDlcs).Assembly.Location, Command + " \"" + file + "\"") { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true };
            using (var p = Process.Start(how))
            {
                p.OutputDataReceived += (s, e) => { };
                p.ErrorDataReceived += (s, e) => { };
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
                if (!p.WaitForExit(Patience))
                {
                    p.Kill();
                    throw new UserError("Steam wasn't heard from");
                }
                if (p.ExitCode != 0 || !File.Exists(file))
                    throw new UserError(p.ExitCode == GameRuns ? "Space Engineers is running, so which DLCs are owned is asked once it's closed" : p.ExitCode == NoSteam ? "Steam didn't answer (is it running and signed in?)" : "asking Steam failed");
            }
        }

        /// <summary>What the other process does.</summary>
        internal static int Answer(string file)
        {
            Game.Use(new string[0]);
            return DlcCheck.Run(file);
        }
    }
}
