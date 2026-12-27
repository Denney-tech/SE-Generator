using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using SEGenerator.Blueprints;
using SEOffline;
using VRageMath;

namespace SEGenerator.Serving
{
    /// <summary>A block's model as the viewer draws it: its moving parts at rest, its corners shared.</summary>
    sealed class Mesh
    {
        /// <summary>A corner's place, way and place on the texture.</summary>
        public const int Stride = 8;

        public float[] Corners;
        public uint[] Triangles;
        /// <summary>[material, first corner in Triangles, how many, the moving part it's of] each.</summary>
        public object[][] Parts;
        /// <summary>Its moving parts, each after the one that carries it, and where it stands in that.</summary>
        public List<(string path, Matrix own)> Moving;
    }

    /// <summary>
    /// The models of blocks, and of armour's sides and edges, read by the game (ModelDump) as they're first drawn. A model is asked for by its
    /// block's key; a mod's by a name that says with which mods, as two may each have a block of that name.
    /// </summary>
    static class Meshes
    {
        static readonly Dictionary<(string name, int lod), Mesh> s_known = new Dictionary<(string, int), Mesh>();
        static readonly Dictionary<string, int> s_materials = new Dictionary<string, int>();
        static readonly List<object> s_material = new List<object>();
        static readonly Dictionary<string, IReadOnlyList<string>> s_mods = new Dictionary<string, IReadOnlyList<string>>();
        static readonly Dictionary<string, string> s_files = new Dictionary<string, string>();

        /// <summary>The name a block's model goes by.</summary>
        public static string NameOf(BlockDef def) => def.Game.Context == null || def.Game.Context.IsBaseGame ? def.Key : def.Key + "@" + Set();

        /// <summary>The name a model's file goes by.</summary>
        public static string NameOf(string file)
        {
            string name = "Model/" + (Path.IsPathRooted(file) ? Hash(file.ToLowerInvariant()) + Path.GetFileName(file).Replace(',', ' ') : file.Replace('/', '\\').ToLowerInvariant());
            s_files[name] = file;
            return name;
        }

        static string Set()
        {
            string set = Hash(string.Join("|", Game.Mods));
            s_mods[set] = Game.Mods;
            return set;
        }

        static string Hash(string of)
        {
            using (var sha = SHA1.Create())
                return string.Concat(sha.ComputeHash(Encoding.UTF8.GetBytes(of)).Take(6).Select(b => b.ToString("x2")));
        }

        /// <summary>Models as the viewer takes them: a head that says where each is, the corners of all, the triangles of all.</summary>
        public static byte[] Of(IEnumerable<string> names, int lod)
        {
            var found = names.Distinct().ToList();
            Read(found, lod);
            var index = new Dictionary<string, object>();
            var materials = new Dictionary<int, object>();
            var meshes = new List<Mesh>();
            int corners = 0, triangles = 0;
            foreach (string name in found)
                if (s_known.TryGetValue((name, lod), out var mesh) && mesh != null)
                {
                    int n = mesh.Corners.Length / Mesh.Stride;
                    index[name] = new { v = new[] { corners, n }, i = new[] { triangles, mesh.Triangles.Length }, parts = mesh.Parts };
                    foreach (var p in mesh.Parts)
                        materials[(int)p[0]] = s_material[(int)p[0]];
                    meshes.Add(mesh);
                    corners += n;
                    triangles += mesh.Triangles.Length;
                }
            var head = Answer.Bytes(new { index, materials, vertices = corners });
            int whole = (head.Length + 3) / 4 * 4;                                          // (what follows is read in fours)
            var body = new MemoryStream(4 + whole + corners * Mesh.Stride * 4 + triangles * 4);
            body.Write(BitConverter.GetBytes(whole), 0, 4);
            body.Write(head, 0, head.Length);
            body.Write(Encoding.ASCII.GetBytes("   "), 0, whole - head.Length);
            void Put(Array a)
            {
                var bytes = new byte[Buffer.ByteLength(a)];
                Buffer.BlockCopy(a, 0, bytes, 0, bytes.Length);
                body.Write(bytes, 0, bytes.Length);
            }
            meshes.ForEach(m => Put(m.Corners));
            meshes.ForEach(m => Put(m.Triangles));
            return body.ToArray();
        }

        /// <summary>A loaded block's model at full detail, or null.</summary>
        public static Mesh Of(BlockDef def)
        {
            string name = NameOf(def);
            Read(new[] { name }, 0);
            return s_known[(name, 0)];
        }

        /// <summary>Reads the models that weren't yet; one the game can't read is null, and the viewer draws a box.</summary>
        static void Read(IEnumerable<string> names, int lod)
        {
            foreach (var set in names.Where(n => !s_known.ContainsKey((n, lod))).GroupBy(n => n.StartsWith("Model/") || n.LastIndexOf('@') < 0 ? "" : n.Substring(n.LastIndexOf('@') + 1)).ToList())
            {
                foreach (string n in set)
                    s_known[(n, lod)] = null;
                if (set.Key != "" && !s_mods.ContainsKey(set.Key))
                    continue;                                                               // (a page from before the server was started again)
                if (set.Key != "")
                    Game.Use(s_mods[set.Key]);
                else if (set.Any(n => !n.StartsWith("Model/") && BlockDef.Find(n)?.Game.Context?.IsBaseGame == false))
                    Game.Use(new string[0]);                                                // (a mod of the design read last has its own of them)
                // as the game names them: its answer goes by these
                var asked = set.Where(n => !n.StartsWith("Model/") || s_files.ContainsKey(n)).ToDictionary(n => n.StartsWith("Model/") ? "Model/" + s_files[n] : set.Key == "" ? n : n.Substring(0, n.LastIndexOf('@')), StringComparer.OrdinalIgnoreCase);
                string folder = Path.Combine(Path.GetTempPath(), "SEGenerator-models-" + System.Diagnostics.Process.GetCurrentProcess().Id);
                if (asked.Count > 0)
                    try
                    {
                        ModelDump.Run(folder, lod, asked.Keys.ToList());
                        Take(folder, asked, lod);
                    }
                    finally
                    {
                        Directory.Delete(folder, true);
                    }
            }
        }

        static void Take(string folder, Dictionary<string, string> asked, int lod)
        {
            using (var bin = new BinaryReader(File.OpenRead(Path.Combine(folder, "models.bin"))))
            using (var json = JsonDocument.Parse(File.ReadAllBytes(Path.Combine(folder, "models.json"))))
            {
                var materials = json.RootElement.GetProperty("materials").EnumerateArray().ToList();
                foreach (var block in json.RootElement.GetProperty("blocks").EnumerateObject())
                    if (asked.TryGetValue(block.Name, out string name) && block.Value.GetProperty("parts").GetArrayLength() > 0)
                    {
                        string mod = block.Value.TryGetProperty("content", out var content) ? content.GetString() : Game.Mods.FirstOrDefault(m => block.Name.StartsWith("Model/" + m, StringComparison.OrdinalIgnoreCase));
                        s_known[(name, lod)] = One(bin, block.Value, materials, mod);
                    }
            }
        }

        static Mesh One(BinaryReader bin, JsonElement block, List<JsonElement> materials, string mod)
        {
            var parts = block.GetProperty("parts").EnumerateArray().Select(p => (material: p.GetProperty("m").GetInt32(), first: p.GetProperty("first").GetInt64(), count: p.GetProperty("count").GetInt32(), sub: p.GetProperty("sub").GetString())).ToList();
            var by = block.GetProperty("model_offset").EnumerateArray().Select(v => v.GetSingle()).ToArray();
            int all = parts.Sum(p => p.count);
            bin.BaseStream.Position = parts[0].first * Mesh.Stride * 4;
            var known = new Dictionary<Corner, uint>();
            var corners = new List<float>();
            var triangles = new uint[all];
            for (int i = 0; i < all; i++)
            {
                var c = new Corner(bin.ReadSingle() + by[0], bin.ReadSingle() + by[1], bin.ReadSingle() + by[2], bin.ReadSingle(), bin.ReadSingle(), bin.ReadSingle(), bin.ReadSingle(), bin.ReadSingle());
                if (!known.TryGetValue(c, out triangles[i]))
                {
                    known[c] = triangles[i] = (uint)known.Count;
                    corners.AddRange(new[] { c.At.X, c.At.Y, c.At.Z, c.Way.X, c.Way.Y, c.Way.Z, c.On.X, c.On.Y });
                }
            }
            return new Mesh
            {
                Corners = corners.ToArray(), Triangles = triangles, Parts = parts.Select(p => new object[] { Material(materials[p.material], mod), p.first - parts[0].first, p.count, p.sub }).ToArray(),
                Moving = block.GetProperty("subparts").EnumerateArray().Select(s => (s.GetProperty("path").GetString(), MatrixOf(s.GetProperty("matrix")))).ToList(),
            };
        }

        public static Matrix MatrixOf(JsonElement sixteen)
        {
            var v = sixteen.EnumerateArray().Select(x => x.GetSingle()).ToArray();
            return new Matrix(v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7], v[8], v[9], v[10], v[11], v[12], v[13], v[14], v[15]);
        }

        /// <summary>A material's number. A mod's textures are looked for in the mod first, then in the game, as the game does.</summary>
        static int Material(JsonElement material, string mod)
        {
            string key = mod + "|" + material.GetRawText();
            if (!s_materials.TryGetValue(key, out int number))
            {
                s_materials[key] = number = s_material.Count;
                string Texture(string path) => mod != null && path != "" && !Path.IsPathRooted(path) && File.Exists(Path.Combine(mod, path)) ? Path.Combine(mod, path) : path;
                s_material.Add(new
                {
                    name = material.GetProperty("name").GetString(), technique = material.GetProperty("technique").GetString(),
                    textures = material.GetProperty("textures").EnumerateObject().Where(t => t.Value.GetString() != "").ToDictionary(t => t.Name, t => Texture(t.Value.GetString())),
                });
            }
            return number;
        }

        readonly struct Corner : IEquatable<Corner>
        {
            public readonly Vector3 At, Way;
            public readonly Vector2 On;

            public Corner(float x, float y, float z, float nx, float ny, float nz, float u, float v)
            {
                At = new Vector3(x, y, z);
                Way = new Vector3(nx, ny, nz);
                On = new Vector2(u, v);
            }

            public bool Equals(Corner o) => At.Equals(o.At) && Way.Equals(o.Way) && On.Equals(o.On);
            public override bool Equals(object o) => o is Corner c && Equals(c);
            public override int GetHashCode() => unchecked((At.GetHashCode() * 397 ^ Way.GetHashCode()) * 397 ^ On.GetHashCode());
        }
    }
}
