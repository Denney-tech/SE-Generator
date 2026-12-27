using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Reflection;
using System.Xml.Serialization;
using VRage.Game;

namespace SEGenerator.Editing
{
    /// <summary>A block's settings by name, as its file has them: those a player gives it, each a text, a number, a choice or a yes or no.</summary>
    static class Settings
    {
        const int Longest = 200;                // letters of a text that's still a setting

        // where a block stands, whose it is, and what the game keeps for itself
        static readonly HashSet<string> Hidden = new HashSet<string> { "SubtypeName", "SubtypeId", "EntityId", "Min", "BlockOrientation", "ColorMaskHSV", "SkinSubtypeId", "BuildPercent", "IntegrityPercent", "Owner", "BuiltBy", "ShareMode",
            "DeformationRatio", "MultiBlockId", "MultiBlockIndex", "BlockGeneralDamageModifier", "TopBlockId", "RotorEntityId", "ParentEntityId", "ConnectedEntityId", "Program", "Storage", "CurrentPosition", "Rotation", "Elevation" };

        sealed class Setting
        {
            public string Name;
            public Type Type;
            public Func<object, object> Get;
            public Action<object, object> Set;
            /// <summary>Whether the game writes it: not one that's as usual.</summary>
            public Func<object, bool> IsWritten;
        }

        static readonly Dictionary<Type, Dictionary<string, Setting>> s_of = new Dictionary<Type, Dictionary<string, Setting>>();

        static Dictionary<string, Setting> Of(Type type)
        {
            if (s_of.TryGetValue(type, out var settings))
                return settings;
            const BindingFlags All = BindingFlags.Instance | BindingFlags.Public;
            Setting One(MemberInfo m, Type its, Func<object, object> get, Action<object, object> set)
            {
                var plain = Nullable.GetUnderlyingType(its) ?? its;
                if (Hidden.Contains(m.Name) || !plain.IsEnum && !plain.IsPrimitive && plain != typeof(string) || m.IsDefined(typeof(XmlIgnoreAttribute)))
                    return null;
                var usual = m.GetCustomAttribute<System.ComponentModel.DefaultValueAttribute>();
                var should = type.GetMethod("ShouldSerialize" + m.Name, All, null, new Type[0], null);
                return new Setting { Name = m.Name, Type = plain, Get = get, Set = set, IsWritten = of => (usual == null || !Equals(get(of), usual.Value)) && (should == null || (bool)should.Invoke(of, null)) };
            }
            settings = type.GetFields(All).Select(f => One(f, f.FieldType, f.GetValue, f.SetValue))
                .Concat(type.GetProperties(All).Where(p => p.CanRead && p.CanWrite && p.GetIndexParameters().Length == 0).Select(p => One(p, p.PropertyType, p.GetValue, p.SetValue)))
                .Where(s => s != null).GroupBy(s => s.Name).ToDictionary(g => g.Key, g => g.First());       // (a type's own before one it hides)
            return s_of[type] = settings;
        }

        /// <summary>The settings a block's file has, and what they are.</summary>
        public static Dictionary<string, string> Of(MyObjectBuilder_CubeBlock data)
        {
            var of = new Dictionary<string, string>();
            foreach (var s in Of(data.GetType()).Values)
                if (s.IsWritten(data) && TextOf(s.Get(data)) is string text && text.Length <= Longest)
                    of[s.Name] = text;
            return of;
        }

        /// <summary>Gives a block a setting; why not, where it can't have it.</summary>
        public static string Put(MyObjectBuilder_CubeBlock data, string name, string text)
        {
            if (Hidden.Contains(name))
                return name + " isn't set by hand";
            if (!Of(data.GetType()).TryGetValue(name, out var setting))
                return "it has no setting called " + name;
            if (!(ValueOf(text, setting.Type) is object value))
                return name + " can't be \"" + text + "\"";
            setting.Set(data, value);
            return null;
        }

        static string TextOf(object value) => value is bool yes ? (yes ? "true" : "false") : value is Enum ? value.ToString() : value is IFormattable number ? number.ToString(value is float || value is double ? "R" : null, CultureInfo.InvariantCulture) : value as string;

        /// <summary>A setting's value from its text; null where it can't be one.</summary>
        static object ValueOf(string text, Type type)
        {
            if (type == typeof(string))
                return text;
            try
            {
                return type.IsEnum ? Enum.Parse(type, text, true) : Convert.ChangeType(text, type, CultureInfo.InvariantCulture);
            }
            catch (Exception e) when (e is FormatException || e is OverflowException || e is ArgumentException || e is InvalidCastException)
            {
                return null;
            }
        }
    }
}
