# Plan: the SE generator (one engine, knobs, reverse-engineering, live 3D UI) — approved 2026-09-29

## Context
You want one generator for six aims:
1. random ships that look good, from any seed;
2. reproduce hand-built quality from the same rules by turning knobs;
3. reverse-engineer a sample blueprint into those knobs automatically;
4. variations of a loaded blueprint;
5. same-style fleets of the same or other classes;
6. a live, rotatable 3D UI with knobs for everything.

It must cover stations, ships, ground bases and rovers, large and small grid, with sub-grids as
modules.

**What went wrong so far:**
- The IV–VI branch coded the III's look as rules and never looked right.
- The III branch reproduced the III, but each variant added rules rather than turning knobs.
- Splicing the two would splice two sets of special cases.

**The research** (branch `se-generator`, worktree `~/Projects/SE-Generator`, commit 1bdaa82; see
`research/README.md`):
- **`rules-classification.md`:** every rule from both branches sorted into universal (engine),
  class, style knob and III-specific (data). The branches disagree mostly at the style level,
  which is where knobs belong.
- **`corpus-survey.md`:** your 49 subscribed Workshop blueprints (32 ships, 4 stations or bases,
  13 rovers; 47 to 34,271 blocks; most with sub-grids).
  - Armour is 80 % of all blocks, so the look is mostly armour shaping.
  - Hand-built designs are 0.85–0.98 mirror-symmetric.
  - They use 2–6 dominant colours.
  - Tips and 2:1 pieces are 10–50 % of the armour.
  - 1011 of the 1503 blocks are used.
  - The III is in the corpus.
- **`reuse.md`:**
  - Our tools carry over: the blueprint model, mesh renderer, walk model, catalogue,
    orientation, armour fitter, routing, growth, checks and respawn export.
  - OfflineBaker: game-engine blueprint check, mesh and definition dumps, voxel bakes.
  - Game data: BlockVariantGroups (143) and BlockTags (75) give style sets and functional
    families for free.
  - GoodAI's generator contributes ideas (tiles as modules, MAP-Elites diversity, learned
    "human-likeness" scoring), not a base: its UI draws voxel cubes.
  - The Paint Jobs plugin gives palette ideas.

## The core idea: one engine, three kinds of data, and a fidelity knob
- **Engine (universal rules only):** the pipeline stages below, each one pure. A design spec in
  gives a build out. No ship names in engine code.
- **Data:**
  - **Class definitions:** ship, station, ground base, rover, each at small, medium, large or
    capital scale, on large or small grid. Each holds the class rules (thrust targets, crew and
    life support, gravity, wheels or landing gear, airlocks, hangars).
  - **Style profiles:** every knob with a value or range. Examples: palette roles, armour shape
    mix, heavy share, hull section, transition style, tip flags, window zones, clutter density,
    symmetry, growth order.
  - **Module definitions:** sub-grids and block clusters with an attach interface. Examples:
    turret, drill rig, dish, pod, wheel set, hangar, landing pad, tower.
  - **Roles and sub-classes** (below).
- **A design** is a class, a role mix, a sub-class, a profile, a plan (hull volume, zones and room
  graph, module mounts), anchors and a seed.

## Roles and sub-classes (class definitions)
- **Roles define a grid's purpose.** A design can have several, each with a weight: its role
  mix. Each role carries:
  - **Required and optional systems and modules:** weapons, tools, cargo, hangars, antennas and
    so on.
  - **Zones it adds:** armory, refinery, workshop, cargo hold, hangar, lab, comms, medbay.
  - **Class-rule adjustments:** armour weight and heavy share, redundancy, thrust margins,
    power budget.
  - **Its tell-tale blocks:** the reverse-engineering step uses them to infer the role mix from a
    blueprint.
- **Roles (starting set, extensible as data):**

  | Role | Carries | Sub-classes (by scale and emphasis) |
  |---|---|---|
  | Military | Heavy armour, turrets and fixed weapons, defensive systems (decoys, shields where available), redundancy | Fighter, bomber, gunboat, corvette, frigate, destroyer, cruiser, battlecruiser, carrier, dreadnought |
  | Escort / defence | Point defence and interceptor weapons; speed over armour | Escort frigate, picket, interceptor |
  | Mining | Drills, ore detector, cargo, sorters; often a refinery | Mining drone, prospector, miner, mining barge, mining ship (large) |
  | Construction | Welders, projector, component cargo | Welder drone, builder, construction ship, mobile shipyard |
  | Salvage | Grinders, cargo, tractor or connector rigs | Salvage drone, salvager, salvage barge |
  | Refinement | Refineries, upgrade modules, ore and ingot cargo, power | Refinery barge, refinery station |
  | Production | Assemblers, component cargo, power | Factory ship, fabrication station |
  | Trade / economy | Large cargo, connectors, docking; store and contract blocks where allowed | Courier, freighter, bulk hauler, trade hub |
  | Transport / passenger | Seats, cryo, beds, airlocks, life support | Shuttle, transport, liner |
  | Relay / communications | Antennas, laser antennas, beacons, broadcast controllers | Relay drone, comms relay, relay station |
  | Survey / science | Ore detectors, sensors, cameras, lab blocks, long range | Scout, survey vessel, science vessel, observatory |
  | Exploration | Range: hydrogen, jump drive, life support and farms, tools | Explorer, long-range explorer |
  | Logistics / tanker | Gas and fuel storage, O2/H2 generators, connectors | Tanker, fuel depot |
  | Medical / rescue | Medical rooms, refill stations, cryo, survival kits | Rescue craft, hospital ship |
  | Command | Bridge, command seats, comms, sensors, AI and turret controllers | Flagship, command station |
  | Hangar / carrier | Hangar bays, landing pads, connectors, and the modules they carry | Pad ship, light carrier, fleet carrier |
  | Habitat | Quarters, galley, farms, lounge, gravity | Outpost, habitat station, colony base |

- **Utility:** a mixed role mix, for example the OFSV III: one each of drill, welder and grinder
  (mining, construction, salvage), refineries and assemblers (refinement, production), cargo,
  and mostly defensive turrets (escort). The III's mix is inferred in phase 1 and checked
  against this reading.
- **Sub-classes** are named points in scale (block count, dimensions, crew) × role emphasis,
  defined per class. A station or ground base takes the same roles with static sub-classes
  (outpost, refinery station, shipyard, trade hub). A rover takes land sub-classes (scout rover,
  mining rover, hauler, mobile base).
- **Where they're used:**
  - Reverse engineering infers the role mix and nearest sub-class from the tell-tale blocks and
    scale.
  - The random sampler picks a class, sub-class and role mix first, then the profile.
  - A fleet (aim 5) is a set of role mixes and sub-classes sharing one style profile, for example
    a miner, a freighter and an escort in the III's style.
  - The UI shows role sliders and a sub-class picker.
- **Fidelity knob:** anchors are exact placements taken from a reverse-engineered blueprint. At
  fidelity 1 every anchor is kept, which is an exact reproduction (aims 2 and 3). Lowering it
  releases anchors, stage by stage (skin first, then fittings, then rooms, then the hull), so the
  engine regenerates those parts from the profile: variations (aim 4). At 0 only the profile
  remains, which gives a same-style ship (aim 5). A random ship (aim 1) samples the profile too,
  from ranges learned from the corpus. So aims 1 to 5 are one engine with different amounts of
  data.
- **Targets and flexibility** (the owner, 2026-09-29, refining the fidelity knob):
  - **Target knobs** modify what the anchors provide: thrust per direction and type, power,
    gas, cargo, armaments, tools, production, crew and life support, docked craft. Each defaults
    to the source's measured value, so an untouched build is the source. A target is set
    relative (×source, +n) or absolute (m/s², m³, count), either way, with a symmetry toggle:
    on, additions and removals come in mirrored pairs (an odd count takes the mirror plane).
  - **Fidelity is the anchors' flexibility**: how far the engine may bend them to meet the
    targets. It always uses the least flexible action that works, on a five-tier ladder:
    1. ~1.0 **keep**: add or remove only; nothing existing moves.
    2. ~0.8 **swap**: replace in place with a same-footprint variant (another size or kind of
       the same cell footprint).
    3. ~0.6 **shift**: move within its own zone or room.
    4. ~0.4 **re-place**: remove and place anywhere the rules allow.
    5. ~0.2 and below **style only**: the anchors are examples, not placements.
  - **Scope**: a master fidelity sets every stage; each stage (hull, rooms, systems, placement,
    networks, skin, finish, modules, docked) has its own override, e.g. hull 1.0 with systems
    0.4 keeps the shape and reworks the machinery.
  - **When a target can't be met** within the allowed flexibility: the engine pauses and
    reports what's unmet and why, suggests what the user can adjust (lower a stage's fidelity,
    allow hull growth, use dead space, lower the target), and offers those as automatic
    adjustments to apply; it never silently misses a target or silently relaxes an anchor.
  - **Systems**: the systems stage always computes the requirements from the design's ratios
    (thrust-to-mass per direction, power margin, cargo share, crew, role kit). From fidelity 0.75
    down to 0.5 the source's own parts list is taken as the solution; below that the stage
    chooses blocks to meet the requirements.
  - **Placement** follows the learned statistics (zones, walls, facing, clustering, distance to
    doors), with loose connection rules that guarantee what must connect does (conveyors,
    power, access): a block may go anywhere at very low priority, and conveyor routing costs
    enough per junction that it never floods a volume.
  - **Verification** below fidelity 1: the build meets its targets within tolerance, every
    block is reachable and connected, the sealed rooms hold, check-bp is clean; plus renders
    for the owner's review.
- **The selected grid, crew complement and ship complement** (the owner, 2026-10-01):
  - **Selected grid:** a picker over the design's grid tree. It starts at the main grid and descends
    through everything joined to it: sub-grids on joints (nested to any depth) and connected grids
    (docked craft, and what they carry in turn).
    - The selected grid is the one whose knobs, targets and rules the side panel edits. The render
      always shows every grid.
    - An edit to one grid can change the grids joined to it, mainly reshaping for clearance:
      - a docked ship made bigger needs a bigger bay;
      - a carrier's hull change must keep every bay's way in and out.
    - Each such change is bound by that grid's own fidelity. When it isn't allowed, the build pauses
      and reports, like any target.
    - This replaces the child-grid tailoring's "focus picker" (Pipeline, stage 8) and is the same
      control.
  - **Per-grid fidelity** (a loaded blueprint): fidelity is set at three levels.
    - A master fidelity covers the whole build.
    - Each grid has its own override, so a design can keep its main grid exactly while
      regenerating one docked craft, or the reverse.
    - Each stage has an override within a grid.
    - The most specific setting wins, as with the style and placement knobs: grid and stage, then
      grid, then stage, then master. A grid's fidelity covers what its edits may do to its joined
      grids' anchors. A docked craft's anchors bend only as far as its own fidelity allows, not the
      carrier's.
  - **Crew complement** (on the selected grid):
    - **The knob:** how many crew the grid carries.
    - **What scales with it:** each facility the crew needs scales by a weighted relationship. It is
      either a ratio (beds or cryo pods per crew member, galley size per crew, food and oxygen
      production per crew) or a flat rate (one medbay up to N crew, a minimum of one toilet).
    - **The facilities:** beds and cryo pods; the galley's size (kitchen and dining area); O2, algae
      and food production (farms, plots, irrigation and their supply); toilets and showers;
      stations (the seats and consoles where a crew member works); recreation areas.
    - **Each relationship is a knob** with the usual layers. Its default is learned: the corpus
      gives each facility's ratio or flat rate against crew, by class and role. A loaded blueprint
      starts from its own measured values.
    - **The crew count is the owner's to set** (the owner, 2026-10-01). The analysis can estimate it from
      the beds, cryo and seats, but it can't know the design's intended crew, and it isn't expected to.
      The knob takes the number, and the facility ratios follow from it.
      - **Beds and cryo pods are separate ratios per crew member:** each is weighted on its own (a design
        can have a bed and a cryo pod for every crew member, or cryo only, or beds for half the crew).
      - **The OFSV III:** a crew of 2, with 2 beds and 2 cryo pods: crew : beds : cryo = 1 : 1 : 1. Loaded
        as a source, its crew is set to 2 and the ratios measure 1 bed and 1 cryo pod per crew member;
        changing the crew then scales both.
      - **The analysis predicts a range** (built 2026-10-01: `roles.crew_range`, in the report's class
        line), on the design and what its joints carry (never docked craft):
        - **Cryo pods set the minimum** (the owner): each crew member needs one to log out safely in
          multiplayer, because it keeps their health, oxygen and hunger while they're away. The maximum is beds
          and pods together.
        - **Beds alone:** one each.
        - **Neither:** from 1 (a seat that flies it; 0 unmanned) to the work stations.
        - **Work stations:** the seats crew work at: seats that fly it, desks with chairs (the captain's desk)
          and seats with screens (the game's ScreenAreas). Every other seat is a passenger's.
        - The crew knob starts at the minimum.
        - **Examples:** III 2-4 (it's 2: 2 beds, 2 pods, 2 work stations), Stellar Horizon 5-13, Red Team
          frigate 5, Starhold 4-14, Void Station 20.
    - **Passenger complement** (the owner, 2026-10-01): passengers aren't crew, but they get a knob specified
      the same way. A passenger count with weighted facilities: passenger seats, quarters or berths if any,
      the galley and its dining seats, toilets and life support. The analysis counts passenger seats today
      (passenger seats and benches, couches).
      - Seats alone don't make passengers: a passenger ship has many seats in a cabin, but a mess hall full of
        seats is the crew's.
    - **NPC crew and passengers** (the owner, 2026-10-01; research in `research/npcs.md`):
      - **What the game does:** it puts NPCs only on faction trade stations and on spawn-group grids whose prefab
        sets `MaxNPCCount`. They take free seats that don't fly the ship, else the prefab's NPC spawn points. A
        pasted blueprint gets none.
      - **Plan:** the export writes the crew and passenger posts as `MaxNPCCount` and `NPCSpawnPointsOverride`. A
        blueprint may hold them; a paste ignores them. That serves generated NPC fleets published as spawn groups
        (Phase 4), and leaves a small mod or a plugin to seat NPCs on the player's own ships as a later experiment.
      - **Follow-up:** vanilla never puts NPCs on player-faction grids, whatever `MaxNPCCount` says, and a faction's
        "NPC" members are identities only. A mod can do it: it spawns native bots (`SpawnBot`, whitelisted), seats them
        (`AttachPilot`) and adds them to the owner's faction (`AddPlayerToFaction`), which JSBotSpawner already does.
        MyCrew gives the player's own grids an AiEnabled crew under a bed-and-pod-per-crew rule. Details in
        `research/npcs.md`.
    - **Context for calibration** (the owner, not rules): more work stations than beds and pods together
      means secondary systems, or crew with several jobs. A trade hub may be built for many visitors and only
      a handful of personnel.
    - **Measuring crew:** today `roles.py` gives a crew count. The survey needs per-facility counts
      for every design (beds, cryo, galley cells, farms, toilets, showers, stations, recreation),
      which is the same survey procedure as Phase 5's module survey.
    - **Changing the complement** is a set of zone targets (Phase 3): more crew means more quarters,
      a bigger galley and more farms. So it needs room generation, and pauses and reports until that
      exists.
  - **Ship complement** (on the main grid: any design with docked craft is a carrier for this,
    whatever its class):
    - **What it lists:** how many ships are docked or connected, with each one's specs, read-only:
      name, class and sub-class, grid size, block count, roles, dimensions, how it docks (connector,
      merge block, landing gear) and where (hangar, pad, exterior connector, docking bay; its
      place on the hull).
    - **What you can change:** only the number of ships and each one's name. Everything else about
      a ship is changed by selecting that ship.
    - **On the Stellar Horizon:** the main grid shows three ships, the two mining drones in their
      port-deck docking bays and the craft in the top-deck hangar. Selecting one lets you change
      its size, how it docks or where. The main grid then tries to make room: reshape the bay,
      move the connector, clear the approach, as far as the main grid's fidelity allows.
    - **Changing the count:** fewer ships removes docked grids. More ships generates new craft,
      or copies an existing one (Phase 5). Each new ship needs a place, which the carrier knobs
      (hangars, pads, connectors) and clearance decide.
  - **Where they're built:**
    - **Phase 3:** the selected-grid picker and per-grid fidelity (the viewer already lists
      grids; the engine runs per grid); the ship complement's read-only display, names and
      removals (the analysis already measures docked craft); the crew complement's measurement
      and display, then its zone targets with room generation.
    - **Phase 5:** adding ships and editing a selected ship's size, docking and place, with the
      carrier's accommodation and clearance checks. This shares the module survey's analysis
      (docking methods and places) and the child-grid tailoring below.
- **Block style and DLCs** (the owner, 2026-09-29; `generator/blockstyle.py`):
  - **DLC filter:** every DLC is allowed by default. The tool is independent of what a player
    owns, and the game refuses to paste a blueprint whose blocks need a DLC they lack. A build
    writes its `<DLC>` list from its blocks, as the game does. Narrowing the filter swaps
    blocks for an allowed style where the stage's fidelity allows; otherwise the build pauses
    and names the blocks. Armour skins' DLCs count too (removed at the swap tier).
  - **Style:** knobs in layers, broad to specific, with the most specific one set winning:
    1. global;
    2. class;
    3. grid size;
    4. grid role (main, modules, docked craft);
    5. family;
    6. purpose;
    7. block type;
    8. block.

    A style is "as the source", the base game, a DLC's look or an added mod's. Zones join the
    layers when blocks are assigned to rooms.
  - **A style swap** keeps the block's type and function. Examples:
    - the sci-fi, industrial and reskinned versions;
    - the Warfare 2 modular thruster and reactors;
    - the industrial refinery, assembler, container, tank and large hydrogen thruster;
    - the heavy industry pipes.

    Kept blocks swap from the swap tier; added and generated blocks follow the style at any
    fidelity. The owner, 2026-09-29: swaps whose size, conveyor ports or model facing differ
    are allowed too. Each is fitted where the block stands (`stages/restyle.py`):
    - the facings its type allows;
    - every alignment of the new footprint;
    - its conveyor connections kept or rerouted, and no two networks joined.

    What's in the way pauses the build and is named, with the knobs that release it:
    - skin fidelity below 1 lets regenerated armour make room;
    - networks below 0.95 lets conveyor pieces go and reroute;
    - functional blocks in the way wait for the shift tier, and room space for re-zoning.
  - **To do: ranked choice** (the owner, 2026-09-30). A style setting becomes an ordered list,
    not one style. Mixed use is common in real designs, and some DLCs cover only part of a
    category: Sparks of the Future has ion and atmospheric thrusters but no hydrogen.
    - Each layer entry takes a ranking, e.g. thrusters: Sparks of the Future → Heavy Industry
      → base.
    - A block takes the first style in the ranking it comes in and that the DLC filter allows,
      then the next.
    - "As the source" can sit anywhere in the list, e.g. Sparks of the Future → source, which
      restyles only what Sparks covers.
    - Needed: the viewer's style rows become ranked pickers (add, remove, reorder), the
      shorthand and CLI get a list form (`SparksOfTheFuture>HeavyIndustry>base`), and the
      corpus reports which style mixes real designs use per family.

    `--auto most` takes the swaps that fit; a per-block style layer keeps a block as it was.
  - **Placement rules: reached by walking, or at least seen** (the owner, 2026-09-30;
    `stages/exposure.py`, knobs `placement.access` and `placement.visibility`):
    - Vanilla assemblers may sit out of reach, tucked in dead space. The access knob sets whether
      the walk reaches a block: any, pathable or hidden. It can apply to all the blocks a layer
      covers or to a count of them, e.g. "one assembler pathable, the rest hidden". It's a
      preference, or a must with "!".
    - DLC blocks are mostly functionally the same as their base blocks (no pay to win), so their
      worth is their look. The visibility knob is the fallback: at least one face seen from a room
      the walk enters, or from the outside.
    - The defaults:
      - any DLC block must be visible;
      - the industrial assembler and refinery prefer pathable.
    - Layers: global, class, grid size, grid role, style (any DLC, a DLC, a mod), family,
      purpose, type, block.
    - They apply where the engine places or moves a block: target additions (production, power
      and storage try their four upright turns) and style swaps. Kept blocks stay where the
      source put them.
    - A must that can't be met pauses the build. A preference ranks placements and falls back.
    - Walk space is the walk model's reached cells (large grid; small grid: the rooms).
    - **Open air and ceilings** (the owner, 2026-09-30; `stages/space.py`):
      - Rooms may need ceilings taller than one cell: a production hall where the industrial
        machines are seen whole, a hangar for smaller craft to fly in, lights on walls and
        ceilings.
      - So the open air the walk is in (empty cells, or ones air and sight pass: catwalks,
        stairs, railings, joined to the walk) is room space, never dead space.
      - Dead space is only the empty hull cells that air doesn't reach (voids behind walls and
        machinery).
      - Visibility counts the open air; a new level, "face", means a whole side seen. The
        industrial assembler and refinery default to face~visible: a whole side if they can, at
        least one face.
      - The ceiling knob (zoning, per zone) is the open air kept over each walk level. "As
        built" by default; a height lets the engine use the air above it once zoning fidelity
        allows rooms to change. Raising a ceiling is room generation, not built yet.
      - `python -m generator rooms <src> | --corpus` measures each room's walk, open air and
        ceiling height. The corpus run writes each zone's learned heights to the knob.
    - Placing into a room beside the walk needs re-zoning, not built yet.
    - `python -m generator exposure <src>` lists each block's reach and visibility as placed:
      the statistics for calibrating the defaults.
  - **Blocks with their own walkways, and other quirks** (the owner, 2026-09-29): some blocks
    carry built-in catwalks and stairs, e.g. the industrial refinery and assembler. Pathing through
    them must be modelled so that catwalk levels join where they can and aren't needlessly cut off.
    - A refinery against a wall that blocks an upper deck isn't a rule violation. But these
      blocks are a chance to join catwalk levels through their stairs.
    - Other DLC blocks have similar and other cosmetic quirks.
    - Statistics from the corpus calibrate the placement rules. There are 45 industrial
      refineries and 106 industrial assemblers in 44 blueprints across the corpus, sample and
      game prefabs.

    Findings: the meshes carry the walkways. The industrial refinery has standing surfaces at
    each cell level and steps between them; the assembler has two upper levels. The walk model
    (lib/walkmodel.py) stands on floors at a cell's bottom and climbs only "Stairs" blocks, so
    the in-block stairs aren't climbed yet.

    The work:
    1. **Walk ports per block**, read from the mesh like conveyor ports: which face is open to
       walk through at which height, and which of its levels join inside it (generic step
       climbing within a block's own geometry, not just "Stairs" subtypes).
    2. **A style swap must keep the walk ports too**: the swap rule adds walk ports to type,
       size, conveyor ports and function. Today the industrial refinery and assembler aren't
       swaps anyway (their conveyor ports and size differ).
    3. **Learned placement:** per block, how often each walk port meets a walkway (joined,
       walled off, open to a room), and which levels such blocks join. Placement then prefers
       joining catwalk levels through them, as a soft score, not a rule.
    4. **Other quirks as data**, each learned the same way: overhangs past the block's cells,
       faces meant to show (inset and sci-fi fronts), light and exhaust directions.
  - **Mod blocks** join the swaps once added (`catalogue --add-mod`, read by OfflineBaker
    with the mod loaded):
    - A mod is a style set of its own.
    - A mod block swaps with a vanilla block of the same type, size, ports and function
      (thrusters, power, tanks, production, weapons, tools), or with the blocks its entry
      names in `restyles`.
- **This answers "how do the branches splice?":** they don't. The OFSV ships are treated like any
  other blueprint: reverse-engineered into a design like the rest of the corpus. The branches stay
  as references and supersede nothing. Rules only enter the engine if `rules-classification.md`
  calls them universal or class rules.
- **Extensible, modded blocks included:** every block the generator knows is data (a catalogue
  entry: family, themes, zones, roles, placement role, orientation and working faces, ports,
  airtight faces, mesh, palette categories, tell-tale roles). A user can add modded blocks:
  - automatically: an OfflineBaker dump with the mod loaded (definitions, dummies, meshes):
    `python -m generator catalogue --add-mod <mod folder | workshop id>`;
  - or by hand: an entry file per mod.
  Added blocks get every feature the vanilla ones have. The generator doesn't have to classify
  modded blocks by itself; it suggests families and themes from the dump, and the user confirms.

## Pipeline (each stage has its own knobs and can be released from anchors)
1. **Envelope:** the hull volume as a voxel field. From primitives (a section profile swept
   along the length, with chamfers, octagon or round, flanges and pods), from growth (lengthen,
   then widen, keeping it longer than wide), or from a blueprint's shell.
2. **Zoning:** rooms and the pathing network (hallway, walkways, corridors, stairs, ladders,
   doors, airlocks) as a graph placed in the volume; machinery zones; the dead-space policy.
   - The zones reach well beyond the III's. Every role brings its own: armory, magazine, hangar
     bay, landing pad, cargo hold, refinery and fabrication halls, lab, observatory, comms room,
     brig, medbay, hydroponics, lounge, mess, gym, shipyard bay, docking ring, and more.
   - The corpus refines them: zones found by block co-occurrence in the 49 blueprints.
3. **Systems:** sizing by class and role (`growth.py` generalized): thrust, power, gas, life
   support, crew, gravity.
4. **Placement:** functional blocks into zones.
   - The rules are learned from the sample blueprints, not carried over from the III code. From
     the corpus: which blocks stand together, against which walls, facing which way, how far
     from entrances and walkways, clustered or spread, and at what density.
   - Each learned rule becomes a knob with the corpus's range. A reverse-engineered blueprint
     sets its values.
   - **The one hard rule:** an entrance (any block's working face, a door, a stair, a ladder)
     never obstructs character pathing. The walk model (`walkmodel.py`) checks it.
5. **Networks:**
   - **Conveyors** (`routing.py`, `conveyors.py`) with sorters:
     - A sorter is a one-way filter, like a diode. It can isolate parts of the network, or
       auto-sort into dedicated cargo (ore into a refinery's ore container, ingots out).
     - Isolated networks are knobs: how many, what each carries, where the sorters stand, and
       sorter filter lists by role.
   - **Pathing:**
     - The walk model checks every part is reachable.
     - One-way doors are knobs: a sensor locks a door (powers it off) while a character is on the
       blocked side.
     - Airlocks isolate the pathing one way or the other depending on their cycle. Both manual and
       automated designs are available (sensors, timers, event controllers, buttons; the III's
       and IV's are two examples), and each design is a module with its own automation.
   - **Air:** rooms sealed by gas flood (`sebp.leaks`).
6. **Skin:** the armour fitter (`armorfit.py`), with the transition and tip rules and "III poses
   only" generalized to "profile poses only" (poses learned from the style source).
7. **Finish:** windows by zone, lights, clutter, and paint by palette roles, which work in
   layers from broad to granular:
   - **Grid:** the base palette, e.g. white, gold and grey. Its primary colour (gold) is the one
     the `--respawn` export turns into the randomize mask.
   - **Zone:** e.g. engineering greys, habitat colours, hazard striping in hangars.
   - **Role:** e.g. a military dark scheme, or a mining high-visibility yellow.
   - **Granular:** by block type or purpose. For example:
     - hydrogen tanks, and barrels holding H2 bottles, in red;
     - conveyors by style (base, armoured, tube) or purpose (red from an H2 tank to its nearest
       branch);
     - power producers in green, or one colour per kind.
   - The palette is a knob tree, and more specific layers override broader ones.
8. **Modules:** sub-grids on joints (rotor, hinge, piston, suspension, connector), mixed grid
   sizes only through rotors and hinges. Airlocks, turrets, rigs, dishes, pods and hangars are
   modules.
   - **Docked craft** (the owner, 2026-09-29): any class can carry secondary designs docked to it,
     each generated by the same engine: a carrier's ~3 smaller ships of identical or differing
     purposes, a station's visiting ships, a freighter's tug, a base's rovers. Knobs (`docked`):
     how many, identical/differing/complementary roles, classes, size against the parent, grid size,
     how they're held (connector, landing gear or magnetic plates, merge block), inside a hangar or
     on external clamps and pads, and the parent's style or their own. The parent gets what they
     need: a hangar zone and doors for inside craft, pads or connector arms for outside ones.
     Phase 1 measures docked craft in the corpus (`generator/analyze/modules.py`).
   - **To do: tailoring child grids** (the owner, 2026-09-30):
     - **Focus picker:** now the selected grid (Targets and flexibility: "The selected grid,
       crew complement and ship complement"), over the whole grid tree, with per-grid fidelity.
     - **Docked ships:** each starts as "inherit from the parent", with overrides for size,
       shape and purpose (class, sub-class, role mix, style), and a docking preference:
       hangar bay, landing pad, or exterior connector.
     - **The carrier:** whether it has airtight hangars, landing pads, or exterior docking
       connectors, and how many of each.
     - **Clearance:** any change to the carrier or a docked ship re-checks that every
       docked ship still fits its place and its way in and out (a hangar's door and the
       space in front of it, a pad's approach, a connector's reach). A change that breaks
       clearance pauses and reports, like the other targets.
     - **Merge-block docking rings (experimental):** rare in the corpus.
       - A ship's exterior door meets a station's exterior door. Merge blocks around the
         doors seal what was a leaky walkway into an airtight joint, and connectors carry
         the conveyors.
       - Key behaviour: two grids joined by merge blocks become one grid, and any other
         blocks whose mounting faces touch across the join are merged too. Disabling the
         merge blocks then can't separate those faces: the ship is stuck.
       - So this style is an experimental option, and the generator must keep every
         non-merge mounting face across the join apart (a one-cell gap, or faces that
         don't mount).
       - The corpus examples are the reference; the analysis should flag them.
9. **Stock:** fill the grid's inventories with content right for its class, role, zone and
   purpose. Knobs control how much (share of volume), what (items per role and zone: ore, ingots,
   components, ammo, tools, bottles, food, uranium, ice), and where (which containers, by zone and
   by sorter-fed purpose), with randomize options. The III's `loadouts.py` and `stock()` are the
   starting point.
10. **Validate and export:** every universal check plus the class checks, OfflineBaker
    `check-bp`, blueprint export, and the `--respawn` export.

The stages cache their outputs, so a knob change reruns only the stages downstream of it. That's
what makes the UI live.

## Reverse engineering (aim 3), tested on the corpus
- **Frame:** detect the forward axis (cockpit, main thrust, the long axis) and the mirror plane.
- **Shell:** the armour shell as the hull volume, and its section profile.
- **Interior:** rooms by gas flood, the pathing network by the walk model, zones by block themes.
- **Modules:** sub-grids and their joints.
- **Roles:** the role mix and the nearest sub-class, from tell-tale blocks, counts and scale.
- **Style:** palette layers (grid, zone, role, granular by block type and purpose), the armour
  shape and pose mix, heavy share, clutter density; placement statistics for the learned
  placement rules.
- **Networks:** conveyor isolation (sorters and their filters), one-way doors and airlocks, and
  their automation (sensors, timers, event controllers).
- **Stock:** what the inventories hold, by zone and container.
- **Out:** a design with its profile, plan and anchors. The reproduction score reuses
  `verify.py`: block match, then functions, networks and air.
- **The first bar:** the III, reproduced at fidelity 1 by the generic engine plus its data, at
  the 100 % our IIIa has today.

## Phases (each ends with the UI showing what it built)
0. **Foundation:**
   - A `generator/` package: the III branch's general tools move in as library modules (the
     blueprint model, renderer, walk model, orientation, armour fitter, routing, growth, loadouts,
     checks, respawn export). The OFSV builders stay behind as references.
   - The design spec and knob schema; the class, role, sub-class, profile and module formats.
   - The catalogue rebuilt as extensible data on the game's variant groups and tags, with the
     entry format for modded blocks.
   - The UI skeleton: Flask API, a static page with a vendored three.js and the meshes packed to
     binary, drawn instanced. It loads any `bp.sbc` or build live, rotatable, with a knob panel
     generated from the schema. Every action also runs headless from the CLI.
1. **Analysis:**
   - The reverse-engineering stages over the whole corpus, with a report per blueprint.
   - Validated first on the III against the zones and rooms we already know.
   - Learned from the corpus: ranges per knob, pose sets per style, zone and theme definitions
     from block co-occurrence, placement statistics (the new placement rules), network isolation
     patterns (sorters, one-way doors, airlock automation), palette layers, and stock by role and
     zone.
1b. **Analysis in passes** (the owner, 2026-10-01; after Phase 3's room generation, before Phases 4-5):
   - **Why:** today's analysis is a fixed chain of stages (frame, air, roles, modules, walk, networks, layout ...).
     Each decides alone from its own evidence, so a hard call (pad, open hangar or docking bay? how many?) has
     nothing to weigh it against. The Void Station took several calibration rounds for that reason.
   - **An overview pass first:** a quick, rough reading of what the source is:
     - its class and kind: a station, a carrier, a miner, a rover;
     - rough counts: landing pads, hangars, docked craft and where they're held.
     For example, the Void Station is a space station with 6 landing pads, no hangar and one docked ship. The Stellar
     Horizon is a carrier with one ship in a hangar and two docked outside it.
   - **Focused passes:** each looks at one aspect in depth (rooms and zones, docking, the walk, networks, modules,
     style, crew) and reports hypotheses with confidences, not one hard answer.
   - **A refinement pass:** it weighs every pass against the others and the overview. No qualifying hangar space in
     the overview makes a hangar much less likely downstream; a docked craft makes a bay more likely. It reruns a
     pass with the new weights where they change its answer, in a bounded number of rounds.
   - **The rework:** break the monolithic stages (`layout.py` above all) into small components, each with clear
     inputs and outputs. Hypotheses with confidences become the shared currency between them.
   - **Pluggable** (the owner, 2026-10-01): a new pass is added with minimal effort, without touching the others or
     the refinement:
     - **A pass is one module** in `generator/analyze/passes/`, registered by a decorator (or one line in a
       registry). It declares:
       - its name;
       - the facts it reads (the model, the overview, other passes' hypotheses by kind);
       - the hypothesis kinds it produces;
       - whether it may rerun with new weights.
     - **The runner orders the passes** by what they read and produce, not by a hand-kept list. It runs the
       overview, then the passes, then the refinement rounds.
     - **One hypothesis shape shared by every pass:** kind, subject (cells, blocks, a grid, the whole design),
       label, confidence and evidence. The refinement weighs hypotheses of the same kind and subject wherever
       they come from, so it needs no code per pass.
     - **Cross-pass rules are data:** a table of how one hypothesis kind raises or lowers another (no hangar space
       lowers hangars; a docked craft raises bays), with weights fitted on the corpus. A new pass adds its rows.
     - **The output follows the hypotheses:** the report, the viewer's overlay and zones, and the corpus
       statistics all read the shared shape, so a new pass shows up without changes elsewhere.
     - **Each pass has its own tests**, against the regression set and its own calibration notes, and can be
       switched off or run alone (`analyse <src> --pass docking`) while it's developed.
   - **Calibration carries over:** the rules found so far (pads from up-facing connectors under sky, clamps, side
     ports, auxiliary controls, exterior decks ...) become the passes' evidence, with weights fitted on the corpus.
     The owner's calibration designs (the Stellar Horizon, the AD-09, the Red Team frigate, the Void Station) become
     its regression set: each keeps the reading the owner confirmed.
   - **Timing:** it's a significant rework, best done once the generator is feature-complete enough to say which
     readings it needs most. Until then, calibration continues on the current analysis.
2. **Reproduction:**
   - The III rebuilt from its extracted design at fidelity 1 (the target is 100 %).
   - Then several corpus designs: one small-grid ship, one rover, one station.
   - A fidelity sweep, with renders.
3. **Variation:**
   - Edits on a loaded design (zones, rooms, modules, stretch, knobs).
   - A new variant of the III generated from the main parameters the III branch added: a midship
     bay, food production, oxygen farms, the fore bay, and an office or suite. It must pass the
     new generator's checks and your visual inspection. Old blueprints and old checks aren't
     reused.
   - **Selected grid, per-grid fidelity, crew and ship complement** (the owner, 2026-10-01):
     the parts listed for Phase 3 under "The selected grid, crew complement and ship
     complement". The crew complement's changes are zone targets, below.
   - **Zone targets** (the owner asked, 2026-09-30, how to add a galley, O2 or algae farms,
     farm plots and irrigation to the III as a build variant): this is where they come in.
     - Zones join the targets: add or remove a zone of a kind, with its kit, e.g. a galley
       (food processor, dispensers, storage), oxygen or algae farms, and farm plots with
       irrigation and their water and ice supply.
     - Zone kits are learned from the corpus (the blocks each zone label holds), and the
       systems stage sizes them (crew, food, oxygen).
     - Needs room generation: the zoning stage at the re-place tier (below 0.5) makes or
       moves rooms, stretches the hull when the owner allows, keeps the walk connected (the
       hard rule), and honours the ceiling knob and the placement rules.
     - The III's food variant is the first test case.
     - Target additions today only use dead space, which the III doesn't have. They pause
       and say so.
4. **Random and fleets:**
   - A random design sampler: class, sub-class and role mix first, then the profile from
     corpus-learned ranges.
   - Fleets as sets of role mixes and sub-classes sharing one profile.
   - Style transfer across classes.
   - A diversity search (MAP-Elites style, from GoodAI) plus a hand-built-likeness score learned
     from the corpus.
   - **The long-term goal: the OFSV fleet from the III** (the owner, 2026-10-01).
     - **Source:** the III (corpus 3360816659).
     - **Output:** the OFSV IV, V and VI, generated by this generator, with no a–z sub-variants.
     - **Method:** add the primary design changes that set IV, V and VI apart from the III as specs: their class,
       size and sub-class, role mix, and the zones and modules that define them. The rest is style transfer.
     - **The bar:** they look like the same fleet as the III, with its palette and armour detailing, in other
       ship classes. Resembling the existing IV–VI blueprints loosely is fine.
     - **The existing IV–VI blueprints** (and the IIIa–e) aren't the desired state and aren't calibration data
       (Decisions). The first branch produced them as rules, before this generator.
     - **Intent to carry over:** the owner's stated design intent for IV–VI is intent, not data:
       - the tower is the main bridge, with the bow cockpit an auxiliary flight station for aligning the tools;
       - the steerable antenna array on a rotor and hinge, worked from a seat through a turret controller;
       - the bow pistons anchoring to the voxel for mining;
       - accessible (DLC) generators and diverse catwalks (memory: the owner's IV–VI wishes);
       - large block variants allowed on IV–VI, unlike the III;
       - light conveyor pieces allowed on IV–VI exteriors.
     - **The spec of each ship's changes is written with the owner first:** what makes a IV a IV, a V a V. The
       first branch's rules (`~/Projects/OFSV-IV/CLAUDE.md`) are input to that conversation, not code to port.
     - **What it needs:**
       - room generation and zone targets (Phase 3);
       - growing and reshaping the hull beyond a stretch (the envelope stage regenerating);
       - modules and apparatus (Phase 5: the anchor-and-reach mining rig, the steerable antenna);
       - the crew complement;
       - style transfer of the III's profile (palette layers, armour poses and detailing) onto a bigger hull.
       - It's the integration test for Phases 3–5.
5. **Modules:** a module library extracted from the corpus, and generated from class
   definitions. Attach and detach in the UI. The game's props (world-start set pieces,
   `research/game-content.md`) are references for decorative modules. Docked craft: secondary
   designs generated with a design and docked to it, for every class.
   - **Rooms and modules on their own** (the owner, 2026-09-30):
     - **Generate:** the generator makes a room (a galley, a lab, a hangar bay, an airlock)
       or a module (a turret, a rig, a dish) by itself, described by the usual class
       definitions: large or small grid; for a ship, station, base or rover; its role
       (military, mining, ...); its size. It's randomised by the generator like a design.
     - **Library:** on request it's saved to a data directory (`generator/data/rooms/`,
       `.../modules/`), with its spec, as a blueprint. A saved room loads and views like any
       blueprint.
     - **Adding one to a design:** it honours the parent's design rules (style and ranked
       styles, palette, DLC filter, placement rules, ceilings), as the parent's own stages
       would.
     - **Freespace room:** added where the user puts it.
     - **Zone filled from the library:** when a design gets a new zone, a saved room that
       fits the spec goes in first, then is massaged into place: resized, doors and walk
       fixed to join the parent's walk, conveyors and power joined, restyled to the
       parent.
     - **Game props and set pieces** (`build/game`, world starts) can seed the library,
       through a filter: whole rooms or modules, free of scenario scripting and terrain
       fixtures, within the DLC filter.
   - **Ship complement, the editing half** (the owner, 2026-10-01): adding ships, and changing
     a selected ship's size, docking and place, with the carrier making room. See "The selected
     grid, crew complement and ship complement".
   - **Apparatus sub-grids** (the owner, 2026-10-01): working machines built from joints, beyond
     a payload on a mount. Each one is a module kind with a mechanism, a function and its control.
     - **Phase 5 starts with a survey, not a fixed list:**
       - Every blueprint the corpus pass analyses (the Workshop corpus, the sample, the game set,
         the owner's local blueprints) is scanned for its modules, apparatus and the other kinds
         alike: turrets, rigs, dishes, pods, landing gear, docking arms, hangars and pads.
       - Each module is described by the same features: its joint chain, payload, control, working
         envelope and mount. They cluster into kinds.
       - The kinds found, with counts, ranges and an example blueprint each, go into a module
         catalogue (`research/modules.md`, data in `research/corpus/modules.json`). Each kind is
         reviewed by the owner in the viewer before it becomes a generator module, the way the zone
         labels were.
       - New blueprints added later rerun the survey, so kinds nobody listed (a crane, a cargo
         elevator, a folding ramp, a docking clamp, a retractable turret) are found as they turn up.
       - The examples below are seeds for that survey and its first checks, not its limits.
     - **What the analysis sees today:** `analyze/modules.py` names a sub-grid by the first payload
       block it finds (drill rig, solar array, antenna mount, else `structure`). `analyze/layout.py`
       zones a rig with its mount, the mechanisms beside it and the tools near it as one apparatus
       (the AD-09's drilling rig). It doesn't read how the joints move together, or what drives them.
     - **Seed examples** (the survey must find these, and more):
       - **Self-building extender** (AD-09; the Workshop's self-building space elevators):
         - a projector holds the next segment's blueprint behind the head;
         - welders print it;
         - pistons push, while merge blocks (and connectors) hand the string from one hold to the
           next, so it grows downward without limit;
         - timers and a programmable block run the cycle.
       - **Lift platform** (Stellar Horizon): the tank storage stands on hinged and pistoned
         sub-grids that lift it up and away from the port deck, for clearance and light over a
         work area.
       - **Voxel anchor and mining reach** (OFSV III–VI): the bow pistons anchor the ship to a
         voxel and drive the drill as deep as the piston stroke and the ship's clearance allow.
         Pistons stacked through the hull would reach deeper, but they're hard to design around.
       - **Steerable antenna** (OFSV IV–VI): an antenna array on a rotor (azimuth) and a hinge
         (elevation). With a custom turret controller bound to them and set up correctly, a player
         in a control seat aims it like a turret.
       - **Sun-tracking solar array** (Stellar Horizon): solar panels on rotors and hinges that keep
         facing the sun, driven by its automation (event controllers, timers or a script: the
         analysis reads which).
     - **Analysis:**
       - Read an apparatus as a chain: joints in order (piston, rotor, hinge, merge or connector
         holds), their axes, limits and stroke.
       - Read its payload (tools, tanks, panels, antennas, a platform), and its control: timers,
         event controllers, programmable blocks, the turret controller and its bindings, sensors,
         toolbar actions.
       - Classify it as an extender, lift, anchor and reach, steerable mount, tracker or rig, and
         measure its working envelope: the volume it sweeps from stowed to fully deployed.
       - Corpus statistics give the ranges per kind (stroke, rotation limits, how many joints).
     - **Generation:**
       - An apparatus is a library module with parameters: stroke (pistons in the chain, including
         stacked pistons where the hull allows), segment length, rotation limits, and payload.
       - It is fitted to the hull at a mount the design leaves for it.
       - It comes with its control, configured: a turret controller bound to its rotor, hinge and
         payload; a tracker's event controllers; an extender's timer cycle and projector
         blueprint.
       - Generated settings carry the same anchors as everything else, so at fidelity 1 the
         source's own configuration is kept exactly.
     - **Clearance:** the working envelope is checked against the hull, the walk, other
       modules and docked craft, at every pose (stowed, deployed, swept). A lift's raised
       position counts as kept-clear space for the work area it opens (the ceiling knob's open
       air). An anchor's reach is limited by the ship's own clearance.
     - **Knobs:**
       - which apparatus kinds a design gets, with roles suggesting them (mining: anchor and
         reach; construction: an extender; comms: a steerable antenna);
       - their size;
       - whether they're automated or manned;
       - experimental kinds (stacked pistons through the hull) behind a toggle, like
         merge-block docking.
6. **Classes:** stations (static), ground bases (gravity; voxel contact through OfflineBaker's
   bake), rovers (wheels, suspension), small grid throughout.
7. **Manual block placement (the owner, 2026-10-02; later in the plan):** some details are hard
   to calibrate, so a generated build can be finished by hand in the viewer, much as in-game:
   - **Build mode:**
     - a block picker by category and DLC style;
     - a ghost block on the cursor, snapped to the grid;
     - rotation keys, as the game's;
     - mirror mode (planes as the game's symmetry);
     - paint and skin;
     - remove.
   - **The owner's clarifications (2026-10-02, before building it):**
     - **Build mode:** a "Build mode" button on a render enters it; the side panel and the
       generation buttons hide.
     - **Placing:** a block type must be chosen from the build menu. Blocks must attach to the
       grid: the ghost is transparent green where it may go and red where it may not.
       Colour-blind options live in settings (the app's View menu).
     - **Selecting:** with no block type chosen, clicking a block highlights it with a white
       overlay and opens a popup beside it with its settings, if it has any.
     - **Moving:** W/A/S/D/Shift/Space move the selected block forward, left, back, right, down
       and up. The keys are configurable in settings. Movement is relative to the camera by
       default, or optionally to the grid's forward and up.
   - **Built 2026-10-02 (parts 1 to 3):**
     - **The edit model:** `edit.py` applies an edit list (move, rotate, set, remove, add) to a
       blueprint, written to `build/generator/edits/.../bp.sbc` with `edits.json` (the edits and
       the manual anchors). A move onto one block swaps the two; refusals are said in plain
       words. Endpoints: `/api/blocks` (each block's cells and settings) and `/api/edit`.
     - **The viewer's Build mode:**
       - the panel and generation buttons hide;
       - a click selects a block (white overlay) by cell from the render's hit point, and a
         settings popup edits its plain fields;
       - W/A/S/D/Space/Shift move it (camera- or grid-relative), the game's rotation keys turn
         it, Ctrl+Z undoes;
       - Settings holds the movement mode, the ghost palette (green/red, blue/orange,
         white/magenta) and the key bindings.
     - **Placing:** the build menu (`/api/catalogue`: the grid size's public blocks by family,
       searchable). The ghost on the face under the pointer is valid or invalid (overlap, the
       wrong grid size). A click adds the block, painted as the block it attaches to.
     - **Validate build** (`validate.py`, `/api/validate`, `python -m generator validate BASE
       EDITED [--apply]`) compares with the blueprint edits began from:
       - air: holes a removed or moved block left are plugged with the block that was there;
       - conveyors: blocks that fell off the main network are rejoined by the router (matched
         by EntityId);
       - pathing: the walk and the blocks used in person, reported.

       Repairs come back as edits (Undo takes them back). Results read ✓ ok, 🔧 fixed or
       ⚠ problem. Tested: a junction and a hull slope removed gives a hole plugged with the
       slope, 4 blocks rejoined with 3 ducts, and a clean second validation.
     - **Next:** blocks as their models in the ghost; settings beyond plain fields (colour,
       skin); edits replayed with a regeneration (manual anchors kept); pathing repairs;
       the game's check in Validate.
   - **Edit mode** (the owner, 2026-10-02): select a block in the grid, then:
     - **settings:** its terminal settings (name, on/off, the block's own options: a sorter's
       filters, a thruster's override ...), its colour and skin;
     - **rotate:** by the game's rotation steps;
     - **move:** anywhere on the grid, including where a block already stands. Then the two
       **swap places**: the other block goes where the moved one was, when its shape fits there;
       a swap that can't fit says why.
   - **Better than in-game:** the cutaway limits edits to what it shows, so the interior can be
     worked on without touching the hull around it.
   - **Manual blocks are re-anchored:** every block added, moved, rotated, swapped or set by
     hand becomes an anchor where it now stands. A regeneration keeps it as any anchor is kept:
     it still respects the fidelity and generator settings (a lower fidelity can release it
     like the rest) unless it's pinned.
   - **Validate build:** a button that appears once anything has been edited by hand. It checks
     and repairs; it doesn't only test:
     - **conveyors:** every block with ports joined to the network it needs; a cut line is
       rerouted (the routing stage, at the build's tiers);
     - **air:** interior spaces airtight as the source's rooms are; a leak is sealed (a missing
       face plated, a hole walled);
     - **pathing:** the walk reaches every room and every block used in person; a blocked
       doorway or walkway is cleared, or the blocking block is moved aside;
     - **everything else the build checks:** the variant check, thrusters' flame paths, turret
       and joint clearances, sun blocks' sky, keep-out zones, the game's check (check-bp).
     - **How it repairs:** from the current anchors (the manual ones included) and the
       generation rules, as a build would: it moves or adds only non-manual blocks first, and
       touches a manual one only when nothing else fixes the problem, saying so.
     - **Results:** what it fixed, and what it couldn't (with fixes as buttons, as warnings
       have), so you see the effect of each manual change.
   - **Headless:** an edit list (add, remove, move, rotate, swap, settings, paint) that a build
     replays, so manual details are part of a design's data. Validate runs headless too
     (`python -m generator validate <build>`).
8. **A self-contained executable (late phase; the owner, 2026-10-01):** the generator and UI as
   one executable. Data files and configuration live in the directory beside it or in its
   sub-directories, never in the user's profile or the registry.
   - **Layout:**
     - `SEGenerator.exe`;
     - `config/` for settings: game path, OfflineBaker path, texture size, cache limits, port;
     - `data/` for catalogue, kits and corpus statistics;
     - `cache/` for converted textures and packed meshes;
     - `builds/` and `uploads/`.
   - **Locations:** `paths.py` becomes the one place that resolves them, relative to the
     executable when frozen (`sys.frozen`), else to the repo as now.
   - **Packaging:** PyInstaller one-folder (Python, numpy, Flask, Pillow, the web page with its
     vendored three.js). The UI opens in the browser as now; a window shell (pywebview) is an
     option, not a requirement.
   - **Game assets are never bundled.** Meshes, textures and definitions are read from the
     local game install at runtime: the Steam path is found through `libraryfolders.vdf`, with
     a manual override in config. The packed meshes and converted textures are a cache built on
     the user's machine.
   - **OfflineBaker** (.NET, loads the game's DLLs) ships beside the executable as a tool it
     calls, built against the installed game. Without it, the features that need it (check-bp,
     binary blueprints, re-dumping meshes after a game update) say so on stderr and the rest
     works.
   - **First run:** find the game, dump and pack meshes if the cache is missing or the game
     version changed (`game_version` in the cache), then serve.
   - **Errors** go to a log file in the executable's directory and to stderr, never to dialogs.
   - **A settings menu (the owner, 2026-10-02):** in the UI, for the defaults in `config/`:
     - the manual SE install location override;
     - the OfflineBaker location;
     - default render settings: detail, texture size, lighting;
     - default overlay settings: rooms, frame, cutaway;
     - cache limits and the port.
     Saved to `config/` beside the executable. The per-browser settings (localStorage) become
     overrides of these defaults.
   - **A File menu with recents (the owner, 2026-10-02):** a bottom section, above "Exit", lists
     up to 10 recent builds, each opening its source, its settings and the ship it built. Pinned
     ones are never cleared automatically. The list behind it is built already: the server's
     `build/generator/viewer/recents.json` (`/api/recents`, `/api/recents/pin`); the viewer
     shows it as "Recent builds" under Source. The app keeps it beside the executable, and
     restores the last session on start, as the viewer does on a refresh.

## Queued work (the owner, 2026-09-30, for the next session)

**Start here after the usage reset: "Resume plan (2026-10-03)" at the end of this file.**

### Viewer: the in-game look (the owner, 2026-10-01; before phase 7)
Two requests: every block fully modelled (gatling turrets lack their barrels, several blocks lack
pieces), and textures and shaders, preferably pulled from the local game install at runtime,
so renders look as they do in-game.

**What's wrong now** (`reference/meshes.json`, from OfflineBaker `dump-meshes`):
- **Lowest LOD:** the dumper takes each block's lowest-detail LOD, so 703 of 1,503 blocks are
  boxes of 12 triangles or fewer. The large refinery and the gatling turret are 3 triangles each.
- **No subparts:** the dumper reads the block's main model only. The game hangs moving and
  extra parts on `subpart_*` dummies (122 blocks): turret bases and barrels, doors, piston
  stages, rotating fans, drill heads.
  - The game loads each one from the dummy's `file` attribute, beside the parent model, at
    `Matrix.Normalize(dummy.Matrix)` (`MyEntitySubpart.GetSubpartFromDummy`). Subparts nest:
    turret base, then elevation, then barrel.
- **Positions only:** the dump has no normals, UVs or materials.

**Built 2026-10-01 (steps 1 and 2):**
- **Models:** `python -m generator models` runs OfflineBaker `dump-models` at LOD 0, 2 and 3 (the
  game's LOD1 is mostly LOD0 again).
  - The models are packed into indexed buffers in `build/generator/models-lodN`: 522, 205 and
    61 MB.
  - The server serves only the blocks a ship uses (`/api/meshes?lod=`).
- **Textures:** `/api/texture` converts from the game install on first use and caches the
  result (`textures.py`).
- **Viewer:** the game's materials as listed below, with the paint from `ColorMaskHSV`. A Render
  section sets model detail and texture size, kept per browser.
- **Checked:** on the Red Team frigate, headless. The paint matches (red and white armour with
  its panel texture), the turrets have their barrels, and the thrusters are full models.
- **Left:** see the entries below (skins, construction, posing and the sky since built).

**Built 2026-10-02: armour as the game draws it** (the owner asked for the pattern and the bezels
first; `generator/armor.py`):
- **Tiles, not one mesh per block:** the game draws an armour block as its topology's face
  tiles. OfflineBaker `dump-armor` writes each block's tiles and edges in all 24 orientations
  (148 blocks: light and heavy, large and small, every shape).
- **The pattern:** each tile shows one cell of an atlas, 16 × 8 on a large light face. The cell
  is picked from the block's grid position and the tile's facing, with a sine hash of the row so
  rows stagger (`MyCubeGrid.GetCubeParts`). Neighbours show neighbouring cells, so panel lines run
  on across blocks without repeating.
  - The offset is ported to Python and checked against 704 offsets from the game itself; all
    match.
  - The viewer shifts each tile's UVs per instance, as the game's shader does.
- **The bezels:** each block offers its topology's edges, and up to four blocks share one
  (`AddBlockEdges`, `MyFourEdgeInfo`, `IsEdgeVisible`, ported).
  - Faces of neighbours facing each other cancel. A flat seam is hidden unless the blocks differ
    in colour, skin or edge kind.
  - A shown edge gets the Light or Heavy model, straight or diagonal, large or small. Edges are
    bare metal in the game too (their paint mask is zero).
- **Hidden faces:** tiles between neighbouring armour cubes are dropped as `UpdateParts` does.
  Full quads hide each other; rounded tiles have their own rule.
- **Checked:** a 3×3 slab gets its 30 outer tiles and 28 outline edges, and a differently painted
  centre adds its 8 seams. Rendered on the Red Team frigate.
- **Speed:** scenes are cached per file and modification time. A 13,700-block station builds in
  about 4.5 s the first time.
- **Not done:** deformation (the game bends armour vertices for damage, and when a block is
  missing).

**Built 2026-10-02: skins and construction stages** (`generator/appearance.py`):
- **Why first:** skins are on 84 of the 90 corpus blueprints, and on 88 % of their blocks
  (Weldless, Clean, Battered, Plastic, Carbon Fibre…).
- **How skins work:** a skin (the game's `AssetModifiers`) swaps textures by material name, on any
  block whose model uses that material, armour or not, and may let paint cover metal
  (`MetalnessColorable`).
  - The scene groups instances by model and skin, and sends the skins it uses.
  - The viewer builds a material per material, skin and pass, with the skin's textures.
  - Edges carry their first block's skin, and a skin change shows a seam, as in the game.
- **Construction:** a block saved part built (`BuildPercent`) shows the first construction stage
  whose bound covers its ratio (`MySlimBlock.CalculateCurrentModel`).
  - Random-orientation stages turn by the game's 24 rotations, indexed by the grid-position hash.
  - Armour under its last stage shows that model instead of its tiles and edges.
  - 2,372 blocks across the blueprints are part built; the Void Station has 621.
  - The construction models are in the model dump: the cache is now 980, 449 and 178 MB.
- **Texture decoding fixed:** Pillow's BC7 decoder gets some of the game's blocks wrong; the
  Plastic skin came out as black and white noise. Textures are now read from the DDS mips with
  `texture2ddecoder` (a new pip dependency), Pillow for the rest (DXT1, uncompressed).
  - This matches Pillow wherever Pillow is right, and is about 8× faster.
  - The old cache was dropped (the cache is now `textures/v2`).
- **Checked:** a test row of skins (Clean, Battered, Hazard, Weldless, Corrugated, Plastic,
  Silver, Sci-Fi), the Stellar Horizon and the Void Station.

**Built 2026-10-02: moving parts posed as saved** (`generator/pose.py`):
- **Pistons:** each stage slides along its parent's up axis by its third of the extension
  (`CurrentPosition`; `MyPistonBase.UpdateAnimation`).
- **Turrets:** the first stage turns by `Rotation` and the second by `Elevation`
  (`MyLargeTurretBase.RotateModels`). The barrels follow.
- **How it's drawn:** the pack keeps each part's subpart path. The server sends a correction per
  subpart and instance: posed placement times the inverse of the default one. The viewer draws
  each moved subpart as its own instanced group.
- **Doors (2026-10-02):** the game always places door panels itself, shut doors included, so every
  door is posed.
  - Doors slide their panels 0.65 × `Opening`.
  - Hangar doors (1 × 3 × 1) stack their panels up into the top cell by `SubpartMovementDistance`.
  - Slide doors swing their leaves out on the game's arc (`CurrOpening`).
  - About 10 % of corpus doors are saved open, including 54 hangar doors.
- **Not done yet:** advanced doors (6 in the corpus), and parts that only move while working
  (fans, drill heads).
- **Fixed on the way:** a lazy-import deadlock between two request threads. The server now
  imports the analysis modules up front.

**Built 2026-10-02: the game's sky.** A Render setting, Surroundings:
- **Studio:** the lit room as before.
- **Space:** the game's own sky cube map (`BackgroundCube.dds`, the `EnvironmentTexture` in
  `Environment.sbc`) as backdrop and reflections. Each face is read from its mip at 1,024 and
  cached (`textures.cube_face`, `/api/sky`).
- **Render items left:**
  - BC7 passed straight to the GPU;
  - distance LODs;
  - advanced doors and parts that move while working;
  - armour deformation;
  - the headless renderer (`render.py`), still on the old meshes. It stays the quick flat-shaded
    rasteriser. For the in-game look, `python -m generator shot` (2026-10-02) screenshots the
    viewer itself in headless Edge or Chrome (`shot.py`), starting a viewer when none is running.
    - The `&ui=0` link hides the panels.
    - Other link settings: `zoom`, `surround`, `detail`, `tex`, `rooms`.
    - CPU rendering (SwiftShader) by default, so it's the same everywhere; `--gpu` is faster.

**Step 1: complete models** (`dump-models` in OfflineBaker, beside `dump-meshes`):
- **LOD:** a chosen LOD (default the full model) instead of the lowest.
- **Subparts:** followed recursively, transforms composed, in their default pose (doors
  closed, pistons retracted, turrets level). Their names and transforms are recorded so the
  viewer can pose them later (piston extension, door state, turret aim from the blueprint).
- **Output is binary:** per vertex position, normal and UV, in a `.bin` beside an index.
  - The index holds per block its mesh parts, each with a material id, and a material table:
    name, technique (mesh, alpha-masked, glass, decal…) and texture paths.
  - JSON text would be gigabytes at full detail.
- **The viewer** draws one instanced mesh per block and material; the box fallback stays for
  blocks without a model.

**Step 2: textures and the game's material model**, from the game install at runtime:
- **Textures:** the server converts a model's DDS textures on request (BC7, DXT5 and BC4;
  Pillow 12 decodes all three) to PNG at a configurable maximum size, cached in
  `build/generator/textures`. Later, BC7 can be passed straight to the GPU where WebGL has
  `EXT_texture_compression_bptc`, with no conversion.
- **The shader follows the game's own** (`Content/Shaders/Geometry/Materials/PixelUtilsMaterials.hlsli`):
  - colour-metal: RGB albedo, A metalness;
  - normal-gloss: RGB normal, A gloss (roughness = 1 − gloss);
  - extensions (`_add`): R ambient occlusion, G emissive, A paint mask;
  - alpha mask: clipped at the threshold (grilles, catwalks, ladders).
- **Paint:** the block's `ColorMaskHSV` is applied with the game's `ColorizeGray` (HSV over a
  grey texel, weighted by the paint mask, less on metal).
- **Lighting:** physically based (three.js standard material, patched to the game's channels),
  with the game's skybox as the reflection environment.
- **Armour skins** (the blueprint's `SkinSubtypeId`, through `AssetModifiers`) come after the
  default materials.
- **Parallax: skipped (the owner, 2026-10-02).** The game's shaders have no parallax mapping
  (none of `Content/Shaders` mentions it), and its textures carry no height maps.
- **Performance:** a full-detail turret is thousands of triangles. Distance LODs (the game's own
  LOD models) switch per instance group by camera distance, so a 30,000-block station stays
  interactive. Texture size is a viewer setting.

### Viewer: analysis that stays put (built 2026-10-01)
Built: every load analyses its view (the source, or the generated ship), kept per view (a regeneration is a
new analysis; the server keeps analyses per file too); each zone is drawn as its own and is selectable (a
click in the view, or a label in the legend; "Clear selection"), only the selection highlighted; the zone
cutaway hides every block outside the zones (the selection, else all), keeping those in or touching them;
the cutaway planes, the checkboxes, the selection and the zone cutaway carry across Source and Generated
(the selection matched by label and overlap), and reset with a new source. URL presets &zones=hall,bridge
and &zonecut. The original notes follow.
- **Analyse automatically**, both the source and the generated ship.
  - Cache each analysis so switching views (Source / Generated) shows it without
    re-running.
  - Re-analyse the generated ship when it's regenerated, not when settings are tweaked.
  - Nothing else clears the caches or the analysis settings: only loading another source
    blueprint, or regenerating, replaces what they hold.
- **Cutaway by zone:** besides highlighting the analysis zones, an option cuts away
  everything outside them, so only the highlighted zones' blocks show.
- **Selectable zones:**
  - Zones are clickable, in the legend and in the render. Several can be selected, and only
    the selected ones are highlighted, or kept by the zone cutaway.
  - None selected means all are shown.
- **The view settings carry across Source and Generated:** highlighted rooms, the
  forward/up vectors, the cutaway planes, the zone cutaway and the zone selection. They
  reset only when the source blueprint changes.
  - When the two views have different zone lists, the selection is kept by zone identity
    (label and place). A selected zone missing from one view is simply absent there, never
    an error, and comes back when switching to the view that has it.

### Bug: which way a grid faces (fixed 2026-10-01)
Built: `analyze/frame.py frames()` gives every grid a frame, from its own signals, its joint (up is the
joint's head, away from the mount), or the main grid's carried through the poses. The scene API sends the
design's up and forward, so the viewer orbits around the design's own up (its polar limits stop at the
design's poles) and frames it from its own three-quarter view, with the cell grid under it. Deck counts
use the design's up. Remote controls no longer set up (their facing is arbitrary: the game's drones), and
thrust along up is lift, not forward. Across the corpus, 136 of 586 designs aren't built with the grid's +Y
up, every one of them by its cockpits or its interior. Still to do: the analysis of sub-grids beyond the
main grid (rooms, walk) once it looks inside them.
- In the game, players often can't tell which way they're building on a grid, so a design's
  front and up are its intent, not any fixed axis of the grid.
- The tool must work out each grid's facing within its blueprint, for every grid,
  sub-grids and separate grids alike. Today `analyze/frame.py` finds forward, up and the
  mirror plane for the main grid only. The walk turns that grid upright
  (`analyze/walk.upright`), but nothing else uses the frame for the other grids.
- Where it matters:
  - **The viewer:** the render should stand a design on its own up, not the first grid's
    +Y. The orbit limits (no turning past upside down) then follow the design's up.
  - **The analysis:** wherever it reasons about floors, ceilings and walls (rooms, the
    walk, ceilings in `stages/space.py`, the placement statistics), it must use the
    grid's own up, or a sideways or upside-down build is misread.
  - **Sub-grids and separate grids:** each takes a frame of its own (a turret's or a
    docked ship's up isn't the parent's). Where a grid has nothing to go by (a rig, a
    pod), it takes the parent's frame through its joint.

### Bug: greedy airlock and hall zones (fixed 2026-10-01)
Built (`analyze/layout.py`): an airlock must be a small pass-through (up to 8 large cells of air) with no
zone of its own; a big room with a hangar door is a hangar; a hub is a hall when it's mostly walkway (half
its cells walked) or the blocks in it vote weakly; and rooms over 24 large cells are split into zones where
the votes of the blocks in them cluster (walked cells stay walkway unless surrounded), so a deck holding a
bridge, an engineering bay and a hall shows all three. The zones are the overlay's and the design's rooms.
Checked on the cases reported: the Starhold's 457-cell "airlock" (a hall with production, armory and
quarters zones), the Vesta carrier's bay (a hangar), the Gallant cruiser's 1357-cell "airlock" (a hall with
bridge, engineering and office zones), the Hestia's huge hall (engineering and production zones in it), and
the III's hall (still a hall). The original notes follow.
On some game prefabs and blueprints the zone labels overreach:
- a large airtight bridge or command deck with doors straight to the exterior (no real
  airlock, unlike the OFSV III's) labelled one big airlock;
- a large hangar labelled an airlock;
- a bridge or engineering area swallowed into one huge hall (part of it is a hall).

The cause is in `analyze/layout.py`:
- a room with a door to space and one to another room becomes `airlock`, whatever its
  size or contents;
- a room with three or more doors becomes `hall`, before its own block votes are weighed.

The fix:
- An airlock needs to be small and a pass-through (two doors, little else); a big room
  with an exterior door keeps the label its blocks vote for (bridge, hangar).
- A hall must be mostly walkway; a hub room full of consoles or machines keeps its vote.
- A room that's really several zones (a hall with a bridge or an engineering bay off it)
  is split where its block votes cluster (multi-zone rooms), not labelled whole.
- Review the edge cases by hand first: list every room labelled airlock or hall above a
  size (`research/corpus/rooms.json` has them, with their source) and check them in the
  viewer. Then recalibrate.

### Calibration: the Stellar Horizon (2026-10-01)
The owner's review of the Stellar Horizon 2_0 (corpus 3607699942) found four misreadings:
- **Flying sideways:** five bridge seats, three facing to port (side consoles), one to starboard and one to the bow.
  The most seats won. Now (`analyze/frame.py`):
  - the game's main cockpit (IsMainCockpit, set in 25 corpus blueprints) wins outright;
  - else, of the ways the seats face, the one the main engines push wins when they push it at least
    ENGINE_MARGIN (1.5) times harder than the way most seats face. The margin keeps a ship with balanced
    thrust (the Star Trek Vesta) on its seats.
  - Across 586 designs, 6 frames change. Each was checked: the Stellar Horizon, the Fortuna (its own named
    cockpit), the Vesta base, the Centurion, the EF-01 frigate and the Argentavis (the last three by their
    main cockpits).
- **The forward bridge as an airlock:** a small room with a door to space, whose votes (two helm seats) fell
  just under STRONG. A room with a helm seat in it is never an airlock.
- **Hangar zones that weren't hangars:** connectors voted `hangar`, so every connector claimed a hangar zone in
  the room it stood in or on. Connectors no longer vote: they dock craft outside the hull, or move cargo.
- **The top-deck hangar as a hall:** its roof opens through two Gates (Door/LargeBlockGate, 10 × 5 m, family
  `doors`), not hangar doors, and a docked craft stands in it. A room is now also a hangar when a docked craft
  (a separate grid held by a connector, merge block or landing gear) stands in its air and a craft door is in
  its walls: a hangar door, or a door at least CRAFT_DOOR_M (5 m) across both ways. A Gate alone isn't enough:
  the Stellar Horizon's stern cargo hall has one too.
- Also fixed: the verifier's grid labels looped on two grids whose joints each hold the other (this design
  saves such a pair). The Stellar Horizon now reproduces at fidelity 1 at 100 %.

The owner's follow-up: the Stellar Horizon's side seats are meant to fly it sideways, docking the larger craft
that don't fit its bays on the big landing gear beside them. They're **auxiliary controls**, not the bridge.
The same holds for the OFSV IV-VI: the tower is the bridge, and the bow cockpit is an auxiliary flight station
for aligning the front tools.

Built (`analyze/layout.py`):
- **Subtypes:** SUBTYPES maps a subtype's label to its kind. `auxiliary controls` is a bridge that isn't the
  main one, and `parent(label)` gives the kind. Room rows and overlay zones carry `kind`. The ceiling knob falls
  back from a subtype to its kind (`stages/space.py`), so auxiliary controls inherit the bridge's ceiling unless
  set.
- **The main bridge:** of the bridge zones, the one that scores most. Each helm seat in or on a zone scores 2
  when it faces the bow and 1 when it faces aside; each other command block scores 1. The game's main cockpit
  flag doesn't decide it: on the IV-VI it's the bow seat. It still sets the facing, which agrees there.
- **A lone helm seat claims a station** in a big room (HELM_CLAIM 3): the IV-VI bow cockpit gets a 6-cell
  auxiliary zone in the forward hall.
- **Checked:** the IVf, Vf and VIi (tower = bridge, bow = auxiliary controls) and the Stellar Horizon (the bow
  room = bridge; the port room and the starboard station = auxiliary controls).
- **Recalibrated** (1637 rooms):

  | Label | Before | After | Ceiling now |
  |---|---|---|---|
  | hangar | 94 | 79 | median 3 (1–5) |
  | airlock | 120 | 112 | |
  | bridge | 163 | 150 | |
  | auxiliary controls | | 56 | median 2 (1–3) |

  The hangars that were only connectors are gone, so the real bays raised the hangar median from 2 to 3.

The owner's next review: halls are interior spaces. The Stellar Horizon's port deck is outside the hull. It
isn't a hangar or a landing pad, but it has a docking bay for each of the two mining drones on it. And the
tanks on its hinged sub-grids had no zone.

Built (`analyze/layout.py`):
- **Exterior rooms:** a leaky room is exterior when at least EXTERIOR_SHARE (0.35) of its cells are beside
  open space. The corpus splits cleanly: leaky rooms inside a ship that isn't airtight sit near 0; decks and
  recesses sit at 0.4 and above. An exterior room is never a hall: it's an `exterior deck` unless two blocks in
  it vote for a zone.
- **Docking bays:** a docked craft in an exterior room (no craft door, so not a hangar) gets a `docking bay`
  of the room's cells beside it, one bay per craft. Zones are now one per connected part of a label, so the
  port deck shows two bays (19 and 15 cells).
- **Sub-grid zones:** each joint's subtree (a tank pod on a hinge, a turret, a rig) gets a zone from its
  blocks' votes, drawn over the cells it stands in. The Stellar Horizon's four tank pods are engineering. A seat
  on a joint is auxiliary controls when the main grid has a bridge (the Red Team frigate's two). These zones
  are in the overlay and the report (`layout.subgrids`), not the generator's plan rooms: they aren't air the
  main grid keeps clear.
- **Recalibrated** (1756 rooms):
  - **Exterior decks:** 363, most of them former `passage` rooms (277 before, 89 now).
  - **Hangars:** 79 → 35. The ones lost were 1–2 cell pockets outside hangar doors, labelled by the doors on
    their walls. The real bays stay hangars.
  - **Docking bays:** 6.
  - **Halls:** 255, median ceiling 2.
  - **Flagged case:** sample 3637050112's 12-cell "medbay" is now an exterior deck. It's open to space, and the
    medical block is in its wall, not in it.

### Calibration: the AD-09 Drilling Platform (2026-10-01)
A ground station with an automated, self-building drilling apparatus (the owner): a projector and three welders
at the top of the tower print the drill pipe, two pistons and connectors walk the string down, and an advanced
rotor turns the drill head. It's open-frame: one 5-cell room, no doors, no walk start. Its production floor (9
blast furnaces, 4 assemblers), the welders and the drill rig stood in no room, so they had no zone, and tools
voted for nothing. Up was already right (its catwalks, ladders and stairs).

Built (`analyze/layout.py`):
- **Machinery zones:** voting blocks in no room and on no room's walls cluster by zone (within one empty
  cell), two or more making a zone over their own cells. The AD-09's production floor becomes production. On
  the corpus ships they find hull cargo and engineering, and the VIi's exterior oxygen and algae farm banks.
  - Command blocks out there are equipment (comms gear, remote controls in the hull), not a zone, unless a helm
    seat is among them: then they're auxiliary controls when the rooms hold a bridge.
- **Rigs:** outside rooms, tools vote (RIGS: drilling, welding and grinding rig, kind `tool rig`). In a room
  they don't: a welder bay stays a hangar or workshop.
- **Apparatus:** a rig on a joint is one zone with its mount, the mechanisms beside it (pistons, rotors,
  connectors, merge blocks, projectors) and the rig tools near it. The AD-09's welders, piston string and drill
  head are one drilling rig (55 blocks). The III's and VIi's tool pistons are a drilling, a welding and a
  grinding rig each.
- **Room-only zones:** outside rooms a hangar door is a door, not a hangar, and an interior turret on the hull
  is point defence, not an armory: neither votes (ROOM_ONLY).
- **Corpus sweep** (586 designs, no errors):
  - machinery zones: engineering 567, cargo hold 168, bridge 42 (open cockpits with no room bridge), production 31,
    welding rig 30, drilling rig 10;
  - sub-grid zones: engineering 26, auxiliary controls 21, drilling rig 12.
- **Not plan rooms:** machinery and sub-grid zones are blocks, not air, so they're in the overlay and the report
  but not the generator's plan rooms.
- **To do:** the AD-09 has no walk (nothing to start from). An open-frame design's catwalks and ladders could
  seed the walk from where a jetpack lands.

### Built: the placement stage regenerates (2026-10-01)
Fidelity below 0.75 used to stop with "the placement stage can't regenerate its blocks yet". Now:
- **Shift tier** (placement 0.5–0.75): a share of the machines moves, growing as the fidelity falls. **Re-place
  tier** (0.3–0.5): all of them may move. The seed picks which ones and where, so each seed is another variant
  (`stages/placement.py`; the seed is in the build's tag).
- **What moves:** machines (production, cargo, tanks, power, batteries, gyros, jump drives, gas generators,
  upgrade modules). What doesn't: structure, thrusters, weapons, tools, doors, anything outside the hull, and
  anything used in person (lockers, cargo terminals, weapon racks: their use side isn't modelled for moves yet).
- **Pocket moves:** machines in the hull's dead space move within their pocket (shift) or anywhere in the hull
  (re-place). Dead space never touches a room's air, so rooms are untouched.
- **Exchanges:** machines in or on a room swap places with a same-footprint machine that:
  - seals every face the other sealed toward the room's air;
  - holds air the same way (both solid, or both letting it through);
  - carries every conveyor connection the other made (a container that passes the conveyors through is only
    replaced by one that passes them too).
  Within the room at the shift tier; across rooms, or with a hull machine, at re-place.
- **Kept with every move:** entity ids, settings, inventories and groups, so toolbars, timers and event
  controllers still work the machine; mirrored twins move together; the placement rules judge each new place;
  and each machine keeps its reach and sight from the walk.
- **Conveyors:** networks are kept whole and never joined. At the networks stage's re-place tier, an affected
  network's pieces that aren't a room's wall come out and are rerouted around the new places. Routes stay out
  of every room's air.
- **Master fidelity:** below 0.75 it moves the machines and regenerates the skin. Stages that can't regenerate
  yet (finish, modules, docked; zoning, envelope and systems lower down) keep their anchors and the log says so.
  Setting such a stage's own fidelity below its threshold still stops with "can't regenerate yet".
- **Variant check** (`verify.variant_check`, every build below fidelity 1): the built blueprint is analysed and
  compared with its source on room count, sealed share, room cells, walk cells, blocks usable in person,
  networks holding machines, and the largest network.
- **Results:** hand-built ships pack their machines into room walls with pass-through conveyors, so they vary
  little: the III almost not at all, the Red Team frigate in 4 machines. Designs with dead space vary properly:
  the Void Station moves 31 machines and makes 2 exchanges at re-place, with the variant check clean.
- **Performance (to fix):** the 11,000-block sample (3721804051) builds its shift-tier variant in minutes, but
  its re-place variant didn't finish in 2 hours. Each move's network repair rebuilds the whole grid's conveyor
  networks several times (routing.Networks per check), and the regrow reroutes piece by piece. Updating networks
  incrementally (only the ones a move touches), and capping how many networks one move may regrow, should bring it
  in line.
- **Next:** room generation (the zoning stage's shift and re-place tiers), which frees hand-built ships to vary.
  Also: a networks stage that rebuilds whole networks from scratch, and the finish stage (lights, panels,
  windows).

### Built: stretch (2026-10-01)
The first edit on a loaded design that makes room (Phase 3: "edits ... stretch"; hull growth is the owner's call,
so it's an explicit knob: `reproduce --stretch AT:CELLS`, and Stretch in the viewer's Build section).
- **How it works:** builders repeat cross-sections along a hull, so the stretch repeats a slice the design already
  repeats. A cut needs:
  - no block straddling it;
  - every block in the slice one cell thick along forward, with an identical twin in the slice beside it;
  - every block that isn't repeated ("left out" of the copies) in connected runs that touch one kind of air at
    most: one room (which grows), the dead space, or the open space. That's counted through blocks air passes
    (railings, screens) and against the next slice forward;
  - no conveyor blocks left out, and joints, connectors and merge blocks are never copied;
  - single-cell hull armour that doesn't repeat is fitted instead of left out: its profile at the cut's face, held
    along forward, takes the armour piece that fills it best, in a pose the source uses, with its colour, texture
    and weight. The copies meet both neighbours.
  Cuts are scored by the room air they cross, how near midship they are, and how few blocks are left out.
- **What moves:** the copies take fresh entity ids. Everything forward of the cut moves forward: blocks, group
  cells, and the sub-grids and docked craft attached there. Grid caches the game rebuilds (conveyor lines, oxygen
  rooms, deformation) are dropped. The stretched blueprint becomes the source the analysis and the engine run on,
  so fidelity, targets and variants all work on it.
- **Variant check:** it lets room and walk cells grow, but nothing may leak or come apart.
- **Results:**
  - The IVf, Vf and VIi stretch cleanly through their cargo decks (8–9 cuts each, nothing left out). Check-bp is
    clean, and a +3 render is seamless.
  - With fitted armour, shaped hulls stretch too. The Void Station has 5 cuts (62 pieces fitted). The Red Team
    frigate stretches near the bow (34 fitted, 10 left out) and the Starhold mid-hull. All pass the variant check
    and check-bp, and the frigate's render is seamless.
  - Interior structure that tiles along forward (walls, floors, catwalks, railings, windows, beams whose mesh
    spans the cell) is copied too. Stairs and ladders never are.
  - **Relaxed cuts:** a block crossing the cut goes wholly to the side holding most of it, and a machine with
    ports may be left out. The best candidates (6) are built and the first passing the variant check is kept, so
    nothing unsafe is guessed.
  - **The III:** only a trivial cut passes (its stern tip). Every midship cut opens a room or splits the network.
  - **The Stellar Horizon:** none passes; every cut splits a conveyor network.
  - **Why:** dense hand-built ships wall their rooms with machines and furniture (beds, assemblers, stowage,
    corridor pieces), so lengthening them is interior generation, not copying.
- **Next:** zone kits and furnishing. Learn from the corpus what each zone holds (its kit), then place a zone's
  kit into a room's spare air (big rooms, halls, stretched rooms), keeping the walk connected and every block
  usable. This is the base of all interior generation (Phase 3 zone targets, the III's galley and farms, and
  later the IV–VI interiors).
- Also fixed: check-bp read its verdict from the last line of stdout and stderr together. A log-file clash between
  two OfflineBaker runs put a stack trace there; it now reads stdout.

### Built: zone kits and furnishing (2026-10-01)
- **Zone kits** (`generator/kits.py`, `python -m generator kits` -> `research/kits.md`,
  `research/corpus/kits.json`):
  - What each kind of zone holds across the corpus (only `report.sources()`), per family: the share of designs,
    the count, the density per cell, how much stands in the walls, and the blocks used most.
  - For example, a galley holds kitchens and food processors; a farm holds farm plots or oxygen farms, planters
    and irrigation; quarters hold beds or cryo, couches, lockers, bathrooms and desks.
- **Facility targets** (`stages/systems.py` COUNTS; the viewer's target table lists them): kitchens, food
  processors, farms, irrigation, beds and bathrooms. They're the crew complement's facilities. The zoning stage
  owns them, because furnishing changes a room: from the swap tier (zoning below 0.95); at keep the build pauses.
- **Furnishing** (`stages/furnish.py`):
  - Where: into a room of the piece's zone (a kitchen into the galley), else onto the spare floor of a hall or
    another big room.
  - How: on walk cells against a wall, off doorways, upright, its back to the wall, a use face toward the walk.
    Long pieces stand on floor all along. Mirrored pairs only on a mirror-symmetric design.
  - Checked: each placement runs the walk model on the ship as furnished so far. Nothing may be cut off and
    every block used in person must stay usable, the new piece included (a piece can narrow a passage a character
    no longer fits).
  - Style: the design's own block of the family, else the kit's most-used block, coloured like the room's other
    furniture. Conveyor pieces join the main network where a route is found.
- **Variant check:** furnished pieces may take their own floor and room cells and nudge the sealed share; more
  blocks usable in person is fine, fewer never.
- **Results:**
  - Red Team frigate: 2 kitchens, or 4 farm plots, or an irrigation system, in its hall.
  - Stellar Horizon: 2 kitchens and 2 beds.
  - All pass the variant check and check-bp.
  - The III has no spare floor: its food variant needs room generation.

### Built: room generation, step 1: opening voids (2026-10-01)
- **The idea:** the air analysis already counts any sealed void with empty cells as a room, reachable or not. So a
  void beside the walk is a room that's only shut. When furnishing runs out of floor, it opens one:
  - one interior wall block between the void and a walk cell (single-cell armour, a wall or a panel; never a
    block with conveyor ports) becomes a door in the design's own door style, facing through;
  - the door seals as the wall did, so the rooms change only by gaining the walk;
  - the largest void with 4 or more cells of floor goes first, at most 3 a target, and the walk model checks it's
    reached and nothing else was lost (`stages/furnish.py open_void`).
- **Symmetry:** a one-sided room (an opened void) takes single pieces even on a mirror-symmetric design; a twin is
  needed only where the mirror is floor too.
- **Speed:** a walk-model run takes ~16 s on a 10,000-block station. Cheap checks pass each piece; the walk model runs
  after every 6, and the piece nearest any damage is taken back, its place ruled out, and the walk checked again.
  The air analysis is reused between checks until a door opens.
- **Where it applies:** the Void Station (9 voids), the Starhold (3) and the LIM Bengal carrier (2) have usable
  voids. On the Starhold, 40 more planters opened a 16-cell void and placed 18 (the rest pause for lack of floor), in
  8 minutes; the variant check and check-bp pass.
- **The III, the Red Team frigate and the Stellar Horizon have none:** they're packed tight. Their extra rooms need
  step 2, growing the hull: a new compartment outside it, its envelope and skin in the design's style (the stretch's
  fitted armour is a start), and its interior generated.

### Built: room generation, step 2: growing the hull (2026-10-02)
`generator/grow.py`; `reproduce --grow FLOOR[:SIDE[:SYMMETRY[:TWIN[:ZONE]]]]`, and `grow` in `/api/build`.
Hull growth is the owner's call, so it's an explicit knob like the stretch.

**What it builds:** a compartment on a vertical face of the hull, at a deck the walk reaches.
- **The way in:**
  - A wall block beside a walk cell becomes a door in the design's own style: armour, an armour
    panel or an interior wall, single-cell, no conveyor ports.
  - The walk side must be level floor: an empty cell over a floor, or a corridor, passage,
    catwalk or floor block. Never a slope, a window or a step.
  - Through thick hull, a passage of up to 3 cells cuts through armour and walls only, and stays
    enclosed.
- **The room:** floor × headroom (1 cell on large grid), walled by a shell. Where the hull stands
  in the shell, the hull is the wall. Every face of the room and passage must seal: the shell,
  the door, or an existing block sealing toward it (`air.seals`).
- **Kept clear:**
  - what blocks need in front: thruster exhaust 8 cells, tools 3, connectors 6, landing gear 2,
    solar and oxygen farms 2;
  - turrets and doors that open onto space;
  - sub-grids and docked craft with a margin;
  - craft spaces (pads, open hangars, docking approaches);
  - the open space beside any block that isn't armour or a wall.
- **Style** (the skin stage's methods on the new cells):
  - Shell cells touching the room stay cubes, so it seals. Edge and corner cells take the armour
    piece fitting the smoothed outline of hull and compartment, in a pose the source uses.
  - The smoothing radius is the one whose share of cubes comes closest to the hull's outside.
  - Colour, skin and heavy or light come from the hull's palette layer: shape class, skin or
    inside, and height, side and length bands.
- **Checked:** each written candidate must pass the variant check, with one more room per
  compartment (`verify.variant_check rooms_added`), and the walk must reach every new room.
  The best 4 sites are tried.

**Symmetry is a knob, not a rule** (the owner, 2026-10-02):
- Builders toggle mirroring whenever they like, so asymmetric additions are normal.
- A room asked for once needn't be mirrored into two copies of itself.
- **Knobs:**
  - `symmetry`:
    - `mirror`: the shell stays mirrored, as a pair on the sides or one compartment fore or aft
      centred on the mirror plane;
    - `none`: one compartment, wherever it fits best;
    - `auto`: mirror on a mirrored design (left-right score ≥ 0.8).
  - `twin`, for a mirrored pair's twin: `spare` (the default) is an empty room, bonus floor
    reported as such; `match` means it takes the same furnishing.
  - The room asked for always gets its whole floor, never half on each side.
  - `zone`: what the compartment is for (galley, farm, quarters…).
- **Recorded** beside the grown blueprint (`grow.json`: each compartment's cells, use and zone).
- **Furnishing uses it:**
  - a target's pieces go first into the compartment for their zone, or for any piece when no
    zone was given;
  - a spare compartment is bonus floor, used last;
  - a piece in the requested compartment is never mirrored into a spare twin.
- **The owner's answers (2026-10-02):**
  - **A spare room takes a suggested zone**, easy for the user to change.
  - **One lopsided room is the default.** Adding a zone with or without symmetry is an option
    of an **Add zone** button in the viewer. Its popup asks the zone's starting details: kind,
    floor, symmetry and the twin's use.
  - **The popup also asks how to integrate it:**
    - **Bolted on:** a compartment on the outside, as built for the frigate.
    - **Moulded in:** the hull and frame reshape around the new room, other rooms readjust as
      needed, and it doesn't look like a box on the side.
  - **The III's galley addition is to be like the IIIc** (a target for this one feature, not
    calibration data). The IIIc is the III moulded:
    - 9 × 11 × 17 cells grown to 13 × 11 × 25: 8 longer amidships, and 2 wider each side for
      flanges carried forward;
    - walls, corridors and catwalks extended;
    - thrust, power and solar re-sized to the III's own ratios;
    - inside: 4 algae farms, a farm plot with irrigation and a food processor, and 4 oxygen
      farms on the forward flanges, with a fore bay.
    - The IIIc isn't perfect. The galley must not go above or below the ship: no roof or keel
      compartment for it. It's moulded in at deck level.
- **To tune and give control knobs** (the owner):
  - When the shell is mirrored but one room was asked for, the twin is spare. Or should existing
    rooms grow and realign into the extra space? That last option isn't built: it needs the
    zoning stage to move room walls (the re-place tier).
  - How a spare room is offered: as free space, or suggested for a zone the design lacks.
  - Whether a mirrored pair is worth its cost, or one asymmetric compartment is preferred on a
    given design.

**Results:**
- **Red Team frigate:** a 3 × 2 room on the starboard side, or a mirrored pair with the port
  twin spare, through its own glass door. With `--target kitchens=+2` both kitchens go into the
  grown galley. The variant check and check-bp pass, and the render shows a chamfered pod in the
  frigate's red with grey heavy trim.
- **No site on the III, the Stellar Horizon or the Void Station.**
  - The III's walk is lined with machinery on every side (beds, catwalks, lights, medical,
    thrusters). A deck-level door would mean moving machines.
  - The Stellar Horizon's and the Void Station's outer walls at deck level are slopes, windows
    or catwalks, which growth rightly leaves clear. The failure message lists the reasons, most
    common first.

**Next:**
- **Ladders:** compartments needing a ladder, on the roof or keel, reached through a hatch.
  These are the ones the III needs for its galley and farms.
- **Freeing a wall:** moving one machine off a corridor wall (placement's re-place tier) to free
  a door site.
- **Palette tuning:** the shell's per-shape palette scatters heavy trim pieces; a face should
  read as one panel.
- **Lights and an air vent in a new room:** it holds air behind its door, but nothing fills it.
- **Analysis calibration:** a small grown room with only a few pieces reads as an airlock.
- **Small grids:** doors are large grid only here.

### Built: a moulded stretch, the III's galley (2026-10-02)
`stretch.py`: `--stretch AT:CELLS:moulded`. Moulding a zone into the hull, the owner's second
integration mode. A plain stretch refuses the III, because every midship cut parts rooms or
splits a conveyor line. The moulded stretch repairs what the cut breaks, as the IIIb's builder
did by hand:
- **Left-out cells** (machines, beds, desks in the slice):
  - A cell that's room air already, a block a character stands among, stays room air.
  - A run of solid ones touching one kind of air stays empty, so the room gains floor.
  - A run that would join two kinds of air is walled with armour cubes coloured like the slice's
    nearest armour. Air-passing copies (railings, catwalks) count as open, so nothing leaks past
    them.
- **Conveyor lines:** every connection the cut crosses is bridged through the copies with
  conveyor blocks (`LargeBlockConveyor`; small ports `ConveyorTubeSmall`).
- **Straddled cuts** are skipped. Cuts are scored by the room air they gain, nearness to midship,
  and few holes.
- **The variant check** for a grown hull allows the sealed share to rise, never fall. A
  furnished piece that found no conveyor route may stand as its own network, and the build
  reports it.
- **Furnishing:** a mirrored pair only where the target takes both, so +1 builds 1.

**The III** (`--stretch 4:4:moulded --target "food processors=+1" --target farms=+5
--target irrigation=+1 --stage zoning=0.9`):
- +4 cells at station 4, 38 % from the bow: 56 blocks copied (16 armour fitted), 32 cells
  walled, 4 conveyor bridges.
- In the hall it gained: a food processor, 5 planters, and an irrigation system.
- Variant check ok (every room sealed, the walk whole), check-bp clean. The render shows the same
  ship longer, plating and flanges continuous.
- At +3 only 3 farms fit; the auto cut (station 9, 69 %) gains corridor, not floor.

**Sun blocks** (2026-10-02, `stages/furnish.py add_sun`):
- **What needs the sun, from the game's own definitions:** algae farms and oxygen farms carry the
  solar logic (`NewSolarGameLogicComponent`), like solar panels. Farm plots have grow lights and
  work indoors. Planters are decor.
- **Targets:** `algae farms`, `oxygen farms` and `solar panels` stand on the hull's outside;
  `farm plots` and `planters` are furnished indoors. The broad `farms` stays.
- **How a sun block lies:**
  - flat, its panel (its Forward) along the design's up or down: two-sided;
  - every cell held by a solid face, a non-sun block whose face toward it seals (`air.seals`),
    so nothing hangs off a slope, a corner or another panel;
  - 6 cells of open sky in front, and never shading a sun block behind it;
  - clear of exhaust, tools, connectors, turrets, outer doors and craft (`grow.keep_out`).
- **Placement order:** a row of the design's own sun blocks first, then their height, then the
  face they use.
- **Tiers:** it only adds on the outside, so it's allowed at placement's keep tier. Joining the
  conveyors through the hull needs the swap tier (`--stage placement=0.8`), which swaps hull
  armour for ducts.
- **The III** (moulded +4): 4 algae farms on the new section's roof, three in a row, three on
  the conveyors. A farm plot, a food processor and irrigation inside. Variant check and
  check-bp pass.
- **More solar doesn't fit.** No full-faced, unshaded 2 × 4 surface is left. The IIIc's flanges,
  carried forward with their walls, are what hold its extra panels: **more solar needs the
  frame to grow**, the flange extension below. The first attempt, with looser support rules, put
  panels on the stern top and one on another panel: the detached look the owner warned of. The
  support rule above rules it out.

**Calibration: how sun blocks are placed** (the owner, 2026-10-02: they can face any way, and lying flat facing
up and down is the III's style; `research/tools/sun_survey.py`, `research/sun-blocks.md`):
- **The survey:** 574 sun blocks in 121 designs.
  - Facing on main grids: up or down 52 %, forward or back 28 %, left or right 20 %. Each faces
    out of the surface it's on, and most designs use one surface.
  - 39 sit on rotors or hinges (sun trackers, 7 designs including the Stellar Horizon: Phase 5
    modules).
  - 44 % hang with nothing solid behind them.
- **`add_sun` now:**
  - any outer surface, flush, the sign as the design has it;
  - the design's own surfaces first, then the corpus order;
  - a design that hangs its own arrays may hang new ones edge to edge with their row;
  - otherwise half the cells on solid faces (the owner's "nothing detached").
  - The III is unchanged (its own up and down).
- **Checked:** the Hestia gets its panels. The C22 merchant's array is full and corner-capped,
  so it reports that it needs a bigger frame. Growing a capped array (moving its corner panels
  outward) is still to do.

**Frame growth: the hull's runs carried through** (2026-10-02, `stretch.py _carried`):
- **The rule:** on the hull's outside, a run of identical blocks (the flange's Passage2Walls,
  plating) ending at the cut in end pieces (up to 3: the armour end, the PassageSciFi end wall)
  lengthens through the moulded section. Its end pieces move to the far end, as the IIIc's
  flanges were carried forward.
- **Sun rows:** a sun row ending at the cut leaves its continuation empty, and its end moves on,
  so the row can follow.
- **Rules refined** in `grow.keep_out` and `add_sun` to make room for it:
  - a turret's ring only at or above its mounting plane;
  - a block's front kept clear, not all its sides;
  - sub-grids that don't swing keep a 1-cell margin;
  - half a sun block's cells on solid faces (a panel along a flange wall, as the IIIc's inner
    panels sit);
  - shading checked only up to the first solid block;
  - solar panels placed before farms, and a row continues only with the same block;
  - a placement that seals off a pocket of air is taken back.
- **The III** (`--stretch 4:4:moulded`, `+1` food processor, farm plot and irrigation, `+4` algae
  farms, `+4` solar panels, `--stage zoning=0.9 --stage placement=0.8`):
  - the flanges lengthened from 2 to 6 Passage2Walls each side, top and bottom;
  - the 4 new solar panels continue all four flange rows (top and bottom, mirrored), flush on
    the flange walls: no panel hangs off anything;
  - 4 algae farms on the roof and bow top;
  - variant check ok (6 rooms, as the source), check-bp clean. The render reads as the IIIc's
    long flange arrays.

**The owner's review of the galley variant (2026-10-02), and fixes:**
- **"The stretch shouldn't change the thrust-to-weight ratio by filling the side with
  thrusters."**
  - A stretch, moulded or plain, now copies structure only (`stretch.STRUCTURE`, `TILES`):
    armour, walls, floors, corridors, catwalks, windows, lights, and conveyor pipes, which carry
    networks.
  - Systems never multiply, and re-sizing them is a target of its own. The III keeps its 28
    thrusters.
- **"Conveyors shouldn't sprawl over the outside to reach the sun blocks."**
  - Furnished and sun pieces route only through the hull's inside (`routing.route outside=False`,
    at most 25 cells). Swapping hull plating for armoured ducts is fine, and a route may end at a
    network port walled in by plating, swapping it (`Networks.open_ports` with a tier).
  - A ported sun block prefers a place whose ports press against plating or a port, as the
    IIIc's flange farms do. It's tried at up to 40 places for such a route, else placed by hand
    and reported.
  - The III: 0 of 44 conveyor blocks outside the hull. The irrigation and food processor are
    joined, plus 2 of 4 algae farms; 2 work by hand.
- **"Where are the farm plots?"** The farm plot stood beside a copied thruster in the new
  section. It's now in the hall's lower level, inside the ship: the cutaway shows it.
- **"The armour pattern looks zoomed in too close."** The owner's in-game screenshot (an 8 × 7
  platform) showed one atlas's panel layout running across many blocks.
  - **Cause:** the game's renderer divides a model's UVs by its `PatternScale` as it loads the
    mesh (`MyMeshes`). The dump didn't, so each square-plate tile showed 4 × 4 cells of its
    16 × 8 atlas instead of 1.
  - **Fix:** `ModelDump` divides the UVs as the renderer does; the square plate now spans 1/16 ×
    1/8. Armour atlases are fetched at 8× the texture setting (4096 at the default), since a
    block now shows one cell.
  - **Checked:** an 8 × 7 platform shows the panel layout running across blocks, as in-game.

**Second review (2026-10-02), and the growth knobs:**
- **"No sun blocks on pistons":** the last build put them where a piston's travel needs
  clearance.
  - Pistons now keep their whole stroke clear along their Up, plus 2 cells (`grow.keep_out`).
  - Joints, connectors, merge blocks and landing gear keep their neighbours clear.
  - A sun block rests only on structure (`furnish.SUN_SUPPORT`): armour, panels, walls, floors,
    corridors, catwalks, trusses, windows. Never a mechanism, a machine or a weapon.
- **"Control knobs as the III branch's variant rules":** its `growth.py` kept the III's ratios
  on a heavier variant: thrust per direction, batteries per worst-case ion burn, reactors per
  battery, 1 hydrogen engine per 3 reactors, tanks per hydrogen consumer, solar per battery in
  quads. Only the III's kinds, in mirrored pairs, a lateral pair being one per flank.
  - Here, `reproduce --keep accel,power,storage,h2,solar` (with a stretch or a growth) sets
    absolute targets from the original:
    - its acceleration in every direction;
    - power, storage and hydrogen scaled by the mass;
    - solar panels by the mass, in quads.
  - Targets now run furnishings, then sun blocks, then thrust and power, each measured as the
    ship stands.
  - A lateral thruster's mirror pushes the other way, so it counts toward the opposite target:
    a lateral pair is one step each way (`_grow twin_counts`).
- **The III, moulded +4 with `--keep` and the galley targets (`--auto most`):**
  - back, left, right, up and down at 3.48 against 3.50 wanted; forward 9.91 of 10.71 (no
    more room at the stern);
  - power 31.3 of 34.9 (the nearest whole reactor step);
  - storage and hydrogen unchanged: no dead space left for batteries or tanks. The III branch
    grew its bay when a slot ran out.
  - Variant check and check-bp pass.
- **Still wrong in that build:**
  - The new thrusters stand as blocks on the roof and keel. The III branch extended each bank
    along the hull wall where its flames clear: that rule is next.
  - The algae farms lie on the open roof. The IIIc put them on the flange decks just aft of the
    panels, ports forward into junctions.
  - The machinery growth needs the bay to grow when no hidden cell is left.

**Third review (2026-10-02): farm feeds, and placement warnings:**
- **"The algae and O2 farms aren't connected":** a route kept inside the hull may now start with
  one junction on the deck at a sun block's port, turning straight into the hull (the IIIc's
  feeds). Every farm joins the main network. The only new exposed pieces are those junctions;
  the rest are armoured ducts that replace plating flush.
- **"The hull may stretch so the farms sit on the flanges"**, then **"if preferred placement
  can't be made, warn in the build log, still place where it can, and name the knobs that would
  allow it; general behaviour of any placement"** (the owner):
  - Every placement path has a preferred place:
    - sun blocks: beside the design's own sun blocks, on their planes;
    - furnishings: their zone's room or a compartment grown for it;
    - thrusters: continuing a bank of their direction, inside the hull's bounds;
    - other systems: within the learned placement rules, and for outside mounts, inside the
      hull's bounds.
  - Pieces that can't take the preferred place go where they fit. `Site.warn_off` logs a
    `warning` naming the knobs that would allow it: a longer stretch, `--grow`, a lower
    `--target`, `--keep` without it, `--auto asymmetric`, `--access`/`--visibility`, and manual
    placement (phase 7). It never offers a knob that can't help: with no room of a zone, a
    stretch won't make one.
  - The CLI counts the warnings; the viewer shows them above the build log.
  - **Fixes** (the owner: "recommended/automatic adjustment options, as the error messages
    have"). Each warning carries adjustments; the viewer shows them as buttons, the recommended
    one starred, plus "Apply all recommended", and the CLI prints them as flags:
    - stretch, moulded, with `:fit`;
    - ask only for what took a preferred place, or drop the addition;
    - grow a compartment for a zone the design has no room for (one per request);
    - single additions rather than mirrored pairs.

    Applying one patches the request, sets the panel's knobs to match, and builds again. A
    warning no fix is known to resolve says so: thruster banks along the hull wall aren't built
    yet.
  - `--stretch AT:CELLS:moulded:fit[=N]` is opt-in.
- **Thruster banks** (the III branch's `place_thrusters`, generalized into the engine):
  - **Wall slots:** from the swap tier, a new thruster may take single-cell hull armour's
    place, which is removed first and its mass taken off. Only the nozzle needs open space; the
    flame check covers that.
  - **Never beside a room:** a slot never borders room air or the walk.
  - **Preferred:** in a row of its bank (nozzle face in the bank's plane, within the bank
    thruster's span on one other axis), at most a cell's gap away (`BANK_GAP`).
  - **Ordering:** thrust is sized last, against the measured mass; the running tally missed
    what furnishings and sun blocks add. A second pass tops up each direction that the later
    directions' thrusters made heavier.
  - **On the III:** the stern bank takes its new thrusters in line (4 of 4 at x1.3 forward).
    The flank banks are hemmed in by machinery and corridors, so lateral thrusters still stand
    on the roof and warn. The III branch grew the bay there, which still needs the bay to grow.
- **Thruster type knobs** (the owner, 2026-10-02: "which thruster types are scaled, and absolute
  options vs thrust-to-weight, which stays the default"):
  - **Pins:** `thrusters.<dir>.<type>` counts (`--target "thrusters.forward.hydrogen==2"`:
    exactly 2) are placed before acceleration.
  - **Fill:** `--thrust-fill DIR=TYPE[+TYPE]` picks the types an acceleration target scales,
    tried in order; the default is the direction's own dominant type.
  - **Scaling down** never removes a pinned type or a type outside the fill.
  - **A type the direction lacks** is copied from one pushing elsewhere, else the game's small
    model of it.
  - **The viewer** has a Thrusters table: counts by type and direction, a typed number pins
    it, and a Fill dropdown per direction.
  - **Removal plugs the wall:** a thruster removed from the hull's wall leaves armour behind
    when the hole would open the air (`_plug`), and isn't removed if it still would.
  - **Air check:** a placement that took hull blocks away is accepted only if the room cells
    and their seals stay as they were (`air_kept`).
- **Conveyors over the outside are a knob, not a rule** (the owner: unexpected on the III, but
  bases join separate structures by conveyor, and large ships may carry side modules).
  - `--conveyor-outside never | avoid | allow`, also in the viewer's Build panel.
    - `never`: inside only.
    - `avoid`: inside first; outside where no inside route is found, with a warning and fixes.
    - `allow`: outside runs are normal.
  - **Defaults by class:** `avoid` for ships and rovers, `allow` for stations and bases; to be
    calibrated on the corpus.
  - **Every route follows it:** sun blocks, thrusters, machinery, placement.
  - **The farm feed junction** is a one-cell allowance under any policy.
- **Machinery bay** (the III branch's `NeedSpace("bay")`):
  - `--bay N` (also a Build panel knob, and `--stretch bay:N:moulded`) is a moulded stretch at the
    best cut through machinery, after any other stretch. A cut scores the enclosed dead space its
    copy would gain, not counting cells a conveyor bridge will take.
  - An unmet machinery target (storage, tanks, power, cargo) gets the fix only where such a cut
    exists, otherwise a warning saying why.
  - **Finding:** in the corpus only 3 rovers have such a slice, and even their cuts fail the
    stretch's own checks. Ships pack their machinery against rooms. So growing machinery on the
    III needs **machinery placed in rooms** (against an engineering room's walls, off the
    walk): not built, and a design choice for the owner.
- **Machinery in rooms** (the owner, 2026-10-02: "both, as a knob"):
  - `--machinery-rooms dead | walls | hidden | both` (default `both`). Machinery with no dead
    space left stands in a host room:
    - `walls`: against its walls, resting on a block, off doorways;
    - `hidden`: behind a false wall, a closet a cell deep along the wall, walled in full height
      with the design's own armour cube (ends closed), sized to the need and mirrored when
      symmetric;
    - `both`: walls first, then hidden.
  - **Checks:** every place in a room passes the walk model: no walk cell cut off, no block
    made unusable, no room filled to nothing.
  - **Host rooms:** `--machinery-hosts` (default engineering, production, cargo, refinery,
    workshop, hangar, storage; hall, passage and others on request).
  - **Warnings and fixes:** every piece in a room warns, with the other modes and other host
    rooms as fixes. A `dead` build short of its target gets the room modes as fixes.
  - **Variant check:** the room cells taken widen its allowance.
  - **Results:**
    - The Fortuna, storage ×1.5: 6 batteries placed by each of walls, hidden (two closets) and
      both; checks pass.
    - The III: its engineering room is full, and its other rooms are full of catwalks and
      corridors, so the default hosts can't take more. The galley build with `--machinery-hosts
      engineering,cargo,hall` places its battery in the stretched hall.
- **Fixed on the way:**
  - At the zoning keep tier, a room the walk doesn't reach was treated as dead space, and
    batteries filled a 6-cell room on the Fortuna. Every room is kept now.
  - A block at (0, 0, 0) has no `<Min>`, which crashed the stretch.
  - The variant check counted "not measured" on both sides as changed.
- **Viewer and `shot`:** `&view=` / `--view` names the camera's side: front/back, left/right
  and top/bottom, joined by "-". It retries up to N (4) more stations while
    a warning a longer hull can help remains, and keeps the first build with none (else the
    fewest). On the III's galley the farms reach the flange rows at +7.

**Still to do for the IIIc-like galley** (the owner's target):
- farm "valleys" as the IIIc's: slopes beside the farms so they sit in the roof, not on it;
- the irrigation, and the farm that found no route, joined to the conveyors (worked by hand now);
- thrust and power re-sized to the III's own ratios (solar: done above). **More solar, as the IIIc did, but
  every panel flush on the main grid's hull, continuing an existing row.** Never like the
  triangular corner panels on the rear of one variant, which looked detached from the main grid
  (the owner, 2026-10-02);
- the oxygen farms on flanges carried forward (widening the hull: the envelope stage);
- the gained space made into the zone's own room (walled off as a galley), not only floor in
  the hall.

**For the owner's UI decisions:**
- an Add zone button with a popup: kind, floor, symmetry (lopsided by default), the twin's use,
  and integration, bolted on (`grow.py`) or moulded in (`stretch.py` moulded);
- a spare room gets a suggested zone, easy to change.

### Calibration: craft spaces and connectors (2026-10-01)
Built (`analyze/layout.py`), from the calibration queue below:
- **Craft spaces:** a landing pad or an open hangar is open space outside the hull's envelope, so it was never a
  room; only its leaky corners showed, as exterior deck.
  - **Seeds:** connectors (and docked craft standing in the open).
  - **The space:** from each seed, the sheltered open space floods out: empty cells with the hull within 10
    cells in at least 4 of the 6 directions. It takes in the exterior-deck cells it touches.
  - **Labels:** `landing pad` when half or more is open along up; else an `open hangar` (a hangar's subtype)
    from 32 cells; else a `docking bay`. Spaces under 4 cells are gaps in front of a port, not spaces.
  - These zones are open space: in the overlay and the report, not the generator's plan rooms yet.
- **Red Team frigate:** the protected stern landing pad (116 cells, 75 % open above), the open hangar abeam
  (87 cells, roofed, the full width of the ship) and a belly docking bay (24 cells). Its exterior-deck
  fragments now belong to the pad and the hangar.
- **Stellar Horizon:** its starboard top deck is a landing pad (133 cells), next to the side control seats and
  the landing gear the owner described as docking clamps for larger craft.
- **Connector purposes:**
  - `craft`: a docked craft is at it.
  - `docking`: in or opening onto a docking area.
  - `apparatus`: on a tool rig's sub-grids, or mating with the design's own blocks. The AD-09's drill string
    connectors are this.
  - `link`: facing another connector of its own grid (a conveyor link, an ejector chain).
  - `port`: facing open space with room to approach. An exterior docking or transfer port, or a docking arm's
    (the III's two).
  - `unexplained`: everything else, listed for review.
- **Corpus sweep** (586 designs, no errors):
  - craft spaces: 38 landing pads, 34 docking bays, 26 open hangars (rooms recalibrated, 1756: exterior deck
    363 → 312, now landing pad 20, open hangar 27, docking bay 10);
  - connectors: port 566, docking 228, apparatus 72, craft 23, link 17, unexplained 60 in 41 designs. The
    unexplained ones are listed in `research/connectors-review.md`. One is the Stellar Horizon's connector in
    the stern cargo hall's floor.

### Calibration: the Void Station (2026-10-01)
The owner's description: 4 small pads and 2 medium/large pads (up to 3 small ships each), with 6 docking bays (1 per
pad), plus a docking bay under the main structure holding the Sherper Tug. The connectors' names agree: "Pad A-D
Connector 1" (up) and "2" (the bay at the arm's tip); "Pad E/F Connector 1-6" (up, 3 positions of 2), "8" (the
bay recessed at the deck's end), and "7, 9, 10, 11" (along the platform edges, facing out). Names aren't a rule (most
designs don't name blocks), only the check.
- **Before:** each large pad showed 2 of its 3 positions, as thin strips. The small pads were open hangars (the
  sheltered flood spread between the arms and the core). No small pad's docking bay was found.
- **Built:**
  - An up-facing connector with HEADROOM (10) cells of open sky is a landing position. Its pad is the deck
    around it: the empty cells of that layer with the deck beneath and sky above, up to railings and walls, taking
    in exterior-deck catwalks.
  - Neighbouring up connectors are one position (a craft's pair).
  - These open pads come before the sheltered flood, and a sheltered flood never swallows one.
- **Now:**
  - 4 small pads (one position each) and 2 large pads (three positions each).
  - The large pads' 2 docking bays and the bottom bay, as before.
  - The Red Team frigate's stern pad is now its open deck layer (35 cells). A 9-cell exterior-deck corner beside it
    stays separate.
  - Cross-check on the Stellar Horizon (the owner: it has no landing pad). Its starboard top deck had been a
    "landing pad" because a sheltered space over half open above was called one. Now only an open pad is a
    landing pad; a sheltered space is an open hangar (roofed and big) or else a docking bay. The owner then: the
    walkway by the starboard docking arm and side controls is just exterior deck; only the landing gear is the
    docking bay. So a sheltered space mostly open above with no craft in it is no craft space (the walkway stays
    exterior deck). A landing gear or magnetic plate whose pad (its Down: it mounts by its top) faces sideways or
    up is a docking clamp, and its docking bay is the open cells at its pad. One facing down is a foot. The Stellar
    Horizon has three clamps (two starboard, one port, beside the drone bays) and no pad.
  - Corpus sweep after (586 designs, no errors): docking bays 173 (from 34: every side- or up-facing landing gear
    is now a clamp; worth checking for gear used otherwise), landing pads 68, open hangars 19; connectors port 509,
    docking 276, apparatus 72, unexplained 69 (`research/connectors-review.md`). Rooms recalibrated (1762).
- **Answered by the owner:** the large pads' side connectors (7, 9, 10, 11) are separate docking bays too, like
  each small pad's arm-tip connector. So a connector facing sideways onto open space, with BAY_APPROACH (10) clear
  cells ahead, is a docking bay of its own: the open cells at its face. A connector holding a docked craft is
  skipped, because the craft's bay covers it (the Stellar Horizon's two drones have exactly two bays).
  - The Void Station: 6 pads and 15 docking bays (12 side ports, the 2 recessed large-pad bays, the bottom bay).
    Every connector is explained.
  - Corpus sweep after (586 designs, no errors): docking bays 416 (from 173: most exterior ports are now bays),
    landing pads 68, open hangars 19; connectors docking 513, port 275 (those without a 10-cell approach, or on
    joints), apparatus 72, unexplained 66.

### Queued: generation chains, the stretch's floor, sun decks that widen (the owner, 2026-10-02)

**Recommended order:**
1. Sun decks that widen (the IIIc look).
2. The stretch's floor.
3. Generation chains.

Built the same day, beforehand: mirroring by kind (`--symmetry GROUP=mirror|none`; the
viewer's "Mirroring by kind"). Furnishings in rooms default to one-sided; sun blocks, thrusters,
machinery and mounts follow the master toggle. So a one-sided galley no longer needs the master
off, which also un-paired the thrusters and sun blocks.

**1. Sun decks that widen** ("the sun blocks should look like IIIc–IIIe's"; they're good, not
authoritative: "we're aiming for better", the owner).
- **Built (2026-10-02):** `--sun-wings N` (the Build panel's "Sun deck wings").
  - What IIIc actually does: its hull is the III's width; the panel rows hang outward
    edge-to-edge from themselves, 2 cells past the hull's sides, with nothing beneath (corner
    panels at the ends). So there's no new deck frame, just wings.
  - A sun block may hang outward from a row of its own kind, in the plane of one of the
    design's own sun rows, up to N cells past the hull's side. Every cell hangs off the row or
    the hull just inward of it: never lengthwise past the row, never alone.
  - Held places fill first, then wings. A sun-row warning recommends wings first.
  - Fixed: the "never shade a sun block" check counted a panel under a deck (facing down) as
    shaded by one above it.
  - Solar is placed before the farms: tried the other way round, the panels came up short and
    the farms were no better.
  - **On the III** (the owner's settings, 16 panels, wings 2, +8 like the IIIc's length): all
    16 panels in wide rows top and bottom, the algae farms in the rows; the oxygen farms still
    land on the roof.
  - **Built next (2026-10-02, the owner: "knobs for directions and rectangle vs triangle"):**
    - `--sun-surfaces KIND=top+bottom+sides+ends` (solar, algae, oxygen or all): where each kind
      may be added; any by default.
    - **Fixed (the owner's report: "solar only added to the top flange, it should add to top and
      bottom"):** nothing shared additions between the surfaces the design's own sun blocks use,
      and the top won the ties (the corpus favours up). Now one more goes where the fewest were
      added for what the design had there.
    - **Sun zones** (the owner: "add to solar zones evenly unless knobs control a zone"): the
      design's sun blocks in clusters (sharing a face across their plane, facing the same way),
      named SURFACE-SIDE (the III: top-left, top-right, bottom-left, bottom-right).
      - Additions are shared evenly between zones, as many as each held.
      - `--sun-zone NAME=WEIGHT` (or `all=`) raises a zone's share (2: twice), lowers it, or
        stops it (0: not even a mirror twin goes there). The viewer's Sun decks lists the zones
        with a weight each.
      - The III, 12 panels: 3 to each zone. With top zones at 2 and bottom-left at 0, the top
        zones take the most and bottom-left none.
    - **Fixed on the way:** a stretch's filler cells stayed swappable after a rejoin route put
      ducts there, so a later route (a farm's feed) replaced one and split the main conveyor
      network. A route's ducts are never filler.
    - `--sun-wing-ends square|angled|stepped`:
      - square: straight ends;
      - angled: each wing column's fore and aft panels become corner panels, up toward their
        end, Corner or CornerInverted by side, facing and end (the IIIc's arrangement exactly);
      - stepped: each column farther out is a panel shorter at each end, with corners at the
        steps (a curved taper; needs wings of two columns or more).
    - The viewer's "Sun decks": a surfaces table per kind and the wing ends.
    - **On the III +8** (tested with solar limited to the top): angled (wings 2) puts 14 of 16
      panels in the rows; stepped (wings 4) puts all 16 in a tapered deck.
  - **Next:** the oxygen farms still land on the roof (their rows are full or shaded); farms in
    line on the decks. Farms may stand sideways where the place makes sense (the owner); a
    facing knob is welcome but not needed.
- **Original plan, for reference:**
- **What IIIc–IIIe do:** their flange decks grow outward. The solar decks, top and bottom,
  become wide wings past the hull, with angled ends, many more panels, and the farms in line on
  the deck. Lengthening the hull (a moulded stretch) only extends the deck's rows, and what
  doesn't fit lands on the roof.
- **Plan:** a sun-deck growth step (the envelope stage).
  - When sun blocks find no preferred place, the deck that carries the design's sun rows grows
    outward, edge by edge, by copying its outer column: the deck frame (catwalk trusses, armour
    rims) and its end pieces, carried out like the stretch's runs.
  - Knobs: how far (cells), which decks (top, bottom, both), and the end shape (square, or
    angled like the IIIc's slopes).
  - Mirrored with the sun group's symmetry. A warning fix offers it.

**2. The stretch's floor** ("not filled with conveyor blocks"). **Built 2026-10-02:** a moulded
stretch fills by default (`--stretch ...:moulded:floor=fill|copy`; the viewer's "New section's
floor").
- The cut's conveyor blocks aren't repeated and its lines aren't bridged. Their cells take the
  design's floor block: the most common structural block under its rooms (the III: the light
  armour cube; it walks on conveyors otherwise).
- `stretch.json` beside the stretched blueprint lists the filler cells and the lines to rejoin.
- At build, `adjust._rejoin` joins each pair not already one network, by the router. The filler
  may be swapped for armoured ducts at any tier. Each stretch check skips networks until then.
- **The III +8:** 24 floor cells filled, 3 lines rejoined with 8 duct pieces (one route joined
  the network; the other two lines were then already on it). The section's floor is armour plus
  one armoured duct line.
- Lines that can't be rejoined warn, with "copy the cut's conveyors" as the fix.
- **Original request:**
- The stretch copies a slice's conveyor blocks like structure: 18 conveyor blocks in the III's
  +6 section, 3 a slice.
- **Instead:** the new section's floor gets the grid's own floor block (its most-used floor
  piece there, else its light armour cube). The networks the cut parted are then joined by the
  routing stage like any other route: the fewest pieces, armoured ducts through the floor where
  the style has them.

**Build trace (built 2026-10-02, the owner):** `reproduce`/`replay -v` (steps) or `-vv` (detail),
or `GEN_TRACE=N`.
- Flushed, timestamped lines in `build/generator/trace.log` (the previous run kept as
  `trace.prev.log`). Every viewer build traces at level 1 into `build/generator/viewer/trace.log`;
  the Build panel's "Build log detail" raises it.
- Lines cover stages, each target, each placement step with its timing and candidate counts, the
  stretch's cuts and fit retries, and at detail level the places tried and why they were refused.
  A stall or loop shows where it is.
- **What it found** in a build that seemed hung:
  - Sun placement had no cap on the places tried in a step (each try runs the air analysis):
    now `MAX_TRIES` (120).
  - The candidate scan rechecked shared cells: a per-cell cache, 5.5 s down to 1.5 s a step.
  - Stretch-to-fit rebuilt 7 times while warnings no longer length could fix remained: it stops
    after 2 longer tries in a row no better (`FIT_PATIENCE`).

**Rooms open or enclosed (built 2026-10-02, the owner: "rooms need to be optionally open or enclosed;
the III has a medbay open to the ship, missed in the analysis").**
- **Analysis:** a block that makes a zone by itself (`layout.SOLO`: a medical room, a toilet, a
  kitchen) keeps the air beside it as that zone, even inside a hall or a bigger room, and isn't
  merged away as too small.
  - Rooms whose air holds more than one zone list them as `open_zones`.
  - The III now reads hall (35: engineering 11, hall 11, **medbay 8**, cargo hold 3, office 2).
- **Generation:** a moulded stretch's zones are open (the default: part of the hall) or
  enclosed (`--stretch ...:zone=galley+farm:rooms=enclosed`; the viewer's "New section's rooms
  are").
  - Enclosed: every zone cell beside another room's air becomes a bulkhead, the design's light
    armour cube. Pass-through blocks there (catwalks, railings) are taken out; solid ones stay
    as part of the wall.
  - One door a walk level a bulkhead (the design's own upright one-cell door), at the most
    central cell the walk crosses. Two zones meeting share one bulkhead.
  - The rooms made are counted from the air, and the variant check expects them.
  - **The III +5, galley + farm, enclosed:** 3 bulkheads, 9 wall blocks, 6 doors (the hall's
    deck and catwalk levels), 3 rooms made, checks pass. The kitchen, food processor and farm
    plots fit; the irrigation no longer does in the smaller farm (a longer stretch gives it
    room).
- **Next:** bulkheads in the design's interior wall style (panels) rather than armour cubes;
  enclosure for grown compartments' twins; the Add zone popup's open/enclosed choice.

**Add zone and live mode (built 2026-10-02, a first pass; the owner: "a secondary option: iterate as we adjust
knobs, validate on demand").**
- **Add zone** (the gen bar's button, a dialog): the room's kind; how it joins the ship; and its
  furnishings (the zone's default kit, counts editable).
  - Moulded in: a stretch whose new section is the zone, with a length and open or enclosed.
  - Bolted on: a compartment, with floor, side, one-sided or mirrored, and the twin's use.
  - It makes one step. The panel takes it (stretch, zones, targets, compartments), so a rebuild
    from the source has it; then all at once generates, and live applies it to the ship shown.
- **Live mode** (the Build panel's Generation: all at once | live):
  - A change to a target row, a thruster pin or an added zone is built from the ship on screen
    (`/api/build` with `src` the current blueprint and `live: true`: the end-of-build checks are
    skipped, "most" is taken). The render reloads.
  - Structural knobs (stretch, bay, fidelity, seed, block styles, placement rules) rebuild from
    the source with the whole panel. Generate becomes "Rebuild from the source".
  - **Validate** (the gen bar) runs `validate.py` from the last validated ship (air plugs,
    conveyor rejoins, pathing), applies the repairs, and reports what the ship keeps from its
    source.
  - A build's zones travel with it (`grow.json` and the stretch's filler are copied beside each
    built blueprint), so a step still knows the ship's zoned sections.
  - **Fixed:** work folders were named after their source's whole path, so a build of a build
    hit Windows' path limit; long names are cut with a hash (`convert.work_name`).
  - **Tested** on the III: a first build, a solar step, a moulded galley added from the dialog
    (the ship became "stretched +4", 496 blocks), then Validate: all four checks pass.
- **More zone kinds** (the owner: "shouldn't we have more zone types than that?"). The dialog's list is
  the engine's (`furnish.ZONE_KITS`, served with the design), 14 kinds: galley, farm, quarters,
  bathroom, medbay, office, lounge, lab, armory, bridge, production, cargo hold, engineering, spare.
  - Twelve new furnishing targets, each with its zone and a default block: medical rooms, refill
    stations, survival kits (medbay); desks (office); couches, entertainment (lounge); lab
    benches, lab equipment (lab); lockers, interior turrets (armory); consoles (bridge); food
    dispensers (galley). They're rows in the targets table too.
  - Machinery rooms (production, cargo hold, engineering) host their machines: a zone added for
    them counts as a machinery host room.
  - **Tested on the III +4:** lounge (2 couches), lab (a bench), armory (2 lockers) and medbay
    (a survival kit, a refill station) furnish in their new section. A 2 x 2 medical room finds
    no floor in the III's narrow hall, and says so.
  - **Not offered yet** (they need structure, not only furniture): hangar, landing pad, airlock,
    brig, gym, observatory, docking ring, shipyard bay.
  - **Next:** in-place render updates (add and remove instances without a reload); steps
    listed with undo; this becomes the generation chain's lightweight step.

**3. Generation chains** (iterative growth).
- **Two actions** (the owner's revision, 2026-10-02):
  - **Generate from source:** a fresh chain from the source; a random seed when there's no
    source.
  - **Generate from this generation:** "this" is the one the viewer is showing.
  - Each build in a chain has its own knobs, so mirroring, zones and the other knobs apply step
    by step.
- **Generating in the middle of a chain** drops the generations after the one shown. A new
  chain continues from there: no branches are kept.
- **The viewer's Source/Generated switch** becomes a list to cycle through: source, gen 1,
  gen 2 ... latest.
- **Each generation keeps its own settings.** Selecting it loads them into the panel.
  - Fidelity and targets are relative to the previous generation, not the source.
  - The read-only "source" values show the selected generation's parent, plus the original
    source for reference.
- **Storage:** chains live in `build/generator/chains/`, one folder a chain: each generation's
  blueprint, its request, and its parent. The build log records the chain and generation. The
  CLI gets `reproduce --from-chain CHAIN[:N]`.

### Calibration queue (the owner, 2026-10-01)
- **Red Team Exploration Frigate** (corpus 3608435872): a protected landing pad on the stern deck, and an open
  hangar (a landing bay) abeam of the ship. Both are partly zoned as exterior deck. Landing pads and open bays
  need labels of their own: open to space by design, holding (or sized for) a craft.
- **Connectors mark docking areas** (the owner): a connector is a key indicator of a docking area (hangar,
  docking bay, landing pad), though not the only one. It should support those zones (with a craft in place or
  not), and the analysis should flag every connector that isn't part of a docking-related zone (a cargo
  transfer port, an ejector, or a missed bay) for review. After the 2026-10-01 fix, connectors don't create
  hangar zones by themselves; they still need to count as evidence.
  - Not every connector outside a docking zone is a miss. The AD-09's connectors link its drill apparatus (its
    own sub-grids, on the piston string) to the grid's conveyor system. So each connector gets a purpose:
    - **docking:** in or beside a docking-related zone, or holding a docked craft;
    - **apparatus link:** mating with, or sitting on, a sub-grid the design's own joints carry;
    - **transfer port:** on the hull, joined to the cargo network, with no craft or bay;
    - **unexplained:** the ones flagged for review.

Still to do: **backups in other zone types** (calibrate on the corpus first). Candidates:
- a second engineering space (backup reactors or batteries, emergency power);
- a second medbay or survival-kit station;
- backup life support (a second O2/H2 farm or generator room);
- a secondary armory, and auxiliary cargo.

Each would be a subtype (`auxiliary <kind>`, or a named one like `emergency power`). It needs a rule for which
zone of its kind is the main one: the biggest, the most furnished, or the one on the main conveyor network, with
the others separate or isolated by sorters. The generator then uses the pair: a zone target names a kind and,
optionally, how many auxiliaries; placement rules and knobs set at the kind apply to its subtypes unless
overridden (the same override tiers as the style and placement knobs).

## Decisions
- **Calibration data** (the owner, 2026-10-01): the generator is agnostic. Only the Workshop corpus, the extra
  sample and the game's own designs calibrate it (`report.sources()`). The OFSV IV–VI blueprints (IVa–f, Va–f,
  VIa–i) and the III's variants (IIIa–e) are not the desired state and never calibrate it: no learned ranges, rules
  or statistics from them. They may serve as test inputs. Analysis rules drawn from them came from the owner's
  stated intent (the IV–VI tower bridge and bow auxiliary cockpit), not from measuring them.
- **UI:** a local web page (Flask plus three.js) opened in your browser, not a desktop app.
  There's nothing to install, and it fits the headless tests. The UI grows with every phase and
  is used while testing; every action also has a headless command.
- **The OFSV branches** stay as references and supersede nothing. The generator treats the OFSV
  ships like any other blueprint.
- **Modded blocks:** the generator is extensible (above). The 52 modded kinds in the corpus (in 4
  blueprints) are flagged in the analysis until someone adds their entries.

## Verification
- **Phase 0:** the UI renders the III, a small-grid ship, a rover and a station from the corpus.
  The CLI renders the same headless (`bpview`).
- **Phase 1:** analysis reports for all 49 blueprints. The III's report matches our known zones,
  rooms, modules and palette.
- **Phase 2:** the III reproduced at 100 % (`verify.py`), with check-bp clean. Corpus
  reproductions scored and rendered side by side with their originals.
- **Phase 3:** the new III variant passes every universal and class check, plus your visual
  inspection in the UI and your in-game test.
- **Phase 4:** random designs pass every universal and class check across seeds. The fleets are
  for your review in the UI, and your in-game test.
- **In-game tests** only in phases 3 and 4. Before that, the checks and the UI's live renders
  (and headless renders) are the review. I never touch saves or worlds.

### Built: the airlock kit (2026-10-02)
The owner: "Need an airlock kit", with "an optional isolated airtank on a separate conveyor network".
- **Kind `airlock`** in the Add zone dialog and `--grow FLOOR:SIDE:SYMMETRY:TWIN:airlock`. Always bolted on (it
  needs a wall onto space), 4 cells of floor by default.
- **Two doors:** the inner door as for any compartment; an outer door in the far wall, in line with it, so the walk
  goes straight through. Named Airlock Inner Door and Airlock Outer Door. Recorded in `grow.json` (`outer_door`).
- **Kit:** one air vent (new target `air vents`: the design's own vent, else the plain `AirVent/`), joined to the
  ship's conveyors like any ported piece.
- **Its own tank** (the dialog's checkbox, `--airlock-tank`, `tank` in the grow spec):
  - the room is grown 3 deep and 2 wide (6 cells): the way through, and a row of three beside it;
  - the vent and an oxygen tank (`OxygenTank/`, lying along the wall: headroom is 1 cell) stand in that row, port
    to port, with no conveyor between, so nothing else can join;
  - a vent with a port at its back only is swapped for the full-block vent (`AirVentFull`, no DLC), whose side
    port meets the tank;
  - checked: the vent and tank are a network of exactly those two blocks;
  - when the room can't take the row, the build warns, offers the fix (grow it 3 × 2), and the vent joins the
    ship's conveyors.
- **Checked** on the Red Team frigate: variant check ok, check-bp clean, networks with machines 2 → 3 with the tank.
- **Not yet:**
  - the III's hull takes no bolted-on compartment at all (no wall block beside its walk to make a door of): it
    takes the moulded airlock below;
  - lights, a locker, buttons.
- **The tank needs no fill** (the owner, 2026-10-02): it's a buffer. It starts empty; a full tank can't reclaim the
  room's air.

### Built: airlock automation (2026-10-02)
`generator/stages/airlock.py`; `automation` in the grow spec (`none`, `cycle`, `interlock`: the default),
`--airlock-automation`, and the Add zone dialog's Automation select. No script and no timer: the game's own triggers,
each holding up to ten actions a state (toolbars of 2 slots x 10 pages; the game has no room-pressure event for event
controllers, but a vent has its own room-full and room-empty actions).
- **cycle:** a sensor and the vent.
  - Sensor, someone enters: both doors close, the vent's Depressurize toggles. The room empties: both doors close.
  - Vent, room full: the inner door opens. Room empty: the outer door opens.
- **interlock:** cycle, and an event controller a door (event 9, door opened).
  - Inner door opens: the outer door is switched off, the vent set to pressurize. Closes: the outer door on.
  - Outer door opens: the inner door is switched off, the vent set to depressurize. Closes: the inner door on.
  - So both are never open, and the vent's mode always matches the door last used: the toggle goes the right way.
- **By hand always works:** a door that's on opens by hand. With the tank empty (nothing to fill the room) or full
  (it can't take the room's air) the vent's actions never fire.
- **Placement:** the sensor hangs from the ceiling over the way through (the walk passes under it, its field the room
  less 0.5 m). An event controller is a full block: the two stand off the way.
- **The room's shape follows** (`grow.make`): cells beside the way through for the vent (1), the tank (2 more, in a
  row of three) and the controllers (2). On the frigate: 3 x 2 with the interlock, 5 x 2 with the tank too.
  When they don't fit, the build warns, offers the fix, and falls back (interlock to cycle, cycle to by hand).
- **Checked** on the Red Team frigate: variant check ok, check-bp clean, the walk kept, ids unique.
  **Not tested in game**: the wiring is from the game's code, not from a run.
- **Not yet:** the controllers inside a 5-deep room make a long airlock; small-grid controllers on a sub-grid or
  controllers elsewhere in the ship would keep it short.

### Built: the moulded airlock, cut through the hull (2026-10-03)
`grow.hull_sites`; `how: hull` in the grow spec, `--grow FLOOR:SIDE:SYMMETRY:TWIN:airlock:hull`; in the Add zone
dialog an airlock "moulded in" (Length: how far the hull is lengthened first, 0 for the hull as it is).
- **What it cuts:** from a walk cell, a wall block becomes the inner door; the hull blocks behind it in a straight
  line are the way through; the next is the outer door. Only armour and wall blocks are cut.
- **Recessed door:** up to 2 hull blocks beyond the outer door (the sloped skin) are cleared, so the door stands
  recessed in the hull's side.
- **Beside the way:** cells are carved for the vent, the tank and the controllers, as many as the hull there seals
  around (at least one, for the vent).
- **Sealing:** every face of what's cut must meet a block sealing toward it. Sloped armour that wouldn't is squared
  to a cube in its colour (up to 4).
- **With a stretch:** a moulded stretch gives a narrow hull thick walls to cut. The stretch's rejoin data now
  follows into the grown blueprint (`grow._carry_stretch`; before, a stretch then a compartment left its lines
  parted).
- **On the III** (stretched 2 cells, no zone): inner door at (-1, 1, 2), one cell of way, one cell carved for the
  vent, the outer door at (-3, 1, 2) with the tip beyond it cleared. Variant check ok, check-bp clean, the vent on
  the ship's network. It cycles (sensor and vent); the interlock's two controllers don't fit, and the build warns.
- **Not yet:**
  - the airlock isn't tied to the stretch's new section: it goes wherever the hull is best for it;
  - mirrored pairs;
  - the frame around the recessed door is whatever the hull had there: no fitted trim.

### Built: viewer panels, search, live undo, view controls in build mode (2026-10-03)
- **Movable panels:** build mode's panels (block settings, build settings, validate report, build menu, help, View)
  drag by any part that isn't a control, stay inside the view (one that opens partly off screen is pulled back in),
  and remember where they were left.
- **Block search:** every word must match; it searches the game's display names (read from the game install:
  "Large Ion Thruster"), the family and the internal name. The menu shows the display name with the internal one
  beside it.
- **Live mode's Undo step** (Ctrl+Z): each step keeps the ship and the panel before it (30 deep). A rebuild from the
  source or a new source clears the history.
- **Build mode's View panel:** the cutaway and the analysis controls (the same elements, moved in while building).
  Analyse runs on the ship as edited; zones are picked by their labels, since a click in the view selects a block.

### Built: the stretch's fill follows its neighbours (2026-10-03)
The owner: the stretch "needs to do better about filling with its neighbor block and color (except conveyors ...)":
the III was "filling with full-size white armor blocks instead of gold angled armor where it matters".
- **A walled cell** (where a block that isn't copied stood: a thruster, a machine) continues what stands beside it
  along the stretch: the block ahead of the cut, else the one behind.
  - Armour there: its profile is held through the new cells (a slope stays a slope), in its colour and skin.
  - Not armour (a thruster in a gold band): its colour and skin on a cube.
  - Neither: a cube in the nearest armour's colour, as before.
  - If the shaped walls don't seal, the cut is rebuilt with cubes and says so.
- **Conveyors are never a look to continue.** A moulded stretch fills their cells with the floor block and the
  build's networks repair rejoins each parted line (`adjust._rejoin`). A rejoin now joins its two networks and no
  other: a route that would merge a network the design keeps apart is taken back and reported.
- **The III** (`--stretch 4:4:moulded`): of 56 walled cells, 16 take the hull's shape (the gold slopes at the four
  corners carry through) and 52 its paint. Rooms sealed, 3 of 3 lines rejoined, check-bp clean.
- **Not yet:** cells with no armour along the stretch (the III's side thruster column) are cubes; fitting them to
  the hull's outline across the slice (the skin stage's fitter) would shape those too. Isolated networks are
  protected at the rejoin only: no design with a sorter-isolated line across a cut has been tested.

### Fixed: an end shape moves as a whole (2026-10-03)
The owner: "the white angled tips move but not the inside corner block that matches in between them".
- **Cause:** `stretch._carried` looked at each line of cells along the stretch on its own. A tip ending a run was
  carried to the new section's far end; the inside corner between two tips ends no run of its own (a bathroom
  stands behind it on the III), so it stayed at the cut and its sloped front face was repeated through the new
  cells instead.
- **Fix:** armour in the cut's slice that touches a carried end piece and changes along the stretch itself (a tip,
  a corner, an inside corner: `_tapers`) moves on with it. What it leaves behind continues its back face (cubes
  behind the III's inside corner).
- **The III** (`--stretch 4:4:moulded`): 12 runs carried (8 before); the nose of tips and inside corner stands
  whole at the forward end, flat deck behind it. Sealed, check-bp clean.

### Tested and fixed: solar panels on a stretch, an aft stretch (2026-10-03)
- **Solar on the fore stretch** (`--stretch 4:4:moulded --target "solar panels=+4"`): the panels were turned across
  the rows and hung 2 cells past the hull, though a panel lying as the row lies fits the new cells exactly. Two
  places tied in the ranking. Now, among places that continue a row equally: the one lying as the row's blocks lie
  (the same way up, then the same axis), then the one more of which the hull holds. The 4 continue the 4 rows.
- **+8:** 4 continue the rows; 3 land on the roof and keel centreline, 1 finds no place. Panels off the rows are now
  warned of even when the target falls short too (the warning was skipped on that path), with the wings fix.
- **Aft stretch** (`--stretch 9:4:moulded`): the sides repeat the cut face's profile (white sloped section, gold
  band): the owner likes them as they are.
  - **The roof was open:** the slice's roof ducts and inset light aren't repeated, and a hole touching only the
    outside stayed empty. A skin hole is now filled where hull stands ahead of or behind it along the stretch; a
    block standing proud of the hull (a turret) still leaves its cells empty.
  - **Conveyors:** cells where a duct stood are listed as filler, so the rejoin may take them back. 4 of 6 lines
    rejoin by route (1 before); the network is whole (one network, 77 blocks), though two pairs are still reported
    as not rejoined.
- **Not done:** an aft-pointing end's run (the flange behind aft tips) isn't continued into an aft stretch; the
  owner prefers the present look.

### Built: sun rows, side thrusters and farms on an aft stretch (2026-10-03)
The owner's three expectations for the III's aft stretch (interior zones left aside for now).
- **The flange stretches when sun blocks are added.** A run ending at the cut from ahead (the flange ahead of its
  aft tips) is carried through the new section: the end pieces stay, the run fills the cells between
  (`stretch._carried_ahead`). Knob `runs` (`--stretch ...:runs=auto|carry|profile`): `auto` carries when the build
  adds sun blocks (their rows lie on those runs: the styling cue), else repeats the cut face's armour (the look the
  owner likes on the plain aft stretch); `carry` and `profile` force either.
  - `--stretch 9:4:moulded --target "solar panels=+4"`: flange and passage walls continue, the four new panels
    line up with the four rows, the aft tips stay. Sealed, one network, check-bp clean.
- **Side thrusters** (`accel.left`/`accel.right` raised): they continue the existing bank's row, embedded in the
  gold side armour of the new section (x1.3: one a side at the row's end; x1.9: three a side in the row). The
  fourth a side found no place in the row and went to the roof, with the warning. The row's last new cell stays
  armour; why it's refused isn't traced yet.
- **Farms beside the solar rows:**
  - a farm beside another kind's row lies along it (long side with the row's), after the same-kind tie-breakers;
  - **a route that opens a room to space is refused** (new: the sealed room cells are counted before and after
    each sun block's conveyor route; before, six farms' routes dropped the III's sealed share from 0.82 to 0.19);
  - `--stretch 9:8:moulded` with +4 solar, +4 oxygen farms, +4 algae farms: panels continue the rows, the farms
    lie lengthwise on the flange decks behind them, all joined, sealed share 0.875, no placement warning. With 6
    cells the farms don't fit lengthwise: they turn across the deck or go to the roof and keel, with the warning.
- **Not yet:** the `runs` knob isn't in the viewer's panel (CLI and request only); the two "couldn't be rejoined"
  lines reported on aft cuts although the network is whole.

### Cleared: loose ends (2026-10-03)
- **The stretch's `runs` knob is in the panel:** "New section's sides" (auto, continue the runs, repeat the cut's
  armour), kept with the session and the exported settings.
- **The false "couldn't be rejoined" warning:** a parted line with no route of its own that the lines rejoined after
  it join anyway (both its blocks on one network) now counts as rejoined. The III's aft cut: 6 of 6.
- **The thruster row:**
  - the bank is read as it stands (the design's thrusters and the ones this build added), so the row continues from
    the last one placed; before, distance was measured from the original bank only, and the row's last cell lost to
    a place on the roof;
  - a bank's row is the axis its thrusters keep (the III's side bank: one height along the length); a place that
    only shares the bank's length isn't in the row;
  - in a true row any free place along it is preferred, nearest first: the bank spaces out where the cells beside
    it are taken;
  - a wall-embedded thruster may back onto a room (only its nozzle end keeps clear of room air and the walk); the
    air check after placing it keeps every room sealed.
  - The III, aft stretch, sideways x1.9: all four a side in the row, no warning. Fore stretch, x1.6: embedded in
    the new section's gold side armour, no warning (before: standing proud by a cell, warned).
- **Left as they are:** stretch-fill cells with no armour ahead or behind stay cubes (no case seen where that
  reads wrong). Still open: the airlock in game, its lights, locker and buttons; hand edits replayed on
  regeneration; block-model ghosts; live mode's in-place render.

### Built: generation chains (2026-10-03)
`generator/chains.py`; the viewer's two generate buttons and generation list; `reproduce --chain` and
`--from-chain CHAIN[:N]`; `/api/chain`.
- **Two actions:**
  - **Generate from source:** a fresh chain, its generation 1 (every plain build is one: imports, fixes, a live
    mode rebuild).
  - **Generate from this generation:** builds from the one shown, with the panel's settings relative to it; the
    result is the next generation. Shown mid-chain, the later generations are dropped (the view says how many
    before the click).
- **The view list** (top left): Source, 1, 2 ... with previous and next buttons, and `[` and `]`. A working copy
  (live steps, hand edits, a restored build) shows as its own entry; Generate from this generation keeps it as a
  generation.
- **Each generation keeps its settings.** Selecting one loads them into the panel, and the panel's read-only values
  become its parent's, with the source's own beside them where they differ.
- **Storage:** `build/generator/chains/<chain>/`: `chain.json` (source, each generation's parent, request, time)
  and `gen-N/` (the blueprint, its sidecars, `request.json`). The blueprint is copied in, so a later build with the
  same settings can't change a generation. `builds.jsonl` rows carry the chain and generation.
- **The session** remembers the chain: a refresh brings the list back, the source shown.
- **Live mode** steps aren't generations; they change the working copy.
- **Checked:** in the viewer, headless: generation 1 (stretch 4, +4 solar), generation 2 from it (stretched and
  +4 again: 370, 498, 626 blocks), selecting, cycling, regenerating 2 from 1, a refresh. From the command line: 1,
  2, then a replacement 2 from 1.
- **Not yet:** the stretch's cut list and the host and sun-zone lists still come from the source, not the
  generation's parent (the build itself uses the parent); no way to name, list or delete chains in the viewer; no
  random seed start without a source (phase 4).

### Queued: build mode tools (the owner, 2026-10-03; Phase 7)
Not built. Four tools, each building on the one before.

**1. Multi-cell select.**
- A selection is a set of cells (and the blocks in them), moved, rotated and deleted as one group.
- **Adding to it:** click single cells to add or remove them; click and drag to select a line or a plane of cells.
- The group moves with the same keys as one block (camera- or grid-relative); swaps and re-anchoring apply to the
  group as a whole.
- Kept general: the module phase (5) reuses it to mark a cluster as a module.

**2. Zone painter.**
- A paint tool that sets a cell's zone: painted directly (click or drag over cells), or applied to the selected
  blocks.
- **A painted zone is binding and releasable** (the owner's answer): it's an anchor the generator respects at the
  next regeneration (furnishing, room rules, layout rules), and it can be released like any other anchor.
- Stored beside the blueprint with the hand edits, so it travels with a generation.

**3. Palette painter and colour picker.** Shares the zone painter's code (paint cells or the selection).
- The ship's palette gives the colours offered. Colours can be added to the palette, texture skins included.
- A picker takes a colour and skin from a block in the view.
- Ties into the Finish stage's palette layers (grid, zone, role, granular): a painted colour is the most granular
  layer.

**4. Cut, copy and paste.**
- The selection can be cut, copied and pasted, with a ghost of the whole group at the pointer.
- **Pasting over occupied cells: rearrange, else refuse** (the owner's answer). Blocks the layout allows to move
  are shifted aside. Anything fixed (anchored, structural, or with nowhere to go) blocks the paste, and the ghost
  shows the invalid colour.
- Paste is an edit like any other: Undo takes it back, Validate build repairs air, conveyors and pathing after it.

### Queued: rooms, layouts and layout rules (the owner, 2026-10-03; Phases 1b, 3 and 7)
Not built. These tie the analysis, the generator and build mode together.

**Rooms with releasable anchors.**
- A room, open or closed, has an anchor. Released, the room can be relocated on the ship.
- A room is not a zone: a zone may span several rooms, and a large room may hold several zones. This is the
  module idea applied to interiors, and it relates to Phase 5.

**Layouts.**
- A layout describes a design the way a real-life plan would, not as the literal game blueprint: its composition,
  and the relationships between rooms, zones and conventions (placement).
- It's what the analysis should produce and what the generator should consume. Part of it belongs in Phase 1b:
  the passes report rooms, zones and their relationships; the layout is the refined result.

**Layout rules.**
- A layout decides which rooms may go in which areas. The OFSV III's, for example: engineering, production, cargo
  and farms (plots and irrigation) on the lower deck and keel; the bridge, midway, quarters, lounge and other crew
  areas on the upper deck.
- By the standing rule, these are knobs with defaults per layout, not engine rules: a room placed against one
  still places, and the build warns with the knob that would allow it.

**Room tools in build mode** (with room anchors released).
- **Room select:** picks a whole room and moves it around the grid.
- **A pop-up for the selected room:** what it is, the zones and blocks in it, and controls:
  - release or restore its anchor;
  - split its zones; modify one zone;
  - make the room open or closed; make each zone its own closed room.
- **Auto-sort layout:** relocates the modified rooms and reworks what the move touches: hull, skin, interior,
  walkways, conveyors, with walls and doors added as required.
  - **How far it may go** (the owner's answer): it may grow the hull if needed, and it may also retailor the room
    to fit. Walls may share existing walls, needing only a door here or there. Furnishings may need rearranging.
    Fidelity tunes how much it may change.
  - It reports what it changed, and warns where a room ended off its preferred place.

**Where each part goes.**
- Phase 1b: layouts as the analysis's output (rooms, zones, relationships, conventions); room anchors identified.
- Phase 3 (the zoning stage's re-place tier, not built yet): moving room walls, relocating rooms, layout rules as
  knobs. Auto-sort is this engine work with a button.
- Phase 7: the build mode tools above, and the room select tool and pop-up.
- Phase 5: multi-select and room anchors reused for modules.

### Resume plan (2026-10-03, for when the weekly usage resets)
The owner's order: Phase 1b first, then the build tools. State at the pause: branch `se-generator`, last commit
1c43062 plus this plan update; the III reproduces 2381/2381 at fidelity 1; nothing tested in game.

**Before any new work**
1. Restart the viewer server (`python -m generator serve --port 8765`); it stops after two hours.
2. Run the regressions: the III at fidelity 1 (100 %), the fore and aft moulded stretches with solar and sideways
   thrust, the moulded airlock, the frigate's bolted airlock with tank and interlock. All passed at the pause.
3. Ask the owner whether an in-game test has happened. Untested there: the airlock automation (wired from the
   game's code, never run), stretched hulls, generation chains' blueprints.

**Step 1. Phase 1b: analysis in passes, with layouts as its output**
1. **Inventory the current stages** (`generator/analyze/`: frame, air, roles, modules, walk, networks, layout) and
   list, per stage, its inputs, outputs, and the hard calls it makes alone. `layout.py` first: it's the monolith.
2. **Define the shared currency:** a hypothesis (kind, subject cells or blocks, confidence, evidence, the pass that
   made it). Define the pass interface in `generator/analyze/passes/`: name, facts read, hypothesis kinds produced,
   whether it may rerun with new weights; registered by a decorator.
3. **The overview pass:** class and kind (station, carrier, miner, rover), rough counts (landing pads, hangars,
   docked craft and where they're held). Check it on the Void Station (station, 6 pads, no hangar, one docked
   ship) and the Stellar Horizon (carrier, one ship in a hangar, two docked outside).
4. **Port the focused passes one at a time,** each behind the old stage's output so reports can be compared:
   rooms and zones, docking, the walk, networks, modules, style, crew. After each port, the III's report and its
   100 % reproduction must hold.
5. **The refinement pass:** weighs the passes against each other and the overview, reruns a pass where the weights
   change its answer, in a bounded number of rounds.
6. **The layout:** the refined result as a design's plan: rooms (open or closed), zones (a zone over several
   rooms, several zones in one room), their relationships, the placement conventions, and a releasable anchor a
   room. Layout rules read from it (which rooms sit on which deck) as knobs with defaults.
7. **Fold in the calibration queue:** landing pads and open hangars as zone labels of their own, connector
   purposes (docking, apparatus link, transfer port, unexplained), auxiliary zones as subtypes.
8. **Check:** the whole corpus re-analysed; the four calibration designs (Stellar Horizon, AD-09, Red Team
   frigate, Void Station) against the owner's earlier readings; the viewer's analysis overlay and legend still
   work; the generator still reads what it needs (rooms, walk, zones, room labels, machine hosts, sun zones).

**Step 2. Build mode tools (Phase 7)**
In this order, each usable before the next starts:
1. Multi-cell select (click to add, drag a line or plane; move, rotate, delete as a group; one edit, one Undo).
2. Cut, copy and paste (group ghost; rearrange, else refuse).
3. Zone painter (binding, releasable; stored with the hand edits).
4. Palette painter and colour picker (shares the painter; palette from the ship, colours and skins added).
5. Carry-overs from the first pass of build mode: hand edits replayed on regeneration, block-model ghosts.

**Step 3. Rooms that move (Phases 3 and 7)**
1. The zoning stage's re-place tier: moving a room's walls, relocating a room, retailoring it to fit (shared walls,
   a door where needed, furnishings rearranged), growing the hull when it must; fidelity tunes how far.
2. Layout rules as knobs, with the warning and its fixes when a room lands against one.
3. Build mode's room select, its pop-up (description, zones, blocks, release anchor, split zones, open or closed,
   each zone a closed room) and the Auto-sort layout button.

**Step 4. Close out Phase 3**
- The III variant as one build (midship bay, food production, oxygen farms, fore bay, office or suite), set aside
  on 2026-10-03 at the owner's word; pick it up once rooms move.
- The owner's visual inspection and in-game test.

**Added 2026-10-04 (recorded only; see "Queued: mirroring, manual stretch cuts, build mode selection and moves")**
- Step 1 gains: mirror detection on every axis, with wall, ceiling and floor blocks counted as armour substitutes,
  and the exterior scored apart from the interior.
- Step 2 gains, before the tools: the cutaway selection bug (first: it blocks editing interiors), mirroring in
  build mode, and the two move modes.
- Step 3 gains: move-to-destination with displacement, which is room relocation driven by one block.
- Stretch gains manual cut controls; no step depends on them.

**Open loose ends, not scheduled above**
- Airlock: lights, a locker, buttons; the interlock's controllers make a long room (small-grid controllers on a
  sub-grid, or controllers elsewhere, would shorten it).
- Chains: the panel's cut, host and sun-zone lists come from the source, not the shown generation's parent; no
  naming, listing or deleting of chains in the viewer.
- Live mode reloads the whole render each step; no in-place update.
- Stretch: fill cells with no armour ahead or behind stay cubes; an aft cut's flange carries only when sun blocks
  are added (knob `runs`).
- Then Phases 4 (random and fleets), 5 (modules), 6 (classes), 8 (the app shell).

### Queued: mirroring, manual stretch cuts, build mode selection and moves (the owner, 2026-10-04)
Recorded only: usage was low, nothing was built or researched beyond what's noted.

**Mirroring is configurable.**
- A design's mirror settings become knobs: which axes mirror, and where each plane lies.
- **The OFSV III** mirrors left to right. The owner sees mirroring between top and bottom too, which either isn't
  detected or wasn't set in the blueprint when it was made.
  - Known from the code: a grid can carry mirror planes in its blueprint. `stretch.py` strips the elements
    `XMirroxPlane`, `YMirroxPlane` and `ZMirroxPlane` (the game's spelling) from a stretched grid. Whether the
    III's blueprint has them, and whether the analysis reads them, is unchecked.
  - Today's frame analysis scores all three axes and keeps the best as the left-right mirror (the III: x 0.948,
    y 0.711, z 0.527). The other axes' scores are computed and not used.
- **Detection should improve** (the owner's observations on the III, typical of most designs):
  - the exterior mirrors itself more closely than the interior, so the two are scored apart;
  - the hull's skin isn't all armour: valid wall, ceiling and floor blocks in the hull count as armour
    substitutes. Read that way, the skin is nearly perfectly mirrored in most places on X and Y, and fairly well
    on Z too, along Z 16.25.
- Belongs with Phase 1b (the frame's facts and a mirroring pass), and feeds the knobs below.

**Stretch: manual cut controls.** The current model stays (stations along forward, auto and listed cuts,
moulded). Added beside it:
- the stretch vector chosen by hand (which way the hull grows);
- the cut plane chosen by hand (where, and on which axis);
- whether the cut plane honours mirroring (a cut on a mirrored axis grows both sides alike, or one side only).

**Build mode honours mirroring.**
- An edit on one side is made on its mirror too, on the axes that are switched on.
- Mirror settings are easy to set in build mode: planes switched on and off and moved, reusing the game's own
  build-mode keys where possible.
- The same settings as the design's mirroring knobs above: one place, shown in both.

**Bug: build mode selects blocks the cutaway hides.**
- The owner wanted to edit interior blocks on the III, and a click always selected a skin, hull or other exterior
  block rather than the catwalk inside.
- **Wanted:** a block faded or hidden by the cutaway can't be selected; the click passes through to what's shown.
- Likely cause, not verified: the pick ray tests every drawn block. It skips the separate faded copies, but the
  cut side of a solid block is hidden by clipping planes in the shader, which a ray test ignores. The fix would
  test each hit against the active cut planes (and the zone cut) and take the first hit that's visible. The same
  applies to placing: the ghost should land on visible faces only.
- First in Step 2: it blocks editing interiors at all.

**Moving blocks: two modes.**
- **Step by step (today's):** a block moved one cell at a time swaps with each block it passes.
- **Pick and place (new):** pick the block, then pick its destination. The block lands there, and what was there
  is displaced, never deleted.
  - **Destination is armour, floor or open space:** the block replaces those cells. Its old place is backfilled
    with the most fitting fill: open space in a room; matching wall, floor or ceiling where the block was embedded
    rather than exposed.
  - **Destination holds another machine** (an assembler moved onto a refinery): there's rarely room for a straight
    swap, and the moved block may come from another room or zone. The displaced block moves to a valid place of its
    own. The moved block may join the displaced one's room or zone, so the room is reshaped to hold both, which
    can force the whole layout to reshape, and the moved block's old place is backfilled.
- This is the room and layout work reached from one block: it needs Step 1's layout and Step 3's rooms that move.
  The simple case (armour, floor, open space, with backfill) needs neither and can come first.
- **Both modes apply to groups too** (the owner, 2026-10-04: the examples were single blocks, the behaviour isn't):
  a multi-block selection moves step by step, swapping as a whole, or is picked and placed, displacing what's
  there and backfilling where it came from. Most of all when whole rooms and zones move in a layout: a room
  picked and placed is the same operation, with the displaced rooms finding valid places of their own. So the
  move ops are written for a set of blocks from the start (multi-cell select's group ops), with one block as the
  set of one.

### Built: the shared instance (the owner, 2026-10-08)
`python -m generator serve --shared-instance`: every page open on the server, and the command line, share one
state. Without the flag each page keeps a state of its own (the default), as before.

- **What's shared** (`generator/shared.py`), in four sections, each replaced whole by whoever changes it:
  - design: the source, the panel's settings, the generation chain, the blueprint shown;
  - view: the cutaway, the analysis toggles and zone selection, the render settings, the camera;
  - build: build mode on or off, the hand edits, the selected block;
  - result: the last build's outcome (message, targets, log).
- **Pages:** a page posts a section when something in it changes there and applies what others post
  (`/api/shared`, held open until something changes). A page that opens takes the whole state. While a page
  applies, it posts nothing unless the user acted meanwhile. The heading shows "shared instance".
- **The command line:**
  - a `reproduce` or `replay` build is shown in every page, with its outcome (built, paused or can't);
  - `shared` as a source is the blueprint shown (`info shared`, `shot shared out.png`, `analyse shared` ...);
  - `python -m generator shared` prints what's loaded; `shared show SOURCE` loads a source in every page;
    `--settings FILE` saves the panel's settings for `replay`; `--copy DIR` copies the shown blueprint.
- The state is kept in `build/generator/viewer/shared.json` (with the server's port), so it survives a restart.
- A page opened on a link to a source (`?src=`, as the headless `shot` does) stays a page of its own.
- **Tested** with two headless browsers and the command line: source, settings, cutaway, camera, build mode
  (enter, an edit, a selection, exit) each way; `shared show`; a paused and a built command-line build.
- **Live mode is shared** (added the same day): the switch, the ship the steps apply to, and the step history, so
  Undo step works from any page.
- **One build at a time, shown everywhere** (added the same day): a running build is a section of its own
  (`busy`: who started it, when). Every page shows "Generating ..." and disables its generate buttons; the server
  refuses a second build (HTTP 409) and the command line refuses too (exit 2). A build marked running for more
  than 15 minutes is taken as dead; `python -m generator shared --clear-busy` unmarks one by hand. Without
  `--shared-instance` the server still refuses a second build of the same source while one runs.
- **Conflicts:** a post made without having seen a section's latest change is refused, so a page's late
  follow-up (the stretch cut list arriving) can't undo a newer change from another page. A change the user made
  here in the last 3 seconds that isn't told yet stands over one that arrives, and is told at once. Otherwise
  the last to act wins; two people dragging the same control at once will still fight.
- `window.__share.log` in a page holds the last 300 sharing events (posted, applied, held, kept mine), for
  diagnosis.
- **Not shared, on purpose:** pop-up positions, key bindings, the build menu's chosen block and its ghost (the
  placed block is shared), an analysis re-run by hand (every page analyses what it loads).
- **Seen once in tests, not chased:** a page logged "Failed to fetch" loading a ship as a shared change arrived
  right after it opened; the page showed the right ship afterwards.

### Decisions (the owner, 2026-10-08)
- **In-game tests:** none run yet; offline testing is enough for now.
- **Painter order:** the palette painter first, then the zone painter.
- **Corrections to the analysis:** welcome at any pass, not just the overview; tuning the analysis from the
  corrections is better still. (So a correction is a certain hypothesis from the pass "owner", kept with the
  design, and the set of corrections is calibration data for the passes' weights.)
- **Panel restructure:** tabs, with stronger grouping still worth having inside each tab.

### Regressions run after the usage reset (2026-10-08): all pass
Run from the command line with the owner watching in the shared instance. The commands, for next time (each with
`python -m generator reproduce`; the game check on):
1. `corpus:3360816659`: 2381/2381, check-bp clean.
2. `corpus:3360816659 --stretch 4:4:moulded --target "solar panels=+4" --target accel.left=x1.3 --target
   accel.right=x1.3`: built; variant check ok, one network, check-bp clean. One placement warning: at fidelity 1
   the two new left thrusters can't take hull plating's place in their row (`--stage placement=0.9` allows it).
3. `corpus:3360816659 --stretch 9:4:moulded` with the same targets and `--stage placement=0.9`: no warnings,
   sealed share 0.853, one network, check-bp clean.
4. `corpus:3360816659 --stretch auto:2:moulded --grow 2:auto:none:spare:airlock:hull --target "air vents=+1"
   --stage zoning=0.9`: vent furnished, cycle automation, the interlock's controllers warn (no free cells), check-bp
   clean.
5. `corpus:3608435872 --grow 10:auto:none:spare:airlock --airlock-tank --airlock-automation interlock --target
   "air vents=+1" --stage zoning=0.9`: tank on its own network, interlock placed, check-bp clean.
- **Note:** an airlock grown from the command line gets no vent (so no tank and no automation) unless the vent is
  asked for: `--target "air vents=+1" --stage zoning=0.9`. The viewer's Add zone dialog adds the target itself.
  Worth making the command line do the same.

### Fixed: build mode picks through the cutaway (2026-10-08)
- A click or a placement in build mode now takes the first hit the cutaway leaves in view (`seenHit`): hits on the
  cut side of an active plane are skipped. The cause was as guessed: the cut side is hidden by clipping planes
  when drawn, which the pick ray ignored.
- Checked on the III with the X plane on: five picks that landed on the roof and side armour without the cut land
  on the interior (conveyor, cargo, a light, the medical room) with it.

### Changed: the read-only knob list (2026-10-08)
The schema's 59 read-only knobs moved from the middle of the panel to a closed group at its end, "Planned knobs
(reference: not wired yet)", with a note saying the working ones are under Build. The first of the panel
proposals; the tabs come with the restructure after Phase 1b.

### Fixed: build mode picks the block that's drawn (2026-10-08)
The owner: picks through the cutaway work, but some blocks (passage wall pieces) were hard to select, only from
the right angle. Cause: a pick took the cell just behind the hit point, and a thin piece sits at its cell's edge,
so that point often lay in the next cell. Now the hit instance's own centre names the block; the old rule is the
fallback.

### Queued: banks (the owner, 2026-10-08; after Phase 1b). The recognising pass is built (below, 2026-10-09)
Recorded 2026-10-08; the Phase 1b pass that recognises banks was built 2026-10-09 (see "Built: the banks pass").

**What a bank is.** A niche control beside zones, rooms and layouts: a definition for a group of blocks of the
same or a similar type, for specific cases. Examples: power banks (batteries, reactors, other generators),
thruster banks (atmospheric, ion, hydrogen).
- **Not the same as today's "bank" in the code.** `adjust.py` already calls a direction's thrusters of one type a
  bank, read off the design each build, to continue its row (`BANK_GAP`, `LINE`, `bank_now`). That is one fixed
  rule for one case. The owner's bank is a defined thing with its own settings, which that rule would become one
  instance of.

**What a bank decides.**
- **Arrangement:** how its blocks are placed relative to each other:
  - in a row;
  - clustered in a flat pattern: rectangular, square, circular or oval;
  - clustered in a 3D shape (a 3 x 3 x 3 cube of batteries).
- **Membership:** which blocks are allowed: one type, or mixed (ion with hydrogen; batteries with reactors).

**How many.** Any number of a kind.
- Thrusters: typically six on a flying grid, one a thrust direction (a grid can have fewer), and a grid can have
  several banks a direction.
- **The OFSV III:** arguably one thruster bank a side, or two to four a side depending on how mirroring is applied
  to banks. Its aft thrusters mix ion and hydrogen, and could be defined as two mixed banks arranged a certain way.

**Banks and growth.** When a variant adds blocks of a bank's kind, the bank's definition controls how:
- an existing bank grows in relation to the ship (its row lengthens, its cluster widens);
- or a new bank is added instead of growing an old one. The OFSV V and VI added large hydrogen thruster pods on
  the hull's sides where the III and IV had none: that is a new bank as growth.
- **From the owner's hand-built III variant** (in game, in progress): two banks that apply to its growth are
  linear banks of side thrusters, and linear banks of reactors on the keel deck.

**The IV-VI are a reference, not a target.** They show objectives for III variants to improve on when fleet
variants start; they aren't authoritative examples of the result and never calibrate the generator (the standing
rule).

**Where it goes.**
- Phase 1b: a pass that recognises banks of a block type in a design and describes each (members, arrangement,
  direction or deck, mirroring) could be useful, the owner notes. It would feed the layout, and mirror detection
  decides how many banks a side has.
- Phase 3 and 4: bank definitions as knobs with the design's own as defaults; growth by bank (grow one, or add
  one); today's thruster row rule and the sun rows restated as banks.
- Phase 7: banks shown and edited in build mode, beside rooms and zones.
- **Open questions, not asked yet:** whether sun blocks (solar rows, farms) and cargo are banks too; whether a
  bank is tied to a zone or room (reactors on the keel deck) or stands on its own; how a bank's mirror twin is
  counted (one bank or two).
- **The owner, 2026-11-20 (after the IV's x1.2 forward thrust put a thruster in the keel's tail tip):** bank
  controls come before more thrust on the IV ("bank only"; a later pass).
  - A bank is defined like a room: its arrangement, orientation, cluster size and shape (linear, rectangular,
    square ...), and composition (thruster type and style).
  - The IV's rear is 2 banks (3 ion and 1 hydrogen on each of the left and right rear), or 4 (2 hydrogen, 2 ion).
  - Added thrusters go adjacent to the bank's own.
  - Banks optionally honour mirroring; on the IV the thruster changes are mirrored.
  - Until then the IV test's x1.2 build is skipped.
- **Built 2026-11-20 for thrusters: `--bank`** (round 13 below). Still open: power banks and sun rows on the same knob
  (the owner's card: thrusters first), banks in build mode (Phase 7), a bank's style as its own field (today a bank's
  new thrusters copy its own members, so the IV's hydrogen stays Industrial).

### Built: Phase 1b, the pass framework and the overview pass (2026-10-08)
- **Step 1.1, the inventory:** `layout.py` read in full; every hard call, its thresholds (25 named, about 12
  unnamed) and the order they run in are in `research/resume-research-notes.md` ("Step 1.1 done"), with the passes
  revised from the read, and sketches for the owner's corrections and for banks as a pass.
- **The framework** (`generator/analyze/passes/__init__.py`): a hypothesis (kind, subject, value, confidence,
  evidence, alternatives, the pass that made it); `@analysis_pass(name, reads, produces, rerun)`; a context with
  the model, the stages' facts, the hypotheses so far, weights and the owner's corrections; passes ordered by what
  they read. A correction is a hypothesis by "owner" with confidence 1; the pass's own answer is kept beside it,
  marked corrected (the pairs are the tuning data). Corrections aren't stored or read from a design yet.
- **The overview pass** (`passes/overview.py`): class and sub-class (from the roles stage), counts (docked craft,
  craft doors, landing connectors, connectors) and priors (hangar, landing pad, docking). The prior values are
  starting points set by reasoning, held as weights `overview.*` for tuning.
- **In the report:** `overview`, `hypotheses`, `passes`. The old chain is untouched and nothing reads the new keys
  yet.
- **Checked** against the owner's readings:
  - Void Station: station, 1 docked craft, no craft door (hangar prior 0.1), 16 landing connectors (the four small pads' four and the two large pads' twelve), landing pad prior 1.0;
  - Stellar Horizon: 3 docked craft (one in the hangar, two outside), 4 craft doors, hangar prior 0.8, no landing
    connectors. Its sub-class still reads destroyer, not carrier: that's the roles stage's call, unchanged;
  - the frigate: 1 landing connector, no craft door; the III and the AD-09: nothing to dock at on the main grid.
  - The III reproduces 2381/2381, check-bp clean.
- **Next:** port the room kinds (the first-match chain of five rules) as a scoring pass run beside `rooms()`, with
  a corpus diff of old against new labels; then the mirroring pass.

### Fixed: build mode picks pass through armour edge trims (2026-10-08)
The owner, from the III's starboard side with the X cutaway on: the aft light on the gold armour couldn't be
selected, passage walls gave the blocks behind or the solar panels, and a sloped corner tip gave the inverted corner
behind it unless clicked at its very tip.
- Reproduced from the owner's camera (read from the shared instance) on a page of its own. With the pick by the hit
  mesh's own block (the fix before this one) the near-side passage walls pick themselves on 97 to 100 % of rays
  through their cells, so the owner's page was most likely still on the code before that fix.
- **A second cause, found here:** the edge trims drawn between armour blocks (`armor\EdgeStraight.mwm`,
  `EdgeDiagonal.mwm`) are meshes of their own that belong to no block. A click on one fell back to "the cell behind
  the hit", which is the block behind a tip. A pick now passes through any mesh that names no block. On rays through
  every armour cell from that camera: 1012 fell back before, 6 after.
- Diagnosis hooks kept: `window.__bm.probe(x, y)` lists what a ray through a screen point hits, `window.__view`
  holds the camera.
- **Not verified:** the small light on the armour. It's a tiny mesh (3 % of rays through its cell hit it); it's
  pickable where its lamp is drawn, and nowhere else in its cell.

### Overview pass: connectors on joints are a maybe (the owner, 2026-10-08)
The owner on the III's first reading: it's no carrier and has no complement, which is right, but it might have
docking connectors; "might", because until another pass looks, they could be an apparatus' own (the AD-09's drill
string).
- The overview counted the main grid's connectors only, so the III read as having none. Its two are on hinged arms
  (sub-grids 4 and 5, "Connector Left" and "Right"), each with a magnetic plate on a sub-grid beside it.
- **Now:** connectors are counted over the design's own tree (the main grid and what its joints carry), with
  "connectors on joints" and "clamps on joints" apart. Connectors only on joints give a docking prior of 0.4 (0.5
  with clamps beside them), with the evidence saying which of the two it could be and that the connectors pass
  decides. A new prior, carrier, from the docked craft and craft doors.
- **Readings:** the III: 2 connectors on joints, 2 clamps, docking 0.5, carrier 0.05, no docked craft. The AD-09:
  4 on joints, no clamps, docking 0.4. The Stellar Horizon: carrier 1.0 (3 docked craft, craft doors). The Void
  Station: carrier 0.3 (one docked craft, no craft door).
- The old chain's connectors stage already calls the III's two `port`; the port of that stage to a pass is where
  "docking arm or apparatus" is settled.

### Built: the viewer on the LAN, drawn on demand, render quality a device (2026-10-08)
- **On the LAN:** `serve --host 0.0.0.0` (default 127.0.0.1: this computer only). The server has no sign-in:
  whoever reaches it can load files, build and edit. A Windows firewall rule allows inbound TCP 8765 from the local
  subnet ("SE Generator viewer (TCP 8765, local subnet)").
- **Drawn on demand:** the view was redrawn every frame, moving or not. Now it's drawn while something may be
  changing it and left alone otherwise. What wakes it: the camera moving, anything the user does, any request to
  the server coming back, a texture arriving. Each wake draws at least once and keeps drawing for a moment after.
  A browser that gives a still page no animation frames (a headless one) is drawn from a timer.
  - Measured in a headless browser: 0 frames in 5 idle seconds (every frame before); a camera move and a cutaway
    change each draw. The headless `shot` still comes out whole, textures and all.
  - Not measured: the graphics card's load in the owner's browser.
- **Render quality is each device's own:** model detail and texture size left the shared view (they were shared, so
  a tablet and the desktop were forced to one setting). Surroundings stay shared.

### Queued: streaming the view to thin clients (the owner, 2026-10-08; noted for later)
For a device too weak to draw the ship itself. Not built. Three ways, cheapest last to first by use:
- **Video from a host page:** one page on the desktop draws as now and sends its canvas as live video (WebRTC);
  other devices show the video beside the normal panel and send clicks and drags back. Full interaction, one
  graphics card. Needs a signalling endpoint on the server, the capture, and input forwarding (orbit, build mode
  picks, the placement ghost).
- **Snapshots:** the host page posts a JPEG of its canvas a few times a second; others show the latest. For
  watching, not interacting. Small.
- **A headless host:** the first, with the drawing page a hidden browser the server starts, so no tab need be open.
- **Costs:** a delay on orbiting and compression blur on fine edges; one view for everyone (a streamed device has
  no camera of its own).
- **To check first:** whether a browser's canvas capture and WebRTC work over plain http to a LAN address (some
  browser features need HTTPS).
- As a per-device "thin" mode, so capable devices keep drawing themselves.

### Built: Phase 1b, the room kinds pass and the mirroring pass (2026-10-08)
Both run beside the old chain; nothing in the generator reads them yet.

**Room kinds** (`passes/rooms.py`): `layout.rooms`' five label rules, each scored (0.5 at its threshold).
- The label is still the first rule that passes, to the comparison, so it agrees with the old label by
  construction. New beside it: a confidence (the smallest margin among the winning rule and the rules before it
  that failed), the alternatives with their scores, and the numbers the rules read.
- **Corpus check** (586 designs: the corpus, the samples and the game's prefabs; 2,907 rooms): 2,849 the same
  label, 0 different, 58 relabelled afterwards by steps not ported yet (the main bridge, craft spaces).
- **What the confidences show:** 258 rooms (9 %) are close calls (under 0.6).
  - 199 of them are a tie or near tie in the votes between two zones (office or quarters, cargo hold or bridge,
    engineering or production). The III's room 4 is one: quarters 0.50, or office: the captain's quarters with
    its desk.
  - The rest sit near a rule's threshold: airlock or the room's own zone (22), hall or its zone (17), passage or
    exterior deck (10).
  - 987 rooms have no votes at all: passages by default, given a middling 0.75 (nothing contests them, nothing
    backs them). They aren't close calls, they're unexplained ones.
- So the threshold rules are mostly clear; the weak point is the vote, where two blocks of different families
  decide a room. That is where the layout (what's next door, which deck) and the owner's corrections should weigh
  in, and where the vote weights (2 in a room, 1 on its walls, every family equal) are worth tuning first.

**Mirroring** (`passes/mirroring.py`): each axis scored at its best plane, the skin (cells touching the open
space outside) apart from the inside; on the skin any hull piece matches any other (armour, armour panels, walls,
floors, windows, passage pieces), other blocks match by type.
- **The III:** X (left-right) at 0 m: skin 99 %, inside 86 %. Y (up-down) at 0 m: skin 81 %, inside 47 %. Z
  (fore-aft) at 16.25 m: skin 64 %, inside 36 %. The owner's reading (2026-10-04) was nearly perfect on X and Y
  and fairly good on Z along 16.25: the plane agrees, and Y now reads as mirrored (the old type-for-type score
  gave it 0.68). Its blueprint has no mirror planes saved: the up-down mirroring wasn't set, it was built.
- The frigate: X 99 %, with a saved plane on X. The Void Station: X and Z both 100 % (saved on all three). The
  Stellar Horizon: X only 35 % on the skin although a plane is saved: lopsided as built (its starboard deck and
  clamps), which the saved plane alone would have hidden.
- A saved plane is evidence, not the answer. It's read from the blueprint file's first match an axis, which may be
  a sub-grid's.
- `MIRRORED` 0.8 on the skin calls an axis mirrored; a weight.

**In the analysis text** (the viewer's Analysis panel and `analyse`): a mirroring line, the overview line, and the
close calls.

**Next:** the zone split's choices and the main bridge as passes; craft spaces with overlaps resolved by score;
connectors (where "docking arm or apparatus" is settled); then the refinement, which is the first thing to change
a label, and the layout. Corrections stored with a design and settable in the viewer belong with the refinement.

### Built: the cutaway's planes default to the mirror planes (the owner, 2026-10-08)
- The mirroring pass gives each axis's plane in the viewer's frame (`view {axis, at}`).
- **Defaults:** when a design's analysis arrives, each cutaway plane the user hasn't placed goes to the mirror plane
  on its axis (before: the middle of the design's bounds, snapped). The III: X 0 m, Y 0 m, Z 16.25 m.
- **A plane the user moves stays** where it was put, through re-analysis and switching between the source and a
  generation. Loading another source starts over.
- **Reset positions** (a button in the Cutaway group): all three planes back to their defaults. Its note lists
  them. The owner asked for this after wondering whether a remembered setting was hiding the default: on a shared
  instance the planes arrive with the shared view and count as placed, so they don't move by themselves; the
  button is how to get the defaults there.
- **Corrections:** the default is the owner's corrected plane when there is one, else the pass's (the viewer
  already prefers a hypothesis by "owner"). Setting a correction isn't built yet: it comes with the refinement.
- **A mirror plane through the middle of a row of blocks is kept exactly** (the III's X and Y at 0 m), so the cut
  halves that row. Other positions still snap to cell faces. If halved blocks look wrong, the alternative is the
  nearest face (0.25 m off the true plane).
- Checked on the III in a headless page: defaults taken, a hand-placed Z kept through re-analysis, the button
  restoring it. The server was restarted to load the passes (it had been running the code from before them, so
  the Analysis panel wasn't showing the new lines until now).

### Fixed: the cutaway's positions step in quarter metres (the owner, 2026-10-08)
- **The bug:** a plane could be set only at 0.25 + 0.5k m (small-grid cell faces), so the III's left-right and
  up-down mirror planes at 0.00 could be reached by Reset positions but not by hand.
- **Why it was wrong:** blocks are centred on whole cells. A small-grid cell (0.5 m) has its centre at 0.5k and
  its faces at 0.25 + 0.5k; a large-grid cell (2.5 m, five small ones) its centre at 2.5k and its faces at
  1.25 + 2.5k. The old lattice held only the faces. A mirror plane is odd (through the middle of a centre row of
  cells) or even (between two rows), as the game's own symmetry mode has it: the III's X and Y are odd, its Z is
  even.
- **Now:** positions snap to multiples of 0.25 m, which holds every face and every centre of both grid sizes. The
  sliders and fields step by 0.25. The note under the cutaway says what a cut on a face and a cut on a middle mean.
- **The III's Z plane is exactly 16.25 m:** the mirroring pass tries every plane a large grid can mirror on (each
  cell's centre and each face, 1.25 m apart) and 16.25 m, the face between cells 6 and 7, scores best. It wasn't a
  rounding to the old steps.
- Checked in a headless page: typed 0.5, 0.25, 0 and -1.25 are kept; 0.1 snaps to 0; the slider reaches 0.

### Built: Phase 1b, bridges, craft spaces, connectors, the refinement's review list, and corrections (2026-10-08)
**Three more passes** (`passes/craft.py`), each the old chain's call restated with a confidence, alternatives and
evidence (they agree with it by construction):
- **bridges:** one a bridge zone; the main bridge's lead over the runner-up is the confidence.
- **craft spaces:** one a space in the open; an open hangar or docking bay is as sure as it stands clear of the
  two lines that divide them (how open above, how big).
- **connectors:** one a connector, and what the design could hold.
  - A connector on a joint that nothing explains was a `port` in the old chain. That is the overview's maybe, and
    it's now scored both ways: a docking arm (surer with a landing gear or magnetic plate within 4 cells), or an
    apparatus' own.
  - **capacity:** the places a craft could dock, a pair side by side counted once, beside what's docked now.
  - **The III:** 2 ports on its hinged arms, each with a magnetic plate near: docking arms at 0.8, apparatus 0.2;
    it could hold 2 craft, none docked. As the owner read it. **The AD-09:** 4 apparatus, could hold none. **The
    Void Station:** 30 docking, 1 craft; 25 places (the owner's count by pads and bays was 17 plus the 8 edge
    connectors).
- The confidences in these three are starting points set by reasoning (weights `craft.*`), not fitted.

**The refinement** (`passes/refine.py`) changes no label yet. It lists what's worth a second look ("to review" in
the analysis text): close calls (under 0.6), findings the overview makes unlikely (the frigate's open hangar,
where nothing a craft could pass through was counted) or expects and didn't find, and the owner's corrections
with what the pass had said. Labels flipped by a prior, and reruns, wait for evidence worth flipping on: the close
calls are mostly vote ties, which a hangar or pad prior doesn't speak to.

**Corrections** (`generator/corrections.py`; the owner, 2026-10-08: welcome at any pass, and to tune from).
- Kept in `build/generator/corrections/<source>.json`, never in the blueprint's folder.
- **A room's label** is the first kind: named by a cell of the room, so it survives the rooms being renumbered.
  The room takes the label everywhere: the old chain's label (so the overlay, the zones and the design's plan
  follow), and the pass's own answer is kept beside it, marked corrected. A design's cache is rebuilt when its
  corrections change.
- **In the viewer:** with the zones of one air room selected, "Room N is a [label] Correct / Take back" under the
  legend, with what the analysis said and how sure. The analysis runs again with it.
- **From the command line:** `python -m generator correct SOURCE [room INDEX LABEL | room INDEX --clear]`;
  `/api/corrections`.
- **Not built:** correcting anything but a room's label (a zone inside a room, a mirror plane, a connector's
  purpose, the overview), and tuning the weights from the corrections.

**Checked**
- All passes over 586 designs: no errors. Connector purposes agree with the old chain in all 586. 392 review
  items: 358 close calls, 34 against the overview.
- A correction end to end, command line and viewer (the III's room 4 to office; the frigate's room 2 to lab), each
  taken back afterwards: no correction is left in place.
- The III reproduces 2381/2381, check-bp clean.

**What's left of Phase 1b**
- The zone split's choices as hypotheses (whether a room splits, what its rest is), and corrections of a zone.
- Banks as a pass.
- The layout: the refined result as a plan (decks, rooms, zones, relationships, rules as knobs).
- Tuning from corrections; the refinement flipping labels.
- The calibration queue's leftovers, and the viewer's overlay reading the hypotheses (confidence shown on a room).

### Built: the plan pass, rooms and zones apart (the owner, 2026-10-08)
**The owner's requirement.** The layout needs labels for rooms and for zones, as different things.
- **A room** is the air volume and what's in it. The III's airlock room: its inner and outer door, vent, sensor,
  and the weapons locker inset in its wall.
- **A zone** is what serves one purpose, wherever it stands. The airlock zone: the room, plus related parts
  outside it: an isolated conveyor network joining the vent to a dedicated oxygen tank, and the automation that
  works the airlock (timers, event controllers, buttons).
- **Zones overlap:** an airlock's automation outside its room is also part of an automation zone (control
  systems; like engineering or a bridge, not necessarily those).
- **Zones nest:** the airlock controls are one zone, each airlock its own, and "airlocks" holds them all.
- **Loose, not airlock-shaped:** these were examples; the mechanism must stretch to similar schemes.
- **Optional parts:** an airlock doesn't need storage, but storage is good when no dedicated EVA prep room is near.

**What's built** (`analyze/passes/plan.py`, `data/zone_schemes.json`; report key `plan`).
- **`plan.rooms`:** one an air room: its label, cells, doors, and its blocks: what stands in it, its doors, and the
  fittings set in its walls (lockers, lights, button panels, screens, sensors). A thruster or conveyor in the same
  wall is not the room's.
- **`plan.zones`:** each with a kind, its rooms, its blocks (wherever they stand), what it overlaps, a parent group,
  and why.
  - The old chain's zones, one each, as labelled.
  - **Scheme zones**, from data. A scheme says how a zone of a kind gathers its parts:
    - `seed`: where one starts (room labels);
    - `works`: the block types that make it work;
    - `controls`: the automation acting on its works, and what triggers that, joins from wherever it stands; all
      of a kind's controls are a zone of their own (`airlock controls`);
    - `supply`: conveyor networks apart from the main one that serve its works (the vent's own tank);
    - `optional`: what it's better for and doesn't need, and the neighbouring room that makes it unnecessary.
    Three schemes so far: airlock, hangar, medbay. A new kind on this pattern is an entry in the file, not code.
  - **`automation`:** every timer, event controller, sensor, button panel and programmable block: the control
    systems zone the other zones' controls are part of.
  - **Groups:** a kind with two zones or more, or with controls of its own (`airlocks`: each airlock and the
    airlock controls).
- **In the analysis text:** a plan line with the groups, and each scheme zone with its working parts, controls,
  supply and optional parts.

**Readings**
- **The III:** `airlock 1` is room 2: the locker, vent, sensor, slide door, hatch door and two lights in the room,
  plus a timer and an event controller outside it (3 control blocks, 2 outside). Its vent is on the ship's
  network. EVA storage: 1 block (the locker). `airlocks` = airlock 1 and airlock controls 1. The automation zone (5
  blocks) overlaps the office, the airlock and the airlock controls.
- **The frigate with the generated airlock (tank, interlock):** room 0 reads as an airlock by itself; its zone has
  both doors, the vent, the sensor and the two event controllers (outside the room: they fill their cells), and
  "its own air: a conveyor network apart from the main one (2 blocks, 1 OxygenTank)". EVA storage: none
  (optional).
- **The Stellar Horizon:** 8 airlocks, most worked by two control blocks outside the room; a hangar zone with 8
  control blocks, 7 outside.

**Found on the way**
- The networks stage calls any sealed room with a door out and a door in an airlock, so a 257-cell hall counted.
  The scheme seeds on the room's label instead.
- The generator's bare grown airlock (no vent asked) is 10 cells and reads as a passage: the room rule's limit is
  8 cells. With its kit in, 8 free cells are left and it reads as an airlock. Worth a look when the size rule
  becomes a weight.

**Not built**
- "Near" for optional parts is "adjoins by a door" for now; there is no EVA prep room label yet, so that branch has
  nothing to match.
- Seeding a scheme zone from blocks outside any room (a hangar in the open, an airlock on a sub-grid).
- The plan in the viewer: zones that aren't cells of one room (controls, automation, groups) aren't drawn or
  selectable yet; corrections of a zone.
- Decks, relationships between rooms, and layout rules: the rest of the layout.

**Checked over 586 designs:** no pass errors. 143 airlock zones, 37 hangar zones, 17 medbay zones; 42 designs have
airlock controls, 23 hangar controls, 5 medbay controls; 480 have an automation zone. 78 scheme zones have controls
outside their room. 6 have a supply network of their own. Of the airlocks, 50 have storage in the room and 93 have
none. The III reproduces 2381/2381, check-bp clean.

### Changed: an airlock needs a vent that works it; its size weighs (the owner, 2026-10-08)
**The owner's rule.** An airlock has some degree of automation. The bare minimum is a vent that's always
depressurising the room. It needn't be always depressurising, but must then be automated in some way: a button, a
sensor, a timer, an event, or other automation controls, even if not fully automatic. A vent "depressurising" the
outside of a grid (filling tanks from a planet's air) is a different thing. A large room that passed the earlier
check would likely not pass this one. And an airlock is typically small: the larger the room, the less it weighs
towards an airlock even with all of that; a pressurised hangar is an alternative.

**Built** (`layout.room_vents`, the airlock rule in `layout.rooms` and `passes/rooms.py`; the blueprint reader keeps
a vent's `IsDepressurizing`).
- **A vent serves a room** when it stands in the room's cells, or in its walls with its grate on the room. One
  facing out of the grid serves no room.
- **It works the room** when it's set to depressurise, or automation acts on it (a sensor, timer, event
  controller, button panel, script, a seat's toolbar or a remote control), or it acts on things itself (its own
  toolbar: the generator's airlock opens its doors that way).
- **The airlock rule** is now: a door out and a door in, no zone of its own, no helm seat, a vent that works it,
  and not too big.
- **Size weighs:** with a working vent the limit is twice the typical air (`AIRLOCK_MOST` 2.0: 16 large cells),
  and the confidence falls as the room grows: sure at 4 cells, 0.5 at 16. Past that the room isn't an airlock, and
  "hangar" is offered as an alternative with the evidence "it may be a pressurised hangar".
- The evidence of every two-door room says how its vent stands: "set to depressurise", "worked by a sensor, an
  event controller; acts on 2 things itself", "1, none set to depressurise or worked by automation", or "none".

**Effect over 586 designs** (the pass and the old chain still agree on all 2,907 rooms; no errors):
- **Airlocks: 63** (143 before). 40 vents are set to depressurise, 42 are worked by automation, 23 act on things
  themselves (a vent can be several). 21 of the 63 have 9 to 16 cells: too big under the old limit.
- **97 small two-door rooms are no longer airlocks:** 72 have no vent at all, 24 a vent that nothing works. They
  take their own vote now: passage (25), cargo hold (29), engineering (27), and a few others.
- 23 rooms have a working vent and are too big: flagged as possible pressurised hangars.
- **The III's** airlock stays one: its vent is set to depressurise. **The frigate's** own airlock (two doors, button
  panels, a locker, no vent) is now "cargo hold" by its locker's vote; the generated one with its kit is an airlock
  (worked by a sensor and an event controller, and its vent acts on 2 things).

**Open question for the owner:** what to call a small pass-through with two doors and no working vent. It falls
to its blocks' vote, which reads badly (a locker makes it a cargo hold). A label of its own (entry, vestibule)
would be better; it isn't added, because a new room label touches the generator's kits and colours.

### Changed: the manual airlock, and small hangars by their doors (the owner, 2026-10-08)
**The owner, on second thought.** The vent rule alone is too strict: plenty of builders made airlocks that aren't
"proper" ones (they didn't know how, or had no room for the parts without spoiling the design). Grids meant for an
atmosphere needn't manage air at all and may have an airlock-like room with only a locker, as the III's has. Others
are meant to be worked by hand, or the builder didn't mind the air lost each time. Which applies is hard to say
without a closer look. So: a manual airlock is a second option, for when it isn't an automated airlock or a
pressurised hangar, weighed against the other possibilities. Hangars can be pressurised and not automated (save for
door controls), and they typically have much larger doors, which weighs for a hangar against a large airlock.

**Built**
- **`manual airlock`**, a subtype of airlock (as auxiliary controls is of bridge): a door out and a door in, at
  the typical size (8 cells), no zone of its own, no helm seat, and no vent working it. It comes after the automated
  airlock in the rules, and its confidence is scaled down (weight `rooms.airlock.manual` 0.6), with what its blocks
  vote for as the alternative. The airlock scheme seeds on both, so a manual airlock gets its zone, its controls
  and its optional storage too.
- **Small hangars:** a room past an airlock's typical size with a door out, a door in and a craft door (a hangar
  door, or a door 5 m across both ways) is a hangar, before the airlock rule is tried: a door that big says craft.
  Surer with a working vent (pressurised) and with a hangar door proper.
- An alternative is no longer listed as surer than the winner leaves room for (a later rule's own score wasn't on
  the same scale: "cargo hold 1.0" beside a winner at 0.5).
- The viewer has a colour for manual airlocks; the furnishing's host list takes them as it takes airlocks.

**Effect over 586 designs** (the pass and the old chain agree on all 2,907 rooms; no errors)
- 63 airlocks, 101 manual airlocks, 57 hangars. Of the manual airlocks, 79 have "airlock" as their other reading
  (66 with no vent, 13 with a vent nothing works), and 22 have a zone (cargo hold 12, engineering 4, quarters 3).
- 2 rooms became hangars by the craft-door clause (both 19 cells, no working vent).
- 21 airlocks have 9 to 16 cells; 23 rooms have a working vent and are past 16.
- The frigate's own airlock (two doors, buttons, a locker, no vent) is a manual airlock again, cargo hold as its
  alternative. The III's stays an automated one.

**Showing a room** (`python -m generator shared show SOURCE --room N`): loads the source in every page of the
shared instance with that room's zones selected and the rest cut away. For questions to the owner about a rule:
the least clear examples from the corpus, shown, not just counted (the owner, 2026-10-08).

**Edge cases collected** (68 rooms: big airlocks, small hangars, manual airlocks with another reading, vented rooms
too big) for the owner's review, one or two at a time.

### Calibration: the Hestia-Class Colony Ship (corpus 566384576; the owner, 2026-10-08)
Shown on the shared instance (room 1 cut out) as the least clear big airlock. The owner's reading:
- **Its airlocks and its hangar are right** (rooms 1, 5 and 9 airlocks of 11 to 13 cells; room 3 the hangar).
- **The exterior "hangars" were wrong.** What looks like a door or ramp is made of blast-door blocks. The side
  connectors are an open docking position, not a hangar bay. They're on pistons, as the OFSV III's arms are: for
  temporary docking, not a ship complement (the Hestia and the III could dock to each other).
- **The bridge area is no hangar.** Pressurised, but neither hangar nor airlock.
- **The rule:** a pressurised hangar must have doors to space, large doors weighing more. A hangar can also be
  fully interior, but then it has large doors into an adjacent hangar that leads out.

**What was wrong, and the fixes**
- **The bridge (room 4, 142 cells) was a hangar** because a hangar-door-family block sat in its walls: blast-door
  blocks built in, no door at all. Its only doors are two small ones to the hall. Now a hangar needs a working
  door from the air stage's doors (`layout.craft_access`): a hangar door to space or a leaky room; or a craft door
  into a big room that has one (an interior hangar); or a docked craft inside with a craft door. A Gate out alone
  still isn't a hangar's (the Stellar Horizon's stern cargo hall, 2026-10-01). Room 4 is now a bridge (zones:
  bridge 96 cells, hall 46).
- **The exterior open hangars** were flooded from two "docked craft": grids 1 and 2, 13 blocks each with a rotor
  head, saved apart from their bases. A grid holding a rotor, hinge or piston head (or a wheel) is the design's own
  mechanism, not a craft (`layout.HEADS`). The Hestia now has 0 docked craft, no exterior open hangars, its
  carrier prior 0.25 (0.75 before), and its two piston connectors read as docking arms.
- **Effect over 586 designs:** pass and old chain still agree on all 2,907 rooms; no errors. Hangars 57 → 36 (by
  any rule or vote). The Stellar Horizon's hangar (room 9, a Gate and a craft inside) stays; its stern cargo hall
  stays a hall.

### Built: the Analysis tab, a rooms list and the plan's zones (the owner, 2026-10-08)
**The owner:** better analysis controls are needed before more analysis feedback. Selecting a room in the render
is hard when looking for a specific number: select rooms by number in the panel. The plan's UI improvements can go
in parallel with Phase 1b.

**Recorded, not acted on yet (the owner asked to hold specific analysis feedback):** the [AXT] Gallant Cruiser's
room 18 (484 cells; read as a hall with a bridge zone, 5 hangar doors into room 5) is a sort of engineering room, and
shouldn't count as a hangar.

**Built**
- **Tabs** (the panel restructure's first step; the owner chose tabs on 2026-10-08): View (render and cutaway),
  Analysis, Generate (the Build controls and the planned knobs). The source, recent builds and the design's line
  stay above them. Which tab is open is each viewer's own (kept in the browser, not shared).
- **Rooms** (Analysis tab): every air room in a list: number, label (with how many other zones it holds), cells, how
  sure, and the runner-up. Close calls are marked; "close calls" shows only them; your corrections carry a ✎.
  - Click a row to select that room, Ctrl+click to add or remove one.
  - **Room numbers:** type "3, 5-7" and Enter (Shift+Enter adds to the selection).
  - With one room selected, its details: the label, how sure, the alternatives, every line of evidence, the zones
    in it, its blocks by type, and the plan's zones it belongs to. The correction control stays below the legend.
- **Zones and groups (the plan):** every zone, grouped (each group with its members indented), with its blocks,
  cells and rooms; the hover text says why. Clicking one selects its rooms and outlines its blocks wherever they
  stand (yellow boxes: an airlock's timers outside the room show). Blocks on sub-grids aren't outlined yet.
- Checked on the Hestia in a headless page: 42 rooms (3 close calls); "3, 4" selects both; room 4's details read
  in full; the airlocks group selects rooms 1, 5 and 9 and outlines their blocks.

**Still open from the panel proposals:** order Generate by the pipeline, basic and advanced controls, changed
markers per group, hiding what doesn't apply, explanations out of the flow, a knob search, presets, one toolbar.

### Queued and recorded (the owner, 2026-10-08)
**Build mode uses the tabs too** (part of the main UI improvement phase): today build mode hides the side panel and
moves the cutaway and analysis into its View pop-up; it should take the same tabs.

**Search in the Analysis tab** (built the same day, below): rooms by number or by name, many words at once, each
word matching anywhere in the number or the label ("hangar open 2" finds open hangars in rooms 2, 12, 22, 123, 234
...); the same over the plan's zones and groups.

**The [AXT] Gallant Cruiser** (sample 3638703699), the owner's reading; recorded, not acted on yet (UI first):
- **Room 17 is more than one room.** The half that's hangar is rightly a hangar. On the other side of the Gate is an
  interior room with a lift (a platform on a hinge and piston apparatus) that takes people up into another part of
  the ship; from the lift you enter the main hall and the stairwells up to the superstructure (the command bridge).
- **The two "open hangar" zones are greedy:** they take in a much larger hangar with two exits and several landing
  bay areas.
- **None of the interior rooms behind the LargeBlockGates is hangar space**, and the owner doesn't think there's any
  open hangar or exterior docking space at all.
- **Room 18** is a sort of engineering room, not a hangar (recorded earlier).
- **Why, the owner thinks:** the interior space is big enough in volume to look like a hangar but has very little
  clearance and is mostly walkway. Very small rovers could pass those doors, but only in a planet's gravity; this is
  a space-faring vessel and unlikely to carry rovers. So: a hangar needs clearance for craft (headroom over its
  floor, a door's opening matching a craft's size), not volume alone, and the walked share counts against it.

**Ship statistics (a new pass, and a Stats tab with graphs):**
- power output, mass and thrust;
- acceleration along each direction with the inventories at about 10 % fill (1x inventory size), and full at 1x,
  3x and 10x;
- the strongest natural gravity the ship can escape, or at least hold position in;
- turning speed;
- the most thrust when three directions fire at once (a diagonal);
- idle power draw, and the most the ship's systems can draw;
- combat: armaments and defences (turrets, fixed weapons, decoys, flares ...);
- all of it to help classify the grid's class and sub-class.

### Built: search in the Analysis tab, and ship statistics with a Stats tab (2026-10-08)
**Search** (rooms, and the plan's zones and groups): filters as you type. Every word must match: a word matches a
room whose number contains it ("2": rooms 2, 12, 23 ...), a range ("5-7"), or the label and zone names ("hangar
open 2"). Commas add searches together ("quarters, airlock"). Enter selects every room listed (Shift+Enter adds);
in the zones list Enter selects every zone listed, their rooms, and outlines their blocks. Checked on the Hestia.

**Ship statistics** (`analyze/stats.py`, report key `stats`, a line block in the analysis text): the design's own
grid tree, from the game's block definitions.
- **Mass and load:** dry mass; inventory volume; load cases empty, 10 % full at 1x, full at 1x, 3x and 10x, filled
  with iron ore (the densest common load, 2.7 t a m3; `LOAD_DENSITY`).
- **Thrust and acceleration:** by direction and type; in space (each thruster's effectiveness with no planet: ion
  1, hydrogen 1, atmospheric 0) and on a planet with air (ion 0.2, hydrogen 1, atmospheric 1); per load case.
- **Gravity held:** upward thrust over weight, in g, with air and airless, per load case. Over 1 it hovers.
- **Three directions at once:** the best diagonal's thrust and acceleration.
- **Turning:** gyro torque over the moment of inertia about each axis: degrees a second squared and a 90 degree
  turn's time. An estimate: the game's cap on turning speed isn't applied.
- **Power:** output by source (sustained; with batteries), batteries' storage; draw idle and at most (every system
  at once, the thrusters of the hungriest direction at full burn; hydrogen thrusters burn fuel, not power).
- **Combat:** turrets, fixed weapons, launchers, interior turrets, decoys, flare launchers; longest turret range;
  ammunition room.

**The Stats tab:** four tiles (dry mass, mass full at 1x, sustained power, most draw); acceleration by direction
for the five load cases (in space or with air); gravity held per load case (with air, airless; a 1 g line); power
as bars (sources, idle draw, draw by system); turning, the diagonal and the armament as small tables; every number
in a table view. Hover gives each bar's value. Colours: the load cases are ordered, so one blue light to dark
(contrast against the panel 10.5:1 down to 2.4:1); the two gravity series take the first two categorical hues. The
palette validator couldn't be run (no Node on this machine); contrast was checked by hand, not colour-blind
separation.

**Readings:** the III: 395 t dry, 743 t full at 1x; 10.7 m/s2 forward empty; holds 0.36 g airless and 0.07 g with
air (ion only: it's a space ship); 90 degree turns in 1 to 1.7 s; 30.6 MW sustained. The Hestia: 7,417 t; holds
2.27 g with air empty, 0.87 airless; 60 gyros, 3 to 6 s turns; 694 MW. The frigate: 1.44 g either way empty.

**Not yet:** weapons' damage (the game's weapon definitions aren't read), the game's speed caps, fuel (hydrogen
burn time), a jump drive's charge draw shown apart (it's in "other" now); using these numbers to classify.

### Built: the power budget and jump drives in the statistics (the owner, 2026-10-08)
**The owner:** three directions firing at once matters for the power it draws, not the acceleration: it counts
against the power table. One metric wanted for a grid is whether it browns out (too much draw, not enough output),
how long the batteries last at full draw and how much the other producers offset, and how much the batteries can
take in and give out besides their capacity. Jump drives too: how many, time to charge, the longest jump at full
charge.

**Built** (`analyze/stats.py`: `power.budget`, `power.battery_in/out`, `jump`; the Stats tab)
- **Scenarios**, each a draw against the producers' output (fuelled, solar in full sun) and the batteries:
  - idle;
  - one direction at full burn (the hungriest);
  - three directions at once (the diagonal that draws the most power);
  - everything (every system at its most, and the three directions);
  - jump charging (every drive drawing its charge input).
- **Each scenario's state:**
  - **covered:** the producers cover it, and the surplus recharges the batteries, up to their input;
  - **on batteries:** the batteries make up the rest, and how long they last starting full;
  - **brown-out:** short even with the batteries at full output, by how much.
  - Also how long the batteries alone would carry that draw.
- **Batteries:** storage (MWh), most output, most input, the share of input stored (the game's recharge
  multiplier, 80 %).
- **Jump drives** (from the game's code, `MyGridJumpDriveSystem`, `MyJumpDrive`):
  - a drive stores its input times its efficiency until it holds the power a jump needs, and jumps only when full;
  - charge time for one drive and for all of them, on the power left after the idle draw (the game shares input
    equally, so they finish together);
  - the longest jump fully charged per load case: each drive's range scaled by its rated mass over the ship's,
    summed, never over the sum of the ranges;
  - the shortest jump.
- **The Stats tab:** a budget chart (a bar a scenario, coloured by its state with an icon and a word: ✓ covered,
  ⚠ on batteries, ✕ brown-out; dashed lines at the producers' output and with the batteries), a table with every
  scenario's state and battery times, the battery facts, and a jump drive table. The fourth tile is now
  "everything at once" with its state. The three-direction acceleration line is gone (the owner's point).

**Readings**
- **The III:** 30.6 MW from producers, 48 MW batteries in and out, 12 MWh. Three directions draw 47 MW: on
  batteries, 43.9 min. Everything: 50.6 MW, 36.1 min.
- **The Hestia:** 694 MW producers, 348 MW batteries (87 MWh). One direction 605 MW is covered. **Three
  directions draw 1,072 MW: a brown-out, 30 MW short** even with the batteries; everything 75 MW short. 6 jump
  drives: 7 min to charge; 2,022 km empty, 1,326 km full at 1x, 324 km at 10x.
- **The Stellar Horizon:** everything covered (124 MW of 321 MW). One jump drive: 1,320 km empty, 300 km full.

**Tooling:** Node 26.8.1 installed (winget) to run the charting palette validator: the load-case blues and the
two-series pair pass against the viewer's dark panel. Node is a development tool here; the app is to stand alone
later (no Python, Node or browser needed on the host; a server mode stays: the owner, 2026-10-08).

**Not yet:** hydrogen fuel (burn time, tank capacity against the hydrogen thrusters), solar varying with the sun,
reactors' uranium, the game's turning and speed caps, weapons' damage.

### Built: decks, neighbours and deck rules in the plan (Phase 1b, the layout; 2026-10-08)
- **Decks** are read from the walk: the levels people stand on, along the design's up, numbered from the bottom.
  - A level with only a few walked cells (under 3 %, or under 4 cells) is a stair, a ramp or a raised step, and
    belongs to the deck below.
  - Levels closer than 2 m are one deck (that only merges on a small grid: a large grid's levels are 2.5 m apart).
- **Each room:** its deck (its lowest walked level), the decks it has walked cells on (a stairwell, a hall over
  two decks), its height in cells, and its neighbours: the rooms (or space) its doors open into, by door (craft
  door, airtight door, door).
- **Each zone:** the deck most of its walked cells stand on, else its lowest cell's. So the zones of one hall over
  two decks sit on their own decks.
- **Rules read off the design:** each zone kind and the decks it stands on, as the layout rules' future defaults
  (`plan.rules`; not knobs yet). The analysis text lists the kinds by deck.
- **In the viewer:** a Deck column in the rooms list (its hover lists the decks a room spans), "deck2" in the
  search finds the rooms on deck 2, and a room's details give its deck, height and what it opens into.
- **Readings:**
  - **The III:** two decks. Deck 1 (0 m) holds the cargo hold and the tool rigs; deck 2 (2.5 m) everything else.
    Its engineering zone stands on deck 2 because its walked cells are in the main hall; its machinery is below.
  - **The Hestia:** six decks (0, 2.5, 5, 12.5, 15 and 20 m): the hangar on 1, the bridge on 5, the farms on 6.
  - **The frigate:** five decks at consecutive levels (27.5 to 35 m, then 40 m). Consecutive 2.5 m levels with many
    walked cells each may be split levels or half-height floors, not separate decks: **to check with the owner**.

### Built: a deck filter and sortable tables (the owner, 2026-10-09)
The owner: choose a deck and filter the zones by it; every table, or anything shown like a table, sorts by its
columns. Reviewing the frigate's decks was hard without them.
- **Deck filter** (Analysis tab, above the rooms list): "all" and a button a deck (hover: its height and the zone
  kinds on it). One chosen filters the rooms list (rooms on that deck or spanning it) and the zones list (zones on
  it; groups with a member on it), and selects its zones in the view; with "Cut away everything outside the zones"
  on, only that deck shows. Each overlay zone carries its deck (the plan's reading). The deck chosen is this page's
  own; the zone selection it makes is shared.
- **Sorting:** a click on a column's heading sorts by it, again the other way, a third time back to as listed.
  Numbers sort as numbers ("12.5 MW", "7 min"). A table refilled (a search, a deck) keeps its sort. The rooms and
  zones lists (the zones list gained a Deck column) and every table in the Stats tab.
- Checked on the frigate in a headless page: deck 2 lists rooms 0, 3, 7 and 14 and its zones, and selects 4 zones;
  sorting by cells goes up, down, and holds when the filter changes.

### Calibration: the Red Team frigate's decks and landing gear (the owner, 2026-10-09)
- **Decks:** its levels at 27.5 and 30 m are one deck, 32.5 and 35 m another; 40 m is the top of the ship, with
  walkways round the edge. **Rule now:** a deck takes its floor level and the one above it (stacked decks need a
  floor between them, so a walk level one cell up is a split level), and the next deck starts two cells up. On a
  small grid a deck takes the levels within 2 m of its floor. The frigate reads as three decks (27.5, 32.5, 40 m);
  the Hestia four (0, 5, 12.5, 20 m); the Stellar Horizon three.
  - **The III now reads as one deck** (its walk levels are 0 and 2.5 m, one cell apart). The owner described it
    earlier with engineering, production, cargo and farms on the lower deck and keel, the bridge and crew areas on
    the upper deck: **to check** whether that's two decks the walk doesn't show (the keel isn't walked) or one deck.
- **Landing gear:** the frigate lands on planets and climbs away; its landing gear is retractable (on hinges), and
  its gear wells read as part of an open hangar. **Fixed:** the cells of the design's own moving parts (whatever its
  joints carry: gear on hinges, rotor heads, arms) are solid to the craft-space flood; the hull alone still decides
  shelter and open sky. The frigate's open hangar no longer touches a gear; the Stellar Horizon's and the Hestia's
  craft spaces are as before.
  - **Still to check:** the frigate keeps a 61-cell open hangar mid-ship (cells x -4..4, 11..12 up), seeded from an
    up-facing connector there (one of a pair, one up and one down).
- Every pass over 586 designs: no errors. The III reproduces 2381/2381.

### Built: the block composition pop-up (the owner, 2026-10-09)
The owner: selecting a room in the analysis should show, over the view, what blocks the room is made of ("what's in
this engineering room").
- **One room selected** (in the rooms list, the room search, or the view): a pop-up over the view, movable, with
  the blocks in the room, the working blocks in its walls (a refinery's face on the room, a vent, a conveyor
  junction), each by the game's name, family and count (sortable), and its structure counted by family (armour,
  floors, walls, catwalks, stairs).
- **A zone or group chosen in the plan's zones list:** the same pop-up for its blocks wherever they stand.
- It closes when the selection clears, or with its ×. Hidden in build mode.
- The plan's block references now carry the block's family; each plan room gains `walls` (its working wall blocks)
  and `structure` (counts by family).
- Checked on the frigate: room 3 (quarters, deck 1, 13 cells) lists 11 blocks in it (bathroom, inset bed,
  captain's desk, shower ...), 5 in its walls (an O2/H2 generator pair, conveyors) and its structure; the airlocks
  group lists its 10 blocks.

### Answers and the owner's III variant from the save (the owner, 2026-10-09)
- **The frigate's open hangar is right:** all of its cells are open hangar, and the connector in its middle is the
  single docking bay in it.
- **The III as one deck is accurate enough;** describing it as having two levels would be accurate too. Variants
  that expanded the lower level would safely be called two decks. (So: a deck can hold levels, and a level grown
  enough becomes a deck of its own. The plan's decks already keep their levels; naming them is still to do.)
- **The owner's in-progress variant**, found in the latest save (Solar System 1-25 Merged, saved 2026-10-06; read
  from a copy, the save untouched): of the eleven OFSV grids there, "OFSV IIIc 2" is the one least like any
  blueprint we hold (44 % alike at best, to the IIIc and the IIId; the others are copies of the III and IIIa to
  IIIe, 72 to 100 % alike). 576 blocks on its main grid, 602 in all, 8 grids. Extracted to
  `build/uploads/save 2026-10-06 Solar System 1-25 Merged/converted/OFSV IIIc 2 (owner's variant)/` (the viewer
  lists it under Loaded files).
  - **First reading:** 25 x 15 x 11 cells (the III is 17 x 9 x 11); 627 t dry; 58 MW sustained, three directions on
    batteries for 37 min; 8 rooms, mostly one hall of 122 cells (with galley and office zones), quarters x2,
    engineering, bridge, production. Little is sealed (7 % of the room cells; 8 doors to space or a leaky room, no
    airlock): consistent with work in progress.
  - **Walk levels along its length** (stations along forward; 0 near the bow, -23 at the stern): 2.5 m runs the
    whole length; -2.5 m runs from station -4 to -17 (the middle and aft); 0 m is a patch forward (stations -3 to
    -6). The owner describes it as a forward and an aft section with different levels or decks in each: the
    analysis has no notion of sections yet.

### Built: spaces, sections, and each section's decks and galleries, named by role (the owner, 2026-10-09)
**The owner's description of the IIIc 2** (of the finished ship, terms used loosely): a catwalk spans the
production/engineering section from the inner airlock door to a door into the crew deck; the crew deck holds the
quarters, bathroom, galley, farm and bridge on the top level; the maintenance deck below it holds the irrigation,
gyros and a small cargo area, with another door back out to the production/engineering section. The owner asked
for research into how real ships, buildings and vehicles name their parts, and for the analysis's and the
generator's language and function to improve from it.

**Research:** `research/terminology.md`. Ship terms (deck, platform, flat, bulkhead, compartment, main vertical
zone, machinery space, catwalk, weather deck, fantail, general arrangement), building terms (floor, mezzanine,
split level, double-height space, gallery, wing, service floor), vehicle terms (compartment, bay); the IIIc 2 read
in them; what the analysis should say; what it means for generation. From my own knowledge, not looked up.

**Built** (`analyze/passes/sections.py`; plan keys `spaces`, `sections`):
- **Space:** the walk split at doors (stairs, ladders and steps between levels joined): what a person roams
  without opening a door.
- **Section:** spaces sharing most of their length are one section (a ship's main vertical zone); small spaces
  join the section their door opens into. Numbered from the bow.
- **A section's levels:** its own decks, split levels merged as before. A level is a **gallery** when it stands
  over another space of its section, isn't joined to it, isn't bigger than the floor it overlooks, and is narrow,
  or hangs over open air, or barely stands on a floor (it's on catwalks and the machines' tops).
- **Roles and names** from what stands on each level: crew (beds, bathrooms, kitchens, food, farms), command (a
  helm seat counts heavily, consoles lightly), machinery (production, power, gas, jump drives), service (irrigation,
  gyros, gravity, air), cargo. Conveyors, ducts and the hull's thrusters run everywhere and don't count. A second
  role nearly as strong joins the name ("cargo and maintenance deck"). A level outside the hull's envelope is a
  weather deck. Two levels of one name are told apart by height.
- **In the analysis text:** "sections (bow to stern)" with each section's levels, top first.
- **In the viewer (Analysis tab):** "Sections and decks": each section and its levels (height, cells, stations),
  sortable; a click outlines where people stand on it (a pad at each walked cell).

**Readings**
- **The IIIc 2:** crew section [crew deck 2.5 m, cargo and maintenance deck -2.5 m]; machinery section [gallery
  2.5 m, machinery floor -2.5 m]; exterior [weather deck 2.5 m: the stern platform]. As the owner described it,
  in other words.
- The III: one machinery and cargo section with one deck, and the stern platform. The frigate: a command section
  forward, a machinery and crew section aft with four levels. The Hestia and the Stellar Horizon: one long section
  each, five and four levels.
- All passes over 586 designs: no errors. The III reproduces 2381/2381.

**Known gaps**
- The frigate's top level (40 m, walkways round the edge, per the owner) reads "maintenance and cargo deck", not a
  weather deck: its cells count as inside the hull's envelope.
- The bridge on the IIIc 2 sits in its own tiny space at the bow and joins the crew section by station; the
  owner puts it on the crew deck's top level, which is what that amounts to, but it isn't said.
- Long hulls with no doors across them read as one section (the Hestia, the Stellar Horizon): sections need doors
  or bulkheads to part them; a bulkhead without a door isn't looked for.
- Names are the analysis's; corrections of a section's or a level's name aren't built.

**For generation (recorded, not built):** stretch by section (cut at a section's bulkheads), layout rules by deck
role ("accommodation on the crew deck"), a level grown past most of its section's length becomes a deck, and the
panel's words in these terms ("add a zone on the maintenance deck", "stretch the machinery space").

### Built: filtering by section or level (the owner, 2026-10-09)
The owner: filter rooms and zones by choosing a section, a level or a deck, not only the old deck buttons.
- A click on a section or a level in "Sections and decks" narrows the rooms list and the zones list to the rooms and
  zones whose cells meet the cells people stand on there, selects those zones in the view, and outlines where
  people stand; a second click shows everything again. A note under the list says what's shown. The deck buttons
  work the same way (one filter, either kind).
- Checked on the IIIc 2: the crew deck lists the quarters, the bridge, the bathroom and the hall; the gallery the
  engineering room and the hall; the maintenance deck the hall. (The IIIc 2 is unsealed while in progress, so most
  of it is one room, the hall: the filter can't split what the air analysis doesn't.)

### Calibration: the Gallant Cruiser's hangars (the owner's reading of 2026-10-08, acted on 2026-10-09)
The owner's reading (recorded 2026-10-08): room 17 is part hangar and part a lift room; the two "open hangar" zones
were greedy and took in a much larger hangar with two exits and several landing bays; none of the rooms behind the
Gates is hangar space; room 18 is a sort of engineering room; there's no open hangar or exterior docking at all.
The owner's reason: big volumes with little clearance, mostly walkway (small rovers might pass the doors, but only
in gravity; this is a space ship).

**Changed**
- **A roofed craft space walled in by hangar doors** (4 or more hangar door blocks on its boundary) is a **hangar**,
  not an open hangar: a hangar saved with its doors open, or not sealed. The Gallant's 1,362-cell space with its 4
  landing positions now reads as a hangar.
- **An interior hangar** is reached through a hangar door proper, not a Gate: room 5 (behind Gates) is no longer a
  hangar; it reads as a hall.
- **Clearance:** a room is a hangar by its doors only with headroom for craft: at least 4 columns, and a quarter of
  its floor, with 4.5 m (two large cells) of empty space or more (`CLEAR_M`, `CLEAR_COLUMNS`, `CLEAR_SHARE`). Rooms
  that fail say "little headroom for craft". A docked craft inside still makes a hangar whatever the headroom.
- **Hangar doors don't vote** a room into a hangar any more: the hangar rule decides.
- **Effect over 586 designs:** hangar rooms 36 → 23. The Hestia's hangar, the Stellar Horizon's (a craft inside)
  and the frigate's open hangar are as before. The pass agrees with the old chain on every room but the two the
  owner corrected on the frigate (rooms 1 and 3, to quarters, in the viewer on 2026-10-09).
- **Still open on the Gallant:** room 17 holds the hangar and the lift room behind it in one air volume; the zone
  split doesn't part them yet. Room 18 still reads as a hall (with a bridge zone), not engineering.

### Built: circulation (the owner, 2026-10-09)
Every walkable cell is circulation, tagged (ladder, trunk, stairs; gallery, exterior walkway, corridor, hall,
route, walkway; doorway; room floor for a room's own floor off its routes): `analyze/passes/circulation.py`, plan
key `circulation` (counts and a summary: how much is vertical, outside, routes through rooms), and circulation
zones (each tag's connected parts, under "horizontal circulation" and "vertical circulation" groups). A use zone
now carries how much circulation it overlaps (`circulation_cells`). The terms, the tags and a proposal for naming
each reading (compartment, room, use, system, circulation, space, section, deck) are in `research/terminology.md`.
- In the analysis text: a circulation line. In the viewer: the zones list holds the circulation zones; one
  chosen outlines its walkway and the pop-up gives its tags and rooms.
- Readings: the IIIc 2: 142 of 152 walkable cells are circulation (corridor 43, gallery 34, hall 27, walkway 18,
  exterior walkway 7, ladders 4). The III: corridor 16, exterior walkway 7, hall 4, stairs 2, one route (the airlock).
  The Gallant: 1,381 of 1,716 (exterior walkway 344, hall 335, corridor 180, walkway 175, stairs 92, gallery 28).
  The frigate: 352 of 462, 10 % vertical.
- **Not yet:** lifts (a platform on pistons or hinges: the Gallant's) aren't recognised; uses don't yet give up
  the walkway cells they claim (the zone split still decides who owns a walked cell); circulation doesn't yet feed
  the classification; the renaming waits for the owner's yes. (All three since done, below.)

### Decided: "zone" retired (the owner, 2026-10-09)
On screen and in the analysis text the vocabulary of `research/terminology.md` replaces "zone": compartments (air
rooms), uses (what an area is for), systems (an airlock with its works and controls, `<kind> controls`,
automation) and circulation. The plan's areas carry `type` (use / system / circulation); the Analysis tab's list
is "Uses, systems and circulation" with a Type column, and its search matches the type. The generator's "Add
zone" is "Add room". Code names (`zones`, `level: "zone"`, element ids, `zone_schemes.json`, URL keys) stay for
now so saved views and settings keep working.
- **Uses keep their own floor in a hall** (Phase 1b, 2026-10-09): in a compartment used as a hall or passage,
  the walked cells the zone split gave to another use (an open galley, an office corner) are that use's room floor,
  unless a way between the hall's doors crosses them. The ways prefer the hall's own cells (a use's cell costs
  `USE_COST` 3 steps), so they skirt a use when they can. Ways through other rooms (routes) use the same search.
  Hall and passage uses are typed circulation (a compartment's circulation space); "auxiliary controls" stays a
  use (only `<kind> controls` areas are systems). Effects: the IIIc 2's galley keeps 3 of its 5 cells (2 are on
  the way through), the III's engineering has 4 cells of route instead of 6.
- **Circulation feeds the classification** (Phase 1b, 2026-10-09): `analyze/passes/interior.py` reads the
  circulation into an interior: walk-in (12 m² or more walkable inside, `interior.walk_in_m2`), cockpit (less,
  with a seat that flies it), exterior (walkable only outside) or none. It gives the floor inside and out, the
  decks, sections and vertical share. A sub-class's expectation comes from its crew range in classes.json (no new
  data): crew 0 → none, up to 2 (`interior.cockpit_crew`) → a cockpit will do, more → walk-in. A sub-class the
  interior doesn't fit goes on the review list ("against the interior"), with the class's best-scoring sub-class
  that fits as the alternative (`roles.sub_class_scores`). It changes no label. In the text: an "interior" line;
  the overview output carries `interior`. III: walk-in, 269 m², 1 deck, 2 sections. Frigate: walk-in, 2,231 m²
  inside, 3 decks. IIIc 2: walk-in, 906 m², 2 decks, 3 sections.
- **Weather decks by the sky** (Phase 1b, 2026-10-09): a deck level with half its cells or more open to the sky
  (nothing of the grid over them, `sections.sky_cells`, `SKY` 0.5) is a weather deck, as is one mostly outside the
  envelope. The outside flood counts walkways between rails and a superstructure as inside; the sky doesn't.
  Circulation uses the same test: a walked cell open to the sky is an exterior walkway. The frigate's top level
  (40 m: 89 cells, 36 in the flood, 66 under open sky) is now a weather deck (the owner's deck 5, walkways round
  the top); its crew deck (70 % roofed) and machinery floors (all roofed) are as before. The III's and IIIc 2's
  stern platforms count 12 exterior walkway cells instead of 7 (their unroofed floor was room floor).

### Built: the banks pass (Phase 1b, 2026-10-09)
`analyze/passes/banks.py` recognises banks on the main grid (thrusters on joints are a module's):
- **Thrust banks:** thrusters pushing one way that stand within `GAP` 1 empty cell of each other, types mixed (the
  III's stern: 6 ion and 2 hydrogen).
- **Power banks:** one type a bank (batteries, reactors, hydrogen engines). Banks of other types touching it are
  listed as `beside`, so batteries with reactors read as two banks side by side. The owner's IIIc 2 keel: a row of
  3 small reactors beside a row of 2 hydrogen engines. Solar and wind are left out (the open question).
- **Each bank's description:** members by size and type; arrangement (single, a row along the length, across or
  up, with its gaps; a square, rectangular or irregular flat cluster, `FILLED` 0.7; a 3D cluster); side (port,
  starboard, centre); stations; section; deck (or below the decks); mirror twin (`TWIN` 0.8 of its cells, or its
  own mirror image).
- **Twin counting** is left to the owner: each twin is listed as its own bank, naming the other.
- **Where it shows:**
  - the plan's areas, type "bank", under "thrust banks" and "power banks" (the Analysis tab's list outlines their
    blocks);
  - `plan.banks`;
  - hypotheses of kind "bank" (correctable);
  - a "banks" line in the text.
- **Readings:**
  - III: side banks are rows of 4 along the length with gaps 0/1/0, twins. The stern bank is an irregular 3x4 cluster
    of 8. The batteries are two rows of 2, twins. The reactors are a row of 2 across, beside the batteries.
  - IIIc 2: two side rows of 4 a side (crew and machinery sections, twins). The stern bank is a 3D cluster of 14.
  - Frigate: three single large hydrogen thrusters aft. Its side banks are rows of 3 small hydrogen thrusters.
- **Corpus, 2026-10-09 (rename, uses' own floor, interior, sky, banks):**
  - every pass over 586 designs, 0 errors; connectors agree with the old chain on all 586; the III reproduces
    2381/2381, check-bp clean.
  - Interior: 294 designs walked.
  - 28 designs are flagged "against the interior". All are read as drones (crew 0) but have walk-in space; they
    are game derelicts, salvage ships, escape pods and cargo containers. The sub-class reading ignores their
    walkable interior: worth a look when the sub-class scoring takes the interior in.
  - A suggested sub-class must fit the size (`ALT_SIZE_FIT` 0.25); before, "capital" was offered for 30-block pods
    on role fit alone.
  - Banks: 3,736 thrust banks (1,102 rows, 2,261 single thrusters) and 1,219 power banks (231 rows, 802 singles).

### Built: rooms within compartments; block definitions read from the game (2026-10-09)
**Rooms within compartments** (the owner: the Gallant's room 17 is two rooms; a Gate separates the hangar from
the lift room). The two shared air because the air got round the small Gate. An irrigation block set in the wall
beside it seals only its Down face, per the game's own data, and armour panels sit next to it. The air stage now
splits an air volume (a compartment) into rooms where a character can't walk from one part to another (`_rooms_in`).
- **What counts as a room:** a part with a door opening onto it, or `ROOM_MIN` 8 cells or more. Machinery and nooks
  go to the nearest room through the air.
- **Numbering:** the biggest part keeps the index and new rooms go at the end. `air.compartment` maps rooms to
  compartments.
- **Gallant:** 162 compartments, 173 rooms. Four compartments split:
  - 17 → room 17, the hangar (320 cells, its 10 hangar doors), and room 170, the lift side (223);
  - 5 → nine rooms;
  - 18 and 19 → two each.
- The III reproduces 2381/2381, check-bp clean.

**Block definitions read from the installed game** (the owner, 2026-10-09: the generator expects Space
Engineers on the host and reads its definitions directly; a dump is only a cache, refreshed at launch and whenever
a blueprint's mods change):
- `generator/blockdefs.py` reads every CubeBlock definition from the game's Content/Data (and a mod's Data). It
  computes per-face airtightness with the game's rule (`MyCubeBlockDefinition.InitPressurization`: a mount point
  covering a cell's face within 0.05, PressurizedWhenOpen/WhenClosed both default true, the default full mount when
  there are none; `IsAirTight` decides a whole block).
- `python -m generator blockdefs --check`: all 1,503 vanilla blocks agree with the stored dump
  (`reference/blocks_ext.json`), on IsAirTight and every face.
- **Caching:** one JSON per source in `build/generator/cache/blockdefs/`, kept only while every source file's size
  and modified time (and the reader's `VERSION`) match. The game's files are checked at first use and at every
  model build.
- **Mods:**
  - Blueprints don't name their mods. A `mods.json` beside a blueprint (a save's mod list; the save converter
    should write it) names them; otherwise the downloaded Workshop mods that define the blocks the game doesn't are
    used (`mod_index`: 130 downloaded mods, 1,993 blocks).
  - A mod's redefinition of a vanilla block applies to that blueprint only.
  - A mod-only block gets its size and air from its definition, marked partial (mass, ports and stats need the
    library). The corpus's 52 modded block kinds aren't among the downloaded mods, so they stay unknown, as before.
- `model.defs()` and the blueprint writer's `sebp.DEFS` both take the live reading over the dump.
- **Not yet:**
  - the save converter writing `mods.json`;
  - finding the game through Steam's library folders, not the fixed `paths.GAME_DATA`;
  - doors per the game's `IsDoorAirtight` (a closed door seals its doorway faces and pressurised ones; the air
    stage treats a door as solid, which only matters for air through a door block's sides);
  - mass and conveyor ports from definitions (still the dump's).
- **Corpus (rooms within compartments, live definitions):**
  - 586 designs, 0 errors; connectors agree on all 586; the owner's two frigate corrections still apply.
  - Room readings 2,909 → 3,139 (+230 rooms from split compartments).
  - The III reproduces 2381/2381, check-bp clean.
  - On screen, the Analysis tab's list is "Rooms" again ("Room 17: hangar"); a room sharing its compartment
    says so in its pop-up. The plan's rooms carry `compartment` and `shares_air`.

### Room votes: quarters, bathrooms, desks, wall machines, names (the owner, 2026-10-09)
The owner's rules, from the frigate's cabins (the two they corrected to quarters: one beside the open hangar with a
captain's desk, a bathroom block and two gas generators in its walls, read as engineering; one read as a
bathroom) and the Gallant's cabins (bed, captain's desk, inset lockers, read as cargo hold or office):
- **Beds give quarters priority** (`layout.own_vote`). A bed in a room makes it quarters unless another use clearly
  outweighs it: `BED_OUTWEIGH` 2 times the quarters votes and `STRONG` 6 at least. The Gallant's 48-cell lab with
  bunks stays a lab (8 votes to 4).
- **Bathrooms are toilets and showers in a room of their own.** In a room with beds they're its en-suite (the
  quarters' priority covers it). A private bathroom behind a door is a room of its own, a bathroom. Showers and
  toilets vote bathroom whatever family the library gives them (`BATH_WORDS`): the frigate's `Shower` was
  "furniture".
- **A desk where people live is the occupant's office furniture** (the beds' priority covers it); a desk alone still
  makes an office.
- **Machines in the walls serve the space on their other side** where people live (a bed, desk, galley or bathroom
  fitting in the room, `LIVING`): their engineering and production votes don't count for the room.
- **Custom names are a hint** (`NAME_W` 1; `NAME_WORDS`), only where the builder named the block:
  - a name that is the block's display name (read from the game: the definition's DisplayName in
    Localization/MyTexts.resx), with or without a number, says nothing;
  - nor does a word the display name has itself, or spells out ("Laboratory O2/H2-Generator 2" is the "Lab O2/H2
    Generator"'s old default);
  - left in the samples: the frigate's "Troffer Light Bedroom" and "... Light Engine Room", the III's "Bathroom
    Door" and "Bedroom Door", the Gallant's "Piston med bay elevator", the Hestia's "Flight Seat: Engineering".
- **Both chains use the same function:** the old chain and the rooms pass. Their agreement is unchanged (the
  differences left are the labels later passes refine: auxiliary controls, open hangar).
- **Readings:**
  - frigate: rooms 1, 3 and 8 are quarters on their own (the owner's corrections now agree with the pass);
  - Gallant: rooms 26, 27, 34, 36 and 43 are quarters, its bathrooms (33, 35, 48) bathrooms, room 47 an office;
  - Stellar Horizon: its cryo room 23 stays quarters.

### Air vents as life support; vent controls in generation; locker rooms (the owner, 2026-10-09)
- **Vents serve life support, they don't say what a room is.** The "air" family no longer votes engineering.
- **The life-support system** (plan area, type system): every air vent, O2/H2 generator, oxygen tank and oxygen
  farm.
- **The design's vent pattern** (`plan.life_support`; a "life support" line in the text), read over the rooms a
  vent can pressurise (not exterior decks, docking bays, landing pads or open hangars), the airlocks apart:
  - patterns: none, every room, the main room only, every room of N cells or more, or some rooms;
  - III: 2 vents, the main room only plus 1 of 1 airlock (the owner's description: one vent in the airlock to
    cycle it, one in the main room to keep the ship pressurised; isolated rooms lose pressure slowly to occupants
    breathing with helmets off);
  - Hestia: 17 vents, every room of 142 cells or more, 3 of 3 airlocks;
  - frigate: 5 of 16 rooms; Stellar Horizon: 12 of 42 rooms, 1 of 10 airlocks; Gallant: 7 of 173 rooms.
- **Generation controls** (`--vents every|min=N|main|none`, `--airlock-vents each|none`; in the Generate tab "Air
  vents in rooms" and "Airlock vents"; auto entries `vents:` and `airlock-vents:`; `adjust.vents` after the
  furnishings):
  - Unset is as the design: nothing added or taken, so reproductions don't change.
  - **Adding:** a room wanted and without a vent takes one on spare floor (`furnish.add(..., rooms=)`, that room
    only). Failing that, one is set into its ceiling or a wall (`furnish.vent_in_wall`): a single-cell interior
    wall block beside the room's air becomes the design's sealed vent (or `AirVentFull`, which seals every face but
    its grate), joined to the main conveyors for its oxygen. Air and walk are checked unchanged, and a wall with
    open space behind it is left alone.
  - **Taking out:** a vent set into a wall is plugged with an armour cube copied from the wall beside it. A vent a
    conveyor line passes through (two or more ports met) stays, with a warning.
  - Rooms that can't take one warn, naming the knobs. Added and removed vents count as furnishing in the variant
    check.
  - **On the III:**
    - `--vents every`: vents set into the ceilings or walls of its bathroom, bridge and quarters (8 duct pieces join
      them);
    - `min=4`: the quarters;
    - `main` with `--airlock-vents each`: nothing (it already is so);
    - `none`: its two vents carry conveyor lines, so both stay, with the warning;
    - every case passes the variant check and check-bp.
- **Locker (changing) rooms**, revised the same day (the owner: lockers in general are part of other rooms, the
  room's equipment storage; a locker room is a public changing area, with showers and toilets commonly, and its
  toilets are a restroom in their own right; the Gallant's "locker rooms" were lockers misread):
  - **Lockers** are the room's storage: outside a locker room they vote cargo hold at `LOCKER_W` 0.5, so one block
    that makes a use outweighs four. A room of lockers alone is storage. The Gallant's 10 "locker rooms" are gone:
    medbays with their lockers (74, 156), storage (1, 52, 78, 154).
  - **A locker room** is lockers with showers or toilets, no beds, and room to change in (`LOCKER_ROOM_M3`, six
    large cells). Its lockers and showers vote locker room. Its toilets keep voting bathroom, so the split keeps them
    a restroom area of their own inside it.
  - **A toilet makes a bathroom**, its showers with it (the Gallant's room 48: toilet, shower and a locker, a
    bathroom). Showers with no toilet, lockers or beds are a **washroom** (the Stellar Horizon's shower stall).
  - **Beds still make quarters,** with what the occupants use in the room (`BED_ROOM`: en-suite, washroom, desk,
    lockers).
  - **Signage:** locker rooms, bathrooms and washrooms take men's, women's or mixed when a name the builder gave a
    door of the room, or a block in it, says so (characters' gender is cosmetic in the game, and no block is
    gendered). None in the samples are signed. It's shown in the room's pop-up and the text.
- **Not yet:** a "locker room" kit for generation (the lockers target belongs to the armory's kit today); vents on
  new rooms a stretch or growth makes, when "as the design" names a rule (today "as the design" adds nothing).
- **Corpus with the revised locker rules:**
  - 586 designs, 0 errors; both chains agree on all 3,139 rooms.
  - 34 bathrooms, 10 washrooms, 11 locker rooms, and no signed rooms.
  - The locker rooms keep their toilets as a bathroom area inside. Examples: the Ogun mobile refinery's room 60,
    32 cells of locker room and a 6-cell restroom; Economy_SpaceStation_12's room 0. Shown to the owner: Ogun
    room 60.
  - Questionable: game prefabs whose main room (a towship's, a mobile shipyard's) has lockers and a toilet beside
    a bridge corner read as a locker room.
- **Facilities claim only their corner** (the owner, on the Ogun refinery's room 60: the lockers and toilet are a
  locker room, but not the long hallway past the reactors or the upper level with refineries and batteries; that
  room has no doors to part them):
  - A big room's wall machines vote again; the "wall machines serve the other side" rule is a cabin's. Room 60 is
    engineering, with a locker room (5 cells) and a restroom (6) inside.
  - A locker room with its toilets competes with the room's other uses on votes, a tie going to the other use. The
    pirate towship's main room is a bridge, with its toilet, bunk and lockers as areas; the mobile shipyard's is a
    bridge.
  - In a facility room (locker room, bathroom, washroom) the floor its blocks don't claim is walkway, not the
    facility.
  - Bridges take a toilet's, bunk's or galley's corner as an area, as halls and cabins do.
  - Corpus: 586 designs, 0 errors; both chains agree on all 3,139 rooms. Two locker rooms left: the Ogun's room 21
    (9 cells: lockers and a toilet), and Economy_SpaceStation_12's room 0 (66 cells, mostly hall; its lockers stand
    in the walls, so it has no locker area of its own: an edge case).
- **Air ducts bound rooms; the crew module** (the owner, 2026-10-09, on the pirate towship's room 0: "essentially a
  studio apartment for a small ship", with its air ducts the boundary between the main room and the cargo containers
  either side):
  - **Ducts** (corrected the same day: the owner meant the cargo containers behind the ducts are rooms of their own,
    reached only through the ducts, which are a maintenance access):
    - A room never reaches through an air duct (`air._rooms_in`).
    - The ducts are a room of their own, labelled "maintenance access" (`layout.ducts_only`, `own_vote`), and
      circulation tags its cells "maintenance access", horizontal or vertical by the run. The walk model stands, it
      doesn't crawl, so the cells come from the duct rooms.
    - What lies only behind the ducts is rooms of their own, labelled by their blocks.
    - A vent at the end of a duct line still serves the rooms the ducts open on (`layout.room_vents` follows the
      line, `DUCT_REACH` 60 cells).
    - Towship: room 0 is the crew module (16 cells); rooms 2 and 3 are maintenance access (its duct cells); rooms 4
      and 5 are cargo holds behind them; all share compartment 0.
    - Corpus: 586 designs, 0 errors; both chains agree on all 3,379 rooms (+240: duct runs and the rooms behind them). The III reproduces 2381/2381.
  - **Crew module:**
    - **Terms researched:**
      - Spacecraft: a "habitation module" or "crew cabin" is crew living space without the controls (ISS habitation
        modules, Kerbal's crew cabins); the crew's whole space with the controls is the crew module (Apollo's
        command module, Orion's crew module; NASA's single-habitat studies: living, sleeping, hygiene and piloting in
        one module).
      - Boats: a small craft's shelter with a berth and a small head is a cuddy; a bigger boat's main living space is
        its saloon.
      - Architecture: a studio or bedsit.
    - **The rule:** a helm, a berth (a bed or a cryo pod) and a domestic use (toilet, washroom, galley, lockers,
      storage, desk) in one room of `CREW_MODULE_M3` (32 large cells) or less is a crew module. Its helm, berth and
      toilet are areas inside it.
    - **Readings:** the towship's room 0 is a crew module (helm 6 cells, toilet 2, berth 2). The mobile shipyard's
      main room has no berth, so it stays a bridge (shown to the owner next).
  - **The source list** gets a search box: every word must match; names split at underscores and capitals, so
    "mobile shipyard" finds C02_Builder_MobileShipyard. Enter loads the first match.
  - **Owner verdicts:** the Ogun's room 21 and Economy_SpaceStation_12's room 0 are real locker rooms (the latter may
    share another area the owner can't yet describe).
- **Ladder shafts part floors; self-contained bathrooms** (the owner, 2026-10-10):
  - **Ladders** are vertical circulation that usually parts one room or floor from the next, like air ducts
    (`air._rooms_in`).
    - Floors joined only by a ladder are rooms of their own, and the shaft is a room of its own, "ladder shaft"
      (circulation).
    - A ladder whose floors also share open air (a gallery or catwalk over the floor it climbs from, in the same
      space) joins the room it stands in: the open air still joins the floors without it.
    - The mobile shipyard's bridge, reached only up a ladder, is a room of its own (5 cells), with its two ladder
      shafts.
  - **The closed bathroom block** (`LargeBlockBathroom`, with its own door; not the open one) is a one-cell bathroom
    of its own, unless its room justifies it: a berth (quarters, a suite, a crew module) or other toilets and
    showers (a bigger bathroom). Lockers don't justify it. The mobile shipyard's bathroom is room 10.
  - **The towship** now parts at its ladder: a bridge (9 cells), a berth room (4), the bathroom (1), a ladder shaft,
    and the duct maintenance accesses with the cargo rooms behind them. That's no longer the crew module; shown to
    the owner to confirm the ladder parts it.
  - Corpus: 586 designs, 0 errors; both chains agree on all 3,814 rooms (+435: ladder shafts, the floors they part,
    split-off bathroom blocks); manual airlocks 118 → 122. The III reproduces 2381/2381.
- **Ladders and maintenance spaces, revised** (the owner, 2026-10-10: ladders part rooms vertically only, not
  horizontally; a ladder lets a character through five of its six faces and walls only its back):
  - A step along a ladder's climb parts rooms (it joins floors as a door joins rooms), as does a step through its
    back; its front and sides are open.
  - The pirate towship is one crew module again (11 cells: helm 6, its floor 3, the bathroom 2), the bathroom beside
    its ladder included.
  - **Wall blocks vote for the room their working face opens onto** (`layout._faces_room`: the owner's use faces,
    else the model's interaction detectors; blocks with neither still vote): the towship's cryo pod faces up into
    its crew module, not down.
  - **Maintenance space** (`layout.shaft_kind` with the voters): a small room (`MAINTENANCE_M3`, 8 large cells)
    with service parts in it (a vent, conveyors, pipes, a ladder, ducts) and nothing in it that makes a use.
    Readings:
    - the towship's space under its crew module (a vent, a conveyor, a ladder);
    - the mobile shipyard's room 2 (8 cells);
    - four on the frigate: a 5-cell room with conveyors, gas generators in its walls, and three one-cell vent
      closets.
  - Corpus: 586 designs, 0 errors; both chains agree on all 3,677 rooms (137 fewer: ladders no longer part rooms
    sideways). The III reproduces 2381/2381.

### Phase 1b, 2026-10-10: lifts, the interior in the sub-class, corrections beyond room kind, tuning
The owner's answers before this batch:
- "crew module" stays;
- lifts like ladders, identified carefully: no true elevators in the game; vertical lifts are often built like
  elevators with a shaft; the Gallant's lift moves at an angle; others carry a platform sideways between areas;
  other mechanisms have nothing to do with circulation;
- tuning previews, and the owner applies;
- vent closets are maintenance.

**Lifts** (`analyze/lifts.py`; the lifts stage runs before the air stage):
- **What counts as a lift:** a piston (on any grid) whose head carries a platform.
  - The platform: a small carried grid (`PLATFORM_MAX` 120 blocks) with standing surfaces and something people use
    (railings, a button panel, or a name saying lift or elevator).
  - Nothing on it makes it a machine: no tools, weapons, thrusters, hangar doors or hull section.
- **Travel:** along the piston's axis in the main grid's frame. An automated or lift-named piston gets its whole
  range (timers change limits); otherwise its saved limits, which the reader now keeps.
- **Kind:** vertical, inclined or horizontal, within `VERTICAL_DEG` 10.
- **Circulation:** a lift is circulation when its ends of travel reach different rooms or levels, or a room and the
  outside (an entrance lift to the ground, an EVA lift). Its platform's path is tagged "lift" (or "horizontal
  lift"), and the plan's circulation lists each lift with what it joins. A vertical lift travelling a cell or more
  gets a shaft, a "lift shaft" room, that parts its floors as ladders do.
- **Corpus:** 13 platform-carrying pistons. The ones that join places:
  - the Gallant's med bay elevator (inclined 30 deg);
  - the Icarus III's two elevators and its sideways elevator floor;
  - the ECC Sagitta Reach's hangar lift crane and hangar lift 2;
  - the Sagitta's EVA lift and the Vesta's entrance lift (both to the outside).
  Connector pistons and square-piston rigs join nothing (mechanisms only).
- **Not yet:** platforms carried on a hinge or rotor arc (the Gallant's hinge only tilts its piston: locked).

**The interior in the sub-class** (`passes/interior.py`):
- A sub-class whose interior the design doesn't have keeps `INTERIOR_MISS` 0.5 of its score.
- A size-plausible sub-class that fits the interior then names the sub-class, when it has evidence of its own (a
  role fit, or a size fit of 0.5 or more). A walk-in interior asks for a crew of two or more aboard, not a lone
  fighter pilot.
- The salvage escape pod reads as a shuttle. The cargo container and respawn pod stay drones, with the suggestion
  kept for review.
- A derelict freighter bridge reads as a bomber: the sub-class scoring's weakness on derelicts, which have little
  role evidence.

**Corrections beyond room kind** (`corrections.py`), each pinned to a cell:
- rooms join (merged before anything reads the rooms: `air.merge`);
- signage;
- area (relabel one area in a room);
- section (name, role);
- level (name).
Each keeps the analysis's reading as "was".

In the Analysis tab:
- a rename/role form for the clicked section or level;
- a sign select beside the room correction;
- "They're one room" for two or more selected rooms, with "undo a join" buttons;
- an area correction for a selected use area.

The server numbers rooms as the analysis does (lift shafts, joins) when it pins a correction.

**Tuning from corrections** (`tuning.py`, `python -m generator tune`, `/api/tuning`, the Analysis tab's "Tuning
from your corrections"):
- The `KNOBS` are the layout and interior thresholds.
- A preview tries each knob's other values on the corrected designs, and for those that gain agreement, counts the
  room labels that flip on a 12-design sample, with examples.
- Apply writes `data/tuning.json`, installed over the analysis's values at import; reset drops it. Server analyses
  are keyed by the tuning file.
- With the frigate's two corrections the analysis agrees with both: nothing to tune. A trial correction was found
  by its knob, the maintenance limit 125 → 62.5 m3, with the 4 labels it would flip listed.
- **Corpus, this batch:** 586 designs, 0 errors; connectors agree on all 586; both chains agree on all 3,681 rooms; 9
  of 13 platform pistons join places (lifts); the interior names 7 sub-classes. The III reproduces 2381/2381.
- **Tooling:**
  - **mods.json:** the save converter writes one beside each grid it takes from a world (`convert.save_mods`: the
    save's Sandbox.sbc `<Mods>` ids), which `blockdefs.blueprint_mods` reads.
  - **Finding the game:** `paths` finds it through Steam: the registry's SteamPath, then libraryfolders.vdf, the
    library holding app 244850's manifest. `SE_GAME_DIR` and `SE_WORKSHOP_DIR` override.
- **Doors' airtightness: the game's rule, applied** (2026-10-10). A first reading seemed to say closed centred doors
  leak through their own doorway, so the change was held back. The owner: closed doors hold pressure; open ones
  share air between the rooms they join; whether a door's other sides seal is another matter (a full armour block on
  its top, bottom and sides guarantees it; half blocks, panels or angled pieces may not); honour the game's behaviour.
  - **The missing step was in the definitions.** The centred doors carry a disabled full-face mount point on their
    Back, `Enabled="false" PressurizedWhenOpen="false"`; its PressurizedWhenClosed defaults to true, so a closed
    door seals its back. Air from the front fills the door's own cell and stops there. "Leaks through Forward" had
    only meant air entering the door's cell.
  - **The rule** (`air.seals`, as `MyGridGasSystem.IsAirtightBlock` / `IsDoorAirtight` with doors closed):
    - a face marked pressurised always, or when closed, seals;
    - a plain or advanced door also seals its faces with no mount point;
    - a sliding door seals its Front, a hangar door its Front and Back;
    - its other faces let air by, unless the neighbouring block seals there.
    Door cells take air (they're no longer solid). A region of door cells only is a pocket, never a room. A door
    the library knows only from the dump (no mount data) seals every face, as before.
  - **Where air passes a door** (two of its unsealed faces open onto different spaces): half doors beside blocks
    that don't seal that face. On the frigate: half-centred glass doors between angled interior walls, half-centred
    doors beside viewports, narrow half doors beside round edges and pipes. The frigate's airlock (room 17) shares
    air with the space next to it through its half-centred glass doors at (0, 14, -10) and (0, 14, -8), between
    angled interior walls: by the game's rule a leaky airlock, now 24 cells and read as a hall. To check in game:
    does that airlock hold pressure?
- **Layout rules by deck role** (`plan.role_rules`; "rooms by deck role" in the text): each room kind and the
  levels it stands on, keyed by the section's role and the level's name (or role), counted over its rooms' walked
  cells. These are the rules the generator places by, where a deck number doesn't say it. The IIIc 2: quarters,
  bathroom and bridge on the crew section's crew deck; the hall on the machinery floor; a maintenance space on the
  gallery.
- **Generation:**
  - **A locker room kit** (`furnish.ZONE_KITS["locker room"]`: two lockers and a restroom).
  - **Kit targets:** a room kind whose kit holds a target takes it, as its own use does (`kit_of`); lockers went
    only to armories before.
  - **On the III:** stretching it by 4 with the new section a locker room furnishes 2 lockers and a toilet there;
    targets met, variant check and check-bp clean. A moulded stretch opens the section to the hall, so the analysis
    reads it as the hall's toilet and storage corner; an enclosed stretch walls it off as a room.
- **To ask the owner:** the Gallant's room 18 (465 cells: a hall with a 99-cell bridge area, 11 seats, command
  furniture, 13 screens). They'd thought it "a sort of engineering room" before the rooms were split; it reads now
  as a command centre more than engineering. Shown on the shared viewer.
- **Phase 1b, left:**
  - lifts on a hinge's or rotor's arc;
  - vents for rooms a stretch or growth adds, under "as the design";
  - the doors' in-game check;
  - Economy_SpaceStation_12's room 0's other area (the owner can't yet describe it).
  - **Corpus with the door rule:** 586 designs, 0 errors; both chains agree on all 3,684 rooms; airlocks 71 → 67
    and manual airlocks 121 → 112, as airlocks whose doors let air past their sides merge into what's beside them.
    The III reproduces 2381/2381.

### Space Engineers Offline: OfflineBaker renamed, a dependency (the owner, 2026-10-10)
The owner: build the game bridge on OfflineBaker, renamed to say it runs Space Engineers' code without the game;
the SE Generator lists it as a dependency beside the game itself.
- **Space Engineers Offline** is `~/Projects/SE-Offline`, its own git repository (no remote yet).
  - It was copied from SE-World-Tools/offline-baker; namespace, program (`SEOffline.exe`), log folder
    (`%TEMP%\SEOffline`) and assembly were renamed.
  - It builds and runs: check-bp on the III is clean.
  - The old folder stays until its other callers have moved: the SE World Tools scripts, and the OFSV branches'
    docs.
- **The generator** finds it through `paths.se_offline()`: `SE_OFFLINE`, else the SE-Offline build, else the old
  OfflineBaker build. Its errors name it with the build command.
- **`python -m generator doctor`** checks the dependencies: Space Engineers and Space Engineers Offline (required),
  and the Workshop folder (optional). `research/README.md` lists them.
- **Next, the bridge:** `SEOffline rooms bp.sbc` would run the game's own gas system on a blueprint's grid and
  return its rooms as JSON, to check the air stage against.

### Arc lifts and ramps (Phase 1b, 2026-10-10)
- **Rotors and hinges whose head carries a platform swing it** (`lifts._arc`): about the joint's axis, through its
  top face, between its angle limits (the reader now keeps rotors' and hinges' angles). A locked joint moves nothing:
  the Gallant's hinge only tilts its piston lift. A free rotor counts only when its name says lift or ramp (then
  eight positions round its turn).
- **Platforms that carry equipment are machines** unless named lift, elevator or ramp: `UTILITY` (tanks, cargo,
  solar, wind, power, production, docking, projectors, warheads). The corpus had them as false lifts:
  - the Stellar Horizon's swung tank and cargo modules ("Hinge Cargo");
  - solar arrays on rotors and hinges;
  - a docking arm;
  - a torpedo rack.
- **Ramp names:** ramp, gangway and boarding join lift and elevator.
- **When an arc is circulation:** two of its positions reach different rooms or levels. Reaching a walkway and the
  outside counts only for a named one (the frigate's armour flaps don't).
- **Ends generalised:** every lift records its platform's cells at each position (`positions`); joins() compares
  them.
- **Corpus:** 17 platform carriers, 11 joining places: the Gallant's elevator, the Icarus III's three, the Vesta's
  entrance lift, the Sagitta's three, an unnamed vertical lift on the Auger, and the Raza's and MBV Elmo's ramps
  (arcs). 0 errors.
- **Vents for the rooms a ship gains** (`adjust.new_rooms`, `adjust.vents`):
  - **What's new:** the rooms a growth or a walled stretch adds (grow.json's compartments, bolted on or enclosed; a
    moulded stretch's open section is part of the room it opens into).
  - **How they're vented:** by the vent knob's rule ("every", "min=N"), else, unset, by the design's own pattern
    (`design.plan.vents`, from `plan.life_support`: every room, or rooms of N cells or more; "main" or "none" give
    the new rooms nothing).
  - A new room without a vent gets one set into a wall it shares with the ship (`furnish.vent_in_wall`); a room
    that can't take one warns.
  - **On the III:** a 4-station stretch with a walled locker room and `--vents every` vents the new room and the
    old ones (5 vents set into walls, 22 duct pieces). The variant check and check-bp pass, and the analysis reads
    "vents in every room". The walled section is a hall (doors at both ends) with its locker and toilet areas
    inside.

### Fuel endurance in the statistics, through Space Engineers Offline (Phase 1b, 2026-10-10)
The first stats gap moved onto the game bridge (the owner: code that needs the game's definitions moves to SEOffline
as it's touched; SEOffline is enhanced as needed, keeping its purpose).
- **SEOffline `dump-fuel OUT.json [--mod M]...`** (SE-Offline `FuelDump.cs`): the game's loaded definitions'
  fuel facts. Gases' energy density; thrusters' fuel converters (gas, efficiency); gas-fuelled power producers
  (fuel, output, multiplier, buffer); ice-to-gas generators (ice a second, gas ratios); tanks (gas, litres).
- **The game's formulas** (read in its code):
  - a thruster burns `MaxPowerConsumption / (energy density * efficiency)` L/s at full thrust
    (`MyEntityThrustComponent.PowerAmountToFuel`): the large hydrogen thruster 4,820 L/s;
  - a hydrogen engine burns its output over `FuelProductionToCapacityMultiplier` L/s (`MyGasFueledPowerProducer`):
    the large one 500 L/s at 5 MW;
  - a generator makes `IceConsumptionPerSecond * IceToGasRatio` L/s (`MyGasGenerator`): 500 L/s of hydrogen.
- **`generator/seoffline.py`** runs SEOffline commands and caches their JSON (`build/generator/cache/seoffline/`),
  keyed by SEOffline itself, the game's binaries and definitions, and the mods' files: refreshed at launch and when
  any of them changes. The foundation for the next moves.
- **The stats' `fuel`** (`analyze/stats.py`), per fuel gas the design burns, the blueprint's mods loaded:
  - storage (tanks); the thrusters' burn at full thrust by direction; the engines' at full output; the
    generators' making (fed ice);
  - scenarios: one direction at full burn, three directions (when more thrusters burn than one direction's),
    hovering at 1 g with air and airless, empty and full at 1x (the game gives a direction's thrusters the same
    share, so the burn is that share of the hydrogen thrusters'), and the engines at full output;
  - each: L/s, how long the tanks last starting full, and with the generators offsetting (or sustained).
  - The Stats tab has a fuel table a gas; the analysis text has the same lines.
- **Fixed on the way:** the power budget's thruster directions ignored a sub-grid's rotation.
- **Readings:**
  - the III: 1 tank (1,000 kL), forward hydrogen thrusters 1,607 L/s, 10.4 min at full burn (15.1 with the
    generators);
  - the Gallant: 79 tanks (359,000 kL), 151,832 L/s at full burn, 39 min; hovering empty, 45 min;
  - the Hestia: 3 tanks (45,000 kL), 38,560 L/s, 19 min; hovering with air empty, 88 min;
  - the Vesta mobile base: its generators keep up with its engines (sustained).
  - Corpus: 586 designs, 0 errors; 218 burn hydrogen, 119 hover on it, 89 have engines. The III reproduces
    2381/2381, check-bp clean.

**Not yet:** solar varying with the sun, reactors' uranium, the game's turning and speed caps, weapons' damage.

### Speed, turning, uranium, damage and solar in the statistics, through Space Engineers Offline (2026-10-10)
The rest of the stats gaps, each from the game's own definitions and code through new SEOffline dumps (cached by
`seoffline.py`, mods loaded).
- **SEOffline commands added:**
  - `dump-physics`: the speed and turning caps (the environment definition, as `MyGridPhysics` caps them: 100 m/s;
    180 deg/s large, 360 small) and the gyro system's constants (`MyGridGyroSystem`);
  - `dump-fuel` gains reactors (fuel items a second at full output: 1 kg of uranium a MWh);
  - `dump-weapons`: weapon blocks with their ammo (fire rate, burst, reload, damage a shot, explosion, a
    penetrator's pool, range, magazines) and railguns' capacitors (recharge time and draw);
  - `dump-solar`: panels' facing, sides, pivot offset, size and output.
- **Turning:** the game divides a light grid's gyro torque by max(1, 125000 / its largest inertia), and caps the
  turning speed; a 90 degree turn that would pass the cap cruises at it. The M-49 (20 t) gets 62 % of its torque.
- **Speed:** the top speed, and in space the time and distance to reach it forward and to stop from it, empty and
  full at 1x. The III: 9 s / 18 s to 100 m/s, 29 s / 54 s to stop.
- **Uranium:** kg an hour at full output (a reactor burns in proportion to its output) and how long the reactors'
  inventories last full. The Hestia: 690 kg/h at 690 MW.
- **Damage to blocks a second** (nominal: every shot hits a block, the first ammo):
  - a shot is its projectiles' damage times the weapon's multiplier, plus its explosion, plus a penetrator's pool
    (artillery 17,000, the large railgun 50,000: what it spends going through blocks);
  - in a burst (at the fire rate; one shot a reload is no burst) and sustained (bursts and reloads; a railgun's
    capacitor recharging: 59 s large, 20 s small);
  - how long each weapon's own inventory feeds sustained fire;
  - railguns' recharge draw now counts in the power budget (the Venator's 20 small railguns: 72 MW).
  - The III's two gatling turrets: 2,100 in a burst, 1,575 sustained. The Venator: 42,159 / 20,559.
- **Solar:** the game's rule (`MySolarGameLogicComponent`): a panel's facing against the sun (both sides for a
  two-sided panel) times the share of 8 pivots with a clear ray to the sun. Here the rays are marched through the
  panel's own grid (other grids and voxels aside) for 96 sun directions: the best, the average, and the sun
  overhead, against the rated output the power budget counts. The III's 4 panels: 0.64 MW rated, 0.35 at best,
  0.18 on average. The Hestia's 24: 3.84 rated, 1.43 at best, 0.81 on average.
- **Corpus:** 586 designs, 0 errors: 104 with solar, 343 armed, 176 with reactors; 113 light grids get less torque,
  100 reach the turning cap in a 90 degree turn. The III reproduces 2381/2381, check-bp clean.
- **The Stats tab** shows each: solar and speed tables, the turning cap and torque cut, a damage table by weapon,
  and uranium under fuel.

**The game's own room check, researched:** the game's per-face check (`MyGridGasSystem.IsAirtightBlock`) is
static, over an `IMySlimBlock`; but for a multi-cell block it needs the live block entity (`FatBlock`) to place the
cell, and its door rules test the concrete door classes. So SEOffline can't run it on a blueprint without faking much
of the engine. Its inputs (the definition's `IsCubePressurized`, the door rules) are what `blockdefs.py` and the air
stage already mirror. A `rooms` command would repeat them; not built.

**Not yet:** wind varying with air and height; damage against armour types (deformation, resistances).

**The frigate's room 17, settled offline (2026-10-10):** the Red Team Exploration Frigate's room 17 (between the
pilot's quarters, the open hangar and an outer half door; the circulation pass's airlock) shares air with hall 16
above through 8 faces of partial blocks (inverted half slopes, a beam half slope, a pipe corner, corner lights, a
sloped side panel, the grated stairs' top). Those blocks' per-face data, dumped fresh by SEOffline from the game, is
identical to the air stage's, and the game's between-cells rule (`MyCubeGridGasContext.IsAirtightBetweenPositions`:
open unless either block seals its face) is the air stage's. So by the game it isn't an air volume of its own:
opening the outer door vents the whole interior compartment (263 cells). No in-game check needed.

### The owner's answers on three rooms (2026-10-15)
- **The Red Team Exploration Frigate's room 17:** "Hall is an apt zoning for this, since it is pretty much all
  circulation." It stays a hall. The circulation pass had also called it an airlock (a door out, doors in);
  it isn't one, since its air is the interior's (above). **Airlocks now** (`networks.automation`):
  - its air must be its own: no other room people come into by a door shares its compartment (spaces only ducts
    reach, such as maintenance behind a vent, don't count);
  - its outer and inner doors are different doors: a half door whose doorway touches the room, a hall and space at
    once is one door (the frigate's two 12-cell quarters were counted as airlocks by it).
  - side spaces of 8 cells or fewer sharing its air (`AIRLOCK_SIDE`: a closet, a doorway, its own air split into
    parts nobody can pass between) don't make it the interior's.
  The frigate keeps one airlock (room 6, 10 cells; it had six), the III its own. Corpus: 320 airlocks before, 236
  after.
- **The Gallant Cruiser's room 18:** "Appears to be engineering. It could probably function as a command centre if
  the main bridge was destroyed in combat." Recorded as the owner's correction (room kind: engineering). Nothing in
  it votes engineering (consoles, seats, LCDs, six programmable blocks; its bridge areas stay as uses): a case for
  tuning, where a second command room beside a main bridge reads as engineering's controls.
- **Economy_SpaceStation_12's room 0:** mostly circulation, its public bathrooms and lockers part of the room (a
  locker room in it). Its farm area came from two decorative planters. **Planters are decor, not farm blocks** (the
  owner): they no longer vote farm (layout), nor tell the farm role (roles), nor count as farms in the systems
  counts or furnishing; a planter target is furnished in the lounge. The game's farming blocks are the farm plot,
  algae and oxygen farms, and irrigation.

### Airlock automation from the blocks' settings; wheels in the statistics (2026-10-15)
- **The owner:** "Those blocks aren't indicators themselves, but must be configured in some way to automate the
  airlocks. Make sure we're checking what block settings are set, not just their presence." A pass of its own
  (`passes/automation.py`, hypotheses "airlock automation"):
  - the reader keeps every toolbar action's slot and the automation blocks' settings (`blueprint._slots`,
    `_trigger`): an event controller's event, watched blocks, threshold, AND gate, invert; a timer's delay; a
    sensor's field and what it detects;
  - the event controller's events are the game's (SEOffline `dump-events`: UniqueSelectionId to event; 9 is a door
    opened);
  - per airlock, its parts (outer and inner doors, its vents) and every configured command on them, followed
    through timers (Start waits the delay, TriggerNow doesn't), with what starts it (a button or seat, a sensor,
    an event, a timer run from the terminal);
  - works: cycles (a trigger switches a vent and works a door), vent, interlock (an event watching one of its
    doors acts on another, or what opens one door closes or locks the other), auto close (a delayed close), door
    buttons, doors, manual.
  - **The III:** its "Door Controller" watches the doors opening (event 9) and, through the 1 s "Door Close
    Timer", closes both airlock doors; its sensor closes them when its field empties: auto close. Nothing
    switches its vent.
  - **Corpus:** manual 100, doors 42, door buttons 26, auto close 21; set to cycle 35 (with auto close 10, with an
    interlock 2); interlock alone 1, vent alone 1.
- **The owner:** rover statistics: wheel configuration, speed, acceleration, the weight the suspension supports, as
  configured and with the wheel settings at their maximums, and power. Built (`stats._wheels`, the reader's
  `blueprint._wheel` with the game's own reading of the settings):
  - layout: each wheel's size (radius: the wheel block's width times half a cell), axles, wheelbase and track,
    which wheels drive and steer (and how far), inversions;
  - speed cap: the slowest driving wheel's speed limit (MyMotorSuspension.Accelerate stops pushing past it) under
    the grid's top speed; at the maximum (360 km/h) the grid's;
  - drive push: PropulsionForce times Power a physics frame (an angular impulse on the wheel), as set and at 100 %;
  - power: idle, and while driving lerp(idle, RequiredPowerInput, Power), as set and at 100 %;
  - power, strength and friction as set; 100 % at the maximum.
  - Drill Rover Ver 1.0: six 5x5 wheels, capped at 20 km/h as set (100 m/s at the maximum), 1.09 MW driving (1.80
    at 100 %). 41 corpus designs have wheels.
  - **Not computed, and why:** acceleration and the load the springs carry come out of Havok's wheel constraint
    and tyre friction (the strength is the constraint's 0..1 stiffness, not a force; tyre friction is
    35 * (tanh(6f - 3) / 2 + 0.5)). They need a physics measurement: in game (SeMcp on a test world, the owner's
    go-ahead) or a physics harness in SEOffline (uncertain). An open question for the owner, with what the analysis
    of roomless grids should cover.

### Rover acceleration and spring load, read offline in the game's physics (2026-10-16)
- **The owner:** "Try to read this info offline via SE Offline." Built: SEOffline `wheel-bench OUT.json IN.txt`
  (`WheelBench.cs`) and `physics-probe`.
  - Havok runs headless in SEOffline: started as MySandboxGame starts it (with the platform's shared critical
    section), the world as MyPhysics.CreateWorldCInfo builds it (solver tau 0.6, 8 iterations, 2 microsteps).
  - Each wheel is the game's own wheel constraint (HkCustomWheelConstraintData) between a wheel body (a cylinder:
    radius, width and mass from the wheel block) and the chassis, filled as MyMotorSuspension.FillConstraintData
    fills it: spring strength the stored strength squared, damping 0.7, travel limits from the definition's min and
    max height less the set height, the angle limits off (BreakingConstraintChanged), the wheel response modifier,
    restitution 0.5, tyre friction 35 * (tanh(6f - 3) / 2 + 0.5) on voxel-like ground's 0.65.
  - Driven as MyMotorSuspension.Accelerate drives it: an angular impulse of PropulsionForce * Power a frame, halved
    by 10 m/s, none past the speed limit; the rover's gyros brake its turning as MyGridGyroSystem's slowdown does.
  - Read: the springs' sag at rest and the load they hold before one bottoms out (a search to 1000x the rover's
    mass); 0 to 5, 10, 20, 30, 50, 75, 100 m/s, the top speed, tipping over. As set and with the wheel settings at
    their maximums.
- **The generator** (`stats._rig`, `seoffline.wheel_bench`, cached by the rig): the rover as built (each wheel's
  rest point its centre less its height; the chassis everything off the wheels' own grids, its inertia a box of its
  blocks' extents), its up the wheels' own travel. Report lines and a Stats tab table.
- **Readings:** the Drill Rover as set reaches 5 m/s in 0.6 s and holds its 20 km/h limit; at the maximum 100 m/s
  in 11 s; its springs (51 %) carry 17,000 t. The MULES (12 %) carries 389 t (sag 107 mm); 50 m/s in 24 s as set.
  Havok's spring corrects a share of its error each step, so its sag grows with the load on it over the wheel's
  mass, and a stiff spring holds almost anything at rest on flat ground.
- **Found on the way:** the game's wheel constraint locks a wheel's turning at half a turn until its angle limits
  are disabled (the game does it when a wheel isn't parked).

### The roomless trial: what a grid with no rooms is for (2026-10-16)
- **The owner:** analyse whether something is a drone, a prop or something else, as not everything needs to be
  engineer or character friendly. "Drones by the game's own terms are generally hostile autopiloted craft. In more
  general terms, a drone might be a fully remote control craft or an autopilot capable remote control craft. Drones
  can potentially support autopilot without any remote control. Some workshop blueprints may be single-use missile
  grids that fly a warhead at a target with a combination of autopilot and automation/scripts." Isolate the roomless
  grids and test only them until the analysis is worth integrating (then check the full corpus for regressions);
  don't constrain the results too much at first; calibrate on the roomless corpus.
- **The roomless corpus** (`generator/roomless.py`, `python -m generator analyse --roomless`): the corpus designs
  whose last full analysis found no rooms (235) and the game's props (352, the world-start set pieces and legacy
  content the full corpus leaves out), listed once in `research/roomless/sources.json`; their reports in
  `build/generator/analysis-roomless/`, the summary in `research/roomless/analysis.md`. Props that have rooms after
  all (12 scenario pieces) are left to the full corpus.
- **The reader** keeps the settings that say what a grid is for (`blueprint._config`): a remote control's autopilot,
  waypoints, flight mode, collision avoidance; the AI blocks' targeting and attack patterns; a warhead's arming and
  countdown; a programmable block's script size and telling words (never the script); beacons, antennas, merge
  blocks, connectors, parachutes.
- **The pass** (`passes/roomless.py`, on only in the roomless run): facets (control, mobility, payload, parting, power)
  and a kind with alternatives and evidence: missile, drone (combat, work, cargo, kamikaze), remote craft, piloted
  flier or rover (open or in a cockpit), container (drop pod, self-flying), satellite or relay, trailer, station
  platform, module, powered decor, prop.
- **Calibrated against** the game's spawn groups and props:
  - it moves with thrust two ways or more, or wheels; a static grid doesn't (a drop pod's braking thruster, a
    satellite's station-keeping);
  - cargo with parachutes is a drop pod;
  - AI flight or mission blocks make a drone of a craft with a cockpit (the game's snub ships), the pilot the
    alternative;
  - a merge block is the launch sign (a connector docks a drone as often); a missile carries no weapons but its
    warhead; a craft flying itself with an armed warhead and no carrier is a kamikaze drone (Blue Drone MK1,
    DroneS; the game's BumbleMissile and Military_Missile2 are spawned as drones).
- **Readings** (574 roomless grids): prop 314, combat drones 59, containers 50, piloted fliers in a cockpit 41, drop
  pods 34, station platforms 18, kamikaze drones 12, piloted rovers 9, satellites or relays 8, cargo drones 7, open
  fliers 5, work drones 5, other drones 5, powered decor 3, missiles 3, a trailer. Against the game's labels: its
  drones 39 of 40 drones (one a missile); its drop containers 32 of 34 containers; its props 314 of 340 props (25 are
  unpowered cargo set pieces, read as containers).
- **Isolation held:** the full corpus, run after it, is unchanged (no room list, no airlock reading differs; no
  roomless hypothesis outside the trial). Integration is the next step once the verdicts are reviewed.

### Ships with wheels reconsidered: thrust-assisted rovers, wheels off suspensions (2026-10-16)
- **The owner:** some ships with wheels are rovers with thrusters to assist (aft thrusters to climb steep hills
  under load; downward thrust to hold the rover to the ground so it doesn't flip). Wheels without suspension are often
  bumpers, or feet for mechs and robots with legs, or rovers with piston, hinge or rotor suspension.
- **The class** (`roles.wheel_signals`, `class_from`): a design with three or more suspensions is a rover when its
  wheels hold it up (half or more standing at its bottom, at most `CARRY_T` 250 t a suspension: the corpus's rovers
  carry 3 to 150, landing gear 290 up) and its thrust can't lift it at 1 g (along the wheels' up, the better of in air
  and in space), or is small for its wheels (the old rule). Rotor-driven wheels (three or more, no thrust) make a
  rotor rover. Suspensions carrying no wheels keep the old reading.
- **Up for wheels** is the travel axis from the wheels toward the centre of mass: a suspension mounts either way
  round (the Scavenger's wheels sit on their blocks' Forward side, set to height +1.3), so the bench takes each
  wheel's sign (`S`); the Scavenger now benches (20 m/s in 7.3 s as set).
- **Thrust assist** (`stats._assist`): a wheeled design's thrust in the wheels' frame, forward push (and what it adds
  to acceleration), braking, downforce (and the share of weight it adds on the tyres), lift (its share of the weight:
  it can fly at 100 %), lateral. The wheel bench runs it too: an "assisted" run with the forward push and downforce at
  full. The Brahmin MHDC-1: forward 1,152 kN (+8.7 m/s2), lift 129 % (it can fly); 100 m/s in 8.9 s assisted, 13.1 s
  on its wheels alone at the maximum.
- **Wheels by mount** (stats, the roomless pass): suspension; rotor (driven wheels); hinge, piston (legs, or a
  suspension of their own); fixed (bumpers, skids). The bench drives suspension wheels only. DroneS 1GG_1 has a fixed
  wheel; the Chiron's 71 wheels are on rotors.

### Blueprints with mods: loaded, rendered with their real models, read roughly (the owner, 2026-10-29)
- **The owner:** load blueprints with mods, especially modded blocks, and render them by their real model assets,
  with SE Offline and the generator supporting mods where it matters. First pass: load and render; analysis may
  understand modded blocks roughly, with a fallback and an "unknown" category for blocks that do something new
  (identifying them in the viewer deferred). Test with mods that work today (memory: recently updated, popular in
  the last three months, recent comments), including Defense Shields.
- **SE Offline:** `dump-models --mod ... --mod-only` dumps modded blocks' real models (the game, once a mod loads,
  points its definitions' model paths into the mod's folder: `MyDefinitionManager.ProcessContentFilePath`); each
  block names its mod's folder, where its textures resolve first. A failed model is listed, the rest kept.
  `check-bp --mod` checks a modded blueprint against its mods (the Vanguard: 105 problems without, none with).
- **`generator/mods.py`:**
  - a mod's folder: Steam's Workshop folder, else a kept copy in `build/mods/` (Steam may clean up downloads that
    aren't subscribed);
  - a Workshop item's required items (its page's dependencies), cached;
  - `python -m generator mods fetch <id>`: a blueprint and its required mods, downloaded without subscribing, kept;
    the blueprint as source `modded:<id>` with `mods.json` beside it naming its mods;
  - `mods.library(mod)` (`python -m generator mods show <id>`): the mod's blocks as the game loads them (SE Offline
    `dump-blocks-ext --mod`: mass, ports, dummies, stats) and their library entries: a family from the block's game
    type (`catalogue.suggest`), WeaponCore weapons read from the mod's part definitions (`weaponcore_parts`: a weapon
    with an azimuth part is a turret, else a fixed gun), and **"unknown (modded)"** for a block whose type says
    little (an upgrade module, a terminal block, a plain cube ...) when its mod carries scripts, or a type no vanilla
    block has. Cached by the mod's files.
- **The model** applies a blueprint's mods for that blueprint only: full definitions and library entries; the report
  lists the mods, the modded kinds by family and the unknown kinds. The walk reads modded blocks too.
- **Rendering:** each mod's models packed once (`meshpack.mod_models`, cached in `build/generator/cache/mod-models/`
  by the mod's files); a scene loads its blueprint's mods (definitions to place blocks by, model packs registered
  for `/api/meshes`, their material ids named `<mod>:<i>`); a mod's own textures are named `mod:<id>/<path>` and read
  from its folder by `/api/texture`.
- **Test set:**
  - Imperial I-class Star Destroyer (3569946255): Star Wars Weapon Pack (Vanilla+), Armored Hangar Doors. 99,334
    blocks, 122 modded (8 kinds): turrets 73, hangar doors 49. Drawn with the mods' models; analysed (7 decks,
    5 sections).
  - Dreadnought Class Vanguard (3107697671): Star Blazers Yamato Weapons (WeaponCore), Reactors, Thrusters,
    WeaponCore 3.0, Defense Shields v2.2(8). All 218 block kinds drawn as models, none as boxes; 47 fixed guns and
    45 turrets (WeaponCore); the shield controllers, emitters and enhancers unknown, as designed.
  - The mods' recent comments weren't checked: steamcommunity.com rate-limited the page reader. Update dates and
    subscriber counts were (the plan's mod scan: 1,559 trending and Star Wars blueprints, 387 needing mods).
- **Not yet:** identifying unknown kinds in the viewer (deferred); generating with modded blocks (the blueprint
  writer's tables); a mod's custom textures applied outside its models' materials (the Star Wars pack's emissive
  textures).

### Built: hulls sketched from drawings, the Action VI's first shell (the owner, 2026-11-05)
The owner chose "a sketched shell" as the way in for the Action VI and the Lormar (`Action-VI-Freighter-generator-brief.md`,
`Lormar-Refinery-Station-generator-brief.md`): a hull outline as the source, which the generator fills.
- **`generator/sketch.py`** (`python -m generator sketch SPEC OUT`): a spec names orthographic views of a ship (boxes in
  images, the hull's colours); the hull is their visual hull at the armour fitter's resolution (8 samples a cell), its
  skin armoured with the skin stage's shape set (each cell the piece filling it best, plain pieces preferred where a
  corner or tip fits almost as well, so pixel steps don't come out as teeth; buried cells left empty for the rooms).
- **The Action VI** (`designs/action-vi/shell.json`, from the deckplan's exterior views; the drawings stay in
  `build/sources/`, never committed): 50 x 13 x 9 cells, 2,392 armour blocks, check-bp clean; the gap under the
  handle is open. Installed as `local:Action VI (sketch)`.
- **Known limits:** three flat views give every station the front view's cross-section, so it's boxier than the
  drawing; the deck plans' outlines (per deck) aren't used yet; no interior.
- **Sketch 2 (2026-11-05), after the owner's review** (profile "D", block choice and orientation "F"; wanted smooth
  sides with sharp, consistent, aligned edges; the aft wings as armour plates on rotor-mounted sub-grids; the
  thrusters armoured round by the hull):
  - **Snapped profiles:** the drawings are read as profile curves (top, keel, the handle gap's edges, the plan's
    half-width; the front view's half-width by height). A dynamic programme snaps each to straight runs of 0, 1:2,
    1:1 or 2:1 with breaks on cell edges, charging for steps and changes of slope. Pieces take their plainest
    equivalent pose.
  - **Limits:** the spine over the handle's gap held to the deckplan's tube (3 cells).
  - **Parts** may be protected: the hull grows a cell round them, open on the face they point out of.
  - **Wings:** plates on large rotors at a hub, both sides, as sub-grids. The large stator's head sits 1.23 m
    against its Up from its box centre (measured on the corpus), so the stator points inward.
  - **Engines:** four sci-fi ion thrusters upright in the stern (no current Star Wars thruster fits).
  - `local:Action VI (sketch 2)`: 3 grids, 1,900 blocks, check-bp clean.
  - **Viewer bug found:** armour cubes posed Forward/Left (any pose but the usual one) were drawn as nothing.
    `sketch.py` writes plain poses now, but a blueprint with such poses would show holes. To fix in the viewer's
    armour tiling.
  - **Still off:** the front view's 1:2 chamfers apply over the whole length, so where they meet the bow's rising
    1:2 wedge the edges come out stepped (the real wedge is one broad face); the gear housings under the keel are
    boxes; the stern ends in a flat box face. Next: cross-sections by section (bow, fore block, waist, aft block,
    stern), so each part has its own chamfers.
- **Sketch 2, round 2 (2026-11-05, the owner's notes):**
  - **Wings:** flat armour panels only, shaped in 2D from the panels' meshes (`panel_poses`: thin axis, the face
    they lie on, outline). Every panel lies on its cell's face toward the rotor, so the wing is thin from the
    front and rear and its flat face meets the rotor head.
  - **Bulk containers:** four (Economy2), two rows lengthwise under the handle: a cell between the rows, two
    between the containers of a row, tops open to the gap.
  - **Cross-sections by section** (`sections`: the front view, its keel chamfers only, none, or a drawn section).
    Bow, fore block, waist and aft block take the keel chamfers only, so the bow's rising wedge and the aft block's
    falling top are each one broad face. The stern takes a drawn section round the engines.
  - check-bp clean; 3 grids, 1,736 blocks.
  - **Still to do:** the stern is a box round the engines (no taper yet); windows between the containers and the
    ribs; the gear housings under the keel; the cargo lift, its airlock, and the forward gear.
- **Sketch 2, round 3 (2026-11-05, the owner's notes):**
  - **Wings on small-grid heads:** the large stator sits in the hull's outer cell, its Up outward. Its body and head
    take its box's -Up cell; a small head sits 0.42 m along Up from there, measured on the corpus (1122302152).
    The first wings had it reversed. On the head is a small-armour plate a cell thick, snapped like the hull,
    with two triangular colourable solar panels (Decorative Pack 3; two-sided, so either way) where the plate backs
    their whole footprint, and a small decoy over the hub where the rotor bolts through the wing.
  - **Half a block wider:** `widen` 0.5, so the outer skin is half blocks and the interior two cells wider. Where a
    slope crosses the half-block side (no piece is half-thick and sloped), the cell takes the full slope its
    neighbours have (a fallback fit), so sloped edges stay straight with a half-block lip instead of tips.
  - **Ribs:** half blocks down both sides every two cells, z 17-29, round the bulk containers (the deckplan's ribs
    are 1.6 cells apart, 16.8-28). The containers' sides are open between them; no arch over the top, so the gap
    under the handle stays open.
  - **Engines freed:** the owner wanted the reference honoured, not the thrusters boxed in. The hull ends at z 46
    (an `empty` section aft); the four thrusters stand free behind it as the deckplan's nacelles, in its engine band
    (y 5-10), the V between the pairs open.
  - **Fitter:** every light piece is allowed now (the 17-shape list lacked the half-slopes).
  - check-bp clean; 3 grids, 3,756 blocks; DLC Decorative Pack 3, Economy2, Sparks of the Future.
  - **Still to do:** the nose (rows of corner pieces where its plan taper meets its rising slope); the gear housings
    under the keel; windows between the containers and the ribs; the cargo lift with its airlock; the forward gear.

### Viewer: armour seen through, Save as, Workshop subscriptions (the owner, 2026-11-05)
- **Fixed: armour in unusual poses drawn see-through.**
  - The cause: the game normalises an armour block's pose to its topology's unique one when it loads it
    (`MySlimBlock.Init`, `GetTopologyUniqueOrientation`), and draws and hides its tiles in that pose. The armour
    table's tiles are drawn in the unique pose, but their hiding normals were taken in the pose as saved.
  - The effect: a cube saved Forward/Left had its outer faces hidden as if they faced a neighbour. 22 block types
    were affected (cubes, half blocks, slopes, inverted corners).
  - The fix: `armor.unique_pose` gives each block the pose whose hiding normals are its drawn ones, as the game
    does. Every pose of every armour block is now consistent.
  - Separate and already there: `armor.check()` reports 3 pattern-offset mismatches; not looked into.
- **Save as ... and Download .sbc** (the generator bar and build mode): the blueprint in view (the source, a
  generation, a live step, a working copy: `currentSrc`).
  - Saved to the game's local blueprints under a name: the Id renamed (the DisplayName is the author's and stays),
    the game's cached bp.sbcB5 removed, the thumbnail carried; asks before replacing (`/api/save`).
  - Or downloaded (`/api/blueprint-file`).
- **Workshop subscriptions in the source list:** every Workshop item on this machine holding a blueprint, not only
  the surveyed corpus, named by its blueprint Id. `corpus:<id>` now also reads a binary-only bp.sbcB5. The CR90
  (3686217395) loads from the list.

### Action VI sketch 3: brown isn't hull, AQD armour, engine walls, solar wings (the owner, 2026-11-05)
The owner's corrections, marked on the deckplan's side view. Sketch 2 (`local:Action VI (sketch 2)`, hand-edited by the
owner) is untouched; sketch 3 is `designs/action-vi/sketch3.json`, installed as `local:Action VI (sketch 3)`.
- **Orange is hull, brown is functional or greeble** (exterior views; not the deck plans): `hull_colours` for the side
  and front views; the plan's outline still reads every colour. The containers, the cylinder under the aft hull,
  the engines and the roof greebles are no longer hull.
  - The ribs between the containers (thin orange tabs) are dropped from the side view's gap (`side_open`), so the
    gap's lower edge doesn't notch; the ribs come from the spec as before.
  - Behind the wing the side view shows the wing, not the hull: the keel there is the owner's drawn line
    (`keel_line`, the cyan mark).
- **The AQD armour the CR90 uses** (Armor Expansion, Workshop 1939935505; spec `mods`):
  - `sketch._mod_armour` measures a mod's armour from its meshes like the game's set (winding numbers on the
    lattice; thin plates and open meshes left out); heavy twins are dropped by mass (the mod has no family).
  - `snap(shallow=True)`: the roof, keel and gap may run at 1:3, 1:4 and 1:5, starting and ending on a cell edge
    (whole pieces). The aft roof is now one 1:3 run and one 1:5 run instead of steps.
  - `Pieces`: AQD's single-cell pieces join the per-cell fit; its 3-, 4- and 5-cell slopes are laid over runs of
    cells where they fit better than single pieces (`_multi`, best first, never overlapping).
  - No lips: a piece's volume outside the outline weighs `lip_weight` (2) against volume missing; the full-slope
    fallback on the half-block sides (sketch 2's teeth and overhangs) is off with mods. Pieces standing more than a
    tenth of a cell out of the outline: sketch 2 62, sketch 3 0.
  - Open: no piece in either set is a half-thick slope, so where a sloped roof or keel meets the half-block sides
    the nearest pieces leave small notches (best 4-8% of a cell off). A question for the owner.
- **Engines a cell lower, not turned; armour round them** (the green mark): `plates`, side-plane outlines filling a
  band of x. Thin walls flush with the hull's side (x 3.5-4.0, both sides): the upper fairing and its aft spike over
  the upper engines, the notch showing the lower ones, the lower fin to its point; a bar under the exhaust at the
  stern. Mapped from the drawing's engines (z 43.8-48.4, y 5.0-10.6) onto the placed ones (z 46-50, y 4-10).
- **Wings of solar panels** (the yellow mark): smaller, made of the colourable solar panels (full ones as filler,
  the triangular ones along edges at their 1:2 diagonal), small armour only for the 45-degree aft edge they can't
  make, a decoy in place of the armour block at the aft tip.
  - `outline_cells`: the outline in small cells from the hub (u aft, v down), laid out in panel units so panels fit
    exactly on a 5-cell lattice; mirrored for the port head, whose X runs the other way. 12 panels and 109 armour
    blocks a wing (a first fit to the snapped drawing: 8 and 279).
- **The hull cut back behind the wings** (`_clear_wing`, the owner's sketch 2 fix by hand): pieces in the plate's
  footprint and a cell round it that reach past the plate's inner face are refitted inside it or removed. On sketch
  2's spec it removes 16 of the owner's 20 (the other 4 lie two cells ahead of the wing). In sketch 3 nothing
  crosses: the armour behind the wings stops at 10.00 m, the plates start at 10.67 m (sebp's box check reports
  cell-box overlaps with the half blocks; their geometry is clear).
- **Two large hydrogen tanks** in the brown under the aft hull (the deckplan's force cylinder airlock has no game
  equivalent; fuel carried as cargo, no hydrogen engines).
- check-bp with the mod: 3 grids, 2,369 blocks, no problems. The world needs the AQD mod (the CR90's).
- **Second round (the owner's answers, same day):**
  - The half-block widening only over the containers (the ribbed section, z 17-30): `widen` takes points along the
    length, added to the plan before it's snapped, so it eases back to the drawing's width in one half-slope cell
    each end. Notches stay where no slope exists.
  - Thin ribs (`rib_slabs`): AQD half slabs on the half cell nearest each rib the deckplan draws (4 of its 6; the
    two over the gap between the container rows fall where the sides are closed), half a cell deep inside the
    side's skin, wrapped across the top half a cell high (a gap under the handle); no piece is an eighth of a cell,
    so the side rib runs on up through the top cell as a post. The containers' sides past the ribbed zone and over
    the gap between the rows are covered with half blocks, the gap's top too.
  - The corridor between the containers: its airtight ceiling in the top cell, offset half troffer lights
    (`LargeBlockHalfTrofferLightInv` upside down: its body in the lower half, in line with the top ribs) at the
    ribs, half blocks between.
  - The engine walls against the thrusters (x 2.5-3.0, no gap; the owner: move the armour, don't fill the void).
  - The wing's stator outside a full-block side (in the cell beyond the hull when its outermost cell is full).
  - Wing panels all face out (Forward along the rotor's axis): the ones facing the head (Forward Down) sat in the
    other half of their cell in game, the wrong offset beside their neighbours (the owner's screenshot); the
    mirror image comes from the other triangle (Corner / CornerInverted).
  - Colours and skins from the owner's reference render (`paint`; `sebp` now writes SkinSubtypeId): weathered
    off-white (Dust), dark navy (Battered) on the keel and lower sides, the nose, the aft block's lower half and its
    face over the gap, the engine walls and the wings' panels; gunmetal (Weldless) on the spine.
  - check-bp with the mod: 3 grids, 2,010 blocks, no problems; no piece more than a tenth of a cell out of the
    outline; the armour behind the wings at 10.00 m, the plates at 10.67 m.

### Lormar sketch 1 at 1:8: a hull turned on a lathe (the owner, 2026-11-05)
- **Sources.** Wookieepedia's one image, `Lormar-class_Refinery_Station.jpg` (the static image host serves it; kept
  in `build/sources/lormar/`, never committed): a perspective ink drawing, no orthographic views. The archivum mirror
  has only a placeholder for the article; World Anvil's D6 page refuses the fetcher (403), and its search summary
  gives 2,000 m long, crew 5,000, mobile but painfully slow. So 1:8 is 250 m, 100 cells, as the brief assumed.
- **The drawing, not the Google plan** (the Action VI's source order): from the bottom, a pointed spindle, a drum
  with a flared upper rim, a long neck, a thin lens-shaped saucer with a raised hub and a mast, and two long booms
  parallel past the neck with a pod at each end (four docking arms). The Google plan's ring on spokes isn't drawn
  and isn't built. Proportions read by eye along the drawing's tilted axis.
- **`sketch.lathe`** (spec `lathe`): the half silhouette `[[r, y] ...]` revolved round the vertical axis, plus boxes
  (the booms).
  - The plan is a 16-sided outline whose faces run at the slopes pieces make (0, 1:2, 1:1, 2:1), each through cell
    corners: walls come out whole slope pieces. A true circle scattered corners and spikes over every wall.
  - Shallow stretches (the saucer's lens, the drum's top and bottom) are terraces: whole-cell steps with a one-cell
    45-degree bevel. Turned smooth they crossed cells part-way and left pyramids along every ring.
  - `Field`: the occupancy is sparse (whole cells and the crossed cells' samples); a full sample field for a
    115 x 101 x 115 hull is about 700 MB. The multi-cell pass scores in chunks at half precision; the Action VI's
    sketch 3 regenerates identical.
- Installed as `local:Lormar (sketch 1, 1-8)` (a colon isn't allowed in a folder name): 24,108 blocks, check-bp
  with the AQD mod clean. The Muse AI `local:Lormar Refinery Station` is untouched.
- Next: the neck's lattice towers, the spindle's ribs and fins, the dome's windows, hangar mouths in the drum, the
  booms as docking arms; then the rooms.
- **Sketch 2 (the owner's answers):** follow the drawing (no ring; the city in the saucer); proportions first.
  - Re-measured on the enlarged drawing, as fractions of the length: saucer 0.70 across, drum 0.59, the lower
    section 0.33 (sketch 1 had 0.22: too thin), the neck 0.23 (0.18), the arms' tips 0.54 out, the mast a fifth.
  - **Eight docking arms** (the owner): four under the saucer and four on the drum's top, one each way (+-x, +-z),
    none up or down, a pod at each tip (`lathe.arms`). The refineries go in the lower section under the drum.
  - Installed as `local:Lormar (sketch 2, 1-8)`: 27,349 blocks, check-bp clean; sketch 1 kept beside it.
- **Sketch 3a-d, the lower section** (the owner: the drawing's looks 6 or 8 sided with domes on its flat sides,
  maybe spreading onto the next sides; try 8 and 16 sides, with and without domes on 4 sides): `lathe.plan_zones`
  (the plan's sides by height: 4, 8, 16 or round) and `lathe.domes` (spheres). Domes radius 7 on the +-x and +-z
  faces at y 26, their tops meeting the drum. Installed as `local:Lormar (sketch 3a, 8 sides)`, `3b, 8 sides,
  domes`, `3c, 16 sides` (sketch 2's hull) and `3d, 16 sides, domes`: 26,577 to 28,909 blocks, check-bp clean.
  The domes are true spheres and come out faceted (scattered corners, as the round plan did); terraced domes are
  the next step if one is chosen.
- **Chosen (the owner, 2026-11-05): 3c**, the 16-sided lower section without domes, which is `designs/lormar/sketch.json`
  as it stands (16 sides is the lathe's default). 3a, 3b and 3d stay as specs for the record.
- **Sketch 4, hull detail** (`designs/lormar/sketch4.json`, on 3c): the neck a core of radius 9 with four 7 x 7 towers on
  the diagonals (clear of the arms) rising into the saucer; curved webs at the arms' roots (`lathe.webs`: thin radial
  fins with concave edges, under the saucer and from the drum's wall out under the lower arms); pointed pods
  (`pod_tip`); four hangar mouths cut into the drum under the lower arms (`lathe.cuts`: 11 wide, 6 tall, 7 deep).
  Installed as `local:Lormar (sketch 4, 1-8)`: 31,329 blocks, check-bp clean.
  - Not yet: the dome's windows. Window blocks are glass panes in frames, so the fitter can't match them to armour
    shapes by volume; placing them needs a mapping from armour pieces to window pieces (by the glass's plane),
    checked in the viewer.

### Lormar at 1:4, and the interior engine's block-out (the owner, 2026-11-05)
- **1:4 in parallel with 1:8** (the owner: small changes go to 1:8 and are batched to 1:4 now and then). A spec's
  `"scale": k` scales its base's lathe (`sketch.scaled`): heights times k, distances out from the axis times k with
  cell edges kept on edges (the axis runs through a cell's middle, so 1.5 -> 3.5), so the 16-sided plan and the
  boxes stay whole-block. `designs/lormar/1-4.json` extends the 1:8 sketch it tracks: a batch points its base at the
  latest 1:8 sketch, renames it and rebuilds. Its own keys (in 1:4 cells) are the 1:4's detail.
  - Sketch 4 at 1:4: 126,455 blocks, 229 x 201 x 229 cells, 3 min 45 s, check-bp clean. The 1:8 rebuilds
    byte-identical. The lathe's face planes are now made on first use, as float32 (a 1:4 hull's are ~400 MB).
- **The interior engine** (`generator/interior.py`; the owner: SE Generator lays the rooms itself from a programme
  of what goes where, mods included; build mode or hand edits for the nitty-gritty such as the force-field doors).
  The owner's answers:
  - **block-out first:** decks, circulation and empty labelled rooms over the whole station, then furnishing
    section by section;
  - **decks 3 cells apart** by default (a floor and a room 2 cells tall), any section its own pitch;
  - **rooms at real size:** a studio is a studio at 1:8 and 1:4, shares fill each section, fixed counts stay fixed;
    positions (sections, levels, rings) scale with the hull;
  - **hand edits as an overlay** (not built yet): adds and removes by cell, replayed after every rebuild; in-game
    edits imported by diffing the saved blueprint; an edit a rebuild contradicts is reported.
- **The programme** is a spec's `interior` (a file: `designs/lormar/interior.json`): kinds (colour, size in metres,
  "rim", minimum cells) and sections by height and distance from the axis, each with a walking level, pitch, core,
  cross corridors, square ring corridors (or "auto": two rooms' depth apart), room width and depth, rooms by share
  (or a count a quadrant), per-deck room lists; use "corridor" (an arm) or "void". A 1:4 spec overrides sections
  with `interior_merge`.
- **How a deck is laid:** the plan is the cells inside at the walking row; corridors (the core, the cross, the
  rings); the rest in quadrants, mirrored four ways (the hull is mirror-symmetric). Each region's cells against a
  corridor are its wall; behind it, each straight frontage run owns a band as deep as the section's rooms (the
  longest first, so a corner goes whole to one band) and the band is cut across every room width, so walls run
  straight back from the corridor; the rest joins the nearest band. Kinds by share of area, "rim" kinds on the
  rooms against the hull. Floors under every inside cell of a floor row, coloured by what stands on them; walls to
  the next floor or the hull; a door per room at its frontage's middle, named for it; one ladder column up the
  axis. A corridor ending at the hull opens with a door into a recess beyond when the recess is one of the hull's
  cuts and has floor under the door (the hangar mouths). A region no corridor reaches is left empty and warned.
- **Review:** the layout report (`build/generator/sketch/interior/<name>.json`: rooms by section and deck, dead
  space, warnings) and the deck plans (`<name> plans.png`: every deck from above, coloured by kind).
- **Sketch 5** (`designs/lormar/sketch5.json`, 1:8): sketch 4's hull with the block-out. The hangar mouths and the
  neck's towers moved onto cell edges (sketch 4 cut them through cells' middles: two-block back walls and towers
  walled off from the core). 64,903 blocks (28,645 hull, 36,258 interior: 620 doors, 73 ladders), check-bp clean.
  - Lower section: 4 refinery-hall decks, pitch 6 (a refinery stands 4 tall). Drum: 7 decks, aligned so level 41
    is the hangar floor; customs, hangar crew and cargo bays round the hangars, cargo, vault, workshops and security
    above and below; 12 hangar doors (each mouth's back and both sides from the ring). Neck: 5 decks, pitch 4
    (large reactors are 3 tall), power and battery banks. Saucer: one city deck (studios to luxury homes on the rim,
    restaurants, stores, a lounge, clinic, restrooms, city offices, a 3-wide promenade ring). Hub: farm and galley
    under the dome, the bridge and comms on top.
  - At 1:8 the docking arms are solid (3 cells across) and the saucer holds one deck: both open up at 1:4.
- **Sketch 5 at 1:4** (`1-4.json` now tracks sketch 5; the neck and the arms' levels set to 109 and 141, where the
  arms are hollow): 467,224 blocks (125,567 hull, 341,657 interior: 5,388 doors), 168 MB, 4 min. Studios 188,
  apartments 172, family homes 136, luxury homes 52 over 3 city decks; 14 drum decks; 8 refinery-hall decks.
  Floors are most of it: at five times the corpus's largest blueprint (110,499), it isn't installed until the owner
  picks how to slim it. A docking arm's corridor section takes one level (pitch 99).
- Next: the edit overlay; furnishing section by section (kits, mods); lights and vents; airtightness and the
  customs route; lifts for the core at 1:4.

### Lormar sketch 6: the owner's corrections, vertical circulation and elevators (2026-11-06)
- **The owner on sketch 5:** no towers on the neck (unwelcome); 3c's neck a cell or two wider instead, the 1:8 and
  1:4 keeping its proportion; the saucer at 1:8 a couple of cells thicker; no ladder the station's whole height:
  stairs in most places, ladders in some; main hallways 2 to 3 cells wide; 3 x 3 elevator platforms on pistons,
  sunk in the floor at their lowest stop, several to a section, each next one in the next corner of the grid,
  the top stop of one the bottom stop of the next, not everywhere; the platform a DLC floor block; buttons at every
  floor and on the platform, triggering timers that send the elevator to a floor; event controllers for the doors.
  - Asked about stacking: the owner warned that stacked pistons and chained subgrids go unstable and that "share
    inertia tensor" may help. The game's code (`MySharedTensorsGroups`, `MyGridShape.RecomputeSharedTensorIfNeeded`):
    the setting links the block's grid and its top grid with no direction; every grid in a linked group takes its
    own mass with the others' inertia tensors added at a tenth of their mass. Only rotation changes, so a piston
    isn't slowed and a light platform sharing the station's inertia stops wobbling; a rotor or hinge sharing a heavy
    grid turns sluggishly (the wiki's warning). It needs the world's experimental "Share inertia tensor" setting
    (else cleared on load). Players report trouble past about five sharing pistons. **The owner chose short
    stacks (at most 4), every piston sharing.**
- **Sketch 6** (`designs/lormar/sketch6.json`, on sketch 4 without its towers): neck radius 14 (3c's 12 plus 2), the
  saucer's rim 4 tall and its top raised 2 (the mast shortened to keep 100 cells), hangar cuts on cell edges. The
  programme: cross corridors 3 wide, rings 2 (`ring_width`), the saucer's promenade ring 3; the saucer 2 decks
  (75, 78, the farm and galley on the upper), the hub one (the bridge and comms).
- **`generator/circulation.py`:**
  - Stairwells beside the cross corridor, mirrored four ways: two lanes of straight 45-degree flights
    (`LargeStairsSolid`, measured from the game's mesh: it climbs toward its Backward face) taking turns, walled
    round and open to the corridor at both ends, from a section's lowest deck to the section above's; sections
    alternate between the x and z corridors so stairwells never meet. Fallbacks in order: stairs within the
    section and a ladder up into the next; ladders.
  - Elevators in a plaza at the corridors' crossing (15 x 15), the shaft at (+-5, +-5) walled round with a door and
    a call panel at every stop; each takes the next corner. A stack of up to 4 `LargePistonBase`, every one sharing
    inertia, a Fieldwork `LargeBlockFloorSlab` (3 x 3) on top; in a walled 1 x 1 pit under the lowest stop (2 cells
    a piston and one), the slab the stop's floor at rest (each retracted piston lifts its top 0.157 m: the stack
    rests a cell low and the stop is its first position).
  - **The controls, from the game's code:** a piston's `SetAndMove (position, speed)` sets the limit on its side
    and the speed (`MyPistonBase.RequestMoveToPosition`): every piston given the same position moves in step to
    exactly there. A "To Level L" timer closes the other stops' doors, turns the other stops' arrival controllers
    off and its own on, and sends the pistons. Arrival: the piston's position as the game measures it between its
    current limits (`NormalizedPosition`) reaches 1 going up and 0 going down, and Event Controllers act only on a
    crossing (`MyEventControllerGenericEvent.RaiseEvent`), so each stop has two (piston position, event 5, at 1 and
    at-or-below 0) opening its door; only the called stop's are on, so a passed floor's door stays shut. Call panels
    (`ButtonPanelLarge`, one button) and a platform panel (a button a stop: at most 4 stops an elevator). Timers
    and controllers stand in the pit's walls.
- 1:8 result: 68,372 blocks, 16 grids (6 elevators, 15 pistons), check-bp clean (all 15 mechanical links and 230
  toolbar and event references resolve; DLC Fieldwork and Prosperity). Stairs in the drum and the saucer, ladders
  in the lower section and the neck (the 1:8's plaza leaves no room) and the hops between sections. The lower
  section's first elevator has no room for its pit (the spindle under it). Not tested in game.
- 1:4 batched (`1-4.json` now tracks sketch 6): 496,226 blocks (122,475 hull, 373,751 interior), 43 grids (14
  elevators, 42 pistons), 3 min 50 s, check-bp clean (42 mechanical links, 605 toolbar and event references). At
  1:4 every section fits stairwells (no ladders): lower section 8 decks, drum 14, neck 9, saucer 5, hub 1. Each
  hangar's back wall takes a door for every corridor lane that reaches it (28 at 1:4: the cross corridor's 3 and
  the rings' 2 and 2).

### Lormar sketch 7: the city as one street level with buildings (the owner, 2026-11-06)
- **The owner:** the city a single deck at every scale, the space above it filled with buildings that scale in
  size and number; each building a ground-floor entrance, internal levels with short stairs or ladders, landings
  or balconies on upper levels, a railed rooftop at least 2 cells under the saucer's top. Exceptions: the way up
  to the command tower over the saucer, as an administration building joining the ground floor to the tower.
  Balconies inset into the buildings; the cells over the streets are for signage, greebles or lighting (a later
  pass).
- **`generator/city.py`** (a section's `use: "city"`): the streets are the deck's corridors open to the ceiling;
  the plots between them cut along their frontage like rooms, the building's width and depth (`buildings`, 1:8
  cells) grown with the scale to the power `size_exponent` (0.5: at 1:4 about 1.4 times wider, twice as many).
  Each building: its walls shared with its neighbours, a door to the street, levels 3 apart, a 45-degree flight up
  each level and onto the roof where a 5-cell run along a wall fits (else a ladder in a corner), inset balconies
  on upper levels (the front wall round the door open with a rail on the street edge: the city is one atmosphere),
  a roof with railings where it drops away (`RailingStraight`/`Corner`/`Double`, turned to the edges they must
  cover as read from their meshes), at least 2 cells clear over the roof; a plot too low stays an open square. The
  administration building (`admin.half`) in the middle of the plaza, doors to the four streets, rising to the
  command tower's floor with no clearance, its stair going on up into the tower (the tower's partition keeps the
  landing free). City sections take no stairwells or elevators of their own; the section below's stairs arrive in
  the plaza. Stairwell walls now stop a row over their top landing (no pillars up into the city).
- 1:8: 64,111 blocks, check-bp clean (DLC DecorativeBlocks2, Fieldwork, Prosperity). 61 buildings, one storey with
  a rooftop where the saucer allows (within about 26 cells of the axis); the rim too low, open squares. The
  administration building 2 levels to the tower.
- 1:4 (`1-4.json` tracks sketch 7): 445,876 blocks (122,475 hull, 323,401 interior), 39 grids, check-bp clean.
  157 buildings: 56 of 2 storeys, 100 of 3, stairs in 124 and ladders in 32; the administration building 4
  levels to the tower. Not yet: rails round the roof hatches; the low rim (open squares) has room for
  single-storey kiosks without a rooftop if the owner wants them.

### Lormar sketch 8: the owner's in-game notes on sketch 7; engineering fitted out (2026-11-06)
- **No power** to try doors and elevators: furnish, engineering first. `generator/fitout.py`: a kind's `fit`
  ([{key, count | fill, stack, props}]) placed where it fits, far from the door first, the cell inside the door kept,
  every free cell still reached from the door and every block beside a free cell. Power banks: large reactors (12
  at 1:8, as fit; uranium by hand); battery banks: large batteries stacked floor to ceiling, charged (3 MWh each,
  552 at 1:8); life support: oxygen tanks, O2/H2 generators, a vent. Conveyors and lights wait for their passes.
- **2a** the administration stair: its lane against the building's +z wall, climbing +x, so it comes up into the
  tower clear of the tower's cross corridors; there it is walled round with a door from its landing, a walled
  passage through the tower's rooms to its corridor, and an inset wall light (`LargeBlockInsetWallLight`, lit on
  its Forward face by its mesh). Reservations that aren't four-way symmetric are now honoured after the rooms are
  mirrored.
- **2b** an elevator's stack stands on a deck's floor (its base lowered to the floor or hull under it), in a 5 x 5
  machinery room with a maintenance door; its timers and controllers stand on that floor in the room's walls,
  the column above walled round to the lowest stop.
- **2c** corridors walled off from alcoves over their walking row (184 cells at 1:8); shallow regions walled, not
  opened into corridors.
- **2d** as built: a call closes every other stop's door; only the called stop's arrival controllers are on, and
  they fire on the piston reaching its new limit (normalised 1 or 0), so the door opens on arrival only. To be
  confirmed in game now that there is power.
- **2e** `Ladder2/LadderShaft` (a wall block with a ladder, open at its Forward face) in place of plain ladders,
  open toward the walkway.
- 64,885 blocks, check-bp clean.

### Palette and lighting: research and the owner's choices (2026-11-06)
- Research (KDY first, then Star Wars, then real-world): no official KDY palette or logo colours found; Imperial-era
  KDY hulls muted blue-grey ("Imperial grey"), the Republic-era Venator white with red markings. Imperial interiors:
  cold steel, hard angles, thin white wall "luma panels"; red for alerts, emergencies and cell bays; the Death Star
  hangar's floor lights yellow-orange. Real-world landing areas: green pad perimeter, blue taxiway edges, white
  approach lights. In game: neon tubes (`EmissiveBlock/LargeNeonTubes*`, Sparks of the Future, coloured by paint),
  the 3 x 3 LCD (`TextPanel/LargeLCDPanel3x3`, same DLC); no custom-image block, so a logo is LCD text-art.
- **The owner's choices:** exterior Imperial grey (muted blue-grey hull, mid-grey panels, gunmetal machinery) with
  KDY-red accent stripes (docking arms, hangar mouths); exits and emergency lighting all red (Star Wars style); the
  KDY logo from an image the owner gives, converted to coloured LCD text (no mod); next: the palette and lighting
  pass (paint, skins and lights everywhere: interior luma, zone lighting, city neon at perpetual night, hangar guide
  arms), then furnishing the other sections.
- Standing rules from the owner: palettes per zone may differ (engineering, maintenance, bridge, hangars, cargo);
  room colour-coding is an accent (a corner LCD sign over a door), never a whole building; skins with the palettes;
  lighting off-white (warm to cool) by default; the city dark, as at night.
- **The owner's references (2026-11-09):** the KDY logo (a two-tone emblem: a triangle of triangles in a disc, in
  a jagged sunburst), kept in `build/sources/lormar/kdy-logo.png` (not committed); and a KDY orbital-array image,
  pasted only (no file), read for the palette: the hull a weathered mid-to-dark gunmetal grey with near-black
  recesses (darker than a pale "Imperial grey": the image is the authority for the shade), long blue-white light
  strips glowing along the hangar slots, small amber and white specks along the hull, and the KDY logo in red on a
  grey hull panel.
- **`generator/lcdart.py`:** an image as LCD text (the Monospace font's colour characters from U+E100, 3 bits a
  channel; no mod): two-tone images in ink and paper colours (the logo red on hull grey), 170 characters square at
  FontSize 0.1 for a 3 x 3 LCD's 512-pixel screen; `panel_xml` writes the surface as the game saves it
  (ComponentContainer > MyLcdSurfaceComponent > TextPanelContent, read from the corpus); `preview` decodes it back
  to a picture. The logo's placement on the hull comes with the palette pass.
- **2d, found and fixed (the owner's test, 2026-11-09: the doors were automated but inconsistent).** The game's
  code: an Event Controller switched on re-checks its condition against the trigger state it last knew
  (`MyEventControllerGenericEvent.NotifyValuesChanged`) and fires if that changed, but the state isn't updated
  while it's off (`TriggerAction` returns before storing it when the block isn't working). So switching a stop's
  arrival controllers on at the call, with the piston at rest at 0 or 1 from an earlier trip, could open that stop's
  door at once, depending on which way the last trip went. Now a trip is three timers a stop: Call (stops any
  sequence under way, every arrival controller off, the other stops' doors closed, starts Move), Move (after 1.5 s,
  the doors shut first: each piston SetAndMove to the stop, starts Arm), Arm (1 s into the trip, the piston
  mid-travel so the re-check fires nothing: this stop's two controllers on). Groups: Doors not N, Arrivals,
  Sequence. Sketch 8 rebuilt in place (not edited in game since it was installed): 48 timers, 256 references,
  check-bp clean.

### Sketch 9: the warehouse, the palette and lighting, more rooms fitted (2026-11-09)
- **The owner's asks:** the palette pass and more furnishing; the drum's decks that share the hangars' height made
  one large room, the cargo warehouse, reached from the four hangars by secondary inner hangar doors, "like a large
  warehouse with lots of cargo-related greebling"; the warehouse built as a template first and iterated in short
  passes before it goes into the Lormar.
- **Halls** (`interior.py`): a section's `halls` {level: {use, up_to, template, logo}} make one deck rise to a later
  level's floor, the decks between dropped. The drum's hall: levels 41 to 47 (5 rows at 1:8; 11 at 1:4). The hangar
  crew's rooms moved to level 47. Stairwells cross a tall gap with landings inside the stairwell, the section's pitch
  apart (`circulation.landed`), so every flight stays one pitch long; openings only at real decks.
- **`generator/warehouse.py`**, its template `designs/warehouse/warehouse.json` (knobs: aisles, apron, ring aisle,
  docks, yard, racks, lights, floor paint). Pass 1:
  - docks at each hangar mouth the hall's floor reaches: the back wall opened for a row of airtight hangar door
    segments (0.65 of the mouth's width: 7 at 1:8, 15 at 1:4; 3 tall, they fold up into their top cells, grouped
    "Hangar N Inner Door"), a personnel door either side, cargo terminals beside the door, rotating amber beacons
    over it (off), "Access" signs over the personnel doors, a loading zone 6 deep kept clear with a Hazard-skin border;
  - aisles: the cross through the axis (5 wide, hangar to core), a 2-cell apron round all circulation, a ring aisle;
  - a yard of 3 x 3 x 3 cargo containers (working cargo, Large and Large Industrial) packed from the core out, 2 apart;
  - shelving rows outside the ring, back to back with 2-wide aisles, broken every 6, shelves 3 high with their open
    side to the aisle; 30% pallet stacks (freight, crates, barrels, bins) 2 high;
  - ceiling lights every 4 cells (cool white); every free cell checked reachable from the docks (all are).
  - At 1:8: 20 containers, 549 shelves, 130 pallet stacks, 93 lights.
- **The template build**, `designs/warehouse/template.json`: the Lormar's drum alone (its profile, hangar cuts and the
  drum section of the same programme, `interior_only`), so a template pass is exactly what the Lormar gets.
  "Warehouse (template 1)": 33,943 blocks, check-bp clean.
- **The KDY logo**: `lcdart` text-art on a 3 x 3 LCD on each hangar's back wall over the inner door, the screen out
  toward the mouth (logo red on hull grey). Found: the surface's `Alignment` is an int (2 centred), not "CENTER";
  the string made the whole blueprint fail to deserialize.
- **The palette** (`interior.json` "palette": default and per section; floor, corridor, wall, light, exit,
  maintenance; city buildings): floors dark, walls light steel grey, both on the sci-fi skin; the lower section
  battered and concrete with warm light; the neck (engineering) orange light; the hub (bridge) dark blue-grey, cool
  light; the city's street dark concrete, its lights dim and 8 apart, buildings in four dark greys with a glowing
  (neon skin) lintel in the kind's colour over each door. Room kinds' colours only on each door's lintel. Red exit
  lights over every stairwell opening; elevator machinery rooms dim blue.
- **The hull** (sketch 9's "paint"; zones by radius and by hangar cut, `sketch._cut_part`; scaled with the hull):
  gunmetal (82, 86, 92) on the sci-fi skin, the neck in shadow, the hangar linings near black, their ceilings
  glowing blue-white (the orbital array's light strips), KDY red round the mouths and on the docking arms' pods.
- **Fit-out**: wall-backed blocks (mounting on Forward, not Backward: desks, lockers, consoles) go against a wall,
  back to it. Fitted: refineries in the refinery halls, small cargo in the cargo bays and vaults, desks, terminals and
  consoles in customs, desks, weapon racks and lockers in security, assemblers and lockers in workshops, beds in the
  hangar crew's rooms, the captain's desk, consoles and control seats on the bridge, server racks in comms.
- Sketch 9 (1:8): 64,120 blocks, 255 references, check-bp clean.

### Sketch 10 and warehouse pass 2 (2026-11-09)
- **The owner's test of sketch 9:** the blue sci-fi glow on the hangar ceilings unwanted (now near black like the
  linings); the logo panel ran into the hangar's ceiling (it was centred on every back-wall row over the door, and
  the hull is thicker above the cut: now only rows open on the hangar side count) and showed turned a quarter
  anticlockwise (the picture is now turned a quarter clockwise first, `lcdart.text(turn=)`).
- **The owner's choices for pass 2:** mezzanine catwalks; overhead gantries; a control room hanging from the
  ceiling's middle, windows on all four sides angled downward, reached by catwalk bridges from the stairwells'
  landings and a hatch from the deck above; no elevators in the hangar and cargo levels; the hall's stairwells in
  its corners, the decks above and below taking their entrances; containers in tight clusters so their conveyor
  ports join (no mess of conveyors later); the middle clear for ships to land; beacons spinning while their door is
  open; exterior lights next, after the owner's test. The 1:8 control room 2 tall with 2 cells clear under it.
- **Circulation** (`circulation.py`): a hall breaks its section's chain (`chains`): the core's stairs and elevators
  serve the runs below and above it; an elevator whose pit or shaft would reach into a hall's rows is not built
  (`hall_rows`; the drum above the hall has none now: a pit from 50 needs 5 rows). The hall's own stairwells: the
  scissor stair (now `lay_stairs`, any inner-rim offset) placed as far into the corners as it fits on every row from
  the deck below to the deck above, landings every pitch in between, open at both ends at the landings too (onto the
  mezzanine). Their doors on the decks above and below are reached by spur corridors (`interior.fill`: the shortest
  way to a corridor, found for one quadrant and mirrored, before the rooms are cut).
- **`warehouse.py` pass 2:**
  - a landing pad in the middle (the control room's half size + 3), its edge striped;
  - the yard: Large and Large Industrial containers on a 3-cell lattice from the cross's edge, a band two deep round
    the pad: in each quadrant one L of containers face to face (ports at their faces' middles meet; the Industrial
    ones have none top and bottom);
  - the mezzanine at each landing: a catwalk band 3 cells from every wall and round the stairwells (railings picked
    from the meshes as in the city), shelves 2 high on its wall side, lights along it; racks under it 2 high;
  - the control room at the top landing: half size 3 (5 where the hall is 8+ tall), its floor ring of sloped windows
    (`Window1x1Slope` Forward inward: the pane from the inner bottom edge to the outer top edge faces down and out),
    a row of vertical windows over it, armour above and at the corners, a door on each side, four desks at the
    windows, a light; bridges along the axes from the mezzanine to its doors (1 wide, 3 where the hall is tall); a
    ladder shaft from it up through the ceiling into the deck above (kept free there);
  - gantries: beam blocks (Heavy Industry, along their Forward axis) on the top row every 8 cells, clear of
    walkways, lights and the room;
  - beacons on the hangar side of the back wall over the inner door; an event controller per door on its middle
    segment (EventDoorOpened, id 9: slot 0 as the door is told to open, beacons on; slot 1 as it's told to close,
    beacons off), group "Hangar N Beacons".
  - At 1:8: 48 containers, 756 shelves, 140 pallet stacks, 740 catwalks, 152 beams, 110 lights, none unreachable.
- "Warehouse (template 2)" (34,538 blocks) and "Lormar (sketch 10, 1-8)" (65,575 blocks), check-bp clean.

### Sketch 11 and warehouse pass 3 (2026-11-09)
- **The owner's review of sketch 10 (in the viewer):**
  - **The logo panels.** The viewer showed the 3 x 3 panel's default picture with its arrows pointing sideways
    (in game they point to the screen's top). The game's code: the panel has four screen areas (ScreenArea,
    ScreenArea90, ...), the surface's SelectedRotationIndex picking one, so the screen's top is the model's, not
    the block's Up. The panels now stand turned on the wall, Up chosen so that the model's -X (the arrows' way)
    points up, and the picture is no longer turned (`LOGO_TURN` 0). The viewer shows the default picture only
    (no LCD text); whether its arrows now point up tells whether it follows the panel's orientation.
  - **The mezzanine.** A catwalk's grating is at the bottom of its cell (its mesh), so the old mezzanine was half a
    cell under the stairwells' landings and its shelves stood a cell over the grating. Now half armour blocks in
    the top half of the cell under each landing (`LargeHalfArmorBlock` Up/Forward, its mesh), level with the
    landings, railings on the open edges (picked from the meshes), shelves standing on the half blocks at the wall.
  - **The bridges and the control room** a cell up: catwalks in the landing's row (their grating level with the
    half blocks' tops). The room's floor is light armour panels lying in the bottom of that row (Left/Forward, their
    mesh): 3 cells clear under it at 1:8. Its sides straight: sloped windows facing down and out round the floor,
    upright windows over them; its corners from the meshes: every 1 x 1 window in every pose scored against a cone
    from the inner bottom corner (domed: `BridgeWindow1x1FaceInverted`, Warfare 2) and a quarter cylinder (rounded:
    `WindowRound`); doors on the four sides, desks and the hatch where no panel goes.
  - **The containers** were 12 a cluster (pass 2's band two deep), more than wanted: now one L of five a quadrant,
    still face to face (20 at 1:8, as in sketch 9, now connected).
- Dead pockets (a shelving row's break boxed in against the wall) are filled with pallets: every free cell reached.
- "Warehouse (template 3)" 34,900 blocks, "Lormar (sketch 11, 1-8)" 65,937 blocks, check-bp clean.

### Sketch 12 and warehouse pass 4 (2026-11-10)
- **The owner's review of template 3:** the turned logo panel confirmed (the viewer follows a panel's orientation:
  its green default picture's arrows point to the screen's top, as in game). The space the halved containers freed
  had filled with shelves and pallets (pass 3 drew the ring aisle in by the yard's depth): the yard's band keeps two
  containers' depth (`zone_depth`), open where there's no container. Crates, freight, barrels and bins never stacked
  and never in a line of shelves: one high at the dead ends of the aisles between rows (against the wall) and in
  dead pockets; shelving rows only shelves, at most 3 high on the floor. The mezzanine's shelves in short groups
  (3 cells every 10 along the wall), not the whole wall.
- **The control room:** its floor light armour panels lying in the top of the cell under the landing's row
  (Forward/Left, their mesh), level with the bridges, so desks, doors and the hatch stand on them (the owner's
  marked "floorless" spots). The louvred vertical windows ("shutters") replaced: the upper ring is bridge sloped
  windows (`BridgeWindow1x1Slope`, Warfare 2) a cell further out, in the plane of the lower ring's slopes (the room
  a cell wider at the top). Corners: triangles fitted to y = u + w (the slopes' meeting face), from the meshes:
  `Window1x1Inv` below, `BridgeWindow1x1Face` above; a panel caps each lower corner's top where the wider ring
  above leaves it open.
- "Warehouse (template 4)" 34,457 blocks, "Lormar (sketch 12, 1-8)" 65,494 blocks, check-bp clean.
- **Pass 5 (2026-11-10):** the square caps over the lower corners replaced by triangle plates covering only the gap
  (`LargeArmorSlopedSidePanelLight` Backward/Left for the +x, +z corner, an exact fit to the outer half of the
  cell's floor, from the meshes), in the windows' colour. "Warehouse (template 5)" installed for the owner to edit
  in game; the build as installed is kept at `build/generator/sketch/baselines/Warehouse (template 5).sbc` to
  diff the owner's edits against.

### Sketch 13 and warehouse pass 6: chamfered hull edges (2026-11-10)
- **The owner's hand edit of template 5** (saved as "Warehouse (template 5)_1"): the drum's top ring (the edge
  before the neck) rebuilt without teeth. Diffed block by block against the baseline: 936 changes elsewhere were the
  same symmetric blocks saved in an equivalent pose, 65 blocks fell off in the paste (all 56 bridge catwalks, 8
  loose Corner2Tips on the drum's underside, an elevator machinery light hung from an open shaft); the edit itself
  replaced half blocks and AQD split corners at the edge with one plane a plan face: `Slope2Base`/`Tip` on the axis
  faces, `InvCorner2Base`/`Tip` + `Corner2Base`/`Tip` on the 1:2 faces, `SlopedCornerBase`/`SlopedCorner`/
  `SlopedCornerTip` on the 45-degree faces, `SlopeTransition` pieces where an axis face meets a 1:2 face.
- **Measured from the pieces' meshes:** every face's plane drops one row across two units of that face's own
  measure (d = a x + b z, whose lines through cell corners are one unit apart): 2 cells on the axis faces, 1.41 on
  the 45-degree faces, 0.89 on the 1:2 faces, starting from the face's corner line at the narrow end.
- **The cause of the teeth:** the lathe drew a terrace's bevel as a one-cell 45-degree cone and snapped the 16-sided
  plan to cell corners in every thin slice of it, so the bevel became a staircase the fitter covered with half
  blocks and split corners.
- **The fix (`sketch._chamfers`, lathe knob `chamfer`, default 2; 0 = the old bevels):** sloped profile stretches
  become chamfers between flat rings and upright rows, each chamfer one plane a face (its narrow end's corner line,
  out `chamfer` units), centred where the old bevel was, so edges stay where the profile (the Lormar's reference)
  puts them. A stretch too steep for a chamfer is upright rows with a flat ring half way. The fitter then picks the
  owner's pieces unaided (the axis faces line up with the owner's; the diagonal faces sit half a cell further in,
  which the owner accepted: it only has to look good).
- **Sphere tests** (a lathe sphere, radius 16, all slopes on a 16-sided plan): the old bevels are covered in
  pyramids; chamfer 2 (vanilla) and 3 (the AQD 3:1 slopes) are clean bands everywhere; chamfer 1 (45 degrees) puts
  pyramids on every 1:2 face (no piece makes that plane): a 16-sided plan takes chamfers of 2 or 3 only.
- **Bridges:** a catwalk mounts by its bottom (and thin strips at its sides and ends): the bridge catwalks touching
  the mezzanine or the control room stand on a half block, so the bridges are fixed to the grid.
- Known: the chamfers trim the edge cells of the decks under the sloped top and bottom, and four more workshops
  there can't fit their furniture (warnings, as before for other small rooms).
- "Warehouse (template 6)" 34,587 blocks, "Lormar (sketch 13, 1-8)" 66,475 blocks, check-bp clean.

### Sketch 14 and warehouse template 7: even rings, no overhangs (2026-11-10)
- **The owner's review of sketch 13:** the 1:2 chamfers stood past the top saucer's rim and under the drum saucer's
  lip (overhangs), where the chamfer met an upright rim directly. Cause: the chamfer's lines were laid from its
  narrow end with one rounding, the rim's with another, and each face family's chamfer is a different radial width
  (2 cells on the axis faces, 0.89 on the 1:2 faces), so on some faces its wide edge passed the rim.
- **The owner's rule:** the hull symmetric about x, z and the diagonals (radial symmetry about y); the reference
  places the edges, but a ring's 16 faces should be roughly congruent. Greebles and furnishings are exempt.
- **One ring function (`sketch._ring`)** for walls and chamfers: each face family's corner line picked near the
  radius so the octant's face lengths come out nearly equal (e.g. radius 31: 17 / 11.2 / 9.9 cells for the axis,
  1:2 and 45-degree faces before, 11 / 13.4 / 11.3 now). Lathe knob `even` (default on).
- **Chamfers:** the wide end on its ring's lines, the narrow end the family's drop in, then held per face between the
  neighbour rows (never past the row beyond the wide end, never inside the row beyond the narrow end); a face
  without room takes a smaller drop its pieces make (`DROPS`), or none. The knob `chamfer` takes a number or a
  drop per family ({"0": .., "26": .., "45": ..}).
- **The owner's 1:1 suggestion tried** (sphere tests): a 45-degree Slope on the axis faces with 2-unit chamfers on
  the diagonals is clean where a chamfer stands alone, but where chamfer rows stack the 1:2 faces can't keep pace
  and pyramids come back; 2 units on every face stays the default.
- "Lormar (sketch 14, 1-8)", "Warehouse (template 7)" built, check-bp clean.

### Sketch 15: docking arms and waiting rooms (2026-11-10)
- **The owner's brief:** rounded armour along the arms' edges, sets of rounded window panes along them (rounded
  windows at the corners, flat panes on the top and sides; armour wins where it is the floor); the red waiting
  rooms rounded on every edge (no angled pieces); furnished, with the CR90's connector, airlock doors and
  controls. Sizes (card): arms 3 x 3 at 1:8, pods 5 wide x 4 tall; at 1:4 not doubled but wider than tall (arms
  5 x 4, pods 9 x 6). Windows: 3 to 1 armour cell at 1:8, 5 to 3 at 1:4. Doors odd-width and centred (no small
  gate): 1-wide doors at 1:8, the 5-wide LargeBlockGate across the 1:4 arm, a gate at every support, open by
  default, closed on decompression. Airlock between the connector and the room; sensor doors (closed, opened for
  characters) between room and arm and between arm and neck; every space pressurised by an air vent; doors lock
  closed when either side loses pressure.
- **Hull:** the arms and pods are rounded boxes in the lathe (`arm.round`, edge radius 1 cell; the pod rounded on
  every axis); the fitter lays `LargeRoundArmor_Slope`/`_Corner` by itself. `arm.at_scale` gives a scale its own
  sizes (`sketch.scaled`). Arm and pod ends on cell edges (reach 47.5, pods 47.5..55.5).
- **Pressure without scripts:** the event controller has no pressure event (23 events, none for vents). The air
  vent has its own action toolbar (slot 0 when its room passes 99 %, slot 1 under 1 %, every page of a slot run).
  Each space's vent turns a flag timer on/off; each door's event controller watches its two sides' flags
  (EventBlockOnOff, AND): both on -> door on (a gate also opens), either off -> close and start a lock timer that
  switches the door off once it has closed (a door switched off won't open, and stops where it is if it was
  moving). Timers and event controllers are airtight, so they sit in the arm's shell; sensors, button panels and
  LCDs aren't, so they sit inside the rooms.
- **The connector** (`AQD_LG_AirlockConnector_Large`, mod 3437815208, 3 x 3 x 2) is airtight itself; behind it
  the airlock chamber (vent, buttons: pressurise, or cycle out = close the inner door, then a timer starts the
  vent drawing the air out), the inner door, the waiting room (seats facing the aisle, departures LCD, lights,
  buttons by the chamber door).
- `generator/docks.py`; "Lormar (sketch 15, 1-8)" 68,661 blocks, check-bp clean (with mod 3437815208).
- 1:4 check (a throwaway spec on sketch 15, not committed; the 1:4 batch still tracks sketch 9): 64 five-wide gates,
  24 sensor doors, 96 vents, 312 seats, check-bp clean; the gate adds the Frostbite DLC. The arm's tube starts
  where open space lies beside its walls (at 1:4 the neck's own 3-wide corridor runs out along the arm's axis).

### Sketch 16 and warehouse template 8 (2026-11-10)
- **Pods (the owner's review of sketch 15):** two cells shorter with a flat outer end; the AQD connector stands
  out past it (armour flush round it would block a docking ship) and a cell lower, so its inner platform is level
  with the floor; the airlock chamber is the pod's end slice opened over the connector's footprint. Each arm runs a
  cell into its pod (`sketch.lathe`: rounded boxes take per-side rounding; `pod_flat_end`), so the pod's end face
  meets the arm with a full block under the walkway; the two bottom corners are inverted round corners, the piece
  and pose scored against the cell's real shape (the union of the two rounded edges): the classic
  `LargeBlockArmorRoundCornerInv` fits it (3.7 % mismatch), `LargeRoundArmor_CornerInv` doesn't.
- **Hangar force fields** (`generator/hangars.py`, the programme's `hangar_fields`): GFA Hangar Force Fields
  (mod 3680348514, needs Animation Engine 2880317963 in the world). Each field is framed on all four sides (a cell
  post at each end, rails about 0.37 m deep top and bottom, corner brackets), so fields don't merge; clear opening
  of the 13 x 4 about 26.8 x 9.3 m. One 13 x 4 at 1:8 (mouth 11 wide), 6 + 13 + 6 at 1:4 (23 wide), on the mouth's
  floor, an armour lintel above, a vent in each hangar.
- **DLC variants first (the owner's rule):** air vents are Automatons' `AirVentFanFull` / `AirVentFan`, sized by
  the blocks beside them in their wall (each neighbour's reach across its cell toward the room, from its mesh; full
  from three quarters); the inner hangar doors are Warfare 2: the plain one at a row's ends, the windowed one over
  the middle third, "Warfare Hangar Door 2" between.
- **Block survey** (`generator/survey.py`; `python -m generator survey A [B]`, and `survey.md` beside every sketch
  build): functional blocks by category, cargo props, terminal groups, two blueprints side by side with their
  ratio. Sketch 16 against the 1:4 probe of sketch 15: cargo containers 1,440 / 21,584 (small containers 16.9x,
  the large ones only 20 / 28), refineries 2.5x, gas tanks 2.8x, life support 2.9x, against 8x the volume.
- "Lormar (sketch 16, 1-8)" 68,539 blocks, "Warehouse (template 8)" 34,902, check-bp clean (with the force field
  mod).

### Sketch 17 (2026-11-10)
The owner's twelve changes and what followed. Plan: `research/sketch17-plan.md`; thrusters:
`research/lormar-thrusters.md`.
- **DLC first** (`generator/variants.py`):
  - Same-pose swaps on every grid after the fill: battery, timer, sensor, refinery, reactor, pistons, light panel,
    four-button panel, couch, Helm. Each pair was measured to sit on the same face of its cell.
  - Doors by room theme (the owner's cards):

    | Rooms | Door |
    |---|---|
    | Clinic | Lab |
    | Farm, offices, customs, luxury homes | Centred glass |
    | Shops | Angled, with 2:1 slope bases either side matched to the door's mesh |
    | Industrial rooms | Offset, or the Frostbite 5x2 gate on a straight 5-cell frontage |
    | Studios | Signal narrow |
    | Everything else, the arms at 1:8 included | Centred |
- **Palette:** the unpainted non-armour blocks take their zone's fixture shade (a darker shade of its wall), and doors
  its accent (KDY red by default).
- **Storage only in the drum:**
  - Bulk containers paired into the yard's lattice; large containers in the hall's corners at 1:4.
  - Weapon racks 1 an office, security 5% of the drum's rooms; no warehouse ceiling beams.
  - Shelves at mixed stock levels through BuildPercent: 41 / 38 / 21% full / half / empty, fuller low.
- **Fit-out (`fitout.py`):**
  - Racks with aisles: nothing placed loses its last free side, and a later pass respects what an earlier one
    placed.
  - Upgrade modules matched to each machine's own mount points (dummies), on free room cells only. A machine with
    no room goes in without them, with a warning.
- **Engineering and the power budget (`power.py`):**
  - Reactors for the peak (steady and the larger of full thrust and the jump drive's charge) with a 1.5 margin;
    batteries for 2 hours and a jump; repulsors (GFA, inside, never on the hull) at 0.5 m/s2 a direction at empty
    mass.
  - The 1:8 needs 3 reactors, 51 batteries (from 1,020) and 12 repulsors, plus 1 Type II jump drive and 2 AQD
    upgradeable gyros, all in the neck.
- **No plazas off communal levels (the owner):** elevator shafts sit beside the crossing corridor (`circulation.shaft_x`).
  The neck has its own rooms each deck: life support and batteries on 55, engineering on 59 and 63, reactors and
  batteries on 67, life support and reactors on 71.
- **The underside (`underside.py`):**
  - 8 H2 columns (regular tank capped by an industrial one) round the main engine, a NiteOwl Gladiator M (KDY),
    with 8 Raider V2s outside the ring. Armour collars hang them flush from the cone.
  - Lift 1,577 MN (the pack's thrusters run at 4-4.8x their listed force everywhere); about 1.4 g with the
    containers full of ore.
  - The spindle's 1-cell stub is gone: the main engine hangs there.
- **The drum's top:** oxygen and algae farms (Apex reskins) with Fieldwork lab tanks on the four diagonals.
- **Audits in the survey:** a DLC audit, shelves by stock, storage by section, and reachability (no face on open
  space a walk or a jetpack reaches). Sketch 16 had 795 batteries and 723 cargo blocks buried; sketch 17 has 2
  event controllers, inside the owner's dense-pack exception.
- **Buttons, the departures LCD and the room-door sensor in the pods:** posed so the face their model sits on goes
  against the wall.
- **Not in sketch 17: the tower's move and the glass dome (item 12).** The lathe has no off-axis body, and the hub's
  programme and the city assume the tower is on the axis.
- "Lormar (sketch 17, 1-8)": 68,605 blocks, check-bp clean with its 7 mods (AQD armour, airlock connectors, force
  fields, repulsors, gyroscopes, the NiteOwl thruster pack and its prop pack).

### Viewer: graphics quality, analysis on load, screens as the game draws them (the owner, 2026-11-15)
- **Graphics quality** (View): Low, Medium, High, Ultra or Custom over the model detail, the texture size and the
  screens; each device keeps its own.
- **Analyse when a blueprint loads** (Analysis): always, up to a block count (default 20,000), or never.
- **Screens** (`generator/screens.py`, `/api/screen`): LCDs, cockpit, console and keyboard surfaces drawn from the
  game's own rules (MyTextPanelComponent, MyLcdSurfaceComponent, MyRenderFont): the saved panel's text in the game's
  fonts (scale, spacing, kerning, alignment, padding), its images, Online and Offline (wide where the area is over
  four times wider than tall). Off, as in game (offline where the block is off or the blueprint has no working power
  source), all powered, all offline. Built-in scripts are a labelled placeholder (not run). `shot(..., screens=)`.
- **Found with it:** an LCD model carries four screen materials on one face, a quarter turn apart; the game shows
  the saved rotation's only. The viewer drew all four placeholders, which is where "the 3x3 LCD's top is its -X"
  came from. At rotation 0 the top is the model's +Y (the model's UVs): the Lormar's hangar logos up to sketch 18
  lie on their side. `hangars.py` fixed for the next build.
- **Not yet:** scripts run through SE Offline; a text panel's image rotation over time; part-built screens.

### Step 2, build mode tools: groups and mirrored editing (2026-11-15)
The plan's order after Phase 1b. The cutaway pick bug was fixed on 2026-10-08. Built now:
- **Multi-cell select:** Ctrl+click adds or removes a block; Shift+click takes every block in the box of cells from
  the last one picked to the clicked one (a line, a plane or a block of cells; the drag of the plan is this click
  pair, since a drag orbits the view). One grid at a time. The pop-up lists what the group holds.
- **Group edits, each one edit and one Undo** (`edit.py`): "move" and "remove" take `ats`; "turn" turns the group
  about its box's middle, every block's pose with it. A group moved onto other blocks swaps as a whole: those
  blocks slide back along the move into the cells the group leaves, else the move is refused.
- **Mirrored editing** (the owner, 2026-10-04): the Mirror panel switches planes on per axis, each at a cell
  coordinate of the main grid (a whole cell or between two), from the middle of the grid or from the analysis's
  mirror planes; the planes are drawn. An edit on the main grid carries `mirror` and is repeated on its images
  (each plane and their combinations) with the game's mirrored block and pose (`lib/symmetry.py`). An existing
  block's image must be its true counterpart (the same or the mirrored block on exactly the mirrored cells); a
  missing one is said in the status and the edit is kept.
- **Tests:** `research/tools/bm_test.py` drives the viewer in a headless browser (its own server and browser, both
  killed by process and profile folder): select, box, group move, turn, undo, mirrored remove on two planes, a
  missing image, group remove. All pass. The III reproduces 2381/2381 at fidelity 1.
- **Pick and place** (built 2026-11-15, the simple case): G or "Move to ..." picks the selection up; a click puts it
  onto the face under the pointer, Shift+click into the block clicked; a ghost of the group shows where, valid or
  not. `edit.py` "place": it lands on open space and on fill (armour, interior walls, floors: replaced); where it
  came from is backfilled with the commonest full fill block beside it wherever the cell was embedded (four or more
  of its six neighbours fill), left open otherwise. Landing on a machine is refused until rooms move (Step 3).
- **Cut, copy and paste** (built 2026-11-15): Ctrl+C, Ctrl+X, Ctrl+V; the copy is picked up and put down like a
  pick and place, then stays selected (to move or turn). `edit.py` "paste" copies the blocks from the blueprint as
  it stood when they were copied (settings, paint, new entity ids); it lands on open space and on fill, must touch
  the grid, and is refused on a machine: the plan's "rearrange, else refuse" does the refusing half only, until
  rooms move. A paste isn't mirrored, and the ghost can't be turned before it's put down.
- **The zone painter** (built 2026-11-15; the owner's decisions the same day: a painted zone is a use area on
  exactly its cells; open cells and the selected blocks can be painted; the analysis's own labels; the painter
  now, binding later):
  - The Zones panel: a label, Paint cells (a click or a left-drag over faces paints the open cell before each; one
    stroke is one edit), Erase, Paint the selection, and the painted zones listed with Release. Painted cells are
    drawn tinted in their label's colour.
  - `edit.py` "zone" (cells, label, or none to release); the zones are written to `edits.json` beside the edited
    blueprint, so they travel with a generation chain's sidecars; a mirrored stroke paints its images.
  - The analysis of an edited blueprint applies them (`corrections.apply_painted`): the cells leave the areas they
    were in, the painted area takes the room most of its cells lie in, the rooms' uses are counted again, and the
    plan marks it "painted in build mode". On the III, three hall cells painted galley give a galley area of 3
    cells in that room and a smaller hall.
  - **Painted zones persist as a generation chain does** (the owner, 2026-11-15): a build made from a painted
    ship carries its zones (`zones.json` beside the built blueprint: `reproduce._carry_sidecars`; a chain's
    generation keeps it), so a later step of a kept chain still has them, its analysis shows them, and painting
    there starts from them. A build from the source has none, as the source has none. Tested on the III: painted,
    built from it, built again from that build (the galley area in both), a chain generation, and a build from the
    source (none). The zones are by cell: a build that moves those cells (a stretch, rooms moved) leaves the zone
    where its cells were.
  - **Not yet:** the generator acting on a painted zone (furnishing, room and layout rules: with hand edits
    replayed there and rooms that move); a fast stroke skips cells
    between pointer events (no line filled in between); each stroke reloads the view (slow on a big ship).
- **The palette painter and colour picker** (built 2026-11-16; `edit.py` op `paint`, the viewer's Paint panel):
  - A brush is a colour (the game's ColorMaskHSV) and a skin. The ship's palette (each colour and skin pair in use,
    most used first: `edit.blocks` "palette") and the colours added (kept in the browser, for every ship) offer
    it; "Another colour" takes any colour, and the skin list is every skin the game has.
  - Paint blocks (click or drag: one `paint` edit a stroke), Paint the selection, and "Paint with" the colour and
    skin, the colour only or the skin only. Mirror repeats a stroke. Painted blocks are manual anchors ("painted").
  - The picker (Pick from a block, or Alt+click while painting) takes a block's colour and skin as the brush.
  - The Paint and Zones panels are one at a time; the Zones, Mirror and Paint panels had no placement styles and
    now sit beside the build menu.
  - Tested on the test wall (`bm_test.py`: the brush, a dragged stroke, the picker, colour only, Undo; the mirror
    in `edit.apply`); the III regression 2381/2381 after.
  - **Not yet:** the painted colour as the Finish stage's most granular palette layer (it's an anchor on the block
    for now, used once hand edits are replayed); added colours kept with the ship rather than the browser; an
    unpainted block can't be picked from; each stroke reloads the view.
  - **Seen once in tests, not chased:** the paste check failed in one run of five (the copy wasn't the selection
    when checked); the next three runs passed.
- **Hand edits kept through a regeneration** (built 2026-11-16):
  - The blocks an edit touched (moved, placed, pasted, set, painted: edits.json "manual") persist as painted zones
    do: a build from an edited generation carries them (`manual.json`: `reproduce._carry_sidecars`,
    `edit.manual_of`; an edit session starts from its source's), and a build from the source has none.
  - `design.extract` marks those anchors `manual`; the engine keeps them as placed: the skin leaves their cells
    out of what it regenerates, placement doesn't move them, the block styles don't restyle or re-skin them, and
    a target's removals never take one. The build log says how many were kept.
  - Tested on the III: three armour blocks painted, built at 0.9 and 0.6 and again from each build (the paint
    kept; the skin log "kept 3 hand-placed"), from the source (the III's own gold); the one machine the 0.6 shift
    turns from the source stays as it was once it has a hand-set field. The III regression 2381/2381.
  - **Not yet:** a stretch or a grown compartment in the same build drops the hand-placed marks and the painted
    zones (the build goes through a stretched copy that carries neither, and their cells would have moved); a
    hand-placed wall or plating can still be displaced by a block a target adds (thrusters, furnishing); a
    removal by hand isn't an anchor (a regenerated skin may fill the cell again); edits made in game aren't
    imported.
- **Block-model ghosts** (built 2026-11-16; `ghostModel` in app.js): the ghost of a block being placed, picked up
  or pasted is its own mesh in the ghost's colour, turned as it would stand, with its cells' box in outline. The
  box alone stands in until the mesh is loaded, for a block with no model, and for groups over 400 blocks.
  Tested on the test wall (`bm_test.py`: placing, pick and place). Not yet: a construction-stage or skinned look.
- **Step 3, first slice: move one wall** (the owner's choice, 2026-11-16; `generator/walls.py`, edit op `wall`,
  build mode's "Push away" / "Pull closer" on a selected wall piece or door):
  - The room is the open air reached from a cell beside the wall piece; the wall is the wall pieces (armour,
    interior walls and floors, windows) and doors in that plane facing the room. It moves n cells along its normal.
  - Doors and what's mounted only on the wall go with it. Where it lands, wall pieces are replaced and a machine is
    shifted up to 3 cells along (else refused, named). Pieces between are carved. The gained strip's open sides are
    sealed with the wall's own plain piece.
  - Refused: landing in or passing the hull's skin or outside it, opening the room to space or to the space beside
    it, filling the whole room, landing on another wall's door, and landing on stairs, ladders or ramps (so a
    deck's floor doesn't move through its stairs).
  - Mirror: a wall across the mirror plane moves once. The moved and added pieces are manual anchors.
  - Tested: `research/tools/wall_test.py` (a two-room box: grow, shrink, door, screen, battery, refusals, mirror),
    `bm_wall_test.py` (the buttons in the viewer). On Warehouse (template 10): 15,166 wall faces between inside
    air, a sample of 30 gave 18 distinct moves; two applied (29 and 36 pieces), a deck refused at its stairs; the
    game's check reports the same problems before and after (all unknown mod blocks: the check ran without that
    template's turret and Imperial mods).
  - **Limits:** rooms are read from open cells, so a ship whose rooms are corridor and catwalk blocks (the III)
    has nothing to move (one inside open cell); the room labels of the analysis aren't used yet; furniture isn't
    rearranged beyond the shift; the Imperial hangar floor isn't a wall piece; floors and ceilings move like walls;
    about 0.6 s a move on 35,000 blocks; not seen in game.
- **Step 3: room select** (built 2026-11-16; `walls.room`, `/api/room`, build mode's Rooms button):
  - With Rooms on, a click inside a room selects it (the open air from the cell before the face clicked), drawn
    over the view. The panel gives its open cells and size, the blocks standing in it by kind, its doors, its wall
    faces a side and the zones painted on it.
  - From the panel: its blocks or its doors become the group selection (then moved, turned, copied or painted as
    any group); the room painted as a zone or its zones released (the zone painter's edit).
  - Tested in `bm_wall_test.py` (the box's room A: 59 cells, the screen, one door; painted, selected, Undo; no room
    outside the hull).
  - **Not yet, of the plan's pop-up:** the analysis's description and labels, release anchor, split zones, open or
    closed (a room here is always closed air), each zone a closed room, and Auto-sort layout (it needs rooms
    relocated).
- **Step 3, second slice: a room slid within a bigger room** (the owner's choice, 2026-11-16; `walls.slide`,
  edit op `slide`, the room panel's Slide it buttons: forward, back, left, right, up, down by the movement setting):
  - What moves: the room's own walls and doors (far side: the air it slides through), the walls joined to them
    whose far side is solid (its roof under a ceiling), the corner pieces between them, the blocks standing in it,
    and what's mounted only on what moves.
  - What stays: walls it shares (the deck under it, the hull, another room). A copy travels and is dropped where a
    wall piece already stands, so a room slid along a deck keeps the deck, one pushed against a wall uses that
    wall, and one lifted off the deck gets a floor of its own. A shared door stays; the room gets a wall piece.
  - Where it was is left open to the bigger room. Refused: anything but wall in its way (nothing is shifted aside
    in this slice), a block standing in it that runs on out of the room, leaving the hull, and a moved room that
    wouldn't be the same closed air.
  - Tested: `wall_test.py` (a closet in a hall: slid along x and z, against the hull's wall, into it, onto a
    battery, lifted, and the hall itself), `bm_slide_test.py` (the buttons; slid until refused).
  - **Limits:** one cell a press in the viewer (the edit takes any distance); the way between isn't checked, only
    where it lands; not tried on a real ship or in game; a sign on its outer wall blocks it once that sign also
    touches another wall.
  - **Added the same day:** a block of the bigger room where the room lands is shifted on along the slide (as a
    moved wall shifts one; a straight slide only), and a shifted block keeps its footing (`walls._stands`: a floor
    under its own Up before means one after, so nothing is pushed up off its floor; the wall mover too). Wall
    pieces now include other sets' floors, walls, ceilings and windows (the Imperial hangar floor). On Warehouse
    (template 10), 12 small rooms sampled: 15 slides possible before the footing rule (not counted again after
    it), 1.2 to 2 s each; none applied to a saved blueprint or seen in game.
  - **Test flake, not chased:** `bm_test.py` failed once in about eight runs at a select just after an edit (the
    paste check before, a select this time); the rerun passed.
- **Step 3: layout rules as knobs** (built 2026-11-16; `generator/layout.py`, `/api/layout`, the room panel's
  Check the layout):
  - The defaults are read off the source design's analysis: each room and use kind and the decks that design keeps
    it on (`plan.decks`). A knob (`kind=deck`, `kind=any`) only widens a rule; a kind the design doesn't have has
    no rule.
  - The check analyses the ship as edited and lists each room or use area (painted zones included) standing on a
    deck its kind's rule doesn't name, with the two knobs that would allow it as buttons. Nothing is blocked. The
    knobs are kept in the browser per source.
  - Tested: `research/tools/layout_test.py` (made-up reports; the two-deck TTD UT-75 Mole MKII, Workshop
    3574379110: it fits its own layout, a bridge painted on deck 2 warns, the knob allows it), and the button in
    `bm_wall_test.py`.
  - **Not yet:** rules by deck role or section (the analysis's `role_rules`) rather than deck number; relationships
    between rooms; the generator placing or warning by these rules in a build (it doesn't relocate rooms yet); the
    knobs kept with the design rather than the browser. The III has one deck, so its rules can't be broken.
- **Step 3: more of the room pop-up** (built 2026-11-16):
  - **Anchor it / Release it** (edit op `anchor`, `ats`, `on`): the blocks standing in the room and its doors
    become hand-placed anchors (a regeneration keeps them: the engine's `manual` rule) or are released. The panel
    counts them (`/api/blocks` gives the ship's `manual` list).
  - **Ask the analysis:** the ship as edited is analysed (kept per file: `server._report`) and the panel says which
    of the analysis's rooms cover the selected room: label, room, deck, cells.
  - Tested in `bm_wall_test.py` (anchor, release, the reading "galley (room 0, deck 1): 59 of its 59 cells").
  - **Not yet:** split zones and modify one zone (the zone painter does it by hand), make a room open or closed,
    each zone its own closed room, the room's walls as anchors, and Auto-sort.
- **Step 3: Auto-sort layout, the first version** (the owner's choice, 2026-11-16: fix layout warnings;
  `generator/autosort.py`, `/api/autosort`, the room panel's Auto-sort layout):
  - Each room or painted zone standing against the layout is moved to a deck its rule allows, with the room slide:
    the allowed deck nearest in height first, from straight above or below outward (10 cells aside), the first
    place the slide accepts. The moves are slide edits (Undo takes them back); what moved and what was left is
    reported. A zone that is only part of a larger room is reported, not moved.
  - What it needed: a relocated room takes its own walls with it (`walls.slide`: its home is the air its walls
    face most; a surface that runs on past the room, the deck or a long partition, is shared and stays, whatever
    is behind it, since a stair well makes two decks one air); the zones painted on a room travel with it; a label
    painted in two places is two areas (`corrections.apply_painted`); the check puts rooms and areas on the source
    design's decks by height (an edited ship analysed afresh may stop counting a deck that lost its rooms).
  - Tested: `research/tools/autosort_test.py` and `bm_autosort_test.py` on the two-deck test ship
    (`autosort_ship.py`): a closet painted galley on the upper deck goes down a deck with its door, chest and zone,
    the deck left whole; a galley painted on the open deck is reported. The III regression 2381/2381.
  - **In a build** (the same day): `reproduce --auto layout:sort` (and `--auto layout:KIND=DECK|any` for the knobs)
    runs it before the engine, against the layout of the design the ship came from (`autosort.root_of`: back through
    edits.json and the carried zones.json and manual.json). The moves, and what wasn't moved (as warnings), are in
    the build's log and `res["layout"]`. Tested in `autosort_test.py`: the painted two-deck ship built with it has
    the closet on the lower deck and its zone carried; without it the closet stays. Not in the viewer's build panel.
  - **On a real ship:** the two-deck TTD UT-75 Mole MKII (Workshop 3574379110), a bridge painted on each of six
    small deck-2 rooms: 1 to 2.6 s each, none moved ("no place found on deck 1 within 10 cells, 0 tried"): a
    compact small-grid ship has no open air for a room to land in. No real ship with a successful move yet.
  - **In the viewer's build panel:** "Auto-sort layout" (a checkbox by Machinery in rooms): the build asks for
    `layout:sort` with the knobs set in build mode for that design (`layoutRequest`; tested in
    `bm_autosort_test.py`: off by default, on with the knob).
  - **Doors** (`walls.slide`): a moved room's door that would open onto a block is said so in the edit's note
    (`blocked`); Auto-sort keeps such a place in hand and takes it only when the first 40 places give none where
    the doors open. A shared door stays, and the room gets a door like it when that opens onto open floor at the
    new place (else a wall piece, and "the moved room has no door"). Tested in `wall_test.py` (the closet slid to
    face the hall's battery); the shared-door copy has no test.
  - **Conveyors:** a conveyor line running out through a moved room's wall no longer refuses the move: it is cut
    there (`walls.slide` "cuts"; a block set in the room's wall behind its furniture goes with the wall), the note
    says so, and Auto-sort then runs Validate build's router (`validate.validate`) and adds its conveyor repairs.
    `autosort_conveyor_test.py`: the cut and the move work; on the test ship (one room, no dead space) the router
    finds no route, and that is reported under what was left. No case yet where the rejoin succeeds.
  - **Fixes on a build's layout warning:** each room left where it is carries three fixes: allow its kind on that
    deck, allow it on any deck (`layout_allow` patches: the viewer keeps the knob for the design and asks it of the
    next build), and grow a compartment for the kind with the room's floor (the existing `--grow`: a new room to
    furnish; the old one stays). Tested in `autosort_test.py` (the warning, its fixes, the knob clearing it). The
    grow fix wasn't seen working: the bare test ship has no walk for a compartment to join ("no walk to join a
    compartment to"), and no real ship was tried.
  - **A zone made a room of its own** (`walls.enclose`, edit op `enclose`, the Zones panel's "Wall it in"): wall
    pieces in every open cell beside the zone (the room's interior wall piece, else the ship's, else armour), one a
    door at floor level with open floor before it (a copy of the ship's most used single-cell door, turned to
    face out). A zone painted in two places becomes two rooms. Auto-sort walls a painted zone in before moving it
    when it is part of a larger room (the knob `layout:no-enclose` turns that off). Tested in `wall_test.py`,
    `autosort_test.py` and `bm_autosort_test.py`.
  - **Seen in the tests:** walling a zone in changes how the analysis reads the rest of a deck (the bunk's corner
    became "quarters" on deck 2, where the bare ship's one big room read as quarters on deck 1), which raises a
    warning of another kind. The layout rules are only as good as the analysis's reading of the source.
  - **Open or closed** (the pop-up's last controls): "Open it up" (`walls.open_up`, edit op `open`) takes a closed
    room's own walls, doors and corner pieces away, so its floor joins the bigger room; what it shares, its
    contents and its zones stay; the bigger room itself is refused. "Wall its zones in" encloses every zone
    painted in the selected room. Tested in `wall_test.py` and `bm_slide_test.py`. What's mounted on a wall taken
    away is left where it was (floating). Split zones and modify one zone remain the zone painter's job.
  - **A race fixed in the room panel:** a slide pressed while the last re-read was still out could put the
    selection back where the room had been ("the room's cell isn't open"). The panel now keeps where the room is
    going (`rm.next`) and only the latest re-read counts. One run of `bm_slide_test.py` failed at "page loaded"
    (the page hadn't come up); the next two passed.
  - **Limits:** only closed rooms of their own move; nothing grows the hull, retailors a room, adds a door or
    reroutes conveyors; the place is the first that fits, not the best; a room's kind follows its blocks, so a
    moved room can raise another kind's rule (the test allows cargo holds anywhere for the closet's chest); not
    run on a real ship or seen in game; not wired into a build (`reproduce`) yet.
### Step 4: the III variant as one build (picked up 2026-11-17)
- **The build:** `reproduce corpus:3360816659 --stretch 4:4:moulded --target "food processors=+1" --target "farm
  plots=+1" --target irrigation=+1 --target "algae farms=+4" --target "oxygen farms=+4" --stage zoning=0.9 --auto
  most` (about 30 s).
- **Found and fixed: a conveyor route unsealed the hull.** With all three indoor food pieces together (any two
  were fine) the variant check failed: sealed share 0.304 against the source's 0.839. A route had swapped hull
  armour, a slope on the skin among it, for armoured ducts, and a duct seals only three of its faces. The router
  now tries a route that swaps hull cells against the air (`adjust.Site._unseals`: sealed air before and after);
  a route that loses sealed air has those cells barred (`site.no_swap`) and is routed again, up to four times,
  and the build log says so. After it: variant check ok, sealed share 0.878, check-bp clean.
- **Found and fixed: the farms had no conveyor route.** A route is the networks stage's work, but it ran at the
  tier of the stage owning the block it joins (placement, kept at fidelity 1), so it could never swap hull
  plating for a duct, and the III has no dead space to route through. `Site._connect` now takes the networks
  stage's tier when that is the more permissive. With `--stage networks=0.7` all eight farms join the network.
- **Found and fixed: the router's search was unbounded outside the hull** (477 s for four algae farms with
  `--conveyor-outside allow`, all in `routing.route`). It is now A* (the fewest cells to a goal as its estimate),
  kept within 3 cells of the hull (`MARGIN`), and never farther from a goal than its length left: 57 s.
- **Found and fixed: indoor pieces placed where their port faces nothing.** Furnishing ranks a piece with ports by
  what its ports face (a conveyor port or interior plating best, the outer skin next, nothing last) before
  "back to a wall" (`furnish.ported`).
- **The build now:** `... --stage zoning=0.9 --stage networks=0.7 --auto most` (15 s): variant check ok, sealed
  share 0.884, one network with machines (114 blocks), check-bp clean. Warnings: the food processor, farm plot and
  irrigation off their preferred room (no galley or farm room: the fixes offered are a stretch zoned galley or
  farm, or a grown compartment); one algae farm off the flange rows. Office or suite: not tried yet.
- **Regressions after these changes:** the III 2381/2381; the fore stretch with solar and side thrust (as
  recorded); the aft stretch (sealed share 0.865, was 0.853); the moulded airlock (as recorded); Auto-sort and its
  conveyor test. **The frigate's bolted airlock failed** ("no compartment checks out ... rooms 25 (source 23)").
- **Bisected and fixed (the frigate's airlock):** first bad commit ea43495 (2026-10-09, rooms within compartments).
  The grow check counted rooms, one a compartment, and a compartment may now hold several rooms. The variant check
  now counts compartments (air volumes: `air.compartments` in the report) and lets rooms rise by at least as many.
  That showed a real fault under it: in the one-cell-high airlock the sensor took a cell of the way through beside
  the tank and parted the airlock's air in two. The airlock stage now puts the sensor, and picks the controllers'
  pair, where the rest of its free cells stay joined (`airlock._joined`). The frigate: interlock placed, variant
  check ok (17 compartments, the source's 16 and the airlock), check-bp clean.
- **Stretch folders named by their settings:** a moulded stretch with a zone (or floor, runs, rooms, sun rows) gets
  a short tag (`mould-4-4-e311e2`), so stretches differing only in those no longer overwrite each other's builds.
- **The variant with a galley and a farm:** `--stretch 4:4:moulded:zone=galley+farm` (the new section split
  between them): the food processor in the galley, the farm plot and irrigation in the farm, every machine on one
  network, variant check ok (sealed share 0.878), check-bp clean, 27 s.
- **The algae farms' rows:** `--sun-wings 2` and `4` left 2 of 4 off the flange rows; `:fit` (the stretch grows
  until they take their place) went to +5 cells with 1 of 4 off (sealed share 0.89). The fixes offered go round in
  a circle (wings, then a longer stretch, then wings): the flange rows are short, and the IIIc's answer (the
  flanges carried 3 cells forward, the oxygen farms fore of the solar panels) isn't something the generator does.
- **The office:** a third zone, `zone=galley+farm+office` with `--target desks=+1`: the captain's desk in the
  office, everything else as before, one network, sealed, check-bp clean (48 s). The irrigation system (two cells)
  straddles the farm and the office. Not enclosed: `rooms=enclosed` walls every zone, which in 4 cells leaves no
  floor for any piece, and in 6 cells sends the food processor to the office and finds no floor for the
  irrigation. An enclosure per zone (the office only) isn't built.
- **The III variant as one build, as it stands** (Step 4's first item):
  `reproduce corpus:3360816659 --stretch 4:4:moulded:fit:zone=galley+farm+office --target "food processors=+1"
  --target "farm plots=+1" --target irrigation=+1 --target desks=+1 --target "algae farms=+4" --target "oxygen
  farms=+4" --stage zoning=0.9 --stage networks=0.7 --auto most`. Not seen by the owner or in game (Step 4's second
  item). Open: the office enclosed (per-zone enclosure), the farms' rows (flanges carried forward), a piece kept to
  one zone, and the suite (a bed in the office: the IIId) not tried.
- **Per-zone enclosure** (built the same day): `rooms=` also takes zone names, `zone=galley+farm+office:rooms=office`,
  walling only those (the open zones count as the hall). Found with it: the enclosure's walls go in the zone's own
  boundary cells, so a zone two stations deep (4 or 6 cells split three ways) is all wall (the office: 10 cells, 0
  left) and the desk goes to the galley. An enclosed zone needs three stations or more, or walls set in the hall
  side's cells, as build mode's `walls.enclose` does (not done: those cells are the walkway). An office as a grown
  compartment doesn't work on the III either: cut into the hull is airlocks only, and bolted on, no face of the
  stretched III takes a 4-cell room.
- **Enclosed zones get bulkhead stations** (the same day). The III's new section is a corridor 5 cells in cross-section
  (3 wide on the deck, 2 on the catwalk above), so a zone's walls can only be bulkheads across it. A walled zone now
  takes a bulkhead station at each end that faces open air, as well as its floor; two walled zones side by side share
  one (`stretch._split`). A stretch too short for its zones and bulkheads is refused with the length it needs
  (`zone=galley+farm+office:rooms=office` needs 5 cells), and `:fit` starts at that length (`stretch.min_cells`).
  `_enclose` walls with the ship's own `InteriorWall` piece when it has one (the III has none: light armour).
- **A piece kept to one zone:** furnishing ranks a place with a cell in another zone after every place within one
  (`furnish.add`, `zone_id`), and counts a piece hanging across into another zone as off its room, so `:fit` grows
  the section until the zone is deep enough (the irrigation, 2 cells, needs a farm zone 2 stations deep).
- **The algae farms' rows: fixed.** The flange rows had room, but `plugged` let a farm's feed on the deck turn only
  into hull plating; there the port faced a cell beside an oxygen farm's feed junction, so every row place scored as
  unpluggable and the farms went off the rows. A port cell beside a block with a port facing it now counts too.
- **A suite zone kind** (`ZONE_KITS["suite"]`: a bed and a desk, the IIId's captain's suite).
- **The III variant now** (each with `--target "food processors=+1" --target "farm plots=+1" --target irrigation=+1
  --target "algae farms=+4" --target "oxygen farms=+4" --stage zoning=0.9 --stage networks=0.7 --auto most`; no
  warnings, one network, variant check ok, check-bp clean):
  - open office: `--stretch 4:4:moulded:fit:zone=galley+farm+office --target desks=+1`: fitted to 5 cells, sealed
    share 0.891;
  - enclosed office (IIIe): `--stretch 4:4:moulded:fit:zone=galley+farm+office:rooms=office --target desks=+1`:
    starts at 5, fitted to 7 cells, the office between two bulkheads with doors, sealed share 0.895;
  - suite (IIId): `--stretch 4:4:moulded:fit:zone=galley+farm+suite:rooms=suite --target desks=+1 --target beds=+1`:
    7 cells, bed and desk in the suite, sealed share 0.894.
- **Walk-through rooms** (found the same day): in a corridor section an enclosed zone walled across is a room the
  walk passes through (a door each end), so the suite's bed and the office lay on the ship's through-route. The
  owner's choice (card, 2026-11-17): rooms beside the walk, made of the stretch's own fill; and "You can also widen
  slightly".
- **Side rooms (built):** `walls=side`, now the default for a walled zone (`walls=across` keeps the bulkheads). Along
  the zone's stations, on one side of the corridor, the section's own interior armour cubes at or above the
  corridor's floor become the room (never the skin, never below the floor, so the door stays level); each station's
  corridor edge at floor level is its wall, the middle one its door, so the corridor narrows from 3 cells to 2 and
  runs on. A cell stays armour unless every face it shows is sealed (`stretch._side_room`); the side with more floor
  wins. No bulkhead stations, so `zone=galley+farm+office:rooms=office` needs 3 cells again.
- **Widened slightly (built):** `widen=1`, the default with side rooms (`widen=0` keeps the outline). Along the side
  room's stations, both sides (the profile stays symmetric), the first outside cell beyond the floor-level skin takes
  a copy of that skin block where hull lies above and below it: on the III the notch between the upper and lower
  flange walls at deck level, so the skin cell behind it turns interior and the room is 2 cells wide
  (`stretch._widen`).
- **Stretch-to-fit counts machines off the network:** a machine no route reached ("works by hand") counts like a
  piece off its place (`reproduce._off_rows`), so `:fit` tries longer (the office build's irrigation at 5 cells).
- **The III variant with side rooms** (the same targets as above; no warnings, one network, variant check ok,
  check-bp clean):
  - office (IIIe): `--stretch 4:4:moulded:fit:zone=galley+farm+office:rooms=office --target desks=+1`: fitted to
    6 cells, the office port-side along 2 stations (6 cells, 2 wide at the floor), its door off the corridor, the
    desk at its far end, 4 notch cells filled, sealed share 0.901;
  - suite (IIId): `--stretch 4:4:moulded:fit:zone=galley+farm+suite:rooms=suite --target desks=+1 --target beds=+1`:
    6 cells, bed and desk in the suite, sealed share 0.901;
  - walled across: `...:rooms=office:walls=across`: 7 cells, as before.
- The viewer's "New section's rooms are" (and the Add zone dialog's) offers open, enclosed beside the walk, and
  enclosed across the section. `widen` is command-line only. Not seen by the owner or in game.
- **Step 4's build items are done.** Left: the owner's look and in-game test, when the owner chooses.

### Step 3 carry-over: landing on a machine (built 2026-11-17)
- Pick and place and paste no longer refuse a machine where they land: it is displaced to a place of its own
  (`edit._displace`, the plan's "the displaced block moves to a valid place of its own"). First the place the moved
  group leaves (back along the move, as a step move swaps), else the nearest open place within 8 cells, in the same
  pose, inside the hull (never open to space) and keeping its footing (`walls._stands`: furniture stays on a floor).
  None: refused, naming the block. Each move is a note ("Battery displaced to [7, 1, 1], the nearest open place, 1
  cell away") and the block a manual anchor ("displaced"). A cell a displaced machine took isn't backfilled.
- The viewer's ghost no longer marks a machine's place invalid; hovering says which block will move.
- Not yet: the displaced block's conveyor joints (a build's networks stage rejoins it), a machine moved into
  another room's zone (the plan's room reshaped to hold both), groups displacing groups.
- Tests: `wall_test.py` (a battery placed onto another swaps; pasted onto one, it moves one cell), `bm_test.py`
  (all passed, no browser left).

### Step 3 carry-over: marks surviving a stretch (built 2026-11-17)
- A stretch of a painted or hand-edited ship kept neither: the build's source became the stretched copy in its own
  folder, without the parent's zones.json or manual.json. `stretch._carry_marks` writes them beside the stretched
  blueprint: on the main grid, what lies forward of the cut moves on with it (a zone cell by cell, a hand-placed
  block by its min cell); other grids move whole and keep their cells. A stretch of an unpainted source removes
  stale ones. The note says so ("its marks carried through (1 painted zone, 0 hand-placed blocks; 1 moved on with
  the cut)"); the design cache now also watches zones.json.
- Tests: `stretch_marks_test.py` (two zones at the ends of the III, stretched 2 cells: the forward one moved 2 cells
  along the length, both still on room cells; the unpainted source carries none). A build from a painted parent with
  `--stretch 4:2:moulded` kept the zone, moved, in the built blueprint's zones.json; variant check ok, check-bp clean.

### Step 3 carry-over: the generator acting on painted zones (checked 2026-11-17)
- Already working, never checked end to end: a painted zone is a room label in the analysis of the painted
  generation (corrections.apply_painted), and furnishing ranks a target's own zone first. The III stretched 4 cells
  (no zones), galley and farm painted on the new section, then built with a food processor and a farm plot: each
  went into its painted zone ("furnished 1 food processors in galley"), variant check ok, check-bp clean
  (`research/tools/painted_zone_build_test.py`). On the III without a stretch neither fits anywhere (no spare floor),
  painted or not.
- With these, Step 3's carry-overs (painted zones acting on the generator, pasting onto machines, marks surviving a
  stretch) are done.

### Mirroring settings (the owner's pick, 2026-11-17; queued 2026-10-04)
The design's mirroring as settings, one place shown in both build mode and the generator:
- **Stored** as the owner's corrections, kind `mirror` per axis of the main grid: `{plane (cells), on}`.
- **The analysis:** the mirroring pass takes the owner's setting over its own reading, completed with the plane in
  metres, in the viewer's frame and the skin's score across it (a pass may now hand the owner's value over completed:
  `owner_value`); its own reading is kept beside it, marked corrected.
- **The design** keeps each axis in `plan.mirror` (`design.mirror_settings`: plane, on, owner, skin, role).
- **The generator** (`adjust.Site`): where the owner set the left-right axis, its plane is the pairs' plane, and off
  means additions are one-sided (no pairs at all, whatever a kind's `--symmetry` says). Unset, nothing changes: the
  frame's plane, pairs as before. A build's `--mirror AXIS=on|off[@PLANE]` (auto `mirror:x=off`) goes over it.
- **Build mode's Mirror panel:** opens on the design's mirroring ("The design's mirroring": yours where saved, else
  the analysis's, on where the skin mirrors 80 %); "Save as the design's" keeps the panel's planes and switches as
  the design's settings; "Back to the analysis's" takes them back. The cutaway's planes already took the owner's first.
- **Found and fixed with it: corrections never reached the generator.** `design.extract` analysed the blueprint file,
  and corrections are kept under the source's name, so none applied to builds (room kinds, joins, signs as well as
  mirroring). `analyze.analyse(..., owner=src)` now looks them up by the source. The frigate's two quarters labels
  and one sample's engineering label now reach their builds (the frigate's airlock regression unchanged).
- **And: a generation inherits its design's corrections** (`corrections.load` back through `parent_of`: edits.json
  "source", a build's new `source.json`, zones.json / manual.json "from"), nearest last; so a setting saved in build
  mode (where the viewer's source is the latest generation) holds for the next generation. One taken back on a
  generation is marked "cleared" there.
- **A second axis (built the same day, sun blocks):** an axis other than left-right that the owner switched on
  (saved, or `--mirror y=on@0` for one build; the analysis alone never turns one on) is `Site.extra_mirrors`. A sun
  block's group is mirrored across it too, where the image is the same block, fits and the target takes it: the
  game's mirrored pose first, else the pose reflected (`furnish._reflect_pose`: the game's own mirror of a farm turns
  it to face down across X and into the hull across Y). The group with its images is tried first, then without them
  at the same place, then the next place.
- **Found with it:** on the III the top farm's mirror on the bottom deck finds no route (its port faces the same way
  along the ship, and the lower inside isn't the upper's mirror: 47 %), so a group of all images moved every farm off
  the rows; hence the fallback, and the build with `--mirror y=on@0` places as the default does. A group is now routed
  one block at a time, each route laid before the next is found and the network's joins read again.
- **Not yet:** a second axis for thrusters and machinery, the panel's planes for a main grid turned in the scene (it
  assumes the grid's axes are the scene's, as the analysis button did).

### Hand-chosen stretch cuts (built 2026-11-17; queued 2026-10-04)
- **The stretch vector by hand:** `--stretch AT:CELLS[:moulded]:axis=x+` (an axis of the main grid and the side that
  moves; default the ship's length, forward). AT is a station along that axis; the cut list (`stretch.cuts`,
  `/api/stretch-cuts?axis=`) follows the axis.
- **Honouring mirroring:** a cut on an axis the design mirrors across (the owner's saved mirroring, else the frame's
  left-right axis) is made on the other side too by default, growing the other way (`mirror=both`): both sides grow
  alike and the plane stays put. `mirror=one` cuts one side only; `mirror=both` on an axis that doesn't mirror is
  refused. The second cut is exactly the mirror station or the stretch is refused (`_make_one(exact=True)`).
- **The III across:** `--stretch auto:1:axis=x+` widens it from x -4..4 to -5..5 (stations 3 and -3, the plain copy
  stretch: 12 armour pieces fitted to the profile each side), variant check ok, check-bp clean. A *moulded* sideways
  cut isn't possible on the III: every slice across is crossed by a multi-cell block (refineries, the turret, the
  pistons, thrusters), and a moulded stretch drops straddled cuts.
- **The viewer:** the stretch panel's "Grows along" (its length, x+, x- ...) and "On a mirrored axis" (both sides,
  this side only); the cut list reloads for the axis; saved settings keep both.
- **Not yet:** a cut plane at an angle (only the grid's axes), the cut list's "% from the bow" for other axes (it
  shows the station's share along the axis), moving straddlers aside so a moulded cut can cross them.
- **Tests:** `stretch_axis_test.py` (both sides, one side, the length unchanged, bad axes refused); `bm_test.py`.

### Moulded sideways cuts (the owner's pick, built 2026-11-17)
- **Blocks crossing a moulded cut are moved aside** instead of the cut being dropped: each goes whole with the side
  holding most of it (as the plain stretch's `ahead`); the moulding keeps its cells clear of walls and gives the cells
  its stretched shape would have filled (behind the cut when it went ahead, moved on when it stayed) the same wall or
  air decision as the new section's holes. Its conveyor joints with blocks that went the other way are listed to
  rejoin at build (`stretch.json` "rejoin"; a mirrored pair's second cut carries the first's, moved: `_merge_side`).
  Mechanical bases (pistons, rotors, hinges) aren't moved aside: a cut they cross stays out. A cut no block crosses
  still ranks first (3 points a crossing block, as `candidates` scores it), so length stretches pick as before.
- **Found and fixed: blocks in room air sealing toward the copies.** A cut across the III runs past an inset bed's
  sealed back and doors facing a cryo room or a kitchen; their copies were room air cut off from the room (leaking
  through the flange's passage walls) or air letting the rooms round a door. The copies behind a left-out block in room
  air whose face toward them is sealed are now walled, continuing it; not a block with conveyor ports (the aft cut's
  vent: its line goes on and is rejoined there).
- **Found and fixed: the cube retry skipped the check's networks rule** it shares now (`nets`), and a stretch that
  makes two blocks claim one cell fails (`_overlaps`, checked after every write).
- **The variant check's seal rule for grown hulls:** the share may drop when a room that already leaked grows (the
  III's open aft room, widened: 10 to 18 cells) as long as no more rooms leak and the sealed air didn't shrink.
- **The III widened, moulded:** `--stretch auto:1:moulded:axis=x+ --stage networks=0.7`: stations 0 and its mirror
  (the centre, a cell each way), 51 cells walled where the cut parted rooms, 9 of 9 parted lines rejoined (the last two
  need the networks swap tier), variant check ok (6 rooms, as the source), check-bp clean. Not seen in game.
- **Moulded cuts through pistons (the owner's next pick, built the same day):** a mechanical base crossing the cut is
  moved aside too, going with the side the grid it carries lies on (a flank piston's head and plate reach out past
  the cut: the hull moving on would meet them if the base stayed), and its sub-grids with it as the plain stretch
  moves them. A cut that puts a carried grid's block where a main-grid block stands, more than the source has
  (`_subgrid_clashes`: the III has 11 of its own), fails.
- **The III widened at its flanks, moulded:** `--stretch 3:1:moulded:axis=x+ --stage networks=0.7`: stations 3 and -3,
  the flank pistons and plates moved out, 24 cells walled each side, 2 of 2 parted lines rejoined, sealed share 0.839
  (the source's), one network, check-bp clean. Not seen in game.
- **The plain sideways stretch of the III is now refused:** with its flank pistons going out with what they carry, the
  gaps they leave aren't repaired without moulding (rooms part, lines break). The earlier plain widening (stations
  ±3) passed because the pistons stayed while the hull moved out under their plates, which no check saw then (a
  carried grid meeting the hull: `_subgrid_clashes` sees it now). Widen the III moulded.
- **Regressions:** the III 2381/2381; every stretch, both airlocks and both variants as recorded above;
  `stretch_axis_test.py` (both sides, one side, the centre and the flanks moulded, the plain one refused, bad axes).

### The III's food variant, the owner's rules (2026-11-17)
The owner: "Try using the half-block DLC variants of the O2/Algae farms, add a galley and farm room (farm plot +
irrigation system). Irrigation can go in maintenance/engineering or hidden inside the ship. The farm plots must be
accessible for the player to plant seeds. The farm and galley rooms can both be open to the ship interior like the
office/medbay for OFSV III." And: "The galley must have the food processor block. Any other kitchen block is
decoration."
- **Galley:** its kit is the food processor; kitchens and dispensers are decoration (count 0 in `ZONE_KITS`).
- **Irrigation as machinery:** a machinery kind (`adjust.KINDS["irrigation"]`, placement stage), in the hull's dead
  space or a machinery room, the game's IrrigationSystem when the design has none (a kind's `fallback`). The III has
  neither space left, so it falls back to its zone's floor (the farm), said in a note.
- **Apex farms:** `--style-at family:farms=ApexSurvival` gives the Apex Survival reskins (3x1x1 half-height, the
  conveyor port under the middle cell); furnishing now chooses its block through the build's style preferences
  (`furnish._key_for`), so sun blocks and furnishings follow `--style` / `--style-at`.
- **Found with them:** a reskin's port faces the deck under it. `plugged` and the router let a duct take a one-cell
  wall or passage piece on the hull's outside as well as skin plating (`routing.plating`); the reskins pair left-right
  (their mirrored pose fits), and a pair that can't be fed as one is tried alone at the same place.
- **The build:** `--stretch 4:4:moulded:fit:zone=galley+farm --target "food processors=+1" --target "farm plots=+1"
  --target irrigation=+1 --target "algae farms=+4" --target "oxygen farms=+4" --stage zoning=0.9 --stage
  networks=0.7 --style-at family:farms=ApexSurvival --auto most`: fitted to 6 cells, galley and farm open, food
  processor in the galley, farm plot in the farm and usable in person (the walk reaches it), irrigation in the farm
  (fallback), the 4 oxygen farms on the flange rows, one network, sealed share 0.903, check-bp clean.
- **Open:** 3 of 4 algae farms off the rows. The free row places are over the flange's Passage2Walls (x = ±4), and a
  passage piece is room air (a character stands in it), which the router never takes; so the reskin's under-port has
  no route there. Ways: conveyors over the outside (`--conveyor-outside allow`), wings, or letting a route take a
  passage cell that isn't walked.
- **The walk check** no longer counts algae farms as used in person (they work unattended, as the oxygen farm; the
  Apex ones were listed as blocked on the hull).
- **The void interior** (the owner, on the card about the algae feeds: "it looks like the stretch filled the interior
  with armor block that it could have left as a void/empty space. Rearranging the interior should allow you to run
  conveyor through the floor to the farm plots and irrigation system ... Try to fix this with generation tweaks"):
  - a moulded stretch's `interior=void` (the default; `interior=fill` as before): a parted run of the slice's
    left-out blocks is wall only where a cell faces a room's air or the real outside (across the section; along it,
    the first station facing the slice behind and the last the slice ahead); the rest is left empty. A skin slope
    beside it isn't "outside" (air passes a slope's cell, but the hull is there). Filler armour cubes with solid
    blocks all round are left out of the copies too (`_filler`; none on the III's cut).
  - the variant check doesn't count sealed air the walk never reaches as rooms (both sides), and the route seal
    checks (`Site._unseals`, the sun blocks' `sealed_cells`) count only rooms people walk (`Site.lived`): a duct
    beside a void is fine.
  - irrigation pairs as furnishings do (one-sided by default), and a fallback machine stands near what it serves
    (`KINDS near`: the farm plots).
  - On the III at 4 cells: 75 cells walled (was 90), the rest dead space: a column under the deck each side (x=±2,
    y=-1) and one on the port catwalk level. The build fits to 6 cells: the irrigation hidden in the port column under
    the deck, on the network; the farm plot on the farm section's deck (mid-corridor, passed on both sides); the food
    processor on the galley section's deck at the corridor's edge; the 4 oxygen farms on the flange rows, 2 of 4
    algae farms (the other two on the roof); one network, sealed share 0.895, nothing used in person blocked,
    check-bp clean. Not seen by the owner or in game.
  - Side rooms are made of the same interior beside the corridor, so with walled zones walled "side" the interior
    defaults to "fill" (an explicit `interior=void` still applies): the void columns cut the office's floor to one
    station and the compartments miscounted. The side-room and widening code reads only rooms people walk
    (`_lived`: the air model counts any sealed region with an empty cell as a room, voids included), and a side room
    treats enclosed dead space beside it as sealed (`_side_room`'s outside is the air model's open space).
  - Regressions: the III 2381/2381; every stretch, both airlocks and both side-room variants pass; the fore and aft
    stretches' sealed shares rise (0.885, 0.889) with their sealed voids.
- **Open space, not dead space** (the owner: "I feel like 'void' should fill with air/empty blocks by default, not
  with armor blocks. It only needs a block to fill in case there is an air leak. Open space leaves room and easy
  access for later modifications; both in the generate and in the game."): the void interior's run of left-out cells
  joins one room (the first it meets); a cell is wall only where it would leak (facing the outside, or another room,
  which would merge). Below the joined room's floor it's floor, listed as the stretch's filler (`floors`), so conveyors
  run through the floor and a floor machine may take it (`KINDS` "floor": the irrigation; `_grow`'s displace removes
  the filler).
- **The owner's food rules, more:** "make the food processor prefer to be placed in the farm plot room when there's
  space, and in cramped rooms like OFSV III, place farm plots on top of the irrigation system. In the next variant,
  be sure to have 2 farm plots." The food processor ranks the farm zone (or a room labelled farm) before its galley;
  a farm plot ranks a place on top of an irrigation system first; the irrigation, near the farm plots, may take the
  floor filler under them.
- **Defaults where the interior is needed:** walled side rooms, and a compartment cut into the hull (`--grow
  ...:hull`, an airlock: it needs the hull's thickness beside the walk), make the stretch's interior "fill" unless
  `interior=` says otherwise.
- **The variant with 2 farm plots:** `--stretch 4:4:moulded:fit:zone=galley+farm --target "food processors=+1"
  --target "farm plots=+2" --target irrigation=+1 --target "algae farms=+4" --target "oxygen farms=+4" --stage
  zoning=0.9 --stage networks=0.7 --style-at family:farms=ApexSurvival --auto most`: fits to 8 cells; the food
  processor in the farm, 2 farm plots and the food processor in a row down the corridor's middle (x=0, the walk
  passes both sides), the irrigation in the floor filler beside them (not under them), 3 of 4 algae farms on the
  rows; variant check ok, check-bp clean.
- **Open:** 3 sun farms have no conveyor route (4 networks with machines): with the interior open, a route down the
  hull's side plating would put ducts facing a room's air, which leaks, so the seal check refuses it; the dead space
  routes used before is now room. And the plots and processor stand mid-corridor, not beside it.
- **Regressions:** the III 2381/2381; the stretches, both airlocks (the moulded one with the filled interior) and both
  side-room variants pass.
- **The owner's picks (cards, 2026-11-17): airtight junctions, food blocks beside the walkway.**
  - A route piece swapped into the hull beside a room's air is the full conveyor junction (airtight on all six faces)
    where an armoured duct would seal three (`routing.build_pieces`).
  - Furnishing prefers a place against the ship's own blocks (beside the walkway, not mid-corridor; a piece just
    placed doesn't count as the wall), weighted after keeping to one zone, before ports.
  - The open interior's floor rule applies to every run (a run touching only the room left a pit under the floor),
    with the floor height from any room cell beside it (the III's cut has stairs and small generators there).
  - The irrigation goes first (before the farm plots, which route their own feed down through the floor under them),
    near the farm zone's floor cells beside the ship's armour or walls; a plot stands on it first (its bottom port on
    the irrigation's top port).
- **The variant now:** `... --target "farm plots=+2" ...` (as above): fitted to 6 cells; the irrigation under the
  starboard edge of the farm section (x=2, y=-1), both farm plots on top of it beside the walkway, the food processor
  in the farm room at the port side; the corridor's middle clear; one network, sealed share 0.911, check-bp clean.
  Open: all 4 Apex algae farms on the roof, not the flange rows.

### Phase 3: the selected grid and per-grid fidelity (the owner's pick, built 2026-11-17)
The owner: "It isn't perfect, but let's not get hung up on perfecting that yet. Let's continue onward in the plan."
Phase 3's three unbuilt parts were the selected grid with per-grid fidelity, the crew complement and the ship
complement (read-only); the owner picked the first.
- **Per-grid fidelity in the engine:** the request's stages take "grid:G" (a grid's own master) and "grid:G:STAGE"
  beside the stage overrides; the most specific wins (grid and stage, grid, stage, master; `engine.run`'s `fid`,
  also `ctx["fidelity_of"]`). With no grid named it's the main grid's, so a "grid:0" setting covers what the targets
  do. Each stage runs the main grid as before and every other grid at its own fidelity: kept, or handed to the
  stage's generator by itself (the skin generator works one grid at a time); placement and networks move the main
  grid's blocks only. Block styling judges each block at its own grid's fidelity, so a docked craft can be restyled
  while the carrier is kept exactly.
- **What it can't do yet:** another grid's blocks are all in the modules or docked stage, which has no generator; a
  grid's fidelity below its release keeps them and says so ("grid 1: kept 6 anchors ... can't regenerate yet").
- **The viewer:** Per-stage fidelity has a Grid picker over the design's grid tree (each grid under the one whose
  joint carries it: `/api/design`'s `grid_tree`, the design's grids now record their parent): every grid edits the
  stage overrides, a grid its own fidelity and stage overrides; the request carries them as grid keys, saved settings
  bring them back. The CLI takes them as `--stage grid:1=0.5`, `--stage grid:0:finish=0.9`.
- **Not yet:** the selected grid for knobs and targets (they act on the main grid), a highlight of the selected grid
  in the 3D view, edits to one grid reshaping the grids joined to it.
- **Tests:** `bm_test.py` (the picker lists the grid, its own row, the request's grid keys, back to every grid; all
  passed, no browser left); the III 2381/2381 with grid keys set.

### Phase 3: the complement and berthing (the owner's pick, 2026-11-17)
The owner: "Crew complement, but let's integrate berthing logic into it. Ships may [be] tourist ships and need luxury
rooms and services for passenger guests, others might be cheap/long-distance transport ships with bare essentials or
even just cryopods for passengers. Most may have no passengers at all. Some blueprints may only need crew complement,
or even just a single cockpit depending on the ship class/design. The OFSV IV-VI will experiment with making a bigger
OFSV III fleet variant with larger crew and potentially luxury berthing options (with or without passenger space)."
- **The tiers** (proposed, the owner's card: "use them as defaults"; each a knob of ratios, `passes/berthing.TIERS`):
  - crew: cockpit only (one pilot, no berths); cryo (a pod each); standard (a bed and a pod each, a toilet and
    shower per 4, a galley per 8, one medbay: the III); cabins (standard, each in a private cabin, a bathroom per 2);
  - passengers: none (most ships); cryo transport (a pod each, a toilet per 10); basic transport (a bunk and a seat
    each, a washroom per 6, a food dispenser per 10); luxury (a private cabin each with its own bathroom, a lounge
    per 6, a galley with kitchen and dispensers, a medbay).
- **The analysis first** (the owner's card), the berthing pass (`analyze/passes/berthing.py`, hypotheses kind
  "complement", subjects crew and passengers, the owner's correction over them; a line in the report):
  - the people the berths sleep (a bed and a pod each where there are both, else one each) are the crew, unless they
    outnumber the work stations more than twice over (and one): then the crew is the stations, the rest passengers
    (the Hestia colony ship: a crew of 7, 9 cryo transport);
  - seats alone don't make passengers: only a cabin of them (4 or more in a room that isn't a crew room);
  - cabins: private rooms (quarters, a suite, an office, a cabin) with one bed; en-suite with a bathroom in it;
  - services counted: bathrooms, galley (processors, kitchens, dispensers), medbay, lounge (couches, entertainment).
  - Readings: the III crew 2 standard, no passengers (as the plan has it); the Red Team frigate crew 5 standard; the
    Gallant Cruiser crew 9 standard, 8 passenger seats; the Hestia above; Vesta-family fighters cockpit only.
- **The knobs** (built the same day): `--crew N[:TIER]` (default standard) and `--passengers N[:TIER]` (default
  basic transport), auto entries "crew:N:TIER", "passengers:N:TIER". Before the build they become facility targets
  (`reproduce.complement_targets`): each facility a tier names at least its ratio times the people (a flat "1" is a
  shared service: one on board serves crew and passengers), the passengers' on top of the crew's (the crew as the
  design houses it when no crew is asked for); only rises, and the request's own targets win. Cabins, en-suite
  bathrooms and seats can't be targets yet: noted ("rooms aren't generated from the complement yet").
- **Beds and cryo pods are targets apart** ("beds": a bed; "cryo pods": a pod or cryo room, `BlockCryo` in the key's
  subtype: every bed's type is CryoChamber), counted and furnished apart.
- **Built on the III:** `--crew 4` with a quarters zone: beds 4, cryo pods 4 (cryo rooms), a food processor; one
  network, check-bp clean. `--passengers 4:luxury` with quarters, lounge and galley zones: 6 beds, a couch, a jukebox,
  a kitchen and a food dispenser (the medbay shared), cabins and en-suite noted.
- **Not yet:** cabins and en-suite bathrooms as generated rooms (each a walled side room with a bed: the stretch's
  side rooms), passenger seats as a target, the viewer's knobs (crew, passengers, tiers), the tiers' ratios as knobs.
- **Tests:** `complement_test.py`; the III 2381/2381, both side-room variants (one asks for a bed) as before.
- **Cabins as rooms** (the owner's pick, built the same day): the complement's cabins (the crew's cabins tier, luxury
  passengers: one each) are added to a moulded stretch's zones as "cabin" zones, each walled beside the corridor (a
  side room; `reproduce.with_cabins`), with stretch-to-fit starting long enough for them. The cabin kit is a bed and,
  en-suite, a bathroom (the complement's en-suite is bathrooms on top); a cabin that holds its bed (its bathroom)
  takes no second one. Without a moulded stretch the cabins are noted.
- **Stretch-to-fit counts short targets** too (a cabin's bathroom with no room): a longer section may give room.
- **Built on the III:** `--stretch 4:4:moulded:fit:zone=lounge+galley --passengers 2:luxury`: fitted to 5 cells; 2
  cabins walled beside the corridor with a bed each, a couch and a jukebox in the lounge, a kitchen and a food
  dispenser in the galley; bathrooms 2 of 3 (one cabin's en-suite has no room: the side rooms are one cell wide);
  one network, check-bp clean. Not seen by the owner or in game.
- **The research applies** (the owner: "We researched berthing layouts before, so we should check notes on it."):
  `research/berthing.md` (2026-11-05): rank decides privacy, size the scheme; a berthing scheme per rank (private,
  shared 2-4, racks, hot bunk 1.5-3 sleepers a bed); vanilla beds only; a bunk is two beds stacked (rack rooms 2+
  cells tall); the inset bed is the rack pan (inventory, a wall). The owner's cards: per-rank schemes, "We still need
  to be open minded about the fact that in Space Engineers, many grids may have no place for a character to sit or
  operate the grid locally (perhaps remotely instead, or it could be AI-controlled/automated like a drone). So the
  analysis needs to understand when traditional berthing rules apply, and when it doesn't."; cryo pods per scheme.
- **Crewing** (built the same day; the berthing pass, hypothesis "complement"/"crewing"): live-aboard (walk-in space
  and berths: the berthing rules apply), day crew (walk-in, no berths: they sleep elsewhere), cockpit (a seat that
  flies it, no walk-in space), uncrewed (neither: remote-controlled, AI-automated or nothing), with remote control
  and AI automation aboard noted. The crew tier is the crewing's where berthing doesn't apply.
- **Beds by room** (the per-rank picture): private (one bed in a private room), open (a lone bed in a common room),
  shared (2-4), racks (more). The III: private 1, open 1; the Red Team frigate: private 1, shared 4 (a captain's
  cabin, the crew shared); the Gallant Cruiser: private 7, shared 2. Corpus sample: fighters cockpit, the Vesta
  exploration ship and the Heavy Cruiser Vesta day crew, the survival ship and patrol boat live-aboard on cryo.
- **The per-rank schemes for generation** (the owner's three cards, 2026-11-17: as proposed):
  - ranks: a captain from a crew of 2; officers one per 5 from a crew of 6; the rest crew;
  - schemes by crew size: up to 4 the captain private, the crew shared; 5 to 20 officers private too, the crew
    shared 4 a room; over 20 the crew in racks (stacked beds, rooms 2 cells tall); hot bunk (1.5 sleepers a bed)
    offered as its own tier, never a default; the cabins tier makes everyone private;
  - cryo pods per scheme: private and shared one a person, racks one per 4 berths (a logout bay), hot bunk one a person.
  - `berthing.crew_plan(n, tier)` gives the ranks, the schemes, beds, pods and cabins; the crew's targets take beds and
    pods from it (`TIERS` keeps only what scales with the head count), and the cabins its private ranks need beyond
    the design's own (`berthing.cabins_of_design`: whole rooms labelled private holding one bed, the plan's metres
    turned into the main grid's cells) are walled in the stretch. Racks' stacking isn't generated yet (noted).
  - The III: one cabin already (the captain's), so a crew of 2 adds none. `--crew 8` with quarters and galley zones:
    a captain, an officer, 6 shared; one cabin walled (it took a bathroom); beds 5 of 8, pods 3 of 8 (the corridor
    section has no more floor: stretch-to-fit stopped at 6 cells); one network, check-bp clean.

### Phase 3: the ship complement, read-only half (the owner's pick, built 2026-11-17)
- **The analysis** (`modules.docked`): each docked craft now has its grid index, its length, width and height along the
  carrier's axes, and its place on the hull (the nearest face of the carrier's box and its station), beside how it
  docks and its class and roles. The Stellar Horizon: two mining drones at the left and bottom (stations 0.69 and
  0.6) and a small craft at the top (0.27), all connector-docked inside the hull's bounds (the plan's reading).
- **The changes a build makes** (`reproduce.ship_complement`, on the built blueprint): `--ships N` keeps the N largest
  docked craft (the rest removed, each with the grids its joints carry: `docked_roots`, from the design's grid
  tree), `--remove-ship G`, `--ship-name G=NAME`; the build says what it did ("1 docked craft removed (grids 25), 2
  kept; renamed 15 \"Prospector\""). The fidelity compare then counts the removed craft as differences (expected).
- **The viewer:** the Build panel's Ship complement (hidden without docked craft): each craft's grid, name (editable),
  size and blocks, a remove box, the number to keep; hovering a row gives the analysis's how and where; the request
  and saved settings carry it (`/api/design`'s `ships`).
- **Not yet:** more ships (Phase 5), selecting a ship to change its size or docking, the carrier reshaping for it.
- **Tests:** `ship_complement_test.py`; `bm_test.py` (its pick-and-place drop and paste checks flake now and then on
  pointer timing; reruns pass).
- **Regressions after it:** the III 2381/2381; every stretch, both airlocks and both III variants pass their checks.
  The sealed-face walls move a few numbers a little: the fore stretch's sealed share 0.872 (was 0.878), the aft one's
  0.857 (was 0.865), the moulded airlock's 0.863 (was 0.867); the enclosed office variant now fits at 5 cells (was 6),
  the suite at 6 as before.

### Phase 3: the complement in the viewer (the owner's pick, built 2026-11-17)
- **The Build panel's Crew and passengers:** the crew count and its tier (standard by crew size, cabins, hot bunk,
  cryo pods only, cockpit only), the passenger count and its tier (basic transport, luxury, cryo transport); they go
  out as the `crew:N:TIER` and `passengers:N:TIER` entries `--crew`/`--passengers` make, and a saved or imported
  request puts them back. Blank crew leaves the crew as it is; blank or 0 passengers adds none.
- **The analysis's reading** above the controls (the owner's correction first, if any): how the ship is crewed and
  why, the crew and passengers it houses now with their tiers, and the beds by room. The III: "live-aboard (walk-in
  space and 4 berths); crew 2, standard; passengers 0, none; beds by room: open 1, private 1".
- **Tests:** `bm_test.py` (the request, the summary, a request back into the panel, the reading; all passed twice, no
  browser left).
- **Phase 3's usable surface is done.** Still open from it: targets and knobs on the selected grid, stacked racks,
  passenger seats as a target, the tiers' ratios as knobs.

### Phase 3: targets on the selected grid (the owner's pick, built 2026-11-17)
The plan's rule (2026-10-01): "The selected grid is the one whose knobs, targets and rules the side panel edits."
- **The request:** a grid's parts carry its prefix, as per-grid fidelity's do: targets `grid:G:KEY` (`--target
  grid:15:beds=+2`), entries `grid:G:...` (`--crew grid:15=4:cabins` -> `grid:15:crew:4:cabins`; `--crew` and
  `--passengers` now take several values). The main grid's prefix is dropped (`reproduce.grid_split`).
- **A docked craft is built on its own** (`reproduce.craft_build`) when a target or an entry names it, or a fidelity
  below 1 names a grid of its tree (that last one used to keep it: "can't regenerate yet"):
  - its grid tree is taken out of the source blueprint as one of its own (`build/.../craft-G/bp.sbc`,
    `craft_design`) and analysed as a design (its root is its main grid);
  - it's built with its targets, entries (and the request's `most`/`asymmetric`), its tree's fidelity keys numbered
    as its own build numbers its grids, and the stage overrides;
  - it keeps clear of its carrier: the carrier's blocks within 10 m go into its build as world boxes
    (`engine.run(keep_out=)`), cells nothing is added in (`Site.others`, which every placement respects);
  - after it, a check that nothing it added reaches into the carrier; if anything does, the build pauses, as the
    plan says ("the carrier making room for it isn't built yet: lower its targets");
  - its grids are spliced back into the carrier's blueprint in their slots (`splice`); its targets are reported
    under its grid (`grid:17:cargo`), its log and warnings prefixed "grid 17 (name):" (its warnings' fixes dropped:
    they're its own request's).
- **Not yet:** targets on a joint's sub-grid (refused, said why), the carrier reshaping for a bigger craft, the
  craft's knobs other than targets and crew (stretch, thrust pins, mirroring act on the main grid).
- **Found on the way:** a small grid's fallback blocks were the large-grid ones (a drone's solar panel was
  `LargeBlockColorableSolarPanel`). The fallback is now the block's own small twin, else the family's plainest block
  of that size, else none: the target says there's no block of that size (`furnish._fallback`).
- **The Stellar Horizon's craft are all docked inside the carrier's bounds:** forward thrust on drone 17 fits only
  into the carrier's blocks (each added thruster in 3 to 5 of them, its flame too), so kept clear it adds nothing;
  its solar panels likewise. The splice itself is checked with the drone's unguarded build.
- **The viewer:** the Grid picker moved out of Per-stage fidelity to the top of the Build panel (one control, as the
  plan says). The target table and Crew and passengers are the selected grid's: a docked craft's rows are measured
  on its own design (`/api/grid-rows`), each grid keeps its values, the request and saved settings carry them by
  grid; a joint's sub-grid shows why it has no table; a note lists the craft with targets.
- **Tests:** `grid_targets_test.py` (the split, refusals, `--crew grid:`, the small fallbacks, the keep-out, the
  splice, a whole build with two craft); `grid_targets_ui_test.py` (the picker, a craft's rows, values by grid, the
  request, a joint's sub-grid, a saved request back; no browser left); `bm_test.py` (passes; its paste check
  flaked once).
- **Regressions:** the III 2381/2381; every stretch, both airlocks and both III variants pass their checks and
  check-bp. The stretches' sealed shares are 0.894 (fore) and 0.848 (aft) on the committed code before this
  change as well (not the 0.872 and 0.857 recorded above: a change in between moved them).

### Phase 3: the carrier makes room (the owner's pick and decisions, 2026-11-17)
The plan's rule (2026-10-01): a selected ship changed, "the main grid then tries to make room: reshape the bay, move
the connector, clear the approach, as far as the main grid's fidelity allows."
- **Found first:** a craft's way out has to be judged on the blocks' real shapes, along the carrier's own axes. The
  Stellar Horizon sits turned in the world, and cell boxes overstate thin blocks (its drones sit snug in cradles of
  catwalks, half beams 5 cm from their sides). Swept on the shapes (doors and Gates open) along the carrier's axes:
  drone 17 leaves straight to port, clear; drone 15 to port past 4 catwalks it rests against; craft 25 straight up
  through the hangar roof's two Gates, clear. The keep-out boxes of the last step were world-aligned, so turned
  carriers kept far too much out: they move to the carrier's frame.
- **The owner's decisions:**
  - **What the carrier gives up**, in order: the bay's fittings (catwalks, beams, railings, lights, decor, interior
    walls) at the carrier's swap tier (0.8); machinery (tanks ...) moves at the shift tier (0.6); hull and airtight
    armour never. When that isn't enough, a moulded stretch of the carrier through the bay.
  - **The way out, not a hangar** (exterior bays, cradles, pads): any straight way works, preferably outward away
    from the ship, not cut through it from the opposite side.
  - **The way out, a hangar complement:** each craft needs at least one exit it can circulate to, even if other
    craft must leave the hangar first (a high-density hangar). Clearance for every craft to leave in any order is
    preferred ("a comfortable hangar clearance").
  - **Moving the craft and the carrier's connector** outward along the way out: later, with Phase 5's docking edits.
  - **For Phase 5:** the Stellar Horizon has a single small hangar for a single craft; it could be duplicated as a
    secondary hangar for another craft of the same size.
- **Built in three steps:** (1) the way-out analysis, the keep-out in the carrier's frame, fittings given up;
  (2) machinery moved; (3) the bay stretched.
- **Step 1, built** (`generator/clearance.py`, `reproduce.make_room`):
  - **Shapes in the carrier's frame:** each block's surface points (the walk model's samples of its mesh; a block
    with none, its box) placed by its grid's pose and turned into the carrier's main grid axes, in metres.
  - **The way out** (`exits`): the craft's footprint across each of the carrier's six axes (0.1 m columns, filled
    between its surface, shrunk one column so a snug cradle isn't in the way); a block is in the way when any of its
    points lies in a column more than 0.1 m ahead of the craft's trailing face there. Doors and Gates are open.
    `outward`: the way leads away from the carrier's middle. `leave_order`: the craft leave one after another, each
    by a way clear of the carrier and of the craft still docked; `any_order` says which could leave first.
  - **What the carrier gives up** (`give_up`): catwalks, beams and pipes, railings and trim, lights, neon, interior
    walls at its swap tier (the block's stage on its grid: `--stage grid:0=0.8`); walls, inset lights and neon only
    where they hold no room's air (on its main grid). Everything else is kept: armour, the dock's connector, doors,
    machinery (step 2).
  - **The build** (`make_room`): each craft built on its own, kept out of the carrier's blocks it keeps and of the
    other craft (boxes in the carrier's frame, which `Site` turns into the craft's cells); the fittings its
    additions reach into are given up; then its way out: a craft that had one keeps one, else the fittings in the
    way of one are given up (an outward one first, the fewest); a way that now leads only across the ship, where it
    led outward before, is a warning. Last, every craft leaving in turn: one that could leave and now can't pauses
    the build. Given-up fittings leave the carrier's blueprint (`remove_blocks`). The build says each craft's way
    out ("grid 17 (Mining Drone SH-02): way out left"), and what the carrier gave up.
  - **The keep-out was too big before:** world-aligned boxes around a carrier saved turned in the world (the Stellar
    Horizon's) swell; in the carrier's frame they hold the blocks' shapes (the test: under half the volume). With
    them drone 17's forward thrust x1.3 fits without giving anything up (11.80 of 11.61), where the old keep-out
    let nothing in.
  - **Drone 17, forward thrust doubled:** at the carrier's swap tier it gives up a catwalk wall and a steel catwalk
    (one in the thrusters' way, one in its way out to port) and reaches 17.63 of 17.86; at keep the carrier stays
    whole and the drone reaches 16.1. Its way out to port is kept either way; check-bp finds nothing new.
  - **Drone 15 has no straight way out in the source** (4 catwalks it rests against stand in every way): said, not
    paused; its build would make room the same way.
  - **Tests:** `clearance_test.py` (the ways out, give_up, a high-density bay leaving in order, the drone at both
    tiers), `grid_targets_test.py` (the keep-out's boxes, kept clear).
- **Step 2, built: machinery moved** (`clearance.give_up` "machinery", `reproduce._build`, `adjust` "move:"):
  - At the carrier's shift tier (0.6) its main grid's machinery (tanks, batteries, reactors, containers, refineries,
    assemblers: the target kinds placed inside, `clearance.MOVABLE`) in a grown craft's way, or in its way out, moves.
    Machinery on the carrier's joints (the Stellar Horizon's lift platform) stays.
  - **How:** the carrier is built again without it, a target bringing its kind back to what the carrier had
    (`=N`), and an entry `move:KIND=KEY` so that very block is placed again, unpaired (`sym:machinery=none`), in
    full (no 2 % tolerance for that kind; `adjust.Site.moved`, `_add_kind`). Kept out of that build: every craft
    as built and each one's way out (`clearance.corridor`, the craft's box swept to the carrier's bounds).
  - **When it finds no place** the build says so ("machinery moved out of the docked craft's way: h2 found no new
    place in the carrier ...") with the knobs that would help (a lower fidelity for the carrier's placement, a
    machinery bay, a lower target for the craft); without `--auto most` the build pauses.
  - **On the Stellar Horizon:** drone 15 grown (forward or up, x2) never reaches the carrier's machinery (its beams and
    catwalks are given up instead). Forced into the main grid's hydrogen tank beside it (the test), the tank leaves
    and finds no new place: the carrier has no dead space a large tank fits, and its free pockets don't join a
    conveyor network. On a stretched III (machinery allowed in the hall) a moved locker room is placed again exactly.
  - **Tests:** `clearance_test.py` (the tank moves at shift, not at swap; the forced move, said; move:KIND=KEY on the
    III); the regressions as before.
- **Step 3, built: the bay stretched** (`clearance.bay_stretch`, `reproduce.make_room` and `_build`):
  - **When:** a craft built with the carrier's hull kept out falls short of its targets, and built again with only
    the other craft kept out it does better; what that second build reaches into among the carrier's kept blocks
    (its blocks, and a new thruster's flame cells: a flame mustn't blast the bay's wall) is the hull in its way. At
    the carrier's envelope-stage shift tier (`clearance.STRETCH_STAGE`, 0.6; the owner confirmed the tier, 2026-11-17:
    the same as machinery's) the bay is stretched; at swap or keep the craft stays short.
  - **The stretch:** along the axis the craft grows into the hull, cut just before the first kept block in its way
    (the craft's middle behind the cut plane, so it stays put while the hull beyond moves), by the overlap's depth in
    cells; a moulded stretch, mirrored first where the axis is the design's mirrored one, else on the craft's side
    only. The whole build runs again on the stretched carrier, once (a request with a stretch or growth of its own
    isn't stretched again); if no stretch keeps what a stretch must, the build pauses and says why.
  - **Found on the way:** the keep-out's tolerance was 0.05 cells (2.5 cm on a small grid) where the clash checks
    allow 5 cm, so a small craft's faces that sit a little into its carrier's cells were blocked: now 5 cm both ways.
    And a craft's build and its carrier's rebuild drew new entity ids from the same seed, so they could mint the same
    id (check-bp: duplicate entity ids): each now takes the other's ids as used.
  - **Drone 17, forward thrust tripled** (`--stage grid:0=0.6`): kept, its hull leaves it at 23.74 of 26.79; the bay
    is stretched +1 cell along x+ between cells -6 and -5 on its side only (mirrored, the cut on the other side
    broke rooms), and it reaches 26.82, its way out to port kept, check-bp clean. At swap it stays at 23.74.
  - **Tests:** `clearance_test.py` (the stretch at shift, none at swap).

### Phase 4: the OFSV IV–VI spec, and rank cabins for the IV (the owner's picks, 2026-11-17)
- **The spec** is `research/ofsv-fleet-spec.md`: the owner's two rounds of decisions (roles a mix of the first
  branch's progression and berthing upgrades; crews 6, 7, 8 for now; standard berthing with the captain and officers
  in cabins, everyone on the VI; grown to fit in the III's proportions, add-ons matching its detailing; officers by
  the generator's 1-in-5 ratio; none of the first branch's numbers; the IV first).
- **Rank cabins** (the owner: "the captain's cabin has an office or day room; an officer's has its own bathroom
  and a desk; a crew cabin is a bed and a locker"):
  - each private rank's cabin is a zone of its own (`berthing.CABIN_ZONE`, `cabin_zones`): a captain cabin, officer
    cabins, crew cabins in the cabins tier, a guest cabin for each luxury passenger; the design's own cabins serve
    the captain first, then the officers (the III's quarters are the captain's);
  - their kits (`furnish.ZONE_KITS`): the captain's and an officer's a bed, a desk and a bathroom; a crew cabin a bed
    and a locker; a guest cabin a bed and a bathroom; each cabin takes one of each piece and nothing else (a crew cryo
    pod stays out); the kits add to the complement's targets (`berthing.CABIN_ADDS`);
  - a captain's or officer's cabin takes 2 stations of floor at least (`stretch.ZONE_MIN`).
  - **Fixed on the way:** a cabin whose bed the walk check took back stayed marked as having one, so it never got
    another.
  - **The III with a crew of 6** (stretched to fit): the officer's cabin walled in beside the corridor with its bed,
    desk and own bathroom; the rest of the crew short of beds and pods, as before (the III's corridor section has
    no room for them).
  - **Tests:** `complement_test.py` (the zones by rank, the kits' targets, the build's officer cabin).
- **Proportional growth** (the owner's pick; the owner's decision: height by whole new decks, built after length and
  width):
  - `--stretch AT:CELLS:moulded:fit:prop` grows to fit keeping the source's length-to-width ratio
    (`reproduce._build_prop`, `hull_dims`): each try lengthens (the stretch's cut and its zones) or widens (the best
    moulded cut along the left-right axis, mirrored: a cell each side), whichever lags; the widening goes first in a
    try, so the length stretch's zones are made on the final hull. It stops when no piece is off its preferred place
    or tries stop helping; a hull no cut across keeps whole grows in length alone, said so.
  - **Height can't be a plain cut:** every cut up through the III splits its decks' rooms (6 rooms to 8, sealed share
    0.28). Height comes by whole new decks (a floor, a way up, walled rooms): not built yet.
  - **The III, a crew of 6:** the widened tries (a cell, then two, each side) build and pass, but the only cut across
    that keeps the III whole is at its flanks (station 3; the centre is straddled by the turret), and it gives the
    flank rooms a cell, not floor where beds and pods stand: 8 pieces off at every width, so the fit keeps the
    unwidened hull. The crew's shortfall needs the new decks, or a centre cut once a straddling turret can move.
  - **Tests:** `prop_growth_test.py`.
- **Whole new decks** (`generator/decks.py`; the owner's round 5: on top under the roof, stairs on the walkway and
  ladder shaft blocks where needed, armour floors open over tall rooms, two cells a deck):
  - **The cut** runs above the top deck people walk; everything above it moves up two cells (the roof, what stands on
    it, the grids it carries and docked craft there). A block crossing the cut on the hull's skin (a roof thruster
    reaching down) goes up with the roof and the cells it leaves are walled; one inside (a narrow door two cells tall)
    stays.
  - **Where the deck goes:** only under the source's own roof, and a roof that holds air: the first block above the
    top deck's cell (up through its room's air) must seal its face toward the deck, or have held a sealed room's open
    air under it. A covered column at the covered area's edge (the hull's wall, or inside beside an uncovered or leaky
    one) is the deck's wall through both layers (cubes, walls and panels copied; anything else an armour cube in its
    colour); the rest take the design's floor block and air. Where nothing moved up over a deck column, the roof is
    patched with a cube.
  - **The way up:** stairs (the design's own, two climbing the two cells, turned to climb by their mesh) on a walk
    cell of the top deck that keeps its walk whole, quiet places first, else a ladder shaft two high. Each is built
    and checked in turn (`verify.variant_check`): the walk model has the last word.
  - **Side files carried:** a length stretch's zones (`grow.json`) and floor filler and lines to rejoin
    (`stretch.json`) go into the deck's folder, cells above the cut moved up; the deck records the compartments it
    added (0 when its stairwell joins it to the room below).
  - **Asked for** with `--decks N` or `--stretch ...:decks=N`; with `:fit:prop` a deck is added when the hull's height
    lags its proportions most and a deck brings it closer (`hull_height`: the hull's armour and walls, not masts).
  - **Found on the way, each fixed and rechecked:** a deck reaching past the roof (the bow's canopy is its own roof),
    the outside read as the flood's leaky space (most columns walls), roofs judged airtight whole (slopes and panels
    "leaky"), a leaky solar panel over a shower, a roof thruster left standing in the deck, the quarters' narrow door
    moved up with the roof (the quarters sealed off), the length step carrying the deck request.
  - **The III as it is takes no deck:** its top deck is a one-cell corridor and its rooms; every way up (only the hall's
    crossing) cuts the quarters off, and the build says so. **Stretched 4 cells first, it does:** 44 floor cells, the
    hull's wall raised in 48 columns, stairs in the new section's open space; the build's variant check ok (sealed
    share 0.93, every block usable), check-bp clean.
  - **Not yet:** the deck's raised walls are cube columns (the long edges' chamfers stop under the deck, and the bow
    and stern step up to it): the owner's rule that add-ons match the hull's finer details needs the transition rules;
    floors left open over a tall room (the production room, next); rooms or zones on the new deck.
  - **Tests:** `decks_test.py`.
- **Upgrade modules** (`stages/upgrades.py`; the owner, 2026-11-18: every port, a mix, the numbers a knob and not a
  rule, only the ports' alignment a rule):
  - **Upgrade ports** are the game's model dummies `detector_upgrade_*` (`Block.upgrade_ports`): each on the face its
    position reaches furthest toward, in the block's cell there. The industrial refinery has 8 on its back (2 x 4), the
    industrial assembler 8 on three faces, a module 2 along its length.
  - **A module fits** where each of its own ports stands in front of one of the machine's, facing it (the cell plus the
    port's direction, the directions opposite); it's placed only with all its ports aligned, on cells that are free,
    not another grid's and not the walk.
  - **The knob:** `--upgrades FAMILY=MOD[:SHARE]+...` (refineries, assemblers or all; productivity, effectiveness,
    energy), auto entries `upgrades:...`: each machine's module places filled in turn, the kinds dealt by their
    shares. No knob, no modules. The OFSV spec's mix: refineries effectiveness+productivity, assemblers
    productivity+energy.
  - **On the III as it is** no module fits (its refineries and assemblers are packed in): said, 32 ports free. The
    production room gives them room.
  - **Tests:** `upgrades_test.py` (a stand-in site: 4 modules on each machine's 8 ports, the mix dealt, every port
    aligned, a blocked pair's module left out).
- **The production room, in progress** (the owner's round 6: amidships in the stretch, 4 cells tall, the industrial
  machines one for one, every upgrade port filled, the large container as the wall to engineering):
  - **Built:**
    - **Tall zones** (`decks.TALL`: production): a deck leaves its floor out over the zone's columns and the zone goes
      up through both new layers (`grow.json`), so a production zone in a moulded stretch (the engineering and crew
      levels, open) is 4 cells tall under the new deck.
    - **Stairs from any level:** from the top deck (two steps) or from a tall room's floor below it (three), each step
      under the new deck's air, the floor layer left open over the steps, landing on deck floor; occupancy above the cut
      judged after the roof moves up.
    - **`--replace KIND=KEY`** (auto `replace:KIND=KEY`): the design's machines of a kind taken out, the same capacity
      placed again as that block in full (`move:`), a production zone ranked before any dead space for refineries and
      assemblers (`adjust.PRODUCTION_KINDS`); the space a removed machine held air in keeps a shell of armour wherever
      it meets anything but an airtight block (the III's refineries lie against the keel among thrusters and slopes:
      without it the sealed share fell to 0.12).
  - **Where it stands:** on the III stretched 4 or 6 cells with a production zone and a deck, the industrial assemblers
    go in (2 of 2), sealed share 0.94, check-bp clean; the industrial refineries (2 x 4 x 2, standing) find no place.
    The trace: the room is 4 tall only in its inner columns (the deck raises the hull's wall at its sides), and the
    walkway's catwalk bridge crosses it at the crew level (x 0, another block at x 1), so no 2 x 2 footprint stands four
    cells clear. As a side room beside the walkway (`rooms=production`, the owner's rule for added rooms), the deck
    then finds no way up but the hall's crossing (which cuts the quarters off).
  - **The owner's decision (2026-11-18): the walkway crosses the room as a mezzanine,** a grated catwalk bridge over
    the production floor, the section widened so the refineries stand beside it.
  - **Flank features centred as the hull grows** (the owner, 2026-11-18; `decks.py`): a thruster pushing sideways,
    or a joint base on the side carrying its grid out to the side, below the cut, rises by half the deck, trading places
    with the single-cell wall piece above it (its carried grids with it); anything else above leaves it where it is and
    the deck says so. On the III none can: its side thrusters sit under crew-deck rooms (a shower, a door, a corridor
    above them), and its flank pistons carry their connectors up or down, not out (the bow's plate pistons, at first
    caught by a looser test, now stay). Centring the III's side thrusters needs the blocks above them moved: open.
- **The bulge** (`generator/bulge.py`, `--stretch ...:zone=production:bulge=N`; the owner: "more of a 'bulge' for the
  growth than purely straight-extruded hull walls", the production section widened for layout B):
  - a width stretch confined to the stations the zone takes: on each side, beyond the zone's outermost air column,
    everything moves out N cells (the side, the flange, what they carry), the cut's slice copied into the gap; the end
    rows keep the old side's line closed too (a bow slope beyond the bulge doesn't hold air on its inner face: the
    first try leaked, sealed share 0.16); the cell beside the moved side fore and aft takes a fitted 45-degree wedge
    in its colour; the zone and the side files carried and the zone widened. It runs after the length stretch and
    before any deck, so the deck raises the bulged sides too.
  - **The III, production section bulged +1:** the zone 7 cells across (x -3..3), stations -2..3; the whole pipeline
    (stretch, bulge, deck, the industrial machines replacing the old, the module mix) builds: refineries and
    assemblers 2 of 2, 3 modules placed (2 productivity, 1 effectiveness; 26 ports free), sealed share 0.957, variant
    check ok, check-bp clean. Its look not seen yet (the headless render came out blank; shown on the shared viewer).
  - **Tests:** `bulge_test.py`.
- **Layout B in the production room** (`stages/production.py`; the owner's pairing and layout plates): when both the
  refineries and the assemblers are replaced and a production zone exists, the pairs are placed across the room's
  middle column (the walkway's bridge) as [assembler | refinery] aisle [refinery | assembler], the plate's front toward
  the bow, on the first two-cell row along the room whose cells are free or hold only interior structure a stretch or a
  deck put inside the room (panels, walls, catwalks, armour wholly within its columns: cleared); a full-width grated
  catwalk one cell up across the pairs' fronts and along the aisle; the backs left for the modules.
  - **The III:** laid out in rows -1..0, 4 copied interior pieces cleared, 5 catwalk pieces; 5 modules (3 productivity,
    2 effectiveness; 22 ports free); sealed share 0.958, variant check ok, check-bp clean.
  - **Up to the deck** (the owner: half stairs from the refineries' top, a ladder shaft joining the decks, sharing a
    wall to make room): a catwalk at the refineries' top level from the pairs' front corners along the aisle to the
    room's nearer end, a half stair there onto the deck's floor beyond the room; with a tall room the deck's way up is
    a ladder shaft built into a single-cell wall piece beside the walk (the piece taken out), before any free-standing
    shaft or stairs (`decks._wall_shaft_sites`). The III: the shaft in the hall's side wall at (-1, 1, 6); 13 catwalk
    pieces, the half stair at the room's end; 3 modules (the top catwalk takes some port faces); sealed share 0.957,
    variant check ok, check-bp clean.
  - **Farm plots** (round 8): the production kit takes 2 farm plots and an irrigation system; the upgrade modules
    are fitted right after the layout places the machines, so the furnishing doesn't take their ports (2 farm plots,
    1 irrigation, 3 modules).
  - **Guard rails** (round 8: guard rails where circulation ends instead of connecting): each catwalk's sides that
    drop into open air (no block beside it, none under that neighbour; found before anything is added) are railed: the
    grated piece whose railings stand on exactly those sides (`production.rail_sides`, from the mesh: voxels a metre
    up along an edge), never railing a side that connects; the grated set has no single-railing piece, so a drop it
    leaves open takes the vanilla edge railing (RailingStraight, the catwalks' own railing style) in the open cell
    beside it, its rail on the shared edge. The III: 10 edge railings along the catwalks' bow side.
  - **Not yet:** every port filled.
  - **Tests:** `production_test.py` (farm plots, guard rails).
- **The refineries face each other; the hull 1 up + 1 down; the bridge** (the owner, 2026-11-18, after viewing):
  - **Layout B turned** (`stages/production.py`): each pair is the owner's pairing plate turned so the refinery's
    front faces the aisle and its rear (all 8 upgrade ports) faces the hull's side; the assembler beside it along the
    length, facing the aisle too (port side aft of its refinery, starboard fore: the pair turned 180 degrees). The
    cells in front of the specced machines' upgrade ports are kept clear of catwalks and railings (and recorded,
    `site.port_fronts`); the modules are fitted right after. The III, 6 cells: 11 modules (was 3).
  - **Circulation:** a catwalk a cell up along the aisle between the pairs; the top level (the refineries' tops) along
    the aisle the room's whole length; at each end, the walk beyond at that level (a door, a catwalk, stairs, or
    floor) makes it a bridge; only with neither end on the walk does a half stair climb to a deck's floor a level up.
  - **Height, 1 up + 1 down** (`bulge.py` axis "height", `--stretch ...:bulgeh=N`): the section's hull cut through its
    middle layer; above it everything moves up, below it down (the roof, the keel, the flanges' Passage2Walls with
    their solar: one wing), the middle layer's structure copied into the gaps (doors, lights and machines once only),
    the zone taller (the production room 4 cells: the refineries' top level is the crew deck's level, so the aisle's
    top catwalk carries the crew deck across). At the ends, an outside slope whose face would let air into the
    section becomes a full cube (the step's face); the bulge's own check holds rooms and sealing, the walk is the
    build's (a deck crossing the section steps until the layout's bridge).
  - **The III, 6 cells, `zone=production:bulge=1:bulgeh=1`:** the bridge with the walk at both ends (the crew deck
    walkable straight across), 11 modules, 2 farm plots, sealed share 0.949, variant check ok, check-bp clean. The
    room's ground floor is reached only by the refineries' own stairs, which the walk model doesn't climb (to check in
    game).
  - **Tests:** `production_test.py` (the bridge, the height bulge, 8 modules at least), `bulge_test.py` (the hull 2
    taller, the flanges' walls and solar in the section moved out together).
- **The new deck's rooms** (the owner's round 8 and cards, 2026-11-18: crew quarters, a galley and a mess hall on
  the new deck; the galley open onto the mess hall; the old beds move up; the mess hall a lounge: corner-desk tables in
  the middle, desks at the windows, couches):
  - **Zoning** (`generator/deckrooms.py`, `--stretch ...:decks=N:deckzones=quarters+galley+mess hall`): after the deck
    is built, a copy in its own folder (`zones-...`) is zoned. The deck's room level, its walk only (air nobody walks
    is no room), a tall room's whole footprint left out (its machines rise through the deck there), the part a way up
    lands in. The walled zones (the quarters) take stations from the end where they come out widest (floor per
    station: not a tapering bow), never a station holding a way up's column or landing (the cell beside its top) or
    the edge of a tall room's void, a station more for their wall; the open zones (galley, then the mess hall) take
    the rest. The quarters are walled across with a door where the walk crosses (`stretch._enclose`).
  - **Their kits as targets** (`deckrooms.ADDS`): the galley a food processor and a kitchen, the mess hall 2 couches
    (`furnish.ZONE_KITS["mess hall"]`); the request's own targets win.
  - **Relocation** (`--relocate TARGET`, auto `relocate:...`; `adjust`): the design's pieces of a furnishing target
    (not hand-placed, not in a cabin, not already in their zone's compartment) are taken out and asked back in full,
    their zone first; where they held air in, a shell of armour (`adjust._air_shell`, shared with `replace:`).
  - **The mess hall** (`stages/mess.py`, before its kit): 2x2 tables of four corner desks (LargeBlockDeskCorner, each
    turned by its mesh with its quarter of tabletop to the shared centre), the room's middle first, each corner with a
    free side outward; then desks (LargeBlockDesk, Forward to the table side) on free floor beside the hull's plain
    armour cube, facing it, the cube made a window (Window1x1Face, airtight, its pane by mesh on the outer face).
    Every piece keeps the galley's and mess hall's free floor in one piece and stays off a way up's landing. Knobs:
    `mess:tables=N` (2), `mess:desks=N` (4), `mess:windows=no`.
  - **The III, 6 cells, production + deck zoned:** quarters 11 cells (the 2 old inset beds moved up, their old cells
    armoured), galley (food processor, kitchen), mess hall (2 couches, a window desk); 7 rooms, variant check ok,
    check-bp clean. The stern part of a III-sized deck is too small for a table with a free side at every chair once
    the ladder's landing is kept clear: the IV's growth gives the room.
  - **Found:** layout B's starboard refinery (x 1..2, four cells tall) rises through the deck where the hall's walkway
    and the deck's strip beside the void run, so the deck's bow end beyond the production room is cut off from its
    stern part (zoned out for now). **Open, the owner's call:** a deck-level bridge across the void.
  - **Tests:** `deckrooms_test.py`.
- **The cryo room and mixed pod styles** (the owner, 2026-11-18: "Replace the cryopods with a cryoroom", "Mix the
  cryopod styles as well"; card: a room of its own; the Cryo Room (Decor 3) and the vanilla Cryo Chamber):
  - **A cryo room zone** (`reproduce.cryo_room`): when the crew asked for keeps more pods than the design has, a
    "cryo room" is walled beside the corridor in the moulded stretch (as the cabins are; 2 stations of floor at
    least); the crew's pods go there first (`furnish.ZONE`, its kit).
  - **The mix knob** (`--mix TARGET=KEY+KEY`, auto `mix:...`; `furnish.mix_cycle`): a target's pieces dealt from
    those blocks in turn (each the target's own size, so the places found fit them). The OFSV spec's setting: cryo
    pods = Cryo Chamber + Cryo Room.
  - **The III with a crew of 6** (stretched to fit, 6 cells): the officer's cabin (bed, desk, bathroom) and the cryo
    room walled in; beds 6 of 6, cryo pods 6 of 6 (the 4 new ones in the cryo room, Chamber and Room in turn), desks
    2 of 2, bathrooms 3 of 4; variant check ok, check-bp clean.
  - **Tests:** `complement_test.py`.
  - **Next:** the room's sides 4 cells tall (the deck's wall only at the hull's true edge), the section widened for
    the refineries beside the bridge, then the refineries, the modules on every port, grated catwalks at the upper level, the container as the
    wall to engineering.
- **The IV batch, all items in one request** (the owner's cards, 2026-11-19: two stretches, the living section 1 up +
  1 down; "why did the bottom flange move, but not the top flange? That feels like part of the problem and a bug"):
  - **Several stretches in one request** (`--stretch "A | B"`, `reproduce.stretch_arg`): each cut where the hull suits
    it, every station read on the source's hull (a later cut's station moved past an earlier cut's new cells, same
    axis only; `stretch.make(..., info=)` says where it cut). Bulge and bulgeh act on each stretch's own zones (the
    production zone, else all of them joined with "+": `bulge.bulge` takes "a+b"); cockpit, decks and deckzones on
    the whole ship; fit and prop single-stretch only. A second stretch keeps the first's side files: its zoned
    compartments (`stretch._zone` carries the source's grow.json, cells beyond the cut moved on, marked "carried" so
    the later stretch neither walls nor levels them) and its floor lines to rejoin (`_merge_side` from the source; the
    mirrored cut's explicit merge folded into it). Helps any grown or stretched source stretched again.
  - **An open interior** (`--stretch ...:interior=open`, `stretch._open_interior`): the new section's interior on the
    walk's level opened into its zones out to the hull's skin (one-cell armour of any shape and the void's dead space;
    never the skin, another room's air, a machine or door; only where every face the opened cells show seals; walled
    zones walls=across). A narrow corridor through a filled hull becomes rooms as wide as the hull.
  - **Height bulge for rooms on a deck** (`bulge.py`): a tall zone (decks.TALL, production) still grows through its
    own middle row; other zones grow up from their top row and down from the floor under them, so their floor stays
    level with the deck beyond (a single cut row put the living rooms' floor a step below the corridor). What sticks
    out of the hull on a cut row (a flange, open space above or below it, no face on a room's air) moves out with the
    half of the hull it's on, as its twin across the middle does: the owner's top flange. At the ends, a slope facing
    a room's air is squared at any height (a room grown past the band's top leaked at the fore end: `bulge_test`).
  - **Zone levelling is opt-in** (`--stretch ...:level=walk`): flooring a zone to the walk's level walled a block off
    from its user in q6 (the office at station 4, usable 16 of 17), so the regression's cut moved to station 3.
  - **Dead space counts as dead space** (`verify.variant_check`): an unreached pocket of 4 cells or fewer is no room
    even when it's open (a replaced machine's cells, a conveyor duct laid beside them); the sealed share still counts it.
  - **No galley minimum:** `ZONE_MIN` keeps production 4 (layout B's rows), quarters 2, mess hall 3 (a 2x2 table with
    free sides); the galley's kit fits one station, so a galley minimum only cost q6/q7 a cell.
  - **The IV request** (`research/tools/ofsv_iv_test.py`): `4:6:moulded:zone=production:bulge=1:bulgeh=1:cockpit=5 |
    9:9:moulded:zone=quarters+galley+mess hall:rooms=quarters:walls=across:interior=open:bulge=1:bulgeh=1`, refineries
    and assemblers industrial with their modules, farms 4 + 4, solar twice the III's, the old beds relocated. Every
    item passes together: layout B with the bridge, 8+ modules, both sections 1 up + 1 down with their flanges moved
    out, the cockpit 5 wide, the living rooms 2 tall on the deck's level (quarters walled, the galley open onto the
    mess hall: a table and window desks, couches), variant check ok, check-bp clean. Untested in game.
  - **Tests:** `stretch_multi_test.py` (A | B, the carried zone), `ofsv_iv_test.py`, `bulge_test.py`; the full
    regression set as recorded (q1 2381/2381).
- **Windows, thrusters' flames, the helm as skin** (the owner, 2026-11-19, after viewing the IV: "Those corner window
  panes don't work there"; "what happened to the side thrusters?"; "Can we treat helm blocks like valid skin, so that
  when the cockpit is widened, it uses helm blocks instead of armor?"):
  - **The mess hall's window** (`stages/mess.window_key`, knob `mess:window=SUBTYPE`): a flat pane, the design's own
    flat window when it has one, else Window1x1Flat (Window1x1Face is the game's corner face piece).
  - **Flames kept clear by a bulge** (`bulge._flames`): the end chamfers never go in a thruster's flame (adjust.FLAME
    cells ahead of its nozzle, where the bulge leaves the thruster); a thruster straddling a widened room's end moves
    out whole with its side (as a piston does) instead of staying behind the moved-out hull. The IV had 2 of 4 side
    thrusters a side behind the production and living sections' chamfers, and the bow's 2 outer forward thrusters
    behind the widened cockpit's sides.
  - **A helm's set as skin** (`bulge.cockpit`, `HELM_STRAIGHT`, `bulge(..., gap_piece=)`): a helm of a modular set
    (the Bridge Helm) widens in its own pieces: its corners (Bridge Corner 2x1 Base) move out with the walls, the gap
    beside the helm takes the set's straight canopy piece in the helm's pose (Bridge Floor, the helm's profile without
    the console; Bridge Floorless beside floorless corners); only the helm and its button panel stay. A widened room's
    face is capped only where it lets air out (`_seal_room`: the helm's canopy seals its top).
  - **Tests:** `ofsv_iv_test.py` (flat panes, the helm row in helm pieces, every thruster's flame as clear as the
    source's), `bulge_test.py` (chamfers, or cells left open for a flame).
- **Smoothness for growth; manual steps in the chain** (the owner, 2026-11-19: "a setting for the hull/skin of the SE
  Generator to improve the growth function based on how the Lormar achieved its smoothed edges"; "oddly placed
  full-size blocks in front of the cockpit": the nose's 1:2 tips should widen, the corner tips out at the edges like
  the flanges, the gap the tip in front of the helm; "allow the specced build chain ... manual steps as if done
  through build-mode"):
  - **The Lormar's way** (`sketch.py`, the lathe and `armour()`, plan entries "Sketch 13" and "Sketch 14"): the hull
    drawn as a target of N^3 samples a cell, its faces one plane at a slope the pieces make (axis, 1:2, 1:1, 2:1,
    through cell corners, a chamfer's drop 2 units: 1:2), each skin cell then given the piece that fills its target
    best, plain pieces cheaper than fussy ones. 1:1 chamfers put pyramids on 1:2 faces; 2 is clean.
  - **`--stretch ...:smooth=N`** (0 to 3, default 0: as before; `bulge(..., smooth=)`, `bulge.cockpit(..., smooth=)`):
    from 1, a gap a bulge opens on the hull's skin takes the swept profile of the cut's piece (`_sweep`: a corner's
    profile made straight), fitted by the armour fitter (`lib/armorfit`); a machine in the skin at the cut (the
    drill's ore detector) is a full cell, the surface going on flush with its face, and a block of several cells at
    the cut has its gaps filled too (inside: hull); an end's chamfer is one plane N cells along a cell of step (2:
    the 1:2 Slope2Base and Tip), leaning only on armour that stays (not a piston moving out); a cell a moved piston
    leaves is backfilled only where embedded (4 of 6 neighbours, as build mode); the cockpit's widening reaches
    through the nose ahead of the helm. The III's nose at 5 wide: corner tip, five 1:2 tips, corner tip in front of
    the helm row; below, the side tips out at the edges and the flat face of the drill's housing carried on.
  - **Manual steps** (`--stretch "... | edits=FILE[:after=STEP]"`, `reproduce._manual_step`): a build-mode edit list
    (edit.apply's) applied after the stretches, the bulges, the cockpit, the decks (the default) or the build (the
    built blueprint, before its variant check and check-bp); the chain's side files go with it, its blocks are manual
    anchors as in build mode. A minor issue fixed by hand, the chain's later steps built on.
  - **Tests:** `manual_step_test.py`, `ofsv_iv_test.py` (smooth 2: the nose ahead of the helm row its 1:2 tips).
  - **Smooth 2 is the default** (the owner's card, 2026-11-19: "Default 2"; `bulge.SMOOTH`): every bulge and
    cockpit widening gets the fitted skin unless a request says `smooth=0`. The chamfer's line may lean on any block
    that stays (a side thruster too: its flame then keeps the cell open, as the build's rule), not only armour.
    The III's regressions don't bulge (unchanged); the bulge, production, deck-room and IV tests pass on the default.
  - **Next batch** (the owner's card, 2026-11-19: "Yes, next batch"): the smoothing reaches the length stretch too,
    together with the IV's item 6 (better angled armour, the Lormar's 1:2 practice). Found so far: the length
    stretch already holds each piece's face profile through its copies (`stretch._extruded`), so its copies are the
    Lormar's sweep; what differs is the piece set (`shapes.nearest` picks fussy pieces where the fitter takes plain
    ones: SlopeTransition for a Corner2Base's face, SquareSlopedCornerTip, RoundSlope) and the aft cut's flange
    tips extruded as 1:2 ridges (the III's aft profile the owner liked, 2026-10-03: kept unless the owner says).
- **Item 6, better angled armour: the grown skin's seams** (2026-11-19, the batch with the length stretch):
  - **The measure** (`generator/seams.py`): two touching single-cell armour pieces on the skin whose shared faces
    differ in more than a quarter of the face (a step or ridge). The Lormar's fitted hull has next to none; the III
    has 19 of its own (its bow's and stern's 1:2 corners), the IV build had 129.
  - **The length stretch adds next to none** (the III at station 4: 0; the frigate +6; the aft cut at 9: +16, the flange
    tips' extruded 1:2 ridges the owner liked): its copies hold each piece's face (`_extruded`), the Lormar's sweep.
  - **The bulge made most of them**, three causes, each fixed generically for smooth >= 1 (bulge.py):
    - the hull's edge on a cut row (the keel's and roof's slope, a 1:2 tip outside it) was kept and swept across the
      gap: a slope swept sideways is a half block, a step. Now the edge (up to `EDGE` pieces inward whose face toward
      the gap isn't full) moves out with its side, as the flanges do, and the cells it leaves carry the profile of
      the first full-faced piece inside it; faces on a room's air must stay sealed (`air.seals`, the fill's lattice);
    - the gap's sweep held a piece's mean line, now its face toward the gap (`_sweep(occ, ka, s)`, the mean only where
      the face is empty or seals less);
    - `_seal_ends` squared every end slope toward the bulge's band, outside air included: now only toward a room's
      air or enclosed cells (the moved edge's slopes stay slopes at the step).
    The section's cross-section now carries the source's profile out (the IV's living section: slope, flat roof,
    slope; the production section the same); the IV's seams 129 -> 74.
  - **Tried and dropped:** a refit pass after the chain closing seams pair by pair (closest piece whose faces meet):
    it turned the nose's 1:2 tips into inverted square corners and broke the mirror symmetry; and a fit to the hull's
    voxel volume smoothed at a radius, which rounds deliberate corners. Fixing the growth at its source was cleaner.
  - **Left:** the sections' ends (where the widened profile steps back: a 3D corner the chamfer doesn't shape yet),
    the nose (the cockpit's widening meets the production section's bow end and the III's carried corner tips), the
    living section's aft join (z 8-10). Tests: `bulge_test.py` (smooth no more seams than smooth 0, both axes),
    `ofsv_iv_test.py` (74 at most).
- **The IV's exterior, round 9** (the owner's notes and card, 2026-11-19; spec: `ofsv-fleet-spec.md`): one request,
  `ofsv_iv_test.py`, 31 checks pass. All generator input, no build-mode corrections.
  - **The viewer** (asked first): the View tab highlights stations (a list, the ranked cuts, the zones' spans, a
    ruler), and "Screens and lights" lights every block's emissive parts as the game does (`emissive.py`).
  - **A station range grows** (`--stretch ...:bulge=N@A..B`, `bulgeh=N@A..B`; the card's pick): the source's stations,
    carried past the cuts as a station is. Cut as a zone of the *sealed* rooms there would be (their outermost
    columns; up from their top row, down from under their floor), else through the hull's middle between rows no
    block crosses. Tried first: the middle always (it parted the stern airlock's walkway and lifted its floor
    against the living section's door) and every room (a nook between the stern's catwalks counted, keeping the roof
    from moving). Where nothing beyond the range's end would move (the tail's antenna), the range runs on to the
    hull's end; a gap cell at its ends facing a room's air takes armour (`_seal_room_ends`). Helps any blueprint: a
    hull grown over any stations, no zone needed.
  - **Fittings ride with the skin** (generic, every bulge): a thruster crossing a cut, its flame facing out that way
    (flush with the roof), moves out whole and the cell it leaves is hull; a chamfer keeps clear of a light's or
    camera's face as of a thruster's flame (the IV's inset light at station 9 had been covered by the living
    section's end chamfer). The end step's face is squared only where the neighbouring station doesn't enclose the
    section column by column (a bigger neighbour shows no step). Helps every bulge with fittings on its skin.
  - **Added thrusters reclaim freed places** with the existing rules (a bank's nozzle plane, the flame clear): the IV
    with forward thrust x1.2 puts its four new rear thrusters where the stern's growth freed room, none behind a
    thruster that moved out.
  - **Solar wings:** the existing `--sun-wings N` in the IV request; the panels continue the flange rows outward a
    column at a time, mirrored four ways (scoring already prefers the design's own sun planes).
  - **Farms, neck first:** a new knob, `--sun-place KIND=neck+sides` (`sunplace:` in auto), ranked above the design's
    own sun planes; "neck" is the hull's waist (`furnish.waist`: stations narrower than the hull fore and aft of them,
    sun blocks not counted), so it follows the hull when a section grows. On the IV the neck's sides are the flange
    passages' outer walls, whose open face holds no sun block: the farms go on the sides facing outward and the build
    warns, naming the refusals and the knob. Helps any design whose farms or panels belong at a waist.
  - **Seams:** 102 (74 before): the stern's growth adds its own at z 7-11, and 11 of the III's own on the production
    roof are no longer hidden under the farms' ducts. Fore of the living section's end: 51 (the 11 among them).
  - **Open:** the aft ridges question (station 9's extruded 1:2 ridges), and item 6's leftovers (the sections' ends,
    the nose, the stern's joins).
- **The IV's exterior, round 10** (the owner's notes on round 9 and the card, 2026-11-19; spec:
  `ofsv-fleet-spec.md`): `ofsv_iv_test.py`, all generator input.
  - **Stern undone to width only** (the card: "width only, middle"): `bulge=1@9..12` alone. A width range now always
    cuts through the hull's middle (the rooms cut moved the hydrogen thrusters but not the ion ones), carries a room's
    floor across the gap (the stern airlock's locker stays reachable) and copies catwalks into it. The rear ion and
    hydrogen thrusters move out a cell together.
  - **No block joins nothing** (the owner: station 10's yellow cubes beside the 45-degree armour had no connection):
    the bulge drops placed pieces with no mounted face meeting a neighbour's (`bulge._drop_loose`), and
    `verify.loose` makes it a check-bp problem. `blockfaces.coverage` now reads a mount point's range either way
    round (the game's Window1x1Flat strips run StartX 1.0 to EndX 0.9; read as negative, the mess hall's windows
    looked loose) and reads closed `<MountPoint ...></MountPoint>` tags (the Contact pack's angled floodlights read
    as having none). The check found one real defect elsewhere: the carrier's bay stretch (`clearance_test.py`)
    rejoined a parted conveyor line with a pipe corner whose face had no mount points where a gyro's only mounted
    face met it. A route piece that would leave a neighbour joined by nothing is now a junction
    (`routing._strands`), as beside room air. Helps every build: a floating block is now an error, not a surprise in
    game.
  - **Farms on the neck's flanges, pointing out; panels to the fore and aft flanges** (the card: the neck's flanges,
    10 of each kind). New knobs: `--sun-place` takes `flanges` (on top or underneath, in the hull's two outermost
    columns) and `not-PLACE` (never there); `--sun-point KIND=out|along` (a long block's length across the ship or
    along it). A block pointing out is held by its inner end, as a fin. Where a gap lies between that end and the
    hull, its feed's first conveyor piece fills it and holds it: the air check doesn't count the gap as a pocket,
    and the place is refused if the route doesn't fill it. Relocated sun blocks shell only cells beside room air
    (`_air_shell(outside=True)`), and the freed cells count as outside. Helps any design whose farms or panels stand
    off a waist, a flange or a fin.
  - **The neck holds 16, not 20:** 4 stations (z -4..-1; z -5 is the production section's end chamfer) on 4 flanges.
    All 16 places are filled, mirrored both ways (10 oxygen, 6 algae), every farm on the turrets' conveyor network,
    fed from the flange layer (inside the neck, only the III's own conveyor line). The 4 algae farms left over go
    on the production and living sections' roofs and keels, and the build warns, naming `--sun-place`.
  - **The viewer: buttock lines and waterlines** (the owner: "a similar term and way ... for the x and y axis"):
    the View tab's Stations panel highlights and numbers them as it does stations (`/api/stations` adds `buttocks`
    and `waterlines`), with the rulers ahead of the bow (buttock lines under the keel line, waterlines off the port
    side).
- **Built 2026-11-20 (round 14 below): conveyor pieces by where they run, and the DLCs owned** (the owner, 2026-11-20; builds on the DLC
  filter, "Block style and DLCs" above, and on `--conveyor-pieces reinforced`, round 11):
  - **DLCs:** a toggleable list of DLCs, with a smart filter of the ones the user owns, detected the way the game
    detects them (research how: the game asks Steam; offline, Steam's local data).
  - **Through hull or armour:** the reinforced (armoured) conveyor tubes, unless a leak would follow in every
    orientation (then a junction seals the opening) or the extra ports are needed.
  - **Outside the hull's skin and armour:** the DLC style chosen, e.g. the Industrial conveyor pipes over the base or
    reinforced pieces when asked for.
  - **Reinforced tubes as floor, wall or ceiling:** the flat armour face as a floor, never the exposed side; the
    exposed side is acceptable as a wall or ceiling but not preferred. On a tie, the exterior hull's preferences win.
  - **Industrial conveyor pipes** have their own junction, but it isn't a full-size block, so it never replaces
    hull, skin, wall, floor or ceiling. They suit exposed runs through open interiors or along a hull's outside,
    and linking several "buildings" of one grid like a utility pipeline (a military ground compound).
  - **Abstract rules:** they must work for ships, stations and ground buildings alike. The grid classification
    phase may be where the conveyor behaviour is tuned per class.
  - **The OFSV IV-VI:** the Industrial conveyor pipes wherever the reinforced and base junctions aren't needed.
- **Round 14: conveyor pieces by where they run, and the DLCs owned** (built 2026-11-20; `ofsv_iv_test.py`):
  - **DLCs owned:** `python -m generator dlcs owned [--refresh]` (`dlcowned.py`) asks Steam as the game does
    (`MySessionComponentDLC` -> `MyGameService.IsDlcInstalled` -> `ISteamApps::BIsDlcInstalled` with each DLC's app id
    from `DLCs.sbc`). Space Engineers Offline does it on the generator's behalf (the owner, 2026-11-20: SE Offline is
    the game's stand-in for every tool): `SEOffline dlcs-owned OUT.json` (`DlcCheck.cs`) reads `MyDLCs` from the
    definitions it loads and calls Steamworks as app 244850 (`SteamAPI.Init`, without `MySteamService`'s
    `RestartAppIfNecessary`, which could launch the game); Steam shows Space Engineers playing for a moment, and
    Steam's console lines (they name the account) are dropped. The answer is cached in `build/generator/dlcs-owned.json` (never committed), and
    nothing else about the user is kept. With the game running the check is skipped (the cache, else an error). Used
    by `--dlcs owned` (resolved to a list, so the build's settings replay anywhere) and the viewer's **Owned** button
    beside All and None (`/api/dlcs-owned`; shift-click asks Steam again). All DLCs stay the default.
  - **Found on the way:** the DLC list was a game update behind (Warfare 3 missing): `blockstyle.data()` now re-reads
    `DLCs.sbc` when it names a DLC the list lacks. The live block reader (`blockdefs.parse`) now reads each block's
    `<DLC>`; before, the 73 blocks the dump doesn't know (35 Warfare 3, 21 Wasteland and others) counted as base game,
    so the DLC filter and the blueprint's `<DLC>` list missed them. No block the dump knows changed.
  - **`--conveyor-pieces CTX=SET ...`** (`routing.piece_sets`, run once every route is laid; auto
    `conveyorpieces:hull=...,inside=...,outside=...`): each one-cell conveyor piece the build added takes its context's
    set in the shape of the ports it uses (straight, bend, T, cross, junction). Contexts: **hull** (a piece in place
    of plating or a stretch's floor filler), **inside** (within the hull; a piece beside a room's air bounds the room
    as its wall, floor or ceiling and takes the hull's set), **outside** (open space beyond the hull). Sets:
    `source` (the routing style's, the default: no change), `junction`, `reinforced` (straight, curved, T tubes; a
    junction where no orientation seals every face toward air inside the hull, or for a cross), `industrial` (the
    heavy industry pipes: straight, corner, T, cross, junction; never `hull`, refused at the command line). A set the
    grid or the DLC filter can't use (the pipes: large grid, Heavy Industry) leaves the routing style's pieces and
    warns. Every swap is kept only where the rooms stay as sealed; `face_out` then turns the armoured pieces' faces out
    and leaves the pipes (meant to show). One word still sets all three (`reinforced`, round 11; the bare `junction`
    keeps its first meaning, the routing style's).
  - **Floors:** a tube's open (support) face never faces a room's air, so a floor's top is always armour. The owner
    allowed the open face as a wall or ceiling (not preferred); it isn't airtight, so the build never uses it there.
  - **On the IV** (`--conveyor-pieces hull=reinforced inside=industrial outside=industrial`): the neck's bottom farm
    feeds run outside the hull as pipes (T, cross and corner pieces, 10 in all), the rest in the hull as reinforced
    tubes (35 changed), the rooms as sealed as with `reinforced` alone (12 rooms, 310 cells of air).
    Helps every build that routes conveyors: ships, stations and bases alike.
  - **Routes needn't mirror** (the owner, 2026-11-20: "Mirroring is convenient when the blocks they network to
    (thrusters, weapons, containers, etc) are already mirrored, but asymmetry is allowed, especially if it makes way for
    additional interior space"): the IV's x ±3 runs (pipes outside one side, tubes in the plating the other) stand.
  - **Still open:** conveyor tuning by grid class; a viewer control for the sets (the command line and settings files
    only). **Not yet tested in game.**
- **Round 15: everything that needs a route has a route** (the owner, 2026-11-20: "there is supposed to be a conveyor
  network check that ensures everything that needs a route, has a route, and that tool needs to suggest repair options
  when the test fails. The OFSV IV build presently has at least one farm plot without a conveyor connected"):
  - **Found:** the IV's build had 13 networks with machines where the III has 1: both refineries and assemblers, two
    containers, both cryo rooms, the medical room, the welder, the grinder and a farm plot each alone. The variant
    check let it pass (a stretch's parted lines and furnished pieces were excused), and so did the IV test.
  - **The check** (`verify.network_check`, in every variant build's checks; `r["networks"]`): a network holding
    machines (cargo, production, tools, gas, power, thrust, weapons, connectors, crew, food) besides the largest must
    match one the source keeps apart too (the same kinds, one for one) or one the request asks for (an airlock's own
    tank, `--grow ...tank` or `auto=airlock:isolated`: a gas-only network each), else its blocks are cut off: the variant check
    fails, and a "conveyor networks" warning names them with fixes (`verify.network_fixes`: routes over the outside,
    the networks stage at the swap tier, a stretch's floor copied, each only where the request doesn't set it).
  - **Generic causes fixed:**
    - a bulge (the cockpit widening above all) records each conveyor joint it parts as a line to rejoin at build, as
      a stretch does (`bulge._parted_joints`, by entity id);
    - a line a reshaping parted may pass a room's pockets (air with a block on every face, or on five and off the
      walk: `Site.nooks`), may swap the one-cell armour at its own blocks' ports (a stretch's wall where the line ran),
      may join every network the reshaping parted at once, and where a port is boxed in by the build's own pieces it
      takes a junction there and makes the route piece beside it one, or, where the port's front is taken, a junction
      in the room's air before the port when the walk keeps clear (`_rejoin`); a line still missed at the end of adjust
      (both blocks still there, on different networks) is warned with fixes;
    - a route's pieces filling a pocket of a room's air are no leak (`Site._unseals`);
    - the production layout's machines are routed to the main network once the parted lines are whole (they never
      were), warning where one can't be;
    - a furnished piece no route reaches is taken back and placed again among the places ranked as well as its first
      (up to `NO_ROUTE_TRIES`; a room's pieces don't leave their room); when none routes, the build is restored from a
      snapshot taken before the first try and the piece stands alone, warned with fixes (it was a note: "works by
      hand").
    - **Assemblers turn to meet the refinery** (the owner's card, 2026-11-20, "Turn to meet refinery"): where an
      assembler's plate pose leaves every port facing the room's air (the Industrial assembler has only its two end
      ports; a third, in the game's own data, points into itself), the production layout turns it lengthwise so a port
      meets the refinery's port to port, per side, trying rows with the turn first and keeping the plate pose where it
      already joins (`production._meeting`). Helps every production room with the Industrial assembler or any
      machine whose ports miss the floor's conveyor.
    - **The network repair** (`adjust._rejoin_networks`, once the build stands): each network with machines the
      reshaping or this build split off (a parted line's end on it, or a block this build added) is joined to the main
      one from its blocks nearest it, as a parted line is; one the design keeps apart and nothing touched stays apart,
      and so does any a route would merge besides. It mends what no line names: on the IV the second cut's lines ended
      on the old refineries, which linked the network's halves and which the production room replaced.
    - **A bulge carries a stretch's lines with their blocks** (`bulge._follow_blocks`, by entity id): the lines' ends
      and the filled floor's cells move as the blocks there moved (a piece lifted with its half of the hull), not only
      by the rule a cell beyond the cut moves out.
    - **The pieces left off the main network are warned at the end** (`Site.unrouted`): the production room's
      machines and furnished pieces no route reached are warned only if the repair can't join them either.
    - **A mending route may pass the dead air under a hung piece** (`Site.nooks`, only for parted lines and the
      repair): air off the walk and no one's headroom with a block or a footprint's overlap over it, and that overlap
      itself (the walk model's cells include a 1 m footprint's spill beside a raised catwalk, over open air) where the
      walk stays whole. On the IV two farm plots hung beside the production aisle's catwalk, their ports into that air.
    - **Placed again for want of a route, a piece goes only where a port faces something a route can start from** (a
      port, the filled floor's armour, plating); the filled floor's armour now counts as such in its place's score.
    - **An airlock's own tank and its vent are marked apart** (`"apart"`): the repair never joins their network.
    - **A sun block's feed may start at a route piece this build laid** (`furnish.plugged`): a farm's port facing the
      duct its neighbour's feed just laid scored as unfed and lost its place (the router makes that piece a junction,
      as for a mirrored twin). On the IV the right flange's farm at station -5 went off the neck for it.

  - **On the IV:** one conveyor network with machines (the pistons' own aside), as the III; the second cut's
    lines the repair joins (the old refineries that linked the halves are gone), both farm plots in the production
    room. `ofsv_iv_test.py` (round 15 check added): 3 failures left, all in the pieces of the new routes: an armoured
    duct feeding the irrigation system through a wall cell in the neck's room rows (it faces no air: the round 11
    check counts any conveyor there), and two industrial pipe pieces the round 14 checks flag (a junction left with
    three of its six ports used, and a T beside ducts the air analysis counts as room).
  - **Copying a cut's conveyors (`floor=copy`) is no fix for the IV:** on both cuts it broke the mess hall's windows,
    round 9, round 11's farms and round 14's pipes; on the second cut alone it joined the networks but kept those
    breaks. The fill floor stays, and the generic fixes above join it.
  - **Tests:** `regress4.sh` unchanged (q1-q7 and its tests as before; q5's airlock tank stays apart);
    `production_test` passes (its cut-off assembler and farm plots now joined); `deckrooms_test` still fails: in its
    short production room one Industrial assembler can't turn (its turned cells reach the room's end hull) and no
    route reaches its ports, now caught by the network check where it passed unseen before; `stretch_multi`,
    `manual_step` pass. **Not tested in game.**

- **Code review and its fixes** (the owner, 2026-12-23: "run a code review/analysis to see if there are general
  improvements or possible bugs that have been overlooked"; the card: fix all of them, leave the viewer's security as it
  is, a test runner, the project's own Python setup, tidy the code). Each fault is a check in
  `research/tools/review_fixes_test.py`. All generic: they help any design.
  - **Build mode:** a swap onto a longer block left two blocks in a cell; backfill read the whole grid per block; an
    edit of a prefab file's named prefab took the file's grids together; `#` in a folder's name broke edits
    (`blueprint.file_of` splits the file's name alone, everywhere).
  - **Ladder links** (`analyze/walk.py`) stop at a face a block seals (a wall between the ladder and the cell beside
    it, a floor over its top), and a ladder overhead is taken from the open cell below its foot (the game: a ladder is
    used from up to 5 m). On the 29 corpus and sample designs with ladders 24 changed: nearly all of what they lose is
    the hull's outer roof, reached before through solid armour; the blocks used in person stay the same but for 4 and
    1 on two designs, and one gains one.
  - **A deck's ladder in the hull's wall** (`decks.py`): the old rule hid that the shaft ended one cell under the new
    deck, a wall panel over it; it now runs up to the deck's own level and opens onto it. `deckrooms_test`'s
    six-station production room had passed by such a ladder (which also stood before the bathroom's door); there every
    stair's foot is where layout B's machines go, so the deck can't be reached and the build's check says so. The test
    takes nine stations, where all of it holds, and keeps the six as the case that must be reported.
  - **Furnishing** hands on real walk cells alone (`furnish.add`, `hand_on`): a visible irrigation left the floor pits
    it may stand in, a farm plot the irrigation's tops, for the later stages to keep clear of.
  - **A manual step on the built ship** (`after=build`) rejoins what its removals cut off the conveyors, as Validate
    build does (`validate.rejoin`), and says what found no route. Before, it said they would rejoin at build.
  - **A tank and vent joined by hand on their own** (an airlock's) stay apart (`adjust._rejoin_networks`); any other
    block placed by hand is still joined.
  - **Caches:** a design is read again when a pass, the walk model, the analysis's data or the tuning changes; the
    site's air is kept with the site (it was kept by the object's id, never dropped); a mod that couldn't be read isn't
    kept as one with no blocks; converted files are kept in `build/generator/cache/converted` (30 days) instead of a new
    temporary folder a read. The tuning preview runs in a process of its own.
  - **Smaller:** quotes in a blueprint's name; folder names Windows refuses; a malformed production-rows entry and an
    unexpected fault in a viewer build are said; `generator suggest` ran into an error.
  - **Left as it is** (the owner's choice): the viewer's screen images by path, names shown unescaped, no origin check.
  - **Tests:** `research/tools/run_tests.py` runs the seven regression builds (the former `regress4.sh`) and every test,
    and compares with `accepted-results.json` (`--browser`: the build-mode tests in a headless browser too). `painted_zone_build_test` expected the food processor in the galley; since
    the owner's rule of 2026-11-17 it goes with the farm plots (the test corrected, the galley alone checked too).

- **The game answers, and nothing of anyone else's in git** (the owner, 2026-12-23, before the first push to GitHub:
  "Remove all steam id's, author names, and blueprints from files and commit history (full local rewrite), including my
  own"; "any blueprints used for testing may stay cached locally, but should be in a .gitignore directory"; "treat
  Space Engineers as a dependency ... skip porting SE's code altogether"):
  - **Asked of the game, no longer worked out here:** block definitions, airtight faces, use points, upgrade ports,
    mirroring and components (`blockdefs.py`: SE Offline's `dump-blocks-ext`, `dump-block-facts`), and how a design
    looks (`look.py`: `grid-look`): armour, moved parts, build stages, lights and LCD pictures, built-in scripts
    included. The viewer keeps one SE Offline running for it. The paint shader is read from the install
    (`gameshader.py`). `armor.py`, `pose.py`, `emissive.py`, `appearance.py` and the stored dumps are gone.
  - **Checked against the old code:** armour tiles the same on 13 ships (about 90,000), viewer pictures the same but for
    searchlights, which now turn as saved; every regression as recorded. Not tested in game.
  - **Out of git, kept in the ignored `local/`:** the III's builder with its library modules, notes and blueprints, the
    pairing edit, every image, the IV's two edit lists. `build/` is ignored whole; the list of the game's own grids is
    `build/game/game.json`. The survey and the sample no longer record who made a blueprint.
  - **History rewritten:** those files, the ids and names, and the re-implemented game rules are out of every commit, so
    builds from commits before this one don't run. Commit ids quoted in older notes were updated.
  - **`research/tools/block_catalogue.py`** (the III's catalogue writer) reads the installed game. `--check` finds 73
    blocks newer than the committed catalogue and 20 values changed by game updates; not taken in yet, since they
    change what builds may use.
  - **Next (the owner's pick): the whole generator ported to C#/.NET in stages** (below).

- **The C# port** (the owner's cards, 2026-12-23):
  - **Runtime:** .NET Framework 4.8, the game's own: one program using the game's block, grid and maths types directly,
    SE Offline as a library (`SEOffline.Engine.dll`, split from its program for this: the owner, 2026-12-23).
  - **Order:** bottom up: the blueprint model, the analysis, reproduction, stretching, then the viewer's server. The
    viewer stays JavaScript for now.
  - **A piece is done when** its result is "exactly the same or better. Anything that is different because we got real
    information from the game instead of ported code is an improvement ... Game code sets the standard. This also
    applies to mods." So every difference from the Python is traced: the game's answer is kept, anything else is a bug.
  - **Public, with pull requests** (the owner, 2026-12-23): both repositories are public so that CodeRabbit reviews each
    change; SE Generator is under Apache 2.0, SE Offline under MIT. Work goes on a branch and through a pull request.
  - **Features wait for the port:** the Python gets bug fixes only; the IV's next items come once the parts they need are
    in C#.
  - **Layer 1, the blueprint model: built** (`src/SEGenerator`, `dotnet build -c Release src/SEGenerator`; SE Offline
    built first). The game's own deserializer reads every kind of file, its own upgrade step turns old blocks into
    today's, a mod is loaded as the game loads it, and conveyor and upgrade ports are read off a live block.
    - **Against the Python** (`research/tools/port_model_compare.py`): 237 designs (corpus, sample, modded, 150 of the
      game's grids), 786,097 blocks. All the same but for the game's answers: an interior turret has no conveyor port
      (the Python took a marker in its model for one; 171 blocks), old neon tubes are today's emissive blocks (34).
    - 13 of the corpus's 49 blueprints are no longer in the Workshop folder, so they weren't compared. The
      game's 33 world saves with grids (200,117 blocks) are the same too, but for more interior turrets and one empty
      entry in a save, which the Python counted as a block.
    - The game's reader takes 8 s for a 34 MB blueprint (the III: 0.14 s): a faster kept copy is open.
  - **Layer 2, the analysis: built** (`src/SEGenerator/Analysis`, `SEGenerator analyse SOURCE`; `Design` runs the
    stages). Ported: frame, lifts, air and rooms, shell, class, roles and crew, conveyors, airlocks, modules and docked
    craft, stock, style, the walk, the statistics, the room labels, the plan, the judging passes.
    - **Asked of the game now:** the faces that hold air, conveyor ports, inventories, masses, thrust, screens and colours,
      each from its live block or its loaded definition, a mod's too. What a block is for (its family) stays the
      generator's own data (`generator/data/blocks`).
    - **Against the Python** (`research/tools/port_analysis_compare.py`, the same 237 designs): the differences are the
      game's rules and a few choices the Python made in no fixed order.
      - A block built too little holds no air (`MyGridGasSystem.IsAirtightFromDefinition`): 1,626 blocks in 68 designs,
        which changed the rooms of about 20. With that rule given to the Python too, every room is the same.
      - A block saved without a colour has the game's default one; the Python left it out of the palette.
      - Items in a container's old save format are gone, as in the game (11 prefabs).
      - The game says which blocks hold items: crates, barrels, beds and freezers do, a hydrogen engine doesn't.
      - Of mirror planes that score the same to three places, the better one is taken.
    - Time: a station of 13,702 blocks takes 0.15 s for the frame, lifts, air and shell, once the game is up.
    - **The walk: the game's own character in the game's own physics** (`Walk`, built 2026-12-24) instead of the drawn
      meshes. The design stands in a live scene (`Scene`); the character's shape is tried at places 0.25 m apart and 0.125 m
      up; a step climbs no steeper than the character may; doors stand open; ladders join floors. A block is used in person
      where its use point is in reach of a standing character's eyes with nothing between.
      - Checked on 236 designs. The game reaches far more than the Python did (163 rooms the Python called cut off). The
        Python alone reached 42 rooms, all of one to six cells; the four looked at are gaps between machines or armour.
      - Planters and one kitchen have nothing to use in the game, so they no longer count as out of reach.
      - Small grids are walked too, which the Python skipped. Time: 0.9 to 20 s, 68 s on a carrier of 75,000 blocks.
    - **The statistics** (`Stats`, `Power`, `Fuel`, `Arms`, `Sunlight`, `Wheels`, built 2026-12-24): asked of the live blocks,
      every block on and no grid a station. `research/tools/port_stats_compare.py` compares them; on 236 designs the thrust,
      fuel, weapons and wheels agree, and what differs is the game's:
      - **Turning:** MyGridGyroSystem shares the torque by each axis's part of the largest inertia, so a grid turns about
        alike on every axis (the Python's roll could be twice too fast); the inertia is the game's own sum of boxes, not
        points; a gyro counts at the power it's set to.
      - **Cargo:** crates, connectors, cockpits, beds and ship tools hold items too, and refineries and assemblers have two
        inventories. Physics weighs cargo as at 1x whatever the inventory size, so a load full at 3x or 10x only shortens
        jumps.
      - **Power:** gyros, lights, screens, doors, sensors and turrets draw at rest. A thruster draws by its strength where it
        is, so each budget is for the worse of space and air: atmospheric thrusters no longer draw in space. A beacon's own
        maximum is ignored (the game gives it in kilowatts for megawatts).
      - **Sun:** rays in the game's physics: thin panels and tubes shade less than whole cells, and other grids shade too.
      - **Mass:** a space ball weighs what it's set to; a block the game refuses, its cells taken, weighs nothing.
      - **The wheel bench** gives other speeds for tiny changes of its input (rounding it to two decimals moved a top speed
        from 13 to 6 m/s): read its times and speeds as rough.
      - The Python keeps its old figures until the port replaces it.
    - **The room labels** (`RoomUses`, `Zones`, `Areas`, `CraftSpaces`, `Placement`, built 2026-12-24; the owner's corrections
      and painted zones in `Corrections`). `research/tools/port_uses_compare.py`, on the 220 of 237 designs whose rooms are
      divided alike (the rest differ by the airtightness rule above): 2,314 rooms, 729 connectors, 48,693 placed blocks. About
      75 rooms have another label:
      - **Ties** (43 rooms): the Python took whichever use it met first; the C# has a fixed order.
      - **Walls:** a block used only from its own room, through a wall that holds air, doesn't vote in the room behind it (the
        side it's used from is the game's use point). A cargo hold no longer counts as quarters for the beds next door.
      - Old blocks the game renames on loading (neon tubes) now have their family.
    - **The plan** (`Plan`: `Decks`, `Sections`, `Circulation`, `Zone`; built 2026-12-24).
      `research/tools/port_plan_compare.py`, on the same 220 designs: every room's deck, floor, height and neighbours agree.
      Of 151,142 walked cells about 900 are tagged otherwise, nearly all of them routes: a room with many doors has several
      equally short ways between two of them (checked on the two designs that differ most: all 1,876 are as short as can be).
      - A small space whose doors open into two sections joins the nearer one; the Python took the first door it met.
      - Zones (10,461 compared): a sub-grid's zone now holds the sub-grid's own blocks (the
        Python had only the joint on the main grid), and a scheme's zone (an airlock, a hangar) counts the ways through it.
      - Names of levels and sections differ only where two roles weigh the same.
    - **The judging passes** (`Judging`, `Overview`, `Complement`, `Bank`, `Symmetry`, `AirlockWorks`, `Roomless`; built
      2026-12-24): how sure each call is, what else it could be, and what's worth a second look. A room's rule is recorded
      where the room is labelled, so scoring reads it instead of repeating the rules.
      `research/tools/port_judging_compare.py`, on the same 220 designs: the calls and how sure they are agree wherever the
      rooms' votes do, as do crews, passengers, banks and mirroring. What differs:
      - Small grids have an interior now (63 designs), as the game's character walks them: a drone without a seat is no longer
        a miner, nor a towed frame a scout rover (3 sub-classes).
      - An airlock's vents in its walls count as its own: six airlocks read "cycles" where the Python missed the vent.
      - Connectors within two cells of each other are one place to dock, measured between the connectors' own cells; the
        Python measured from one rounded cell each (3 designs).
    - **Kept for when they're needed:** a build's crew plan and cabins (berthing.py's generator half: reproduction); the
      mirror plane in the viewer's frame, and an airlock sensor's field and what it detects (server: only shown); the
      owner's tuned thresholds (none are set).
  - **What layer 2's review changed** (CodeRabbit on its pull request, 2026-12-24; each checked against the game's code
    or on real designs first). Where the C# now differs from the Python on purpose:
    - **Banks** no longer hang on where the ship sits on its grid: the Python rounds positions into boxes of a block's
      size, so two thrusters side by side could be "3D cluster" (banks read otherwise in a third of the designs). One
      stands at a place when its middle is less than half the widest one from the middle of the place's first.
    - **Block groups** belong to a terminal: grids share theirs over joints and locked connectors that don't trade, as
      in the game; another craft's group of the same name is its own.
    - **Airlocks:** a timer that starts itself, or timers that start each other, are read; a command names the slot of
      the sensor or event that began it, not the timer's. Timers that all start each other are followed soonest first, each
      passing its start on 16 times at most (at once, and again after a delay): eleven had ten million ways through.
    - **Lift platforms** are moved before they're rounded to cells, **craft** measured over their blocks' boxes, a
      grid's own **thrust** counts for its frame with lift or a remote beside it, and the power budgets swap a burning
      thruster's idle draw for its full one.
    - **The owner's mirror plane** decides bank sides, twins and the lateral place; bridges are found again after an
      area is corrected; a corrections file with a wrong type in it is read past.
    - `analyse` writes `.analysis.json`, `model` `.json`, so one folder holds both.
  - **Layer 3, reproduction: begun** (`src/SEGenerator/Building`, `SEGenerator reproduce --out DIR SOURCE...`):
    - **The round trip:** `Build` holds the source's blocks as they are; a stage changes one by putting another in its
      place. The blueprint is written by the game's serializer, with the DLC list the game makes when it saves one. It is
      read back and compared field by field (`Comparison`, also `SEGenerator compare SOURCE BUILD`): all 237 designs of
      the comparison come back the same, inside projectors too.
    - **Against the files as text** (`port_build_compare.py`): what differs is what the game's reader makes of old files:
      defaults left out or spelled out, colours in a block's name, and the items of eleven old prefabs, saved in a form
      the game no longer reads (it spawns those containers empty; the Python copied the dead text).
    - **What holds a grid together** (`Mounts`): the game's own mount point test. On 60 designs all 903,436 links are
      those of the live game's blocks. A few designs hold loose blocks as published.
    - **Mirroring** (`Symmetry`) asks the game's symmetry mode for a block's twin. On 79 designs 53,308 of 59,624 twins
      (89 %) are turned as it turns them; most of the rest stand in another pose that looks the same.
    - **Flames** (`Flame`, `Bodies`) are the game's damage capsule against each block's collision shape, not whole cells:
      counted by cells, 46 of 66 thrusters of a published design burned something.
    - **Conveyors** (`Router`): a machine cut off is joined to its network again through dead space, never through a room
      or where a person brushes past, and only where no room loses its air (`RoomSpace`). Of 537 machines of the 79
      designs whose lines were taken out, 487 or more were joined; the rest had only refused ways left.
    - **Targets** (`--target NAME=SPEC`): cargo, power, storage, gases, refineries, assemblers, turrets, weapons, thrust
      and acceleration, by copies of what the design has, in mirrored pairs where it is mirrored, each change checked and
      taken back whole when it fails (`SEGenerator check` tries it all on a design). Every model and pose the design
      uses is tried, the commonest first. Thrust is brought to its targets again until nothing changes, as each way's
      thrusters weigh on the others; ways that undo each other are reported as not met. What's added must hang on what
      stood before; what's taken away must leave the grid whole, the air in and people their footing, and a side
      thruster goes with its mirrored twin, which pushes the other way.
    - **Machines in rooms** (`Passage`, `Closets`; `--machinery-rooms dead|walls|hidden|both`, `--machinery-hosts`): where the hull has no dead
      space left they stand on the floor against a host room's walls, off its doorways. The walk's own places decide:
      those a machine's collision shape takes are left out and the rest walked again, so nothing is cut off, every block
      used in person still is, and each room keeps half its walked cells. The finished build is walked once more in the
      game's physics. With no wall left to stand against, a strip of the room is walled off from floor to ceiling in the
      design's own armour, as deep as the machine, and filled. Tried on 60 designs: every build read back whole, sealed
      and walked as before. Everything else a build adds is asked about the walk inside the hull too.
    - **Placement rules** (`Exposure`, `Layered`; `--access`, `--visibility LAYER:NAME=RULE`): the Python's rules and defaults
      (knobs.json). What a rule wants is looked for in every place first (dead space, rooms' walls, closets), and only then
      what it allows, with a warning. A count holds for visibility too, and the walk asked is the one left by what was built.
      Five designs under four access rules, each finished build walked afresh: every added block stood on or off the walk
      as the rule or its warning said. A DLC's block is no longer put behind a false wall, as it must be seen by default.
    - **Looks and DLCs** (`Looks`, `LookPreferences`, `Restyle`; `--dlcs`, `--style LOOK|LAYER:NAME=LOOK`, `--fidelity`,
      `SEGenerator looks`): which blocks are one another in another look comes from the game's definitions. It agrees with
      the Python's list on every block the catalogue covers. The catalogue's "DLC not owned" (94 blocks) is out of date and
      isn't asked: `--dlcs` decides. `--dlcs owned` reads the Python's answer from Steam (asked in this process, Steam would
      print the account's number). A swap has to hold what the old block held, keep the rooms' air, the walk (what stood on
      the old block too), the flames and the networks, or the block stays as it is, with the reason. The Python swapped
      blocks of one size and ports unasked: a full conveyor block that sealed a wall became an open pipe junction.
      A swapped block saves the parts its new look has: with the old look's (a hydrogen engine's turning part) the game
      can't load the grid. The Python kept them, for its hydrogen engines (fixed there: `blockstyle.rename`).
      24 designs in the game's own look, in Heavy Industry's, and with a DLC filter: no fault read back.
      Not built yet: fitting a look of another shape on a sub-grid.
    - **Thruster banks** (`ThrustBanks`; `--bank WAY[.TYPE][:shape=|:split=|:max=|:mirror=]`, `--thrust-fill
      WAY=TYPE[+TYPE]`, targets `thrusters.WAY.TYPE`): the Python's rules, but for what goes first: the placement rules,
      then the bank's shape, then the fewest conveyor pieces. Where no bank takes more the row rule goes on, and the
      warning says why. 24 designs under four settings: no fault read back, and by the bank analysis every bank whose
      arrangement changed had been warned of. Beside most banks stands the hull's own plating, so they grow only with
      `--stage placement=0.9`.
    - **Banks of a size** (`BankPlaces`; `:size=WxH`, `:grow=`, `:beside=TYPE@SIDE`, `:odd=down|up|single`,
      `:cover=cubes`), with or without a target. A thruster outside its bank's place is moved in as the block it was, with
      its name, id and groups, where the Python took it out and placed a copy; all of a way's move, or none, with the
      reason. A place with a block behind it goes before one that only hangs on a thruster's side. On a plain box of
      armour they come out as asked, places, moves, odd steps and covers. On 75 designs asked for small places beside
      each other: no fault read back, but none had room for a move. Not built yet: the cover faired into the hull's own
      shapes, which waits for the fairing.
    - **What conveyors are made of** (`PieceSets`, `Router.Dress`; `--conveyor-pieces`): the Python's sets, by where a
      piece runs. Once everything is laid each piece is looked over: turned with its armour out, as its mirrored twin is,
      or made a junction where a duct's open side would show. Each change is kept only where the network, the grid, the
      rooms' air and the walk stay as they are. A bare tube the design itself runs in the open stays one; the Python
      made it a junction. 24 designs with three sets: no fault read back.
    - **Upgrade modules** (`Upgrades`; `--upgrades KIND=MODULE[:SHARE]+...`): the Python's rule, with the modules known by
      the upgrade the game gives them. On published designs nearly every port is taken already; on a plain box they
      fill a refinery's and an assembler's.
    - **Air vents by room** (`Vents`; `--vents every|min=CELLS|main|none`, `--airlock-vents each|none`): the Python's
      rule, with these differences. A vent serves the room the game says: the air at the point its model marks
      (`vent_001`), where the port read its front face (one more room of 79 designs' has one). Rooms the game doesn't
      find airtight are passed over, as a vent does nothing there. A new vent is plain and in no terminal group (a copy of
      an airlock's would draw a room's air out), joins the biggest network with oxygen on it (the main one, with a
      warning, in a design that neither makes nor keeps any), and isn't placed where it can't. It goes where nobody stands first, then in a wall's place (`--stage zoning=0.9`), then anywhere
      people get by. One taken out of a wall leaves an armour cube, one that lines run through a conveyor junction; one a
      toolbar names stays, as does the last of a group one names (or the last two, of a mirrored pair). A number of vents
      asked for (`--target "air vents=+1"`) is met after that, out of the rooms that may have one, and never takes the
      last from a room that was to have one. 24 designs with every room asked for, and with none: no fault read back; the
      vents are found in their rooms when the built files are read. A new room's vent, as the design has them, comes with stretching.
    - **Rooms furnished** (`Furnishing`, `Voids`; targets by the Python's names: beds, kitchens, medical rooms, farm plots
      ...): the same places in the same order (their own zone's room, then the rooms a new zone may start in; on floor
      people walk, against a wall, off doorways), and a shut-off space opened with a door where floor runs out, closed again if
      nothing fits in it. What differs: whether people keep their way and can use a piece, old or new, is known as each is put
      down (`Passage`, by the points the game gives a character to reach for), where the Python walked the
      whole ship again for every six; a piece that joins the conveyors by fewer pieces goes first; a room that isn't
      the same on both sides gets single pieces after the pairs. 24 designs asked for nine kinds: no fault, every
      piece usable by the game's whole walk afterwards. Beside the Python on five of them, as many or more placed.
      Cabins' kits and an airlock's own tank came with the rooms a stretch or a growth adds.
    - **Sun blocks on the hull** (`SunBlocks`, `SunPlaces`, `SunRequest`, `KeepOut`; targets solar panels, oxygen farms, algae
      farms; `--sun KIND:on=PLACES:only=SURFACES:point=out|along:edges=take`, `--sun-zone`, `--sun-wings CELLS:square|angled|stepped`
      for the Python's seven options): the Python's rule (flat on a surface, half on solid faces, six cells of open sky, the
      design's own rows and zones first), with these differences:
      - **The game must hold it.** The colourable panels have mounts on their edges alone, so one lying flat on a deck
        with nothing beside it falls off. The Python places them so: beside it on eight designs, the counts are the same
        on six, and the one panel more it has on each of the other two is loose.
      - **What works in the sun is what the game says** (`SunPanel`: the side, whether its back works, the points it looks
        from), so mods' panels count.
      - **Light by the game's rays:** a place needs a quarter of an open sky's light, and one with half goes first; the
        build says what the added ones get beside the design's own (published designs' own average 30 to 100 %). The game's
        physics gives the built panels as much or more.
      - **Arrays that hang** grow a block's length past the design's own at most, so they fill out round the hull and don't run
        off in a line.
      - **Never outside means never:** with `--conveyor-outside never` a farm's feed has no piece in the open either, so most
        farms stand unfed there and the build says so. The Python lays that one piece all the same.
      - **A second mirror axis** (`--mirror y=on`, or the owner's saved setting): the image of one just added comes before any
        other place, as the game mirrors it or facing out of the other side; where there's none, the next place is taken.
      - None goes over a window, before a camera or in a thruster's flame, or before one already there.
    - **Machines that move** (`Moves`; `--stage placement=0.3..0.7`, `--seed N`): the Python's rule (a share of them within
      their own dead space above 0.5, all of them anywhere in the hull below; one in a room changes places with another of
      its size; the corpus' habits and the seed choose among the places). What differs:
      - **What people see stays whole:** one on the hull's surface only changes places, as leaving would open a dent.
      - **Dead space needs `--stage zoning=0.9`:** while rooms are kept every empty cell in a hull is in some room, for the
        Python too. Where rooms may change, a void nobody walks in, no door opens onto and nobody sits in is dead space,
        for these moves and for targets; the Python's moves kept out of voids at any fidelity.
      - **A twin's place is no other place:** the Python counted mirrored machines that traded places as moved, and so did
        this until 2026-12-26, though the ship looked the same.
      - **Machines with upgrade modules stay with them,** and so does each half of a pair whose twin can't go, and one on the
        mirror plane stays on it. The Python parted refineries from their modules.
      - Each is asked about flames, what hangs on it, the rooms' air, the walk and its own use by hand, as all changes are.
      - 79 designs, no fault read back: with zoning at 0.9, 91 machines went elsewhere and 32 changed places at 0.4 with
        conveyors laid anew, 9 and 22 at 0.6. With rooms kept only the changes of place are left. Few of these full hulls
        have voids.
    - **The smaller options:** `--symmetry GROUP=mirror|none`, `--mirror AXIS=on|off[@PLANE]`, `--conveyor-outside`,
      `--ceiling global|ZONE=CELLS`, `--mix TARGET=KEY+KEY` and `--irrigation visible`, as the Python has them, but:
      unasked, rooms take mirrored pairs and then single pieces; an unwalked room isn't dead space under a ceiling alone; a
      mixed piece is turned until people can use it, or left as it was; the farm plots go on a shown irrigation system
      only where somebody can stand level with its top, and the build says when nobody can.
    - **Done in the room-growing part** (below), as they only matter with rooms it adds: `--replace` and `--relocate`, the
      production room's and the mess hall's layouts, airlock automation, cabins' kits.
    - **Smaller models that found no place** aren't passed over any more because a bigger one would overshoot: the rooms'
      walls and closets are tried with them.
    - **Counted types are left alone:** an acceleration target neither adds nor takes thrusters of a type that
      `thrusters.WAY.TYPE` counts (the two undid each other).
    - **Longer hulls** (`Stretch`, `Slices`, `Section`, `SectionEnds`; `--stretch`, with the Python's words): the Python's
      rules for where to cut, what's repeated and how the cut is mended. What differs:
      - **A cut is taken only when the finished hull is as good:** one piece, no blocks in each other, every sealed room
        still sealed, no two rooms run into one, the walk and what people use as before. The best cuts are made in turn
        until one is. Where none is, the reason is given for each. The Python kept its cut and listed what broke.
      - **Air is followed by the game's rules,** through dead space too, so what closes a gap is only what has to.
      - The slice's armour pieces go on by their own section at the cut's face, worked out from the game's physics.
      - Conveyor lines the cut parts are joined again by the router, once the hull stands.
      - 79 designs, three cells longer: 51 have a cut that works, and none of those built has a fault.
    - **Zones in the new part, bulges, fits** (`SectionRooms`, `Fitting`; `zone=`, `rooms=`, `walls=`, `bulge=`, `bulgeh=`, `smooth=`, `fit`,
      `prop`): as the Python has them. A bulge is a cut to one side kept to some stations, made once on each side, with
      wedges at its ends shaped from the design's own armour.
    - **New decks** (`SectionDeck`; `decks=N`, `deckzones=`, `--decks N`): a cut along up with a floor and a room put in. What
      stands on the roof goes up with it, with whatever holds it; stairs, a ladder shaft or a shaft in the hull's wall
      lead up, the first that leaves the walk whole. Up to three levels are tried. On 40 designs 18 get one, all three
      among them that the Python makes. Small grids are refused: nobody stands in a deck of theirs.
    - **A wider cockpit** (`Stretched.Cockpit`; `cockpit=CELLS`, `--cockpit CELLS`): both sides move out from the helm, or from the
      room's walls where that fails; a bridge set's helm goes on in the set's own straight pieces.
    - **The skin faired** (`Fairing`; `fair[:drop=TYPE@PLACES]`, `--fair`, `--bank WAY:cover`): the Python's measure (the hull smoothed over a
      cell, and the neighbours' faces), but:
      - Heavy armour, small grids and every shape the design's own skin has are used, not light armour's 17.
      - A piece on a seam is changed only where that takes a step away. The Python's rule also traded one thin tip for
        another, which left teeth along an edge.
      - Each change is asked about what the piece holds (the game's mounts), the rooms' air and the thrusters' flames.
        A mirrored hull is changed alike on both sides.
      - The neighbours' faces weigh four times what they do in the Python: covers round banks came out less jagged.
    - **Edits by hand** (`Editing/`; `SEGenerator edit --out DIR EDITS SOURCE`): build mode's edit lists, read as the viewer writes
      them, one edit at a time; one that can't be made is undone whole and the reason given. Against the Python the same
      random edits came out alike, mirrored ones too, but for these:
      - What nothing holds isn't added or pasted: the game would drop it.
      - A wall, room or enclosure is asked about by the game's air. An edit that would let a sealed room's air out is
        refused, and an enclosed room that isn't airtight is told of, with the blocks its air gets through. (The Python
        called those closed, and failed on cells with a machine's shell round them.)
      - The grids a moved joint carries go along.
    - **... and in the middle of a build** (`HandStep`, `Stretched.Change`; `--edits FILE[:after=stretch|bulge|cockpit|decks|build]`): the
      Python's manual steps. A block put in place by hand carries that mark (`Block.Hand`) through every cut and build, and
      no stage takes, moves or restyles it; the build's own check looks. Conveyor lines an edit parts are joined again,
      through what a removal was filled with if need be. After the build the edits are made on what was built, and its
      conveyors seen to once more.
      - Beside each build: `manual.json` and `zones.json` as the Python's, and `source.json`. That one has the cells put into the
        hull, so what the owner said of the source (corrections) is looked for where it went.
    - **Rooms built onto the hull** (`Compartments`; `--grow FLOOR[:SIDE[:auto|mirror|none[:spare|match[:ZONE[:bolted|hull]]]]]`): the
      Python's grown rooms and its airlocks bolted on or cut through the hull. A place is taken where a door can go in for
      a wall block beside people on a level floor, and the game's air, mounts and walk say afterwards whether the design
      is as it was and the room holds air. What differs:
      - **One plain box with bevelled edges,** in the paint most of the hull round it wears, not the skin's rules piece by piece.
      - **What leaks is mended:** up to four slopes beside the room are made cubes, and a door whose leaves stand at one
        side of its cell is turned round. Rooms fit on more designs: 5 of the first 12, the Python 2.
      - An airlock leads out of a room that holds air where there is one, and the build says when none does.
    - **What works an airlock** (`Locks`; `--airlock-automation interlock|cycle|none`, `--airlock-tank`): the Python's wiring, as it
      was found right in the game's code: a sensor, the vent's own two actions, and an event controller a door. The event
      is looked up in the game's definitions. What differs:
      - An airlock that's to be automated gets its vent without being asked for one.
      - A controller or sensor with no place beside the way through goes behind another block there, or into the hull
        beside the airlock, as they work by themselves. So nearly all have the interlock.
      - Its own tank stands in line with the vent, and the room is made in a shape that has such a line.
      - The sensor's field is the biggest box of the airlock's own cells round the way through, so it never sees people
        in a room beside an airlock that isn't a plain box.
      - The build's own check reads the automation back as the analysis does (`AirlockWorks`), and sees that the tank is on a
        network with the vent alone.
    - **Machines for others** (`Replacing`; `--replace KIND=TYPE/SUBTYPE`): as much of a kind by another block, in the space the old ones
      leave first. All at once, or those of a model, or one at a time where the new one is no bigger. What differs: the
      new ones go on as the old, with their ids, names, groups and settings, so toolbars still work them. What can't be
      replaced without harm stays, and is told of.
    - **The production room's layout** (`ProductionRoom`; both refineries and assemblers replaced, a stretch's production zone;
      `--production-rows SIDE.KIND=A..B`): the Python's pairs across an aisle, port on port where that goes. What differs:
      - Each deck of the zone is tried, the widest first; the Python looked at the lowest only.
      - Interior structure is cleared, but never what keeps the room's air in.
      - The pairs stand for as many of the old machines as they make up for, with their names and groups.
      - A catwalk over the aisle is kept only if the game's walk gets people onto it.
      - Most rooms are too low (the machines are 4 cells tall): laid out on 2 of the first 27 designs that took such a
        section. The build says how much of the floor is clear to that height, and puts the machines along the walls.
    - **The mess hall's layout** (`MessHall`; `--mess tables=N|desks=N|windows=yes|no|window=KEY`): the Python's tables of four corner desks,
      and desks at windows set in the hull. What differs: people must be able to use every desk (the game's walk), a window
      goes in only where the room keeps its air, and on a mirrored hull each table and desk is followed by its twin.
    - **What a room is furnished with** (`Furniture.Kits`): the Python's kits by zone. A cabin gets one of each piece of its kit, before
      any other room does, and nothing else.
    - **The people aboard** (`CrewRequest`; `--crew N[:TIER]`, `--passengers N[:TIER]`): the Python's ranks, needs and cabins as targets and rooms of
      the new section. What differs: a new cabin always gets its own bed and the rest of its kit (the Python left it empty
      where the design had beds enough elsewhere), and with `--most` a hull that takes no such rooms is built without them
      and says so.
    - **A spare room's use** is suggested as the Python did it (what most designs have that this one hasn't), and the room is
      zoned so.
    - **Targets on docked craft** (`Hangar`, `WaysOut`, `GridRequest`; `--target grid:G:NAME=SPEC`, `--stage grid:G[:STAGE]=F`, `--crew grid:G=N`): a craft is
      built where it stands, as a design by itself, with everything beside it in its way. What differs:
      - **Whether it gets out** is asked of the game's physics: the columns ahead of its own body, along the carrier's six
        ways, met by what isn't an open door. The Python slid points of the models.
      - **What the carrier gives up** is asked of the carrier's own rules for taking a block away: its air, its walk, its
        conveyors and what it holds up. The Python judged by the block's family and the rooms beside it.
      - Machines given up come back through the carrier's own build, as a target for what it had.
      - **The bay stretched** where the carrier is what keeps a craft short and `--stage skin=0.6` or lower allows it: the cut lies between the
        craft's middle and what's in its way, or isn't made, and it's kept only if the craft comes nearer to its targets. In a
        tight bay made for it a craft goes from 16 of 31 thrusters to all. On the published carriers tried nothing needed it, or
        the hull would have leaked: the Python's own case now meets its target without.
    - **A target no number of thrusters reaches** is refused: each moves its own mass too, so past some acceleration each brings it
      nearer and none there, and such a build never ended.
    - **The layout's rules** (`LayoutRules`, `Sorting`; `--layout sort`, `--layout KIND=DECK|any`): the Python's: a room on a deck its kind has no
      place on, in the design this one was made from, is told of, or moved there. What differs: a move is an edit, by
      the game's air, so a room whose floor or walls let air through isn't moved (the reason names the blocks). Detailed
      ships mostly have such floors: of 16 zones painted on wrong decks none could be walled in; in a plain hall it works.
    - **Furniture to its own rooms** (`--relocate TARGET`): a piece goes only where there's floor for it in a room of its zone; the
      Python took all of them out first and put some back in another wrong room.
    - **Fewer docked craft** (`CraftRequest`; `--ships N`, `--remove-ship GRID`, `--ship-name GRID=NAME`): they go before the build, not
      after it, so their berths are free space to it. What was locked to one is let go, and toolbars left naming parts
      of one are told of.
  - **The viewer's server: built** (`src/SEGenerator/Serving`; `SEGenerator serve`). The page is the same one, and works with either
    server. What asks the game runs in turn on its thread; the rest is answered beside it.
    - **What the page draws:** the game settles each design on live grids in this process, its loader and Direct3D unpack the
      textures, and its fonts lay out what screens say. The last three designs opened are kept.
    - **Builds** (`Orders`, `Builder`, `Product`, `Fixes`, `Chains`): what the page asks for becomes the command line's own options, so both
      are read by one grammar. The buttons beside a warning come from the options the warning names, so a new warning gets
      its buttons without more code. Steps on steps are kept as the Python keeps them.
    - **Build mode** (`BuildMode`, `Editing/Validation`): blocks, rooms, edits, paint, layouts, the automatic sorting, and an edited design checked against
      the one it was made from. What differs:
      - What lets a room's air out is asked of the game's air, cell by cell, so holes are found and closed that the Python told
        nothing of; a room is the whole room, not the slivers between its furniture.
      - Conveyor repairs are the router's; on the design tried they came to the same piece.
    - **Shared pages** (`Shared`; `serve --shared-instance`, `shared`, `replay`; `reproduce` shows its build there, and `--chain` and `--from-chain` keep it as a generation), **what the owner says of an analysis** (`correct`) and **the
      thresholds tried against it** (`Tuned`, `tune`; `generator/data/tuning.json`): as the Python has them.
    - **Tests:** the six browser tests of build mode, flight and the docked craft's targets run on either server (`SE_GENERATOR_EXE` names the
      program). Five of them told of failed checks but never failed; they do now.
    - **Two faults found on the way, in parts merged earlier:** an armour skin of a DLC that may not be used was never noticed (the
      game keeps skins apart from its other definitions), and machines could stand only in whole rooms of their kind, not
      in the part of a room that is.
    - **Not yet:** `--host` hasn't been tried from another computer (Windows wants an administrator's word first; the error names the command).
    - **Not tested in game.**
  - **What else the C# needed the Python for: built.**
    - **What blocks are for** (`Library`; `generator/data/blocks/families.json`; `SEGenerator families`): the catalogue's rules as data, asked of the installed game's
      blocks, so there's no list to make anew after an update. The 1,503 blocks of the Python's list come out the same but for the services terminal
      (an access panel, not a damaged conduit); the 73 the game has had since are known too. The Python still reads its list.
    - **The game's own grids** (`GameGrids`; `SEGenerator gamedata [--check]`): the same cache and list (`build/game`), written by the game's reader; every name,
      category and kind as the Python's, and 24 designs compared block by block the same. It doesn't write `research/game-content.md`.
    - **Pictures** (`Shot`; `SEGenerator shot SOURCE FILE.png`): the Python's, with a server of its own; a design that can't be read is told of, not pictured.
    - **Blueprints are written whole or not at all.** A build stopped after its file was written takes it away; one that fails the last check keeps it, with
      `faults.txt` beside it.
    - **A target no number of thrusters reaches** is refused in the Python too (its fault as well).
    - **Left in Python:** what's run once to learn from the corpus, whose results are data both read (`calibrate`, `kits`, `analyse --corpus`, the survey and sample); the flat
      `render`; `mods fetch` (it asks the Steam Workshop MCP); `doctor` (the C# program needs no such check: it runs in the game's own code or not at all); and `sketch` with its LCD pictures and platforms, the one way of making designs not ported
      (the owner, 2026-12-25: the pull requests first; `sketch` when a hull from drawings is next needed).
  - **The first designs looked at** (the owner, 2026-12-28, in the viewer; the Python does none of this):
    - **Where a hull is cut:** a slice whose blocks nothing beside it goes on with (a crest, a corner, one odd panel) counts for less, as
      each repeat of those is a box or a rib. A place said as a share of the length is about there. The bridge itself is parted only where
      nothing else can be, so it moves on whole and the room is won behind it; a station asked for by its number holds.
    - **What the new part is skinned with:** a run isn't carried over pieces fuller than itself, a bump cut at its crest stays whole and the
      hull goes on under it, and a lamp or tube bolted onto the hull leaves no cube.
    - **Furniture keeps clear of the ways through a room** (`Circulation.Through`: between its doors, climbs and single passage frames), stands
      on a deck's own floor (no ledge, no other furniture), and no new zone starts in the bridge.
    - **A new room's door** needs floor one can stand on before it, and the room must be reached from inside, not only from space.
    - **Which way up:** the side a block stands on is its default mount point. In another's place (`--replace`) a machine is turned onto it
      where its ports and the room allow, and otherwise as much of it is held as can be.
    - **Thrusters in a ring** (`--bank WAY:shape=ring`) round the bank's biggest, the side with the fewest first; plating behind one that wouldn't hold
      it becomes a cube. Those that find no place there aren't put elsewhere, nor is
      any where no thruster pushes that way; a ring takes no `:size=`. A side
      thruster's twin has to stand in the ring asked for on its own side, or neither is added. `--bank` and `--thrust-fill` take `grid:G:` for a docked craft,
      whose carrier's bay is stretched where that makes the room.
    - **Not tested in game.** Furniture placed far from the conveyors still joins none, with a warning.
  - **The second look** (the owner, 2026-12-28; the Python does none of this):
    - **A cut that isn't flat** (`Notches.cs`): each column of a moulded stretch is parted where that shows least, up to 4 cells from the
      station, as a minimum cut through the hull. Corners, stripes, gates and mirrored halves stay whole. `:cut=flat` keeps the plane. A
      notched cut that loses more than 15 % of the floor a flat one adds isn't made, and where it breaks something the flat one is built.
    - **Which station:** with `auto`, of the 12 best the one that shows least for the floor it adds goes first.
    - **What's repeated:** a column that has a pattern of 2 to 4 blocks goes on with it. A pipe, beam or trim that ends at the cut goes on
      with the straight piece of its set that has the same outline there, by the models (`Mates.cs`); one with no such piece isn't copied,
      unless people stand on it or it fills a hole in a wall.
    - **Conveyors to furniture:** where `--stage networks` lets them through the plating, one may take the place of the wall lining right
      behind a port, which the machine hides; never for a way over the outside.
    - **Docked craft** are known by the connector they're saved against, not by the `Connected` flag, which the game no longer writes; a
      stretch that would pull one off its connector isn't made.
    - **A room bolted on is finished as the hull is** (`HullStyle.cs`, `RoomHull.cs`, `RoomDress.cs`): its foot eased into the hull with the
      slopes the hull has, bands of colour carried round it, its edges in the hull's edge paint, and the hull's own airtight windows, lamps
      and lines of pipes, each only where the hull has enough to be a style. `:plain` as HOW leaves a box.
    - **Floor goes on** (the owner's third look, 2026-12-28): a solid piece of a deck that people walk on is repeated even where nothing like
      it stands beside it (`Slices.IsFloor`); a panel between two lamps was left out, which left a passage open to the deck under it. It
      costs a cut no more than a run of plating does. Helps any stretch through a deck whose pieces take turns.
    - **A bridge stays whole:** a notched cut from a station clear of the bridge doesn't reach into it either.
    - **Flat in its turn:** at a station where no notched cut is better than the flat one, the flat one is tried before the next station's.
    - **What a bay gives up for a craft:** no fitting that only the new thrusters' flames reach, where the craft's own flames did before.
    - **Not tested in game.** The biggest station still falls back to a flat cut: a notched one lets its air out, and why isn't known.
  - **Approved designs as regression checks** (the owner, 2026-12-29: "improvements should still win when regression checks detect
    drift"): `research/tools/approved_designs_test.py` builds the six designs the owner approved again and says whether each is the
    same, better, changed, mixed or worse, by fifteen measures of any design (floor missing under the walk, blocks of the source
    lost, machines off the conveyors, craft off their connectors, targets, airtight rooms ...). Only worse and mixed fail; better is
    accepted, changed is looked at. Tried on the ten versions the owner had turned down: seven fail for what was wrong with them, and
    three, turned down for their looks, show as changed. Unlike the locked reproductions these build with settings unlocked.
  - **Smarter conveyors, and vents set in the walls** (the owner, 2026-12-29, on a station with a vent in every room: vents hung in the open
    and across paths, on long strings of full blocks beside tubes they could have joined; "Conveyor routing and placement should be smart
    enough to know which style is in use ... and whether or not it's passing through a wall/floor/ceiling that needs to be kept sealed"):
    - **A way may branch off a line** (`Router.Branch`): a tube, duct or pipe it comes by becomes the T of its own kind, or a full junction.
      Before, only a free port would do, so whatever stood beside a tube was led round to the nearest end of the network.
    - **Through a room**, off the walk and against a wall or ceiling, in the pieces the design shows in its rooms (bare tubes where it shows
      none; `--conveyor-pieces room=SET`). In what bounds a room it stays a full, airtight block.
    - **Over the outside** a way keeps to the hull: no more than two cells with nothing beside them.
    - **Vents:** flush in a wall, ceiling or floor first (a floor people walk on last of all, "least preferred"), hanging only where nothing
      else will do, and said so. Their own line goes inside if it can and is short (12 cells, 8 over the hull), or the room goes without.
    - **`--conveyor-networks join`** (off unless asked, the owner's choice): where a room's nearest conveyors are a network with no oxygen, the
      two are joined. Before, a long way could join two networks a design keeps apart by accident; no piece laid may now have a port
      it doesn't need at another network (`Router.JoinsOther`).
    - **What joins a block may hide it:** a pair of terminals was judged by what's seen before its twin and their line stood, and then
      counted as off its place, so a stretch made to fit went on to 7 cells where 3 do. The rules are asked again once all of it stands.
    - **`:fit` stops at the first length that holds everything where it's allowed.** Machines against a room's walls counted as off
      their place, those in a closet didn't, though `--machinery-rooms both` allows either (and the rules want a terminal there).
      `--machinery-rooms dead` still makes the hull long enough for all of them.
    - **A false wall** no longer goes up in a thruster's flame.
    - **Speed:** whether people still get everywhere is settled round what was added where it can be (`Walk.IsRoundAbout`): the biggest
      station with vents 96 s before all this, 216 s with the ways through rooms, 28 s now.
    - **An idea for later** (the owner): a container or vent with ports on both sides could take the place of a piece in the middle of a line.
    - **Not tested in game.**
  - **For SE Offline's next pull request** (CodeRabbit on its first, both minor): a mod switch should say when a session
    component failed to load again, and `GridScene.Probe` when a grid failed to close.

- **Round 17: the port pair's rows, the side lights, the cargo room, the irrigation in view** (the owner, 2026-11-21:
  "The port side assembler should be at stations -7..-8, and the port side refinery should be at station -10..-11.
  The assembler should rotate 180 degrees so that its 2 upgrade modules on buttock -1 also rotate 180 degrees and move
  to buttock -3. Please remove the search lights on the port and starboard sides at station -12. Remove all of the
  small cargo containers (fill appropriately, re-route conveyor network including removing unnecessary conveyor
  branches). Then place 2 bulk cargo containers at stations 1..6, waterline -3..-1, and buttock -3..-1, 1..3. Carve
  out a path down to waterline -2 buttock 0 so that this becomes the cargo room. ... connect the cargo room to the
  production room through the neck at waterline -2 without breaching an airleak. Move the irrigation to the
  production room where it's visible and put the 2 farm plots directly on top of it"; the cards: the cargo room as a
  manual step; "Not passage, corridor blocks were what I meant": research/terminology.md):
  - **The IV's request** (`ofsv_iv_test.py`): `--production-rows port.assembler=-8..-7 port.refinery=-11..-10`,
    `--irrigation visible`, and two manual steps written by `research/tools/ofsv_iv_cargo_spec.py`: at `after=decks`
    the small containers out (`fill`, `prune`) and the two bulk containers in (the build's routing joins them); at
    `after=build` the aisle, the tunnel of Signal corridor blocks along buttock 1 at waterline -2 and a ladder shaft
    up onto the production room's walk (the source's refineries and assembler stand under the neck until the build
    moves them: carving there at `after=decks` took one out and let the air out). Each step's cells are checked
    against the blueprint that step edits.
  - **Generic changes (each helps any request that uses them):**
    - `--production-rows SIDE.KIND=A..B` (production.py): the stations a side's refinery or assembler stands on; the
      side it doesn't name keeps the place it takes without it; rows that don't fit warn and fall back. The modules
      outboard (round 16's inboard rank) turned the port assembler as asked.
    - `--irrigation visible` (furnish.py): the irrigation stands on a room's floor off the walk where every cell on
      top of it is free room air and one is beside the walk (a catwalk laid since the walk was found counts), on a
      block, never hung over air; the farm plots take its tops (the far one reached from the near one); its side
      port facing the room, it keeps its place and the network repair joins it.
    - Manual-step removals (edit.py, reproduce._apply_manual): pruning stops at a machine's own feed; the lines a
      removal cuts are rejoined at build as a stretch's are (stretch.json "rejoin"), and parted-line ends the edit took
      out are remapped to what's left of their run; every cell of a removed block is backfilled (pruned pipes only
      where embedded) and listed as fill a duct may take, not as hand-placed.
    - Fairing (fair.py) carries a manual step's hand-placed blocks and painted zones (they were lost after a
      `:fair`, so no repair knew the containers were hand-placed); `drop=` sees a fitting behind another fitting on
      that face (the side lights behind their thrusters).
    - The network repair (adjust._buried) may route a hand-placed block's feed through the interior armour round
      its ports (off the skin, no room's wall): the starboard container, set in solid hull.
    - The walk model's ladders (analyze/walk.py): every footprint by a column on each deck it spans reaches the
      others (only the first footprint of the upper decks led down: a shaft entered from the walk's side was a dead
      end).
  - **Results:** `ofsv_iv_test.py` passes in full (62 checks: one conveyor network with machines, sealed share 0.95,
    the aisle walked to and sealed). Regression: see the commit. **Not tested in game.**

- **Round 16: the production room in one pass, the checks counting what shows** (the owner's card, 2026-11-20):
  - **Only what shows counts** ("Count only visible ones"): round 11's neck-feed check flags a conveyor piece in the
    neck's room rows only where it faces a room's open air (a duct buried in a wall cell is in the hull); round 14's
    checks likewise: a pipe bounds a room only where it faces open air (not a cell holding another piece, which the
    air analysis counts as room), and a junction is the set's shape for ports on three axes (no straight, bend, T or
    cross takes them).
  - **Refineries and assemblers in one pass** (the owner: "The refineries and assemblers should be placed in the same
    pass. The OFSV IV could move the refinery to make room for the assembler to rotate, and the farm plots can move
    elsewhere to make room for the refinery (or assembler). Interior symmetry is not nearly as important as exterior
    symmetry for the OFSV series. So the refineries do not need to be placed directly opposite to each other"):
    `production.layout` takes each side's places (its refinery's rows along the room; its assembler aft or fore of
    it, as the plate poses it or turned lengthwise where an end port meets the refinery's) and picks the pair of
    sides with the most assemblers joined, then the refineries opposite, then the plate's arrangement, then the
    row nearest the room's aft end. The farm plots come after (furnish), so they already give way.
  - **Grow the room** (the owner: "offer to grow the room (and in turn apply a bulge or stretch at the appropriate
    place to shift the adjacent blocks)"): a production machine, or a furnished piece, no route reaches is warned with
    a longer stretch among its fixes (`:fit`, recommended for the production room's machines), and `:fit` counts
    them again (round 15's warnings had stopped naming it: the III variant's irrigation, routed at 6 cells, not 5).
  - **Generic fix found on the way:** machinery placement (`adjust._grow`) re-applied its best place without checking
    the route came out the same (the router keeps what it learnt in its tries) and kept the block unjoined when it
    didn't: deckrooms' irrigation. Now the next best place that joins is taken.
  - **Results:** `ofsv_iv_test.py` passes in full (one conveyor network with machines, as the III);
    `regress4.sh` unchanged; `production_test`, `deckrooms_test` (its short room: both assemblers joined, its
    irrigation on the network), `stretch_multi`, `manual_step` pass. **Not tested in game.**

- **The IV's exterior, round 11** (the owner's card and notes, 2026-11-20; `ofsv_iv_test.py`):
  - **Thrusters under a grown end's chamfer move out with the skin** (the owner: "the top/bottom thrusters are sunk
    into the armor again"): a thruster within the end chamfer's run of stations past a bulge's span, its nozzle level
    with the end station's outer face and its flame facing the way that side grows, moves out with the side; the cell
    it leaves is armour, and the chamfer never fills where it lands (`bulge`, `end_movers`). On the IV: the
    production section's four up/down thrusters at station -5 (sunk since round 9), the stern's four at station 9
    (sunk again once round 10 undid the stations 9-12 height growth), and the neck's side thrusters under the two
    sections' width chamfers. Helps every bulge with thrusters just past its ends.
  - **Farms over the end chamfer:** a new knob, `--sun-edges KIND=take` (`sunedges:`): a sun block may take the hull's
    edge pieces it overlaps (armour that isn't a cube, on the outside, no room's air beside it), which seed places and
    go when it's placed. The neck's fifth row (station -5) now holds farms like its neighbours: 20 on the neck,
    oxygen on top and algae underneath (`--sun-surfaces oxygen=top algae=bottom`), none off it.
  - **Reinforced conveyor tubes:** a new knob, `--conveyor-pieces reinforced` (`conveyorpieces:`): once every route
    is laid, each junction the build added that uses two or three ports in a line, bend or T becomes the reinforced
    conveyor tube of that shape, where every face toward air inside the hull seals and no neighbour is left joined by
    nothing (`routing.reinforce`). On the IV: 49 junctions. Helps any build whose added conveyors should look like
    armour.
  - **The second build (forward thrust x1.2)** put its fifth new rear thruster in the keel's tail tip under the
    beacon, a cell past the bank's nozzle plane: the width-only stern frees fewer places in the bank. The owner:
    bank only, and bank controls first (queued under "banks"); the test skips that build until then.
  - **Left as found:** the replaced refinery under the neck leaves three sealed one- and two-cell voids in the keel's
    armour (the replace step plugs only cells that would open a room or the outside).
- **The IV's exterior, round 12: fairing the corners and edges** (the owner's cards, 2026-11-20: "corners/edges of
  the ship", deferred until after the Lormar-inspired smoothing; "All three, one batch": the nose, the sections' ends,
  the stern; on the build with the farms and solar; `ofsv_iv_test.py`):
  - **A new chain step, `--stretch ...:fair`** (`generator/fair.py`, last in the chain): every seam growth made
    (seams.py) has its pieces refitted to the grid's armour occupancy blurred a cell wide and cut at half, and to
    their neighbours' faces, in the light armour shapes the source's own skin uses. A seam whose shape pair and
    direction also form a seam in the chain's source is the design's own (the III's 1:2 bow and stern corners) and
    stays. A refit is kept only where it scores better and seams no more, its faces toward blocks that stay, inside
    air or rooms as solid as before, and every piece still mounted. On the IV: seams 94 -> 23, 12 of them the III's.
    Helps any grown hull (bulges, widened cockpits, stretches).
  - **Fittings set in the skin don't bend its run** (the owner: the armour beside the aft camera should "use the 1:2
    tips and orient like the armor around it instead of facing the base at the camera's sides", and the same around
    the searchlights): after the seam passes, each piece beside a one-cell fitting in the skin (lights, cameras,
    searchlights: `fair.FITTINGS`) takes the pose of the piece beyond it along that line, if it seams no more there
    and stays mounted; then the seam passes run again with those pieces held. A face toward a block that stays may
    change only where the copied piece already meets a block the same way (a 1:2 tip's thin edge). On the IV: the
    aft camera's two side pieces become 1:2 tips like the row, and the stern's side lights stay as they were (the
    copies would have added seams).
  - **A new token, `--stretch ...:fair:drop=TYPE@PLACES`** (the owner: "remove the 2 search lights, and get the hull
    to smooth the area around them better"): the main grid's one-cell blocks of that type facing out of the named
    surfaces (top, bottom, sides, ends, by the ship's axes) are taken out before the fairing. Each cell is first a
    cube, then takes the run's piece where its two sides along a line agree. On the IV:
    `drop=Searchlight@top+bottom` takes the nose's top and bottom searchlights, and their rows run through as 1:2
    pieces; the two flush in the sides stay.
  - **Not yet tested in game.**
- **Thruster banks, round 13** (the owner's cards, 2026-11-20; `ofsv_iv_test.py`, the second build):
  - **The decisions:** the IV's rear as 4 banks by type, mirrored; a bank keeps its shape as it grows; where no bank
    has room, the row rule places the rest and warns; thrusters only for now. Then the spec: "add 6 ion thrusters so
    there's a 2x3 rect of ion thrusters on each ion bank. add 4 h2 thrusters so that there's a 1x3 rect of h2
    thruster banks just past the 2x3 ion thruster banks. Grow the hull if needed to keep the thrusters protected
    similarly to the OFSV III's original configuration", outboard (the ion widening away from the centreline, the
    hydrogen moving out past it). The odd step: "warn with auto-fix options to round up or down to keep the mirrored
    pair. Offer adding a new thruster bank and where it would go."
  - **A new knob, `--bank DIR[.TYPE][:FIELD=VALUE]...`** (auto `bank:`; `adjust.bank_knob`, `_Banks`, `_bank_layout`,
    `_bank_cover`): a direction's thrusters as banks, read as the banks pass reads them (within a cell of each other;
    `split=type` or a `.TYPE` entry: one bank a type). Each thruster a target adds goes beside a bank's own, in its
    nozzle plane, keeping its shape (`shape=keep|linear|rect|square|cluster`, `max=N`), ranked before any other place
    however much closer the other's step lands; `mirror=yes|no` over the request's symmetry.
    - `size=WxH` gives a type's bank its place across the flame axis (W the horizontal way, H up), grown toward
      `grow=out|in|up|down`, or `beside=TYPE@out|...` another bank's place; its own thrusters outside it are taken
      out and placed in it again (their template kept: the bank's style), their freed cells and flames usable, and
      the hull's plating in a placed thruster's flames goes.
    - `cover`: armour cubes (the hull's nearest, painted as it is) in the open cells beside the banks' thrusters and
      their flames up to the outer nozzle plane; where nothing holds one, the hull's plating behind it is made a cube
      first (the hull grown there).
    - `odd=down|up|single`: a mirrored bank one short never takes a single on the centreline off a bank (the tail
      tip); it stops a step short and warns, with fixes to round up a pair (`odd=up`, recommended) or place a new bank
      of one on the centreline, naming where (`odd=single`).
  - **Generic fixes found on the way:** a route that passes behind another block's port now has its piece there made
    a full junction and joins it (a mirrored twin's port behind its sibling's feed); the reinforced-tube pass
    (round 11) keeps only the swaps that leave every room as sealed (a run of two tubes let the main room's air out
    through their faces toward each other, which the per-face check didn't see); a block typed as a junction gets
    the junction's object type (`_swap_xml` alone keeps the old one).
  - **On the IV** (`--target thrusters.forward.ion=+6 thrusters.forward.hydrogen=+4 --bank
    forward.ion:size=2x3:grow=out --bank forward.hydrogen:size=1x3:beside=ion@out --bank forward:cover:mirror=yes`):
    a 2x3 ion bank a side at x 2..3, y -1..1 (nozzles at station 11 as before), a 1x3 hydrogen bank a side at x 4
    (its own plane, Industrial kept), 16 armour cubes at x 5 and above and below the hydrogen's flames, and the
    stern's sloped corners behind them made cubes; no loose block, the rooms as sealed and every thruster on a
    network as in the build without banks. Helps any design whose thrusters should grow as banks.
  - **The shroud refined** (the owner's card: "Refine the bank shroud"): the cover's cubes and the corner pieces made
    cubes are faired by `fair.refit_cells` (the chain fairing's rules on a stage's own cells and those beside them:
    the blurred hull surface, the neighbours' faces, the grid's own skin shapes, faces toward a thruster or air inside
    as solid as before, every piece mounted; each pass decided from one state and applied together, so it doesn't hang
    on the order). On the IV: 36 pieces, the shroud's outer edge 1:2 bases and corner tips; `cover=cubes` keeps cubes.
  - **Conveyor pieces face their armour out** (the owner, 2026-11-20: the H2 thrusters' armoured conveyors "appear to
    be the same orientation instead of mirrored ... Preference is armor facing out"): after every route and the
    reinforced-tube pass, each one-cell conveyor piece the build added turns about its ports to the pose whose airtight
    faces look furthest out (open space outside 3 cells deep, then air inside), never its supports toward air inside;
    mirrored twins take each other's mirror image where it scores as well; one whose supports still show (open space,
    or a hull piece that doesn't cover the face) becomes a junction, armoured all round; any turn that loses a room's
    seal is undone (`routing.face_out`). Every build, every added conveyor (the queued conveyor spec's "armour face
    out" preference, first part).
  - **Not yet tested in game.**

- **Tests:** `mirror_settings_test.py` (on a copy of the III: the pass, the plan, the site, `--mirror`, the report's
  owner hypothesis; corrections removed after), `bm_test.py` (the panel saved, shown as yours, taken back; all
  passed, no browser left). The III 2381/2381, the frigate's airlock as recorded.
- **Regressions after these changes:** the III 2381/2381; the fore and aft stretches with solar and side thrust, the
  moulded airlock and the frigate's bolted airlock all as recorded (the frigate: interlock placed, sealed share 0.95).
- **Step 2 is built.** Next: Step 3, rooms that move (and with it the generator acting on painted zones, pasting
  onto machines, and marks surviving a stretch). The mirror planes as design knobs shared with the generator come
  with the mirroring knobs.
