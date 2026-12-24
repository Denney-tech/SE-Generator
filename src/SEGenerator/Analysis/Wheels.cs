using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using Sandbox.Game.Entities.Cube;
using Sandbox.Game.EntityComponents;
using Sandbox.Game.GameSystems;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// A design's wheels as set and at their settings' most: the layout, speed, drive and power, thrust that helps them, and how they
    /// take load and speed up in the game's physics (SE Offline's WheelBench).
    /// </summary>
    public sealed class Wheels
    {
        /// <summary>A suspension and the wheel on it. Metres are in the design's axes from the main grid's origin.</summary>
        public sealed class Wheel
        {
            public Block Block, Tyre;
            public MyMotorSuspension Live;
            public double? Radius, Width;
            /// <summary>What hangs on the suspension (kilograms).</summary>
            public double Mass;
            public double Station, Lateral;
            /// <summary>The way it travels, in the main grid's axes, when that's square to them.</summary>
            public Vector3D Travel;
            internal Vector3D? Centre;
            /// <summary>What it asks for at rest and driving hardest (MW).</summary>
            public double Idle, Most;
        }

        public struct Axle { public double Station; public int Wheels, Drive, Steer; }

        /// <summary>How the rover does on flat ground at 1 g: with its springs' sag (metres), and the most mass they hold before one bottoms out.</summary>
        public sealed class Bench
        {
            public double Sag, Travel;
            public double? Holds;
            public bool Bottomed;
            public Run Driven, Assisted;
        }

        public sealed class Run
        {
            /// <summary>{metres a second: seconds to reach it}.</summary>
            public Dictionary<string, double> To;
            public double Top;
            public bool Tipped;
        }

        /// <summary>Wheels by what carries them: suspension, rotor (driven), hinge or piston (a leg, or a suspension of its own), fixed (a bumper or a skid).</summary>
        public readonly Tally<string> Mounts = new Tally<string>();
        public readonly List<Wheel> All = new List<Wheel>();
        public IEnumerable<Wheel> Driving => All.Where(w => w.Live.Propulsion);
        public IEnumerable<Wheel> Steering => All.Where(w => w.Live.Steering);
        public readonly List<Axle> Axles = new List<Axle>();
        public double Wheelbase => All.Max(w => w.Station) - All.Min(w => w.Station);
        public double Track => All.Max(w => w.Lateral) - All.Min(w => w.Lateral);
        /// <summary>The furthest one steers (radians).</summary>
        public double Steer => Steering.Select(w => (double)Math.Min(w.Live.MaxSteerAngle, w.Live.BlockDefinition.MaxSteer)).DefaultIfEmpty(0).Max();
        /// <summary>Metres a second: the slowest driving wheel's limit; the cap as set, and with the limits at their most.</summary>
        public readonly double Limit, Cap, MostCap;
        /// <summary>The driving push as set, and with every wheel driving at full power.</summary>
        public double Push => Driving.Sum(w => (double)w.Live.BlockDefinition.PropulsionForce * w.Live.Power);
        public double MostPush => All.Sum(w => (double)w.Live.BlockDefinition.PropulsionForce);
        /// <summary>Megawatts at rest, driving as set and at full power.</summary>
        public double Idle => All.Sum(w => w.Idle);
        public double Draw => Driving.Sum(w => w.Idle + (w.Most - w.Idle) * w.Live.Power);
        public double MostDraw => All.Sum(w => w.Most);

        /// <summary>Thrust in the wheels' own frame (newtons, the better of in space and in air): forward, brake, down, lift, lateral.</summary>
        public readonly Tally<string> Assist = new Tally<string>();
        public readonly double Weight;
        /// <summary>The bench's results as set and with the wheels' settings at their most; null when it couldn't run.</summary>
        public readonly Bench Set, Most;
        /// <summary>Suspensions that don't stand upright, which the bench leaves out.</summary>
        public readonly List<string> Skipped = new List<string>();
        /// <summary>The bench took the wheels' own up, not the design's.</summary>
        public readonly bool OwnUp;

        internal static Wheels Find(List<Stats.Part> parts, Model model, Frame frame, Stats stats)
        {
            var w = new Wheels(parts, model, frame, stats);
            return w.Mounts.Count > 0 || w.All.Count > 0 ? w : null;
        }

        Wheels(List<Stats.Part> parts, Model model, Frame frame, Stats stats)
        {
            var at = parts.ToDictionary(p => p.Block);
            var inverse = MatrixD.Invert(model.Main.Pose);
            Vector3D Axis(Base6Directions.Direction d) => Base6Directions.GetVector(d);
            Vector3D f = Axis(frame.Forward), u = Axis(frame.Up), r = Axis(frame.Right);
            foreach (var p in parts.Where(p => p.Block.Type == "Wheel"))
                Mounts.Add(MountOf(p.Block.Grid.Joint));
            foreach (var p in parts)
            {
                if (!(p.Fat is MyMotorSuspension live))
                    continue;
                var head = p.Block.Grid.Children.FirstOrDefault(c => c.Joint == p.Block);
                var tyre = head?.Blocks.FirstOrDefault(b => b.Type == "Wheel" && at.ContainsKey(b));
                All.Add(new Wheel
                {
                    Block = p.Block, Live = live, Tyre = tyre, Radius = tyre?.Def.Game.Size.X * tyre?.Grid.CellSize / 2.0, Width = tyre?.Def.Game.Size.Y * tyre?.Grid.CellSize,
                    Centre = tyre == null ? (Vector3D?)null : at[tyre].Centre, Mass = head?.Blocks.Where(at.ContainsKey).Sum(b => (double)at[b].Slim.GetMass()) ?? 0,
                    Station = p.Centre.Dot(f), Lateral = p.Centre.Dot(r),
                    Travel = Vector3D.TransformNormal(Vector3D.TransformNormal(Base6Directions.GetVector(p.Block.ToGrid(Base6Directions.Direction.Forward)), p.Block.Grid.Pose), inverse),
                    Idle = live.BlockDefinition.RequiredIdlePowerInput, Most = live.ResourceSink.MaxRequiredInputByType(MyResourceDistributorComponent.ElectricityId),
                });
            }
            if (All.Count == 0)
                return;
            Limit = Driving.Select(w => (double)w.Live.SpeedLimit).DefaultIfEmpty(0).Min() / 3.6;
            Cap = Math.Min(Limit, stats.TopSpeed);
            MostCap = Math.Min(360 / 3.6, stats.TopSpeed);
            foreach (double s in All.Select(w => Math.Round(w.Station / 1.25) * 1.25).Distinct().OrderBy(s => s))
            {
                var on = All.Where(w => Math.Abs(w.Station - s) <= 0.625).ToList();
                Axles.Add(new Axle { Station = s, Wheels = on.Count, Drive = on.Count(w => w.Live.Propulsion), Steer = on.Count(w => w.Live.Steering) });
            }

            // the wheels' own up, along which most of them travel, toward the centre of mass: a design's frame can read a rover wrong,
            // and a suspension mounts either way round
            Vector3D Centre(IEnumerable<Stats.Part> of) => of.Aggregate(Vector3D.Zero, (sum, p) => sum + p.Centre * p.Slim.GetMass()) / of.Sum(p => (double)p.Slim.GetMass());
            Vector3D up = All.Select(w => w.Travel).OrderByDescending(t => All.Count(w => Math.Abs(w.Travel.Dot(t)) > 0.98)).First(), forward = f, right = r;
            var centres = All.Where(w => w.Centre.HasValue).Select(w => w.Centre.Value).ToList();
            if (centres.Count > 0 && (Centre(parts) - centres.Aggregate((a, b) => a + b) / centres.Count).Dot(up) < 0)
                up = -up;
            OwnUp = up.Dot(u) < 0.9;
            if (up.Dot(u) < 0.9999)
            {
                // (a design on its nose has its wheels' up along its forward)
                forward = Math.Abs(f.Dot(up)) > 0.9 ? Vector3D.Cross(up, r) : f - up * f.Dot(up);
                forward.Normalize();
                right = Vector3D.Cross(forward, up);
            }

            Weight = stats.Mass * Stats.G;
            string Name(Vector3D v) => v.Dot(up) > 0.9 ? "lift" : v.Dot(up) < -0.9 ? "down" : v.Dot(forward) > 0.9 ? "forward" : v.Dot(forward) < -0.9 ? "brake" : "lateral";
            var named = Base6Directions.EnumDirections.ToDictionary(d => frame.Named(d), d => Name(Axis(d)));
            foreach (var way in named.Values.Distinct())
                Assist.Add(way, Stats.Places.Max(p => Stats.Ways.Where(x => named[x] == way).Sum(x => stats.Thrust[p][x])));

            // WheelBench's input: the chassis is everything off the wheels' own grids
            var heads = new HashSet<Grid>(All.SelectMany(w => w.Block.Grid.Children.Where(c => c.Joint == w.Block)));
            var chassis = parts.Where(p => !heads.Contains(p.Block.Grid)).ToList();
            var middle = Centre(chassis);
            Vector3D Own(Vector3D v) => new Vector3D(v.Dot(right), v.Dot(up), v.Dot(forward));
            var spread = chassis.Select(p => Own(p.Centre - middle)).ToList();
            var half = Vector3D.Max((spread.Aggregate(Vector3D.Max) - spread.Aggregate(Vector3D.Min)) / 2, new Vector3D(0.25));
            var rig = new StringBuilder();
            void Line(string name, params double[] values) => rig.Append(name).Append(string.Concat(values.Select(v => " " + v.ToString("R", CultureInfo.InvariantCulture)))).Append('\n');
            Line("gravity", Stats.G);
            Line("maxspeed", stats.TopSpeed);
            Line("chassis", chassis.Sum(p => (double)p.Slim.GetMass()), half.X, half.Y, half.Z);
            Line("gyro", stats.Torque, model.Main.Large ? Sandbox.Engine.Utils.MyFakes.SLOWDOWN_FACTOR_TORQUE_MULTIPLIER_LARGE_SHIP : Sandbox.Engine.Utils.MyFakes.SLOWDOWN_FACTOR_TORQUE_MULTIPLIER);
            if (Assist["forward"] > 0 || Assist["down"] > 0)
                Line("assist", Assist["forward"], Assist["down"]);
            bool any = false;
            foreach (var w in All)
            {
                double travel = w.Travel.Dot(up);
                if (Math.Abs(travel) < 0.9 || !w.Centre.HasValue || !(w.Radius > 0))
                {
                    Skipped.Add(w.Block.Key);
                    continue;
                }
                any = true;
                int side = travel >= 0 ? 1 : -1;
                var d = w.Live.BlockDefinition;
                var rest = Own(w.Centre.Value - middle) - new Vector3D(0, side * w.Live.Height, 0);
                Line("wheel", rest.X, rest.Y, rest.Z, w.Radius.Value, w.Width.Value, w.Mass, d.PropulsionForce, w.Live.Power, w.Live.GetStrengthForTerminal() / 100, w.Live.Friction,
                    w.Live.Height, d.MinHeight, d.MaxHeight, d.AxleFriction, w.Live.SpeedLimit, w.Live.Propulsion ? 1 : 0, side);
            }
            if (any)
                (Set, Most) = OnBench(rig.ToString());
        }

        static (Bench, Bench) OnBench(string rig)
        {
            string into = Path.GetTempFileName(), from = Path.GetTempFileName();
            try
            {
                File.WriteAllText(into, rig);
                if (SEOffline.WheelBench.Bench(from, into) != 0)
                    return (null, null);
                using (var read = JsonDocument.Parse(File.ReadAllText(from)))
                    return (Read(read.RootElement.GetProperty("set")), Read(read.RootElement.GetProperty("max")));
            }
            finally
            {
                File.Delete(into);
                File.Delete(from);
            }
        }

        static Bench Read(JsonElement x)
        {
            double Number(JsonElement of, string name) => of.GetProperty(name) is var v && v.ValueKind == JsonValueKind.Number ? v.GetDouble() : 0;
            Run RunOf(JsonElement a) => new Run
            {
                To = a.GetProperty("t_to").EnumerateObject().ToDictionary(t => t.Name, t => t.Value.GetDouble()), Top = Number(a, "top_m_s"), Tipped = a.GetProperty("tipped").GetBoolean(),
            };
            var holds = x.GetProperty("load_kg");
            return new Bench
            {
                Sag = Number(x, "sag"), Travel = Number(x, "travel"), Holds = holds.ValueKind == JsonValueKind.Number ? holds.GetDouble() : (double?)null, Bottomed = x.GetProperty("bottomed").GetBoolean(),
                Driven = RunOf(x.GetProperty("accel")), Assisted = x.TryGetProperty("assisted", out var a2) ? RunOf(a2) : null,
            };
        }

        static string MountOf(Block joint)
        {
            if (joint == null)
                return "fixed";
            if (joint.Type == "MotorSuspension")
                return "suspension";
            if (joint.Type.Contains("Piston"))
                return "piston";
            if (joint.Subtype.IndexOf("hinge", StringComparison.OrdinalIgnoreCase) >= 0)
                return "hinge";
            return joint.Type == "MotorStator" || joint.Type == "MotorAdvancedStator" ? "rotor" : "fixed";
        }
    }
}
