using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// The levels people stand on, numbered from the bottom. Stacked decks need a floor between them, so a level closer than two cells
    /// (or StepMost metres) over a deck's floor is a split level of that deck. A level with few walked cells is a stair or a step, part
    /// of the deck below it.
    /// </summary>
    public sealed class Decks
    {
        const double StepMost = 2;              // metres
        const double Share = 0.03;              // of the walked cells; and CellsLeast of them
        const int CellsLeast = 4;

        /// <summary>Where a room is.</summary>
        public sealed class Place
        {
            /// <summary>Its deck, by its lowest walked level (else its lowest cell), and all it has walked cells on.</summary>
            public int Deck;
            public IReadOnlyList<int> Spans;
            public int Floor, Height;
            /// <summary>The rooms its doors open into (-1 for space), and by what: "door", "airtight door" or "craft door".</summary>
            public IReadOnlyList<(int room, string by)> Neighbours;
        }

        /// <summary>{deck: its level}, in cells along up; none for a design with no room and no walk.</summary>
        public readonly SortedDictionary<int, int> Levels = new SortedDictionary<int, int>();
        public readonly List<Place> Rooms = new List<Place>();
        readonly Dictionary<int, int> m_deckOf = new Dictionary<int, int>();
        readonly HashSet<Vector3I> m_walked;
        readonly Frame m_frame;

        public Decks(Frame frame, Air air, HashSet<Vector3I> walked)
        {
            m_frame = frame;
            m_walked = walked;
            var stood = air.Rooms.Select(r => r.Cells.Where(walked.Contains).Select(Up).Distinct().OrderBy(l => l).ToList()).ToList();
            var floors = air.Rooms.Select((r, i) => stood[i].Count > 0 ? stood[i][0] : r.Cells.Min(c => Up(c))).ToList();
            var levels = walked.GroupBy(Up).Where(l => l.Count() >= Math.Max(CellsLeast, Share * walked.Count)).Select(l => l.Key).ToList();
            int step = Math.Max(2, (int)Math.Ceiling(StepMost / air.Grid.CellSize));
            foreach (int l in (levels.Count > 0 ? levels : floors.Distinct()).OrderBy(l => l))
            {
                if (Levels.Count == 0 || l - Levels[Levels.Count] >= step)
                    Levels[Levels.Count + 1] = l;
                m_deckOf[l] = Levels.Count;
            }
            if (Levels.Count == 0)
                return;
            for (int i = 0; i < air.Rooms.Count; i++)
                Rooms.Add(new Place
                {
                    Deck = Of(floors[i]), Spans = stood[i].Select(Of).Concat(new[] { Of(floors[i]) }).Distinct().OrderBy(d => d).ToList(), Floor = floors[i],
                    Height = air.Rooms[i].Cells.Max(c => Up(c)) - floors[i] + 1,
                    Neighbours = air.Doors.Where(d => d.Value.Contains(i)).SelectMany(d => d.Value.Where(o => o != i).Select(o => (o, CraftAccess.IsCraftDoor(d.Key) ? "craft door"
                        : d.Key.Type.StartsWith("Airtight") ? "airtight door" : "door"))).Distinct().ToList(),
                });
        }

        int Up(Vector3I c) => Frame.Along(c, m_frame.Up);

        /// <summary>A level's deck: a stair's is the deck below it.</summary>
        public int Of(int level) => m_deckOf.TryGetValue(level, out int d) ? d : Levels.Where(l => l.Value <= level).Select(l => l.Key).DefaultIfEmpty(1).Last();

        /// <summary>Where most of an area's walked cells are, else its lowest cell; null for a design without decks.</summary>
        public int? Of(HashSet<Vector3I> cells)
        {
            if (Levels.Count == 0 || cells.Count == 0)
                return null;
            var stood = cells.Where(m_walked.Contains).GroupBy(c => Of(Up(c))).OrderByDescending(d => d.Count()).ThenBy(d => d.Key).FirstOrDefault();
            return stood?.Key ?? Of(cells.Min(c => Up(c)));
        }
    }
}
