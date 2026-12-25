using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using SEGenerator.Analysis;
using SEGenerator.Blueprints;
using VRageMath;

namespace SEGenerator.Serving
{
    /// <summary>What the analysis makes of a design, as the page shows it: the text, the overlay over the picture, and the report its tables read.</summary>
    static class Findings
    {
        const int Keeps = 24;
        static readonly List<(string of, byte[] found)> s_kept = new List<(string, byte[])>();

        /// <param name="fresh">Analyse it again, whatever is kept.</param>
        public static byte[] Of(string source, bool fresh)
        {
            string of = Sources.Stamp(source) + "|" + Corrections.Stamp(source);
            int at = s_kept.FindIndex(k => k.of == of);
            if (at >= 0 && !fresh)
                return s_kept[at].found;
            var clock = System.Diagnostics.Stopwatch.StartNew();
            var design = new Design(Model.Read(source));
            var report = Report(design);                                    // (all of it is worked out here)
            var found = Answer.Bytes(new { text = Summary.Of(design, source, clock.Elapsed.TotalSeconds), overlay = Overlay(design), report });
            if (at >= 0)
                s_kept.RemoveAt(at);
            s_kept.Add((of, found));
            if (s_kept.Count > Keeps)
                s_kept.RemoveAt(0);
            return found;
        }

        static int[] C(Vector3I c) => new[] { c.X, c.Y, c.Z };
        static object B(Block b) => new object[] { b.Grid.Index, C(b.Min), b.Key, b.Family };
        static string R(int room) => room < 0 ? "space" : "room " + room;
        static double Round(double v, int digits = 3) => Math.Round(v, digits);
        static Dictionary<string, double> D(Tally<string> t) => t.Ranked.ToDictionary(v => v.Key, v => v.Value);

        /// <summary>The areas, the walk and the directions, in metres where the design stands in the viewer.</summary>
        static object Overlay(Design d)
        {
            var g = d.Model.Main;
            double[] V(Vector3D v) => new[] { Round(v.X), Round(v.Y), Round(v.Z) };
            double[] At(Vector3D cell) => V(Vector3D.Transform(cell * g.CellSize, g.Pose));
            double[] Way(Vector3D way)
            {
                var v = Vector3D.TransformNormal(way, g.Pose);
                return new[] { v.X, v.Y, v.Z };
            }
            var f = d.Frame;
            int side = Bank.MirrorAxis(d);
            Vector3D across = Vector3D.Zero, point = Vector3D.Zero;
            across.SetDim(side, 1);
            point.SetDim(side, d.PlaneOf(side));
            return new
            {
                cell = g.CellSize,
                rooms = d.Uses.Areas.Select(a => new { label = a.Label, kind = a.Kind, room = a.Room?.Index, deck = d.Plan.Decks.Of(a.Cells), grid = a.Grid?.Index, machinery = a.Room == null && a.Grid == null && a.Space == null && !a.IsPainted,
                    open = a.Space != null, cells = a.Cells.Sorted().Select(c => At(c)) }),
                walk = d.Walk.Reached.Sorted().Select(c => At(c)),
                frame = new { forward = Way(Base6Directions.GetVector(f.Forward)), up = Way(Base6Directions.GetVector(f.Up)), mirror_normal = Way(across), mirror_point = At(point), centre = At((new Vector3D(g.Min) + new Vector3D(g.Max)) / 2) },
            };
        }

        static object Report(Design d) => new
        {
            name = d.Model.File.Name, grids = d.Model.Grids.Count, unknown_blocks = d.Model.Unknown,
            layout = new { rooms = d.Uses.Rooms.Rooms.Select(r => new { room = r.Index, label = r.Label, kind = r.Kind, cells = r.Room.Cells.Count, signage = r.Sign, zones = r.Uses.Count > 0 ? r.Uses : null, doors = r.Doors }) },
            hypotheses = Calls(d).ToList(), corrections = d.Corrections.All.Select(r => Correction(d, r)).Where(r => r != null), plan = Plan(d), stats = Stats(d),
            modules = new
            {
                docked = new
                {
                    craft = d.Craft.Where(c => !c.IsPart).Select(c => new { index = c.Grid.Index, length_m = Round(c.Length, 1), height_m = Round(c.Height, 1), width_m = Round(c.Width, 1), at = new { face = c.At.Face, station = Round(c.At.Station, 2) },
                        method = c.Method, inside = c.Inside, @class = c.Signals.Class, top_role = c.Roles.Mix.Select(r => r.Key).FirstOrDefault() }),
                },
            },
        };

        /// <summary>A correction by what it's about now: a room by its number. Null for a room that's gone.</summary>
        static object Correction(Design d, Corrections.Row r)
        {
            object value = r.Value;
            if (r.Kind == "room kind" && r.At is Vector3I at)
                return d.Air.RoomOf.TryGetValue(at, out int room) ? new { kind = r.Kind, subject = room, at = C(at), value } : null;
            return r.At is Vector3I cell ? new { kind = r.Kind, at = C(cell), value } : (object)new { kind = r.Kind, subject = r.Subject, value };
        }

        /// <summary>The analysis's calls and the owner's words over them, those the page shows.</summary>
        static IEnumerable<object> Calls(Design d)
        {
            var j = d.Judging;
            foreach (var r in j.Rooms)
            {
                int room = int.Parse(r.About);
                var others = r.Others.Select(o => new { value = o.value, confidence = Round(o.sure) });
                yield return new { kind = r.Kind, subject = room, value = r.Read ?? r.Value, confidence = Round(r.Read == null ? r.Sure : r.ReadSure), evidence = r.Why, alternatives = others, by = "analysis" };
            }
            var g = d.Model.Main;
            foreach (var s in j.Symmetry)
            {
                // where the plane stands in the viewer; none for a grid askew in it
                object View(double plane)
                {
                    Vector3D way = Vector3D.Zero;
                    way.SetDim(s.Axis, 1);
                    var normal = Vector3D.TransformNormal(way, g.Pose);
                    int along = Enumerable.Range(0, 3).OrderByDescending(i => Math.Abs(normal.GetDim(i))).First();
                    return Math.Abs(normal.GetDim(along)) < 0.999 ? null : new { axis = "xyz"[along].ToString(), at = Round(Vector3D.Transform(way * plane * g.CellSize, g.Pose).GetDim(along)) };
                }
                object Value(Symmetry x, bool isOwners) => new { role = x.Role, plane = x.Plane, view = View(x.Plane), skin = Round(x.Skin), inside = Round(x.Inside), strict = Round(x.Strict), mirrored = x.Mirrored, on = isOwners ? x.Mirrored : (bool?)null };
                var read = s.IsTold ? new Symmetry(d, s.Axis, asRead: true) : s;
                string axis = "xyz"[s.Axis].ToString();
                if (s.IsTold)
                {
                    yield return new { kind = "mirror", subject = axis, value = Value(read, false), confidence = Round(read.Skin), corrected = true, by = "analysis" };
                    yield return new { kind = "mirror", subject = axis, value = Value(s, true), confidence = 1.0, by = "owner" };
                }
                else
                    yield return new { kind = "mirror", subject = axis, value = Value(s, false), confidence = Round(s.Skin), by = "analysis" };
            }
            var c = j.Complement;
            object Complement(string subject, object value) => new { kind = "complement", subject, value, confidence = 0.7, by = "analysis" };
            yield return Complement("crewing", new { kind = c.Crewing, remote = c.Remote, ai = c.Automatic, why = Summary.CrewingWhy(d) });
            yield return Complement("crew", new { count = c.Crew, tier = c.CrewTier, counts = new Dictionary<string, object> { ["beds by room"] = c.Beds } });
            yield return Complement("passengers", new { count = c.Passengers, tier = c.PassengerTier });
        }

        static object Plan(Design d)
        {
            var p = d.Plan;
            double cell = d.Model.Main.CellSize;
            var air = d.Air.Rooms;
            object Was((string name, string role)? w) => w is (string name, string role) ? new { name, role } : null;
            string[] RoomsOf(IEnumerable<int> rooms) => rooms.Select(R).ToArray();
            return new
            {
                rooms = d.Uses.Rooms.Rooms.Select((r, i) =>
                {
                    var at = i < p.Decks.Rooms.Count ? p.Decks.Rooms[i] : null;
                    return new
                    {
                        index = i, kind = r.Label, signage = r.Sign, cells = r.Room.Cells.Count, @sealed = r.Room.Sealed, doors = r.Doors, blocks = p.Rooms[i].Blocks.Select(B), walls = p.Rooms[i].Walls.Select(B), structure = D(p.Rooms[i].Structure),
                        compartment = r.Room.Compartment, shares_air = Enumerable.Range(0, air.Count).Where(o => o != i && air[o].Compartment == r.Room.Compartment), deck = at?.Deck, decks = at?.Spans ?? new int[0], floor = at?.Floor, height = at?.Height,
                        neighbours = (at?.Neighbours ?? new (int, string)[0]).Select(n => new { to = R(n.room), by = n.by }),
                    };
                }),
                zones = p.Zones.Select(z => new
                {
                    id = z.Id, kind = z.Kind, level = z.Members == null ? "zone" : "group", type = z.Type, parent = z.Parent, members = z.Members?.Select(m => m.Id), rooms = RoomsOf(z.Rooms), blocks = z.Members == null ? z.Blocks.Select(B) : new object[0],
                    block_count = z.Blocks.Count, cells = z.Size, why = z.Why, overlaps = z.Overlaps.Select(o => o.Id), deck = z.Deck, circulation_cells = z.WayCells, tag = z.Way?.Tag, at = z.Way?.Cells.Sorted().Select(C),
                    cell = z.Area?.Room != null && z.Cells.Count > 0 ? C(z.Cells.Sorted().First()) : null, was = z.Area?.Was,
                }),
                decks = p.Decks.Levels.Select(l => new
                {
                    deck = l.Key, metres = Round(l.Value * cell, 2), rooms = RoomsOf(p.Decks.Rooms.Select((r, i) => (r, i)).Where(r => r.r.Deck == l.Key).Select(r => r.i)),
                    kinds = p.OnDeck(l.Key).ToDictionary(k => k.kind, k => k.count),
                }),
                sections = p.Sections.Select((s, i) => new
                {
                    id = "section " + (i + 1), name = s.Name, role = s.Role, stations = new[] { s.Aft, s.Fore }, was = Was(s.Was), corrected = s.Was != null,
                    levels = s.Levels.Select(l => new { level = l.Lowest, metres = Round(l.Lowest * cell, 2), kind = l.IsGallery ? "gallery" : "deck", name = l.Name, role = l.Role, roles = D(l.Roles), cells = l.Cells.Count, at = l.Cells.Sorted().Select(C), was = Was(l.Was), corrected = l.Was != null }),
                }),
            };
        }

        static object Stats(Design d)
        {
            var s = d.Stats;
            var p = s.Power;
            Dictionary<string, double> Each(Func<string, double> of) => Analysis.Stats.Ways.ToDictionary(w => w, of);
            var three = p.Thrust[Analysis.Stats.Place.Space].Total >= p.Thrust[Analysis.Stats.Place.Air].Total ? Analysis.Stats.Place.Space : Analysis.Stats.Place.Air;
            var burn = Analysis.Stats.Diagonals.OrderByDescending(w => w.Sum(x => p.Thrust[three][x])).First();
            var loads = new[] { s.Loads[0], s.Loads[2] };
            object Run(string way, Analysis.Stats.Load l) => s.ToSpeed(way, l) is (double seconds, double metres) ? new { @case = l.Name, s = (double?)seconds, m = (double?)metres } : new { @case = l.Name, s = (double?)null, m = (double?)null };
            return new
            {
                mass = s.Mass, inventory_m3 = s.Inventory, loads = s.Loads.Select(l => new { @case = l.Name, mass = l.Mass }), unknown_blocks = d.Model.Unknown.Values.Sum(),
                thrust = s.Rated.ToDictionary(w => w.Key, w => D(w.Value)), thrust_space = D(s.Thrust[Analysis.Stats.Place.Space]), thrust_air = D(s.Thrust[Analysis.Stats.Place.Air]),
                accel = s.Loads.Select(l => new { @case = l.Name, space = Each(w => s.Acceleration(Analysis.Stats.Place.Space, w, l)), air = Each(w => s.Acceleration(Analysis.Stats.Place.Air, w, l)) }),
                gravity = s.Loads.Select(l => new { @case = l.Name, air = s.Holds(Analysis.Stats.Place.Air, l), airless = s.Holds(Analysis.Stats.Place.Space, l) }),
                turning = new { gyros = s.Gyros, torque = s.Torque, torque_used = s.TorqueUsed, max_deg_s = MathHelper.ToDegrees(s.TopTurn), axes = s.Turns.ToDictionary(t => t.Key, t => new { deg_s2 = MathHelper.ToDegrees(t.Value), turn90_s = s.QuarterTurn(t.Key).seconds, s.QuarterTurn(t.Key).capped }) },
                speed = new { max_m_s = s.TopSpeed, to_top = loads.Select(l => Run("forward", l)), stop = loads.Select(l => Run("back", l)) },
                power = new
                {
                    sources = D(p.Sources), sustained = p.Sustained, with_batteries = p.Sustained + p.BatteryOut, storage_mwh = p.Stored, battery_out = p.BatteryOut, battery_in = p.BatteryIn, recharge_efficiency = p.Kept, idle = D(p.Idle), idle_total = p.Idle.Total,
                    max = D(p.Most), max_total = p.Most.Total, three_directions = new { directions = burn.Where(w => p.Thrust[three][w] > 0), draw = burn.Sum(w => p.Thrust[three][w]) },
                    budget = p.Budgets.Select(b => new { name = b.Name, what = b.What, draw = b.Draw, state = b.State == Power.State.Covered ? "covered" : b.State == Power.State.Batteries ? "batteries" : "brown-out", short_mw = b.Short, batteries_last_s = b.Lasts,
                        batteries_alone_s = b.Alone, recharge_mw = b.Recharge }),
                },
                jump = s.Jumps == null ? null : new { drives = s.Jumps.Drives, one_charge_s = s.Jumps.One, all_charge_s = s.Jumps.All, charge_input_mw = s.Jumps.Input, spare_mw = s.Jumps.Spare, min_km = s.Jumps.Shortest / 1000, rated_mass_t = s.Jumps.Rated / 1000,
                    ranges = s.Jumps.Longest.Select(l => new { @case = l.load.Name, km = l.metres / 1000 }) },
                fuel = new
                {
                    gases = s.Fuel.Gases.ToDictionary(g => g.Name, g => new { tanks = g.Tanks, stored_l = g.Stored, engine_buffer_l = g.Buffer, generators_ls = g.Made, engines_ls = g.Engines, thrust_ls = Each(w => g.Thrust[w]),
                        scenarios = g.Rates.Select(r => new { name = r.Name, what = r.What, rate_ls = r.Litres, tanks_last_s = r.Lasts, with_generators_s = r.WithGenerators, sustained = r.Sustained }) }),
                    items = s.Fuel.Items.ToDictionary(i => i.Key, i => new { reactors = i.Value.Reactors, output_mw = i.Value.Output, per_hour_kg = i.Value.PerHour, held_kg = i.Value.Held, held_s = i.Value.Lasts }),
                },
                solar = s.Sunlight == null ? null : new { panels = s.Sunlight.Panels, rated_mw = s.Sunlight.Rated, best_mw = s.Sunlight.Best, average_mw = s.Sunlight.Average, overhead_mw = s.Sunlight.Overhead },
                combat = new { counts = D(s.Arms.Counts), by_type = D(s.Arms.Types), longest_range_m = s.Arms.Range, ammo_m3 = s.Arms.Room, damage = new { burst_dps = s.Arms.Burst, sustained_dps = s.Arms.Sustained,
                    weapons = s.Arms.Weapons.ToDictionary(w => w.Key, w => new { count = w.Value.Count, shot = w.Value.Shot, burst_dps = w.Value.Burst, sustained_dps = w.Value.Sustained, fire_s = w.Value.Feeds, range_m = w.Value.Range, ammo = w.Value.Ammo }) } },
                wheels = s.Wheels == null ? null : Of(s.Wheels),
            };
        }

        static object Of(Wheels w)
        {
            if (w.All.Count == 0)
                return new { wheels = 0, mounts = D(w.Mounts) };
            object Run(Wheels.Run r) => r == null ? null : new { t_to = r.To, top_m_s = r.Top, tipped = r.Tipped };
            object Bench(Wheels.Bench b) => b == null ? null : new { sag = b.Sag, travel = b.Travel, load_kg = b.Holds, bottomed = b.Bottomed, accel = Run(b.Driven), assisted = Run(b.Assisted) };
            double[] Span(Func<Wheels.Wheel, double> of) => new[] { w.All.Min(of), w.All.Max(of) };
            double mass = w.Weight / Analysis.Stats.G;
            return new
            {
                wheels = w.All.Count, mounts = D(w.Mounts), sizes = w.All.GroupBy(Summary.SizeOf).OrderByDescending(g => g.Count()).ToDictionary(g => g.Key, g => g.Count()), driving = w.Driving.Count(), steering = w.Steering.Count(), max_steer_deg = MathHelper.ToDegrees(w.Steer), wheelbase_m = w.Wheelbase, track_m = w.Track,
                axles = w.Axles.Select(a => new { station_m = a.Station, wheels = a.Wheels, drive = a.Drive, steer = a.Steer }), speed = new { configured_m_s = w.Cap, max_m_s = w.MostCap, limit_m_s = w.Limit },
                power_mw = new { idle = w.Idle, configured = w.Draw, max = w.MostDraw }, drive = new { configured = w.Push, max = w.MostPush },
                settings = new { power = Span(x => x.Live.Power), strength = Span(x => x.Live.GetStrengthForTerminal() / 100), friction = Span(x => x.Live.Friction) },
                assist = new { forward_n = w.Assist["forward"], brake_n = w.Assist["brake"], down_n = w.Assist["down"], lift_n = w.Assist["lift"], forward_m_s2 = w.Assist["forward"] / mass, down_share = w.Assist["down"] / w.Weight,
                    lift_share = w.Assist["lift"] / w.Weight, can_fly = w.Assist["lift"] >= w.Weight },
                unknown = new string[0], bench = w.Set == null ? null : new { set = Bench(w.Set), max = Bench(w.Most) }, bench_skipped = w.Skipped,
            };
        }
    }
}
