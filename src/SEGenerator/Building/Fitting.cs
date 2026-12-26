using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Building
{
    /// <summary>
    /// A build brought to its targets, its hull as long as they need: with :fit a stretch is made a cell longer at a time while a target stays short
    /// or something added stands out of its preferred place, and the best of them is kept, the shortest of equals. With :prop the hull grows
    /// wider too, a cell each side, whenever its width lags its length, and by a deck where its height lags both and that brings it closer.
    /// </summary>
    sealed class Fitting
    {
        const int Patience = 2;                 // longer hulls in a row that are no better

        /// <summary>The design the build was made on: the source, or that with its hull grown.</summary>
        public Model Source { get; private set; }
        public Build Build { get; private set; }
        public Targets Targets { get; private set; }
        public readonly List<string> Notes = new List<string>();

        /// <summary>The hull takes no cut that would make it wider, or no more decks.</summary>
        internal sealed class NoRoom : UserError
        {
            public readonly bool IsDeck;
            public NoRoom(string message, bool isDeck) : base(message) => IsDeck = isDeck;
        }

        Fitting() { }

        public static Fitting Of(Model source, Request request)
        {
            var first = request.Stretches.FirstOrDefault(s => s.Fits > 0);
            if (first == null)
                return Made(source, request, request.Stretches);
            if (request.Stretches.Count(s => s.Fits > 0) > 1)
                throw new UserError("--stretch: only one stretch can be fitted (fit)");
            // (a length that falls short isn't the last one: what's asked is asked of the best)
            var each = request.Most ? request : request.AsFarAsItGoes();
            var tried = new List<string>();
            Fitting best = null;
            UserError refused = null;
            int stale = 0, by = Math.Max(first.By, first.Shortest), wide = 0, decks = first.Decks;
            var design = first.Proportional ? new Design(source) : null;
            bool canWiden = design != null, canRise = design != null && source.Main.Large;
            for (int i = 0; i <= first.Fits && stale < Patience && by <= StretchRequest.Longest;)
            {
                var stretches = request.Stretches.Select(s => s == first ? first.Of(by, decks) : s).ToList();
                if (wide > 0)
                    stretches.Add(StretchRequest.Sideways(design.Frame.Right, wide));
                string size = by + (wide > 0 || decks > first.Decks ? " long" : "") + (wide > 0 ? " and " + wide + " a side wider" : "") + (decks > first.Decks ? " and " + decks + " decks higher" : "");
                try
                {
                    var one = Made(source, each, stretches);
                    tried.Add(string.Format(CultureInfo.InvariantCulture, "{0}: {1}", size, one.Targets.Unmet.Count == 0 && one.Targets.Astray == 0 ? "all in place"
                        : string.Join(", ", new[] { one.Targets.Unmet.Count > 0 ? one.Targets.Unmet.Count + " short" : null, one.Targets.Astray > 0 ? one.Targets.Astray + " off their place" : null }.Where(t => t != null))));
                    if (best == null || one.IsBetter(best))
                        (best, stale) = (one, 0);
                    else
                        stale++;
                    if (best == one && one.Targets.Unmet.Count == 0 && one.Targets.Astray == 0)
                        break;
                }
                catch (NoRoom e) when (e.IsDeck ? decks > first.Decks : true)
                {
                    tried.Add(e.IsDeck ? decks + " decks higher: the hull takes no more" : wide + " a side wider: the hull takes no such cut");
                    if (e.IsDeck)
                        (canRise, decks) = (false, decks - 1);
                    else
                        (canWiden, wide) = (false, wide - 1);
                    Grow();
                    continue;                                   // (not a try of what was asked for)
                }
                catch (UserError e) when (!(e is DlcsNeeded))                   // (no length would do without them)
                {
                    refused = refused ?? e;
                    tried.Add(size + ": refused");
                    stale++;
                }
                i++;
                Grow();
            }
            if (best == null)
                throw refused;
            if (!request.Most)
                best.Targets.Demand();
            best.Notes.Add("fitted by cells longer: " + string.Join("; ", tried));
            return best;

            void Grow()
            {
                if (design != null)
                {
                    var size = source.Main.Max - source.Main.Min + 1;
                    double Over(Base6Directions.Direction d, double more) => 1 + more / Math.Abs(Frame.Along(size, d));
                    double length = Over(design.Frame.Forward, by), width = Over(design.Frame.Right, 2 * wide), height = Over(design.Frame.Up, Section.DeckHeight * decks);
                    if (canRise && height <= Math.Min(length, width) && Math.Abs(Over(design.Frame.Up, Section.DeckHeight * (decks + 1)) - length) < Math.Abs(height - length))
                    {
                        decks++;
                        return;
                    }
                    if (canWiden && width < length)
                    {
                        wide++;
                        return;
                    }
                }
                by++;
            }
        }

        bool IsBetter(Fitting other)
        {
            double short_ = Math.Round(Targets.Shortfall, 3), its = Math.Round(other.Targets.Shortfall, 3);
            return short_ < its || short_ == its && Targets.Astray < other.Targets.Astray;
        }

        static Fitting Made(Model source, Request request, IReadOnlyList<StretchRequest> stretches)
        {
            var steps = request.Hand.Where(s => s.After != Editing.HandStep.When.Build).ToList();
            // (a room built for nothing said is for what's asked to be furnished)
            string zone = Kind.All.FirstOrDefault(k => k.Where == Kind.Place.Room && request.Targets.ContainsKey(k.Name))?.Zone;
            var stretched = stretches.Count == 0 && steps.Count == 0 && request.Rooms.Count == 0 && !request.Layout.Sorts ? null : Stretched.Of(source, stretches, steps, request.Rooms, zone, request.Locks, request.Layout, request.Targets.Keys.Any(k => SunRequest.Kinds.Any(s => s.Name == k)));
            var one = new Fitting { Source = stretched?.Model ?? source };
            one.Notes.AddRange(stretched?.Notes ?? new List<string>());
            one.Build = new Build(one.Source);
            one.Targets = new Targets(one.Build, new Design(one.Source), request, stretched);
            one.Targets.Meet();
            return one;
        }

        /// <summary>A build changed by hand once more: only its conveyors are seen to after that.</summary>
        public static Fitting ByHand(Fitting built, Request request)
        {
            return Joined(Stretched.ByHand(Model.Of(built.Build), request.Hand.Where(s => s.After == Editing.HandStep.When.Build)), request);
        }

        /// <summary>A design whose hull was changed, with nothing more asked of it: what lost its conveyors has them again.</summary>
        internal static Fitting Joined(Stretched changed, Request request)
        {
            var nothing = new Request { Most = true, Master = request.Master, ConveyorsOutside = request.ConveyorsOutside };
            foreach (var f in request.Fidelity)
                nothing.Fidelity[f.Key] = f.Value;
            nothing.Fidelity[Stage.Placement] = 1;                          // (its machines were moved already)
            var one = new Fitting { Source = changed.Model, Build = new Build(changed.Model) };
            one.Notes.AddRange(changed.Notes);
            one.Targets = new Targets(one.Build, new Design(one.Source), nothing, changed);
            one.Targets.Meet();
            return one;
        }
    }
}
