using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Building
{
    public sealed partial class Targets
    {
        /// <summary>The network machines are joined to, where it isn't the main one.</summary>
        Func<Block, bool> m_onto;
        /// <summary>There's no network for them to join.</summary>
        bool m_alone;
        /// <summary>The space that machines leave that others are to stand for.</summary>
        HashSet<Vector3I> m_freed;
        /// <summary>How near its target what's added is to come.</summary>
        double m_within = Growth.Tolerance;
        const double Exact = 1e-6;
        /// <summary>Nothing is added in pairs just now.</summary>
        bool m_single;

        // a room these go in before the hull's dead space, where the design has one
        static readonly Dictionary<string, string> s_ownRoom = new Dictionary<string, string> { ["refineries"] = "production", ["assemblers"] = "production" };

        /// <summary>
        /// Takes the design's machines of a kind out and puts as much of it back by another block, in the space that leaves or elsewhere. As many of
        /// them as there still are go on as the ones they stand for: with their name, groups and settings, and what toolbars name them for.
        /// </summary>
        void Replace()
        {
            int mark = m_site.Mark, notes = Notes.Count, warnings = Warnings.Count, unmet = Unmet.Count, astray = Astray;
            Replace(true);
            if (m_laid.Count == 0)
                return;
            // (what the room was laid out with stands for none: as if it hadn't been)
            m_site.Back(mark);
            Notes.RemoveRange(notes, Notes.Count - notes);
            Warnings.RemoveRange(warnings, Warnings.Count - warnings);
            Unmet.RemoveRange(unmet, Unmet.Count - unmet);
            Astray = astray;
            m_laid.Clear();
            Replace(false);
        }

        void Replace(bool lays)
        {
            BlockDef For(string kind) => m_request.Replaced.Where(r => r.kind == kind).Select(r => BlockDef.Find(r.key)).FirstOrDefault(d => d != null && m_request.Looks.Allows(d.Game));
            if (lays && For("refineries") is BlockDef refinery && For("assemblers") is BlockDef assembler && m_site.Grid.Large && refinery.Game.CubeSize == VRage.Game.MyCubeSize.Large && assembler.Game.CubeSize == VRage.Game.MyCubeSize.Large
                && m_design.Model.Zoned.Any(z => z.label == "production"))
            {
                int Count(BlockDef d) => m_site.Blocks.Count(b => b.Hand == null && b.Def != d && b.Type == d.Game.Id.TypeId.ToString().Replace("MyObjectBuilder_", ""));
                int most = Math.Min(Count(refinery), Count(assembler));
                string why = null;
                for (int sides = Math.Min(2, most); sides > 0; sides--)
                {
                    int mark = m_site.Mark;
                    why = LayProduction(refinery, assembler, sides);
                    if (why == null)
                        break;
                    m_site.Back(mark);
                    m_laid.Clear();
                }
                if (why != null)
                    Notes.Add("the production room isn't laid out with pairs: " + why);
            }
            foreach (var (name, key) in m_request.Replaced)
            {
                var kind = Kind.All.First(k => k.Name == name);
                string what = "--replace " + name + "=" + key;
                var def = BlockDef.Find(key) ?? throw new UserError(what + ": the game has no such block");
                if (def.Game.CubeSize != (m_site.Grid.Large ? VRage.Game.MyCubeSize.Large : VRage.Game.MyCubeSize.Small))
                    throw new UserError(what + ": it's a block for the other grid size");
                if (!m_request.Looks.Allows(def.Game))
                    throw new UserError(what + ": it needs a DLC the build may not use");
                var olds = m_site.Blocks.Where(b => kind.Of(b) > 0 && kind.Copied(b) && b.Def != def && b.Hand == null && !m_laid.Contains(b)).OrderBy(b => m_named.Contains(b.Data.EntityId) ? 0 : 1).ToList();
                if (olds.Count == 0)
                {
                    Warnings.Add(what + ": the design has none but such, or those put there by hand");
                    continue;
                }
                if (kind.Of(m_site.Like(olds[0], def, olds[0].Min, olds[0].Orientation)) <= 0)
                    throw new UserError(what + ": that block gives no " + name);
                // all of them at once, or those that the ones a room was laid out with make up for, or those of a model, or one at a time where the
                // new one would go in its place
                int before = m_site.Blocks.Count(b => b.Def == def && !m_laid.Contains(b));
                // (each conveyor network keeps its own, of what joins any; the machines a room was laid out with stand for those of them all)
                string why = null;
                bool isLaid = m_laid.Any(b => b.Def == def);
                int nets = isLaid ? ByNetwork(olds).Count : 1;
                var left = (isLaid || kind.Joins == Kind.Net.None ? new List<List<Block>> { olds } : ByNetwork(olds)).SelectMany(Swap).ToList();
                if (left.Count < olds.Count)
                {
                    Notes.Add(string.Format("{0}: {1} x {2} for {3} ({4})", name, m_site.Blocks.Count(b => b.Def == def) - before, key, olds.Count - left.Count, string.Join(", ", olds.Except(left).Select(b => b.Key).Distinct())));
                    var faster = olds.Except(left).Where(b => SpeedOf(b.Def) > SpeedOf(def)).Select(b => b.Key).Distinct().ToList();
                    if (faster.Count > 0)
                        Warnings.Add(string.Format("{0}: {1} works slower than {2} did", what, key, string.Join(", ", faster)));
                }
                if (nets > 1 && left.Count == 0)
                    Warnings.Add(string.Format("{0}: they stood on {1} conveyor networks; those of the production room stand for them all on its one", what, nets));
                if (left.Count > 0)
                    Unmet.Add(string.Format("{0}: {1} of {2} stay as they were: {3}", what, left.Count, olds.Count, why));
                m_first.Clear();
                m_first.UnionWith(m_site.Cells.Keys);

                // those of some that stay
                List<Block> Swap(List<Block> some)
                {
                    string no = SwapOut(kind, def, some);
                    if (no == null)
                        return new List<Block>();
                    why = why ?? no;
                    var stay = some;
                    double laid = m_laid.Where(b => b.Def == def).Sum(kind.Of) * (1 + Growth.Tolerance);
                    if (laid > 0)
                    {
                        var few = some.TakeWhile(b => (laid -= kind.Of(b)) >= 0).ToList();
                        if (few.Count > 0 && few.Count < some.Count && SwapOut(kind, def, few) == null)
                            stay = some.Except(few).ToList();
                    }
                    stay = stay.GroupBy(b => b.Def).OrderByDescending(g => g.Sum(kind.Of)).Where(g => g.Count() == some.Count || SwapOut(kind, def, g.ToList()) != null).SelectMany(g => g).ToList();
                    return stay.Where(b => some.Count == 1 || b.Cells().Count() < def.Game.Size.Volume() || kind.Of(b) > kind.Of(m_site.Like(b, def, b.Min, b.Orientation)) * (1 + Growth.Tolerance) || SwapOut(kind, def, new List<Block> { b }) != null).ToList();
                }
            }
        }

        /// <summary>Some blocks by the conveyor network they're on, the most first; those on none, or by themselves on one, together.</summary>
        List<List<Block>> ByNetwork(List<Block> blocks)
        {
            var nets = new Networks(m_site.Blocks);
            var sizes = nets.Of.GroupBy(o => o.Value).ToDictionary(g => g.Key, g => g.Count());
            return blocks.GroupBy(b => nets.Of.TryGetValue(b, out var net) && sizes[net] > 1 ? net : null).OrderByDescending(g => g.Count()).Select(g => g.ToList()).ToList();
        }

        /// <summary>How fast a refinery or an assembler works; 0 for anything else.</summary>
        static double SpeedOf(BlockDef def) => def.Game is Sandbox.Definitions.MyRefineryDefinition r ? r.RefineSpeed : def.Game is Sandbox.Definitions.MyAssemblerDefinition a ? a.AssemblySpeed : 0;

        /// <summary>Puts as much of a kind up by a block as others gave, in their stead; null, or why it can't, and all is as it was.</summary>
        string SwapOut(Kind kind, BlockDef def, List<Block> olds)
        {
            string why = null;
            // (as the space comes free; then with what faced a room closed off first, if its air gets out otherwise)
            foreach (bool shellFirst in new[] { false, true })
            {
                int mark = m_site.Mark, notes = Notes.Count, warnings = Warnings.Count, astray = Astray;
                why = SwapOut(kind, def, olds, shellFirst);
                m_hosts = null;
                m_onto = null;
                m_alone = false;
                m_single = false;
                m_within = Growth.Tolerance;
                Notes.RemoveRange(notes, Notes.Count - notes);
                if (why == null)
                    break;
                m_site.Back(mark);
                Warnings.RemoveRange(warnings, Warnings.Count - warnings);
                Astray = astray;
                if (why != Leaks)
                    break;
            }
            return why;
        }

        /// <summary>Puts as much of a kind up by a block as others gave, in their stead; null, or why not (the site is to be put back).</summary>
        /// <param name="shellFirst">What they closed off a room with is closed before anything takes their place, and not after.</param>
        string SwapOut(Kind kind, BlockDef def, List<Block> olds, bool shellFirst)
        {
            // (at least what they gave: whole blocks)
            double gave = olds.Sum(kind.Of), each = kind.Of(m_site.Like(olds[0], def, olds[0].Min, olds[0].Orientation)), wanted = Measured.Kinds[kind.Name] - m_laid.Sum(kind.Of) - gave + each * Math.Max(1, Math.Ceiling(gave / each - Growth.Tolerance));
            var before = new Networks(m_site.Blocks);
            var groups = olds.ToDictionary(b => b, m_site.GroupsOf);
            m_freed = olds.SelectMany(b => b.Cells()).Set();
            var held = olds.SelectMany(b => Mounts.Of(b, m_site.Cells)).Distinct().Where(b => !olds.Contains(b)).ToList();
            var holes = olds.SelectMany(b => b.Cells()).ToList();
            var walls = olds.SelectMany(b => b.Cells().Where(c => Cells.Around.Any(d => (m_design.Air.RoomOf.ContainsKey(c.Next(d)) || m_rooms.Kept.Contains(c.Next(d))) && b.Seals(c, d)))).Set();
            var net = olds.Where(before.Of.ContainsKey).GroupBy(b => before.Of[b]).OrderByDescending(g => g.Count()).FirstOrDefault()?.Key;
            foreach (var b in olds)
                m_site.Remove(b);
            Passage?.Forget(olds);
            var changed = new List<Vector3I>();
            if (shellFirst)
                Shut();
            var rest = new HashSet<Block>(before.Of.Where(o => o.Value == net && !olds.Contains(o.Key)).Select(o => o.Key));
            // (where there were only they on it, what's left of its conveyors, or the main one, or none)
            if (rest.Count > 0)
                m_onto = b => rest.Contains(b);
            else
                m_alone = On(def.Key.StartsWith("HydrogenEngine/") ? Kind.Net.Hydrogen : kind.Joins) is Func<Block, bool> main && !m_site.Blocks.Any(main);
            bool isTheirs = net != null && rest.All(Router.IsPiece) && olds.All(b => before.Of.TryGetValue(b, out var its) && its == net);
            var stood = new HashSet<Block>(m_site.Blocks);
            var models = new List<List<Block>> { olds.GroupBy(b => b.Orientation).OrderByDescending(g => g.Count()).Select(g => m_site.Like(g.First(), def, g.First().Min, g.Key)).ToList() };
            string why = null;
            bool IsFull() => Measured.Kinds[kind.Name] >= wanted * (1 - Exact);
            m_within = Exact;
            foreach (bool single in Mirror == null ? new[] { true } : new[] { false, true })
            {
                m_single = single;
                m_hosts = null;
                if (!IsFull() && s_ownRoom.TryGetValue(kind.Name, out string room) && Hosts.Values.Any(l => l.Contains(room)))
                {
                    m_hosts = Hosts.Where(h => h.Value.Contains(room)).ToDictionary(h => h.Key, h => h.Value, Vector3I.Comparer);
                    Place(kind, models, olds, new List<Where> { Where.Walls }, wanted);
                    m_hosts = null;
                }
                if (!IsFull())
                    why = Place(kind, models, olds, new[] { Where.Stead }.Where(w => kind.Where == Kind.Place.Inside).Concat(PlacesOf(kind)).ToList(), wanted);
            }
            if (!IsFull())
                return why ?? "whole blocks don't come near enough what there was";

            var news = m_laid.Where(b => b.Def == def).Concat(m_site.Blocks.Where(b => !stood.Contains(b) && b.Def == def)).ToList();
            var now = new List<Block>();
            for (int i = 0; i < news.Count; i++)
            {
                var b = news[i];
                if (i < olds.Count)
                {
                    var was = olds[i];
                    if (was.Type == b.Type)
                        b = m_site.Restyled(was, def, b.Min, b.Orientation);
                    else
                    {
                        b.Data.EntityId = was.Data.EntityId;
                        if (was.OwnName != null && b.Data is VRage.Game.MyObjectBuilder_TerminalBlock named)
                            named.CustomName = was.OwnName;
                    }
                    if (b != news[i])
                    {
                        m_site.Remove(news[i]);
                        m_site.Add(b);
                    }
                    m_site.Group(b, groups[was]);
                }
                now.Add(b);
            }
            if (m_alone)
                Unjoined.UnionWith(now);
            changed.AddRange(now.SelectMany(b => b.Cells()));
            if (!shellFirst)
                Shut();
            // what ran through them
            foreach (var of in olds.Where(before.Of.ContainsKey).Select(b => before.Of[b]).Distinct())
            {
                var nets = new Networks(m_site.Blocks);
                var parts = before.Of.Where(o => o.Value == of && nets.Of.ContainsKey(o.Key)).Select(o => o.Key).Concat(isTheirs ? now.Where(nets.Of.ContainsKey) : new Block[0]).GroupBy(b => nets.Of[b]).Where(p => p.Any(b => !Router.IsPiece(b))).ToList();      // (a line that led to one and nowhere else leads nowhere)
                if (Rejoin(parts.SelectMany(p => p).ToList(), new Block[0], olds) == null)
                    return "no way for what their conveyors joined" + (m_router.MaySwap ? "" : " (--stage networks=0.9 lets them through plating)");
            }
            var after = new Networks(m_site.Blocks);
            if (after.Of.Where(o => before.Of.ContainsKey(o.Key)).GroupBy(o => o.Value, o => before.Of[o.Key]).Any(g => g.Distinct().Skip(1).Any()))
                return Merges;
            if (!m_site.StillTogether(held.Concat(now)))
                return Loose;
            // (people may stand on what's put in their place)
            if (Passage?.Keeps(changed.Where(m_site.Cells.ContainsKey).Select(c => m_site.Cells[c]).Distinct().ToList(), gone: olds, moved: true, filled: true) == false)
                return Cuts;
            if (!m_seal.Holds(changed.Concat(holes).Distinct(Vector3I.Comparer)))
                return Leaks;
            int unnamed = olds.Skip(news.Count).Count(b => m_named.Contains(b.Data.EntityId));
            m_laid.RemoveAll(b => b.Def == def);
            if (unnamed > 0)
                Warnings.Add(string.Format("{0}: toolbars name {1} of the {2} replaced that no block stands for now, as {3} do for them all", kind.Name, unnamed, olds.Count, news.Count));
            return null;

            // closes the cells that kept a room's air in, where nothing stands in them
            void Shut()
            {
                foreach (var c in walls.Where(m_site.IsFree).Sorted().ToList())
                    if (Plug(c) != null)
                        changed.Add(c);
            }
        }

        /// <summary>
        /// Moves the design's pieces of furniture of a kind into rooms of its own, where there's floor for them: those that stand in others. Each stays
        /// the one it was. One the place it leaves, or others, can't do without stays.
        /// </summary>
        void Relocate()
        {
            foreach (string name in m_request.Relocated)
            {
                var kind = Kind.All.First(k => k.Name == name);
                var zones = m_design.Uses.Rooms.ZoneOf;
                bool IsHome(Vector3I c) => zones.TryGetValue(c, out string z) && Furniture.Rank(kind, z) <= 0;
                var misplaced = m_site.Blocks.Where(b => kind.Of(b) > 0 && b.Hand == null && !b.Cells().Any(IsHome)).ToList();
                if (Passage == null || !zones.Keys.Any(IsHome))
                {
                    Warnings.Add("--relocate " + name + ": the design has no " + kind.Zone + " to move them to");
                    continue;
                }
                int moved = 0;
                string why = null;
                foreach (var b in misplaced)
                {
                    int mark = m_site.Mark, notes = Notes.Count, warnings = Warnings.Count, astray = Astray;
                    var groups = m_site.GroupsOf(b);
                    double had = Measured.Kinds[name];
                    string no = "the place they leave can't do without them";
                    bool went = false;
                    if (Remove(new[] { b }))
                    {
                        var stood = new HashSet<Block>(m_site.Blocks);
                        no = Furnish(kind, had, Measured.Kinds[name], b);
                        if (m_site.Blocks.FirstOrDefault(o => !stood.Contains(o) && o.Def == b.Def) is Block there)
                        {
                            var same = m_site.Restyled(b, b.Def, there.Min, there.Orientation);
                            m_site.Remove(there);
                            m_site.Add(same);
                            m_site.Group(same, groups);
                            went = true;
                        }
                    }
                    if (went)
                        moved++;
                    else
                    {
                        m_site.Back(mark);
                        why = why ?? no;
                    }
                    Notes.RemoveRange(notes, Notes.Count - notes);
                    Warnings.RemoveRange(warnings, Warnings.Count - warnings);
                    Astray = astray;
                }
                Notes.Add(string.Format("{0}: {1} of {2} that stood elsewhere moved to the {3}", name, moved, misplaced.Count, kind.Zone));
                if (moved < misplaced.Count)
                    Warnings.Add(string.Format("--relocate {0}: {1} stay where they are: {2}", name, misplaced.Count - moved, why));
            }
        }
    }
}
