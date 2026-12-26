using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using SEGenerator.Building;
using VRage.Game;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Editing
{
    /// <summary>
    /// Changes a design by hand, edit by edit (Edit says which there are). One that can't be made is left out whole, with the reason;
    /// the rest go on. The grids a moved joint carries go with it.
    /// </summary>
    public sealed partial class Editor
    {
        /// <summary>An edit that can't be made.</summary>
        sealed class Refused : Exception
        {
            public Refused(string why) : base(why) { }
        }

        const int Displaces = 8;                // cells along the axes a machine may go to make room
        const int Embedded = 4;                 // of a cell's six neighbours: with as many of the hull's fill, it's filled too
        const int SwapsMost = 64;

        readonly Model m_source;
        readonly Build m_build;
        readonly Site[] m_sites;
        readonly Dictionary<string, Model> m_clips = new Dictionary<string, Model>();
        Dictionary<(int grid, Vector3I at), string> m_placed = new Dictionary<(int, Vector3I), string>();
        Dictionary<(int grid, Vector3I cell), string> m_painted = new Dictionary<(int, Vector3I), string>();
        Model m_model;
        Design m_design;

        public readonly List<string> Notes = new List<string>();
        /// <summary>The blocks put in place by hand, which a build leaves as they are: {(their grid, their Min): how}.</summary>
        public IReadOnlyDictionary<(int grid, Vector3I at), string> Placed => m_placed;
        /// <summary>The zones painted on each grid's cells.</summary>
        public IReadOnlyDictionary<(int grid, Vector3I cell), string> Painted => m_painted;
        /// <summary>How many edits were made, their images counted.</summary>
        public int Made { get; private set; }

        public Editor(Model source)
        {
            m_source = source;
            m_build = new Build(source);
            m_sites = new Site[source.Grids.Count];
        }

        public Build Build => m_build;
        /// <summary>The design as it stands.</summary>
        public Model Result => m_model ?? (m_model = Model.Of(m_build));
        Design Now => m_design ?? (m_design = new Design(Result));

        /// <summary>Goes on from what was put in place and painted before.</summary>
        internal void Carry(IEnumerable<KeyValuePair<(int, Vector3I), string>> placed, IEnumerable<KeyValuePair<(int, Vector3I), string>> painted)
        {
            foreach (var p in placed)
                m_placed[p.Key] = p.Value;
            foreach (var p in painted)
                m_painted[p.Key] = p.Value;
        }

        Site SiteOf(int grid) => m_sites[grid] ?? (m_sites[grid] = new Site(m_build, m_source.Grids[grid]));

        public void Apply(IReadOnlyList<Edit> edits)
        {
            int number = 0;
            foreach (var e in edits)
            {
                string name = "edit " + ++number + " (" + e.Op;
                if (e.Grid < 0 || e.Grid >= m_sites.Length)
                {
                    Notes.Add(name + "): there's no grid " + e.Grid);
                    continue;
                }
                var images = Images(e);                         // (looked up before the edit changes anything)
                Make(e, name + ")");
                foreach (var (image, where) in images)
                    if (image == null)
                        Notes.Add(name + ", " + where + "): no matching block there to mirror it on");
                    else
                        Make(image, name + ", " + where + ")");
            }
            // what the game would drop on pasting
            foreach (var site in m_sites.Where(s => s != null && s.Mark > 0))
            {
                var parts = Mounts.Parts(site.Blocks, site.Cells);
                int before = Mounts.Parts(site.Grid.Blocks, site.Grid.Cells).Count;
                if (parts.Count > before)
                    Notes.Add("grid " + site.Grid.Index + " comes apart in " + parts.Count + " pieces, " + before + " before: nothing holds " + parts.Last()[0] + (parts.Last().Count > 1 ? " and " + (parts.Last().Count - 1) + " more" : ""));
            }
        }

        /// <summary>What was said of the edit made last.</summary>
        internal string Said { get; private set; }
        /// <summary>A door of the room moved last opens onto a block.</summary>
        internal bool FacesBlocks { get; private set; }

        // how things stood, each time it was asked
        readonly List<(int[] sites, Dictionary<(int, Vector3I), string> placed, Dictionary<(int, Vector3I), string> painted, int made)> m_marks = new List<(int[], Dictionary<(int, Vector3I), string>, Dictionary<(int, Vector3I), string>, int)>();

        /// <summary>Gives a design the zones as they're painted now.</summary>
        internal void Paint(Model model)
        {
            model.Zoned = m_painted.Where(p => p.Key.grid == model.Main.Index).GroupBy(p => p.Value).OrderBy(g => g.Key, StringComparer.Ordinal).SelectMany(g => Cells.Parts(g.Select(p => p.Key.cell).Set()).Select(p => (g.Key, p))).ToList();
            model.IsRepainted = true;
        }

        /// <summary>The design as it stands, with its zones.</summary>
        internal Design Analysed()
        {
            var model = Model.Of(m_build);
            Paint(model);
            return new Design(model);
        }

        /// <summary>How things stand, to come back to.</summary>
        internal int Mark()
        {
            m_marks.Add((m_sites.Select(s => s?.Mark ?? 0).ToArray(), new Dictionary<(int, Vector3I), string>(m_placed), new Dictionary<(int, Vector3I), string>(m_painted), Made));
            return m_marks.Count - 1;
        }

        internal void Back(int mark)
        {
            var (sites, placed, painted, made) = m_marks[mark];
            for (int i = 0; i < sites.Length; i++)
                m_sites[i]?.Back(sites[i]);
            (m_placed, m_painted, Made) = (new Dictionary<(int, Vector3I), string>(placed), new Dictionary<(int, Vector3I), string>(painted), made);
            (m_model, m_design) = (null, null);
        }

        /// <summary>The blocks put in place by hand so far.</summary>
        internal List<Block> HandPlaced() => m_placed.Keys.Select(p => At(SiteOf(p.grid), p.at)).Where(b => b != null).ToList();

        /// <summary>One of some blocks that isn't as it was any more; or null.</summary>
        internal Block Changed(IEnumerable<Block> blocks) => blocks.FirstOrDefault(b => !(At(SiteOf(b.Grid.Index), b.Min) is Block o && o.Min == b.Min && o.Key == b.Key && o.Orientation.Equals(b.Orientation)));

        /// <summary>Makes an edit, or says why it can't be made.</summary>
        internal string Try(Edit e)
        {
            int notes = Notes.Count, made = Made;
            Make(e, "");
            string why = Made > made ? null : Notes.Last().Substring(2);
            Notes.RemoveRange(notes, Notes.Count - notes);
            return why;
        }

        void Make(Edit e, string name)
        {
            SiteOf(e.Grid);
            var marks = m_sites.Select(s => s?.Mark ?? 0).ToArray();
            var (placed, painted) = (m_placed, m_painted);
            m_placed = new Dictionary<(int, Vector3I), string>(placed);
            m_painted = new Dictionary<(int, Vector3I), string>(painted);
            try
            {
                Said = Do(e, SiteOf(e.Grid));
                if (Said is string note)
                    Notes.Add(name.Replace("edit ", "note ") + ": " + note);
                Made++;
            }
            catch (Exception why) when (why is Refused || why is UserError)
            {
                for (int i = 0; i < marks.Length; i++)
                    m_sites[i]?.Back(marks[i]);
                (m_placed, m_painted) = (placed, painted);
                Notes.Add(name + ": " + why.Message);
            }
            (m_model, m_design) = (null, null);
        }

        string Do(Edit e, Site site)
        {
            switch (e.Op)
            {
                case "move": return Move(site, BlocksAt(site, e.At), e.By);
                case "place": return Place(site, BlocksAt(site, e.At), e.By);
                case "rotate":
                    var one = BlocksAt(site, e.At)[0];
                    Put(site, new[] { (one, one.Min, Pose(e.Forward ?? one.Orientation.Forward, e.Up ?? one.Orientation.Up), "rotated") });
                    return null;
                case "turn": return Turn(site, BlocksAt(site, e.At), e.Axis, e.Turns);
                case "remove": return Remove(site, BlocksAt(site, e.At), e.Prune, e.Fill);
                case "add": return Add(site, e);
                case "paste": return Paste(site, e);
                case "set": return Set(site, BlocksAt(site, e.At)[0], e);
                case "paint":
                    foreach (var b in BlocksAt(site, e.At))
                        Change(site, b, data => Paint(data, e.Colour, e.Skin), m_placed.TryGetValue((e.Grid, b.Min), out string how) ? how : "painted");
                    return null;
                case "anchor":
                    foreach (var b in BlocksAt(site, e.At))
                        if (!e.On)
                            m_placed.Remove((e.Grid, b.Min));
                        else if (!m_placed.ContainsKey((e.Grid, b.Min)))
                            m_placed[(e.Grid, b.Min)] = "anchored";
                    return null;
                case "zone":
                    if (e.Cells.Count == 0)
                        throw new Refused("no cells");
                    foreach (var c in e.Cells)
                        if (string.IsNullOrEmpty(e.Label))
                            m_painted.Remove((e.Grid, c));
                        else
                            m_painted[(e.Grid, c)] = e.Label;
                    return null;
                case "wall": return MoveWall(site, e.Room, e.At.Count > 0 ? e.At[0] : throw new Refused("no cell of the wall is given"), e.Steps);
                case "slide": return Slide(site, e.Room, e.By);
                case "open": return OpenUp(site, e.Room);
                case "enclose": return string.Join("; ", Cells.Parts(e.Cells.Set()).Select(p => Enclose(site, p)));
                default: throw new Refused("there's no such edit");
            }
        }

        static MyBlockOrientation Pose(Direction forward, Direction up) => Base6Directions.GetAxis(forward) != Base6Directions.GetAxis(up) ? new MyBlockOrientation(forward, up)
            : throw new Refused("a block can't face " + forward + " with its top " + up);

        static Block At(Site site, Vector3I c) => site.Cells.TryGetValue(c, out var b) ? b : null;

        static List<Block> BlocksAt(Site site, IReadOnlyList<Vector3I> cells)
        {
            var blocks = cells.Select(c => At(site, c)).Where(b => b != null).Distinct().ToList();
            return blocks.Count > 0 ? blocks : throw new Refused(cells.Count > 1 ? "none of those blocks are there" : "there's no block at " + cells.FirstOrDefault());
        }

        static string NameOf(Block b) => b.OwnName ?? (b.Subtype != "" ? b.Subtype : b.Type);

        /// <summary>The hull's armour, and the inside's walls and floors: what a block may be put in the place of.</summary>
        internal static bool IsFill(Block b) => b.Type == "CubeBlock" && (b.Subtype.Contains("Armor") || b.Subtype.Contains("InteriorWall") || b.Subtype.StartsWith("LargeBlockFloor") || b.Subtype.StartsWith("SmallBlockFloor"));
        static bool IsWholeFill(Block b) => IsFill(b) && b.Extent == Vector3I.One && b.Airtight == true && !b.Subtype.Contains("Floor");
        static readonly string[] Walls = { "Window", "Floor", "Wall", "Ceiling" };
        /// <summary>What walls, floors and ceilings are made of.</summary>
        static bool IsWall(Block b) => IsFill(b) || b.Type == "CubeBlock" && Walls.Any(b.Subtype.Contains);

        /// <summary>Puts blocks elsewhere, each as it was, all at once.</summary>
        void Put(Site site, IReadOnlyList<(Block block, Vector3I min, MyBlockOrientation pose, string how)> moves)
        {
            var joint = site.Grid.Joint;
            if (joint != null && moves.Any(m => m.block.Data.EntityId != 0 && Block.TopOf(joint.Data) == m.block.Data.EntityId))
                throw new Refused("this grid hangs on " + NameOf(joint) + " by that block: move " + NameOf(joint) + ", and the grid goes along");
            var groups = moves.Select(m => site.GroupsOf(m.block)).ToList();
            Clear(site, moves.Select(m => m.block));
            for (int i = 0; i < moves.Count; i++)
            {
                var (was, min, pose, how) = moves[i];
                var now = site.Restyled(was, was.Def, min, pose);
                if (now.Cells().Select(c => At(site, c)).FirstOrDefault(o => o != null) is Block there)
                    throw new Refused(NameOf(was) + " there would overlap " + NameOf(there));
                site.Add(now);
                site.Group(now, groups[i]);
                m_placed[(site.Grid.Index, min)] = how;
                Take(site, was, now);
            }
        }

        /// <summary>Moves the grids a joint carries along with it.</summary>
        void Take(Site site, Block was, Block now)
        {
            MatrixD World(Block b)
            {
                b.Orientation.GetMatrix(out var pose);
                var at = (MatrixD)pose;
                at.Translation = new Vector3D(b.Centre) * site.Grid.CellSize;
                return at * m_build.WorldOf(site.Grid);
            }
            foreach (var g in Carried(site, was))
            {
                var by = MatrixD.Invert(World(was)) * World(now);
                foreach (var t in g.Tree)
                {
                    var before = m_build.WorldOf(t);
                    m_build.Stand(t, before * by);
                    site.OnBack(() => m_build.Stand(t, before));
                }
            }
        }

        static List<Grid> Carried(Site site, Block joint) => site.Grid.Children.Where(g => g.Joint.Data.EntityId != 0 && g.Joint.Data.EntityId == joint.Data.EntityId).ToList();

        void Clear(Site site, IEnumerable<Block> blocks)
        {
            foreach (var b in blocks.ToList())
            {
                site.Remove(b);
                m_placed.Remove((site.Grid.Index, b.Min));
            }
        }

        /// <summary>Puts a block's changed data in its place.</summary>
        void Change(Site site, Block b, Action<MyObjectBuilder_CubeBlock> change, string how)
        {
            var groups = site.GroupsOf(b);
            var data = (MyObjectBuilder_CubeBlock)b.Data.Clone();
            change(data);
            var now = new Block(site.Grid, data) { Origin = b.Origin ?? b };
            site.Remove(b);
            site.Add(now);
            site.Group(now, groups);
            m_placed[(site.Grid.Index, b.Min)] = how;
        }

        static void Paint(MyObjectBuilder_CubeBlock data, Vector3? colour, string skin)
        {
            if (colour is Vector3 c)
                data.ColorMaskHSV = c;
            if (skin != null)
                data.SkinSubtypeId = skin == "" ? null : skin;
        }

        /// <summary>The blocks some others land on, by cell.</summary>
        static List<Block> There(Site site, HashSet<Vector3I> cells, HashSet<Block> own) => cells.Sorted().Select(c => At(site, c)).Where(o => o != null && !own.Contains(o)).Distinct().ToList();

        /// <summary>Moves blocks; those in the way go back along it, into the places left.</summary>
        string Move(Site site, List<Block> blocks, Vector3I by)
        {
            if (by == Vector3I.Zero)
                return null;
            var from = blocks.SelectMany(b => b.Cells()).Set();
            var to = from.Select(c => c + by).Set();
            var left = from.Where(c => !to.Contains(c)).Set();
            var moves = blocks.Select(b => (b, b.Min + by, b.Orientation, "moved")).ToList();
            foreach (var o in There(site, to, new HashSet<Block>(blocks)))
            {
                int steps = Enumerable.Range(1, SwapsMost).FirstOrDefault(k => o.Cells().All(c => left.Contains(c - by * k)));
                var at = o.Min - by * steps;
                if (steps == 0)
                {
                    // (one block for another may take its place whole, where it's bigger)
                    at = blocks[0].Min;
                    if (blocks.Count > 1 || There(site, to, new HashSet<Block>(blocks)).Count > 1 || o.Cells().Select(c => c - o.Min + at).Any(c => to.Contains(c) || At(site, c) is Block b && b != o && b != blocks[0]))
                        throw new Refused(NameOf(o) + " is in the way and doesn't fit the place left");
                }
                left.ExceptWith(o.Cells().Select(c => c - o.Min + at));
                moves.Add((o, at, o.Orientation, "swapped"));
            }
            Put(site, moves);
            return null;
        }

        string Turn(Site site, List<Block> blocks, Vector3I axis, int turns)
        {
            int about = axis.X != 0 ? 0 : axis.Y != 0 ? 1 : 2, i = (about + 1) % 3, j = (about + 2) % 3;
            turns = ((axis[about] > 0 ? turns : -turns) % 4 + 4) % 4;
            Vector3I min = blocks[0].Min, max = blocks[0].Max;
            foreach (var b in blocks)
                (min, max) = (Vector3I.Min(min, b.Min), Vector3I.Max(max, b.Max));
            // (twice the middle, in the two directions that turn; cells must land on cells)
            int middleI = min[i] + max[i], middleJ = min[j] + max[j];
            if ((middleI - middleJ) % 2 != 0)
                (middleI, middleJ) = (middleI / 2 * 2, middleJ / 2 * 2);
            Vector3I Turned(Vector3I v)
            {
                for (int t = 0; t < turns; t++)
                    (v[i], v[j]) = (-v[j], v[i]);
                return v;
            }
            Vector3I Cell(Vector3I c)
            {
                var twice = 2 * c;
                twice[i] -= middleI;
                twice[j] -= middleJ;
                twice = Turned(twice);
                twice[i] += middleI;
                twice[j] += middleJ;
                return twice / 2;
            }
            Direction Way(Direction d) => Base6Directions.GetDirection(Turned(Base6Directions.GetIntVector(d)));
            Put(site, blocks.Select(b => (b, Vector3I.Min(Cell(b.Min), Cell(b.Max)), new MyBlockOrientation(Way(b.Orientation.Forward), Way(b.Orientation.Up)), "turned")).ToList());
            return null;
        }

        /// <summary>Puts blocks somewhere else: fill there goes, a machine there gets another place, and the places left are filled where the hull was.</summary>
        string Place(Site site, List<Block> blocks, Vector3I by)
        {
            if (by == Vector3I.Zero)
                return null;
            var own = new HashSet<Block>(blocks);
            var from = blocks.SelectMany(b => b.Cells()).Set();
            var to = from.Select(c => c + by).Set();
            var left = from.Where(c => !to.Contains(c)).Set();
            var there = There(site, to, own);
            var before = new Dictionary<Vector3I, Block>(site.Cells, Vector3I.Comparer);
            Clear(site, there.Where(IsFill));
            var notes = new List<string>();
            var displaced = Displaced(site, there.Where(o => !IsFill(o)).ToList(), to, before, own, left, by, notes);
            Put(site, blocks.Select(b => (b, b.Min + by, b.Orientation, "placed")).Concat(displaced).ToList());
            int filled = Fill(site, left, new HashSet<Vector3I>(Vector3I.Comparer), there.FirstOrDefault(IsWholeFill), "backfilled");
            if (filled > 0)
                notes.Add(filled + " cells filled where it came from");
            return notes.Count > 0 ? string.Join("; ", notes) : null;
        }

        /// <summary>
        /// Places for the machines others land on: the place those left, as a move swaps; else the nearest one inside the hull, clear
        /// of flames, on a floor if it stood on one.
        /// </summary>
        /// <param name="to">Where the others land.</param>
        /// <param name="before">The grid as it was.</param>
        /// <param name="gone">The blocks that leave their places.</param>
        List<(Block, Vector3I, MyBlockOrientation, string)> Displaced(Site site, List<Block> machines, HashSet<Vector3I> to, Dictionary<Vector3I, Block> before, HashSet<Block> gone, HashSet<Vector3I> left, Vector3I by, List<string> notes)
        {
            var moves = new List<(Block, Vector3I, MyBlockOrientation, string)>();
            if (machines.Count == 0)
                return moves;
            var taken = to.Set();
            var mine = new HashSet<Block>(machines);
            Block Stays(Vector3I c) => At(site, c) is Block b && !mine.Contains(b) && !gone.Contains(b) ? b : null;
            // (inside the hull as it will be, without the armour that went)
            var then = site.Cells.Where(c => Stays(c.Key) != null).ToDictionary(c => c.Key, c => c.Value, Vector3I.Comparer);
            foreach (var c in to)
                then[c] = null;
            var hull = EnvelopeOf(then);
            foreach (var m in machines)
            {
                var cells = m.Cells().Set();
                var down = Base6Directions.GetIntVector(Base6Directions.GetFlippedDirection(m.Orientation.Up));
                bool Fits(Vector3I step) => cells.All(c => !taken.Contains(c + step) && Stays(c + step) == null);
                bool stood = cells.Any(c => !cells.Contains(c + down) && before.TryGetValue(c + down, out var b) && IsWall(b));
                bool Stands(Vector3I step) => !stood || cells.All(c => cells.Contains(c + down) || Stays(c + down + step) is Block b && IsWall(b));
                bool IsBurnt(Vector3I step) => site.Restyled(m, m.Def, m.Min + step, m.Orientation) is Block b && b.Cells().SelectMany(site.FlamesIn).Distinct().Any(e => e != m && e.Burns(b));
                var (found, how) = ((Vector3I?)null, "the place left");
                for (int k = 1; k <= SwapsMost && found == null && by != Vector3I.Zero; k++)
                    if (cells.All(c => left.Contains(c - by * k)) && Fits(-by * k))
                        found = -by * k;
                if (found == null)
                    foreach (var step in Steps)
                        if (Fits(step) && cells.All(c => hull.Volume.Contains(c + step)) && Stands(step) && !IsBurnt(step))
                        {
                            (found, how) = (step, "the nearest place, " + step.RectangularLength() + " cells away");
                            break;
                        }
                if (!(found is Vector3I at))
                    throw new Refused(NameOf(m) + " is there, and there's no other place for it within " + Displaces + " cells inside the hull");
                taken.UnionWith(cells.Select(c => c + at));
                moves.Add((m, m.Min + at, m.Orientation, "displaced"));
                notes.Add(NameOf(m) + " displaced to " + (m.Min + at) + ", " + how);
            }
            return moves;
        }

        /// <summary>The ways a machine may go to make room, the shortest first.</summary>
        static readonly List<Vector3I> Steps = (from x in Enumerable.Range(-Displaces, 2 * Displaces + 1)
                                                from y in Enumerable.Range(-Displaces, 2 * Displaces + 1)
                                                from z in Enumerable.Range(-Displaces, 2 * Displaces + 1)
                                                let step = new Vector3I(x, y, z)
                                                where step != Vector3I.Zero && step.RectangularLength() <= Displaces
                                                orderby step.RectangularLength(), x, y, z
                                                select step).ToList();

        static Envelope EnvelopeOf(Dictionary<Vector3I, Block> cells)
        {
            Vector3I min = Vector3I.MaxValue, max = Vector3I.MinValue;
            foreach (var c in cells.Keys)
                (min, max) = (Vector3I.Min(min, c), Vector3I.Max(max, c));
            return new Envelope(cells, min, max);
        }

        /// <summary>Fills empty cells the hull's fill lies round, and some others in any case, as most of the fill round each; how many.</summary>
        int Fill(Site site, IEnumerable<Vector3I> cells, HashSet<Vector3I> always, Block other, string how)
        {
            if (other == null && always.Count > 0)
                other = site.Blocks.Where(IsWholeFill).GroupBy(b => b.Key).OrderByDescending(g => g.Count()).FirstOrDefault()?.First();
            int filled = 0;
            foreach (var c in cells.Concat(always).Set().Sorted().Where(c => At(site, c) == null))
            {
                var round = c.Neighbours().Select(n => At(site, n)).Where(b => b != null && IsFill(b)).ToList();
                if (round.Count < Embedded && !always.Contains(c) || !((round.Where(IsWholeFill).GroupBy(b => b.Key).OrderByDescending(g => g.Count()).FirstOrDefault()?.First() ?? other) is Block like))
                    continue;
                site.Add(site.Like(like, like.Def, c, like.Orientation));
                if (how != null)
                    m_placed[(site.Grid.Index, c)] = how;
                filled++;
            }
            return filled;
        }

        static readonly HashSet<string> Pieces = new HashSet<string> { "Conveyor", "ConveyorConnector" };

        /// <summary>The blocks that meet one port to port.</summary>
        static List<Block> Met(Site site, Block b) => b.Ports.Select(p => At(site, p.Cell.Next(p.Direction)) is Block o && o != b
            && o.Ports.Any(q => q.Cell == p.Cell.Next(p.Direction) && q.Direction == Base6Directions.GetFlippedDirection(p.Direction)) ? o : null).Where(o => o != null).Distinct().ToList();

        string Remove(Site site, List<Block> blocks, bool prune, bool fill)
        {
            var cells = blocks.SelectMany(b => b.Cells()).Set();
            var next = new Queue<Block>(prune ? blocks.SelectMany(b => Met(site, b)).Distinct().ToList() : new List<Block>());
            int loose = blocks.Sum(b => Carried(site, b).Count);
            Clear(site, blocks);
            // (a run that ends in nothing now, back to where it branches or feeds a machine)
            var pruned = new HashSet<Vector3I>(Vector3I.Comparer);
            while (next.Count > 0)
            {
                var b = next.Dequeue();
                if (At(site, b.Min) != b || !Pieces.Contains(b.Type) || b.Extent != Vector3I.One || !(Met(site, b) is List<Block> met) || met.Count > 1 || met.Any(o => !Pieces.Contains(o.Type)))
                    continue;
                Clear(site, new[] { b });
                pruned.Add(b.Min);
                met.ForEach(next.Enqueue);
            }
            int filled = fill ? Fill(site, pruned, cells, null, null) : 0;
            var notes = new List<string>();
            if (pruned.Count > 0)
                notes.Add(pruned.Count + " conveyor pieces that served nothing else taken out");
            if (filled > 0)
                notes.Add(filled + " cells filled");
            if (loose > 0)
                notes.Add("nothing carries " + loose + " grids any more");
            return notes.Count > 0 ? string.Join("; ", notes) : null;
        }

        string Add(Site site, Edit e)
        {
            var def = BlockDef.Find(e.Key);
            if (def == null || def.Game.CubeSize != site.Grid.Data.GridSizeEnum)
                throw new Refused(e.Key + (def == null ? " isn't a block the game or the design's mods have" : " isn't for a grid of this size"));
            if (site.Blocks.Count == 0)
                throw new Refused("the grid has no blocks, so nothing would hold it");
            var like = (e.Like is Vector3I at ? At(site, at) : null) ?? site.Blocks.GroupBy(b => (b.Data.ColorMaskHSV.ToString(), b.Data.SkinSubtypeId)).OrderByDescending(g => g.Count()).First().First();
            Stand(site, new[] { site.Like(like, def, e.Min, Pose(e.Forward ?? Direction.Forward, e.Up ?? Direction.Up), plain: true) }, "added");
            return null;
        }

        /// <summary>Puts new blocks on the grid: in free cells, and each held by it, itself or by others of them.</summary>
        void Stand(Site site, IReadOnlyList<Block> blocks, string how)
        {
            foreach (var b in blocks)
            {
                if (b.Cells().Select(c => At(site, c)).FirstOrDefault(o => o != null) is Block there)
                    throw new Refused(NameOf(b) + " at " + b.Min + " overlaps " + NameOf(there));
                site.Add(b);
                m_placed[(site.Grid.Index, b.Min)] = how;
            }
            var loose = new HashSet<Block>(blocks);
            var next = new Queue<Block>(blocks.Where(b => Mounts.Of(b, site.Cells).Any(o => !loose.Contains(o))).ToList());
            loose.ExceptWith(next);
            while (next.Count > 0)
                foreach (var o in Mounts.Of(next.Dequeue(), site.Cells).Where(loose.Contains).ToList())
                    if (loose.Remove(o))
                        next.Enqueue(o);
            if (loose.Count > 0)
                throw new Refused("nothing holds " + (blocks.Count > 1 && loose.Count == blocks.Count ? "the blocks there" : NameOf(blocks.First(loose.Contains)) + " at " + blocks.First(loose.Contains).Min + (loose.Count > 1 ? " and " + (loose.Count - 1) + " more" : "")));
        }

        string Paste(Site site, Edit e)
        {
            if (!m_clips.TryGetValue(e.Source, out var clip))
                m_clips[e.Source] = clip = Model.Beside(e.Source);
            if (e.From < 0 || e.From >= clip.Grids.Count)
                throw new Refused("the design copied from has no grid " + e.From);
            var from = clip.Grids[e.From];
            if (from.Large != site.Grid.Large)
                throw new Refused("the blocks are of a grid of another size");
            var blocks = e.At.Where(from.Cells.ContainsKey).Select(c => from.Cells[c]).Distinct().ToList();
            if (blocks.Count == 0)
                throw new Refused("none of the copied blocks are in the design they came from");
            if (blocks.FirstOrDefault(b => b.Def == null) is Block unknown)
                throw new Refused(unknown.Key + " isn't a block the game or its mods have");
            var to = blocks.SelectMany(b => b.Cells()).Select(c => c + e.By).Set();
            var none = new HashSet<Block>();
            var there = There(site, to, none);
            var before = new Dictionary<Vector3I, Block>(site.Cells, Vector3I.Comparer);
            Clear(site, there.Where(IsFill));
            var notes = new List<string>();
            Put(site, Displaced(site, there.Where(o => !IsFill(o)).ToList(), to, before, none, new HashSet<Vector3I>(Vector3I.Comparer), Vector3I.Zero, notes));
            Stand(site, blocks.Select(b => site.Like(b, b.Def, b.Min + e.By, b.Orientation)).ToList(), "pasted");
            return notes.Count > 0 ? string.Join("; ", notes) : null;
        }

        // where a block stands, whose it is, and what the game keeps for itself
        static readonly HashSet<string> Hidden = new HashSet<string> { "SubtypeName", "SubtypeId", "EntityId", "Min", "BlockOrientation", "ColorMaskHSV", "SkinSubtypeId", "BuildPercent", "IntegrityPercent", "Owner", "BuiltBy", "ShareMode",
            "DeformationRatio", "MultiBlockId", "MultiBlockIndex", "BlockGeneralDamageModifier", "TopBlockId", "RotorEntityId", "ParentEntityId", "ConnectedEntityId", "Program", "Storage" };

        string Set(Site site, Block b, Edit e)
        {
            Change(site, b, data =>
            {
                foreach (var f in e.Fields)
                {
                    if (Hidden.Contains(f.Key))
                        throw new Refused(f.Key + " isn't set by hand");
                    var field = data.GetType().GetField(f.Key);
                    var property = field == null ? data.GetType().GetProperty(f.Key) : null;
                    var type = field?.FieldType ?? (property?.CanWrite == true ? property.PropertyType : null) ?? throw new Refused(NameOf(b) + " has no setting called " + f.Key);
                    object value = ValueOf(f.Value, Nullable.GetUnderlyingType(type) ?? type) ?? throw new Refused(f.Key + " can't be \"" + f.Value + "\"");
                    if (field != null)
                        field.SetValue(data, value);
                    else
                        property.SetValue(data, value);
                }
                Paint(data, e.Colour, null);
            }, "set");
            return null;
        }

        /// <summary>A setting's value from its text; null where it can't be one.</summary>
        static object ValueOf(string text, Type type)
        {
            if (type == typeof(string))
                return text;
            if (!type.IsEnum && !type.IsPrimitive)
                return null;
            try
            {
                return type.IsEnum ? Enum.Parse(type, text, true) : Convert.ChangeType(text, type, System.Globalization.CultureInfo.InvariantCulture);
            }
            catch (Exception e) when (e is FormatException || e is OverflowException || e is ArgumentException || e is InvalidCastException)
            {
                return null;
            }
        }
    }
}
