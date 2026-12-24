# Research for the SE generator (branch `se-generator`)

The generator's aims, in the owner's words (2026-09-29):
1. Entirely random ships that look nice and work, from any seed.
2. Reproduce hand-built quality ships reliably from the same rules as the random generator, by
   turning knobs.
3. Load a sample blueprint; the generator reverse-engineers it (zones, themes, controls) and
   reproduces it through 2 by setting those knobs itself.
4. Make variations of a loaded blueprint by adding zones, themes and controls.
5. From a reverse-engineered blueprint, generate a randomly seeded ship of the same class, or
   another class, with a matching style: a fleet.
6. An interactive UI for 1–4 that renders designs live (a full 3D model you can rotate) before any
   export, with knobs for everything (zones, sizing, composition, placement, colour palettes).

All of it includes sub-grids, treated as modules: added or removed, and generated from class
definitions so that any ship can take them. It covers space stations, space ships, ground bases and
wheeled vehicles, on large and small grids, of every class and category.

## What it depends on
- **Space Engineers**, installed. Its definitions and code are read from the install at run time and never copied
  or shipped. The game is found through Steam's library folders, or `SE_GAME_DIR`.
- **Space Engineers Offline** (`~/Projects/SE-Offline`, formerly OfflineBaker in SE-World-Tools). It runs the
  game's own code headless for what only the game can answer: models and armour tiles, mods' blocks, blueprint
  checks, binary blueprints, the stats' game facts (`dump-fuel`, `dump-physics`, `dump-weapons`, `dump-solar`). `generator/seoffline.py` runs its commands and caches what
  they write, refreshed when the game, a mod or SEOffline itself changes. Build it with `dotnet build -c Release` there (the .NET SDK and the game are needed),
  or set `SE_OFFLINE` to its program.
- **Optional:** the Workshop folder, where mods' blocks and models are read from (`generator/mods.py`; kept copies
  in `build/mods/`), and the steam-workshop MCP (`~/Projects/Steam-Workshop-MCP`), through which a Workshop
  blueprint's required mods are found and fetched (`python -m generator mods fetch <id>`).

`python -m generator doctor` checks each one and says how to fix what's missing.

## Contents

| File | What |
|---|---|
| `from-ofsv-iii/design-rules.md` | The III branch's rules (its `CLAUDE.md` at the branch point, 6b91c35); the branch's notes are in `notes/` |
| `from-ofsv-iv-vi/` | The IV–VI branch's rules, README, playtest and thrust notes, and glass survey (commit e2152cb) |
| `rules-classification.md` | Every rule from both branches, sorted into universal, class, style knob and III-specific |
| `reuse.md` | What we can reuse: our tools, the game's data, community tools, the UI stack |
| `corpus-survey.md` | The 49 subscribed Workshop blueprints: class, size, sub-grids, symmetry, armour, palette; block usage |
| `corpus/survey.json`, `corpus/style.json` | The survey data (generated) |
| `tools/corpus.py`, `corpus_style.py`, `corpus_report.py` | The survey tools (blueprints read in place from Steam's workshop folder) |
| `tools/sample.py` | Picks and downloads the extra sample through the steam-workshop MCP's worker (no subscription) |
| `analysis.md` | Phase 1: the corpus reverse-engineered. Knob ranges per class, zones learned from rooms, placement statistics, networks, palette layers, stock, modules |
| `corpus/analysis.json` | The same, as data the generator reads (written by `python -m generator analyse --corpus`, which runs `generator/analyze/` on every blueprint and `generator/aggregate.py` over the results) |
| `corpus/sample.json` | The extra sample: 50 popular, recently updated Workshop blueprints (ships, stations, rovers; varied creators), downloaded without subscribing into `build/sample/` (not committed). Picked by `tools/sample.py` |
| `game-content.md`, `build/game/game.json` (not committed) | The game's own grids: every prefab (cargo ships, random, global and planetary encounters, drones, respawn ships, economy stations, faction ships, contracts, drop containers; unspawned legacy and scenario pieces) and every grid in its world starts and campaigns, converted to blueprints in `build/game/` (not committed), each tagged design or prop. Spawned designs are the corpus's `game` set; props are references for decorative modules. `python -m generator gamedata refresh` rebuilds it, `gamedata check` says when a game update needs that |
| `calibration.md` | The analysis checked against what 73 designs' titles say they are (class, role, sub-class), and what the calibration fitted: role baselines, sub-class ranges and weighting, knob ranges (`python -m generator calibrate`) |
| `voxel-viewer.md` | Plan (not built): a voxel mode for the viewer — planets, asteroids (by generator version and seed, the Large Procedural Asteroids presets, baked and prefab `.vx2`) and grid-and-rock bases like the Weaver Shipping Platform, meshed by SE Offline with or without the Voxel Caves plugin, with cutaway, X-ray and the plugin's path overlays |

The corpus blueprints are other creators' work, and the game's grids are its content: both are read in place or cached in `build/`, never committed.
