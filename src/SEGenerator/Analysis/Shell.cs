using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Analysis
{
    /// <summary>The hull's shape, cut into stations a cell thick along forward, and its armour's shapes and poses in the design's own directions.</summary>
    public sealed class Shell
    {
        const double Ends = 0.15;               // the share of the length at each end that tells its taper

        public readonly struct Station
        {
            /// <summary>Its place along forward, and the hull's extents and cells there.</summary>
            public readonly int At, Width, Height, Area;

            public Station(int at, int width, int height, int area)
            {
                At = at;
                Width = width;
                Height = height;
                Area = area;
            }
        }

        /// <summary>The stations, bow first.</summary>
        public readonly IReadOnlyList<Station> Stations;
        public int Length => Stations.Count;
        public readonly int Width, Height;
        /// <summary>How boxy the hull is: its share of its bounding box, and the mean of each station's share of its own (1 a box, 0.8 an octagon).</summary>
        public readonly double Fill, SectionFill;
        /// <summary>The ends' mean area against the biggest station's.</summary>
        public readonly double Bow, Stern;

        public readonly int ArmourBlocks, HeavyBlocks;
        /// <summary>Armour blocks by shape: cube, 1:1, 2:1, tip, panel, round; the grid's and the skin's.</summary>
        public readonly Tally<string> Shapes = new Tally<string>(), SkinShapes = new Tally<string>();
        /// <summary>How the armour that isn't cubes is turned: (subtype without its weight, forward, up), in the design's directions.</summary>
        public readonly Tally<(string subtype, string forward, string up)> Poses = new Tally<(string, string, string)>();

        public Shell(Grid g, Frame frame, Envelope envelope)
        {
            Direction f = frame.Forward, u = frame.Up, r = frame.Right;
            int Span(IEnumerable<Vector3I> cells, Direction d)
            {
                int low = int.MaxValue, high = int.MinValue;
                foreach (var c in cells)
                {
                    int at = Frame.Along(c, d);
                    low = Math.Min(low, at);
                    high = Math.Max(high, at);
                }
                return high - low + 1;
            }
            Stations = envelope.Volume.GroupBy(c => Frame.Along(c, f)).OrderByDescending(s => s.Key).Select(s => new Station(s.Key, Span(s, r), Span(s, u), s.Count())).ToList();
            Width = Span(envelope.Volume, r);
            Height = Span(envelope.Volume, u);
            Fill = (double)envelope.Volume.Count / ((double)Length * Width * Height);
            SectionFill = Stations.Average(s => (double)s.Area / (s.Width * s.Height));
            int end = Math.Max(1, (int)Math.Round(Ends * Length));
            double most = Stations.Max(s => s.Area);
            Bow = Stations.Take(end).Average(s => s.Area) / most;
            Stern = Stations.Skip(Length - end).Average(s => s.Area) / most;

            var skin = new HashSet<Block>(envelope.Skin.Select(c => g.Cells[c]));
            foreach (var b in g.Blocks.Where(IsArmour))
            {
                ArmourBlocks++;
                if (b.Subtype.Contains("Heavy"))
                    HeavyBlocks++;
                string shape = Shape(b.Subtype);
                Shapes.Add(shape);
                if (skin.Contains(b))
                    SkinShapes.Add(shape);
                if (shape != "cube")
                    Poses.Add((b.Subtype.Replace("Heavy", ""), frame.Named(b.ToGrid(Direction.Forward)), frame.Named(b.ToGrid(Direction.Up))));
            }
        }

        public static bool IsArmour(Block b) => b.Type == "CubeBlock" && b.Subtype.Contains("Armor");

        /// <summary>An armour block's shape by its name.</summary>
        public static string Shape(string subtype)
        {
            string s = subtype.Replace("Heavy", "").Replace("Large", "").Replace("Small", "");
            bool sloped = s.Contains("Slope") || s.Contains("Corner");
            return s.Contains("Panel") ? "panel" : s.Contains("Round") ? "round" : s.Contains("Tip") ? "tip" : s.Contains("2Base") || s.Contains("2") && sloped ? "2:1"
                : sloped ? "1:1" : s.Contains("ArmorBlock") ? "cube" : "other";
        }
    }
}
