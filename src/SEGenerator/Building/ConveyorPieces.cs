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
    /// What the conveyors a build lays are made of, by where each piece runs: the design's own pieces (source), full junctions, reinforced
    /// tubes, or the heavy industry pipes, which show what's in them, hold no air and so never stand in the hull or beside a room.
    /// </summary>
    public sealed class PieceSets
    {
        const string Source = "source", Junction = "junction", Industrial = "industrial", Bare = "bare";
        // each set's straight, bend, T, cross and junction; without one, a full junction stands there
        static readonly Dictionary<(string set, bool large), string[]> s_sets = new Dictionary<(string, bool), string[]>
        {
            [(Bare, true)] = new[] { "ConveyorConnector/ConveyorTube", "ConveyorConnector/ConveyorTubeCurved", "Conveyor/ConveyorTubeT", null, null },
            [(Bare, false)] = new[] { "ConveyorConnector/ConveyorTubeSmall", "ConveyorConnector/ConveyorTubeSmallCurved", "Conveyor/ConveyorTubeSmallT", null, null },
            [("reinforced", true)] = new[] { "ConveyorConnector/ConveyorTubeDuct", "ConveyorConnector/ConveyorTubeDuctCurved", "Conveyor/ConveyorTubeDuctT", null, null },
            [("reinforced", false)] = new[] { "ConveyorConnector/ConveyorTubeDuctSmall", "ConveyorConnector/ConveyorTubeDuctSmallCurved", "Conveyor/ConveyorTubeDuctSmallT", null, null },
            [(Industrial, true)] = new[]
            {
                "ConveyorConnector/LargeBlockConveyorPipeSeamless", "ConveyorConnector/LargeBlockConveyorPipeCorner", "Conveyor/LargeBlockConveyorPipeT", "Conveyor/LargeBlockConveyorPipeIntersection",
                "Conveyor/LargeBlockConveyorPipeJunction",
            },
        };
        static readonly string[] s_names = { Source, Junction, "reinforced", Industrial };

        readonly Dictionary<Router.Run, string> m_sets = new Dictionary<Router.Run, string>();

        /// <param name="said">SET for all of them, or WHERE=SET[,WHERE=SET]: hull, inside, outside.</param>
        public void Set(string said)
        {
            UserError Wrong(string why) => new UserError("--conveyor-pieces takes " + string.Join(", ", s_names) + ", or hull=, inside=, outside= and room= one of them" + why + ", not \"" + said + "\"");
            foreach (var part in said.ToLowerInvariant().Split(','))
            {
                var words = part.Split('=');
                string set = words[words.Length - 1];
                var where = words.Length == 1 ? Enum.GetValues(typeof(Router.Run)).Cast<Router.Run>().ToList() : Enum.TryParse(words[0], true, out Router.Run run) && !char.IsDigit(words[0].FirstOrDefault()) ? new List<Router.Run> { run } : null;
                if (words.Length > 2 || where == null || !s_names.Contains(set))
                    throw Wrong("");
                if (set == Industrial && where.Contains(Router.Run.Hull))
                    throw Wrong(" (industrial pipes hold no air, so inside= or outside= only)");
                foreach (var w in where)
                    m_sets[w] = set;
            }
        }

        internal string For(Router.Run run) => m_sets.TryGetValue(run, out var set) ? set : Source;
        internal static bool IsExposed(string set) => set == Industrial;

        /// <summary>A set's piece for the ports used; null for the full junction.</summary>
        internal static BlockDef Piece(string set, bool large, IReadOnlyCollection<Direction> ports)
        {
            if (!s_sets.TryGetValue((set, large), out var pieces))
                return null;
            int through = ports.Count(d => ports.Contains(Base6Directions.GetFlippedDirection(d)));
            int shape = ports.Count == 2 ? through == 2 ? 0 : 1 : ports.Count == 3 && through == 2 ? 2 : ports.Count == 4 && through == 4 ? 3 : 4;
            return pieces[shape] == null ? null : BlockDef.Find(pieces[shape]);
        }

        /// <summary>The piece for the ports used of the set another is of; null for the full junction, or where it's of none.</summary>
        internal static BlockDef Like(BlockDef piece, bool large, IReadOnlyCollection<Direction> ports)
        {
            var set = s_sets.Where(s => s.Key.large == large && s.Value.Contains(piece.Key)).Select(s => s.Key.set).FirstOrDefault();
            return set == null ? null : Piece(set, large, ports);
        }

        /// <summary>Why a set can't be used on a grid by a build that may use some DLCs; null when it can.</summary>
        internal static string Lacks(string set, bool large, Func<BlockDef, bool> allowed)
        {
            if (set == Source || set == Junction)
                return null;
            if (!s_sets.TryGetValue((set, large), out var pieces))
                return "has no pieces for a " + (large ? "large" : "small") + " grid";
            var locked = pieces.Where(p => p != null).Select(BlockDef.Find).Where(p => !allowed(p)).SelectMany(p => p.Game.DLCs).Distinct().ToList();
            return locked.Count == 0 ? null : "needs " + string.Join(", ", locked) + ", which --dlcs leaves out";
        }
    }

    public sealed partial class Router
    {
        /// <summary>
        /// Looks over every piece laid once all of them are: each takes its set's piece for the ports it uses, turned so that its armour looks
        /// out, as its mirrored twin is where that's as good. One whose open sides would show, or let air through, becomes a full junction.
        /// What would part the conveyors, leave something loose, let a room's air out or take people's way stays as it was.
        /// </summary>
        /// <returns>What was changed and couldn't be, each in a line.</returns>
        internal (string done, List<string> warnings) Dress(PieceSets sets, Func<BlockDef, bool> allowed, (int axis, double plane)? mirror, Func<Block, Block, bool> keeps)
        {
            bool large = m_site.Grid.Large;
            var warnings = new List<string>();
            var use = new Dictionary<Run, string>();
            foreach (Run run in Enum.GetValues(typeof(Run)))
            {
                string set = sets.For(run), lacks = PieceSets.Lacks(set, large, allowed);
                use[run] = lacks == null ? set : "source";
                if (lacks != null)
                    warnings.Add("--conveyor-pieces " + run.ToString().ToLowerInvariant() + "=" + set + ": the set " + lacks + "; the design's own pieces stay");
            }
            var changed = new Tally<string>();
            var nets = new Networks(m_site.Blocks);
            foreach (var old in m_laid.OrderBy(b => b.Min.X).ThenBy(b => b.Min.Y).ThenBy(b => b.Min.Z).ToList())
            {
                if (!m_site.Cells.TryGetValue(old.Min, out var there) || there != old)
                    continue;
                var has = old.Ports.Select(p => p.Direction).Distinct().ToList();
                var used = has.Where(d => m_site.Cells.TryGetValue(old.Min.Next(d), out var o) && o.Ports.Any(p => p.Cell == old.Min.Next(d) && p.Direction == Base6Directions.GetFlippedDirection(d))).ToList();
                if (used.Count < 2)
                    continue;
                var run = RunOf(old.Min);
                bool besideRoom = Cells.Around.Any(d => !used.Contains(d) && m_rooms.Kept.Contains(old.Min.Next(d)));
                string set = use[besideRoom && run != Run.Room ? Run.Hull : run];          // (it bounds the room, as the hull does)
                var options = new List<Block>();
                if (set == "source")
                {
                    if (!Cells.Around.Any(d => old.Seals(old.Min, d)))
                        continue;                                       // (a bare tube or pipe: the design shows them)
                    options.AddRange(Poses(old.Def, has).Select(pose => At(old.Def, pose)).Where(b => b.Ports.Select(p => p.Direction).All(has.Contains)));
                }
                else if (PieceSets.Piece(set, large, used) is BlockDef piece && (PieceSets.IsExposed(set) || (piece = m_prefer(piece)).Ports.Count < 6))
                    options.AddRange(Poses(piece, used).Select(pose => At(piece, pose)).Where(b => PieceSets.IsExposed(set) || !OpensInside(b, used)));
                var twin = mirror is (int axis, double plane) ? Twin(old, axis, plane) : null;
                var best = options.OrderByDescending(b => PieceSets.IsExposed(set) ? 0 : Shows(b, used)).ThenByDescending(b => twin != null && b.Def == twin.Def && b.Orientation.Equals(twin.Orientation) ? 1 : 0)
                    .ThenByDescending(b => b.Def == old.Def && b.Orientation.Equals(old.Orientation) ? 1 : 0).ToList();
                if (!PieceSets.IsExposed(set))
                {
                    best.RemoveAll(b => ShowsOpen(b, used));
                    best.Add(At(m_junction, MyBlockOrientation.Identity));
                }
                foreach (var b in best)
                {
                    if (b.Def == old.Def && (b.Orientation.Equals(old.Orientation) || b.Def == m_junction))
                        break;                                          // (as it stands)
                    if (Strands(b, new HashSet<Vector3I>(Vector3I.Comparer)) || JoinsOther(b, used, nets, o => nets.Of[o] == nets.Of[old]))
                        continue;
                    int mark = m_site.Mark;
                    Swap(old, b);
                    if (m_site.Holds(b) && m_seal.Holds(new[] { b.Min }) && keeps(b, old))
                    {
                        changed.Add(b.Def == old.Def ? "turned" : "now " + b.Subtype);
                        nets = new Networks(m_site.Blocks);             // (its ports may face the next one's)
                        break;
                    }
                    m_site.Back(mark);
                }

                Block At(BlockDef def, MyBlockOrientation pose) => m_site.Like(old, def, old.Min, pose, plain: true);
            }
            return (changed.Ranked.Any() ? "conveyor pieces: " + string.Join(", ", changed.Ranked.Select(c => c.Value + " " + c.Key)) : null, warnings);
        }

        Block Twin(Block b, int axis, double plane)
        {
            var min = b.Min;
            min[axis] = (int)Math.Round(2 * plane) - min[axis];
            return min != b.Min && m_site.Cells.TryGetValue(min, out var t) && m_laid.Contains(t) ? m_site.Mirror(t, axis, plane) : null;
        }

        /// <summary>Whether a side of a piece that has no port in use is open to air inside the hull.</summary>
        bool OpensInside(Block b, IReadOnlyCollection<Direction> used) => Cells.Around.Any(d => !used.Contains(d) && !b.Seals(b.Min, d) && m_site.IsFree(b.Min.Next(d)) && m_hull.Contains(b.Min.Next(d)));

        /// <summary>Whether one looks out of the hull, or at a piece of it that doesn't cover the side.</summary>
        bool ShowsOpen(Block b, IReadOnlyCollection<Direction> used) => Cells.Around.Any(d =>
        {
            var c = b.Min.Next(d);
            return !used.Contains(d) && !b.Seals(b.Min, d) && (IsOpenOutside(c)
                || m_site.Cells.TryGetValue(c, out var o) && m_site.Build.StageOf(o) == Stage.Skin && !o.Seals(c, Base6Directions.GetFlippedDirection(d)));
        });
    }
}
