# Plan: a voxel viewer for planets, asteroids and voxel bases — proposed 2026-10-16

Not built yet. This plan adds a voxel mode to the generator's viewer: planets, asteroids, and bases
that are part grid and part rock, rendered from the game's own voxel code (through Space Engineers
Offline), with or without the Voxel Caves plugin. It follows the same split as the rest of the
generator: the game's code runs in SE Offline, the server caches what it returns, and the three.js
page draws it.

## Why

- **Seeing caves without launching the game.** Loading a world takes minutes; most cave questions
  (does a cave break a hillside, is a split section open, do a pillared hall's columns stand) only
  need the shape.
- **Seeing inside.** Caves are underground. A cutaway, an X-ray view of the open space, and the
  plugin's own path overlays show things the game cannot.
- **Comparing.** The same spot with the plugin on and off, or two builds of the plugin, side by side.
- **Headless checks.** The viewer's screenshot tooling lets Claude look at cave shapes and report on
  them, instead of reading flat slices.
- **Bases that are grid and rock.** MES encounters like the Weaver Shipping Platform are a grid set
  into a baked rock; checking the fit needs both in one scene.

## What exists

- **The viewer** (`generator/server.py`, `generator/web/app.js`): Flask serving a three.js scene with
  orbit controls, a sky, the game's textures and block models, and headless screenshots.
- **SE Offline** (`~/Projects/SE-Offline`, `SEOffline.exe`): runs the game's voxel code headless.
  `voxel-read FILE.vx2` reads any box of a storage at any level of detail (`--lod`, `--box`), with
  mods (`--mod`) and with a plugin loaded (`--plugin`), and draws axis slices to PNG (`--slice`).
  It does not make meshes yet.
- **The Voxel Caves plugin** (`~/Projects/se-plugin-voxelcaves`): planet and asteroid caves, written
  into what the game's voxel providers return, so SE Offline reads them like the game does. Its
  headless probes (`--probe "cavetest N"`, `"near X Y Z R"`, `"consist X Y Z"`) already know every
  shape it cut and where.

## What it loads

Each source is described by a small spec the server passes to SE Offline. Mods load as the game
loads them (`--mod DIR|WORKSHOP_ID`), and the Voxel Caves plugin is a switch on every source.

### Planets
- **From a save:** the planet's `.vx2` (a few hundred bytes for an unedited planet: the generator
  definition and seed; larger once players have dug) plus the save's mod list. This is how the cave
  tests read the EarthLike in "Earth Planet 2026-10-12 07:59".
- **From a definition:** a planet generator definition (vanilla or a mod's, e.g. the Solar System
  Pack planets with the BetterStone patch) with a seed and a radius, without any save.

### Asteroids
- **Procedural, by generator version and seed:** the game builds procedural asteroids from a seed, a
  size and an asteroid generator version (0 to 4 in the vanilla game; 99 is Voxel Caves' generator 4
  with its caves). The viewer asks for exactly that, as the procedural world generator would.
  SE Offline needs a source for this (it reads storages from files today).
- **Mod generator presets:**
  - "Large Procedural Asteroids 2k/4k/8k": generator-4 seed shapes at 2, 4 and 8 km, stored as
    flattened voxel files (`SEOffline flatten`).
  - "Large Procedural Asteroids HM": 8 heightmap shapes at 2, 4 and 8 km
    (`Data/PlanetDataFiles/LPA_HM_01` to `08`): tiny storages backed by the game's planet provider
    and a heightmap. With Voxel Caves loaded they get the plugin's asteroid caves, since they load
    through the composite asteroid provider. Built by SE World Tools'
    `build_heightmap_asteroids.py`.
- **Baked or prefab asteroids:** any `.vx2` file: an asteroid from a save, a mod's `VoxelMaps`, or the
  game's own prefab asteroids in `Content/VoxelMaps` (`Asteroid128-001.vx2` and the rest).

### Grid and voxel bases
- **SGB - Weaver Shipping Platform** (local mod, `%AppData%\SpaceEngineers\Mods\SGB - Weaver Shipping
  Platform`): the station from Workshop blueprint 3242490483 ("Shipping Facility" grid) set into a
  rock baked from three of that world's asteroids. The mod holds the prefab
  (`Data/Prefabs/SGB_Weaver.sbc`), the rock (`VoxelMaps/SGB_Weaver_BaseRock.vx2`), its voxel storage
  definition and the MES spawn group (`[ForceStaticGrid]`, `[UniqueEncounter]`). Built by SE World
  Tools' `mes_bases/build_mes_asteroid_base.py` from `mes_bases/bases/weaver.json`; it is in the
  "Solar System 1-25 Merged" world.
- **Any such base:** a spawn group (or a recipe in `mes_bases/bases/`) gives the prefab grids and the
  voxel maps with their offsets. The grids go through the viewer's existing grid pipeline, the rock
  through the voxel one, placed as the spawn group places them, in one scene.

## How it works

### 1. SE Offline: meshes and overlays (the game's code only)
- **`voxel-mesh`:** a source spec, a box and a level of detail in; triangles out, chunk by chunk:
  positions, normals and a voxel material index per vertex, plus the material table (name, colour,
  the game's texture names). First choice is the game's own voxel mesher run headless, so shapes
  match the game exactly; whether it runs outside the game is the first thing to check. Fallback: a
  mesher of our own on the same voxel values (dual contouring or surface nets), close to the game's
  shapes with slightly different smoothing.
- **Sources** beyond `.vx2` files: a planet definition with a seed and radius, and a procedural
  asteroid from a generator version, seed and size.
- **Overlays from the plugin:** with Voxel Caves loaded, a probe that writes the shapes in a box as
  JSON: passage lines with their lane (walk, rover, ship), split sections' strands, bridges and
  walls, pillared halls' ways through and doorways, shafts and ledges, marks and plugs. The plugin
  already computes all of these; it only needs to write them out.

SE Offline keeps its purpose: running the game's (and the plugin's) code headless. No viewer logic
goes into it.

### 2. The generator's server
- New endpoints for voxel chunks and overlays, cached under `build/generator/cache/voxels/` and keyed
  like the other SE Offline caches: SE Offline itself, the game, the mods, the plugin's DLL, and the
  source spec. A changed plugin build means fresh chunks.
- Coordinates: a voxel map's world position is its storage's minimum corner
  (`PositionLeftBottomCorner`), so world = storage + that corner. GPS marks and the game's chat
  positions are world positions; the viewer takes either.

### 3. The viewer
- **A voxel mode** beside the grid mode: chunked meshes, coarse first, finer near the camera (rings
  of detail as the game draws them), coloured by voxel material, textured where it pays.
- **Hybrids:** grids from the existing pipeline in the same scene as the rock.
- **Cave tools:**
  - a cutaway plane, and an X-ray view that draws the open space as a solid inside transparent rock;
  - the plugin's overlays, each on its own switch;
  - a walk camera at character height, and a fly camera;
  - click a spot to list the shapes that cut it (the `near` probe);
  - A/B: the same box with the plugin off and on, or with two plugin builds.
- **Jump to:** a GPS mark, a world or storage position, or a named feature from the plugin's
  overlays (the first split, the first pillared hall).
- **Headless shots** through the existing screenshot tooling. Every run kills the browser processes
  it started and checks that none are left.

## Limits

- It is not the game's look: no grass, trees or the game's lighting. Final feel stays an in-game
  check.
- Size: a 2 km box at 1 m voxels is millions of triangles. The viewer streams detail by distance
  and keeps full detail near the camera; whole planets are only shown at coarse detail.
- Load: planet chunks with caves cost what the game pays for them (a whole planet at 32 m voxels
  took 47 s headless in the last test). The cache makes the second look free.

## Stages

Each stage is built and checked before the next.

1. **`voxel-mesh` for `.vx2` files and planets.** Checks: the mesh's volume and surface agree with
   `voxel-read`'s counts; chunks meet without seams; with the plugin, meshes read in large and small
   boxes agree (as `consist` checks voxels today).
2. **The basic view:** a planet spot or an asteroid, coloured by material, with the sky; headless shot.
3. **The other sources:** procedural asteroids by generator version, seed and size; the Large
   Procedural Asteroids presets (2k/4k/8k and HM); baked and prefab `.vx2`; the Weaver Shipping
   Platform as grid and rock together.
4. **Cave tools:** cutaway, X-ray, overlays, walk camera, click-to-identify, A/B.

## Open questions

- Does the game's voxel mesher run headless in SE Offline? (Decides stage 1's approach.)
- Flat material colours, or the game's voxel textures from the start?
- How large a box should one request cover at each level of detail, for a smooth view on this
  machine?
