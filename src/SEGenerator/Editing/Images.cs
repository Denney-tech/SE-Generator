using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using SEGenerator.Building;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Editing
{
    /// <summary>An edit's mirror images: across each plane asked for, and across several in turn.</summary>
    public sealed partial class Editor
    {
        static Vector3I Across(Vector3I c, int axis, double plane)
        {
            c[axis] = (int)Math.Round(2 * plane) - c[axis];
            return c;
        }

        static Vector3I Flipped(Vector3I way, int axis)
        {
            way[axis] = -way[axis];
            return way;
        }

        /// <summary>Its images, each with what it's called; null for one that nothing matches. One that's the edit itself again is left out.</summary>
        List<(Edit image, string where)> Images(Edit e)
        {
            var images = new List<(Edit, string)>();
            if (e.Mirror.Count == 0 || (e.Op == "wall" || e.Op == "rotate") && e.At.Count == 0)     // (one of nothing is refused by itself)
                return images;
            var site = SiteOf(e.Grid);
            var axes = e.Mirror.Keys.OrderBy(a => a).ToList();
            var seen = new HashSet<string> { SameAs(site, e) };
            foreach (int set in Enumerable.Range(1, (1 << axes.Count) - 1))
            {
                var some = axes.Where((a, i) => (set >> i & 1) != 0).ToList();
                var image = some.Aggregate(e.Copy(), (one, axis) => one == null ? null : ImageOf(site, one, axis, e.Mirror[axis]));
                if (image == null || seen.Add(SameAs(site, image)))
                    images.Add((image, "the " + string.Concat(some.Select(a => "XYZ"[a])) + " mirror"));
            }
            return images;
        }

        /// <summary>What an edit is about: two alike are the same edit.</summary>
        string SameAs(Site site, Edit e)
        {
            string Of(IEnumerable<Vector3I> cells) => string.Join(" ", cells.Sorted());
            switch (e.Op)
            {
                case "add": return "add " + e.Min;
                case "paste": return "paste " + e.By + " " + Of(e.At);
                case "zone":
                case "enclose": return e.Op + " " + Of(e.Cells);
                case "wall":
                case "slide":
                case "open":
                    var air = AirOf(site);
                    string room = LabelOf(air, e.Room)?.ToString() ?? e.Room.ToString();
                    // (a room's wall is the same one from any cell beside it)
                    return e.Op + " " + room + (e.Op == "slide" ? " " + e.By : e.Op == "wall" ? " " + (e.At[0] - e.Room) + " " + Vector3I.Dot(e.At[0], Vector3I.Abs(e.At[0] - e.Room)) : "");
                default: return e.Op + " " + Of(e.At.Select(c => At(site, c)?.Min ?? c));
            }
        }

        Edit ImageOf(Site site, Edit e, int axis, double plane)
        {
            var image = e.Copy();
            switch (e.Op)
            {
                case "paste": return null;                      // (copies as they stood)
                case "wall":
                    image.Room = Across(e.Room, axis, plane);
                    image.At = e.At.Select(c => Across(c, axis, plane)).ToList();
                    return image;
                case "open":
                case "slide":
                    image.Room = Across(e.Room, axis, plane);
                    image.By = Flipped(e.By, axis);
                    return image;
                case "zone":
                case "enclose":
                    image.Cells = e.Cells.Select(c => Across(c, axis, plane)).ToList();
                    return image;
                case "add":
                    if (site.Blocks.Count == 0 || !(BlockDef.Find(e.Key) is BlockDef def) || Base6Directions.GetAxis(e.Forward ?? Direction.Forward) == Base6Directions.GetAxis(e.Up ?? Direction.Up))
                        return null;
                    var here = site.Sketch(site.Blocks[0], def, e.Min, new MyBlockOrientation(e.Forward ?? Direction.Forward, e.Up ?? Direction.Up));
                    if (!(site.Mirror(here, axis, plane) is Block there))
                        return null;
                    (image.Key, image.Min, image.Forward, image.Up) = (there.Key, there.Min, there.Orientation.Forward, there.Orientation.Up);
                    image.Like = e.Like is Vector3I like ? Across(like, axis, plane) : (Vector3I?)null;
                    return image;
            }
            // the blocks that match its own on the other side
            var twins = new List<Vector3I>();
            foreach (var b in e.At.Select(c => At(site, c)))
            {
                if (b == null)
                    return null;
                Vector3I one = Across(b.Min, axis, plane), other = Across(b.Max, axis, plane), min = Vector3I.Min(one, other);
                if (!(At(site, min) is Block twin) || twin.Min != min || twin.Extent != b.Extent || twin.Key != b.Key && twin.Key != b.Def?.Across(axis, b.Orientation)?.Def.Key)
                    return null;
                twins.Add(min);
            }
            image.At = twins;
            image.By = Flipped(e.By, axis);
            if (e.Op == "turn")
                image.Axis = -Flipped(e.Axis, axis);            // (a turn seen in the mirror runs the other way round)
            if (e.Op == "rotate")
            {
                var b = At(site, e.At[0]);
                if (Base6Directions.GetAxis(e.Forward ?? b.Orientation.Forward) == Base6Directions.GetAxis(e.Up ?? b.Orientation.Up)
                    || !(b.Def?.Across(axis, new MyBlockOrientation(e.Forward ?? b.Orientation.Forward, e.Up ?? b.Orientation.Up)) is Mirrored turned))
                    return null;
                (image.Forward, image.Up) = (turned.Orientation.Forward, turned.Orientation.Up);
            }
            return image;
        }
    }
}
