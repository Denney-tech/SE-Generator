# What we can reuse (from the SE tools catalogue and our own work)

> The III's builder (`tools/`), its blueprints, images and the stored game dumps named here are no longer in this
> repository (2026-12-23): they stay on the owner's computer in the ignored `local/` folder. The generator reads the
> game's data from the install.

Sources: `~/Projects/SE-Tools-Catalog.md`, our repositories, and the game's own data.

## Ours: bring into the generator

| Tool | What it gives the generator |
|---|---|
| `tools/sebp.py`, `bpwriter.py`, `bpdump.py` (III branch) | Blueprint model: grids, blocks, orientation, ports, gas flood (`leaks`), conveyor groups, XML writing and reading |
| `tools/bpview.py`, `skinview.py` | Offline renders from the real block meshes (headless previews and reports) |
| `reference/meshes.json` (OfflineBaker `dump-meshes`) | Real triangle meshes for all 1503 blocks, averaging 71 triangles each. As packed binary about 4 MB, which a browser can draw instanced |
| `reference/blocks_ext.json`, `mountfaces.json` | Sizes, conveyor ports, airtight faces, model dummies (interaction detectors, seats, flames), mount points |
| `tools/catalogue.py`, `orientation.py`, `skin.py` | Block catalogue with families, themes, zones and roles; per-face orientation profiles; the tip-pose rule |
| `tools/walkmodel.py`, `interior.py` | Walkability on 0.25 m voxels with the game's character size; access sides |
| `tools/armorfit.py` | Fits armour pieces to a target shape on an 8³ lattice (all 24 poses) |
| `tools/routing.py`, `conveyors.py` | Conveyor routing and armoured-piece selection |
| `tools/growth.py` | Thrust, power and gas sizing to target ratios; machinery placement |
| `tools/verify.py`, `variant_check.py` | Scoring a build against a reference, variant checks (grow into the reverse-engineering score) |
| `tools/respawn.py` | Respawn-ship mod export with the randomize mask |
| `SE-World-Tools/offline-baker` (OfflineBaker) | `check-bp` (the game's own deserializer), `dump-meshes`, `dump-blocks-ext`, `dump-blocks`, voxel `bake` (stations on asteroids, ground bases) |
| `Steam-Workshop-MCP` | Search, download and subscribe to Workshop items: more corpus material |
| se-dev skills (decompiled game code, content) | Game rules (mirroring, gas, mount points, prefab spawning), and the game's content files |

## The game's own data

| Source | Use |
|---|---|
| `Data/BlockVariantGroups.sbc` (143 groups) | Which pieces form one style set (e.g. the light-armour shapes): the aligned-set and style families, instead of name matching |
| `Data/BlockTags.sbc` (75 tags) | Functional groups (Turrets, Refineries, WheelSuspensions ...): catalogue families |
| `Data/BlockCategories.sbc` | The build menu's categories: a second family signal |
| `Data/CubeBlocks/*.sbc` | Components (e.g. which windows are armoured), PCU, mount points, build progress models |
| `Game.sbc` `<EncounterColors>` | The respawn randomize palette |

## Community tools worth borrowing from (ideas, or reference only)

| Tool | Take |
|---|---|
| GoodAI AI Spaceship Generator (`~/Projects/space-engineers-ai-spaceship-generator`, updated locally) | Ideas: tiles made from blueprints as modules; an L-system grammar for structure; MAP-Elites for a diverse set of designs; learned "human-likeness" fitness (KDE estimators). Its Dash web UI with Plotly voxel view is a reference, not a base: it draws cubes, not real block shapes |
| Paint Jobs plugin (rosudrag; 134 liveries in 6 collections) | Palette library ideas: collections of named liveries with live preview and reroll |
| Paint Replacer, Gradient Helper, Build Colors | Palette operations (replace, gradients, colour sets) |
| Multigrid Projector | Sub-grid blueprints stay buildable in projectors (our module export must keep sub-grids consistent) |
| Grid Mirror | Mirroring reference |
| Sections (plugin) | Cutting modules out of blueprints in game (a manual path to module libraries) |
| SeMcp (installed locally, remote code execution: ask first) | In-game screenshots of generated ships for comparison; spawning a blueprint in a loaded world |
| iv4XR plugin | Reference only (last release for game 1.205) |
| SEToolbox | Reference only (licence forbids reuse) |

## For the interactive UI

- **Installed:** Flask 3.1 and Dash 4.4 with Plotly 7.1 (Python 3.14 venv). Node is not
  installed.
- **Proposed:** a Flask backend serving the generator's API, plus a static page with a vendored
  three.js (one file, no build step) that loads the packed meshes once and draws each block type
  as an instanced mesh, painted per block.
  - Knob changes call the API, and the page redraws the returned block list, so edits render live.
  - The same API runs headless from the command line and in tests.
