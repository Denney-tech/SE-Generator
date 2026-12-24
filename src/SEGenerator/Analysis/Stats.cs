using System;
using System.Collections.Generic;
using System.Linq;
using Havok;
using Sandbox.Definitions;
using Sandbox.Engine.Physics;
using Sandbox.Game.Entities;
using Sandbox.Game.Entities.Cube;
using Sandbox.Game.EntityComponents;
using Sandbox.Game.GameSystems;
using SEGenerator.Blueprints;
using VRage.Game.Entity;
using VRageMath;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// What a design can do, asked of its own grids alive in the game with every block on (docked craft aside): mass and cargo, thrust
    /// each way, acceleration, the gravity it holds against, turning, top speed, power, fuel, jumps, weapons, sunlight and wheels.
    /// </summary>
    public sealed class Stats
    {
        public const double G = 9.81;
        const double Ore = 1000 / 0.37;                         // kg a m3: iron ore, the densest common load
        public static readonly string[] Ways = { "forward", "back", "up", "down", "left", "right" };

        /// <summary>The two places thrust is judged in: far from any planet, and low over one with air.</summary>
        public enum Place { Space, Air }
        public static readonly Place[] Places = { Place.Space, Place.Air };

        /// <summary>
        /// A share of its inventories full of ore at one of the game's inventory sizes. Physics weighs cargo as if at 1x
        /// (MyGridShape.UpdateMassFromInventories), so only the mass shown, which a jump counts, grows with the size.
        /// </summary>
        public sealed class Load
        {
            public string Name;
            public double Fill, Size;
            /// <summary>Kilograms as the game shows them, and as its thrusters feel them.</summary>
            public double Mass, Felt;
        }

        /// <summary>One of the design's blocks, alive.</summary>
        internal sealed class Part
        {
            public Block Block;
            public MySlimBlock Slim;
            public MyCubeBlock Fat => Slim.FatBlock;
            /// <summary>Its middle, in the main grid's axes (metres).</summary>
            public Vector3D Centre;
        }

        public readonly double Mass, Inventory;
        public readonly List<Load> Loads;
        /// <summary>Newtons each way by the thrusters' type, as rated; and in each place.</summary>
        public readonly Dictionary<string, Tally<string>> Rated = Ways.ToDictionary(w => w, w => new Tally<string>());
        public readonly Dictionary<Place, Tally<string>> Thrust = Places.ToDictionary(p => p, p => new Tally<string>());
        /// <summary>The ways that push hardest together, one of each pair, in space; and how hard.</summary>
        public readonly string[] Diagonal;
        public readonly double DiagonalThrust;

        public readonly int Gyros;
        /// <summary>The gyros' torque, and what's left of it on this grid.</summary>
        public readonly double Torque;
        public double TorqueUsed { get; private set; }
        /// <summary>The moment of inertia about each of the design's axes.</summary>
        public readonly Dictionary<string, double> Inertia = new Dictionary<string, double>();
        /// <summary>Radians a second squared about each axis; a quarter turn from rest to rest, and whether it meets the game's turning cap.</summary>
        public readonly Dictionary<string, double> Turns = new Dictionary<string, double>();
        public readonly double TopTurn, TopSpeed;

        public readonly Power Power;
        public readonly Fuel Fuel;
        public readonly Jumps Jumps;
        public readonly Arms Arms;
        public readonly Sunlight Sunlight;
        public readonly Wheels Wheels;

        // the game's own rules for a thruster: how strong it is and what it draws, by the air and the gravity about it
        delegate float InPlace(MyEntityThrustComponent on, MyEntity thruster, float influence, bool air);
        delegate float InGravity(MyEntityThrustComponent on, MyEntity thruster, float gravity);
        static readonly InPlace Force = Rule<InPlace>("ForceMagnitude"), Strength = Rule<InPlace>("CalculateForceMultiplier");
        static readonly InGravity Draw = Rule<InGravity>("CalculateConsumptionMultiplier");
        static readonly float WeakestInertia = (float)typeof(MyGridGyroSystem).GetField("INV_TENSOR_MAX_LIMIT", System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.NonPublic).GetValue(null);

        static T Rule<T>(string name) where T : Delegate => (T)Delegate.CreateDelegate(typeof(T), typeof(MyEntityThrustComponent).GetMethod(name, System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic));

        public Stats(Model model, Frame frame, Scene scene)
        {
            var inverse = MatrixD.Invert(model.Main.Pose);
            var parts = new List<Part>();
            foreach (var b in model.Main.Tree.SelectMany(g => g.Blocks))
                if (scene.Placed(b) is MySlimBlock live)
                    parts.Add(new Part { Block = b, Slim = live, Centre = Vector3D.Transform(b.World, inverse) });

            Mass = parts.Sum(p => (double)p.Slim.GetMass());
            double size = Sandbox.Game.World.MySession.Static.BlocksInventorySizeMultiplier;
            foreach (var p in parts.Where(p => p.Fat?.HasInventory == true))
                for (int i = 0; i < p.Fat.InventoryCount; i++)
                    Inventory += (double)(p.Fat.GetInventoryBase(i)?.MaxVolume ?? 0) / size;
            Loads = new[] { ("empty", 0.0, 1), ("10 % at 1x", 0.1, 1), ("full at 1x", 1.0, 1), ("full at 3x", 1.0, 3), ("full at 10x", 1.0, 10) }
                .Select(l => new Load { Name = l.Item1, Fill = l.Item2, Size = l.Item3, Mass = Mass + Inventory * l.Item2 * l.Item3 * Ore, Felt = Mass + Inventory * l.Item2 * Ore }).ToList();

            var thrusters = new List<Thruster>();
            foreach (var p in parts)
                if (p.Fat is MyThrust t && Way(frame, Vector3D.TransformNormal(Vector3D.TransformNormal(Base6Directions.GetVector(p.Block.ToGrid(Base6Directions.Direction.Backward)), p.Block.Grid.Pose), inverse)) is string way)
                    thrusters.Add(new Thruster(t, way));
            foreach (var t in thrusters)
            {
                Rated[t.Way].Add(t.Kind, t.Rated);
                foreach (var place in Places)
                    Thrust[place].Add(t.Way, t.Force[place]);
            }
            foreach (var ways in Diagonals)
            {
                double push = Math.Sqrt(ways.Sum(w => Thrust[Place.Space][w] * Thrust[Place.Space][w]));
                if (push > DiagonalThrust)
                    (DiagonalThrust, Diagonal) = (push, ways);
            }

            TopSpeed = MyGridPhysics.GetShipMaxLinearVelocity(scene.MainGrid.GridSizeEnum);
            TopTurn = MyGridPhysics.GetShipMaxAngularVelocity(scene.MainGrid.GridSizeEnum);
            Gyros = parts.Count(p => p.Fat is MyGyro);
            Torque = parts.Select(p => p.Fat).OfType<MyGyro>().Sum(g => (double)g.MaxGyroForce);
            if (Gyros > 0 && Mass > 0)
                Turn(frame, scene);

            Power = new Power(parts, thrusters);
            Fuel = new Fuel(parts, thrusters, this);
            Jumps = parts.Any(p => p.Fat is MyJumpDrive) ? new Jumps(parts, this) : null;
            Arms = new Arms(parts);
            Sunlight = Sunlight.Find(parts, frame, scene);
            Wheels = Wheels.Find(parts, model, frame, this);
        }

        /// <summary>One of forward and back, of up and down, of left and right.</summary>
        public static readonly string[][] Diagonals = (from a in new[] { "forward", "back" } from b in new[] { "up", "down" } from c in new[] { "left", "right" } select new[] { a, b, c }).ToArray();

        internal sealed class Thruster
        {
            public readonly string Way, Kind;
            public readonly double Rated, Idle;
            /// <summary>The gas it burns, or null: power.</summary>
            public readonly string Gas;
            /// <summary>In each place: newtons, and at full thrust the power it draws (MW), or litres of gas a second.</summary>
            public readonly Dictionary<Place, double> Force = new Dictionary<Place, double>(), Draw = new Dictionary<Place, double>();

            public Thruster(MyThrust t, string way)
            {
                Way = way;
                Kind = t.BlockDefinition.ThrusterType.String.ToLowerInvariant();
                Rated = t.BlockDefinition.ForceMagnitude;
                bool electric = t.FuelDefinition == null || t.FuelDefinition.Id == MyResourceDistributorComponent.ElectricityId;
                Gas = electric ? null : t.FuelDefinition.Id.SubtypeName;
                Idle = electric ? t.MinPowerConsumption : 0;
                var on = t.CubeGrid.Components.Get<MyEntityThrustComponent>();
                foreach (var place in Places)
                {
                    bool air = place == Place.Air;
                    Force[place] = Stats.Force(on, t, air ? 1 : 0, air);
                    double draw = t.MaxPowerConsumption * Strength(on, t, air ? 1 : 0, air) * Stats.Draw(on, t, air ? 1 : 0);
                    // (MyEntityThrustComponent.PowerAmountToFuel)
                    Draw[place] = electric ? draw : draw / (t.BlockDefinition.FuelConverter.Efficiency * t.FuelDefinition.EnergyDensity);
                }
            }
        }

        /// <summary>The design's way nearest a direction of the main grid's, or null for one more than 30 degrees off.</summary>
        internal static string Way(Frame frame, Vector3D v)
        {
            var d = Base6Directions.GetClosestDirection((Vector3)v);
            return Vector3D.Dot(v, Base6Directions.GetVector(d)) < 0.866 ? null : frame.Named(d);
        }

        /// <summary>
        /// Turning as MyGridGyroSystem does it: the torque about each axis is the gyros' times that axis's share of the largest inertia, so
        /// a grid turns alike about all three; and a very light grid gets less.
        /// </summary>
        void Turn(Frame frame, Scene scene)
        {
            var whole = Whole(scene);
            var own = scene.MainGrid.Physics.Shape.BaseMassProperties.Value.InertiaTensor.Scale;      // (its own body's, which the torque is shared by)
            own = Vector3.Abs(own / own.AbsMax());
            var tensor = whole.InertiaTensor;
            double least = 1 / Math.Max(Math.Max(tensor.M11, tensor.M22), tensor.M33);
            TorqueUsed = Torque / Math.Max(1, least * WeakestInertia);
            foreach (var (name, d) in new[] { ("pitch", frame.Right), ("yaw", frame.Up), ("roll", frame.Forward) })
            {
                int axis = Base6Directions.GetAxis(d) == Base6Directions.Axis.LeftRight ? 0 : Base6Directions.GetAxis(d) == Base6Directions.Axis.UpDown ? 1 : 2;
                double inertia = axis == 0 ? tensor.M11 : axis == 1 ? tensor.M22 : tensor.M33;
                Inertia[name] = inertia;
                if (inertia > 0)
                    Turns[name] = TorqueUsed * own.GetDim(axis) / inertia;
            }
        }

        /// <summary>The design's grids as one body, blocks only, in the main grid's axes: the game's own sum.</summary>
        static HkMassProperties Whole(Scene scene)
        {
            var to = scene.MainGrid.PositionComp.WorldMatrixNormalizedInv;
            var bodies = scene.Live.Values.Where(g => g.Physics?.Shape.BaseMassProperties != null).Select(g => new HkMassElement
            {
                Properties = g.Physics.Shape.BaseMassProperties.Value,
                Tranform = g.WorldMatrix * to,
            }).ToArray();
            HkInertiaTensorComputer.CombineMassProperties(bodies, out var whole);
            return whole;
        }

        /// <summary>A quarter turn from rest to rest: speeding up half way and slowing the rest, or turning at the game's cap between. Null when
        /// nothing turns it.</summary>
        public (double? seconds, bool capped) QuarterTurn(string axis)
        {
            const double quarter = Math.PI / 2;
            if (!Turns.TryGetValue(axis, out double a) || a <= 0)
                return (null, false);
            return Math.Sqrt(a * quarter) > TopTurn ? (quarter / TopTurn + TopTurn / a, true) : (2 * Math.Sqrt(quarter / a), false);
        }

        /// <summary>How hard its up thrusters hold against gravity (in g; over 1 it hovers over a planet).</summary>
        public double Holds(Place place, Load load) => Thrust[place]["up"] / (load.Felt * G);

        public double Acceleration(Place place, string way, Load load) => Thrust[place][way] / load.Felt;

        /// <summary>In space, from rest to top speed forward or from it to rest: seconds and metres, or null when nothing pushes that way.</summary>
        public (double seconds, double metres)? ToSpeed(string way, Load load)
        {
            double a = Acceleration(Place.Space, way, load);
            return a > 0 ? (TopSpeed / a, TopSpeed * TopSpeed / (2 * a)) : ((double, double)?)null;
        }
    }
}
