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

        /// <param name="rules">The layout, of the design this one was made from.</param>
        public static void Sort(Editor editor, LayoutRules rules, List<string> notes)
        {
            var first = rules.Check(editor.Analysed());
            var placed = editor.HandPlaced();                   // (which stay where they were put)
            int moved = 0;
            var stay = new List<string>();
            // (a zone's name may be another's once one has moved: each is known by its cells)
            foreach (var stray in first)
                if (Move(editor, rules, placed, stray, out string said))
                {
                    moved++;
                    notes.Add("  " + said);
                }
                else
                    stay.Add(said);
            int after = moved == 0 ? first.Count : rules.Check(editor.Analysed()).Count;
            notes.Insert(0, "layout: " + first.Count + (first.Count == 1 ? " room stands" : " rooms stand") + " against it, " + after + " after " + moved + (moved == 1 ? " was moved" : " were moved"));
            notes.AddRange(stay.Select(s => "  " + s));
        }

        static bool Move(Editor editor, LayoutRules rules, IReadOnlyList<Block> placed, LayoutRules.Stray stray, out string said)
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
                string why = z.Area?.IsPainted == true ? Try(Edit.ToEnclose(main.Index, z.Cells)) : "make it a room of its own, or allow it there";
                if (why == null)
                {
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
