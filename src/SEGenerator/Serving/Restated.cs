using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using SEGenerator.Building;
using SEGenerator.Editing;

namespace SEGenerator.Serving
{
    static partial class Orders
    {
        internal static readonly string[] Flags = { "--no-symmetry", "--most", "--airlock-tank", "--fair", "--chain" };

        /// <summary>The other way round: the options of a build as the page would ask for it, for it to show and to go on from.</summary>
        /// <param name="args">With what isn't of the build's settings among them: the output's folder, the sources, the chain.</param>
        public static JsonObject Restated(IReadOnlyList<string> args, string source)
        {
            JsonObject stages = new JsonObject(), targets = new JsonObject(), blocks = new JsonObject(), placement = new JsonObject(), alone = new JsonObject();
            var stretches = new List<JsonObject>();
            var sun = new Dictionary<string, List<string[]>>();                // {kind: its fields}
            JsonArray auto = new JsonArray(), grow = new JsonArray(), manual = new JsonArray(), more = new JsonArray();
            var all = new JsonObject { ["src"] = source, ["fidelity"] = 1, ["seed"] = 1, ["symmetric"] = true };
            for (int i = 0; i < args.Count; i++)
            {
                string option = args[i];
                if (!option.StartsWith("--"))
                    continue;
                if (Flags.Contains(option))
                {
                    if (option == "--no-symmetry")
                        all["symmetric"] = false;
                    else if (option == "--fair")
                        alone["fair"] = true;
                    else if (option != "--chain")
                        auto.Add(s_words.First(w => w.Value[0] == option).Key);
                    continue;
                }
                if (++i == args.Count)
                    break;
                string said = args[i], name = option.Substring(2);
                int at = said.LastIndexOf('=');
                string of = at < 0 ? "global" : said.Substring(0, at), value = said.Substring(at + 1);
                switch (option)
                {
                    case "--out": case "--from-chain": break;
                    case "--fidelity": case "--seed": all[name] = Number(said); break;
                    case "--stage": stages[of] = Number(value); break;
                    case "--target": targets[said.Split('=')[0]] = said.Substring(said.IndexOf('=') + 1); break;
                    case "--dlcs":
                        blocks[name] = said == "all" || said == "none" || said == "owned" ? (JsonNode)said : new JsonArray(said.Split(',').Select(d => (JsonNode)d.Trim()).ToArray());
                        break;
                    case "--style": Layer(blocks, name, of, value); break;
                    case "--access": case "--visibility": Layer(placement, name, of, value); break;
                    case "--ceiling": Layer(placement, name, of == "global" ? of : "zone:" + of, value); break;
                    case "--stretch": stretches.AddRange(said.Split('|').Select(s => Stretch(s.Trim()))); break;
                    case "--decks": case "--cockpit": alone[name] = Number(said); break;
                    case "--edits":
                        var step = HandStep.Read(said);
                        manual.Add(new JsonObject { ["edits"] = JsonNode.Parse(HandStep.TextOf(step.File)), ["after"] = step.After.ToString().ToLowerInvariant() });
                        break;
                    case "--grow":
                        var room = said.Split(':');
                        var its = new JsonObject { ["floor"] = Number(room[0]) };
                        foreach (var (field, usual, n) in new[] { ("side", "auto", 1), ("symmetry", "auto", 2), ("twin", "spare", 3), ("zone", "", 4), ("how", "bolted", 5) })
                            its[field] = room.ElementAtOrDefault(n) is string part && part != "" ? part : usual;
                        grow.Add(its);
                        break;
                    case "--machinery-hosts": auto.Add("machinery-hosts:" + said.Replace(',', '+')); break;
                    case "--ships": auto.Add("ships:keep=" + said); break;
                    case "--remove-ship": auto.Add("ships:remove=" + said); break;
                    case "--ship-name": auto.Add("ships:name=" + said); break;
                    case "--sun-wings":
                        var wings = said.Split(new[] { ':' }, 2);
                        auto.Add("sunwings:" + wings[0]);
                        if (wings.Length > 1)
                            auto.Add("sunends:" + wings[1]);
                        break;
                    case "--sun":
                        var parts = said.ToLowerInvariant().Split(':');
                        sun[parts[0]] = parts.Skip(1).Select(p => p.Split(new[] { '=' }, 2)).ToList();     // (the last said of a kind is all that holds)
                        break;
                    case "--crew": case "--passengers":
                        auto.Add(Regex.Match(said, @"^(grid:\d+)=(.*)$") is Match m && m.Success ? m.Groups[1].Value + ":" + name + ":" + m.Groups[2].Value : name + ":" + said);
                        break;
                    default:
                        if (s_options.FirstOrDefault(o => o.Value == option).Key is string adjustment)
                            auto.Add(adjustment + ":" + said);
                        else
                            more.Add(new JsonArray(option, said));
                        break;
                }
            }
            // (in the page's words, what one kind doesn't say is as it is for all of them)
            bool isPartial = sun.TryGetValue("all", out var every) && sun.Values.Any(k => every.Any(e => k.All(f => f[0] != e[0])));
            foreach (var kind in sun)
                if (isPartial)
                    more.Add(new JsonArray("--sun", kind.Key + string.Concat(kind.Value.Select(f => ":" + string.Join("=", f)))));
                else
                    foreach (var f in kind.Value)
                        auto.Add(s_sun.First(s => s.Value == f[0]).Key + ":" + kind.Key + "=" + f[1]);
            if (stretches.Count == 1 && (string)stretches[0]["at"] == "bay" && stretches[0].Count == 3 && stretches[0]["moulded"] != null)
                stretches[0] = new JsonObject { ["bay"] = JsonNode.Parse(stretches[0]["by"].ToJsonString()) };
            if (alone.Count > 0)
            {
                if (stretches.Count == 0)
                    stretches.Add(new JsonObject());
                foreach (var a in alone)
                    stretches[0][a.Key] = JsonNode.Parse(a.Value.ToJsonString());
            }
            if (manual.Count > 0 && stretches.Count == 0)
                stretches.Add(new JsonObject());
            (all["stages"], all["targets"], all["auto"]) = (stages, targets, auto);
            void Put(string field, JsonNode what, bool isThere) => all[field] = isThere ? what : null;
            Put("blocks", blocks, blocks.Count > 0);
            Put("placement", placement, placement.Count > 0);
            Put("grow", grow, grow.Count > 0);
            if (more.Count > 0)
                all["options"] = more;                                      // (what the page has no field for)
            if (stretches.Count > 1)
                stretches[0]["then"] = new JsonArray(stretches.Skip(1).ToArray<JsonNode>());
            if (manual.Count > 0)
                stretches[0]["manual"] = manual;
            Put("stretch", stretches.FirstOrDefault(), stretches.Count > 0);
            return all;
        }

        // (a decimal is written as it was said, a double as 0.90000000000000002)
        static JsonNode Number(string said) => decimal.TryParse(said, NumberStyles.Float, CultureInfo.InvariantCulture, out decimal n) ? (JsonNode)n : said;

        /// <summary>LAYER:NAME=V as {LAYER: {NAME: V}}, and global=V as {global: V}.</summary>
        static void Layer(JsonObject to, string option, string of, string value)
        {
            var layers = to[option]?.AsObject();
            if (layers == null)
                to[option] = layers = new JsonObject();
            int at = of.IndexOf(':');
            if (at < 0)
            {
                layers[of] = value;
                return;
            }
            string layer = of.Substring(0, at);
            if (layers[layer] == null)
                layers[layer] = new JsonObject();
            layers[layer][of.Substring(at + 1)] = value;
        }

        /// <summary>AT:CELLS:... in the page's fields.</summary>
        static JsonObject Stretch(string said)
        {
            var parts = said.Split(':');
            var s = new JsonObject { ["at"] = parts[0], ["by"] = Number(parts[1]) };
            JsonArray Names(string joined) => new JsonArray(joined.Split('+').Select(n => (JsonNode)n.Trim()).ToArray());
            JsonArray List(string field) => (JsonArray)(s[field] ?? (s[field] = new JsonArray()));
            foreach (string p in parts.Skip(2))
            {
                var at = p.Split(new[] { '=' }, 2);
                string field = at[0], value = at.ElementAtOrDefault(1);
                var bulge = Regex.Match(p, @"^bulge(h?)=(\d)@(-?\d+)\.\.(-?\d+)$");
                if (bulge.Success)
                    List("ranges").Add(new JsonObject { ["axis"] = bulge.Groups[1].Value == "h" ? "height" : "width", ["by"] = Number(bulge.Groups[2].Value), ["stations"] = new JsonArray(Number(bulge.Groups[3].Value), Number(bulge.Groups[4].Value)) });
                else if ((field == "bulge" || field == "bulgeh") && (s["ranges"] != null || s["bulgeh"] != null || s[field] != null))     // (they're made in turn, and these are written after the first)
                    List("ranges").Add(new JsonObject { ["axis"] = field == "bulgeh" ? "height" : "width", ["by"] = Number(value) });
                else if (field == "zone" || field == "deckzones")
                    s[field] = Names(value);
                else if (field == "rooms" && value != "open" && value != "enclosed")
                    s["enclose"] = Names(value);
                else if (field == "widen")
                    s[field] = value != "0";
                else if (field == "drop")
                    List("drop").Add(new JsonArray(value.Split('@')[0], Names(value.Split('@')[1])));
                else if (field == "fit")
                    s[field] = value == null ? StretchRequest.FitsUsually : Number(value);
                else
                    s[field] = value == null ? true : Number(value);
            }
            return s;
        }
    }
}
