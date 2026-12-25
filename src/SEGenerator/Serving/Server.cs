using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;

namespace SEGenerator.Serving
{
    /// <summary>What's sent back for a request.</summary>
    public sealed class Answer
    {
        public byte[] Body = new byte[0];
        /// <summary>A file sent as it is, instead of a body.</summary>
        public string File;
        public string Type = "application/json";
        public int Status = 200;
        /// <summary>The name to save it under, or null: it's shown.</summary>
        public string SaveAs;
        /// <summary>The browser may keep it for a day.</summary>
        public bool Keeps;

        static readonly JsonSerializerOptions Options = new JsonSerializerOptions
        {
            Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
            NumberHandling = System.Text.Json.Serialization.JsonNumberHandling.AllowNamedFloatingPointLiterals,
        };

        public static byte[] Bytes(object said) => JsonSerializer.SerializeToUtf8Bytes(said, Options);
        public static Answer Json(object said, int status = 200) => new Answer { Body = Bytes(said), Status = status };
        public static Answer Error(string why, int status = 400) => Json(new { error = why }, status);
        public static readonly Answer None = Error("there is no such thing", 404);
    }

    /// <summary>A request's parts.</summary>
    public sealed class Asked
    {
        readonly HttpListenerRequest m_request;
        JsonElement? m_json;

        public Asked(HttpListenerRequest request) => m_request = request;

        public bool IsPost => m_request.HttpMethod == "POST";
        public string this[string name] => m_request.QueryString[name] ?? "";
        public int Number(string name, int otherwise) => int.TryParse(this[name], out int n) ? n : otherwise;
        public string Source => this["src"] != "" ? this["src"] : throw new UserError("no source is named (src)");
        public Stream Body => m_request.InputStream;
        public string ContentType => m_request.ContentType ?? "";

        /// <summary>What was posted.</summary>
        public JsonElement Json
        {
            get
            {
                if (m_json == null)
                    try
                    {
                        using (var doc = JsonDocument.Parse(m_request.InputStream))
                            m_json = doc.RootElement.Clone();
                    }
                    catch (JsonException e)
                    {
                        throw new UserError("what was posted isn't JSON: " + e.Message);
                    }
                return m_json.Value;
            }
        }

        /// <summary>A field of what was posted: undefined where there's none.</summary>
        public JsonElement Field(string field) => Json.ValueKind == JsonValueKind.Object && Json.TryGetProperty(field, out var v) ? v : default;
        public string Text(string field) => Field(field) is var v && v.ValueKind == JsonValueKind.String ? v.GetString() : "";
        public bool Flag(string field) => Field(field).ValueKind == JsonValueKind.True;
    }

    /// <summary>
    /// The viewer's page and what it asks for, on this computer only unless told otherwise: there is no sign-in, and whoever reaches it can load files, build and edit. The game holds one set of mods and one scene
    /// at a time, so everything asked of it waits its turn on the thread that brought it up; files and pictures don't.
    /// </summary>
    public sealed class Server
    {
        const int Refused = 5;                                     // (Windows' access denied)

        readonly int m_port;
        readonly BlockingCollection<Action> m_turns = new BlockingCollection<Action>();
        readonly Dictionary<string, Func<Asked, Answer>> m_answers = new Dictionary<string, Func<Asked, Answer>>();
        readonly HashSet<string> m_inGame = new HashSet<string>();
        readonly string m_web = Path.Combine(Paths.Root, "generator", "web");

        Server(int port)
        {
            m_port = port;
            Views.Add(this);
            Lists.Add(this);
            Owner.Add(this);
            Builder.Add(this);
            Panel.Add(this);
            BuildMode.Add(this);
            Tuning.Add(this);
            Shared.Add(this);
        }

        /// <summary>What a path is answered with. inGame: it asks the game something.</summary>
        internal void On(string path, Func<Asked, Answer> answer, bool inGame = false)
        {
            m_answers[path] = answer;
            if (inGame)
                m_inGame.Add(path);
        }

        /// <summary>Serves until the process ends.</summary>
        /// <param name="host">Who may ask: this computer alone (null), or whoever reaches it at an address of its (0.0.0.0: any).</param>
        /// <param name="shares">Its pages show one thing (Shared).</param>
        /// <param name="during">What it's up for, given the server and the page's address: it serves until that's done, not until the process ends.</param>
        public static int Run(int port, bool open, string host, bool shares, Action<Server, string> during = null)
        {
            var server = new Server(port);
            var listener = new HttpListener();
            var hosts = host == null ? new[] { "127.0.0.1", "localhost" } : host == "0.0.0.0" ? new[] { "+" } : new[] { "127.0.0.1", "localhost", host };
            foreach (string name in hosts)
                listener.Prefixes.Add("http://" + name + ":" + port + "/");
            try
            {
                listener.Start();
            }
            catch (HttpListenerException e) when (host != null && e.ErrorCode == Refused)
            {
                throw new UserError("Windows lets a program answer other computers once an administrator has allowed it: netsh http add urlacl url=http://" + hosts.Last() + ":" + port + "/ user=\"" + Environment.UserDomainName + "\\" + Environment.UserName + "\" (and its firewall must let port " + port + " in)");
            }
            catch (HttpListenerException e)
            {
                throw new UserError("port " + port + " can't be served on (an earlier viewer's?): " + e.Message + "; --port N takes another");
            }
            if (shares)
                Shared.Start(port);
            new Thread(() => server.Listen(listener)) { IsBackground = true, Name = "requests" }.Start();
            string page = "http://127.0.0.1:" + port + "/";
            if (during == null)
                Console.WriteLine("the viewer is at " + page);
            if (open)
                Process.Start(page);
            Game.Use(new string[0]);                           // (up before the first design is asked for)
            var done = during == null ? null : Task.Factory.StartNew(() =>
            {
                try
                {
                    during(server, page);
                }
                finally
                {
                    server.m_turns.CompleteAdding();
                }
            }, TaskCreationOptions.LongRunning);
            foreach (var turn in server.m_turns.GetConsumingEnumerable())
                turn();
            done?.GetAwaiter().GetResult();
            return 0;
        }

        void Listen(HttpListener listener)
        {
            while (true)
            {
                var context = listener.GetContext();
                Task.Factory.StartNew(() => Serve(context), TaskCreationOptions.LongRunning);        // (one may wait long for the game)
            }
        }

        void Serve(HttpListenerContext context)
        {
            string path = context.Request.Url.AbsolutePath;
            Answer answer;
            try
            {
                answer = Of(path, context.Request);
            }
            catch (UserError e)
            {
                answer = Answer.Error(e.Message);
            }
            catch (Exception e)
            {
                Console.Error.WriteLine("{0}: {1}", path, e);
                answer = Answer.Error("the generator failed: " + e.GetType().Name + ": " + e.Message + " (the server's console has the trace)", 500);
            }
            try
            {
                Send(context, answer);
            }
            catch (Exception e) when (e is HttpListenerException || e is IOException || e is ObjectDisposedException)
            {
                // (the page went away)
            }
        }

        Answer Of(string path, HttpListenerRequest request)
        {
            // another site's page may not make this one do anything
            if (request.HttpMethod != "GET" && request.HttpMethod != "HEAD" && request.Headers["Origin"] is string from && from != "http://" + request.UserHostName)
                return Answer.Error("asked from another site", 403);
            var asked = new Asked(request);
            if (m_answers.TryGetValue(path, out var answer))
                return m_inGame.Contains(path) ? InGame(() => answer(asked)) : answer(asked);
            return path.StartsWith("/api/") ? Answer.None : Page(path);
        }

        /// <summary>Does something on the game's thread once what was asked before is done, and waits for it.</summary>
        internal T InGame<T>(Func<T> what)
        {
            var done = new TaskCompletionSource<T>();
            m_turns.Add(() =>
            {
                try
                {
                    done.SetResult(what());
                }
                catch (Exception e)
                {
                    done.SetException(e);
                }
            });
            return done.Task.GetAwaiter().GetResult();
        }

        static readonly Dictionary<string, string> Types = new Dictionary<string, string>
        {
            [".html"] = "text/html; charset=utf-8", [".js"] = "text/javascript; charset=utf-8", [".css"] = "text/css; charset=utf-8", [".png"] = "image/png", [".svg"] = "image/svg+xml",
        };

        Answer Page(string path)
        {
            string file = Path.GetFullPath(Path.Combine(m_web, path == "/" ? "index.html" : Uri.UnescapeDataString(path.TrimStart('/')).Replace('/', '\\')));
            if (!file.StartsWith(m_web + "\\", StringComparison.OrdinalIgnoreCase) || !File.Exists(file))
                return Answer.None;
            return new Answer { File = file, Type = Types.TryGetValue(Path.GetExtension(file).ToLowerInvariant(), out string type) ? type : "application/octet-stream" };
        }

        static void Send(HttpListenerContext context, Answer answer)
        {
            var to = context.Response;
            to.StatusCode = answer.Status;
            to.ContentType = answer.Type;
            to.Headers["Cache-Control"] = answer.Keeps ? "max-age=86400" : "no-cache";
            if (answer.SaveAs != null)
                to.Headers["Content-Disposition"] = "attachment; filename*=UTF-8''" + Uri.EscapeDataString(answer.SaveAs);
            using (to)
            using (var body = answer.File != null ? (Stream)new FileStream(answer.File, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete) : new MemoryStream(answer.Body))
            {
                to.ContentLength64 = body.Length;
                if (context.Request.HttpMethod != "HEAD")
                    body.CopyTo(to.OutputStream);
            }
        }
    }
}
