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
            internal IReadOnlyList<Inserted> Inserted = new Inserted[0];

            public string Text => TextOf(Value);
            /// <summary>A field of its value, where that's an object: undefined without it.</summary>
            public JsonElement Field(string name) => Corrections.Field(Value, name);
            /// <summary>A cell given as its value.</summary>
            public Vector3I? Cell => CellOf(Value) is Vector3I c ? Moved(c, Inserted) : (Vector3I?)null;
        }

        readonly List<Row> m_rows = new List<Row>();
        /// <summary>The zones painted on the design in build mode, each part of one by itself.</summary>
        public readonly List<(string label, HashSet<Vector3I> cells)> Painted = new List<(string, HashSet<Vector3I>)>();

        public Corrections(Model model) : this(model, false) { }

        /// <param name="inherited">Only what's said of the designs it was made from.</param>
        Corrections(Model model, bool inherited)
        {
            var chain = new List<(string source, IReadOnlyList<Inserted> inserted)>();
            var since = model.Inserted;                         // (what was put into the hull after each)
            for (string s = model.Source; s != null && !chain.Any(c => c.source == s) && chain.Count < Generations;)
            {
                chain.Add((s, since));
                s = MadeFrom(s, out var put);
                since = put.Concat(since).ToList();
            }
            foreach (var (source, inserted) in Enumerable.Reverse(chain.Skip(inherited ? 1 : 0)))
                foreach (var row in Own(source))
                {
                    row.Inserted = inserted;
                    row.At = row.At is Vector3I at ? Moved(at, inserted) : (Vector3I?)null;
                    m_rows.RemoveAll(r => r.Kind == row.Kind && r.At == row.At && r.Subject == row.Subject);
                    if (!row.Cleared)                           // (one of an earlier design's taken back)
                        m_rows.Add(row);
                }
            // painted on it: the whole set; else carried from what it was built from
            string folder = model.Source == null ? null : FolderOf(model.Source);
            foreach (string name in model.IsRepainted || folder == null ? new string[0] : new[] { "edits.json", "zones.json" })
                if (Json(Path.Combine(folder, name)) is JsonElement file && file.ValueKind == JsonValueKind.Object && file.TryGetProperty("zones", out var zones) && zones.ValueKind == JsonValueKind.Array)
                {
                    foreach (var z in zones.EnumerateArray().Where(z => (Field(z, "grid") is var g && g.ValueKind == JsonValueKind.Undefined ? 0 : NumberOf(g)) == model.Main.Index && Field(z, "cells").ValueKind == JsonValueKind.Array && TextOf(Field(z, "label")) != null))
                        Painted.AddRange(Cells.Parts(model.Inserted.Aggregate(z.GetProperty("cells").EnumerateArray().Select(CellOf).Where(c => c != null).Select(c => c.Value).Set(), (cells, i) => i.Moved(cells))).Select(p => (TextOf(Field(z, "label")), p)));
                    break;
                }
            Painted.AddRange(model.Zoned);
        }

        /// <summary>The design at the beginning of the chain one was made in, and what was put into its hull since.</summary>
        internal static (string source, IReadOnlyList<Inserted> since) First(Model model) => First(model.Source, model.Inserted);

        internal static (string source, IReadOnlyList<Inserted> since) First(string source, IReadOnlyList<Inserted> since)
        {
            var seen = new HashSet<string> { source };
            while (seen.Count < Generations && MadeFrom(source, out var put) is string from && seen.Add(from))
                (source, since) = (from, put.Concat(since).ToList());
            return (source, since);
        }

        internal static Vector3I Moved(Vector3I c, IReadOnlyList<Inserted> inserted) => inserted.Aggregate(c, (at, i) => i.Moved(at));

        internal static JsonElement Field(JsonElement of, string name) => of.ValueKind == JsonValueKind.Object && of.TryGetProperty(name, out var v) ? v : default;
        /// <summary>A text or a number, or null for anything else.</summary>
        internal static string TextOf(JsonElement v) => v.ValueKind == JsonValueKind.String ? v.GetString() : null;
        /// <summary>A count, or null: a number that's whole and not below zero.</summary>
        internal static int? CountOf(JsonElement v) => NumberOf(v) is double n && n >= 0 && n <= int.MaxValue && n == Math.Floor(n) ? (int)n : (int?)null;
        internal static double? NumberOf(JsonElement v) => v.ValueKind == JsonValueKind.Number ? v.GetDouble() : (double?)null;

        /// <summary>Where the owner puts the mirror plane across an axis (0 to 2), in cells; or null.</summary>
        public double? Plane(int axis) => Mirroring(axis) is Row r && NumberOf(r.Field("plane")) is double plane
            ? r.Inserted.Where(i => i.Axis == axis && i.Within == null).Aggregate(plane, (at, i) => (at - i.At) * i.Sign >= 1 ? at + i.Sign * i.By : at) : (double?)null;
        /// <summary>What the owner says of the mirroring across an axis, or null.</summary>
        internal Row Mirroring(int axis) => Of("mirror").FirstOrDefault(r => r.Subject == "xyz"[axis].ToString() && r.Value.ValueKind == JsonValueKind.Object);

        public IReadOnlyList<Row> All => m_rows;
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
            if (!(Json(FileOf(source)) is JsonElement file) || file.ValueKind != JsonValueKind.Array)
                return new Row[0];
            return file.EnumerateArray().Select(RowOf).ToList();
        }

        static Row RowOf(JsonElement r) => new Row
        {
            Kind = TextOf(Field(r, "kind")), At = CellOf(Field(r, "at")), Subject = Field(r, "subject") is var s && s.ValueKind == JsonValueKind.Undefined ? null : Regex.Replace(s.ToString(), @"\s", ""),
            Value = Field(r, "value"), Cleared = Field(r, "cleared").ValueKind == JsonValueKind.True,
        };

        static string FileOf(string source) => Path.Combine(Paths.Build, "generator", "corrections", WorkName(source) + ".json");

        /// <summary>Keeps what the owner says of a design about a cell, or about something else (`subject`), over what they said of it before.</summary>
        /// <param name="value">Null takes it back: what's said of a design this one was made from holds no more either.</param>
        /// <param name="instead">The cells of others of the kind that it takes the place of.</param>
        public static void Put(Model model, string kind, Vector3I? at, JsonElement? subject, JsonElement? value, IEnumerable<Vector3I> instead = null)
        {
            var said = (instead ?? new Vector3I[0]).Select(c => ((Vector3I?)c, (JsonElement?)null, (JsonElement?)null)).Append((at, subject, value)).ToList();
            string file = FileOf(model.Source);
            var rows = (Json(file) is JsonElement old && old.ValueKind == JsonValueKind.Array ? old.EnumerateArray() : Enumerable.Empty<JsonElement>()).Select(r => (object)r).ToList();
            var before = new Corrections(model, inherited: true).m_rows;
            foreach (var (cell, about, what) in said)
                Put(rows, before, kind, cell, about, what);
            Paths.Write(file, JsonSerializer.SerializeToUtf8Bytes(rows, new JsonSerializerOptions { WriteIndented = true }));
        }

        static void Put(List<object> rows, IReadOnlyList<Row> before, string kind, Vector3I? at, JsonElement? subject, JsonElement? value)
        {
            var row = new Dictionary<string, object> { ["kind"] = kind, [at == null ? "subject" : "at"] = at is Vector3I c ? new[] { c.X, c.Y, c.Z } : (object)subject, ["value"] = value };
            var its = RowOf(JsonSerializer.SerializeToElement(row));
            bool IsSame(Row r) => r.Kind == its.Kind && r.At == its.At && r.Subject == its.Subject;
            rows.RemoveAll(r => r is JsonElement one && IsSame(RowOf(one)));
            row["time"] = DateTime.Now.ToString("yyyy-MM-dd HH:mm");
            if (value == null)
                row["cleared"] = true;
            if (value != null || before.Any(IsSame))
                rows.Add(row);
        }

        /// <summary>What's said of a design as it is now: an analysis holds while this is the same.</summary>
        public static string Stamp(string source)
        {
            var seen = new List<string>();
            for (string s = source; s != null && !seen.Contains(s) && seen.Count < Generations; s = MadeFrom(s, out _))
                seen.Add(s);
            return Tuned.Stamp + "|" + string.Join("|", seen.SelectMany(s => new[] { FileOf(s) }.Concat(new[] { "edits.json", "zones.json", "source.json", "manual.json" }.Select(n => Path.Combine(FolderOf(s), n)))).Select(f => File.Exists(f) ? File.GetLastWriteTimeUtc(f).Ticks.ToString() : "-"));
        }

        /// <summary>The source a design was made from: a generation's of build mode, or a build's; or null.</summary>
        /// <param name="put">What was put into its hull.</param>
        internal static string MadeFrom(string source, out IReadOnlyList<Inserted> put)
        {
            put = new Inserted[0];
            string folder = FolderOf(source);
            if (Json(Path.Combine(folder, "source.json")) is JsonElement made && Field(made, "grown") is var grown && TextOf(Field(grown, "from")) is string first && first != source && Field(grown, "inserted") is var list && list.ValueKind == JsonValueKind.Array)
            {
                int N(JsonElement of, string name) => (int)(NumberOf(Field(of, name)) ?? 0);
                put = list.EnumerateArray().Select(i => new Inserted(N(i, "axis"), N(i, "sign"), N(i, "at"), N(i, "by"), Field(i, "within") is var w && w.ValueKind == JsonValueKind.Object ? new Stations(N(w, "axis"), N(w, "from"), N(w, "to")) : (Stations?)null,
                    Field(i, "notches") is var cut && cut.ValueKind == JsonValueKind.Array ? cut.EnumerateArray().Select(n => n.EnumerateArray().Select(x => x.GetInt32()).ToArray()).Where(n => n.Length == 4).ToDictionary(n => new Vector3I(n[0], n[1], n[2]), n => n[3], Vector3I.Comparer) : null)).ToList();
                return first;
            }
            foreach (var (name, key) in new[] { ("edits.json", "source"), ("source.json", "from"), ("zones.json", "from"), ("manual.json", "from") })
                if (Json(Path.Combine(folder, name)) is JsonElement file && file.ValueKind == JsonValueKind.Object && file.TryGetProperty(key, out var from) && from.ValueKind == JsonValueKind.String
                    && from.GetString() is string s && s != "" && s != source)
                    return s;
            return null;
        }

        internal static string FolderOf(string source)
        {
            string path = BlueprintFile.Split(Paths.Find(source), out _);
            return Directory.Exists(path) ? path : Path.GetDirectoryName(path) ?? "";
        }

        /// <summary>A file's JSON, or null: there's none, or it can't be read.</summary>
        internal static JsonElement? Json(string file)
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

        internal static Vector3I? CellOf(JsonElement v)
        {
            if (v.ValueKind != JsonValueKind.Array || v.GetArrayLength() != 3 || v.EnumerateArray().Any(x => x.ValueKind != JsonValueKind.Number))
                return null;
            var c = v.EnumerateArray().Select(x => (int)x.GetDouble()).ToArray();
            return new Vector3I(c[0], c[1], c[2]);
        }

        /// <summary>The names of the designs something is said of, as WorkName has them, each with its rows.</summary>
        internal static IEnumerable<(string name, List<Row> rows)> Told()
        {
            string folder = Path.Combine(Paths.Build, "generator", "corrections");
            foreach (string file in Directory.Exists(folder) ? Directory.GetFiles(folder, "*.json").OrderBy(f => f, StringComparer.OrdinalIgnoreCase) : Enumerable.Empty<string>())
                if (Json(file) is JsonElement rows && rows.ValueKind == JsonValueKind.Array)
                    yield return (Path.GetFileNameWithoutExtension(file), rows.EnumerateArray().Select(RowOf).ToList());
        }

        /// <summary>A source's name as a file's, as the generator's Python makes it (convert.work_name).</summary>
        internal static string WorkName(string source)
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
