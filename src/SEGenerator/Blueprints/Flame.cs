using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Game.Entities;
using VRageMath;

namespace SEGenerator.Blueprints
{
    /// <summary>What a thruster's flame burns at full thrust: the game's own damage capsule, in cells from the block's middle and in its own axes.</summary>
    public readonly struct Flame
    {
        public readonly Vector3D From, To;
        public readonly double Radius;

        Flame(Vector3D from, Vector3D to, double radius)
        {
            From = from;
            To = to;
            Radius = radius;
        }

        internal static List<Flame> Of(MyThrust engine)
        {
            double cell = engine.CubeGrid.GridSize;
            var middle = new Vector3D(engine.Min + engine.Max) / 2;
            MatrixD pose = engine.PositionComp.LocalMatrixRef;
            engine.ThrustLengthRand = 10 * engine.BlockDefinition.FlameLengthScale;     // (its longest: MyThrust.UpdateThrusterLenght)
            var all = new List<Flame>();
            foreach (var f in engine.Flames)
            {
                if (!f.HasDamage)
                    continue;
                var line = engine.GetDamageCapsuleLine(f, ref pose);
                all.Add(new Flame(line.From / cell - middle, line.To / cell - middle, f.Radius * engine.FlameDamageLengthScale / cell));
            }
            return all;
        }

        /// <summary>Whether it burns a block, by the shape the game's physics give that (a light has none). A small grid's flames spare what hardly deforms.</summary>
        internal bool Burns(Block engine, Block b)
        {
            if (b.Def?.Game.HasPhysics != true || !engine.Grid.Large && b.Def.Game.DeformationRatio <= 0.25)
                return false;
            Vector3D a = Vector3D.TransformNormal(From, Pose(engine)), z = Vector3D.TransformNormal(To, Pose(engine));
            Vector3D between = new Vector3D(engine.Centre) - new Vector3D(b.Centre);
            var back = Matrix.Transpose(Pose(b));
            return Bodies.Meets(b.Def, Vector3D.TransformNormal(between + a, back), Vector3D.TransformNormal(between + z, back), Radius);
        }

        static Matrix Pose(Block b)
        {
            b.Orientation.GetMatrix(out Matrix pose);
            return pose;
        }

        /// <summary>The cells it reaches into, from the block's middle at a given place, turned as the block is.</summary>
        internal IEnumerable<Vector3I> Reach(Vector3D middle, MyBlockOrientation orientation)
        {
            orientation.GetMatrix(out Matrix pose);
            Vector3D a = middle + Vector3D.TransformNormal(From, pose), b = middle + Vector3D.TransformNormal(To, pose);
            Vector3I low = Vector3I.Round(Vector3D.Min(a, b) - Radius), high = Vector3I.Round(Vector3D.Max(a, b) + Radius);
            for (var it = new Vector3I_RangeIterator(ref low, ref high); it.IsValid(); it.MoveNext())
            {
                // (both ways along the line in turn: the nearest points of a segment and a box, which are convex)
                var box = new BoundingBoxD(new Vector3D(it.Current) - 0.5, new Vector3D(it.Current) + 0.5);
                Vector3D on = (a + b) / 2, near = on;
                for (int i = 0; i < 20; i++)
                {
                    near = Vector3D.Clamp(on, box.Min, box.Max);
                    var next = Closest(a, b, near);
                    if (Vector3D.DistanceSquared(next, on) < 1e-9)
                        break;
                    on = next;
                }
                if (Vector3D.DistanceSquared(on, near) < Radius * Radius)
                    yield return it.Current;
            }
        }

        static Vector3D Closest(Vector3D a, Vector3D b, Vector3D to)
        {
            var way = b - a;
            double length = way.LengthSquared();
            return length < 1e-12 ? a : a + way * MathHelper.Clamp(Vector3D.Dot(to - a, way) / length, 0, 1);
        }
    }
}
