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
    /// <summary>
    /// Edits of whole rooms: a wall moved, a room slid through the bigger one it stands in, opened up, or walled in. Each is made on the
    /// grid and then asked what air the rooms have; where one that held air would let it out, the edit is refused. A room is what people can
    /// walk in without a door (Air.Rooms): in a hull that leaks, all the air is one.
    /// </summary>
    public sealed partial class Editor
    {
        const int Shoves = 3;                   // cells a machine in a wall's way is pushed along
        static readonly HashSet<string> Links = new HashSet<string> { "stairs and ramps", "ladders", "lifts" };      // they join two levels: never pushed

        /// <summary>A grid's air with every door closed.</summary>
        Air AirOf(Site site) => new Air(Result.Grids[site.Grid.Index], new Dictionary<Vector3I, Vector3I>(Vector3I.Comparer));

        static int? LabelOf(Air air, Vector3I c) => air.RoomOf.TryGetValue(c, out int r) ? r : (int?)null;
        static bool IsOutside(Air air, Vector3I c) => !air.Envelope.Volume.Contains(c);

        /// <summary>The cells of the room at a cell, without those of its walls (a slope's cell shares the room's air).</summary>
        static HashSet<Vector3I> RoomAt(Air air, Vector3I c)
        {
            if (!(LabelOf(air, c) is int label))
                throw new Refused("there's no room at " + c);
            return air.Rooms[label].Cells.Where(q => !(air.Grid.Cells.TryGetValue(q, out var b) && IsShell(b))).Set();
        }

        static bool IsShell(Block b) => IsWall(b) || b.IsDoor;

        /// <summary>The blocks that stand in some air: no wall or door, and beside it or in it.</summary>
        static HashSet<Block> Standing(Site site, HashSet<Vector3I> air) => new HashSet<Block>(air.SelectMany(c => c.Neighbours().Append(c)).Distinct(Vector3I.Comparer).Select(c => At(site, c)).Where(b => b != null && !IsShell(b)));

        /// <summary>The plain piece most of some blocks are, to close a wall with; else an inside wall of the design's, or what it has most of.</summary>
        static Block PlainOf(Site site, IEnumerable<Block> blocks) => PlainOf(blocks) ?? PlainOf(site.Blocks.Where(IsInner)) ?? PlainOf(site.Blocks);
        static bool IsInner(Block b) => b.Subtype.Contains("InteriorWall");

        /// <summary>The plain piece most of some blocks are; never a window.</summary>
        static Block PlainOf(IEnumerable<Block> blocks)
        {
            var one = blocks.Where(b => b.Extent == Vector3I.One && IsWall(b) && b.Airtight == true && !b.Subtype.Contains("Window")).ToList();
            return one.GroupBy(b => b.Key).OrderByDescending(g => g.Count()).ThenBy(g => g.Key, StringComparer.Ordinal).FirstOrDefault()?.First();
        }

        /// <summary>Whether a block has a wall or a floor under it, by its own up, wherever it had one.</summary>
        static bool KeepsFooting(Site site, Block b, Vector3I by, Func<Vector3I, Block> after)
        {
            var cells = b.Cells().Set();
            var down = Base6Directions.GetIntVector(Base6Directions.GetFlippedDirection(b.Orientation.Up));
            bool had = cells.Any(c => !cells.Contains(c + down) && At(site, c + down) is Block o && IsWall(o));
            return !had || cells.All(c => cells.Contains(c + down) || after(c + down + by) is Block o && IsWall(o));
        }

        /// <summary>A place for a machine pushed along a way; null for none.</summary>
        static int? Pushed(Site site, Block b, Vector3I step, int most, Func<Vector3I, bool> isFree, Func<Vector3I, Block> after)
        {
            var cells = b.Cells().ToList();
            for (int k = 1; k <= most; k++)
                if (cells.All(c => isFree(c + step * k)) && KeepsFooting(site, b, step * k, after))
                    return k;
            return null;
        }

        /// <summary>Copies of a room's pieces, put where nothing stands.</summary>
        void Copy(Site site, IEnumerable<(Block like, Vector3I at, MyBlockOrientation pose)> pieces, string how)
        {
            foreach (var (like, at, pose) in pieces.ToList())
            {
                var b = site.Like(like, like.Def, at, pose);
                if (b.Cells().Select(c => At(site, c)).FirstOrDefault(o => o != null) is Block there)
                    throw new Refused(NameOf(there) + " is where a wall has to go");
                site.Add(b);
                m_placed[(site.Grid.Index, at)] = how;
            }
        }

        /// <summary>The air after an edit: no room that was closed may be open, or it's refused.</summary>
        Air After(Site site, Air before, Func<Vector3I, bool> isMeant)
        {
            m_model = null;
            var now = AirOf(site);
            var lost = before.Rooms.Where(r => r.Sealed).SelectMany(r => r.Cells).Where(c => now.Space.Contains(c) && !isMeant(c)).Take(1).ToList();
            if (lost.Count > 0)
                throw new Refused("it would open a room to space, at " + lost[0]);
            return now;
        }

        /// <summary>
        /// Moves the wall of a room that a cell is part of: out of the room, or into it. Its doors and what hangs on it go along; walls it
        /// lands on or passes go; a machine it lands on is pushed further; the sides of the strip that's gained are closed.
        /// </summary>
        string MoveWall(Site site, Vector3I at, Vector3I wallCell, int by)
        {
            var out1 = wallCell - at;
            if (by == 0 || out1.RectangularLength() != 1)
                throw new Refused(by == 0 ? "no distance to move the wall by" : "the wall's cell must be next to the room's");
            int axis = out1.X != 0 ? 0 : out1.Y != 0 ? 1 : 2, count = Math.Abs(by);
            var step = by > 0 ? out1 : -out1;
            var before = AirOf(site);
            var room = RoomAt(before, at);
            var inside = room.Concat(Standing(site, room).SelectMany(b => b.Cells())).Set();
            var wall = new HashSet<Block>(inside.Select(c => c + out1).Where(c => c[axis] == wallCell[axis] && !inside.Contains(c)).Select(c => At(site, c)).Where(b => b != null && IsShell(b) && b.Extent[axis] == 1));
            if (!(At(site, wallCell) is Block own) || !wall.Contains(own))
                throw new Refused("there's no wall or door of that room at " + wallCell);
            var cells = wall.SelectMany(b => b.Cells()).Set();
            var lands = cells.Select(c => c + step * count).Set();
            var passed = cells.SelectMany(c => Enumerable.Range(1, count - 1).Select(k => c + step * k)).Set();
            if (lands.Concat(passed).Any(c => IsOutside(before, c)))
                throw new Refused("the wall would leave the hull");

            // what hangs on nothing but the wall, on either side of it
            var hung = new HashSet<Block>(cells.SelectMany(c => new[] { c + out1, c - out1 }).Select(c => At(site, c)).Where(b => b != null && !IsShell(b) && b.Extent[axis] == 1));
            while (hung.RemoveWhere(b => Mounts.Of(b, site.Cells).Any(o => !wall.Contains(o) && !hung.Contains(o))) > 0) ;

            bool IsSkin(Block b) => b.Cells().Any(before.Envelope.Skin.Contains);
            var gone = new HashSet<Block>();
            var pushed = new List<(Block block, int by)>();
            var notes = new List<string>();
            foreach (var b in lands.Concat(passed).Set().Sorted().Select(c => At(site, c)).Where(b => b != null && !wall.Contains(b) && !hung.Contains(b)).Distinct())
            {
                bool isUnder = b.Cells().Any(lands.Contains);
                if (IsWall(b))
                {
                    if (!isUnder && !b.Cells().All(c => passed.Contains(c) || lands.Contains(c)))
                        continue;
                    if (!isUnder && IsSkin(b))                  // (where the wall lands it's the skin instead)
                        throw new Refused("the wall would go through the hull's skin at " + b.Min);
                    gone.Add(b);
                }
                else if (isUnder)
                {
                    if (b.IsDoor || Links.Contains(b.Family))
                        throw new Refused(NameOf(b) + " is where the wall would land" + (b.IsDoor ? "" : ": it joins two levels, so it can't be pushed"));
                    pushed.Add((b, 0));
                }
            }
            var leaves = new HashSet<Block>(wall.Concat(hung).Concat(gone).Concat(pushed.Select(p => p.block)));
            var taken = lands.Set();
            Block Then(Vector3I c) => At(site, c) is Block b && !leaves.Contains(b) ? b : null;
            for (int i = 0; i < pushed.Count; i++)
            {
                var b = pushed[i].block;
                if (!(Pushed(site, b, step, Shoves, c => Then(c) == null && !taken.Contains(c) && !passed.Contains(c) && !IsOutside(before, c), Then) is int k))
                    throw new Refused(NameOf(b) + " is where the wall would land, and can't be pushed on");
                pushed[i] = (b, k);
                taken.UnionWith(b.Cells().Select(c => c + step * k));
                notes.Add(NameOf(b) + " pushed " + k + " cells out of the wall's way");
            }
            foreach (var b in hung.OrderBy(b => b.Min.X).ThenBy(b => b.Min.Y).ThenBy(b => b.Min.Z).ToList())
                if (b.Cells().Select(c => c + step * count).Any(c => Then(c) != null || taken.Contains(c)))
                {
                    if (b.Cells().Any(lands.Contains))
                        throw new Refused(NameOf(b) + " hangs where the wall would land, and can't go along");
                    hung.Remove(b);
                    leaves.Remove(b);
                    notes.Add(NameOf(b) + " stays where it hung: its new place isn't free");
                }
            Clear(site, gone);
            Put(site, wall.Concat(hung).Select(b => (b, b.Min + step * count, b.Orientation, "wall moved")).Concat(pushed.Select(p => (p.block, p.block.Min + step * p.by, p.block.Orientation, "wall moved"))).ToList());

            // the strip gained is the growing side's, up to walls of its own: its sides are closed against any other air
            var strip = cells.SelectMany(c => Enumerable.Range(0, count).Select(k => c + step * k)).Where(c => At(site, c) == null).Set();
            var grows = by > 0 ? new HashSet<int?> { LabelOf(before, at) } : new HashSet<int?>(cells.Select(c => c + out1).Where(c => At(site, c) == null && !room.Contains(c)).Select(c => LabelOf(before, c)));
            var sides = new HashSet<Vector3I>(Vector3I.Comparer);
            foreach (var q in strip.SelectMany(c => c.Neighbours()).Distinct(Vector3I.Comparer).Where(q => At(site, q) == null && !strip.Contains(q) && q[axis] != wallCell[axis] - step[axis]))
            {
                if (IsOutside(before, q))
                    throw new Refused("the room would open to space at " + q);
                if (!(LabelOf(before, q) is int label) || !grows.Contains(label))
                    if (by > 0 || room.Contains(q))
                        sides.Add(q);
            }
            var plain = PlainOf(site, wall);
            if (sides.Count > 0 && plain == null)
                throw new Refused("the design has no plain piece to close the strip's sides with");
            Copy(site, sides.Sorted().Select(c => (plain, c, plain.Orientation)), "wall added");

            var now = After(site, before, c => false);
            int plane = wallCell[axis] + step[axis] * count;
            var seed = room.Where(c => (plane - c[axis]) * out1[axis] > 0 && LabelOf(now, c) != null).Sorted().Select(c => (Vector3I?)c).FirstOrDefault(c => c == at) ?? room.Where(c => (plane - c[axis]) * out1[axis] > 0 && LabelOf(now, c) != null).Sorted().Select(c => (Vector3I?)c).FirstOrDefault()
                ?? throw new Refused("the wall would fill the whole room");
            var after = RoomAt(now, seed);
            if (after.Where(c => LabelOf(before, c) is int l && l != LabelOf(before, at) && !strip.Contains(c)).Take(1).ToList() is var other && other.Count > 0)
                throw new Refused("the room would open into the one beside it, at " + other[0]);
            int gained = after.Count - room.Count;
            return wall.Count + " wall blocks moved " + count + " cells " + (by > 0 ? "out" : "in") + (hung.Count > 0 ? ", " + hung.Count + " that hang on it along" : "") + ", the room " + (gained >= 0 ? "gained " : "lost ") + Math.Abs(gained) + " cells"
                + (gone.Count > 0 ? "; " + gone.Count + " wall pieces taken out" : "") + (sides.Count > 0 ? "; " + sides.Count + " added at the sides" : "") + string.Concat(notes.Select(n => "; " + n));
        }

        /// <summary>A room as it can be parted from the hull: what's its own, and what it shares.</summary>
        sealed class Part
        {
            public Air Air;
            /// <summary>Its air; and that with what stands in it.</summary>
            public HashSet<Vector3I> Room, Inside;
            /// <summary>The bigger room it stands in: the air most of its walls face.</summary>
            public int? Home;
            public readonly HashSet<Block> Standing = new HashSet<Block>(), Own = new HashSet<Block>(), Shared = new HashSet<Block>();
        }

        /// <summary>
        /// Tells a room's own walls from those it shares. Its own have nothing but the bigger room behind them, or nothing at all. A
        /// surface that goes on past the room is shared, whatever lies behind it: the deck under it, a long partition it's built against.
        /// </summary>
        Part PartOf(Site site, Vector3I at)
        {
            var p = new Part { Air = AirOf(site) };
            p.Room = RoomAt(p.Air, at);
            p.Standing.UnionWith(Standing(site, p.Room));
            HashSet<Vector3I> Round(IEnumerable<Vector3I> cells) => cells.SelectMany(c => from x in Enumerable.Range(-1, 3) from y in Enumerable.Range(-1, 3) from z in Enumerable.Range(-1, 3) select c + new Vector3I(x, y, z)).Set();
            var reach = Round(p.Room.Concat(p.Standing.SelectMany(b => b.Cells())));
            // (one set in its wall behind those, a conveyor through it, goes with the wall)
            p.Standing.UnionWith(p.Standing.SelectMany(b => b.Cells()).SelectMany(c => c.Neighbours()).Select(c => At(site, c)).Where(b => b != null && !IsShell(b) && b.Cells().All(reach.Contains)).ToList());
            p.Inside = p.Room.Concat(p.Standing.SelectMany(b => b.Cells())).Set();
            reach = Round(p.Inside);
            var shell = new HashSet<Block>(p.Inside.SelectMany(c => c.Neighbours()).Select(c => At(site, c)).Where(b => b != null && IsShell(b)));

            IEnumerable<Vector3I> Beyond(Block b) => b.Cells().SelectMany(c => c.Neighbours()).Where(c => At(site, c) == null && !p.Inside.Contains(c)).Distinct(Vector3I.Comparer);
            p.Home = shell.SelectMany(Beyond).Select(c => LabelOf(p.Air, c)).Where(l => l != null).GroupBy(l => l).OrderByDescending(g => g.Count()).ThenBy(g => g.Key).FirstOrDefault()?.Key;
            bool IsHome(Vector3I c) => p.Home != null && LabelOf(p.Air, c) == p.Home;
            bool GoesOn(Block b)
            {
                foreach (var c in b.Cells())
                    foreach (var way in Cells.Around.Where(d => p.Inside.Contains(c.Next(Base6Directions.GetFlippedDirection(d)))))
                        foreach (var along in Cells.Around.Where(d => Frame.Square(d, way)))
                        {
                            var q = c.Next(along);
                            while (reach.Contains(q) && At(site, q) is Block o && IsWall(o))
                                q = q.Next(along);
                            var side = q.Next(Base6Directions.GetFlippedDirection(way));
                            if (!reach.Contains(q) && At(site, q) is Block on && IsWall(on) && At(site, side) == null && !p.Inside.Contains(side) && !IsOutside(p.Air, side))
                                return true;
                        }
                return false;
            }
            var goesOn = new HashSet<Block>(shell.Where(GoesOn));
            // (one that keeps the air from getting out, by way of what stands behind it, is the hull's)
            bool HoldsOut(Block b) => p.Air.Rooms[p.Air.RoomOf[at]].Sealed && b.Cells().Any(c => Cells.Around.Any(d => p.Air.Space.Contains(c.Next(d)) && !p.Air.Passes(c, d)));
            p.Own.UnionWith(shell.Where(b => !goesOn.Contains(b) && Beyond(b).All(IsHome) && !HoldsOut(b)));
            // the pieces at its corners, between two of its own
            for (bool any = true; any;)
            {
                any = false;
                foreach (var b in p.Own.SelectMany(b => b.Cells()).SelectMany(c => c.Neighbours()).Select(c => At(site, c)).Where(b => b != null && IsWall(b) && !p.Own.Contains(b) && !shell.Contains(b)).Distinct().ToList())
                {
                    var near = b.Cells().SelectMany(c => c.Neighbours()).Select(c => At(site, c)).Where(o => o != null && o != b).Distinct().ToList();
                    if (near.Count(p.Own.Contains) >= 2 && !near.Any(goesOn.Contains) && Beyond(b).Any() && Beyond(b).All(IsHome) && !HoldsOut(b))
                        any |= p.Own.Add(b);
                }
            }
            p.Shared.UnionWith(shell.Where(b => !p.Own.Contains(b)));
            return p;
        }

        /// <summary>Takes a room's own walls and doors away, so that it's part of the bigger room it stands in.</summary>
        string OpenUp(Site site, Vector3I at)
        {
            var p = PartOf(site, at);
            if (p.Own.Count == 0)
                throw new Refused("the room has no walls of its own: it shares them all with the hull, a deck or another room");
            if (p.Home == null || p.Air.Rooms[p.Home.Value].Cells.Count <= p.Room.Count)
                throw new Refused("it is the bigger room: open those standing in it");
            Clear(site, p.Own);
            var now = After(site, p.Air, c => false);
            if (LabelOf(now, at) is int label && !p.Air.Rooms[p.Home.Value].Cells.Any(c => LabelOf(now, c) == label))
                throw new Refused("the room would still be closed");
            return "the room of " + p.Room.Count + " cells opened: " + p.Own.Count + " of its walls and doors taken away, " + p.Shared.Count + " it shares stayed";
        }

        /// <summary>
        /// Moves a room through the bigger one it stands in, with its own walls and doors and all that's in it. A wall it shares stays,
        /// and it gets one like it where none stands; machines in its way are pushed on; conveyors through its walls are cut.
        /// </summary>
        string Slide(Site site, Vector3I at, Vector3I by)
        {
            if (by == Vector3I.Zero)
                throw new Refused("no distance to move the room by");
            var p = PartOf(site, at);
            var moving = new HashSet<Block>(p.Own.Concat(p.Standing));
            var notes = new List<string>();
            var cuts = new List<string>();
            foreach (var b in p.Standing)
            {
                bool IsOther(Block o) => !moving.Contains(o) && !p.Shared.Contains(o);
                cuts.AddRange(Met(site, b).Where(IsOther).Select(o => NameOf(b) + " from " + NameOf(o)));
                if (Mounts.Of(b, site.Cells).FirstOrDefault(o => IsOther(o) && !Met(site, b).Contains(o) && !Mounts.Of(o, site.Cells).All(moving.Contains)) is Block out1)
                    throw new Refused(NameOf(b) + " goes on out of the room, into " + NameOf(out1));
            }
            for (int added = 1; added > 0;)
            {
                var hung = moving.SelectMany(b => Mounts.Of(b, site.Cells)).Where(o => !moving.Contains(o) && !p.Shared.Contains(o) && !IsShell(o)).Distinct().Where(o => Mounts.Of(o, site.Cells).All(moving.Contains)).ToList();
                moving.UnionWith(hung);
                added = hung.Count;
            }
            Block Then(Vector3I c) => At(site, c) is Block b && !moving.Contains(b) ? b : null;
            var foot = p.Inside.Concat(moving.SelectMany(b => b.Cells())).Concat(p.Shared.SelectMany(b => b.Cells())).Select(c => c + by).Set();
            if (foot.FirstOrDefault(c => IsOutside(p.Air, c)) is var gone && foot.Contains(gone) && IsOutside(p.Air, gone))
                throw new Refused("the room would leave the hull, at " + gone);

            // what stands where it lands, in the bigger room, goes on ahead of it
            var pushed = new List<(Block block, Vector3I by)>();
            var taken = new HashSet<Vector3I>(Vector3I.Comparer);
            bool isStraight = Enumerable.Range(0, 3).Count(i => by[i] != 0) == 1;
            foreach (var b in foot.Sorted().Select(Then).Where(b => b != null && !IsShell(b)).Distinct().ToList())
            {
                var step = Vector3I.Sign(by);
                int? k = !isStraight || Links.Contains(b.Family) ? null : Pushed(site, b, step, by.RectangularLength() + Shoves, c => (Then(c) == null || Then(c) == b) && !foot.Contains(c) && !taken.Contains(c) && !IsOutside(p.Air, c), Then);
                if (k == null)
                    throw new Refused(NameOf(b) + " is in the room's way, and there's nowhere to push it");
                pushed.Add((b, step * k.Value));
                taken.UnionWith(b.Cells().Select(c => c + step * k.Value));
                notes.Add(NameOf(b) + " pushed " + k + " cells out of the room's way");
            }

            // a wall onto walls that stand there: those serve
            var serves = new HashSet<Block>();
            foreach (var b in moving)
            {
                var hit = b.Cells().Select(c => Then(c + by)).ToList();
                if (hit.All(o => o == null || pushed.Any(x => x.block == o)))
                    continue;
                if (!IsWall(b) || !hit.All(o => o != null && IsWall(o)))
                    throw new Refused(NameOf(hit.First(o => o != null)) + " is in the way of the room's " + NameOf(b));
                serves.Add(b);
            }
            var plain = PlainOf(site, p.Own.Concat(p.Shared));
            var copies = new List<(Block, Vector3I, MyBlockOrientation)>();
            bool hasDoor = p.Own.Any(b => b.IsDoor), lacksDoor = false;
            foreach (var b in p.Shared.OrderBy(b => b.Min.X).ThenBy(b => b.Min.Y).ThenBy(b => b.Min.Z))
            {
                var cells = b.Cells().Select(c => c + by).ToList();
                // (what the room's own walls take, or walls that stand)
                bool IsTaken(Vector3I c) => Then(c) is Block o && IsWall(o) || moving.Any(m => m.Cells().Any(x => x + by == c));
                if (cells.All(IsTaken))
                    continue;
                if (cells.Any(c => Then(c) is Block o && !pushed.Any(x => x.block == o) || IsTaken(c)))
                {
                    if (b.Extent == Vector3I.One || plain == null)
                        throw new Refused(NameOf(cells.Select(Then).First(o => o != null)) + " is in the way of the room's wall");
                    copies.AddRange(cells.Where(c => !IsTaken(c)).Select(c => (plain, c, plain.Orientation)));
                    continue;
                }
                bool opens = b.IsDoor && b.Cells().SelectMany(c => Cells.Around.Where(d => p.Inside.Contains(c.Next(Base6Directions.GetFlippedDirection(d)))).Select(d => c.Next(d) + by)).ToList() is var beyond && beyond.Count > 0 && beyond.All(c => Then(c) == null && !IsOutside(p.Air, c));
                if (b.IsDoor && !opens)
                {
                    if (plain == null)
                        throw new Refused("the door " + NameOf(b) + " is another room's too, and the design has no plain piece to close the room's wall with");
                    copies.AddRange(cells.Select(c => (plain, c, plain.Orientation)));
                    notes.Add("the door " + NameOf(b) + " stays, as it opens onto another room: the moved room has wall there");
                    lacksDoor = true;
                    continue;
                }
                copies.Add((b, b.Min + by, b.Orientation));
                hasDoor |= b.IsDoor;
                if (b.IsDoor)
                    notes.Add("the door " + NameOf(b) + " stays, as it opens onto another room: the moved room has one like it");
            }
            var doors = p.Own.Where(b => b.IsDoor).SelectMany(b => b.Cells().SelectMany(c => Cells.Around.Where(d => p.Inside.Contains(c.Next(Base6Directions.GetFlippedDirection(d)))).Select(d => (door: b, at: c.Next(d) + by)))).ToList();
            Clear(site, serves);
            Put(site, moving.Where(b => !serves.Contains(b)).Select(b => (b, b.Min + by, b.Orientation, "room moved")).Concat(pushed.Select(x => (x.block, x.block.Min + x.by, x.block.Orientation, "room moved"))).ToList());
            Copy(site, copies, "wall added");

            var now = After(site, p.Air, c => false);
            var there = RoomAt(now, at + by);
            var want = p.Room.Select(c => c + by).Set();
            if (there.Where(c => !want.Contains(c)).Sorted().Take(1).ToList() is var more && more.Count > 0)
                throw new Refused("the moved room wouldn't be closed: its air would get to " + more[0]);
            FacesBlocks = doors.Any(d => At(site, d.at) != null) || lacksDoor && !hasDoor;
            foreach (var d in doors.Where(d => At(site, d.at) != null).GroupBy(d => d.door).Select(g => g.First()))
                notes.Add("the door " + NameOf(d.door) + " opens onto " + NameOf(At(site, d.at)) + " there");
            if (lacksDoor && !hasDoor)
                notes.Add("the moved room has no door");
            if (cuts.Count > 0)
                notes.Add("conveyors cut at its wall: " + string.Join(", ", cuts.Distinct().Take(4)));
            // the zones painted on it go along
            var went = p.Room.Where(c => m_painted.ContainsKey((site.Grid.Index, c))).ToDictionary(c => c + by, c => m_painted[(site.Grid.Index, c)], Vector3I.Comparer);
            foreach (var c in p.Room)
                m_painted.Remove((site.Grid.Index, c));
            foreach (var w in went)
                m_painted[(site.Grid.Index, w.Key)] = w.Value;
            return "the room of " + p.Room.Count + " cells moved by " + by + " with " + p.Own.Count + " walls and doors of its own and " + (moving.Count - p.Own.Count) + " other blocks; " + p.Shared.Count + " shared ones stayed"
                + (serves.Count > 0 ? "; " + serves.Count + " of its pieces met walls already there" : "") + (copies.Count > 0 ? "; " + copies.Count + " copied for it" : "") + string.Concat(notes.Select(n => "; " + n));
        }

        /// <summary>Walls in some cells of a room: a plain piece in every open cell round them, with a door at the floor where one can open.</summary>
        string Enclose(Site site, HashSet<Vector3I> cells)
        {
            var before = AirOf(site);
            var open = cells.Where(c => At(site, c) == null).Set();
            if (open.Count == 0)
                throw new Refused("none of those cells are open");
            if (open.Any(c => IsOutside(before, c)))
                throw new Refused("those cells are open to space");
            var ring = cells.SelectMany(c => c.Neighbours()).Where(c => !cells.Contains(c) && At(site, c) == null).Set();
            if (ring.FirstOrDefault(c => IsOutside(before, c)) is var out1 && ring.Contains(out1) && IsOutside(before, out1))
                throw new Refused("the room would open to space at " + out1);
            if (ring.Count == 0)
                throw new Refused("those cells are a closed room already");
            // an inside wall of the room round it, else of the design, before any armour
            var label = LabelOf(before, open.Sorted().First());
            var round = before.RoomOf.Keys.Where(c => label != null && LabelOf(before, c) == label).SelectMany(c => c.Neighbours()).Distinct(Vector3I.Comparer).Select(c => At(site, c)).Where(b => b != null).ToList();
            var plain = PlainOf(round.Where(IsInner)) ?? PlainOf(site.Blocks.Where(IsInner)) ?? PlainOf(round) ?? PlainOf(site.Blocks) ?? throw new Refused("the design has no plain wall piece");
            Vector3I? doorAt = null;
            string lacks = " and no door, as the design has none of one cell";
            if (site.Blocks.Where(b => b.IsDoor && b.Extent == Vector3I.One && b.Def != null).GroupBy(b => b.Key).OrderByDescending(g => g.Count()).FirstOrDefault()?.First() is Block door)
            {
                lacks = " and no door: none could open onto a floor";
                var up = door.Orientation.Up;
                bool HasFloor(Vector3I c) => At(site, c.Next(Base6Directions.GetFlippedDirection(up))) is Block b && IsWall(b);
                foreach (var (c, way) in ring.Sorted().SelectMany(c => Cells.Around.Where(d => Frame.Square(d, up)).Select(d => (c, d))))
                {
                    Vector3I behind = c.Next(Base6Directions.GetFlippedDirection(way)), ahead = c.Next(way);
                    if (!open.Contains(behind) || At(site, ahead) != null || cells.Contains(ahead) || ring.Contains(ahead) || IsOutside(before, ahead) || !HasFloor(c) || !HasFloor(behind) || !HasFloor(ahead))
                        continue;
                    // (turned so that it opens the way its own does)
                    var pose = Cells.Around.Where(d => Frame.Square(d, up)).Select(d => new MyBlockOrientation(d, up)).FirstOrDefault(o => site.Sketch(door, door.Def, c, o) is Block b && !b.AlwaysSeals(c, way) && !b.AlwaysSeals(c, Base6Directions.GetFlippedDirection(way)));
                    if (pose.Equals(default(MyBlockOrientation)))
                        continue;
                    doorAt = c;
                    Copy(site, new[] { (door, c, pose) }, "wall added");
                    break;
                }
            }
            Copy(site, ring.Where(c => c != doorAt).Sorted().Select(c => (plain, c, plain.Orientation)), "wall added");
            if (doorAt is Vector3I d1 && !site.Holds(At(site, d1)))
            {
                Clear(site, new[] { At(site, d1) });
                Copy(site, new[] { (plain, d1, plain.Orientation) }, "wall added");
                (doorAt, lacks) = (null, " and no door: nothing where one could open would hold it");
            }
            var now = After(site, before, c => false);
            var leaks = LeaksOf(site, now, open, cells);
            return "a room of " + open.Count + " cells walled in: " + (ring.Count - (doorAt == null ? 0 : 1)) + " wall pieces" + (doorAt is Vector3I d2 ? " and a door at " + d2 : lacks)
                + (leaks.Count > 0 ? "; it isn't airtight: its air still gets through " + string.Join(", ", leaks.Take(4).Select(b => NameOf(b) + " at " + b.Min)) + (leaks.Count > 4 ? " and " + (leaks.Count - 4) + " more" : "") : "");
        }

        /// <summary>The blocks round some open cells that let their air on, to open cells that aren't of them or to space.</summary>
        static List<Block> LeaksOf(Site site, Air air, HashSet<Vector3I> open, HashSet<Vector3I> cells)
        {
            var leaks = new List<Block>();
            var seen = new HashSet<Block>();
            foreach (var c in open.Sorted())
                foreach (var d in Cells.Around)
                {
                    var n = c.Next(d);
                    if (!(At(site, n) is Block b) || !air.Passes(c, d) || !seen.Add(b))
                        continue;
                    if (Cells.Reach(n, q => !open.Contains(q) && q.IsInsideInclusiveEnd(air.Grid.Min - 1, air.Grid.Max + 1), air.Passes).Any(q => At(site, q) == null && !cells.Contains(q)))
                        leaks.Add(b);
                }
            return leaks;
        }
    }
}
