using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Building
{
    /// <summary>What's asked of one grid by its number: a docked craft's own targets, fidelity and crew.</summary>
    public sealed class GridRequest
    {
        public readonly Dictionary<string, string> Targets = new Dictionary<string, string>();
        public readonly Dictionary<Stage, double> Fidelity = new Dictionary<Stage, double>();
        public double? Master;
        public readonly CrewRequest Crew = new CrewRequest();

        /// <summary>"grid:G:REST" or "grid:G=REST" in its two parts, or null.</summary>
        internal static (int grid, string rest)? Split(string said) => Regex.Match(said, @"^grid:(\d{1,4})([:=])(.*)$") is Match m && m.Success ? (int.Parse(m.Groups[1].Value, CultureInfo.InvariantCulture), m.Groups[2].Value == "=" ? "=" + m.Groups[3].Value : m.Groups[3].Value) : ((int, string)?)null;
    }

    /// <summary>
    /// Brings docked craft to targets of their own where they stand: each is a design by itself, and everything beside it is in its way. Where the carrier's
    /// fidelity allows, its bay's fittings give way to what a craft gains, and then its machines, which stand elsewhere afterwards. A craft that could leave still can.
    /// </summary>
    static class Hangar
    {
        const int Rounds = 4;

        // what a bay is fitted with; those that part rooms only where they hold no air (Remove says)
        static readonly HashSet<string> s_fittings = new HashSet<string> { "catwalks", "trusses, pipes and beams", "railings and trim", "interior lights and inset decor", "neon", "exterior lights", "walls and pillars" };
        static readonly HashSet<string> s_machines = new HashSet<string> { "cargo", "power", "storage", "h2", "o2", "refineries", "assemblers" };

        /// <summary>The design with its craft built, and the request with what the carrier gave up for them as targets.</summary>
        internal static Model Of(Model source, ref Request request, List<string> notes, List<string> wrong)
        {
            var craft = source.Grids.Where(g => g.Parent == null && g != source.Main && g.Blocks.Count > 0).ToList();
            foreach (int i in request.Grids.Keys.Where(i => i != source.Main.Index && craft.All(c => c.Index != i)))
                throw new UserError("grid " + i + (i >= source.Grids.Count ? ": the design has grids 0 to " + (source.Grids.Count - 1) : source.Grids[i].Parent != null ? " stands on a joint of grid " + source.Grids[i].Parent.Index : " has no blocks")
                    + "; targets of its own have the main grid (" + source.Main.Index + ") and docked craft (" + (craft.Count == 0 ? "none" : string.Join(", ", craft.Select(c => c.Index + " " + c.Name))) + ")");
            foreach (var one in request.Grids.Where(g => g.Key != source.Main.Index).OrderBy(g => g.Key))
                source = Built(source, one.Key, one.Value, ref request, notes, wrong);
            return source;
        }

        static Model Built(Model source, int index, GridRequest ask, ref Request request, List<string> notes, List<string> wrong)
        {
            string who = "grid " + index + " (" + source.Grids[index].Name + ")";
            var before = new WaysOut(source);
            var free = before.Order().Select(o => o.craft).ToList();
            var may = MayGive(source, request);
            var said = new List<string>();
            var own = ask.Crew.For(source.About(index), request.ForGrid(ask), said, rooms: false);
            notes.AddRange(said.Select(n => "  " + who + ": " + n));
            for (int round = 0; round < Rounds; round++)
            {
                var view = source.About(index);
                var build = new Build(view);
                foreach (var b in may)
                    build.Yields.Add(view.Grids[b.Grid.Index].Cells[b.Min]);
                var targets = new Targets(build, new Design(view), own);
                targets.Meet();
                var faults = Trial.Of(targets, view, Model.Of(build));
                var grown = source.With(Model.Of(build));

                // what the craft reaches into goes, where the carrier can do without it
                var gone = Site.Met(build, view.Grids[index], build.Yields).Select(b => source.Grids[b.Grid.Index].Cells[b.Min]).ToList();
                if (gone.Count > 0)
                {
                    var stays = new List<Block>();
                    var carrier = new Build(grown);
                    var deck = new Targets(carrier, new Design(grown), new Request { Most = true });
                    foreach (var b in gone)
                        if (!deck.Give(grown.Grids[b.Grid.Index].Cells[b.Min]))
                            stays.Add(b);
                    if (stays.Count > 0)
                    {
                        may.ExceptWith(stays);
                        continue;
                    }
                    grown = grown.With(Model.Of(carrier));
                }
                var after = new WaysOut(grown);
                var leave = after.Order();
                var stuck = free.Where(c => leave.All(o => o.craft != c)).ToList();
                if (stuck.Count > 0)
                {
                    string why = who + ": as asked, " + string.Join(", ", stuck.Select(c => "grid " + c)) + " couldn't leave any more: " + string.Join(", ", after.Craft[stuck[0]].OrderBy(w => w.Value.Count).First().Value.Take(4)) + " would be in the way";
                    if (!request.Most)
                        throw new UserError(why);
                    notes.Add("not met: " + why + "; it stays as it was");
                    return source;
                }
                notes.AddRange(targets.Notes.Concat(targets.Warnings.Select(w => "warning: " + w)).Concat(targets.Unmet.Select(u => "not met: " + u)).Select(n => "  " + who + ": " + n));
                if (gone.Count > 0)
                    notes.Add("  the carrier gave up for it: " + string.Join(", ", gone.GroupBy(b => b.Key).Select(g => g.Count() + " x " + g.Key)));
                notes.Add("  " + who + (leave.Any(o => o.craft == index) ? " still has a way out: " + new Design(source).Frame.Named(leave.First(o => o.craft == index).way) : ": it had no straight way out, and has none"));
                wrong.AddRange(faults.Select(f => who + ": " + f));
                // (machines are brought back by the carrier's own build: to what's asked of the design as it was, or to what that had)
                var had = new Measures(new Build(source), new Design(source).Frame).Kinds;
                var known = request.Targets;
                var back = gone.SelectMany(b => Kind.Given(b).Select(k => k.kind.Name)).Where(k => s_machines.Contains(k) || known.ContainsKey(k)).Distinct().ToList();
                request = request.Without(back.ToDictionary(k => k, k => "=" + (known.TryGetValue(k, out string asked) ? Math.Max(0, Request.Apply(had[k], asked)) : had[k]).ToString("F9", CultureInfo.InvariantCulture)), gone);
                return grown;
            }
            throw new UserError(who + ": the carrier can't do without what's in its way");
        }

        /// <summary>The craft that could leave the source, and can't leave what's built of it.</summary>
        /// <param name="written">The build as it reads back.</param>
        internal static IEnumerable<string> Stuck(Model source, Build build, Model written)
        {
            var left = new WaysOut(source).Order().Select(o => o.craft).ToList();
            if (left.Count == 0)
                return new string[0];
            var free = new WaysOut(build.Main(written)).Order().Select(o => o.craft).ToList();
            return left.Where(i => build.Grids[i].Count > 0 && !free.Contains(build.NumberOf(i))).Select(i => "grid " + i + " (" + source.Grids[i].Name + ") can't leave any more").ToList();
        }

        /// <summary>The carrier's blocks that may go for a craft.</summary>
        static HashSet<Block> MayGive(Model source, Request request)
        {
            var build = new Build(source);
            return new HashSet<Block>(source.Main.Blocks.Where(b => b.Hand == null && b.Def != null && source.Main.Cells[b.Min] == b)
                .Where(b => s_fittings.Contains(b.Family) ? request.Of(build.StageOf(b)) < Freedom.Keep : request.Of(Stage.Placement) <= Freedom.Shift && Kind.Given(b).Any(k => s_machines.Contains(k.kind.Name))));
        }
    }
}
