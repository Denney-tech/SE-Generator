using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Sandbox.Definitions;
using Sandbox.Game.Entities;
using SpaceEngineers.Game.EntityComponents.GameLogic;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Blueprints
{
    /// <summary>The side of a block that works in the sun, as the game's solar logic has it: a solar panel's, an oxygen farm's, an algae farm's, a mod's.</summary>
    public sealed class SunPanel
    {
        // (the algae farms' component keeps its definition to itself)
        static readonly FieldInfo s_definition = typeof(MyNewSolarGameLogicComponent).GetField("m_componentDefinition", BindingFlags.Instance | BindingFlags.NonPublic);

        /// <summary>The way it faces, in the block's own directions; and whether its back works as well.</summary>
        public readonly Direction Face;
        public readonly bool TwoSided;
        /// <summary>The points the game looks for the sun from, in cells from the block's middle and in its own axes.</summary>
        public readonly IReadOnlyList<Vector3> Points;

        SunPanel(Vector3 facing, bool twoSided, IEnumerable<Vector3> points)
        {
            Face = Base6Directions.GetClosestDirection(facing);
            TwoSided = twoSided;
            Points = points.ToList();
        }

        /// <summary>A live block's; null for one the sun does nothing for.</summary>
        internal static SunPanel Of(MyCubeBlock block)
        {
            // (MySolarGameLogicComponent.ComputeSunAngle's eight points; how far along its facing doesn't change their cells)
            IEnumerable<Vector3> Spread(Vector3 facing)
            {
                var size = block.BlockDefinition.Size;
                float way = Vector3.Forward.Dot(facing);
                return Enumerable.Range(0, 8).Select(i => (i % 4 - 1.5f) * way * (size.X / 4f) * Vector3.Left + (i / 4 - 0.5f) * way * (size.Y / 2f) * Vector3.Up);
            }
            if (block?.BlockDefinition is MySolarPanelDefinition panel)
                return new SunPanel(panel.PanelOrientation, panel.IsTwoSided, Spread(panel.PanelOrientation));
            if (block?.BlockDefinition is MyOxygenFarmDefinition farm)
                return new SunPanel(farm.PanelOrientation, farm.IsTwoSided, Spread(farm.PanelOrientation));
            if (block != null && block.Components.TryGet(out MyNewSolarGameLogicComponent solar) && s_definition?.GetValue(solar) is MyNewSolarGameLogicComponentDefinition d && d.Pivots?.Length > 0)
                return new SunPanel(d.PanelOrientation, d.IsTwoSided, d.Pivots.Select(p => p.X * Vector3.Right + p.Y * Vector3.Up + p.Z * Vector3.Forward).Distinct());
            return null;
        }
    }
}
