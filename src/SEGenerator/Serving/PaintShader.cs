using System;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;

namespace SEGenerator.Serving
{
    /// <summary>
    /// How the game paints a surface: the functions are read out of the installed game's own shaders and put into the browser's
    /// shading language. None of them is kept here.
    /// </summary>
    static class PaintShader
    {
        static readonly (string file, string[] functions)[] Wanted =
        {
            (@"Math\Color.hlsli", new[] { "rgb_to_hsv", "hsv_to_rgb" }),
            (@"Geometry\Materials\PixelUtilsMaterials.hlsli", new[] { "ColorizeGray", "RemoveMetalnessFromColoring" }),
        };

        // what the renderer adds to every paint unless a world says otherwise
        const string Frame = "vec3(0.0, 0.8, -0.1)";

        // the sRGB standard's two curves
        const string Srgb = "vec3 rgb_to_srgb(vec3 c) { return mix(c * 12.92, pow(abs(c), vec3(1.0 / 2.4)) * 1.055 - 0.055, step(0.0031308, c)); }\n"
            + "vec3 srgb_to_rgb(vec3 c) { return mix(c / 12.92, pow((abs(c) + 0.055) / 1.055, vec3(2.4)), step(0.04045, c)); }\n";

        static readonly Lazy<string> s_text = new Lazy<string>(Read);

        /// <summary>ColorizeGray(texel, paint, how much), RemoveMetalnessFromColoring(metalness, how much) and what they call; null when the shaders have another shape.</summary>
        public static string Text => s_text.Value;

        static string Read()
        {
            try
            {
                return Srgb + string.Join("\n", Wanted.SelectMany(w =>
                {
                    string source = File.ReadAllText(Path.Combine(Paths.GameDir, "Content", "Shaders", w.file));
                    return w.functions.Select(f => Translated(Function(source, f)));
                })) + "\n";
            }
            catch (Exception e) when (e is IOException || e is InvalidDataException || e is UnauthorizedAccessException)
            {
                Console.Error.WriteLine("painted blocks are drawn unpainted: " + e.Message);
                return null;
            }
        }

        static string Function(string source, string name)
        {
            var head = Regex.Match(source, @"^[ \t]*float[234]?[ \t]+" + name + @"[ \t]*\(", RegexOptions.Multiline);
            int at = head.Success ? source.IndexOf('{', head.Index) : -1;
            for (int i = at, depth = 0; i >= 0 && i < source.Length; i++)
            {
                depth += source[i] == '{' ? 1 : source[i] == '}' ? -1 : 0;
                if (depth == 0)
                    return source.Substring(head.Index, i + 1 - head.Index);
            }
            throw new InvalidDataException("the game's shaders have no " + name);
        }

        static string Translated(string text)
        {
            text = Regex.Replace(text, @"//[^\n]*", "");
            text = Regex.Replace(text, @"\bframe_\.[\w.]+", Frame);
            text = Regex.Replace(text, @"\bfloat([234])\b", "vec$1");
            text = Regex.Replace(text, @"\blerp\b", "mix");
            text = Regex.Replace(text, @"\bfrac\b", "fract");
            text = Regex.Replace(text, @"(?<![\w.])\d+\.?\d*(?:[eE][-+]?\d+)?[fF]?", m =>
            {
                string n = m.Value.TrimEnd('f', 'F');
                return Regex.IsMatch(n, "[.eE]") ? n : n + ".0";
            });
            return Regex.Replace(text, @"(\w+\.([xyzw]{2,4})) = ([\d.]+);", m => m.Groups[1].Value + " = vec" + m.Groups[2].Length + "(" + m.Groups[3].Value + ");");
        }
    }
}
