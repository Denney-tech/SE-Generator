using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Game.Entities;
using SEGenerator.Blueprints;
using VRage.Game;
using VRageMath;

namespace SEGenerator.Analysis
{
    /// <summary>The design's palette in layers, a narrower one over a broader (the grid's, a room's, a purpose's, a module's), its skins, and its clutter.</summary>
    public sealed class Style
    {
        const double Covered = 0.95, AccentLeast = 0.02;
        const int ArmourMost = 6;

        public static readonly HashSet<string> Clutters = new HashSet<string> { "railings and trim", "furniture", "interior lights and inset decor", "screens", "neon",
            "lab screens and billboards", "laboratory decor", "entertainment", "couches", "desks", "command furniture", "damaged conduits", "planters", "kitchen", "bathrooms" };

        /// <summary>A set of blocks' main colour (as saved: hue, and saturation and value from the game's middle), and its share of them.</summary>
        public readonly struct Paint
        {
            public readonly Vector3 Colour;
            public readonly double Share;
            public readonly int Blocks;

            public Paint(Vector3 colour, double share, int blocks)
            {
                Colour = colour;
                Share = share;
                Blocks = blocks;
            }

            public Color Rgb => Style.Rgb(Colour);
            public string Name => NameOf(Colour);
        }

        /// <summary>Every colour, the most used first, and how many of them cover nearly all the blocks.</summary>
        public readonly IReadOnlyList<Paint> Colours;
        public readonly int Size;
        /// <summary>The armour's: primary, secondary, then the accents.</summary>
        public readonly IReadOnlyList<Paint> Armour;
        /// <summary>The rooms whose main colour isn't the primary; the purposes of two blocks or more; the other grids.</summary>
        public readonly Dictionary<int, Paint> Rooms = new Dictionary<int, Paint>();
        public readonly SortedDictionary<string, Paint> Purposes = new SortedDictionary<string, Paint>(StringComparer.Ordinal);
        public readonly Dictionary<Grid, Paint> Grids = new Dictionary<Grid, Paint>();
        public readonly Tally<string> Skins = new Tally<string>();
        /// <summary>The main grid's decorative blocks: a cell of its rooms, and a hundred cells of its hull.</summary>
        public readonly int Clutter;
        public readonly double? ClutterPerRoomCell;
        public readonly double ClutterPerHundred;

        public Style(Model model, Air air)
        {
            var blocks = model.Blocks.ToList();
            Colours = Palette(blocks);
            double covered = 0;
            foreach (var c in Colours.TakeWhile(c => covered < Covered))
            {
                covered += c.Share;
                Size++;
            }
            Armour = Palette(blocks.Where(Shell.IsArmour)).Take(ArmourMost).TakeWhile(c => c.Share >= AccentLeast).ToList();
            foreach (var purpose in blocks.SelectMany(b => b.Use.Purposes.Select(p => (p, b))).GroupBy(x => x.p, x => x.b).Where(p => p.Count() > 1))
                Purposes[purpose.Key] = Palette(purpose)[0];
            for (int i = 0; i < air.Rooms.Count; i++)
            {
                var inRoom = Palette(air.Rooms[i].Cells.Sorted().Where(air.Grid.Cells.ContainsKey).Select(c => air.Grid.Cells[c]).Distinct());
                if (inRoom.Count > 0 && (Armour.Count == 0 || inRoom[0].Colour != Armour[0].Colour))
                    Rooms[i] = inRoom[0];
            }
            foreach (var g in model.Grids.Where(g => g.Blocks.Count > 0))
                Grids[g] = Palette(g.Blocks)[0];
            foreach (var b in blocks.Where(b => !string.IsNullOrEmpty(b.Data.SkinSubtypeId)))
                Skins.Add(b.Data.SkinSubtypeId);
            Clutter = air.Grid.Blocks.Count(b => Clutters.Contains(b.Family));
            int cells = air.Rooms.Sum(r => r.Cells.Count);
            ClutterPerRoomCell = cells > 0 ? (double)Clutter / cells : (double?)null;
            ClutterPerHundred = 100.0 * Clutter / Math.Max(air.Envelope.Volume.Count, 1);
        }

        /// <summary>The armour role a colour has: primary, secondary, accent, or own.</summary>
        public string RoleOf(Vector3 colour)
        {
            int i = Armour.Select(a => a.Colour).ToList().IndexOf(colour);
            return i < 0 ? "own" : i == 0 ? "primary" : i == 1 ? "secondary" : "accent";
        }

        /// <summary>The blocks' colours, the most used first.</summary>
        static List<Paint> Palette(IEnumerable<Block> blocks)
        {
            var votes = new Tally<Vector3>();
            foreach (var b in blocks)
                votes.Add(Round(b.Data.ColorMaskHSV));
            double total = votes.Total;
            return votes.Ranked.Select(c => new Paint(c.Key, c.Value / total, (int)c.Value)).ToList();
        }

        static Vector3 Round(Vector3 c) => new Vector3((float)Math.Round(c.X, 3), (float)Math.Round(c.Y, 3), (float)Math.Round(c.Z, 3));

        /// <summary>A saved colour as the game shows it.</summary>
        public static Color Rgb(Vector3 saved) => MyColorPickerConstants.HSVOffsetToHSV(saved).HSVtoColor();

        static string NameOf(Vector3 saved)
        {
            var hsv = MyColorPickerConstants.HSVOffsetToHSV(saved);
            double s = Math.Round(hsv.Y, 3), v = Math.Round(hsv.Z, 3), hue = (hsv.X % 1 + 1) % 1 * 360;       // (a builder's steps fall on the limits)
            if (s < 0.18)
                return v > 0.8 ? "white" : v >= 0.6 ? "light grey" : v >= 0.35 ? "grey" : v >= 0.15 ? "dark grey" : "black";
            return (v < 0.35 ? "dark " : "") + (hue < 15 ? "red" : hue < 40 ? "orange" : hue < 65 ? s < 0.75 ? "gold" : "yellow" : hue < 160 ? "green" : hue < 200 ? "cyan"
                : hue < 255 ? "blue" : hue < 290 ? "purple" : hue < 335 ? "magenta" : "red");
        }
    }
}
