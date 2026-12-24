using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// What the owner says of a design, over what the analysis makes of it: kept beside the generator's other work
    /// (build/generator/corrections, one file a source), never in the blueprint's folder. A design made from another has that one's
    /// too; what's said nearest to it wins. The kinds read here:
    ///   room kind    the room of the cell `at` is `value`
    ///   rooms join   the rooms of the cells `at` and `value` are one
    ///   signage      whom the room of `at` is for: men's, women's, mixed, or none
    ///   area         the area of the cell `at` is `value`
    /// The rest are for the parts they name (Of).
    /// </summary>
    public sealed class Corrections
    {
        const int Generations = 64;

        public sealed class Row
        {
            public string Kind;
            /// <summary>The cell of the main grid it's about, or null; or what else (a mirror's axis).</summary>
            public Vector3I? At;
            public string Subject;
            public JsonElement Value;
            internal bool Cleared;

            public string Text => Value.ValueKind == JsonValueKind.String ? Value.GetString() : null;
            /// <summary>A cell given as its value.</summary>
            public Vector3I? Cell => CellOf(Value);
        }

        readonly List<Row> m_rows = new List<Row>();
        /// <summary>The zones painted on the design in build mode, each part of one by itself.</summary>
        public readonly List<(string label, HashSet<Vector3I> cells)> Painted = new List<(string, HashSet<Vector3I>)>();

        public Corrections(Model model)
        {
            var chain = new List<string>();
            for (string s = model.Source; s != null && !chain.Contains(s) && chain.Count < Generations; s = MadeFrom(s))
                chain.Add(s);
            foreach (string s in Enumerable.Reverse(chain))
                foreach (var row in Own(s))
                {
                    m_rows.RemoveAll(r => r.Kind == row.Kind && r.At == row.At && r.Subject == row.Subject);
                    if (!row.Cleared)                           // (one of an earlier design's taken back)
                        m_rows.Add(row);
                }
            // painted on it: the whole set; else carried from what it was built from
            string folder = FolderOf(model.Source);
            foreach (string name in new[] { "edits.json", "zones.json" })
                if (Json(Path.Combine(folder, name)) is JsonElement file && file.ValueKind == JsonValueKind.Object && file.TryGetProperty("zones", out var zones) && zones.ValueKind == JsonValueKind.Array)
                {
                    foreach (var z in zones.EnumerateArray().Where(z => (z.TryGetProperty("grid", out var g) ? g.GetInt32() : 0) == model.Main.Index && z.TryGetProperty("cells", out _)))
                        Painted.AddRange(Cells.Parts(z.GetProperty("cells").EnumerateArray().Select(CellOf).Where(c => c != null).Select(c => c.Value).Set()).Select(p => (z.GetProperty("label").GetString(), p)));
                    break;
                }
        }

        public IEnumerable<Row> Of(string kind) => m_rows.Where(r => r.Kind == kind);

        /// <summary>{room: what the owner says it is}; a room that's gone has none.</summary>
        public Dictionary<int, string> Rooms(Air air)
        {
            var told = new Dictionary<int, string>();
            foreach (var r in Of("room kind").Where(r => r.At != null && r.Text != null))
                if (air.RoomOf.TryGetValue(r.At.Value, out int i))
                    told[i] = r.Text;
            return told;
        }

        /// <summary>The corrections made on a source itself.</summary>
        static IEnumerable<Row> Own(string source)
        {
            if (!(Json(Path.Combine(Paths.Build, "generator", "corrections", WorkName(source) + ".json")) is JsonElement file) || file.ValueKind != JsonValueKind.Array)
                return new Row[0];
            JsonElement Get(JsonElement r, string name) => r.TryGetProperty(name, out var v) ? v : default;
            return file.EnumerateArray().Select(r => new Row
            {
                Kind = Get(r, "kind").GetString(), At = CellOf(Get(r, "at")), Subject = Get(r, "subject") is var s && s.ValueKind == JsonValueKind.Undefined ? null : Regex.Replace(s.ToString(), @"\s", ""),
                Value = Get(r, "value"), Cleared = Get(r, "cleared").ValueKind == JsonValueKind.True,
            }).ToList();
        }

        /// <summary>The source a design was made from: a generation's of build mode, or a build's; or null.</summary>
        static string MadeFrom(string source)
        {
            string folder = FolderOf(source);
            foreach (var (name, key) in new[] { ("edits.json", "source"), ("source.json", "from"), ("zones.json", "from"), ("manual.json", "from") })
                if (Json(Path.Combine(folder, name)) is JsonElement file && file.ValueKind == JsonValueKind.Object && file.TryGetProperty(key, out var from) && from.ValueKind == JsonValueKind.String
                    && from.GetString() is string s && s != "" && s != source)
                    return s;
            return null;
        }

        static string FolderOf(string source)
        {
            string path = Paths.Find(source);
            return Directory.Exists(path) ? path : Path.GetDirectoryName(path) ?? "";
        }

        /// <summary>A file's JSON, or null: there's none, or it can't be read.</summary>
        static JsonElement? Json(string file)
        {
            try
            {
                using (var json = JsonDocument.Parse(File.ReadAllText(file)))
                    return json.RootElement.Clone();
            }
            catch (Exception e) when (e is IOException || e is UnauthorizedAccessException || e is JsonException)
            {
                if (File.Exists(file))
                    Console.Error.WriteLine("{0} can't be read, so it's left out: {1}", file, e.Message);
                return null;
            }
        }

        static Vector3I? CellOf(JsonElement v)
        {
            if (v.ValueKind != JsonValueKind.Array || v.GetArrayLength() != 3 || v.EnumerateArray().Any(x => x.ValueKind != JsonValueKind.Number))
                return null;
            var c = v.EnumerateArray().Select(x => (int)x.GetDouble()).ToArray();
            return new Vector3I(c[0], c[1], c[2]);
        }

        /// <summary>A source's name as a file's, as the generator's Python makes it (convert.work_name).</summary>
        static string WorkName(string source)
        {
            string n = Regex.Replace(source, "[<>:\"/\\\\|?*\\x00-\\x1f]", "_").Trim().TrimEnd('.', ' ');
            if (n.Length == 0)
                n = "unnamed";
            if (n.Length <= 60)
                return n;
            using (var sha = System.Security.Cryptography.SHA1.Create())
                return n.Substring(n.Length - 36).TrimStart('_') + "-" + string.Concat(sha.ComputeHash(Encoding.UTF8.GetBytes(source)).Take(5).Select(b => b.ToString("x2")));
        }
    }
}
