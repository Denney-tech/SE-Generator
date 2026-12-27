using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Definitions;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// Blocks of one kind that stand together, within Gap empty cells of each other: thrusters that push one way, or power blocks of one
    /// type. What stands on the design's joints is a module's.
    /// </summary>
    public sealed class Bank
    {
        const int Gap = 1;
        const double Filled = 0.7;              // a flat cluster that fills less of its rectangle is irregular
        const double Twinned = 0.8;             // of its cells a bank's mirror image shares with its twin

        static readonly Dictionary<string, string> Power = new Dictionary<string, string> { ["BatteryBlock"] = "battery", ["Reactor"] = "reactor", ["HydrogenEngine"] = "hydrogen engine" };
        static readonly string[] Ways = { "along the length", "up", "across" };

        public string Id { get; private set; }
        /// <summary>The way it pushes the design; null for a power bank.</summary>
        public readonly string Push;
        public string Kind => Push != null ? Push + " thrust bank" : "power bank";
        public string Group => Push != null ? "thrust banks" : "power banks";
        public readonly IReadOnlyList<Block> Blocks;
        public readonly HashSet<Vector3I> Cells;
        /// <summary>{size and type: how many}.</summary>
        public readonly Tally<string> Members = new Tally<string>();
        /// <summary>single; a row along the length, up or across; a square, rectangular or irregular cluster, flat; or a 3D cluster.</summary>
        public readonly string Arrangement;
        /// <summary>Its length, height and width, in its own blocks; and a row's gaps, in cells.</summary>
        public readonly int[] Size;
        public readonly IReadOnlyList<int> Gaps = new int[0];
        /// <summary>port, starboard, or centre: across the mirror plane.</summary>
        public readonly string Side;
        public readonly int Aft, Fore;
        /// <summary>Null below the decks, and outside every section.</summary>
        public readonly int? Deck;
        public readonly Section Section;
        /// <summary>The bank its mirror image is, or itself; null with none.</summary>
        public Bank Twin { get; private set; }
        /// <summary>The power banks within Gap cells of it.</summary>
        public IReadOnlyList<Bank> Beside { get; private set; } = new Bank[0];

        Bank(Design d, Decks decks, List<Section> sections, List<Block> blocks, string push)
        {
            Blocks = blocks;
            Push = push;
            Cells = blocks.SelectMany(b => b.Cells()).Set();
            foreach (var b in blocks)
                Members.Add((IsSmall(b) ? "small " : "large ") + (Power.TryGetValue(b.Type, out var power) ? power : ((b.Def?.Game as MyThrustDefinition)?.ThrusterType.String ?? "ion").ToLowerInvariant() + " thruster"));
            var f = d.Frame;
            var axes = new[] { f.Forward, f.Up, f.Right };
            double Along(Block b, Direction way) => b.Centre.Dot(Base6Directions.GetVector(way));
            var extent = axes.Select(a => blocks.Max(b => Math.Abs(Vector3I.Dot(b.Extent, Base6Directions.GetIntVector(a))))).ToArray();
            Size = axes.Select((a, i) => Places(blocks.Select(b => Along(b, a)), extent[i] / 2.0)).ToArray();
            var many = Enumerable.Range(0, 3).Where(i => Size[i] > 1).ToList();
            if (blocks.Count == 1)
                Arrangement = "single";
            else if (many.Count == 1)
            {
                int i = many[0];
                Arrangement = "row " + Ways[i];
                var at = blocks.Select(b => Along(b, axes[i])).OrderBy(x => x).ToList();
                Gaps = at.Skip(1).Zip(at, (b, a) => Math.Max(0, (int)Math.Round(b - a - extent[i]))).ToList();
            }
            else if (many.Count == 2)
                Arrangement = (blocks.Count < Filled * Size[many[0]] * Size[many[1]] ? "irregular" : Size[many[0]] == Size[many[1]] ? "square" : "rectangular") + " cluster";
            else
                Arrangement = "3D cluster";
            int side = MirrorAxis(d), right = Base6Directions.GetIntVector(f.Right)[side];
            var sides = Cells.Select(c => Math.Sign(c[side] - d.PlaneOf(side)) * right).Distinct().ToList();
            Side = sides.Count > 1 || sides[0] == 0 ? "centre" : sides[0] > 0 ? "starboard" : "port";
            Aft = Cells.Min(c => Frame.Along(c, f.Forward));
            Fore = Cells.Max(c => Frame.Along(c, f.Forward));
            int low = Cells.Min(c => Frame.Along(c, f.Up));
            Deck = decks.Levels.Where(l => l.Value <= low + 1).Select(l => (int?)l.Key).DefaultIfEmpty(null).Max();
            Section = sections.FirstOrDefault(s => s.Aft - 0.5 <= (Aft + Fore) / 2.0 && (Aft + Fore) / 2.0 <= s.Fore + 0.5);
        }

        /// <summary>How many places middles stand at: one less than `apart` from a place's first is at that place (blocks of two sizes side by
        /// side aren't in line).</summary>
        static int Places(IEnumerable<double> middles, double apart)
        {
            int n = 0;
            double first = double.NegativeInfinity;
            foreach (double at in middles.OrderBy(x => x))
                if (at - first >= apart)
                    (first, n) = (at, n + 1);
            return n;
        }

        /// <summary>The axis the design's two sides mirror across.</summary>
        internal static int MirrorAxis(Design d) => Enumerable.Range(0, 3).First(i => Base6Directions.GetIntVector(d.Frame.Right)[i] != 0);

        /// <summary>The block's own size, past its grid's (LargeBlockSmallThrust).</summary>
        static bool IsSmall(Block b) => (b.Subtype.StartsWith("LargeBlock") || b.Subtype.StartsWith("SmallBlock") ? b.Subtype.Substring(10) : b.Subtype).Contains("Small");

        public static List<Bank> Find(Design d, Decks decks, List<Section> sections)
        {
            var main = d.Model.Main;
            string PushOf(Block b) => d.Frame.Named(Base6Directions.GetFlippedDirection(b.ToGrid(Direction.Forward)));
            bool Near(Block a, Block b) => (Vector3I.Max(a.Min, b.Min) - Vector3I.Min(a.Max, b.Max)).IsInsideInclusiveEnd(new Vector3I(int.MinValue), new Vector3I(Gap + 1));
            var banks = CraftSpace.Groups(main.Blocks.Where(b => b.Type == "Thrust").ToList(), (a, b) => a.ToGrid(Direction.Forward) == b.ToGrid(Direction.Forward) && Near(a, b)).Select(g => new Bank(d, decks, sections, g, PushOf(g[0])))
                .Concat(CraftSpace.Groups(main.Blocks.Where(b => Power.ContainsKey(b.Type)).ToList(), (a, b) => a.Type == b.Type && Near(a, b)).Select(g => new Bank(d, decks, sections, g, null))).ToList();
            foreach (var kind in banks.GroupBy(b => b.Kind))
            {
                int n = 0;
                foreach (var b in kind)
                    b.Id = b.Kind + " " + ++n;
            }
            int side = MirrorAxis(d), twice = (int)Math.Round(2 * d.PlaneOf(side));
            foreach (var b in banks)
            {
                var image = b.Cells.Select(c =>
                {
                    c[side] = twice - c[side];
                    return c;
                }).Set();
                bool Matches(Bank o) => image.Count(o.Cells.Contains) >= Twinned * Math.Max(b.Cells.Count, o.Cells.Count);
                b.Twin = banks.Where(o => o != b && o.Group == b.Group).OrderByDescending(o => image.Count(o.Cells.Contains)).Take(1).FirstOrDefault(Matches) ?? (Matches(b) ? b : null);
                if (b.Push == null)
                    b.Beside = banks.Where(o => o != b && o.Push == null && o.Blocks.Any(x => b.Blocks.Any(y => Near(x, y)))).ToList();
            }
            return banks;
        }

        public string Text => Arrangement + " of " + Blocks.Count + ": " + string.Join(", ", Members.Ranked.Select(m => m.Value + " " + m.Key)) + "; " + Side + ", stations " + Aft + " to " + Fore
            + (Gaps.Any(g => g > 0) ? ", gaps of " + string.Join("/", Gaps) + " cells" : "") + (Section == null ? "" : ", " + Section.Name) + (Deck is int deck ? ", deck " + deck : ", below the decks")
            + (Twin == null ? "" : Twin == this ? ", its own mirror image" : ", twin of " + Twin.Id) + (Beside.Count == 0 ? "" : "; beside " + string.Join(", ", Beside.Select(b => b.Id)));
    }

    /// <summary>
    /// How alike the design is across a plane normal to one axis, its outside apart from its inside: the plane that mirrors its skin best.
    /// In the hull any piece matches any other (armour, a wall, a window); the rest match by type.
    /// </summary>
    public sealed class Symmetry
    {
        const int Reach = 3;                    // cells either way of the middle
        const double Alike = 0.8;               // of the skin

        static readonly HashSet<string> Hull = new HashSet<string> { "light armour", "heavy armour", "armour panels", "walls and pillars", "floors and structural", "windows", "corridors and passages", "passages" };

        /// <summary>0 for the plane normal to X, 1 to Y, 2 to Z.</summary>
        public readonly int Axis;
        /// <summary>left-right, up-down or fore-aft.</summary>
        public readonly string Role;
        /// <summary>Where the plane stands, in cells; the owner's, where they set one.</summary>
        public readonly double Plane;
        /// <summary>The shares of the skin's cells, those within, and all of them by type, that have their match across it.</summary>
        public readonly double Skin, Inside, Strict;
        public readonly bool Mirrored, IsTold;
        /// <summary>The builder's own mirror plane, saved with the grid.</summary>
        public readonly bool IsSaved;

        /// <param name="asRead">As the analysis has it, whatever the owner says.</param>
        public Symmetry(Design d, int axis, bool asRead = false)
        {
            var g = d.Model.Main;
            Axis = axis;
            bool On(Direction way) => Base6Directions.GetIntVector(way)[axis] != 0;
            Role = On(d.Frame.Forward) ? "fore-aft" : On(d.Frame.Up) ? "up-down" : "left-right";
            IsSaved = (axis == 0 ? g.Data.XMirroxPlane : axis == 1 ? g.Data.YMirroxPlane : g.Data.ZMirroxPlane) != null;
            var kinds = g.Cells.ToDictionary(c => c.Key, c => Shell.IsArmour(c.Value) || Hull.Contains(c.Value.Family) ? "hull" : c.Value.Type, Vector3I.Comparer);
            var skin = d.Air.Envelope.Skin;
            var outer = kinds.Keys.Where(skin.Contains).ToList();
            Vector3I Across(Vector3I c, int twice)
            {
                c[axis] = twice - c[axis];
                return c;
            }
            bool Same(Vector3I c, int twice) => kinds.TryGetValue(Across(c, twice), out var there) && there == kinds[c];
            double SkinAt(int twice) => (double)outer.Count(c => Same(c, twice) && skin.Contains(Across(c, twice))) / Math.Max(outer.Count, 1);
            int middle = g.Min[axis] + g.Max[axis];
            int best = Enumerable.Range(middle - 2 * Reach, 4 * Reach + 1).OrderByDescending(SkinAt).ThenBy(t => Math.Abs(t - middle)).ThenByDescending(t => t).First();
            var told = asRead ? null : d.Corrections.Mirroring(axis);
            if (told != null && d.Corrections.Plane(axis) is double plane)
                best = (int)Math.Round(2 * plane);
            Plane = best / 2.0;
            Skin = SkinAt(best);
            Inside = (double)kinds.Keys.Count(c => !skin.Contains(c) && Same(c, best)) / Math.Max(kinds.Count - outer.Count, 1);
            Strict = (double)g.Cells.Count(c => g.Cells.TryGetValue(Across(c.Key, best), out var there) && there.Type == c.Value.Type) / Math.Max(kinds.Count, 1);
            IsTold = told != null;
            Mirrored = told != null ? told.Field("on").ValueKind != System.Text.Json.JsonValueKind.False : Skin >= Alike;
        }
    }
}
