using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using SEGenerator.Editing;
using VRageMath;

namespace SEGenerator.Building
{
    /// <summary>What's asked of one grid by its number: a docked craft's own targets, fidelity, crew and banks of thrusters.</summary>
    public sealed class GridRequest
    {
        public readonly Dictionary<string, string> Targets = new Dictionary<string, string>();
        public readonly Dictionary<Stage, double> Fidelity = new Dictionary<Stage, double>();
        public double? Master;
        public readonly CrewRequest Crew = new CrewRequest();
        public readonly ThrustRequest Thrust = new ThrustRequest();

        /// <summary>"grid:G:REST" or "grid:G=REST" in its two parts, or null.</summary>
        internal static (int grid, string rest)? Split(string said) => Regex.Match(said, @"^grid:(\d{1,4})([:=])(.*)$") is Match m && m.Success ? (int.Parse(m.Groups[1].Value, CultureInfo.InvariantCulture), m.Groups[2].Value == "=" ? "=" + m.Groups[3].Value : m.Groups[3].Value) : ((int, string)?)null;
    }

    /// <summary>
    /// Brings docked craft to targets of their own where they stand: each is a design by itself, and everything beside it is in its way. Where the carrier's
    /// fidelity allows, its bay's fittings give way to what a craft gains, and then its machines, which stand elsewhere afterwards; and its bay is stretched where its
    /// hull is what's in the way. A craft that could leave still can.
    /// </summary>
    static class Hangar
    {
        const int Rounds = 4;

        // (a warning's options that would grow the carrier, not the craft)
        static readonly Regex s_forHulls = new Regex(@" \(--stretch [^)]*\)|; --(stretch|grow) .*$");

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
            var one = Tried(source, index, ask, request);
            if (one.IsShort && request.Stretches.Count == 0 && request.Rooms.Count == 0 && InItsWay(source, index, ask, request, one) is (string cut, StretchRequest stretch, string by))
            {
                // (a cut can break what one on both sides wouldn't, and the other way round)
                string why = null;
                if (request.Of(Stage.Skin) > Freedom.Shift)
                    one.Notes.Add("warning: the carrier is in its way (" + by + "); its bay can be stretched (" + cut + ") where the hull's fidelity allows it: --stage skin=0.6");
                else
                    foreach (var side in new[] { stretch, stretch.OnOneSide })
                        try
                        {
                            var hull = Stretched.Of(source, new[] { side }, new HandStep[0], new GrowRequest[0], null, request.Locks, new LayoutRequest(), addsSun: false);
                            var joined = Fitting.Joined(hull, request);         // (what the cut parted has its conveyors again)
                            if (joined.Targets.Unmet.Count > 0)
                            {
                                why = string.Join("; ", joined.Targets.Unmet);
                                continue;
                            }
                            var two = Tried(Model.Of(joined.Build), index, ask, request);
                            if (two.Grown == null || two.IsShort && two.Targets.Shortfall >= one.Targets.Shortfall - 1e-9)
                            {
                                why = two.IsStuck ? two.Why.Message : "it would still be short";
                                continue;
                            }
                            two.Notes.InsertRange(0, hull.Notes.Prepend("the carrier's bay is stretched, as " + by + " stood in the way of what's asked (" + string.Join("; ", one.Targets.Unmet) + "):"));
                            one = two;
                            break;
                        }
                        catch (UserError e)
                        {
                            why = e.Message.Split('\n').Last().Trim();
                        }
                if (why != null && one.Source == source)
                    one.Notes.Add("the carrier is in its way (" + by + "), and its bay isn't stretched (" + cut + "): " + why);
            }
            notes.AddRange(one.Notes.Select(n => "  " + who + ": " + n));
            if (one.Grown == null && !(request.Most && one.IsStuck))
                throw one.Why is NotMet short_ ? new NotMet(short_.Lines.Select(l => who + ": " + l).Concat(one.Notes.Where(n => n.Contains("the carrier is in its way"))).ToList()) : one.Why;
            if (one.Grown == null)
            {
                notes.Add("not met: " + one.Why.Message + "; it stays as it was");
                return source;
            }
            wrong.AddRange(one.Faults.Select(f => who + ": " + f));
            // (machines are brought back by the carrier's own build: to what's asked of the design as it was, or to what that had)
            var had = new Measures(new Build(one.Source), new Design(one.Source).Frame).Kinds;
            var known = request.Targets;
            var back = one.Gone.SelectMany(b => Kind.Given(b).Select(k => k.kind.Name)).Where(k => s_machines.Contains(k) || known.ContainsKey(k)).Distinct().ToList();
            request = request.Without(back.ToDictionary(k => k, k => "=" + (known.TryGetValue(k, out string asked) ? Math.Max(0, Request.Apply(had[k], asked)) : had[k]).ToString("F9", CultureInfo.InvariantCulture)), one.Gone);
            return one.Grown;
        }

        /// <summary>A craft built beside its carrier.</summary>
        sealed class Attempt
        {
            /// <summary>The design it was made on, and that with the craft grown; null where it couldn't be, and why.</summary>
            public Model Source, Grown;
            public UserError Why;
            /// <summary>Some craft couldn't leave any more.</summary>
            public bool IsStuck;
            public Targets Targets;
            /// <summary>The carrier's blocks that may give way, and those that did.</summary>
            public HashSet<Block> May;
            public List<Block> Gone;
            public readonly List<string> Notes = new List<string>();
            public List<string> Faults;
            public bool IsShort => Targets?.Unmet.Count > 0;
        }

        static Attempt Tried(Model source, int index, GridRequest ask, Request request)
        {
            string who = "grid " + index + " (" + source.Grids[index].Name + ")";
            var before = new WaysOut(source);
            var free = before.Order().Select(o => o.craft).ToList();
            var one = new Attempt { Source = source, May = MayGive(source, request) };
            var own = ask.Crew.For(source.About(index), request.ForGrid(ask), one.Notes, rooms: false);
            for (int round = 0; round < Rounds; round++)
            {
                var view = source.About(index);
                var build = new Build(view);
                foreach (var b in one.May)
                    build.Yields.Add(view.Grids[b.Grid.Index].Cells[b.Min]);
                var targets = one.Targets = new Targets(build, new Design(view), own);
                try
                {
                    targets.Meet();
                }
                catch (NotMet e)
                {
                    one.Why = e;
                    return one;
                }
                var faults = Trial.Of(targets, view, Model.Of(build));
                var grown = source.With(Model.Of(build));

                // what the craft reaches into goes, where the carrier can do without it
                var gone = Site.Met(build, view.Grids[index], build.Yields, sparesBurnt: true).Select(b => source.Grids[b.Grid.Index].Cells[b.Min]).ToList();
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
                        one.May.ExceptWith(stays);
                        continue;
                    }
                    grown = grown.With(Model.Of(carrier));
                }
                var after = new WaysOut(grown);
                var leave = after.Order();
                var stuck = free.Where(c => leave.All(o => o.craft != c)).ToList();
                if (stuck.Count > 0)
                {
                    one.IsStuck = true;
                    one.Why = new UserError(who + ": as asked, " + string.Join(", ", stuck.Select(c => "grid " + c)) + " couldn't leave any more: " + string.Join(", ", after.Craft[stuck[0]].OrderBy(w => w.Value.Count).First().Value.Take(4)) + " would be in the way");
                    return one;
                }
                one.Notes.AddRange(targets.Notes.Concat(targets.Warnings.Select(w => "warning: " + s_forHulls.Replace(w, ""))).Concat(targets.Unmet.Select(u => "not met: " + u)));
                if (gone.Count > 0)
                    one.Notes.Add("the carrier gave up for it: " + string.Join(", ", gone.GroupBy(b => b.Key).Select(g => g.Count() + " x " + g.Key)));
                one.Notes.Add(leave.Any(o => o.craft == index) ? "it still has a way out: " + new Design(source).Frame.Named(leave.First(o => o.craft == index).way) : "it had no straight way out, and has none");
                (one.Grown, one.Gone, one.Faults) = (grown, gone, faults);
                return one;
            }
            one.Why = new UserError(who + ": the carrier can't do without what's in its way");
            return one;
        }

        /// <summary>The stretch of the carrier, in --stretch's words too, that moves what's in a craft's way of its hull off it: a cut just before that, as deep as the craft would
        /// reach into it, with the craft's middle on the side that stays; and what's in the way. Null where the carrier isn't what keeps the craft short.</summary>
        static (string cut, StretchRequest stretch, string by)? InItsWay(Model source, int index, GridRequest ask, Request request, Attempt was)
        {
            // what would it need, were the carrier's hull not kept?
            var view = source.About(index);
            var build = new Build(view);
            Grid main = view.Grids[source.Main.Index], craft = view.Grids[index];
            build.Yields.UnionWith(main.Tree.SelectMany(g => g.Blocks));
            var own = ask.Crew.For(view, request.ForGrid(ask), new List<string>(), rooms: false);
            own.Most = true;
            var free = new Targets(build, new Design(view), own);
            free.Meet();
            if (free.Shortfall >= was.Targets.Shortfall - 1e-9)
                return null;
            var may = new HashSet<Vector3I>(was.May.Select(b => b.Min), Vector3I.Comparer);
            var kept = Site.Met(build, craft, main.Blocks.Where(b => !may.Contains(b.Min))).ToList();

            // ... in the carrier's cells
            double size = craft.CellSize / (double)main.CellSize;
            MatrixD pose = craft.Pose * MatrixD.Invert(main.Pose);
            pose.Translation /= main.CellSize;
            BoundingBoxD Box(Vector3I min, Vector3I max) => new BoundingBoxD((new Vector3D(min) - 0.5) * size, (new Vector3D(max) + 0.5) * size).TransformFast(pose);
            const double Touch = 0.02;
            var first = new HashSet<Block>(craft.Blocks);
            var added = build.Grids[index].Where(b => !first.Contains(b)).SelectMany(b => b.FlameCells.Select(c => Box(c, c)).Append(Box(b.Min, b.Max))).ToList();
            var hits = kept.SelectMany(k => added.Select(a => (a, k: new BoundingBoxD(new Vector3D(k.Min) - 0.5, new Vector3D(k.Max) + 0.5)))).Where(h => h.a.GetInflated(-Touch).Intersects(h.k)).ToList();
            if (hits.Count == 0)
                return null;
            var middle = craft.Cells.Keys.Aggregate(Vector3D.Zero, (sum, c) => sum + Vector3D.Transform(new Vector3D(c) * size, pose)) / craft.Cells.Count;
            var toward = hits.Aggregate(Vector3D.Zero, (sum, h) => sum + h.k.Center) / hits.Count - middle;
            int axis = Enumerable.Range(0, 3).OrderByDescending(i => Math.Abs(toward.GetDim(i))).First(), sign = toward.GetDim(axis) > 0 ? 1 : -1;
            // (by the way out from the craft, whichever side it's on)
            double Out(double at) => at * sign;
            double near = hits.Min(h => Out(sign > 0 ? h.k.Min.GetDim(axis) : h.k.Max.GetDim(axis))), far = hits.Max(h => Out(sign > 0 ? h.a.Max.GetDim(axis) : h.a.Min.GetDim(axis)));
            if (Out(middle.GetDim(axis)) > near)
                return null;
            int station = (int)Math.Round(near - 0.5) * sign, by = (int)Math.Ceiling(far - near - 1e-6);
            if (by > StretchRequest.Longest)
                return null;
            string cut = station + ":" + Math.Max(1, by) + ":moulded:axis=" + "xyz"[axis] + (sign > 0 ? "+" : "-");
            return (cut, StretchRequest.Read(cut).Single().Between(station, (int)Math.Round(middle.GetDim(axis))), string.Join(", ", kept.GroupBy(b => b.Subtype == "" ? b.Type : b.Subtype).OrderByDescending(g => g.Count()).Take(4).Select(g => g.Count() + " x " + g.Key)));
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
