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
    /// Which way a grid faces and which way is up. In the game a player often can't tell which way they build on a grid, so front and
    /// up are the design's intent, not a grid axis.
    /// Up, from the first there is: the seats' that fly it; the up most of the blocks people use stand by (doors, beds, catwalks,
    /// furniture: a station built on its side has them all along one axis); the grid's own. A remote control never sets up: on the
    /// game's drones it points every way.
    /// Forward, from the first there is:
    ///   main cockpit   the seat the builder set to fly the grid
    ///   helm           the seats that fly it. They disagree on a bridge (consoles along its sides), so the way the main engines push
    ///                  wins when they push it EngineMargin times harder than the way most seats face ("helm and thrust")
    ///   thrust         the hardest push square to up: thrust along up only lifts (hover and VTOL thrusters)
    ///   remote         a remote control's: it sits whichever way it fitted
    ///   long axis      the longest square to up; which end is the front is then arbitrary
    /// </summary>
    public sealed class Frame
    {
        const double EngineMargin = 1.5;
        static readonly HashSet<string> UprightTypes = new HashSet<string> { "Door", "AirtightSlideDoor", "CryoChamber", "MedicalRoom", "Cockpit", "SurvivalKit", "Ladder2" };
        static readonly HashSet<string> UprightFamilies = new HashSet<string> { "catwalks", "stairs and ramps", "furniture", "desks", "beds and cryo",
            "cockpits and seats", "couches", "bathrooms", "kitchen", "command furniture", "inset storage", "entertainment" };

        public readonly Direction Forward, Up;
        public Direction Right => Cross(Forward, Up);
        /// <summary>What forward and up were read from.</summary>
        public readonly string Signal, UpSignal;
        public readonly int Helms;
        /// <summary>The thrusters' push each way (newtons).</summary>
        public readonly Tally<Direction> Push = new Tally<Direction>();

        Frame(Direction forward, Direction up, string signal)
        {
            Forward = forward;
            Up = up;
            Signal = signal;
        }

        /// <summary>A grid's frame by its own signals.</summary>
        public Frame(Grid g)
        {
            Tally<Direction> votes = new Tally<Direction>(), ups = new Tally<Direction>(), remotes = new Tally<Direction>();
            var helms = g.Blocks.Where(Flies).ToList();
            Helms = helms.Count;
            foreach (var b in helms)
            {
                if (b.Type == "RemoteControl")
                {
                    remotes.Add(b.ToGrid(Direction.Forward));
                    continue;
                }
                votes.Add(b.ToGrid(Direction.Forward));
                ups.Add(b.ToGrid(Direction.Up));
            }
            foreach (var b in g.Blocks)
                if (b.Def?.Game is MyThrustDefinition engine)
                    Push.Add(b.ToGrid(Direction.Backward), engine.ForceMagnitude);      // (its flame leaves its front)
            UpSignal = "helm";
            if (ups.Count == 0)
            {
                foreach (var b in g.Blocks.Where(b => UprightTypes.Contains(b.Type) || UprightFamilies.Contains(b.Family)))
                    ups.Add(b.ToGrid(Direction.Up));
                UpSignal = ups.Count > 0 ? "interior" : "grid";
            }
            var up = ups.Count > 0 ? ups.Best : Direction.Up;
            var level = Push.Where(d => Square(d, up));
            bool lifts = Push.Count > 0 && !Square(Push.Best, up);
            var main = helms.FirstOrDefault(b => b.Type != "RemoteControl" && ((MyObjectBuilder_ShipController)b.Data).IsMainCockpit);
            Direction forward;
            if (main != null)
            {
                forward = main.ToGrid(Direction.Forward);
                up = main.ToGrid(Direction.Up);
                Signal = UpSignal = "main cockpit";
            }
            else if (votes.Count > 0)
            {
                forward = votes.Best;
                Signal = Push.Has(forward) && level.Count > 0 && Push[forward] == level[level.Best] ? "helm and thrust" : "helm";
                if (level.Count > 0 && votes.Has(level.Best) && level[level.Best] >= EngineMargin * Push[forward])
                {
                    forward = level.Best;
                    Signal = "helm and thrust";
                }
            }
            else if (level.Count > 0)
            {
                forward = level.Best;
                Signal = "thrust" + (lifts ? " (lift aside)" : "") + (remotes.Count > 0 && remotes.Best == forward ? " and remote" : "");
            }
            else if (remotes.Where(d => Square(d, up)).Count > 0)
            {
                forward = remotes.Where(d => Square(d, up)).Best;
                Signal = "remote" + (Push.Count > 0 ? " (thrust only lifts)" : "");
            }
            else
            {
                var span = g.Max - g.Min + 1;
                forward = new[] { Direction.Left, Direction.Down, Direction.Forward }.Where(d => Square(d, up)).OrderByDescending(d => Math.Abs(Along(span, d))).First();
                Signal = "long axis" + (Push.Count > 0 ? " (thrust only lifts)" : "");
            }
            if (!Square(forward, up))                                   // a helm that faces up, as a lander's seat may
                up = new[] { Direction.Up, Direction.Forward, Direction.Right }.First(d => Square(d, forward));
            Forward = forward;
            Up = up;
        }

        static bool Flies(Block b) => (b.Type == "Cockpit" || b.Type == "RemoteControl") && b.Def != null && (b.Def.Game as MyShipControllerDefinition)?.EnableShipControl != false;

        public static bool Square(Direction a, Direction b) => Base6Directions.GetAxis(a) != Base6Directions.GetAxis(b);
        public static Direction Cross(Direction a, Direction b) => Base6Directions.GetCross(a, b);
        /// <summary>How far a cell lies along a direction.</summary>
        public static int Along(Vector3I cell, Direction d) => Vector3I.Dot(cell, Base6Directions.GetIntVector(d));

        /// <summary>A grid's direction in the design's terms: forward, back, left, right, up, down.</summary>
        public string Named(Direction d) => d == Forward ? "forward" : d == Up ? "up" : d == Right ? "right"
            : d == Base6Directions.GetFlippedDirection(Forward) ? "back" : d == Base6Directions.GetFlippedDirection(Up) ? "down" : "left";

        /// <summary>
        /// Every grid's frame, by its index:
        ///   own            by its own signals, when it has a helm, or thrust and upright blocks (a docked ship)
        ///   on a joint     up is its joint head's, away from what carries it; forward is its carrier's, carried through both poses and
        ///                  made square to that up
        ///   another grid   the main grid's, carried through the poses
        /// </summary>
        public static Dictionary<int, Frame> All(Model model, Frame main)
        {
            var all = new Dictionary<int, Frame> { [model.Main.Index] = new Frame(main.Forward, main.Up, "main: " + main.Signal) };
            Frame Of(Grid g)
            {
                if (all.TryGetValue(g.Index, out var f))
                    return f;
                var own = new Frame(g);
                if (own.Signal.StartsWith("helm") || own.Signal.StartsWith("main") || own.Signal.StartsWith("thrust") && own.UpSignal != "grid")
                    return all[g.Index] = new Frame(own.Forward, own.Up, "own: " + own.Signal);
                Frame From(Frame frame, Grid its, Direction? head, string signal)
                {
                    var up = head ?? Carry(frame.Up, its, g);
                    // (at an odd angle two of its ways can come nearest the same axis)
                    var ways = new[] { Carry(frame.Forward, its, g), Carry(frame.Up, its, g), Carry(frame.Right, its, g), Direction.Forward, Direction.Right };
                    return all[g.Index] = new Frame(ways.First(d => Square(d, up)), up, signal);
                }
                if (g.Parent == null)
                    return From(main, model.Main, null, "the main grid's");
                var by = Of(g.Parent);
                var head = Block.TopOf(g.Joint.Data) is long id && model.ById.TryGetValue(id, out var top) && top.Grid == g ? top : null;
                return From(by, g.Parent, head?.ToGrid(Direction.Up), "joint: " + g.Joint.Type);
            }
            foreach (var g in model.Grids)
                Of(g);
            return all;
        }

        /// <summary>The direction of one grid nearest another's, as the two sit.</summary>
        static Direction Carry(Direction d, Grid from, Grid to)
        {
            var v = Vector3D.TransformNormal(Vector3D.TransformNormal(Base6Directions.GetVector(d), from.Pose), MatrixD.Transpose(to.Pose));
            return Base6Directions.GetClosestDirection((Vector3)v);
        }
    }

    /// <summary>
    /// How alike a grid's two sides are across a plane normal to each axis: the plane, on a cell's middle or its face, that maps the
    /// most cells onto a block of the same type (armour onto armour). Hand-built ships score 0.85 to 0.98 from left to right.
    /// </summary>
    public sealed class Mirror
    {
        const int Reach = 4;                    // how far from the middle planes are tried, in half cells

        /// <summary>0 for the plane normal to X, 1 to Y, 2 to Z.</summary>
        public readonly int Axis;
        /// <summary>Where the plane stands, in cells.</summary>
        public readonly double Plane;
        /// <summary>The share of cells that land on a block of the same type, and on any block.</summary>
        public readonly double Score, Occupancy;

        public Mirror(Grid g, int axis)
        {
            Axis = axis;
            var types = g.Cells.ToDictionary(c => c.Key, c => c.Value.Type, Vector3I.Comparer);
            int middle = g.Min[axis] + g.Max[axis];
            var best = (same: -1, any: 0, twice: 0);
            for (int twice = middle - Reach; twice <= middle + Reach; twice++)
            {
                int same = 0, any = 0;
                foreach (var c in types)
                {
                    var m = c.Key;
                    m[axis] = twice - m[axis];
                    if (!types.TryGetValue(m, out var there))
                        continue;
                    any++;
                    if (there == c.Value)
                        same++;
                }
                if ((same, any, twice).CompareTo(best) > 0)
                    best = (same, any, twice);
            }
            Plane = best.twice / 2.0;
            Score = (double)best.same / Math.Max(types.Count, 1);
            Occupancy = (double)best.any / Math.Max(types.Count, 1);
        }
    }
}
