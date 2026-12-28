using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Building
{
    /// <summary>
    /// Shut-off spaces made rooms: a sealed space nobody gets into, with floor enough, is a room already but for a door. One wall block between it and where people walk
    /// becomes the design's own door, where the whole walk, in the game's physics, then reaches it and loses nothing.
    /// </summary>
    public sealed partial class Targets
    {
        const int FloorLeast = 4;                       // cells of floor a space needs to be worth a door
        const int VoidsMost = 3, DoorsTried = 4;        // opened for one target; walls tried a space

        // the rooms opened, and those no door could be put to
        readonly HashSet<int> m_opened = new HashSet<int>(), m_shut = new HashSet<int>();

        /// <summary>Opens the biggest space left; the room, or null.</summary>
        /// <param name="unfit">Rooms that have no place for what's to go in.</param>
        int? OpenVoid(HashSet<int> unfit)
        {
            Direction up = m_design.Frame.Up, down = Base6Directions.GetFlippedDirection(up);
            var door = m_site.Blocks.Where(b => (b.Type == "Door" || b.Type == "AirtightSlideDoor") && b.Extent == Vector3I.One && b.Def != null).GroupBy(b => b.Def).OrderByDescending(g => g.Count()).FirstOrDefault()?.First();
            var def = door?.Def ?? (m_site.Grid.Large ? BlockDef.Find("Door/") : null);
            def = def == null ? null : m_request.Looks.Choose(def, m_main);
            if (def == null)
                return null;
            var spaces = m_design.Air.Rooms.Select((r, i) => (room: r, index: i)).Where(r => r.room.Sealed && !m_opened.Contains(r.index) && !m_shut.Contains(r.index) && !unfit.Contains(r.index) && !r.room.Cells.Any(Passage.Stands))
                .Select(r => (r.index, floor: r.room.Cells.Where(c => m_site.IsFree(c) && m_site.Cells.ContainsKey(c.Next(down))).ToList())).Where(r => r.floor.Count >= FloorLeast).OrderByDescending(r => r.floor.Count).ToList();
            foreach (var (index, floor) in spaces)
            {
                var walls = floor.Sorted().SelectMany(c => Cells.Around.Where(d => Frame.Square(d, up)).Select(d => (inside: c, way: d, wall: c.Next(d))))
                    .Where(w => Passage.Stands(w.wall.Next(w.way)) && m_site.Cells.TryGetValue(w.wall, out var b) && IsWall(b)).GroupBy(w => w.wall, Vector3I.Comparer).Select(g => g.First()).ToList();
                int tried = 0;
                foreach (var (inside, way, wall) in walls)
                {
                    if (tried == DoorsTried)
                        break;
                    int mark = m_site.Mark;
                    var was = m_site.Cells[wall];
                    var held = Mounts.Of(was, m_site.Cells).ToList();
                    var put = m_site.Like(door ?? was, def, wall, new MyBlockOrientation(way, up), plain: true);     // (in no group: an airlock's doors open and close together)
                    m_site.Remove(was);
                    m_site.Add(put);
                    Design opened = null;
                    if (m_site.Holds(put) && m_site.StillTogether(held) && !IsBurnt(put) && m_seal.Holds(new[] { wall }) && ++tried > 0
                        && Passage.Follow((opened = new Design(Model.Of(m_build))).Walk, m_design.Air.Rooms[index].Cells, wall))
                    {
                        m_rooms.Reach(m_site, Passage);
                        m_opened.Add(index);
                        m_site.OnBack(() => m_opened.Remove(index));
                        var ways = WaysThrough;                 // (from its door to its stairs as well)
                        m_through = ways.Union(opened.Plan.Circulation.Through(opened.Walk.Reached), Vector3I.Comparer).Set();
                        m_site.OnBack(() => m_through = ways);
                        Notes.Add(string.Format("a shut-off space of {0} cells opened with a door ({1}) at {2}", m_design.Air.Rooms[index].Cells.Count, def.Key, wall));
                        return index;
                    }
                    m_site.Back(mark);
                }
                m_shut.Add(index);
            }
            return null;
        }
    }
}
