using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Definitions;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>The open cells round a grid that what's on it needs empty: what tools, connectors and pistons reach, where turrets turn, outer doors, what swings, and where craft land.</summary>
    static class KeepOut
    {
        const int Around = 2;                           // cells round turrets, outer doors, and what turns on a joint

        // how far a block works from one of its sides, in cells
        static readonly Dictionary<string, (Direction side, int cells)> s_reach = new Dictionary<string, (Direction, int)>
        {
            ["Drill"] = (Direction.Forward, 3), ["ShipWelder"] = (Direction.Forward, 3), ["ShipGrinder"] = (Direction.Forward, 3), ["ShipConnector"] = (Direction.Forward, 6),
            ["CameraBlock"] = (Direction.Forward, 6), ["LandingGear"] = (Direction.Down, 2), ["MagneticPlate"] = (Direction.Down, 2),
        };

        static readonly HashSet<string> s_joints = new HashSet<string> { "ExtendedPistonBase", "PistonBase", "MotorStator", "MotorAdvancedStator", "MotorSuspension", "ShipConnector", "MergeBlock", "LandingGear", "MagneticPlate" };
        static readonly HashSet<string> s_turning = new HashSet<string> { "MotorStator", "MotorAdvancedStator" };

        // what may have something flat against its front: it does nothing there
        static readonly HashSet<string> s_blind = new HashSet<string> { "light armour", "heavy armour", "armour panels", "walls and pillars", "floors and structural", "corridors and passages", "solar", "farms" };

        /// <summary>The cells a block works in ahead of itself; none for most.</summary>
        static IEnumerable<Vector3I> AheadOf(Block b, Site site)
        {
            (Direction side, int cells)? reach = s_reach.TryGetValue(b.Type, out var r) ? r : ((Direction, int)?)null;
            if (b.Def?.Game is MyPistonBaseDefinition piston)
                reach = (Direction.Up, (int)Math.Ceiling(piston.Maximum / site.Grid.CellSize) + 2);         // (its head's whole way)
            return reach is (Direction side, int far) ? b.Cells().SelectMany(c => Enumerable.Range(1, far).Select(k => c + Base6Directions.GetIntVector(b.ToGrid(side)) * k)) : Enumerable.Empty<Vector3I>();
        }

        /// <summary>The cells tools, connectors, cameras, landing gear and pistons work in, but for those the design has something in already: nothing new goes there, inside the hull either.</summary>
        public static HashSet<Vector3I> Worked(Site site) => site.Blocks.SelectMany(b => AheadOf(b, site)).Where(site.IsFree).Set();

        /// <summary>{cell: what it's kept clear for}.</summary>
        public static Dictionary<Vector3I, string> Of(Site site, Design design)
        {
            var kept = new Dictionary<Vector3I, string>(Vector3I.Comparer);
            var hull = design.Air.Envelope.Volume;
            void Keep(Vector3I c, string why)
            {
                if (!kept.ContainsKey(c))
                    kept[c] = why;
            }
            void KeepRound(Vector3I c, int by, string why, Func<Vector3I, bool> where = null)
            {
                Vector3I low = c - by, high = c + by;
                for (var it = new Vector3I_RangeIterator(ref low, ref high); it.IsValid(); it.MoveNext())
                    if (where?.Invoke(it.Current) != false)
                        Keep(it.Current, why);
            }
            foreach (var b in site.Blocks)
            {
                var cells = b.Cells().ToList();
                foreach (var c in AheadOf(b, site))
                    Keep(c, "in front of " + b.Type);
                if (s_joints.Contains(b.Type))
                    foreach (var c in cells.SelectMany(c => c.Neighbours()))
                        Keep(c, "around " + b.Type);
                bool door = b.IsDoor && cells.SelectMany(c => c.Neighbours()).Any(c => site.IsFree(c) && !hull.Contains(c));
                if (door)
                    cells.ForEach(c => KeepRound(c, Around, "around " + b.Type));
                else if (b.Family == "turrets")
                {
                    // (it turns and fires above the plane it stands on)
                    var up = b.ToGrid(Direction.Up);
                    int foot = cells.Min(c => Frame.Along(c, up));
                    cells.ForEach(c => KeepRound(c, Around, "around " + b.Type, n => Frame.Along(n, up) >= foot));
                }
                if (!s_blind.Contains(b.Family))
                    foreach (var c in b.Beyond(Direction.Forward))
                        Keep(c, "in front of " + b.Family);
            }
            foreach (var c in site.Others)
                KeepRound(c, 1, "another grid");
            foreach (var top in site.Grid.Tree.Skip(1).Where(g => g.Parent == site.Grid && s_turning.Contains(g.Joint?.Type)))
                foreach (var c in top.Tree.SelectMany(g => g.Blocks.SelectMany(b => b.Cells()).Select(c => design.Model.Main.CellAt(Vector3D.Transform(new Vector3D(c) * g.CellSize, g.Pose)))).Distinct(Vector3I.Comparer))
                    KeepRound(c, Around, "what turns on a joint");
            foreach (var c in design.Uses.Spaces.SelectMany(s => s.Cells))
                Keep(c, "where craft land");
            return kept;
        }
    }
}
