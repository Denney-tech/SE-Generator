using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using Sandbox.Definitions;
using VRage.Game;
using VRageMath;

namespace SEGenerator.Blueprints
{
    /// <summary>
    /// The same block in its other looks: one of the same type and grid size that does the same, by everything the game defines for it
    /// that isn't a look, and that is the same block: by its name without the words for a style, by its ports for a conveyor piece, or,
    /// where a block's use doesn't hang on its shape, by its variant group and how many cells it fills. A mod's block needs no name in
    /// common, nor may the function be the same where the catalogue says one is another restyled.
    /// </summary>
    public static class Looks
    {
        static readonly Regex s_styleWords = new Regex("SciFi|Scifi|Industrial|Reskin|Warfare2|Offroad");
        // what of a definition is a look or a sound
        static readonly Regex s_look = new Regex("Flame|Propeller|Sound|Emissive|Effect|Glare|Flare|Particle|Model|Icon|Material|Animation|Light|Colou?r|Texture|Screen|Font|Skin|Subpart|Dummy|Offset|TopPart|Wheel", RegexOptions.IgnoreCase);
        // ... and what of that is a use all the same (what a flame burns is asked of each place it's put)
        static readonly Regex s_use = new Regex("Effectiveness|EffectMultiplier|MaterialEfficiency|MaterialDeployCost|LightningRod|Flight|CutOutOffset|SensorOffset|LightRadius|LightReflectorRadius");
        // ... for one type: how fast a drill's head or a turbine's blades are drawn turning (MyShipDrill, MyWindTurbine), and where a solar panel's shape has its points
        static readonly HashSet<(string type, string field)> s_lookOf = new HashSet<(string, string)> { ("Drill", "Speed"), ("WindTurbine", "TurbineRotationSpeed"), ("WindTurbine", "TurbineSpinUpSpeed"), ("SolarPanel", "Pivots") };

        /// <summary>Types whose blocks do the same from any shape: not cockpits, terminals, doors, lights and screens, which people use.</summary>
        static readonly HashSet<string> s_byFunction = new HashSet<string>
        {
            "Thrust", "BatteryBlock", "Reactor", "HydrogenEngine", "SolarPanel", "WindTurbine", "OxygenTank", "OxygenGenerator", "CargoContainer", "Refinery", "Assembler", "Gyro", "JumpDrive",
            "UpgradeModule", "LargeGatlingTurret", "LargeMissileTurret", "InteriorTurret", "SmallGatlingGun", "SmallMissileLauncher", "SmallMissileLauncherReload", "Drill", "ShipWelder", "ShipGrinder",
            "RadioAntenna", "Beacon", "OreDetector", "ConveyorSorter", "Conveyor", "ConveyorConnector",
        };

        const double Alike = 0.01;                  // numbers this near are the same: the game rounds some of a reskin's

        static readonly Dictionary<string, IReadOnlyList<BlockDef>> s_known = new Dictionary<string, IReadOnlyList<BlockDef>>();
        static ILookup<(string type, MyCubeSize size), MyCubeBlockDefinition> s_blocks;

        internal static void Forget()
        {
            s_known.Clear();
            s_blocks = null;
        }

        /// <summary>A block's other looks, the nearest name first.</summary>
        public static IReadOnlyList<BlockDef> Of(BlockDef block)
        {
            if (s_known.TryGetValue(block.Key, out var known))
                return known;
            s_blocks = s_blocks ?? MyDefinitionManager.Static.GetAllDefinitions().OfType<MyCubeBlockDefinition>().ToLookup(d => (TypeOf(d), d.CubeSize));
            return s_known[block.Key] = s_blocks[(TypeOf(block.Game), block.Game.CubeSize)].Where(d => AreOne(block.Game, d)).Select(BlockDef.Of).Where(d => Fits(block, d))
                .OrderBy(d => d.Key.Contains("Seamless") ? 0 : 1).ThenByDescending(d => Likeness(block.Game.Id.SubtypeName, d.Game.Id.SubtypeName)).ThenBy(d => d.Key, StringComparer.Ordinal).ToList();
        }

        /// <summary>Whether a block does just what another does.</summary>
        public static bool DoesTheSame(MyCubeBlockDefinition a, MyCubeBlockDefinition b) => a.GetType() == b.GetType() && FieldsOf(a.GetType()).All(f => Same(f.GetValue(a), f.GetValue(b), 0) || s_lookOf.Contains((TypeOf(a), f.Name)));

        static string TypeOf(MyCubeBlockDefinition d) => d.Id.TypeId.ToString().Replace("MyObjectBuilder_", "");
        static string Plain(MyCubeBlockDefinition d) => s_styleWords.Replace(d.Id.SubtypeName == "" ? TypeOf(d) : d.Id.SubtypeName, "");
        static bool IsConveyor(MyCubeBlockDefinition d) => TypeOf(d) == "Conveyor" || TypeOf(d) == "ConveyorConnector";
        static bool IsModded(MyCubeBlockDefinition d) => d.Context?.IsBaseGame == false;
        /// <summary>The look a block has: its mod's, its DLC's, or the base game's.</summary>
        static string StyleOf(MyCubeBlockDefinition d) => IsModded(d) ? "mod:" + d.Context.ModId : d.DLCs?.FirstOrDefault() ?? "";

        static bool AreOne(MyCubeBlockDefinition a, MyCubeBlockDefinition b)
        {
            if (a == b || !b.Public)
                return false;
            if (Restyles(a, b) || Restyles(b, a))
                return true;
            if (!DoesTheSame(a, b))
                return false;
            if (IsConveyor(a) || Plain(a) == Plain(b))
                return true;                            // (a conveyor piece's ports are compared too)
            if (StyleOf(a) == StyleOf(b) || !s_byFunction.Contains(TypeOf(a)) || a.Size.Volume() != b.Size.Volume())
                return false;                           // (a mast and a dish reach as far, and are two blocks)
            return IsModded(a) || IsModded(b) || a.BlockVariantsGroup != null && a.BlockVariantsGroup == b.BlockVariantsGroup && TypeOf(a) != "CargoContainer";      // (lockers and shelves are containers too)
        }

        static bool Restyles(MyCubeBlockDefinition a, MyCubeBlockDefinition b) => Library.Of(a, BlockDef.KeyOf(a.Id)).Restyles.Contains(BlockDef.KeyOf(b.Id));

        static bool Fits(BlockDef a, BlockDef b) => b.Fault == null && (!IsConveyor(a.Game) || a.Game.Size == b.Game.Size && HavePortsAlike(a, b) && a.Key.Contains("Duct") == b.Key.Contains("Duct"));

        /// <summary>Whether two blocks have their conveyor ports in the same places.</summary>
        public static bool HavePortsAlike(BlockDef a, BlockDef b) => new HashSet<(Vector3I, Base6Directions.Direction)>(a.Ports.Select(p => (p.Cell, p.Direction))).SetEquals(b.Ports.Select(p => (p.Cell, p.Direction)));

        static readonly Dictionary<Type, List<FieldInfo>> s_fields = new Dictionary<Type, List<FieldInfo>>();

        /// <summary>What a type of block adds to what every block has, but for its looks.</summary>
        static List<FieldInfo> FieldsOf(Type type)
        {
            if (s_fields.TryGetValue(type, out var fields))
                return fields;
            return s_fields[type] = type.GetFields(BindingFlags.Instance | BindingFlags.Public).Where(f => typeof(MyCubeBlockDefinition).IsAssignableFrom(f.DeclaringType) && f.DeclaringType != typeof(MyCubeBlockDefinition) && (!s_look.IsMatch(f.Name) || s_use.IsMatch(f.Name))).ToList();
        }

        static bool Same(object a, object b, int depth)
        {
            const int Deepest = 4;
            if (a == null || b == null)
                return a == b;
            if (ReferenceEquals(a, b) || a.Equals(b))
                return true;
            if (a.GetType() != b.GetType())
                return false;
            if (a is MyDefinitionBase da)
                return da.Id == ((MyDefinitionBase)b).Id;
            if (a is float || a is double)
            {
                double x = Convert.ToDouble(a, CultureInfo.InvariantCulture), y = Convert.ToDouble(b, CultureInfo.InvariantCulture);
                return Math.Abs(x - y) <= Alike * Math.Max(Math.Abs(x), Math.Abs(y));
            }
            if (a is string || a.GetType().IsPrimitive || a.GetType().IsEnum || depth == Deepest)
                return false;
            if (a is IEnumerable all)
            {
                var (one, other) = (all.Cast<object>().ToList(), ((IEnumerable)b).Cast<object>().ToList());
                return one.Count == other.Count && one.Zip(other, (x, y) => Same(x, y, depth + 1)).All(s => s);
            }
            var parts = a.GetType().GetFields(BindingFlags.Instance | BindingFlags.Public).Where(f => !s_look.IsMatch(f.Name)).ToList();
            return parts.Count > 0 && parts.All(f => Same(f.GetValue(a), f.GetValue(b), depth + 1));
        }

        /// <summary>How much of two names is the same, in order: 0 to 1.</summary>
        static double Likeness(string a, string b)
        {
            var row = new int[b.Length + 1];
            foreach (char c in a)
                for (int j = 1, corner = 0; j <= b.Length; j++)
                {
                    int above = row[j];
                    row[j] = c == b[j - 1] ? corner + 1 : Math.Max(above, row[j - 1]);
                    corner = above;
                }
            return a.Length + b.Length == 0 ? 1 : 2.0 * row[b.Length] / (a.Length + b.Length);
        }
    }
}
