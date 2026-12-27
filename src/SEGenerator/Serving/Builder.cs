using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Threading;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using SEGenerator.Building;

namespace SEGenerator.Serving
{
    /// <summary>The page's builds: one at a time, each logged, kept among the recent ones and in its chain.</summary>
    static class Builder
    {
        /// <summary>What the viewer keeps of its builds.</summary>
        public static readonly string Folder = Path.Combine(Paths.Build, "generator", "viewer");
        static readonly string s_builds = Path.Combine(Paths.Build, "generator", "built");
        static int s_running;

        public static void Add(Server server)
        {
            server.On("/api/build", a => Build(server, a));
            server.On("/api/chain", a => Answer.Json(Chains.Load(a["id"])));
            server.On("/api/recents", a => Answer.Json(Recents.All()));
            server.On("/api/recents/pin", a =>
            {
                Recents.Pin(a.Text("id"), a.Flag("pinned"));
                return Answer.Json(new { ok = true });
            });
        }

        static JsonElement Field(JsonElement of, string field) => of.ValueKind == JsonValueKind.Object && of.TryGetProperty(field, out var v) ? v : default;
        public static string Text(JsonElement of, string field) => Field(of, field) is var v && v.ValueKind == JsonValueKind.String ? v.GetString() : "";
        public static string Hash(string text)
        {
            using (var sha = System.Security.Cryptography.SHA1.Create())
                return string.Concat(sha.ComputeHash(Encoding.UTF8.GetBytes(text)).Take(6).Select(b => b.ToString("x2")));
        }

        static Answer Build(Server server, Asked asked)
        {
            if (!asked.IsPost)
                return Answer.Error("a build is posted", 405);
            var request = asked.Json;                                   // (read before its turn)
            long claim = 0;
            string running = Interlocked.CompareExchange(ref s_running, 1, 0) != 0 ? "a build is already running: wait for it to finish" : null;
            if (running == null && (running = Shared.Claim(Text(request, "src"), out claim)) != null)
                s_running = 0;                                          // (the command line's)
            if (running != null)
                return Answer.Json(new { status = "error", busy = true, message = running }, 409);
            try
            {
                var said = server.InGame(() => Run(request));
                return Answer.Json(said, (string)said["status"] == "error" ? 500 : 200);
            }
            finally
            {
                Shared.Release(claim);
                s_running = 0;
            }
        }

        /// <summary>Makes a build as the page asks for it, and says of it what the page shows.</summary>
        public static Dictionary<string, object> Run(JsonElement request)
        {
            Paths.Write(Path.Combine(Folder, "last-request.json"), Answer.Bytes(request));
            var options = new List<string>();
            var held = new List<IDisposable>();
            Dictionary<string, object> said;
            Exception why;
            try
            {
                said = Tried(request, options, () =>
                {
                    string source = Text(request, "src");
                    if (source == "")
                        throw new UserError("no source is named (src)");
                    string folder = Path.Combine(s_builds, Cli.FileName(source, ""), Hash(request.GetRawText()));
                    options.AddRange(Orders.Of(request, folder));
                    var left = Cli.Asked(options.ToArray(), out var ask);
                    if (left.Length > 0)
                        throw new UserError("these aren't options of a build: " + string.Join(" ", left));
                    held = Cli.Hold(ask.Beside(source).Prepend(source));
                    Building.Build.Clear(folder);
                    var model = Model.Read(source, ask.Beside(source));
                    Editing.HandWork.Mark(model);
                    return Product.Of(model, ask, folder, line => { });
                }, out why);
            }
            finally
            {
                held.ForEach(h => h.Dispose());
            }
            if ((string)said["status"] == "error")
                Console.Error.WriteLine("/api/build: {0}", why);
            if ((string)said["status"] == "built" && Field(request, "live").ValueKind != JsonValueKind.True)
                Recents.Add(request, (string)said["name"], (string)said["bp"]);
            Log(request, options, said);
            return said;
        }

        /// <summary>Makes a build, and says of it, or of why there's none, what the page shows.</summary>
        /// <param name="options">The command line's, for what's asked already; the build may fill it in.</param>
        /// <param name="why">What stopped it.</param>
        public static Dictionary<string, object> Tried(JsonElement request, IReadOnlyList<string> options, Func<Product> build, out Exception why)
        {
            var said = new Dictionary<string, object>();
            var clock = Stopwatch.StartNew();
            why = null;
            try
            {
                Tell(said, build(), request, options);
            }
            catch (Exception e)
            {
                Stopped(said, why = e, options);
            }
            said["seconds"] = Math.Round(clock.Elapsed.TotalSeconds, 1);
            return said;
        }

        static void Stopped(Dictionary<string, object> said, Exception why, IReadOnlyList<string> options)
        {
            switch (why)
            {
                case NotMet e:
                    (said["status"], said["report"], said["allow"]) = ("paused", e.Lines, new string[0]);
                    said["options"] = options.Contains("--no-symmetry") ? new[] { "most" } : new[] { "most", "asymmetric" };
                    said["fixes"] = e.Lines.SelectMany(l => Fixes.In(l, options, stages: false)).ToList();
                    break;
                case DlcsNeeded e:
                    (said["status"], said["report"], said["allow"]) = ("paused", e.Lines.Prepend("these need DLCs the build may not use:").ToList(), e.Dlcs);
                    (said["options"], said["fixes"]) = (new string[0], new object[0]);
                    break;
                case UserError e:
                    (said["status"], said["message"], said["fixes"]) = ("cant", e.Message, Fixes.In(e.Message, options));
                    break;
                default:
                    (said["status"], said["message"]) = ("error", "the generator failed: " + why.GetType().Name + ": " + why.Message + " (its console has the trace)");
                    break;
            }
        }

        /// <summary>Puts down what the page shows of a finished build.</summary>
        static void Tell(Dictionary<string, object> said, Product built, JsonElement request, IReadOnlyList<string> options)
        {
            var warnings = new List<object>();
            var log = new List<string[]>();
            foreach (string w in built.Wrong)                           // (told of first, and never passed over)
            {
                warnings.Add(new { what = "fault", text = "a fault of the generator's: " + w, fixes = new object[0] });
                log.Add(new[] { "fault", w });
            }
            foreach (string line in built.Lines.Select(l => l.Trim()))
            {
                var m = Regex.Match(line, @"^(?<whose>grid \d+ \(.*?\): )?(?<kind>warning|not met): (?<text>.*)$", RegexOptions.Singleline);
                string kind = m.Success ? m.Groups["kind"].Value : "note", text = m.Success ? m.Groups["whose"].Value + m.Groups["text"].Value : line;
                log.Add(new[] { kind, text });
                if (m.Success)
                    warnings.Add(new { what = kind, text = kind == "warning" ? text : "not met: " + text, fixes = Fixes.In(text, options) });
            }
            (said["status"], said["name"], said["bp"], said["scene_src"]) = ("built", built.Source.File.Name, built.Path, "file:" + built.Path);
            (said["log"], said["warnings"]) = (log, warnings);
            if (built.Outcomes.Count > 0)
                said["targets"] = built.Outcomes.Select(o => new { target = o.Target, source = o.Source, wanted = o.Wanted, built = o.Built }).ToList();
            if (built.Comparison is Comparison c)
                said["same"] = new { blocks = c.Same, of = c.Blocks, differences = c.Differences.Take(15).Select(d => d.ToString()).ToList() };
            bool isSound = built.Wrong.Count == 0, asksCheck = Field(request, "check").ValueKind == JsonValueKind.True, isLive = Field(request, "live").ValueKind == JsonValueKind.True;
            said["check"] = new { ok = isSound && asksCheck && isLive ? (bool?)null : isSound, text = !isSound ? built.Wrong.Count + (built.Wrong.Count == 1 ? " fault" : " faults") + " in the finished blueprint"
                : "the game reads it back" + (built.Comparison != null ? "" : "; it holds together, nothing in it burns, and its rooms, ways and conveyors are as asked") + (asksCheck && isLive ? " (the game's check isn't run in live mode)" : "") };
            if (isLive)
                return;                                                 // (a step, not a build of its own)
            if (asksCheck)
            {
                var problems = Problems(built, out string verdict);
                foreach (string p in problems)
                {
                    warnings.Add(new { what = "fault", text = "the game's check: " + p, fixes = new object[0] });
                    log.Add(new[] { "fault", "the game's check: " + p });
                }
                if (isSound)
                    said["check"] = new { ok = problems.Count == 0, text = "the game's check: " + verdict };
            }
            var chain = Field(request, "chain");
            if (chain.ValueKind == JsonValueKind.Object)
            {
                string first = Text(chain, "source");
                int parent = Field(chain, "parent") is var p && p.ValueKind == JsonValueKind.Number ? p.GetInt32() : 0;
                try
                {
                    var kept = Chains.Record(Text(chain, "id"), parent, first != "" ? first : Text(request, "src"), built, request, warnings.Count);
                    var last = kept["gens"].AsArray().Last();
                    (said["chain"], said["bp"], said["scene_src"]) = (kept, (string)last["bp"], (string)last["src"]);
                }
                catch (Exception e)                                     // (the build is made all the same)
                {
                    Console.Error.WriteLine("the build isn't kept in its chain: {0}", e);
                    said["chain_error"] = e.Message;
                    warnings.Add(new { what = "warning", text = "it isn't kept in its chain: " + e.Message, fixes = new object[0] });
                }
            }
        }

        /// <summary>What SE Offline's check of the finished blueprint finds wrong that its source hasn't too: ids, joints and toolbars; and the blocks that hold on to nothing.</summary>
        static List<string> Problems(Product built, out string verdict)
        {
            var its = Checked(built.Path, out verdict);
            if (its.Count == 0)
                return new List<string>();
            Corrections.MadeFrom("file:" + Path.GetFullPath(built.Path), out var put);
            var had = Checked(Sources.AsBlueprint(built.Source.Source), out _, put);
            foreach (var (what, _) in had)
                if (its.FindIndex(p => p.what == what) is int at && at >= 0)
                    its.RemoveAt(at);
            verdict = its.Count == 0 ? "no problems but the " + had.Count + " its source has" : its.Count + (its.Count == 1 ? " problem" : " problems");
            return its.Select(p => p.said).ToList();
        }

        /// <summary>What's wrong with a blueprint: what a problem is known by in another one's list, and how it's told.</summary>
        /// <param name="put">What was put into its hull since: a block is known by where it is after that.</param>
        static List<(string what, string said)> Checked(string file, out string verdict, IReadOnlyList<Inserted> put = null)
        {
            // (it says what it finds on the console)
            TextWriter told = Console.Out, wrong = Console.Error;
            StringWriter outs = new StringWriter(), errors = new StringWriter();
            bool isRead;
            try
            {
                Console.SetOut(outs);
                Console.SetError(errors);
                isRead = SEOffline.BlueprintCheck.Run(Path.GetFullPath(file)) != 1;
            }
            finally
            {
                Console.SetOut(told);
                Console.SetError(wrong);
            }
            string[] Lines(StringWriter of) => of.ToString().Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries).Select(l => l.Trim()).ToArray();
            verdict = Lines(outs).LastOrDefault() ?? "nothing said";
            var found = Lines(errors).Where(l => l.StartsWith("problem: ")).Select(l => l.Substring(9)).Select(l => (what: l, said: l)).ToList();
            foreach (string l in Lines(errors).Where(l => !l.StartsWith("problem: ")))
                wrong.WriteLine(l);
            if (!isRead)
                found.Add((verdict = "it can't be read", verdict));
            else
            {
                var model = Model.Beside("file:" + Path.GetFullPath(file));
                // (grids may have other names and numbers in the other one)
                string Where(Grid g, Block b) => g == model.Main ? "main " + Corrections.Moved(b.Min, put ?? new Inserted[0]) : b.Type + " " + b.Min;
                foreach (var g in model.Grids)
                    found.AddRange(Mounts.Parts(g.Blocks, g.Cells).Skip(1).Where(p => p.Count == 1).Select(p => (Where(g, p[0]) + " alone", "a " + p[0].Key + " of " + g.Name + " holds on to nothing")));
            }
            return found;
        }

        /// <summary>A line of builds.jsonl for each: what was asked, and what came of it.</summary>
        static void Log(JsonElement request, IReadOnlyList<string> options, Dictionary<string, object> said)
        {
            var row = new Dictionary<string, object> { ["time"] = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss"), ["request"] = request, ["asked"] = options };
            foreach (var s in said.Where(s => s.Key != "chain" && s.Key != "fixes"))
                row[s.Key] = s.Value;
            File.AppendAllText(Path.Combine(Folder, "builds.jsonl"), Encoding.UTF8.GetString(Answer.Bytes(row)) + "\n");
        }
    }
}
