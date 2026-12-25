using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using SharpDX.D3DCompiler;
using SharpDX.Direct3D;
using SharpDX.Direct3D11;
using SharpDX.DXGI;
using Device = SharpDX.Direct3D11.Device;
using InterpolationMode = System.Drawing.Drawing2D.InterpolationMode;
using MapFlags = SharpDX.Direct3D11.MapFlags;
using Image = SharpDX.Toolkit.Graphics.Image;

namespace SEGenerator.Serving
{
    /// <summary>
    /// The game's textures and its mods', as PNG for a browser: the game's own loader opens them and Direct3D unpacks them, in software,
    /// so no graphics card is asked for. The channels stay as stored (a colour texture's alpha is its metalness). Each is unpacked once
    /// and kept under build/.
    /// </summary>
    static class Textures
    {
        static readonly int[] Sizes = { 256, 512, 1024, 2048, 4096 };
        static readonly string Content = Path.Combine(Paths.GameDir, "Content");
        static readonly string Kept = Path.Combine(Paths.Build, "generator", "textures", "v3");
        static readonly object s_lock = new object();
        const string SkyBox = @"Textures\BackgroundCube\Final\BackgroundCube.dds";

        /// <summary>The file a texture's path names: under the game's Content, or a mod's by its whole path. Null when there's none, or it's anywhere else.</summary>
        public static string FileOf(string path)
        {
            if (string.IsNullOrEmpty(path) || path.IndexOfAny(Path.GetInvalidPathChars()) >= 0)
                return null;
            try
            {
                string file = Path.GetFullPath(Path.Combine(Content, path.Replace('/', '\\')));
                return new[] { Content, Paths.Workshop, Paths.LocalMods, Path.Combine(Paths.Build, "mods") }.Any(r => file.StartsWith(Path.GetFullPath(r) + "\\", StringComparison.OrdinalIgnoreCase)) && File.Exists(file) ? file : null;
            }
            catch (Exception e) when (e is ArgumentException || e is NotSupportedException || e is PathTooLongException)
            {
                return null;
            }
        }

        /// <summary>A texture as a PNG of at most size pixels a side: the file, or null when there's no such texture.</summary>
        public static string Png(string path, int size) => FileOf(path) is string file ? Keep(file, 0, size) : null;

        /// <summary>A side of the sky (0 to 5: +X, -X, +Y, -Y, +Z, -Z).</summary>
        public static string Sky(int face, int size) => face >= 0 && face < 6 && FileOf(SkyBox) is string file ? Keep(file, face, size) : null;

        static string Keep(string file, int slice, int size)
        {
            size = Sizes.OrderBy(s => Math.Abs(s - size)).First();
            string name;
            using (var sha = SHA1.Create())
                name = string.Concat(sha.ComputeHash(Encoding.UTF8.GetBytes(file.ToLowerInvariant() + "|" + slice)).Take(10).Select(b => b.ToString("x2")));
            string png = Path.Combine(Kept, size.ToString(), name + ".png");
            lock (s_lock)
            {
                if (File.Exists(png) && File.GetLastWriteTimeUtc(png) >= File.GetLastWriteTimeUtc(file))
                    return png;
                Directory.CreateDirectory(Path.GetDirectoryName(png));
                try
                {
                    using (var picture = Load(file, size, slice))
                        Save(picture, png);
                }
                catch (Exception e) when (e is SharpDX.SharpDXException || e is NotSupportedException || e is IOException || e is ArgumentException)
                {
                    Console.Error.WriteLine("texture {0} can't be read, so it's left out: {1}", file, e.Message);
                    return null;
                }
                return png;
            }
        }

        /// <summary>Written whole or not at all.</summary>
        public static void Save(Bitmap picture, string png)
        {
            picture.Save(png + ".part", ImageFormat.Png);
            File.Delete(png);
            File.Move(png + ".part", png);
        }

        /// <summary>A texture unpacked, at most size pixels a side.</summary>
        public static Bitmap Load(string file, int size, int slice = 0)
        {
            using (var stream = File.OpenRead(file))
            using (var image = Image.Load(stream, file) ?? throw new NotSupportedException("not a picture the game reads"))
            {
                int mip = Enumerable.Range(0, Math.Max(1, image.Description.MipLevels)).First(m => m == image.Description.MipLevels - 1 || Math.Max(image.GetPixelBuffer(slice, m).Width, image.GetPixelBuffer(slice, m).Height) <= size);
                Bitmap whole;
                lock (s_lock)
                    whole = (s_unpacker ?? (s_unpacker = new Unpacker())).Of(image.GetPixelBuffer(slice, mip), image.Description.Format);
                int longest = Math.Max(whole.Width, whole.Height);
                if (longest <= size)
                    return whole;
                using (whole)
                    return Scaled(whole, Math.Max(1, whole.Width * size / longest), Math.Max(1, whole.Height * size / longest));
            }
        }

        public static Bitmap Scaled(Bitmap of, int width, int height)
        {
            var to = new Bitmap(width, height, PixelFormat.Format32bppArgb);
            using (var g = Graphics.FromImage(to))
            using (var edges = new ImageAttributes())
            {
                g.CompositingMode = CompositingMode.SourceCopy;
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                edges.SetWrapMode(WrapMode.TileFlipXY);
                g.DrawImage(of, new Rectangle(0, 0, width, height), 0, 0, of.Width, of.Height, GraphicsUnit.Pixel, edges);
            }
            return to;
        }

        static Unpacker s_unpacker;

        /// <summary>Draws a texture of any format the game uses into plain pixels, one for one.</summary>
        sealed class Unpacker
        {
            const string Shader = "Texture2D t : register(t0);"
                + "float4 vs(uint i : SV_VertexID) : SV_Position { return float4(i == 2 ? 3 : -1, i == 1 ? 3 : -1, 0, 1); }"
                + "float4 all4(float4 p : SV_Position) : SV_Target { return t.Load(int3(p.xy, 0)); }"
                + "float4 grey(float4 p : SV_Position) : SV_Target { return float4(t.Load(int3(p.xy, 0)).rrr, 1); }";

            readonly Device m_device = new Device(DriverType.Warp);
            readonly VertexShader m_corners;
            readonly PixelShader m_all, m_grey;

            public Unpacker()
            {
                byte[] Compiled(string entry, string profile)
                {
                    using (var made = ShaderBytecode.Compile(Shader, entry, profile))
                        return made.Bytecode.Data;
                }
                m_corners = new VertexShader(m_device, Compiled("vs", "vs_4_0"));
                m_all = new PixelShader(m_device, Compiled("all4", "ps_4_0"));
                m_grey = new PixelShader(m_device, Compiled("grey", "ps_4_0"));
            }

            public Bitmap Of(SharpDX.Toolkit.Graphics.PixelBuffer from, Format format)
            {
                string name = format.ToString().Replace("_SRgb", "");                  // (stored values, not light)
                format = (Format)Enum.Parse(typeof(Format), name);
                bool packed = name.StartsWith("BC"), grey = name.StartsWith("BC4") || name.StartsWith("R8_") || name.StartsWith("R16_");
                int Whole(int n) => packed ? (n + 3) / 4 * 4 : n;                       // (a packed texture is made of 4 x 4 blocks)
                var to = m_device.ImmediateContext;
                var plain = new Texture2DDescription { Width = from.Width, Height = from.Height, ArraySize = 1, MipLevels = 1, Format = Format.B8G8R8A8_UNorm, SampleDescription = new SampleDescription(1, 0) };
                Texture2DDescription With(Texture2DDescription d, ResourceUsage usage, BindFlags bind, CpuAccessFlags access)
                {
                    (d.Usage, d.BindFlags, d.CpuAccessFlags) = (usage, bind, access);
                    return d;
                }
                var packedAs = With(plain, ResourceUsage.Immutable, BindFlags.ShaderResource, CpuAccessFlags.None);
                (packedAs.Format, packedAs.Width, packedAs.Height) = (format, Whole(from.Width), Whole(from.Height));
                using (var texture = new Texture2D(m_device, packedAs, new[] { new SharpDX.DataBox(from.DataPointer, from.RowStride, from.BufferStride) }))
                using (var seen = new ShaderResourceView(m_device, texture))
                using (var drawn = new Texture2D(m_device, With(plain, ResourceUsage.Default, BindFlags.RenderTarget, CpuAccessFlags.None)))
                using (var target = new RenderTargetView(m_device, drawn))
                using (var read = new Texture2D(m_device, With(plain, ResourceUsage.Staging, BindFlags.None, CpuAccessFlags.Read)))
                {
                    to.InputAssembler.PrimitiveTopology = PrimitiveTopology.TriangleList;
                    to.VertexShader.Set(m_corners);
                    to.PixelShader.Set(grey ? m_grey : m_all);
                    to.PixelShader.SetShaderResource(0, seen);
                    to.Rasterizer.SetViewport(0, 0, from.Width, from.Height);
                    to.OutputMerger.SetTargets(target);
                    to.Draw(3, 0);
                    to.ClearState();
                    to.CopyResource(drawn, read);
                    var box = to.MapSubresource(read, 0, MapMode.Read, MapFlags.None);
                    try
                    {
                        return Bitmap(box.DataPointer, box.RowPitch, from.Width, from.Height);
                    }
                    finally
                    {
                        to.UnmapSubresource(read, 0);
                    }
                }
            }

            static Bitmap Bitmap(IntPtr from, int pitch, int width, int height)
            {
                var picture = new Bitmap(width, height, PixelFormat.Format32bppArgb);
                var to = picture.LockBits(new Rectangle(0, 0, width, height), ImageLockMode.WriteOnly, PixelFormat.Format32bppArgb);
                var row = new byte[width * 4];
                for (int y = 0; y < height; y++)
                {
                    Marshal.Copy(from + y * pitch, row, 0, row.Length);
                    Marshal.Copy(row, 0, to.Scan0 + y * to.Stride, row.Length);
                }
                picture.UnlockBits(to);
                return picture;
            }
        }
    }
}
