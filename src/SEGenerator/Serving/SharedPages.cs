using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Text.Json.Nodes;
using SEGenerator.Blueprints;

namespace SEGenerator.Serving
{
    /// <summary>The command line's side of a shared instance (Shared): what its pages show, something else to show them, and the builds made here.</summary>
    static class SharedPages
    {
        const string None = "no shared instance answers (SEGenerator serve --shared-instance starts one)";
        const int Patience = 5000;                                          // ms for an answer that takes no work

        /// <summary>Asks the server that shares; null where none answers. GEN_NO_SHARED keeps a run off its pages.</summary>
        static JsonElement? Ask(string path, object body = null, int patience = Patience)
        {
            if (Environment.GetEnvironmentVariable("GEN_NO_SHARED") is string off && off != "" || !(Shared.Read(Shared.File) is JsonElement file) || !file.TryGetProperty("port", out var port) || !port.TryGetInt32(out int at) || at <= 0)
                return null;
            var ask = WebRequest.CreateHttp("http://127.0.0.1:" + at + path);
            (ask.Timeout, ask.ReadWriteTimeout, ask.Proxy) = (patience, patience, null);
            try
            {
                if (body != null)
                {
                    (ask.Method, ask.ContentType) = ("POST", "application/json");
                    var bytes = Answer.Bytes(body);
                    using (var to = ask.GetRequestStream())
                        to.Write(bytes, 0, bytes.Length);
                }
                using (var said = ask.GetResponse().GetResponseStream())
                using (var json = JsonDocument.Parse(said))
                    return json.RootElement.Clone();
            }
            catch (Exception e) when (e is WebException || e is JsonException || e is IOException)
            {
                return null;
            }
        }

        static JsonElement Field(JsonElement of, params string[] path)
        {
            foreach (string name in path)
                of = of.ValueKind == JsonValueKind.Object && of.TryGetProperty(name, out var v) ? v : default;
            return of;
        }
        static string Text(JsonElement of, params string[] path) => Field(of, path) is var v && v.ValueKind == JsonValueKind.String ? v.GetString() : null;
        static bool IsTrue(JsonElement of, params string[] path) => Field(of, path).ValueKind == JsonValueKind.True;
        static JsonElement Section(JsonElement state, string name) => Field(state, "sections", name, "data");

        static JsonElement? State() => Ask("/api/shared?rev=-1") is JsonElement s && IsTrue(s, "shared") ? s : (JsonElement?)null;
        static readonly string s_client = "cli-" + System.Diagnostics.Process.GetCurrentProcess().Id;
        static bool Post(object sections) => Ask("/api/shared", new { client = s_client, sections }) is JsonElement s && IsTrue(s, "shared");

        /// <summary>A source as a program in another folder finds it: a path in full.</summary>
        internal static string Whole(string source)
        {
            if (source == "")
                return source;
            string path = Paths.Find(source);
            return path != source && !source.StartsWith("file:") ? source : "file:" + Path.GetFullPath(path);
        }

        static string ShownIn(JsonElement state) => (IsTrue(Section(state, "build"), "on") ? Text(Section(state, "build"), "src") : null) ?? Text(Section(state, "design"), "shownSrc") ?? Text(Section(state, "design"), "src");

        /// <summary>The design the pages show, as a source.</summary>
        public static string Shown() => ShownIn(State() ?? throw new UserError(None)) ?? throw new UserError("the shared instance has nothing loaded");

        /// <summary>Marks a build here as running, so that no page starts another; why it can't start, or null.</summary>
        public static string Claim(string source, out bool claimed)
        {
            (claimed, s_claim) = (false, null);
            if (!(State() is JsonElement state))
                return null;
            if (Shared.Told(Section(state, "busy")) is string busy)
                return busy + " (SEGenerator shared --clear-busy, if it died)";
            // (refused where another has marked one since that was asked)
            object sections = new { busy = Shared.Busy(source, "the command line") }, bases = new { busy = Field(state, "sections", "busy", "rev") is var rev && rev.ValueKind == JsonValueKind.Number ? rev.GetInt64() : -1 };
            var said = Ask("/api/shared", new { client = s_client, sections, bases });
            if (said is JsonElement put && Field(put, "refused") is var refused && refused.ValueKind == JsonValueKind.Array && refused.GetArrayLength() > 0)
                return "a build has just been started elsewhere: wait for it to finish";
            claimed = said is JsonElement s && IsTrue(s, "shared");
            if (claimed)
            {
                s_claim = Field(said.Value, "rev").GetInt64();
                s_alive = new Timer(x => Ask("/api/shared", new { client = s_client, alive = true }), null, Shared.Renewed, Shared.Renewed);
            }
            return null;
        }

        /// <summary>Takes the mark away, where it's there still: one that's stale may have been taken over.</summary>
        public static void Release()
        {
            s_alive?.Dispose();
            Ask("/api/shared", new { client = s_client, sections = new { busy = Shared.Busy(null, null) }, bases = new { busy = s_claim } });
        }

        static long? s_claim;                                       // null: there was nobody to mark it with
        static Timer s_alive;

        static object Design(string source, string shown, string bp, object request, int gen, string key) => new { src = source, panelSrc = source, request, chain = (string)null, gens = 0, bp, working = (string)null, shown = gen, @base = 0, shownSrc = shown, stamp = Shared.Now, key };

        /// <summary>Shows a build made here in every page: what came of it, and the ship.</summary>
        /// <param name="said">As the page's own build is answered.</param>
        public static bool Publish(string source, object request, IReadOnlyDictionary<string, object> said)
        {
            if (s_claim == null && State() is JsonElement state && Shared.Told(Section(state, "busy")) != null)
                return false;                                       // (the pages wait for that one)
            object result = new { n = Shared.Now, req = request ?? new { src = source }, r = said, from = "the command line" };
            if (!said.TryGetValue("status", out var status) || (string)status != "built")
                return Tell(new { result });
            string shown = "file:" + Path.GetFullPath((string)said["bp"]);
            object design = Design(source, shown, shown, request, -1, shown + "#" + Shared.Now), build = new { on = false };
            if (said.TryGetValue("chain", out var kept) && kept is JsonObject chain)
            {
                // (a generation: it's shown, and the panel is on what it was made from)
                var gens = chain["gens"].AsArray();
                var last = gens.Last();
                int parent = (int)last["parent"], n = (int)last["n"];
                string first = (string)chain["source"], src = (string)last["src"];
                design = new { src = first, panelSrc = parent == 0 ? first : (string)gens[parent - 1]["src"], request, chain = (string)chain["id"], gens = gens.Count, bp = src, working = (string)null, shown = n, @base = n, shownSrc = src, stamp = Shared.Now, key = src + "#" + (string)last["time"] };
            }
            return Tell(new { result, design, build });

            // (unless another build has taken over the mark, as this one took so long)
            bool Tell(object sections) => Ask("/api/shared", new { client = s_client, sections, claim = s_claim }) is JsonElement s && IsTrue(s, "shared") && !(Field(s, "refused") is var no && no.ValueKind == JsonValueKind.Array && no.GetArrayLength() > 0);
        }

        /// <summary>Loads a source in every page.</summary>
        /// <param name="room">Shows this room of the analysis alone, all else cut away.</param>
        static void Show(string source, int? room)
        {
            var state = State() ?? throw new UserError(None);
            BlueprintFile.FileOf(Paths.Find(source), out _);                 // (there is such a design)
            source = Whole(source);
            object design = Design(source, source, null, null, 0, source), build = new { on = false };
            if (room == null)
            {
                Tell(new { design, build });
                return;
            }
            if (!(Ask("/api/analysis?src=" + Uri.EscapeDataString(source), patience: 600000) is JsonElement seen) || Field(seen, "overlay", "rooms").ValueKind != JsonValueKind.Array)
                throw new UserError(source + " couldn't be analysed there");
            var zones = Field(seen, "overlay", "rooms").EnumerateArray().Where(z => Field(z, "room") is var r && r.ValueKind == JsonValueKind.Number && r.GetInt32() == room)
                .Select(z => new { label = Text(z, "label"), keys = Field(z, "cells").EnumerateArray().Select(KeyOf).ToList() }).ToList();
            if (zones.Count == 0)
                throw new UserError(source + " has no room " + room);
            var view = Section(state, "view");
            var now = view.ValueKind == JsonValueKind.Object ? view.EnumerateObject().Where(v => v.Name != "cam").ToDictionary(v => v.Name, v => (object)v.Value) : new Dictionary<string, object>();      // (each page frames the new design itself)
            void Usual(string name, object value) => now[name] = now.TryGetValue(name, out var v) ? v : value;
            now["cut"] = "xyz".ToDictionary(a => a.ToString(), a => new { on = false, pos = 0, flip = false });
            (now["rooms"], now["frame"], now["zoneCut"], now["zones"]) = (true, false, true, zones);
            Usual("fade", 0.1);
            Usual("follow", true);
            Usual("planes", true);
            Usual("surround", "studio");
            Tell(new { design, build, view = now });

            void Tell(object sections)
            {
                if (!Post(sections))
                    throw new UserError(None);
            }
        }

        /// <summary>A cell's place as the page names it: in quarter metres.</summary>
        static string KeyOf(JsonElement cell) => string.Join(",", cell.EnumerateArray().Select(v => (Math.Round(v.GetDouble() * 4) / 4 + 0.0).ToString(System.Globalization.CultureInfo.InvariantCulture)));

        /// <summary>SEGenerator shared [show SOURCE [--room N]] [--json] [--settings FILE] [--copy DIR] [--clear-busy].</summary>
        public static int Run(List<string> args)
        {
            string Option(string name)
            {
                int at = args.IndexOf(name);
                if (at < 0)
                    return null;
                if (at + 1 == args.Count)
                    throw new UserError(name + " needs a value");
                string value = args[at + 1];
                args.RemoveRange(at, 2);
                return value;
            }
            string room = Option("--room"), settings = Option("--settings"), copy = Option("--copy");
            bool json = args.Remove("--json"), clear = args.Remove("--clear-busy");
            int number = 0;
            if (room != null && !int.TryParse(room, out number))
                throw new UserError("--room takes a room's number");
            if (args.Count == 2 && args[0] == "show")
            {
                Show(args[1], room == null ? (int?)null : number);
                Console.WriteLine("shown in every page: " + args[1] + (room == null ? "" : ", room " + room + " cut out"));
                return 0;
            }
            if (args.Count > 0 || room != null)
                throw new UserError("shared takes show SOURCE, not " + string.Join(" ", args.DefaultIfEmpty("--room")));
            if (clear)
            {
                if (!Post(new { busy = Shared.Busy(null, null) }))
                    throw new UserError(None);
                Console.WriteLine("no build is marked running");
                return 0;
            }
            bool answers = State() is JsonElement;
            var state = State() ?? Shared.Read(Shared.File) ?? throw new UserError(None + ", and none has run");
            if (!answers)
                Console.Error.WriteLine("no shared instance answers; this is its last state");
            if (json)
            {
                Console.WriteLine(JsonSerializer.Serialize(state, new JsonSerializerOptions { WriteIndented = true }));
                return 0;
            }
            Tell(state);
            if (settings != null)
            {
                var request = Section(state, "design") is var d && Field(d, "request").ValueKind == JsonValueKind.Object ? Field(d, "request") : throw new UserError("the shared instance has no settings yet");
                var all = request.EnumerateObject().ToDictionary(p => p.Name, p => (object)p.Value);
                if (!all.ContainsKey("src"))
                    all["src"] = Text(d, "src");
                System.IO.File.WriteAllText(settings, JsonSerializer.Serialize(new { note = "the shared instance's settings (SEGenerator replay runs them)", request = all }, new JsonSerializerOptions { WriteIndented = true }));
                Console.WriteLine("wrote " + settings);
            }
            if (copy != null)
            {
                string from = BlueprintFile.FileOf(Paths.Find(ShownIn(state) ?? throw new UserError("the shared instance has nothing loaded")), out _), to = Path.Combine(copy, Path.GetFileName(from));
                Directory.CreateDirectory(copy);
                System.IO.File.Copy(from, to, true);
                Console.WriteLine("wrote " + to);
            }
            return 0;
        }

        /// <summary>What's loaded, in lines.</summary>
        static void Tell(JsonElement state)
        {
            JsonElement design = Section(state, "design"), request = Field(design, "request"), live = Section(state, "live"), build = Section(state, "build");
            int Count(JsonElement of, string name) => Field(of, name) is var v && v.ValueKind == JsonValueKind.Number ? v.GetInt32() : v.ValueKind == JsonValueKind.Array ? v.GetArrayLength() : 0;
            void Line(string what, string text) => Console.WriteLine("{0,-10} {1}", what, text);
            int gen = Count(design, "shown");
            Line("source", Text(design, "src") ?? "(nothing loaded)");
            Line("shown", ShownIn(state) == null ? "-" : ShownIn(state) + (gen == 0 ? "  (the source)" : gen > 0 ? "  (generation " + gen + ")" : "  (a working copy)"));
            if (Text(design, "chain") is string chain)
                Line("chain", chain + ", generations: " + Count(design, "gens"));
            if (request.ValueKind == JsonValueKind.Object)
                Line("settings", string.Join("; ", request.EnumerateObject().Where(p => p.Name != "src" && p.Name != "chain" && p.Name != "blocks" && p.Name != "placement" && p.Value.ValueKind != JsonValueKind.Null && p.Value.ToString() != "" && p.Value.ToString() != "[]" && p.Value.ToString() != "{}").Select(p => p.Name + " " + p.Value)));
            if (IsTrue(live, "on"))
                Line("live mode", "on, steps: " + Count(live, "steps"));
            if (Shared.Told(Section(state, "busy")) is string busy)
                Line("building", busy);
            if (IsTrue(build, "on"))
                Line("build mode", "on, hand edits: " + Count(build, "edits"));
        }
    }
}
