using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Building
{
    /// <summary>The building's own test on a design: what a site says of blocks people placed, and whether its changes come out as they should.</summary>
    public static class Trial
    {
        /// <summary>What went wrong, each in a line; what it saw goes to say.</summary>
        public static List<string> Run(Model model, string folder, Action<string> say)
        {
            var wrong = new List<string>();
            var build = new Build(model);
            var site = new Site(build, model.Main);
            Flames(site, say);
            Mirrors(site, say);
            There(site, wrong);
            Ways(site, new Design(model), wrong, say);
            Copies(model, folder, wrong, say);
            return wrong;
        }

        /// <summary>What's wrong with a build brought to its targets, as it reads back: blocks lost or in each other, pieces come loose, air let out, blocks burnt.</summary>
        internal static List<string> Of(Targets targets, Model source, Model build)
        {
            var wrong = new List<string>();
            var site = targets.Site;
            build = site.Build.Main(build);
            // (a file has no grid without blocks; a build not written yet has)
            Grid There(Grid g) => build.Grids[build.Grids.Count == site.Build.Grids.Count ? g.Index : site.Build.NumberOf(g.Index)];
            var main = There(site.Grid);
            if (main.Blocks.Count != site.Blocks.Count)
                wrong.Add(site.Blocks.Count + " blocks built, " + main.Blocks.Count + " read back");
            var was = new HashSet<Block>(site.Grid.Blocks);
            // a block in another look is the one it was, and may burn, be burnt or stand alone as that did
            var ids = site.Grid.Blocks.Where(b => b.Data.EntityId != 0).GroupBy(b => b.Data.EntityId).ToDictionary(g => g.Key, g => g.First());
            var at = main.Blocks.Where(b => b.Data.EntityId != 0).GroupBy(b => b.Data.EntityId).ToDictionary(g => g.Key, g => g.First());
            Block Now(Block b) => at.TryGetValue(b.Data.EntityId, out var o) || main.Cells.TryGetValue(b.Min, out o) ? o : null;       // (a machine may stand elsewhere)
            Block Was(Block b) => was.Contains(b) ? b : ids.TryGetValue(b.Data.EntityId, out var o) ? o : null;
            bool Burnt(Block engine, Block b) => Was(engine) is Block e && Was(b) is Block o && e.Burns(o);
            var first = new Networks(site.Grid.Blocks);
            var firstSizes = first.Of.GroupBy(o => o.Value).ToDictionary(g => g.Key, g => g.Count());
            var added = site.Blocks.Where(b => !was.Contains(b)).ToList();
            // (some designs were published with two blocks in a cell, or another grid's in it)
            var shared = site.Grid.Blocks.SelectMany(b => b.Cells()).GroupBy(c => c, Vector3I.Comparer).Where(g => g.Skip(1).Any()).Select(g => g.Key).Concat(site.Others.Where(site.Grid.Cells.ContainsKey)).Set();
            foreach (var b in added.Where(b => b.Cells().Any(c => !shared.Contains(c) && (site.Cells[c] != b || site.Others.Contains(c)))))
                wrong.Add(b + " stands in another block");
            int before = Mounts.Parts(site.Grid.Blocks, site.Grid.Cells).Count;
            var pieces = Mounts.Parts(main.Blocks, main.Cells);
            if (pieces.Count > before)
                wrong.Add("the grid falls into " + pieces.Count + " pieces, " + before + " in the source: apart are " + string.Join(", ", pieces.Skip(1).Take(4).Select(p => p[0] + (p.Count > 1 ? " and " + (p.Count - 1) + " more" : ""))));
            Air airWas = new Air(site.Grid, new Dictionary<Vector3I, Vector3I>(Vector3I.Comparer)), air = new Air(main, new Dictionary<Vector3I, Vector3I>(Vector3I.Comparer));
            int lost = airWas.Rooms.Where(r => r.Sealed).SelectMany(r => r.Cells).Count(c => air.Space.Contains(c));
            if (lost > 0)
                wrong.Add(lost + " cells of sealed rooms open to space");
            foreach (var b in added)
                foreach (var burnt in site.Burnt(b).Where(o => !Burnt(b, o)))
                    wrong.Add(b + " burns " + burnt);
            foreach (var b in added.SelectMany(b => b.Cells().SelectMany(site.FlamesIn).Distinct().Where(e => was.Contains(e) && e.Burns(b) && !Burnt(e, b)).Select(e => (e, b))))
                wrong.Add(b.b + " is burnt by " + b.e);
            if (targets.Walked)
            {
                // the whole walk again, in the game's physics
                var now = new Design(build);
                var walk = now.Walk;
                var walked = targets.Design.Walk;
                var cut = CutOff(targets.Design, now);
                if (cut.Count > 0)
                    wrong.Add(cut.Count + " cells people walked in are cut off, one at " + cut[0]);
                wrong.AddRange(Idle(targets, now));
                foreach (var b in walked.Uses.Where(u => !double.IsInfinity(u.Value)).Select(u => u.Key).Where(b => Now(b) is Block o && walk.Uses.TryGetValue(o, out double away) && double.IsInfinity(away)))
                    wrong.Add(b + " can't be used any more");
                // (a farm on the hull is worked through its conveyors)
                foreach (var b in added.Where(b => Was(b) == null && !targets.Hidden.Contains(b) && !SunPlaces.IsSunny(b) && main.Cells.TryGetValue(b.Min, out var o) && walk.Uses.TryGetValue(o, out double away) && double.IsInfinity(away)))
                    wrong.Add(b + " was added where nobody can use it");
            }
            foreach (var b in source.Blocks.Where(b => b.Hand != null && (site.Build.Grids[b.Grid.Index].Count == 0 || !(There(b.Grid).Cells.TryGetValue(b.Min, out var o) && o.Min == b.Min && o.Key == b.Key && o.Orientation.Equals(b.Orientation)))))
                wrong.Add(b + " was put there by hand, and is changed or gone");
            // the other grids, whose blocks may come in another look
            foreach (var g in source.Grids.Where(g => g != site.Grid && targets.Site.Build.Grids[g.Index].Any(b => !g.Blocks.Contains(b))))
            {
                var there = There(g);
                int then = Mounts.Parts(g.Blocks, g.Cells).Count, parts = Mounts.Parts(there.Blocks, there.Cells).Count;
                if (parts > then)
                    wrong.Add("grid " + g.Index + " falls into " + parts + " pieces, " + then + " in the source");
                var open = new Air(there, new Dictionary<Vector3I, Vector3I>(Vector3I.Comparer)).Space;
                int let = new Air(g, new Dictionary<Vector3I, Vector3I>(Vector3I.Comparer)).Rooms.Where(r => r.Sealed).SelectMany(r => r.Cells).Count(open.Contains);
                if (let > 0)
                    wrong.Add("grid " + g.Index + ": " + let + " cells of sealed rooms open to space");
            }
            var nets = new Networks(site.Blocks);
            var sizes = nets.Of.GroupBy(o => o.Value).ToDictionary(g => g.Key, g => g.Count());
            foreach (var l in targets.Locks.Where(l => l.Tank != null && (nets.Of[l.Tank] != nets.Of[l.Vent] || sizes[nets.Of[l.Tank]] != 2)))
                wrong.Add("the tank of the airlock at " + l.Inner + " isn't its alone: " + string.Join(", ", nets.Of.Where(o => o.Value == nets.Of[l.Tank]).Take(5).Select(o => o.Key)));
            foreach (var b in added.Where(b => b.Ports.Any() && !targets.Unjoined.Contains(b) && sizes[nets.Of[b]] < 2 && !(Was(b) is Block o && first.Of.TryGetValue(o, out var net) && firstSizes[net] < 2)))
                wrong.Add(b + " joins no conveyors");
            return wrong;
        }

        /// <summary>The airlocks a build was given that don't work in a design as they were set.</summary>
        internal static IEnumerable<string> Idle(Targets targets, Design now)
        {
            foreach (var l in targets.Locks.Where(l => l.IsUseful && l.Works != LockRequest.Way.None))
            {
                var its = AirlockWorks.Find(now, onlyOn: true).FirstOrDefault(w => l.Cells.Overlaps(now.Air.Rooms[w.Airlock.Room].Cells));
                var works = its?.Works ?? new string[0];
                // (each of its two doors has to lock the other)
                var free = l.Works != LockRequest.Way.Interlock ? null : new[] { l.Inner, l.Outer }.Select(c => now.Model.Main.Cells.TryGetValue(c, out var d) ? d : null).FirstOrDefault(d => d == null || its?.Guarded.Contains(d) != true);
                if (works.Contains("cycles") && works.Contains("interlock") && free != null)
                    yield return "the airlock at " + l.Inner + " doesn't work as set: " + free + " opens without locking the other door";
                else if (!works.Contains("cycles") || l.Works == LockRequest.Way.Interlock && !works.Contains("interlock"))
                    yield return "the airlock at " + l.Inner + " doesn't work as set: " + (works.Count == 0 ? "it's none" : string.Join(", ", works));
            }
        }

        /// <summary>The airlocks a build was given with a tank of their own that have none in a design, or share it.</summary>
        internal static IEnumerable<string> Untanked(Targets targets, Design now)
        {
            var main = now.Model.Main;
            Block Now(Block b) => main.Blocks.FirstOrDefault(o => o.Data.EntityId != 0 && o.Data.EntityId == b.Data.EntityId) ?? (main.Cells.TryGetValue(b.Min, out var at) && at.Key == b.Key ? at : null);
            var nets = new Networks(main.Blocks);
            foreach (var l in targets.Locks.Where(l => l.Tank != null))
                if (!(Now(l.Tank) is Block tank && Now(l.Vent) is Block vent && nets.Of.TryGetValue(tank, out var its) && nets.Of.TryGetValue(vent, out var other) && its == other && nets.Of.Values.Count(n => n == its) == 2))
                    yield return "the airlock at " + l.Inner + " has no tank that's its alone any more";
        }

        /// <summary>The cells in the hull people walked in and no longer come to, where nothing stands.</summary>
        internal static List<Vector3I> CutOff(Design was, Design now)
        {
            var down = Base6Directions.GetFlippedDirection(was.Frame.Up);                       // (on a slimmer floor their feet are in the cell below)
            // (a cell only an elbow came into, over a rail say, is no way lost: Passage keeps those people stood in)
            return was.Walk.Places.Select(was.Walk.CellOf).Distinct(Vector3I.Comparer).Where(c => was.Air.Envelope.Volume.Contains(c) && !now.Walk.Reached.Contains(c) && !now.Walk.Reached.Contains(c.Next(down)) && !now.Model.Main.Cells.ContainsKey(c)).ToList();
        }

        /// <summary>A design flies as published, so few of its thrusters should burn it.</summary>
        static void Flames(Site site, Action<string> say)
        {
            var engines = site.Blocks.Where(b => b.Def?.Flames.Count > 0).ToList();
            var burning = engines.Where(b => site.Burnt(b).Any()).ToList();
            if (engines.Count > 0)
                say(string.Format("flames: {0} thrusters, {1} burn their own grid; {2} cells burnt at most, {3} the longest way{4}", engines.Count, burning.Count, engines.Max(b => b.FlameCells.Count()),
                    engines.Max(b => b.FlameCells.Select(c => Ahead(b, c)).DefaultIfEmpty(0).Max()),
                    burning.Count == 0 ? "" : "; " + string.Join(", ", burning.Take(3).Select(b => b + " burns " + site.Burnt(b).First()))));
        }

        /// <summary>How many cells beyond a block's front a cell is.</summary>
        static int Ahead(Block b, Vector3I c)
        {
            var front = b.ToGrid(Base6Directions.Direction.Forward);
            return Frame.Along(c, front) - b.Cells().Max(o => Frame.Along(o, front));
        }

        /// <summary>Builders mostly mirror their designs with the game's symmetry mode, so a block's twin should be as Mirror has it.</summary>
        static void Mirrors(Site site, Action<string> say)
        {
            var g = site.Grid;
            var best = Enumerable.Range(0, 3).Select(a => new Mirror(g, a)).OrderByDescending(m => m.Score).First();
            int twins = 0, same = 0, none = 0;
            var other = new Tally<string>();
            foreach (var b in site.Blocks.Where(b => b.Def != null && !(b.Extent == Vector3I.One && b.Subtype.EndsWith("ArmorBlock"))))
            {
                var image = site.Mirror(b, best.Axis, best.Plane);
                if (image == null)
                {
                    none++;
                    other.Add("none: " + b.Key);
                    continue;
                }
                if (!site.Cells.TryGetValue(image.Min, out var there) || there.Key != image.Key || there.Min != image.Min || there == b)
                    continue;
                twins++;
                if (there.Orientation.Equals(image.Orientation))
                    same++;
                else
                    other.Add(b.Key + " " + b.Orientation.Forward + "," + b.Orientation.Up + ": " + there.Orientation.Forward + "," + there.Orientation.Up + " not " + image.Orientation.Forward + "," + image.Orientation.Up);
            }
            say(string.Format("mirror: {0} at {1}; {2} of {3} twins turned as symmetry mode turns them, {4} blocks without an image{5}", "XYZ"[best.Axis], best.Plane, same, twins, none,
                other.Ranked.Any() ? "; " + string.Join(", ", other.Ranked.Take(4).Select(o => o.Value + " x " + o.Key)) : ""));
        }

        /// <summary>Changes undone leave the build and the site as they were.</summary>
        static void There(Site site, List<string> wrong)
        {
            var build = site.Build;
            int grid = site.Grid.Index;
            var blocks = site.Blocks.ToList();
            var groups = build.Groups[grid].ToList();
            foreach (var b in Some(blocks, 300))
            {
                site.Remove(b);
                if (b.Def != null)
                    site.Add(site.Like(b, b.Def, b.Min, b.Orientation), b);
            }
            int half = site.Mark / 2;
            site.Back(half);
            site.Back(0);
            if (!site.Blocks.SequenceEqual(blocks))
                wrong.Add("undone changes left other blocks");
            if (!build.Groups[grid].SequenceEqual(groups))
                wrong.Add("undone changes left other groups");
            var fresh = new Site(build, site.Grid);
            if (fresh.Cells.Count != site.Cells.Count || fresh.Cells.Any(c => !site.Cells.TryGetValue(c.Key, out var b) || b != c.Value))
                wrong.Add("undone changes left other cells");
            if (site.Cells.Keys.Concat(blocks.SelectMany(b => b.FlameCells)).Any(c => fresh.FlamesIn(c).Count != site.FlamesIn(c).Count))
                wrong.Add("undone changes left other flames");
        }

        /// <summary>Machines whose conveyors are taken away join their network again: through no room, letting no air out, every piece held.</summary>
        static void Ways(Site site, Design design, List<string> wrong, Action<string> say)
        {
            const int Most = 12, Cut = 4;
            var machines = Some(site.Blocks.Where(b => b.Def?.Ports.Count > 0 && !Router.IsPiece(b) && Beside(site, b).Any(Router.IsPiece)).ToList(), Most).Take(Most).ToList();
            if (machines.Count == 0)
                return;
            var rooms = new RoomSpace(site, design);
            var router = new Router(site, rooms, new Seal(site, rooms, design), design);
            var nets = new Networks(site.Blocks);
            var hull = design.Air.Envelope.Volume;
            var noWay = new List<string>();
            int joined = 0, cutAll = 0, laidAll = 0, plating = 0, outside = 0;
            var watch = System.Diagnostics.Stopwatch.StartNew();
            foreach (var b in machines)
            {
                int mark = site.Mark;
                var cut = new List<Block>();
                var from = new List<Block> { b };
                for (int i = 0; i < Cut && from.Count > 0; i++)
                {
                    from = from.SelectMany(o => Beside(site, o)).Where(Router.IsPiece).Distinct().Where(o => !cut.Contains(o)).ToList();
                    cut.AddRange(from);
                }
                foreach (var c in cut)
                    site.Remove(c);
                var held = Held(site, rooms);
                var others = new HashSet<Block>(nets.Of.Where(o => o.Value == nets.Of[b] && o.Key != b && !cut.Contains(o.Key)).Select(o => o.Key));
                var armour = site.Cells.Where(c => Shell.IsArmour(c.Value)).Select(c => c.Key).Set();
                var laid = others.Count == 0 ? new List<Block>() : router.Connect(b, others.Contains);
                if (laid != null)
                {
                    joined++;
                    cutAll += cut.Count;
                    laidAll += laid.Count;
                    plating += laid.Count(o => armour.Contains(o.Min));
                    outside += laid.Count(o => !hull.Contains(o.Min));
                    var now = new Networks(site.Blocks);
                    if (others.Count > 0 && !others.Any(o => now.Of[b] == now.Of[o]))
                        wrong.Add(b + " isn't joined by " + laid.Count + " pieces");
                    foreach (var o in laid.Where(o => rooms.Kept.Contains(o.Min) || !site.Holds(o)))
                        wrong.Add(o + (site.Holds(o) ? " stands in a room" : " is held by nothing"));
                    int lost = held.Except(Held(site, rooms)).Count(c => !site.Cells.ContainsKey(c));
                    if (lost > 0)
                        wrong.Add(lost + " cells of a room's air lost joining " + b);
                }
                else if (noWay.Count < 3)
                    noWay.Add(b + " (cut " + string.Join(", ", cut.Select(c => c.Min)) + ")");
                site.Back(mark);
            }
            say(string.Format("ways: {0} of {1} machines joined again, {2} pieces cut, {3} laid ({4} in plating, {5} outside); {6} ms{7}", joined, machines.Count, cutAll, laidAll, plating, outside, watch.ElapsedMilliseconds,
                noWay.Count > 0 ? "; no way for " + string.Join(", ", noWay) : ""));
        }

        static IEnumerable<Block> Beside(Site site, Block b)
        {
            foreach (var p in b.Ports)
            {
                var at = p.Cell.Next(p.Direction);
                if (site.Cells.TryGetValue(at, out var o) && o != b && o.Ports.Any(q => q.Cell == at && q.Direction == Base6Directions.GetFlippedDirection(p.Direction)))
                    yield return o;
            }
        }

        /// <summary>The rooms' cells the air outside doesn't reach.</summary>
        static HashSet<Vector3I> Held(Site site, RoomSpace rooms)
        {
            Vector3I low = site.Grid.Min - 1, high = site.Grid.Max + 1;
            var space = Cells.Reach(low, c => c.IsInsideInclusiveEnd(low, high) && !Air.IsSolid(site.Cells, c), (c, d) => Air.Passes(site.Cells, c, d));
            return rooms.Open.Where(c => !space.Contains(c)).Set();
        }

        /// <summary>Blocks taken out and put back as copies read back as they were, but for their ids and what only the old block had.</summary>
        static void Copies(Model model, string folder, List<string> wrong, Action<string> say)
        {
            var build = new Build(model);
            var site = new Site(build, model.Main);
            var swapped = Some(site.Blocks.Where(b => b.Def != null && site.Cells[b.Min] == b).ToList(), 300);
            foreach (var b in swapped)
            {
                var copy = site.Like(b, b.Def, b.Min, b.Orientation);
                site.Add(copy, b);
                site.Remove(b);
            }
            var c = new Comparison(model, Model.Read(build.Save(folder)));
            say(string.Format("copies: {0} blocks put back as copies; {1}", swapped.Count, string.Join(", ", c.Differences.GroupBy(d => d.What).OrderByDescending(g => g.Count()).Take(12).Select(g => g.Count() + " x " + g.Key + (g.Key == "EntityId" ? "" : " (" + g.First() + ")")))));
            foreach (var d in c.Differences.Where(d => d.What == "missing" || d.What == "extra" || d.What.StartsWith("BlockOrientation")))
                wrong.Add(d.ToString());
            var ids = new HashSet<long>();
            foreach (var b in build.Blocks.Where(b => b.AsSaved.EntityId != 0 && !ids.Add(b.AsSaved.EntityId)))
                if (model.Blocks.Count(o => o.AsSaved.EntityId == b.AsSaved.EntityId) < 2)
                    wrong.Add(b + " shares its id");
        }

        static List<Block> Some(List<Block> blocks, int most) => blocks.Where((b, i) => i % Math.Max(1, blocks.Count / most) == 0).ToList();
    }
}
