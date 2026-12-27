using System;
using System.Collections.Generic;
using System.Linq;
using SEGenerator.Blueprints;
using VRage.Game;

namespace SEGenerator.Building
{
    /// <summary>What a grid is to its design, for the settings that depend on it.</summary>
    public sealed class GridKind
    {
        /// <summary>The design's class ("freighter"); the grid's size ("Large", "Small"); its role ("main", a "module" on its joints, a "docked" craft).</summary>
        public readonly string Class, Size, Role;

        public GridKind(Model model, Grid grid, string designClass)
        {
            Class = designClass;
            Size = grid.Large ? "Large" : "Small";
            Role = grid == model.Main ? "main" : model.Main.Tree.Contains(grid) ? "module" : "docked";
        }
    }

    /// <summary>
    /// A setting for blocks in layers, broad to specific: the most specific one that covers a block decides. Of the style layer, a block's
    /// own look goes before "dlc", any DLC's block.
    /// </summary>
    public sealed class Layered<T> where T : class
    {
        public const string Global = "global";
        public static readonly IReadOnlyList<string> Levels = new[] { "class", "size", "grid", "style", "family", "purpose", "type", "block" };

        readonly Dictionary<(string level, string name), T> m_set = new Dictionary<(string, string), T>();
        T m_global;

        public Layered(T global) => m_global = global;

        public IEnumerable<T> All => m_set.Values.Append(m_global);

        /// <param name="at">"global" or LAYER:NAME, as "type:Assembler" or "style:dlc".</param>
        public void Set(string at, T value)
        {
            if (at == Global)
            {
                m_global = value;
                return;
            }
            var parts = at.Split(new[] { ':' }, 2);
            string level = parts[0] == "grid size" ? "size" : parts[0] == "grid role" ? "grid" : parts[0];
            if (parts.Length < 2 || parts[1] == "" || !Levels.Contains(level))
                throw new UserError("a layer is global or LAYER:NAME, of " + string.Join(", ", Levels) + ", not \"" + at + "\"");
            m_set[(level, parts[1])] = value;
        }

        public T Of(BlockDef block, GridKind grid)
        {
            foreach (var at in LayersOf(block, grid))
                if (m_set.TryGetValue(at, out var value))
                    return value;
            return m_global;
        }

        /// <summary>The layers a block is covered by, the most specific first.</summary>
        internal static IEnumerable<(string level, string name)> LayersOf(BlockDef block, GridKind grid)
        {
            yield return ("block", block.Key);
            yield return ("type", block.Key.Substring(0, block.Key.IndexOf('/')));
            foreach (string p in block.Use.Purposes ?? new string[0])
                yield return ("purpose", p);
            yield return ("family", block.Use.Family);
            foreach (string s in StylesOf(block.Game))
                yield return ("style", s);
            yield return ("grid", grid.Role);
            yield return ("size", grid.Size);
            yield return ("class", grid.Class);
        }

        /// <summary>The looks a block has: its mod's by name or number, its DLCs' and "dlc", or "base".</summary>
        internal static IEnumerable<string> StylesOf(MyDefinitionBase game)
        {
            bool modded = game.Context != null && !game.Context.IsBaseGame, dlc = game.DLCs?.Length > 0;
            if (modded)
            {
                yield return "mod:" + game.Context.ModName;
                yield return "mod:" + game.Context.ModId;
            }
            foreach (string d in game.DLCs ?? new string[0])
                yield return d;
            if (dlc)
                yield return "dlc";
            else if (!modded)
                yield return "base";
        }
    }
}
