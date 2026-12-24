using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using Sandbox.Definitions;
using Sandbox.Game;
using SEGenerator.Blueprints;
using VRage.Game;

namespace SEGenerator.Building
{
    /// <summary>
    /// The looks a build's blocks come in: which DLCs it may need, and in layers the look wanted: "source" (each block's own), "base"
    /// (the game's), a DLC's name, or "mod:" and a mod's. What's kept of the source changes only where its stage may swap blocks.
    /// </summary>
    public sealed class LookPreferences
    {
        public const string Source = "source", Base = "base";

        readonly Layered<string> m_styles = new Layered<string>(Source);
        HashSet<string> m_dlcs;                 // null: all of them
        string m_asked = "all";

        /// <summary>Nothing is asked for: every block stays in its look.</summary>
        public bool IsDefault => m_asked == "all" && m_styles.All.All(s => s == Source);

        /// <param name="at">"global" or LAYER:NAME.</param>
        public void Set(string at, string style) => m_styles.Set(at, style);

        /// <param name="which">"all", "none", "owned" (this computer's Steam user's), or names with commas between.</param>
        public void Allow(string which)
        {
            m_asked = which;
            m_dlcs = which == "all" ? null : new HashSet<string>(which == "none" ? new string[0] : which == "owned" ? Owned() : which.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries).Select(d => d.Trim()));
        }

        /// <summary>As the generator last asked Steam.</summary>
        static string[] Owned()
        {
            string file = Path.Combine(Paths.Build, "generator", "dlcs-owned.json");
            if (!File.Exists(file))
                throw new UserError("which DLCs are owned isn't known yet: \"python -m generator dlcs owned\" asks Steam; or name them: --dlcs NAME,NAME");
            using (var json = JsonDocument.Parse(File.ReadAllBytes(file)))
                return json.RootElement.GetProperty("owned").EnumerateArray().Select(d => d.GetString()).ToArray();
        }

        /// <summary>A name the game doesn't know is a mistake, not a wish nothing meets.</summary>
        public void Check()
        {
            var dlcs = MyDLCs.DLCs.Values.Select(d => d.Name).ToList();
            var named = m_styles.All.Where(s => s != Source && s != Base && !s.StartsWith("mod:")).Concat(m_asked == "owned" || m_dlcs == null ? Enumerable.Empty<string>() : m_dlcs);
            var wrong = named.Where(d => !dlcs.Contains(d)).Distinct().ToList();
            if (wrong.Count > 0)
                throw new UserError("the game has no DLC called " + string.Join(", ", wrong) + ", only " + string.Join(", ", dlcs.OrderBy(d => d, StringComparer.Ordinal)));
        }

        public bool Allows(MyDefinitionBase d) => m_dlcs == null || d?.DLCs == null || d.DLCs.All(m_dlcs.Contains);

        /// <summary>Whether an armour skin may be used.</summary>
        public bool AllowsSkin(string skin) => m_dlcs == null || string.IsNullOrEmpty(skin)
            || Allows(MyDefinitionManager.Static.GetDefinition(new MyDefinitionId(typeof(MyObjectBuilder_AssetModifierDefinition), skin)));

        /// <summary>The block to use for one: itself or another look of it; null when neither may be used.</summary>
        public BlockDef Choose(BlockDef block, GridKind grid)
        {
            string want = m_styles.Of(block, grid);
            bool own = Allows(block.Game);
            if (own && (want == Source || Has(block, want)))
                return block;
            var others = Looks.Of(block).Where(d => Allows(d.Game)).ToList();
            return others.FirstOrDefault(d => Has(d, want)) ?? (own ? block : others.OrderBy(d => Has(d, Base) ? 0 : 1).FirstOrDefault());
        }

        static bool Has(BlockDef block, string style) => Layered<string>.StylesOf(block.Game).Contains(style);
    }
}
