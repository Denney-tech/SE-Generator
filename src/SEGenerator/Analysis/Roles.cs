using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using Sandbox.Definitions;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// What tells a design's class: whether it's static, its thrust against its mass, its wheels and what it stands on.
    ///   ship      thrust; or a static grid that could fly (blueprints are often saved parked)
    ///   station   static; "base" with wheels, landing gear or drills and no thrust
    ///   rover     its wheels hold it up and its thrust, if any, only assists; or three driven by rotors and no thrust
    /// </summary>
    public sealed class ClassSignals
    {
        const double Flies = 8;                 // m/s² of thrust on its own mass: stations keep themselves in place with less than 5
        const double NearGround = 1.5;          // metres: a wheel's bottom this near the lowest block stands on the ground
        const double CarryMost = 250;           // tonnes a suspension carries in a rover; landing gear made of them carries more
        const double AssistMost = 2e6;          // newtons a suspension: above it the thrust isn't a rover's

        public readonly bool Static;
        public readonly double Thrust, Mass;
        public readonly int Suspensions, Stands;
        /// <summary>Wheel blocks by what carries them: suspension, rotor (driven), leg (it turns about the way up), piston, fixed.</summary>
        public readonly Tally<string> Wheels = new Tally<string>();
        /// <summary>The thrust along the wheels' up over the weight at 1 g, the tonnes on each suspension, and the share of its wheels that stand lowest; null with no suspension.</summary>
        public readonly double? Lift, TonnesEach, Low;

        /// <summary>A craft's own, by its thrust, mass and wheel count alone, or a design's, with how its wheels are mounted (carrier: its main grid).</summary>
        public ClassSignals(IReadOnlyList<Block> blocks, bool isStatic, Grid carrier = null)
        {
            Static = isStatic;
            Thrust = blocks.Sum(b => (b.Def?.Game as MyThrustDefinition)?.ForceMagnitude ?? 0.0);
            Mass = blocks.Sum(b => (double)(b.Def?.Game.Mass ?? 0));
            var suspensions = blocks.Where(b => b.Type == "MotorSuspension").ToList();
            Suspensions = suspensions.Count;
            Stands = blocks.Count(b => b.Type == "LandingGear" || b.Type == "Drill");
            if (carrier == null)
                return;

            var toCarrier = MatrixD.Invert(carrier.Pose);
            Vector3D At(Block b) => Vector3D.Transform(b.World, toCarrier);
            Vector3D Way(Block b, Direction own) => Vector3D.TransformNormal(Vector3D.TransformNormal(Base6Directions.GetVector(b.ToGrid(own)), b.Grid.Pose), toCarrier);
            Vector3D? up = null;
            if (suspensions.Count > 0)
            {
                // up is the way most suspensions travel, from their wheels toward the middle of the mass: one mounts either way round
                var ways = new Tally<Vector3I>();
                foreach (var b in suspensions)
                    ways.Add(Vector3I.Abs(Vector3I.Round((Vector3)Way(b, Direction.Forward))));
                up = new Vector3D(ways.Best);
                var wheels = blocks.Where(b => b.Type == "Wheel" && b.Grid.Joint?.Type == "MotorSuspension").Select(At).ToList();
                var middle = blocks.Aggregate(Vector3D.Zero, (sum, b) => sum + At(b) * (b.Def?.Game.Mass ?? 0)) / Math.Max(Mass, 1e-9);
                if (wheels.Count > 0 && (middle - wheels.Aggregate(Vector3D.Zero, (s, w) => s + w) / wheels.Count).Dot(up.Value) < 0)
                    up = -up;
            }
            var standing = new List<Block>();
            foreach (var b in blocks.Where(b => b.Type == "Wheel"))
            {
                var joint = b.Grid.Joint;
                string by = joint?.Type == "MotorStator" || joint?.Type == "MotorAdvancedStator" ? "rotor" : joint?.Type == "ExtendedPistonBase" || joint?.Type == "PistonBase" ? "piston"
                    : joint?.Type == "MotorSuspension" ? "suspension" : "fixed";
                if (by == "rotor" && up != null && Math.Abs(Way(joint, Direction.Up).Dot(up.Value)) > 0.7)
                    by = "leg";
                Wheels.Add(by);
                if (by == "suspension")
                    standing.Add(b);
            }
            if (up == null || Mass == 0)
                return;
            // the better of in air and in space
            var lifting = blocks.Where(b => b.Def?.Game is MyThrustDefinition && Way(b, Direction.Backward).Dot(up.Value) > 0.9).Select(b => (MyThrustDefinition)b.Def.Game).ToList();
            Lift = Math.Max(lifting.Sum(t => (double)t.ForceMagnitude * t.EffectivenessAtMinInfluence), lifting.Sum(t => (double)t.ForceMagnitude * t.EffectivenessAtMaxInfluence)) / (Mass * 9.81);
            TonnesEach = Mass / 1000 / Suspensions;
            double floor = blocks.Min(b => At(b).Dot(up.Value));
            Low = standing.Count == 0 ? 0 : (double)standing.Count(b => b.Def != null && At(b).Dot(up.Value) - floor <= NearGround + b.Def.Game.Size.X * b.Grid.CellSize / 2) / standing.Count;
        }

        /// <summary>It stands on its suspended wheels, and they can carry it.</summary>
        public bool OnWheels => Low >= 0.5 && TonnesEach <= CarryMost;

        public string Class
        {
            get
            {
                if (Static)
                    return Thrust > Flies * Math.Max(Mass, 1) ? "ship" : (Suspensions > 0 || Stands > 0) && Thrust == 0 ? "base" : "station";
                if (Lift != null && Suspensions >= 3)
                {
                    if (OnWheels && (Lift < 1 || Thrust < AssistMost * Suspensions))
                        return "rover";
                    if (!OnWheels)
                        return Thrust > 0 ? "ship" : "station";
                }
                if (Suspensions >= 3 && Thrust < AssistMost * Suspensions || Wheels["rotor"] >= 3 && Thrust == 0)
                    return "rover";
                return Thrust > 0 ? "ship" : "station";
            }
        }
    }

    /// <summary>The crew a design houses, as a likely range (the user sets the real numbers), and its passenger seats. Docked craft don't count.</summary>
    public sealed class Crew
    {
        // poses a character takes standing at a block: the screens there aren't a seat's
        static readonly HashSet<string> Standing = new HashSet<string> { "HelmCockpitPose", "HelmCockpitPoseSmall", "ConsoleModulePose" };

        /// <summary>Work stations: the seats that fly it, desks with chairs, and other seats with screens; every other seat is a passenger's.</summary>
        public readonly int Beds, Pods, Helms, Stations, Passengers;
        public int Low => Pods > 0 ? Math.Max(Pods, Helms > 0 ? 1 : 0) : Beds > 0 ? Beds : Stations > 0 ? 1 : 0;
        public int High => Pods + Beds > 0 ? Pods + Beds : Stations;
        public string Basis => Pods > 0 ? "the cryo pods (one each, to log out safely), up to beds and pods together" : Beds > 0 ? "the beds, one each"
            : "no beds or cryo pods: a pilot, up to every work station";

        /// <summary>A seat with nothing to do at it.</summary>
        public static bool IsPassengers(Block b) => b.Type == "Cockpit" && b.Family != "bathrooms" && b.Family != "desks" && !b.IsHelm
            && !(b.Def?.Game is MyCockpitDefinition seat && seat.ScreenAreas?.Count > 0 && !Standing.Contains(seat.CharacterAnimation ?? ""));

        public Crew(Model model)
        {
            foreach (var b in model.Main.Tree.SelectMany(g => g.Blocks))
                if (b.Type == "CryoChamber")
                {
                    if (b.Subtype.Contains("Bed"))
                        Beds++;
                    else
                        Pods++;
                }
                else if (b.Type == "Cockpit" && b.Family != "bathrooms")
                {
                    if (IsPassengers(b))
                        Passengers++;
                    else
                    {
                        Stations++;
                        Helms += b.IsHelm ? 1 : 0;
                    }
                }
        }
    }

    /// <summary>
    /// A design's role mix, from its tell-tale blocks (data/roles.json), and the sub-class nearest it (data/classes.json). A tell is a
    /// block type ("Drill"), the start of a block's key ("Cockpit/PassengerSeat") or a group ("turrets"). What any crewed design
    /// carries is taken off its count first, and each counts with diminishing returns.
    /// </summary>
    public sealed class Roles
    {
        static readonly Dictionary<string, Func<Block, bool>> Groups = new Dictionary<string, Func<Block, bool>>
        {
            ["turrets"] = b => b.Family == "turrets" || b.Family == "interior turrets",
            ["weapons"] = b => b.Family == "fixed guns" || b.Family == "launchers",
            ["heavy armour"] = b => b.Family == "heavy armour",
            ["cargo"] = b => b.Type == "CargoContainer",
            ["hydrogen tanks"] = b => b.Use.Purposes.Contains("hydrogen storage"),
            ["AI"] = b => b.Family == "AI automation",
            ["lab"] = b => b.Use.Zones.Contains("lab") || b.Family == "laboratory decor",
            ["farm"] = b => b.Family == "farms" || b.Family == "irrigation",
            ["domestic"] = b => b.Use.Themes.Contains("domestic") && b.Family != "light armour" && b.Family != "heavy armour",
        };
        static readonly JsonElement s_roles = Load("roles.json"), s_classes = Load("classes.json");

        /// <summary>How many blocks answer each tell.</summary>
        public readonly SortedDictionary<string, int> Tells = new SortedDictionary<string, int>(StringComparer.Ordinal);
        /// <summary>Each role's share, the strongest first.</summary>
        public readonly IReadOnlyList<KeyValuePair<string, double>> Mix;

        public Roles(IReadOnlyList<Block> blocks)
        {
            var roles = s_roles.EnumerateObject().Where(r => !r.Name.StartsWith("_")).ToList();
            foreach (var tell in roles.SelectMany(r => r.Value.GetProperty("tells").EnumerateObject()).Select(t => t.Name).Distinct())
                Tells[tell] = blocks.Count(b => Groups.TryGetValue(tell, out var group) ? group(b) : tell.Contains("/") ? b.Key.StartsWith(tell, StringComparison.Ordinal) : b.Type == tell);
            var scoring = s_roles.TryGetProperty("_scoring", out var s) ? s : default;
            bool Number(JsonElement of, string name, out double value)
            {
                value = 0;
                return of.ValueKind == JsonValueKind.Object && of.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetDouble(out value);
            }
            double least = Number(scoring, "saturate_per_blocks", out var per) ? 2 * Math.Max(1, Math.Sqrt(blocks.Count / per)) : 2;
            var strong = scoring.ValueKind == JsonValueKind.Object && scoring.TryGetProperty("relative", out var relative) && relative.ValueKind == JsonValueKind.True
                && s_roles.TryGetProperty("_strong", out var st) ? st : default;
            var usual = s_roles.TryGetProperty("_baseline", out var ub) ? ub : default;
            var scores = new Tally<string>();
            foreach (var role in roles)
            {
                double score = 0;
                foreach (var tell in role.Value.GetProperty("tells").EnumerateObject())
                {
                    double extra = Tells[tell.Name];
                    if (usual.ValueKind == JsonValueKind.Object && usual.TryGetProperty(tell.Name, out var kit))
                        extra -= kit[0].GetDouble() + kit[1].GetDouble() * blocks.Count / 1000.0;
                    if (extra > 0)
                        score += tell.Value.GetDouble() * (1 - Math.Exp(-extra / (Number(strong, tell.Name, out var many) ? Math.Max(least, many * blocks.Count / 1000.0) : least)));
                }
                if (score >= 1)
                    scores.Add(role.Name, score);
            }
            double total = scores.Total;
            Mix = scores.Ranked.Select(r => new KeyValuePair<string, double>(r.Key, r.Value / total)).ToList();
        }

        /// <summary>The crew a sub-class has.</summary>
        public static (int low, int high) CrewOf(string cls, string sub) => s_classes.GetProperty(cls).GetProperty("sub_classes").GetProperty(sub).TryGetProperty("crew", out var c)
            ? (c[0].GetInt32(), c[1].GetInt32()) : (0, 99);

        /// <summary>A class's sub-classes by how well their size and their emphasis fit, the best first.</summary>
        public IEnumerable<(string name, double score, double size, double role)> SubClasses(string cls, int blocks)
        {
            double weight = s_classes.TryGetProperty("_scoring", out var s) && s.TryGetProperty("sub_class_size_weight", out var w) ? w.GetDouble() : 0.4;
            return s_classes.GetProperty(cls).GetProperty("sub_classes").EnumerateObject().Select(sub =>
            {
                // 1 in the (log) middle of its range and 0.5 at its ends, so of overlapping ranges the one the size is central to leads
                double low = sub.Value.GetProperty("blocks")[0].GetDouble(), high = sub.Value.GetProperty("blocks")[1].GetDouble();
                double half = Math.Max(Math.Log(high / low) / 2, 1e-6), off = Math.Abs(Math.Log(blocks) - (Math.Log(low) + half));
                double size = off <= half ? 1 - 0.5 * off / half : 0.5 * Math.Exp(half - off);
                double role = 0.3;
                if (sub.Value.TryGetProperty("emphasis", out var e) && e.EnumerateObject().Any())
                {
                    var emphasis = e.EnumerateObject().ToDictionary(x => x.Name, x => x.Value.GetDouble());
                    double Length(IEnumerable<double> v) => Math.Sqrt(v.Sum(x => x * x)) is var l && l > 0 ? l : 1;
                    role = Mix.Sum(m => emphasis.TryGetValue(m.Key, out var x) ? x * m.Value : 0) / (Length(emphasis.Values) * Length(Mix.Select(m => m.Value)));
                }
                return (sub.Name, score: weight * size + (1 - weight) * role, size, role);
            }).OrderByDescending(x => x.score).ToList();
        }

        static JsonElement Load(string file)
        {
            using (var json = JsonDocument.Parse(File.ReadAllBytes(Path.Combine(Paths.Data, file))))
                return json.RootElement.Clone();
        }
    }
}
