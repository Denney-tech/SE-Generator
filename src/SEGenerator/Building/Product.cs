using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using SEGenerator.Editing;

namespace SEGenerator.Building
{
    /// <summary>Targets a build doesn't meet, where it wasn't told to take what goes.</summary>
    public sealed class NotMet : UserError
    {
        public readonly IReadOnlyList<string> Lines;
        public NotMet(IReadOnlyList<string> lines) : base("not as asked (--most takes what goes):\n  " + string.Join("\n  ", lines)) => Lines = lines;
    }

    /// <summary>What a build has or takes needs DLCs it may not use.</summary>
    public sealed class DlcsNeeded : UserError
    {
        public readonly IReadOnlyList<string> Lines, Dlcs;
        public DlcsNeeded(IReadOnlyList<string> lines, IReadOnlyList<string> dlcs) : base("these need DLCs the build may not use:\n  " + string.Join("\n  ", lines)) => (Lines, Dlcs) = (lines, dlcs);
    }

    /// <summary>What a target came to.</summary>
    public sealed class Outcome
    {
        public readonly string Target;
        public readonly double Source, Wanted, Built;
        public Outcome(string target, double source, double wanted, double built) => (Target, Source, Wanted, Built) = (target, source, wanted, built);
    }

    /// <summary>A design built as asked: where it was written, and all that's said of it.</summary>
    public sealed class Product
    {
        /// <summary>The file beside a blueprint that says what's wrong with it; there's none beside a sound one.</summary>
        internal const string Faults = "faults.txt";

        /// <summary>The blueprint's file.</summary>
        public string Path { get; private set; }
        public Model Source { get; private set; }
        /// <summary>What was done, in lines; those told of begin with "warning: " or "not met: ", a docked craft's own with its name before that.</summary>
        public readonly List<string> Lines = new List<string>();
        /// <summary>What the finished blueprint has wrong, each a fault of the generator's.</summary>
        public readonly List<string> Wrong = new List<string>();
        public IReadOnlyList<Outcome> Outcomes { get; private set; } = new Outcome[0];
        /// <summary>What it has otherwise than its source, where nothing was asked of it.</summary>
        public Comparison Comparison { get; private set; }

        readonly Action<string> m_say;
        bool m_isWriting;

        Product(Model source, Action<string> say) => (Source, m_say) = (source, say);

        void Say(IEnumerable<string> lines)
        {
            foreach (string line in lines)
            {
                Lines.Add(line);
                m_say(line);
            }
        }

        static IEnumerable<string> Of(IEnumerable<string> notes, Targets targets) => notes.Concat(targets.Notes).Concat(targets.Warnings.Select(w => "warning: " + w)).Concat(targets.Unmet.Select(u => "not met: " + u));

        /// <param name="say">Hears each line as it's known.</param>
        public static Product Of(Model source, Request request, string folder, Action<string> say)
        {
            var one = new Product(source, say);
            try
            {
                if (request.IsPlain)
                    one.Again(folder);
                else
                    one.BringTo(request, folder);
                if (one.Wrong.Count > 0)
                    File.WriteAllLines(System.IO.Path.Combine(folder, Faults), one.Wrong.Prepend("This blueprint has faults of the generator's:"));
            }
            catch when (one.m_isWriting)
            {
                // (stopped after some of it was written: it isn't what was asked for)
                try
                {
                    Build.Clear(folder);
                }
                catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
                {
                    Console.Error.WriteLine("what's left in {0} isn't a finished build, and can't be taken away: {1}", folder, e.Message);
                }
                throw;
            }
            return one;
        }

        /// <summary>The design as it is, written, read back and compared.</summary>
        void Again(string folder)
        {
            var t = Stopwatch.StartNew();
            var source = Source;
            var build = new Build(source);
            m_isWriting = true;
            Path = build.Save(folder);
            HandWork.Keep(folder, build);
            Say(new[] { string.Format("{0}; written in {1} ms to {2}", string.Join(", ", build.Blocks.GroupBy(build.StageOf).OrderBy(s => s.Key).Select(s => s.Key + " " + s.Count())), t.ElapsedMilliseconds, Path) });
            foreach (var g in source.Grids)
            {
                var parts = Mounts.Parts(g.Blocks, g.Cells);
                if (parts.Count > 1)
                    Say(new[] { string.Format("grid {0} ({1} blocks) doesn't hold together: {2} more pieces, {3}", g.Index, g.Blocks.Count, parts.Count - 1, string.Join("; ", parts.Skip(1).Take(4).Select(p => p.Count + " with " + p[0]))) });
            }
            Comparison = new Comparison(source, Model.Read(Path));
        }

        /// <summary>The design brought to its targets, written, and what was written checked against its source.</summary>
        void BringTo(Request request, string folder)
        {
            var t = Stopwatch.StartNew();
            var source = Source;
            var said = new List<string>();
            var beside = request.Beside(source.Source);
            if (request.Craft.Any)
                source = request.Craft.Of(source, said);
            var asked = request.OfMain(source.Main.Index);
            var main = asked.Grids.TryGetValue(source.Main.Index, out var its) && its.Crew.Any ? its.Crew : asked.Crew;
            var before = source;
            bool hasCraft = asked.Grids.Keys.Any(g => g != source.Main.Index);          // (one left as it was may be shut in by what the carrier gets)
            source = Hangar.Of(source, ref asked, said, Wrong);
            var docked = new[] { before, source }.Distinct().ToList();                  // (one may have a way out only since its bay was cleared for it)
            Fitting fitted;
            bool isTold = false, hasRooms = true;
            try
            {
                request = main.For(source, asked, said);
                hasRooms = !request.Stretches.SequenceEqual(asked.Stretches);
                Say(said);
                isTold = true;
                fitted = Fitting.Of(source, request);
            }
            catch (UserError e) when (!(e is DlcsNeeded) && asked.Most && hasRooms)
            {
                // (the section is too short for them, or no cut takes one that long)
                if (!isTold)
                    Say(said);
                Say(new[] { "warning: no new section takes the rooms of their own (" + e.Message.Split('\n').Last().Trim() + "): built without" });
                request = main.For(source, asked, new List<string>(), rooms: false);
                fitted = Fitting.Of(source, request);
            }
            Say(Of(fitted.Notes, fitted.Targets));
            m_isWriting = true;
            Path = fitted.Build.Save(folder);
            Say(new[] { t.ElapsedMilliseconds + " ms, written to " + Path });
            Outcomes = fitted.Targets.Outcomes;
            var written = Model.Read(Path, beside);
            Wrong.AddRange(Trial.Of(fitted.Targets, fitted.Source, written));
            // (the carrier's own machines came after its craft)
            var shut = docked.SelectMany(d => Hangar.Stuck(d, fitted.Build, written)).Distinct().ToList();
            if (hasCraft)
                Wrong.AddRange(shut);
            else
                Say(shut.Select(s => "warning: " + s).ToList());
            if (request.Hand.Any(s => s.After == HandStep.When.Build))
            {
                var first = fitted.Targets;
                fitted = Fitting.ByHand(fitted, request);
                Say(Of(fitted.Notes, fitted.Targets));
                fitted.Build.Save(folder);
                var came = new Measures(fitted.Build, fitted.Targets.Design.Frame);
                Outcomes = Outcomes.Select(o => new Outcome(o.Target, o.Source, o.Wanted, Targets.Value(came, o.Target))).ToList();
                written = Model.Read(Path, beside);
                Wrong.AddRange(Trial.Of(fitted.Targets, fitted.Source, written));
                // (an airlock may be taken apart by hand, and a craft shut in, so that's no fault)
                var now = first.Locks.Count > 0 ? new Design(fitted.Build.Main(written)) : null;
                Say(docked.SelectMany(d => Hangar.Stuck(d, fitted.Build, written)).Except(shut).Concat(now == null ? new string[0] : Trial.Idle(first, now).Concat(Trial.Untanked(first, now))).Select(l => "warning: as changed by hand, " + l).ToList());
            }
            HandWork.Keep(folder, fitted.Build);
        }
    }
}
