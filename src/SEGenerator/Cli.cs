using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using SEGenerator.Building;
using SEGenerator.Editing;
using VRageMath;

namespace SEGenerator
{
    public static class Cli
    {
        const string Usage = "usage:\n"
            + "  SEGenerator model SOURCE...               a design's grids, blocks and mods, in brief\n"
            + "  SEGenerator model --out DIR SOURCE...     ... every block as read, one JSON file a design (the port's comparisons)\n"
            + "  SEGenerator analyse [--walk] [--stats] [--uses] [--out DIR] SOURCE... what the analysis makes of a design; the walk, the statistics and the rooms' uses on asking\n"
            + "                                            (one JSON file a design in DIR, written anew each run: ask for all of it at once)\n"
            + "  SEGenerator reproduce --out DIR [--target [grid:G:]NAME=SPEC] [--stage [grid:G:]STAGE=FIDELITY] [--no-symmetry] [--most]\n"
            + "                        [--stretch AT:CELLS[:moulded][:cut=notched|flat][:floor=fill|copy][:runs=carry|profile][:interior=void|fill][:axis=x+][:mirror=both|one]]\n"
            + "                        [--decks N] [--cockpit CELLS] [--fair] [--grow FLOOR[:SIDE[:auto|mirror|none[:spare|match[:ZONE[:bolted|hull|plain]]]]]]\n"
            + "                        [--airlock-automation interlock|cycle|none] [--airlock-tank] [--crew [grid:G=]N[:TIER]] [--passengers [grid:G=]N[:TIER]] [--ships N] [--remove-ship GRID] [--ship-name GRID=NAME]\n"
            + "                        [--layout sort|KIND=DECK|KIND=any] [--edits FILE[:after=stretch|bulge|cockpit|decks|build]] [--seed N] [--keep accel+power+storage+h2+solar] [--machinery-rooms dead|walls|hidden|both] [--machinery-hosts ROOM,ROOM]\n"
            + "                        [--fidelity F] [--dlcs all|none|owned|NAME,NAME] [--style LOOK|LAYER:NAME=LOOK]\n"
            + "                        [--bank [grid:G:]WAY[.TYPE][:shape=keep|linear|rect|square|cluster|ring][:split=type|none][:max=N][:mirror=yes|no]\n"
            + "                        [:size=WxH[:grow=out|in|up|down][:beside=TYPE@out|in|up|down]][:odd=down|up|single][:cover[=cubes]]] [--thrust-fill [grid:G:]WAY=TYPE[+TYPE]]\n"
            + "                        [--upgrades refineries|assemblers|all=productivity|effectiveness|energy[:SHARE][+...]]\n"
            + "                        [--vents every|min=CELLS|main|none] [--airlock-vents each|none] [--conveyor-networks keep|join]\n"
            + "                        [--sun solar|oxygen|algae|all[:on=PLACE+not-PLACE][:only=SURFACE+SURFACE][:point=out|along][:edges=take|keep]] [--sun-zone NAME=WEIGHT] [--sun-wings CELLS[:square|angled|stepped]]\n"
            + "                        [--conveyor-pieces source|junction|reinforced | hull|inside|outside|room=source|junction|reinforced|industrial]\n"
            + "                        [--symmetry rooms|sun|thrust|machinery|mounts=mirror|none] [--mirror x|y|z=on|off[@PLANE] (across an axis other than left-right: sun blocks)] [--conveyor-outside never|avoid|allow]\n"
            + "                        [--ceiling global|ZONE=CELLS|source] [--mix TARGET=TYPE/SUBTYPE+TYPE/SUBTYPE] [--replace KIND=TYPE/SUBTYPE] [--production-rows SIDE.KIND=A..B] [--mess tables=N|desks=N|windows=yes|no|window=TYPE/SUBTYPE] [--relocate TARGET] [--irrigation hidden|visible]\n"
            + "                        [--access LAYER:NAME=RULE] [--visibility LAYER:NAME=RULE] [--chain] SOURCE...|--from-chain CHAIN[:N]\n"
            + "                                            builds a design again, one folder a design: as it is, checked against it, or brought to targets\n"
            + "                                            (cargo=x1.5, accel.forward=+20%, thrusters.up.ion=+2, turrets=+2, power==12; --most takes what fits of one that can't be met;\n"
            + "                                            machines stand against the walls of engineering rooms, holds and the like, or behind false ones, where the hull has no dead space;\n"
            + "                                            what's added is on the walk or seen as the rules say: type:Assembler=pathable:1/hidden, style:dlc=visible!, global=any;\n"
            + "                                            blocks come in a DLC's look, base, mod:NAME or their own, source, where --fidelity or their --stage is below 0.95;\n"
            + "                                            machines move below 0.7, all of them at 0.5, anywhere in the hull below that: --stage placement=0.6, another --seed, other places);\n"
            + "                                            --chain begins a chain of builds, --from-chain builds the next from one of its generations; one design alone is shown in the shared pages\n"
            + "  SEGenerator edit --out DIR EDITS SOURCE   changes a design by hand: EDITS is a file with a list of edits, as the viewer's build mode makes them\n"
            + "  SEGenerator check --out DIR SOURCE...     the building's own test on a design: its flames, its mirrored blocks, blocks taken out and put back\n"
            + "  SEGenerator compare SOURCE BUILD          what a blueprint has otherwise than its source\n"
            + "  SEGenerator validate [--apply DIR] BASE EDITED  an edited design against the one it was made from: its air, conveyors and ways, and what repairs them\n"
            + "  SEGenerator serve [--port N] [--open] [--shared-instance] [--host ADDRESS]\n"
            + "                                            the viewer, in a browser on this computer (port 8765 unless told otherwise); its pages show one thing; or for other\n"
            + "                                            computers too, where there's no sign-in (0.0.0.0: any that reach this one)\n"
            + "  SEGenerator shot [--view SIDES] [--zoom Z] [--size WxH] [--space] [--detail 0|2|3] [--tex N] [--rooms] [--gpu] SOURCE FILE.png\n"
            + "                                            a picture of a design as the viewer shows it, from its back, right and top or the sides named (front-left-bottom)\n"
            + "  SEGenerator shared [show SOURCE [--room N]] [--json] [--settings FILE] [--copy DIR] [--clear-busy]\n"
            + "                                            what the shared pages show, something else to show, and what's there to keep\n"
            + "  SEGenerator replay [FILE]                 the page's last build again, or one from its exported settings\n"
            + "  SEGenerator correct SOURCE [room N LABEL|room N --clear]  what you say of a design's analysis\n"
            + "  SEGenerator tune [--apply NAME=VALUE|--reset [NAME]]  the thresholds that part one use of a room from another, tried against what you said; or one set\n"
            + "  SEGenerator looks all|TYPE/SUBTYPE...     the other looks the game's blocks come in, by the DLC each needs\n"
            + "  SEGenerator families all|TYPE/SUBTYPE...  what the generator takes the game's blocks to be for (generator/data/blocks/families.json), with their themes\n"
            + "  SEGenerator gamedata [--check]            reads the game's own grids, its prefabs and those its worlds start with, so that they can be named (game:prefabs/NAME);\n"
            + "                                            or says whether an update of the game changed them\n"
            + "sources: corpus:ID, sample:ID, modded:ID, game:PREFAB, local:FOLDER, or a file or folder (FILE#NAME for one of several); or shared, what the shared pages show";

        // the options that take no value
        static readonly HashSet<string> s_alone = new HashSet<string>(Serving.Orders.Flags.Concat(new[] { "--walk", "--stats", "--uses", "--space", "--rooms", "--gpu", "--check" }));

        public static int Run(string[] args)
        {
            if (args.Length == 5 && args[0] == "edit" && args[1] == "--out")
                return ChangeByHand(args[2], args[3], args[4] == "shared" ? Serving.SharedPages.Shown() : args[4]);
            if (args.Length == 2 && args[0] == OwnedDlcs.Command)
                return OwnedDlcs.Answer(args[1]);
            if (args.Length > 0 && args[0] == "serve")
                return Serve(args.Skip(1).ToList());
            if (args.Length > 0 && args[0] == "shared")
                return Serving.SharedPages.Run(args.Skip(1).ToList());
            // (only where a source is taken: a folder, a file or a label may be named so)
            int upTo = args.Length == 0 || new[] { "replay", "tune", "looks", "families", "gamedata" }.Contains(args[0]) ? 0 : args[0] == "correct" ? 2 : args[0] == "shot" ? args.Length - 1 : args.Length;
            bool IsShared(int i) => i > 0 && i < upTo && args[i] == "shared" && (i == 1 || !args[i - 1].StartsWith("--") || s_alone.Contains(args[i - 1]));
            if (Enumerable.Range(0, args.Length).Any(IsShared))
            {
                string shown = Serving.SharedPages.Shown();
                Console.WriteLine("shared: " + shown);
                args = args.Select((a, i) => IsShared(i) ? shown : a).ToArray();
            }
            if (args.Length > 0 && args[0] == "gamedata")
                return GameGrids.Run(args.Skip(1).ToList());
            if (args.Length > 0 && args[0] == "shot")
                return Serving.Shot.Run(args.Skip(1).ToList());
            if (args.Length > 0 && args[0] == "replay")
                return Serving.Commands.Replay(args.Skip(1).ToList());
            if (args.Length > 0 && args[0] == "validate")
                return Serving.Commands.Validate(args.Skip(1).ToList());
            if (args.Length > 0 && args[0] == "tune")
                return Serving.Commands.Tune(args.Skip(1).ToList());
            if (args.Length > 0 && args[0] == "correct")
                return Serving.Commands.Correct(args.Skip(1).ToList());
            if (args.Length < 2 || args[0] != "model" && args[0] != "analyse" && args[0] != "reproduce" && args[0] != "check" && args[0] != "looks" && args[0] != "families" && (args[0] != "compare" || args.Length != 3))
            {
                Console.Error.WriteLine(Usage);
                return 2;
            }
            if (args[0] == "compare")
                return Compare(args);
            if (args[0] == "looks")
                return ListLooks(args.Skip(1).ToList());
            if (args[0] == "families")
                return ListFamilies(args.Skip(1).ToList());
            bool builds = args[0] == "reproduce" || args[0] == "check";
            bool walk = false, stats = false, uses = false;
            if (args[0] == "analyse")
                args = args.Where((a, i) => i > 0 && args[i - 1] == "--out" || !(a == "--walk" ? walk = true : a == "--stats" ? stats = true : a == "--uses" && (uses = true))).ToArray();     // (a folder may be named so)
            Request request = null;
            var asked = args.Skip(1).ToList();
            JsonObject chain = null;
            try
            {
                if (builds)
                    args = Asked(args, out request);
                if (request?.Chain != null)
                {
                    if (args[0] != "reproduce" || args.Length != (request.Chain == "" ? 4 : 3))
                        throw new UserError("a chain is of builds from one design: reproduce --chain --out DIR SOURCE, or reproduce --from-chain CHAIN[:N] --out DIR");
                    string from = args.Last();
                    (from, chain) = request.Chain == "" ? (from, Serving.Chains.Place(null, 0, Serving.SharedPages.Whole(from))) : Serving.Chains.From(request.Chain);
                    args = args.Take(3).Append(from).ToArray();
                }
            }
            catch (UserError e)
            {
                Console.Error.WriteLine(e.Message);
                return 2;
            }
            string outDir = args.Length > 1 && args[1] == "--out" && args.Length > 3 ? args[2] : null;
            if (args.Length < 2 || outDir == null && (args[1] == "--out" || builds))
            {
                Console.Error.WriteLine(Usage);
                return 2;
            }
            int bad = 0;
            if (outDir != null)
                Directory.CreateDirectory(outDir);
            var sources = args.Skip(outDir == null ? 1 : 3).ToList();
            var held = Hold(outDir == null ? new List<string>() : sources.Concat(sources.SelectMany(s => request?.Beside(s) ?? new List<string>())), request?.Hand.Select(h => h.File));
            foreach (var source in sources)
            {
                string to = outDir == null ? null : Path.Combine(outDir, FileName(source, args[0] == "analyse" ? ".analysis.json" : args[0] == "model" ? ".json" : args[0] == "check" ? ".check" : ""));
                try
                {
                    if (to != null)
                        Clear(to, builds);                                  // (a design that fails leaves no old file behind)
                    var t = Stopwatch.StartNew();
                    var m = Model.Read(source, request?.Beside(source));
                    if (builds)
                        HandWork.Mark(m);
                    Console.WriteLine("{0}: {1}, {2} grids, {3} blocks, {4} mods, {5} unknown, {6} ms", source, m.File.Name, m.Grids.Count, m.Blocks.Count(),
                        Game.Mods.Count, m.Unknown.Values.Sum(), t.ElapsedMilliseconds);
                    if (m.MissingMods.Count > 0)
                        Console.WriteLine("  mods not installed: " + string.Join(", ", m.MissingMods));
                    foreach (var f in m.Blocks.Where(b => b.Def?.Fault != null).GroupBy(b => b.Key))
                        Console.WriteLine("  {0}: the game couldn't place it alone ({1})", f.Key, f.First().Def.Fault);
                    if (args[0] == "reproduce")
                    {
                        if (!Build(m, request, to, build => sources.Count > 1 ? build() : Serving.Commands.Build(source, asked, chain, build)))
                            bad++;
                        continue;
                    }
                    if (args[0] == "check")
                    {
                        var wrong = Trial.Run(m, to, line => Console.WriteLine("  " + line));
                        foreach (var w in wrong.Take(20))
                            Console.Error.WriteLine("{0}: WRONG {1}", source, w);
                        bad += wrong.Count > 0 ? 1 : 0;
                        continue;
                    }
                    Design design = null;
                    if (args[0] == "analyse")
                    {
                        t.Restart();
                        design = new Design(m);
                        Console.WriteLine("  {0} forward, {1} up ({2}); {3} rooms, {4} sealed; {5} doors, {6} lifts; {7} x {8} x {9} cells; {10} ms", design.Frame.Forward, design.Frame.Up,
                            design.Frame.Signal, design.Air.Rooms.Count, design.Air.Rooms.Count(r => r.Sealed), design.Air.Doors.Count, design.Lifts.Count, design.Shell.Length,
                            design.Shell.Width, design.Shell.Height, t.ElapsedMilliseconds);
                    }
                    if (walk)
                    {
                        t.Restart();
                        Console.WriteLine("  walk: {0} cells from {1} starts, {2} of {3} blocks used in person, {4} ms", design.Walk.Reached.Count, design.Walk.Starts,
                            design.Walk.Uses.Count(u => !double.IsInfinity(u.Value)), design.Walk.Uses.Count, t.ElapsedMilliseconds);
                    }
                    if (stats)
                    {
                        t.Restart();
                        var s = design.Stats;
                        Console.WriteLine("  stats: {0:0} t, {1:0} m3, {2:0.0} MW from producers, idle {3:0.00} MW, {4} ms", s.Mass / 1000, s.Inventory, s.Power.Sustained, s.Power.Idle.Total, t.ElapsedMilliseconds);
                    }
                    if (uses)
                    {
                        t.Restart();
                        Console.WriteLine("  uses: {0}, {1} ms", string.Join(", ", design.Uses.Areas.GroupBy(a => a.Label).OrderByDescending(a => a.Count()).Select(a => a.Count() + " " + a.Key)), t.ElapsedMilliseconds);
                    }
                    if (to != null)
                        File.WriteAllText(to, design == null ? Json(m) : Json(design, walk, stats, uses));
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
            held.ForEach(h => h.Dispose());
            return bad == 0 ? 0 : 1;
        }

        static int Serve(List<string> args)
        {
            int port = 8765, at = args.IndexOf("--port");
            bool isPort = at < 0 || at + 1 < args.Count && int.TryParse(args[at + 1], NumberStyles.None, CultureInfo.InvariantCulture, out port) && port > 0 && port < 65536;
            if (at >= 0 && isPort)
                args.RemoveRange(at, 2);
            string host = null;
            int on = args.IndexOf("--host");
            if (on >= 0 && on + 1 < args.Count)
            {
                host = args[on + 1] == "127.0.0.1" || args[on + 1] == "localhost" ? null : args[on + 1];
                args.RemoveRange(on, 2);
            }
            bool opens = args.Remove("--open"), shares = args.Remove("--shared-instance");
            if (isPort && args.Count == 0)
                return Serving.Server.Run(port, opens, host, shares);
            Console.Error.WriteLine(Usage);
            return 2;
        }

        /// <summary>Opens the files the sources are read from, so that nothing can delete or write over them, by whatever link or name, until they're closed. One that
        /// can't be opened is left to be told of when its turn comes.</summary>
        /// <param name="files">Others it's read from, such as lists of edits.</param>
        internal static List<IDisposable> Hold(IEnumerable<string> sources, IEnumerable<string> files = null)
        {
            var held = new List<IDisposable>();
            foreach (string file in files ?? new string[0])
                try
                {
                    held.Add(new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.Read));
                }
                catch (Exception e) when (e is IOException || e is UnauthorizedAccessException || e is ArgumentException || e is NotSupportedException)
                {
                }
            foreach (string source in sources)
                try
                {
                    string file = BlueprintFile.FileOf(Paths.Find(source), out _), mods = Path.Combine(Path.GetDirectoryName(file), "mods.json");
                    foreach (string f in new[] { file, mods }.Where(File.Exists))
                        held.Add(new FileStream(f, FileMode.Open, FileAccess.Read, FileShare.Read));
                }
                catch (Exception e) when (e is UserError || e is IOException || e is UnauthorizedAccessException || e is ArgumentException || e is NotSupportedException)
                {
                }
            return held;
        }

        /// <summary>Takes away what an earlier run left where this one's output goes.</summary>
        /// <param name="but">A file that stays, to be written over at the end.</param>
        internal static void Clear(string to, bool builds, string but = null)
        {
            const int InUse = 32;                                       // (Windows' sharing violation)
            try
            {
                if (builds)
                    Building.Build.Clear(to, but);
                else
                    File.Delete(to);
            }
            catch (IOException e) when ((e.HResult & 0xFFFF) == InUse)
            {
                throw new UserError("its output would go over one of the sources, or a file another program has open, in " + Path.GetFullPath(to));
            }
        }

        /// <summary>What the game's blocks named are for, or all of them.</summary>
        static int ListFamilies(IReadOnlyList<string> keys)
        {
            foreach (var block in BlocksOf(keys))
                Console.WriteLine("{0}: {1} ({2})", block.Key, block.Use.Family, string.Join(", ", block.Use.Themes));
            return 0;
        }

        /// <summary>The game's blocks by their keys, or all of them.</summary>
        static IEnumerable<BlockDef> BlocksOf(IReadOnlyList<string> keys)
        {
            Game.Use(new string[0]);
            return (keys.Count == 1 && keys[0] == "all" ? Game.Blocks.Select(BlockDef.KeyOf).OrderBy(k => k, StringComparer.Ordinal).ToList() : keys)
                .Select(key => BlockDef.Find(key) ?? throw new UserError("the game has no block " + key));
        }

        /// <summary>The other looks of the game's blocks named, or of all that have any.</summary>
        static int ListLooks(IReadOnlyList<string> keys)
        {
            string Named(BlockDef d) => d.Key + (d.Game.DLCs?.Length > 0 ? " (" + string.Join(", ", d.Game.DLCs) + ")" : "");
            bool all = keys.Count == 1 && keys[0] == "all";
            foreach (var block in BlocksOf(keys))
            {
                var looks = Looks.Of(block);
                if (looks.Count > 0 || !all)
                    Console.WriteLine(Named(block) + ": " + (looks.Count == 0 ? "no other look" : string.Join(", ", looks.Select(Named))));
            }
            return 0;
        }

        /// <summary>Takes what a build is asked for out of the arguments.</summary>
        internal static string[] Asked(string[] args, out Request request)
        {
            request = new Request();
            var left = new List<string>();
            string decks = null, cockpit = null;
            bool isFair = false;
            for (int i = 0; i < args.Length; i++)
            {
                if (args[i] == "--out" && i + 1 < args.Length)                  // (a folder may be named as an option is)
                    left.AddRange(new[] { args[i], args[++i] });
                else if (args[i] == "--stretch")
                    request.Stretches.AddRange(StretchRequest.Read(++i < args.Length ? args[i] : ""));
                else if (args[i] == "--decks")
                    decks = ++i < args.Length ? args[i] : "";
                else if (args[i] == "--grow")
                    request.Rooms.Add(GrowRequest.Read(++i < args.Length ? args[i] : ""));
                else if (args[i] == "--crew" || args[i] == "--passengers")
                {
                    bool isCrew = args[i] == "--crew";
                    string said = ++i < args.Length ? args[i] : "";
                    var crew = request.Crew;
                    if (GridRequest.Split(said) is (int grid, string rest))
                    {
                        if (!request.Grids.TryGetValue(grid, out var its))
                            request.Grids[grid] = its = new GridRequest();
                        (crew, said) = (its.Crew, rest.TrimStart('='));
                    }
                    if (isCrew)
                        crew.SetCrew(said);
                    else
                        crew.SetPassengers(said);
                }
                else if (args[i] == "--ships")
                    request.Craft.Keep(++i < args.Length ? args[i] : "");
                else if (args[i] == "--remove-ship")
                    request.Craft.Remove(++i < args.Length ? args[i] : "");
                else if (args[i] == "--ship-name")
                    request.Craft.Name(++i < args.Length ? args[i] : "");
                else if (args[i] == "--airlock-automation")
                    request.Locks.Set(++i < args.Length ? args[i] : "");
                else if (args[i] == "--airlock-tank")
                    request.Locks.OwnTank = true;
                else if (args[i] == "--layout")
                    request.Layout.Set(++i < args.Length ? args[i] : "");
                else if (args[i] == "--edits")
                    request.Hand.Add(HandStep.Read(++i < args.Length ? args[i] : ""));
                else if (args[i] == "--fair")
                    isFair = true;
                else if (args[i] == "--cockpit")
                    cockpit = ++i < args.Length ? args[i] : "";
                else if (args[i] == "--keep")
                    request.Keep(++i < args.Length ? args[i] : "");
                else if (args[i] == "--no-symmetry")
                    request.Mirrored = false;
                else if (args[i] == "--seed")
                    request.Seed = ++i < args.Length && int.TryParse(args[i], NumberStyles.None, CultureInfo.InvariantCulture, out int seed) ? seed : throw new UserError("--seed takes a whole number");
                else if (args[i] == "--chain")
                    request.Chain = "";
                else if (args[i] == "--from-chain")
                    request.Chain = ++i < args.Length && args[i] != "" ? args[i] : throw new UserError("--from-chain takes CHAIN[:N]");
                else if (args[i] == "--most")
                    request.Most = true;
                else if (args[i] == "--machinery-rooms" || args[i] == "--machinery-hosts")
                {
                    string said = ++i < args.Length ? args[i] : "";
                    if (args[i - 1] == "--machinery-hosts" && said != "")
                        request.Hosts = said.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries);
                    else if (args[i - 1] == "--machinery-rooms" && new[] { "dead", "walls", "hidden", "both" }.Contains(said))
                        (request.AgainstWalls, request.InClosets) = (said == "walls" || said == "both", said == "hidden" || said == "both");
                    else
                        throw new UserError("--machinery-rooms takes dead, walls, hidden or both, --machinery-hosts the names of rooms (engineering,cargo,hall)");
                }
                else if (args[i] == "--dlcs" || args[i] == "--style" || args[i] == "--fidelity")
                {
                    string option = args[i], said = ++i < args.Length ? args[i] : "";
                    int at = said.LastIndexOf('=');
                    if (said == "" || option == "--style" && at == said.Length - 1)
                        throw new UserError("--dlcs takes all, none, owned or names, --style a look or LAYER:NAME=LOOK, --fidelity 0 to 1");
                    if (option == "--dlcs")
                        request.Looks.Allow(said);
                    else if (option == "--style")
                        request.Looks.Set(at < 0 ? Layered<string>.Global : said.Substring(0, at), said.Substring(at + 1));
                    else if (double.TryParse(said, NumberStyles.Float, CultureInfo.InvariantCulture, out double f) && f >= 0 && f <= 1)
                        request.Master = f;
                    else
                        throw new UserError("--fidelity takes 0 to 1, not \"" + said + "\"");
                }
                else if (args[i] == "--symmetry")
                    request.Mirrors.SetGroup(++i < args.Length ? args[i] : "");
                else if (args[i] == "--mirror")
                    request.Mirrors.SetAxis(++i < args.Length ? args[i] : "");
                else if (args[i] == "--ceiling")
                    request.Ceilings.Set(++i < args.Length ? args[i] : "");
                else if (args[i] == "--conveyor-outside")
                    request.ConveyorsOutside = ++i < args.Length && Enum.GetNames(typeof(Router.Over)).Any(n => n.ToLowerInvariant() == args[i]) ? (Router.Over)Enum.Parse(typeof(Router.Over), args[i], true) : throw new UserError("--conveyor-outside takes never, avoid or allow");
                else if (args[i] == "--irrigation")
                    request.ShowsIrrigation = ++i < args.Length && (args[i] == "hidden" || args[i] == "visible") ? args[i] == "visible" : throw new UserError("--irrigation takes hidden or visible");
                else if (args[i] == "--replace")
                {
                    var said = (++i < args.Length ? args[i] : "").Split('=');
                    var kinds = Kind.All.Where(k => k.Where != Kind.Place.Room && k.Where != Kind.Place.Sun).Select(k => k.Name).ToList();
                    if (said.Length != 2 || !kinds.Contains(said[0]) || !said[1].Contains('/'))
                        throw new UserError("--replace takes KIND=TYPE/SUBTYPE, a kind one of " + string.Join(", ", kinds));
                    request.Replaced.Add((said[0], said[1]));
                }
                else if (args[i] == "--production-rows")
                    request.Rows.Set(++i < args.Length ? args[i] : "");
                else if (args[i] == "--mess")
                    request.Mess.Set(++i < args.Length ? args[i] : "");
                else if (args[i] == "--relocate")
                {
                    string said = ++i < args.Length ? args[i] : "";
                    if (!Furniture.All.Any(k => k.Name == said))
                        throw new UserError("--relocate takes one of " + string.Join(", ", Furniture.All.Select(k => k.Name)) + ", not \"" + said + "\"");
                    request.Relocated.Add(said);
                }
                else if (args[i] == "--mix")
                {
                    var said = (++i < args.Length ? args[i] : "").Split('=');
                    if (said.Length != 2 || !Furniture.All.Any(k => k.Name == said[0]) || said[1] == "")
                        throw new UserError("--mix takes TARGET=TYPE/SUBTYPE[+TYPE/SUBTYPE...], a target one of " + string.Join(", ", Furniture.All.Select(k => k.Name)));
                    request.Mix[said[0]] = said[1].Split(new[] { '+' }, StringSplitOptions.RemoveEmptyEntries);
                }
                else if (args[i] == "--upgrades")
                    request.Upgrades.Set(++i < args.Length ? args[i] : "");
                else if (args[i] == "--vents")
                    request.Vents.Set(++i < args.Length ? args[i] : "");
                else if (args[i] == "--conveyor-networks")
                    request.JoinsNetworks = ++i < args.Length && (args[i] == "keep" || args[i] == "join") ? args[i] == "join" : throw new UserError("--conveyor-networks takes keep or join");
                else if (args[i] == "--airlock-vents")
                    request.Vents.SetAirlocks(++i < args.Length ? args[i] : "");
                else if (args[i] == "--sun")
                    request.Sun.Set(++i < args.Length ? args[i] : "");
                else if (args[i] == "--sun-zone")
                    request.Sun.SetZone(++i < args.Length ? args[i] : "");
                else if (args[i] == "--sun-wings")
                    request.Sun.SetWings(++i < args.Length ? args[i] : "");
                else if (args[i] == "--conveyor-pieces")
                    request.Pieces.Set(++i < args.Length ? args[i] : "");
                else if (args[i] == "--bank" || args[i] == "--thrust-fill")
                {
                    string option = args[i], said = ++i < args.Length ? args[i] : "";
                    var thrust = request.Thrust;
                    if (GridRequest.Split(said) is (int grid, string rest))
                    {
                        if (!request.Grids.TryGetValue(grid, out var its))
                            request.Grids[grid] = its = new GridRequest();
                        (thrust, said) = (its.Thrust, rest.TrimStart('='));
                    }
                    var parts = said.Split('=');
                    if (option == "--bank")
                        thrust.SetBank(said);
                    else if (parts.Length == 2)
                        thrust.SetFill(parts[0].ToLowerInvariant(), parts[1]);
                    else
                        throw new UserError("--thrust-fill takes WAY=TYPE[+TYPE], not \"" + said + "\"");
                }
                else if (args[i] == "--access" || args[i] == "--visibility")
                {
                    string said = i + 1 < args.Length ? args[i + 1] : "";
                    int at = said.LastIndexOf('=');
                    if (at < 1)
                        throw new UserError(args[i] + " takes global=RULE or LAYER:NAME=RULE, not \"" + said + "\"");
                    request.Placement.Set(args[i].Substring(2), said.Substring(0, at), said.Substring(at + 1));
                    i++;
                }
                else if (args[i] == "--target" || args[i] == "--stage")
                {
                    string said = i + 1 < args.Length ? args[i + 1] : "", name = said.Split('=')[0], value = said.Substring(Math.Min(said.Length, name.Length + 1));
                    if (value == "")
                        throw new UserError(args[i] + " takes NAME=VALUE, not \"" + said + "\"");
                    GridRequest its = null;
                    if (GridRequest.Split(said) is (int grid, string rest))
                    {
                        if (!request.Grids.TryGetValue(grid, out its))
                            request.Grids[grid] = its = new GridRequest();
                        (name, value) = (rest.Split('=')[0], rest.Substring(Math.Min(rest.Length, rest.Split('=')[0].Length + 1)));
                        if (value == "" || name == "" && args[i] == "--target")
                            throw new UserError(args[i] + " takes grid:G:NAME=VALUE" + (args[i] == "--stage" ? " or grid:G=VALUE" : "") + ", not \"" + said + "\"");
                    }
                    if (args[i] == "--target")
                        (its?.Targets ?? request.Targets)[name] = value;
                    else if (its != null && name == "" && double.TryParse(value, NumberStyles.Float, CultureInfo.InvariantCulture, out double all) && all >= 0 && all <= 1)
                        its.Master = all;
                    else if (Enum.TryParse(name, true, out Stage stage) && double.TryParse(value, NumberStyles.Float, CultureInfo.InvariantCulture, out double f) && f >= 0 && f <= 1)
                        (its?.Fidelity ?? request.Fidelity)[stage] = f;
                    else
                        throw new UserError("--stage takes " + string.Join(", ", Enum.GetNames(typeof(Stage)).Select(s => s.ToLowerInvariant())) + " and 0 to 1, not \"" + said + "\"");
                    i++;
                }
                else
                    left.Add(args[i]);
            }
            if (decks != null)
                StretchRequest.AddDecks(request.Stretches, decks);
            if (isFair)
                StretchRequest.AddFair(request.Stretches);
            if (cockpit != null)
                StretchRequest.AddCockpit(request.Stretches, cockpit);
            foreach (var (target, value) in request.Stretches.SelectMany(s => s.Brings))
                if (!request.Targets.ContainsKey(target))
                    request.Targets[target] = value;
            return left.ToArray();
        }

        /// <summary>Builds a design as asked and writes it; whether it met its targets and holds together as its source does, or came out the same where nothing was asked.</summary>
        /// <param name="make">Runs the build, and does what goes with it.</param>
        static bool Build(Model source, Request request, string folder, Func<Func<Product>, Product> make)
        {
            var built = make(() => Product.Of(source, request, folder, line => Console.WriteLine("  " + line)));
            foreach (var w in built.Wrong.Take(20))
                Console.Error.WriteLine("  WRONG " + w);
            return built.Wrong.Count == 0 && (built.Comparison == null || Same(built.Comparison));
        }

        /// <summary>Applies a list of edits to a design and writes it, with what was put in place beside it.</summary>
        static int ChangeByHand(string outDir, string file, string source)
        {
            var held = new List<IDisposable>();
            try
            {
                string edits = HandStep.TextOf(file);
                var list = Edit.Read(edits);
                held = Hold(Edit.Pasted(list).Prepend(source));
                int asked = list.Count;
                string folder = Path.Combine(outDir, FileName(source, ""));
                Clear(folder, builds: true, but: file);             // (the list may be the one an earlier run left there)
                var editor = Editor.Change(source, edits, folder, out string path);
                foreach (string note in editor.Notes)
                    Console.WriteLine("  " + note);
                Console.WriteLine("  {0} edits made of {1}, written to {2}", editor.Made, asked, path);
                return 0;
            }
            catch (UserError e)
            {
                Console.Error.WriteLine("{0}: {1}", source, e.Message);
                return 1;
            }
            finally
            {
                held.ForEach(h => h.Dispose());
            }
        }

        static int Compare(string[] args)
        {
            try
            {
                return Same(new Comparison(Model.Read(args[1]), Model.Read(args[2]))) ? 0 : 1;
            }
            catch (UserError e)
            {
                Console.Error.WriteLine(e.Message);
                return 1;
            }
        }

        static bool Same(Comparison c)
        {
            Console.WriteLine("  {0} of {1} blocks the same, {2} differences", c.Same, c.Blocks, c.Differences.Count);
            foreach (var d in c.Differences.GroupBy(d => Regex.Replace(d.What, @"\[\d+\]", "[]")).OrderByDescending(g => g.Count()).Take(20))
                Console.WriteLine("    {0} x {1}, like {2}", d.Count(), d.Key, d.First());
            return c.Differences.Count == 0;
        }

        /// <summary>A source's file: short, and another for every source (research/tools/port_names.py names them alike), and another for what each command writes.</summary>
        internal static string FileName(string source, string end)
        {
            using (var sha = System.Security.Cryptography.SHA1.Create())
            {
                string hash = string.Concat(sha.ComputeHash(Encoding.UTF8.GetBytes(source)).Take(6).Select(b => b.ToString("x2")));
                string tail = System.Text.RegularExpressions.Regex.Replace(source, "[^A-Za-z0-9]+", "_");
                return tail.Substring(Math.Max(0, tail.Length - 40)).Trim('_') + "-" + hash + end;
            }
        }

        /// <summary>What the analysis found, as research/tools/port_analysis_compare.py reads it.</summary>
        static string Json(Design d, bool walk, bool stats, bool uses)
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
                walk = !walk ? null : new { cells = d.Walk.Reached.Select(C), rooms = d.Air.Rooms.Select(d.Walk.ShareOf), starts = d.Walk.Starts, ladders = d.Walk.Ladders,
                    uses = d.Walk.Uses.Select(u => new { at = C(u.Key.Min), key = u.Key.Key, away = double.IsInfinity(u.Value) ? -1 : u.Value }) },
                stats = stats ? Json(d.Stats) : null,
                uses = uses ? Json(d.Uses, d.Placed) : null, plan = uses ? Json(d.Plan) : null, judging = uses ? Json(d.Judging, d.Plan.Banks) : null,
                unfinished = d.Model.Main.Blocks.Where(b => b.Airtight != b.Def?.Game.IsAirTight).Select(b => C(b.Min)),
                families = d.Model.Blocks.GroupBy(b => b.Key).ToDictionary(b => b.Key, b => b.First().Family), use_faces = d.Model.Blocks.GroupBy(b => b.Key).ToDictionary(b => b.Key, b => b.First().Def?.UseFaces.Select(x => x.ToString())),
            });
        }

        static Dictionary<string, double> Votes(Tally<string> t) => t.Ranked.ToDictionary(v => v.Key, v => v.Value);

        static object Json(Judging j, List<Bank> banks)
        {
            int[] C(Vector3I c) => new[] { c.X, c.Y, c.Z };
            object J(Judgement x) => new { kind = x.Kind, about = x.About, value = x.Value, sure = x.Sure, read = x.Read, read_sure = x.ReadSure, others = x.Others.Select(o => new object[] { o.value, o.sure }), why = x.Why };
            var c1 = j.Complement;
            return new
            {
                calls = new[] { j.Class, j.SubClass, j.Interior }.Concat(j.Rooms).Concat(j.Bridges).Concat(j.Spaces).Concat(j.Connectors).Select(J),
                counts = new[] { j.Overview.Craft, j.Overview.CraftDoors, j.Overview.Landings, j.Overview.Connectors, j.Overview.OnJoints, j.Overview.Clamps },
                priors = new[] { j.Overview.Hangar, j.Overview.Pad, j.Overview.Docking, j.Overview.Carrier }, docks = j.Docks, docks_sure = j.DocksSure,
                review = j.Review.Select(r => new[] { r.About, r.Why, r.Text }),
                complement = new { crewing = c1.Crewing, remote = c1.Remote, ai = c1.Automatic, crew = c1.Crew, crew_tier = c1.CrewTier, passengers = c1.Passengers, passenger_tier = c1.PassengerTier, seats = c1.Seats, cabins = c1.Cabins,
                    ensuite = c1.EnSuite, beds = c1.Beds, serves = c1.Serves },
                banks = banks.Select(b => new { id = b.Id, kind = b.Kind, arrangement = b.Arrangement, size = b.Size, gaps = b.Gaps, members = Votes(b.Members), side = b.Side, stations = new[] { b.Aft, b.Fore }, section = b.Section?.Name,
                    deck = b.Deck, twin = b.Twin?.Id, beside = b.Beside.Select(o => o.Id), blocks = b.Blocks.Select(x => C(x.Min)) }),
                airlocks = j.Airlocks.Select(a => new { room = a.Airlock.Room, works = a.Works, events = a.Events, commands = a.Commands.Select(c => new object[] { c.By, c.Slot, C(c.Part.Min), c.Does, c.Delay, c.Via.Count }) }),
                symmetry = j.Symmetry.Select(s => new { axis = s.Axis, role = s.Role, plane = s.Plane, skin = s.Skin, inside = s.Inside, strict = s.Strict, mirrored = s.Mirrored, told = s.IsTold, saved = s.IsSaved }),
                roomless = j.Roomless?.Kinds.Select(k => new object[] { k.kind, k.sure, k.why }),
            };
        }

        static object Json(Plan p)
        {
            int[] C(Vector3I c) => new[] { c.X, c.Y, c.Z };
            return new
            {
                decks = p.Decks.Levels.Values, rooms = p.Decks.Rooms.Select(r => new { deck = r.Deck, spans = r.Spans, floor = r.Floor, height = r.Height, neighbours = r.Neighbours.Select(n => new { room = n.room, by = n.by }) }),
                spaces = p.Spaces.Select(s => new { cells = s.Cells.Count, at = C(s.Cells.First()), doors = s.DoorsTo.Count }),
                sections = p.Sections.Select(s => new { name = s.Name, role = s.Role, stations = new[] { s.Aft, s.Fore }, levels = s.Levels.Select(l => new { level = l.Lowest, gallery = l.IsGallery, name = l.Name, role = l.Role, cells = l.Cells.Count }) }),
                tags = p.Circulation.Tags.GroupBy(t => t.Value).ToDictionary(t => t.Key, t => t.Select(c => C(c.Key))), ways = p.Circulation.Ways.GroupBy(w => w.Tag).ToDictionary(w => w.Key, w => w.Count()),
                zones = p.Zones.Select(z => new { id = z.Id, kind = z.Kind, type = z.Type, parent = z.Parent, members = z.Members?.Select(m => m.Id), rooms = z.Rooms, size = z.Size, deck = z.Deck, why = z.Why,
                    ways = z.WayCells, overlaps = z.Overlaps.Select(o => o.Id), blocks = z.Blocks.Select(b => new object[] { b.Grid.Index, C(b.Min), b.Key }) }),
                parts = p.Rooms.Select(r => new { blocks = r.Blocks.Count, walls = r.Walls.Count, structure = Votes(r.Structure) }), decks_of = p.DecksOf, levels_of = p.LevelsOf.ToDictionary(l => l.Key, l => Votes(l.Value)),
                vents = new { policy = p.LifeSupport.Policy, min_cells = p.LifeSupport.MinCells, vented = p.LifeSupport.Vented, rooms = p.LifeSupport.Rooms, airlocks = p.LifeSupport.Airlocks, airlocks_vented = p.LifeSupport.AirlocksVented },
                vertical = p.Circulation.Vertical, total = p.Circulation.Total, rides = p.Circulation.Rides.Select(r => new { joins = r.Joins, ends = r.Ends, levels = r.Levels }),
            };
        }

        static object Json(Uses u, List<Placement> placed)
        {
            int[] C(Vector3I c) => new[] { c.X, c.Y, c.Z };
            return new
            {
                rooms = u.Rooms.Rooms.Select(r => new { label = r.Label, kind = r.Kind, votes = Votes(r.Votes.Sum), own = r.Own, next = r.Next, uses = r.Uses, sign = r.Sign, doors = r.Doors, decks = r.Decks,
                    transit = r.Transit, exterior = r.Exterior, docked = r.Docked, clear = r.Access.Clear, hangar_out = r.Access.HangarOut }),
                areas = u.Areas.Select(a => new { label = a.Label, kind = a.Kind, room = a.Room?.Index, grid = a.Grid?.Index, open = a.Space != null, painted = a.IsPainted, blocks = a.Blocks, cells = a.Cells.Select(C) }),
                spaces = u.Spaces.Select(s => new { label = s.Label, cells = s.Cells.Count, open = s.Open, connectors = s.Connectors.Count, positions = s.Positions }),
                connectors = u.Connectors.Select(c => new { grid = c.Block.Grid.Index, at = C(c.Block.Min), purpose = c.Purpose }),
                bridges = u.Rooms.Bridges.Select(b => new { label = b.Label, cells = b.Cells.Count, score = b.Score, helms = b.Helms }),
                placed = placed.Select(p => new { at = C(p.Block.Min), key = p.Block.Key, zone = p.Zone, wall = p.WallOf, station = p.Station, height = p.Height, lateral = p.Lateral, facing = p.Facing,
                    door = p.Door, clustered = p.Clustered }),
            };
        }

        static object Json(Stats s)
        {
            object At(Func<Stats.Place, object> of) => new { space = of(Stats.Place.Space), air = of(Stats.Place.Air) };
            object R(Wheels.Run r) => r == null ? null : new { t_to = r.To, top = r.Top, tipped = r.Tipped };
            object B(Wheels.Bench b) => b == null ? null : new { sag = b.Sag, load_kg = b.Holds, bottomed = b.Bottomed, accel = R(b.Driven), assisted = R(b.Assisted) };
            var w = s.Wheels;
            return new
            {
                mass = s.Mass, inventory_m3 = s.Inventory, loads = s.Loads.Select(l => new { name = l.Name, mass = l.Mass, felt = l.Felt }), rated = s.Rated.ToDictionary(x => x.Key, x => Votes(x.Value)),
                thrust = At(p => Votes(s.Thrust[p])), diagonal = new { ways = s.Diagonal, thrust = s.DiagonalThrust },
                gyros = s.Gyros, torque = s.Torque, torque_used = s.TorqueUsed, inertia = s.Inertia, turns = s.Turns, quarter = s.Turns.Keys.ToDictionary(k => k, k => s.QuarterTurn(k).seconds),
                top_speed = s.TopSpeed, top_turn = s.TopTurn,
                power = new
                {
                    sources = Votes(s.Power.Sources), stored = s.Power.Stored, battery_out = s.Power.BatteryOut, battery_in = s.Power.BatteryIn, idle = Votes(s.Power.Idle), most = Votes(s.Power.Most),
                    thrust = At(p => Votes(s.Power.Thrust[p])), each = s.Power.Each.ToDictionary(e => e.Key, e => new[] { e.Value.idle, e.Value.most }),
                    budgets = s.Power.Budgets.Select(b => new { name = b.Name, what = b.What, draw = b.Draw, state = b.State.ToString(), lasts = b.Lasts }),
                },
                jump = s.Jumps == null ? null : new { drives = s.Jumps.Drives, one = s.Jumps.One, all = s.Jumps.All, spare = s.Jumps.Spare, shortest = s.Jumps.Shortest, longest = s.Jumps.Longest.Select(l => l.metres) },
                fuel = new
                {
                    gases = s.Fuel.Gases.ToDictionary(g => g.Name, g => new { tanks = g.Tanks, stored = g.Stored, buffer = g.Buffer, made = g.Made, engines = g.Engines, thrust = Votes(g.Thrust),
                        rates = g.Rates.Select(x => new { name = x.Name, litres = x.Litres, lasts = x.Lasts, with_generators = x.WithGenerators, sustained = x.Sustained }) }),
                    items = s.Fuel.Items.ToDictionary(i => i.Key, i => new { reactors = i.Value.Reactors, output = i.Value.Output, per_hour = i.Value.PerHour, held = i.Value.Held }),
                },
                arms = new { counts = Votes(s.Arms.Counts), range = s.Arms.Range, room = s.Arms.Room, weapons = s.Arms.Weapons.ToDictionary(x => x.Key, x => new { count = x.Value.Count, shot = x.Value.Shot,
                    burst = x.Value.Burst, sustained = x.Value.Sustained, feeds = x.Value.Feeds, range = x.Value.Range }) },
                solar = s.Sunlight == null ? null : new { panels = s.Sunlight.Panels, rated = s.Sunlight.Rated, best = s.Sunlight.Best, average = s.Sunlight.Average, overhead = s.Sunlight.Overhead },
                wheels = w == null ? null : w.All.Count == 0 ? (object)new { wheels = 0, mounts = Votes(w.Mounts) } : new
                {
                    wheels = w.All.Count, mounts = Votes(w.Mounts), driving = w.Driving.Count(), steering = w.Steering.Count(), axles = w.Axles.Count, wheelbase = w.Wheelbase, track = w.Track, steer = w.Steer,
                    limit = w.Limit, cap = w.Cap, push = w.Push, most_push = w.MostPush, idle = w.Idle, draw = w.Draw, most_draw = w.MostDraw, assist = Votes(w.Assist), own_up = w.OwnUp, skipped = w.Skipped,
                    set = B(w.Set), most = B(w.Most),
                },
            };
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
