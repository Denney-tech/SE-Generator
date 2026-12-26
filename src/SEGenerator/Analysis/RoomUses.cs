using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Common.ObjectBuilders;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Analysis
{
    /// <summary>What a craft finds at a room: doors it fits through, and height over the floor.</summary>
    public sealed class CraftAccess
    {
        const double DoorLeast = 5;             // metres: a door this wide and tall lets a craft through
        const double Headroom = 4.5;            // metres over a hangar's floor
        const int ColumnsLeast = 4;             // columns of that height a hangar has, and what share of its floor
        const double ColumnShare = 0.25;

        /// <summary>A door a craft fits through: at all, and a hangar door to space or a leaky room.</summary>
        public bool Any, HangarOut;
        /// <summary>The rooms its hangar doors join.</summary>
        public readonly HashSet<int> To = new HashSet<int>();
        /// <summary>Its floor has the height a craft needs, not only a walkway's: so many columns of it.</summary>
        public readonly bool Clear;
        public readonly int Tall;

        CraftAccess(Grid g, Room room, Direction up)
        {
            // each column's longest run of empty cells
            var columns = room.Cells.Where(c => !g.Cells.ContainsKey(c)).GroupBy(c => c - Base6Directions.GetIntVector(up) * Frame.Along(c, up), Vector3I.Comparer).ToList();
            Tall = columns.Count(column =>
            {
                int run = 0, best = 0, last = int.MinValue;
                foreach (int h in column.Select(c => Frame.Along(c, up)).OrderBy(h => h))
                {
                    run = h == last + 1 ? run + 1 : 1;
                    best = Math.Max(best, run);
                    last = h;
                }
                return best * g.CellSize >= Headroom;
            });
            Clear = Tall >= Math.Max(ColumnsLeast, ColumnShare * columns.Count);
        }

        internal static bool IsCraftDoor(Block b) => b.Family == "hangar doors" || b.Family == "doors" && new[] { b.Extent.X, b.Extent.Y, b.Extent.Z }.OrderBy(x => x).ElementAt(1) * b.Grid.CellSize >= DoorLeast;

        public static List<CraftAccess> Of(Air air, Direction up)
        {
            var all = air.Rooms.Select(r => new CraftAccess(air.Grid, r, up)).ToList();
            foreach (var d in air.Doors.Where(d => IsCraftDoor(d.Key)))
                foreach (int r in d.Value.Where(r => r >= 0))
                {
                    all[r].Any = true;
                    if (d.Key.Family != "hangar doors")             // (only a hangar door makes the room beyond part of a hangar)
                        continue;
                    all[r].HangarOut |= d.Value.Any(o => o != r && (o < 0 || !air.Rooms[o].Sealed));
                    all[r].To.UnionWith(d.Value.Where(o => o >= 0 && o != r));
                }
            return all;
        }
    }

    /// <summary>The rules a room is called by, in their order: the first that holds.</summary>
    public enum RoomRule { Hangar, Exterior, Airlock, ManualAirlock, Hall, Own }

    /// <summary>What a room is.</summary>
    public sealed class RoomUse
    {
        /// <summary>The rule that called it, what it called it, and what it would be as a leaky room.</summary>
        public RoomRule Rule;
        public string Read, AsExterior;
        /// <summary>What the rules read: the shares of its cells beside open space and walked, its cells with a docked craft in them, a seat that flies the design in it,
        /// a way in for craft through a bigger hangar, a small one's door out, and its vents, all of them and those that work it.</summary>
        public double OpenShare, WalkShare;
        public int Held, Vents, WorkingVents;
        public bool Helm, InnerHangar, SmallBay;

        public int Index;
        public Room Room;
        public string Label;
        public string Kind => Zones.KindOf(Label);
        public Votes Votes;
        /// <summary>What its blocks alone would make it, and the runner-up; null with no votes.</summary>
        public string Own, Next;
        /// <summary>{use: its cells}, the biggest first, where uses share its air with nothing between them; empty for a room of one use.</summary>
        public IReadOnlyDictionary<string, int> Uses = new Dictionary<string, int>();
        /// <summary>Whom its signs say it's for, or null.</summary>
        public string Sign;
        public int Doors, Decks;
        /// <summary>Three doors or more.</summary>
        public bool Hub => Doors >= 3;
        /// <summary>It lets people in from outside: Airlock.</summary>
        public bool Transit;
        /// <summary>It's open to space, much of it beside open space: a deck, a recess, a walk round the hull.</summary>
        public bool Exterior;
        /// <summary>The docked craft that stand in it.</summary>
        public int Docked;
        public CraftAccess Access;
    }

    /// <summary>A bridge or a side station: the connected cells of a zone of its kind, and how much command there is.</summary>
    public sealed class Bridge
    {
        public readonly HashSet<Vector3I> Cells;
        /// <summary>The seats that fly the design, those that face the bow, and the other command blocks.</summary>
        public readonly int Helms, Ahead, Command;
        public int Score => 2 * Ahead + (Helms - Ahead) + Command;
        public string Label { get; internal set; }

        internal Bridge(Grid g, HashSet<Vector3I> cells, Direction forward)
        {
            Cells = cells;
            var blocks = new HashSet<Block>(cells.SelectMany(c => c.Neighbours().Concat(new[] { c })).Select(c => g.Cells.TryGetValue(c, out var b) ? b : null).Where(b => b != null));
            Helms = blocks.Count(b => b.IsHelm);
            Ahead = blocks.Count(b => b.IsHelm && b.ToGrid(Direction.Forward) == forward);
            Command = blocks.Count(b => !b.IsHelm && Zones.Of(b) == "bridge");
        }
    }

    /// <summary>
    /// What each room of the main grid is. The first that fits:
    ///   hangar          big, clear overhead and with a hangar door out, or one into such a hangar; past an airlock's size with a way in and
    ///                   a hangar door out; or a docked craft stands in it and a door lets it out. A connector alone makes none.
    ///   exterior deck   open to space, unless blocks in it make it something else; a docked craft on it stands in a docking bay
    ///   airlock         lets people in from outside (Analysis.Airlock), little in it, small, and a vent works it: one set to depressurise,
    ///                   one automation acts on, or one that acts itself. Without such a vent a manual airlock, of an airlock's usual size.
    ///   hall            three doors or more, and mostly walked or thinly furnished
    ///   its votes', or a passage
    /// A big room, or one with a use that a single block makes, is split where its blocks cluster: each claims the cells within Reach, less
    /// with distance, and what no zone claims is the way between them. A walked cell needs more of a claim: a corridor past a machine stays one.
    /// </summary>
    public sealed class RoomUses
    {
        const double Cell = 15.625;                         // m³, a large cell
        internal const double AirlockUsual = 8 * Cell, AirlockMost = 2 * AirlockUsual;
        internal const double Big = 24 * Cell;                       // a room bigger than this can hold several zones
        const double ZoneLeast = 2 * Cell;                  // a zone smaller than this joins the one beside it
        internal const double Strong = 6;                            // votes that make a zone of its own
        internal const double ExteriorShare = 0.35;                  // of a leaky room's cells beside open space
        internal const double Walkway = 0.5, Thin = 0.15;            // the share of a hall's cells walked, or its votes a cell
        const double Reach = 5;                             // metres
        const double Walked = 3;                            // votes that claim a walked cell
        const double HelmClaim = 3;                         // a helm claims as many blocks do
        const int DuctReach = 60;                           // duct cells followed from a room to a vent at the line's end
        const double MaintenanceMost = 8 * Cell;

        /// <summary>A zone one block makes, open in a bigger space or not.</summary>
        static readonly HashSet<string> Solo = new HashSet<string> { "medbay", "bathroom", "galley" };
        static readonly HashSet<string> Holds = new HashSet<string> { "hall", "passage", "engineering", "cargo hold", "quarters", "office", "locker room", "bridge", "crew module" };
        /// <summary>Uses that claim only the floor beside their blocks.</summary>
        static readonly HashSet<string> Facility = new HashSet<string> { "locker room", "bathroom", "washroom" };
        static readonly HashSet<string> Service = new HashSet<string> { "air", "conveyors", "trusses, pipes and beams", "ladders", "air ducts" };

        public readonly Grid Grid;
        public readonly List<RoomUse> Rooms = new List<RoomUse>();
        /// <summary>The use of every room's cells.</summary>
        public readonly Dictionary<Vector3I, string> ZoneOf = new Dictionary<Vector3I, string>(Vector3I.Comparer);
        /// <summary>{a docking bay's cell on an exterior deck: its craft}.</summary>
        public readonly Dictionary<Vector3I, Grid> BayOf = new Dictionary<Vector3I, Grid>(Vector3I.Comparer);
        public List<Bridge> Bridges { get; private set; }

        readonly Frame m_frame;
        readonly Air m_air;
        readonly Automation m_automation;

        /// <param name="craft">{cell: the docked craft in it} (Parked).</param>
        /// <param name="walked">The cells a character stands in.</param>
        /// <param name="told">{room: its label}, where the owner said what it is.</param>
        public RoomUses(Frame frame, Air air, Automation automation, List<Airlock> airlocks, Dictionary<Vector3I, HashSet<Grid>> craft, HashSet<Vector3I> walked, IReadOnlyDictionary<int, string> told = null)
        {
            Grid = air.Grid;
            m_frame = frame;
            m_air = air;
            m_automation = automation;
            var transit = new HashSet<int>(airlocks.Select(a => a.Room));
            var access = CraftAccess.Of(air, frame.Up);
            bool IsBig(int i) => air.Rooms[i].Cells.Count * Volume > Big;
            for (int i = 0; i < air.Rooms.Count; i++)
            {
                var room = air.Rooms[i];
                var cells = room.Cells;
                var votes = new Votes(air, cells);
                double volume = cells.Count * Volume;
                var held = cells.Where(craft.ContainsKey).SelectMany(c => craft[c]).Distinct().ToList();
                var r = new RoomUse
                {
                    Index = i, Room = room, Votes = votes, Access = access[i], Transit = transit.Contains(i), Docked = held.Count, Doors = air.Doors.Count(d => d.Value.Contains(i)),
                    Decks = cells.Select(c => Frame.Along(c, frame.Up)).Distinct().Count(),
                    Exterior = !room.Sealed && cells.Count(c => c.Neighbours().Any(air.Envelope.Open.Contains)) >= ExteriorShare * cells.Count,
                };
                Rooms.Add(r);
                var a = access[i];
                bool inner = !a.HangarOut && a.To.Any(o => IsBig(o) && access[o].HangarOut);
                bool small = r.Transit && volume > AirlockUsual && a.HangarOut && a.Clear;
                bool hangar = IsBig(i) && (a.HangarOut || inner) && a.Clear || held.Count > 0 && a.Any || small;
                var bays = new HashSet<Vector3I>(Vector3I.Comparer);
                if (r.Exterior && !hangar && held.Count > 0)
                    foreach (var c in cells)
                        if (Beside(c, craft) is Grid its)
                        {
                            bays.Add(c);
                            BayOf[c] = its;
                        }
                bool helm = votes.InIt.Any(b => b.Type == "Cockpit" && Zones.Of(b) == "bridge");
                double inside = votes.Inside.Count > 0 ? votes.Inside[votes.Inside.Best] : 0;
                (r.Own, r.Next) = Shaft(room, votes) is string shaft ? (shaft, null) : votes.Use(volume);
                (r.Helm, r.InnerHangar, r.SmallBay, r.Held) = (helm, inner, small, cells.Count(craft.ContainsKey));
                (r.OpenShare, r.WalkShare) = ((double)cells.Count(c => c.Neighbours().Any(air.Envelope.Open.Contains)) / cells.Count, (double)cells.Count(walked.Contains) / cells.Count);
                (r.Vents, r.WorkingVents) = (VentsOf(cells).Count, WorkingVents(cells).Count());
                r.AsExterior = inside >= 4 ? votes.Inside.Best : held.Count > 0 && cells.All(c => Beside(c, craft) != null) ? "docking bay" : "exterior deck";
                r.Rule = hangar ? RoomRule.Hangar : r.Exterior ? RoomRule.Exterior
                    : r.Transit && votes.Most < Strong && !helm && volume <= AirlockMost && r.WorkingVents > 0 ? RoomRule.Airlock
                    : r.Transit && votes.Most < Strong && !helm && volume <= AirlockUsual ? RoomRule.ManualAirlock
                    : r.Hub && (r.WalkShare >= Walkway || inside / cells.Count < Thin) ? RoomRule.Hall : RoomRule.Own;
                r.Label = r.Read = hangar ? "hangar" : r.Exterior ? r.AsExterior : r.Rule == RoomRule.Airlock ? "airlock" : r.Rule == RoomRule.ManualAirlock ? "manual airlock"
                    : r.Rule == RoomRule.Hall ? "hall" : r.Own ?? "passage";
                if (told != null && told.TryGetValue(i, out var label))
                {
                    r.Label = label;
                    hangar = label == "hangar";
                }
                if (Facility.Contains(r.Kind))
                    r.Sign = votes.InIt.Concat(votes.OnWalls).Select(Zones.Sign).FirstOrDefault(s => s != null);
                bool solo = votes.All.Any(v => v.Inside && Solo.Contains(v.Zone) && v.Zone != r.Label);
                if ((IsBig(i) || solo && Holds.Contains(r.Label)) && r.Kind != "airlock" && votes.All.Count > 0)
                    Split(cells, votes, walked, hangar ? "hangar" : r.Exterior ? r.Label : r.Doors >= 2 || r.Label == "hall" || Facility.Contains(r.Label) ? "hall" : r.Label);
                else
                    foreach (var c in cells)
                        ZoneOf[c] = r.Label;
                foreach (var c in bays)
                    ZoneOf[c] = "docking bay";
                Count(r);
            }
            Bridges = Cells.Parts(ZoneOf.Where(z => z.Value == "bridge").Select(z => z.Key).Set()).Select(p => new Bridge(Grid, p, frame.Forward) { Label = "bridge" }).ToList();
            var main = Bridges.OrderByDescending(b => b.Score).ThenByDescending(b => b.Cells.Count).FirstOrDefault();
            foreach (var b in Bridges.Where(b => b != main))
                Relabel(b.Cells, b.Label = "auxiliary controls");
        }

        /// <summary>The bridges after the owner's corrections: what's called one now, main or side.</summary>
        internal void FindBridges(Direction forward) => Bridges = new[] { "bridge", "auxiliary controls" }.SelectMany(z => Cells.Parts(ZoneOf.Where(c => c.Value == z).Select(c => c.Key).Set())
            .Select(p => new Bridge(Grid, p, forward) { Label = z })).ToList();

        /// <summary>A cell's, in m³.</summary>
        internal double Volume => Math.Pow(Grid.CellSize, 3);
        Block At(Vector3I c) => Grid.Cells.TryGetValue(c, out var b) ? b : null;

        /// <summary>Cells of rooms given another use.</summary>
        internal void Relabel(IEnumerable<Vector3I> cells, string label)
        {
            var touched = new HashSet<int>();
            foreach (var c in cells)
            {
                ZoneOf[c] = label;
                touched.Add(m_air.RoomOf[c]);
            }
            foreach (int i in touched)
            {
                Count(Rooms[i]);
                if (Rooms[i].Uses.Count == 0)
                    Rooms[i].Label = ZoneOf[Rooms[i].Room.Cells.First()];
            }
        }

        void Count(RoomUse r)
        {
            var uses = r.Room.Cells.GroupBy(c => ZoneOf[c]).OrderByDescending(z => z.Count()).ThenBy(z => z.Key, StringComparer.Ordinal).ToList();
            r.Uses = uses.Count > 1 ? uses.ToDictionary(z => z.Key, z => z.Count()) : new Dictionary<string, int>();
        }

        /// <summary>The docked craft in a cell or one round it, the first of them; or null.</summary>
        static Grid Beside(Vector3I c, Dictionary<Vector3I, HashSet<Grid>> craft)
        {
            Grid first = null;
            Vector3I low = c - 1, high = c + 1;
            for (var it = new Vector3I_RangeIterator(ref low, ref high); it.IsValid(); it.MoveNext())
                if (craft.TryGetValue(it.Current, out var here))
                    foreach (var g in here.Where(g => first == null || g.Index < first.Index))
                        first = g;
            return first;
        }

        /// <summary>A room that is only a way through: a lift's or a ladder's shaft, a duct run, or a small space with only service parts in it; or null.</summary>
        string Shaft(Room room, Votes votes)
        {
            var families = new HashSet<string>(room.Cells.Select(c => At(c)?.Family));
            return families.Count == 1 && families.Contains("air ducts") ? "maintenance access" : families.Count == 1 && families.Contains("ladders") ? "ladder shaft"
                : room.Cells.Count * Volume <= MaintenanceMost && votes.Inside.Count == 0 && families.Overlaps(Service) ? "maintenance" : room.LiftShaft ? "lift shaft" : null;
        }

        /// <summary>The vents that serve a room: those whose air is the room's, or at the end of a duct line that opens on it.</summary>
        public HashSet<Block> VentsOf(HashSet<Vector3I> room)
        {
            var vents = new HashSet<Block>();
            var beyond = room.SelectMany(c => c.Neighbours()).Where(c => !room.Contains(c)).Set();
            foreach (var b in room.Concat(beyond).Select(At).Where(b => b?.VentsAt != null))
                if (Serves(Grid.Cells, b, room))
                    vents.Add(b);
            var ducts = beyond.Where(c => At(c)?.Family == "air ducts").Set();
            var todo = new Queue<Vector3I>(ducts.Sorted());
            while (todo.Count > 0 && ducts.Count < DuctReach)
                foreach (var n in todo.Dequeue().Neighbours().Where(n => !room.Contains(n)))
                    if (At(n)?.Type == "AirVent")
                        vents.Add(At(n));
                    else if (At(n)?.Family == "air ducts" && ducts.Add(n))
                        todo.Enqueue(n);
            return vents;
        }

        /// <summary>Whether a vent's air is a room's, as the cells' blocks stand.</summary>
        internal static bool Serves(Dictionary<Vector3I, Block> cells, Block vent, HashSet<Vector3I> room) => vent.VentsAt is Vector3I at
            && (room.Contains(at) || Cells.Around.Any(d => room.Contains(at.Next(d)) && Air.Passes(cells, at, d)));

        /// <summary>... those that work it as an airlock's do.</summary>
        public IEnumerable<Block> WorkingVents(HashSet<Vector3I> room) => VentsOf(room).Where(v => ((MyObjectBuilder_AirVent)v.Data).IsDepressurizing
            || m_automation.ActedOn.ContainsKey(v) || Automation.Items(v.Data).Any());

        /// <summary>Gives a room's cells the zones its blocks cluster in, and the rest of them `rest`.</summary>
        void Split(HashSet<Vector3I> room, Votes votes, HashSet<Vector3I> walked, string rest)
        {
            var sorted = room.Sorted().ToList();
            var voters = votes.All.Where(v => v.Inside).ToList();
            var zones = voters.Select(v => v.Zone).Distinct().OrderBy(Zones.Rank).ToList();
            double reach = Reach / Grid.CellSize;
            var claims = sorted.ToDictionary(c => c, c => new double[zones.Count], Vector3I.Comparer);
            int far = (int)Math.Ceiling(reach);
            foreach (var v in voters)
            {
                int z = zones.IndexOf(v.Zone);
                Vector3I low = v.Block.Min - far, high = v.Block.Max + far;
                for (var it = new Vector3I_RangeIterator(ref low, ref high); it.IsValid(); it.MoveNext())
                {
                    double away = Vector3.Distance(new Vector3(it.Current), v.Block.Centre);
                    if (away <= reach && claims.TryGetValue(it.Current, out var claim))
                        claim[z] += v.Weight * (v.Block.IsHelm ? HelmClaim : 1) * (1 - away / (reach + 1));
                }
            }
            var zoneOf = new Dictionary<Vector3I, string>(Vector3I.Comparer);
            foreach (var c in sorted)
            {
                double most = zones.Count > 0 ? claims[c].Max() : 0;
                zoneOf[c] = most >= (walked.Contains(c) ? Walked : 1) ? zones[Array.IndexOf(claims[c], most)] : rest;
            }
            // a block that makes a zone by itself keeps the air beside it
            var alone = voters.Where(v => Solo.Contains(v.Zone)).ToList();
            var its = alone.SelectMany(v => v.Block.Cells()).Set();
            var kept = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var v in alone)
                foreach (var n in v.Block.Cells().SelectMany(c => c.Neighbours()).Where(n => room.Contains(n) && (!its.Contains(n) || At(n) == v.Block)))
                {
                    zoneOf[n] = v.Zone;
                    kept.Add(n);
                }
            // the small zones join the one they share the most faces with
            int least = Math.Max(1, (int)Math.Round(ZoneLeast / Volume));
            for (int turn = 0, moved = 1; turn < 3 && moved > 0; turn++)
            {
                moved = 0;
                foreach (var part in Cells.Parts(room, (c, d) => zoneOf[c] == zoneOf[c.Next(d)]))
                {
                    string zone = zoneOf[part.First()];
                    if (part.Count >= least || Solo.Contains(zone) && part.Overlaps(kept))
                        continue;
                    var beside = new Tally<string>();
                    foreach (var n in part.Sorted().SelectMany(c => c.Neighbours()).Where(n => room.Contains(n) && !part.Contains(n)))
                        beside.Add(zoneOf[n]);
                    if (beside.Count == 0)
                        continue;
                    foreach (var c in part)
                        zoneOf[c] = beside.Best;
                    moved++;
                }
            }
            foreach (var z in zoneOf)
                ZoneOf[z.Key] = z.Value;
        }
    }
}
