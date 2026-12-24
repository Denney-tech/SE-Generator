using System.Collections.Generic;
using System.Linq;
using SEGenerator.Blueprints;

namespace SEGenerator.Analysis
{
    /// <summary>A design read back into the measures its knobs set: each stage takes what those before it found.</summary>
    public sealed class Design
    {
        public readonly Model Model;
        /// <summary>The main grid's frame, and every grid's by its index.</summary>
        public readonly Frame Frame;
        public readonly Dictionary<int, Frame> Frames;
        /// <summary>The main grid's likeness across planes normal to X, Y and Z.</summary>
        public readonly IReadOnlyList<Mirror> Mirrors;
        public readonly Automation Automation;
        public readonly List<Lift> Lifts;
        public readonly Air Air;
        public readonly Shell Shell;
        /// <summary>The design's own class, without docked craft, and the roles of all its blocks.</summary>
        public readonly ClassSignals Signals;
        public readonly Roles Roles;
        public readonly Crew Crew;
        public readonly Conveyors Conveyors;
        public readonly List<Airlock> Airlocks;
        public readonly List<Module> Modules;
        public readonly List<Craft> Craft;
        public readonly Stock Stock;
        public readonly Style Style;

        Walk m_walk;
        /// <summary>Asked of the game's physics the first time it's wanted.</summary>
        public Walk Walk
        {
            get
            {
                if (m_walk == null)
                    using (var scene = new Scene(Model))
                        m_walk = new Walk(Model, Frame, Air, scene);
                return m_walk;
            }
        }

        Stats m_stats;
        /// <summary>Asked of the design alive in the game, everything on, the first time it's wanted.</summary>
        public Stats Stats
        {
            get
            {
                if (m_stats == null)
                    using (var scene = new Scene(Model, running: true))
                        m_stats = new Stats(Model, Frame, scene);
                return m_stats;
            }
        }

        public Design(Model model)
        {
            Model = model;
            Frame = new Frame(model.Main);
            Frames = Frame.All(model, Frame);
            Mirrors = Enumerable.Range(0, 3).Select(a => new Mirror(model.Main, a)).ToList();
            Automation = new Automation(model);
            Lifts = Lift.Find(model, Frame.Up, Automation);
            Air = new Air(model.Main, Lift.Shafts(Lifts));             // (a lift's shaft parts the floors it serves)
            Shell = new Shell(model.Main, Frame, Air.Envelope);
            Signals = new ClassSignals(model.Main.Tree.SelectMany(g => g.Blocks).ToList(), model.Main.Data.IsStatic, model.Main);
            Roles = new Roles(model.Blocks.ToList());
            Crew = new Crew(model);
            Conveyors = new Conveyors(model);
            Airlocks = Airlock.Find(Air, Automation);
            Modules = Module.Find(model, Frame);
            Craft = Analysis.Craft.Find(model, Frame);
            Stock = new Stock(model, Air);
            Style = new Style(model, Air);
        }
    }
}
