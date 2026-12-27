using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Analysis
{
    /// <summary>A design's layout: what's in its rooms, the zones they make, its decks, the sections of its hull, and the ways through it.</summary>
    public sealed class Plan
    {
        // the blocks that automate (a seat's toolbar acts on things too, but a seat is no control)
        static readonly HashSet<string> Control = new HashSet<string> { "SensorBlock", "TimerBlock", "EventControllerBlock", "ButtonPanel", "MyProgrammableBlock" };

        public readonly Decks Decks;
        public readonly List<Space> Spaces;
        public readonly List<Section> Sections;
        public readonly Circulation Circulation;
        public readonly List<RoomParts> Rooms;
        public readonly LifeSupport LifeSupport;
        public readonly List<Bank> Banks;
        public readonly List<Zone> Zones = new List<Zone>();
        /// <summary>{a kind of zone: the decks it stands on}, and {a kind of room: {"crew section / crew deck": how many}}: the design's own rules.</summary>
        public readonly SortedDictionary<string, SortedSet<int>> DecksOf = new SortedDictionary<string, SortedSet<int>>(StringComparer.Ordinal);
        public readonly SortedDictionary<string, Tally<string>> LevelsOf = new SortedDictionary<string, Tally<string>>(StringComparer.Ordinal);

        readonly Design m_design;
        readonly RoomUses m_uses;
        readonly Dictionary<string, int> m_count = new Dictionary<string, int>();

        public Plan(Design d)
        {
            m_design = d;
            m_uses = d.Uses.Rooms;
            var main = d.Model.Main;
            var walked = d.Walk.Reached;
            Decks = new Decks(d.Frame, d.Air, walked);
            Spaces = Section.SpacesOf(main, d.Frame, walked);
            Sections = Section.Find(main, d.Frame, d.Air, Spaces);
            Told(d.Corrections);
            Circulation = new Circulation(d.Frame, d.Air, m_uses, walked, Sections, d.Lifts);
            Rooms = m_uses.Rooms.Select(r => new RoomParts(r, d.Air)).ToList();
            LifeSupport = new LifeSupport(main, m_uses);

            var controls = new Dictionary<string, HashSet<Block>>();
            var seeded = m_uses.Rooms.Select(r => (room: r, scheme: Scheme.All.FirstOrDefault(s => s.Rooms.Contains(r.Kind)))).Where(s => s.scheme != null).ToList();
            foreach (var a in d.Uses.Areas)
                if (!seeded.Any(s => s.room == a.Room && (a.Kind == s.scheme.Kind || a.Kind == s.room.Label)))
                    Add(a);
            foreach (var (room, scheme) in seeded)
            {
                var its = Add(room, scheme);
                if (its.Count > 0)
                    controls[scheme.Kind] = controls.TryGetValue(scheme.Kind, out var all) ? new HashSet<Block>(all.Union(its)) : its;
            }
            foreach (var c in controls)
                Add(c.Key + " controls", "system", "the automation that acts on a " + c.Key + "'s working parts, and what triggers it", c.Value);
            var automation = main.Tree.SelectMany(g => g.Blocks).Where(b => Control.Contains(b.Type)).ToList();
            if (automation.Count > 0)
                Add("automation", "system", "every timer, event controller, sensor, button panel and programmable block of the design: its control systems", automation);
            if (LifeSupport.Blocks.Count > 0)
                Add("life support", "system", "the air: vents, gas generators, oxygen tanks and oxygen farms; vents: " + LifeSupport.Text, LifeSupport.Blocks, LifeSupport.ByRoom.Keys);
            Group(new HashSet<string>(controls.Keys.Select(k => k + " controls")));
            var single = Zones.Where(z => z.Members == null).ToList();
            foreach (var z in single)
            {
                z.Overlaps = single.Where(o => o != z && o.Blocks.Overlaps(z.Blocks)).ToList();
                z.Deck = z.Area != null ? Decks.Of(z.Cells) : z.Rooms.Count > 0 && Decks.Rooms.Count > 0 ? Decks.Rooms[z.Rooms.First()].Deck : (int?)null;
                z.WayCells = z.Cells.Count(c => Circulation.Tags.TryGetValue(c, out var tag) && tag != "room floor");
                if (z.Deck is int deck && z.Kind != "passage" && z.Kind != "room" && z.Kind != "automation" && !z.Kind.EndsWith(" controls"))
                {
                    if (!DecksOf.TryGetValue(z.Kind, out var on))
                        DecksOf[z.Kind] = on = new SortedSet<int>();
                    on.Add(deck);
                }
            }
            AddCirculation();
            Banks = Bank.Find(d, Decks, Sections);
            AddBanks();
            FindLevels();
        }

        internal static string Count(int n, string what) => n + " " + what + (n == 1 ? "" : "s");

        /// <summary>The owner's names and roles for sections and levels.</summary>
        void Told(Corrections said)
        {
            string Get(Corrections.Row r, string field) => Corrections.TextOf(r.Field(field)) is string s && s != "" ? s : null;
            foreach (var r in said.Of("section").Concat(said.Of("level")).Where(r => r.At != null))
                foreach (var s in Sections)
                    foreach (var l in s.Levels.Where(l => l.Cells.Contains(r.At.Value)))
                        if (r.Kind == "section")
                        {
                            s.Was = s.Was ?? (s.Name, s.Role);
                            (s.Name, s.Role) = (Get(r, "name") ?? s.Name, Get(r, "role") ?? s.Role);
                        }
                        else
                        {
                            l.Was = l.Was ?? (l.Name, l.Role);
                            (l.Name, l.Role) = (Get(r, "name") ?? l.Name, Get(r, "role") ?? l.Role);
                        }
        }

        /// <summary>The kinds of zone on a deck, and how many of each, the most first.</summary>
        internal List<(string kind, int count)> OnDeck(int deck) => Zones.Where(z => z.Members == null && z.Deck == deck && z.Type != "bank" && z.Kind != "automation" && !z.Kind.EndsWith(" controls")).GroupBy(z => z.Kind)
            .OrderByDescending(k => k.Count()).Select(k => (k.Key, k.Count())).ToList();

        Zone Add(string kind, string type, string why, IEnumerable<Block> blocks, IEnumerable<int> rooms = null)
        {
            m_count[kind] = m_count.TryGetValue(kind, out int n) ? n + 1 : 1;
            var z = new Zone { Id = kind + " " + m_count[kind], Kind = kind, Type = type, Why = why };
            z.Blocks.UnionWith(blocks);
            z.Rooms.UnionWith(rooms ?? new int[0]);
            Zones.Add(z);
            return z;
        }

        void Add(Area a)
        {
            var main = m_design.Model.Main;
            var blocks = a.Cells.Where(main.Cells.ContainsKey).Select(c => main.Cells[c]).Concat(a.Grid?.Tree.SelectMany(g => g.Blocks) ?? new Block[0]).Where(b => !Placement.IsStructure(b));
            string kind = Analysis.Zones.KindOf(a.Label);
            var z = Add(a.Label, kind == "hall" || kind == "passage" ? "circulation" : Scheme.All.Any(s => s.Kind == a.Label) ? "system" : "use", a.IsPainted ? "painted in build mode" : a.Grid != null ? "a sub-grid's" : a.Space != null ? "open to space"
                : a.Room == null ? "machinery outside the rooms" : "the blocks in the room vote for it", blocks, a.Room == null ? null : new[] { a.Room.Index });
            z.Area = a;
            z.Cells = a.Cells;
            z.Size = a.Cells.Count;
        }

        /// <summary>A scheme's zone round a room; returns the automation that works it.</summary>
        HashSet<Block> Add(RoomUse room, Scheme scheme)
        {
            var parts = Rooms[room.Index];
            // (its working parts set in the walls are its own too: a vent that fills its cell)
            var mine = new HashSet<Block>(parts.Blocks.Concat(room.Votes.OnWalls.Where(b => scheme.Works.Contains(b.Type))));
            var works = mine.Where(b => scheme.Works.Contains(b.Type)).ToList();
            var controls = new HashSet<Block>();
            if (scheme.Controls)
            {
                // what acts on its works, and what triggers that; and what stands in the room
                var todo = new Queue<Block>(works);
                while (todo.Count > 0)
                    if (m_design.Automation.ActedOn.TryGetValue(todo.Dequeue(), out var by))
                        foreach (var b in by.Where(b => Control.Contains(b.Type) && controls.Add(b)))
                            todo.Enqueue(b);
                controls.UnionWith(mine.Where(b => Control.Contains(b.Type)));
            }
            var why = new List<string>
            {
                "room " + room.Index,
                Count(works.Count, "working part") + (works.Count == 0 ? "" : " (" + string.Join(", ", works.GroupBy(b => b.Type).OrderByDescending(t => t.Count()).Select(t => t.Count() + " " + t.Key)) + ")"),
                Count(controls.Count, "control block") + " (" + controls.Count(b => !mine.Contains(b)) + " outside the room)",
            };
            var supplied = new HashSet<Block>();
            foreach (var (name, from, needs) in scheme.Supply)
            {
                var own = m_design.Conveyors.Networks.Skip(1).Where(n => n.Blocks.Any(b => from.Contains(b.Type) && mine.Contains(b)) && n.Blocks.Any(b => needs.Contains(b.Type))).SelectMany(n => n.Blocks).ToList();
                supplied.UnionWith(own);
                if (own.Count > 0)
                    why.Add(name + ": a conveyor network apart from the main one (" + Count(own.Count, "block") + ", " + own.Count(b => needs.Contains(b.Type)) + " " + string.Join("/", needs) + ")");
            }
            foreach (var (name, families, instead) in scheme.Optional)
            {
                int have = mine.Count(b => families.Contains(b.Family));
                string beside = m_design.Air.Doors.Values.Where(d => d.Contains(room.Index)).SelectMany(d => d).Where(o => o >= 0 && o != room.Index).Select(o => m_uses.Rooms[o].Label).Where(instead.Contains).FirstOrDefault();
                why.Add(name + ": " + (have > 0 ? Count(have, "block") : beside != null ? "none (not needed: " + beside + " adjoins)" : "none (optional)"));
            }
            var z = Add(scheme.Kind, "system", string.Join("; ", why), mine.Concat(controls).Concat(supplied), new[] { room.Index });
            z.Cells = room.Room.Cells;
            z.Size = room.Room.Cells.Count;
            return controls;
        }

        /// <summary>A group over each kind with two zones or more, or with controls of its own, which it takes in.</summary>
        void Group(HashSet<string> controls)
        {
            foreach (var kind in Zones.GroupBy(z => z.Kind).Where(k => !controls.Contains(k.Key) && k.Key != "automation").Select(k => (k.Key, zones: k.ToList())).ToList())
            {
                var its = Zones.Where(z => z.Kind == kind.Key + " controls").ToList();
                if (kind.zones.Count < 2 && its.Count == 0)
                    continue;
                var group = new Zone { Id = Scheme.All.FirstOrDefault(s => s.Kind == kind.Key)?.Plural ?? kind.Key + " (all)", Kind = kind.Key, Type = kind.zones[0].Type, Size = kind.zones.Sum(z => z.Size),
                    Members = kind.zones.Concat(its).ToList(), Why = "every " + kind.Key + (its.Count > 0 ? " and the " + kind.Key + " controls" : "") };
                foreach (var z in group.Members)
                {
                    z.Parent = group.Id;
                    group.Rooms.UnionWith(z.Rooms);
                    group.Blocks.UnionWith(z.Blocks);
                }
                Zones.Add(group);
            }
        }

        void AddCirculation()
        {
            var taken = new HashSet<string>(Zones.Select(z => z.Kind));
            var ways = new List<Zone>();
            foreach (var kind in Circulation.Ways.GroupBy(w => w.Tag))
            {
                int n = 0;
                foreach (var w in kind)
                {
                    var z = new Zone { Id = w.Tag + " " + ++n + (taken.Contains(w.Tag) ? " (circulation)" : ""), Kind = "circulation", Type = "circulation", Parent = Axis(w.Vertical), Cells = w.Cells, Size = w.Cells.Count,
                        Why = Axis(w.Vertical) + ": " + w.Tag, Way = w };
                    z.Rooms.UnionWith(w.Rooms);
                    ways.Add(z);
                }
            }
            Zones.AddRange(ways);
            foreach (var axis in ways.GroupBy(z => z.Parent).OrderBy(a => a.Key, StringComparer.Ordinal))
            {
                var group = new Zone { Id = axis.Key, Kind = "circulation", Type = "circulation", Parent = "circulation", Members = axis.ToList(), Size = axis.Sum(z => z.Size), Why = "all the " + axis.Key };
                group.Rooms.UnionWith(axis.SelectMany(z => z.Rooms));
                Zones.Add(group);
            }
        }

        void AddBanks()
        {
            foreach (var kind in Banks.GroupBy(b => b.Group).ToList())
            {
                var group = new Zone { Id = kind.Key, Kind = kind.Key, Type = "bank", Members = new List<Zone>(), Size = kind.Sum(b => b.Cells.Count), Why = "every " + kind.Key.TrimEnd('s') };
                foreach (var b in kind)
                {
                    var z = new Zone { Id = b.Id, Kind = b.Kind, Type = "bank", Parent = kind.Key, Cells = b.Cells, Size = b.Cells.Count, Deck = b.Deck, Why = b.Text };
                    z.Blocks.UnionWith(b.Blocks);
                    group.Members.Add(z);
                }
                Zones.AddRange(group.Members);
                Zones.Add(group);
            }
        }

        static string Axis(bool vertical) => (vertical ? "vertical" : "horizontal") + " circulation";

        void FindLevels()
        {
            var at = new Dictionary<Vector3I, string>(Vector3I.Comparer);
            foreach (var s in Sections)
                foreach (var l in s.Levels)
                    foreach (var c in l.Cells)
                        at[c] = (s.Role ?? "section") + " / " + l.Name;
            foreach (var r in m_uses.Rooms)
            {
                var on = r.Room.Cells.Where(at.ContainsKey).GroupBy(c => at[c]).OrderByDescending(l => l.Count()).ThenBy(l => l.Key, StringComparer.Ordinal).FirstOrDefault();
                if (on == null)
                    continue;
                if (!LevelsOf.TryGetValue(r.Label, out var levels))
                    LevelsOf[r.Label] = levels = new Tally<string>();
                levels.Add(on.Key);
            }
        }
    }
}
