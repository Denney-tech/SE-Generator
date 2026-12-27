using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using SEGenerator.Blueprints;
using SEGenerator.Building;

namespace SEGenerator.Serving
{
    /// <summary>The designs the viewer can open, and files brought in and saved.</summary>
    static class Sources
    {
        static readonly string Uploads = Path.Combine(Paths.Build, "uploads");
        const string Listing = "designs.json";                              // the designs an upload holds, beside it
        static readonly Dictionary<(string, DateTime), string> s_names = new Dictionary<(string, DateTime), string>();

        sealed class Listed
        {
            public string src { get; set; }
            public string name { get; set; }
            public string group { get; set; }
            public string detail { get; set; }
        }
        static object Row(string src, string name, string group, string detail = "") => new Listed { src = src, name = name, group = group, detail = detail };

        /// <summary>... as their sources, in the same order.</summary>
        public static List<string> Names() => All().Cast<Listed>().Select(l => l.src).ToList();

        public static List<object> All()
        {
            var all = new List<object>();
            var listed = new HashSet<string>();
            string corpus = Path.Combine(Paths.Root, "research", "corpus");
            foreach (var r in Rows(Path.Combine(corpus, "survey.json")))
            {
                string src = "corpus:" + Text(r, "id");
                listed.Add(src);
                if (HasBlueprint(Paths.Find(src)))
                    all.Add(Row(src, Text(r, "name") == "" ? Text(r, "id") : Text(r, "name"), "Workshop corpus", Text(r, "class") + ", " + Text(r, "grid") + ", " + Text(r, "blocks") + " blocks"));
            }
            foreach (var r in Rows(Path.Combine(corpus, "sample.json")))
                if (File.Exists(Path.Combine(Paths.Find("sample:" + Text(r, "id")), "bp.sbc")))
                    all.Add(Row("sample:" + Text(r, "id"), Text(r, "title"), "Workshop sample (not subscribed)", Text(r, "class_tag")));
            foreach (var r in Rows(Path.Combine(Paths.Build, "game", "game.json")))
            {
                string kind = r.TryGetProperty("categories", out var c) && c.GetArrayLength() > 0 ? c[0].GetString() : "";
                all.Add(Row(Text(r, "src"), Text(r, "name"), kind.StartsWith("world start: ") ? "Game world starts: " + kind.Substring(13) : "Game prefabs: " + kind, Text(r, "kind") + ", " + Text(r, "blocks") + " blocks"));
            }
            foreach (string folder in Folders(Uploads))
            {
                foreach (var r in Rows(Path.Combine(folder, Listing)))
                    all.Add(Row(Text(r, "src"), Text(r, "name"), "Loaded files", Path.GetFileName(folder)));
                foreach (string made in Folders(Path.Combine(folder, "converted")).Where(d => File.Exists(Path.Combine(d, "bp.sbc"))))
                    all.Add(Row("file:" + Path.Combine(made, "bp.sbc"), Path.GetFileName(made), "Loaded files", Path.GetFileName(folder)));
            }
            foreach (string folder in Folders(Paths.LocalBlueprints).Where(HasBlueprint))
                all.Add(Row("local:" + Path.GetFileName(folder), Path.GetFileName(folder), "Local blueprints"));
            all.AddRange(Folders(Paths.Workshop).Where(d => !listed.Contains("corpus:" + Path.GetFileName(d)) && HasBlueprint(d)).Select(d => (id: Path.GetFileName(d), name: NameIn(d)))
                .OrderBy(d => d.name, StringComparer.OrdinalIgnoreCase).Select(d => Row("corpus:" + d.id, d.name, "Workshop subscriptions", d.id)));
            return all;
        }

        static IEnumerable<string> Folders(string of) => Directory.Exists(of) ? Directory.GetDirectories(of).OrderBy(d => d, StringComparer.OrdinalIgnoreCase) : Enumerable.Empty<string>();

        static bool HasBlueprint(string folder)
        {
            try
            {
                return Directory.Exists(folder) && Directory.EnumerateFiles(folder).Any(f => Path.GetFileName(f).Equals("bp.sbc", StringComparison.OrdinalIgnoreCase) || Path.GetFileName(f).Equals("bp.sbcB5", StringComparison.OrdinalIgnoreCase) || f.EndsWith("_legacy.bin"));
            }
            catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
            {
                return false;
            }
        }

        /// <summary>The "blueprints" of a list the generator's tools keep, or none.</summary>
        static List<JsonElement> Rows(string file)
        {
            try
            {
                if (File.Exists(file))
                    using (var json = JsonDocument.Parse(File.ReadAllBytes(file)))
                        return (json.RootElement.ValueKind == JsonValueKind.Array ? json.RootElement : json.RootElement.GetProperty("blueprints")).EnumerateArray().Select(r => r.Clone()).ToList();
            }
            catch (Exception e) when (e is IOException || e is JsonException || e is KeyNotFoundException || e is InvalidOperationException || e is UnauthorizedAccessException)
            {
                Console.Error.WriteLine("{0} can't be read, so it's left out: {1}", file, e.Message);
            }
            return new List<JsonElement>();
        }

        static string Text(JsonElement of, string field) => of.TryGetProperty(field, out var v) && v.ValueKind != JsonValueKind.Null ? v.ToString() : "";

        /// <summary>The name a Workshop item's blueprint was given (its other name is its author's), from the head of its file; else its id.</summary>
        static string NameIn(string folder)
        {
            string file = Path.Combine(folder, "bp.sbc");
            if (!File.Exists(file))
                return Path.GetFileName(folder);
            var key = (file, File.GetLastWriteTimeUtc(file));
            lock (s_names)
            {
                if (s_names.TryGetValue(key, out string name))
                    return name;
                var head = new char[8192];
                using (var reader = new StreamReader(file))
                {
                    int n = reader.ReadBlock(head, 0, head.Length);
                    var m = Regex.Match(new string(head, 0, n), "<Id Type=\"MyObjectBuilder_ShipBlueprintDefinition\" Subtype=\"([^\"]+)\"");
                    return s_names[key] = m.Success ? WebUtility.HtmlDecode(m.Groups[1].Value).Trim() : Path.GetFileName(folder);
                }
            }
        }

        /// <summary>What a source is read from, as it is now: what's kept of it holds while this is the same.</summary>
        public static string Stamp(string source)
        {
            string path = Paths.Find(source), file = BlueprintFile.FileOf(path, out _);
            string Of(string f) => File.Exists(f) ? File.GetLastWriteTimeUtc(f).Ticks.ToString() : "-";
            return path + "|" + Of(file) + "|" + Of(Path.Combine(Path.GetDirectoryName(file), "mods.json"));
        }

        const int KeptOpen = 3;                 // designs: one edited, what it was made from, and that's source

        sealed class Open
        {
            public string Of;
            public int Definitions;
            public Model Model;
            public Analysis.Design Design;
        }

        static readonly List<Open> s_open = new List<Open>();

        static Open Opened(string source, bool fresh)
        {
            string of = Stamp(source) + "|" + Analysis.Corrections.Stamp(source);
            var one = fresh ? null : s_open.Find(o => o.Of == of && o.Definitions == Game.Definitions);
            s_open.RemoveAll(o => o.Of == of);
            if (one == null)
            {
                if (s_open.Count >= KeptOpen)
                    s_open.RemoveAt(0);                     // (before the next is read: they're big)
                var model = Model.Read(source);
                one = new Open { Of = of, Definitions = Game.Definitions, Model = model };
            }
            s_open.Add(one);
            return one;
        }

        /// <summary>A design to be looked at, not changed. The last ones are kept, as the page asks for one thing after the other of them.</summary>
        public static Model Read(string source) => Opened(source, false).Model;

        /// <summary>... and what the analysis makes of it.</summary>
        public static Analysis.Design Analysed(string source, bool fresh = false)
        {
            var one = Opened(source, fresh);
            return one.Design ?? (one.Design = new Analysis.Design(one.Model));
        }

        /// <summary>A name as a file or folder can have it: none Windows gives another meaning.</summary>
        public static string Named(string name, string otherwise = "")
        {
            name = new string((name ?? "").Where(c => c >= ' ' && "<>:\"/\\|?*".IndexOf(c) < 0).ToArray()).Trim(' ', '.');
            name = name.Substring(0, Math.Min(name.Length, 120)).Trim(' ', '.');
            return name == "" ? otherwise : Regex.IsMatch(name, @"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", RegexOptions.IgnoreCase) ? "_" + name : name;
        }

        /// <summary>A source as a blueprint's file: its own, or one made of a prefab, a world's grids or a binary copy.</summary>
        public static string AsBlueprint(string source)
        {
            // (each in its own folder: one may still be on its way when the next is asked for)
            string folder = Path.Combine(Paths.Build, "generator", "converted", "shown", Builder.Hash(Stamp(source))), made = Path.Combine(folder, "bp.sbc");
            var model = Model.Read(source);
            return model.File.IsPlain ? model.File.Path : File.Exists(made) ? made : new Build(model).Save(folder);
        }

        /// <summary>Writes a design among the game's local blueprints, under a name. One that's there is told of and stays, unless it's to be written over.</summary>
        public static Answer Save(string source, string name, bool over)
        {
            name = Named(name);
            if (name == "")
                throw new UserError("a name is needed");
            string folder = Path.Combine(Paths.LocalBlueprints, name);
            if (!over && HasBlueprint(folder))
                return Answer.Json(new { exists = true, name, path = folder }, 409);
            var model = Model.Read(source);
            string thumb = Path.Combine(Path.GetDirectoryName(model.File.Path), "thumb.png"), to = Path.Combine(folder, "thumb.png");
            new Build(model).Save(folder, name);
            if (File.Exists(thumb) && !Path.GetFullPath(thumb).Equals(Path.GetFullPath(to), StringComparison.OrdinalIgnoreCase))
                File.Copy(thumb, to, true);
            return Answer.Json(new { ok = true, name, path = folder, src = "local:" + name });
        }

        /// <summary>Keeps a file sent by the page, and lists the designs it holds.</summary>
        public static Answer Take(Asked asked)
        {
            var (name, bytes) = Sent(asked);
            name = Named(name, "file");
            string folder = Path.Combine(Uploads, name), file = Path.Combine(folder, string.Equals(name, Listing, StringComparison.OrdinalIgnoreCase) ? name + ".sbc" : name);     // (that name is the list's)
            // (looked into before it takes the place of one sent earlier)
            string aside = Path.Combine(Path.GetTempPath(), "SEGenerator-sent-" + Guid.NewGuid().ToString("N"));
            BlueprintFile read;
            Directory.CreateDirectory(aside);
            try
            {
                File.WriteAllBytes(Path.Combine(aside, name), bytes);
                read = BlueprintFile.Read(Path.Combine(aside, name));
            }
            finally
            {
                Directory.Delete(aside, true);
            }
            Paths.Write(file, bytes);
            var designs = read.Names.Select(n => new { src = "file:" + file + (read.Names.Count == 1 ? "" : "#" + n), name = n == "" ? name : n }).ToList();
            Paths.Write(Path.Combine(folder, Listing), Answer.Bytes(designs));
            return Answer.Json(new { kind = read.Kind, sources = designs });
        }

        /// <summary>The file in a form a page sent.</summary>
        static (string name, byte[] bytes) Sent(Asked asked)
        {
            var boundary = Regex.Match(asked.ContentType, "boundary=\"?([^\";]+)");
            var whole = new MemoryStream();
            asked.Body.CopyTo(whole);
            var bytes = whole.ToArray();
            int Find(string text, int from)
            {
                var what = Encoding.ASCII.GetBytes(text);
                for (int i = from; i <= bytes.Length - what.Length; i++)
                {
                    int j = 0;
                    while (j < what.Length && bytes[i + j] == what[j])
                        j++;
                    if (j == what.Length)
                        return i;
                }
                return -1;
            }
            int start = Find("\r\n\r\n", 0), end = start < 0 || !boundary.Success ? -1 : Find("\r\n--" + boundary.Groups[1].Value, start + 2);
            if (end < start + 4)
                throw new UserError("no file was sent");
            string named = Regex.Match(Encoding.UTF8.GetString(bytes, 0, start), "filename=\"([^\"]*)\"").Groups[1].Value;
            return (named.Substring(named.LastIndexOfAny(new[] { '/', '\\' }) + 1), bytes.Skip(start + 4).Take(end - start - 4).ToArray());
        }
    }
}
