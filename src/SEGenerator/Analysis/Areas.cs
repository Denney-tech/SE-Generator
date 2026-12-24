using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// A part of a design with one use: a room or a connected part of one, a sub-grid (a turret, a tool rig), machinery that stands in no
    /// room, or a space for craft in the open.
    /// </summary>
    public sealed class Area
    {
        const int MachineryLeast = 2;           // blocks
        const int Gap = 2;                      // cells between blocks of one thing

        /// <summary>Mechanisms that belong to the tool rig beside them.</summary>
        static readonly HashSet<string> Apparatus = new HashSet<string> { "ExtendedPistonBase", "PistonBase", "MotorStator", "MotorAdvancedStator", "MotorSuspension", "ShipConnector", "MergeBlock", "Projector" };

        public string Label { get; private set; }
        public string Kind => Zones.KindOf(Label);
        /// <summary>In the main grid's cells.</summary>
        public HashSet<Vector3I> Cells { get; private set; }
        /// <summary>The room it's in; the main grid's joint's sub-grid it is; the open space it is; none of them for machinery.</summary>
        public RoomUse Room { get; private set; }
        public Grid Grid { get; private set; }
        public CraftSpace Space { get; private set; }
        /// <summary>The blocks a sub-grid or machinery has.</summary>
        public int Blocks { get; private set; }

        /// <summary>What the analysis had made of it, where the owner says otherwise; or null.</summary>
        public string Was { get; private set; }
        /// <summary>Its cells were painted.</summary>
        public bool IsPainted { get; private set; }

        internal void Tell(string label)
        {
            Was = Label;
            Label = label;
        }

        /// <summary>An area of exactly the cells painted, which leave the areas they were in. Its room is the one most of them are in.</summary>
        internal static Area Painted(string label, HashSet<Vector3I> cells, List<Area> areas, RoomUses uses, Air air)
        {
            var was = new Tally<string>();
            foreach (var a in areas.Where(a => a.Cells.Overlaps(cells)))
            {
                was.Add(a.Label, a.Cells.Count(cells.Contains));
                a.Cells = a.Cells.Where(c => !cells.Contains(c)).Set();       // (a room's own set stays whole)
            }
            var rooms = new Tally<int>();
            foreach (var c in cells.Sorted().Where(air.RoomOf.ContainsKey))
                rooms.Add(air.RoomOf[c]);
            return new Area { Label = label, Cells = cells, Room = rooms.Count > 0 ? uses.Rooms[rooms.Best] : null, Was = was.Count > 0 ? was.Best : null, IsPainted = true };
        }

        /// <summary>The rooms' areas: each use of a room's a connected part, and each docked craft its own bay.</summary>
        public static IEnumerable<Area> OfRooms(RoomUses uses)
        {
            Grid Bay(Vector3I c) => uses.BayOf.TryGetValue(c, out var g) ? g : null;
            foreach (var r in uses.Rooms)
                if (r.Uses.Count == 0 && !r.Room.Cells.Any(uses.BayOf.ContainsKey))
                    yield return new Area { Label = r.Label, Cells = r.Room.Cells, Room = r };
                else
                    foreach (var part in Analysis.Cells.Parts(r.Room.Cells, (c, d) => uses.ZoneOf[c] == uses.ZoneOf[c.Next(d)] && Bay(c) == Bay(c.Next(d))).OrderByDescending(p => p.Count))
                        yield return new Area { Label = uses.ZoneOf[part.First()], Cells = part, Room = r };
        }

        /// <summary>What the main grid's joints carry, by its blocks' votes. A seat out there is a side station when the rooms hold the bridge.</summary>
        public static List<Area> OfSubGrids(Grid main, bool bridge)
        {
            var all = new List<Area>();
            foreach (var g in main.Children)
            {
                var votes = new Tally<string>();
                foreach (var z in g.Tree.SelectMany(t => t.Blocks).Select(Zones.Outside).Where(z => z != null).OrderBy(Zones.Rank))
                    votes.Add(z);
                if (votes.Count > 0)
                    all.Add(new Area { Label = votes.Best == "bridge" && bridge ? "auxiliary controls" : votes.Best, Cells = Overlay.CellsOf(main, g), Grid = g, Blocks = g.TreeBlocks });
            }
            return all;
        }

        /// <summary>The blocks that stand in no room and on no room's walls, those of a zone within Gap of each other. Command blocks there are equipment, unless a helm is among them.</summary>
        public static List<Area> OfMachinery(Grid main, RoomUses uses, bool bridge)
        {
            var near = uses.ZoneOf.Keys.SelectMany(c => c.Neighbours()).Concat(uses.ZoneOf.Keys).Set();
            var all = new List<Area>();
            foreach (var zone in main.Blocks.Where(b => Zones.Outside(b) != null && !b.Cells().Any(near.Contains)).GroupBy(Zones.Outside))
            {
                var at = new Dictionary<Vector3I, Block>(Vector3I.Comparer);
                foreach (var b in zone)
                    foreach (var c in b.Cells())
                        at[c] = b;
                var seen = new HashSet<Block>();
                foreach (var first in zone.Where(seen.Add))
                {
                    var group = new List<Block> { first };
                    for (int i = 0; i < group.Count; i++)
                        group.AddRange(Around(group[i]).Where(at.ContainsKey).Select(c => at[c]).Where(seen.Add).ToList());
                    if (group.Count >= MachineryLeast && (zone.Key != "bridge" || group.Any(b => b.IsHelm)))
                        all.Add(new Area { Label = zone.Key == "bridge" && bridge ? "auxiliary controls" : zone.Key, Cells = group.SelectMany(b => b.Cells()).Set(), Blocks = group.Count });
                }
            }
            return all;
        }

        /// <summary>A tool rig on a joint is one thing with its mount, the mechanisms beside it, and the rig tools near it, which leave `machinery`.</summary>
        public static void JoinRigs(Grid main, List<Area> subGrids, List<Area> machinery)
        {
            var mechanisms = main.Blocks.Where(b => Apparatus.Contains(b.Type)).ToList();
            foreach (var rig in subGrids.Where(a => a.Kind == "tool rig"))
            {
                rig.Cells.UnionWith(rig.Grid.Joint.Cells());
                for (bool grew = true; grew;)
                {
                    grew = false;
                    foreach (var b in mechanisms.Where(b => !rig.Cells.IsSupersetOf(b.Cells()) && Around(b).Any(rig.Cells.Contains)))
                    {
                        rig.Cells.UnionWith(b.Cells());
                        grew = true;
                    }
                    foreach (var tools in machinery.Where(m => m.Kind == "tool rig" && m.Cells.Any(c => Around(c, c).Any(rig.Cells.Contains))).ToList())
                    {
                        rig.Cells.UnionWith(tools.Cells);
                        rig.Blocks += tools.Blocks;
                        machinery.Remove(tools);
                        grew = true;
                    }
                }
            }
        }

        /// <summary>The spaces in the open, without the rooms' cells they take in.</summary>
        public static IEnumerable<Area> OfSpaces(List<CraftSpace> spaces, RoomUses uses) => spaces.Select(s => new Area { Label = s.Label, Cells = s.Cells.Where(c => !uses.ZoneOf.ContainsKey(c)).Set(), Space = s }).Where(a => a.Cells.Count > 0);

        static IEnumerable<Vector3I> Around(Block b) => Around(b.Min, b.Max);

        /// <summary>A box's cells and those within Gap of it.</summary>
        static IEnumerable<Vector3I> Around(Vector3I min, Vector3I max)
        {
            min -= Gap;
            max += Gap;
            for (var it = new Vector3I_RangeIterator(ref min, ref max); it.IsValid(); it.MoveNext())
                yield return it.Current;
        }
    }

    /// <summary>What a design's parts are for: its rooms, the areas in and outside them, the spaces for craft and the connectors.</summary>
    public sealed class Uses
    {
        public readonly RoomUses Rooms;
        public readonly List<CraftSpace> Spaces;
        public readonly List<Area> Areas;
        public readonly List<Connector> Connectors;

        public Uses(Design d)
        {
            var main = d.Model.Main;
            var craft = Overlay.Parked(d.Model);
            Rooms = new RoomUses(d.Frame, d.Air, d.Automation, d.Airlocks, craft, d.Walk.Reached, d.Corrections.Rooms(d.Air));
            Spaces = CraftSpace.Find(main, d.Frame, Rooms, craft);
            bool bridge = Rooms.ZoneOf.ContainsValue("bridge");
            var subGrids = Area.OfSubGrids(main, bridge);
            var machinery = Area.OfMachinery(main, Rooms, bridge);
            Connectors = Connector.Find(d.Model, Rooms, Spaces, new HashSet<Grid>(subGrids.Where(a => a.Kind == "tool rig").SelectMany(a => a.Grid.Tree)));
            Area.JoinRigs(main, subGrids, machinery);
            Areas = Area.OfRooms(Rooms).Concat(subGrids).Concat(machinery).Concat(Area.OfSpaces(Spaces, Rooms)).ToList();
            if (Correct(d.Corrections, d.Air))
                Rooms.FindBridges(d.Frame.Forward);
        }

        /// <summary>The owner's word on signs and areas, and the zones painted on the design. Whether any cell's use changed.</summary>
        bool Correct(Corrections said, Air air)
        {
            bool changed = false;
            foreach (var r in said.Of("signage").Where(r => r.At != null && r.Text != null && air.RoomOf.ContainsKey(r.At.Value)))
                Rooms.Rooms[air.RoomOf[r.At.Value]].Sign = r.Text == "none" ? null : r.Text;
            foreach (var r in said.Of("area").Where(r => r.At != null && r.Text != null))
                if (Areas.FirstOrDefault(a => a.Cells.Contains(r.At.Value)) is Area area)
                {
                    area.Tell(r.Text);
                    if (area.Room == null)
                        continue;
                    Rooms.Relabel(area.Cells, r.Text);
                    changed = true;
                }
            foreach (var (label, cells) in said.Painted)
            {
                var painted = Area.Painted(label, cells, Areas, Rooms, air);
                Areas.RemoveAll(a => a.Cells.Count == 0);
                Areas.Add(painted);
                Rooms.Relabel(cells.Where(air.RoomOf.ContainsKey).ToList(), label);
                changed = true;
            }
            return changed;
        }
    }
}
