using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Definitions;
using Sandbox.Engine.Physics;
using Sandbox.Game.Entities;
using VRage.Game;
using VRage.Game.Entity;
using VRageMath;

namespace SEGenerator.Analysis
{
    /// <summary>
    /// What the solar panels give as the sun moves, by the game's rule (MySolarGameLogicComponent): a panel's facing against the sun,
    /// times the share of eight points on it that rays in the game's physics find lit. The design's other grids shade it too.
    /// </summary>
    public sealed class Sunlight
    {
        const int Suns = 96;                                    // sun directions tried, spread evenly over the sphere
        const int Points = 8;
        const float Far = 100;                                  // metres: how far off the game looks for shade

        public readonly int Panels;
        /// <summary>Megawatts: as rated, at the best of the suns, on average over them all, and with the sun straight overhead.</summary>
        public readonly double Rated, Best, Average, Overhead;
        /// <summary>The best sun's direction, in the main grid's axes.</summary>
        public readonly Vector3D BestSun;

        internal static Sunlight Find(List<Stats.Part> parts, Frame frame, Scene scene)
        {
            var panels = parts.Where(p => p.Fat != null && p.Block.Def.Game is MySolarPanelDefinition).ToList();
            return panels.Count > 0 ? new Sunlight(panels, frame, scene) : null;
        }

        Sunlight(List<Stats.Part> panels, Frame frame, Scene scene)
        {
            Panels = panels.Count;
            Rated = panels.Sum(p => (double)((MySolarPanelDefinition)p.Block.Def.Game).MaxPowerOutput);
            // a spiral from pole to pole
            var suns = Enumerable.Range(0, Suns).Select(k =>
            {
                double z = 1 - (2 * k + 1.0) / Suns, turn = Math.PI * (1 + Math.Sqrt(5)) * (k + 0.5), r = Math.Sqrt(1 - z * z);
                return new Vector3D(r * Math.Cos(turn), r * Math.Sin(turn), z);
            }).ToList();
            suns.Add(Base6Directions.GetVector(frame.Up));
            var world = scene.MainGrid.WorldMatrix;
            var given = suns.Select(s => Output(panels, Vector3D.TransformNormal(s, world))).ToList();
            Overhead = given[Suns];
            Best = given.Take(Suns).Max();
            BestSun = suns[given.IndexOf(Best)];
            Average = given.Take(Suns).Average();
        }

        static double Output(List<Stats.Part> panels, Vector3D sun)
        {
            var hits = new List<MyPhysics.HitInfo>();
            double sum = 0;
            foreach (var p in panels)
            {
                var d = (MySolarPanelDefinition)p.Block.Def.Game;
                var at = p.Fat.WorldMatrix;
                Vector3D facing = Vector3D.TransformNormal(d.PanelOrientation, at);
                double angle = facing.Dot(sun);
                if (angle < 0 && d.IsTwoSided)
                    angle = -angle;
                if (angle <= 1e-6)
                    continue;
                // (ComputeSunAngle's points and rays)
                double side = at.Forward.Dot(facing), cell = p.Fat.CubeGrid.GridSize;
                int lit = 0;
                for (int i = 0; i < Points; i++)
                {
                    var point = at.Translation + (i % 4 - 1.5) * cell * side * (d.Size.X / 4.0) * at.Left + (i / 4 - 0.5) * cell * side * (d.Size.Y / 2.0) * at.Up
                        + cell * side * (d.Size.Z / 2.0) * facing * d.PanelOffset;
                    if (IsLit(p, point + sun * Far, point + sun * cell / 4, hits))
                        lit++;
                }
                sum += d.MaxPowerOutput * angle * lit / Points;
            }
            return sum;
        }

        /// <summary>As OnRayCastCompleted judges the ray's hits.</summary>
        static bool IsLit(Stats.Part p, Vector3D from, Vector3D to, List<MyPhysics.HitInfo> hits)
        {
            hits.Clear();
            MyPhysics.CastRay(to, from, hits, MyPhysics.CollisionLayers.DefaultCollisionLayer);
            foreach (var hit in hits)
            {
                if (hit.HkHitInfo.GetHitEntity() != p.Fat.CubeGrid)
                    return false;
                var first = p.Fat.CubeGrid.RayCastBlocks(from, to);
                if (first.HasValue && p.Fat.CubeGrid.GetCubeBlock(first.Value) != p.Slim)
                    return false;
            }
            return true;
        }
    }
}
