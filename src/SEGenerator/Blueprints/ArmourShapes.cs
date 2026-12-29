using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Definitions;
using VRage.Game;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Blueprints
{
    /// <summary>A piece of one-cell armour, turned: the points of its cell it fills, a layer to a number, and those at each of its faces.</summary>
    sealed class ArmourPiece
    {
        public readonly BlockDef Def;
        public readonly MyBlockOrientation Pose;
        public readonly ulong[] Filled;
        /// <summary>By direction; the points of two faces that touch are the same bits.</summary>
        public readonly ulong[] Faces;

        public ArmourPiece(BlockDef def, MyBlockOrientation pose, ulong[] filled, ulong[] faces)
        {
            Def = def;
            Pose = pose;
            Filled = filled;
            Faces = faces;
        }

        /// <summary>It can't be told from another: some shapes look the same turned.</summary>
        public bool IsSame(ArmourPiece other) => Def == other.Def && Filled.SequenceEqual(other.Filled);
    }

    /// <summary>What the hull's one-cell armour fills of its cell, by the game's physics, and which piece goes on where another ends.</summary>
    static class ArmourShapes
    {
        internal const int N = 8;                        // points along a cell's side
        const double Point = 0.01;              // how big one is, in cells: what lies on a slope counts as in it

        static readonly Dictionary<BlockDef, bool[]> s_filled = new Dictionary<BlockDef, bool[]>();
        static readonly Dictionary<(BlockDef, MyBlockOrientation), ulong[]> s_turned = new Dictionary<(BlockDef, MyBlockOrientation), ulong[]>();
        static readonly Dictionary<(MyCubeSize, bool, Base6Directions.Axis), List<ArmourPiece>> s_straight = new Dictionary<(MyCubeSize, bool, Base6Directions.Axis), List<ArmourPiece>>();
        static readonly Dictionary<(BlockDef, MyBlockOrientation), ArmourPiece> s_whole = new Dictionary<(BlockDef, MyBlockOrientation), ArmourPiece>();
        static readonly Dictionary<(MyCubeSize, bool), List<BlockDef>> s_pieces = new Dictionary<(MyCubeSize, bool), List<BlockDef>>();
        static readonly List<MyBlockOrientation> s_poses = Base6Directions.EnumDirections.SelectMany(f => Base6Directions.EnumDirections.Where(u => Base6Directions.GetAxis(u) != Base6Directions.GetAxis(f)).Select(u => new MyBlockOrientation(f, u))).ToList();

        internal static void Forget()
        {
            s_filled.Clear();
            s_turned.Clear();
            s_pieces.Clear();
            s_whole.Clear();
            s_straight.Clear();
        }

        /// <summary>A block of the hull's own armour, one cell big.</summary>
        public static bool IsHull(Block b) => b.Def != null && b.Extent == Vector3I.One && IsHull(b.Def);
        static bool IsHull(BlockDef d) => d.Use.Family == "light armour" || d.Use.Family == "heavy armour";
        internal static bool IsHeavy(BlockDef d) => d.Game.Id.SubtypeName.Contains("Heavy");

        /// <summary>The piece whose section, all along, is a block's at one of its faces; null for a face with nothing on it.</summary>
        /// <param name="used">How many of a piece turned so the design has: the most used one goes first where several fit as well.</param>
        public static (BlockDef def, MyBlockOrientation pose)? Held(Block b, Direction face, Func<BlockDef, MyBlockOrientation, int> used)
        {
            var wanted = Along(Turned(b.Def, b.Orientation), face);
            if (wanted.All(w => w == 0))
                return null;
            if (Off(Turned(b.Def, b.Orientation), wanted) == 0)
                return (b.Def, b.Orientation);
            return Nearest(b, wanted, used, face);
        }

        /// <summary>The piece that best fills a part of its cell: all that fit best, the most used first; a mod's piece only where the block it's like is one.</summary>
        static (BlockDef def, MyBlockOrientation pose) Nearest(Block like, ulong[] wanted, Func<BlockDef, MyBlockOrientation, int> used, Direction? along = null)
        {
            var pieces = Pieces(like.Def).Append(like.Def).Distinct().SelectMany(d => s_poses.Select(p => (def: d, pose: p, off: Off(Turned(d, p), wanted)))).ToList();
            // (one that tapers, put one after another, is a row of teeth)
            if (along is Direction way && pieces.Where(p => Off(Along(Turned(p.def, p.pose), way), Turned(p.def, p.pose)) == 0).ToList() is var even && even.Count > 0)
                pieces = even;
            int least = pieces.Min(p => p.off);
            var best = pieces.Where(p => p.off == least).OrderByDescending(p => used(p.def, p.pose)).ThenBy(p => p.def.Key.EndsWith("BlockArmorBlock") ? 0 : 1).First();
            return (best.def, best.pose);
        }

        /// <summary>The piece for a cell of a wedge; null for one the wedge hardly enters.</summary>
        /// <param name="like">The block whose hull it goes on from, and whose section it's cut to where that's asked.</param>
        /// <param name="isIn">Whether a point is in the wedge, by how far up and along the cell it is, 0 to 1.</param>
        public static (BlockDef def, MyBlockOrientation pose)? Fitting(Block like, Direction up, Direction along, Func<double, double, bool> isIn, bool cut, Func<BlockDef, MyBlockOrientation, int> used)
        {
            var section = Along(Turned(like.Def, like.Orientation), along);
            Vector3I u = Base6Directions.GetIntVector(up), a = Base6Directions.GetIntVector(along);
            double Share(Vector3I p, Vector3I way) => (Vector3I.Dot(2 * p - (N - 1), way) / (double)N + 1) / 2;
            var wanted = new ulong[N];
            int filled = 0;
            for (int x = 0; x < N; x++)
                for (int y = 0; y < N; y++)
                    for (int z = 0; z < N; z++)
                    {
                        var p = new Vector3I(x, y, z);
                        if (!isIn(Share(p, u), Share(p, a)) || cut && (section[z] >> At(x, y, 0) & 1) == 0)
                            continue;
                        wanted[z] |= 1ul << At(x, y, 0);
                        filled++;
                    }
            return filled < N * N * N / 16 ? ((BlockDef, MyBlockOrientation)?)null : Nearest(like, wanted, used);
        }

        /// <summary>The piece that best fills what's wanted of a cell; null where that's next to nothing.</summary>
        /// <param name="isIn">Whether a point is wanted, by its place from the cell's middle, in cells.</param>
        public static (BlockDef def, MyBlockOrientation pose)? Filling(Block like, Func<Vector3D, bool> isIn)
        {
            var wanted = new ulong[N];
            int filled = 0;
            for (int x = 0; x < N; x++)
                for (int y = 0; y < N; y++)
                    for (int z = 0; z < N; z++)
                    {
                        if (!isIn((new Vector3D(x, y, z) + 0.5) / N - 0.5))
                            continue;
                        wanted[z] |= 1ul << At(x, y, 0);
                        filled++;
                    }
            return filled < N * N * N / 16 ? ((BlockDef, MyBlockOrientation)?)null : Nearest(like, wanted, (d, p) => 0);
        }

        /// <summary>Whether a block's section changes from one face to the one across: a tip or a corner, not a piece a run is made of.</summary>
        public static bool Tapers(Block b, Direction face)
        {
            var filled = Turned(b.Def, b.Orientation);
            return Off(Along(filled, face), Along(filled, Base6Directions.GetFlippedDirection(face))) > 0;
        }

        public static ArmourPiece PieceOf(Block b) => PieceOf(b.Def, b.Orientation);
        public static ArmourPiece PieceOf(BlockDef def, MyBlockOrientation pose)
        {
            if (s_whole.TryGetValue((def, pose), out var piece))
                return piece;
            var filled = Turned(def, pose);
            var faces = new ulong[Base6Directions.EnumDirections.Length];
            foreach (var d in Base6Directions.EnumDirections)
            {
                var way = Base6Directions.GetIntVector(d);
                int axis = way.X != 0 ? 0 : way.Y != 0 ? 1 : 2;
                for (int i = 0; i < N; i++)
                    for (int j = 0; j < N; j++)
                    {
                        var p = Vector3I.Zero;
                        p[axis] = way[axis] > 0 ? N - 1 : 0;
                        p[(axis + 1) % 3] = i;
                        p[(axis + 2) % 3] = j;
                        if ((filled[p.Z] >> At(p.X, p.Y, 0) & 1) != 0)
                            faces[(int)d] |= 1ul << At(i, j, 0);
                    }
            }
            return s_whole[(def, pose)] = new ArmourPiece(def, pose, filled, faces);
        }

        /// <summary>The pieces of a block's kind, each way they turn, whose section is the same all along a way: what a run that way is made of.</summary>
        public static IReadOnlyList<ArmourPiece> Straight(BlockDef like, Direction way)
        {
            var axis = Base6Directions.GetAxis(way);
            var kind = (like.Game.CubeSize, IsHeavy(like), axis);
            if (!s_straight.TryGetValue(kind, out var pieces))
                s_straight[kind] = pieces = Pieces(like).Where(d => !d.Game.Id.SubtypeName.Contains("Panel")).SelectMany(Turns).Where(p => Off(Along(p.Filled, way), p.Filled) == 0).ToList();
            return pieces;
        }

        /// <summary>A shape turned every way that looks different.</summary>
        public static IEnumerable<ArmourPiece> Turns(BlockDef def)
        {
            var seen = new List<ArmourPiece>();
            foreach (var p in s_poses.Select(p => PieceOf(def, p)).Where(p => !seen.Any(p.IsSame)))
                seen.Add(p);
            return seen;
        }

        static List<BlockDef> Pieces(BlockDef like)
        {
            var kind = (like.Game.CubeSize, IsHeavy(like));
            if (!s_pieces.TryGetValue(kind, out var pieces))
                s_pieces[kind] = pieces = Game.Blocks.Where(id => id.TypeId == typeof(MyObjectBuilder_CubeBlock)).Select(id => MyDefinitionManager.Static.GetCubeBlockDefinition(id))
                    .Where(d => d != null && d.CubeSize == kind.Item1 && d.Size == Vector3I.One && d.Public && !(d.DLCs?.Length > 0)).Select(BlockDef.Of)
                    .Where(d => d.Fault == null && IsHull(d) && IsHeavy(d) == kind.Item2).OrderBy(d => d.Key, StringComparer.Ordinal).ToList();
            return pieces;
        }

        static int At(int x, int y, int z) => x + N * (y + N * z);

        /// <summary>The points of its cell a block fills, in its own axes.</summary>
        static bool[] Filled(BlockDef def)
        {
            if (s_filled.TryGetValue(def, out var filled))
                return filled;
            filled = new bool[N * N * N];
            for (int x = 0; x < N; x++)
                for (int y = 0; y < N; y++)
                    for (int z = 0; z < N; z++)
                    {
                        var p = (new Vector3D(x, y, z) + 0.5) / N - 0.5;
                        filled[At(x, y, z)] = Bodies.Meets(def, p, p, Point);
                    }
            return s_filled[def] = filled;
        }

        /// <summary>... turned, in the grid's axes: a bit a point.</summary>
        static ulong[] Turned(BlockDef def, MyBlockOrientation pose)
        {
            if (s_turned.TryGetValue((def, pose), out var bits))
                return bits;
            var own = Filled(def);
            bits = new ulong[N];
            var back = new MatrixI(pose.TransformDirectionInverse(Direction.Forward), pose.TransformDirectionInverse(Direction.Up));       // (the grid's axes in its own)
            for (int x = 0; x < N; x++)
                for (int y = 0; y < N; y++)
                    for (int z = 0; z < N; z++)
                    {
                        var from = 2 * new Vector3I(x, y, z) - (N - 1);
                        Vector3I.TransformNormal(ref from, ref back, out var at);
                        at = (at + (N - 1)) / 2;
                        if (own[At(at.X, at.Y, at.Z)])
                            bits[z] |= 1ul << At(x, y, 0);
                    }
            return s_turned[(def, pose)] = bits;
        }

        /// <summary>The section at a face, all along the cell.</summary>
        static ulong[] Along(ulong[] filled, Direction face)
        {
            var way = Base6Directions.GetIntVector(face);
            int axis = way.X != 0 ? 0 : way.Y != 0 ? 1 : 2, layer = way[axis] > 0 ? N - 1 : 0;
            var bits = new ulong[N];
            for (int x = 0; x < N; x++)
                for (int y = 0; y < N; y++)
                    for (int z = 0; z < N; z++)
                    {
                        var p = new Vector3I(x, y, z);
                        p[axis] = layer;
                        if ((filled[p.Z] >> At(p.X, p.Y, 0) & 1) != 0)
                            bits[z] |= 1ul << At(x, y, 0);
                    }
            return bits;
        }

        internal static int Off(ulong[] a, ulong[] b)
        {
            int off = 0;
            for (int z = 0; z < N; z++)
                off += Bits(a[z] ^ b[z]);
            return off;
        }

        internal static int Bits(ulong x)
        {
            int count = 0;
            for (; x != 0; x &= x - 1)
                count++;
            return count;
        }
    }
}
