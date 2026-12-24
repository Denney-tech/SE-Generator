using System.Collections.Generic;
using System.Linq;
using Sandbox.Common.ObjectBuilders;
using SEGenerator.Blueprints;
using VRage.Game;

namespace SEGenerator.Analysis
{
    /// <summary>What the design's automation acts on: the blocks its timers, sensors, buttons, seats ... name in their toolbars.</summary>
    public sealed class Automation
    {
        static readonly Dictionary<string, string> Kinds = new Dictionary<string, string> { ["SensorBlock"] = "sensor", ["TimerBlock"] = "timer",
            ["EventControllerBlock"] = "event controller", ["ButtonPanel"] = "buttons", ["Cockpit"] = "seat toolbar", ["RemoteControl"] = "remote control",
            ["MyProgrammableBlock"] = "script" };

        /// <summary>{source: what it acts on, in its slots' order}.</summary>
        public readonly Dictionary<Block, List<Block>> Targets = new Dictionary<Block, List<Block>>();
        /// <summary>{target: the blocks that act on it}.</summary>
        public readonly Dictionary<Block, List<Block>> ActedOn = new Dictionary<Block, List<Block>>();

        public Automation(Model model)
        {
            var groups = Groups(model);
            foreach (var b in model.Blocks.Where(b => Kinds.ContainsKey(b.Type)))
            {
                var items = Items(b.Data).ToList();
                if (items.Count == 0)
                    continue;
                var on = Targets[b] = items.SelectMany(i => Of(i, groups[b.Grid], model)).ToList();
                foreach (var t in on)
                {
                    if (!ActedOn.TryGetValue(t, out var by))
                        ActedOn[t] = by = new List<Block>();
                    by.Add(b);
                }
            }
        }

        /// <summary>What kinds of automation act on a block.</summary>
        public IEnumerable<string> KindsOn(Block target) => ActedOn.TryGetValue(target, out var by) ? by.Select(b => Kinds[b.Type]).Distinct() : Enumerable.Empty<string>();

        public static string KindOf(Block source) => Kinds[source.Type];

        /// <summary>
        /// {grid: the block groups its terminal shows, by name}. One that spans grids is saved in parts, one on each. Grids share a terminal
        /// when joints or locked connectors link them (not one that trades), so another craft's group of the same name is its own.
        /// </summary>
        public static Dictionary<Grid, Dictionary<string, List<Block>>> Groups(Model model)
        {
            var first = model.Grids.ToDictionary(g => g, g => g);
            Grid Root(Grid g) => first[g] == g ? g : first[g] = Root(first[g]);
            foreach (var b in model.Blocks)
            {
                var connector = b.Data as MyObjectBuilder_ShipConnector;
                long? to = connector?.MasterToSlaveTransform != null && !connector.TradingEnabled ? connector.ConnectedEntityId : Block.TopOf(b.Data);
                if (to is long id && model.ById.TryGetValue(id, out var other) && (other.Data as MyObjectBuilder_ShipConnector)?.TradingEnabled != true)
                    first[Root(other.Grid)] = Root(b.Grid);
            }
            var shown = model.Grids.Select(Root).Distinct().ToDictionary(g => g, g => new Dictionary<string, List<Block>>());
            foreach (var g in model.Grids)
                foreach (var group in g.Data.BlockGroups ?? new List<MyObjectBuilder_BlockGroup>())
                {
                    var groups = shown[Root(g)];
                    if (!groups.TryGetValue(group.Name ?? "", out var blocks))
                        groups[group.Name ?? ""] = blocks = new List<Block>();
                    foreach (var c in group.Blocks)
                        if (g.Cells.TryGetValue(c, out var b))
                            blocks.Add(b);
                }
            return model.Grids.ToDictionary(g => g, g => shown[Root(g)]);
        }

        /// <summary>What a slot acts on. groups: those of its block's grid.</summary>
        internal static IEnumerable<Block> Of(MyObjectBuilder_ToolbarItemTerminal item, Dictionary<string, List<Block>> groups, Model model)
        {
            if (item is MyObjectBuilder_ToolbarItemTerminalGroup group)
                return groups.TryGetValue(group.GroupName ?? "", out var all) ? all : Enumerable.Empty<Block>();
            return item is MyObjectBuilder_ToolbarItemTerminalBlock one && model.ById.TryGetValue(one.BlockEntityId, out var b) ? new[] { b } : new Block[0];
        }

        /// <summary>The actions on blocks and groups in a block's toolbars, its components' too.</summary>
        public static IEnumerable<MyObjectBuilder_ToolbarItemTerminal> Items(MyObjectBuilder_CubeBlock block) => Slots(block).Select(s => s.item);

        /// <summary>... with the slot each is in.</summary>
        internal static IEnumerable<(int slot, MyObjectBuilder_ToolbarItemTerminal item)> Slots(MyObjectBuilder_CubeBlock block) => Saved.Of<MyObjectBuilder_Toolbar>(block)
            .SelectMany(t => (t.Slots ?? new List<MyObjectBuilder_Toolbar.Slot>()).Concat(t.SlotsGamepad ?? new List<MyObjectBuilder_Toolbar.Slot>()))
            .Where(s => s.Data is MyObjectBuilder_ToolbarItemTerminal).Select(s => (s.Index, (MyObjectBuilder_ToolbarItemTerminal)s.Data));
    }
}
