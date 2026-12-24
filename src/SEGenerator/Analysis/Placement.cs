using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Analysis
{
    /// <summary>Where a block of the main grid that isn't structure stands.</summary>
    public sealed class Placement
    {
        static readonly HashSet<string> Structure = new HashSet<string> { "light armour", "heavy armour", "armour panels", "railings and trim", "catwalks", "walls and pillars", "floors and structural",
            "trusses, pipes and beams", "corridors and passages", "stairs and ramps", "ladders", "windows", "passages", "uncatalogued" };

        public static bool IsStructure(Block b) => Structure.Contains(b.Family);

        public Block Block;
        /// <summary>The use of the room it stands in, else "exterior" with a face on open space, else "hull".</summary>
        public string Zone;
        /// <summary>The use of the room it's a wall of, or null.</summary>
        public string WallOf;
        /// <summary>From the bow to the stern, from the bottom to the top (0 to 1), and from the mirror plane (0) to the side.</summary>
        public double Station, Height, Lateral;
        /// <summary>Where its front points, in the design's terms.</summary>
        public string Facing;
        /// <summary>The families across its faces, by how many faces.</summary>
        public Tally<string> Against;
        /// <summary>Another of its family touches it.</summary>
        public bool Clustered;
        /// <summary>Cells to the nearest door; null without doors.</summary>
        public int? Door;

        public static List<Placement> Of(Design d, RoomUses uses)
        {
            var g = d.Model.Main;
            var f = d.Frame;
            var doors = g.Blocks.Where(b => b.IsDoor).SelectMany(b => b.Cells()).ToList();
            double Along(Block b, Direction way) => b.Centre.Dot(Base6Directions.GetVector(way));
            (double low, double high) Span(Direction way)
            {
                int a = Frame.Along(g.Min, way), b = Frame.Along(g.Max, way);
                return (Math.Min(a, b), Math.Max(a, b));
            }
            var (stern, bow) = Span(f.Forward);
            var (bottom, top) = Span(f.Up);
            int side = (int)Base6Directions.GetAxis(f.Right);                  // (forward-back, left-right, up-down)
            int axis = side == (int)Base6Directions.Axis.LeftRight ? 0 : side == (int)Base6Directions.Axis.UpDown ? 1 : 2;
            double plane = d.Mirrors[axis].Plane, half = Math.Max(1, Math.Max(Math.Abs(g.Max[axis] - plane), Math.Abs(g.Min[axis] - plane)));
            var all = new List<Placement>();
            foreach (var b in g.Blocks.Where(b => !IsStructure(b) && !(b.Type == "CubeBlock" && b.Subtype.Contains("Armor"))))
            {
                Tally<string> own = new Tally<string>(), walls = new Tally<string>(), against = new Tally<string>();
                foreach (var c in b.Cells())
                {
                    if (uses.ZoneOf.TryGetValue(c, out var z))
                        own.Add(z);
                    foreach (var n in c.Neighbours().Where(n => !n.IsInsideInclusiveEnd(b.Min, b.Max)))
                    {
                        if (uses.ZoneOf.TryGetValue(n, out z))
                            walls.Add(z);
                        if (g.Cells.TryGetValue(n, out var other) && other != b)
                            against.Add(other.Family);
                    }
                }
                all.Add(new Placement
                {
                    Block = b, Zone = own.Count > 0 ? own.Best : b.Cells().Any(d.Air.Envelope.Skin.Contains) ? "exterior" : "hull", WallOf = own.Count == 0 && walls.Count > 0 ? walls.Best : null,
                    Station = (bow - Along(b, f.Forward)) / Math.Max(bow - stern, 1), Height = (Along(b, f.Up) - bottom) / Math.Max(top - bottom, 1), Lateral = Math.Min(Math.Abs(b.Centre.GetDim(axis) - plane) / half, 1),
                    Facing = f.Named(b.ToGrid(Direction.Forward)), Against = against, Clustered = against.Has(b.Family),
                    Door = doors.Count == 0 ? (int?)null : doors.Min(c => (int)Vector3.RectangularDistance(new Vector3(c), b.Centre)),
                });
            }
            return all;
        }
    }
}
