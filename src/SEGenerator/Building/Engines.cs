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
        const int BankGap = 2;                  // cells: a bank goes on with at most a cell between

        static string TypeOf(Block engine) => ((MyThrustDefinition)engine.Def.Game).ThrusterType.ToString();
        string WayOf(Block engine) => m_design.Frame.Named(engine.ToGrid(Direction.Backward));

        /// <summary>
        /// Brings the thrust one way to its target with the type of thruster that does most of it: beside a bank, its nozzle in the bank's
        /// plane and row, on the hull or, where plating may be swapped, in its wall. Nothing stands in its flame, by the game's reach of it.
        /// </summary>
        string Thrust(string target, double wanted, Measures now)
        {
            var parts = target.Split('.');
            string way = parts[1];
            var engines = m_site.Blocks.Where(b => b.Def?.Game is MyThrustDefinition).ToList();
            var bank = engines.Where(b => WayOf(b) == way).ToList();
            double have = now.Thrust[way];
            Func<double, double, double> value = (v, m) => parts[0] == "thrust" ? v : v / Math.Max(m, 1);
            if (wanted < value(have, now.Mass))
                return Take(bank, b => ((MyThrustDefinition)b.Def.Game).ForceMagnitude, have, wanted, now.Mass, value, target + ": ");
            if (bank.Count == 0)
                return "no thruster pushes " + way + " to copy";
            string type = bank.GroupBy(TypeOf).OrderByDescending(g => g.Count()).First().Key;
            bank = bank.Where(b => TypeOf(b) == type).ToList();
            var like = bank.GroupBy(b => b.Def).OrderByDescending(g => g.Count()).First().First();
            var original = like;
            like = Styled(like, out string locked);
            if (like == null)
                return locked;
            bool hydrogen = ((MyThrustDefinition)like.Def.Game).FuelConverter?.FuelId.SubtypeName == "Hydrogen";
            if (hydrogen && !m_site.Blocks.Any(Kind.HasHydrogen))
                return "they burn hydrogen, and the design keeps none";

            var flame = like.ToGrid(Direction.Forward);
            int axis = (int)Base6Directions.GetAxis(flame) is int a && a == (int)Base6Directions.Axis.LeftRight ? 0 : a == (int)Base6Directions.Axis.UpDown ? 1 : 2;
            var across = new[] { 0, 1, 2 }.Where(i => i != axis).ToList();
            int Nozzle(Vector3I min, Vector3I max) => Base6Directions.GetIntVector(flame)[axis] > 0 ? max[axis] : min[axis];
            // the row its thrusters keep: the axes across the flame they all span alike; one alone, or a bank that keeps none, goes on either way
            var kept = bank.Count < 2 ? new List<int>() : across.Where(i => bank.All(b => b.Min[i] == bank[0].Min[i] && b.Max[i] == bank[0].Max[i])).ToList();
            bool InRow(Vector3I min, Vector3I max) => bank.Any(b => Nozzle(b.Min, b.Max) == Nozzle(min, max)
                && (kept.Count > 0 ? kept.All(i => b.Min[i] <= min[i] && max[i] <= b.Max[i]) : across.Any(i => b.Min[i] <= min[i] && max[i] <= b.Max[i])));

            bool swaps = m_request.Of(Stage.Placement) < Freedom.Keep;
            bool IsPlating(Vector3I c) => swaps && m_first.Contains(c) && m_site.Cells.TryGetValue(c, out var b) && b.Extent == Vector3I.One && Analysis.Shell.IsArmour(b) && !b.Subtype.Contains("Panel");
            IEnumerable<Block> Plating(Block b) => b.Cells().Where(IsPlating).Select(c => m_site.Cells[c]);

            Growth growth = null;
            var standing = bank.ToList();                   // the bank as it stands, with what's been added
            int counted = 0;
            IReadOnlyList<Vector3I> Bank()
            {
                for (; counted < growth.Added.Count; counted++)
                    if (growth.Added[counted].ToGrid(Direction.Forward) == flame)
                        standing.Add(growth.Added[counted]);
                return standing.SelectMany(b => b.Cells()).ToList();
            }
            IReadOnlyList<Vector3I> cells = null;
            int asOf = -1;
            growth = new Growth(m_site, m_router, like, have, now.Mass)
            {
                Among = original,
                Each = ((MyThrustDefinition)like.Def.Game).ForceMagnitude,
                Value = value,
                Mirror = Mirror,
                TwinCounts = p => p.TransformDirection(Direction.Forward) == flame,
                Joins = like.Def.Ports.Count > 0 ? On(hydrogen ? Kind.Net.Hydrogen : Kind.Net.Main) : null,
                // (any turn about its flame: a big one's shape decides which fits)
                Poses = Base6Directions.EnumDirections.Where(u => Frame.Square(u, flame)).Select(u => new MyBlockOrientation(flame, u)).OrderBy(p => p.Up == like.Orientation.Up ? 0 : 1).ToList(),
                Places = () => Shell().Concat(m_first.Where(IsPlating)).Distinct(Vector3I.Comparer),
                Open = c => IsOutside(c) || IsPlating(c),
                Displaces = Plating,
                Misses = (min, max) => Exposed.Misses(like.Def, min, max, false),
                Bar = BarOf(like.Def),
                Score = (min, max) =>
                {
                    if (asOf != growth.Added.Count)
                        (asOf, cells) = (growth.Added.Count, Bank());
                    return (InRow(min, max) ? 0 : OutOfRow) + Distance(min, max, cells) + 2 * SticksOut(min, max);
                },
                Preferred = b => SticksOut(b.Min, b.Max) == 0 && InRow(b.Min, b.Max) && (kept.Count > 0 || standing.Where(o => o != b).Any(o => Vector3I.Max(Vector3I.Max(b.Min - o.Max, o.Min - b.Max), Vector3I.Zero).RectangularLength() <= BankGap)),
                Fits = b =>
                {
                    var gone = new HashSet<Block>(Plating(b));
                    // its nozzle never opens on a room, and something that stays holds it
                    if (gone.Count > 0 && b.Cells().Any(c => Frame.Along(c, flame) == b.Cells().Max(o => Frame.Along(o, flame)) && c.Neighbours().Any(m_rooms.Kept.Contains)))
                        return false;
                    if (!Mounts.Of(b, m_site.Cells).Any(o => !gone.Contains(o) && o.Def != null) || IsBurnt(b))
                        return false;
                    var reach = b.FlameCells.ToList();
                    return !reach.Any(c => m_site.Others.Contains(c) || m_hull.Contains(c) && m_site.IsFree(c)) && !m_site.Burnt(b).Any(o => !gone.Contains(o));
                },
                // the air of every room as it was, where a thruster took the wall's place
                Accept = blocks => m_seal.Holds(blocks.SelectMany(b => b.Cells())) && Passage?.Keeps(blocks) != false,
            };
            string why = growth.To(wanted);
            if (growth.Added.Count > 0)
                Notes.Add(string.Format("{0}: {1} x {2} added", target, growth.Added.Count, like.Subtype));
            WarnMissed(target, growth.Added);
            if (growth.Astray > 0)
                Warnings.Add(string.Format("{0}: {1} of {2} thrusters added stand off their bank's row; a longer hull gives the banks more wall, or a lower target keeps them in it", target, growth.Astray, growth.Added.Count));
            return why == null ? null : string.Format(CultureInfo.InvariantCulture, "{0} on the hull for {1}{2} thrusters after adding {3}: {4:0.##}", why, growth.Mirror != null ? "mirrored " : "", like.Subtype, growth.Added.Count, value(growth.Have, growth.Mass))
                + (hydrogen && !m_router.MaySwap ? " (their conveyors go through the hull only where the networks stage may swap plating)" : "");
        }
    }
}
