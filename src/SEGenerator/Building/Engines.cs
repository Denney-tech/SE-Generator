using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Sandbox.Definitions;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    public sealed partial class Targets
    {
        const int OutOfRow = 50;                // a thruster out of its bank's rows ranks behind any in one
        const double Unbacked = 20;             // cells nearer its bank that a block behind it is worth
        const double OutOfShape = 1000;         // any miss of the placement rules counts for more than a bank's shape
        /// <summary>Targets a pair more was added for than comes nearest, as asked; and those that would come nearer by a single one.</summary>
        readonly HashSet<string> m_rounded = new HashSet<string>(), m_short = new HashSet<string>();
        const string BanksFull = "no bank takes more in its shape and size";
        const int BankGap = 2;                  // cells: a bank goes on with at most a cell between

        static string TypeOf(Block engine) => ((MyThrustDefinition)engine.Def.Game).ThrusterType.ToString();

        /// <summary>The game's small thruster of a type, set and painted as one of the design's, or painted as most of its blocks.</summary>
        Block Small(string type, IReadOnlyList<Block> engines)
        {
            var def = BlockDef.Find("Thrust/" + (m_site.Grid.Large ? "Large" : "Small") + "BlockSmall" + (type == "Ion" ? "" : type) + "Thrust");
            var like = engines.FirstOrDefault() ?? m_site.Blocks.GroupBy(b => (b.Data.ColorMaskHSV.ToString(), b.Data.SkinSubtypeId)).OrderByDescending(g => g.Count()).First().First();
            return def == null ? null : engines.Count > 0 ? m_site.Restyled(like, def, like.Min, like.Orientation) : m_site.Like(like, def, like.Min, like.Orientation, plain: true);
        }

        /// <summary>The plating behind a thruster that wouldn't hold it, and the cubes that would.</summary>
        IEnumerable<(Block was, Block now)> SeatsOf(Block engine)
        {
            var back = engine.ToGrid(Direction.Backward);
            var behind = engine.Cells().Select(c => c.Next(back)).Where(c => !c.IsInsideInclusiveEnd(engine.Min, engine.Max) && IsPlating(c)).Select(c => m_site.Cells[c]).Distinct().ToList();
            if (behind.Any(b => Mounts.Joined(engine, b, back)))
                return new (Block, Block)[0];
            return behind.Where(b => ArmourShapes.IsHull(b)).Select(b => (b, m_site.Like(b, BlockDef.Find("CubeBlock/" + (m_site.Grid.Large ? "Large" : "Small") + (ArmourShapes.IsHeavy(b.Def) ? "Heavy" : "") + "BlockArmorBlock"), b.Min, MyBlockOrientation.Identity, plain: true)))
                .Where(s => !IsBurnt(s.Item2)).ToList();
        }

        string WayOf(Block engine) => m_design.Frame.Named(engine.ToGrid(Direction.Backward));

        /// <summary>
        /// Brings the thrust one way to its target, with the types of thruster asked for, one after another, or the one that does most of it.
        /// </summary>
        string Thrust(string target, double wanted, Measures now)
        {
            var parts = target.Split('.');
            string way = parts[1];
            var engines = m_site.Blocks.Where(b => b.Def?.Game is MyThrustDefinition).ToList();
            string counted = parts[0] == "thrusters" ? ThrustRequest.TypeOf(parts[2]) : null;
            var bank = engines.Where(b => WayOf(b) == way && (counted == null || TypeOf(b) == counted)).ToList();
            double have = counted != null ? now.Count(way, counted) : now.Thrust[way];
            Func<double, double, double> value = (v, m) => parts[0] == "accel" ? v / Math.Max(m, 1) : v;
            // (a type counted by a target of its own is that one's to change, a side thruster's mirrored twin too, which pushes the other way; of a fill's types, only those)
            var fill = m_request.Thrust.Fill(way);
            (int axis, double plane)? MirrorFor(string type) => MirrorOf(m_request.Thrust.For(way, type));
            bool IsCounted(string by, string type) => m_request.Targets.Keys.Any(k => k.Split('.') is var t && t.Length == 3 && t[0] == "thrusters" && t[1] == by && t[2].Equals(type, StringComparison.OrdinalIgnoreCase));
            bool IsPinned(string type) => counted == null && (IsCounted(way, type) || MirrorFor(type)?.axis == AxisOf(FlameOf(way)) && IsCounted(m_design.Frame.Named(FlameOf(way)), type));
            if (wanted < value(have, now.Mass))
                return Take(bank.Where(b => !IsPinned(TypeOf(b)) && (counted != null || fill == null || fill.Contains(TypeOf(b)))).ToList(), b => counted != null ? 1 : ((MyThrustDefinition)b.Def.Game).ForceMagnitude, have, wanted, now.Mass, value, target + ": ", b => MirrorFor(TypeOf(b)));
            IReadOnlyList<string> types = counted != null ? new[] { counted } : fill?.Where(t => !IsPinned(t)).ToList();
            bank.RemoveAll(b => IsPinned(TypeOf(b)));
            if (types?.Count == 0 || types == null && bank.Count == 0 && engines.Any(b => WayOf(b) == way))
                return "the types that may be added have targets of their own";
            if (types == null && bank.Count == 0)
                return "no thruster pushes " + way + " to copy; --thrust-fill " + way + "=TYPE adds one";
            string why = null;
            foreach (string type in types ?? new[] { bank.GroupBy(TypeOf).OrderByDescending(g => g.Count()).First().Key })
            {
                string unmet = Thrust(target, way, type, counted != null, wanted, value, Measured);
                if (unmet == null)
                    return null;
                why = why == null ? unmet : why + "; " + unmet;
            }
            return why;
        }

        /// <summary>
        /// ... with one type: beside a bank, its nozzle in the bank's plane and row, on the hull or, where plating may be swapped, in its
        /// wall. Nothing stands in its flame, by the game's reach of it. Where banks were asked for, each goes on one as long as that takes
        /// some, keeping its shape.
        /// </summary>
        string Thrust(string target, string way, string type, bool counts, double wanted, Func<double, double, double> value, Measures now)
        {
            double have = counts ? now.Count(way, type) : now.Thrust[way];
            var engines = m_site.Blocks.Where(b => b.Def?.Game is MyThrustDefinition).ToList();
            var pushing = engines.Where(b => WayOf(b) == way).ToList();
            var bank = pushing.Where(b => TypeOf(b) == type).ToList();
            // one that pushes that way, or one that pushes another, turned, or the game's small one in a thruster's colours
            var like = (bank.Count > 0 ? bank : engines.Where(b => TypeOf(b) == type)).GroupBy(b => b.Def).OrderByDescending(g => g.Count()).FirstOrDefault()?.First() ?? Small(type, engines);
            if (like == null)
                return "the game has no small thruster of that type";
            if (bank.Count == 0)
                bank = pushing;
            var original = like;
            like = Styled(like, out string locked);
            if (like == null)
                return locked;
            bool hydrogen = ((MyThrustDefinition)like.Def.Game).FuelConverter?.FuelId.SubtypeName == "Hydrogen";
            if (hydrogen && !m_site.Blocks.Any(Kind.HasHydrogen))
                return "they burn hydrogen, and the design keeps none";

            var flame = FlameOf(way);
            int axis = AxisOf(flame);
            var across = new[] { 0, 1, 2 }.Where(i => i != axis).ToList();
            int Nozzle(Vector3I min, Vector3I max) => NozzleOf(flame, min, max);
            // the row its thrusters keep: the axes across the flame they all span alike; one alone, or a bank that keeps none, goes on either way
            var kept = bank.Count < 2 ? new List<int>() : across.Where(i => bank.All(b => b.Min[i] == bank[0].Min[i] && b.Max[i] == bank[0].Max[i])).ToList();
            bool InRow(Vector3I min, Vector3I max) => bank.Any(b => Nozzle(b.Min, b.Max) == Nozzle(min, max)
                && (kept.Count > 0 ? kept.All(i => b.Min[i] <= min[i] && max[i] <= b.Max[i]) : across.Any(i => b.Min[i] <= min[i] && max[i] <= b.Max[i])));

            bool placed = PlacesOf(flame, type).Count > 0;  // (a bank of a size: anywhere in its place)
            var asked = m_request.Thrust.For(way, type);
            var mirror = MirrorOf(asked);
            bool banked = asked != null && (placed || pushing.Any(b => asked.ByType != true || TypeOf(b) == type));       // only on a bank; then wherever there's room
            if (asked?.Shape == BankShape.Ring && !banked)
                return "no " + (asked.ByType == true ? type.ToLowerInvariant() + " " : "") + "thruster pushes that way for a ring to stand round";
            bool single = asked == null;                    // ... on the mirror plane too, where a bank wouldn't have it
            bool IsSingle(Vector3I min, Vector3I max) => mirror is (int by, double plane) && min[by] + max[by] == (int)Math.Round(2 * plane);
            // (a side thruster's twin pushes the other way: into the ring asked for there, where one is)
            var other = mirror?.axis == axis ? m_request.Thrust.For(m_design.Frame.Named(flame), type) : null;
            bool KeepsRing(Block b)
            {
                var fires = b.ToGrid(Direction.Forward);
                return fires == flame || other?.Shape != BankShape.Ring
                    || new ThrustBanks(m_site.Blocks.Where(o => o.Def?.Game is MyThrustDefinition && o.ToGrid(Direction.Forward) == fires && (other.ByType != true || TypeOf(o) == type)).ToList(), fires, other).Fits(b.Min, b.Max, other.Most) != null;
            }
            ThrustBanks[] banks = null;
            int banksOf = -1;
            (int off, double away)? OnBank(Vector3I min, Vector3I max)
            {
                if (banksOf != m_site.Version)
                {
                    // (a mirrored twin of a side thruster fires the other way, and goes on a bank of its own)
                    var flames = mirror?.axis == axis ? new[] { flame, Base6Directions.GetFlippedDirection(flame) } : new[] { flame };
                    var firing = m_site.Blocks.Where(b => b.Def?.Game is MyThrustDefinition && (asked.ByType != true || TypeOf(b) == type)).ToLookup(b => b.ToGrid(Direction.Forward));
                    banks = flames.Select(f => new ThrustBanks(firing[f].ToList(), f, asked, PlacesOf(f, type))).ToArray();
                    banksOf = m_site.Version;
                }
                return banks.Select(b => b.Fits(min, max, asked.Most)).FirstOrDefault(f => f != null);
            }

            // (a thruster's sides may hold another: one with nothing behind it hangs in the open)
            bool IsBacked(Vector3I min, Vector3I max)
            {
                var behind = Base6Directions.GetIntVector(Base6Directions.GetFlippedDirection(flame));
                (min[axis], max[axis]) = behind[axis] > 0 ? (max[axis] + 1, max[axis] + 1) : (min[axis] - 1, min[axis] - 1);
                for (var it = new Vector3I_RangeIterator(ref min, ref max); it.IsValid(); it.MoveNext())
                    if (m_site.Cells.ContainsKey(it.Current))
                        return true;
                return false;
            }

            Growth growth = null;
            var standing = bank.ToList();                   // the bank as it stands, with what's been added
            int counted = 0;
            IReadOnlyList<Vector3I> Bank()
            {
                for (; counted < growth.Added.Count; counted++)
                    if (growth.Added[counted].ToGrid(Direction.Forward) == flame)
                        standing.Add(growth.Added[counted]);
                return standing.Count > 0 ? standing.SelectMany(b => b.Cells()).ToList() : new List<Vector3I> { Vector3I.Round(m_site.Blocks.Aggregate(Vector3.Zero, (s, b) => s + b.Centre) / m_site.Blocks.Count) };
            }
            IReadOnlyList<Vector3I> cells = null;
            int asOf = -1;
            growth = new Growth(m_site, m_router, like, have, now.Mass)
            {
                Among = original,
                Each = counts ? 1 : ((MyThrustDefinition)like.Def.Game).ForceMagnitude,
                Value = value,
                Mirror = mirror,
                TwinCounts = p => p.TransformDirection(Direction.Forward) == flame,
                Joins = like.Def.Ports.Count > 0 ? On(hydrogen ? Kind.Net.Hydrogen : Kind.Net.Main) : null,
                // (any turn about its flame: a big one's shape decides which fits)
                Poses = Base6Directions.EnumDirections.Where(u => Frame.Square(u, flame)).Select(u => new MyBlockOrientation(flame, u)).OrderBy(p => p.Up == like.Orientation.Up ? 0 : 1).ToList(),
                Places = () => Shell().Concat(m_first.Where(IsPlating)).Concat(placed ? m_vacated.Where(m_site.IsFree) : new Vector3I[0]).Distinct(Vector3I.Comparer),
                Open = c => IsOpenFor(c, placed),
                Displaces = b => PlatingFor(b, placed),
                Seats = b => asked?.Shape == BankShape.Ring ? SeatsOf(b) : new (Block, Block)[0],
                // (the placement rules first, then the bank's shape, and only then the fewest conveyor pieces)
                Misses = (min, max) =>
                {
                    double ruled = Exposed.Misses(like.Def, min, max, false);
                    return !banked ? single || !IsSingle(min, max) || OnBank(min, max) != null ? ruled : Exposure.Barred : OnBank(min, max) is var on && on == null ? Exposure.Barred : ruled * OutOfShape + on.Value.off + (IsBacked(min, max) ? 0 : Unbacked);
                },
                Bar = asked == null ? BarOf(like.Def) : BanksFull,
                Score = (min, max) =>
                {
                    if (banked)
                        return OnBank(min, max).Value.away + 2 * SticksOut(min, max);
                    if (asOf != growth.Added.Count)
                        (asOf, cells) = (growth.Added.Count, Bank());
                    return (InRow(min, max) ? 0 : OutOfRow) + Distance(min, max, cells) + 2 * SticksOut(min, max) + (IsBacked(min, max) ? 0 : Unbacked);
                },
                Preferred = b => SticksOut(b.Min, b.Max) == 0 && (banked || bank.Count == 0 || InRow(b.Min, b.Max) && (kept.Count > 0 || standing.Where(o => o != b).Any(o => Vector3I.Max(Vector3I.Max(b.Min - o.Max, o.Min - b.Max), Vector3I.Zero).RectangularLength() <= BankGap))),
                Fits = b =>
                {
                    if (banked && OnBank(b.Min, b.Max) == null)         // (its twin took the bank's last place)
                        return false;
                    return KeepsRing(b) && IsClearFor(b, placed);
                },
                // the air of every room as it was, where a thruster took the wall's place
                Accept = blocks => m_seal.Holds(ChangedBy(blocks).Concat(growth.Seated.SelectMany(s => s.now.Cells()))) && Passage?.Keeps(blocks.Concat(growth.Seated.Select(s => s.now)).ToList(), gone: growth.Seated.Select(s => s.was).ToList()) != false,
            };
            string why = growth.To(wanted);
            // (what's asked to stand round the main one stands nowhere else: a carrier in the way may be reshaped for it)
            if (banked && why != null && asked.Shape != BankShape.Ring)
            {
                int onBanks = growth.Added.Count;
                string full = why;
                banked = false;
                growth.Bar = Exposed.RulesOf(like.Def).Count > 0 ? BarOf(like.Def) : "no more room for a pair";
                growth.Forget();
                why = growth.To(wanted);
                if (growth.Added.Count > onBanks)
                    Warnings.Add(string.Format("{0}: {1} of {2} thrusters added stand on no bank: {3}{4}", target, growth.Added.Count - onBanks, growth.Added.Count, full,
                        full != BanksFull ? " there" : placed ? "; a bigger :size= has room for more" : m_request.Of(Stage.Placement) == Freedom.Keep ? "; --stage placement=0.9 lets them grow through the hull's plating" : "; --bank " + way + ":shape=cluster or a higher :max= lets them grow"));
            }
            // a mirrored bank one short: a single one would come nearer
            double mass = like.Def.Game.Mass;
            double Off(double v) => Math.Abs(v - wanted);
            if (asked != null && mirror != null && why == null && value(growth.Have, growth.Mass) < wanted * (1 - Growth.Tolerance) && Off(value(growth.Have + growth.Each, growth.Mass + mass)) < Off(value(growth.Have, growth.Mass)))
            {
                int before = growth.Added.Count;
                single = asked.Odd == "single";
                growth.Forget();
                growth.Within = 1e-6;
                if (asked.Odd == "up")
                {
                    m_rounded.Add(target);
                    growth.To(value(growth.Have + 2 * growth.Each, growth.Mass + 2 * mass));
                }
                else if (single)
                    growth.To(wanted);
                if (growth.Added.Count == before && m_short.Add(target))
                    Warnings.Add(string.Format("{0}: its banks grow by mirrored pairs, and one more would come nearer; --bank {1}:odd={2}", target, way,
                        asked.Odd == "up" ? "single places one on the mirror plane, as no pair has room" : asked.Odd == "single" ? "up adds a pair more, as the mirror plane has no room for one" : "up adds a pair more, odd=single one on the mirror plane"));
            }
            if (growth.Added.Count > 0)
                Notes.Add(string.Format("{0}: {1} x {2} added", target, growth.Added.Count, like.Subtype));
            WarnMissed(target, growth.Added);
            Astray += growth.Astray;
            if (growth.Astray > 0)
                Warnings.Add(string.Format("{0}: {1} of {2} thrusters added stand off their bank's row; a longer hull (--stretch AT:CELLS:moulded:fit) gives the banks more wall, or a lower target keeps them in it", target, growth.Astray, growth.Added.Count));
            return why == null ? null : why == Growth.Hopeless ? like.Subtype + " thrusters can't: " + why + "; another type of thruster might" : string.Format(CultureInfo.InvariantCulture, "{0} on the hull for {1}{2} thrusters after adding {3}: {4:0.##}", why, growth.Mirror != null ? "mirrored " : "", like.Subtype, growth.Added.Count, value(growth.Have, growth.Mass))
                + (hydrogen && !m_router.MaySwap ? " (their conveyors go through the hull only where the networks stage may swap plating)" : "")
                + (other?.Shape == BankShape.Ring ? "; each one's twin has to stand in the ring asked for on the other side, and --bank " + way + ":mirror=no adds them without" : "");
        }
    }
}
