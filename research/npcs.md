# NPC characters on a grid: research pass (2026-10-01)

The owner asked whether the game's NPC characters (the ones that appear at economy trade stations) could be put on a
generated grid as its crew or passengers. This is what the decompiled game (SE_VERSION 1210014, the se-dev-game-code
skill) shows. Nothing was built or run in game.

## How the game does it today

- **The system:** `SpaceEngineers.Game.AI.MyBotAnchorComponent` (a session component) keeps a set of anchors (`IBotAnchor`).
  `MyGridBotPopulator` spawns humanoid bots for each anchor when a player comes within its trigger radius, and despawns
  them past its despawn radius. Settings come from `MySessionComponentNPCSpawnerDefinition`: despawn distances, the update
  interval, how long a seat stays reserved.
- **Who gets an anchor:**
  - **Faction trade stations** (`MyStationBotAnchor`): each economy station's safe zone, with a bot count from the faction.
  - **Spawn groups** (`MySpawnGroupBotAnchor`): grids the game creates from a spawn group (encounters, cargo ships and the
    like) whose prefab has `MaxNPCCount` above 0 (`MyObjectBuilder_PrefabDefinition.MaxNPCCount`, overridable per spawn
    group), owned by an NPC faction that has bot subtypes.
  - **Nothing else:** a blueprint a player pastes or projects never gets an anchor, so it gets no NPCs.
- **What the bots are:** `MyHumanoidBot`s of the faction type's `BotSubtypes` (default `Astronaut` and `Female_Astronaut`),
  in the faction's suit colour and skins (`MyNpcAssetModifierComponent`), with faction loot in their inventory.
- **Where they go:**
  - First, the anchor grid's free seats (`EnumerateAvailableCockpits`): every functional `MyCockpit` that isn't a cryo
    chamber and doesn't fly the ship (`EnableShipControl` false), with no pilot. That's desks with chairs, passenger
    seats, couches, consoles: what the analysis calls work stations that don't fly it, plus passenger seats. They're seated
    with a "CockpitBehavior" behaviour tree.
  - Else `NPCSpawnPointsOverride`: positions listed on the prefab (or the spawn group).
- **The blueprint format can carry them:** `MyObjectBuilder_ShipBlueprintDefinition` inherits `MaxNPCCount` and
  `NPCSpawnPointsOverride` from the prefab definition. A paste ignores them, but they're legal fields a blueprint can hold.
- **A script can spawn one:** `MyVisualScriptLogicProvider.SpawnBot(subtype, position[, direction, up, name])` calls
  `MyAIComponent.SpawnNewBot` directly. Mods use `MyVisualScriptLogicProvider` widely; this method's place on the mod
  whitelist is still to be confirmed. `IMyCockpit` (ModAPI) can seat a character (`AttachPilot`).

## What the generator could do

1. **Write crew posts into the blueprint** (cheap, safe). The crew and passenger complements decide how many people a
   design carries and where they are: work stations, passenger seats, beds and pods. The export can write them as
   `MaxNPCCount` and `NPCSpawnPointsOverride` (positions in the grid's frame). The game ignores them on a paste, so it's
   metadata a mod or plugin can read, and it's exactly what the prefab path below needs.
2. **Spawn as an NPC encounter** (vanilla mechanism, mod only). The generator already writes mods (the `--respawn` export).
   A generated design published as a prefab plus a spawn group, owned by an NPC faction with `MaxNPCCount` set, gets
   seated, faction-dressed NPCs when the game spawns it. Good for generated NPC fleets (Phase 4); not for the player's
   own ship, which the game never anchors.
3. **A small mod for the player's own grids** (needs a test). It would read the posts from (1) on a grid the player
   owns, spawn bots there with `SpawnBot`, and seat them at work stations with `AttachPilot`. It needs checking:
   - the whitelist;
   - how the bots behave (roaming, idling, combat against players of other factions);
   - multiplayer sync, and keeping them across saves;
   - performance.
4. **A plugin** (Pulsar on the client, Magnetar on a server): register a `MySpawnGroupBotAnchor` for any grid through
   Harmony. That uses the game's own populator, seats and despawning unchanged. It's the most faithful route, but
   unsandboxed code and plugin-only, so it's for our own testing (the SeMcp plugin could prototype it; changes that
   touch a world need the owner's go-ahead first).

**Recommendation:** do (1) as part of the crew and passenger complements (Phase 3). That gives (2) to Phase 4's NPC fleets
for free, and leaves (3) or (4) as an experiment once the owner wants NPCs aboard his own ships. In-game tests only from
Phase 3, with the owner.
