using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using VRageRender;
using VRageRender.Messages;

namespace SEGenerator.Serving
{
    /// <summary>
    /// What a design's screens show: a texture of the game's, or what the game's own scripts drew on them (ScreenLook), painted here
    /// sprite by sprite, the letters laid out as the renderer does with the game's fonts. A picture goes by what's on it, and is painted once.
    /// </summary>
    sealed class Screens
    {
        static readonly string Kept = Path.Combine(Paths.Build, "generator", "cache", "screens-v2");
        static readonly Dictionary<string, (JsonElement picture, JsonElement fonts)> s_known = new Dictionary<string, (JsonElement, JsonElement)>();
        static readonly Dictionary<string, Font> s_fonts = new Dictionary<string, Font>();

        /// <summary>The materials of screens, which show nothing of their own meanwhile.</summary>
        public readonly List<string> Materials;
        readonly List<string> m_pictures;

        public Screens(JsonElement look)
        {
            Materials = look.GetProperty("screen_materials").EnumerateArray().Select(m => m.GetString()).ToList();
            var fonts = look.GetProperty("fonts").Clone();
            m_pictures = look.GetProperty("pictures").EnumerateArray().Select(p =>
            {
                string id;
                using (var sha = SHA1.Create())
                    id = string.Concat(sha.ComputeHash(Encoding.UTF8.GetBytes(p.GetRawText() + fonts.GetRawText())).Take(10).Select(b => b.ToString("x2")));
                lock (s_known)
                    s_known[id] = (p.Clone(), fonts);
                return id;
            }).ToList();
        }

        /// <summary>The pictures of a block's screens, by the material they're on: with everything on, and without power. Null: it stays dark.</summary>
        public IEnumerable<(string material, string on, string off)> Of(JsonElement block)
        {
            var on = block.GetProperty("on").EnumerateObject().ToDictionary(p => p.Name, p => m_pictures[p.Value.GetInt32()]);
            var off = block.GetProperty("offline").EnumerateObject().ToDictionary(p => p.Name, p => m_pictures[p.Value.GetInt32()]);
            return on.Keys.Union(off.Keys).OrderBy(m => m, StringComparer.Ordinal).Select(m => (m, on.TryGetValue(m, out string a) ? a : null, off.TryGetValue(m, out string b) ? b : null));
        }

        /// <summary>A screen's picture as a PNG file, or null: no design shown had it.</summary>
        public static string Png(string id)
        {
            if (id.Length != 20 || !id.All(Uri.IsHexDigit))
                return null;
            string png = Path.Combine(Kept, id + ".png");
            lock (s_known)
            {
                if (File.Exists(png))
                    return png;
                if (!s_known.TryGetValue(id, out var of))
                    return null;
                Directory.CreateDirectory(Kept);
                using (var painted = Paint(of.picture, of.fonts))
                    Textures.Save(painted, png);
                return png;
            }
        }

        static Bitmap Paint(JsonElement picture, JsonElement fonts)
        {
            if (picture.TryGetProperty("path", out var path) && Sprite(path.GetString()) is Bitmap whole)
                using (whole)
                    return Solid(whole);
            if (!picture.TryGetProperty("size", out var size))
                return Black(64, 64);
            int w = size[0].GetInt32(), h = size[1].GetInt32(), k = Math.Max(1, 1024 / Math.Max(1, Math.Max(w, h)));                  // (a small one larger, to stay crisp)
            var aspect = picture.GetProperty("aspect");
            using (var on = Black(Math.Max(1, (int)Math.Round(w * aspect[0].GetDouble() * k)), Math.Max(1, (int)Math.Round(h * aspect[1].GetDouble() * k))))
            {
                using (var g = Graphics.FromImage(on))
                {
                    var back = picture.GetProperty("background");
                    g.Clear(Color.FromArgb(back[0].GetInt32(), back[1].GetInt32(), back[2].GetInt32()));
                    g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                    g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                    foreach (var d in picture.GetProperty("draw").EnumerateArray())
                        Draw(g, d.EnumerateArray().ToList(), k, fonts);
                }
                return Textures.Scaled(on, Math.Max(1, w * k), Math.Max(1, h * k));
            }
        }

        static void Draw(Graphics g, List<JsonElement> d, int k, JsonElement fonts)
        {
            float N(int i) => d[i].GetSingle() * k;
            Color C(int i) => Color.FromArgb(d[i][3].GetInt32(), d[i][0].GetInt32(), d[i][1].GetInt32(), d[i][2].GetInt32());
            switch (d[0].GetString())
            {
                case "clip":
                    g.SetClip(new RectangleF(N(1), N(2), N(3), N(4)));
                    break;
                case "unclip":
                    g.ResetClip();
                    break;
                case "sprite":
                    // where its middle is, half its size, and the way its right side points
                    if (N(4) <= 0 || N(5) <= 0)
                        break;
                    using (var sprite = Sprite(d[1].GetString()))
                        if (sprite != null)
                        {
                            var was = g.Transform;
                            g.TranslateTransform(N(2), N(3));
                            g.RotateTransform((float)(Math.Atan2(d[7].GetDouble(), d[6].GetDouble()) * 180 / Math.PI));
                            Put(g, sprite, new Rectangle(0, 0, sprite.Width, sprite.Height), new RectangleF(-N(4), -N(5), 2 * N(4), 2 * N(5)), C(8));
                            g.Transform = was;
                        }
                    break;
                case "text":
                    var font = fonts.GetProperty(d[1].GetString());
                    string file = font.GetProperty("path").GetString();
                    if (!s_fonts.TryGetValue(file, out var letters))
                        s_fonts[file] = letters = new Font(file);
                    var (tint, mask) = (C(7), font.GetProperty("mask"));
                    if (mask.ValueKind == JsonValueKind.Array)
                        tint = Color.FromArgb(tint.A, tint.R * mask[0].GetInt32() / 255, tint.G * mask[1].GetInt32() / 255, tint.B * mask[2].GetInt32() / 255);
                    letters.Draw(g, N(2), N(3), d[8].GetString(), d[4].GetDouble() * k, N(5), (MyRenderTextAlignmentEnum)d[6].GetInt32(), tint);
                    break;
            }
        }

        /// <summary>A part of a picture drawn over a place, in a tint.</summary>
        static void Put(Graphics g, Bitmap of, Rectangle part, RectangleF at, Color tint)
        {
            using (var how = new ImageAttributes())
            {
                how.SetColorMatrix(new ColorMatrix { Matrix00 = tint.R / 255f, Matrix11 = tint.G / 255f, Matrix22 = tint.B / 255f, Matrix33 = tint.A / 255f });
                how.SetWrapMode(WrapMode.TileFlipXY);
                g.DrawImage(of, new[] { at.Location, new PointF(at.Right, at.Top), new PointF(at.Left, at.Bottom) }, part, GraphicsUnit.Pixel, how);
            }
        }

        static Bitmap Sprite(string path) => Textures.Png(path, 1024) is string png ? new Bitmap(png) : null;

        static Bitmap Black(int width, int height)
        {
            var b = new Bitmap(width, height, PixelFormat.Format32bppArgb);
            using (var g = Graphics.FromImage(b))
                g.Clear(Color.Black);
            return b;
        }

        /// <summary>A material's texture without its alpha, which is its metalness.</summary>
        static Bitmap Solid(Bitmap of)
        {
            var b = new Bitmap(of.Width, of.Height, PixelFormat.Format32bppArgb);
            var all = new Rectangle(0, 0, of.Width, of.Height);
            var from = of.LockBits(all, ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
            var to = b.LockBits(all, ImageLockMode.WriteOnly, PixelFormat.Format32bppArgb);
            var row = new int[of.Width];
            for (int y = 0; y < of.Height; y++)
            {
                System.Runtime.InteropServices.Marshal.Copy(from.Scan0 + y * from.Stride, row, 0, row.Length);
                for (int x = 0; x < row.Length; x++)
                    row[x] |= unchecked((int)0xFF000000);
                System.Runtime.InteropServices.Marshal.Copy(row, 0, to.Scan0 + y * to.Stride, row.Length);
            }
            of.UnlockBits(from);
            b.UnlockBits(to);
            return b;
        }

        /// <summary>A font of the game's, laid out as the renderer does (MyRenderFont.DrawStringAligned).</summary>
        sealed class Font
        {
            const double Scale = 144.0 / 185;                      // (the renderer's, of every text)
            const float Down = 3.8333333f;

            readonly MyFont m_font;
            readonly Dictionary<int, Bitmap> m_pages;

            public Font(string file)
            {
                m_font = new MyFont(file);
                m_pages = m_font.BitmapInfoById.ToDictionary(p => p.Key, p => Textures.FileOf(Path.Combine(m_font.FontDirectory, p.Value.strFilename)) is string page ? Textures.Load(page, 4096) : null);
            }

            public void Draw(Graphics g, double x, double y, string text, double scale, double width, MyRenderTextAlignmentEnum align, Color tint)
            {
                scale *= Scale;
                double Start(int from) => align == MyRenderTextAlignmentEnum.Align_Left ? x : x + (width - Length(text, from, scale)) / (align == MyRenderTextAlignmentEnum.Align_Center ? 2 : 1);
                double at = Start(0);
                int line = 0;
                char last = '\0';
                for (int i = 0; i < text.Length; i++)
                {
                    char c = text[i];
                    if (c == '\n')
                    {
                        at = Start(i + 1);
                        line++;
                        continue;
                    }
                    if (!m_font.TryGetGlyphInfo(c, out var glyph))
                        continue;
                    at += (m_font.CalcKern(last, c) + glyph.pxLeftSideBearing) * scale;
                    last = c;
                    if (glyph.pxWidth > 0 && glyph.pxHeight > 0 && m_pages[glyph.nBitmapID] is Bitmap page)
                        Put(g, page, new Rectangle(glyph.pxLocX, glyph.pxLocY, glyph.pxWidth, glyph.pxHeight),
                            new RectangleF((float)at, (float)(y + (glyph.pxLeftSideBearing + glyph.pxHeightOffset + Down + line * m_font.LineHeight) * scale), (float)(glyph.pxWidth * scale), (float)(glyph.pxHeight * scale)),
                            c >= '\ue030' && c <= '\ue032' ? Color.FromArgb(tint.A, Color.White) : tint);            // (the controller's coloured buttons)
                    at += (glyph.pxAdvanceWidth - glyph.pxLeftSideBearing + (i < text.Length - 1 ? m_font.Spacing : 0)) * scale;
                }
            }

            double Length(string text, int from, double scale)
            {
                double sum = 0;
                int i = from;
                for (; i < text.Length && text[i] != '\n'; i++)
                    sum += m_font.ComputeScaledAdvanceWithKern(text[i], '\0', scale);
                return sum + Math.Max(0, i - from - (i == text.Length ? 1 : 0)) * m_font.Spacing * scale;
            }
        }
    }
}
