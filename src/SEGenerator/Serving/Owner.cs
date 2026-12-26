using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Serving
{
    /// <summary>What the owner says of a design, from the page: the next analysis has it.</summary>
    static class Owner
    {
        public static void Add(Server server) => server.On("/api/corrections", a => Answer.Json(a.IsPost ? Say(a.Json) : Said(Model.Read(a.Source))), inGame: true);

        internal static List<object> Said(Model model) => new Corrections(model).All.Select(r => r.At is Vector3I c ? new { kind = r.Kind, at = new[] { c.X, c.Y, c.Z }, value = r.Value } : (object)new { kind = r.Kind, subject = r.Subject, value = r.Value }).ToList();

        /// <summary>{src, kind, value}, and what it's about: room (its number; other, the one it's one with), at (a cell) or subject. A null value takes it back.</summary>
        internal static List<object> Say(JsonElement asked)
        {
            JsonElement Field(string name) => Corrections.Field(asked, name);
            var model = Model.Read(Corrections.TextOf(Field("src")) ?? throw new UserError("no source is named (src)"));
            string kind = Corrections.TextOf(Field("kind")) ?? "";
            JsonElement value = Field("value"), at = Field("at");
            if (kind == "")
                throw new UserError("a correction needs its kind");
            Design design = null;
            List<Vector3I> CellsOf(string field)
            {
                design = design ?? new Design(model);
                var rooms = design.Air.Rooms;
                return Corrections.CountOf(Field(field)) is int room && room < rooms.Count ? rooms[room].Cells.Sorted().ToList() : throw new UserError("the design has no room " + Field(field) + " (it has " + rooms.Count + ")");
            }
            Vector3I? cell = Corrections.CellOf(at) ?? (kind == "room kind" || kind == "signage" || kind == "rooms join" ? CellsOf("room")[0] : (Vector3I?)null);
            JsonElement? said = value.ValueKind == JsonValueKind.Null || value.ValueKind == JsonValueKind.Undefined ? (JsonElement?)null : value;
            if (kind == "rooms join" && Field("other").ValueKind != JsonValueKind.Undefined)
            {
                // (kept at a cell of the other one's that no join has yet: a room may be one with several)
                var joins = design?.Corrections.Of(kind).Select(r => r.At).ToList() ?? new Corrections(model).Of(kind).Select(r => r.At).ToList();
                var others = CellsOf("other");
                var to = cell.Value;
                said = JsonSerializer.SerializeToElement(new[] { to.X, to.Y, to.Z });
                cell = others.Where(c => !joins.Contains(c)).DefaultIfEmpty(others[0]).First();
            }
            else if (design != null && kind != "rooms join")
            {
                // (what was said of the same room at another of its cells, before its cells or its walls changed)
                var air = design.Air;
                int its = air.RoomOf[cell.Value];
                foreach (var old in design.Corrections.Of(kind).Where(r => r.At is Vector3I c && c != cell && air.RoomOf.TryGetValue(c, out int room) && room == its).ToList())
                    Corrections.Put(model, kind, old.At, null, null);
            }
            Corrections.Put(model, kind, cell, Field("subject"), said);
            return Said(model);
        }
    }
}
