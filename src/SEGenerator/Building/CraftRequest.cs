using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Sandbox.Common.ObjectBuilders;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRage.Game;

namespace SEGenerator.Building
{
    /// <summary>Which of the craft docked to a design stay, and what they're called: each by its grid's number.</summary>
    public sealed class CraftRequest
    {
        /// <summary>How many stay, the biggest; null: all.</summary>
        public int? Most { get; private set; }
        readonly HashSet<int> m_gone = new HashSet<int>();
        readonly Dictionary<int, string> m_names = new Dictionary<int, string>();

        public bool Any => Most != null || m_gone.Count > 0 || m_names.Count > 0;

        static int Number(string said, string option) => int.TryParse(said, NumberStyles.None, CultureInfo.InvariantCulture, out int n) ? n : throw new UserError(option + ", not \"" + said + "\"");

        public void Keep(string said) => Most = Number(said, "--ships takes how many docked craft stay");
        public void Remove(string said) => m_gone.Add(Number(said, "--remove-ship takes a docked craft's grid number"));
        /// <param name="said">GRID=NAME.</param>
        public void Name(string said)
        {
            int at = said.IndexOf('=');
            if (at < 0 || said.Substring(at + 1).Trim() == "")
                throw new UserError("--ship-name takes GRID=NAME, not \"" + said + "\"");
            m_names[Number(said.Substring(0, at), "--ship-name takes GRID=NAME, a docked craft's grid number")] = said.Substring(at + 1).Trim();
        }

        /// <summary>
        /// The design with only the craft that stay. A grid of one that goes stays as its number, with no block on it: what's said of the others by
        /// number holds, and it isn't written. What was locked to one is let go.
        /// </summary>
        internal Model Of(Model source, List<string> notes)
        {
            var craft = source.Grids.Where(g => g.Parent == null && g != source.Main && g.Blocks.Count > 0).OrderByDescending(g => g.TreeBlocks).ThenBy(g => g.Index).ToList();
            string All() => craft.Count == 0 ? "it has none" : "it has " + string.Join(", ", craft.OrderBy(g => g.Index).Select(g => g.Index + " (" + g.Name + ")"));
            var unknown = m_gone.Concat(m_names.Keys).Where(i => craft.All(g => g.Index != i)).Distinct().ToList();
            if (unknown.Count > 0)
                throw new UserError("no docked craft of the design is grid " + string.Join(" or ", unknown) + ": " + All());
            var gone = craft.Where(g => m_gone.Contains(g.Index)).ToList();
            gone.AddRange(craft.Except(gone).Skip(Most ?? int.MaxValue).ToList());

            var build = new Build(source);
            var grids = new HashSet<Grid>(gone.SelectMany(g => g.Tree));
            var ids = new HashSet<long>(grids.SelectMany(g => g.Blocks.Select(b => b.Data.EntityId).Append(g.Data.EntityId)).Where(i => i != 0));
            foreach (var g in source.Grids)
            {
                if (grids.Contains(g))
                {
                    build.Grids[g.Index].Clear();
                    build.Groups[g.Index].Clear();
                    continue;
                }
                var blocks = build.Grids[g.Index];
                for (int i = 0; i < blocks.Count; i++)
                    if (LetGo(blocks[i].Data, ids) is MyObjectBuilder_CubeBlock free)
                        blocks[i] = new Block(g, free) { Hand = blocks[i].Hand, Origin = blocks[i].Origin ?? blocks[i] };
            }
            foreach (var n in m_names.Where(n => gone.All(g => g.Index != n.Key)))
                build.Names[n.Key] = n.Value;
            if (gone.Count > 0)
            {
                notes.Add("docked craft: " + string.Join(", ", gone.Select(g => g.Index + " (" + g.Name + ")")) + " taken away, " + (craft.Count - gone.Count) + " stay");
                int named = build.Blocks.Count(b => Automation.Items(b.Data).OfType<MyObjectBuilder_ToolbarItemTerminalBlock>().Any(i => ids.Contains(i.BlockEntityId)));
                if (named > 0)
                    notes.Add("warning: the toolbars of " + named + (named == 1 ? " block name" : " blocks name") + " parts of the craft taken away: those slots do nothing now");
            }
            if (build.Names.Count > 0)
                notes.Add("docked craft renamed: " + string.Join(", ", build.Names.OrderBy(n => n.Key).Select(n => n.Key + " (" + source.Grids[n.Key].Name + ") is " + n.Value)));
            return Model.Of(build);
        }

        /// <summary>A block without its lock on something that's gone; null for one that has none.</summary>
        static MyObjectBuilder_CubeBlock LetGo(MyObjectBuilder_CubeBlock data, HashSet<long> gone)
        {
            if (data is MyObjectBuilder_ShipConnector dock && gone.Contains(dock.ConnectedEntityId))
            {
                var free = Build.Copy(dock);
                (free.Connected, free.ConnectedEntityId, free.MasterToSlaveTransform, free.MasterToSlaveGrid, free.IsMaster) = (false, 0, null, null, null);
                return free;
            }
            if (data is MyObjectBuilder_LandingGear gear && gear.AttachedEntityId is long to && gone.Contains(to))
            {
                var free = Build.Copy(gear);
                (free.AttachedEntityId, free.MasterToSlave, free.GearPivotPosition, free.OtherPivot, free.LockMode) = (null, null, null, null, default);
                return free;
            }
            return null;
        }
    }
}
