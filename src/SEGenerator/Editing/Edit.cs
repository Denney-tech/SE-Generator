using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using SEGenerator.Analysis;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Editing
{
    /// <summary>
    /// One change to a design by hand, as the viewer's build mode writes it: {"op": ..., "grid": 0, ...}. A block is named by its Min
    /// cell when the edit was made; edits apply in turn, each to what those before left.
    ///   move      at or ats, by: onto other blocks they change places, or it's refused
    ///   rotate    at, fwd, up
    ///   turn      ats, axis, turns: quarter turns about the middle of them all
    ///   place     at or ats, by: onto armour, walls and floors, which go; a machine there gets another place; what's left is filled
    ///   paste     ats of another design's grid (src, from), by
    ///   add       key, min, fwd, up, like: the block whose paint it takes
    ///   remove    at or ats; prune: the conveyors that served nothing else go too; fill: their places are filled
    ///   set       at, fields: {setting: value}
    ///   paint     at or ats, colour, skin
    ///   anchor    at or ats, on: a build leaves the block as it is, or not
    ///   zone      cells, label: what they're for, or null
    ///   wall      room, at, by: a room's wall moved out, or in
    ///   slide     room, by; open  room; enclose  cells
    /// "mirror": {"x": plane} makes it on the other side too.
    /// </summary>
    public sealed class Edit
    {
        public string Op { get; private set; }
        public int Grid { get; private set; }
        /// <summary>The blocks, each by a cell; and whether they were given as a group.</summary>
        public IReadOnlyList<Vector3I> At { get; internal set; } = new Vector3I[0];
        public bool IsGroup { get; private set; }
        public Vector3I By { get; internal set; }
        /// <summary>How far a wall goes.</summary>
        public int Steps { get; private set; }
        public Direction? Forward { get; internal set; }
        public Direction? Up { get; internal set; }
        public Vector3I Axis { get; internal set; } = Vector3I.Up;
        public int Turns { get; private set; } = 1;
        public string Key { get; internal set; }
        public Vector3I Min { get; internal set; }
        public Vector3I? Like { get; internal set; }
        public bool Fill { get; private set; }
        public bool Prune { get; private set; }
        public bool On { get; private set; } = true;
        public IReadOnlyDictionary<string, string> Fields { get; private set; } = new Dictionary<string, string>();
        /// <summary>As the game saves it.</summary>
        public Vector3? Colour { get; private set; }
        /// <summary>Empty for none.</summary>
        public string Skin { get; private set; }
        /// <summary>The design copied from, and which of its grids.</summary>
        public string Source { get; private set; }
        public int From { get; private set; }
        public Vector3I Room { get; internal set; }
        public IReadOnlyList<Vector3I> Cells { get; internal set; } = new Vector3I[0];
        public string Label { get; private set; }
        /// <summary>{axis: the plane it mirrors across, a cell's middle or its face}.</summary>
        public IReadOnlyDictionary<int, double> Mirror { get; private set; } = new Dictionary<int, double>();

        internal static Edit ToSlide(int grid, Vector3I room, Vector3I by) => new Edit { Op = "slide", Grid = grid, Room = room, By = by };
        internal static Edit ToEnclose(int grid, IEnumerable<Vector3I> cells) => new Edit { Op = "enclose", Grid = grid, Cells = cells.ToList() };

        /// <summary>The designs that edits copy blocks from.</summary>
        internal static IEnumerable<string> Pasted(IEnumerable<Edit> edits) => edits.Where(e => e.Op == "paste").Select(e => e.Source).Distinct();

        internal static Edit ToRemove(int grid, Vector3I at) => new Edit { Op = "remove", Grid = grid, At = new[] { at } };
        internal static Edit ToAdd(int grid, string key, Vector3I min, MyBlockOrientation pose, Vector3I? like) => new Edit { Op = "add", Grid = grid, Key = key, Min = min, Forward = pose.Forward, Up = pose.Up, Like = like };

        /// <summary>One made here, not read, as a list of edits has it.</summary>
        internal object AsWritten
        {
            get
            {
                int[] C(Vector3I c) => new[] { c.X, c.Y, c.Z };
                switch (Op)
                {
                    case "slide": return new { op = Op, grid = Grid, room = C(Room), by = C(By) };
                    case "enclose": return new { op = Op, grid = Grid, cells = Cells.Select(C) };
                    case "remove": return new { op = Op, grid = Grid, at = C(At[0]) };
                    case "add": return new { op = Op, grid = Grid, key = Key, min = C(Min), fwd = Forward.ToString(), up = Up.ToString(), like = Like is Vector3I l ? C(l) : null };
                    default: throw new InvalidOperationException(Op);
                }
            }
        }

        internal Edit Copy()
        {
            var e = (Edit)MemberwiseClone();
            e.Mirror = new Dictionary<int, double>();
            return e;
        }

        /// <summary>Reads a list of edits: [...], or {"edits": [...]}.</summary>
        public static IReadOnlyList<Edit> Read(string json)
        {
            JsonElement list;
            try
            {
                using (var doc = JsonDocument.Parse(json))
                    list = doc.RootElement.Clone();
            }
            catch (JsonException e)
            {
                throw new UserError("the edits aren't JSON: " + e.Message);
            }
            if (list.ValueKind == JsonValueKind.Object)
                list = Corrections.Field(list, "edits");
            if (list.ValueKind != JsonValueKind.Array)
                throw new UserError("edits are a list, or {\"edits\": [...]}");
            return list.EnumerateArray().Select((e, i) => One(e, i + 1)).ToList();
        }

        static Edit One(JsonElement e, int number)
        {
            UserError Wrong(string field) => new UserError("edit " + number + ": its " + field + " can't be read");
            JsonElement Field(string name) => Corrections.Field(e, name) is var v && v.ValueKind == JsonValueKind.Null ? default : v;
            bool Has(string name) => Field(name).ValueKind != JsonValueKind.Undefined;
            int Whole(JsonElement v, string name) => v.ValueKind == JsonValueKind.Number && v.GetDouble() is double d && d == Math.Floor(d) && Math.Abs(d) < 1e6 ? (int)d : throw Wrong(name);
            Vector3I Cell(JsonElement v, string name)
            {
                if (v.ValueKind != JsonValueKind.Array || v.GetArrayLength() != 3)
                    throw Wrong(name);
                return new Vector3I(Whole(v[0], name), Whole(v[1], name), Whole(v[2], name));
            }
            List<Vector3I> Many(string name) => Field(name) is var v && v.ValueKind == JsonValueKind.Array ? v.EnumerateArray().Select(c => Cell(c, name)).ToList() : throw Wrong(name);
            string Text(string name) => !Has(name) ? null : Corrections.TextOf(Field(name)) ?? throw Wrong(name);
            Direction? Way(string name) => !(Text(name) is string s) ? (Direction?)null : Enum.TryParse(s, out Direction d) && Enum.IsDefined(typeof(Direction), d) && !char.IsDigit(s[0]) ? d : throw Wrong(name);
            bool Flag(string name, bool usual) => !Has(name) ? usual : Field(name).ValueKind == JsonValueKind.True || (Field(name).ValueKind == JsonValueKind.False ? false : throw Wrong(name));

            if (e.ValueKind != JsonValueKind.Object || Text("op") == null)
                throw Wrong("op");
            var r = new Edit { Op = Text("op"), Grid = Has("grid") ? Whole(Field("grid"), "grid") : 0, IsGroup = Has("ats") };
            r.At = r.IsGroup ? Many("ats") : Has("at") ? new List<Vector3I> { Cell(Field("at"), "at") } : new List<Vector3I>();
            if (Has("by"))
                if (r.Op == "wall")
                    r.Steps = Whole(Field("by"), "by");
                else
                    r.By = Cell(Field("by"), "by");
            (r.Forward, r.Up) = (Way("fwd"), Way("up"));
            if (Has("axis"))
                r.Axis = Cell(Field("axis"), "axis") is var a && a.RectangularLength() == 1 ? a : throw Wrong("axis");
            if (Has("turns"))
                r.Turns = Whole(Field("turns"), "turns");
            r.Key = Text("key");
            if (Has("min"))
                r.Min = Cell(Field("min"), "min");
            if (Has("like"))
                r.Like = Cell(Field("like"), "like");
            (r.Fill, r.Prune, r.On) = (Flag("fill", false), Flag("prune", false), Flag("on", true));
            if (Has("fields"))
                r.Fields = Field("fields").ValueKind == JsonValueKind.Object ? Field("fields").EnumerateObject().ToDictionary(p => p.Name, p => p.Value.ToString()) : throw Wrong("fields");
            if (Has("colour"))
            {
                var c = Field("colour");
                if (c.ValueKind != JsonValueKind.Array || c.GetArrayLength() != 3 || c.EnumerateArray().Any(v => v.ValueKind != JsonValueKind.Number))
                    throw Wrong("colour");
                r.Colour = new Vector3((float)c[0].GetDouble(), (float)c[1].GetDouble(), (float)c[2].GetDouble());
            }
            (r.Skin, r.Source, r.Label) = (Text("skin"), Text("src"), Text("label"));
            if (Has("from"))
                r.From = Whole(Field("from"), "from");
            if (Has("room"))
                r.Room = Cell(Field("room"), "room");
            if (Has("cells"))
                r.Cells = Many("cells");
            if (Has("mirror"))
                r.Mirror = Field("mirror").ValueKind != JsonValueKind.Object ? throw Wrong("mirror") : Field("mirror").EnumerateObject().Where(p => p.Value.ValueKind != JsonValueKind.Null).ToDictionary(
                    p => p.Name.Length == 1 && "xyz".IndexOf(p.Name[0]) is int axis && axis >= 0 ? axis : throw Wrong("mirror"), p => Corrections.NumberOf(p.Value) is double at && 2 * at == Math.Floor(2 * at) ? at : throw Wrong("mirror"));
            var needs = new Dictionary<string, string[]>
            {
                ["move"] = new[] { "at", "by" }, ["place"] = new[] { "at", "by" }, ["turn"] = new[] { "at" }, ["remove"] = new[] { "at" }, ["rotate"] = new[] { "at" }, ["set"] = new[] { "at" }, ["paint"] = new[] { "at" }, ["anchor"] = new[] { "at" },
                ["paste"] = new[] { "at", "by", "src" }, ["add"] = new[] { "key", "min" }, ["zone"] = new[] { "cells" }, ["enclose"] = new[] { "cells" }, ["wall"] = new[] { "room", "at", "by" }, ["slide"] = new[] { "room", "by" }, ["open"] = new[] { "room" },
            };
            if (!needs.TryGetValue(r.Op, out var fields))
                throw new UserError("edit " + number + ": there's no \"" + r.Op + "\"; there are " + string.Join(", ", needs.Keys));
            if (fields.FirstOrDefault(f => !Has(f) && !(f == "at" && r.IsGroup)) is string missing)
                throw new UserError("edit " + number + " (" + r.Op + "): it needs " + missing);
            if (r.Op == "paint" && r.Colour == null && r.Skin == null)
                throw new UserError("edit " + number + " (paint): it needs a colour or a skin");
            return r;
        }
    }
}
