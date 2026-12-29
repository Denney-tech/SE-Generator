using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Definitions;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>Banks of a size asked for: the place each takes across its flames, its own thrusters moved into it, and armour round them.</summary>
    public sealed partial class Targets
    {
        /// <summary>Where a bank stands: a rectangle across its flames, and where along them its nozzles are.</summary>
        internal sealed class BankPlace
        {
            public string Type;
            /// <summary>Which side of the mirror plane it's on: -1, 1, or 0 on it.</summary>
            public int Side;
            /// <summary>Its least and most cell, their place along the flames 0.</summary>
            public Vector3I Low, High;
            public int Nozzle;

            public bool Holds(Vector3I min, Vector3I max, int axis)
            {
                min[axis] = max[axis] = 0;
                return min.IsInsideInclusiveEnd(Low, High) && max.IsInsideInclusiveEnd(Low, High);
            }
        }

        readonly Dictionary<Direction, List<BankPlace>> m_places = new Dictionary<Direction, List<BankPlace>>();
        /// <summary>The cells moved thrusters stood in and their flames went through.</summary>
        readonly HashSet<Vector3I> m_vacated = new HashSet<Vector3I>(Vector3I.Comparer);

        static int AxisOf(Direction d) => Enumerable.Range(0, 3).First(i => Base6Directions.GetIntVector(d)[i] != 0);
        static int NozzleOf(Direction flame, Vector3I min, Vector3I max) => Base6Directions.GetIntVector(flame)[AxisOf(flame)] > 0 ? max[AxisOf(flame)] : min[AxisOf(flame)];
        Direction FlameOf(string way) => Base6Directions.GetFlippedDirection(Base6Directions.EnumDirections.First(d => m_design.Frame.Named(d) == way));
        IReadOnlyList<BankPlace> PlacesOf(Direction flame, string type) => m_places.TryGetValue(flame, out var all) ? all.Where(p => p.Type == type).ToList() : new List<BankPlace>();
        IEnumerable<Block> Firing(Direction flame) => m_site.Blocks.Where(b => b.Def?.Game is MyThrustDefinition && b.ToGrid(Direction.Forward) == flame);
        /// <summary>The mirror a way's banks have, where they're asked for their own.</summary>
        (int axis, double plane)? MirrorOf(ThrustRequest.Bank asked) => asked?.Mirrored == false ? null : asked?.Mirrored == true ? m_mirror : Mirror;

        /// <summary>Hull plating a thruster may take the place of.</summary>
        bool IsPlating(Vector3I c) => m_request.Of(Stage.Placement) < Freedom.Keep && m_first.Contains(c) && m_site.Cells.TryGetValue(c, out var b) && b.Hand == null && b.Extent == Vector3I.One && Analysis.Shell.IsArmour(b) && !b.Subtype.Contains("Panel");

        /// <summary>The plating that goes for a thruster: where it stands, and in a bank's own place what its flames reach too.</summary>
        List<Block> PlatingFor(Block engine, bool placed) => engine.Cells().Where(IsPlating).Select(c => m_site.Cells[c]).Concat(placed ? m_site.Burnt(engine).Where(o => IsPlating(o.Min)) : new Block[0]).Distinct().ToList();

        /// <summary>The cells thrusters changed: those they stand in, and those of plating their flames may have taken away.</summary>
        IEnumerable<Vector3I> ChangedBy(IEnumerable<Block> engines) => engines.SelectMany(b => b.Cells().Concat(b.FlameCells.Where(m_first.Contains))).Distinct(Vector3I.Comparer);

        bool IsOpenFor(Vector3I c, bool placed) => IsOutside(c) || IsPlating(c) || placed && m_vacated.Contains(c) && m_site.IsFree(c);

        /// <summary>Whether a thruster works where it is: its nozzle never on a room, on something that stays, burnt by none, its flames clear.</summary>
        bool IsClearFor(Block b, bool placed)
        {
            var gone = new HashSet<Block>(PlatingFor(b, placed));
            var flame = b.ToGrid(Direction.Forward);
            int tip = b.Cells().Max(c => Frame.Along(c, flame));
            // (nobody walks beside one in a small grid)
            if (m_site.Grid.Large && (gone.Count > 0 || placed) && b.Cells().Any(c => Frame.Along(c, flame) == tip && c.Neighbours().Any(m_rooms.Kept.Contains)))
                return false;
            if (!Mounts.Of(b, m_site.Cells).Any(o => !gone.Contains(o) && o.Def != null) || IsBurnt(b))
                return false;
            return !b.FlameCells.Any(c => m_site.Others.Contains(c) || m_hull.Contains(c) && m_site.IsFree(c) && !(placed && m_vacated.Contains(c))) && !m_site.Burnt(b).Any(o => !gone.Contains(o));
        }

        /// <summary>Gives the banks a size was asked for their places, and moves their own thrusters outside those into them.</summary>
        void LayBanks()
        {
            foreach (var way in Stats.Ways)
            {
                var asked = ThrustRequest.Types.Select(t => (type: t, bank: m_request.Thrust.For(way, t))).Where(t => t.bank?.Size != null).ToDictionary(t => t.type, t => t.bank);
                var flame = FlameOf(way);
                foreach (var f in new[] { flame, Base6Directions.GetFlippedDirection(flame) }.Where((f, i) => i == 0 || asked.Values.Any(a => MirrorOf(a)?.axis == AxisOf(flame))))
                {
                    if (asked.Count == 0 || m_places.ContainsKey(f))
                        continue;                               // (a side bank's twin fires the other way)
                    var places = m_places[f] = new List<BankPlace>();
                    var moved = new List<(Block block, BankPlace place)>();
                    // (none in the way of a ring that's asked for on the twins' side)
                    var banks = asked.Where(a => f == flame || m_request.Thrust.For(m_design.Frame.Named(flame), a.Key)?.Shape != BankShape.Ring).SelectMany(a => new ThrustBanks(Firing(f).Where(b => TypeOf(b) == a.Key).ToList(), f, a.Value).Groups.Select(g => (type: a.Key, asked: a.Value, blocks: g))).ToList();
                    foreach (var (type, bank, blocks) in banks.OrderBy(b => b.asked.Beside == null ? 0 : 1))
                    {
                        var place = PlaceFor(way, f, type, bank, blocks, places);
                        if (place == null)
                            continue;
                        places.Add(place);
                        moved.AddRange(blocks.Where(b => b.Hand == null && !place.Holds(b.Min, b.Max, AxisOf(f))).Select(b => (b, place)));
                    }
                    if (moved.Count > 0)
                        MoveIn(way, f, moved);
                    foreach (var p in m_places[f].GroupBy(p => (p.Type, size: asked[p.Type].Size.Value)))
                        Notes.Add(string.Format("--bank {0}: {1} {2} banks have places of {3} x {4}", m_design.Frame.Named(Base6Directions.GetFlippedDirection(f)), p.Count(), p.Key.Type.ToLowerInvariant(), p.Key.size.wide, p.Key.size.high));
                }
            }
        }

        /// <summary>The place a bank of a size has: what it stands in now, grown to the size, or beside another's.</summary>
        BankPlace PlaceFor(string way, Direction flame, string type, ThrustRequest.Bank asked, IReadOnlyList<Block> blocks, IReadOnlyList<BankPlace> others)
        {
            int axis = AxisOf(flame), up = AxisOf(m_design.Frame.Up), fore = AxisOf(m_design.Frame.Forward);
            var across = new[] { 0, 1, 2 }.Where(i => i != axis).ToArray();
            // wide the horizontal way: the design's width, or its length for side thrusters; high up, or the width for thrusters that push up and down
            int high = across.Contains(up) ? up : across.First(i => i != fore), wide = across.First(i => i != high);
            Vector3I low = blocks.Select(b => b.Min).Aggregate(Vector3I.Min), top = blocks.Select(b => b.Max).Aggregate(Vector3I.Max), want = Vector3I.One;
            low[axis] = top[axis] = 0;
            (want[wide], want[high]) = asked.Size.Value;
            double from = (low[m_mirror.axis] + top[m_mirror.axis]) / 2.0 - m_mirror.plane;
            int side = m_mirror.axis == axis || Math.Abs(from) < 0.25 ? 0 : Math.Sign(from);
            (int axis, int sign)? Toward(string name)
            {
                if (name == "out" || name == "in")
                    return side == 0 ? ((int, int)?)null : (m_mirror.axis, name == "out" ? side : -side);
                return axis == up ? ((int, int)?)null : (up, (name == "up" ? 1 : -1) * Base6Directions.GetIntVector(m_design.Frame.Up)[up]);
            }
            // (nozzles in more than one plane: in the outermost)
            int nozzle = blocks.Select(b => NozzleOf(flame, b.Min, b.Max)).OrderByDescending(n => n * Base6Directions.GetIntVector(flame)[axis]).First();
            if (asked.Beside is (string partner, string at))
            {
                var near = others.Where(o => o.Type == partner && o.Side == side).OrderBy(o => (Vector3I.Max(o.Low - top, low - o.High)).AbsMax()).FirstOrDefault();
                if (near == null || !(Toward(at) is (int j, int sign)))
                {
                    string alone = string.Format("--bank {0}.{1}:beside={2}: no {2} bank with a place of its own is on its side to stand beside; it stays where it is", way, type.ToLowerInvariant(), partner.ToLowerInvariant());
                    if (!Warnings.Contains(alone))
                        Warnings.Add(alone);
                    return null;
                }
                int k = across.First(i => i != j);
                (low, top) = (near.Low, near.High);
                (low[j], top[j]) = sign > 0 ? (near.High[j] + 1, near.High[j] + want[j]) : (near.Low[j] - want[j], near.Low[j] - 1);
                low[k] = (int)Math.Floor((near.Low[k] + near.High[k]) / 2.0 - (want[k] - 1) / 2.0 + 1e-9);
                top[k] = low[k] + want[k] - 1;
            }
            else
            {
                var toward = Toward(asked.Grow ?? "out");
                foreach (int i in across)
                {
                    int more = want[i] - (top[i] - low[i] + 1);
                    if (more <= 0)
                        continue;                               // (a bank bigger than that keeps its place)
                    int before = toward?.axis == i ? (toward.Value.sign > 0 ? 0 : more) : more / 2;
                    low[i] -= before;
                    top[i] += more - before;
                }
            }
            return new BankPlace { Type = type, Side = side, Low = low, High = top, Nozzle = nozzle };
        }

        /// <summary>Moves thrusters into their banks' places, each the block it was; all of them, or none.</summary>
        void MoveIn(string way, Direction flame, List<(Block block, BankPlace place)> moved)
        {
            int axis = AxisOf(flame), mark = m_site.Mark;
            var were = moved.Select(m => (m.block, m.place, groups: m_site.GroupsOf(m.block))).ToList();
            var held = were.SelectMany(m => Mounts.Of(m.block, m_site.Cells)).Distinct().Where(h => were.All(m => m.block != h)).ToList();
            var nets = new Networks(m_site.Blocks);
            var cells = were.SelectMany(m => m.block.Cells()).ToList();
            var vacated = cells.Concat(were.SelectMany(m => m.block.FlameCells)).Where(m_vacated.Add).ToList();
            m_site.OnBack(() => m_vacated.ExceptWith(vacated));
            foreach (var m in were)
                m_site.Remove(m.block);
            var now = new List<Block>();
            var changed = new List<Block>();
            var gone = were.Select(m => m.block).ToList();
            string why = null;
            foreach (var (block, place, groups) in were.OrderBy(m => Math.Abs(m.block.Centre.GetDim(m_mirror.axis) - m_mirror.plane)).ThenBy(m => m.block.Min.X).ThenBy(m => m.block.Min.Y).ThenBy(m => m.block.Min.Z))
            {
                var images = Mirror is (int by, double plane) && by != axis ? now.Select(b => m_site.Mirror(b, by, plane)).Where(i => i != null).ToList() : new List<Block>();
                var spots = new List<(double off, Block at)>();
                foreach (var up in Base6Directions.EnumDirections.Where(u => Frame.Square(u, flame)))
                {
                    var pose = new MyBlockOrientation(flame, up);
                    var reach = Growth.Reach(block.Def, pose);
                    Vector3I low = place.Low, high = place.High - reach;
                    low[axis] = high[axis] = Base6Directions.GetIntVector(flame)[axis] > 0 ? place.Nozzle - reach[axis] : place.Nozzle;
                    if (low.X > high.X || low.Y > high.Y || low.Z > high.Z)
                        continue;
                    for (var it = new Vector3I_RangeIterator(ref low, ref high); it.IsValid(); it.MoveNext())
                    {
                        var b = m_site.Restyled(block, block.Def, it.Current, pose);
                        if (b.Cells().All(c => IsOpenFor(c, true)) && IsClearFor(b, true))
                            spots.Add(((images.Any(i => i.Min == b.Min) ? 0 : 1000) + (b.Centre - block.Centre).Length() + (up == block.Orientation.Up ? 0 : 0.1), b));
                    }
                }
                nets.Of.TryGetValue(block, out var its);
                Func<Block, bool> joins = block.Def.Ports.Count == 0 || its == null ? null : On(TypeOf(block) == "Hydrogen" ? Kind.Net.Hydrogen : Kind.Net.Main);
                Block stands = null;
                foreach (var (_, b) in spots.OrderBy(s => s.off).Take(MovesTried))
                {
                    int before = m_site.Mark;
                    var plating = PlatingFor(b, true);
                    foreach (var p in plating)
                    {
                        held.AddRange(Mounts.Of(p, m_site.Cells));
                        m_site.Remove(p);
                    }
                    m_site.Add(b);
                    m_site.Group(b, groups);
                    var feed = joins == null ? new List<Block>() : m_router.Connect(b, joins);
                    if (feed != null)
                    {
                        stands = b;
                        changed.AddRange(feed);
                        gone.AddRange(plating);
                        break;
                    }
                    m_site.Back(before);
                }
                if (stands == null)
                {
                    why = spots.Count == 0 ? "no room for " + block : "no way for the conveyors of " + block;
                    break;
                }
                now.Add(stands);
            }
            bool Is(Block b) => m_site.Cells.TryGetValue(b.Min, out var at) && at == b;
            if (why == null)
                why = !m_site.Hang(now.Concat(changed).Where(Is)) || held.Distinct().Where(Is).Any(h => !m_site.HoldsTogether(h, now[0])) ? Loose
                    : !m_seal.Holds(cells.Concat(ChangedBy(now))) ? Leaks : Passage?.Keeps(now, gone: gone) == false ? Cuts : null;
            if (why == null)
            {
                Notes.Add(string.Format("--bank {0}: {1} thrusters moved into their banks' places", way, now.Count));
                return;
            }
            m_site.Back(mark);
            m_places.Remove(flame);
            m_places[flame] = new List<BankPlace>();
            Warnings.Add(string.Format("--bank {0}: the banks keep their thrusters where they are, as {1}{2}", way, why, m_request.Of(Stage.Placement) < Freedom.Keep ? "" : "; --stage placement=0.9 lets them take the hull's plating"));
        }

        /// <summary>The cells round banks that were asked to be covered in cubes, which stay cubes.</summary>
        readonly HashSet<Vector3I> m_cubed = new HashSet<Vector3I>(Vector3I.Comparer);

        /// <summary>Fairs some of the hull's cells and those round them, in its own shapes; how many changed.</summary>
        int Fair(HashSet<Vector3I> cells)
        {
            Vector3I min = m_site.Grid.Min, max = m_site.Grid.Max;
            foreach (var c in m_site.Cells.Keys)
            {
                min = Vector3I.Min(min, c);
                max = Vector3I.Max(max, c);
            }
            var inside = m_design.Air.RoomOf;
            var fairing = new Fairing(m_site, new Envelope(m_site.Cells, min, max), Fairing.AirOf(m_design.Air), c => m_cubed.Contains(c) || m_design.Walk.Reached.Contains(c) && inside.ContainsKey(c), null, Mirror);
            fairing.Fair(cells);
            foreach (var c in fairing.Changed.Keys.Sorted())
            {
                m_site.Remove(m_site.Cells[c]);
                m_site.Add(fairing.Changed[c]);
            }
            return fairing.Changed.Count;
        }

        const int MovesTried = 12;

        /// <summary>
        /// Sets banks into the hull: armour cubes, painted as the plating nearest, in the open cells beside their thrusters, and beside
        /// their flames as far as the outermost nozzle. Where nothing holds one, the plating behind it is made a cube first.
        /// </summary>
        void CoverBanks()
        {
            m_cubed.Clear();                                        // (the banks may have changed since the round before)
            foreach (string way in Stats.Ways)
            {
                var flame = FlameOf(way);
                int axis = AxisOf(flame), toward = Base6Directions.GetIntVector(flame)[axis];
                var engines = Firing(flame).Where(b => m_request.Thrust.For(way, TypeOf(b))?.Cover > ThrustRequest.Cover.None).ToList();
                if (m_places.TryGetValue(flame, out var places) && places.Count > 0)
                    engines = engines.Where(b => places.Any(p => p.Type == TypeOf(b) && p.Holds(b.Min, b.Max, axis))).ToList();
                var plating = m_site.Blocks.Where(b => b.Def != null && b.Extent == Vector3I.One && Analysis.Shell.IsArmour(b) && !b.Subtype.Contains("Panel") && m_build.StageOf(b) == Stage.Skin).ToList();
                if (engines.Count == 0 || plating.Count == 0)
                    continue;
                int outer = engines.Max(b => NozzleOf(flame, b.Min, b.Max) * toward);
                var body = engines.SelectMany(b => b.Cells().Concat(b.FlameCells.Where(c => c[axis] * toward <= outer))).Set();
                var left = body.SelectMany(c => Cells.Around.Where(d => AxisOf(d) != axis).Select(d => c.Next(d))).Distinct(Vector3I.Comparer).Where(c => !body.Contains(c) && IsOutside(c) && m_site.FlamesIn(c).Count == 0)
                    .OrderBy(c => c.X).ThenBy(c => c.Y).ThenBy(c => c.Z).ToList();
                Block Cube(Vector3I c)
                {
                    var like = plating.OrderBy(b => (b.Min - c).RectangularLength()).First();
                    return m_site.Like(like, BlockDef.Find("CubeBlock/" + (m_site.Grid.Large ? "Large" : "Small") + (like.Subtype.Contains("Heavy") ? "Heavy" : "") + "BlockArmorBlock"), c, MyBlockOrientation.Identity, plain: true);
                }
                int added = 0, grown = 0;
                var made = new HashSet<Vector3I>(Vector3I.Comparer);
                for (bool any = true; any && left.Count > 0;)
                {
                    var ready = left.Select(Cube).Where(m_site.Holds).ToList();
                    ready.ForEach(b => m_site.Add(b));
                    made.UnionWith(ready.Select(b => b.Min));
                    added += ready.Count;
                    left.RemoveAll(c => m_site.Cells.ContainsKey(c));
                    any = ready.Count > 0;
                    if (any)
                        continue;
                    foreach (var c in left.Select(c => c.Next(Base6Directions.GetFlippedDirection(flame))).Distinct(Vector3I.Comparer))
                        if (m_site.Cells.TryGetValue(c, out var b) && b.Hand == null && plating.Contains(b) && !b.Subtype.EndsWith("BlockArmorBlock") && Cube(c) is Block cube && !IsBurnt(cube))      // (a slope may keep clear of a flame that burns a cube)
                        {
                            m_site.Remove(b);
                            m_site.Add(cube);
                            made.Add(c);
                            grown++;
                            any = true;
                        }
                }
                // (beside an engine whose bank is to be covered in cubes, or behind one of those)
                var plain = engines.Where(b => m_request.Thrust.For(way, TypeOf(b)).Cover == ThrustRequest.Cover.Cubes).SelectMany(b => b.Cells().Concat(b.FlameCells)).Set();
                m_cubed.UnionWith(made.Where(c => c.Neighbours().Any(plain.Contains) || c.Next(flame).Neighbours().Any(plain.Contains)));
                made.ExceptWith(m_cubed);
                int faired = made.Count > 0 ? Fair(made) : 0;
                if (added > 0)
                    Notes.Add(string.Format("--bank {0}:cover: {1} armour cubes round the banks{2}{3}", way, added, (grown > 0 ? ", " + grown + " pieces of plating behind them made cubes" : "") + (faired > 0 ? ", " + faired + " pieces faired into the hull" : ""), left.Count > 0 ? "; nothing holds " + left.Count + " more" : ""));
            }
        }
    }
}
