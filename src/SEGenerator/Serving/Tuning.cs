using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text.Json;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Serving
{
    /// <summary>
    /// Tries other values of the analysis's thresholds (Tuned) on the designs whose rooms the owner corrected: those it would agree with more of, and what
    /// that would change on other designs. Nothing changes until the owner takes one.
    /// </summary>
    static class Tuning
    {
        const int Others = 12, Examples = 4;            // designs of the corpus the changes elsewhere are counted on

        public static void Add(Server server) => server.On("/api/tuning", a =>
        {
            if (!a.IsPost)
                return Answer.Json(new { knobs = Tuned.All.ToDictionary(t => t.Name, t => new { label = t.Label, candidates = t.Tries }), now = Tuned.All.ToDictionary(t => t.Name, t => t.Value), tuned = Tuned.Kept });
            switch (a.Text("action"))
            {
                case "preview":
                    return Answer.Json(Preview(out _));
                case "apply":
                    Tuned.Put(a.Text("knob"), a.Field("value") is var v && v.ValueKind == JsonValueKind.Number ? v.GetDouble() : double.NaN);
                    return Answer.Json(new { tuned = Tuned.Kept });
                case "reset":
                    Tuned.Reset(a.Text("knob") == "" ? null : a.Text("knob"));
                    return Answer.Json(new { tuned = Tuned.Kept });
                default:
                    return Answer.Error("action: preview, apply or reset");
            }
        }, inGame: true);

        /// <summary>Does something with a threshold at another value.</summary>
        static T With<T>(Tuned.Threshold t, double value, Func<T> what)
        {
            double was = t.Value;
            t.Value = value;
            try
            {
                return what();
            }
            finally
            {
                t.Value = was;
            }
        }

        /// <summary>What the analysis calls each room, whatever the owner says. The walk and the air stay as they are, so it's quick again.</summary>
        static List<string> Calls(Design d) => new Uses(d).Rooms.Rooms.Select(r => r.Read ?? r.Label).ToList();

        static object Row(Tuned.Threshold t, double value, int agree, int gain, int? flips, List<string> examples) => new { knob = t.Name, label = t.Label, now = t.Value, value, agree, gain, flips, examples };

        public static object Preview(out List<string> lines)
        {
            var clock = Stopwatch.StartNew();
            var told = Corrections.Told().Where(c => c.rows.Any(r => r.Kind == "room kind" && r.Text != null)).ToList();
            var sources = new Dictionary<string, string>();
            foreach (string s in told.Count == 0 ? new List<string>() : Sources.Names())
                sources[Corrections.WorkName(s)] = s;
            // {a design: what the owner calls some of its rooms}
            var said = told.Where(t => sources.ContainsKey(t.name)).Select(t => sources[t.name]).Select(s => new Design(Model.Read(s))).Select(d => (design: d, rooms: d.Corrections.Of("room kind")
                .Where(r => r.At is Vector3I c && r.Text != null && d.Air.RoomOf.ContainsKey(c)).ToDictionary(r => d.Air.RoomOf[r.At.Value], r => r.Text))).ToList();
            int Agreed() => said.Sum(s => Calls(s.design) is var calls ? s.rooms.Count(r => calls[r.Key] == r.Value) : 0);
            int agree = Agreed();
            var tries = Tuned.All.SelectMany(t => t.Tries.Where(v => v != t.Value).Select(v => (t, value: v, agree: With(t, v, Agreed)))).Where(r => r.agree != agree).ToList();
            var gained = tries.Where(r => r.agree > agree).ToDictionary(r => (r.t, r.value), r => (flips: 0, examples: new List<string>()));
            foreach (string s in gained.Count == 0 ? new List<string>() : Sources.Names().Where(s => s.StartsWith("corpus:")).Take(Others).ToList())
            {
                var other = new Design(Model.Read(s));
                var usual = Calls(other);
                foreach (var (t, value) in gained.Keys.ToList())
                {
                    var now = With(t, value, () => Calls(other));
                    var (flips, examples) = gained[(t, value)];
                    foreach (int i in Enumerable.Range(0, usual.Count).Where(i => usual[i] != now[i]))
                    {
                        flips++;
                        if (examples.Count < Examples)
                            examples.Add(s + " room " + i + ": " + usual[i] + " -> " + now[i]);
                    }
                    gained[(t, value)] = (flips, examples);
                }
            }
            var rows = tries.Select(r => (r.t, r.value, r.agree, its: gained.TryGetValue((r.t, r.value), out var g) ? g : (flips: (int?)null, examples: new List<string>()))).OrderByDescending(r => r.agree).ThenBy(r => r.its.Item1 ?? int.MaxValue).ToList();
            int all = said.Sum(s => s.rooms.Count);
            lines = new[] { all + (all == 1 ? " room is" : " rooms are") + " corrected in " + said.Count + (said.Count == 1 ? " design" : " designs") + "; the analysis agrees with " + agree + (rows.Count == 0 ? ", and no threshold's other values change that" : "") }
                .Concat(rows.Select(r => r.t.Name + " " + r.t.Value.ToString("0.###") + " -> " + r.value.ToString("0.###") + ": agrees with " + r.agree + (r.its.Item1 is int n ? "; " + n + " rooms of others change" + (n == 0 ? "" : ": " + string.Join("; ", r.its.Item2)) : ""))).ToList();
            return new { corrections = all, agree, sources = said.Select(s => s.design.Model.Source), rows = rows.Select(r => Row(r.t, r.value, r.agree, r.agree - agree, r.its.Item1, r.its.Item2)), seconds = Math.Round(clock.Elapsed.TotalSeconds, 1) };
        }
    }
}
