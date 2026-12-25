using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using Sandbox.Common.ObjectBuilders;
using Sandbox.Definitions;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using SEGenerator.Building;
using SEOffline;
using VRageMath;

namespace SEGenerator.Serving
{
    /// <summary>
    /// A design as the game draws it, for the viewer: its models, each with where it stands, its paint and its skin. The game settles it on
    /// live grids (GridLook): the armour's visible sides and edges, a part-built block's stage, moving parts, what glows, what screens show.
    /// </summary>
    static class Drawing
    {
        const int Keeps = 16;
        static readonly List<(string of, byte[] drawn)> s_kept = new List<(string, byte[])>();

        /// <summary>What the viewer draws, kept while the design's file is the same.</summary>
        public static byte[] Of(string source)
        {
            string of = Sources.Stamp(source);
            int at = s_kept.FindIndex(k => k.of == of);
            if (at >= 0)
                return s_kept[at].drawn;
            var drawn = Answer.Bytes(Draw(Model.Read(source)));
            s_kept.Add((of, drawn));
            if (s_kept.Count > Keeps)
                s_kept.RemoveAt(0);
            return drawn;
        }

        /// <summary>One model, skin and glow, wherever it stands.</summary>
        sealed class Drawn
        {
            public string model { get; set; }
            public string skin { get; set; }
            public bool mesh { get; set; }
            public int[] size { get; set; }
            public bool glass { get; set; }
            public float cell { get; set; }
            /// <summary>Where each stands (three rows of four), its colour, and its paint as saved.</summary>
            public List<double[]> m { get; } = new List<double[]>();
            public List<double[]> c { get; } = new List<double[]>();
            public List<double[]> k { get; } = new List<double[]>();
            /// <summary>Where on its pattern each side of armour is.</summary>
            public List<double[]> o { get; set; }
            /// <summary>{a moving part: how it has moved from the model's own pose, for each}.</summary>
            public Dictionary<string, double[][]> poses { get; set; }
            /// <summary>What its lit materials show: as it stands, all on, no power.</summary>
            public object emit { get; set; }
        }

        delegate Drawn Grouped(string name, string skin, string glow, Func<Drawn> make);

        static object Draw(Model model)
        {
            bool isPowered = IsPowered(model);
            using (var look = Look(model, isPowered))
            {
                var root = look.RootElement;
                var screens = new Screens(root);
                var drawn = new Dictionary<string, Drawn>();
                Drawn Group(string name, string skin, string glow, Func<Drawn> make)
                {
                    string key = name + (skin == "" ? "" : "#" + skin) + (glow == null ? "" : "~" + glow);
                    if (!drawn.TryGetValue(key, out var d))
                    {
                        drawn[key] = d = make();
                        (d.model, d.skin) = (name, skin);
                    }
                    return d;
                }
                var shown = new List<object>();
                foreach (var (grid, its) in model.Grids.Zip(root.GetProperty("grids").EnumerateArray(), (g, l) => (g, l)))
                {
                    Armour(grid, its, Group);
                    var facts = its.GetProperty("blocks").EnumerateObject().ToDictionary(b => b.Name, b => b.Value);
                    foreach (var b in grid.Blocks)
                        Put(b, facts.TryGetValue(b.Min.X + "," + b.Min.Y + "," + b.Min.Z, out var fact) ? fact : (JsonElement?)null, Group, screens, shown);
                }
                // numbered where they glow: what they show makes a long name
                var named = new Dictionary<string, Drawn>();
                foreach (var d in drawn)
                    named[d.Value.emit == null ? d.Key : d.Value.model + (d.Value.skin == "" ? "" : "#" + d.Value.skin) + "~" + named.Count] = d.Value;
                var skins = new HashSet<string>(drawn.Values.Select(d => d.skin).Where(s => s != ""));
                var frame = new Frame(model.Main);
                return new
                {
                    name = model.File.Name, author = new string((model.File.Blueprint.DisplayName ?? "").Where(c => c < '\ue000' || c > '\uf8ff').ToArray()), grids = model.Grids.Count, blocks = model.Blocks.Count(), types = model.Blocks.Select(b => b.Key).Distinct().Count(),
                    screens = new { screens = shown, materials = screens.Materials, powered = isPowered }, keys = named, skins = skins.ToDictionary(s => s, Skin),
                    frame = new { up = Way(model.Main, frame.Up), forward = Way(model.Main, frame.Forward) },
                };
            }
        }

        static double[] Way(Grid grid, Base6Directions.Direction way)
        {
            var v = Vector3D.TransformNormal((Vector3D)Base6Directions.GetVector(way), grid.Pose);
            return new[] { v.X, v.Y, v.Z };
        }

        static JsonDocument Look(Model model, bool isPowered)
        {
            string folder = Path.Combine(Path.GetTempPath(), "SEGenerator-look-" + System.Diagnostics.Process.GetCurrentProcess().Id);
            Directory.CreateDirectory(folder);
            try
            {
                string file = model.File.IsPlain ? model.File.Path : new Build(model).Save(folder), said = Path.Combine(folder, "look.json");
                GridLook.Run(said, file, isPowered);
                return JsonDocument.Parse(File.ReadAllBytes(said));
            }
            finally
            {
                Directory.Delete(folder, true);
            }
        }

        /// <summary>The visible sides of armour, each a cell of its pattern, and its edges.</summary>
        static void Armour(Grid grid, JsonElement its, Grouped group)
        {
            var models = its.GetProperty("models").EnumerateArray().Select(m => Meshes.NameOf(m.GetString())).ToList();
            var skins = its.GetProperty("skins").EnumerateArray().Select(s => s.GetString()).ToList();
            foreach (string what in new[] { "tiles", "edges" })
                foreach (var row in its.GetProperty(what).EnumerateArray())
                {
                    var v = row.EnumerateArray().Select(x => x.GetDouble()).ToArray();
                    var pose = new MatrixD(v[2], v[3], v[4], v[5], v[6], v[7], v[8], v[9], v[10]) { Translation = new Vector3D(v[11], v[12], v[13]) };
                    var d = group(models[(int)v[0]], skins[(int)v[1]], null, () => new Drawn { mesh = true, size = new[] { 1, 1, 1 }, cell = grid.CellSize });
                    Stand(d, pose * grid.Pose, new Vector3(v[14], v[15], v[16]));
                    if (what == "tiles")
                        (d.o = d.o ?? new List<double[]>()).Add(new[] { v[19] == 0 ? 0 : v[17] / v[19], v[20] == 0 ? 0 : v[18] / v[20] });
                }
        }

        static void Put(Block b, JsonElement? fact, Grouped group, Screens screens, List<object> shown)
        {
            JsonElement Its(string field) => fact is JsonElement f && f.TryGetProperty(field, out var v) ? v : default;
            if (Its("tiles").ValueKind == JsonValueKind.True)
                return;                                                              // (drawn by its sides)
            var turn = b.Orientation;
            string name = b.Def == null ? b.Key : Meshes.NameOf(b.Def);
            var offset = Vector3.Zero;
            var stage = Its("stage");
            bool isStage = stage.ValueKind == JsonValueKind.Array;
            if (isStage)
            {
                Base6Directions.Direction D(int i) => (Base6Directions.Direction)Enum.Parse(typeof(Base6Directions.Direction), stage[i].GetString());
                (name, turn, offset) = (Meshes.NameOf(stage[0].GetString()), new MyBlockOrientation(D(1), D(2)), b.Def.Game.ModelOffset);
            }
            turn.GetMatrix(out Matrix own);
            var pose = (MatrixD)own;
            pose.Translation = (Vector3D)b.Centre * b.Grid.CellSize + Vector3D.TransformNormal((Vector3D)offset, pose);
            pose *= b.Grid.Pose;
            var lit = Its("lit");
            bool glows = lit.ValueKind == JsonValueKind.Object && lit.EnumerateObject().Any(m => m.Value.ValueKind == JsonValueKind.Object);
            var d = group(name, b.Data.SkinSubtypeId ?? "", glows ? lit.GetRawText() : null, () => new Drawn
            {
                mesh = b.Def != null && (isStage || !string.IsNullOrEmpty(b.Def.Game.Model) || b.Def.Game.CubeDefinition != null), size = b.Def == null ? new[] { 1, 1, 1 } : new[] { b.Def.Game.Size.X, b.Def.Game.Size.Y, b.Def.Game.Size.Z },
                glass = b.Key.Contains("Window") || b.Key.Contains("Glass"), cell = b.Grid.CellSize, emit = glows ? lit.Clone() : (object)null,
            });
            Stand(d, pose, b.Data.ColorMaskHSV);
            if (!isStage && Its("parts").ValueKind == JsonValueKind.Object)
                Move(d, b.Def, Its("parts"));
            var on = Its("screens");
            if (on.ValueKind == JsonValueKind.Object && b.Data.BuildPercent >= 1)
                foreach (var s in screens.Of(on))
                    shown.Add(new { model = name, m = d.m.Last(), s.material, able = b.Enabled, s.on, s.off, transparent = s.material.Contains("Transparent") });
        }

        static void Stand(Drawn d, MatrixD m, Vector3 paint)
        {
            var c = Style.Rgb(paint);
            d.m.Add(Rows(m, 4));
            d.c.Add(new[] { c.R, c.G, c.B }.Select(x => Math.Round(x / 255.0, 3)).ToArray());
            d.k.Add(new[] { Math.Round(paint.X, 4), Math.Round(paint.Y, 4), Math.Round(paint.Z, 4) });
        }

        /// <summary>A place as the viewer takes it: a column a direction, the place last.</summary>
        static double[] Rows(MatrixD m, int digits) => new[] { m.M11, m.M21, m.M31, m.M41, m.M12, m.M22, m.M32, m.M42, m.M13, m.M23, m.M33, m.M43 }.Select(v => Math.Round(v, digits)).ToArray();

        /// <summary>How the moving parts of the last one put there stand from how its model has them. A part takes along those on it.</summary>
        static void Move(Drawn d, BlockDef def, JsonElement moved)
        {
            var mesh = Meshes.Of(def);
            if (mesh == null)
                return;
            MatrixD away = MatrixD.CreateTranslation(-def.Game.ModelOffset), back = MatrixD.CreateTranslation(def.Game.ModelOffset);
            var rest = new Dictionary<string, MatrixD> { [""] = MatrixD.Identity };
            var now = new Dictionary<string, MatrixD> { [""] = MatrixD.Identity };
            foreach (var (path, own) in mesh.Moving)
            {
                string on = path.Contains("/") ? path.Substring(0, path.LastIndexOf('/')) : "";
                rest[path] = own * rest[on];
                now[path] = (moved.TryGetProperty(path, out var m) ? Meshes.MatrixOf(m) : own) * now[on];
                var by = MatrixD.Invert(rest[path]) * now[path];
                if (by.EqualsFast(ref MatrixD.Identity, 1e-4))
                    continue;
                d.poses = d.poses ?? new Dictionary<string, double[][]>();
                d.poses.TryGetValue(path, out var each);
                Array.Resize(ref each, d.m.Count);
                each[d.m.Count - 1] = Rows(away * by * back, 5);
                d.poses[path] = each;
            }
        }

        /// <summary>A skin as the renderer takes it: the textures it puts in place of which materials', and whether paint covers its metal.</summary>
        static object Skin(string name)
        {
            var skin = MyDefinitionManager.Static.GetAssetModifierDefinitionForRender(name);
            return new
            {
                metal = skin.MetalnessColorable, textures = (skin.SkinTextureChanges ?? new Dictionary<VRage.Utils.MyStringId, VRageRender.Messages.MyTextureChange>()).ToDictionary(t => t.Key.String, t => new[]
                {
                    ("ColorMetalTexture", t.Value.ColorMetalFileName), ("NormalGlossTexture", t.Value.NormalGlossFileName), ("AddMapsTexture", t.Value.ExtensionsFileName), ("AlphamaskTexture", t.Value.AlphamaskFileName),
                }.Where(x => !string.IsNullOrEmpty(x.Item2)).ToDictionary(x => x.Item1, x => x.Item2)),
            };
        }

        /// <summary>Whether something in it gives power as it was saved: a charged battery that isn't only charging, a reactor with fuel, or
        /// what the sun, the wind or hydrogen runs. All its grids are taken as one network.</summary>
        static bool IsPowered(Model model) => model.Blocks.Any(b => b.Enabled && (b.Data is MyObjectBuilder_BatteryBlock battery ? battery.CurrentStoredPower > 0 && battery.ChargeMode != 1
            : b.Type == "Reactor" ? b.Items.Any(i => i.PhysicalContent.SubtypeName == "Uranium") : b.Type == "SolarPanel" || b.Type == "WindTurbine" || b.Type == "HydrogenEngine"));
    }
}
