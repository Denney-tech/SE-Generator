using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>One lengthening of the hull: where it's cut, by how many cells, and what the new section is made of.</summary>
    public sealed class StretchRequest
    {
        internal const int Longest = 20;
        internal const int FitsUsually = 4;

        /// <summary>"auto" (the best cut through a room), "bay" (... through machinery), a share of the length from the bow ("0.5", "50%"), or a station: a slice's own coordinate.</summary>
        public string At = "auto";
        /// <summary>Cells.</summary>
        public int By;
        /// <summary>What the cut breaks is mended, as a builder would; else only a cut that breaks nothing is made.</summary>
        public bool Moulded;
        /// <summary>The slice's conveyors are repeated, not floored over and their lines joined again.</summary>
        public bool? CopiesFloor;
        /// <summary>The hull's runs that end at the cut from ahead go on through the new section; null: where sun blocks are added, whose rows lie on them.</summary>
        public bool? CarriesRuns;
        /// <summary>Each column of the hull is parted where that shows least, near the station.</summary>
        public bool Notches = true;
        /// <summary>The slice's armour with nothing but armour round it is repeated, not left out for machines and conveyors.</summary>
        public bool FillsInterior;
        /// <summary>The way it grows, where not forward.</summary>
        public Direction? Way;
        /// <summary>A cut across the design's own mirror axis is made on the other side too.</summary>
        public bool BothSides = true;

        /// <summary>What the new section is for, from the end that grows on: each has a share of its length.</summary>
        public IReadOnlyList<string> Zones = new string[0];
        /// <summary>The zones to be walled in.</summary>
        HashSet<string> m_walled = new HashSet<string>();
        public bool IsWalled(string zone) => m_walled.Contains(zone);
        /// <summary>A walled zone takes the corridor, between two bulkheads; else it's a room beside it.</summary>
        public bool Across;
        /// <summary>The hull's notches beside such a room are filled, which makes it a cell wider.</summary>
        public bool Widens = true;
        /// <summary>The section's interior is opened into its zones at the walk's level, out to the hull's skin.</summary>
        public bool OpensInterior;
        /// <summary>A pit beside the walk of a zone is made floor.</summary>
        public bool Levels;

        /// <summary>A part of the hull grown out on both sides, or up and down: by its cells each way, and the stations of the source, where not the zones'.</summary>
        public readonly struct Bulge
        {
            public readonly bool Up;
            public readonly int By;
            public readonly (int from, int to)? Stations;

            public Bulge(bool up, int by, (int, int)? stations)
            {
                Up = up;
                By = by;
                Stations = stations;
            }
        }

        const int BulgesMost = 3;
        public readonly List<Bulge> Bulges = new List<Bulge>();
        /// <summary>The cells a wedge at a bulge's end runs along for each cell out.</summary>
        public int Smooth = 2;

        const int CockpitMost = 15;
        /// <summary>The cells the foremost cockpit's room is to be wide inside.</summary>
        public int Cockpit { get; private set; }
        /// <summary>A room whose corridor pieces, closed on their sides, are taken out for floor.</summary>
        internal HashSet<Vector3I> Clears;

        /// <summary>The steps growing left in the hull's skin are smoothed.</summary>
        public bool Fair { get; private set; }
        /// <summary>Fittings taken out of the skin first: a type of block, and the sides of the hull it faces out of.</summary>
        public readonly List<(string type, string[] places)> Drops = new List<(string, string[])>();
        internal static readonly string[] Places = { "top", "bottom", "sides", "ends" };

        const int DecksMost = 4;
        /// <summary>Whole new decks on top, under the roof; and the last one's rooms.</summary>
        public int Decks { get; private set; }
        public IReadOnlyList<string> DeckZones { get; private set; } = new string[0];
        static readonly HashSet<string> s_deckZones = new HashSet<string> { "quarters", "galley", "mess hall", "lounge", "cabin", "office", "medbay", "lab", "armory" };
        // what a deck's room is given, for those that aren't told otherwise
        static readonly Dictionary<string, string[]> s_brings = new Dictionary<string, string[]> { ["galley"] = new[] { "food processors=+1", "kitchens=+1" }, ["mess hall"] = new[] { "couches=+2" } };
        /// <summary>The targets that go with a deck's rooms.</summary>
        internal IEnumerable<(string target, string value)> Brings => DeckZones.Where(s_brings.ContainsKey).SelectMany(z => s_brings[z]).Select(t => (t.Split('=')[0], t.Split('=')[1]));

        /// <summary>Decks alone, or on top of another stretch.</summary>
        internal static void AddDecks(List<StretchRequest> to, string said) => First(to).Decks = CountOf(said);
        /// <summary>A wider cockpit alone, or on another stretch.</summary>
        internal static void AddCockpit(List<StretchRequest> to, string said) => First(to).Cockpit = CellsOf(said);

        internal static void AddFair(List<StretchRequest> to) => First(to).Fair = true;

        static StretchRequest First(List<StretchRequest> of)
        {
            if (of.Count == 0)
                of.Add(new StretchRequest { Moulded = true });
            return of[0];
        }

        static int CellsOf(string said) => int.TryParse(said, NumberStyles.None, CultureInfo.InvariantCulture, out int n) && n >= 1 && n <= CockpitMost ? n : throw new UserError("a cockpit is made 1 to " + CockpitMost + " cells wide, not \"" + said + "\"");

        static int CountOf(string said) => int.TryParse(said, NumberStyles.None, CultureInfo.InvariantCulture, out int n) && n <= DecksMost ? n : throw new UserError("new decks are 0 to " + DecksMost + ", not \"" + said + "\"");

        /// <summary>The section that is a new deck.</summary>
        internal static StretchRequest Deck(Direction up, IReadOnlyList<string> zones) => new StretchRequest { By = Section.DeckHeight, Moulded = true, Way = up, BothSides = false, DeckZones = zones };

        /// <summary>One side of a bulge.</summary>
        internal StretchRequest Outward(int by, Direction way) => new StretchRequest { By = by, Moulded = true, Way = way, BothSides = false, Smooth = Smooth, Clears = Clears };

        /// <summary>The tries at a longer section, a cell at a time, while targets stay short or what's added stands out of its place.</summary>
        public int Fits;
        /// <summary>... in the source's proportions: the hull widens along with its length.</summary>
        public bool Proportional;
        /// <summary>The stations it may be cut at, where that's not left to it.</summary>
        internal (int from, int to)? Among { get; private set; }
        internal StretchRequest Between(int one, int other)
        {
            var cut = (StretchRequest)MemberwiseClone();
            cut.Among = (Math.Min(one, other), Math.Max(one, other));
            return cut;
        }
        /// <summary>It's the widening that goes with another stretch.</summary>
        internal bool IsWidening { get; private set; }

        internal StretchRequest Of(int by, int decks)
        {
            var other = (StretchRequest)MemberwiseClone();
            other.By = by;
            other.Decks = decks;
            return other;
        }

        /// <summary>A cut along the hull's middle that makes it wider on both sides.</summary>
        internal static StretchRequest Sideways(Direction right, int by) => new StretchRequest { By = by, Moulded = true, Way = right, m_isTold = true, IsWidening = true };

        // {zone: the cells of floor along the way it takes at least, if not one}
        static readonly Dictionary<string, int> s_floors = new Dictionary<string, int> { ["captain cabin"] = 2, ["officer cabin"] = 2, ["cryo room"] = 2, ["production"] = 4, ["quarters"] = 2, ["mess hall"] = 3 };
        static readonly HashSet<string> s_zones = new HashSet<string> { "galley", "farm", "quarters", "bathroom", "suite", "captain cabin", "officer cabin", "cabin", "guest cabin", "cryo room", "medbay", "office", "lounge", "lab", "armory",
            "bridge", "production", "airlock", "locker room", "mess hall", "cargo hold", "engineering", "spare" };
        internal static int FloorOf(string zone) => s_floors.TryGetValue(zone, out int cells) ? cells : 1;
        /// <summary>A zone two decks tall.</summary>
        internal static bool IsTall(string zone) => zone == "production";
        /// <summary>The cells its zones and their bulkheads take at least.</summary>
        internal int Shortest => Zones.Sum(FloorOf) + (Across ? Zones.Where(IsWalled).Count() + Enumerable.Range(0, Zones.Count).Count(i => IsWalled(Zones[i]) && (i == 0 || !IsWalled(Zones[i - 1]))) : 0);

        bool m_isTold;                                  // BothSides was asked for
        internal bool MustMirror => m_isTold && BothSides;

        const string Usage = "--stretch takes AT:CELLS[:moulded][:floor=fill|copy][:runs=carry|profile][:interior=void|fill][:axis=x+][:mirror=both|one]"
            + "[:zone=A+B[:rooms=open|enclosed|A][:walls=side|across][:widen=0|1][:interior=open][:level=walk]][:fit[=N][:prop]][:bulge=N[@A..B]][:bulgeh=N[@A..B]][:cockpit=CELLS][:smooth=0..3][:decks=N[:deckzones=A+B]][:fair[:drop=TYPE@PLACES]], AT auto, bay, a share from the bow (0.5, 50%) or a station, CELLS 1 to 20; several are joined by |";

        /// <summary>One stretch, or several with "|" between them.</summary>
        public static IEnumerable<StretchRequest> Read(string text) => (text ?? "").Split('|').Select(t => One(t.Trim())).ToList();

        static StretchRequest One(string text)
        {
            var parts = text.Split(':');
            if (parts.Length < 2 || parts[0] == "" || !int.TryParse(parts[1], NumberStyles.None, CultureInfo.InvariantCulture, out int by) || by < 1 || by > Longest || !IsPlace(parts[0]))
                throw new UserError(Usage + ", not \"" + text + "\"");
            var r = new StretchRequest { At = parts[0], By = by };
            string rooms = null;
            foreach (string p in parts.Skip(2))
                switch (p)
                {
                    case "moulded": r.Moulded = true; break;
                    case "fit": r.Fits = FitsUsually; break;
                    case "prop": r.Proportional = true; break;
                    case "floor=fill": r.CopiesFloor = false; break;
                    case "floor=copy": r.CopiesFloor = true; break;
                    case "cut=flat": r.Notches = false; break;
                    case "cut=notched": r.Notches = true; break;
                    case "runs=auto": r.CarriesRuns = null; break;
                    case "runs=carry": r.CarriesRuns = true; break;
                    case "runs=profile": r.CarriesRuns = false; break;
                    case "interior=void": r.FillsInterior = false; break;
                    case "interior=fill": r.FillsInterior = true; break;
                    case "interior=open": r.OpensInterior = true; break;
                    case "level=walk": r.Levels = true; break;
                    case "walls=side": r.Across = false; break;
                    case "walls=across": r.Across = true; break;
                    case "widen=0": r.Widens = false; break;
                    case "widen=1": r.Widens = true; break;
                    case "mirror=both": (r.BothSides, r.m_isTold) = (true, true); break;
                    case "mirror=one": (r.BothSides, r.m_isTold) = (false, true); break;
                    case string z when z.StartsWith("zone="): r.Zones = z.Substring(5).Split('+').Select(n => n.Trim()).ToList(); break;
                    case string f when f.StartsWith("fit=") && int.TryParse(f.Substring(4), NumberStyles.None, CultureInfo.InvariantCulture, out int fits) && fits > 0 && fits <= Longest: r.Fits = fits; break;
                    case string c when c.StartsWith("cockpit="): r.Cockpit = CellsOf(c.Substring(8)); break;
                    case string d when d.StartsWith("decks="): r.Decks = CountOf(d.Substring(6)); break;
                    case "fair": r.Fair = true; break;
                    case string d when d.StartsWith("drop="):
                        var (type, at) = (d.Substring(5).Split('@')[0], d.Split('@').Skip(1).FirstOrDefault()?.Split('+'));
                        if (type == "" || at == null || at.Any(x => !Places.Contains(x)))
                            throw new UserError("--stretch ...:drop=TYPE@PLACES takes a type of block (Searchlight, CameraBlock ...) and the sides it faces out of, " + string.Join(", ", Places) + " joined by +, not \"" + d + "\"");
                        r.Drops.Add((type, at));
                        break;
                    case string d when d.StartsWith("deckzones="): r.DeckZones = d.Substring(10).Split('+').Select(n => n.Trim()).ToList(); break;
                    case string w when w.StartsWith("rooms="): rooms = w.Substring(6); break;
                    case string s when s.StartsWith("smooth=") && int.TryParse(s.Substring(7), NumberStyles.None, CultureInfo.InvariantCulture, out int smooth) && smooth <= 3: r.Smooth = smooth; break;
                    case string b when Regex.Match(b, @"^bulge(?<up>h)?=(?<by>\d)(@(?<from>-?\d{1,5})\.\.(?<to>-?\d{1,5}))?$") is Match m && m.Success:
                        int Number(string name) => int.Parse(m.Groups[name].Value, CultureInfo.InvariantCulture);
                        if (Number("by") < 1 || Number("by") > BulgesMost)
                            throw new UserError("--stretch: a bulge is 1 to " + BulgesMost + " cells");
                        r.Bulges.Add(new Bulge(m.Groups["up"].Success, Number("by"), m.Groups["from"].Success ? (Number("from"), Number("to")) : ((int, int)?)null));
                        break;
                    default:
                        if (!p.StartsWith("axis=") || p.Length != 7)
                            throw new UserError(Usage + ", not \"" + p + "\"");
                        r.Way = WayOf(p.Substring(5));
                        break;
                }
            if (rooms != null && rooms != "open")
                r.m_walled = new HashSet<string>(rooms == "enclosed" ? r.Zones : rooms.Split('+').Select(z => z.Trim()));
            if (r.Zones.Count == 0 && (rooms != null || r.Across || r.OpensInterior || r.Levels))
                throw new UserError("--stretch: rooms, walls, interior=open and level say how the section's zones are made: it needs zone=A+B");
            r.Check();
            return r;
        }

        /// <param name="axis">x+, x-, y+ ... of the main grid; nothing for its length.</param>
        internal static Direction? WayOf(string axis)
        {
            if (axis == "")
                return null;
            if (axis.Length != 2 || "xyz".IndexOf(axis[0]) < 0 || "+-".IndexOf(axis[1]) < 0)
                throw new UserError("--stretch: a hull grows along x+, x-, y+, y-, z+ or z-, not \"" + axis + "\"");
            var way = Vector3I.Zero;
            way["xyz".IndexOf(axis[0])] = axis[1] == '+' ? 1 : -1;
            return Base6Directions.GetDirection(way);
        }

        /// <summary>The same with more zones, each a room of its own.</summary>
        internal StretchRequest WithRooms(IEnumerable<string> zones)
        {
            var other = (StretchRequest)MemberwiseClone();
            var more = zones.ToList();
            other.Zones = Zones.Concat(more).ToList();
            other.m_walled = new HashSet<string>(m_walled.Concat(more));
            other.Check();
            return other;
        }

        void Check()
        {
            foreach (string z in Zones.Where(z => !s_zones.Contains(z)))
                throw new UserError("--stretch: no zone is called \"" + z + "\"; there are " + string.Join(", ", s_zones));
            if (DeckZones.FirstOrDefault(z => !s_deckZones.Contains(z)) is string none)
                throw new UserError("--stretch: a new deck has no \"" + none + "\"; its rooms are " + string.Join(", ", s_deckZones));
            if (DeckZones.Count > 0 && Decks == 0)
                throw new UserError("--stretch: deckzones are a new deck's rooms: it needs decks=N");
            if (Drops.Count > 0 && !Fair)
                throw new UserError("--stretch: drop takes fittings out before the skin is faired: it needs fair");
            if (m_walled.FirstOrDefault(z => !Zones.Contains(z)) is string other)
                throw new UserError("--stretch ...:rooms= takes open, enclosed, or those of its zones to wall in, not \"" + other + "\"");
            if (OpensInterior && m_walled.Count > 0 && !Across)
                throw new UserError("--stretch: interior=open leaves no space beside the corridor for a room; walls=across walls the corridor itself");
            if (Zones.Count > 0 && !Moulded)
                throw new UserError("--stretch: zones need a moulded section");
            if (Zones.Count == 0 && Bulges.Any(b => b.Stations == null))
                throw new UserError("--stretch: a bulge is for the section's zones (zone=A+B), or for stations of the source: bulge=N@A..B");
            if (Fits > 0 && !Moulded || Proportional && Fits == 0)
                throw new UserError("--stretch: " + (Fits > 0 ? "fit needs a moulded section" : "prop goes with fit"));
            if (Shortest > Longest)
                throw new UserError("--stretch: " + string.Join(", ", Zones) + " take " + Shortest + " cells" + (Across ? " with their bulkheads" : "") + ", and a section is " + Longest + " at most");
            if (Shortest > By && Fits == 0)
                throw new UserError("--stretch: " + string.Join(", ", Zones) + " take " + Shortest + " cells" + (Across ? " with their bulkheads" : "") + ", not " + By + (Moulded ? "; --stretch AT:CELLS:moulded:fit makes it as long as they need" : ""));
        }

        static bool IsPlace(string at) => at == "auto" || at == "bay" || Share(at) != null || Station(at) != null;

        internal static double? Share(string at)
        {
            bool percent = at.EndsWith("%");
            return (percent || at.Contains(".")) && double.TryParse(at.TrimEnd('%'), NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out double f) && (percent ? f /= 100 : f) <= 1 ? f : (double?)null;
        }

        internal static int? Station(string at) => int.TryParse(at, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out int t) ? t : (int?)null;

        /// <summary>The same cut, on its own side alone.</summary>
        internal StretchRequest OnOneSide
        {
            get
            {
                var other = (StretchRequest)MemberwiseClone();
                other.BothSides = false;
                return other;
            }
        }

        /// <summary>The same cut from the hull's other side.</summary>
        internal StretchRequest Opposite(int station)
        {
            var other = (StretchRequest)MemberwiseClone();
            other.At = station.ToString(CultureInfo.InvariantCulture);
            other.Way = Base6Directions.GetFlippedDirection(Way.Value);
            other.BothSides = false;
            return other;
        }
    }
}
