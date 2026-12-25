using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Analysis
{
    /// <summary>What a person can walk about in without opening a door, steps, stairs and ladders included.</summary>
    public sealed class Space
    {
        public readonly HashSet<Vector3I> Cells;
        /// <summary>From where to where along the length (cells along forward), and its lowest level.</summary>
        public readonly int Aft, Fore, Lowest;
        public readonly HashSet<int> Levels;
        /// <summary>The spaces its doors join it to.</summary>
        public readonly HashSet<Space> DoorsTo = new HashSet<Space>();

        internal Space(HashSet<Vector3I> cells, Frame frame)
        {
            Cells = cells;
            Aft = cells.Min(c => Frame.Along(c, frame.Forward));
            Fore = cells.Max(c => Frame.Along(c, frame.Forward));
            Levels = new HashSet<int>(cells.Select(c => Frame.Along(c, frame.Up)));
            Lowest = Levels.Min();
        }
    }

    /// <summary>What a level or a section is for, by the blocks that stand there, and its name.</summary>
    static class Role
    {
        const double SecondLeast = 0.7;         // a second role this strong, by the first, is named with it
        const double Console = 0.5, Helm = 4;   // votes: consoles stand in many rooms, a helm only where the design is commanded
        public const string Exterior = "exterior";

        static readonly (string role, string section, string deck, HashSet<string> families)[] All =
        {
            ("crew", "crew section", "crew deck", new HashSet<string> { "beds and cryo", "bathrooms", "kitchen", "food processors", "food dispensers", "couches",
                "entertainment", "farms", "planters", "medical", "desks" }),
            ("command", "command section", "command deck", new HashSet<string> { "command furniture", "turret control", "comms control", "remote control" }),
            ("machinery", "machinery section", "machinery floor", new HashSet<string> { "production", "power generation", "power storage", "gas", "jump drives" }),
            ("service", "service section", "maintenance deck", new HashSet<string> { "irrigation", "attitude", "gravity", "air" }),
            ("cargo", "cargo section", "cargo deck", new HashSet<string> { "cargo", "freight" }),
        };

        /// <summary>{role: its weight}.</summary>
        public static Tally<string> Of(IEnumerable<Block> blocks)
        {
            var here = blocks.ToList();
            var roles = new Tally<string>();
            foreach (var r in All)
            {
                bool command = r.role == "command";
                double votes = here.Count(b => r.families.Contains(b.Family)) * (command ? Console : 1) + (command ? Helm * here.Count(b => b.IsHelm) : 0);
                if (votes > 0)
                    roles.Add(r.role, votes);
            }
            return roles;
        }

        public static string Section(Tally<string> roles) => Named(roles, r => All.First(a => a.role == r).section, "section");
        public static string Deck(Tally<string> roles) => Named(roles, r => All.First(a => a.role == r).deck, "deck");

        static string Named(Tally<string> roles, Func<string, string> name, string none)
        {
            var top = roles.Ranked.Take(2).ToList();
            return top.Count == 0 ? none : top.Count > 1 && top[1].Value >= SecondLeast * top[0].Value ? name(top[0].Key).Split(' ')[0] + " and " + name(top[1].Key) : name(top[0].Key);
        }
    }

    /// <summary>
    /// A length of the hull with all its levels, bounded by the walls that doors cross: a ship's main vertical zone, a building's wing.
    /// Spaces that share most of their length are one section; a small one goes with the one its door opens into, else the nearest.
    /// </summary>
    public sealed class Section
    {
        const double Shared = 0.5;              // of the shorter space's length
        const int Small = 6;                    // cells

        /// <summary>A walk level of a section, with the split level a cell above it.</summary>
        public sealed class Level
        {
            /// <summary>Its lowest level, in cells along up.</summary>
            public int Lowest;
            /// <summary>It stands over another space of the section and isn't a floor of its own: a catwalk over a tall space.</summary>
            public bool IsGallery;
            /// <summary>"crew deck", "maintenance deck", "machinery and cargo deck", "gallery", "weather deck" ...</summary>
            public string Name;
            /// <summary>crew, command, machinery, service, cargo, exterior; or null.</summary>
            public string Role;
            /// <summary>What the analysis had called it, where the owner says otherwise.</summary>
            public (string name, string role)? Was { get; internal set; }
            public Tally<string> Roles;
            public HashSet<Vector3I> Cells;
        }

        public readonly List<Space> Spaces = new List<Space>();
        public string Name { get; internal set; }
        public string Role { get; internal set; }
        /// <summary>What the analysis had called it, where the owner says otherwise.</summary>
        public (string name, string role)? Was { get; internal set; }
        public int Aft => Spaces.Min(s => s.Aft);
        public int Fore => Spaces.Max(s => s.Fore);
        /// <summary>From the lowest.</summary>
        public readonly List<Level> Levels = new List<Level>();

        /// <summary>The share of the shorter of two spans that both cover.</summary>
        static double Overlap(int a, int b, int c, int d) => Math.Max(0.0, Math.Min(b, d) - Math.Max(a, c) + 1) / (Math.Min(b - a, d - c) + 1);

        /// <summary>The spaces of the walk, parted at its doors.</summary>
        public static List<Space> SpacesOf(Grid g, Frame frame, HashSet<Vector3I> walked)
        {
            var steps = Cells.Steps(frame.Up);
            var doors = walked.Where(c => g.Cells.TryGetValue(c, out var b) && b.IsDoor).Set();
            var spaces = Cells.Parts(walked.Where(c => !doors.Contains(c)).Set(), steps).Select(p => new Space(p, frame)).ToList();
            var at = new Dictionary<Vector3I, Space>(Vector3I.Comparer);
            foreach (var s in spaces)
                foreach (var c in s.Cells)
                    at[c] = s;
            foreach (var door in doors)
            {
                var near = steps.Select(s => door + s).Where(at.ContainsKey).Select(c => at[c]).Distinct().ToList();
                foreach (var s in near)
                    s.DoorsTo.UnionWith(near.Where(o => o != s));
            }
            return spaces;
        }

        /// <summary>From the bow.</summary>
        public static List<Section> Find(Grid g, Frame frame, Air air, List<Space> spaces)
        {
            var sections = new List<Section>();
            var home = new Dictionary<Space, Section>();
            void Join(Space s, Section to)
            {
                if (to == null)
                    sections.Add(to = new Section());
                to.Spaces.Add(s);
                home[s] = to;
            }
            foreach (var s in spaces.Where(s => s.Cells.Count >= Small).OrderByDescending(s => s.Cells.Count))
                Join(s, sections.FirstOrDefault(x => x.Spaces.Any(o => Overlap(s.Aft, s.Fore, o.Aft, o.Fore) >= Shared)));
            // (a small one joins the nearest section its doors open into, else the nearest)
            foreach (var s in spaces.Where(s => s.Cells.Count < Small))
            {
                var beside = sections.Where(x => x.Spaces.Any(s.DoorsTo.Contains)).ToList();
                Join(s, (beside.Count > 0 ? beside : sections).OrderBy(x => x.Spaces.Min(o => Math.Abs(s.Aft + s.Fore - o.Aft - o.Fore))).FirstOrDefault());
            }
            var sky = new Sky(g, frame.Up);
            foreach (var s in sections)
                s.Read(g, frame, air, sky);
            sections = sections.OrderByDescending(s => s.Fore).ToList();
            foreach (var same in sections.GroupBy(s => s.Name).Where(n => n.Count() > 1).Select(n => n.ToList()).ToList())
                for (int i = 0; i < same.Count; i++)
                    same[i].Name = (i == 0 ? "forward " : i == same.Count - 1 ? "aft " : "middle ") + same[i].Name;
            return sections;
        }

        const int GalleryWidth = 2;             // cells
        const double NarrowBy = 0.5, NarrowShare = 0.6;     // of the width of the space under it; of its length
        const double OverShare = 0.3;           // of it that's over the space under it
        const double Hung = 0.4;                // of it on catwalks with nothing under them
        const double Floored = 0.4;             // of it on a floor: less, and it's no deck
        const double Most = 0.5;                // of its cells outside, or of a deck's with nothing overhead: a weather deck

        static readonly HashSet<string> Floors = new HashSet<string> { "light armour", "heavy armour", "armour panels", "floors and structural", "passages",
            "corridors and passages", "stairs and ramps", "windows" };

        void Read(Grid g, Frame frame, Air air, Sky sky)
        {
            int Up(Vector3I c) => Frame.Along(c, frame.Up);
            var down = Base6Directions.GetFlippedDirection(frame.Up);
            Vector3 up = Base6Directions.GetVector(frame.Up), forward = Base6Directions.GetVector(frame.Forward);
            string Family(Vector3I c) => g.Cells.TryGetValue(c, out var b) ? b.Family : "";
            bool Outside(HashSet<Vector3I> cells) => cells.Count(air.Envelope.Open.Contains) >= Most * cells.Count;
            // a level a cell above another of the same space is a split level of it
            var groups = new List<List<int>>();
            foreach (int l in Spaces.SelectMany(s => s.Levels).Distinct().OrderBy(l => l))
                if (groups.Count > 0 && l - groups.Last()[0] < 2 && Spaces.Any(s => s.Levels.Contains(l) && s.Levels.Overlaps(groups.Last())))
                    groups.Last().Add(l);
                else
                    groups.Add(new List<int> { l });
            var here = g.Blocks.Where(b => b.Centre.Dot(forward) is float at && at >= Aft - 0.5 && at <= Fore + 0.5).ToList();
            foreach (var levels in groups)
            {
                var cells = Spaces.SelectMany(s => s.Cells).Where(c => levels.Contains(Up(c))).Set();
                int low = levels[0];
                var roles = Analysis.Role.Of(here.Where(b => b.Centre.Dot(up) is float h && h >= low - 0.5 && h <= levels.Last() + 0.5));
                // a gallery is over another space, and narrow, or held up on catwalks, or on no floor of its own
                (int station, int side) Foot(Vector3I c) => (Frame.Along(c, frame.Forward), Frame.Along(c, frame.Right));
                var under = Spaces.Where(s => !s.Cells.Overlaps(cells) && s.Lowest < low).SelectMany(s => s.Cells).ToList();
                HashSet<(int station, int side)> foot = new HashSet<(int station, int side)>(cells.Select(Foot)), below = new HashSet<(int station, int side)>(under.Select(Foot));
                Dictionary<int, int> widths = Widths(foot), wide = Widths(below);
                bool narrow = widths.Count(w => w.Value <= GalleryWidth || wide.TryGetValue(w.Key, out int its) && w.Value <= NarrowBy * its) >= NarrowShare * widths.Count;
                bool OnCatwalk(Vector3I c)
                {
                    foreach (var at in new[] { c, c.Next(down) })
                        if (Family(at) == "catwalks")
                            return !g.Cells.ContainsKey(at.Next(down));
                    return false;
                }
                bool hung = cells.Count(OnCatwalk) >= Hung * cells.Count || cells.Count(c => Floors.Contains(Family(c)) || Floors.Contains(Family(c.Next(down)))) < Floored * cells.Count;
                bool over = below.Count > 0 && (foot.Count(below.Contains) >= OverShare * foot.Count
                    || narrow && Overlap(foot.Min(f => f.station), foot.Max(f => f.station), below.Min(f => f.station), below.Max(f => f.station)) >= Shared);
                Levels.Add(new Level
                {
                    Lowest = low, Cells = cells, Roles = roles, Role = roles.Count > 0 ? roles.Best : null,
                    IsGallery = under.Count > 0 && (over || hung) && (narrow || hung) && cells.Count <= under.Count,        // (never bigger than the floor it overlooks)
                });
            }
            var all = new Tally<string>();
            foreach (var r in Levels.Where(l => !l.IsGallery).SelectMany(l => l.Roles.Ranked))
                all.Add(r.Key, r.Value);
            bool exterior = Spaces.All(s => Outside(s.Cells));
            Role = exterior ? Analysis.Role.Exterior : all.Count > 0 ? all.Best : null;
            Name = exterior ? Analysis.Role.Exterior : Analysis.Role.Section(all);
            foreach (var l in Levels)
                if (l.IsGallery)
                    l.Name = "gallery";
                else if (Outside(l.Cells) || l.Cells.Count(sky.IsOver) >= Most * l.Cells.Count)
                    (l.Name, l.Role) = ("weather deck", Analysis.Role.Exterior);
                else
                    l.Name = exterior ? "weather deck" : Analysis.Role.Deck(l.Roles.Count > 0 ? l.Roles : all.Where(r => r == all.Best));
            foreach (var same in Levels.GroupBy(l => l.Name).Where(n => n.Count() > 1).Select(n => n.ToList()).ToList())
                for (int i = 0; i < same.Count; i++)
                    same[i].Name = (i == 0 ? "lower " : i == same.Count - 1 ? "upper " : "middle ") + same[i].Name;
        }

        /// <summary>{station: the widest unbroken strip across there}: two walkways along both sides are each narrow.</summary>
        static Dictionary<int, int> Widths(HashSet<(int station, int side)> foot) => foot.GroupBy(f => f.station).ToDictionary(s => s.Key, s =>
        {
            int run = 0, best = 0, last = int.MinValue;
            foreach (int side in s.Select(f => f.side).OrderBy(x => x))
            {
                run = side == last + 1 ? run + 1 : 1;
                best = Math.Max(best, run);
                last = side;
            }
            return best;
        });
    }

    /// <summary>The sky over a grid: a cell has it when no block stands over it. (A walkway between rails is inside the envelope, but under no roof.)</summary>
    sealed class Sky
    {
        readonly Base6Directions.Direction m_up;
        readonly Dictionary<Vector3I, int> m_top = new Dictionary<Vector3I, int>(Vector3I.Comparer);

        public Sky(Grid g, Base6Directions.Direction up)
        {
            m_up = up;
            foreach (var c in g.Cells.Keys)
            {
                var column = Column(c);
                int h = Frame.Along(c, up);
                m_top[column] = m_top.TryGetValue(column, out int top) ? Math.Max(top, h) : h;
            }
        }

        Vector3I Column(Vector3I c) => c - Base6Directions.GetIntVector(m_up) * Frame.Along(c, m_up);
        public bool IsOver(Vector3I c) => !m_top.TryGetValue(Column(c), out int top) || top <= Frame.Along(c, m_up);
    }
}
