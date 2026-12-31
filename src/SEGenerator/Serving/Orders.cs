using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Text.RegularExpressions;
using SEGenerator.Building;

namespace SEGenerator.Serving
{
    /// <summary>A build as the page asks for it, and as it keeps it in its settings files, in the command line's options: one grammar for both.</summary>
    static partial class Orders
    {
        // {what an adjustment begins with: the option that takes the rest}
        static readonly Dictionary<string, string> s_options = new Dictionary<string, string>
        {
            ["conveyors"] = "--conveyor-outside", ["conveyor-networks"] = "--conveyor-networks", ["machinery"] = "--machinery-rooms", ["vents"] = "--vents", ["airlock-vents"] = "--airlock-vents", ["airlock-automation"] = "--airlock-automation",
            ["sym"] = "--symmetry", ["mirror"] = "--mirror", ["fill"] = "--thrust-fill", ["bank"] = "--bank", ["layout"] = "--layout", ["upgrades"] = "--upgrades", ["replace"] = "--replace", ["relocate"] = "--relocate",
            ["mix"] = "--mix", ["mess"] = "--mess", ["production-rows"] = "--production-rows", ["irrigation"] = "--irrigation", ["conveyorpieces"] = "--conveyor-pieces", ["sunzone"] = "--sun-zone",
            ["crew"] = "--crew", ["passengers"] = "--passengers",
        };
        static readonly Dictionary<string, string[]> s_words = new Dictionary<string, string[]>
        {
            ["most"] = new[] { "--most" }, ["asymmetric"] = new[] { "--no-symmetry" }, ["ion"] = new[] { "--thrust-fill", "all=ion" }, ["airlock:isolated"] = new[] { "--airlock-tank" },
        };
        // {a sun block adjustment: its part of --sun}
        static readonly Dictionary<string, string> s_sun = new Dictionary<string, string> { ["sunsurf"] = "only", ["sunplace"] = "on", ["sunpoint"] = "point", ["sunedges"] = "edges" };

        /// <param name="kept">Where edits made by hand go that the request holds itself: the options name files.</param>
        public static List<string> Of(JsonElement request, string kept)
        {
            var args = new List<string>();
            void Ask(string option, string said) => args.AddRange(new[] { option, said });
            if (Text(request, "fidelity") is string fidelity)
                Ask("--fidelity", fidelity);
            if (Text(request, "seed") is string seed)
                Ask("--seed", seed);
            if (Field(request, "symmetric").ValueKind == JsonValueKind.False)
                args.Add("--no-symmetry");
            foreach (var s in Fields(request, "stages"))
                if (!IsKeptAnyway(s))
                    Ask("--stage", s.Name + "=" + Said(s.Value));
            foreach (var t in Fields(request, "targets"))
                Ask("--target", t.Name + "=" + Said(t.Value));
            Adjust(Items(request, "auto").Select(Said), Ask, args);
            Look(Field(request, "blocks"), Ask);
            Rules(Field(request, "placement"), Ask);
            Stretches(Field(request, "stretch"), Ask, args, kept);
            var grow = Field(request, "grow");
            foreach (var g in grow.ValueKind == JsonValueKind.Object ? new[] { grow } : Items(request, "grow"))
            {
                Ask("--grow", string.Join(":", new[] { "floor", "side", "symmetry", "twin", "zone", "how" }.Select(f => Text(g, f) ?? "")).TrimEnd(':'));
                if (Is(g, "tank"))
                    args.Add("--airlock-tank");
                if (Text(g, "automation") is string works)
                    Ask("--airlock-automation", works);
            }
            foreach (var o in Items(request, "options"))
                if (o.EnumerateArray().Any(part => Said(part) == "--edits"))         // (as a value too: before it may stand an option that takes none)
                    throw new UserError("a build's settings hold its edits themselves (stretch.manual), and name no file of them");
                else
                    Ask(Said(o[0]), Said(o[1]));
            return args;
        }

        /// <summary>A stage older settings have that every build keeps whole, and are told to.</summary>
        static bool IsKeptAnyway(JsonProperty stage) => !Enum.GetNames(typeof(Stage)).Contains(stage.Name.Split(':').Last(), StringComparer.OrdinalIgnoreCase) && !Regex.IsMatch(stage.Name, @"^grid:\d+$")
            && double.TryParse(Said(stage.Value), NumberStyles.Float, CultureInfo.InvariantCulture, out double f) && f >= 0.95;

        static JsonElement Field(JsonElement of, string name) => of.ValueKind == JsonValueKind.Object && of.TryGetProperty(name, out var v) ? v : default;
        static IEnumerable<JsonProperty> Fields(JsonElement of, string name) => Field(of, name) is var v && v.ValueKind == JsonValueKind.Object ? v.EnumerateObject() : Enumerable.Empty<JsonProperty>();
        static IEnumerable<JsonElement> Items(JsonElement of, string name) => Field(of, name) is var v && v.ValueKind == JsonValueKind.Array ? v.EnumerateArray() : Enumerable.Empty<JsonElement>();
        static string Said(JsonElement v) => v.ValueKind == JsonValueKind.String ? v.GetString() : v.GetRawText();
        /// <summary>A field in words; null where it says nothing.</summary>
        static string Text(JsonElement of, string name) => Field(of, name) is var v && (v.ValueKind == JsonValueKind.Number || v.ValueKind == JsonValueKind.String && v.GetString() != "") ? Said(v) : null;
        static int Count(JsonElement of, string name) => int.TryParse(Text(of, name), NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out int n) ? n : 0;
        static bool Is(JsonElement of, string name) => Field(of, name).ValueKind == JsonValueKind.True;

        static void Adjust(IEnumerable<string> adjustments, Action<string, string> ask, List<string> args)
        {
            var sun = new SortedDictionary<string, Dictionary<string, string>>(StringComparer.Ordinal);
            string wings = null, ends = null;
            foreach (string said in adjustments)
            {
                if (s_words.TryGetValue(said, out var words))
                {
                    args.AddRange(words);
                    continue;
                }
                var grid = Regex.Match(said, @"^(grid:\d+):(crew|passengers):(.*)$");
                if (grid.Success)
                {
                    ask("--" + grid.Groups[2].Value, grid.Groups[1].Value + "=" + grid.Groups[3].Value);
                    continue;
                }
                int at = said.IndexOf(':');
                string what = at < 0 ? said : said.Substring(0, at), rest = said.Substring(at + 1);
                var parts = rest.Split(new[] { '=' }, 2);
                if (at > 0 && s_options.TryGetValue(what, out string option))
                    ask(option, rest);
                else if (what == "machinery-hosts" && rest.Trim('+') == "")
                    ask("--machinery-rooms", "dead");                   // (no room is one)
                else if (what == "machinery-hosts")
                    ask("--machinery-hosts", rest.Replace('+', ','));
                else if (what == "ships" && parts.Length == 2 && new[] { "keep", "remove", "name" }.Contains(parts[0]))
                    ask(parts[0] == "keep" ? "--ships" : parts[0] == "remove" ? "--remove-ship" : "--ship-name", parts[1]);
                else if (what == "sunwings")
                    wings = rest;
                else if (what == "sunends")
                    ends = rest;
                else if (s_sun.TryGetValue(what, out string field) && parts.Length == 2)
                {
                    if (!sun.TryGetValue(parts[0], out var its))
                        sun[parts[0]] = its = new Dictionary<string, string>();
                    its[field] = parts[1];
                }
                else
                    throw new UserError("the generator knows no adjustment \"" + said + "\"");
            }
            if (wings != null && wings != "0")
                ask("--sun-wings", wings + (ends == null ? "" : ":" + ends));
            // (what one kind doesn't say is as it is for all of them)
            sun.TryGetValue("all", out var all);
            foreach (var kind in sun)
                ask("--sun", kind.Key + string.Concat((all ?? kind.Value).Where(f => !kind.Value.ContainsKey(f.Key)).Concat(kind.Value).Select(f => ":" + f.Key + "=" + f.Value)));
        }

        /// <summary>{global: V, LAYER: {NAME: V}} as LAYER:NAME=V each.</summary>
        static void Layers(string option, JsonElement layers, Action<string, string> ask)
        {
            if (layers.ValueKind != JsonValueKind.Object)
                return;
            foreach (var layer in layers.EnumerateObject())
                if (layer.Value.ValueKind == JsonValueKind.Object)
                    foreach (var one in layer.Value.EnumerateObject())
                        ask(option, layer.Name + ":" + one.Name + "=" + Said(one.Value));
                else
                    ask(option, layer.Name + "=" + Said(layer.Value));
        }

        static void Look(JsonElement blocks, Action<string, string> ask)
        {
            var dlcs = Field(blocks, "dlcs");
            if (dlcs.ValueKind == JsonValueKind.String)
                ask("--dlcs", dlcs.GetString());
            else if (dlcs.ValueKind == JsonValueKind.Array)
                ask("--dlcs", dlcs.GetArrayLength() == 0 ? "none" : string.Join(",", dlcs.EnumerateArray().Select(Said)));
            Layers("--style", Field(blocks, "style"), ask);
        }

        static void Rules(JsonElement placement, Action<string, string> ask)
        {
            Layers("--access", Field(placement, "access"), ask);
            Layers("--visibility", Field(placement, "visibility"), ask);
            var ceiling = Field(placement, "ceiling");
            if (Text(ceiling, "global") is string every)
                ask("--ceiling", "global=" + every);
            foreach (var z in Fields(ceiling, "zone"))
                ask("--ceiling", z.Name + "=" + Said(z.Value));
        }

        static void Stretches(JsonElement stretch, Action<string, string> ask, List<string> args, string kept)
        {
            if (stretch.ValueKind != JsonValueKind.Object)
                return;
            foreach (var s in Items(stretch, "then").Prepend(stretch))
                if (Count(s, "by") > 0)
                    ask("--stretch", Stretch(s));
                else
                    foreach (string alone in new[] { "decks", "cockpit" }.Where(f => Count(s, f) > 0))
                        ask("--" + alone, Text(s, alone));
            if (Count(stretch, "by") == 0 && Is(stretch, "fair"))
                args.Add("--fair");
            if (Count(stretch, "bay") > 0)
                ask("--stretch", "bay:" + Count(stretch, "bay") + ":moulded");
            int step = 0;
            foreach (var m in Items(stretch, "manual"))
            {
                Directory.CreateDirectory(kept);
                string file = Path.Combine(kept, "by-hand-" + ++step + ".json");
                File.WriteAllText(file, Field(m, "edits").GetRawText());
                ask("--edits", file + (Text(m, "after") is string after ? ":after=" + after : ""));
            }
        }

        static string Stretch(JsonElement s)
        {
            var said = new List<string> { Text(s, "at") ?? "auto", Text(s, "by") };
            void Add(bool isSo, string part)
            {
                if (isSo)
                    said.Add(part);
            }
            string Joined(string field) => string.Join("+", Items(s, field).Select(Said));
            Add(Is(s, "moulded"), "moulded");
            foreach (string field in new[] { "floor", "runs", "interior", "axis", "mirror" })
                Add(Text(s, field) != null, field + "=" + Text(s, field));
            if (Items(s, "zone").Any())
            {
                said.Add("zone=" + Joined("zone"));
                string rooms = Items(s, "enclose").Any() ? Joined("enclose") : Text(s, "rooms");
                Add(rooms != null, "rooms=" + rooms);
                Add(Text(s, "walls") != null, "walls=" + Text(s, "walls"));
                Add(Field(s, "widen").ValueKind == JsonValueKind.False || Text(s, "widen") == "0", "widen=0");
                Add(Text(s, "level") != null, "level=" + Text(s, "level"));
            }
            Add(Is(s, "moulded") && Count(s, "fit") > 0, "fit=" + Count(s, "fit"));
            Add(Is(s, "prop"), "prop");
            foreach (string field in new[] { "bulge", "bulgeh", "cockpit", "smooth", "decks" })
                Add(Text(s, field) != null, field + "=" + Text(s, field));
            foreach (var r in Items(s, "ranges"))
                said.Add((Text(r, "axis") == "height" ? "bulgeh=" : "bulge=") + Text(r, "by") + (Items(r, "stations").Any() ? "@" + string.Join("..", Items(r, "stations").Select(Said)) : ""));
            Add(Items(s, "deckzones").Any(), "deckzones=" + Joined("deckzones"));
            Add(Is(s, "fair"), "fair");
            foreach (var d in Items(s, "drop"))
                said.Add("drop=" + Said(d[0]) + "@" + string.Join("+", d[1].EnumerateArray().Select(Said)));
            return string.Join(":", said);
        }
    }
}
