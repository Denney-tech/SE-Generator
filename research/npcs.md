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

## Follow-up: player factions, a mod of our own, and existing mods (2026-10-01)

The owner asked: can a player-owned faction have NPCs that spawn on its own grids (with `MaxNPCCount` set), and if not,
can a mod do it, or does a recent mod already?

**Vanilla: no.**
- **Anchors:** a grid only gets NPCs through an anchor. There are two kinds:
  - **NPC trade stations:** the faction's economy stations.
  - **Spawn groups:** grids the game's own spawners create, and only those. The `OnSpawnGroupGridsCreated` hook fires
    only from the encounter generator, the neutral (cargo) ship spawner, the global and planetary encounter
    generators, and the contract systems. Each passes the NPC identity it spawned for.
- **Player grids:** nothing a player does creates an anchor. Pasting, projecting and building don't, so a blueprint's
  `MaxNPCCount` is ignored. The 1.210 docs for `SessionComponentNPCSpawner` say the same: player grids get no NPCs.
- **"NPC" faction members:** the "NPC" members a faction can be given (`IMyFactionCollection.AddNewNPCToFaction`,
  `CreateNPCFaction`) are identities only. No bot is ever made for them, as the owner found.

**A mod: yes, and it's proven.**
- **The API:** the mod whitelist allows every type in `Sandbox.Game` (ModApiWhitelist.txt), which includes
  `MyVisualScriptLogicProvider`.
  - `SpawnBot(subtype, position, forward, up, name)` makes a native humanoid bot.
  - `IMyCockpit.AttachPilot` seats it.
  - `MyAPIGateway.Session.Factions.AddPlayerToFaction` puts it in the player's faction.
- **Proof:** JSBotSpawner (below) does exactly this, on dedicated servers too.
- **The native Astronaut bot** (`Bots.sbc`) already behaves like crew. Its `AstronautBehavior` tree picks by weights
  between sitting in a nearby seat, walking to a terminal block and playing an emote there, greeting players, and
  wandering. It opens doors and is invulnerable by default. `TargetCharacters` is on, which needs checking for
  friendly fire.
- **A crew mod of our own would:**
  - read the crew and passenger posts the generator writes (`MaxNPCCount`, `NPCSpawnPointsOverride`) or count beds and
    pods;
  - spawn that many bots when a player comes near, as the game's populator does;
  - seat them at work stations, add them to the grid owner's faction, and despawn or keep them like the game does.

**Existing mods** (searched 2026-10-01; downloaded without subscribing, to read their code):

| Mod | Updated | What it does | Bots |
|---|---|---|---|
| [MyCrew](https://steamcommunity.com/sharedfiles/filedetails/?id=3588218990) | Nov 2025 (before native bots) | Crew for the player's own grids. Each crew member needs a bed and a cryo pod, plus a pressurised vent and an antenna named Yavin4 or HomeOne (20 km+). Crew work at consoles and relax on seats and couches. Battle-stations and hyperspace alerts; crew transfer between grids. WIP. | AiEnabled (`RemoteBotAPI`) |
| [AiEnabled v1.9](https://steamcommunity.com/sharedfiles/filedetails/?id=2596208372) | Jan 2026 (1.9.11, before 1.209) | The bot framework MyCrew and Crew Enabled use. Not updated since the native bots arrived. | its own |
| [JSBotSpawner](https://steamcommunity.com/sharedfiles/filedetails/?id=3774161250) | Sep 2026 | Bots from a block in a room: room walkers, merchants, lore, farmers, a weld/grind assistant. "PlayerLore" bots join the owner's real faction. WIP, AI-assisted, one 20,000-line script. Needs Rich HUD Master. | native (`SpawnBot`) with its own steering on top |
| [SpaceGPT](https://steamcommunity.com/sharedfiles/filedetails/?id=3709821588) | Oct 2026 | LLM-driven crews of 4 on NPC stations, with trading and haggling. Needs a Python sidecar and the Player2 app; singleplayer. Stations only, not the player's grids. | its own navigation |
| [Crew Enabled](https://steamcommunity.com/sharedfiles/filedetails/?id=2803081060) | Mar 2025 | Crews for NPC-owned grids only (already subscribed here). | AiEnabled |
| NPC Android Crew, Bot_spawner | 2023, 2024 | Older, from before the native bots. Unsupported, or a dependency only. | their own |

**Fit for the owner's goal** (crew on his own ships):
- **MyCrew is closest**, and its rule (a bed and a cryo pod per crew member) is the owner's III ratio (1:1:1). But it
  predates the native bots and depends on AiEnabled, which hasn't been updated since 1.209. It needs a compatibility
  test on the current game.
- **JSBotSpawner** proves the native route and is current, but it's room-based rather than a ship crew.
- **The native route** (`SpawnBot` with the Astronaut behaviour) is now the lighter-weight foundation for a crew mod.
