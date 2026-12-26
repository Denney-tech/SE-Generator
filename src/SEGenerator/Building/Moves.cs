using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>Where published designs have each family of blocks (research/corpus/analysis.json, placement).</summary>
    static class Habits
    {
        sealed class Habit
        {
            public readonly Dictionary<string, double> Zones = new Dictionary<string, double>(), Against = new Dictionary<string, double>();
            public double Clustered;
        }

        static readonly Lazy<Dictionary<string, Habit>> s_of = new Lazy<Dictionary<string, Habit>>(Read);

        static Dictionary<string, Habit> Read()
        {
            var all = new Dictionary<string, Habit>();
            string file = Path.Combine(Paths.Root, "research", "corpus", "analysis.json");
            if (!File.Exists(file))
                return all;
            using (var json = JsonDocument.Parse(File.ReadAllBytes(file)))
                foreach (var family in json.RootElement.GetProperty("placement").EnumerateObject())
                {
                    var habit = all[family.Name] = new Habit { Clustered = family.Value.GetProperty("clustered").GetDouble() };
                    foreach (var z in family.Value.GetProperty("zones").EnumerateObject())
                        habit.Zones[z.Name] = z.Value.GetDouble();
                    foreach (var a in family.Value.GetProperty("against").EnumerateObject())
                        habit.Against[a.Name] = a.Value.GetDouble();
                }
            return all;
        }

        /// <summary>How unlike the designs' own a place is for a family: by the families at its sides, and the zones it's on (none: the hull; null: they don't matter). Less is better.</summary>
        public static double Unlike(string family, IReadOnlyCollection<string> beside, IEnumerable<string> zones)
        {
            const double Few = 50, Rare = 0.01;                 // (what was never seen is unlikely, not impossible)
            if (!s_of.Value.TryGetValue(family, out var habit))
                habit = new Habit();
            double all = habit.Against.Values.Sum(), unlike = 0;
            if (beside.Count > 0)
                unlike += beside.Average(f => -Math.Log(((habit.Against.TryGetValue(f, out double n) ? n : 0) + 1) / (all + Few)));
            if (habit.Clustered > 0.5 && beside.Contains(family))
                unlike--;
            if (zones != null)
                unlike += zones.DefaultIfEmpty("hull").Min(z => -Math.Log((habit.Zones.TryGetValue(z, out double share) ? share : 0) + Rare));
            return unlike;
        }
    }

    /// <summary>
    /// The design's own machines in other places, where the placement stage lets them move: a share of them, more the lower its fidelity,
    /// or all where they may be placed anew. Rooms and walks stay as they were: a machine in the hull's dead space goes elsewhere in it,
    /// and one in a room, in its wall or on the hull's surface changes places with another of its size, as it can't leave a hole. Each stays
    /// the block it was, with its settings and groups, on its own conveyors. Which go, and where, follows the request's seed.
    /// </summary>
    public sealed partial class Targets
    {
        const double ShiftsFrom = 0.75, ShiftsAll = 0.5;        // the fidelity machines move below, and the one all do at
        const double Jitter = 1.5;                              // the seed's say in a place's score
        const int Sampled = 600, PlacesTried = 24;
        const int PartsJoined = 8;                              // times a network is joined again before its pieces are laid anew

        // nobody turns to them, so any place is as good
        static readonly HashSet<string> s_machines = new HashSet<string> { "Refinery", "Assembler", "CargoContainer", "OxygenTank", "BatteryBlock", "Reactor", "HydrogenEngine", "Gyro", "JumpDrive", "OxygenGenerator", "UpgradeModule" };
        // ... but for containers that are furniture
        static readonly string[] s_furniture = { "Terminal", "Cabinet", "Desk", "WeaponRack", "Locker", "Bookshelf" };

        /// <summary>A machine, and a place for it.</summary>
        readonly struct Berth
        {
            public readonly Block Block;
            public readonly Vector3I Min, Max;
            public readonly MyBlockOrientation Pose;

            public Berth(Block block, Vector3I min, MyBlockOrientation pose)
            {
                Block = block;
                Min = min;
                Max = min + Growth.Reach(block.Def, pose);
                Pose = pose;
            }
        }

        static IEnumerable<Vector3I> Within(Vector3I low, Vector3I high)
        {
            for (var it = new Vector3I_RangeIterator(ref low, ref high); it.IsValid(); it.MoveNext())
                yield return it.Current;
        }

        /// <summary>The cells against a box's sides.</summary>
        static IEnumerable<Vector3I> Beside(Vector3I min, Vector3I max) => Within(min, max).SelectMany(c => c.Neighbours()).Where(n => !n.IsInsideInclusiveEnd(min, max));

        /// <summary>Whether a box is in a room, or a part of its wall; or a part of the hull's surface.</summary>
        bool OnRoom(Vector3I min, Vector3I max) => Beside(min, max).Any(c => m_rooms.Kept.Contains(c) || m_design.Air.RoomOf.ContainsKey(c) && !m_rooms.Voids.Contains(c));
        bool OnSurface(Vector3I min, Vector3I max) => Beside(min, max).Any(IsOutside);

        /// <summary>A block that's its own mirror image.</summary>
        bool IsCentred(Vector3I min, Vector3I max) => Mirror is (int axis, double plane) && min[axis] + max[axis] == (int)Math.Round(2 * plane);

        HashSet<(Block, Rule)> m_misplaced;                     // the design's own where a rule wouldn't have them

        void Move()
        {
            var freedom = m_request.Of(Stage.Placement);
            if (freedom == Freedom.StyleOnly)
                Warnings.Add("placement: its machines can't be placed from the design's style alone yet, and stay where they are; a fidelity of 0.3 to 0.7 moves them");
            if (freedom != Freedom.Shift && freedom != Freedom.RePlace)
                return;
            bool anywhere = freedom == Freedom.RePlace;
            double fidelity = m_request.FidelityOf(Stage.Placement), share = anywhere ? 1 : Math.Min(1, (ShiftsFrom - fidelity) / (ShiftsFrom - ShiftsAll));
            var random = new Random(m_request.Seed * 7919 + 17);

            var sockets = new HashSet<(Vector3I, Direction)>(m_site.Blocks.SelectMany(b => b.UpgradePorts).Select(p => (p.Cell, p.Direction)));
            bool IsUpgraded(Block b) => b.UpgradePorts.Any(p => sockets.Contains((p.Cell.Next(p.Direction), Base6Directions.GetFlippedDirection(p.Direction))));
            var able = m_site.Blocks.Where(b => b.Def != null && s_machines.Contains(b.Type) && !IsFurniture(b) && b.Cells().All(c => m_hull.Contains(c) && m_site.Cells[c] == b)).ToList();
            var machines = able.Where(b => !IsUpgraded(b) && b.Hand == null).ToList();                // (moved apart, a module does its machine no good)
            var movable = new HashSet<Block>(machines);
            var twins = machines.ToDictionary(b => b, TwinOf);
            foreach (var b in machines.Where(b => twins[b] != null && (twins[b].Key != b.Key || !movable.Contains(twins[b]))).ToList())
                movable.Remove(b);                              // (the design would lose its symmetry)
            var seen = new HashSet<Block>();
            var pairs = machines.Where(b => movable.Contains(b) && seen.Add(b) && (twins[b] == null || seen.Add(twins[b]))).OrderBy(b => random.Next()).ToList();
            var chosen = pairs.Take((int)Math.Round(share * pairs.Count)).ToList();
            if (chosen.Count == 0)
            {
                Notes.Add("placement: no machine to move");
                return;
            }

            var dead = m_hull.Sorted().ToList();
            m_misplaced = new HashSet<(Block, Rule)>(m_site.Blocks.Where(b => b.Def != null).SelectMany(b => Exposed.Broken(b).Select(r => (b, r))));
            var why = new Tally<string>();
            var done = new HashSet<Block>();
            int moved = 0, swapped = 0, stayed = 0, pieces = 0;
            foreach (var b in chosen.Where(b => !done.Contains(b)))
            {
                var options = Elsewhere(b, twins[b], anywhere, dead, random).Select(o => (o.unlike, o.berths, swap: false))
                    .Concat(Swaps(b, twins, movable, done, anywhere, random).Select(o => (o.unlike, o.berths, swap: true))).OrderBy(o => o.unlike).Take(PlacesTried).ToList();
                var nets = options.Count == 0 ? null : new Networks(m_site.Blocks);
                bool went = false;
                foreach (var (_, berths, swap) in options)
                {
                    int mark = m_site.Mark;
                    string wrong = Go(berths, nets, out int laid);
                    if (wrong != null)
                    {
                        m_site.Back(mark);
                        why.Add(wrong);
                        continue;
                    }
                    went = true;
                    done.UnionWith(berths.Select(x => x.Block));
                    pieces += laid;
                    if (swap)
                        swapped += berths.Count;
                    else
                        moved += berths.Count;
                    break;
                }
                if (options.Count == 0)
                    why.Add(OnRoom(b.Min, b.Max) ? "in a room, with none of its size to change places with" : OnSurface(b.Min, b.Max) ? "on the hull's surface, with none of its size to change places with" : "the dead space has no other place for it");
                if (!went)
                    stayed += twins[b] == null ? 1 : 2;
            }
            m_first.Clear();
            m_first.UnionWith(m_site.Cells.Keys);
            Notes.Add(string.Format("placement: {0} of {1} machines were to move; {2} went elsewhere in the hull's dead space, {3} changed places, {4} stay{5}{6}{7}", chosen.Sum(b => twins[b] == null ? 1 : 2), able.Count, moved, swapped, stayed,
                stayed == 0 ? "" : " (tried: " + string.Join("; ", why.Ranked.Take(4).Select(w => w.Value + " x " + w.Key)) + (m_request.Of(Stage.Zoning) == Freedom.Keep ? "; --stage zoning=0.9 lets them into voids nobody gets into" : "") + ")", pieces > 0 ? "; " + pieces + " conveyor pieces laid for them" : "",
                able.Count > machines.Count ? "; " + (able.Count - machines.Count) + " with upgrade modules on them, or put there by hand, were left" : ""));
        }

        /// <summary>A container somebody works at, or one of what people use in person.</summary>
        bool IsFurniture(Block b) => b.Family == "inset storage" || s_furniture.Any(b.Subtype.Contains) || b.Type == "CargoContainer" && b.Def.Ports.Count == 0 || Passage != null && m_design.Walk.Uses.ContainsKey(b);

        /// <summary>How unlike the designs' own a machine's new place is, with the seed's say.</summary>
        double Unlike(Berth at, ICollection<Block> going, bool anywhere, Random random)
        {
            var beside = Beside(at.Min, at.Max).ToList();
            var families = beside.Where(m_site.Cells.ContainsKey).Select(c => m_site.Cells[c]).Where(o => !going.Contains(o)).Select(o => o.Family).ToList();
            var zones = m_design.Uses.Rooms.ZoneOf;
            return Habits.Unlike(at.Block.Family, families, anywhere ? beside.Where(zones.ContainsKey).Select(c => zones[c]).Distinct() : null) + random.NextDouble() * Jitter;
        }

        /// <summary>A mirrored machine's place, from its twin's; null where symmetry mode has none.</summary>
        Berth? Image(Berth of, Block twin)
        {
            if (!(Mirror is (int axis, double plane)) || !(of.Block.Def.Across(axis, of.Pose) is Mirrored m) || m.Def != twin.Def)
                return null;
            var min = of.Min;
            min[axis] = (int)Math.Round(2 * plane) - of.Max[axis];
            var image = new Berth(twin, min, m.Orientation);
            return image.Max - image.Min == of.Max - of.Min ? image : (Berth?)null;
        }

        /// <summary>Places in the hull's dead space for a machine that's in it: where it can get to from its own, or anywhere.</summary>
        IEnumerable<(double unlike, List<Berth> berths)> Elsewhere(Block b, Block twin, bool anywhere, IReadOnlyList<Vector3I> dead, Random random)
        {
            if (new[] { b, twin }.Any(x => x != null && (OnRoom(x.Min, x.Max) || OnSurface(x.Min, x.Max))))
                yield break;
            var going = twin == null ? new[] { b } : new[] { b, twin };
            bool IsOpen(Vector3I c) => IsDead(c) || m_site.Cells.TryGetValue(c, out var there) && going.Contains(there);
            var pocket = anywhere ? null : Cells.Reach(b.Min, IsOpen);
            var starts = dead.Where(c => pocket == null ? IsOpen(c) : pocket.Contains(c)).ToList();
            for (int i = 0; i < Math.Min(Sampled, starts.Count); i++)
            {
                int j = random.Next(i, starts.Count);
                (starts[i], starts[j]) = (starts[j], starts[i]);
            }
            bool centred = IsCentred(b.Min, b.Max);
            foreach (var pose in Upright(b))
                foreach (var min in starts.Take(Sampled))
                {
                    var at = new Berth(b, min, pose);
                    if (min == b.Min && at.Max == b.Max || twin != null && min == twin.Min && at.Max == twin.Max || centred != IsCentred(min, at.Max) || !IsFit(at))
                        continue;
                    var berths = new List<Berth> { at };
                    if (twin != null)
                    {
                        if (!(Image(at, twin) is Berth image) || !IsFit(image) || Vector3I.Max(at.Min, image.Min) is var low && Vector3I.Min(at.Max, image.Max) is var high && low.X <= high.X && low.Y <= high.Y && low.Z <= high.Z)
                            continue;
                        berths.Add(image);
                    }
                    yield return (Unlike(at, going, anywhere, random), berths);
                }

            bool IsFit(Berth at) => Within(at.Min, at.Max).All(IsOpen) && !OnRoom(at.Min, at.Max) && !OnSurface(at.Min, at.Max);
        }

        /// <summary>Machines of the same size a machine can change places with, each doing for the other's rooms and conveyors what that did: of the same room, or of any.</summary>
        IEnumerable<(double unlike, List<Berth> berths)> Swaps(Block b, IReadOnlyDictionary<Block, Block> twins, HashSet<Block> movable, HashSet<Block> done, bool anywhere, Random random)
        {
            var rooms = RoomsOn(b);
            var twin = twins[b];
            // (in no room and not on the hull's surface: only with one its own dead space gets to)
            bool IsWithin(Block o)
            {
                bool shown = OnSurface(b.Min, b.Max);
                return RoomsOn(o).Count == 0 && OnSurface(o.Min, o.Max) == shown && (shown || Cells.Reach(b.Min, c => IsDead(c) || m_site.Cells.TryGetValue(c, out var there) && (there == b || there == o)).Contains(o.Min));
            }
            foreach (var o in twins.Keys.Where(o => o != b && o != twin && movable.Contains(o) && !done.Contains(o) && o.Key != b.Key && o.Airtight == b.Airtight))
            {
                var its = twins[o];
                if ((twin == null) != (its == null) || Mirror != null && IsCentred(b.Min, b.Max) != IsCentred(o.Min, o.Max))
                    continue;
                if (!anywhere && !(rooms.Count > 0 ? rooms.Overlaps(RoomsOn(o)) : IsWithin(o)))
                    continue;
                if (!(Instead(b, o) is Berth here) || !(Instead(o, b) is Berth there))
                    continue;
                var berths = new List<Berth> { here, there };
                if (twin != null)
                {
                    if (!(Image(here, twin) is Berth a) || !(Image(there, its) is Berth c))
                        continue;
                    berths.AddRange(new[] { a, c });
                }
                var going = berths.Select(x => x.Block).ToList();
                yield return ((Unlike(here, going, anywhere, random) + Unlike(there, going, anywhere, random)) / 2, berths);
            }
        }

        /// <summary>The rooms a block is in or a wall of; -1 for a walk that's in none.</summary>
        HashSet<int> RoomsOn(Block b) => new HashSet<int>(Beside(b.Min, b.Max).Select(c => m_design.Air.RoomOf.TryGetValue(c, out int r) ? r : m_rooms.Kept.Contains(c) ? -1 : (int?)null).Where(r => r != null).Select(r => r.Value));

        /// <summary>A block's ports that face another's.</summary>
        IEnumerable<(Vector3I cell, Direction way)> LinksOf(Block b) => b.Ports.Where(p => m_site.Cells.TryGetValue(p.Cell.Next(p.Direction), out var o) && o != b && o.Ports.Any(q => q.Cell == p.Cell.Next(p.Direction)
            && q.Direction == Base6Directions.GetFlippedDirection(p.Direction))).Select(p => (p.Cell, p.Direction));

        /// <summary>A machine in another's cells, upright, as tight toward every room as that and with a port wherever that is joined; null where it can't stand so.</summary>
        Berth? Instead(Block b, Block other)
        {
            var links = LinksOf(other).ToList();
            foreach (var pose in Upright(b))
            {
                var at = new Berth(b, other.Min, pose);
                if (at.Max != other.Max)
                    continue;
                var now = m_site.Restyled(b, b.Def, at.Min, pose);
                var ports = new HashSet<(Vector3I, Direction)>(now.Ports.Select(p => (p.Cell, p.Direction)));
                if (links.All(ports.Contains) && IsAsTight(now, other))
                    return at;
            }
            return null;
        }

        /// <summary>Whether a block closes every side toward a room's air that the one in its place did.</summary>
        bool IsAsTight(Block now, Block was) => now.Airtight == true || was.Cells().All(c => Cells.Around.All(d => !m_design.Air.RoomOf.ContainsKey(c.Next(d)) || !was.Seals(c, d) || now.Seals(c, d)));

        /// <summary>Puts machines in their new places, all at once; null, or what came of it (the site is to be put back).</summary>
        /// <param name="before">The networks as they are.</param>
        string Go(IReadOnlyList<Berth> berths, Networks before, out int pieces)
        {
            pieces = 0;
            var moves = berths.Select(x => (was: x.Block, now: m_site.Restyled(x.Block, x.Block.Def, x.Min, x.Pose), groups: m_site.GroupsOf(x.Block), stood: Exposed.Of(x.Block.Min, x.Block.Max), burnt: x.Block.Cells().SelectMany(m_site.FlamesIn).Distinct().Where(e => e.Burns(x.Block)).ToList(), used: IsGotAt(x.Block))).ToList();
            var gone = moves.Select(m => m.was).ToList();
            var held = gone.SelectMany(g => Mounts.Of(g, m_site.Cells)).Distinct().Where(h => !gone.Contains(h)).ToList();
            foreach (var g in gone)
                m_site.Remove(g);
            foreach (var m in moves)
                if (Exposed.IsBarred(m.now.Def, m.now.Min, m.now.Max))
                    return "the placement rules (" + BarredBy(Exposed.RulesOf(m.now.Def)) + ")";
            foreach (var m in moves)
            {
                if (!m.now.Cells().All(m_site.IsFree))
                    return "its new place is taken";
                m_site.Add(m.now);
                m_site.Group(m.now, m.groups);
            }
            foreach (var m in moves)
            {
                if (m.now.Cells().SelectMany(m_site.FlamesIn).Distinct().Any(e => e.Burns(m.now) && !m.burnt.Contains(e)))
                    return "a thruster's flame there";
            }
            const string Hidden = "people would no longer get to it, or see it";
            bool IsHidden() => moves.Any(m => Exposed.Of(m.now.Min, m.now.Max) is var stands && (m.stood.walked && !stands.walked || m.stood.seen && !stands.seen));
            if (IsHidden())
                return Hidden;
            var now = moves.Select(m => m.now).ToList();
            var added = now.ToList();
            string why = Rejoined(before, moves.Select(m => (m.was, m.now)).ToList(), gone, held, added);
            if (why != null)
                return why;
            pieces = added.Count - now.Count;
            added.RemoveAll(a => !m_site.Cells.TryGetValue(a.Min, out var there) || there != a);        // (a piece may have made room for a junction)
            if (!m_site.StillTogether(held.Concat(now)) || !m_site.Hang(added))
                return Loose;
            if (!m_seal.Holds(gone.Concat(now).SelectMany(x => x.Cells()).Distinct(Vector3I.Comparer)))
                return Leaks;
            if (Passage?.Keeps(added, gone: gone, moved: true) == false)
                return Cuts;
            // (its new neighbours and its conveyors may hide it, or the side a rule wants seen: its own, or that of one beside)
            if (IsHidden())
                return Hidden;
            var beside = now.Concat(added).SelectMany(b => b.Cells()).SelectMany(c => c.Neighbours()).Where(m_site.Cells.ContainsKey).Select(c => m_site.Cells[c]).Where(b => b.Def != null);
            if (now.Concat(beside).Distinct().FirstOrDefault(b => Exposed.Broken(b).Any(r => !m_misplaced.Contains((b, r)))) is Block barred)
                return "the placement rules (" + BarredBy(Exposed.RulesOf(barred.Def)) + ")";
            return moves.All(m => !m.used || Passage.IsUsable(m.now)) ? null : "nobody could use it there by hand";
        }

        /// <summary>Whether people can use a block by hand where it stands.</summary>
        bool IsGotAt(Block b)
        {
            int mark = m_site.Mark;
            bool used = b.Def.UsePoints.Count > 0 && Passage?.IsUsable(b) == true;
            m_site.Back(mark);
            return used;
        }

        /// <summary>
        /// Makes every network some moved blocks were on one again, and sees that none has joined another; null, or why not. Where the
        /// networks may be laid anew and there's no other way, their pieces in dead space go first, and are gone.
        /// </summary>
        string Rejoined(Networks before, IReadOnlyList<(Block was, Block now)> moves, List<Block> gone, List<Block> held, List<Block> added)
        {
            var instead = moves.ToDictionary(m => m.was, m => m.now);
            var placed = moves.Select(m => m.now).ToList();
            foreach (var net in moves.Where(m => before.Of.ContainsKey(m.was)).Select(m => before.Of[m.was]).Distinct().ToList())
            {
                var members = before.Of.Where(o => o.Value == net).Select(o => instead.TryGetValue(o.Key, out var now) ? now : o.Key).ToList();
                int mark = m_site.Mark;
                var laid = Rejoin(members, placed, gone, PartsJoined);
                if (laid == null && m_request.Of(Stage.Networks) <= Freedom.RePlace)
                {
                    m_site.Back(mark);
                    var old = members.Where(m => Router.IsPiece(m) && MayChange(m) && !OnRoom(m.Min, m.Max) && !OnSurface(m.Min, m.Max)).ToList();
                    held.AddRange(old.SelectMany(o => Mounts.Of(o, m_site.Cells)));
                    foreach (var o in old)
                        m_site.Remove(o);
                    gone.AddRange(old);
                    held.RemoveAll(gone.Contains);
                    laid = Rejoin(members.Except(old).ToList(), placed, gone);
                }
                if (laid == null)
                    return "no way for its conveyors" + (m_router.MaySwap ? "" : " (--stage networks=0.9 lets them through plating)");
                added.AddRange(laid);
            }
            var were = instead.ToDictionary(m => m.Value, m => m.Key);
            var after = new Networks(m_site.Blocks);
            foreach (var net in added.Where(after.Of.ContainsKey).Select(a => after.Of[a]).Distinct())
                if (after.Of.Where(o => o.Value == net).Select(o => were.TryGetValue(o.Key, out var was) ? was : o.Key).Where(before.Of.ContainsKey).Select(o => before.Of[o]).Distinct().Skip(1).Any())
                    return Merges;
            return null;
        }

        const string Merges = "it would join two conveyor networks";

        /// <summary>Joins blocks that were on one network to one again, from those just placed or beside what's gone; the pieces laid, or null when there's no way (the site is to be put back).</summary>
        List<Block> Rejoin(IReadOnlyList<Block> members, IReadOnlyCollection<Block> placed, IReadOnlyCollection<Block> gone, int most = int.MaxValue)
        {
            var laid = new List<Block>();
            for (int i = 0; ; i++)
            {
                var now = new Networks(m_site.Blocks);
                var parts = members.Where(now.Of.ContainsKey).GroupBy(m => now.Of[m]).OrderByDescending(p => p.Count()).Select(p => p.ToList()).ToList();     // (a piece laid earlier may have made room for a junction)
                if (parts.Count < 2)
                    return laid;
                if (i == most)
                    return null;
                var rest = new HashSet<Block>(parts[0]);
                var from = parts.Skip(1).SelectMany(p => p.Any(placed.Contains) ? p.Where(placed.Contains) : p.Where(m => gone.Any(g => Faces(m, g))).DefaultIfEmpty(p[0]).Take(3)).ToList();
                var way = from.Select(m => m_router.Connect(m, rest.Contains)).FirstOrDefault(w => w != null);
                if (way == null)
                    return null;
                laid.AddRange(way);
            }
        }
    }
}
