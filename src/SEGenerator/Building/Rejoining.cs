using System.Collections.Generic;
using System.Linq;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Building
{
    public sealed partial class Targets
    {
        /// <summary>
        /// Joins the conveyor networks again that lengthening the hull parted, or changing it by hand: a line at a time across the new section,
        /// where its two ends aren't on one network yet; then every part of a network that still has machines cut off. What finds no way is
        /// told of, as they work apart.
        /// </summary>
        void Rejoin()
        {
            if (m_stretched == null)
                return;
            var main = m_stretched.Source.Main;
            var before = new Networks(main.Blocks);
            var first = before.Of.Where(o => m_stretched.Now.ContainsKey(o.Key)).ToDictionary(o => m_stretched.Now[o.Key], o => o.Value);
            // the blocks whose neighbour went the other way, and how far
            var lines = new List<(Block from, Block to, int apart, bool kept)>();
            var parted = new HashSet<Block>();
            foreach (var p in before.At)
            {
                var next = p.Key.cell + Base6Directions.GetIntVector(p.Key.way);
                if (!before.At.TryGetValue((next, Base6Directions.GetFlippedDirection(p.Key.way)), out var o) || o == p.Value)
                    continue;
                if (!m_stretched.Now.TryGetValue(p.Value, out var from))
                    continue;
                if (!m_stretched.Now.TryGetValue(o, out var to))
                {
                    parted.Add(from);                       // (what it met is gone)
                    continue;
                }
                Vector3I went = from.Min - p.Value.Min, apart = to.Min - o.Min - went;
                if (apart != Vector3I.Zero)
                    lines.Add((from, to, apart.RectangularLength(), m_router.Filler.Contains(next + went)));
            }
            parted.UnionWith(lines.Select(l => l.from));
            int joined = 0, pieces = 0;
            foreach (var (from, to, apart, kept) in lines.OrderBy(l => l.kept ? 0 : 1))      // (those a way was kept for first)
            {
                var now = new Networks(m_site.Blocks);
                // (a way laid since may have made it a branch)
                Block Still(Block b) => now.Of.ContainsKey(b) ? b : m_site.Cells.TryGetValue(b.Min, out var there) && now.Of.ContainsKey(there) ? there : null;
                if (Still(from) is Block one && Still(to) is Block other && now.Of[one] != now.Of[other] && Joined(one, new HashSet<Block> { other }, first, ref pieces, apart + Detour))
                    joined++;
            }
            foreach (var net in first.GroupBy(o => o.Value).Select(g => g.Select(o => o.Key).ToList()).OrderByDescending(n => n.Count).ToList())
            {
                var failed = new HashSet<Block>();
                while (true)
                {
                    var now = new Networks(m_site.Blocks);
                    var parts = net.Where(now.Of.ContainsKey).GroupBy(b => now.Of[b]).Select(p => p.ToList()).Where(p => p.Any(b => !Router.IsPiece(b))).OrderByDescending(p => p.Count).ToList();
                    var part = parts.Skip(1).FirstOrDefault(p => !p.Any(failed.Contains));
                    if (part == null)
                        break;
                    var rest = new HashSet<Block>(parts.Where(p => p != part).SelectMany(p => p));
                    var ends = part.Where(parted.Contains).Concat(part.Where(b => !Router.IsPiece(b) && !parted.Contains(b))).Take(EndsTried).ToList();
                    if (ends.Any(b => Joined(b, rest, first, ref pieces)))
                        joined++;
                    else
                        failed.UnionWith(part);
                }
                if (failed.Count > 0)
                    Unmet.Add("conveyors: " + (m_stretched.IsLonger ? "the longer hull parts " : "the changes to the hull part ") + string.Join(", ", failed.Where(b => !Router.IsPiece(b)).Take(4)) + (failed.Count > 4 ? " and what's on their network" : "") + " from the rest, and there's no way to join them"
                        + (m_router.MaySwap ? "" : " (--stage networks=0.9 lets conveyors through plating)"));
            }
            if (joined > 0)
                Notes.Add("conveyors: " + joined + " parted lines joined again with " + pieces + " pieces");
        }

        const int EndsTried = 12, Detour = 2;

        /// <summary>Joins a block to others by a way that joins no networks the design keeps apart.</summary>
        bool Joined(Block b, HashSet<Block> to, Dictionary<Block, Block> first, ref int pieces, int? longest = null)
        {
            int mark = m_site.Mark;
            var way = m_router.Connect(b, to.Contains, longest);
            if (way == null)
                return false;
            var now = new Networks(m_site.Blocks);
            if (way.Where(now.Of.ContainsKey).Select(p => now.Of[p]).Distinct().Any(net => now.Of.Where(o => o.Value == net && first.ContainsKey(o.Key)).Select(o => first[o.Key]).Distinct().Skip(1).Any()))
            {
                m_site.Back(mark);
                return false;
            }
            pieces += way.Count;
            return true;
        }
    }
}
