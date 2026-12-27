using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Analysis
{
    /// <summary>What the analysis makes of a design, to read.</summary>
    public static class Summary
    {
        /// <param name="seconds">How long reading it took.</param>
        public static string Of(Design d, string source, double seconds)
        {
            var lines = new List<string> { string.Format("{0} ({1}): {2}, read and analysed in {3:0.0} s", d.Model.File.Name, source, Plan.Count(d.Model.Grids.Count, "grid"), seconds) };
            Blocks(d, lines);
            Purpose(d, lines);
            Capability(d.Stats, lines);
            People(d, lines);
            Layout(d, lines);
            Second(d.Judging, lines);
            Hull(d, lines);
            Rooms(d, lines);
            Works(d, lines);
            return string.Join("\n", lines);
        }

        static string List<T>(IEnumerable<T> of, Func<T, string> say, string between = ", ") => string.Join(between, of.Select(say));
        /// <summary>"3 hinge, 1 rotor", the most first.</summary>
        static string Tallied(IEnumerable<string> names) => List(names.GroupBy(n => n).OrderByDescending(g => g.Count()), g => g.Count() + " " + g.Key);
        static string Times(string what, double n) => n == 1 ? what : what + " x" + n.ToString("0");
        static string Percent(double share) => (100 * share).ToString("0") + " %";
        static string Whole(double v) => Math.Round(v).ToString("#,0");

        internal static string Lasting(double? seconds) => !(seconds is double s) ? "-" : s < 120 ? s.ToString("0") + " s" : s < 7200 ? (s / 60).ToString("0.0") + " min" : (s / 3600).ToString("0.0") + " h";
        static string Litres(double v) => v < 10000 ? v.ToString("0") + " L" : Whole(v / 1000) + " kL";

        static void Blocks(Design d, List<string> to)
        {
            var m = d.Model;
            var modded = m.Blocks.Where(b => b.Def != null && !Game.Blocks.Contains(b.Def.Game.Id)).ToList();
            if (Game.Mods.Count > 0)
                to.Add(string.Format("  mods: {0}; {1} ({2}): {3}", List(Game.Mods, System.IO.Path.GetFileName), Plan.Count(modded.Select(b => b.Key).Distinct().Count(), "kind") + " of modded block", Plan.Count(modded.Count, "block"),
                    Tallied(modded.Select(b => b.Family))));
            var vague = modded.Where(b => b.Family == Library.Unknown).Select(b => b.Key).Distinct().ToList();
            if (vague.Count > 0)
                to.Add("    what these do is their mod's scripts': " + List(vague.Take(8), k => k) + (vague.Count > 8 ? " and " + (vague.Count - 8) + " more" : ""));
            if (m.MissingMods.Count > 0)
                to.Add("  mods not installed: " + List(m.MissingMods, x => x));
            if (m.Unknown.Count > 0)
                to.Add("  blocks the game has no definition for: " + List(m.Unknown.OrderByDescending(u => u.Value), u => Times(u.Key, u.Value)));
        }

        static void Purpose(Design d, List<string> to)
        {
            var j = d.Judging;
            var c = d.Crew;
            to.Add(string.Format("  class {0}, {1} grid, {2} blocks, crew {3}{4} likely ({5}, {6}, {7}, {8}); sub-class {9} (fit {10:0.00})", j.Class.Value, d.Model.Main.Large ? "large" : "small", d.Model.Blocks.Count(), c.Low, c.High == c.Low ? "" : "-" + c.High,
                Plan.Count(c.Beds, "bed"), Plan.Count(c.Pods, "cryo pod"), Plan.Count(c.Stations, "work station"), Plan.Count(c.Passengers, "passenger seat"), j.SubClass.Value, j.SubClass.Sure));
            to.Add("  roles: " + List(d.Roles.Mix, r => r.Key + " " + r.Value.ToString("0.00")));
            if (j.Roomless != null)
                to.AddRange(j.Roomless.Kinds.Select(k => string.Format("  without rooms: {0} ({1:0.00}; {2})", k.kind, k.sure, k.why)));
            var f = d.Frame;
            int side = Bank.MirrorAxis(d);
            to.Add(string.Format("  frame: forward {0}, up {1} ({2}); mirror across {3} {4:0.00} (score {5:0.00})", f.Forward, f.Up, f.Signal, "xyz"[side], d.PlaneOf(side), d.Mirrors[side].Score));
        }

        static void Capability(Stats s, List<string> to)
        {
            Stats.Load empty = s.Loads[0], full = s.Loads[2];
            to.Add(string.Format("  stats: {0:0} t dry, {1:0} m3 of inventory; {2:0} t full at 1x (iron ore)", s.Mass / 1000, s.Inventory, full.Mass / 1000));
            to.Add("    accel in space (m/s2, empty / full at 1x): " + List(Stats.Ways, w => string.Format("{0} {1:0.0}/{2:0.0}", w, s.Acceleration(Stats.Place.Space, w, empty), s.Acceleration(Stats.Place.Space, w, full))));
            to.Add(string.Format("    holds against gravity (g, empty / full at 1x): with air {0:0.00}/{1:0.00}, airless {2:0.00}/{3:0.00}", s.Holds(Stats.Place.Air, empty), s.Holds(Stats.Place.Air, full), s.Holds(Stats.Place.Space, empty), s.Holds(Stats.Place.Space, full)));
            string Speeding(string way) => Lasting(s.ToSpeed(way, empty)?.seconds) + " / " + Lasting(s.ToSpeed(way, full)?.seconds);
            to.Add(string.Format("    top speed {0:0} m/s (the game's cap): reached forward in {1}, stopped from it in {2} (empty / full at 1x, in space)", s.TopSpeed, Speeding("forward"), Speeding("back")));
            if (s.Wheels != null)
                Rolling(s.Wheels, to);
            if (s.Turns.Count > 0)
                to.Add(string.Format("    turning ({0}{1}): 90 degrees in {2}; at most {3:0} deg/s", Plan.Count(s.Gyros, "gyro"), s.TorqueUsed < s.Torque * 0.999 ? ", torque cut to " + Percent(s.TorqueUsed / s.Torque) + " for a light grid" : "",
                    List(s.Turns.Keys.Select(a => (a, turn: s.QuarterTurn(a))).Where(t => t.turn.seconds != null), t => string.Format("{0} {1:0.0} s{2}", t.a, t.turn.seconds, t.turn.capped ? " (capped)" : "")), MathHelper.ToDegrees(s.TopTurn)));
            var p = s.Power;
            to.Add(string.Format("    power: {0:0.0} MW sustained, {1:0.0} with batteries ({2:0.0} MWh; in {3:0.0}, out {4:0.0} MW); draw idle {5:0.00} MW", p.Sustained, p.Sustained + p.BatteryOut, p.Stored, p.BatteryIn, p.BatteryOut, p.Idle.Total));
            foreach (var b in p.Budgets)
                to.Add(string.Format("      {0,-16} {1,7:0.0} MW: {2}", b.Name, b.Draw, b.State == Power.State.Covered ? "covered by the producers" : b.State == Power.State.Batteries ? string.Format("batteries make up {0:0.0} MW for {1}", b.Deficit, Lasting(b.Lasts))
                    : string.Format("BROWN-OUT, {0:0.0} MW short even with the batteries", b.Short)));
            if (s.Jumps is Jumps jump)
                to.Add(string.Format("    jump: {0}; one charged in {1}, all in {2}; longest jump {3:0} km empty, {4:0} km full at 1x", Plan.Count(jump.Drives, "drive"), Lasting(jump.One), Lasting(jump.All), jump.Longest[0].metres / 1000, jump.Longest[2].metres / 1000));
            if (s.Sunlight is Sunlight sun)
                to.Add(string.Format("    solar: {0}, {1:0.00} MW rated; with the sun moving {2:0.00} MW at best, {3:0.00} on average, {4:0.00} overhead (shade from the design's own grids)", Plan.Count(sun.Panels, "panel"), sun.Rated, sun.Best, sun.Average, sun.Overhead));
            foreach (var g in s.Fuel.Gases)
            {
                to.Add(string.Format("    {0}: {1}, {2}{3}", g.Name.ToLowerInvariant(), Plan.Count(g.Tanks, "tank"), Litres(g.Stored), g.Made > 0 ? "; generators make " + Litres(g.Made) + "/s from ice" : ""));
                foreach (var r in g.Rates)
                    to.Add(r.Litres is double rate ? string.Format("      {0,-28} {1,9}/s: tanks last {2}{3}", r.Name, Litres(rate), Lasting(r.Lasts), r.Sustained ? ", sustained by the generators" : g.Made > 0 ? ", " + Lasting(r.WithGenerators) + " with the generators" : "")
                        : string.Format("      {0,-28} {1}", r.Name, r.What));
            }
            foreach (var i in s.Fuel.Items)
                to.Add(string.Format("    {0}: {1}, {2:0} kg/h at full output ({3:0} MW); their inventories take up to {4} kg ({5} at full output)", i.Key.Substring(i.Key.IndexOf('/') + 1).ToLowerInvariant(), Plan.Count(i.Value.Reactors, "reactor"), i.Value.PerHour, i.Value.Output,
                    Whole(i.Value.Held), Lasting(i.Value.Lasts)));
            if (s.Arms.Counts.Count == 0)
                return;
            to.Add("    combat: " + List(s.Arms.Counts.Ranked, c => c.Value + " " + c.Key) + (s.Arms.Range is double range ? "; longest range " + range.ToString("0") + " m" : ""));
            if (s.Arms.Weapons.Count > 0)
                to.Add(string.Format("      damage to blocks a second (nominal, every shot hits): {0} in a burst, {1} sustained", Whole(s.Arms.Burst), Whole(s.Arms.Sustained)));
        }

        static void Rolling(Wheels w, List<string> to)
        {
            var off = w.Mounts.Where(m => m != "suspension");
            if (off.Count > 0)
                to.Add("    wheels off suspensions: " + List(off.Ranked, m => m.Key + " " + m.Value) + " (fixed: bumpers or skids; rotor: driven by rotors; hinge, piston: legs or a suspension of their own)");
            if (w.All.Count == 0)
                return;
            string Kilo(double newtons) => Whole(newtons / 1000) + " kN";
            to.Add(string.Format("    wheels: {0} ({1}); {2} drive, {3} steer (up to {4:0} deg); {5}, wheelbase {6:0.0} m, track {7:0.0} m", w.All.Count, List(w.All.GroupBy(SizeOf), g => Times(g.Key, g.Count())), w.Driving.Count(), w.Steering.Count(),
                MathHelper.ToDegrees(w.Steer), Plan.Count(w.Axles.Count, "axle"), w.Wheelbase, w.Track));
            to.Add(string.Format("      speed cap {0:0} m/s as set ({1:0} km/h on the slowest driving wheel), {2:0} m/s at the maximum; power {3:0.00} MW driving as set, {4:0.00} at 100 %, {5:0.000} idle; drive push {6} as set, {7} at 100 %", w.Cap, w.Limit * 3.6, w.MostCap,
                w.Draw, w.MostDraw, w.Idle, Whole(w.Push), Whole(w.MostPush)));
            string Marks(Wheels.Run r) => r.To.Count == 0 ? "doesn't reach 5 m/s" : List(r.To, t => string.Format("{0} m/s in {1:0.0} s", t.Key, t.Value));
            foreach (var (name, b) in new[] { ("as set", w.Set), ("at the maximum", w.Most) })
                if (b != null)
                    to.Add(string.Format("      in the game's physics {0} (flat ground, 1 g): {1}; top {2:0} m/s{3}; springs {4}", name, Marks(b.Driven), b.Driven.Top, b.Driven.Tipped ? ", tips over" : "", b.Bottomed ? "bottomed out at its own mass"
                        : b.Holds is double holds ? string.Format("carry {0} t before one bottoms out (sag {1:0} mm)", Whole(holds / 1000), 1000 * b.Sag) : string.Format("carry over 1000x its mass (sag {0:0} mm)", 1000 * b.Sag)));
            if (w.Assist["forward"] + w.Assist["down"] + w.Assist["lift"] > 0)
                to.Add(string.Format("      thrust in the wheels' frame: forward {0}, braking {1}, down {2} ({3} of its weight on the tyres), lift {4} ({5} of its weight{6})", Kilo(w.Assist["forward"]), Kilo(w.Assist["brake"]), Kilo(w.Assist["down"]), Percent(w.Assist["down"] / w.Weight),
                    Kilo(w.Assist["lift"]), Percent(w.Assist["lift"] / w.Weight), w.Assist["lift"] >= w.Weight ? ": it can fly" : ""));
            if (w.Set?.Assisted != null)
                to.Add(string.Format("      as set with that thrust at full: {0}; top {1:0} m/s{2}", Marks(w.Set.Assisted), w.Set.Assisted.Top, w.Set.Assisted.Tipped ? ", tips over" : ""));
        }

        /// <summary>A wheel's block, or "no wheel" for a bare suspension.</summary>
        internal static string SizeOf(Wheels.Wheel w) => w.Tyre?.Subtype ?? "no wheel";

        /// <summary>What the crewing is read from.</summary>
        internal static string CrewingWhy(Design d)
        {
            int berths = d.Crew.Beds + d.Crew.Pods;
            string interior = d.Judging.Interior.Value;
            var c = d.Judging.Complement;
            return (interior == "walk-in" ? "walk-in space and " + (berths == 0 ? "no berths" : Plan.Count(berths, "berth")) : d.Crew.Helms > 0 ? "a cockpit and no room to walk" : "no seat that flies it")
                + (c.Remote ? " (remote control aboard)" : "") + (c.Automatic ? " (flies itself)" : "");
        }

        static void People(Design d, List<string> to)
        {
            var c = d.Judging.Complement;
            to.Add(string.Format("  complement: {0} ({1}); crew {2} ({3}); passengers {4} ({5})", c.Crewing, CrewingWhy(d), c.Crew, c.CrewTier, c.Passengers, c.PassengerTier));
            if (c.Beds.Count > 0)
                to.Add("    beds by room: " + List(c.Beds, b => b.Key + " " + b.Value));
            to.Add("  mirroring (skin / inside): " + List(d.Judging.Symmetry, s => string.Format("{0} ({1}) at {2:0.##} m: {3} / {4}{5}", "XYZ"[s.Axis], s.Role, s.Plane * d.Model.Main.CellSize, Percent(s.Skin), Percent(s.Inside), s.Mirrored ? "" : " (not mirrored)"), "; "));
            var o = d.Judging.Overview;
            to.Add(string.Format("  overview: {0} docked craft, {1}, {2} ({3} on joints, {4} landing); likely: hangar {5:0.00}, landing pad {6:0.00}, docking {7:0.00}, carrier {8:0.00}", o.Craft, Plan.Count(o.CraftDoors, "craft door"), Plan.Count(o.Connectors, "connector"),
                o.OnJoints, o.Landings, o.Hangar, o.Pad, o.Docking, o.Carrier));
            to.Add("  interior: " + d.Judging.Interior.Value + " (" + d.Judging.Interior.Why[0] + ")");
            if (d.Uses.Connectors.Count > 0)
                to.Add("  connectors: " + Tallied(d.Uses.Connectors.Select(x => x.Purpose)) + "; " + Plan.Count(d.Judging.Docks, "place") + " a craft could dock at");
        }

        static void Layout(Design d, List<string> to)
        {
            const int Said = 12;
            var p = d.Plan;
            var groups = p.Zones.Where(z => z.Members != null).ToList();
            int Of(string type) => p.Zones.Count(z => z.Members == null && z.Type == type);
            to.Add(string.Format("  plan: {0}, {1}, {2}, {3} circulation, {4}", Plan.Count(p.Rooms.Count, "room"), Plan.Count(Of("use"), "use"), Plan.Count(Of("system"), "system"), Of("circulation"), Plan.Count(groups.Count, "group")));
            foreach (var z in p.Zones.Where(z => z.Members == null && z.Type == "system"))
                to.Add(string.Format("    {0}: {1}; {2}{3}", z.Id, Plan.Count(z.Blocks.Count, "block"), z.Why, z.Overlaps.Count > 0 ? "; overlaps " + List(z.Overlaps.Take(5), o => o.Id) : ""));
            var many = p.Banks.Where(b => b.Blocks.Count > 1).GroupBy(b => b.Kind.Replace(" bank", "") + " " + b.Arrangement + ", " + List(b.Members.Ranked, m => m.Value + " " + m.Key, " + ")).ToList();
            int single = p.Banks.Count(b => b.Blocks.Count == 1);
            if (p.Banks.Count > 0)
                to.Add("  banks (" + p.Banks.Count + "): " + string.Join("; ", many.Select(b => Times(b.Key, b.Count())).Concat(single > 0 ? new[] { Plan.Count(single, "single block") } : new string[0])));
            to.Add(string.Format("  life support: {0}; vents in {1}", Plan.Count(p.LifeSupport.Blocks.Count(b => b.Type == "AirVent"), "vent"), p.LifeSupport.Text));
            double cell = d.Model.Main.CellSize;
            if (p.Sections.Count > 0)
                to.Add("  sections (bow to stern): " + List(p.Sections, s => s.Name + " [" + List(Enumerable.Reverse(s.Levels), l => l.Name + " " + (l.Lowest * cell).ToString("0.##") + " m") + "]", "; "));
            var ways = p.Circulation;
            if (ways.Walkable > 0)
                to.Add(string.Format("  circulation: {0} of {1} walkable cells ({2} vertical, {3} outside): {4}", ways.Total, ways.Walkable, Percent((double)ways.Vertical / Math.Max(1, ways.Total)), Percent((double)ways.Count("exterior walkway") / ways.Walkable),
                    List(ways.Tags.Values.GroupBy(t => t).OrderByDescending(t => t.Count()), t => t.Key + " " + t.Count())));
            string End(List<int> rooms, List<int> levels) => rooms.Count > 0 ? List(rooms, r => r < 0 ? "outside" : "room " + r) : levels.Count > 0 ? "a walk outside the rooms" : "nowhere";
            foreach (var r in ways.Rides)
                to.Add(string.Format("  lift: {0}, {1} ({2:0} deg from up), travel {3:0.##} to {4:0.##} {5}{6}; ends: {7}{8}", r.Lift.Joint.Name ?? "unnamed", r.Lift.Kind, r.Lift.Angle, r.Lift.From, r.Lift.To, r.Lift.Kind == "arc" ? "deg" : "m",
                    r.Lift.Automated ? " (automated: its whole range)" : "", string.Join(" / ", r.Ends.Zip(r.Levels, End)), r.Joins ? "" : " (joins nothing: a mechanism only)"));
            if (p.LevelsOf.Count > 0)
                to.Add("  rooms by deck role: " + List(p.LevelsOf.Take(Said), l => l.Key + ": " + List(l.Value.Ranked, x => Times(x.Key, x.Value)), "; "));
            if (p.Decks.Levels.Count > 0)
                to.Add("  decks (bottom up): " + List(p.Decks.Levels.Keys, k => k + ": " + List(p.OnDeck(k), x => Times(x.kind, x.count)), "; "));
        }

        static void Second(Judging j, List<string> to)
        {
            const int Said = 10;
            if (j.Review.Count == 0)
                return;
            to.Add("  to review (" + j.Review.Count + "):");
            to.AddRange(j.Review.Take(Said).Select(r => "    " + r.Why + ": " + r.Text));
            if (j.Review.Count > Said)
                to.Add("    ... " + (j.Review.Count - Said) + " more");
        }

        static void Hull(Design d, List<string> to)
        {
            var s = d.Shell;
            to.Add(string.Format("  hull: {0} x {1} x {2} cells (L/W {3:0.00}, L/H {4:0.00}), fill {5:0.00}, section {6:0.00}, bow {7:0.00}, stern {8:0.00}", s.Length, s.Width, s.Height, (double)s.Length / s.Width, (double)s.Length / s.Height, s.Fill, s.SectionFill, s.Bow, s.Stern));
            if (s.ArmourBlocks > 0)
                to.Add(string.Format("  armour: {0} blocks ({1} of the grid), heavy {2:0.00}; mix {3}; {4} poses", s.ArmourBlocks, Percent((double)s.ArmourBlocks / d.Model.Main.Blocks.Count), (double)s.HeavyBlocks / s.ArmourBlocks,
                    List(s.Shapes.Ranked, x => x.Key + " " + (x.Value / s.Shapes.Total).ToString("0.00")), s.Poses.Count));
        }

        static void Rooms(Design d, List<string> to)
        {
            const int Said = 12;
            var air = d.Air;
            int cells = air.Rooms.Sum(r => r.Cells.Count);
            to.Add(string.Format("  air: envelope {0} cells, {1} ({2} cells, {3} of the envelope; {4} of it sealed), {5}, {6}", air.Envelope.Volume.Count, Plan.Count(air.Rooms.Count, "room"), cells, Percent((double)cells / Math.Max(1, air.Envelope.Volume.Count)),
                Percent((double)air.Rooms.Where(r => r.Sealed).Sum(r => r.Cells.Count) / Math.Max(1, cells)), Plan.Count(air.Pockets.Count, "pocket"), Plan.Count(air.Doors.Count, "door")));
            if (air.Rooms.Count > 0)
                to.Add("  rooms: " + List(d.Uses.Rooms.Rooms.OrderByDescending(r => r.Room.Cells.Count).Take(Said), r => r.Label + (r.Sign == null ? "" : " (" + r.Sign + ")") + " (" + r.Room.Cells.Count
                    + (r.Uses.Count > 0 ? ": " + List(r.Uses.OrderByDescending(u => u.Value).Take(5), u => u.Key + " " + u.Value) : "") + ")"));
            var carried = d.Uses.Areas.Where(a => a.Grid != null).ToList();
            if (carried.Count > 0)
                to.Add("  sub-grids (what the joints carry): " + Tallied(carried.Select(a => a.Label)));
            if (d.Uses.Spaces.Count > 0)
                to.Add("  craft spaces (open to space): " + List(d.Uses.Spaces, s => string.Format("{0} ({1} cells, {2} open above, {3}{4})", s.Label, s.Cells.Count, Percent(s.Open), Plan.Count(s.Connectors.Count, "connector"), s.Positions > 0 ? ", " + Plan.Count(s.Positions, "landing position") : "")));
            var unexplained = d.Uses.Connectors.Where(c => c.Purpose == "unexplained").ToList();
            if (unexplained.Count > 0)
                to.Add("  unexplained connectors: " + List(unexplained.Take(6), c => c.Block.Key + " on grid " + c.Block.Grid.Index + " at " + Judgement.At(c.Block.Min)));
            var machinery = d.Uses.Areas.Where(a => a.Room == null && a.Grid == null && a.Space == null && !a.IsPainted).ToList();
            if (machinery.Count > 0)
                to.Add("  machinery (outside rooms): " + Tallied(machinery.Select(a => a.Label)));
            to.Add(string.Format("  walk: {0} cells reached from {1}{2}; {3} blocks used in person, {4} out of reach", d.Walk.Reached.Count, Plan.Count(d.Walk.Starts, "place"), d.Walk.Ladders > 0 ? ", " + Plan.Count(d.Walk.Ladders, "ladder") : "",
                d.Walk.Uses.Count(u => !double.IsInfinity(u.Value)), d.Walk.Uses.Count(u => double.IsInfinity(u.Value))));
        }

        static void Works(Design d, List<string> to)
        {
            if (d.Modules.Count > 0)
                to.Add("  modules: " + Tallied(d.Modules.Select(m => m.Kind)) + "; joints " + Tallied(d.Modules.Select(m => m.Joint)) + (d.Modules.Count(m => m.Mixed) is int mixed && mixed > 0 ? "; " + mixed + " mixed-size" : ""));
            var craft = d.Craft.Where(c => !c.IsPart).ToList();
            var held = craft.Where(c => c.Method != "loose").ToList();
            if (craft.Count > 0)
                to.Add("  docked craft: " + held.Count + (held.Count > 0 ? " (" + Tallied(held.Select(c => c.Method)) + "; " + Tallied(held.Select(c => c.Signals.Class)) + ")" : "") + (craft.Count > held.Count ? "; " + Plan.Count(craft.Count - held.Count, "loose grid") : ""));
            if (d.Craft.Count > craft.Count)
                to.Add("  loose parts: " + (d.Craft.Count - craft.Count));
            var s = d.Style;
            to.Add(string.Format("  palette: {0}, {1} cover 95 %; armour {2}", Plan.Count(s.Colours.Count, "colour"), s.Size, List(s.Armour.Select((a, i) => (a, i)), a => string.Format("{0} {1} {2:0.00}", a.i == 0 ? "primary" : a.i == 1 ? "secondary" : "accent", a.a.Name, a.a.Share))));
            var own = s.Purposes.Where(p => s.RoleOf(p.Value.Colour) == "own").ToList();
            if (own.Count > 0)
                to.Add("  own colours by purpose: " + List(own, p => p.Key + " " + p.Value.Name));
            to.Add("  clutter: " + Plan.Count(s.Clutter, "block") + (s.ClutterPerRoomCell is double each ? ", " + each.ToString("0.00") + " per room cell" : ""));
            var c1 = d.Conveyors;
            to.Add(string.Format("  conveyors: {0} (largest {1}), {2}, {3}", Plan.Count(c1.Networks.Count, "network"), Plan.Count(c1.Networks.Count > 0 ? c1.Networks.Max(n => n.Blocks.Count) : 0, "block"), Plan.Count(c1.Sorters.Count, "sorter"), Plan.Count(c1.Sections.Count, "section")));
            foreach (var a in d.Judging.Airlocks)
                to.Add(string.Format("  airlock (room {0}): {1}, {2}; {3}{4}{5}", a.Airlock.Room, Plan.Count(d.Air.Rooms[a.Airlock.Room].Cells.Count, "cell"), a.Works.Count == 0 ? "nothing works it" : List(a.Works, w => w), Plan.Count(a.Commands.Count, "command"),
                    a.Commands.Count > 0 ? " (" + Tallied(a.Commands.Select(c => c.By)) + ")" : "", a.Events.Count > 0 ? "; events: " + List(a.Events, e => e) : ""));
            to.Add(string.Format("  stock: {0} of {1} inventories hold items{2}", d.Stock.Stocked, d.Stock.Inventories, d.Stock.ByCategory.Count > 0 ? "; " + List(d.Stock.ByCategory.Keys, k => k) : ""));
        }
    }
}
