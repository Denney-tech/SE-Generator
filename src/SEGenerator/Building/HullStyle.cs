using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>
    /// How a hull is finished, read off its own skin: whether and how steeply it eases the steps in its surface, what its shaped edges are painted, and
    /// the windows, outside lights and runs of trim it wears. What it has too few of to be a style is null.
    /// </summary>
    sealed class HullStyle
    {
        const int Established = 4;              // blocks alike before they're a style
        const int RunLeast = 3, RunsLeast = 8;  // blocks of trim in a line, and in all lines of a kind
        const double Eased = 0.25;              // of the steps in the skin: a hull that eases these does it as a rule
        const double MostEdges = 0.6, FewFlats = 0.25;      // the shares of shaped pieces and of cubes that make a paint the edges'

        /// <summary>A block as the hull wears it: the way its surface faces there, and the way the blocks like it line up.</summary>
        public sealed class Worn
        {
            public Block Like;
            public Direction Out, Along;
            /// <summary>Most of them stand side by side.</summary>
            public bool InRows;
            public int Count;
        }

        /// <summary>Cells the hull takes to ease a step a cell high: 0 where it leaves them square.</summary>
        public readonly int Ease;
        /// <summary>A piece in the paint most of its shaped edges wear, where few of its cubes do.</summary>
        public readonly Block Edge;
        public readonly Worn Window, Light, Trim;

        public static (string, string) PaintOf(Block b) => (b.Data.ColorMaskHSV.ToString(), b.Data.SkinSubtypeId ?? "");

        public HullStyle(Dictionary<Vector3I, Block> cells, Envelope envelope)
        {
            Block At(Vector3I c) => cells.TryGetValue(c, out var b) ? b : null;
            bool IsOpen(Vector3I c) => envelope.Open.Contains(c);
            var skin = envelope.Skin.Sorted().Select(At).Distinct().Where(b => b.Extent == Vector3I.One && b.Def != null).ToList();
            var armour = skin.Where(Fairing.IsPiece).ToList();

            // (a piece that's the same all along one axis is a slope; along two, a cube or a slab)
            var shaped = armour.Where(b => new[] { Direction.Right, Direction.Up, Direction.Backward }.Count(d => !ArmourShapes.Tapers(b, d)) == 1).ToList();
            var cubes = armour.Where(b => b.Subtype.EndsWith("BlockArmorBlock")).ToList();
            Func<Direction, bool> Fills(Block b) => d => ArmourShapes.IsHull(b) && ArmourShapes.Bits(ArmourShapes.PieceOf(b).Faces[(int)d]) == ArmourShapes.N * ArmourShapes.N;
            bool IsStep(Vector3I c, Func<Direction, bool> own)
            {
                var on = Cells.Around.Where(d => own(d) && At(c.Next(d)) is Block b && Fills(b)(Base6Directions.GetFlippedDirection(d))).ToList();
                return on.Any(a => on.Any(b => Frame.Square(a, b) && IsOpen(c.Next(Base6Directions.GetFlippedDirection(a))) && IsOpen(c.Next(Base6Directions.GetFlippedDirection(b)))));
            }
            var eased = shaped.Where(b => IsStep(b.Min, Fills(b))).ToList();
            int square = armour.SelectMany(b => b.Min.Neighbours()).Distinct(Vector3I.Comparer).Count(c => IsOpen(c) && IsStep(c, d => true));
            if (eased.Count >= Established && eased.Count >= Eased * (eased.Count + square))
                Ease = eased.Count(b => b.Subtype.EndsWith("BlockArmorSlope2Base")) > eased.Count(b => b.Subtype.EndsWith("BlockArmorSlope")) ? 2 : 1;

            var edge = shaped.GroupBy(PaintOf).OrderByDescending(g => g.Count()).FirstOrDefault();
            if (edge != null && edge.Count() >= Math.Max(Established, MostEdges * shaped.Count) && cubes.Count(b => PaintOf(b) == edge.Key) <= FewFlats * cubes.Count)
                Edge = edge.First();

            var others = skin.Where(b => !ArmourShapes.IsHull(b)).ToList();
            Worn MostOf(IEnumerable<Worn> worn)
            {
                var most = worn.GroupBy(w => w.Like.Def).OrderByDescending(g => g.Count()).ThenBy(g => g.Key.Key, StringComparer.Ordinal).FirstOrDefault();
                if (most == null || most.Count() < Established)
                    return null;
                var at = most.ToDictionary(w => w.Like.Min, w => w.Out, Vector3I.Comparer);
                var first = most.GroupBy(w => PaintOf(w.Like)).OrderByDescending(g => g.Count()).First().First();
                first.Count = most.Count();
                first.InRows = 2 * most.Count(w => Cells.Around.Any(d => Frame.Square(d, w.Out) && at.TryGetValue(w.Like.Min.Next(d), out var o) && o == w.Out)) > most.Count();
                return first;
            }
            Window = MostOf(others.Where(b => b.Family == "windows").SelectMany(b => Cells.Around.Where(d => b.Seals(b.Min, d) && IsOpen(b.Min.Next(d)) && !IsOpen(b.Min.Next(Base6Directions.GetFlippedDirection(d))) && IsPane(b.Def, b.Orientation, d))
                .Take(1).Select(d => new Worn { Like = b, Out = d })));

            // what stands on the skin: held by armour on one side, and open space on the other
            Direction? OutOf(Block b) => Cells.Around.Where(d => IsOpen(b.Min.Next(d)) && Fills0(At(b.Min.Next(Base6Directions.GetFlippedDirection(d))), d)
                && Mounts.Of(b, cells).Any(o => o.Min == b.Min.Next(Base6Directions.GetFlippedDirection(d)))).Select(d => (Direction?)d).FirstOrDefault();
            bool Fills0(Block b, Direction d) => b != null && ArmourShapes.IsHull(b) && Fills(b)(d);
            Light = MostOf(others.Where(b => b.Type == "InteriorLight" && FillOf(b.Def) <= LampMost).Select(b => (b, to: OutOf(b))).Where(b => b.to != null).Select(b => new Worn { Like = b.b, Out = b.to.Value }));

            var fitted = others.Where(b => (b.Family == "trusses, pipes and beams" || b.Family == "air ducts") && b.Def.Ports.Count == 0).Select(b => (b, to: OutOf(b))).Where(b => b.to != null).ToDictionary(b => b.b.Min, b => b, Vector3I.Comparer);
            var runs = new List<(Worn worn, int length)>();
            foreach (var (b, to) in fitted.Values.OrderBy(f => f.b.Min.X).ThenBy(f => f.b.Min.Y).ThenBy(f => f.b.Min.Z))
                foreach (var along in new[] { Direction.Right, Direction.Up, Direction.Backward }.Where(d => Frame.Square(d, to.Value)))
                {
                    bool GoesOn(Vector3I c) => fitted.TryGetValue(c, out var o) && o.to == to && o.b.Def == b.Def && o.b.Orientation == b.Orientation;
                    if (GoesOn(b.Min.Next(Base6Directions.GetFlippedDirection(along))) || !GoesOn(b.Min.Next(along)) || !Mates.Meet(b, fitted[b.Min.Next(along)].b, along))
                        continue;
                    int length = 1;
                    for (var c = b.Min.Next(along); GoesOn(c); c = c.Next(along))
                        length++;
                    if (length >= RunLeast)
                        runs.Add((new Worn { Like = b, Out = to.Value, Along = along, InRows = true }, length));
                }
            var trim = runs.GroupBy(r => r.worn.Like.Def).OrderByDescending(g => g.Sum(r => r.length)).ThenBy(g => g.Key.Key, StringComparer.Ordinal).FirstOrDefault();
            if (trim != null && trim.Sum(r => r.length) >= RunsLeast)
            {
                Trim = trim.OrderByDescending(r => r.length).First().worn;
                Trim.Count = trim.Sum(r => r.length);
            }
        }

        const double LampMost = 0.15;           // of its cell that a lamp fills: more is a piece of a corridor with a lamp in it

        /// <summary>The share of its cell that a block's body fills.</summary>
        static double FillOf(BlockDef def)
        {
            const int Points = 6;
            int filled = 0;
            for (int i = 0; i < Points * Points * Points; i++)
            {
                var p = (new Vector3D(i % Points, i / Points % Points, i / Points / Points) + 0.5) / Points - 0.5;
                filled += Bodies.Meets(def, p, p, 0.01) ? 1 : 0;
            }
            return filled / (double)(Points * Points * Points);
        }

        /// <summary>Whether a block of one cell is a sheet on one of its faces, posed so.</summary>
        public static bool IsPane(BlockDef def, MyBlockOrientation pose, Direction face)
        {
            const double Edge = 0.35, Wide = 0.25;
            Direction own = pose.TransformDirectionInverse(face);
            Vector3D way = Base6Directions.GetVector(own), a = Base6Directions.GetVector(Base6Directions.GetPerpendicular(own)), b = Vector3D.Cross(way, a);
            return new[] { (Wide, Wide), (-Wide, Wide), (Wide, -Wide), (-Wide, -Wide) }.All(s =>
                Bodies.Meets(def, way * Edge + a * s.Item1 + b * s.Item2, way * 0.52 + a * s.Item1 + b * s.Item2, 0.01) && !Bodies.Meets(def, way * -0.5 + a * s.Item1 + b * s.Item2, way * 0.2 + a * s.Item1 + b * s.Item2, 0.01));
        }

        /// <summary>How a block worn on one of the hull's faces is posed on another, turned so that what faced out and along does there.</summary>
        public static MyBlockOrientation Turned(MyBlockOrientation pose, Direction from, Direction along, Direction to, Direction onward)
        {
            Vector3I Cross(Vector3I a, Vector3I b)
            {
                Vector3I.Cross(ref a, ref b, out var c);
                return c;
            }
            Direction Turn(Direction d)
            {
                Vector3I w = Base6Directions.GetIntVector(d), f = Base6Directions.GetIntVector(from), a = Base6Directions.GetIntVector(along), third = Cross(f, a);
                Vector3I t = Base6Directions.GetIntVector(to), o = Base6Directions.GetIntVector(onward);
                return Base6Directions.GetDirection(t * Vector3I.Dot(w, f) + o * Vector3I.Dot(w, a) + Cross(t, o) * Vector3I.Dot(w, third));
            }
            return new MyBlockOrientation(Turn(pose.Forward), Turn(pose.Up));
        }
    }
}
