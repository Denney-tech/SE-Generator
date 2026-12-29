using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    // The rooms bolted onto the hull, once their machines stand: the hull's own windows, outside lights and trim, where it has enough of them to be its style.
    public sealed partial class Targets
    {
        void DressRooms()
        {
            foreach (var r in m_stretched?.Grown ?? new List<Grown>())
            {
                Direction up = m_design.Frame.Up;
                HullStyle.Worn window = Permitted(r.Style.Window), light = Permitted(r.Style.Light), trim = Permitted(r.Style.Trim);
                var its = new[] { (window, Windows(r, window, up), "windows"), (light, Lights(r, light), "lights"), (trim, TrimOf(r, trim, up), "blocks of trim") };
                var done = its.Where(i => i.Item2 > 0).Select(i => i.Item2 + " " + i.Item3 + " (" + i.Item1.Like.Key + ")").ToList();
                foreach (var worn in new[] { (r.Style.Window, window), (r.Style.Light, light), (r.Style.Trim, trim) }.Where(w => w.Item1 != null && w.Item2 == null).Select(w => w.Item1))
                    Warnings.Add("the room at " + r.Door + " goes without " + worn.Like.Key + ", which the hull wears: it needs a DLC the build may not use, and has no other look of its size");
                var none = new[] { (r.Style.Window, 0, "windows"), (r.Style.Light, 0, "lights"), (r.Style.Trim, 0, "blocks of trim") }.Where(i => i.Item1 == null).Select(i => i.Item3).ToList();
                Notes.Add("the room at " + r.Door + " dressed as the hull is: " + (done.Count > 0 ? string.Join(", ", done) : "nothing more has a place on it") + (none.Count > 0 ? "; the hull has no style of its own for " + string.Join(" or ", none) : ""));
            }
        }

        /// <summary>A block the hull wore before its looks were seen to, in the look and skin the build may use; null where it has none.</summary>
        HullStyle.Worn Permitted(HullStyle.Worn worn)
        {
            if (worn == null)
                return null;
            // (as big as it is on the hull, where that's one cell)
            var def = m_request.Looks.Choose(worn.Like.Def, m_main);
            if (def != null && def.Game.Size != Vector3I.One)
                def = m_request.Looks.Allows(worn.Like.Def.Game) ? worn.Like.Def : null;
            if (def == null)
                return null;
            var like = m_site.Restyled(worn.Like, def, worn.Like.Min, worn.Like.Orientation, bare: !m_request.Looks.AllowsSkin(worn.Like.Data.SkinSubtypeId));
            return new HullStyle.Worn { Like = like, Out = worn.Out, Along = worn.Along, InRows = worn.InRows, Count = worn.Count };
        }

        /// <summary>Windows in the room's side walls and beside its outer door, where a person looks out: side by side, or every other cell, as the hull has them.</summary>
        int Windows(Grown r, HullStyle.Worn worn, Direction up)
        {
            if (worn == null)
                return 0;
            int count = 0;
            foreach (var side in Cells.Around.Where(d => Frame.Square(d, up) && d != Base6Directions.GetFlippedDirection(r.Way)))
            {
                var on = Base6Directions.GetIntVector(Base6Directions.GetCross(side, up));
                int last = int.MinValue;
                foreach (var wall in r.Shell.Where(c => r.Cells.Contains(c.Next(Base6Directions.GetFlippedDirection(side)))).OrderBy(c => Vector3I.Dot(c, on)))
                {
                    int at = Vector3I.Dot(wall, on);
                    if (!worn.InRows && at == last + 1 || !m_site.Cells.TryGetValue(wall, out var was) || !Fairing.IsPiece(was) || Stay(was)
                        || !m_site.IsFree(wall.Next(side)) || !IsOutside(wall.Next(side)) || !m_site.IsFree(wall.Next(Base6Directions.GetFlippedDirection(side))) || !Glaze(was, side, worn.Like.Def, worn.Like))
                        continue;
                    last = at;
                    count++;
                }
            }
            return count;
        }

        /// <summary>The hull's outside lights beside the door that opens onto space.</summary>
        int Lights(Grown r, HullStyle.Worn worn)
        {
            if (worn == null || !(r.Outer is Vector3I outer))
                return 0;
            int count = 0;
            var along = Base6Directions.GetPerpendicular(worn.Out);
            foreach (var side in Cells.Around.Where(d => Frame.Square(d, r.Way) && Frame.Square(d, m_design.Frame.Up)))
                // (as it's turned on the hull, or the way of those that has the most in common with that)
                foreach (var onward in Cells.Around.Where(d => Frame.Square(d, r.Way)).OrderBy(d => d == along ? 0 : 1))
                    if (Fit(m_site.Like(worn.Like, worn.Like.Def, outer.Next(side).Next(r.Way), HullStyle.Turned(worn.Like.Orientation, worn.Out, along, r.Way, onward))))
                    {
                        count++;
                        break;
                    }
            return count;
        }

        /// <summary>A line of the hull's trim along the room's roof, off to the side of its way through.</summary>
        int TrimOf(Grown r, HullStyle.Worn worn, Direction up)
        {
            if (worn == null)
                return 0;
            var on = Base6Directions.GetIntVector(r.Way);
            var across = Base6Directions.GetIntVector(Base6Directions.GetCross(r.Way, up));
            foreach (var row in r.Shell.Where(c => r.Cells.Contains(c.Next(Base6Directions.GetFlippedDirection(up)))).GroupBy(c => Vector3I.Dot(c - r.Door, across)).OrderByDescending(g => System.Math.Abs(g.Key)).ThenBy(g => g.Key))
                foreach (var onward in new[] { r.Way, Base6Directions.GetFlippedDirection(r.Way) })
                {
                    int mark = m_site.Mark, count = 0;
                    foreach (var roof in row.OrderBy(c => Vector3I.Dot(c, on)))
                        if (Fit(m_site.Like(worn.Like, worn.Like.Def, roof.Next(up), HullStyle.Turned(worn.Like.Orientation, worn.Out, worn.Along, up, onward))))
                            count++;
                        else if (count > 0)
                            break;
                    if (count > 1)
                        return count;
                    m_site.Back(mark);
                }
            return 0;
        }

        /// <summary>Puts a block on the outside, where there's room for it, something holds it and nobody's way is barred.</summary>
        bool Fit(Block b)
        {
            if (!m_site.Clear(b) || b.Cells().Any(m_router.IsWorked) || !IsOutside(b.Min) || !m_site.Holds(b))
                return false;
            int mark = m_site.Mark;
            m_site.Add(b);
            if (Passage?.Keeps(new[] { b }) != false)
                return true;
            m_site.Back(mark);
            return false;
        }
    }
}
