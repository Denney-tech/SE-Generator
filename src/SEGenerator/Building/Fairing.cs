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
    /// Fits the hull's armour where the faces of two pieces that touch differ, a step in its skin. Such a piece is changed for the one
    /// nearest to the hull's surface, smoothed over a cell, and to its neighbours' faces, out of the shapes the design's own skin has.
    /// No change is made that parts a block from what holds it, puts one in a flame, lets air from one place into another, or thins a face toward a block
    /// that stays or toward the inside. What mirrors is changed alike on both sides.
    /// </summary>
    sealed class Fairing
    {
        const int N = ArmourShapes.N;
        const double SeamLeast = 0.25;          // of a face: where two differ in more, there's a step
        const double Faces = 2;                 // what the neighbours' faces count, against the smoothed surface
        const int PassesMost = 6;
        const int HeldWithin = 500;             // blocks looked through for another way to what held a block
        const int Pocket = -2, Outside = -1;

        static readonly HashSet<string> Fittings = new HashSet<string> { "InteriorLight", "ReflectorLight", "LightingBlock", "CameraBlock", "Searchlight" };      // set into the skin

        readonly Site m_site;
        readonly Dictionary<Vector3I, Block> m_cells;
        readonly Envelope m_envelope;
        readonly Func<Vector3I, int> m_airOf;
        readonly Func<Vector3I, bool> m_isWalked;
        /// <summary>The skin's one-cell pieces of armour.</summary>
        readonly Dictionary<Vector3I, ArmourPiece> m_pieces;
        /// <summary>What each cell held at first: null for a block that isn't such armour, which fills it.</summary>
        readonly Dictionary<Vector3I, ulong[]> m_filled;
        readonly Dictionary<Vector3I, ulong[]> m_smooth = new Dictionary<Vector3I, ulong[]>(Vector3I.Comparer);
        readonly Dictionary<Vector3I, int?> m_airNow = new Dictionary<Vector3I, int?>(Vector3I.Comparer);
        readonly ILookup<bool, ArmourPiece> m_shapes;           // by whether they're heavy
        readonly (int axis, double plane)? m_mirror;

        /// <summary>{cell: what stands there now} for the pieces changed.</summary>
        public readonly Dictionary<Vector3I, Block> Changed = new Dictionary<Vector3I, Block>(Vector3I.Comparer);

        /// <param name="airOf">The air at a cell: a compartment's number, Outside or Pocket.</param>
        /// <param name="isWalked">Whether people inside stand in a cell: a piece there stays.</param>
        /// <param name="style">The shapes it may use; its own skin's, where null.</param>
        /// <param name="mirror">The plane the hull mirrors across.</param>
        public Fairing(Site site, Envelope envelope, Func<Vector3I, int> airOf, Func<Vector3I, bool> isWalked, IEnumerable<BlockDef> style, (int axis, double plane)? mirror)
        {
            m_site = site;
            m_cells = new Dictionary<Vector3I, Block>(site.Cells, Vector3I.Comparer);
            m_envelope = envelope;
            m_airOf = airOf;
            m_mirror = mirror;
            m_isWalked = isWalked;
            m_pieces = PiecesOf(m_cells, envelope);
            m_filled = m_cells.ToDictionary(c => c.Key, c => ArmourShapes.IsHull(c.Value) ? ArmourShapes.PieceOf(c.Value).Filled : null, Vector3I.Comparer);
            var used = m_pieces.Values.GroupBy(p => p.Def).ToDictionary(g => g.Key, g => g.Count());
            m_shapes = (style ?? used.Keys).Distinct().OrderByDescending(d => used.TryGetValue(d, out int n) ? n : 0).ThenBy(d => d.Key, StringComparer.Ordinal).SelectMany(ArmourShapes.Turns).ToLookup(p => ArmourShapes.IsHeavy(p.Def));
        }

        /// <summary>The air of a design, as a cell's place in it.</summary>
        public static Func<Vector3I, int> AirOf(Air air) => c => air.RoomOf.TryGetValue(c, out int r) ? air.Rooms[r].Compartment : air.Space.Contains(c) || !c.IsInsideInclusiveEnd(air.Grid.Min, air.Grid.Max) ? Outside : Pocket;

        static Dictionary<Vector3I, ArmourPiece> PiecesOf(Dictionary<Vector3I, Block> cells, Envelope envelope) =>
            envelope.Skin.Where(c => cells.TryGetValue(c, out var b) && IsPiece(b) && b.Hand == null).ToDictionary(c => c, c => ArmourShapes.PieceOf(cells[c]), Vector3I.Comparer);

        /// <summary>Armour of the hull's own; not a panel, which has no body.</summary>
        internal static bool IsPiece(Block b) => ArmourShapes.IsHull(b) && !b.Subtype.Contains("Panel");

        static readonly Direction[] Onward = { Direction.Right, Direction.Up, Direction.Backward };

        static double Differ(ArmourPiece a, ArmourPiece b, Direction from) => ArmourShapes.Bits(a.Faces[(int)from] ^ b.Faces[(int)Base6Directions.GetFlippedDirection(from)]) / (double)(N * N);

        /// <summary>The steps between a skin's pieces: a cell, and the way to the one it meets.</summary>
        static IEnumerable<(Vector3I at, Direction way)> Seams(Dictionary<Vector3I, ArmourPiece> pieces) =>
            pieces.SelectMany(p => Onward.Where(d => pieces.TryGetValue(p.Key.Next(d), out var o) && Differ(p.Value, o, d) > SeamLeast).Select(d => (p.Key, d)));

        /// <summary>Fairs the whole skin but for the steps the source has too, its own corners; what came of it.</summary>
        /// <param name="dropped">The cells of fittings taken out, where the hull is to go on.</param>
        public string Fair(Grid source, HashSet<Vector3I> dropped)
        {
            var pieces = PiecesOf(source.Cells, new Envelope(source));
            var known = new HashSet<(BlockDef, MyBlockOrientation, BlockDef, MyBlockOrientation, Direction)>(Seams(pieces).Select(s => Kind(pieces, s)));
            var first = Seams(m_pieces).ToList();
            var own = new HashSet<(Vector3I, Direction)>(first.Where(s => known.Contains(Kind(m_pieces, s))));
            var kept = own.SelectMany(s => new[] { s.Item1, s.Item1.Next(s.Item2) }).Set();
            HashSet<Vector3I> Todo(HashSet<Vector3I> held) => Seams(m_pieces).Where(s => !own.Contains(s)).SelectMany(s => new[] { s.at, s.at.Next(s.way) }).Where(c => !kept.Contains(c) && !held.Contains(c)).Set();
            Refit(() => Todo(new HashSet<Vector3I>(Vector3I.Comparer)), takesSteps: true);

            // a fitting set into a run of armour doesn't bend the run: the piece beside it is as the one beyond that; and the run goes on where one was taken out
            var fittings = m_cells.Where(c => Fittings.Contains(c.Value.Type) && c.Value.Extent == Vector3I.One && m_envelope.Skin.Contains(c.Key)).Select(c => c.Key).Concat(dropped).Set();
            var runs = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var at in fittings.Sorted())
                foreach (var d in Cells.Around)
                {
                    Vector3I c = at.Next(d), beyond = c.Next(d);
                    if (m_pieces.ContainsKey(c) && !dropped.Contains(c) && !dropped.Contains(beyond) && GoesOn(c, beyond, fittings, false))
                        runs.Add(c);
                }
            foreach (var c in dropped.Where(m_pieces.ContainsKey).Sorted())
                if (Onward.Any(d => m_pieces.TryGetValue(c.Next(d), out var a) && m_pieces.TryGetValue(c.Next(Base6Directions.GetFlippedDirection(d)), out var b) && a == b && GoesOn(c, c.Next(d), fittings, true)))
                    runs.Add(c);
            if (runs.Count > 0)
                Refit(() => Todo(runs), takesSteps: true);
            return Changed.Count == 0 ? "the skin is fair as it is" : "the skin faired: " + Changed.Count + " pieces fitted to the hull's surface and each other" + (runs.Count > 0 ? ", " + runs.Count + " of them as the run past a fitting" : "")
                + "; steps between pieces " + first.Count + " before, " + Seams(m_pieces).Count() + " now, " + own.Count + " of them the design's own";
        }

        /// <summary>Fairs some cells' pieces and those round them.</summary>
        public void Fair(IEnumerable<Vector3I> cells)
        {
            var todo = cells.SelectMany(c => c.Neighbours().Prepend(c)).Where(m_pieces.ContainsKey).Set();
            Refit(() => todo, takesSteps: false);
        }

        static (BlockDef, MyBlockOrientation, BlockDef, MyBlockOrientation, Direction) Kind(Dictionary<Vector3I, ArmourPiece> pieces, (Vector3I at, Direction way) seam)
        {
            ArmourPiece a = pieces[seam.at], b = pieces[seam.at.Next(seam.way)];
            return (a.Def, a.Pose, b.Def, b.Pose, seam.way);
        }

        Vector3I Twin(Vector3I c)
        {
            if (m_mirror is (int axis, double plane))
                c[axis] = (int)Math.Round(2 * plane) - c[axis];
            return c;
        }

        ArmourPiece Mirrored(ArmourPiece p) => p.Def.Across(m_mirror.Value.axis, p.Pose) is Mirrored m ? ArmourShapes.PieceOf(m.Def, m.Orientation) : null;

        /// <summary>Changes pieces, each for the best that's better, until none is.</summary>
        /// <param name="takesSteps">Only where that takes a step away.</param>
        void Refit(Func<HashSet<Vector3I>> which, bool takesSteps)
        {
            for (int i = 0; i < PassesMost; i++)
            {
                bool any = false;
                var todo = which();
                foreach (var c in todo.Sorted())
                {
                    if (!todo.Contains(c))
                        continue;
                    var twin = Twin(c);
                    bool isPair = twin != c && todo.Contains(twin) && Mirrored(m_pieces[c]) is ArmourPiece image && image.IsSame(m_pieces[twin]);
                    var before = (block: m_cells[c], piece: m_pieces[c], air: m_airNow.TryGetValue(c, out var air) ? air : AirAt(c));
                    foreach (var p in Better(c, takesSteps))
                    {
                        if (!Put(c, p))
                            continue;
                        if (isPair && !(Mirrored(p) is ArmourPiece other && Score(twin, other, out _) != null && Put(twin, other)))
                        {
                            (m_cells[c], m_pieces[c], m_airNow[c]) = before;
                            continue;
                        }
                        any = true;
                        break;
                    }
                    if (isPair)
                        todo.Remove(twin);
                }
                if (!any)
                    break;
            }
            foreach (var c in m_pieces.Keys.Where(c => m_cells[c] != m_site.Cells[c]))
                Changed[c] = m_cells[c];
        }

        /// <summary>The pieces that would do better in a cell, the best first.</summary>
        IEnumerable<ArmourPiece> Better(Vector3I c, bool takesSteps)
        {
            var now = m_pieces[c];
            if (!(Score(c, now, out int seams) is double least))
                return Enumerable.Empty<ArmourPiece>();
            var smooth = Smoothed(c);
            double Off(ArmourPiece p) => ArmourShapes.Off(p.Filled, smooth) / (double)(N * N * N);
            least += Off(now);
            return m_shapes[ArmourShapes.IsHeavy(now.Def)].Select(p => (piece: p, score: Score(c, p, out int more) + ((takesSteps ? more >= seams : more > seams) ? (double?)null : Off(p))))
                .Where(p => p.score < least - 1e-6).OrderBy(p => p.score).Select(p => p.piece).ToList();
        }

        /// <summary>How far a piece's faces are off its neighbours'; null where it would thin one toward the inside or toward a block that stays.</summary>
        double? Score(Vector3I c, ArmourPiece p, out int seams)
        {
            seams = 0;
            double off = 0;
            var now = m_pieces[c];
            foreach (var d in Cells.Around)
            {
                var n = c.Next(d);
                if (m_pieces.TryGetValue(n, out var o))
                {
                    double differ = Differ(p, o, d);
                    off += differ;
                    seams += differ > SeamLeast ? 1 : 0;
                }
                else if (!m_envelope.Open.Contains(n) && (now.Faces[(int)d] & ~p.Faces[(int)d]) != 0)
                    return null;
            }
            return Faces * off / 6;
        }

        /// <summary>Puts the piece of another cell in one, where a run is to go on past a fitting.</summary>
        bool GoesOn(Vector3I c, Vector3I like, HashSet<Vector3I> fittings, bool isNew)
        {
            if (!m_pieces.TryGetValue(like, out var p) || p.IsSame(m_pieces[c]) || ArmourShapes.IsHeavy(p.Def) != ArmourShapes.IsHeavy(m_pieces[c].Def))
                return false;
            var now = m_pieces[c];
            foreach (var d in Cells.Around)
            {
                Vector3I n = c.Next(d), o = like.Next(d);
                // (a face the run already shows a block that stays is no worse here)
                if (!m_pieces.ContainsKey(n) && !fittings.Contains(n) && !m_envelope.Open.Contains(n) && !(m_cells.ContainsKey(n) && m_cells.ContainsKey(o) && !m_pieces.ContainsKey(o)) && (now.Faces[(int)d] & ~p.Faces[(int)d]) != 0)
                    return false;
            }
            int Steps(ArmourPiece piece) => Cells.Around.Count(d => m_pieces.TryGetValue(c.Next(d), out var o) && Differ(piece, o, d) > SeamLeast);
            return (isNew || Steps(p) <= Steps(now)) && Put(c, p);
        }

        /// <summary>Puts a piece in a cell, unless that would part what it holds, burn, or let air through.</summary>
        bool Put(Vector3I c, ArmourPiece p)
        {
            if (m_isWalked(c))
                return false;
            var was = m_cells[c];
            var held = Mounts.Of(was, m_cells).ToList();
            m_cells[c] = m_site.Restyled(was, p.Def, c, p.Pose);
            var into = Cells.Around.Where(d => Air.Passes(m_cells, c, d)).Select(d => AirAt(c.Next(d))).Distinct().ToList();
            if (m_site.FlamesIn(c).Any(e => e.Burns(m_cells[c])) || into.Count > 1 || AirAt(c) is int own && own >= 0 && !into.Contains(own) || !Holds(m_cells[c], held))
            {
                m_cells[c] = was;
                return false;
            }
            m_airNow[c] = into.Count == 0 ? null : into[0];
            m_pieces[c] = p;
            return true;
        }

        int? AirAt(Vector3I c) => m_airNow.TryGetValue(c, out var air) ? air : m_airOf(c);

        /// <summary>Whether a new piece holds, or by some other way still hangs together with, all that the old one did.</summary>
        bool Holds(Block piece, List<Block> held)
        {
            var on = new HashSet<Block>(Mounts.Of(piece, m_cells));
            if (on.Count == 0)
                return held.Count == 0;
            foreach (var lost in held.Where(h => !on.Contains(h)))
            {
                var seen = new HashSet<Block> { lost };
                var todo = new Queue<Block>(seen);
                bool isHeld = false;
                while (todo.Count > 0 && !isHeld && seen.Count < HeldWithin)
                    foreach (var o in Mounts.Of(todo.Dequeue(), m_cells))
                    {
                        isHeld |= on.Contains(o);
                        if (seen.Add(o))
                            todo.Enqueue(o);
                    }
                if (!isHeld)
                    return false;
            }
            return true;
        }

        const int Reach = 4;                    // cells round one that its surface is smoothed over
        const int Wide = (2 * Reach + 1) * N;
        // [the point of the cell][a cell of the row][the points of it that are filled]: what they weigh
        static readonly double[][][] s_rows;
        static readonly double[] s_weights = Weights();

        static double[] Weights()
        {
            var weights = Enumerable.Range(-Reach * N, 2 * Reach * N + 1).Select(k => Math.Exp(-k * k / (2.0 * N * N))).ToArray();      // (a cell's side is its deviation)
            double sum = weights.Sum();
            return weights.Select(w => w / sum).ToArray();
        }

        static Fairing()
        {
            s_rows = Enumerable.Range(0, N).Select(i => Enumerable.Range(0, 2 * Reach + 1).Select(cell => Enumerable.Range(0, 1 << N).Select(bits =>
                Enumerable.Range(0, N).Where(b => (bits >> b & 1) != 0).Select(b => cell * N + b - i).Where(k => k >= 0 && k < s_weights.Length).Sum(k => s_weights[k])).ToArray()).ToArray()).ToArray();
        }

        /// <summary>The points of a cell within the hull's surface, smoothed.</summary>
        ulong[] Smoothed(Vector3I c)
        {
            if (m_smooth.TryGetValue(c, out var bits))
                return bits;
            var byRow = new double[N, Wide, Wide];
            for (int cz = 0; cz <= 2 * Reach; cz++)
                for (int cy = 0; cy <= 2 * Reach; cy++)
                    for (int cx = 0; cx <= 2 * Reach; cx++)
                    {
                        if (!m_filled.TryGetValue(c + new Vector3I(cx, cy, cz) - Reach, out var filled))
                            continue;
                        for (int z = 0; z < N; z++)
                            for (int y = 0; y < N; y++)
                            {
                                int row = filled == null ? (1 << N) - 1 : (int)(filled[z] >> N * y & (1 << N) - 1);
                                if (row != 0)
                                    for (int i = 0; i < N; i++)
                                        byRow[i, cy * N + y, cz * N + z] += s_rows[i][cx][row];
                            }
                    }
            var byLayer = new double[N, N, Wide];
            for (int x = 0; x < N; x++)
                for (int y = 0; y < N; y++)
                    for (int z = 0; z < Wide; z++)
                        for (int k = 0; k < s_weights.Length; k++)
                            byLayer[x, y, z] += s_weights[k] * byRow[x, y + k, z];
            bits = new ulong[N];
            for (int x = 0; x < N; x++)
                for (int y = 0; y < N; y++)
                    for (int z = 0; z < N; z++)
                    {
                        double share = 0;
                        for (int k = 0; k < s_weights.Length; k++)
                            share += s_weights[k] * byLayer[x, y, z + k];
                        if (share > 0.5)
                            bits[z] |= 1ul << x + N * y;
                    }
            return m_smooth[c] = bits;
        }
    }
}
