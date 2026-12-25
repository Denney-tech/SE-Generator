using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using SEGenerator.Analysis;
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

        static int GridOf(JsonElement row) => Corrections.CountOf(Corrections.Field(row, "grid")) ?? 0;

        static IEnumerable<JsonElement> Rows(string source, string kind, params string[] files)
        {
            string folder = Corrections.FolderOf(source);
            foreach (string name in files)
                if (Corrections.Json(Path.Combine(folder, name)) is JsonElement file && Corrections.Field(file, kind) is var rows && rows.ValueKind == JsonValueKind.Array)
                    return rows.EnumerateArray().ToList();
            return new JsonElement[0];
        }

        /// <summary>Writes edits.json beside an edited design.</summary>
        public static void Write(string folder, string source, string edits, Editor editor)
        {
            int[] C(Vector3I c) => new[] { c.X, c.Y, c.Z };
            using (var doc = JsonDocument.Parse(edits))
            {
                var list = doc.RootElement.ValueKind == JsonValueKind.Object ? Corrections.Field(doc.RootElement, "edits") : doc.RootElement;
                var there = editor.Build.Grids.Select(g => new HashSet<Vector3I>(g.Select(b => b.Min), Vector3I.Comparer)).ToList();
                File.WriteAllText(Path.Combine(folder, "edits.json"), JsonSerializer.Serialize(new
                {
                    source, edits = list, notes = editor.Notes,
                    // (one carried along whose block has since gone is dropped)
                    manual = editor.Placed.Where(p => p.Key.grid < there.Count && there[p.Key.grid].Contains(p.Key.at)).OrderBy(p => p.Key.grid).ThenBy(p => p.Key.at.X).ThenBy(p => p.Key.at.Y).ThenBy(p => p.Key.at.Z)
                        .Select(p => new { p.Key.grid, min = C(p.Key.at), how = p.Value }),
                    zones = editor.Painted.GroupBy(p => (p.Key.grid, label: p.Value)).OrderBy(g => g.Key.grid).ThenBy(g => g.Key.label, System.StringComparer.Ordinal)
                        .Select(g => new { g.Key.grid, g.Key.label, cells = g.Select(p => p.Key.cell).Sorted().Select(C) }),
                }));
            }
        }
    }
}
