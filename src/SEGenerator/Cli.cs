using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator
{
    public static class Cli
    {
        const string Usage = "usage:\n"
            + "  SEGenerator model SOURCE...               a design's grids, blocks and mods, in brief\n"
            + "  SEGenerator model --out DIR SOURCE...     ... every block as read, one JSON file a design (the port's comparisons)\n"
            + "  SEGenerator analyse [--out DIR] SOURCE... what the analysis makes of a design (ported so far: frame, lifts, air, shell)\n"
            + "sources: corpus:ID, sample:ID, modded:ID, game:PREFAB, local:FOLDER, or a file or folder (FILE#NAME for one of several)";

        public static int Run(string[] args)
        {
            if (args.Length < 2 || args[0] != "model" && args[0] != "analyse")
            {
                Console.Error.WriteLine(Usage);
                return 2;
            }
            string outDir = args[1] == "--out" && args.Length > 3 ? args[2] : null;
            int bad = 0;
            foreach (var source in args.Skip(outDir == null ? 1 : 3))
            {
                try
                {
                    var t = Stopwatch.StartNew();
                    var m = Model.Read(source);
                    Console.WriteLine("{0}: {1}, {2} grids, {3} blocks, {4} mods, {5} unknown, {6} ms", source, m.File.Name, m.Grids.Count, m.Blocks.Count(),
                        Game.Mods.Count, m.Unknown.Values.Sum(), t.ElapsedMilliseconds);
                    if (m.MissingMods.Count > 0)
                        Console.WriteLine("  mods not installed: " + string.Join(", ", m.MissingMods));
                    foreach (var f in m.Blocks.Where(b => b.Def?.Fault != null).GroupBy(b => b.Key))
                        Console.WriteLine("  {0}: the game couldn't place it alone ({1})", f.Key, f.First().Def.Fault);
                    Design design = null;
                    if (args[0] == "analyse")
                    {
                        t.Restart();
                        design = new Design(m);
                        Console.WriteLine("  {0} forward, {1} up ({2}); {3} rooms, {4} sealed; {5} doors, {6} lifts; {7} x {8} x {9} cells; {10} ms", design.Frame.Forward, design.Frame.Up,
                            design.Frame.Signal, design.Air.Rooms.Count, design.Air.Rooms.Count(r => r.Sealed), design.Air.Doors.Count, design.Lifts.Count, design.Shell.Length,
                            design.Shell.Width, design.Shell.Height, t.ElapsedMilliseconds);
                    }
                    if (outDir != null)
                    {
                        Directory.CreateDirectory(outDir);
                        File.WriteAllText(Path.Combine(outDir, FileName(source)), design == null ? Json(m) : Json(design));
                    }
                }
                catch (UserError e)
                {
                    bad++;
                    Console.Error.WriteLine("{0}: {1}", source, e.Message);
                }
                catch (Exception e)
                {
                    bad++;
                    Console.Error.WriteLine("{0}: FAILED {1}", source, e);
                }
            }
            return bad == 0 ? 0 : 1;
        }

        /// <summary>A source's file: short, and another for every source (research/tools/port_names.py names them alike).</summary>
        static string FileName(string source)
        {
            using (var sha = System.Security.Cryptography.SHA1.Create())
            {
                string hash = string.Concat(sha.ComputeHash(Encoding.UTF8.GetBytes(source)).Take(6).Select(b => b.ToString("x2")));
                string tail = System.Text.RegularExpressions.Regex.Replace(source, "[^A-Za-z0-9]+", "_");
                return tail.Substring(Math.Max(0, tail.Length - 40)).Trim('_') + "-" + hash + ".json";
            }
        }

        /// <summary>What the analysis found, as research/tools/port_analysis_compare.py reads it.</summary>
        static string Json(Design d)
        {
            int[] C(Vector3I c) => new[] { c.X, c.Y, c.Z };
            object P(Style.Paint p) => new { hsv = new[] { p.Colour.X, p.Colour.Y, p.Colour.Z }, name = p.Name, rgb = new[] { p.Rgb.R, p.Rgb.G, p.Rgb.B }.Select(x => (int)x), share = p.Share, blocks = p.Blocks };
            object F(Frame f) => new { forward = f.Forward.ToString(), up = f.Up.ToString(), right = f.Right.ToString(), signal = f.Signal };
            return System.Text.Json.JsonSerializer.Serialize(new
            {
                frame = F(d.Frame), up_signal = d.Frame.UpSignal, helms = d.Frame.Helms, frames = d.Frames.ToDictionary(f => f.Key.ToString(), f => F(f.Value)),
                push = d.Frame.Push.Ranked.ToDictionary(p => p.Key.ToString(), p => p.Value),
                mirrors = d.Mirrors.Select(m => new { plane = m.Plane, score = m.Score, occupancy = m.Occupancy }),
                lifts = d.Lifts.Select(l => new { at = C(l.Joint.Min), grid = l.Joint.Grid.Index, kind = l.Kind, travel = new[] { l.From, l.To }, now = l.At, automated = l.Automated,
                    angle = l.Angle, platform = l.Platform.Select(C), swept = l.Swept.Select(C), positions = l.Positions.Select(p => p.Select(C)) }),
                air = new
                {
                    volume = d.Air.Envelope.Volume.Count, skin = d.Air.Envelope.Skin.Count, enclosed = d.Air.Envelope.Enclosed.Count, open = d.Air.Envelope.Open.Count,
                    space = d.Air.Space.Count, pockets = d.Air.Pockets.Count, pocket_cells = d.Air.Pockets.Sum(p => p.Count),
                    rooms = d.Air.Rooms.Select(r => new { cells = r.Cells.Select(C), sealed_ = r.Sealed, compartment = r.Compartment, shaft = r.LiftShaft }),
                    doors = d.Air.Doors.Select(x => new { at = C(x.Key.Min), sides = x.Value }),
                },
                shell = new
                {
                    length = d.Shell.Length, width = d.Shell.Width, height = d.Shell.Height, fill = d.Shell.Fill, section_fill = d.Shell.SectionFill, bow = d.Shell.Bow,
                    stern = d.Shell.Stern, profile = d.Shell.Stations.Select(s => s.Area), armour = d.Shell.ArmourBlocks, heavy = d.Shell.HeavyBlocks,
                    shapes = d.Shell.Shapes.Ranked.ToDictionary(s => s.Key, s => s.Value), skin_shapes = d.Shell.SkinShapes.Ranked.ToDictionary(s => s.Key, s => s.Value),
                    poses = d.Shell.Poses.Ranked.Select(p => new object[] { p.Key.subtype, p.Key.forward, p.Key.up, p.Value }),
                },
                roles = new
                {
                    cls = d.Signals.Class, thrust = d.Signals.Thrust, mass = d.Signals.Mass, wheels = d.Signals.Wheels.Ranked.ToDictionary(w => w.Key, w => w.Value),
                    lift = d.Signals.Lift, each = d.Signals.TonnesEach, low = d.Signals.Low, tells = d.Roles.Tells, mix = d.Roles.Mix.ToDictionary(r => r.Key, r => r.Value),
                    sub = d.Roles.SubClasses(d.Signals.Class, d.Model.Blocks.Count()).Select(s => new { s.name, s.score }).First(),
                    crew = new[] { d.Crew.Low, d.Crew.High, d.Crew.Beds, d.Crew.Pods, d.Crew.Helms, d.Crew.Stations, d.Crew.Passengers },
                },
                conveyors = new
                {
                    networks = d.Conveyors.Networks.Select(n => new { blocks = n.Blocks.Count, contents = n.Contents.Ranked.ToDictionary(c => c.Key, c => c.Value) }),
                    sections = d.Conveyors.Sections.Select(n => new { blocks = n.Blocks.Count, contents = n.Contents.Ranked.ToDictionary(c => c.Key, c => c.Value) }),
                    sorters = d.Conveyors.Sorters.Select(s => new { at = C(s.Block.Min), from = s.From is int f ? d.Conveyors.Sections[f].Blocks.Count : 0, to = s.To is int t ? d.Conveyors.Sections[t].Blocks.Count : 0 }),
                    small = d.Conveyors.SmallLinks,
                },
                airlocks = d.Airlocks.Select(a => new { cells = d.Air.Rooms[a.Room].Cells.Select(C), outer = a.Outer.Count, inner = a.Inner.Count, by = a.By, vents = a.Vents }),
                modules = d.Modules.Select(x => new { grid = x.Grid.Index, kind = x.Kind, joint = x.Joint, mixed = x.Mixed, depth = x.Depth, face = x.At.Face, station = x.At.Station }),
                craft = d.Craft.Select(x => new { index = x.Grid.Index, blocks = x.Blocks, part = x.IsPart, method = x.Method, inside = x.Inside, cls = x.Signals.Class,
                    size = new[] { x.Length, x.Height, x.Width }, face = x.At.Face, station = x.At.Station, top = x.Roles?.Mix.Select(r => r.Key).FirstOrDefault() }),
                stock = new
                {
                    inventories = d.Model.Blocks.Where(b => b.Def?.HasInventory == true).Select(b => b.Key).Distinct(), stocked = d.Stock.Stocked, categories = d.Stock.ByCategory.ToDictionary(c => c.Key, c => new {
                        items = c.Value.Items.Ranked.ToDictionary(i => i.Key, i => i.Value), holders = c.Value.Holders.Ranked.ToDictionary(i => i.Key, i => i.Value),
                        hull = c.Value.Where["hull"] }),
                },
                style = new
                {
                    colours = d.Style.Colours.Select(P), size = d.Style.Size, armour = d.Style.Armour.Select(P), purposes = d.Style.Purposes.ToDictionary(p => p.Key, p => new {
                        paint = P(p.Value), uses = d.Style.RoleOf(p.Value.Colour) }),
                    rooms = d.Style.Rooms.Count, skins = d.Style.Skins.Ranked.ToDictionary(s => s.Key, s => s.Value), clutter = d.Style.Clutter, per_hundred = d.Style.ClutterPerHundred,
                },
                unfinished = d.Model.Main.Blocks.Where(b => b.Airtight != b.Def?.Game.IsAirTight).Select(b => C(b.Min)),
                families = d.Model.Blocks.GroupBy(b => b.Key).ToDictionary(b => b.Key, b => b.First().Family),
            });
        }

        static string Json(Model m)
        {
            var s = new StringBuilder("{\"name\": " + Str(m.File.Name) + ", \"mods\": [" + string.Join(", ", Game.Mods.Select(x => Str(Path.GetFileName(x)))) + "], \"main\": " + m.Main.Index + ", \"grids\": [\n");
            s.Append(string.Join(",\n", m.Grids.Select(g => "{\"name\": " + Str(g.Name) + ", \"size\": " + N(g.CellSize) + ", \"static\": " + (g.Data.IsStatic ? "true" : "false")
                + ", \"parent\": " + (g.Parent?.Index.ToString() ?? "null") + ", \"joint\": " + (g.Joint == null ? "null" : V(g.Joint.Min)) + ", \"lo\": " + V(g.Min) + ", \"hi\": " + V(g.Max)
                + ", \"pos\": " + V(g.Pose.Translation) + ", \"right\": " + V(g.Pose.Right) + ", \"up\": " + V(g.Pose.Up) + ", \"blocks\": [\n" + string.Join(",\n", g.Blocks.Select(Row)) + "]}")));
            return s.Append("]}\n").ToString();
        }

        static string Row(Block b)
        {
            string P(IEnumerable<Port> ports) => "[" + string.Join(", ", ports.Select(p => "[" + V(p.Cell) + ", " + Str(p.Direction.ToString()) + ", " + (p.Small ? "true" : "false") + "]").OrderBy(x => x, StringComparer.Ordinal)) + "]";
            VRageMath.Vector3 c = b.Data.ColorMaskHSV;
            return "{\"key\": " + Str(b.Key) + ", \"min\": " + V(b.Min) + ", \"ext\": " + V(b.Max - b.Min + Vector3I.One) + ", \"fwd\": " + Str(b.Orientation.Forward.ToString()) + ", \"up\": " + Str(b.Orientation.Up.ToString())
                + ", \"colour\": [" + N(c.X) + ", " + N(c.Y) + ", " + N(c.Z) + "], \"skin\": " + Str(b.Data.SkinSubtypeId) + ", \"build\": " + N(b.Data.BuildPercent) + ", \"name\": " + Str(b.Name)
                + ", \"enabled\": " + (b.Enabled ? "true" : "false") + ", \"known\": " + (b.Def != null ? "true" : "false") + ", \"ports\": " + P(b.Ports) + ", \"upgrades\": " + P(b.UpgradePorts) + "}";
        }

        static string N(double v) => v.ToString("R", CultureInfo.InvariantCulture);
        static string N(float v) => v.ToString("R", CultureInfo.InvariantCulture);
        static string V(Vector3I v) => "[" + v.X + ", " + v.Y + ", " + v.Z + "]";
        static string V(Vector3D v) => "[" + N(v.X) + ", " + N(v.Y) + ", " + N(v.Z) + "]";

        static string Str(string s)
        {
            if (s == null)
                return "null";
            var o = new StringBuilder("\"");
            foreach (char c in s)
                o.Append(c == '"' || c == '\\' ? "\\" + c : c < ' ' ? "\\u" + ((int)c).ToString("x4") : c.ToString());
            return o.Append('"').ToString();
        }
    }
}
