using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Definitions;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Analysis
{
    /// <summary>Where something sits on the main hull: the face of its bounds nearest (bow, stern, top, bottom, left, right) and its place along the length, 0 at the bow and 1 at the stern.</summary>
    public readonly struct Place
    {
        public readonly string Face;
        public readonly double Station;

        /// <summary>at: in the main grid's cells.</summary>
        public Place(Grid main, Frame frame, Vector3D at)
        {
            (double from, double to) Span(Direction d)
            {
                int a = Frame.Along(main.Min, d), b = Frame.Along(main.Max, d);
                double here = at.Dot(Base6Directions.GetVector(d));
                return (Math.Max(a, b) - here, here - Math.Min(a, b));
            }
            var (bow, stern) = Span(frame.Forward);
            var (top, bottom) = Span(frame.Up);
            var (right, left) = Span(frame.Right);
            Face = new[] { ("bow", bow), ("stern", stern), ("top", top), ("bottom", bottom), ("right", right), ("left", left) }.OrderBy(f => f.Item2).First().Item1;
            Station = bow / Math.Max(bow + stern, 1);
        }
    }

    /// <summary>A sub-grid on a joint.</summary>
    public sealed class Module
    {
        static readonly (string kind, Func<Block, bool> test)[] Kinds =
        {
            ("drill rig", b => b.Type == "Drill"),
            ("welder rig", b => b.Type == "ShipWelder"),
            ("grinder rig", b => b.Type == "ShipGrinder"),
            ("wheel", b => b.Type == "Wheel" || b.Type == "MotorSuspension"),
            ("turret", b => b.Family == "turrets" || b.Family == "turret control"),
            ("weapon mount", b => b.Family == "fixed guns" || b.Family == "launchers"),
            ("landing leg", b => b.Type == "LandingGear" || b.Type == "MagneticPlate" || b.Subtype.Contains("Magnetic")),
            ("docking arm", b => b.Type == "ShipConnector"),
            ("solar array", b => b.Type == "SolarPanel"),
            ("antenna mount", b => b.Type == "RadioAntenna" || b.Type == "LaserAntenna"),
            ("sensor or camera mount", b => b.Type == "CameraBlock" || b.Type == "SensorBlock"),
            ("light mount", b => b.Family == "exterior lights"),
            ("door or hatch", b => b.Family == "doors" || b.Family == "hangar doors"),
            ("seat or pod", b => b.Type == "Cockpit" || b.Type == "CryoChamber"),
            ("thruster pod", b => b.Type == "Thrust"),
            ("cargo", b => b.Type == "CargoContainer"),
        };

        public readonly Grid Grid;
        /// <summary>What it's for, from the blocks on it and on what it carries.</summary>
        public readonly string Kind;
        /// <summary>piston, rotor, hinge or suspension.</summary>
        public readonly string Joint;
        /// <summary>The joint and the module differ in grid size.</summary>
        public bool Mixed => Grid.Joint.Grid.Large != Grid.Large;
        /// <summary>How many joints from the main grid.</summary>
        public readonly int Depth;
        /// <summary>Where the joint that carries it all sits on the main grid.</summary>
        public readonly Place At;

        Module(Grid g, Grid main, Frame frame)
        {
            Grid = g;
            var blocks = g.Tree.SelectMany(t => t.Blocks).ToList();
            Kind = Kinds.FirstOrDefault(k => blocks.Any(k.test)).kind ?? "structure";
            Joint = JointKind(g.Joint);
            var root = g;
            for (Depth = 1; root.Parent != main; root = root.Parent)
                Depth++;
            At = new Place(main, frame, root.Joint.Centre);
        }

        public static string JointKind(Block b) => b.Type == "ExtendedPistonBase" || b.Type == "PistonBase" ? "piston" : b.Type == "MotorSuspension" ? "suspension"
            : b.Type == "MotorStator" || b.Type == "MotorAdvancedStator" ? b.Subtype.Contains("Hinge") ? "hinge" : "rotor" : b.Type;

        /// <summary>The design's own: every grid the main grid's joints carry.</summary>
        public static List<Module> Find(Model model, Frame frame)
        {
            var own = new HashSet<Grid>(model.Main.Tree.Skip(1));
            return model.Grids.Where(own.Contains).Select(g => new Module(g, model.Main, frame)).ToList();
        }
    }

    /// <summary>A grid no joint carries, with what its joints carry: a docked craft, or a loose part when nothing drives, flies or powers it.</summary>
    public sealed class Craft
    {
        const double Slack = 0.35;              // metres two blocks that hold each other may stand apart

        public readonly Grid Grid;
        public readonly int Blocks;
        public readonly bool IsPart;
        /// <summary>What holds it: connector, merge block or landing gear against the design's; inside, parked in its bounds; or loose.</summary>
        public readonly string Method;
        public readonly bool Inside;
        public readonly ClassSignals Signals;
        public readonly Roles Roles;
        /// <summary>Its extents along the design's forward, up and right (metres), and where on it it sits.</summary>
        public readonly double Length, Height, Width;
        public readonly Place At;

        Craft(Grid root, Model model, Frame frame, List<Block> parent, BoundingBoxD bounds)
        {
            Grid = root;
            var blocks = root.Tree.SelectMany(g => g.Blocks).ToList();
            Blocks = blocks.Count;
            bool Held(Func<Block, bool> mine, Func<Block, bool> its) => Touch(blocks.Where(mine), parent.Where(its).ToList());
            var middle = blocks.Aggregate(Vector3D.Zero, (s, b) => s + b.World) / blocks.Count;
            Inside = bounds.Contains(middle) != ContainmentType.Disjoint;
            Method = Held(b => b.Type == "ShipConnector", b => b.Type == "ShipConnector") ? "connector"
                : Held(b => b.Type == "MergeBlock", b => b.Type == "MergeBlock") ? "merge block"
                : Held(b => b.Type == "LandingGear" || b.Type == "MagneticPlate", b => true) ? "landing gear" : Inside ? "inside" : "loose";
            Signals = new ClassSignals(blocks, root.Data.IsStatic);
            IsPart = !(Signals.Thrust > 0 || Signals.Suspensions > 0 || blocks.Any(b => (b.Def?.Game as MyShipControllerDefinition)?.EnableShipControl == true && b.Type != "CryoChamber")
                || blocks.Any(b => b.Type == "Reactor" || b.Type == "BatteryBlock" || b.Type == "SolarPanel" || b.Type == "HydrogenEngine"));
            if (IsPart)
                return;
            Roles = new Roles(blocks);
            double Extent(Direction d)
            {
                var way = Vector3D.TransformNormal(Base6Directions.GetVector(d), model.Main.Pose);
                // (a block's middle, and how far its box reaches along the way)
                var along = blocks.Select(b => (at: b.World.Dot(way), half: Vector3D.Abs(Vector3D.TransformNormal(way, MatrixD.Transpose(b.Grid.Pose))).Dot(new Vector3D(b.Extent)) * b.Grid.CellSize / 2)).ToList();
                return along.Max(x => x.at + x.half) - along.Min(x => x.at - x.half);
            }
            Length = Extent(frame.Forward);
            Height = Extent(frame.Up);
            Width = Extent(frame.Right);
            At = new Place(model.Main, frame, Vector3D.Transform(middle, MatrixD.Invert(model.Main.Pose)) / model.Main.CellSize);
        }

        public static List<Craft> Find(Model model, Frame frame)
        {
            var roots = model.Grids.Where(g => g != model.Main && g.Parent == null && g.Blocks.Count > 0).ToList();
            var parent = model.Main.Tree.SelectMany(g => g.Blocks).ToList();
            var bounds = BoundingBoxD.CreateFromPoints(parent.Select(b => b.World));
            return roots.Select(g => new Craft(g, model, frame, parent, bounds)).ToList();
        }

        static bool Touch(IEnumerable<Block> mine, List<Block> its) => mine.Any(a => its.Any(b => Vector3D.Distance(a.World, b.World) <= a.Reach + b.Reach + Slack));
    }
}
