using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;

namespace SEGenerator.Serving
{
    /// <summary>What would put a warning right, as buttons on the page: the options it names, each as a change to the request.</summary>
    static class Fixes
    {
        static readonly Regex s_option = new Regex("--(?<name>[a-z][a-z-]*[a-z])( (\"(?<said>[^\"]+)\"|(?<said>[^\\s;,()\"]+)))?");
        static readonly Dictionary<string, string> s_machines = new Dictionary<string, string>
        {
            ["dead"] = "Keep machines out of rooms (dead space only: short of the target where none is left)", ["walls"] = "Stand machines against the rooms' walls, off the walk", ["hidden"] = "Hide machines behind a false wall",
            ["both"] = "Stand machines against the rooms' walls, or hide them behind a false one",
        };

        /// <param name="request">The options asked for already: what's among them isn't offered again.</param>
        /// <param name="stages">With the stages' fidelities, which the page finds by itself where a build stopped.</param>
        public static List<object> In(string text, IReadOnlyList<string> request, bool stages = true)
        {
            var fixes = new List<object>();
            foreach (Match m in s_option.Matches(text))
            {
                var (label, patch) = Of(m.Groups["name"].Value, m.Groups["said"].Value, stages, request.Any(r => r.Contains(":fit")));
                if (label != null)
                    fixes.Add(new { label, patch, cli = m.Value, recommended = fixes.Count == 0 });
            }
            return fixes;
        }

        static (string label, object patch) Of(string option, string said, bool stages, bool isFitted)
        {
            var parts = said.Split(new[] { '=' }, 2);
            switch (option)
            {
                case "stage" when stages && parts.Length == 2 && double.TryParse(parts[1], NumberStyles.Float, CultureInfo.InvariantCulture, out double f):
                    return ("Set the " + parts[0] + " stage's fidelity to " + parts[1], new { stages = new Dictionary<string, double> { [parts[0]] = f } });
                case "machinery-rooms" when s_machines.ContainsKey(said):
                    return (s_machines[said], new { machinery_rooms = said });
                case "conveyor-outside" when said != "":
                    return ("Let conveyors run over the hull's outside: " + said, new { conveyor_outside = said });
                case "no-symmetry":
                    return ("Add single blocks rather than mirrored pairs", new { symmetric = false });
                case "bank" when parts.Length == 2:
                    return (said.EndsWith("odd=up") ? "Round up: a mirrored pair more" : said.EndsWith("odd=single") ? "One more on the mirror plane" : "Set the thruster bank " + said, new { bank = said });
                case "layout" when parts.Length == 2:
                    return ("Allow " + parts[0] + " on " + (parts[1] == "any" ? "any deck" : "deck " + parts[1]), new { layout_allow = said });
                case "sun-wings" when int.TryParse(said, out int cells):
                    return ("Let the sun rows hang out past the hull's sides, by " + cells + " cells", new { sun_wings = cells });
                case "stretch" when said.EndsWith(":fit") && !isFitted:
                    return ("Stretch the hull (moulded), trying up to 4 more cells until they take their own place", new { stretch = new { moulded = true, fit = 4 } });
                case "stretch" when said.Contains(":zone="):
                    string zone = said.Substring(said.IndexOf(":zone=", StringComparison.Ordinal) + 6);
                    return ("Make a stretch's new section the " + zone, new { stretch_zone = zone });
                case "grow" when said.Split(':') is var room && room.Length == 5 && int.TryParse(room[0], out int floor):
                    return ("Build a " + room[4] + " onto the hull (" + floor + " cells of floor)", new { grow = new { floor, side = room[1], symmetry = room[2], twin = room[3], zone = room[4] } });
                default:
                    return default;
            }
        }
    }
}
