using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Analysis
{
    /// <summary>What isn't the main grid's, in the main grid's cells.</summary>
    static class Overlay
    {
        /// <summary>The main grid's cell a point of the first grid's axes falls in.</summary>
        public static Vector3I CellAt(this Grid g, Vector3D world) => Vector3I.Round((Vector3)(Vector3D.Transform(world, MatrixD.Invert(g.Pose)) / g.CellSize));

        /// <summary>The cells a grid's blocks stand in, each at its middle, with what its joints carry.</summary>
        public static HashSet<Vector3I> CellsOf(Grid main, Grid root) => root.Tree.SelectMany(g => g.Blocks).Select(b => main.CellAt(b.World)).Set();

        /// <summary>{cell: the docked craft in it}. A joint's top saved apart from its base is the design's, not a craft.</summary>
        public static Dictionary<Vector3I, HashSet<Grid>> Parked(Model model)
        {
            var tops = new HashSet<string> { "MotorRotor", "MotorAdvancedRotor", "PistonTop", "Wheel" };
            var at = new Dictionary<Vector3I, HashSet<Grid>>(Vector3I.Comparer);
            foreach (var root in model.Grids.Where(g => g != model.Main && g.Parent == null && !g.Blocks.Any(b => tops.Contains(b.Type))))
                foreach (var c in CellsOf(model.Main, root))
                {
                    if (!at.TryGetValue(c, out var here))
                        at[c] = here = new HashSet<Grid>();
                    here.Add(root);
                }
            return at;
        }

        /// <summary>Every cell a block of what the main grid's joints carry touches.</summary>
        public static HashSet<Vector3I> Carried(Grid main) => main.Tree.Skip(1).SelectMany(g => g.Blocks.SelectMany(b => b.Cells()).Select(c => main.CellAt(Vector3D.Transform(new Vector3D(c) * g.CellSize, g.Pose)))).Set();

        /// <summary>The cells in front of one of a block's faces.</summary>
        public static IEnumerable<Vector3I> Beyond(this Block b, Direction own)
        {
            var d = b.ToGrid(own);
            return b.Cells().Select(c => c.Next(d)).Where(c => !(c.IsInsideInclusiveEnd(b.Min, b.Max)));
        }
    }

    /// <summary>
    /// A space for craft in the open, so no room of the hull's:
    ///   landing pad   the deck round a connector that faces up, under open sky, as far as its layer goes on so
    ///   docking bay   what's in front of a connector facing sideways onto clear space, of a clamp (a landing gear or magnetic plate that
    ///                 faces sideways or up: one that faces down is a foot), or a sheltered space beside a connector or docked craft
    ///   open hangar   such a space, roofed and RoofedLeast cells or more; with hangar doors round it, a hangar whose doors were saved open
    /// Sheltered: the hull within ShelterReach cells on ShelterSides of the six sides. A space mostly open above with no craft in it is the
    /// deck it is.
    /// </summary>
    public sealed class CraftSpace
    {
        const int ShelterReach = 10, ShelterSides = 4;
        internal const int Sky = 10;            // cells open above a pad
        const int Ahead = 10;                   // clear cells ahead of a connector that make it a bay of its own
        const int Least = 4;                    // cells
        internal const int RoofedLeast = 32;
        const int HangarDoors = 4;
        internal const double OpenAbove = 0.5;

        enum Sort { Sheltered, Pad, Face }      // (Face: only the cells at a connector's or a clamp's face)

        public string Label { get; private set; }
        public string Kind => Zones.KindOf(Label);
        public readonly HashSet<Vector3I> Cells;
        /// <summary>Its connectors, and where craft can land on it: those that face up, neighbours once.</summary>
        public readonly List<Block> Connectors = new List<Block>();
        public int Positions { get; private set; }
        /// <summary>The share of it with no hull above within ShelterReach.</summary>
        public double Open { get; private set; }
        readonly Sort m_sort;
        bool m_craft;

        CraftSpace(Sort sort, HashSet<Vector3I> cells, Block connector = null)
        {
            m_sort = sort;
            Cells = cells;
            if (connector != null)
                Connectors.Add(connector);
        }

        /// <summary>The design's craft spaces; the exterior decks' cells they take in are theirs from then on.</summary>
        public static List<CraftSpace> Find(Grid g, Frame frame, RoomUses uses, Dictionary<Vector3I, HashSet<Grid>> craft)
        {
            var up = frame.Up;
            Vector3I low = g.Min - 1, high = g.Max + 1, above = Base6Directions.GetIntVector(up);
            // the design's own moving parts fill their cells: a retracted gear's well is no space for craft. Only the hull shelters.
            var carried = Overlay.Carried(g);
            bool Hull(Vector3I c) => g.Cells.ContainsKey(c);
            bool Taken(Vector3I c) => Hull(c) || carried.Contains(c);
            bool Within(Vector3I c) => c.IsInsideInclusiveEnd(low, high);
            bool Hits(Vector3I c, Direction d) => Enumerable.Range(1, ShelterReach).Any(k => Hull(c + Base6Directions.GetIntVector(d) * k));
            bool SkyOver(Vector3I c) => !Enumerable.Range(1, Sky).Any(k => Hull(c + above * k));
            string ZoneOf(Vector3I c) => uses.ZoneOf.TryGetValue(c, out var z) ? z : null;
            bool Deck(Vector3I c) => ZoneOf(c) == "exterior deck";
            var known = new Dictionary<Vector3I, bool>(Vector3I.Comparer);
            bool Sheltered(Vector3I c) => known.TryGetValue(c, out bool s) ? s : known[c] = Analysis.Cells.Around.Count(d => Hits(c, d)) >= ShelterSides;

            var spaces = new List<CraftSpace>();
            var owner = new Dictionary<Vector3I, CraftSpace>(Vector3I.Comparer);
            void Add(CraftSpace s)
            {
                spaces.Add(s);
                foreach (var c in s.Cells)
                    owner[c] = s;
            }
            var connectors = g.Blocks.Where(b => b.Type == "ShipConnector").ToList();
            foreach (var b in connectors.Where(b => b.ToGrid(Direction.Forward) == up))
                foreach (var start in b.Beyond(Direction.Forward))
                {
                    if (owner.TryGetValue(start, out var pad))
                    {
                        if (!pad.Connectors.Contains(b))
                            pad.Connectors.Add(b);
                        continue;
                    }
                    if (Taken(start) || !SkyOver(start) || !Within(start))
                        continue;
                    // its layer, as far as there's deck under it and sky over it; an exterior deck's catwalks are part of it
                    Add(new CraftSpace(Sort.Pad, Analysis.Cells.Reach(start, n => Within(n) && (Deck(n) || !Taken(n) && ZoneOf(n) == null) && Taken(n - above) && SkyOver(n),
                        (c, d) => Frame.Square(d, up)), b));
                    break;
                }
            foreach (var b in connectors.Where(b => Frame.Square(b.ToGrid(Direction.Forward), up)))
            {
                var ahead = Base6Directions.GetIntVector(b.ToGrid(Direction.Forward));
                var front = b.Beyond(Direction.Forward).Where(c => !Taken(c) && !owner.ContainsKey(c) && ZoneOf(c) == null).Set();
                if (front.Count > 0 && !front.Overlaps(craft.Keys) && !front.Any(c => Enumerable.Range(0, Ahead).Any(k => Taken(c + ahead * k))) && front.Count(Sheltered) * 2 <= front.Count)       // (most of it in a recess: a sheltered space, below)
                    Add(new CraftSpace(Sort.Face, front, b));
            }
            foreach (var b in g.Blocks.Where(b => (b.Type == "LandingGear" || b.Type == "MagneticPlate") && b.ToGrid(Direction.Up) != up))       // (it holds by its underside)
            {
                var at = b.Beyond(Direction.Down).Where(c => !Taken(c) && !owner.ContainsKey(c)).Set();
                if (at.Count > 0)
                    Add(new CraftSpace(Sort.Face, at));
            }
            var seeds = connectors.SelectMany(b => b.Beyond(Direction.Forward).Where(c => (!Taken(c) || Deck(c)) && !owner.ContainsKey(c)).Select(c => (c, b)))
                .Concat(craft.Keys.Where(c => !Taken(c) && ZoneOf(c) == null).Sorted().Select(c => (c, b: (Block)null))).ToList();
            foreach (var (start, b) in seeds)
            {
                if (owner.TryGetValue(start, out var there))
                {
                    if (b != null && !there.Connectors.Contains(b))
                        there.Connectors.Add(b);
                    continue;
                }
                if (!Within(start) || !Sheltered(start) && !Deck(start) || Taken(start) && !Deck(start))
                    continue;
                // two that meet are one, but for a pad
                var met = new HashSet<CraftSpace>();
                var space = new CraftSpace(Sort.Sheltered, Analysis.Cells.Reach(start, n =>
                {
                    if (!Within(n) || Taken(n) && !Deck(n))
                        return false;
                    if (owner.TryGetValue(n, out var other))
                    {
                        if (other.m_sort != Sort.Pad)
                            met.Add(other);
                        return false;
                    }
                    return Deck(n) || ZoneOf(n) == null && Sheltered(n);
                }), b) { m_craft = b == null };
                foreach (var o in met)
                {
                    space.Cells.UnionWith(o.Cells);
                    space.Connectors.AddRange(o.Connectors.Except(space.Connectors));
                    space.m_craft |= o.m_craft;
                    spaces.Remove(o);
                }
                Add(space);
            }
            foreach (var s in spaces.ToList())
            {
                s.Open = (double)s.Cells.Count(c => !Hits(c, up)) / s.Cells.Count;
                bool roofed = s.Open < OpenAbove;
                if (s.Cells.Count < Least && s.m_sort != Sort.Face || s.m_sort == Sort.Sheltered && !roofed && !s.m_craft && !s.Cells.Overlaps(craft.Keys))
                {
                    spaces.Remove(s);
                    continue;
                }
                int doors = s.Cells.SelectMany(c => c.Neighbours()).Select(c => g.Cells.TryGetValue(c, out var b) ? b : null).Where(b => b?.Type == "AirtightHangarDoor").Distinct().Count();
                s.Label = s.m_sort == Sort.Pad ? "landing pad" : s.m_sort == Sort.Face || !roofed || s.Cells.Count < RoofedLeast ? "docking bay" : doors >= HangarDoors ? "hangar" : "open hangar";
                var landings = s.Connectors.Where(b => b.ToGrid(Direction.Forward) == up).Select(b => b.Min).ToList();
                s.Positions = Groups(landings, (a, c) => (a - c).AbsMax() <= 1).Count;
            }
            foreach (var s in spaces)
                uses.Relabel(s.Cells.Where(Deck).ToList(), s.Label);
            return spaces;
        }

        /// <summary>Things in groups of those near each other, one step or many.</summary>
        internal static List<List<T>> Groups<T>(IReadOnlyList<T> all, Func<T, T, bool> near)
        {
            var groups = new List<List<T>>();
            var left = new LinkedList<T>(all);
            while (left.Count > 0)
            {
                var group = new List<T> { left.First.Value };
                left.RemoveFirst();
                for (int i = 0; i < group.Count; i++)
                    for (var n = left.First; n != null;)
                    {
                        var next = n.Next;
                        if (near(group[i], n.Value))
                        {
                            group.Add(n.Value);
                            left.Remove(n);
                        }
                        n = next;
                    }
                groups.Add(group);
            }
            return groups;
        }
    }

    /// <summary>
    /// What a connector of the design's is for. The first that fits: craft (one is docked at it), docking (in or beside a hangar, pad or bay),
    /// link (it faces another on the main grid: a conveyor link, an ejector chain), apparatus (a tool rig's, or it meets the design's own
    /// blocks), port (it faces open space, or sits on an arm), or unexplained.
    /// </summary>
    public sealed class Connector
    {
        const int Approach = 3;                 // clear cells ahead of a port

        static readonly HashSet<string> Docking = new HashSet<string> { "hangar", "open hangar", "landing pad", "docking bay" };

        public Block Block;
        /// <summary>The main grid's cells in front of it.</summary>
        public IReadOnlyList<Vector3I> Front;
        public string Purpose => AtCraft ? "craft" : AtDock ? "docking" : Links ? "link" : OnRig || AtJoint || Mates ? "apparatus" : OnJoint || Clear ? "port" : "unexplained";
        public bool AtCraft, AtDock, Links, OnRig, AtJoint, Mates, OnJoint, Clear;

        /// <param name="rigs">The sub-grids that are tool rigs.</param>
        public static List<Connector> Find(Model model, RoomUses uses, List<CraftSpace> spaces, HashSet<Grid> rigs)
        {
            var g = model.Main;
            var own = new HashSet<Grid>(g.Tree);
            var others = new Dictionary<Vector3I, Grid>(Vector3I.Comparer);
            foreach (var b in model.Blocks.Where(b => b.Grid != g))
            {
                var c = g.CellAt(b.World);
                if (!others.ContainsKey(c))
                    others[c] = b.Grid;
            }
            var docks = spaces.SelectMany(s => s.Cells).Concat(uses.ZoneOf.Where(z => Docking.Contains(z.Value)).Select(z => z.Key)).Set();
            return model.Grids.Where(own.Contains).SelectMany(s => s.Blocks).Where(b => b.Type == "ShipConnector").Select(b =>
            {
                bool main = b.Grid == g;
                var way = b.ToGrid(Direction.Forward);
                var front = main ? b.Beyond(Direction.Forward).ToList() : new List<Vector3I> { g.CellAt(b.World + Vector3D.TransformNormal(Base6Directions.GetVector(way), b.Grid.Pose) * b.Grid.CellSize) };
                var near = front.Concat(front.SelectMany(c => c.Neighbours())).Distinct().ToList();
                var by = near.Where(others.ContainsKey).Select(c => others[c]).Where(o => o != b.Grid).ToList();
                return new Connector
                {
                    Block = b, Front = front, AtCraft = by.Any(o => !own.Contains(o)), AtDock = near.Any(docks.Contains), OnJoint = !main, OnRig = rigs.Contains(b.Grid),
                    Links = main && front.Any(c => g.Cells.TryGetValue(c, out var o) && o.Type == "ShipConnector"), AtJoint = by.Any(own.Contains),
                    Mates = !main && front.Any(g.Cells.ContainsKey), Clear = main && !front.Any(c => Enumerable.Range(0, Approach).Any(k => g.Cells.ContainsKey(c + Base6Directions.GetIntVector(way) * k))),
                };
            }).ToList();
        }
    }
}
