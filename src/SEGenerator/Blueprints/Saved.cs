using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using VRage.Game;
using VRage.Game.ObjectBuilders.ComponentSystem;
using VRage.ObjectBuilders;

namespace SEGenerator.Blueprints
{
    /// <summary>Parts of a block's saved data, wherever its type keeps them: in fields of its own or in its components.</summary>
    static class Saved
    {
        static readonly Dictionary<(Type, Type), FieldInfo[]> s_fields = new Dictionary<(Type, Type), FieldInfo[]>();

        public static IEnumerable<T> Of<T>(MyObjectBuilder_CubeBlock block) where T : MyObjectBuilder_Base
        {
            var components = (block.ComponentContainer?.Components)?.Select(c => (object)c.Component).Where(c => c != null).ToList() ?? new List<object>();
            return new object[] { block }.Concat(components).SelectMany(h => Fields(h.GetType(), typeof(T)).Select(f => f.GetValue(h))).Concat(components).OfType<T>();
        }

        public static IEnumerable<MyObjectBuilder_InventoryItem> Items(MyObjectBuilder_InventoryBase inventory) => inventory is MyObjectBuilder_InventoryAggregate many
            ? (many.Inventories ?? new List<MyObjectBuilder_InventoryBase>()).SelectMany(Items) : (inventory as MyObjectBuilder_Inventory)?.Items ?? Enumerable.Empty<MyObjectBuilder_InventoryItem>();

        static FieldInfo[] Fields(Type holder, Type wanted)
        {
            if (!s_fields.TryGetValue((holder, wanted), out var fields))
                s_fields[(holder, wanted)] = fields = holder.GetFields().Where(f => wanted.IsAssignableFrom(f.FieldType)).ToArray();
            return fields;
        }
    }
}
