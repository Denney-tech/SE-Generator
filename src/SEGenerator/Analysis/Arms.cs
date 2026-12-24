using System;
using System.Collections.Generic;
using System.Linq;
using Sandbox.Definitions;
using Sandbox.Game.EntityComponents;
using Sandbox.Game.Weapons.Guns;

namespace SEGenerator.Analysis
{
    /// <summary>A design's weapons and defences, and the damage they do to blocks when every shot hits, their first ammunition loaded.</summary>
    public sealed class Arms
    {
        /// <summary>What a family's blocks count as.</summary>
        internal static readonly Dictionary<string, string> Kinds = new Dictionary<string, string>
        {
            ["turrets"] = "turrets", ["fixed guns"] = "fixed weapons", ["launchers"] = "launchers", ["interior turrets"] = "interior turrets", ["decoys"] = "decoys",
        };

        /// <summary>One type of weapon block, all of them together.</summary>
        public sealed class Weapon
        {
            public int Count;
            public string Ammo;
            /// <summary>Damage a shot; and a second, at its fire rate and with its reloads or its capacitor's charging.</summary>
            public double Shot, Burst, Sustained;
            /// <summary>How long its own inventory feeds sustained fire (seconds), and how far it reaches (metres).</summary>
            public double? Feeds;
            public double Range;
        }

        public readonly Tally<string> Counts = new Tally<string>(), Types = new Tally<string>();
        public readonly SortedDictionary<string, Weapon> Weapons = new SortedDictionary<string, Weapon>(StringComparer.Ordinal);
        /// <summary>How far its turrets aim (metres), and the room for ammunition (cubic metres).</summary>
        public readonly double? Range;
        public readonly double Room;
        public double Burst => Weapons.Values.Sum(w => w.Burst);
        public double Sustained => Weapons.Values.Sum(w => w.Sustained);

        internal Arms(List<Stats.Part> parts)
        {
            double size = Sandbox.Game.World.MySession.Static.BlocksInventorySizeMultiplier;
            foreach (var p in parts)
            {
                string kind = p.Block.Subtype.Contains("Flare") ? "flare launchers" : Kinds.TryGetValue(p.Block.Family ?? "", out var k) ? k : null;
                if (kind != null)
                {
                    Counts.Add(kind);
                    Types.Add(p.Block.Key);
                    for (int i = 0; i < (p.Fat?.InventoryCount ?? 0); i++)
                        Room += (double)p.Fat.GetInventoryBase(i).MaxVolume / size;
                    double aim = (p.Block.Def.Game as MyLargeTurretBaseDefinition)?.MaxRangeMeters ?? (p.Block.Def.Game as MyTurretControlBlockDefinition)?.MaxRangeMeters ?? 0;
                    if (aim > 0)
                        Range = Math.Max(Range ?? 0, aim);
                }
                if (p.Block.Def.Game is MyWeaponBlockDefinition block)
                    Count(p, block);
            }
        }

        void Count(Stats.Part p, MyWeaponBlockDefinition block)
        {
            var all = MyDefinitionManager.Static;
            if (!all.TryGetWeaponDefinition(block.WeaponDefinitionId, out var gun) || gun?.AmmoMagazinesId == null || gun.AmmoMagazinesId.Length == 0
                || !all.TryGetDefinition<MyAmmoMagazineDefinition>(gun.AmmoMagazinesId[0], out var magazine) || !all.TryGetAmmoDefinition(magazine.AmmoDefinitionId, out var ammo))
                return;
            var fire = gun.WeaponAmmoDatas != null && (int)ammo.AmmoType < gun.WeaponAmmoDatas.Length ? gun.WeaponAmmoDatas[(int)ammo.AmmoType] : null;
            // a projectile's damage and its explosion's; a missile's explosion, and what a penetrator spends going through blocks
            double shot = ammo is MyProjectileAmmoDefinition bullet ? (double)bullet.ProjectileMassDamage * Math.Max(1, bullet.ProjectileCount) * gun.DamageMultiplier + bullet.ProjectileExplosionDamage
                : ammo is MyMissileAmmoDefinition missile ? (double)missile.MissileExplosionDamage + missile.MissileHealthPool : 0;
            if (fire == null || fire.RateOfFire <= 0 || shot <= 0)
                return;
            double interval = 60.0 / fire.RateOfFire, rate = 1 / interval;
            bool charges = p.Fat != null && p.Fat.Components.TryGet<MyEntityCapacitorComponent>(out var capacitor) && capacitor.FullRechargeTimeMs > 0;
            if (charges)
                rate = 1 / Math.Max(interval, p.Fat.Components.Get<MyEntityCapacitorComponent>().FullRechargeTimeMs / 1000);
            else if (fire.ShotsInBurst > 0)
                rate = fire.ShotsInBurst / (fire.ShotsInBurst * interval + gun.ReloadTime / 1000.0);
            if (!Weapons.TryGetValue(p.Block.Key, out var w))
                Weapons[p.Block.Key] = w = new Weapon();
            w.Count++;
            w.Shot = shot;
            w.Ammo = ammo.Id.SubtypeName;
            w.Range = ammo.MaxTrajectory;
            w.Burst += !charges && fire.ShotsInBurst != 1 ? shot / interval : shot * rate;      // (one shot a reload is no burst)
            w.Sustained += shot * rate;
            double rounds = magazine.Volume > 0 ? (double)block.InventoryMaxVolume / magazine.Volume * magazine.Capacity : 0;
            w.Feeds = rounds > 0 ? rounds / rate : (double?)null;
        }
    }
}
