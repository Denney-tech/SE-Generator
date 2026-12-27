using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Sandbox.Common.ObjectBuilders;
using Sandbox.Definitions;
using SEGenerator.Blueprints;
using VRage.Game;
using VRageMath;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// What an airlock's automation is set to do, by the blocks' settings and not their presence: every slot of every toolbar that acts on
    /// its doors or vents, by itself or through timers.
    ///   cycles         one trigger works a vent and a door
    ///   vent           a vent, and no door with it
    ///   interlock      a door that opens has another one closed or locked
    ///   auto close     a timer closes a door
    ///   door buttons   people work the doors by hand; "doors" when something else does
    ///   manual         nothing is set to act on them
    /// </summary>
    public sealed class AirlockWorks
    {
        /// <summary>A slot that acts on a part of the airlock.</summary>
        public sealed class Command
        {
            /// <summary>What starts it: a sensor, an event controller, a timer nothing else starts, or a block a person works.</summary>
            public Block Trigger;
            /// <summary>A sensor's or event's: 0 when it begins, 1 when it ends; else null.</summary>
            public int? Slot;
            public Block Part;
            /// <summary>open, close, toggle, pressurize ...</summary>
            public string Does;
            /// <summary>Seconds, and the timers it goes through.</summary>
            public double Delay;
            public IReadOnlyList<Block> Via;

            public string By => Trigger.Type == "SensorBlock" ? "sensor" : Trigger.Type == "EventControllerBlock" ? "event" : Trigger.Type == "TimerBlock" ? "timer" : "button";
            public bool OnVent => Part.Type == "AirVent";
        }

        const int Passes = 16;

        static readonly Dictionary<string, string> Actions = new Dictionary<string, string>
        {
            ["Open"] = "toggle", ["Open_On"] = "open", ["Open_Off"] = "close", ["OnOff"] = "power toggle", ["OnOff_On"] = "power on", ["OnOff_Off"] = "power off",
            ["Depressurize"] = "toggle", ["Depressurize_On"] = "depressurize", ["Depressurize_Off"] = "pressurize",
        };

        public Airlock Airlock { get; private set; }
        public IReadOnlyList<Command> Commands { get; private set; }
        /// <summary>Of the list above, by name.</summary>
        public IReadOnlyList<string> Works { get; private set; }
        /// <summary>The doors that have another one closed or locked when they open.</summary>
        internal HashSet<Block> Guarded { get; private set; }
        /// <summary>The events that start any of it, as the game names them.</summary>
        public IReadOnlyList<string> Events => Commands.Where(c => c.By == "event").Select(c => EventOf(((MyObjectBuilder_EventControllerBlock)c.Trigger.Data).SelectedEvent)).Distinct().OrderBy(e => e, StringComparer.Ordinal).ToList();

        /// <param name="onlyOn">What's switched off starts nothing.</param>
        public static List<AirlockWorks> Find(Design d, bool onlyOn = false)
        {
            if (d.Airlocks.Count == 0)
                return new List<AirlockWorks>();
            var groups = Automation.Groups(d.Model);
            var slots = d.Model.Blocks.Where(b => !onlyOn || !(b.Data is MyObjectBuilder_FunctionalBlock works) || works.Enabled).Select(b => (b, slots: Automation.Slots(b.Data).SelectMany(s => Automation.Of(s.item, groups[b.Grid], d.Model).Select(t => (s.slot, target: t, action: s.item._Action ?? ""))).ToList()))
                .Where(b => b.slots.Count > 0).ToDictionary(b => b.b, b => b.slots);
            var started = new HashSet<Block>(slots.SelectMany(s => s.Value.Where(t => t.target != s.Key && t.target.Type == "TimerBlock" && Starts(t.action)).Select(t => t.target)));
            var all = new List<Command>();
            var followed = new HashSet<Block>();
            // the soonest first. A timer acts each time it's set off, but starts others only so many times (at once, and after a delay):
            // timers that all start each other have more ways through them than can be counted
            void Follow(Block trigger)
            {
                var passed = new Tally<(Block, int?, bool)>();
                var next = new SortedDictionary<(double delay, int nr), (Block b, int? of, List<Block> via)> { [(0, 0)] = (trigger, null, new List<Block>()) };
                for (int nr = 1; next.Count > 0;)
                {
                    var (when, (b, of, via)) = (next.First().Key, next.First().Value);
                    next.Remove(when);
                    followed.Add(b);
                    if (!slots.TryGetValue(b, out var its))
                        continue;
                    var times = (b, of, when.delay > 0);
                    bool passes = passed[times] < Passes, goesOn = false;
                    foreach (var (slot, target, action) in its)
                    {
                        int? at = of ?? (b.Type == "SensorBlock" || b.Type == "EventControllerBlock" ? slot : (int?)null);
                        if (target.Type == "TimerBlock" && Starts(action) && target != trigger && !via.Contains(target))
                        {
                            goesOn |= passes;
                            if (passes)
                                next.Add((when.delay + (action == "Start" ? ((MyObjectBuilder_TimerBlock)target.Data).Delay / 1000.0 : 0), nr++), (target, at, via.Concat(new[] { target }).ToList()));
                        }
                        else if (target.IsDoor || target.Type == "AirVent")
                            all.Add(new Command { Trigger = trigger, Slot = at, Part = target, Delay = when.delay, Via = via,
                                Does = Actions.TryGetValue(action, out var does) ? does : action });
                    }
                    if (goesOn)                                       // (one with no way on used none up)
                        passed.Add(times);
                }
            }
            foreach (var b in slots.Keys.Where(b => !started.Contains(b)))      // (a timer runs through what starts it)
                Follow(b);
            foreach (var b in slots.Keys.Where(b => started.Contains(b)))       // (timers that only start each other: a loop has no other beginning)
                if (!followed.Contains(b))
                    Follow(b);
            return d.Airlocks.Select(a =>
            {
                var doors = d.Air.Doors.Where(x => x.Value.Contains(a.Room)).Select(x => x.Key).ToList();       // (one that stands inside it too)
                var parts = new HashSet<Block>(doors.Concat(d.Uses.Rooms.VentsOf(d.Air.Rooms[a.Room].Cells)));
                var its = all.Where(c => parts.Contains(c.Part)).ToList();
                var guarded = new HashSet<Block>();
                return new AirlockWorks { Airlock = a, Commands = its, Works = Read(doors, its, guarded), Guarded = guarded };
            }).ToList();
        }

        static bool Starts(string action) => action == "Start" || action == "TriggerNow";

        static List<string> Read(List<Block> all, List<Command> commands, HashSet<Block> guarded)
        {
            var works = new SortedSet<string>(StringComparer.Ordinal);
            foreach (var by in commands.GroupBy(c => c.Trigger))
            {
                var doors = by.Where(c => !c.OnVent).ToList();
                bool vent = by.Any(c => c.OnVent && (c.Does == "toggle" || c.Does.EndsWith("pressurize"))), door = doors.Any(c => c.Does == "toggle" || c.Does == "open" || c.Does == "close");
                if (vent)
                    works.Add(door ? "cycles" : "vent");
                string how = by.First().By;
                // the doors it watches, or opens; the others are what it may lock
                var first = new HashSet<Block>(how == "event" ? all.Where(p => ((MyObjectBuilder_EventControllerBlock)by.Key.Data).SelectedBlocks?.Contains(p.Data.EntityId) == true)
                    : doors.Where(c => c.Does == "open").Select(c => c.Part));
                if (how != "timer" && first.Count > 0 && doors.Any(c => !first.Contains(c.Part) && (c.Does == "close" || c.Does == "power off" || how == "event" && c.Does.EndsWith("toggle"))))
                {
                    works.Add("interlock");
                    guarded.UnionWith(first);
                }
                if (doors.Any(c => c.Does == "close" && c.Delay > 0))
                    works.Add("auto close");
            }
            if (works.Count == 0)
                works.Add(commands.Count == 0 ? "manual" : commands.All(c => c.By == "button") ? "door buttons" : "doors");
            return works.ToList();
        }

        /// <summary>An event by its number in the controllers' list: the game's definition of it.</summary>
        static string EventOf(long id) => AllEvents.Where(e => e.id == id).Select(e => e.name).FirstOrDefault() ?? "event " + id;

        /// <summary>The number of an event, by the name of its definition.</summary>
        internal static long IdOf(string name) => AllEvents.First(e => e.name == name).id;

        static IEnumerable<(long id, string name)> AllEvents => MyDefinitionManager.Static.GetEntityComponentDefinitions().Where(e => e.Id.SubtypeName == "EventControllerBlockComponent")
            .Select(e => (own: e.GetType().GetField("UniqueSelectionId", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic), e)).Where(e => e.own != null)
            .Select(e => (Convert.ToInt64(e.own.GetValue(e.e)), e.e.Id.TypeId.ToString().Replace("MyObjectBuilder_", "")));
    }
}
