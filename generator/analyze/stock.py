"""Stock: what the design's inventories hold, and where.

Per item category (ore, ingots, components, ammunition, hand tools and weapons, gas bottles, food and
consumables, other): items and amount, and which kinds of block hold them (cargo, lockers, refineries,
assemblers, turrets, seats, tanks ...), and in which rooms. So a style's stocking becomes knobs: how much
(the share of containers that hold anything), what (the categories and their items), and where.
"""
import collections

CATEGORY = {"Ore": "ore", "Ingot": "ingots", "Component": "components", "AmmoMagazine": "ammunition",
            "PhysicalGunObject": "hand tools and weapons", "GasContainerObject": "gas bottles",
            "OxygenContainerObject": "gas bottles", "ConsumableItem": "food and consumables",
            "Package": "other", "Datapad": "other", "PhysicalObject": "other"}


def holder(b):
    if "Locker" in b.subtype or "Stowage" in b.subtype:
        return "locker"
    if b.type == "CargoContainer":
        return "cargo"
    return {"Refinery": "refinery", "Assembler": "assembler", "SurvivalKit": "survival kit",
            "LargeGatlingTurret": "turret", "LargeMissileTurret": "turret", "InteriorTurret": "turret",
            "Cockpit": "seat", "CryoChamber": "seat", "OxygenTank": "tank", "OxygenGenerator": "gas generator",
            "Reactor": "reactor", "ShipConnector": "connector", "Drill": "tool", "ShipWelder": "tool",
            "ShipGrinder": "tool", "HydrogenEngine": "engine"}.get(b.type, b.lib.get("family") or b.type)


INVENTORY_TYPES = {"CargoContainer", "Refinery", "Assembler", "SurvivalKit", "Reactor", "OxygenTank", "OxygenGenerator",
                   "HydrogenEngine", "ShipConnector", "Drill", "ShipWelder", "ShipGrinder", "Cockpit", "CryoChamber",
                   "LargeGatlingTurret", "LargeMissileTurret", "InteriorTurret", "SmallGatlingGun", "SmallMissileLauncher",
                   "SmallMissileLauncherReload", "Parachute", "ConveyorSorter", "Collector", "Searchlight"}


def has_inventory(b):
    """From the block's definition (an inventory size or volume in its stats), else its type."""
    st = (b.d or {}).get("stats", {})
    if any(k in st for k in ("InventorySize", "InventoryMaxVolume", "HasInventory")):
        return st.get("HasInventory", True) is not False
    return b.type in INVENTORY_TYPES


def analyse(model, airres):
    g = model.main
    cats = collections.defaultdict(lambda: {"items": collections.Counter(), "holders": collections.Counter(),
                                            "rooms": collections.Counter()})
    with_inv = stocked = 0
    for b in model.blocks():
        if has_inventory(b) or b.items:
            with_inv += 1
        if not b.items:
            continue
        stocked += 1
        room = None
        if b.grid is g:
            rooms = {airres["room_of"].get(c) for c in b.cells()} - {None}
            room = min(rooms) if rooms else None
        for t, sub, amount in b.items:
            c = cats[CATEGORY.get(t, "other")]
            c["items"][sub or t] += amount
            c["holders"][holder(b)] += 1
            c["rooms"]["room %d" % room if room is not None else "hull"] += 1
    out = {}
    for k, c in sorted(cats.items()):
        out[k] = {"items": {i: round(a, 2) for i, a in c["items"].most_common(12)},
                  "holders": dict(c["holders"].most_common()), "where": dict(c["rooms"].most_common())}
    return {"stocked_blocks": stocked, "inventory_blocks": with_inv,
            "stocked_share": round(stocked / with_inv, 2) if with_inv else None, "categories": out}
