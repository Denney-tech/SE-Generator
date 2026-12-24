using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using SEGenerator.Blueprints;
using Sandbox.Common.ObjectBuilders;
using VRage;
using VRage.Game;
using VRageMath;

namespace SEGenerator.Building
{
    /// <summary>
    /// A build against its source, both as the game reads them: every field of every grid and block, whatever its type keeps. Who
    /// placed a block and who owns it count too, as nothing that builds changes them.
    /// </summary>
    public sealed class Comparison
    {
        public sealed class Difference
        {
            /// <summary>The block, as "key at cell" with its grid, or the grid, or the blueprint.</summary>
            public string About;
            /// <summary>The field, with the path to it, or what became of the block: "missing", "extra", "turned".</summary>
            public string What;
            public string Was, Is;

            public override string ToString() => Was == null && Is == null ? About + ": " + What : About + ": " + What + " is " + (Is ?? "nothing") + ", was " + (Was ?? "nothing");
        }

        public readonly List<Difference> Differences = new List<Difference>();
        /// <summary>The source's blocks, and those the build has just as they were.</summary>
        public int Blocks { get; private set; }
        public int Same { get; private set; }

        public Comparison(Model source, Model build)
        {
            Fields(source.File.Blueprint, build.File.Blueprint, "the blueprint", new[] { "CubeGrids", "CubeGrid", "DLCs" });
            for (int i = 0; i < Math.Max(source.Grids.Count, build.Grids.Count); i++)
            {
                Grid was = source.Grids.ElementAtOrDefault(i), now = build.Grids.ElementAtOrDefault(i);
                string about = "grid " + i;
                Blocks += was?.Blocks.Count ?? 0;
                if (was == null || now == null)
                {
                    Differences.Add(new Difference { About = about, What = was == null ? "extra" : "missing" });
                    continue;
                }
                Fields(was.Data, now.Data, about, new[] { "CubeBlocks" });
                // (two blocks of a kind may claim one cell: matched in turn)
                var left = now.Blocks.GroupBy(b => (b.Min, b.Key)).ToDictionary(g => g.Key, g => new Queue<Block>(g));
                foreach (var b in was.Blocks)
                {
                    string block = about + ", " + b;
                    if (!left.TryGetValue((b.Min, b.Key), out var there) || there.Count == 0)
                    {
                        Differences.Add(new Difference { About = block, What = "missing" });
                        continue;
                    }
                    if (Fields(b.AsSaved, there.Dequeue().AsSaved, block, new string[0]))
                        Same++;
                }
                foreach (var b in left.Values.SelectMany(q => q))
                    Differences.Add(new Difference { About = about + ", " + b, What = "extra" });
            }
        }

        bool Fields(object was, object now, string about, string[] but)
        {
            int before = Differences.Count;
            Compare(was, now, about, "", but, 0);
            return Differences.Count == before;
        }

        void Compare(object was, object now, string about, string path, string[] but, int depth)
        {
            void Differ(object a, object b) => Differences.Add(new Difference { About = about, What = path.TrimStart('.'), Was = a?.ToString(), Is = b?.ToString() });
            if (Equals(was, now) || Nothing(was) && Nothing(now))
                return;
            if (was == null || now == null || was.GetType() != now.GetType() || depth > 40)
            {
                Differ(was, now);
                return;
            }
            var type = was.GetType();
            if (type.IsPrimitive || type.IsEnum || was is string || was is Type)
            {
                Differ(was, now);
                return;
            }
            if (was is MyPositionAndOrientation p && now is MyPositionAndOrientation q && p.Position.Equals(q.Position) && Near(p.Forward, q.Forward) && Near(p.Up, q.Up))
                return;
            if (was is IDictionary d1 && now is IDictionary d2)
            {
                foreach (var key in d1.Keys.Cast<object>().Union(d2.Keys.Cast<object>()))
                    Compare(d1.Contains(key) ? d1[key] : null, d2.Contains(key) ? d2[key] : null, about, path + "[" + key + "]", but, depth + 1);
                return;
            }
            if (was is IEnumerable e1 && now is IEnumerable e2)
            {
                List<object> l1 = e1.Cast<object>().ToList(), l2 = e2.Cast<object>().ToList();
                if (l1.Count != l2.Count)
                    Differ(l1.Count + " entries", l2.Count + " entries");
                else
                    for (int i = 0; i < l1.Count; i++)
                        Compare(l1[i], l2[i], about, path + "[" + i + "]", but, depth + 1);
                return;
            }
            int found = Differences.Count;
            var members = Members(type);
            foreach (var m in members)
                if ((depth > 0 || !but.Contains(m.name)) && !(Retired.TryGetValue(m.name, out var of) && of.IsAssignableFrom(type)))
                    Compare(m.get(was), m.get(now), about, path + "." + m.name, but, depth + 1);
            if (members.Length == 0 && Differences.Count == found)
                Differ(was, now);                                        // (a value that shows nothing of what it holds)
        }

        /// <summary>The same direction: the game works a pose's out again as it reads it, which can change their last digit, and leaves
        /// no number where there was no direction.</summary>
        static bool Near(Vector3 a, Vector3 b) => None(a) ? None(b) : Vector3.RectangularDistance(a, b) < 1e-6f;

        static bool None(Vector3 a) => !a.IsValid() || a == Vector3.Zero;

        /// <summary>No value, or a list with nothing in it: a file has the same for both.</summary>
        static bool Nothing(object x) => x == null || x is string s && s.Length == 0 || x is ICollection c && c.Count == 0;

        /// <summary>Fields of old files that the game reads, does nothing with on a block, and never writes.</summary>
        static readonly Dictionary<string, Type> Retired = new Dictionary<string, Type> { ["ColorMaskHSVList"] = typeof(MyObjectBuilder_Toolbar), ["Connected"] = typeof(MyObjectBuilder_ShipConnector) };

        static readonly Dictionary<Type, (string name, Func<object, object> get)[]> s_members = new Dictionary<Type, (string, Func<object, object>)[]>();

        /// <summary>What a type keeps: its public fields, and the properties that can be set.</summary>
        static (string name, Func<object, object> get)[] Members(Type type)
        {
            if (!s_members.TryGetValue(type, out var members))
                s_members[type] = members = type.GetFields(BindingFlags.Instance | BindingFlags.Public).Select(f => (f.Name, (Func<object, object>)f.GetValue))
                    .Concat(type.GetProperties(BindingFlags.Instance | BindingFlags.Public).Where(p => p.CanRead && p.CanWrite && p.GetIndexParameters().Length == 0)
                        .Select(p => (p.Name, (Func<object, object>)(o => p.GetValue(o))))).ToArray();
            return members;
        }
    }
}
