using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using SEGenerator.Building;
using VRageMath;

namespace SEGenerator.Editing
{
    /// <summary>
    /// What's kept beside a design changed by hand: the blocks put in place, which a build leaves as they are, and the zones painted.
    /// edits.json is an edited design's own, the whole set; manual.json and zones.json carry them on to what's built from it.
    /// </summary>
    static class HandWork
    {
        /// <summary>The blocks put in place by hand in a design: {(grid, Min): how}.</summary>
        public static Dictionary<(int, Vector3I), string> Placed(string source)
        {
            var placed = new Dictionary<(int, Vector3I), string>();
            foreach (var m in Rows(source, "manual", "edits.json", "manual.json"))
                if (Corrections.CellOf(Corrections.Field(m, "min")) is Vector3I at)
                    placed[(GridOf(m), at)] = Corrections.TextOf(Corrections.Field(m, "how")) ?? "manual";
            return placed;
        }

        /// <summary>The zones painted on it: {(grid, cell): what it's for}.</summary>
        public static Dictionary<(int, Vector3I), string> Painted(string source)
        {
            var painted = new Dictionary<(int, Vector3I), string>();
            foreach (var z in Rows(source, "zones", "edits.json", "zones.json"))
                if (Corrections.TextOf(Corrections.Field(z, "label")) is string label && Corrections.Field(z, "cells") is var cells && cells.ValueKind == JsonValueKind.Array)
                    foreach (var c in cells.EnumerateArray().Select(Corrections.CellOf).Where(c => c != null))
                        painted[(GridOf(z), c.Value)] = label;
            return painted;
        }

        /// <summary>The zones painted on a design's grids besides the main one.</summary>
        internal static IEnumerable<KeyValuePair<(int, Vector3I), string>> Elsewhere(Model model) => model.ZonedElsewhere ?? Painted(model.Source).Where(p => p.Key.Item1 != model.Main.Index);

        /// <summary>Marks the blocks of a design as it was read that were put in place by hand.</summary>
        public static void Mark(Model model) => Mark(model, model.Source);
        public static void Mark(Model model, string source)
        {
            foreach (var p in Placed(source))
                if (p.Key.Item1 < model.Grids.Count && model.Grids[p.Key.Item1].Cells.TryGetValue(p.Key.Item2, out var b) && b.Min == p.Key.Item2)
                    b.Hand = p.Value;
        }

        static int[] C(Vector3I c) => new[] { c.X, c.Y, c.Z };

        /// <summary>The blocks put in place, and the zones painted, as they're written.</summary>
        public static object Rows(IEnumerable<KeyValuePair<(int grid, Vector3I at), string>> placed) => placed.OrderBy(p => p.Key.grid).ThenBy(p => p.Key.at.X).ThenBy(p => p.Key.at.Y).ThenBy(p => p.Key.at.Z)
            .Select(p => new { p.Key.grid, min = C(p.Key.at), how = p.Value }).ToList();
        public static object Zones(IEnumerable<KeyValuePair<(int grid, Vector3I cell), string>> painted) => painted.GroupBy(p => (p.Key.grid, label: p.Value)).OrderBy(g => g.Key.grid).ThenBy(g => g.Key.label, System.StringComparer.Ordinal)
            .Select(g => new { g.Key.grid, g.Key.label, cells = g.Select(p => p.Key.cell).Sorted().Select(C) }).ToList();

        /// <summary>The blocks put in place by hand that are there still.</summary>
        public static IEnumerable<KeyValuePair<(int grid, Vector3I at), string>> Standing(Editor editor)
        {
            var there = editor.Build.Grids.Select(g => new HashSet<Vector3I>(g.Select(b => b.Min), Vector3I.Comparer)).ToList();
            return editor.Placed.Where(p => p.Key.grid < there.Count && there[p.Key.grid].Contains(p.Key.at)).Select(p => Numbered(editor, p));
        }

        /// <summary>What's said of a grid's cell, with the number the grid has in the file.</summary>
        static KeyValuePair<(int grid, Vector3I at), string> Numbered(Editor editor, KeyValuePair<(int grid, Vector3I at), string> p) => new KeyValuePair<(int grid, Vector3I at), string>((editor.Build.NumberOf(p.Key.grid), p.Key.at), p.Value);

        /// <summary>
        /// Writes beside a build what it was made from, its blocks put in place by hand and its zones. What's said of the source holds for
        /// the build too; where cells were put into its hull, source.json has them, so that it's looked for where it went.
        /// </summary>
        public static void Keep(string folder, Build build)
        {
            var source = build.Source;
            void Put(string name, object what) => File.WriteAllText(Path.Combine(folder, name), JsonSerializer.Serialize(what));
            if (source.Inserted.Count == 0)
                Put("source.json", new { from = source.Source });
            else
                Put("source.json", new { grown = new { from = source.Source, inserted = source.Inserted.Select(i => new { axis = i.Axis, sign = i.Sign, at = i.At, by = i.By, within = i.Within is Stations w ? new { axis = w.Axis, from = w.From, to = w.To } : null, notches = i.Notches?.OrderBy(n => n.Key.X).ThenBy(n => n.Key.Y).ThenBy(n => n.Key.Z).Select(n => new[] { n.Key.X, n.Key.Y, n.Key.Z, n.Value }) }) } });
            var manual = build.Blocks.Where(b => b.Hand != null).Select(b => new { grid = build.NumberOf(b.Grid.Index), min = C(b.Min), how = b.Hand }).ToList();
            if (manual.Count > 0)
                Put("manual.json", new { manual });
            var zones = new Corrections(source).Painted.Select(z => (grid: source.Main.Index, z.label, z.cells))
                .Concat(Elsewhere(source).Where(p => p.Key.Item1 < build.Grids.Count && build.Grids[p.Key.Item1].Count > 0).GroupBy(p => (grid: p.Key.Item1, label: p.Value)).Select(g => (g.Key.grid, g.Key.label, cells: g.Select(p => p.Key.Item2).Set())))
                .GroupBy(z => (z.grid, z.label)).Select(g => new { grid = build.NumberOf(g.Key.grid), g.Key.label, cells = g.SelectMany(z => z.cells).Set().Sorted().Select(C) }).ToList();
            if (zones.Count > 0)
                Put("zones.json", new { zones });
        }

        static int GridOf(JsonElement row) => Corrections.CountOf(Corrections.Field(row, "grid")) ?? 0;

        static IEnumerable<JsonElement> Rows(string source, string kind, params string[] files)
        {
            string folder = Corrections.FolderOf(source);
            foreach (string name in files)
                if (Corrections.Json(Path.Combine(folder, name)) is JsonElement file && Corrections.Field(file, kind) is var rows && rows.ValueKind == JsonValueKind.Array)
                    return rows.EnumerateArray().ToList();
            return new JsonElement[0];
        }

        /// <summary>Writes edits.json beside an edited design: a grid the edits left no block of isn't in it, and those after it go by lower numbers.</summary>
        public static void Write(string folder, string source, string edits, Editor editor)
        {
            using (var doc = JsonDocument.Parse(edits))
            {
                var list = doc.RootElement.ValueKind == JsonValueKind.Object ? Corrections.Field(doc.RootElement, "edits") : doc.RootElement;
                File.WriteAllText(Path.Combine(folder, "edits.json"), JsonSerializer.Serialize(new
                {
                    source, edits = list, notes = editor.Notes,
                    manual = Rows(Standing(editor)), zones = Zones(editor.Painted.Where(p => editor.Build.Grids[p.Key.grid].Count > 0).Select(p => Numbered(editor, p))),
                }));
            }
        }
    }
}
