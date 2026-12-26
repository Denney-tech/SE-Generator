using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text.Json;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// The thresholds that part one use of a room from another, which the owner may tune by what they said of their designs' rooms (generator/data/tuning.json).
    /// Volumes are in m³, where a large cell has 15.625.
    /// </summary>
    public static class Tuned
    {
        public sealed class Threshold
        {
            /// <summary>As tuning.json has it.</summary>
            public readonly string Name, Label;
            public readonly double Usual;
            /// <summary>The values a preview tries.</summary>
            public readonly IReadOnlyList<double> Tries;
            public double Value { get; internal set; }

            internal Threshold(string name, string label, double usual, params double[] tries)
            {
                (Name, Label, Usual, Tries, Value) = (name, label, usual, tries, usual);
                s_all.Add(this);
            }

            public static implicit operator double(Threshold t) => t.Value;
        }

        const double Cell = 15.625;
        static readonly List<Threshold> s_all = new List<Threshold>();
        public static IReadOnlyList<Threshold> All => s_all;

        public static readonly Threshold Outweigh = new Threshold("layout.BED_OUTWEIGH", "another use outweighs a room's beds by this many times their votes", 2, 1.5, 2, 3, 4);
        public static readonly Threshold Strong = new Threshold("layout.STRONG", "a vote this strong is a use of its own", 6, 4, 5, 6, 8);
        public static readonly Threshold Lockers = new Threshold("layout.LOCKER_W", "lockers' storage vote outside a locker room", 0.5, 0.25, 0.5, 1);
        public static readonly Threshold ChangingLeast = new Threshold("layout.LOCKER_ROOM_M3", "a locker room's least air (m3)", 6 * Cell, 3 * Cell, 6 * Cell, 10 * Cell);
        public static readonly Threshold CrewModuleMost = new Threshold("layout.CREW_MODULE_M3", "a crew module's most air (m3)", 32 * Cell, 16 * Cell, 32 * Cell, 64 * Cell);
        public static readonly Threshold MaintenanceMost = new Threshold("layout.MAINTENANCE_M3", "a maintenance space's most air (m3)", 8 * Cell, 4 * Cell, 8 * Cell, 16 * Cell);
        public static readonly Threshold Thin = new Threshold("layout.HALL_DENSITY", "a hub is a hall under this many votes a cell", 0.15, 0.1, 0.15, 0.25);
        public static readonly Threshold AirlockMost = new Threshold("layout.AIRLOCK_MOST", "an airlock's air, at most, in typical airlocks", 2, 1.5, 2, 3);
        public static readonly Threshold Headroom = new Threshold("layout.CLEAR_M", "headroom a hangar needs for craft (m)", 4.5, 3.5, 4.5, 6);
        public static readonly Threshold Misfit = new Threshold("passes.interior.INTERIOR_MISS", "a sub-class the interior doesn't fit keeps this share", 0.5, 0.25, 0.5, 0.75);

        static readonly string s_file = Path.Combine(Paths.Data, "tuning.json");

        static Tuned()
        {
            foreach (var t in Kept)
                Find(t.Key).Value = t.Value;
        }

        /// <summary>{a threshold: the value the owner gave it}.</summary>
        public static Dictionary<string, double> Kept => Corrections.Json(s_file) is JsonElement file && file.ValueKind == JsonValueKind.Object
            ? file.EnumerateObject().Where(p => s_all.Any(t => t.Name == p.Name) && p.Value.ValueKind == JsonValueKind.Number).ToDictionary(p => p.Name, p => p.Value.GetDouble()) : new Dictionary<string, double>();

        /// <summary>An analysis holds while this is the same.</summary>
        public static string Stamp => string.Join(",", s_all.Select(t => t.Value.ToString("R", CultureInfo.InvariantCulture)));

        static Threshold Find(string name) => s_all.FirstOrDefault(t => t.Name == name) ?? throw new UserError("there's no threshold \"" + name + "\" to tune; there are " + string.Join(", ", s_all.Select(t => t.Name)));

        /// <summary>Gives a threshold another value from now on.</summary>
        public static void Put(string name, double value)
        {
            var t = Find(name);
            if (!(value > 0) || double.IsInfinity(value))
                throw new UserError(name + " takes a number over 0");
            Save(Kept.Where(k => k.Key != name).Append(new KeyValuePair<string, double>(name, value)));
            t.Value = value;                                        // (once it's kept)
        }

        /// <summary>Gives a threshold its usual value again, or all of them (null).</summary>
        public static void Reset(string name)
        {
            var some = name == null ? s_all : new List<Threshold> { Find(name) };
            Save(name == null ? new KeyValuePair<string, double>[0] : Kept.Where(k => k.Key != name));
            foreach (var t in some)
                t.Value = t.Usual;
        }

        static void Save(IEnumerable<KeyValuePair<string, double>> kept) => Paths.Write(s_file, JsonSerializer.SerializeToUtf8Bytes(kept.ToDictionary(k => k.Key, k => k.Value), new JsonSerializerOptions { WriteIndented = true }));
    }
}
