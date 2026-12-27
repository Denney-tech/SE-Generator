using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Management;
using System.Net;
using System.Net.Sockets;
using System.Text.RegularExpressions;
using System.Threading;

namespace SEGenerator.Serving
{
    /// <summary>
    /// A picture of a design as the viewer shows it: its page, opened by a browser that shows no window (Edge or Chrome), on a server of its own.
    /// The browser draws on the processor unless told otherwise: slower, and the same on every computer.
    /// </summary>
    sealed class Shot
    {
        const int Extra = 160;                  // the browser's page is this much shorter than its window at most; cropped after
        const int Patience = 600000;            // ms for a picture

        static readonly string[] Sides = { "front", "back", "left", "right", "top", "bottom" };

        string m_source, m_file, m_view = "", m_zoom = "1", m_detail = "0", m_textures = "512";
        Size m_size = new Size(1600, 1000);
        bool m_isInSpace, m_showsRooms, m_onGpu;

        /// <summary>SEGenerator shot [options] SOURCE FILE.png</summary>
        public static int Run(List<string> args)
        {
            var shot = new Shot();
            var left = new List<string>();
            for (int i = 0; i < args.Count; i++)
            {
                string Next(string pattern, string takes) => ++i < args.Count && Regex.IsMatch(args[i], "^(" + pattern + ")$") ? args[i] : throw new UserError(args[i - 1] + " takes " + takes);
                switch (args[i])
                {
                    case "--zoom": shot.m_zoom = Next(@"(?=.*[1-9])(\d+\.?\d*|\.\d+)", "a number above 0"); break;
                    case "--detail": shot.m_detail = Next("[023]", "0 (full), 2 or 3 (least)"); break;
                    case "--tex": shot.m_textures = Next(@"\d{1,4}", "the textures' size (0: none)"); break;
                    case "--view": shot.m_view = Next("(" + string.Join("|", Sides) + ")(-(" + string.Join("|", Sides) + "))*", "sides to look from, like back-left-top"); break;
                    case "--size":
                        var size = Next(@"[1-9]\d{2,3}x[1-9]\d{2,3}", "WIDTHxHEIGHT, of 100 to 9999 each").Split('x').Select(n => int.Parse(n, CultureInfo.InvariantCulture)).ToList();
                        shot.m_size = new Size(size[0], size[1]);
                        break;
                    case "--space": shot.m_isInSpace = true; break;
                    case "--rooms": shot.m_showsRooms = true; break;
                    case "--gpu": shot.m_onGpu = true; break;
                    default: left.Add(args[i]); break;
                }
            }
            if (left.Count != 2 || left.Any(a => a.StartsWith("--")) || !left[1].EndsWith(".png", StringComparison.OrdinalIgnoreCase))
                throw new UserError("shot takes [--view SIDES] [--zoom Z] [--size WxH] [--space] [--detail 0|2|3] [--tex N] [--rooms] [--gpu] SOURCE FILE.png");
            (shot.m_source, shot.m_file) = (left[0], Path.GetFullPath(left[1]));
            string browser = Browser();
            return Server.Run(FreePort(), false, null, false, (server, page) =>
            {
                server.InGame(() => Sources.Read(shot.m_source));       // (one that can't be read is told of here, not in a picture)
                shot.Take(browser, page);
                Console.WriteLine("written to " + shot.m_file);
            });
        }

        static string Browser()
        {
            string named = Environment.GetEnvironmentVariable("SE_GEN_BROWSER");
            var programs = new[] { Environment.SpecialFolder.ProgramFilesX86, Environment.SpecialFolder.ProgramFiles, Environment.SpecialFolder.LocalApplicationData }.Select(Environment.GetFolderPath).ToList();
            return new[] { named }.Concat(new[] { @"Microsoft\Edge\Application\msedge.exe", @"Google\Chrome\Application\chrome.exe" }.SelectMany(b => programs.Select(p => Path.Combine(p, b))))
                .FirstOrDefault(b => !string.IsNullOrEmpty(b) && File.Exists(b)) ?? throw new UserError("no Edge or Chrome was found to draw with (SE_GEN_BROWSER can name one)");
        }

        static int FreePort()
        {
            var listener = new TcpListener(IPAddress.Loopback, 0);
            listener.Start();
            int port = ((IPEndPoint)listener.LocalEndpoint).Port;
            listener.Stop();
            return port;
        }

        void Take(string browser, string page)
        {
            string profile = Path.Combine(Path.GetTempPath(), "se-generator-shot-" + Guid.NewGuid().ToString("N")), raw = Path.Combine(profile, "shot.png");
            string link = page + "?src=" + Uri.EscapeDataString(m_source) + "&ui=0&frame=0&rooms=" + (m_showsRooms ? 1 : 0) + "&zoom=" + m_zoom + "&surround=" + (m_isInSpace ? "space" : "studio")
                + "&detail=" + m_detail + "&tex=" + m_textures + (m_view == "" ? "" : "&view=" + m_view);
            Directory.CreateDirectory(profile);
            try
            {
                var options = new List<string> { "--headless=new", "--no-first-run", "--hide-scrollbars", "\"--user-data-dir=" + profile + "\"",
                    "--window-size=" + m_size.Width + "," + (m_size.Height + Extra), "--virtual-time-budget=90000", "\"--screenshot=" + raw + "\"" };
                if (!m_onGpu)
                    options.AddRange(new[] { "--use-angle=swiftshader", "--enable-unsafe-swiftshader" });
                using (Process.Start(new ProcessStartInfo(browser, string.Join(" ", options) + " \"" + link + "\"") { UseShellExecute = false, CreateNoWindow = true, RedirectStandardError = false }))
                    Wait(raw);
                Crop(raw);
            }
            finally
            {
                Close(profile);
            }
        }

        /// <summary>Waits until the browser has written the picture whole.</summary>
        static void Wait(string raw)
        {
            var clock = Stopwatch.StartNew();
            for (long had = -1; ; Thread.Sleep(500))
            {
                long size = File.Exists(raw) ? new FileInfo(raw).Length : 0;
                if (size > 0 && size == had)
                    return;
                had = size;
                if (clock.ElapsedMilliseconds > Patience)
                    throw new UserError("no picture after " + Patience / 60000 + " minutes: --detail 3 or --gpu draws faster");
            }
        }

        void Crop(string raw)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(m_file));
            using (var all = new Bitmap(raw))
            using (var part = all.Clone(new Rectangle(0, 0, Math.Min(m_size.Width, all.Width), Math.Min(m_size.Height, all.Height)), all.PixelFormat))
                Textures.Save(part, m_file);
        }

        /// <summary>Ends every process of the browser's that names its profile's folder (some outlive the one that began them), and takes the folder away.</summary>
        static void Close(string profile)
        {
            string name = Path.GetFileName(profile);
            for (int turn = 0; turn < 20; turn++)
            {
                int found = 0;
                using (var all = new ManagementObjectSearcher("SELECT ProcessId FROM Win32_Process WHERE CommandLine LIKE '%" + name + "%'"))
                using (var rows = all.Get())
                    foreach (ManagementObject row in rows)
                        try
                        {
                            found++;
                            using (var one = Process.GetProcessById((int)(uint)row["ProcessId"]))
                                one.Kill();
                        }
                        catch (Exception e) when (e is ArgumentException || e is InvalidOperationException || e is System.ComponentModel.Win32Exception)
                        {
                            // (it ended by itself)
                        }
                try
                {
                    if (found == 0)
                    {
                        Directory.Delete(profile, true);
                        return;
                    }
                }
                catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
                {
                    // (Windows still holds a file of one that ended)
                }
                Thread.Sleep(250);
            }
            Console.Error.WriteLine("the browser's folder is left: " + profile);
        }
    }
}
