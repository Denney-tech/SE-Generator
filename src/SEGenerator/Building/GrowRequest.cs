using System;
using System.Linq;
using SEGenerator.Blueprints;

namespace SEGenerator.Building
{
    /// <summary>A room to be built onto the hull, or an airlock to be cut through it.</summary>
    public sealed class GrowRequest
    {
        public const int FloorMost = 64;
        public const string Airlock = "airlock";

        static readonly string[] s_sides = { "auto", "port", "starboard", "fore", "aft" };

        /// <summary>The cells of floor it has at least.</summary>
        public int Floor { get; private set; }
        /// <summary>The side of the hull it goes on, or auto.</summary>
        public string Side { get; private set; } = "auto";
        /// <summary>Whether it comes with its image on the other side, or centred fore or aft; null: where the design mirrors.</summary>
        public bool? Mirrored { get; private set; } = false;
        /// <summary>The image is for the same as the room is; else it's a spare one.</summary>
        public bool TwinMatches { get; private set; }
        /// <summary>What it's for, or null.</summary>
        public string Zone { get; private set; }
        /// <summary>Cut through the hull, so that nothing stands out of it.</summary>
        public bool IsCut { get; private set; }

        /// <summary>Bolted on as a plain box, not finished as the hull is.</summary>
        public bool IsPlain { get; private set; }

        public bool IsAirlock => Zone == Airlock;

        /// <param name="said">FLOOR[:SIDE[:SYMMETRY[:TWIN[:ZONE[:HOW]]]]].</param>
        public static GrowRequest Read(string said)
        {
            var parts = said.Split(':').Select(p => p.Trim()).ToArray();
            string Part(int i, string usual) => parts.Length > i && parts[i] != "" ? parts[i].ToLowerInvariant() : usual;
            var r = new GrowRequest { Side = Part(1, "auto"), Zone = Part(4, null) };
            string symmetry = Part(2, "none"), twin = Part(3, "spare"), how = Part(5, "bolted");
            if (parts.Length > 6 || !int.TryParse(parts[0], out int floor) || floor < 1 || floor > FloorMost || !s_sides.Contains(r.Side) || !new[] { "auto", "mirror", "none" }.Contains(symmetry)
                || twin != "spare" && twin != "match" || how != "bolted" && how != "hull" && how != "plain")
                throw new UserError("--grow takes FLOOR[:SIDE[:auto|mirror|none[:spare|match[:ZONE[:bolted|hull|plain]]]]], FLOOR 1 to " + FloorMost + " cells, SIDE " + string.Join(", ", s_sides) + ", not \"" + said + "\"");
            r.Floor = floor;
            r.Mirrored = symmetry == "auto" ? (bool?)null : symmetry == "mirror";
            r.TwinMatches = twin == "match";
            r.IsCut = how == "hull";
            r.IsPlain = how == "plain";
            if (r.IsCut && !r.IsAirlock)
                throw new UserError("--grow: only an airlock is cut through the hull; other rooms are bolted on, or put into a stretch");
            return r;
        }

        public override string ToString() => "--grow " + Floor + (Zone == null ? "" : " (" + Zone + ")");
    }
}
