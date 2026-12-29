using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>A room bolted onto the hull, for what it's to be finished with once its machines stand.</summary>
    sealed class Grown
    {
        public Vector3I Door;
        public Vector3I? Outer;
        /// <summary>Out of the hull.</summary>
        public Direction Way;
        public HashSet<Vector3I> Cells, Shell;
        public HullStyle Style;
    }

    /// <summary>The hull of a room bolted on, finished as the design's is: bands of paint carried round it, its edges in the hull's edge paint, and its foot eased into the hull.</summary>
    sealed partial class Compartments
    {
        const int Beyond = 3;                   // cells either side of the room where a band of paint is looked for
        const int FootLeast = 2;                // cells of a side's foot

        HullStyle m_style;
        /// <summary>The style's kept out of it: a plain box.</summary>
        bool m_isPlain;

        /// <summary>A room's own axes, and where its outside ends along them.</summary>
        sealed class Box
        {
            public Vector3I Door, On;
            public Vector3I[] Across;           // along the hull, and up
            public int Face;                    // cells from its door to the hull's face
            public int[] Low = new int[2], High = new int[2];

            public int Out(Vector3I c) => Vector3I.Dot(c - Door, On) - Face;
            public int At(Vector3I c, int axis) => Vector3I.Dot(c - Door, Across[axis]);
            public Vector3I Cell(int into, int a, int b) => Door + On * (Face + into) + Across[0] * a + Across[1] * b;
        }

        Box BoxOf(Room r)
        {
            var box = new Box { Door = r.Door, On = Base6Directions.GetIntVector(r.Way), Face = r.Passage.Count, Across = new[] { Base6Directions.GetIntVector(Base6Directions.GetCross(r.Way, m_up)), Base6Directions.GetIntVector(m_up) } };
            for (int i = 0; i < 2; i++)
            {
                box.Low[i] = r.Shell.Min(c => box.At(c, i));
                box.High[i] = r.Shell.Max(c => box.At(c, i));
            }
            return box;
        }

        /// <summary>{a cell of the room's shell, or of its foot: the block of a band of paint that runs into it}: the hull has the same accent on both sides of the room, at that height or that far along.</summary>
        Dictionary<Vector3I, Block> Bands(Room r, Box box, IEnumerable<Vector3I> foot, Block like)
        {
            var bands = new Dictionary<Vector3I, Block>(Vector3I.Comparer);
            var shell = r.Shell.Concat(foot).Distinct(Vector3I.Comparer).ToList();
            var its = shell.Concat(r.Cells).Set();
            Block Skin(int a, int b) => new[] { 1, 0, -1, -2 }.Select(i => At(box.Cell(i, a, b))).FirstOrDefault(x => x != null);
            for (int axis = 0; axis < 2; axis++)
                for (int level = box.Low[axis]; level <= box.High[axis]; level++)
                {
                    int across = 1 - axis;
                    Block Side(int from, int step)
                    {
                        var seen = Enumerable.Range(1, Beyond).Select(n => from + step * n).Select(n => axis == 0 ? Skin(level, n) : Skin(n, level)).Where(b => b != null && ArmourShapes.IsHull(b)).ToList();
                        return seen.GroupBy(HullStyle.PaintOf).Where(g => g.Count() == Beyond).Select(g => g.First()).FirstOrDefault();
                    }
                    if (!(Side(box.Low[across], -1) is Block one) || !(Side(box.High[across], 1) is Block other) || HullStyle.PaintOf(one) != HullStyle.PaintOf(other) || HullStyle.PaintOf(one) == HullStyle.PaintOf(like))
                        continue;
                    // (not a side that faces the way the bands lie beside each other, which one of them would paint whole)
                    foreach (var c in shell.Where(c => box.At(c, axis) == level && Cells.Around.Any(d => Vector3I.Dot(Base6Directions.GetIntVector(d), box.Across[axis]) == 0 && box.Out(c.Next(d)) > 0 && !its.Contains(c.Next(d)))))
                        bands[c] = one;
                }
            return bands;
        }

        /// <summary>
        /// The pieces that ease the room's sides into the hull at its foot: as thick as a cell at the hull, and nothing a slope's length out. A side has them
        /// where every cell they'd take is free and has the hull's armour behind it.
        /// </summary>
        List<(Vector3I cell, (BlockDef def, MyBlockOrientation pose) piece)> Foot(Room r, Box box, Block like)
        {
            var pieces = new List<(Vector3I, (BlockDef, MyBlockOrientation))>();
            int length = Math.Min(m_style.Ease, r.Depth);
            if (length == 0)
                return pieces;
            bool IsFor(Vector3I c) => IsOpen(c) && KeptFor(c) == null && m_site.IsFree(c);
            // [axis, low or high]
            var eased = new bool[2, 2];
            var sides = new Dictionary<(int, int), List<Vector3I>>();
            for (int axis = 0; axis < 2; axis++)
                for (int end = 0; end < 2; end++)
                {
                    int at = end == 0 ? box.Low[axis] - 1 : box.High[axis] + 1, across = 1 - axis;
                    var row = Enumerable.Range(box.Low[across], box.High[across] - box.Low[across] + 1).ToList();
                    Vector3I Of(int i, int n) => axis == 0 ? box.Cell(i, at, n) : box.Cell(i, n, at);
                    var cells = Enumerable.Range(1, length).SelectMany(i => row.Select(n => Of(i, n))).ToList();
                    eased[axis, end] = row.Count >= FootLeast && cells.All(IsFor) && row.All(n => At(Of(0, n)) is Block b && ArmourShapes.IsHull(b));
                    if (eased[axis, end])
                        sides[(axis, end)] = cells;
                }
            // a point is in the foot by how far out of the box's inner edges it lies, across and up, and how far out of the hull
            bool IsIn(Vector3I c, Vector3D p)
            {
                double Off(int axis, out bool isEased)
                {
                    double at = box.At(c, axis) + Vector3D.Dot(p, new Vector3D(box.Across[axis]));
                    int end = at > (box.Low[axis] + box.High[axis]) / 2.0 ? 1 : 0;
                    isEased = eased[axis, end];
                    return end == 1 ? at - (box.High[axis] - 0.5) : box.Low[axis] + 0.5 - at;
                }
                double left = Math.Max(0, 1 - (box.Out(c) - 0.5 + Vector3D.Dot(p, new Vector3D(box.On))) / length);
                double a = Off(0, out bool one), b = Off(1, out bool other);
                return a <= 1 + (one ? left : 0) && b <= 1 + (other ? left : 0) && (a <= 0 || b <= 0 || a + b <= 1 + (one || other ? left : 0));
            }
            var edges = r.Shell.Where(c => box.Out(c) >= 1 && box.Out(c) <= length && (box.At(c, 0) == box.Low[0] || box.At(c, 0) == box.High[0]) && (box.At(c, 1) == box.Low[1] || box.At(c, 1) == box.High[1]));
            foreach (var c in sides.OrderBy(s => s.Key).SelectMany(s => s.Value).Concat(sides.Count > 0 ? edges : Enumerable.Empty<Vector3I>()))
                if (ArmourShapes.Filling(like, p => IsIn(c, p)) is (BlockDef, MyBlockOrientation) piece)
                    pieces.Add((c, piece));
            return pieces;
        }
    }
}
