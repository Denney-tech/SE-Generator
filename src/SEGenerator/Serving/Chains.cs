using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using SEGenerator.Building;

namespace SEGenerator.Serving
{
    /// <summary>
    /// Builds made one from the other: a source, then each generation with settings of its own on the one before it. One made from a generation in the
    /// middle takes the place of those after that. Each keeps its own copy, so another build of the same settings doesn't change it.
    /// </summary>
    static class Chains
    {
        static readonly string Root = Path.Combine(Paths.Build, "generator", "chains");

        static string FolderOf(string chain) => Regex.IsMatch(chain ?? "", @"^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,119}$") ? Path.Combine(Root, chain) : throw new UserError("\"" + chain + "\" is no chain's name");
        static bool IsThere(string chain) => File.Exists(Path.Combine(FolderOf(chain), "chain.json"));

        public static JsonObject Load(string chain) => IsThere(chain) ? JsonNode.Parse(File.ReadAllBytes(Path.Combine(FolderOf(chain), "chain.json"))).AsObject() : throw new UserError("there is no chain " + chain);

        /// <summary>A generation to build from, as CHAIN[:N], the last where none is told: its blueprint, and where a build of it goes.</summary>
        public static (string source, JsonObject asked) From(string said)
        {
            var at = said.Split(':');
            var c = Load(at[0]);
            int gens = c["gens"].AsArray().Count, n = gens;
            if (at.Length > 2 || at.Length == 2 && !int.TryParse(at[1], out n) || n < 1 || n > gens)
                throw new UserError("the chain " + at[0] + " has " + gens + " generations, not \"" + said + "\"");
            return ((string)c["gens"][n - 1]["src"], Place(at[0], n, (string)c["source"]));
        }

        /// <summary>Where a build goes, as a request has it.</summary>
        /// <param name="chain">Null for a new one.</param>
        public static JsonObject Place(string chain, int parent, string source) => new JsonObject { ["id"] = chain, ["parent"] = parent, ["source"] = source };

        /// <summary>Puts a build in a chain as the generation after a parent (0: the source). The chain; a new one where none is named, or none is there.</summary>
        public static JsonObject Record(string chain, int parent, string source, Product built, JsonElement request, int warnings)
        {
            var c = string.IsNullOrEmpty(chain) || !IsThere(chain) ? null : Load(chain);
            string now = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss");
            if (c == null || parent == 0 && (string)c["source"] != source)
            {
                c = new JsonObject { ["id"] = NewId(source), ["source"] = source, ["created"] = now, ["gens"] = new JsonArray() };
                parent = 0;
            }
            var gens = c["gens"].AsArray();
            if (parent < 0 || parent > gens.Count)
                throw new UserError("the chain has " + gens.Count + " generations, none to build generation " + (parent + 1) + " from");
            string folder = FolderOf((string)c["id"]);
            // (in a folder of its own beside those whose place it takes: they go once the chain names it)
            var gone = gens.Skip(parent).Select(g => Path.GetDirectoryName((string)g["bp"])).ToList();
            string first = Path.Combine(folder, "gen-" + (parent + 1)), to = first;
            for (int i = 2; Directory.Exists(to); i++)
                to = first + "-" + i;
            string bp = Path.Combine(to, Path.GetFileName(built.Path));
            while (gens.Count > parent)
                gens.RemoveAt(gens.Count - 1);
            Directory.CreateDirectory(to);
            foreach (string file in Directory.GetFiles(Path.GetDirectoryName(built.Path)))
                File.Copy(file, Path.Combine(to, Path.GetFileName(file)), true);
            var asked = JsonNode.Parse(request.GetRawText()).AsObject();
            asked.Remove("chain");
            Paths.Write(Path.Combine(to, "request.json"), Answer.Bytes(asked));
            gens.Add(new JsonObject { ["n"] = parent + 1, ["parent"] = parent, ["bp"] = bp, ["src"] = "file:" + bp, ["request"] = asked, ["time"] = now, ["name"] = built.Source.File.Name, ["warnings"] = warnings });
            Paths.Write(Path.Combine(folder, "chain.json"), Answer.Bytes(c));
            foreach (string old in gone.Where(g => Path.GetDirectoryName(g) == folder && Directory.Exists(g)))
                try
                {
                    Directory.Delete(old, true);
                }
                catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
                {
                    Console.Error.WriteLine("{0} is of no use any more, and can't be taken away: {1}", old, e.Message);
                }
            return c;
        }

        static string NewId(string source)
        {
            string name = Regex.Replace(source.Substring(source.IndexOf(':') + 1), "[^A-Za-z0-9]+", "-");
            name = name.Substring(Math.Max(0, name.Length - 40)).Trim('-');
            string first = DateTime.Now.ToString("yyyyMMdd-HHmmss-") + (name == "" ? "design" : name), id = first;
            for (int i = 2; Directory.Exists(Path.Combine(Root, id)); i++)
                id = first + "-" + i;
            return id;
        }
    }

    /// <summary>The page's last builds, the newest first: ten, and those pinned.</summary>
    static class Recents
    {
        const int Kept = 10;
        static readonly string s_file = Path.Combine(Builder.Folder, "recents.json");
        static readonly object s_lock = new object();

        public static JsonArray All()
        {
            lock (s_lock)
                try
                {
                    return File.Exists(s_file) ? JsonNode.Parse(File.ReadAllBytes(s_file)).AsArray() : new JsonArray();
                }
                catch (Exception e) when (e is JsonException || e is InvalidOperationException)
                {
                    Console.Error.WriteLine("{0} can't be read, so no builds are listed: {1}", s_file, e.Message);
                    return new JsonArray();
                }
        }

        static List<JsonObject> Rows() => All().Select(r => r.AsObject()).ToList();

        public static void Add(JsonElement request, string name, string path)
        {
            lock (s_lock)
            {
                string id = Builder.Hash(request.GetRawText());
                var rows = Rows();
                var old = rows.FirstOrDefault(r => (string)r["id"] == id);
                rows.Remove(old);
                rows.Insert(0, new JsonObject
                {
                    ["id"] = id, ["time"] = DateTime.Now.ToString("yyyy-MM-dd HH:mm"), ["src"] = Builder.Text(request, "src"), ["name"] = name, ["summary"] = Summary(request), ["request"] = JsonNode.Parse(request.GetRawText()),
                    ["bp"] = path, ["pinned"] = (bool?)old?["pinned"] ?? false,
                });
                Keep(rows);
            }
        }

        public static void Pin(string id, bool isPinned)
        {
            lock (s_lock)
            {
                var rows = Rows();
                foreach (var r in rows.Where(r => (string)r["id"] == id))
                    r["pinned"] = isPinned;
                Keep(rows);
            }
        }

        static void Keep(List<JsonObject> rows)
        {
            int loose = 0;
            Paths.Write(s_file, Answer.Bytes(rows.Where(r => (bool?)r["pinned"] == true || ++loose <= Kept).ToList()));
        }

        /// <summary>What a build changed, in a line.</summary>
        static string Summary(JsonElement request)
        {
            JsonElement Of(JsonElement of, string field) => of.ValueKind == JsonValueKind.Object && of.TryGetProperty(field, out var v) ? v : default;
            double Number(JsonElement of, string field, double otherwise) => Of(of, field) is var v && v.ValueKind == JsonValueKind.Number ? v.GetDouble() : otherwise;
            var said = new List<string>();
            JsonElement stretch = Of(request, "stretch"), zones = Of(stretch, "zone"), targets = Of(request, "targets"), stages = Of(request, "stages");
            if (Number(stretch, "by", 0) > 0)
                said.Add("stretch " + Number(stretch, "by", 0) + (Of(stretch, "moulded").ValueKind == JsonValueKind.True ? " moulded" : "") + (zones.ValueKind == JsonValueKind.Array && zones.GetArrayLength() > 0 ? " (" + string.Join("+", zones.EnumerateArray()) + ")" : ""));
            if (Number(stretch, "bay", 0) > 0)
                said.Add("bay " + Number(stretch, "bay", 0));
            int wanted = targets.ValueKind == JsonValueKind.Object ? targets.EnumerateObject().Count() : 0;
            if (wanted > 0)
                said.Add(wanted + (wanted == 1 ? " target" : " targets"));
            if (stages.ValueKind == JsonValueKind.Object && stages.EnumerateObject().Any())
                said.Add(string.Join(", ", stages.EnumerateObject().Select(s => s.Name + " " + s.Value)));
            if (Number(request, "fidelity", 1) != 1)
                said.Add("fidelity " + Of(request, "fidelity"));
            return said.Count == 0 ? "as the source" : string.Join("; ", said);
        }
    }
}
