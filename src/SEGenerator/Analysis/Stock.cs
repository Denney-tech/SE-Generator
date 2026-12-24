using System.Collections.Generic;
using System.Linq;
using SEGenerator.Blueprints;

namespace SEGenerator.Analysis
{
    /// <summary>What the design's inventories hold, in which blocks and rooms: so a style's stocking becomes knobs.</summary>
    public sealed class Stock
    {
        static readonly Dictionary<string, string> Categories = new Dictionary<string, string>
        {
            ["Ore"] = "ore", ["Ingot"] = "ingots", ["Component"] = "components", ["AmmoMagazine"] = "ammunition", ["PhysicalGunObject"] = "hand tools and weapons",
            ["GasContainerObject"] = "gas bottles", ["OxygenContainerObject"] = "gas bottles", ["ConsumableItem"] = "food and consumables",
        };
        static readonly Dictionary<string, string> Holders = new Dictionary<string, string>
        {
            ["CargoContainer"] = "cargo", ["Refinery"] = "refinery", ["Assembler"] = "assembler", ["SurvivalKit"] = "survival kit", ["LargeGatlingTurret"] = "turret",
            ["LargeMissileTurret"] = "turret", ["InteriorTurret"] = "turret", ["Cockpit"] = "seat", ["CryoChamber"] = "seat", ["OxygenTank"] = "tank",
            ["OxygenGenerator"] = "gas generator", ["Reactor"] = "reactor", ["ShipConnector"] = "connector", ["Drill"] = "tool", ["ShipWelder"] = "tool",
            ["ShipGrinder"] = "tool", ["HydrogenEngine"] = "engine",
        };

        public sealed class Category
        {
            /// <summary>How much of each item; how many stacks each kind of block, and each room, holds ("hull" outside the main grid's rooms).</summary>
            public readonly Tally<string> Items = new Tally<string>(), Holders = new Tally<string>(), Where = new Tally<string>();
        }

        public readonly SortedDictionary<string, Category> ByCategory = new SortedDictionary<string, Category>(System.StringComparer.Ordinal);
        /// <summary>Blocks that can hold items, and those that do.</summary>
        public readonly int Inventories, Stocked;

        public Stock(Model model, Air air)
        {
            foreach (var b in model.Blocks)
            {
                var items = b.Items.ToList();
                if (items.Count > 0 || b.Def?.HasInventory == true)
                    Inventories++;
                if (items.Count == 0)
                    continue;
                Stocked++;
                var rooms = b.Grid == air.Grid ? b.Cells().Where(air.RoomOf.ContainsKey).Select(c => air.RoomOf[c]).ToList() : new List<int>();
                foreach (var i in items)
                {
                    string name = Categories.TryGetValue(i.PhysicalContent.TypeId.ToString().Replace("MyObjectBuilder_", ""), out var known) ? known : "other";
                    if (!ByCategory.TryGetValue(name, out var c))
                        ByCategory[name] = c = new Category();
                    c.Items.Add(string.IsNullOrEmpty(i.PhysicalContent.SubtypeName) ? i.PhysicalContent.TypeId.ToString().Replace("MyObjectBuilder_", "") : i.PhysicalContent.SubtypeName, (double)i.Amount);
                    c.Holders.Add(Holder(b));
                    c.Where.Add(rooms.Count > 0 ? "room " + rooms.Min() : "hull");
                }
            }
        }

        static string Holder(Block b) => b.Subtype.Contains("Locker") || b.Subtype.Contains("Stowage") ? "locker" : Holders.TryGetValue(b.Type, out var kind) ? kind : b.Family;
    }
}
