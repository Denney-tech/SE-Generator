using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Definitions;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>The upgrade modules asked for: for a kind of machine, which modules go on its free upgrade ports, and in what shares.</summary>
    public sealed class UpgradeRequest
    {
        // each module by the upgrade the game knows it by
        static readonly Dictionary<string, string> s_types = new Dictionary<string, string> { ["productivity"] = "Productivity", ["effectiveness"] = "Effectiveness", ["energy"] = "PowerEfficiency" };
        static readonly string[] s_kinds = { "refineries", "assemblers", "all" };

        readonly Dictionary<string, List<(string module, int share)>> m_mixes = new Dictionary<string, List<(string, int)>>();

        public bool Any => m_mixes.Count > 0;

        /// <param name="said">KIND=MODULE[:SHARE][+MODULE[:SHARE]]</param>
        public void Set(string said)
        {
            var words = said.ToLowerInvariant().Split('=');
            var mix = new List<(string, int)>();
            foreach (var part in words.Last().Split('+'))
            {
                var m = part.Split(':');
                int share = 1;
                if (words.Length != 2 || !s_kinds.Contains(words[0]) || m.Length > 2 || !s_types.ContainsKey(m[0]) || m.Length == 2 && !(int.TryParse(m[1], out share) && share > 0) || mix.Any(x => x.Item1 == m[0]))
                    throw new UserError("--upgrades takes KIND=MODULE[:SHARE][+...], a kind one of " + string.Join(", ", s_kinds) + ", a module one of " + string.Join(", ", s_types.Keys) + ", not \"" + said + "\"");
                mix.Add((m[0], share));
            }
            m_mixes[words[0]] = mix;
        }

        internal IReadOnlyList<(string module, int share)> For(string kind) => m_mixes.TryGetValue(kind, out var mix) || m_mixes.TryGetValue("all", out mix) ? mix : null;

        /// <summary>The game's module of a sort for a grid's size; the game's own before a mod's.</summary>
        internal static BlockDef Module(string module, bool large) => MyDefinitionManager.Static.GetAllDefinitions().OfType<MyUpgradeModuleDefinition>()
            .Where(d => d.Public && d.CubeSize == (large ? VRage.Game.MyCubeSize.Large : VRage.Game.MyCubeSize.Small) && d.Upgrades?.Length == 1 && d.Upgrades[0].UpgradeType == s_types[module])
            .OrderBy(d => d.Context?.IsBaseGame == false ? 1 : 0).ThenBy(d => d.DLCs?.Length ?? 0).ThenBy(d => d.Id.SubtypeName, StringComparer.Ordinal).Select(BlockDef.Of).FirstOrDefault();

        /// <summary>The modules in turn, each as often as its share says.</summary>
        internal static IEnumerable<string> Deal(IReadOnlyList<(string module, int share)> mix)
        {
            double all = mix.Sum(m => (double)m.share);
            var dealt = mix.ToDictionary(m => m.module, m => 0);
            for (int n = 0; ; n++)
            {
                string next = mix.OrderByDescending(m => m.share / all - dealt[m.module] / Math.Max(1.0, n)).First().module;
                dealt[next]++;
                yield return next;
            }
        }
    }

    public sealed partial class Targets
    {
        /// <summary>Puts modules on the machines' free upgrade ports: every port of a module meets one of the machine's, or it isn't placed.</summary>
        void Upgrade()
        {
            if (!m_request.Upgrades.Any)
                return;
            var placed = new Tally<string>();
            int machines = 0, free = 0;
            foreach (var kind in Kind.All.Where(k => k.Name == "refineries" || k.Name == "assemblers"))
            {
                if (!(m_request.Upgrades.For(kind.Name) is IReadOnlyList<(string module, int share)> mix))
                    continue;
                var modules = new Dictionary<string, BlockDef>();
                foreach (var (name, _) in mix)
                {
                    var def = UpgradeRequest.Module(name, m_site.Grid.Large);
                    modules[name] = def == null ? null : m_request.Looks.Choose(def, m_main);
                    if (modules[name] == null)
                        Warnings.Add("--upgrades " + kind.Name + ": " + (def == null ? "the game has no " + name + " module for a " + (m_site.Grid.Large ? "large" : "small") + " grid" : "the " + name + " module needs a DLC the build may not use"));
                }
                mix = mix.Where(m => modules[m.module] != null).ToList();
                if (mix.Count == 0)
                    continue;
                foreach (var machine in m_site.Blocks.Where(b => kind.Of(b) > 0 && b.UpgradePorts.Any()).OrderBy(b => b.Min.X).ThenBy(b => b.Min.Y).ThenBy(b => b.Min.Z).ToList())
                {
                    machines++;
                    // where a module's own ports must be, looking back at the machine's
                    var open = machine.UpgradePorts.Select(p => (cell: p.Cell.Next(p.Direction), way: Base6Directions.GetFlippedDirection(p.Direction))).Where(p => m_site.IsFree(p.cell)).ToList();
                    foreach (string name in UpgradeRequest.Deal(mix))
                    {
                        var on = open.Count == 0 ? null : Module(machine, modules[name], open);
                        if (on == null)
                            break;
                        placed.Add(name);
                        open.RemoveAll(p => on.UpgradePorts.Any(q => q.Cell == p.cell && q.Direction == p.way));
                    }
                    free += open.Count;
                }
            }
            Notes.Add(machines == 0 ? "--upgrades: no machine of that kind has upgrade ports" : string.Format("upgrade modules: {0} on {1} machines; {2} open ports left", placed.Ranked.Any() ? string.Join(", ", placed.Ranked.Select(p => p.Value + " " + p.Key)) : "none", machines, free));
        }

        /// <summary>A module put on a machine's open ports; null where none fits.</summary>
        Block Module(Block machine, BlockDef module, IReadOnlyList<(Vector3I cell, Direction way)> open)
        {
            foreach (var (cell, way) in open)
                foreach (var f in Base6Directions.EnumDirections)
                    foreach (var u in Base6Directions.EnumDirections.Where(u => Frame.Square(u, f)))
                        foreach (var p in m_site.Like(machine, module, Vector3I.Zero, new MyBlockOrientation(f, u), plain: true).UpgradePorts.Where(p => p.Direction == way).ToList())
                        {
                            var b = m_site.Like(machine, module, cell - p.Cell, new MyBlockOrientation(f, u), plain: true);
                            if (!b.UpgradePorts.All(q => open.Any(o => o.cell == q.Cell && o.way == q.Direction)) || !b.Cells().All(m_site.IsFree) || IsBurnt(b))
                                continue;
                            int mark = m_site.Mark;
                            m_site.Add(b, machine);
                            if (m_site.Holds(b) && Passage?.Keeps(new[] { b }) != false)
                                return b;
                            m_site.Back(mark);
                        }
            return null;
        }
    }
}
