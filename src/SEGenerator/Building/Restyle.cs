using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>
    /// The design's own blocks in the looks the build wants. A look of the same size and ports takes the block's place as it stands. Any
    /// other is fitted there: turned as its type allows, over the old block's cells, with what's in the way gone where its stage may swap
    /// blocks, on the conveyors the old block was on and no others.
    /// </summary>
    public sealed partial class Targets
    {
        const int Fittings = 4;                         // places tried for one block, the best first

        // what works whichever way it faces; along its front (thrust, tools, guns, a panel's face); on its base
        static readonly HashSet<string> s_turnsFreely = new HashSet<string> { "Refinery", "Assembler", "CargoContainer", "OxygenTank", "BatteryBlock", "Reactor", "HydrogenEngine", "Gyro", "JumpDrive", "OxygenGenerator",
            "UpgradeModule", "RadioAntenna", "Beacon", "OreDetector" };
        static readonly HashSet<string> s_turnsAboutFront = new HashSet<string> { "Thrust", "Drill", "ShipWelder", "ShipGrinder", "SmallGatlingGun", "SmallMissileLauncher", "SmallMissileLauncherReload", "SolarPanel" };
        static readonly HashSet<string> s_turnsAboutUp = new HashSet<string> { "LargeGatlingTurret", "LargeMissileTurret", "InteriorTurret", "WindTurbine", "LandingGear" };

        /// <summary>What needs a DLC the build may not use, each in a line: a player without it couldn't paste the blueprint.</summary>
        readonly List<string> m_locked = new List<string>();
        /// <summary>... and those DLCs.</summary>
        readonly HashSet<string> m_needed = new HashSet<string>();
        readonly GridKind m_main;

        /// <summary>A block to copy in the build's look; null, and why, where none may be used.</summary>
        Block Styled(Block b, out string why)
        {
            var def = m_request.Looks.Choose(b.Def, m_main);
            why = def != null ? null : b.Def.Key + " needs a DLC the build may not use (" + string.Join(", ", b.Def.Game.DLCs) + ") and comes in no other look";
            return def == null ? null : def == b.Def ? b : m_site.Restyled(b, def, b.Min, b.Orientation);
        }

        bool MayChange(Block b) => b.Hand == null && m_request.Of(m_build.StageOf(b)) < Freedom.Keep;
        string Release(Block b) => b.Hand != null ? "taking the hand off it (an anchor edit with on: false)" : "--stage " + m_build.StageOf(b).ToString().ToLowerInvariant() + "=0.9";

        void Restyle()
        {
            var looks = m_request.Looks;
            if (looks.IsDefault)
                return;
            looks.Check();
            Tally<string> done = new Tally<string>(), held = new Tally<string>(), skins = new Tally<string>(), locked = new Tally<string>();
            var fits = new List<(Block block, BlockDef look)>();
            var misfits = new List<(Block block, BlockDef look, string why)>();
            foreach (var grid in m_design.Model.Grids)
            {
                var site = grid == m_site.Grid ? m_site : new Site(m_build, grid);
                var seal = grid == m_site.Grid ? m_seal : null;
                var kind = grid == m_site.Grid ? m_main : new GridKind(m_design.Model, grid, m_design.Signals.Class);
                foreach (var block in site.Blocks.ToList())
                {
                    var b = block;
                    bool free = MayChange(b);
                    string skin = b.Data.SkinSubtypeId;
                    if (!looks.AllowsSkin(skin) && free)
                    {
                        b = Replace(site, b, site.Restyled(b, b.Def, b.Min, b.Orientation, bare: true));
                        skins.Add(skin);
                    }
                    else if (!looks.AllowsSkin(skin))
                    {
                        m_needed.UnionWith(looks.BarredBySkin(skin));
                        locked.Add("the armour skin " + skin + " (" + Release(b) + " takes it off)");
                    }
                    if (b.Def == null)
                        continue;
                    var look = looks.Choose(b.Def, kind);
                    if (look == b.Def)
                        continue;
                    if (look == null || !free && !looks.Allows(b.Def.Game))
                        m_needed.UnionWith(looks.Barred(b.Def.Game));
                    if (look == null)
                        locked.Add(b.Def.Key + ", which comes in no look that may be used");
                    else if (!free && looks.Allows(b.Def.Game))
                        held.Add(Release(b));
                    else if (!free)
                        locked.Add(b.Def.Key + " (" + Release(b) + " lets it change)");
                    else
                    {
                        string why = look.Game.Size == b.Def.Game.Size && Blueprints.Looks.HavePortsAlike(look, b.Def) ? InPlace(site, seal ?? (seal = new Seal(site, new Air(grid, new Dictionary<Vector3I, Vector3I>(Vector3I.Comparer)))), b, look) : "it has another shape or other ports, and is fitted on the main grid only";
                        if (why == null)
                            done.Add(b.Def.Key + " -> " + look.Game.Id.SubtypeName);
                        else if (grid == m_site.Grid)
                            fits.Add((b, look));
                        else
                            Misfit(b, look, why);
                    }
                }
            }
            var twins = fits.ToDictionary(f => f.block, f => TwinOf(f.block));
            var now = new Dictionary<Block, Block>();
            int laid = 0;
            foreach (var (b, look) in fits.OrderBy(f => f.block.Key, StringComparer.Ordinal).ThenBy(f => f.block.Min.X).ThenBy(f => f.block.Min.Y).ThenBy(f => f.block.Min.Z))
            {
                if (!m_site.Cells.TryGetValue(b.Min, out var there) || there != b)
                    continue;                                   // (it made room for another)
                var like = twins[b] != null && now.TryGetValue(twins[b], out var turned) ? m_site.Mirror(turned, m_mirror.axis, m_mirror.plane) : null;
                string why = Fit(b, look, like, out var fitted, ref laid);
                if (why != null)
                {
                    Misfit(b, look, why);
                    continue;
                }
                now[b] = fitted;
                done.Add(b.Def.Key + " -> " + look.Game.Id.SubtypeName);
            }
            m_first.Clear();
            m_first.UnionWith(m_site.Cells.Keys);

            string List(Tally<string> of) => string.Join(", ", of.Ranked.Take(12).Select(x => x.Value + " x " + x.Key)) + (of.Ranked.Skip(12).Any() ? ", ..." : "");
            if (done.Ranked.Any())
                Notes.Add("looks: " + List(done) + (laid > 0 ? "; " + laid + " conveyor pieces laid for them" : ""));
            if (skins.Ranked.Any())
                Notes.Add("armour skins taken off: " + List(skins));
            foreach (var h in held.Ranked)
                Warnings.Add("looks: " + h.Value + " blocks stay in their own look; " + h.Key + " lets them change");
            m_locked.AddRange(locked.Ranked.Select(l => l.Value + " x " + l.Key));
            foreach (var m in misfits.GroupBy(m => (m.block.Key, m.look, m.why)).OrderByDescending(g => g.Count()))
                (looks.Allows(m.First().block.Def.Game) ? Unmet : m_locked).Add(string.Format("{0} x {1} -> {2}: {3} (at {4}{5})", m.Count(), m.Key.Key, m.Key.look.Game.Id.SubtypeName, m.Key.why, m.First().block.Min, m.Count() > 1 ? " and elsewhere" : ""));

            void Misfit(Block b, BlockDef look, string why)
            {
                misfits.Add((b, look, why));
                if (!looks.Allows(b.Def.Game))
                    m_needed.UnionWith(looks.Barred(b.Def.Game));
            }
        }

        static Block Replace(Site site, Block was, Block now)
        {
            site.Add(now, was);
            site.Remove(was);
            return now;
        }

        /// <summary>Another look where a block stands: null, or why it can't.</summary>
        string InPlace(Site site, Seal seal, Block b, BlockDef look)
        {
            int mark = site.Mark;
            var held = Mounts.Of(b, site.Cells).Distinct().ToList();
            var burnt = new HashSet<Block>(site.Burnt(b));
            var links = b.Ports.Select(p => (p.Cell, p.Direction)).ToList();
            // (on the new one's base, where it may be turned onto that and its ports stay where they were)
            var pose = PosesFor(b).OrderBy(p => p.turned).Select(p => p.pose).Where(p => Growth.Reach(look, p) == b.Extent - 1).Select(p => site.Sketch(b, look, b.Min, p))
                .Where(s => s.Orientation.Equals(b.Orientation) || links.All(l => s.Ports.Any(q => q.Cell == l.Cell && q.Direction == l.Direction))).OrderBy(s => OffBase(s, site.Cells)).Select(s => (MyBlockOrientation?)s.Orientation).FirstOrDefault() ?? b.Orientation;
            var now = Replace(site, b, site.Restyled(b, look, b.Min, pose));
            string why = !Hold(site, held, now) ? Loose : !site.Burnt(now).All(burnt.Contains) ? "its flame would burn something"
                : !seal.Holds(now.Cells()) ? Leaks : site == m_site && Passage?.Keeps(new[] { now }, gone: new[] { b }) == false ? Cuts : null;
            if (why != null)
                site.Back(mark);
            return why;
        }

        const string Loose = "something would come loose", Leaks = "a room would lose its air", Cuts = "people would lose their way, or something they use";

        /// <summary>Whether what a block held still hangs together with the one in its place.</summary>
        static bool Hold(Site site, IReadOnlyList<Block> held, Block now) => held.All(h => site.HoldsTogether(h, now));

        Block TwinOf(Block b)
        {
            if (Mirror == null)
                return null;
            var min = b.Min;
            min[m_mirror.axis] = (int)Math.Round(2 * m_mirror.plane) - b.Max[m_mirror.axis];
            return m_site.Cells.TryGetValue(min, out var t) && t != b && t.Min == min && t.Extent == b.Extent && t.Type == b.Type ? t : null;
        }

        /// <summary>The poses a block may take in another's place, and how far each is from the block's own: 0 that, 1 working the same way, 2 turned.</summary>
        static IEnumerable<(MyBlockOrientation pose, int turned)> PosesFor(Block b)
        {
            foreach (var f in Base6Directions.EnumDirections)
                foreach (var u in Base6Directions.EnumDirections.Where(u => Frame.Square(f, u)))
                {
                    bool front = f == b.Orientation.Forward, up = u == b.Orientation.Up;
                    if (front && up)
                        yield return (b.Orientation, 0);
                    else if (s_turnsAboutFront.Contains(b.Type) && front || (s_turnsAboutUp.Contains(b.Type) || s_turnsFreely.Contains(b.Type)) && up)
                        yield return (new MyBlockOrientation(f, u), 1);
                    else if (s_turnsFreely.Contains(b.Type))
                        yield return (new MyBlockOrientation(f, u), 2);
                }
        }

        /// <summary>One place for another look of a block.</summary>
        sealed class Fitting
        {
            public Block Block;
            /// <summary>What makes room for it, and what's in its way.</summary>
            public readonly List<Block> Gone = new List<Block>();
            public readonly Tally<string> Against = new Tally<string>();
            /// <summary>How far it's turned; the block's links it has no port for; whether it isn't its twin's image; how far it has moved.</summary>
            public int Turned, Lost, Off, Shift;
            /// <summary>The share of its base nothing would hold.</summary>
            public double Unsound;
            public double Misses;
        }

        /// <summary>Fits another look where a block stands; null, or what's in its way.</summary>
        /// <param name="like">Its mirrored twin's image, whose place it takes where that fits.</param>
        string Fit(Block b, BlockDef look, Block like, out Block fitted, ref int laid)
        {
            fitted = null;
            if (m_design.Model.Grids.Any(g => g.Joint != null && g.Joint.Data.EntityId == b.Data.EntityId))
                return "it carries another grid, which would have to move with it";
            var nets = new Networks(m_site.Blocks);
            var links = b.Ports.Where(p => nets.At.ContainsKey((p.Cell.Next(p.Direction), Base6Directions.GetFlippedDirection(p.Direction)))).Select(p => (p.Cell, p.Direction)).ToList();
            var cells = b.Cells().Set();
            var flame = b.FlameCells.Set();
            var burnt = new HashSet<Block>(m_site.Burnt(b));
            bool wasBurnt = IsBurnt(b);
            var all = new List<Fitting>();
            int mark = m_site.Mark;
            m_site.Remove(b);
            foreach (var (pose, turned) in PosesFor(b))
            {
                // every place whose box holds the old one, or stands in it
                Vector3I extent = Growth.Reach(look, pose) + 1, low = Vector3I.Min(b.Min, b.Max + 1 - extent), high = Vector3I.Max(b.Min, b.Max + 1 - extent);
                for (var it = new Vector3I_RangeIterator(ref low, ref high); it.IsValid(); it.MoveNext())
                {
                    var f = new Fitting { Block = m_site.Restyled(b, look, it.Current, pose), Turned = turned, Shift = (it.Current - b.Min).RectangularLength() };
                    foreach (var c in f.Block.Cells().Where(c => !cells.Contains(c)))
                        if (m_site.Cells.TryGetValue(c, out var there))
                        {
                            if (MayGo(there))
                                f.Gone.Add(there);
                            else
                                f.Against.Add(there.Key + (IsPlain(there) ? " (" + Release(there) + " makes room)" : ""));
                        }
                        else if (m_site.Others.Contains(c))
                            f.Against.Add("cells of another grid");
                        else if (m_rooms.Kept.Contains(c))
                            f.Against.Add("cells of a room");
                    if (IsBurnt(f.Block) && !wasBurnt)
                        f.Against.Add("another thruster's flame");
                    if (f.Block.FlameCells.Any(c => !flame.Contains(c) && (m_site.Others.Contains(c) || m_hull.Contains(c) && m_site.IsFree(c))))
                        f.Against.Add("its own flame into the hull or another grid");
                    foreach (var o in m_site.Burnt(f.Block).Where(o => !burnt.Contains(o) && !f.Gone.Contains(o)))
                        f.Against.Add(o.Key + " in its flame");
                    f.Misses = Exposed.Misses(look, f.Block.Min, f.Block.Max, false);
                    if (f.Misses == Exposure.Barred)
                        f.Against.Add("the placement rules (" + BarredBy(Exposed.RulesOf(look)) + ")");
                    var ports = new HashSet<(Vector3I, Direction)>(f.Block.Ports.Select(p => (p.Cell, p.Direction)));
                    f.Lost = links.Count(l => !ports.Contains(l));
                    f.Unsound = OffBase(f.Block, m_site.Cells);
                    f.Off = like == null || like.Def == look && like.Min == f.Block.Min && like.Orientation.Equals(pose) ? 0 : 1;
                    all.Add(f);
                }
            }
            m_site.Back(mark);
            string why = null;
            foreach (var f in all.Where(f => !f.Against.Ranked.Any()).OrderBy(f => f.Misses).ThenBy(f => f.Unsound).ThenBy(f => f.Off).ThenBy(f => f.Lost).ThenBy(f => f.Turned).ThenBy(f => f.Gone.Count).ThenBy(f => f.Shift).Take(Fittings))
            {
                string wrong = Put(b, f, nets, out int pieces);
                if (wrong == null)
                {
                    laid += pieces;
                    fitted = f.Block;
                    return null;
                }
                m_site.Back(mark);
                why = why ?? wrong;
            }
            if (why != null)
                return why;
            // of the places that keep its links and its facing, what's in the way of the clearest
            var nearest = all.OrderBy(f => f.Lost).ThenBy(f => f.Turned).ThenBy(f => f.Against.Ranked.Sum(a => a.Value)).ThenBy(f => f.Shift).First();
            return "in its way: " + string.Join(", ", nearest.Against.Ranked.Take(6).Select(a => a.Value + " x " + a.Key));
        }

        /// <summary>A conveyor piece, or a cell of plain armour: it makes room for a look of another shape where its stage may swap blocks.</summary>
        static bool IsPlain(Block b) => b.Extent == Vector3I.One && (Router.IsPiece(b) || Analysis.Shell.IsArmour(b) && !b.Subtype.Contains("Panel"));
        bool MayGo(Block b) => IsPlain(b) && MayChange(b);

        /// <summary>Puts a fitting in a block's place; null, or what came of it (the site is to be put back).</summary>
        string Put(Block b, Fitting f, Networks before, out int pieces)
        {
            pieces = 0;
            var gone = f.Gone.Append(b).ToList();
            var held = gone.SelectMany(g => Mounts.Of(g, m_site.Cells)).Distinct().Where(h => !gone.Contains(h)).ToList();
            m_site.Add(f.Block, b);
            foreach (var g in gone)
                m_site.Remove(g);
            var added = new List<Block> { f.Block };
            before.Of.TryGetValue(b, out var its);
            bool linked = f.Block.Def.Ports.Count > 0;
            // every network something was taken from stays one
            foreach (var net in gone.Where(before.Of.ContainsKey).Select(g => before.Of[g]).Distinct().ToList())
            {
                var members = before.Of.Where(o => o.Value == net && !gone.Contains(o.Key)).Select(o => o.Key).ToList();
                if (net == its && linked)
                    members.Add(f.Block);
                var laid = Rejoin(members, new[] { f.Block }, gone);
                if (laid == null)
                    return "no way for its conveyors, " + f.Lost + " of their links lost" + (m_router.MaySwap ? "" : " (--stage networks=0.9 lets them through plating)");
                pieces += laid.Count;
                added.AddRange(laid);
            }
            // ... and none joins another
            var after = new Networks(m_site.Blocks);
            if (linked && after.Of.Where(o => o.Value == after.Of[f.Block] && before.Of.ContainsKey(o.Key)).Select(o => before.Of[o.Key]).Concat(its == null ? new Block[0] : new[] { its }).Distinct().Skip(1).Any())
                return Merges;
            if (!Hold(m_site, held.Where(h => m_site.Cells.TryGetValue(h.Min, out var at) && at == h).ToList(), f.Block))
                return Loose;
            if (!m_seal.Holds(gone.SelectMany(g => g.Cells()).Concat(f.Block.Cells())))
                return Leaks;
            return Passage?.Keeps(added, gone: gone) != false ? null : Cuts;
        }

        /// <summary>Whether a port of a block faces another's cells.</summary>
        static bool Faces(Block b, Block other) => b.Ports.Any(p => p.Cell.Next(p.Direction).IsInsideInclusiveEnd(other.Min, other.Max));
    }
}
