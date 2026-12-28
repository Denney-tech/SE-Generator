using System;
using System.Collections.Generic;
using System.Linq;
using VRage.Game;
using VRage.Game.Models;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Blueprints
{
    /// <summary>
    /// Which decorative block goes on where another ends: pipes, beams and trim whose outlines meet at the side they share, as the models
    /// show them. (Their collision shapes are plain boxes, mostly.)
    /// </summary>
    static class Mates
    {
        const int N = 16;                       // points along a cell's side
        const double At = 0.47;                 // cells from the middle: just inside the side
        const double Alike = 0.85;              // of an outline that has the other's beside it, both ways round
        static readonly double[] Through = { -0.25, 0, 0.25 };
        const int Least = 6;                    // points: less is no end of anything

        static readonly Dictionary<(BlockDef, MyBlockOrientation, Direction, double), bool[]> s_outlines = new Dictionary<(BlockDef, MyBlockOrientation, Direction, double), bool[]>();
        static readonly Dictionary<(BlockDef, MyBlockOrientation, Direction), (BlockDef, MyBlockOrientation)?> s_straight = new Dictionary<(BlockDef, MyBlockOrientation, Direction), (BlockDef, MyBlockOrientation)?>();
        static readonly Dictionary<(MyCubeSize, string, string), List<BlockDef>> s_sets = new Dictionary<(MyCubeSize, string, string), List<BlockDef>>();

        /// <summary>For another load of the game's definitions.</summary>
        internal static void Forget()
        {
            s_outlines.Clear();
            s_straight.Clear();
            s_sets.Clear();
        }

        /// <summary>The piece of a block's own set that carries on what ends at one of its sides, straight through; the block itself where it does; null where nothing does.</summary>
        public static (BlockDef def, MyBlockOrientation pose)? Straight(Block b, Direction side)
        {
            if (b.Def == null || b.Extent != Vector3I.One)
                return null;
            var key = (b.Def, b.Orientation, side);
            if (s_straight.TryGetValue(key, out var known))
                return known;
            var end = Outline(b.Def, b.Orientation, side);
            (BlockDef, MyBlockOrientation)? best = null;
            if (end.Count(x => x) >= Least)
            {
                var back = Base6Directions.GetFlippedDirection(side);
                double Fit(BlockDef d, MyBlockOrientation pose) => Math.Min(Likeness(end, Outline(d, pose, side)), Likeness(end, Outline(d, pose, back)));
                if (Fit(b.Def, b.Orientation) >= Alike)
                    best = (b.Def, b.Orientation);
                else
                    best = SetOf(b.Def).SelectMany(d => Poses.Select(p => (d, p, fit: Fit(d, p)))).Where(x => x.fit >= Alike)
                        // (the same all through goes before one that starts or ends there: a cap, a flange)
                        .OrderByDescending(x => Math.Round(Through.Average(at => Likeness(end, Outline(x.d, x.p, side, at))), 2)).ThenByDescending(x => x.fit).ThenBy(x => x.d.Key, StringComparer.Ordinal)
                        .Select(x => ((BlockDef, MyBlockOrientation)?)(x.d, x.p)).FirstOrDefault();
            }
            return s_straight[key] = best;
        }

        /// <summary>What ends at the side two blocks share goes on in the other.</summary>
        public static bool Meet(Block a, Block b, Direction side)
        {
            if (a?.Def == null || b?.Def == null || a.Extent != Vector3I.One || b.Extent != Vector3I.One)
                return false;
            var end = Outline(a.Def, a.Orientation, side);
            return end.Count(x => x) >= Least && Likeness(end, Outline(b.Def, b.Orientation, Base6Directions.GetFlippedDirection(side))) >= Alike;
        }

        static readonly List<MyBlockOrientation> Poses = Base6Directions.EnumDirections.SelectMany(f => Base6Directions.EnumDirections.Where(u => Base6Directions.GetAxis(u) != Base6Directions.GetAxis(f)).Select(u => new MyBlockOrientation(f, u))).ToList();

        /// <summary>The one-cell blocks sold together that have the first word of their name in common.</summary>
        static List<BlockDef> SetOf(BlockDef d)
        {
            string DlcsOf(BlockDef x) => string.Join("+", (x.Game.DLCs ?? new string[0]).OrderBy(n => n, StringComparer.Ordinal));
            var key = (d.Game.CubeSize, WordOf(d.Game.Id.SubtypeName), DlcsOf(d));
            if (!s_sets.TryGetValue(key, out var set))
                s_sets[key] = set = Game.Blocks.Where(id => id.TypeId == d.Game.Id.TypeId && WordOf(id.SubtypeName) == key.Item2).Select(id => Sandbox.Definitions.MyDefinitionManager.Static.GetCubeBlockDefinition(id))
                    .Where(x => x != null && x.CubeSize == key.Item1 && x.Size == Vector3I.One && x.Public).Select(BlockDef.Of).Where(x => x.Fault == null && DlcsOf(x) == key.Item3).ToList();
            return set;
        }

        static string WordOf(string subtype)
        {
            foreach (var size in new[] { "LargeBlock", "SmallBlock", "Large", "Small" })
                if (subtype.StartsWith(size, StringComparison.Ordinal))
                {
                    subtype = subtype.Substring(size.Length);
                    break;
                }
            int end = 1;
            while (end < subtype.Length && !char.IsUpper(subtype[end]) && !char.IsDigit(subtype[end]))
                end++;
            return subtype.Substring(0, Math.Min(end, subtype.Length));
        }

        /// <summary>The share of two outlines that have a point of the other's on them or beside them.</summary>
        static double Likeness(bool[] a, bool[] b)
        {
            double Shares(bool[] of, bool[] on)
            {
                int all = 0, met = 0;
                for (int x = 0; x < N; x++)
                    for (int y = 0; y < N; y++)
                    {
                        if (!of[x + N * y])
                            continue;
                        all++;
                        bool any = false;
                        for (int i = Math.Max(x - 1, 0); i <= Math.Min(x + 1, N - 1) && !any; i++)
                            for (int j = Math.Max(y - 1, 0); j <= Math.Min(y + 1, N - 1) && !any; j++)
                                any = on[i + N * j];
                        met += any ? 1 : 0;
                    }
                return all == 0 ? 0 : (double)met / all;
            }
            return Math.Min(Shares(a, b), Shares(b, a));
        }

        /// <summary>Where a block's model passes through a plane just inside one of the sides of its cell, in the grid's axes.</summary>
        static bool[] Outline(BlockDef def, MyBlockOrientation pose, Direction side, double toward = At)
        {
            if (s_outlines.TryGetValue((def, pose, side, toward), out var points))
                return points;
            points = s_outlines[(def, pose, side, toward)] = new bool[N * N];
            if (string.IsNullOrEmpty(def.Game.Model) || !(MyModels.GetModelOnlyData(def.Game.Model) is MyModel model))
                return points;
            pose.GetMatrix(out Matrix turn);
            var way = Base6Directions.GetIntVector(side);
            int axis = way.X != 0 ? 0 : way.Y != 0 ? 1 : 2, one = (axis + 1) % 3, other = (axis + 2) % 3;
            double plane = toward * way[axis], size = def.Game.CubeSize == MyCubeSize.Large ? 2.5 : 0.5;
            Vector3 Place(int vertex) => Vector3.TransformNormal((model.GetVertex(vertex) + def.Game.ModelOffset) / (float)size, turn);
            for (int t = 0; t < model.GetTrianglesCount(); t++)
            {
                var triangle = model.GetTriangle(t);
                Vector3 a = Place(triangle.I0), b = Place(triangle.I1), c = Place(triangle.I2);
                var cut = new List<Vector3>(3);
                foreach (var (p, q) in new[] { (a, b), (b, c), (c, a) })
                {
                    double from = p.GetDim(axis) - plane, to = q.GetDim(axis) - plane;
                    if (from > 0 != to > 0)
                        cut.Add(p + (q - p) * (float)(from / (from - to)));
                }
                if (cut.Count != 2)
                    continue;
                int steps = 1 + (int)((cut[1] - cut[0]).Length() * N * 2);
                for (int i = 0; i <= steps; i++)
                {
                    var at = cut[0] + (cut[1] - cut[0]) * (i / (float)steps);
                    int x = (int)Math.Floor((at.GetDim(one) + 0.5) * N), y = (int)Math.Floor((at.GetDim(other) + 0.5) * N);
                    if (x >= 0 && y >= 0 && x < N && y < N)
                        points[x + N * y] = true;
                }
            }
            return points;
        }
    }
}
