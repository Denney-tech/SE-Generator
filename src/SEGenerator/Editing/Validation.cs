using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using SEGenerator.Building;
using VRageMath;

namespace SEGenerator.Editing
{
    /// <summary>
    /// A design changed by hand against what it was made from: whether its rooms hold air, its machines are on the conveyors and people come where they
    /// did. A hole a block left is closed again, and a machine cut off is joined again: the repairs, as edits.
    /// </summary>
    sealed class Validation
    {
        public enum State { Ok, Fixed, Problem }

        public sealed class Check
        {
            public string Name, Detail;
            public State State;
        }

        public readonly List<Check> Checks = new List<Check>();
        public readonly List<Edit> Repairs = new List<Edit>();

        readonly Design m_was;
        readonly Model m_edited;
        Model m_now;

        /// <param name="was">What it was made from.</param>
        /// <param name="source">What it's made from now, for what was put in place by hand.</param>
        public Validation(Design was, string source, Model edited)
        {
            (m_was, m_edited, m_now) = (was, edited, edited);
            m_source = source;
            CloseHoles();
            JoinAgain();
            var now = Now = new Design(m_now);
            var cut = Trial.CutOff(was, now);
            var unused = was.Walk.Uses.Where(u => !double.IsInfinity(u.Value)).Select(u => u.Key).Where(b => The(b, now.Model) is Block o && now.Walk.Uses.TryGetValue(o, out double away) && double.IsInfinity(away)).ToList();
            Say("pathing", cut.Count + unused.Count == 0 ? State.Ok : State.Problem, cut.Count + unused.Count == 0 ? "people come to all they did (" + Many(now.Walk.Reached.Count, "cell") + ", " + Many(now.Walk.Uses.Count(u => !double.IsInfinity(u.Value)), "block") + " used in person)"
                : string.Join("; ", new[] { cut.Count == 0 ? null : Many(cut.Count, "cell") + " people walked in " + (cut.Count == 1 ? "is" : "are") + " cut off, one at " + cut[0], unused.Count == 0 ? null : Some(unused) + " can't be used any more" }.Where(s => s != null))
                    + ": a block put there by hand may stand in a way or a doorway (undo it, or move it)");
        }

        readonly string m_source;
        /// <summary>The design with its repairs.</summary>
        public Design Now { get; }

        void Say(string name, State state, string detail) => Checks.Add(new Check { Name = name, State = state, Detail = detail });

        static string Many(int n, string what) => n + " " + what + (n == 1 ? "" : "s");
        static string Some(IReadOnlyList<Block> blocks) => string.Join(", ", blocks.Take(4).Select(b => b.OwnName ?? b.ToString())) + (blocks.Count > 4 ? " and " + (blocks.Count - 4) + " more" : "");

        /// <summary>A block of the design it was made from as it is in another, or null.</summary>
        static Block The(Block b, Model model) => b.Data.EntityId != 0 && model.ById.TryGetValue(b.Data.EntityId, out var same) ? same : b.Grid.Index < model.Grids.Count && model.Grids[b.Grid.Index].Cells.TryGetValue(b.Min, out same) && same.Key == b.Key ? same : null;

        static Air AirOf(Model m) => new Air(m.Main, new Dictionary<Vector3I, Vector3I>(Vector3I.Comparer));

        /// <summary>Makes the edits that can be made, and goes on with the design they leave.</summary>
        void Repair(IEnumerable<Edit> edits)
        {
            var editor = Editor.Of(m_source, m_edited);
            foreach (var e in Repairs)
                editor.Try(e);
            // (a piece may hang on one that comes after it)
            var left = edits.ToList();
            while (left.RemoveAll(e =>
            {
                if (editor.Try(e) != null)
                    return false;
                Repairs.Add(e);
                return true;
            }) > 0) ;
            m_now = editor.Result;
        }

        /// <summary>Puts back, where a room that held air lets it out, what a block that went kept out.</summary>
        void CloseHoles()
        {
            var was = m_was.Air;
            var before = was.Grid.Cells;
            Air now = AirOf(m_now);
            List<Room> Leaking(Air air) => was.Rooms.Where(r => r.Sealed && r.Cells.Any(air.Space.Contains)).ToList();
            var leaking = Leaking(now);
            if (leaking.Count == 0)
            {
                Say("air", State.Ok, "the rooms hold air as before");
                return;
            }
            // the air that gets out of them, up to where the outside air came before
            var cells = m_now.Main.Cells;
            var reached = leaking.SelectMany(r => r.Cells).Where(c => !Air.IsSolid(cells, c)).Set();
            var todo = new Queue<Vector3I>(reached);
            var holes = new HashSet<Vector3I>(Vector3I.Comparer);
            while (todo.Count > 0)
            {
                var c = todo.Dequeue();
                foreach (var d in Cells.Around.Where(d => now.Passes(c, d)))
                {
                    var next = c.Next(d);
                    if (was.Space.Contains(next) || !next.IsInsideInclusiveEnd(m_now.Main.Min, m_now.Main.Max))
                    {
                        // (the outside air came into a slope's own cell already)
                        foreach (var gone in new[] { next, c }.Where(g => before.ContainsKey(g) && !cells.ContainsKey(g)).Take(1))
                            holes.Add(gone);
                    }
                    else if (!Air.IsSolid(cells, next) && reached.Add(next))
                        todo.Enqueue(next);
                }
            }
            var plain = m_was.Model.Main.Blocks.Where(b => b.Extent == Vector3I.One && b.Airtight == true && Shell.IsArmour(b)).GroupBy(b => b.Key).OrderByDescending(g => g.Count()).FirstOrDefault()?.First();
            int grid = m_now.Main.Index, made = Repairs.Count;
            Repair(holes.Sorted().Select(c => (c, block: before[c].Extent == Vector3I.One ? before[c] : plain)).Where(h => h.block?.Def != null)
                .Select(h => Edit.ToAdd(grid, h.block.Key, h.c, h.block.Orientation, h.c.Neighbours().Where(cells.ContainsKey).Select(n => (Vector3I?)cells[n].Min).FirstOrDefault())));
            made = Repairs.Count - made;
            int open = Leaking(AirOf(m_now)).Count;
            Say("air", open == 0 ? State.Fixed : State.Problem, Many(leaking.Count, "room") + " that held air let" + (leaking.Count == 1 ? "s" : "") + " it out" + (made == 0 ? "" : ": " + Many(made, "hole") + " closed with what was there")
                + (open == 0 ? "" : (made == 0 ? ", and no block that went left the hole" : ", and " + open + " still do" + (open == 1 ? "es" : "")) + ": undo the edit, or close it by hand"));
        }

        /// <summary>The blocks of the network most machines are on, of all grids.</summary>
        static HashSet<Block> MainNetwork(Model m) => new HashSet<Block>(new Conveyors(m).Networks.OrderByDescending(n => n.Blocks.Count(b => !Router.IsPiece(b))).ThenByDescending(n => n.Blocks.Count).FirstOrDefault()?.Blocks ?? new Block[0]);

        /// <summary>Joins the machines that fell off the main network to it again.</summary>
        void JoinAgain()
        {
            var was = MainNetwork(m_was.Model);
            List<Block> Lost()
            {
                var main = MainNetwork(m_now);
                return was.Where(b => !Router.IsPiece(b)).Select(b => The(b, m_now)).Where(b => b != null && b.Ports.Any() && !main.Contains(b)).Distinct().ToList();
            }
            var lost = Lost();
            if (lost.Count == 0)
            {
                Say("conveyors", State.Ok, "every machine on the main network is on it still");
                return;
            }
            var before = new HashSet<Block>(m_now.Main.Blocks);
            var design = new Design(m_now);
            HandWork.Mark(m_now, m_source);
            var site = new Site(new Build(m_now), m_now.Main);
            var rooms = new RoomSpace(site, design);
            var router = new Router(site, rooms, new Seal(site, rooms, design), design);
            var net = MainNetwork(m_now);
            foreach (var b in lost.Where(b => b.Grid == m_now.Main))
                router.Connect(b, net.Contains);
            var now = new HashSet<Block>(site.Blocks);
            int grid = m_now.Main.Index;
            var removed = before.Where(b => !now.Contains(b)).Select(b => Edit.ToRemove(grid, b.Min)).ToList();
            var added = site.Blocks.Where(b => !before.Contains(b)).ToList();
            Block Like(Block b) => m_now.Main.Blocks.FirstOrDefault(o => now.Contains(o) && o.Data.SkinSubtypeId == b.Data.SkinSubtypeId && ((Vector3)o.Data.ColorMaskHSV).Equals((Vector3)b.Data.ColorMaskHSV));
            Repair(removed.Concat(added.Select(b => Edit.ToAdd(grid, b.Key, b.Min, b.Orientation, Like(b)?.Min))));
            var still = Lost();
            Say("conveyors", still.Count == 0 ? State.Fixed : State.Problem, Many(lost.Count, "machine") + " fell off the main network: " + (lost.Count - still.Count) + " back on it with " + Many(added.Count, "conveyor piece") + (still.Count == 0 ? "" : "; no way for " + Some(still)));
        }

        const string Largest = "blocks on the largest network";

        /// <summary>What it keeps of the design all of it began from: its rooms, their air, what people use, its networks.</summary>
        public void Against(Design source)
        {
            (string what, int count)[] Facts(Design d)
            {
                var working = d.Conveyors.Networks.Where(n => n.Blocks.Any(b => !Router.IsPiece(b))).ToList();
                return new[] { ("rooms people come to", d.Air.Rooms.Count(r => d.Walk.ShareOf(r) > 0)), ("rooms that hold air", d.Air.Rooms.Count(r => r.Sealed && d.Walk.ShareOf(r) > 0)), ("blocks used in person", d.Walk.Uses.Count(u => !double.IsInfinity(u.Value))),
                    ("networks with machines", working.Count), (Largest, working.Select(n => n.Blocks.Count).DefaultIfEmpty(0).Max()) };
            }
            var fewer = Facts(source).Zip(Facts(Now), (a, b) => (a.what, was: a.count, now: b.count)).Where(f => f.now < (f.what == Largest ? 0.9 * f.was : f.was)).ToList();       // (that one may lose a few)
            Say("against the source", fewer.Count == 0 ? State.Ok : State.Problem, fewer.Count == 0 ? "its rooms, ways and conveyors are the source's, or more" : "fewer than in the source: " + string.Join("; ", fewer.Select(f => f.what + " " + f.now + ", were " + f.was)));
        }
    }
}
