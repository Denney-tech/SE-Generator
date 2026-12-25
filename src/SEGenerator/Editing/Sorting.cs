using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Editing
{
    /// <summary>What's asked of a design's layout: rooms that stand against it to be moved, and what's allowed besides the design's own rules.</summary>
    public sealed class LayoutRequest
    {
        public bool Sorts { get; private set; }
        public readonly List<string> Allowed = new List<string>();

        /// <param name="said">sort, KIND=DECK or KIND=any.</param>
        public void Set(string said)
        {
            if (said == "sort")
                Sorts = true;
            else
            {
                LayoutRules.Read(said);
                Allowed.Add(said);
            }
        }
    }

    /// <summary>
    /// Moves each room that stands on a deck its layout doesn't put it on to the nearest it does, with its walls, its doors and what's in it, through the bigger room
    /// both are in. A zone painted in a bigger room is walled in first. What can't be moved stays, and is told of.
    /// </summary>
    static class Sorting
    {
        const int Aside = 10;                   // cells a room goes aside of straight up or down
        const string ByHand = " would be moved, which was put there by hand";
        const int Tried = 60;                   // places tried for a room, each a whole look at the ship's air
        const int DoorsClear = 40;              // ... in which one where its doors open onto floor is looked for

        /// <summary>What a sort did: the edits it made, what moved and what stays, and how many rooms stood against the layout and do now.</summary>
        public sealed class Sorted
        {
            public readonly List<Edit> Edits = new List<Edit>();
            public readonly List<string> Moved = new List<string>();
            public readonly List<(LayoutRules.Stray stray, string why)> Stay = new List<(LayoutRules.Stray, string)>();
            public int Before, After;

            /// <summary>... in lines, as a build tells of it.</summary>
            public IEnumerable<string> Notes => Moved.Concat(Stay.Select(s => s.why + "; " + s.stray.Allows + " lets it stay")).Select(s => "  " + s)
                .Prepend("layout: " + Before + (Before == 1 ? " room stands" : " rooms stand") + " against it, " + After + " after " + Moved.Count + (Moved.Count == 1 ? " was moved" : " were moved"));
        }

        /// <param name="rules">The layout, of the design this one was made from.</param>
        public static Sorted Sort(Editor editor, LayoutRules rules)
        {
            var sorted = new Sorted();
            var first = rules.Check(editor.Analysed());
            var placed = editor.HandPlaced();                   // (which stay where they were put)
            // (a zone's name may be another's once one has moved: each is known by its cells)
            foreach (var stray in first)
            {
                var edits = new List<Edit>();
                if (Move(editor, rules, placed, stray, edits, out string said))
                {
                    sorted.Moved.Add(said);
                    sorted.Edits.AddRange(edits);
                }
                else
                    sorted.Stay.Add((stray, said));
            }
            (sorted.Before, sorted.After) = (first.Count, sorted.Moved.Count == 0 ? first.Count : rules.Check(editor.Analysed()).Count);
            return sorted;
        }

        /// <param name="edits">Those that move it.</param>
        static bool Move(Editor editor, LayoutRules rules, IReadOnlyList<Block> placed, LayoutRules.Stray stray, List<Edit> edits, out string said)
        {
            var z = stray.Zone;
            string who = z.Id + " (" + z.Kind + (z.Area?.IsPainted == true ? ", painted" : "") + ", deck " + stray.Deck + ")";
            var main = editor.Result.Main;
            var up = new Design(editor.Result).Frame.Up;
            var air = new Air(main, new Dictionary<Vector3I, Vector3I>(Vector3I.Comparer));
            if (!(z.Cells.Where(c => !main.Cells.ContainsKey(c) && air.RoomOf.ContainsKey(c)).Sorted().Select(c => (Vector3I?)c).FirstOrDefault() is Vector3I seed))
            {
                said = who + " stays: its " + z.Cells.Count + " cells are in no closed room";
                return false;
            }
            HashSet<Vector3I> Round(Air of) => of.Rooms[of.RoomOf[seed]].Cells;
            bool IsPart(HashSet<Vector3I> room) => room.Count > Math.Max(2 * z.Cells.Count, z.Cells.Count + 8);
            var room_ = Round(air);
            string walled = "";
            int mark = editor.Mark();
            if (IsPart(room_))
            {
                var wall = Edit.ToEnclose(main.Index, z.Cells);
                string why = z.Area?.IsPainted == true ? Try(wall) : "make it a room of its own, or allow it there";
                if (why == null)
                {
                    edits.Add(wall);
                    main = editor.Result.Main;
                    air = new Air(main, new Dictionary<Vector3I, Vector3I>(Vector3I.Comparer));
                    room_ = Round(air);
                    walled = "walled in, and ";
                    why = IsPart(room_) ? "walls round it don't close it off" + (editor.Said is string note && note.IndexOf("; it isn't airtight") is var i && i >= 0 ? note.Substring(i) : "") : null;
                }
                if (why != null)
                {
                    editor.Back(mark);
                    said = who + " stays: it's part of a bigger room (" + why + ")";
                    return false;
                }
            }
            int low = room_.Min(c => Frame.Along(c, up)), tried = 0;
            Vector3I over = Base6Directions.GetIntVector(up);
            var flat = Cells.Around.Where(d => Frame.Square(d, up)).Select(d => Base6Directions.GetIntVector(d)).Where(d => d.X + d.Y + d.Z > 0).ToList();
            (int deck, Vector3I by)? spare = null, there = null;
            string byHand = null, faces = "";
            foreach (var level in rules.Floors.Where(l => stray.Allowed.Contains(l.Key)).OrderBy(l => Math.Abs(l.Value - low)))
            {
                var places = Enumerable.Range(-Aside, 2 * Aside + 1).SelectMany(i => Enumerable.Range(-Aside, 2 * Aside + 1).Select(j => (i, j))).OrderBy(p => Math.Abs(p.i) + Math.Abs(p.j)).ThenBy(p => p.i).ThenBy(p => p.j);
                foreach (var by in places.Select(p => over * (level.Value - low) + flat[0] * p.i + flat[1] * p.j))
                {
                    if (tried == Tried || spare != null && tried >= DoorsClear)
                        break;
                    // (its air lands in open air in the hull)
                    if (room_.Any(c => main.Cells.ContainsKey(c + by) || !air.Envelope.Volume.Contains(c + by)))
                        continue;
                    tried++;
                    int before = editor.Mark();
                    if (Try(Edit.ToSlide(main.Index, seed, by)) is string no)
                    {
                        byHand = byHand ?? (no.EndsWith(ByHand) ? no : null);
                        continue;
                    }
                    if (!editor.FacesBlocks)
                    {
                        there = (level.Key, by);
                        break;
                    }
                    editor.Back(before);
                    spare = spare ?? (level.Key, by);
                }
                if (there != null)
                    break;
            }
            if (there == null && spare is (int, Vector3I) other && Try(Edit.ToSlide(main.Index, seed, other.by)) == null)
                (there, faces) = (other, "; a door of it opens onto a block there");
            if (there == null)
            {
                editor.Back(mark);
                said = who + " stays: there's no place for it on deck" + (stray.Allowed.Count == 1 ? " " : "s ") + string.Join(", ", stray.Allowed) + " within " + Aside + " cells of over or under it (" + tried + " tried" + (byHand == null ? "" : "; at one, " + byHand) + ")";
                return false;
            }
            edits.Add(Edit.ToSlide(main.Index, seed, there.Value.by));
            said = who + " " + walled + "moved to deck " + there.Value.deck + ", by " + there.Value.by + faces;
            return true;

            // an edit, unless it changes what was put in place by hand
            string Try(Edit e)
            {
                int asWas = editor.Mark();
                string why = editor.Try(e);
                if (why == null && editor.Changed(placed) is Block b)
                {
                    editor.Back(asWas);
                    why = b + ByHand;
                }
                return why;
            }
        }
    }
}
