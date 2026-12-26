using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Analysis
{
    /// <summary>Cells, in the order the analysis goes through them, so that a design always reads the same.</summary>
    static class Cells
    {
        public static readonly Direction[] Around = { Direction.Right, Direction.Left, Direction.Up, Direction.Down, Direction.Backward, Direction.Forward };

        public static Vector3I Next(this Vector3I c, Direction d) => c + Base6Directions.GetIntVector(d);
        public static IEnumerable<Vector3I> Neighbours(this Vector3I c) => Around.Select(d => c.Next(d));
        public static IEnumerable<Vector3I> Sorted(this IEnumerable<Vector3I> cells) => cells.OrderBy(c => c.X).ThenBy(c => c.Y).ThenBy(c => c.Z);
        public static HashSet<Vector3I> Set(this IEnumerable<Vector3I> cells) => new HashSet<Vector3I>(cells, Vector3I.Comparer);

        /// <summary>The parts of a set of cells that steps join, each found from its first cell.</summary>
        public static List<HashSet<Vector3I>> Parts(HashSet<Vector3I> cells, Func<Vector3I, Direction, bool> step = null)
        {
            var parts = new List<HashSet<Vector3I>>();
            var seen = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var s in cells.Sorted())
                if (!seen.Contains(s))
                    parts.Add(Reach(s, cells.Contains, step, seen));
            return parts;
        }

        /// <summary>A person's steps: to the cells beside, over and under, and to those beside a level up or down.</summary>
        public static List<Vector3I> Steps(Direction up)
        {
            var level = Around.Where(d => Frame.Square(d, up)).Select(d => Base6Directions.GetIntVector(d)).ToList();
            var over = Base6Directions.GetIntVector(up);
            return Around.Select(d => Base6Directions.GetIntVector(d)).Concat(level.Select(d => d + over)).Concat(level.Select(d => d - over)).ToList();
        }

        /// <summary>The parts of a set of cells that such steps join.</summary>
        public static List<HashSet<Vector3I>> Parts(HashSet<Vector3I> cells, List<Vector3I> steps)
        {
            var parts = new List<HashSet<Vector3I>>();
            var seen = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var s in cells.Sorted().Where(seen.Add))
            {
                var part = new List<Vector3I> { s };
                for (int i = 0; i < part.Count; i++)
                    foreach (var step in steps)
                        if (cells.Contains(part[i] + step) && seen.Add(part[i] + step))
                            part.Add(part[i] + step);
                parts.Add(part.Set());
            }
            return parts;
        }

        /// <summary>Every cell reached from one.</summary>
        public static HashSet<Vector3I> Reach(Vector3I from, Func<Vector3I, bool> within, Func<Vector3I, Direction, bool> step = null, HashSet<Vector3I> seen = null)
        {
            var part = new HashSet<Vector3I>(Vector3I.Comparer) { from };
            var todo = new Queue<Vector3I>();
            todo.Enqueue(from);
            seen?.Add(from);
            while (todo.Count > 0)
            {
                var c = todo.Dequeue();
                foreach (var d in Around)
                {
                    var n = c.Next(d);
                    if (part.Contains(n) || !within(n) || step != null && !step(c, d))
                        continue;
                    part.Add(n);
                    seen?.Add(n);
                    todo.Enqueue(n);
                }
            }
            return part;
        }
    }

    /// <summary>The hull's volume: every cell but the empty ones that open space reaches through empty cells.</summary>
    public sealed class Envelope
    {
        /// <summary>Open space, a cell beyond the grid's bounds all round; the hull's volume; its blocks' cells with a face on open space; its empty cells.</summary>
        public readonly HashSet<Vector3I> Open, Volume, Skin, Enclosed;

        public Envelope(Grid g) : this(g.Cells, g.Min, g.Max) { }

        internal Envelope(Dictionary<Vector3I, Block> cells, Vector3I min, Vector3I max)
        {
            Vector3I low = min - 1, high = max + 1;
            Open = Cells.Reach(low, c => c.IsInsideInclusiveEnd(low, high) && !cells.ContainsKey(c));
            Volume = new HashSet<Vector3I>(Vector3I.Comparer);
            for (var it = new Vector3I_RangeIterator(ref min, ref max); it.IsValid(); it.MoveNext())
                if (!Open.Contains(it.Current))
                    Volume.Add(it.Current);
            Skin = cells.Keys.Where(c => c.Neighbours().Any(Open.Contains)).Set();
            Enclosed = Volume.Where(c => !cells.ContainsKey(c)).Set();
        }
    }

    public sealed class Room
    {
        public readonly HashSet<Vector3I> Cells;
        /// <summary>The air from outside doesn't reach it.</summary>
        public readonly bool Sealed;
        /// <summary>The air volume it is part of: rooms of one compartment share their air.</summary>
        public readonly int Compartment;
        /// <summary>It's a vertical lift's shaft.</summary>
        public bool LiftShaft { get; internal set; }

        public Room(HashSet<Vector3I> cells, bool isSealed, int compartment)
        {
            Cells = cells;
            Sealed = isSealed;
            Compartment = compartment;
        }
    }

    /// <summary>
    /// The main grid's air and rooms, with every door closed. Air passes between two cells as the game has it (MyGridGasSystem): not
    /// where either block's face seals, and within one block unless it's airtight as a whole. An air volume a character can be in is a
    /// compartment, sealed or leaky; a compartment's parts they can't walk between are rooms of their own (the air gets round a door
    /// through a block nobody can pass).
    /// </summary>
    public sealed class Air
    {
        internal const int RoomLeast = 8;                // cells: a part of a compartment this big, or with a door, is a room

        // blocks a character stands among
        static readonly HashSet<string> Occupiable = new HashSet<string> { "catwalks", "corridors and passages", "passages", "stairs and ramps", "ladders",
            "floors and structural", "railings and trim", "interior lights and inset decor", "neon", "screens", "furniture", "couches", "desks",
            "command furniture", "cockpits and seats", "beds and cryo", "medical", "survival kits", "button panels", "control and access panels", "kitchen",
            "food processors", "food dispensers", "bathrooms", "entertainment", "inset storage", "lab screens and billboards", "laboratory decor", "planters", "air" };

        public readonly Grid Grid;
        public readonly Envelope Envelope;
        /// <summary>The cells the air from outside reaches.</summary>
        public readonly HashSet<Vector3I> Space;
        public readonly List<Room> Rooms = new List<Room>();
        /// <summary>Air nobody can be in: a duct run's inside, a door's own cells.</summary>
        public readonly List<HashSet<Vector3I>> Pockets = new List<HashSet<Vector3I>>();
        public readonly Dictionary<Vector3I, int> RoomOf = new Dictionary<Vector3I, int>(Vector3I.Comparer);
        /// <summary>{door: the rooms it opens onto, -1 for space}.</summary>
        public readonly Dictionary<Block, SortedSet<int>> Doors = new Dictionary<Block, SortedSet<int>>();

        readonly HashSet<Vector3I> m_doorways;
        readonly Dictionary<Vector3I, Vector3I> m_shafts;

        public Air(Grid g, Dictionary<Vector3I, Vector3I> shafts)
        {
            Grid = g;
            m_shafts = shafts;
            Envelope = new Envelope(g);
            Vector3I low = g.Min - 1, high = g.Max + 1;
            Space = Cells.Reach(low, c => c.IsInsideInclusiveEnd(low, high) && !IsSolid(c), Passes);
            var doorways = g.Blocks.Where(b => b.IsDoor).ToDictionary(b => b, OpensOnto);
            m_doorways = doorways.Values.SelectMany(c => c).Set();

            // sealed: every cell the outside air doesn't reach. Leaky: only where a character can be, so a leaking hull's machinery doesn't become one big room
            var held = Cells.Parts(Envelope.Volume.Where(c => !Space.Contains(c) && !IsSolid(c)).Set(), Passes);
            var leaky = Cells.Parts(Envelope.Volume.Where(c => Space.Contains(c) && CanBeIn(c)).Set(), Passes);
            var compartments = new List<Room>();
            foreach (var (cells, tight) in held.Select(c => (c, true)).Concat(leaky.Select(c => (c, false))))
                if (!cells.All(c => At(c)?.IsDoor == true) && cells.Any(c => At(c) == null || m_doorways.Contains(c)))
                    compartments.Add(new Room(cells, tight, compartments.Count));
                else
                    Pockets.Add(cells);
            // each compartment's biggest room keeps its place, and its others follow all of them
            var parts = compartments.Select(c => RoomsIn(c.Cells)).ToList();
            Rooms.AddRange(compartments.Select((c, i) => new Room(parts[i][0], c.Sealed, i)));
            Rooms.AddRange(compartments.SelectMany((c, i) => parts[i].Skip(1).Select(p => new Room(p, c.Sealed, i))));
            for (int i = 0; i < Rooms.Count; i++)
            {
                Rooms[i].LiftShaft = Rooms[i].Cells.All(shafts.ContainsKey);
                foreach (var c in Rooms[i].Cells)
                    RoomOf[c] = i;
            }
            foreach (var d in doorways)
                Doors[d.Key] = new SortedSet<int>(d.Value.Where(c => RoomOf.ContainsKey(c) || Space.Contains(c) || Envelope.Open.Contains(c)).Select(c => RoomOf.TryGetValue(c, out int i) ? i : -1));
        }

        /// <summary>The rooms of two cells made one: the lower's number stays, and the rooms after the other's move down one.</summary>
        internal void Join(Vector3I a, Vector3I b)
        {
            if (!RoomOf.TryGetValue(a, out int i) || !RoomOf.TryGetValue(b, out int j) || i == j)
                return;
            (i, j) = (Math.Min(i, j), Math.Max(i, j));
            Room one = Rooms[i], other = Rooms[j];
            Rooms[i] = new Room(one.Cells.Concat(other.Cells).Set(), one.Sealed && other.Sealed, one.Compartment) { LiftShaft = one.LiftShaft };
            Rooms.RemoveAt(j);
            for (int k = 0; k < Rooms.Count; k++)
                foreach (var c in Rooms[k].Cells)
                    RoomOf[c] = k;
            foreach (var d in Doors.Keys.ToList())
                Doors[d] = new SortedSet<int>(Doors[d].Select(r => r == j ? i : r > j ? r - 1 : r));
        }

        Block At(Vector3I c) => Grid.Cells.TryGetValue(c, out var b) ? b : null;

        /// <summary>No air enters its block. (A door's faces are asked one by one; a door nobody defines is solid.)</summary>
        bool IsSolid(Vector3I c) => IsSolid(Grid.Cells, c);
        internal static bool IsSolid(Dictionary<Vector3I, Block> cells, Vector3I c) => cells.TryGetValue(c, out var b) && (b.Def == null ? b.IsDoor : b.Airtight == true);

        bool CanBeIn(Vector3I c) => At(c) is var b && (b == null || Occupiable.Contains(b.Family));

        /// <summary>Whether air passes from a cell to the next.</summary>
        public bool Passes(Vector3I from, Direction d) => Passes(Grid.Cells, from, d);

        internal static bool Passes(Dictionary<Vector3I, Block> cells, Vector3I from, Direction d)
        {
            var to = from.Next(d);
            cells.TryGetValue(from, out var a);
            cells.TryGetValue(to, out var b);
            if (a != null && a == b)
                return a.Airtight != true;
            return a?.Seals(from, d) != true && b?.Seals(to, Base6Directions.GetFlippedDirection(d)) != true;
        }

        /// <summary>The cells a door opens onto: past the faces it doesn't always seal.</summary>
        HashSet<Vector3I> OpensOnto(Block door) => door.Cells().SelectMany(c => Base6Directions.EnumDirections.Where(d => !door.AlwaysSeals(c, d)).Select(d => c.Next(d)))
            .Where(c => At(c) != door).Set();

        /// <summary>
        /// A compartment's rooms: the parts of it a character can be in and can't walk between, each with a door or RoomLeast cells;
        /// the rest (machinery, nooks) goes with the nearest through the air. The biggest first. What bounds a room besides:
        ///   air ducts   a crawl space: a room of their own, as is what lies only behind them
        ///   ladders     they part one floor from the next, along their climb and at their back only: a room on one floor stays whole
        ///               past one. What's left of a ladder between floors is a shaft, a room of its own, unless both ends are one room
        ///   lifts       a vertical lift's shaft, as a ladder
        /// </summary>
        List<HashSet<Vector3I>> RoomsIn(HashSet<Vector3I> all)
        {
            var whole = new List<HashSet<Vector3I>> { all };
            var ducts = all.Where(c => At(c)?.Family == "air ducts").Set();
            var ladders = all.Where(c => At(c)?.Family == "ladders").Set();
            var lifts = all.Where(m_shafts.ContainsKey).Set();
            var climbers = ladders.Concat(lifts).Set();
            bool Climbs(Vector3I from, Direction d)
            {
                bool Parts(Vector3I c, Direction leaving)
                {
                    if (m_shafts.TryGetValue(c, out var way) && lifts.Contains(c) && Math.Abs(Vector3I.Dot(way, Base6Directions.GetIntVector(d))) == 1)
                        return true;
                    return ladders.Contains(c) && At(c) is Block ladder
                        && (!Frame.Square(ladder.ToGrid(Direction.Up), leaving) || ladder.ToGrid(Direction.Backward) == leaving);
                }
                return Parts(from, d) || Parts(from.Next(d), Base6Directions.GetFlippedDirection(d));
            }
            var beside = climbers.SelectMany(c => c.Neighbours()).Set();
            var rooms = Cells.Parts(all.Where(c => CanBeIn(c) && !ducts.Contains(c)).Set(), (c, d) => !Climbs(c, d) && Passes(c, d))
                .Where(p => (p.Count >= RoomLeast || p.Overlaps(m_doorways) || p.Overlaps(beside)) && !p.IsSubsetOf(climbers)).ToList();
            if (rooms.Count == 0)
                return whole;

            // the rest goes with the nearest room, from every room at once
            var owner = new Dictionary<Vector3I, int>(Vector3I.Comparer);
            for (int i = 0; i < rooms.Count; i++)
                foreach (var c in rooms[i])
                    owner[c] = i;
            var todo = new Queue<Vector3I>(owner.Keys.Sorted());
            while (todo.Count > 0)
            {
                var c = todo.Dequeue();
                foreach (var d in Cells.Around)
                {
                    var n = c.Next(d);
                    if (!all.Contains(n) || owner.ContainsKey(n) || ducts.Contains(n) || climbers.Contains(n) || !Passes(c, d))
                        continue;
                    owner[n] = owner[c];
                    rooms[owner[c]].Add(n);
                    todo.Enqueue(n);
                }
            }
            var others = new List<HashSet<Vector3I>>();
            foreach (var part in new[] { ladders, lifts }.SelectMany(s => Cells.Parts(s.Where(c => !owner.ContainsKey(c)).Set())))
            {
                var by = part.SelectMany(c => c.Neighbours()).Where(owner.ContainsKey).Select(c => owner[c]).Distinct().ToList();
                if (by.Count == 1)
                    rooms[by[0]].UnionWith(part);
                else
                    others.Add(part);
            }
            var taken = rooms.Concat(others).SelectMany(p => p).Set();
            others.AddRange(Cells.Parts(ducts.Where(c => !taken.Contains(c)).Set()));
            others.AddRange(Cells.Parts(all.Where(c => !taken.Contains(c) && !ducts.Contains(c)).Set()));
            foreach (var room in rooms.Concat(others).ToList())
                if (OwnBathroom(room) is HashSet<Vector3I> bath)
                {
                    room.ExceptWith(bath);
                    others.Add(bath);
                }
            return rooms.Count + others.Count == 1 ? whole : rooms.OrderByDescending(r => r.Count).Concat(others.OrderByDescending(r => r.Count)).ToList();
        }

        /// <summary>A closed bathroom block's cells, a room of its own unless its room explains it (a berth, or a bigger bathroom); or null.</summary>
        HashSet<Vector3I> OwnBathroom(HashSet<Vector3I> room)
        {
            var blocks = new HashSet<Block>(room.Select(At).Where(b => b != null));
            var baths = blocks.Where(b => b.Subtype.EndsWith("Bathroom")).ToList();
            if (baths.Count != 1 || blocks.Any(b => b != baths[0] && (b.Family == "beds and cryo" || b.Subtype.Contains("Toilet") || b.Subtype.Contains("Shower"))))
                return null;
            var cells = baths[0].Cells().Where(room.Contains).Set();
            return cells.Count < room.Count ? cells : null;
        }
    }
}
