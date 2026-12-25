using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Building
{
    /// <summary>Which of a target's pieces come in mirrored pairs: by the kind of thing that's added, over the build's own mirroring.</summary>
    public sealed class MirrorRequest
    {
        public static readonly IReadOnlyList<string> Groups = new[] { "rooms", "sun", "thrust", "machinery", "mounts" };

        readonly Dictionary<string, bool> m_groups = new Dictionary<string, bool>();
        readonly Dictionary<int, (bool on, double? plane)> m_axes = new Dictionary<int, (bool, double?)>();

        /// <param name="said">GROUP=mirror|none</param>
        public void SetGroup(string said)
        {
            var words = said.ToLowerInvariant().Split('=');
            if (words.Length != 2 || !Groups.Contains(words[0]) || words[1] != "mirror" && words[1] != "none")
                throw new UserError("--symmetry takes GROUP=mirror|none, a group one of " + string.Join(", ", Groups) + ", not \"" + said + "\"");
            m_groups[words[0]] = words[1] == "mirror";
        }

        /// <param name="said">AXIS=on|off[@PLANE]</param>
        public void SetAxis(string said)
        {
            var words = said.ToLowerInvariant().Split('=', '@');
            double plane = 0;
            if (words.Length < 2 || words.Length > 3 || words[0].Length != 1 || "xyz".IndexOf(words[0][0]) < 0 || words[1] != "on" && words[1] != "off"
                || words.Length == 3 && !(double.TryParse(words[2], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out plane) && plane * 2 == Math.Round(plane * 2)))
                throw new UserError("--mirror takes AXIS=on|off[@PLANE], x, y or z of the main grid and a cell or half cell (x=off, x=on@4.5), not \"" + said + "\"");
            m_axes["xyz".IndexOf(words[0][0])] = (words[1] == "on", words.Length == 3 ? plane : (double?)null);
        }

        /// <summary>What was asked of a group; null for nothing.</summary>
        public bool? For(string group) => group != null && m_groups.TryGetValue(group, out bool mirrored) ? mirrored : (bool?)null;
        public bool? IsOn(int axis) => m_axes.TryGetValue(axis, out var a) ? a.on : (bool?)null;
        public double? PlaneOf(int axis) => m_axes.TryGetValue(axis, out var a) ? a.plane : null;
    }

    /// <summary>How much of a room's air stays clear over where people walk; the rest may be built in.</summary>
    public sealed class CeilingRequest
    {
        readonly Dictionary<string, int?> m_heights = new Dictionary<string, int?>();

        /// <param name="said">global=N or ZONE=N; source: as built</param>
        public void Set(string said)
        {
            int at = said.LastIndexOf('='), cells = 0;
            string height = said.Substring(at + 1).ToLowerInvariant();
            if (at < 1 || height != "source" && !(int.TryParse(height, System.Globalization.NumberStyles.None, System.Globalization.CultureInfo.InvariantCulture, out cells) && cells > 0))
                throw new UserError("--ceiling takes global=N or ZONE=N, cells kept over the walk, or source for as built, not \"" + said + "\"");
            m_heights[said.Substring(0, at).ToLowerInvariant()] = height == "source" ? (int?)null : cells;
        }

        /// <summary>The cells a zone keeps, by its name; null where every room stays as it was built.</summary>
        internal Func<string, int?> Of => m_heights.Values.All(h => h == null) ? (Func<string, int?>)null
            : zone => zone != null && (m_heights.TryGetValue(zone, out var h) || m_heights.TryGetValue(Zones.KindOf(zone), out h)) || m_heights.TryGetValue(Layered<string>.Global, out h) ? h : null;
    }

    public sealed partial class Targets
    {
        /// <summary>
        /// Deals a target's new pieces from the blocks asked for in turn, each where the piece it takes the place of stands, turned as people
        /// can use it. One that can't stand there leaves the piece as it is.
        /// </summary>
        void Deal(Kind kind, List<Block> added)
        {
            if (added.Count == 0 || !m_request.Mix.TryGetValue(kind.Name, out var keys))
                return;
            var defs = new List<BlockDef>();
            foreach (string key in keys)
            {
                var def = BlockDef.Find(key) ?? throw new UserError("--mix " + kind.Name + ": the game has no block " + key);
                string wrong = def.Game.CubeSize != added[0].Def.Game.CubeSize ? "is for the other size of grid" : !m_request.Looks.Allows(def.Game) ? "needs a DLC the build may not use" : null;
                if (wrong == null)
                    defs.Add(def);
                else
                    Warnings.Add("--mix " + kind.Name + ": " + key + " " + wrong);
            }
            if (defs.Count == 0)
                return;
            var dealt = new Tally<string>();
            var stay = new Tally<string>();
            for (int i = 0; i < added.Count; i++)
            {
                var def = defs[i % defs.Count];
                var b = def == added[i].Def ? added[i] : Instead(added[i], def, kind);
                if (b == null)
                {
                    stay.Add(def.Key);
                    b = added[i];
                }
                if (Unjoined.Remove(added[i]))
                    Unjoined.Add(b);
                added[i] = b;
                dealt.Add(b.Def.Key);
            }
            Notes.Add(string.Format("--mix {0}: {1}", kind.Name, string.Join(", ", dealt.Ranked.Select(d => d.Value + " " + d.Key))));
            foreach (var s in stay.Ranked)
                Warnings.Add(string.Format("--mix {0}: {1} places don't take {2}: it has another size, isn't one of them, or people couldn't use it there", kind.Name, s.Value, s.Key));
        }

        /// <summary>Another block for one just put in a room, in its cells; null where it can't stand there.</summary>
        Block Instead(Block was, BlockDef def, Kind kind)
        {
            var links = LinksOf(was).ToList();
            foreach (var pose in Upright(was))
            {
                if (Growth.Reach(def, pose) != was.Extent - 1)
                    continue;
                int mark = m_site.Mark;
                var held = Mounts.Of(was, m_site.Cells).ToList();
                var now = m_site.Like(was, def, was.Min, pose, plain: true);
                m_site.Add(now, was);
                m_site.Remove(was);
                if (kind.Of(now) > 0 && links.All(l => now.Ports.Any(p => p.Cell == l.cell && p.Direction == l.way)) && Exposed.Misses(def, now.Min, now.Max, false) != Exposure.Barred && !IsBurnt(now) && m_site.Holds(now) && m_site.StillTogether(held.Append(now))
                    && m_seal.Holds(now.Cells()) && Passage?.Keeps(new[] { now }, gone: new[] { was }, moved: true) != false && Passage?.IsUsable(now) != false)
                    return now;
                m_site.Back(mark);
            }
            return null;
        }
    }
}
