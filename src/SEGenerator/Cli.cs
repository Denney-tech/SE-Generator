using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator
{
    public static class Cli
    {
        const string Usage = "usage:\n"
            + "  SEGenerator model SOURCE...               a design's grids, blocks and mods, in brief\n"
            + "  SEGenerator model --out DIR SOURCE...     ... every block as read, one JSON file a design (the port's comparisons)\n"
            + "sources: corpus:ID, sample:ID, modded:ID, game:PREFAB, local:FOLDER, or a file or folder (FILE#NAME for one of several)";

        public static int Run(string[] args)
        {
            if (args.Length < 2 || args[0] != "model")
            {
                Console.Error.WriteLine(Usage);
                return 2;
            }
            string outDir = args[1] == "--out" && args.Length > 3 ? args[2] : null;
            int bad = 0;
            if (outDir != null)
                Directory.CreateDirectory(outDir);
            foreach (var source in args.Skip(outDir == null ? 1 : 3))
            {
                string to = outDir == null ? null : Path.Combine(outDir, FileName(source));
                try
                {
                    if (to != null)
                        File.Delete(to);                                    // (a design that fails leaves no old file behind)
                    var t = Stopwatch.StartNew();
                    var m = Model.Read(source);
                    Console.WriteLine("{0}: {1}, {2} grids, {3} blocks, {4} mods, {5} unknown, {6} ms", source, m.File.Name, m.Grids.Count, m.Blocks.Count(),
                        Game.Mods.Count, m.Unknown.Values.Sum(), t.ElapsedMilliseconds);
                    if (m.MissingMods.Count > 0)
                        Console.WriteLine("  mods not installed: " + string.Join(", ", m.MissingMods));
                    foreach (var f in m.Blocks.Where(b => b.Def?.Fault != null).GroupBy(b => b.Key))
                        Console.WriteLine("  {0}: the game couldn't place it alone ({1})", f.Key, f.First().Def.Fault);
                    if (to != null)
                        File.WriteAllText(to, Json(m));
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

        /// <summary>A source's file: short, and another for every source (research/tools/port_model_compare.py names them alike).</summary>
        static string FileName(string source)
        {
            using (var sha = System.Security.Cryptography.SHA1.Create())
            {
                string hash = string.Concat(sha.ComputeHash(Encoding.UTF8.GetBytes(source)).Take(6).Select(b => b.ToString("x2")));
                string tail = System.Text.RegularExpressions.Regex.Replace(source, "[^A-Za-z0-9]+", "_");
                return tail.Substring(Math.Max(0, tail.Length - 40)).Trim('_') + "-" + hash + ".json";
            }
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
                + ", \"enabled\": " + (b.Enabled ? "true" : "false") + ", \"known\": " + (b.Def != null ? "true" : "false") + ", \"fault\": " + Str(b.Def?.Fault) + ", \"ports\": " + P(b.Ports) + ", \"upgrades\": " + P(b.UpgradePorts) + "}";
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
