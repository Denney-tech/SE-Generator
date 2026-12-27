using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.ExceptionServices;
using System.Text.Json;
using System.Text.Json.Nodes;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using SEGenerator.Editing;

namespace SEGenerator.Serving
{
    /// <summary>What the page does, from the command line: a build of its settings again, a hand-edited design checked, a word on the analysis.</summary>
    static class Commands
    {
        /// <summary>SEGenerator replay [FILE]: a build of the settings the page exported, or of its last.</summary>
        public static int Replay(List<string> args)
        {
            string file = args.Count == 0 ? Path.Combine(Builder.Folder, "last-request.json") : args.Count == 1 ? args[0] : throw new UserError("replay takes one file");
            var said = Shared.Read(file) ?? throw new UserError(file + " can't be read, or isn't a request");
            var request = said.TryGetProperty("request", out var its) && its.ValueKind == JsonValueKind.Object ? its : said;
            if (request.TryGetProperty("src", out var shared) && shared.ValueKind == JsonValueKind.String && shared.GetString() == "shared")
                throw new UserError("the settings name no design of their own");
            string source = SharedPages.Whole(Builder.Text(request, "src"));
            var whole = JsonNode.Parse(request.GetRawText()).AsObject();
            whole["src"] = source;
            if (whole["chain"] is JsonObject chain && (string)chain["source"] is string first && first != "")
                chain["source"] = SharedPages.Whole(first);
            request = JsonSerializer.SerializeToElement(whole);
            if (SharedPages.Claim(source, out bool claimed) is string busy)
                throw new UserError(busy);
            Dictionary<string, object> came;
            bool isShown;
            try
            {
                came = Builder.Run(request);
                isShown = SharedPages.Publish(source, request, came);       // (before another's may begin)
            }
            finally
            {
                if (claimed)
                    SharedPages.Release();
            }
            if (isShown)
                Console.WriteLine("  shown in the shared instance's pages");
            bool isBuilt = (string)came["status"] == "built";
            foreach (string line in Told(came))
                (isBuilt ? Console.Out : Console.Error).WriteLine("  " + line);
            if (came.TryGetValue("chain_error", out var unkept))
                Console.Error.WriteLine("  " + NotKept + unkept);
            return isBuilt && unkept == null && !Told(came).Any(l => l.StartsWith("fault: ")) ? 0 : 1;
        }

        const string NotKept = "the blueprint is written, but isn't kept in its chain: ";

        /// <summary>A build of the command line's: shown in the pages of a shared instance, and kept as a generation where a chain is named.</summary>
        /// <param name="args">What was asked, in options.</param>
        /// <param name="chain">Where in a chain it goes (Chains.Place); null for in none.</param>
        public static Building.Product Build(string source, IReadOnlyList<string> args, JsonObject chain, Func<Building.Product> build)
        {
            source = SharedPages.Whole(source);
            var asked = Orders.Restated(args, source);
            if (chain != null)
                asked["chain"] = chain;
            var request = JsonSerializer.SerializeToElement(asked);
            if (SharedPages.Claim(source, out bool claimed) is string busy)
                throw new UserError(busy);
            Building.Product built = null;
            Dictionary<string, object> came;
            Exception why;
            bool isShown;
            try
            {
                came = Builder.Tried(request, args, () => built = build(), out why);
                isShown = SharedPages.Publish(source, asked, came);         // (before another's may begin)
            }
            finally
            {
                if (claimed)
                    SharedPages.Release();
            }
            if (why != null)
                ExceptionDispatchInfo.Capture(why).Throw();
            if (came.TryGetValue("chain", out var kept) && kept is JsonObject its)
                Console.WriteLine("  generation {0} of chain {1}: {2}", its["gens"].AsArray().Count, its["id"], came["bp"]);
            if (isShown)
                Console.WriteLine("  shown in the shared instance's pages");
            if (came.TryGetValue("chain_error", out var unkept))
                throw new UserError(NotKept + unkept);
            return built;
        }

        static IEnumerable<string> Told(Dictionary<string, object> came)
        {
            yield return came["status"] + " in " + came["seconds"] + " s" + (came.TryGetValue("bp", out var bp) ? ": " + bp : "");
            if (came.TryGetValue("message", out var message))
                yield return (string)message;
            if (came.TryGetValue("report", out var report))
                foreach (string line in (IEnumerable<string>)report)
                    yield return line;
            if (came.TryGetValue("log", out var log))
                foreach (var line in (List<string[]>)log)
                    yield return line[0] == "note" ? line[1] : line[0] + ": " + line[1];
        }

        /// <summary>SEGenerator validate [--apply DIR] BASE EDITED: an edited design against the one it was made from; its repairs made, on asking.</summary>
        public static int Validate(List<string> args)
        {
            string to = null;
            int at = args.IndexOf("--apply");
            if (at >= 0 && at + 1 < args.Count)
            {
                to = args[at + 1];
                args.RemoveRange(at, 2);
            }
            if (args.Count != 2)
                throw new UserError("validate takes [--apply DIR], what the edits began from, and the edited design");
            var held = to == null ? new List<IDisposable>() : Cli.Hold(args);
            try
            {
                return Validate(args, to);
            }
            finally
            {
                held.ForEach(h => h.Dispose());
            }
        }

        static int Validate(List<string> args, string to)
        {
            var valid = new Validation(new Design(Model.Read(args[0])), args[1], Model.Read(args[1]));
            foreach (var c in valid.Checks)
                Console.WriteLine("  {0,-8} {1}: {2}", c.State.ToString().ToLowerInvariant(), c.Name, c.Detail);
            string repairs = JsonSerializer.Serialize(valid.Repairs.Select(e => e.AsWritten));
            if (to != null && valid.Repairs.Count > 0)
            {
                Cli.Clear(to, builds: true);
                Editor.Change(args[1], repairs, to, out string path);
                Console.WriteLine("  {0} repairs made, written to {1}", valid.Repairs.Count, path);
            }
            else if (valid.Repairs.Count > 0)
                Console.WriteLine("  repairs: " + repairs);
            return valid.Checks.Any(c => c.State == Validation.State.Problem) ? 1 : 0;
        }

        /// <summary>SEGenerator tune [--apply NAME=VALUE|--reset [NAME]]: other values for the analysis's thresholds, tried on what's said of the designs; or one given.</summary>
        public static int Tune(List<string> args)
        {
            if (args.Count == 2 && args[0] == "--apply")
            {
                var at = args[1].Split('=');
                if (at.Length != 2 || !double.TryParse(at[1], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out double value))
                    throw new UserError("--apply takes NAME=VALUE");
                Tuned.Put(at[0], value);
            }
            else if (args.Count > 0 && args.Count < 3 && args[0] == "--reset")
                Tuned.Reset(args.ElementAtOrDefault(1));
            else if (args.Count > 0)
                throw new UserError("tune takes --apply NAME=VALUE, or --reset [NAME]");
            else
            {
                Tuning.Preview(out var lines);
                foreach (string line in lines)
                    Console.WriteLine("  " + line);
                return 0;
            }
            foreach (var t in Tuned.All)
                Console.WriteLine("  {0,-32} {1,-8:0.###} {2}{3}", t.Name, t.Value, t.Label, t.Value == t.Usual ? "" : " (usually " + t.Usual.ToString("0.###") + ")");
            return 0;
        }

        /// <summary>SEGenerator correct SOURCE [room N LABEL|--clear]: what's said of a design's analysis, and a word more, or one taken back.</summary>
        public static int Correct(List<string> args)
        {
            if (args.Count != 1 && !(args.Count == 4 && args[1] == "room" && int.TryParse(args[2], out _)))
                throw new UserError("correct takes a design, and room N LABEL, or room N --clear");
            var rows = args.Count == 1 ? Owner.Said(Model.Read(args[0])) : Owner.Say(JsonSerializer.SerializeToElement(new { src = args[0], kind = "room kind", room = int.Parse(args[2]), value = args[3] == "--clear" ? null : args[3] }));
            foreach (var row in rows)
                Console.WriteLine("  " + System.Text.Encoding.UTF8.GetString(Answer.Bytes(row)));
            if (rows.Count == 0)
                Console.WriteLine("  nothing is said of it");
            return 0;
        }
    }
}
