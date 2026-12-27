using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading;

namespace SEGenerator.Serving
{
    /// <summary>
    /// One state for every page open on the server and for the command line (serve --shared-instance); else each page keeps its own. It's a few sections,
    /// each replaced whole by whoever changes it: design, view, build, live, result, and busy while a build runs. A page posts a section when its user
    /// changes something in it, and applies those the others post. Kept in shared.json, with the port, so that it outlives the server and the command
    /// line finds it.
    /// </summary>
    static class Shared
    {
        public static readonly string File = Path.Combine(Builder.Folder, "shared.json");
        static readonly string[] Names = { "design", "view", "build", "live", "result", "busy" };
        static readonly TimeSpan Held = TimeSpan.FromSeconds(20);           // a page's question for changes waits this long for one
        static readonly TimeSpan Stale = TimeSpan.FromMinutes(15);          // a build that hasn't been heard of for this long is dead
        const int Tries = 5, TriedAfter = 50;                              // ms
        const int SavedAfter = 500;                                         // ms: a moving camera posts often

        sealed class Section
        {
            public long rev { get; set; }
            public string by { get; set; }
            public JsonElement data { get; set; }
        }

        static readonly object s_lock = new object();
        static readonly Dictionary<string, Section> s_sections = new Dictionary<string, Section>();
        static long s_rev;
        static int s_port;
        static Timer s_save;

        public static bool IsOn { get; private set; }

        public static void Add(Server server) => server.On("/api/shared", a =>
        {
            if (!IsOn)
                return Answer.Json(new { shared = false });
            if (!a.IsPost)
                return Answer.Json(Since(long.TryParse(a["rev"], out long rev) ? rev : -1, a["wait"] == "1"));
            if (a.Field("alive").ValueKind == JsonValueKind.True)
                Renew(a.Text("client"));
            var bases = a.Field("bases");
            var refused = Put(a.Text("client"), a.Field("sections"), n => bases.ValueKind == JsonValueKind.Object && bases.TryGetProperty(n, out var b) && b.TryGetInt64(out long seen) ? seen : (long?)null, out long now, a.Field("claim") is var claim && claim.ValueKind == JsonValueKind.Number ? claim.GetInt64() : (long?)null);
            return Answer.Json(new { shared = true, rev = now, refused });
        });

        /// <summary>Shares from now on, what was shared last to begin with.</summary>
        public static void Start(int port)
        {
            (IsOn, s_port) = (true, port);
            if (Read(File) is JsonElement old && old.TryGetProperty("sections", out var sections) && sections.ValueKind == JsonValueKind.Object)
            {
                s_rev = old.TryGetProperty("rev", out var rev) && rev.TryGetInt64(out long r) ? r : 0;
                foreach (var s in sections.EnumerateObject().Where(s => Names.Contains(s.Name)))
                    s_sections[s.Name] = JsonSerializer.Deserialize<Section>(s.Value.GetRawText());
            }
            Put("server", JsonSerializer.SerializeToElement(new { busy = Busy(null, null) }), n => null, out _);                              // (a build the last server left running)
            Save();
        }

        internal static JsonElement? Read(string file)
        {
            for (int i = 0; i < Tries; i++)
                try
                {
                    using (var bytes = new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                    using (var json = JsonDocument.Parse(bytes))
                        return json.RootElement.ValueKind == JsonValueKind.Object ? json.RootElement.Clone() : (JsonElement?)null;
                }
                catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
                {
                    if (e is DirectoryNotFoundException || e is FileNotFoundException && i > 0)
                        return null;
                    Thread.Sleep(TriedAfter);                               // (it's being written)
                }
                catch (JsonException)
                {
                    return null;
                }
            return null;
        }

        static void Save()
        {
            try
            {
                lock (File)                                                 // (taken and written in one turn, so the newest is written last)
                {
                    byte[] body;
                    lock (s_lock)
                    {
                        s_save?.Dispose();
                        s_save = null;
                        body = Answer.Bytes(new { port = s_port, rev = s_rev, sections = s_sections });
                    }
                    Paths.Write(File, body);
                }
            }
            catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
            {
                lock (s_lock)                                               // (someone reads it)
                    s_save = s_save ?? new Timer(x => Save(), null, SavedAfter, Timeout.Infinite);
            }
        }

        /// <summary>Replaces sections. One that someone else has changed since the sender saw it stays: they take the newer one. Those are returned.</summary>
        /// <param name="seen">The revision of a section the sender saw last, or null.</param>
        /// <param name="claim">The mark of the build it comes of: nothing of one that another has taken over from is shown. Below 0 for a build without one: nothing of it is shown while another runs.</param>
        static List<string> Put(string client, JsonElement sections, Func<string, long?> seen, out long rev, long? claim = null)
        {
            var refused = new List<string>();
            lock (s_lock)
            {
                bool isTaken = claim != null && s_sections.TryGetValue("busy", out var busy) && busy.by != client && (claim < 0 ? Told(busy.data) != null : busy.rev > claim);
                foreach (var s in sections.ValueKind == JsonValueKind.Object ? sections.EnumerateObject().Where(s => Names.Contains(s.Name)).ToList() : new List<JsonProperty>())
                    if (isTaken || s_sections.TryGetValue(s.Name, out var now) && now.by != client && now.rev > seen(s.Name))
                        refused.Add(s.Name);
                    else
                        s_sections[s.Name] = new Section { rev = ++s_rev, by = client == "" ? "?" : client, data = s.Value.Clone() };
                Monitor.PulseAll(s_lock);
                s_save = s_save ?? new Timer(x => Save(), null, SavedAfter, Timeout.Infinite);
                rev = s_rev;
            }
            return refused;
        }

        /// <summary>The sections changed since a revision; all of them where it's none of this server's.</summary>
        static object Since(long rev, bool waits)
        {
            lock (s_lock)
            {
                if (waits && rev == s_rev)
                    Monitor.Wait(s_lock, Held);
                return new { shared = true, rev = s_rev, sections = s_sections.Where(s => rev > s_rev || s.Value.rev > rev).ToDictionary(s => s.Key, s => s.Value) };
            }
        }

        internal static long Now => DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();

        /// <summary>How often a build that runs says so.</summary>
        internal static readonly TimeSpan Renewed = TimeSpan.FromMinutes(1);
        static Timer s_alive;

        /// <summary>A client's build is running still: its mark holds, however long it takes.</summary>
        static void Renew(string client)
        {
            lock (s_lock)
                if (s_sections.TryGetValue("busy", out var busy) && busy.by == client && busy.data.ValueKind == JsonValueKind.Object && busy.data.TryGetProperty("on", out var on) && on.ValueKind == JsonValueKind.True)
                {
                    var data = System.Text.Json.Nodes.JsonNode.Parse(busy.data.GetRawText()).AsObject();
                    data["heard"] = Now;
                    (busy.data, busy.rev) = (JsonSerializer.SerializeToElement(data), ++s_rev);
                    Monitor.PulseAll(s_lock);                               // (the pages hear of it too)
                    s_save = s_save ?? new Timer(x => Save(), null, SavedAfter, Timeout.Infinite);
                }
        }

        /// <summary>Marks a page's build as running unless another is. What to say of that one, or null.</summary>
        /// <param name="claim">What gives the mark back.</param>
        public static string Claim(string source, out long claim)
        {
            claim = 0;
            lock (s_lock)
            {
                if (Running() is string busy)
                    return busy;
                if (IsOn)
                    Put("server", JsonSerializer.SerializeToElement(new { busy = Busy(source, "a page") }), n => null, out claim);
                s_alive = new Timer(x => Renew("server"), null, Renewed, Renewed);
                return null;
            }
        }

        /// <summary>Takes a page's mark away, where it's there still: one that's stale may have been taken over.</summary>
        public static void Release(long claim)
        {
            s_alive?.Dispose();
            if (IsOn)
                Put("server", JsonSerializer.SerializeToElement(new { busy = Busy(null, null) }), n => claim, out _);
        }

        internal static object Busy(string source, string from) => source == null ? new { on = false } : (object)new { on = true, src = source, from, since = Now };

        /// <summary>What to say of a build that's running, by the command line for one; or null.</summary>
        public static string Running()
        {
            lock (s_lock)
                return IsOn && s_sections.TryGetValue("busy", out var busy) ? Told(busy.data) : null;
        }

        internal static string Told(JsonElement busy)
        {
            if (busy.ValueKind != JsonValueKind.Object || !busy.TryGetProperty("on", out var on) || on.ValueKind != JsonValueKind.True)
                return null;
            TimeSpan Since(string field) => TimeSpan.FromMilliseconds(Now - (busy.TryGetProperty(field, out var s) && s.TryGetInt64(out long ms) ? ms : 0));
            var since = Since("since");
            return since > Stale && Since("heard") > Stale ? null : "a build is already running (started from " + (busy.TryGetProperty("from", out var from) ? from.ToString() : "elsewhere") + ", " + Math.Max(0, (int)since.TotalSeconds) + " s ago): wait for it to finish";
        }
    }
}
