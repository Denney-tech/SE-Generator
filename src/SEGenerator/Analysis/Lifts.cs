using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Common.ObjectBuilders;
using Sandbox.Definitions;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// A lift: a mechanism that carries people (the game has no true elevators). A piston, rotor or hinge, on any grid, whose head
    /// carries a platform: at most PlatformMost blocks, with something to stand on and something people use (railings, buttons, or a
    /// name that says lift, elevator or ramp), and nothing that makes it a machine; equipment only when its name says it's a lift.
    /// Whether it joins two places is asked once the rooms are known.
    /// </summary>
    public sealed class Lift
    {
        const int PlatformMost = 120;
        const double VerticalDegrees = 10;
        const double ShaftLeast = 2.5;          // metres: one that travels a large cell up is built like an elevator
        const int TurnSteps = 8;                // a free rotor's positions round its turn
        const double ArcStep = Math.PI / 18;

        static readonly HashSet<string> Pistons = new HashSet<string> { "PistonBase", "ExtendedPistonBase" };
        static readonly HashSet<string> Rotors = new HashSet<string> { "MotorStator", "MotorAdvancedStator" };
        static readonly string[] Named = { "lift", "elevator", "elevater", "ramp", "gangway", "boarding" };
        static readonly HashSet<string> Stand = new HashSet<string> { "light armour", "heavy armour", "armour panels", "floors and structural", "catwalks",
            "corridors and passages", "stairs and ramps" };
        static readonly HashSet<string> Used = new HashSet<string> { "railings and trim", "button panels", "control and access panels" };
        static readonly HashSet<string> Machine = new HashSet<string> { "drills", "welders", "grinders", "turrets", "interior turrets", "fixed guns",
            "launchers", "thrusters", "hangar doors", "tool rigs" };
        static readonly HashSet<string> Equipment = new HashSet<string> { "solar", "wind", "cargo", "gas", "power storage", "power generation", "production",
            "docking", "projectors", "warheads" };

        public Block Joint { get; private set; }
        /// <summary>vertical, horizontal or inclined (a piston's), or arc.</summary>
        public string Kind { get; private set; }
        /// <summary>The way it travels or the axis it turns on, in the main grid's axes, and its angle from up (degrees).</summary>
        public Vector3D Axis { get; private set; }
        public double Angle { get; private set; }
        /// <summary>From where to where it goes and where it stands: metres, or degrees of an arc.</summary>
        public double From { get; private set; }
        public double To { get; private set; }
        public double At { get; private set; }
        public bool Automated { get; private set; }
        /// <summary>Its name says it carries people; a rotor with no limits.</summary>
        public bool IsNamed { get; private set; }
        public bool Free { get; private set; }
        /// <summary>The blocks it carries.</summary>
        public int Blocks { get; private set; }
        /// <summary>The main grid's cells its platform stands in, passes through, and stands in at each of its positions.</summary>
        public HashSet<Vector3I> Platform { get; private set; }
        public HashSet<Vector3I> Swept { get; private set; }
        public List<HashSet<Vector3I>> Positions { get; private set; }

        public static List<Lift> Find(Model model, Direction up, Automation automation)
        {
            var lifts = new List<Lift>();
            foreach (var g in model.Grids)
                foreach (var joint in g.Blocks.Where(b => Pistons.Contains(b.Type) || Rotors.Contains(b.Type)))
                {
                    var head = g.Children.FirstOrDefault(c => c.Joint == joint);
                    if (head == null)
                        continue;
                    var carried = head.Tree.SelectMany(t => t.Blocks).ToList();
                    var families = new HashSet<string>(carried.Select(b => b.Family));
                    string name = (joint.Name ?? "").ToLowerInvariant();
                    bool named = Named.Any(name.Contains);
                    if (carried.Count > PlatformMost || families.Overlaps(Machine) || !families.Overlaps(Stand) || !(named || families.Overlaps(Used)) || !named && families.Overlaps(Equipment))
                        continue;
                    var toMain = MatrixD.Invert(model.Main.Pose);
                    var axis = Vector3D.Normalize(Vector3D.TransformNormal(Vector3D.TransformNormal(Base6Directions.GetVector(joint.ToGrid(Direction.Up)), g.Pose), toMain));
                    var lift = new Lift
                    {
                        Joint = joint, Axis = axis, IsNamed = named, Blocks = carried.Count,
                        Angle = MathHelper.ToDegrees(Math.Acos(Math.Min(1, Math.Abs(axis.Dot(Base6Directions.GetVector(up)))))),
                        Automated = automation.ActedOn.ContainsKey(joint),
                    };
                    var points = carried.SelectMany(b => b.Cells().Select(c => Vector3D.Transform(Vector3D.Transform(new Vector3D(c) * b.Grid.CellSize, b.Grid.Pose), toMain))).ToList();
                    if (Pistons.Contains(joint.Type) ? lift.Slides(points, model.Main.CellSize) : lift.Swings(points, model.Main.CellSize, Vector3D.Transform(Vector3D.Transform(
                            new Vector3D(joint.Centre) * g.CellSize, g.Pose), toMain) + axis * g.CellSize / 2))
                        lifts.Add(lift);
                }
            return lifts;
        }

        static Vector3I Cell(Vector3D metres, double cell) => new Vector3I((int)Math.Round(metres.X / cell), (int)Math.Round(metres.Y / cell), (int)Math.Round(metres.Z / cell));
        static HashSet<Vector3I> Cells(IEnumerable<Vector3I> cells) => new HashSet<Vector3I>(cells, Vector3I.Comparer);

        /// <summary>A piston's: its saved limits, or all its range when automation moves it (limits are what timers change) or its name says lift.</summary>
        bool Slides(List<Vector3D> points, double cell)
        {
            var saved = (MyObjectBuilder_PistonBase)Joint.Data;
            var range = Joint.Def?.Game as MyPistonBaseDefinition;
            bool all = Automated || IsNamed || saved.MinLimit == null || saved.MaxLimit == null;
            From = all ? range?.Minimum ?? 0 : saved.MinLimit.Value;
            To = all ? range?.Maximum ?? (Joint.Grid.Large ? 10 : 2) : saved.MaxLimit.Value;
            At = saved.CurrentPosition;
            Kind = Angle <= VerticalDegrees ? "vertical" : Angle >= 90 - VerticalDegrees ? "horizontal" : "inclined";
            Platform = Cells(points.Select(p => Cell(p, cell)));
            HashSet<Vector3I> Moved(double to) => Cells(Platform.Select(c => Cell(new Vector3D(c) * cell + (to - At) * Axis, cell)));
            int steps = Math.Max(1, (int)Math.Ceiling(Math.Abs(To - From) / (cell / 2)));
            Swept = Cells(Enumerable.Range(0, steps + 1).SelectMany(k => Moved(From + (To - From) * k / steps)));
            Positions = new List<HashSet<Vector3I>> { Moved(From), Moved(To) };
            return true;
        }

        /// <summary>A rotor's or hinge's platform, swung between its limits. One held at an angle moves nothing: it tilts what it carries. One with no
        /// limits is a lift only when named so.</summary>
        bool Swings(List<Vector3D> points, double cell, Vector3D pivot)
        {
            var saved = (MyObjectBuilder_MotorStator)Joint.Data;
            double low = saved.MinAngle ?? double.NaN, high = saved.MaxAngle ?? double.NaN, now = saved.CurrentAngle;
            Free = !saved.LimitsActive || double.IsNaN(low) || double.IsNaN(high);
            if (Free ? !IsNamed : Math.Abs(high - low) < 1e-3)
                return false;
            HashSet<Vector3I> Turned(double angle)
            {
                var turn = MatrixD.CreateFromAxisAngle(Axis, angle - now);
                return Cells(points.Select(p => Cell(pivot + Vector3D.TransformNormal(p - pivot, turn), cell)));
            }
            Kind = "arc";
            Automated |= IsNamed;
            double from = Free ? now : Math.Min(low, high), to = Free ? now + 2 * Math.PI : Math.Max(low, high);
            int steps = Math.Max(1, (int)Math.Ceiling((to - from) / ArcStep));
            Platform = Turned(now);
            Swept = Cells(Enumerable.Range(0, steps + 1).SelectMany(k => Turned(from + (to - from) * k / steps)));
            Positions = (Free ? Enumerable.Range(0, TurnSteps).Select(k => now + 2 * Math.PI * k / TurnSteps) : new[] { low, high }).Select(Turned).ToList();
            From = MathHelper.ToDegrees(from);
            To = MathHelper.ToDegrees(to);
            At = MathHelper.ToDegrees(now);
            return true;
        }

        /// <summary>The vertical lifts' shafts: {cell: the way it travels}. One parts the floors it serves, as a ladder does.</summary>
        public static Dictionary<Vector3I, Vector3I> Shafts(IEnumerable<Lift> lifts)
        {
            var shafts = new Dictionary<Vector3I, Vector3I>(Vector3I.Comparer);
            foreach (var l in lifts.Where(l => l.Kind == "vertical" && Math.Abs(l.To - l.From) >= ShaftLeast))
                foreach (var c in l.Swept.Where(c => !l.Platform.Contains(c)))
                    shafts[c] = Vector3I.Round((Vector3)l.Axis);
            return shafts;
        }
    }
}
