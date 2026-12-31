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
    /// <summary>Which rooms get an air vent that have none; only none takes any away. Null leaves them as the design has them.</summary>
    public sealed class VentRequest
    {
        /// <summary>every room, those of Least cells or more (min), the main (largest) one, or none; the airlocks apart.</summary>
        public string Rooms { get; private set; }
        public int Least { get; private set; }
        /// <summary>Whether each airlock has one, or none does.</summary>
        public bool? Airlocks { get; private set; }

        public bool Any => Rooms != null || Airlocks != null;

        /// <param name="said">every, min=CELLS, main or none.</param>
        public void Set(string said)
        {
            var words = said.ToLowerInvariant().Split('=');
            int least = 0;
            if (words[0] == "min" ? words.Length != 2 || !int.TryParse(words[1], NumberStyles.None, CultureInfo.InvariantCulture, out least) || least < 1 : words.Length != 1 || !new[] { "every", "main", "none" }.Contains(words[0]))
                throw new UserError("--vents takes every, min=CELLS, main or none, not \"" + said + "\"");
            (Rooms, Least) = (words[0], least);
        }

        /// <param name="said">each or none.</param>
        public void SetAirlocks(string said)
        {
            if (said != "each" && said != "none")
                throw new UserError("--airlock-vents takes each or none, not \"" + said + "\"");
            Airlocks = said == "each";
        }
    }

    public sealed partial class Targets
    {
        const double Lower = 3;                         // cells farther from the conveyors that a place on the ceiling is worth
        const int Longest = 12, OverHull = 8;           // the most conveyors a vent is worth: inside, and where they go over the hull

        int m_hanging;                                  // vents that stand free in a room

        /// <summary>The rooms that were asked to have a vent.</summary>
        List<RoomUse> m_vented = new List<RoomUse>();

        /// <summary>The vents that serve a room as they stand now, and those of the design's own that did through its ducts: one may have another look.</summary>
        List<Block> VentsOf(RoomUse r)
        {
            var uses = m_design.Uses.Rooms;
            var vents = m_site.Blocks.Where(b => b.VentsAt != null).ToList();
            var ducted = uses.VentsOf(r.Room.Cells).Where(v => !RoomUses.Serves(uses.Grid.Cells, v, r.Room.Cells)).ToList();
            return vents.Where(v => ducted.Any(d => d == v || v.Data.EntityId != 0 && d.Data.EntityId == v.Data.EntityId) || RoomUses.Serves(m_site.Cells, v, r.Room.Cells)).ToList();
        }

        /// <summary>A room that was to have a vent would have none without some blocks.</summary>
        bool TakesLastVent(IReadOnlyList<Block> blocks) => blocks.Any(b => b.VentsAt != null) && m_vented.Any(r => VentsOf(r) is var vents && vents.Count > 0 && vents.All(blocks.Contains));

        /// <summary>Brings the rooms' vents to what's asked: takes those not wanted out, and gives each room that should have one and has none its own.</summary>
        void Vent()
        {
            var ask = m_request.Vents;
            if (!ask.Any)
                return;
            var uses = m_design.Uses.Rooms;
            var locks = uses.Rooms.Where(r => r.Kind == "airlock").ToList();
            var inner = uses.Rooms.Where(r => r.Kind != "airlock" && LifeSupport.IsInside(r)).ToList();
            bool Has(RoomUse r) => VentsOf(r).Count > 0;

            var drop = (ask.Rooms == "none" ? inner : new List<RoomUse>()).Concat(ask.Airlocks == false ? locks : new List<RoomUse>()).ToList();
            int gone = 0, swapped = 0;
            var kept = new List<Block>();
            if (drop.Count > 0)
            {
                // (one that serves a room that keeps its vents stays)
                var needed = new HashSet<Block>(uses.Rooms.Except(drop).SelectMany(VentsOf));
                foreach (var v in drop.SelectMany(VentsOf).Distinct().Where(v => !needed.Contains(v)).ToList())
                {
                    bool named = Stay(v), took = !named && TakeVent(v), swap = !named && !took && SwapVent(v);
                    if (!took && !swap)
                    {
                        kept.Add(v);
                        continue;
                    }
                    gone++;
                    swapped += swap ? 1 : 0;
                }
            }
            if (kept.Count > 0)
                Warnings.Add(string.Format("air vents: {0} that should go stay, as a toolbar names them, they were put there by hand, or the grid, a room's air or people's way hang on them: {1}", kept.Count, string.Join(", ", kept.Take(4).Select(v => v.Key + " at " + v.Min))));

            var want = ask.Rooms == "every" ? inner : ask.Rooms == "min" ? inner.Where(r => r.Room.Cells.Count >= ask.Least).ToList()
                : ask.Rooms == "main" ? inner.OrderByDescending(r => r.Room.Cells.Count).Take(1).ToList() : new List<RoomUse>();
            if (ask.Airlocks == true)
                want.AddRange(locks);
            m_vented = want;
            int added = 0, leaky = 0;
            var missed = new List<string>();
            var lacking = want.Where(r => !Has(r)).ToList();
            var supply = lacking.Any(r => r.Room.Sealed) ? Oxygen() : null;
            if (supply != null && Bridge(lacking.Where(r => r.Room.Sealed).ToList(), supply, out string joined) is int apart && apart > 0)
                (m_request.JoinsNetworks ? Notes : Warnings).Add(joined);
            foreach (var r in lacking.Where(r => !Has(r)))              // (one added may serve two)
            {
                if (!r.Room.Sealed)
                {
                    leaky++;                                    // (a vent does nothing for a room the game doesn't find airtight)
                    continue;
                }
                var vent = AddVent(r.Room.Cells, supply, out string why);
                if (vent == null)
                    missed.Add("room " + r.Index + " (" + r.Label + "): " + why);
                else
                    added++;
            }
            Notes.Add(string.Format("air vents ({0}{1}): {2} added, {3} taken away{4}{5}", ask.Rooms == null ? "rooms as the design" : ask.Rooms == "min" ? "rooms of " + ask.Least + " cells or more" : ask.Rooms == "none" ? "none in rooms" : ask.Rooms + " room",
                ask.Airlocks == null ? "" : ask.Airlocks == true ? ", each airlock" : ", none in airlocks", added, gone, swapped > 0 ? ", " + swapped + " of them for a conveyor junction, as lines run through them" : "", leaky > 0 ? "; " + Plan.Count(leaky, "room") + " passed over, not being airtight" : ""));
            if (m_hanging > 0)
                Warnings.Add(string.Format("air vents: {0} in the open, as no wall, floor or ceiling of the room could take one{1}", m_hanging == 1 ? "1 hangs" : m_hanging + " hang", m_request.Of(Stage.Zoning) < Freedom.Keep ? "" : "; --stage zoning=0.9 lets one take a wall block's place"));
            if (missed.Count > 0)
                Warnings.Add(string.Format("air vents: {0} that should have one took none{1}{2}: {3}", Plan.Count(missed.Count, "room"), m_request.Of(Stage.Zoning) < Freedom.Keep ? "" : "; --stage zoning=0.9 lets one take a wall block's place",
                    m_router.MaySwap ? "" : "; --stage networks=0.9 lets conveyors run through the plating", string.Join("; ", missed.Take(4))));
        }

        /// <summary>
        /// Rooms whose nearest conveyors are a network with no oxygen, far nearer than any with it: joins that one to the oxygen where it may.
        /// How many there are, and what came of it.
        /// </summary>
        int Bridge(IReadOnlyList<RoomUse> rooms, Func<Block, bool> supply, out string said)
        {
            const int Nearer = 6;                               // cells: less, and a way of the vent's own does as well
            var nets = new Networks(m_site.Blocks);
            var main = nets.Of.Where(o => supply(o.Key)).Select(o => o.Value).FirstOrDefault();
            var lines = nets.Of.Where(o => Router.IsPiece(o.Key)).GroupBy(o => o.Value, o => o.Key.Min).ToDictionary(n => n.Key, n => n.ToList());
            var gives = new HashSet<Block>(nets.Of.Where(o => Gives(o.Key)).Select(o => o.Value));      // (another with oxygen of its own is left alone, an airlock's tank too)
            var by = new Dictionary<Block, List<RoomUse>>();
            foreach (var r in rooms.Where(r => main != null && lines.ContainsKey(main)))
            {
                int Away(Block net) => lines[net].Min(p => r.Room.Cells.Min(c => (c - p).RectangularLength()));
                var near = lines.Keys.OrderBy(Away).First();
                if (near != main && !gives.Contains(near) && Away(near) + Nearer <= Away(main))
                    (by.TryGetValue(near, out var of) ? of : by[near] = new List<RoomUse>()).Add(r);
            }
            said = null;
            if (by.Count == 0)
                return 0;
            string These(IEnumerable<RoomUse> of) => string.Join(", ", of.Select(r => "room " + r.Index + " (" + r.Label + ")"));
            if (!m_request.JoinsNetworks)
            {
                said = "air vents: the conveyors nearest " + These(by.Values.SelectMany(r => r)) + " are a network of their own with no oxygen; --conveyor-networks join lets them be joined to it";
                return by.Count;
            }
            var done = new List<string>();
            foreach (var net in by)
            {
                var pieces = m_router.Link(b => b == net.Key, supply);
                done.Add(pieces == null ? "no way joins the one at " + These(net.Value) : "the one at " + These(net.Value) + " joined with " + Plan.Count(pieces.Count, "piece"));
            }
            said = "conveyor networks with no oxygen: " + string.Join("; ", done);
            return by.Count;
        }

        /// <summary>Takes a vent out; the hole one set in a wall leaves is filled with armour.</summary>
        bool TakeVent(Block vent)
        {
            int mark = m_site.Mark;
            var shut = vent.Cells().SelectMany(c => Cells.Around.Select(d => (c, d))).Where(f => !Air.Passes(m_site.Cells, f.c, f.d)).ToList();
            if (!Remove(new[] { vent }))
                return false;
            var open = shut.Where(f => m_site.IsFree(f.c) && Air.Passes(m_site.Cells, f.c, f.d)).Select(f => f.c).Distinct(Vector3I.Comparer).ToList();
            var plugs = open.Select(Plug).ToList();
            if (plugs.All(p => p != null && m_site.Holds(p)) && (plugs.Count == 0 || Passage?.Keeps(plugs) != false))
                return true;
            m_site.Back(mark);
            return false;
        }

        /// <summary>Puts a conveyor junction in the place of a vent lines run through, unless that joins two networks.</summary>
        bool SwapVent(Block vent)
        {
            if (vent.Extent != Vector3I.One)
                return false;
            int mark = m_site.Mark;
            var before = new Networks(m_site.Blocks);
            var held = Mounts.Of(vent, m_site.Cells).ToList();
            var junction = m_site.Like(vent, m_router.Junction, vent.Min, MyBlockOrientation.Identity, plain: true);
            m_site.Remove(vent);
            m_site.Add(junction);
            var after = new Networks(m_site.Blocks);
            Block Was(Block b) => before.Of[b == junction ? vent : b];
            bool same = after.Of.GroupBy(o => o.Value, o => Was(o.Key)).All(n => n.Distinct().Count() == 1) && after.Of.GroupBy(o => Was(o.Key), o => o.Value).All(n => n.Distinct().Count() == 1);
            if (same && m_site.Holds(junction) && m_site.StillTogether(held) && !IsBurnt(junction) && m_seal.Holds(new[] { junction.Min }) && Passage?.Keeps(new[] { junction }, gone: new[] { vent }) != false)
                return true;
            m_site.Back(mark);
            return false;
        }

        /// <summary>Whether a block makes oxygen; and whether it makes or keeps it.</summary>
        static bool Makes(MyCubeBlockDefinition d) => d is MyOxygenGeneratorDefinition g ? g.ProducedGases?.Any(p => p.Id.SubtypeName == "Oxygen") == true : d is MyOxygenFarmDefinition f && f.ProducedGas.SubtypeName == "Oxygen";
        static bool Gives(Block b) => Makes(b.Def.Game) || b.Def.Game is MyGasTankDefinition t && t.StoredGasId.SubtypeName == "Oxygen";

        /// <summary>
        /// The network vents draw on: the biggest with oxygen made or kept on it, or the main one; null where there's neither. A vent and a tank by themselves
        /// are an airlock's, which takes its air in and out of that tank.
        /// </summary>
        Func<Block, bool> Oxygen()
        {
            var nets = new Networks(m_site.Blocks);
            var net = nets.Of.GroupBy(o => o.Value, o => o.Key).Where(n => n.Any(Gives) && !(n.Count() == 2 && n.Any(b => b.VentsAt != null) && !n.Any(b => Makes(b.Def.Game)))).OrderByDescending(n => n.Count()).FirstOrDefault();
            if (net == null)
            {
                Warnings.Add("air vents: nothing in the design makes or keeps oxygen for them");
                return On(Kind.Net.Main);
            }
            var one = net.First(Gives);
            return b => b == one;
        }

        /// <summary>The vents to try, of those that do or don't seal all but their grate: the design's own, the one it uses most first, then the game's; in the look asked for.</summary>
        List<BlockDef> VentKinds(bool walled)
        {
            bool IsWalled(BlockDef d) => Base6Directions.EnumDirections.Count(f => d.Seals(Vector3I.Zero, f)) == 5;
            return m_site.Blocks.Where(b => b.VentsAt != null && b.Extent == Vector3I.One && IsWalled(b.Def) == walled).GroupBy(b => b.Def).OrderByDescending(g => g.Count()).Select(g => g.Key)
                .Concat(new[] { BlockDef.Find("AirVent/" + (m_site.Grid.Large ? walled ? "AirVentFull" : "" : walled ? "SmallAirVentFull" : "SmallAirVent")) })
                .Where(d => d != null).Select(d => m_request.Looks.Choose(d, m_main)).Where(d => d != null).Distinct().ToList();
        }

        /// <summary>
        /// Gives a room a vent that joins the oxygen: in the place of a ceiling, wall or floor block where the zoning stage may change, or on its
        /// ceiling or a wall where nobody stands, or anywhere in it people can still get by. The vent, or null and why.
        /// </summary>
        /// <param name="but">Cells it's to leave free, if others will do.</param>
        Block AddVent(HashSet<Vector3I> room, Func<Block, bool> supply, out string why, HashSet<Vector3I> but = null)
        {
            why = "";
            if (supply == null)
            {
                why = "no conveyor network to join";
                return null;
            }
            Direction up = m_design.Frame.Up, down = Base6Directions.GetFlippedDirection(up);
            var doors = room.Where(c => c.Neighbours().Any(n => m_site.Cells.TryGetValue(n, out var b) && b.IsDoor)).Set();
            var free = room.Where(c => m_site.IsFree(c) && !doors.Contains(c)).Set();
            var walls = new Dictionary<Vector3I, Block>(Vector3I.Comparer);
            if (m_request.Of(Stage.Zoning) < Freedom.Keep)
                foreach (var c in room.SelectMany(c => c.Neighbours()).Where(c => !room.Contains(c) && !c.Neighbours().Any(IsOutside)))
                    if (m_site.Cells.TryGetValue(c, out var b) && IsWall(b))
                        walls[c] = b;
            var nets = new Networks(m_site.Blocks);
            var net = nets.Of.Where(o => supply(o.Key)).Select(o => o.Value).FirstOrDefault();
            var ports = nets.At.Where(p => nets.Of[p.Value] == net).Select(p => p.Key.cell).Distinct(Vector3I.Comparer).ToList();
            var near = new Dictionary<Vector3I, double>(Vector3I.Comparer);
            double Away(Vector3I c)
            {
                if (!near.TryGetValue(c, out double d))
                    near[c] = d = Distance(c, c, ports);
                return d;
            }
            var whys = new List<string>();
            // (flush in what bounds the room; one that hangs in it is seen, and in the way)
            foreach (var (places, walled, name) in new (ICollection<Vector3I>, bool, string)[] { (walls.Keys, true, "in a wall"), (free.Where(c => Passage?.Stands(c) != true).Set(), false, "off the walk"),
                (but == null ? new HashSet<Vector3I>() : free.Where(c => !but.Contains(c)).Set(), false, "off the way through"), (free, false, "in the room") }.Where(p => p.Item3 != "off the way through" || but != null))
            {
                var kinds = places.Count == 0 ? new List<BlockDef>() : VentKinds(walled);
                string stop = places.Count > 0 ? "a vent needs a DLC the build may not use" : null;
                foreach (var def in kinds)
                {
                    // (new, and in no group: a copy of an airlock's would draw the room's air out with it)
                    var like = m_site.Like(m_site.Blocks[0], def, places.First(), MyBlockOrientation.Identity, plain: true);
                    var growth = new Growth(m_site, m_router, like, 0, m_site.Mass)
                    {
                        Each = 1,
                        Joins = supply,
                        Join = b => m_router.Tuck(b, supply, Longest, OverHull),
                        Poses = Base6Directions.EnumDirections.OrderBy(f => f == down ? 0 : f == up ? 2 : 1).Select(f => new MyBlockOrientation(f, Frame.Square(f, up) ? up : m_design.Frame.Forward)).ToList(),
                        Places = () => places,
                        Open = places.Contains,
                        // (near the conveyors, and rather on the ceiling)
                        Score = (min, max) => Away(min) + (room.Contains(min.Next(walled ? down : up)) == walled ? 0 : Lower) + (walled ? 0 : Lower * Bared(min)),
                        Misses = (min, max) => Exposed.Misses(def, min, max, false),
                        // (in the floor people walk on last of all, whatever the conveyors save there)
                        Unsound = (min, pose) => pose.Forward == up && Passage?.Stands(min.Next(up)) == true ? 1 : 0,
                        Bar = BarOf(def),
                        Displaces = b => walled ? new[] { walls[b.Min] } : new Block[0],
                        Fits = b => !IsBurnt(b) && IsOpenAhead(b, walled) && (walled || IsBacked(b)),
                        Accept = added => added.All(b => RoomUses.Serves(m_site.Cells, b, room)) && m_seal.Holds(added.SelectMany(b => b.Cells())) && Locks.All(l => l.Tank == null || IsApart(l.Vent, l.Tank))
                            && Passage?.Keeps(added, gone: walled ? added.Select(b => walls[b.Min]).ToList() : null) != false,
                        Refusal = "no place keeps the room's air and people's way",
                    };
                    stop = growth.To(1);
                    if (growth.Added.Count > 0)
                    {
                        WarnMissed("air vents", growth.Added);
                        if (!walled && Bared(growth.Added[0].Min) > 1)
                            m_hanging++;
                        return growth.Added[0];
                    }
                }
                if (stop != null)
                    whys.Add(name + ": " + stop);
            }
            why = whys.Count == 0 ? "it has no free cell but in front of its doors" : string.Join(", ", whys);
            return null;

            // the sides nothing stands at, but for the grate's
            int Bared(Vector3I c) => c.Neighbours().Count(n => !m_site.Cells.ContainsKey(n)) - 1;

            // its grate on the room's air, whatever stands there
            bool IsOpenAhead(Block b, bool walled)
            {
                var front = b.ToGrid(Direction.Forward);
                var at = b.Min.Next(front);
                return room.Contains(at) && (m_site.IsFree(at) || walled && m_site.Cells.TryGetValue(at, out var there) && !there.IsDoor && !there.Seals(at, Base6Directions.GetFlippedDirection(front)));
            }

            bool IsBacked(Block b)
            {
                var back = b.ToGrid(Direction.Backward);
                return m_site.Cells.TryGetValue(b.Min.Next(back), out var behind) && !behind.IsDoor && Mounts.Joined(b, behind, back);
            }
        }

        static readonly HashSet<string> s_walls = new HashSet<string> { "walls and pillars", "floors and structural" };

        /// <summary>A block of one cell that only parts what's on either side of it.</summary>
        internal static bool IsWall(Block b) => b.Hand == null && b.Def != null && b.Extent == Vector3I.One && b.Def.Ports.Count == 0 && !b.IsDoor && (Analysis.Shell.IsArmour(b) || s_walls.Contains(b.Family));
    }
}
