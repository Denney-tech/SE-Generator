using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using Sandbox.Definitions;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRage.Game;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>What rooms are furnished with: the kinds of blocks people use, each with the zone it belongs to and the block a design without its own gets.</summary>
    static class Furniture
    {
        static Kind Piece(string name, string zone, string fallback, string family, string has = "", bool stowed = false) => new Kind
        {
            Name = name, Where = Kind.Place.Room, Joins = Kind.Net.Main, Zone = zone, Fallback = fallback, Family = family, Has = has, Stowed = stowed,
            Of = b => b.Family == family && b.Key.Contains(has) ? 1 : 0,
        };

        public static readonly IReadOnlyList<Kind> All = new[]
        {
            Piece("kitchens", "galley", "Kitchen/LargeBlockKitchen", "kitchen"),
            Piece("food processors", "galley", "Assembler/FoodProcessor", "food processors"),
            Piece("food dispensers", "galley", "VendingMachine/FoodDispenser", "food dispensers"),
            Piece("farms", "farm", "FunctionalBlock/LargeBlockFarmPlot", "farms"),
            Piece("farm plots", "farm", "FunctionalBlock/LargeBlockFarmPlot", "farms", "FarmPlot"),
            Piece("irrigation", "farm", "OxygenGenerator/IrrigationSystem", "irrigation", stowed: true),
            Piece("beds", "quarters", "CryoChamber/LargeBlockInsetBed", "beds and cryo", "Bed"),
            Piece("cryo pods", "cryo room", "CryoChamber/LargeBlockCryoChamber", "beds and cryo", "BlockCryo"),
            Piece("bathrooms", "bathroom", "Cockpit/LargeBlockBathroom", "bathrooms"),
            Piece("medical rooms", "medbay", "MedicalRoom/LargeMedicalRoom", "medical", "LargeMedicalRoom"),
            Piece("refill stations", "medbay", "MedicalRoom/LargeRefillStation", "medical", "RefillStation"),
            Piece("survival kits", "medbay", "SurvivalKit/SurvivalKitLarge", "survival kits"),
            Piece("desks", "office", "Cockpit/LargeBlockDesk", "desks"),
            Piece("couches", "lounge", "Cockpit/LargeBlockCouch", "couches"),
            Piece("entertainment", "lounge", "Jukebox/Jukebox", "entertainment"),
            Piece("planters", "lounge", "Planter/LargeBlockPlanters", "planters"),
            Piece("consoles", "bridge", "CubeBlock/LargeBlockConsoleModule", "command furniture"),
            Piece("lab benches", "lab", "CubeBlock/LargeBlockLabDesk", "laboratory decor"),
            Piece("lab equipment", "lab", "LCDPanelsBlock/LabEquipment", "lab screens and billboards", "Lab"),
            Piece("lockers", "armory", "CargoContainer/LargeBlockLockers", "inset storage", "Locker"),
            Piece("interior turrets", "armory", "InteriorTurret/LargeInteriorTurret", "interior turrets"),
            Piece("air vents", "airlock", "AirVent/", "air"),
        };

        // other zones that hold some of a kind besides its own
        static readonly Dictionary<string, string[]> s_also = new Dictionary<string, string[]>
        {
            ["beds"] = new[] { "suite" }, ["desks"] = new[] { "suite" }, ["bathrooms"] = new[] { "locker room" }, ["lockers"] = new[] { "locker room" }, ["couches"] = new[] { "mess hall" },
            ["farm plots"] = new[] { "production" }, ["irrigation"] = new[] { "production" },
        };

        // rooms a new zone may start in, the best first: the analysis calls it by its blocks once it's built
        static readonly List<string> s_hosts = new List<string> { "hall", "passage", "cargo hold", "office", "lab", "engineering", "quarters", "galley", "farm", "medbay", "lounge", "armory", "bridge",
            "airlock", "manual airlock" };

        /// <summary>How good a zone is for a kind of piece: 0 its own, then those a new zone may start in; null for one it doesn't go in.</summary>
        public static int? Rank(Kind kind, string zone)
        {
            if (zone == null)
                return null;
            if (kind.Name == "food processors" && zone == "farm")
                return -1;                                      // (beside what grows its food, where there's space)
            if (zone == kind.Zone || s_also.TryGetValue(kind.Name, out var also) && also.Contains(zone))
                return 0;
            int at = s_hosts.IndexOf(zone);
            return at < 0 ? (int?)null : at + 1;
        }

        /// <summary>The blocks for a kind of piece a design has none of, the best first: what most designs have in such a zone (research/corpus/kits.json), the usual one, the plainest of its family.</summary>
        public static IEnumerable<BlockDef> Blocks(Kind kind, bool large)
        {
            var size = large ? MyCubeSize.Large : MyCubeSize.Small;
            var keys = new List<string>();
            string kits = Path.Combine(Paths.Root, "research", "corpus", "kits.json");
            if (File.Exists(kits))
                using (var json = JsonDocument.Parse(File.ReadAllBytes(kits)))
                    if (json.RootElement.TryGetProperty(kind.Zone ?? "", out var zone) && zone.GetProperty("families").TryGetProperty(kind.Family, out var family))
                        keys.AddRange(family.GetProperty("keys").EnumerateArray().Select(k => k.GetString()).Where(k => k.Contains(kind.Has)));
            keys.Add(kind.Fallback);
            keys.Add(kind.Fallback.Replace("/Large", "/Small"));
            keys.AddRange(MyDefinitionManager.Static.GetAllDefinitions().OfType<MyCubeBlockDefinition>().Where(d => d.Public && d.CubeSize == size).Select(d => (def: d, key: BlockDef.KeyOf(d.Id)))
                .Where(d => d.key.Contains(kind.Has) && Library.Of(d.def, d.key).Family == kind.Family).Select(d => d.key).OrderBy(k => k.Length).ThenBy(k => k, StringComparer.Ordinal));
            return keys.Distinct().Select(BlockDef.Find).Where(d => d != null && d.Game.CubeSize == size);
        }
    }

    public sealed partial class Targets
    {
        // a piece against the ship's own blocks, not only one put there before it; and its back to a wall
        const double Edge = 600, Back = 100, Spill = 1000, OnTop = -5000, Bare = 2000;

        /// <summary>Blocks added that joined no conveyors, as there was no way: said in the warnings.</summary>
        internal readonly HashSet<Block> Unjoined = new HashSet<Block>();

        /// <summary>
        /// Puts pieces of a kind in the rooms: in their own zone first, then where a new one may start; standing on floor people walk, against a wall, off doorways, where
        /// people still get everywhere they did, still use all they did, and can use the piece. One with ports is joined to the conveyors, or stands unjoined with a warning.
        /// </summary>
        /// <param name="now">How many there are, those on what its joints carry too.</param>
        string Furnish(Kind kind, double wanted, double now)
        {
            if (Passage == null)
                return "the design has no rooms";
            if (m_request.Of(Stage.Zoning) == Freedom.Keep)
                return "furnishing changes a room; --stage zoning=0.9 allows it";
            double beside = now - m_site.Blocks.Sum(kind.Of);
            double Have() => beside + m_site.Blocks.Sum(kind.Of);
            bool IsEnough(double have) => Growth.IsEnough(have, wanted);
            if (kind.Name == "air vents")
                return FurnishVents(wanted - now);
            var own = m_site.Blocks.Where(b => kind.Of(b) > 0).ToList();
            var like = CopiedFor(kind, own, out var among, out string none);
            if (like == null)
                return none;
            var up = m_design.Frame.Up;
            bool shown = kind.Name == "irrigation" && m_request.ShowsIrrigation;      // (nobody works it by hand: on any floor, if plots fit on it)
            var zones = m_design.Uses.Rooms.ZoneOf;
            var rooms = m_design.Air.RoomOf;
            var fronts = m_site.Blocks.Where(b => b.IsDoor).SelectMany(b => b.Cells()).SelectMany(c => c.Neighbours()).Set();
            var near = own.SelectMany(b => b.Cells()).ToList();
            // (a space opened for want of floor is as good as a hall: what's put in it makes it what it is)
            int? RankOf(Vector3I c, string zone) => Furniture.Rank(kind, zone) ?? (m_opened.Contains(rooms[c]) ? Furniture.Rank(kind, "hall") : null);
            List<(int rank, HashSet<Vector3I> cells)> Tiers() => zones.Where(z => m_site.IsFree(z.Key) && !fronts.Contains(z.Key) && rooms.ContainsKey(z.Key)).Select(z => (cell: z.Key, rank: RankOf(z.Key, z.Value)))
                .Where(z => z.rank != null).GroupBy(z => z.rank.Value, z => z.cell).OrderBy(g => g.Key).Select(g => (g.Key, g.Set())).ToList();
            var net = like.Def.Ports.Count > 0 ? On(kind.Joins) : null;
            bool joins = net != null && m_site.Blocks.Any(net);
            var added = new List<Block>();
            int loose = 0, astray = 0;
            string why = "no room has free floor for them";
            if (kind.Name == "farm plots" && m_request.ShowsIrrigation)
                Fill(new List<(int, HashSet<Vector3I>)> { (0, rooms.Keys.Where(c => m_site.IsFree(c) && !fronts.Contains(c) && IsOnIrrigation(c)).Set()) });      // (what it's shown for)
            int planted = added.Count;
            Fill(Tiers());
            var unfit = new HashSet<int>();
            for (int opened = 0; !IsEnough(Have()) && opened < VoidsMost; opened++)
            {
                int mark = m_site.Mark, notes = Notes.Count, before = added.Count;
                if (!(OpenVoid(unfit) is int room))
                    break;
                fronts.UnionWith(m_site.Blocks.Last().Cells().SelectMany(c => c.Neighbours()));
                Fill(Tiers().Select(t => (t.rank, t.cells.Where(c => rooms[c] == room).Set())).ToList());
                if (added.Count > before)
                    continue;
                m_site.Back(mark);                              // (no door for nothing)
                Notes.RemoveRange(notes, Notes.Count - notes);
                unfit.Add(room);
            }

            void Fill(List<(int rank, HashSet<Vector3I> cells)> tiers)
            {
                foreach (var (rank, cells) in tiers)
                {
                    foreach (bool joined in joins ? new[] { true, false } : new[] { false })
                        foreach (var mirror in PairsFirst)
                        {
                            double have = Have();
                            if (IsEnough(have) || mirror != null && wanted - have < 2)
                                continue;
                            var growth = Piece(cells, mirror, joined, have);
                            why = growth.To(wanted);
                            added.AddRange(growth.Added);
                            astray += rank > 0 ? growth.Added.Count : 0;
                            if (!joined && like.Def.Ports.Count > 0)
                            {
                                loose += growth.Added.Count;
                                Unjoined.UnionWith(growth.Added);
                            }
                        }
                    if (IsEnough(Have()))
                        break;
                }
            }
            Deal(kind, added);
            string name = kind.Name + " (" + (like.Subtype == "" ? like.Type : like.Subtype) + ")";
            if (added.Count > 0)
                Notes.Add(string.Format("furnished {0} {1} in {2}", added.Count, name, string.Join(", ", added.Select(b => zones[b.Min]).Distinct().OrderBy(z => z, StringComparer.Ordinal))) + (planted > 0 ? ", " + planted + " on the irrigation" : ""));
            WarnMissed(kind.Name, added);
            if (astray > 0)
                Warnings.Add(string.Format("{0}: {1} of {2} added stand in another kind of room than their own ({3}), as the design has none with floor left for them", name, astray, added.Count, kind.Zone));
            int bare = shown ? added.Count(b => Unplanted(b.Min, b.Max) > 0) : 0;
            if (bare > 0)
                Warnings.Add(string.Format("{0}: farm plots don't fit all over {1} of {2} added, or nobody walks level with their tops to tend them", name, bare, added.Count));
            if (loose > 0)
                Warnings.Add(string.Format("{0}: {1} of {2} added join no conveyors, as no way reaches them{3}", name, loose, added.Count, m_router.MaySwap ? "" : "; --stage networks=0.9 lets one run through the plating"));
            if (why == null || why == "no more room")
                why = "no floor is left that people walk, against a wall and off the doorways";
            return IsEnough(Have()) ? null : why + ", after adding " + added.Count;

            Growth Piece(HashSet<Vector3I> cells, (int, double)? mirror, bool joined, double have) => new Growth(m_site, m_router, like, have, m_site.Mass)
            {
                Among = among,
                Each = 1,
                Mirror = mirror,
                Joins = joined ? net : null,
                Poses = Base6Directions.EnumDirections.Where(f => Frame.Square(f, up)).Select(f => new MyBlockOrientation(f, up)).ToList(),
                Places = () => cells.Where(m_site.IsFree),
                Open = c => cells.Contains(c) && m_site.IsFree(c),
                Score = (min, max) => Distance(min, max, near),
                Turned = (min, max, pose) => Standing(min, max, pose),
                Misses = (min, max) => Exposed.Misses(like.Def, min, max, false),
                Bar = BarOf(like.Def),
                Fits = b => !IsBurnt(b) && b.Cells().Select(c => rooms[c]).Distinct().Count() == 1 && Lowest(b.Min, b.Max).All(shown ? IsGround : (Func<Vector3I, bool>)IsFloor) && Sides(b.Min, b.Max).Any(m_site.Cells.ContainsKey) && (shown || IsFacing(b)),
                Accept = b => Passage.Keeps(b) && (shown || b.All(Passage.IsUsable)),
                Refusal = "no place leaves people their way, and what they use within reach",
            };

            // the box's cells on its lowest layer; those beside it, level with it
            IEnumerable<Vector3I> Lowest(Vector3I min, Vector3I max) => Box(min, max).Where(c => !Box(min, max).Contains(c.Next(Base6Directions.GetFlippedDirection(up))));
            IEnumerable<Vector3I> Sides(Vector3I min, Vector3I max) => Box(min, max).SelectMany(c => Cells.Around.Where(d => Frame.Square(d, up)).Select(d => c.Next(d))).Where(c => !c.IsInsideInclusiveEnd(min, max));

            bool IsOnIrrigation(Vector3I c) => kind.Name == "farm plots" && m_site.Cells.TryGetValue(c.Next(Base6Directions.GetFlippedDirection(up)), out var below) && below.Family == "irrigation";
            bool IsFloor(Vector3I c) => Passage.Stands(c) || IsOnIrrigation(c) && Cells.Around.Where(d => Frame.Square(d, up)).Any(d => Passage.Stands(c.Next(d)));

            bool IsGround(Vector3I c) => m_site.Cells.ContainsKey(c.Next(Base6Directions.GetFlippedDirection(up)));
            // the cells on top of it that take no farm plot, and one more where nobody gets by any
            int Unplanted(Vector3I min, Vector3I max)
            {
                var tops = Box(min, max).Select(c => c.Next(up)).Where(c => !c.IsInsideInclusiveEnd(min, max)).ToList();
                bool IsAir(Vector3I c) => m_site.IsFree(c) && rooms.ContainsKey(c);
                return tops.Count(c => !IsAir(c)) + (tops.Any(c => IsAir(c) && Cells.Around.Where(d => Frame.Square(d, up)).Any(d => Passage.Stands(c.Next(d)))) ? 0 : 1);
            }

            // a side it's used from on floor somebody walks
            bool IsFacing(Block b) => b.Def.UseFaces.Count == 0 || b.Def.UseFaces.Select(b.ToGrid).Any(d => b.Cells().Select(c => c.Next(d)).Any(c => !c.IsInsideInclusiveEnd(b.Min, b.Max) && m_site.IsFree(c) && Passage.Stands(c)));

            double Standing(Vector3I min, Vector3I max, MyBlockOrientation pose)
            {
                var back = pose.TransformDirection(Direction.Backward);
                return (Sides(min, max).Any(m_first.Contains) ? 0 : Edge) + (Box(min, max).Any(c => m_site.Cells.ContainsKey(c.Next(back))) ? 0 : Back)
                    + Spill * (Box(min, max).Select(c => zones[c]).Distinct().Count() - 1) + (Lowest(min, max).All(IsOnIrrigation) ? OnTop : 0) + (shown ? Bare * Unplanted(min, max) : 0);
            }
        }

        static IEnumerable<Vector3I> Box(Vector3I min, Vector3I max)
        {
            for (var it = new Vector3I_RangeIterator(ref min, ref max); it.IsValid(); it.MoveNext())
                yield return it.Current;
        }

        // a piece whose colour a new one takes
        static readonly HashSet<string> s_furnished = new HashSet<string> { "furniture", "couches", "desks", "kitchen", "beds and cryo", "inset storage", "cargo" };

        /// <summary>Gives rooms that have no vent one each, the airlocks first, then the biggest.</summary>
        string FurnishVents(double count)
        {
            var uses = m_design.Uses.Rooms;
            // (none where --vents or --airlock-vents want none)
            var lacking = uses.Rooms.Where(r => r.Room.Sealed && LifeSupport.IsInside(r) && (r.Kind == "airlock" ? m_request.Vents.Airlocks != false : m_request.Vents.Rooms != "none") && VentsOf(r).Count == 0)
                .OrderBy(r => r.Kind == "airlock" ? 0 : 1).ThenByDescending(r => r.Room.Cells.Count).ToList();
            if (lacking.Count == 0)
                return "every airtight room that may have one does";
            var supply = Oxygen();
            var whys = new List<string>();
            int added = 0;
            count = Math.Ceiling(count - 0.5);                      // (the whole number nearest)
            foreach (var r in lacking.TakeWhile(r => added < count))
                if (AddVent(r.Room.Cells, supply, out string why) != null)
                    added++;
                else
                    whys.Add("room " + r.Index + " (" + r.Label + "): " + why);
            return added >= count ? null : "after adding " + added + (whys.Count > 0 ? ", " + string.Join("; ", whys.Take(3)) : ", every airtight room that may have one does");
        }
    }
}
