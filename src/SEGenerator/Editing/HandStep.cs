using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using SEGenerator.Blueprints;

namespace SEGenerator.Editing
{
    /// <summary>A list of edits made in the middle of a build, so that what's done by hand comes again each time it's built.</summary>
    sealed class HandStep
    {
        /// <summary>The steps of a build one may come after: the hull's stretches, its bulges, its cockpit's room, its decks (all that shapes it), or the build whole.</summary>
        public enum When { Stretch, Bulge, Cockpit, Decks, Build }

        public string File { get; private set; }
        public When After { get; private set; } = When.Decks;
        public IReadOnlyList<Edit> Edits { get; private set; }

        /// <param name="said">FILE[:after=STEP].</param>
        public static HandStep Read(string said)
        {
            var step = new HandStep { File = said };
            var after = Regex.Match(said, "^(.*):after=([^:]*)$");
            if (after.Success)
            {
                if (!Enum.TryParse(after.Groups[2].Value, true, out When when) || !Enum.IsDefined(typeof(When), when) || char.IsDigit(after.Groups[2].Value[0]))
                    throw new UserError("--edits FILE:after=STEP takes a step of " + string.Join(", ", Enum.GetNames(typeof(When)).Select(n => n.ToLowerInvariant())));
                (step.File, step.After) = (after.Groups[1].Value, when);
            }
            step.Edits = Edit.Read(TextOf(step.File));
            return step;
        }

        /// <summary>A file of edits as text.</summary>
        public static string TextOf(string file)
        {
            try
            {
                return System.IO.File.ReadAllText(file);
            }
            catch (Exception e) when (e is IOException || e is UnauthorizedAccessException || e is ArgumentException || e is NotSupportedException)
            {
                throw new UserError("the edits can't be read: " + e.Message);
            }
        }

        public override string ToString() => "by hand after " + (After == When.Build ? "the build" : After.ToString().ToLowerInvariant()) + " (" + Path.GetFileName(File) + ")";
    }
}
