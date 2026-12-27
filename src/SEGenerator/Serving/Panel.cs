using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using SEGenerator.Building;
using VRageMath;
using Direction = VRageMath.Base6Directions.Direction;

namespace SEGenerator.Serving
{
    /// <summary>What the build panel shows of a design: what it can be brought to and from what, the looks, rules and ceilings that can be set, and where its hull can be cut.</summary>
    static class Panel
    {
        const int CutsNamed = 12;
        static readonly Kept s_designs = new Kept(16), s_craft = new Kept(16), s_cuts = new Kept(32), s_stations = new Kept(16);
        static readonly Dictionary<string, string> s_groups = new Dictionary<string, string> { ["power"] = "power", ["storage"] = "power", ["h2"] = "gas", ["o2"] = "gas", ["cargo"] = "cargo" };
        static readonly object[] s_tiers = { new object[] { 0.95, "keep" }, new object[] { 0.7, "swap" }, new object[] { 0.5, "shift" }, new object[] { 0.3, "re-place" }, new object[] { 0.0, "style only" } };
        static readonly Stage[] s_stages = { Stage.Zoning, Stage.Placement, Stage.Networks, Stage.Skin, Stage.Finish, Stage.Modules, Stage.Docked };

        public static void Add(Server server)
        {
            server.On("/api/design", a => s_designs.Of(Sources.Stamp(a.Source) + "|" + Corrections.Stamp(a.Source), () => Of(Sources.Analysed(a.Source), a.Source)), inGame: true);
            server.On("/api/grid-rows", a => s_craft.Of(Sources.Stamp(a.Source) + "|" + Corrections.Stamp(a.Source) + "|" + a["grid"], () => OfCraft(Sources.Analysed(a.Source), a.Number("grid", -1))), inGame: true);
            server.On("/api/stretch-cuts", a => s_cuts.Of(string.Join("|", Sources.Stamp(a.Source), Corrections.Stamp(a.Source), a["moulded"], a["purpose"], a["axis"]), () => Cuts(Sources.Analysed(a.Source), a["moulded"] == "1", a["purpose"] == "bay", a["axis"])), inGame: true);
            server.On("/api/stations", a => s_stations.Of(Sources.Stamp(a.Source) + "|" + Corrections.Stamp(a.Source), () => Stations(Sources.Analysed(a.Source))), inGame: true);
        }

        static string Lower(Stage s) => s.ToString().ToLowerInvariant();
        static string SizeOf(Grid g) => g.Large ? "large" : "small";

        /// <summary>The targets there are, each with what the design has.</summary>
        static List<object> Rows(Measures m)
        {
            object Row(string target, double value, string unit, string group) => new { target, value, unit, group };
            return Stats.Ways.Select(w => Row("accel." + w, m.Thrust[w] / Math.Max(m.Mass, 1), "m/s²", "thrust"))
                .Concat(Kind.All.OrderBy(k => s_groups.ContainsKey(k.Name) ? s_groups.Keys.ToList().IndexOf(k.Name) : int.MaxValue).Select(k => Row(k.Name, m.Kinds[k.Name], k.Unit == "m3" ? "m³" : k.Unit, s_groups.TryGetValue(k.Name, out string g) ? g : "count"))).ToList();
        }

        static object Of(Design design, string source)
        {
            var model = design.Model;
            var build = new Build(model);
            var m = new Measures(build, design.Frame);
            var craft = model.Grids.Where(g => g.Parent == null && g != model.Main && g.Blocks.Count > 0).ToList();
            string RoleOf(Grid g) => new GridKind(model, g, null).Role;
            var sunny = model.Main.Blocks.FirstOrDefault(SunPlaces.IsSunny);
            var stages = model.Blocks.GroupBy(build.StageOf).ToDictionary(s => s.Key, s => s.Count());
            return new
            {
                src = source, name = model.File.Name, @class = design.Signals.Class, sub_class = design.Judging.SubClass.Value, grid = SizeOf(model.Main), mass_t = m.Mass / 1000,
                stages = s_stages.ToDictionary(Lower, s => stages.TryGetValue(s, out int n) ? n : 0), stage_order = s_stages.Select(Lower), tiers = s_tiers, release = new { },
                rows = Rows(m),
                sun_zones = sunny == null ? new List<object>() : new SunPlaces(new Site(build, model.Main), design, sunny.Def, new SunRequest(), new SunRequest.Ask(), new HashSet<Vector3I>()).Zones.Select(z => (object)new { z.name, count = z.had }).ToList(),
                room_labels = design.Uses.Areas.Where(a => a.Room != null).Select(a => a.Label).Distinct().OrderBy(l => l, StringComparer.Ordinal), machine_hosts = Request.DefaultHosts,
                thrusters = Stats.Ways.ToDictionary(w => w, w => ThrustRequest.Types.ToDictionary(t => t.ToLowerInvariant(), t => m.Count(w, t))),
                grid_tree = model.Grids.Where(g => g.Blocks.Count > 0).Select(g => new { index = g.Index, role = RoleOf(g), name = g.Name, size = SizeOf(g), blocks = g.Blocks.Count, parent = g.Parent?.Index }),
                ships = craft.OrderByDescending(g => g.TreeBlocks).ThenBy(g => g.Index).Select(g => new { index = g.Index, name = g.Name, size = SizeOf(g), grids = g.Tree.Count(), blocks = g.TreeBlocks }),
                blocks = Blocks(design), placement = Placement(design, build),
            };
        }

        static object OfCraft(Design design, int grid)
        {
            var model = design.Model;
            var craft = model.Grids.Where(g => g.Parent == null && g != model.Main && g.Blocks.Count > 0).ToList();
            if (craft.All(g => g.Index != grid))
                throw new UserError("grid " + grid + " is no docked craft; " + (craft.Count == 0 ? "the design has none" : "they are " + string.Join(", ", craft.Select(g => g.Index))));
            var view = model.About(grid);
            var own = new Design(view);
            var m = new Measures(new Build(view), own.Frame);
            return new { grid, name = model.Grids[grid].Name, rows = Rows(m), mass_t = m.Mass / 1000, @class = own.Signals.Class };
        }

        static Dictionary<string, List<object>> Sorted<T>(Dictionary<(string level, string name), T> layers, IEnumerable<string> levels, Func<T, int> count, Func<string, T, object> row)
            => levels.ToDictionary(l => l, l => layers.Where(x => x.Key.level == l).OrderByDescending(x => count(x.Value)).ThenBy(x => x.Key.name, StringComparer.Ordinal).Select(x => row(x.Key.name, x.Value)).ToList());

        sealed class Looked
        {
            public int Blocks;
            public readonly Tally<string> Now = new Tally<string>();
            public readonly SortedSet<string> Can = new SortedSet<string>(StringComparer.Ordinal);
        }

        /// <summary>The DLCs there are and what the design uses of them; and in layers, the blocks that come in other looks: those they're in, and those they can take.</summary>
        static object Blocks(Design design)
        {
            Tally<string> used = new Tally<string>(), skins = new Tally<string>();
            var layers = new Dictionary<(string, string), Looked>();
            var looks = new Request().Looks;
            foreach (var grid in design.Model.Grids)
            {
                var kind = new GridKind(design.Model, grid, design.Signals.Class);
                foreach (var b in grid.Blocks)
                {
                    foreach (string dlc in LookPreferences.DlcsOfSkin(b.Data.SkinSubtypeId))
                        skins.Add(dlc);
                    if (b.Def == null)
                        continue;
                    foreach (string dlc in b.Def.Game.DLCs ?? new string[0])
                        used.Add(dlc);
                    var others = Looks.Of(b.Def);
                    if (others.Count == 0)
                        continue;
                    foreach (var at in Layered<string>.LayersOf(b.Def, kind).Where(l => l.level != "style"))
                    {
                        if (!layers.TryGetValue(at, out var its))
                            layers[at] = its = new Looked();
                        its.Blocks++;
                        its.Now.Add(Lists.StyleOf(b.Def.Game));
                        its.Can.UnionWith(others.Append(b.Def).Select(d => Lists.StyleOf(d.Game)));
                    }
                }
            }
            var levels = Layered<string>.Levels.Where(l => l != "style").ToList();
            return new
            {
                dlcs = Lists.Dlcs().Select(d => new { d.id, d.name, d.blocks, d.skins, used = used[d.id], skins_used = skins[d.id] }), styles = Lists.Styles(), levels,
                layers = Sorted(layers, levels, x => x.Blocks, (name, x) => new { name, blocks = x.Blocks, now = x.Now.Ranked.ToDictionary(n => n.Key, n => n.Value), can = x.Can }),
            };
        }

        /// <summary>The placement rules' defaults, and in layers how the design's own blocks stand; and its rooms' ceilings.</summary>
        static object Placement(Design design, Build build)
        {
            var site = new Site(build, design.Model.Main);
            var space = new RoomSpace(site, design);
            var rules = new PlacementRules();
            var exposure = new Exposure(site, space, design, rules, c => true);
            var kind = new GridKind(design.Model, design.Model.Main, design.Signals.Class);
            var layers = new Dictionary<(string, string), int[]>();             // {layer: blocks, reached by walking, seen, a whole side seen}
            int[] At((string, string) at) => layers.TryGetValue(at, out var n) ? n : layers[at] = new int[4];
            foreach (var b in site.Blocks.Where(b => b.Def != null && PlacementRules.IsRuled(b.Def)))
            {
                var (walked, seen) = exposure.Of(b.Min, b.Max);
                bool faces = exposure.HasSeenSide(b.Min, b.Max);
                foreach (var at in Layered<Rule>.LayersOf(b.Def, kind))
                    foreach (int i in new[] { 0, walked ? 1 : 0, seen ? 2 : 0, faces ? 3 : 0 }.Distinct())
                        At(at)[i]++;
            }
            JsonElement knobs;
            using (var json = JsonDocument.Parse(File.ReadAllBytes(Path.Combine(Paths.Data, "knobs.json"))))
                knobs = json.RootElement.Clone();
            JsonElement Knob(string stage, string id) => knobs.GetProperty(stage).GetProperty("knobs").EnumerateArray().First(k => k.GetProperty("id").GetString() == id);
            var defaults = new[] { "access", "visibility" }.ToDictionary(k => k, k => Knob("placement", k).GetProperty("default"));
            foreach (var layer in defaults.Values.SelectMany(d => d.EnumerateObject()).Where(l => l.Value.ValueKind == JsonValueKind.Object))
                foreach (var name in layer.Value.EnumerateObject())
                    At((layer.Name, name.Name));                                    // (one set at a name the design hasn't shows all the same)
            var ceiling = Knob("zoning", "ceiling");
            var up = design.Frame.Up;
            int HeightOver(Vector3I c)
            {
                int n = 1;
                while (space.Open.Contains(c = c.Next(up)))
                    n++;
                return n;
            }
            var rooms = design.Uses.Areas.Where(a => a.Room != null).Select(a => (label: a.Label, walked: a.Cells.Where(space.Walk.Contains).ToList())).Where(r => r.walked.Count > 0)
                .GroupBy(r => r.label).Select(z => new { zone = z.Key, rooms = z.Count(), walk = z.Sum(r => r.walked.Count), heights = z.Select(r => r.walked.Max(HeightOver)).OrderBy(h => h).ToList() });
            var names = new Dictionary<string, string> { ["dlc"] = "any DLC block" };
            foreach (var (id, name) in Lists.StyleNames())
                names[id] = name;
            return new
            {
                levels = Layered<Rule>.Levels, defaults, names,
                ceiling = new
                {
                    @default = ceiling.GetProperty("default"), learned = ceiling.TryGetProperty("learned", out var l) && l.TryGetProperty("by_zone", out var by) ? by : (object)new { },
                    zones = rooms.OrderByDescending(z => z.walk).Select(z => new { z.zone, z.rooms, z.walk, max = z.heights.Last(), z.heights }),
                },
                layers = Sorted(layers, Layered<Rule>.Levels, n => n[0], (name, n) => new { name, n = n[0], pathable = n[1], visible = n[2], face = n[3] }),
            };
        }

        /// <summary>Where the hull can be cut and lengthened, from the end it grows toward.</summary>
        static object Cuts(Design design, bool moulded, bool bay, string axis)
        {
            var ranked = new Slices(design, StretchRequest.WayOf(axis) ?? design.Frame.Forward);
            var cuts = ranked.Ranked(bay, moulded);
            return new
            {
                best = cuts.FirstOrDefault()?.Station,
                cuts = cuts.Select(c => new { station = c.Station, fraction = Math.Round(ranked.ShareOf(c.Station), 3), room = c.Room, bay = c.Bay, strict = c.Issues.Count == 0, issues = c.Issues }).OrderBy(c => c.fraction),
            };
        }

        /// <summary>Where a grid stands in the picture, and its axes there, one in a column.</summary>
        public static double[] Place(Grid g) => new[] { g.Pose.Translation.X, g.Pose.Translation.Y, g.Pose.Translation.Z };
        public static double[][] Turn(Grid g) => new[] { new[] { g.Pose.Right.X, g.Pose.Up.X, g.Pose.Backward.X }, new[] { g.Pose.Right.Y, g.Pose.Up.Y, g.Pose.Backward.Y }, new[] { g.Pose.Right.Z, g.Pose.Up.Z, g.Pose.Backward.Z } };

        /// <summary>The main grid's slices each way, as a stretch names them, and the best cuts; and where the grid stands in the picture.</summary>
        static object Stations(Design design)
        {
            var main = design.Model.Main;
            var frame = design.Frame;
            (int axis, int sign) Along(Direction d) => Base6Directions.GetIntVector(d) is var v && v.X != 0 ? (0, v.X) : v.Y != 0 ? (1, v.Y) : (2, v.Z);
            var ((fore, bow), (wide, right), (high, up)) = (Along(frame.Forward), Along(frame.Right), Along(frame.Up));
            int[] C(Vector3I c) => new[] { c.X, c.Y, c.Z };
            object Rows(int axis) => main.Cells.Keys.GroupBy(c => c[axis]).OrderBy(g => g.Key).Select(g => new { t = g.Key, lo = C(g.Aggregate((a, b) => Vector3I.Min(a, b))), hi = C(g.Aggregate((a, b) => Vector3I.Max(a, b))), cells = g.Count() });
            var slices = new Slices(design, frame.Forward);
            return new
            {
                axis = "xyz"[fore].ToString(), bow, size = main.CellSize, pos = Place(main), R = Turn(main),
                stations = Rows(fore), width_axis = "xyz"[wide].ToString(), width_sign = right, buttocks = Rows(wide), height_axis = "xyz"[high].ToString(), height_sign = up, waterlines = Rows(high),
                cuts = slices.Ranked(false, true).Take(CutsNamed).Select(c => new { station = c.Station, strict = c.Issues.Count == 0, room = c.Room, fraction = Math.Round(slices.ShareOf(c.Station), 3) }),
                zones = new Corrections(design.Model).Painted.GroupBy(z => z.label).ToDictionary(z => z.Key, z => new[] { z.SelectMany(p => p.cells).Min(c => c[fore]), z.SelectMany(p => p.cells).Max(c => c[fore]) }),
            };
        }
    }

    /// <summary>The last answers of a kind, each with what it was made from: it holds while that's the same.</summary>
    sealed class Kept
    {
        readonly int m_most;
        readonly List<(string of, byte[] body)> m_kept = new List<(string, byte[])>();

        public Kept(int most) => m_most = most;

        /// <param name="fresh">Make it again, whatever is kept.</param>
        public Answer Of(string of, Func<object> make, bool fresh = false)
        {
            int at = m_kept.FindIndex(k => k.of == of);
            if (at < 0 || fresh)
            {
                var body = Answer.Bytes(make());
                if (at >= 0)
                    m_kept.RemoveAt(at);
                m_kept.Add((of, body));
                if (m_kept.Count > m_most)
                    m_kept.RemoveAt(0);
                at = m_kept.Count - 1;
            }
            return new Answer { Body = m_kept[at].body };
        }
    }
}
