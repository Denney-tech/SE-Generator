using System;
using System.Collections.Generic;
using System.Diagnostics;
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
        public static Product Of(Model source, Request request, string folder, Action<string> say) => request.IsPlain ? Again(source, folder, say) : BroughtTo(source, request, folder, say);

        /// <summary>The design as it is, written, read back and compared.</summary>
        static Product Again(Model source, string folder, Action<string> say)
        {
            var t = Stopwatch.StartNew();
            var one = new Product(source, say);
            var build = new Build(source);
            one.Path = build.Save(folder);
            HandWork.Keep(folder, build);
            one.Say(new[] { string.Format("{0}; written in {1} ms to {2}", string.Join(", ", build.Blocks.GroupBy(build.StageOf).OrderBy(s => s.Key).Select(s => s.Key + " " + s.Count())), t.ElapsedMilliseconds, one.Path) });
            foreach (var g in source.Grids)
            {
                var parts = Mounts.Parts(g.Blocks, g.Cells);
                if (parts.Count > 1)
                    one.Say(new[] { string.Format("grid {0} ({1} blocks) doesn't hold together: {2} more pieces, {3}", g.Index, g.Blocks.Count, parts.Count - 1, string.Join("; ", parts.Skip(1).Take(4).Select(p => p.Count + " with " + p[0]))) });
            }
            one.Comparison = new Comparison(source, Model.Read(one.Path));
            return one;
        }

        /// <summary>The design brought to its targets, written, and what was written checked against its source.</summary>
        static Product BroughtTo(Model source, Request request, string folder, Action<string> say)
        {
            var t = Stopwatch.StartNew();
            var one = new Product(source, say);
            var said = new List<string>();
            if (request.Craft.Any)
                source = request.Craft.Of(source, said);
            var asked = request.OfMain(source.Main.Index);
            var main = asked.Grids.TryGetValue(source.Main.Index, out var its) && its.Crew.Any ? its.Crew : asked.Crew;
            var before = source;
            source = Hangar.Of(source, ref asked, said, one.Wrong);
            bool hasCraft = source != before;
            Fitting fitted;
            bool isTold = false, hasRooms = true;
            try
            {
                request = main.For(source, asked, said);
                hasRooms = !request.Stretches.SequenceEqual(asked.Stretches);
                one.Say(said);
                isTold = true;
                fitted = Fitting.Of(source, request);
            }
            catch (UserError e) when (!(e is DlcsNeeded) && asked.Most && hasRooms)
            {
                // (the section is too short for them, or no cut takes one that long)
                if (!isTold)
                    one.Say(said);
                one.Say(new[] { "warning: no new section takes the rooms of their own (" + e.Message.Split('\n').Last().Trim() + "): built without" });
                request = main.For(source, asked, new List<string>(), rooms: false);
                fitted = Fitting.Of(source, request);
            }
            one.Say(Of(fitted.Notes, fitted.Targets));
            one.Path = fitted.Build.Save(folder);
            one.Say(new[] { t.ElapsedMilliseconds + " ms, written to " + one.Path });
            one.Outcomes = fitted.Targets.Outcomes;
            one.Wrong.AddRange(Trial.Of(fitted.Targets, fitted.Source, Model.Read(one.Path)));
            if (request.Hand.Any(s => s.After == HandStep.When.Build))
            {
                fitted = Fitting.ByHand(fitted, request);
                one.Say(Of(fitted.Notes, fitted.Targets));
                fitted.Build.Save(folder);
                one.Wrong.AddRange(Trial.Of(fitted.Targets, fitted.Source, Model.Read(one.Path)));
            }
            // (the carrier's own machines came after its craft)
            if (hasCraft)
                one.Wrong.AddRange(Hangar.Stuck(before, fitted.Build, Model.Read(one.Path)));
            HandWork.Keep(folder, fitted.Build);
            return one;
        }
    }
}
