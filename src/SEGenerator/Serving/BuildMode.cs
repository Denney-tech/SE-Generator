using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using Sandbox.Definitions;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using SEGenerator.Editing;
using VRageMath;

namespace SEGenerator.Serving
{
    /// <summary>The page's build mode: a design's blocks and rooms to pick from, its hand edits made, and the edited design checked, repaired and sorted.</summary>
    static class BuildMode
    {
        static readonly string s_edited = Path.Combine(Paths.Build, "generator", "edited");
        static readonly Kept s_blocks = new Kept(8), s_edits = new Kept(64);

        public static void Add(Server server)
        {
            server.On("/api/blocks", a => s_blocks.Of(Sources.Stamp(a.Source) + "|" + Corrections.Stamp(a.Source), () => Blocks(a.Source)), inGame: true);
            server.On("/api/room", a => Answer.Json(Room(a.Source, a.Number("grid", 0), a["cell"], a["analysis"] != "")), inGame: true);
            server.On("/api/edit", a => Change(a.Text("src"), a.Field("edits")), inGame: true);
            server.On("/api/validate", a => Answer.Json(Validate(a.Text("base"), a.Text("src"), a.Text("source"))), inGame: true);
            server.On("/api/layout", a => Answer.Json(Layout(a.Source, a["base"], a["allow"].Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries))), inGame: true);
            server.On("/api/autosort", a => Answer.Json(Sort(a.Text("src"), a.Text("base"), a.Field("allow"))), inGame: true);
        }

        static int[] C(Vector3I c) => new[] { c.X, c.Y, c.Z };

        /// <summary>Every grid's blocks as they're picked, with where the grid stands in the picture; the paint in use, and what was put in place and painted.</summary>
        static object Blocks(string source)
        {
            var model = Sources.Read(source);
            var paint = model.Blocks.GroupBy(b => ((Vector3)b.Data.ColorMaskHSV, skin: b.Data.SkinSubtypeId ?? "")).OrderByDescending(g => g.Count());
            double[] Hsv(Vector3 c) => new[] { c.X, c.Y, c.Z }.Select(v => Math.Round(v, 4)).ToArray();
            return new
            {
                grids = model.Grids.Select(g => new
                {
                    index = g.Index, size = g.CellSize, R = Panel.Turn(g), pos = Panel.Place(g),
                    blocks = g.Blocks.Select((b, i) => new
                    {
                        i, key = b.Key, name = b.Name, min = C(b.Min), fwd = b.Orientation.Forward.ToString(), up = b.Orientation.Up.ToString(), cells = b.Cells().Select(C), settings = Settings.Of(b.Data), colour = Hsv(b.Data.ColorMaskHSV), skin = b.Data.SkinSubtypeId ?? "",
                    }),
                }),
                zones = HandWork.Zones(HandWork.Painted(source)), manual = HandWork.Rows(HandWork.Placed(source)),
                palette = paint.Select(g => (g, rgb: Style.Rgb(g.Key.Item1))).Select(p => new { hsv = Hsv(p.g.Key.Item1), p.g.Key.skin, n = p.g.Count(), hex = "#" + p.rgb.R.ToString("x2") + p.rgb.G.ToString("x2") + p.rgb.B.ToString("x2") }),
                skins = MyDefinitionManager.Static.GetAssetModifierDefinitions().Where(d => d.Textures.Any(t => t.Filepath?.IndexOf(@"\Models\Cubes\", StringComparison.OrdinalIgnoreCase) >= 0)).Select(d => d.Id.SubtypeName).OrderBy(s => s, StringComparer.Ordinal),
            };
        }

        /// <summary>The room at an open cell, and the zones painted in it.</summary>
        /// <param name="reads">With what the analysis makes of its cells.</param>
        static object Room(string source, int grid, string cell, bool reads)
        {
            var at = cell.Split(',').Select(v => int.TryParse(v, out int n) ? n : (int?)null).ToList();
            if (at.Count != 3 || at.Contains(null))
                throw new UserError("the cell isn't x,y,z: " + cell);
            var seed = new Vector3I(at[0].Value, at[1].Value, at[2].Value);
            var model = Sources.Read(source);
            var room = new Editor(model).Look(grid, seed);
            Vector3I low = room.Cells.Aggregate((a, b) => Vector3I.Min(a, b)), high = room.Cells.Aggregate((a, b) => Vector3I.Max(a, b));
            object Row(Block b) => new { min = C(b.Min), key = b.Key, name = b.Name };
            var said = new Dictionary<string, object>
            {
                ["cells"] = room.Cells.Sorted().Select(C), ["size"] = C(high - low + 1), ["blocks"] = room.Blocks.Select(Row), ["doors"] = room.Doors.Select(Row), ["walls"] = room.Walls, ["grid"] = grid, ["seed"] = C(seed),
                ["zones"] = HandWork.Painted(source).Where(p => p.Key.Item1 == grid && room.Cells.Contains(p.Key.Item2)).GroupBy(p => p.Value).ToDictionary(g => g.Key, g => g.Count()),
            };
            if (reads)
            {
                var design = Sources.Analysed(source);
                var areas = design.Uses.Areas.Where(a => grid == model.Main.Index && a.Grid == null).Select(a => (area: a, cells: a.Cells.Count(room.Cells.Contains))).Where(a => a.cells > 0).OrderByDescending(a => a.cells).ToList();
                said["reads"] = areas.Select(a => new { label = a.area.Label, kind = a.area.Kind, room = a.area.Room?.Index, deck = design.Plan.Decks.Of(a.area.Cells), of = a.area.Cells.Count, a.cells });
                said["unread"] = room.Cells.Count(c => !areas.Any(a => a.area.Cells.Contains(c)));
            }
            return said;
        }

        // (one that can't be read is told of by the edit)
        static string StampOf(string pasted)
        {
            try
            {
                return Sources.Stamp(pasted) + "|";
            }
            catch (UserError)
            {
                return "-|";
            }
        }

        /// <summary>A design with a list of edits made, as a source of its own. The same list again is answered from what it made.</summary>
        static Answer Change(string source, JsonElement edits)
        {
            string list = edits.ValueKind == JsonValueKind.Undefined ? "[]" : edits.GetRawText(), of = string.Join("|", Sources.Stamp(source), Corrections.Stamp(source), string.Concat(Edit.Pasted(Edit.Read(list)).Select(StampOf)), list), folder = Path.Combine(s_edited, Cli.FileName(source, ""), Builder.Hash(of));
            return s_edits.Of(of, () =>
            {
                Building.Build.Clear(folder);
                var editor = Editor.Change(source, list, folder, out string path);
                return new { src = "file:" + path, notes = editor.Notes, manual = HandWork.Rows(HandWork.Standing(editor)) };
            }, fresh: !File.Exists(Path.Combine(folder, "edits.json")));
        }

        /// <param name="first">The design all of it began from, or empty.</param>
        static object Validate(string from, string source, string first)
        {
            var valid = new Validation(Sources.Analysed(from), source, Model.Read(source));
            if (first != "")
                valid.Against(Sources.Analysed(first));
            return new
            {
                checks = valid.Checks.Select(c => new { name = c.Name, ok = c.State != Validation.State.Problem, state = c.State.ToString().ToLowerInvariant(), detail = c.Detail }), repairs = valid.Repairs.Select(e => e.AsWritten), notes = new string[0],
            };
        }

        static LayoutRules Rules(string from, IEnumerable<string> allowed) => new LayoutRules(Sources.Analysed(from), allowed, new Inserted[0]);

        /// <summary>The rooms that stand on a deck the layout of the design it was made from doesn't put them on, and what would allow each.</summary>
        static object Layout(string source, string from, string[] allowed)
        {
            var rules = Rules(from == "" ? source : from, allowed);
            return new
            {
                rules = rules.Decks.ToDictionary(d => d.Key, d => new { decks = d.Value ?? new int[0], any = d.Value == null }), allow = allowed,
                warnings = rules.Check(Sources.Analysed(source)).Select(s => new
                {
                    kind = s.Zone.Kind, id = s.Zone.Id, deck = s.Deck, allowed = s.Allowed, painted = s.Zone.Area?.IsPainted == true, text = s.Told,
                    fixes = new[] { new { label = "Allow " + s.Zone.Kind + " on deck " + s.Deck, allow = s.Zone.Kind + "=" + s.Deck }, new { label = "Allow " + s.Zone.Kind + " on any deck", allow = s.Zone.Kind + "=any" } },
                }),
            };
        }

        /// <summary>The edits that move each of them to a deck it goes on.</summary>
        static object Sort(string source, string from, JsonElement allowed)
        {
            var allow = allowed.ValueKind == JsonValueKind.Array ? allowed.EnumerateArray().Select(a => a.ToString()).ToList() : new List<string>();
            var rules = Rules(from == "" ? source : from, allow);                       // (read first: the game holds the mods of the design read last)
            var sorted = Sorting.Sort(Editor.Of(source, Model.Read(source)), rules);
            return new { edits = sorted.Edits.Select(e => e.AsWritten), moved = sorted.Moved, left = sorted.Stay.Select(s => s.why), before = sorted.Before, after = sorted.After };
        }
    }
}
