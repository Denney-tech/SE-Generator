using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using Sandbox.Definitions;
using Sandbox.Game;
using SEGenerator.Blueprints;
using SEGenerator.Building;
using VRage;
using VRage.Game;

namespace SEGenerator.Serving
{
    /// <summary>What there is to choose from: the settings, the blocks, the looks and the DLCs.</summary>
    static class Lists
    {
        public static void Add(Server server)
        {
            server.On("/api/schema", a => Answer.Json(Schema()), inGame: true);
            server.On("/api/catalogue", a => Answer.Json(Blocks(a["size"] == "Small" ? MyCubeSize.Small : MyCubeSize.Large)), inGame: true);
            server.On("/api/dlcs-owned", a =>
            {
                var (owned, asked) = OwnedDlcs.Get(a["refresh"] == "1", out bool stale);
                return Answer.Json(new { owned, @checked = asked, stale });
            });
        }

        static object Schema()
        {
            object Of(string name)
            {
                string file = Path.Combine(Paths.Data, name + ".json");
                return File.Exists(file) ? JsonSerializer.Deserialize<JsonElement>(File.ReadAllBytes(file)) : (object)new { };
            }
            return new { classes = Of("classes"), roles = Of("roles"), knobs = Of("knobs"), styles = Styles(), dlcs = Dlcs().Select(d => new { d.id, d.name, d.blocks, d.skins }) };
        }

        static IEnumerable<MyCubeBlockDefinition> All => MyDefinitionManager.Static.GetAllDefinitions().OfType<MyCubeBlockDefinition>().Where(d => d.Public);

        /// <summary>The looks blocks come in: the base game's, each DLC's and each loaded mod's, with how many blocks have it.</summary>
        public static List<object> Styles()
        {
            var count = All.GroupBy(d => StyleOf(d)).ToDictionary(g => g.Key, g => g.Count());
            return StyleNames().Select(s => (object)new { s.id, s.name, blocks = count[s.id] }).ToList();
        }

        public static List<(string id, string name)> StyleNames()
        {
            var names = Dlcs().ToDictionary(d => d.id, d => d.name);
            var order = new[] { LookPreferences.Base }.Concat(names.Keys).ToList();
            return All.Select(StyleOf).Distinct().OrderBy(s => order.Contains(s) ? order.IndexOf(s) : int.MaxValue).ThenBy(s => s, StringComparer.Ordinal)
                .Select(s => (s, s == LookPreferences.Base ? "Base game" : names.TryGetValue(s, out string n) ? n : s.StartsWith("mod:") ? "Mod: " + s.Substring(4) : s)).ToList();
        }

        /// <summary>A block's look, by the name --style takes.</summary>
        public static string StyleOf(MyDefinitionBase d) => Layered<string>.StylesOf(d).First();

        /// <summary>The DLCs a block or a skin needs, in the game's order.</summary>
        public static List<(string id, string name, int blocks, int skins)> Dlcs()
        {
            var blocks = All.SelectMany(d => d.DLCs ?? new string[0]).GroupBy(d => d).ToDictionary(g => g.Key, g => g.Count());
            var skins = MyDefinitionManager.Static.GetAssetModifierDefinitions().SelectMany(d => d.DLCs ?? new string[0]).GroupBy(d => d).ToDictionary(g => g.Key, g => g.Count());
            int Of(Dictionary<string, int> all, string id) => all.TryGetValue(id, out int n) ? n : 0;
            return MyDLCs.DLCs.Values.OrderBy(d => d.Order).ThenBy(d => d.Name, StringComparer.Ordinal).Select(d => (d.Name, MyTexts.GetString(d.DisplayName), Of(blocks, d.Name), Of(skins, d.Name)))
                .Where(d => d.Item3 + d.Item4 > 0).ToList();
        }

        /// <summary>The blocks that can be placed on a grid of a size, by family.</summary>
        static List<object> Blocks(MyCubeSize size) => All.Where(d => d.CubeSize == size).Select(d => (d, key: BlockDef.KeyOf(d.Id))).Select(d => (d.d, d.key, family: Library.Of(d.d, d.key).Family))
            .OrderBy(d => d.family, StringComparer.Ordinal).ThenBy(d => d.d.DisplayNameText, StringComparer.CurrentCultureIgnoreCase)
            .Select(d => (object)new { d.key, name = d.d.Id.SubtypeName, label = d.d.DisplayNameText, d.family, size = new[] { d.d.Size.X, d.d.Size.Y, d.d.Size.Z }, dlcs = d.d.DLCs ?? new string[0] }).ToList();
    }
}
