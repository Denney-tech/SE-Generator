# OFSV IIIa to IIIe: the OFSV III built from rules

> The III's builder (`tools/`), its blueprints, images and the stored game dumps named here are no longer in this
> repository (2026-12-23): they stay on the owner's computer in the ignored `local/` folder. The generator reads the
> game's data from the install.

Branch `reverse-engineer-ofsv_iii`. The generator `tools/build_ofsv3.py` builds five variants from
one set of design rules:

- **OFSV IIIa** (`a`): a replica of the owner's OFSV III (Workshop 3360816659, copied unchanged to
  `reference/OFSV_III/`). The only intended difference is the name: every "OFSV III" reads "OFSV IIIa".
- **OFSV IIIb** (`b`): the III with food production (4 algae farms, an irrigated farm plot, a food
  processor), stretched amidships to make room. It keeps every function of the III and its
  shape and style.
- **OFSV IIIc** (`c`): the IIIb with 4 oxygen farms fore of the solar panels, on flanges extended
  3 cells forward, and a one-cell fore bay so the farms feed amidships.
- **OFSV IIId** (`d`): the IIIc as a captain's suite: bed, desk and programmable block behind the
  bedroom door, fully enclosed, the galley moved into the bay behind the farm room (IIIe's bay length).
- **OFSV IIIe** (`e`): the IIIc with the captain's office as its own room, with its own door off the
  bay's walkway, aft of the farm room.

The food variants (IIIb on) share the galley layout: the inset kitchen faces the food processor, the
programmable block stands by the hall doorway with the desk past it, and the bar counter serves the
galley. The owner's in-game review of 2026-09-28 (`notes/in-game-review-2026-09-28.md`) set most of
the interior and layout rules below.

**Dead space is the owner's call.** When a layout leaves dead space, list it and ask the owner what
goes there; never fill it with armour or conveyors on the generator's own account. The build
prints `PROBLEM DEAD SPACE` for a cell a layout move leaves empty in the III's own hull, and lists
every seal-armour cell `seal_rooms` adds to stop a leak, so both reach the owner.

Every variant carries radiation kits as basic supplies (an owner-added supply: the III itself
predates them). Every variant runs the growth rules (below); the IIIa meets the III's ratios by
definition, so it grows by nothing and stays the replica.

**Block sizes (III series):** no large block variants of any kind (large thrusters, large
reactors, large tanks, ...). A rule that seems to need one asks the owner first. The IV–VI series
may use them; that is the other branch's rule.

**Mixed grid sizes (the owner, 2026-09-28):** small-grid blocks can be used on the large-grid ship
(and large on small) as a sub-grid, joined by a rotor or hinge whose head is the opposite grid
size. The game supports this by design. It suits custom turrets, with or without guns: for
example several small-grid LCDs and a seat as a console sub-grid. Pistons must never be used to
mix grid sizes (that would be cheating). The block catalogue lists both grid sizes; a rule that
wants small-grid blocks places them on such a sub-grid (`mount_on_large` in the catalogue).

A rule changed for the IIIb is changed for the IIIa too: the variants differ only in the `VARIANTS`
parameters (`bay`, `food`) and the food rules the `food` flag switches on. The IIIa must still
verify at 100% after any change.

Design isolation: no design or rule from the `ofsv-iv-vi` branch (the IV–VI ships) applies here,
and none from here goes there, unless the owner says so (that includes the IV–VI food farms: the
IIIb's food rules come from the game's block data only). Tools may cross between the branches,
with their source named in the commit.

## Process

1. Change a rule in `tools/build_ofsv3.py` (or the conventions, loadouts, caches modules).
2. Build: `python tools/build_ofsv3.py a|b [--seed N] [--render] [--dry-run]` writes
   `build/OFSV III<v>/bp.sbc`, `manifest.json` and, with `--render`, `views.png`. The build prints
   `PROBLEM` lines for missing companion rules, unexplained single placements and collisions.
3. Verify:
   - IIIa: `python tools/verify.py "build/OFSV IIIa/bp.sbc" reference/OFSV_III/bp.sbc` must report
     100% in every category (exit code 0); `--category C --show N` lists differences.
   - IIIb (no reference exists): `python tools/variant_check.py "build/OFSV IIIb/bp.sbc" "build/OFSV IIIa/bp.sbc"`
     (and IIIc) must pass every check: every IIIa block with its settings, toolbars and groups; sub-grids and
     poses; conveyor networks; sealed rooms; thrust; no collisions; the food chain (sky on every
     algae farm, the plot sealed and irrigated, farms, processor, irrigation and cargo on one
     network); inventories; the manifest rules. It reports the change in mass.
4. Check with the game's code: `OfflineBaker check-bp "build/OFSV IIIa/bp.sbc" -v`
   (`~/Projects/SE-World-Tools/offline-baker/bin/Release/`) must say "no problems found".
5. Install: copy `bp.sbc` and `thumb.png` to `%APPDATA%\SpaceEngineers\Blueprints\local\OFSV III<v>\`
   and delete any `bp.sbcB5` there (the game's cache would shadow the new file).
6. Render (`python tools/bpview.py <bp.sbc> <out.png>`) and commit the generator, blueprint,
   manifest and render together, so every iteration's result is kept. The owner does all in-game
   testing.

Run builds and renders with a time limit (`tools/run_builds.py` or `timeout`); do not poll log
files in shell loops.

## Anti-cheat rules

1. The generator never reads the III. Only `tools/verify.py` and the analysis tools
   (`bpdump.py`, `survey.py`, `hulldev.py`) open `reference/OFSV_III/`. Check with
   `grep -n "OFSV_III\|reference" tools/build_ofsv3.py tools/armorfit.py tools/bpwriter.py tools/caches.py tools/conventions.py tools/loadouts.py tools/sebp.py tools/symmetry.py`:
   the generator may read only game data (`blocks_ext.json`, `meshes.json`, `mirroring.json`,
   `components.json`).
2. Hull armour comes only from the hull shape rules (the lines plan: envelope + facet table)
   and the armour fitter, with the orientation and paint rules below. No per-cell armour lists.
3. Symmetric parts come from the game's own symmetry mirror (`Ship.pair`, `tools/symmetry.py`),
   repeated parts from patterns (loops, `tool_head`). A left block the builder turned from the
   mirror is stated with its reason (`left=(fwd, up, why)`).
4. A block placed on its own (`Ship.put`) must state why (`why=`), and its rule names the
   companion rules that complete what it needs (the helm needs its structure, access and
   toolbar; the tool arms their heads and the conveyor network; the doors' automation the doors;
   and so on). The build and `verify.py` (category `rules`, from `manifest.json`) fail when a
   reason or a companion is missing.
5. Settings, names, groups and toolbars come from conventions (`tools/conventions.py`: what the
   game writes for each block type) and stated rules; a one-off setting is stated where the
   block is placed.
6. Inventories come from seeded loadout rules (`tools/loadouts.py`: allowed items and amount
   ranges per role), never copied lists. `verify.py` checks the IIIa and the III against the
   same rules.
7. Stored state that no design rule can produce (seat poses, turret and searchlight aim, timer
   phases, item counters, the saved oxygen-room list) is carried as recorded state with
   `recorded(...)` or `PRESSURISATION`, labelled as such. It is never used to place a block.

## The design rules (summary; the full text is the rule registry in `build_ofsv3.py`)

- **Hull.** A lines plan: a core 7 wide, 5 tall from z -1.5 to 12.5 with side flanges amidships
  (x = ±4 on the y = ±1 decks, z 3.5..9.5), trimmed by a table of facets (45° chamfers on the
  long edges, 1:2 falls at the nose and tail, the chin, bow steps, flange caps and roots). The
  fitter picks each cell's light-armour piece.
- **Armour orientation.** Pieces that look the same in place (within 5% of the cell) are told
  apart by rules: full blocks Forward/Up; slopes with their Up outboard; inverted corners with
  neither axis along x; otherwise the first orientation in the game's direction order. The left
  half is the game's symmetry mirror of the right, except the hand-set inverted corners (the
  right one's Forward, Up to the Right).
- **Paint.** White hull, gold trim and machinery, grey decks and cores; the `PAINT` table
  (first match wins) places the gold edge chamfers, underside flange caps, waterline band and
  bridge flanks, the white hall ceiling, the grey deck plating, flange roots and keel core. Three
  props keep catalogue colours.
- **Layout.** Bow: the bridge helm on the upper deck with its canopy corners, passage, cockpit
  door and two cryo rooms; tool pistons below (drill centre, welder starboard, grinder port) and
  magnetic-plate pistons beside the helm. Amidships: batteries, reactors, gyroscopes and gravity
  generator, the gas plant, refineries and assemblers under the decks, turrets on the spine,
  connector pistons on the flanks. Crew deck: the fore deck, hall, captain's quarters
  (starboard), bathroom and medbay (port), airlock and hatch aft, the stern gangway.
  Propulsion: 26 modular ion thrusters on all axes, 2 small hydrogen thrusters aft.
- **Configuration.** Names follow the game's default naming (numbered in build order) unless the
  owner named the block; groups carry the `[OFSV IIIa]` prefix; the helm's toolbar is laid out
  in pages (systems, mining, tool arms, docking, cameras, production); the door automation is an
  event controller, a one-second close timer and the airlock sensor.
- **Conventions.** Owner and share mode only on blocks with a computer component; the first
  three cargo containers and the production, gyro, detector and gravity blocks share with all.

## Variant rules (all variants; the IIIa has `bay = 0`, `fore = 0`, no food or oxygen farms)

- **Midship bay.** The lines plan gains `bay` cells of parallel mid-body at the station between
  z = 8 and z = 9: the bay repeats the last midship cross-section (`unstretch`), the stern moves
  aft. Paint is judged at the III's stations, so the bay is painted like the midships.
- **Fore bay (IIIc on, `fbay`).** A second stretch at the fore station between z = 3 and z = 4
  (the bow store and the keel stair's row; no III block spans that cut) repeats the section
  before it. It lengthens the forward engineering deck and the flange extension, so the flipped
  oxygen farms end just fore of the hull-slope thruster's row and feed beside it. The crew
  walkway and the keel run through it; the III's keel stair now lands on the new keel cell.
  `world_z` maps a III cell to the ship; `iii_z` gives the section a cell repeats; `zone_z` counts
  the fore bay as forward engineering.
- **Station rule.** A main-grid block whose min cell is at or aft of a station moves aft by that
  station's bay (`Ship.put`, `world_z`); `station=False` marks a cell already placed. Sub-grids
  move with their base block.
- **Relative rules.** The interior airlock door stands in the airlock's fore wall; the hall's
  walkway runs on to it through the bay; the flange walls run the flange's full length (sci-fi
  walls at the ends, plain between, except where a conveyor passes).
- **Bay bridges.** Every conveyor connection crossing the station continues through the bay: a
  duct run as ducts, any other as junctions (the tanks to the aft cargo and the hydrogen
  thrusters, the refineries to the aft junctions, the medbay to the airlock vent, the vent duct).
- **Flange fore extension (IIIc, `fore`).** The facets that shape the flanges' fore ends (caps,
  deck caps, roots, the bow chamfers in the flange band) move forward `fore` cells with the
  flange; the flange walls start behind the moved cap.
- **Oxygen farms (IIIc).** Four oxygen farms lie lengthwise on the flange decks fore of the solar
  panels, top and bottom on both sides, panels to the sky, ports aft (amidships: a feed at the
  angled bow cannot be armoured). Each port meets a deck junction beside the hull-slope thruster
  and a flange-wall junction below (above) it, as the algae feed, and joins the network through
  the feed router (`routing.py`: the cheapest junction run, hidden hull cells first, the hull's skin
  next, open space last, never through a block), routed on the starboard side and mirrored to
  port. A junction in a hull cell wears that cell's paint.
- **Farm valleys.** The flange-deck cell between the hull's 45 degree chamfer and a farm (or its
  feed junction) is a 45 degree slope rising from the chamfer's foot to the farm's top, a V with
  the chamfer, top and bottom. Full cubes stay on flat faces (the roof and keel).
- **Food (IIIb).** Four algae farms lie lengthwise on the flange decks aft of the solar panels,
  top and bottom on both sides, panels to the sky, ports forward; each feeds through a deck
  junction and a flange-wall junction into the hull (top ones down beside the farm room to the
  keel deck, bottom ones along the lower deck) and on to the bay bridges. The farm room is the
  bay's starboard crew deck, open to the hall walkway: food processor by the walkway, farm plot
  over the irrigation system on the keel deck, farm stores on the outer wall. The helm's
  production page adds slot 47, Food On/Off; the `[OFSV IIIb] Food` group holds all food blocks.
  Loadouts: an ice charge in the irrigation system, seeds in the farm stores.

## Growth rules (all variants; `tools/growth.py`)

The targets are the III's own ratios, measured from the IIIa this generator builds (the III's
reference file is still never read), so the IIIa adds nothing:

- **Thrust:** every push direction keeps the III's dry thrust-to-weight (1.09 g forward, 0.36 g
  the others) at the variant's mass; forward keeps the III's ion/hydrogen split of force (about
  half each, within 0.15), the other axes are ion only.
- **Batteries** carry peak load: output at the III's ratio to the worst-case ion burn (forward +
  the strongest lateral + the strongest vertical; 48 MW for 47 MW in the III).
- **Reactors** are the primary rechargers, off by default: output at the III's ratio to battery
  output (30 / 48 MW). **Hydrogen engines** are the last-resort backup, off: one for every three
  reactors (floor), no minimum. The crew switches them by hand (reactors first, engines last:
  hydrogen goes to the thrusters first); no automation.
- **Hydrogen tanks:** the III's tanks per hydrogen consumer (1 small tank per 2).
- **Solar** is a bonus (not counted as generation): panels at the III's panels per battery. They
  fill free flange-deck length first; if none is left, the solar decks widen by an open 2-cell
  row of panels beside the III's panels, as long as the panels need, rounded off at both ends by
  triangular corner panels; the next row widens again only when a row is full. The widened row is
  panels only, with no armour under it (the owner's preference, from an in-game review: the III's
  detailed flank stays visible).
- **Units:** mirrored pairs (the lateral thrusters: one per flank for each push direction;
  engines and tanks: single).
- **Convergence:** `growth.size` iterates (added mass calls for thrust, thrust for batteries, ...)
  and fails if a pass adds more mass than the one before; the build prints the pass table.
- **Placement:** thrusters extend their bank along the hull wall where a nozzle's flame clears the
  ship for 4 cells, at most 6 cells from the bank, in mirrored pairs (the lateral banks grow as a
  pair: one per flank), taking the nearest bank thruster's roll and paint. The side banks (flames
  across the ship) must stay one row along the hull, in line with the bank (same nozzle plane and
  height, or offset for the vertical banks); when no in-line slot is left the bay grows (the
  owner's preference, from an in-game review); machinery takes hidden hull cells (no open-room neighbours), the bays
  first, and joins the conveyor network through the router. Growth replaces armour only.
- **Airtightness first:** a thruster's open (unsealed) faces never meet a room's air, directly, through
  an empty hull cell, or through a block that does not seal; a solar panel never takes armour that
  holds a room's air in; the cells around an enclosed office are never taken by growth.
- **Finishing mass:** if the steps after growth (floors, seals, conveyor pieces, decor) leave the
  ship short of the III's thrust-to-weight, the build sizes again with that mass counted.
- **Out of space:** the bay grows a cell (or, for solar, the flanges widen) and the build reruns.

## Ship areas, navigation and economy (all variants; the IIIa passes them by construction)

From the owner's in-game review (2026-09-28):

- **Zones and themes** (`tools/zones.py`, `tools/catalogue.py`, `reference/block_catalogue.json`,
  `notes/block-catalogue.md`): every block of the game (1503: 934 large grid, 569 small grid) is catalogued with its
  family, themes and zones. 27 zones: the III's 11 (bridge, crew deck, engineering, stores,
  airlock, tail, bow, flange, skin, exterior, interior; measured at the III's stations, so the bays
  carry them) and 16 room zones (quarters, office, galley, farm, medbay, lounge, workshop, armory,
  cargo hold, hangar, lab, comms, reactor room, maintenance, transit, hardpoint) that rooms declare.
  Themes are block palettes (domestic, command, industrial, agricultural, military, science,
  exterior, structure): a block may go where its themes meet a zone's; a ship-wide style sits on
  top (the III house style: prefer the III's variant families). A block's zones are the III's own
  table (from the III's placements) together with its themes'. Excluded from the III series (the
  owner): ground-vehicle parts, station/economy/debug blocks, Prototech. Excluded everywhere: blocks
  of DLCs the owner does not own (Prosperity, Economy2; `UNOWNED_DLC` in `catalogue.py`). A block
  the catalogue excludes or does not know fails the zones check.
- **Placement roles** (the owner, 2026-09-28; `roles` per block in `reference/block_catalogue.json`,
  tables in `notes/block-catalogue.md`):
  - **Inset blocks** (inset kitchen, bookshelf, bed, button panel, lights, walls, connectors ...)
    do not fill their cell and are treated as wall. One takes a wall cell, substituting for or set
    into the wall a rule draws, or stands in a room cell where it blocks no path. Its 1-2 room faces
    face the room it serves (the III's inset kitchen); its 1-2 back faces are wall to the
    neighbouring room or wall. Inset lights and sensors may be ceiling. An inset block may be floor
    only with its face used as wall or ceiling, never facing up. Room faces come from the model's
    detectors, else the open mount faces; blocks with neither are marked "assumed Front" until the
    owner confirms them in game.
  - **Interior walls** belong in interior spaces. Their top and bottom also serve as floor and
    ceiling. Decorative interior walls have transition pieces that must align with each other.
  - **Aligned sets**: decorative blocks with several versions that must line up (same-grid sets of
    two or more, grouped by name). Most align face to face (walls, windows, floors, panels); some
    align end to end like conveyors but carry no network (pipes, air ducts, conduits, catwalks,
    railings, corridors, beams).
  - **Control blocks**: cockpits are exterior pieces a pilot enters from outside; some also have a
    rear entrance reached from inside (a cockpit detector on the Back). The other control blocks
    (the bridge helm, seats, desks, consoles, couches) are entered only from the interior.
  - In the III series, production shares engineering (the keel and lower decks amidships).
  - Batteries go in engineering, or on the crew-deck outer wall behind armour.
  - Reactors, H2 engines, tanks and gravity generators only go in engineering.
  - The Warfare reactors are decorative and need not be reached (the owner, 2026-09-28).
  - H2 engines lie lengthwise or sideways, never upright. Where an engine is exposed to a walk
    area its panel (its Front) must be reachable; one hidden in the hull needs no access.
    Guardrails beside an exposed engine are welcome where there is space (not built yet).
  - A secondary engineering deck (joined by Jefferies tubes) is opened only when a gravity rule
    needs one; no variant does yet.
- **Gravity:** the field reaches from the bridge to the end of the stern gangway, whose catwalks
  get gravity too. The field is centred on the generator; its depth is rounded up to 5 m, and
  its width and height stay the III's 20 m and 9 m. That makes the IIIa 50 m (an owner-approved
  change from the III's 30 m, listed by verify.py); the longer variants get more, computed per build. A further gravity
  generator would go in engineering (primary deck first) if one field (150 m cap) couldn't cover.
- **Stern gangway:** placed from the airlock's hatch, so it always meets the airlock. Characters
  must be able to reach it from the airlock; outside the hull they move between its decks on
  magboots or jetpack. The catwalks are also decor (they cage the stern entrance and the
  antenna); the III series keeps catwalks for this.
- **Programmable block:** decorative outside its utility. It is a filler in command, crew and
  technical areas and never blocks a path. An extra, hidden programmable block is added only when
  scripts need it and no decorative spot is free.
- **Conveyor-fed machinery** (O2/H2 generator, irrigation system) needs no hands-on access in
  the III series.
- **Walking and access** (`tools/interior.py`, `tools/walkmodel.py`):
  - A character walks the blocks' real shapes: every block's model (`reference/meshes.json`) is
    sampled into 0.25 m voxels; a character stands where there is floor and clear body height
    (0.5 to 1.75 m) on a 1.0 m footprint (the game's player collision: 1.0 m wide, 1.8 m tall) and
    steps between neighbouring footprints; in a passage the owner has walked (corridor channels,
    doorways, stair ramps and stairwells) a 0.5 m lane is enough, reaching half a metre out of its
    mouths so it joins the open space beside it. A corridor is
    entered only at its open ends (a T or X also at its side); a narrow stowage only along its
    channel (all corridors are walkable along their length: the owner); a door along its axis;
    half stairs up their ramp between their railings. The stern gangway beyond the hatch is walked
    on magboots, whole cells.
  - Where the models mislead, the owner's in-game findings win: the bar counter is served from its
    Back (its body runs along its Front); the captain's desk is a seat, used from its chair side
    and never walked through.
  - Rooms are reached on foot from the bridge and the airlock. Every open cell has a floor.
    Machinery that isn't floor (engines, tanks, generators, farms, thrusters ...) never is one; a
    catwalk is laid in a walkway cell that lacks a floor.
  - A block used in person (now including the programmable block, the narrow stowage and the bar
    counter) is usable when a reached footprint touches its use side: its own free space, or the
    strip in front of an access face. Access faces are the owner's findings (`USE_FACES`) first,
    then the faces the model's interaction detectors sit on (`reference/block_orientation.json`),
    else the sides its mount points leave open.
  - The bay's engineering deck has a walkway along the keel, down half stairs from the crew
    walkway; the bay's keel walkway keeps up to two corner freight crates where the walk check
    shows them off the path.
  - **Stairs are never obstructed**: the cell over them is empty but for a half catwalk on the
    half they leave free; their top opens onto a walkway; their foot onto a walkway or a block's
    open face (the III's corner freight crate). **Stair handedness:** the half catwalk goes on the
    side where a path leaves the walkway above (the farm row), the stairs (or their mirrored
    subtype) on the other half.
  - A narrow stowage needs an entrance on a walkway (the farm stores run athwartships, one end on
    the walkway, the other shut by the outer wall).
- **Corridors are "hallways", not filler** (the owner, 2026-09-29; not built yet):
  - A corridor block is both a "hallway", a route a player walks, and like a conveyor: a network
    of tunnels that must connect two or more distinct points. Unlike conveyors, which usually form
    one large network, corridors are used to save space or to give a path through areas that are
    not airtight along several axes.
  - They work like walls a player walks through, the way inset blocks are functional or
    decorative blocks that also serve as walls. A corridor lets the rooms beside it do without a
    full block wall next to the "hallway".
  - Passageway blocks can also seal airtight gaps, but they have fewer airtight sides.
  - Whatever corridor or passageway type is used, neighbouring pieces must be of the same style.
    The styles:
    - Signal: Corridor, CorridorCorner, CorridorT, CorridorX, CorridorNarrow, CorridorLight,
      CorridorNarrowStowage, and the window corridors (CorridorWindow, CorridorWindowRoof,
      CorridorDoubleWindow);
    - Fieldwork round: CorridorRound, Corner, T, X, Transition, Light, RoundDoor;
    - vanilla passage: Passage2, Passage2Frame, Passage2Wall;
    - Warfare SciFi passage: PassageSciFi, Gate, Intersection, Tjunction, Wall, Window, Light,
      Corner;
    - floor passage: LargeBlockFloorPassage (and Mirrored).
  - **Never filler.** Corridor blocks, the narrow stowage included, are never used to fill space.
    The one exception: an empty cell beside a "hallway" (the hallway zone) may take a narrow
    stowage, or another corridor piece if it connects to an interactive block's face. Other
    fillers are preferred.
  - **Hallways** (the zone) suit open areas and can simply be empty space; not every cell needs a
    block.
  - **The III's hallway:** every cell in a straight line from the inner airlock door to the
    cockpit door (the crew walkway, x=0 on the upper deck, from the bridge passage door (0,1,2) to
    the airlock's fore door (0,1,8) in the III's cells), plus the two cells to the cryopods and the
    two cells leading to the other rooms. (My reading, to confirm: (±1,1,3) in front of the cryo
    rooms and (±1,1,6) before the quarters and bathroom doors.) The catwalk over the engineering
    deck stays a catwalk for the engineering deck's needs, although its cells belong to the
    hallway.
  - **The pathing zone** (a superset, so rules can apply to all of it): the crew and keel
    walkways, connecting corridors, stairs, stair landings, ladders and doors (airlocks included).
    Like the conveyor network, it is one network: a player must be able to walk to every part of
    it, whatever the sub-zone.
  - **Fillers, by zone,** where a cell can't take corridor or stowage filler:
    - engineering: a battery (as now);
    - crew and quarters: an inset bookshelf or a locker room;
    - cargo and stores: a cargo container on the conveyor;
    - otherwise the cell stays empty and is reported. Never armour.
- **Far from the entrance** (the owner, 2026-09-29): free-space furnishing, the farm-room blocks
  and the keel freight stand as far as they can from the room's nearest entrance, which may put
  them against the hull. An entrance is anywhere the walk area enters the room (a door, a stair's
  top or foot, a corridor's mouth, an open edge), not only a door (`far_from_entrance`).
  - The farm plot, with the irrigation under it, takes the farm room's farthest cell, and the food
    processor the next. The open row stays open.
- **Fore/aft engineering link: deferred** (the owner, 2026-09-29). On the III's keel (y=0), aft
  of the bow store, four rows each block the keel walkway wall to wall: the keel stair (z=4), the
  gravity generator with a gyro each side (z=5), the conveyor row between the docking pistons
  (z=6), and the gas row, H2 tank, O2/H2 generator and O2 tank (z=7..8). A link needs a cell
  cleared in each row.
- **Galley and captain's office** (the food variants; the owner's layout, revised by the review):
  - The inset kitchen turns its working and storage side to the food processor across the farm
    row, its plain back to the office.
  - IIIb/IIIc: the programmable block takes the bar counter's old place by the hall doorway, its
    open corner toward the doorway; the desk stands past it, its chair toward it (no chair stands
    in the way); the bar counter turns its body against the bed and is served from the galley.
  - IIId, the captain's suite (the owner's redefined IIId): an inset wall closes the hall-side
    cell off from the doorway; the programmable block (it seals its front and right) stands by the
    hall, the desk beside the bedroom door with its chair to the suite's floor; the quarters'
    corridor is a straight corridor and a corridor T (sealing the old bed cell over the thruster);
    the bed moves into the old farm row, its sealed back to the farm plot, an airtight bookshelf
    beside it faces the walkway. The galley (kitchen, bar counter) lies in the bay behind the farm
    room, sharing it; the farm plot is used from the galley side. The III's aft stowage is dropped.
  - IIIe: the office is its own room on the bay's starboard crew deck, behind a wall row aft of the
    farm room, fully enclosed: a door off the walkway into two open cells, the programmable block
    and the desk on its outer wall facing them. Every cell around it is its wall, floor or ceiling
    (armoured, shaped by the hull, never taken by growth). In the quarters the freed inside cell
    is bedroom floor (through a corridor T) and the III's aft stowage becomes the bedroom's closet
    in the hall-side cell; the bar counter moves into the farm row beside the plot, its body against
    the conveyor, and an airtight inset bookshelf in its old place seals the bedroom off (round 2).
  - `variant_check.py` matches these moved (or dropped) blocks by `quarters_layout()`, checks the
    kitchen and bar counter are usable from the galley, that the office's desk and programmable
    block cannot be reached with its door shut, and (IIIe) that the office shares no air with
    another room. A door added by a variant joins the door automation and All Doors.
- **Dead space and free-space rooms** (the owner's rules, round 2): dead space inside the hull is
  accessible, never blocked off. After growth and routing, each pocket of empty cells inside the
  hull opens onto the walk area beside it on its deck (through armour the armour rule placed, when
  that is the only wall); a deck no walk area reaches gets half stairs down from an opened room
  above (checked by the walk model, their landings kept open). A pocket of two cells or more is a
  free-space room with a seeded theme (stores, lounge, workshop; below the crew deck always an
  engineering annex), furnished from the theme's palette and listed in the manifest; a single cell
  is corridor storage opening onto the walk area. A cell beside a block that lets air out (a
  thruster's nozzle) is airtight inset storage instead (airtightness first). Beside a flange
  passage wall (it seals only its back and top, and it shapes the ship's profile, so it stays) a
  light armour panel closes the wall's open face and the cell stays open. A pocket nothing reaches
  is printed as `PROBLEM DEAD SPACE unreached` for the owner.
  - The owner's pocket decisions (2026-09-28, `notes/open-issues-2026-09-28.md`):
    - A pocket below a deck is reached by half stairs from the deck above, first. The landing and
      the cell over the stair may be a room's wall armour in added hull whose landing borders a
      walk cell (that armour is taken out; a landing over machinery gets a catwalk). This is the
      starboard lower deck and the IIIc lower port deck.
    - Only when the stairs fail, a pocket may be entered through the keel spine. Armour under a
      walk cell is never removed: a corridor crosses it instead, its roof keeping the walkway's
      floor (the IIIb keel pit came from the old rule taking that armour). A crossing runs
      straight from the pocket through the armour to the walk cell, and never through the skin;
      a stair landing never takes skin armour or an enclosed room's wall either.
    - Stairs are kept only if they make no new walk or access problem (an H2 engine a new walkway
      exposes must have its panel reachable).
    - **Machinery fills dead space nothing reaches** (the owner, 2026-09-29): when stairs and a
      crossing both fail, machinery walling the pocket off from the walk area moves into the
      pocket's far cells. The cells it frees open the pocket toward the walk area, and the pass
      tries the entry and the stairs again. This is no placement preference: inboard placement is
      fine wherever it isn't in the way.
      - Machinery here means growth's power and gas blocks (batteries, reactors, H2 engines, small
        H2 tanks; never one of a mirrored pair) and the conveyors routed to them.
      - III blocks and the irrigation under the farm plot never move.
      - A moved block keeps its pose rules and zones and rejoins the conveyor network. The move is
        kept only if every connection holds and the walk check shows no new problem; otherwise it
        is undone.
      - Conveyors re-routed through the hull become armoured conveyors.
    - A single cell nothing reaches, where the III keeps batteries (engineering, or the crew deck
      behind armour), takes a battery; it needs no walking access. This covers the crew-deck
      cells behind the farm plot and the port engineering-deck cell above the annex. Growth sizes
      the reactors and solar panels for these batteries too (the build sizes again when the pass
      adds more than it counted).
- **Conveyors** (`tools/conveyors.py`, `tools/routing.py`):
  - Routes stay inside the hull (the owner, round 2): a hull cell costs no more than a hidden one
    (an armoured conveyor may be part of the hull, the armour shaped around it), open space is a
    last resort, and a turn costs a little so runs come out long and straight.
  - A conveyor connection the stretch cuts is restored by routing the cut-off group back to its
    network (later runs share earlier ones). A duct run crossing the station continues as ducts.
  - Every conveyor user a variant adds joins the network the same way.
  - Any routed conveyor the connections don't need is pruned, in mirrored pairs.
  - Inside the hull, runs are full-size conveyor junctions. On the hull's skin (or outside it),
    runs are armoured conveyors: the reinforced conveyor tube, straight, curved or T. The
    orientation seals faces toward rooms first, then faces toward space, then the rest.
  - No light or unarmoured pieces in the III series.
- **Armour and sealing:**
  - In the III's own hull, armour fills what no block takes, as the III does.
  - In added hull (the bay, the forward flange extension), only the skin and the walls, floors and
    ceilings of rooms and walk-through blocks are armoured, and dead space stays empty.
  - **Hull armour is never dead space** (the owner, 2026-09-29). Full-size armour blocks in the
    hull are needed between angled pieces, as attachment points and to seal the ship. A full cube
    that isn't part of the hull (an interior wall) can be dead space. Stair landings and keel
    crossings take only interior wall armour, never the skin.
  - **Conveyors and armour:** an armoured conveyor may run through the hull's armour, but never
    cuts through an angled piece. Cutting one brings in the armour transition rules to reshape the
    area, preserving the ship's symmetry. Those rules aren't built yet, so growth's runs route
    through full cubes and cut an angled piece only when no other route exists; each cut is listed
    in the build output ("angled armour cut by a conveyor") for the transition rules. Runs
    re-routed by a machinery move stay off the skin.
  - Where a room's air would still escape through an empty cell, that cell is armoured, repeated
    until every room holds; each such seal is listed in the build output for the owner.
  - A cell a layout move leaves empty in the III's own hull is dead space: never armoured, reported
    as `PROBLEM DEAD SPACE` until the owner assigns it.
  - **Hull profile continuity** (the owner's broader rule, not built yet; it takes in round 2's
    armour transitions): wherever a rule changes the hull (a bay, a valley, a thruster row, a
    widened flank), the armour around it is refitted to one continuous surface with transition
    pieces, never per-cell patches.
- **The skin reshapes; the feel stays** (the owner, 2026-09-29): the skin zone may
  reshape itself as part of the armour transition rule. The hull's ideal shape can grow like
  everything else; what is preserved is the aesthetic feel.
  - **The III's feel:**
    - Flat top and bottom.
    - Angles and points slightly offset in places, giving a toothy, spiky look around the
      cockpit (the bow, z=0..2) and the stern thruster rows (z=9..12). These are the tip pieces:
      Corner2Tip, Slope2Tip, SlopedCornerTip.
    - Two primary colours: white, with gold as the accent. Gold is the colour the respawn ship's
      randomized paint replaces: the game repaints blocks in the mask colour, HSV (1, 0.2, 0.55),
      with a random encounter colour at spawn (`SE-World-Tools/randomize_prefab_paint.py`; the
      III's gold is 0.122, -0.1, 0.26).
  - **Strict rules:**
    1. **The bow tools stay.** The front tool pistons (drill, welder, grinder) and the magnetic
       plate pistons never move, and the nose stays the nose. Growth never rearranges them in
       this series. Their design: the ship anchors to an asteroid with the plate pistons
       extended, drills in while the plate pistons retract, then drills deeper by extending the
       drill's piston. The pistons move slowly so voxels never damage the drill faster than it
       mines them out.
    2. **Flange walls stay straight.** The Passage2Wall blocks in the flanges line up along the
       ship's length, so each column is straight seen from the front or rear.
    3. **Longer than wide.** The hull stays longer than it is wide, even when a flank widens
       (mirrored). The flanges' solar array doesn't count toward the width.
    4. **Transitions:** when growth lengthens or widens the hull overall, the flat top and bottom
       extend with more full cubes. When only the edges grow (O2 or algae farms, solar, other
       external growth), the armour transitions around them. Toothy tip points like the III's
       around the cockpit and thrusters are welcome, but they point only forward or backward,
       never along any other axis.
  - **How it is built** (`armour()`, `surface_target`, `seam_target`, `kept_clear` in `build_ofsv3.py`;
    `tools/skin.py`; the variants only, so the IIIa stays the III):
    - **Features:** blocks a variant rule puts on or in the skin (growth, the algae and oxygen
      farms and their feeds, bay bridges, dead-space fills; never armour) are part of the surface.
    - **Inside the outline:** a hull cell beside a feature takes a 45 degree ramp from the hull up to
      it (the valley rule, generalized).
    - **Outside the outline:** the armour grows only along the ship's length. A row's fore or aft
      end, open for two cells beyond it, tapers 1:2 over two cells into base and tip pieces. A gap
      between two rows is left as it is.
    - **Kept clear:** thruster flames, the sky over farms and solar panels, piston travel, the
      space before a connector, and sub-grids.
    - **The valley** runs on through a one-cell gap between a farm row and the next row on the
      flange deck.
    - **Refit:** the armour pass runs before and after growth. In the second pass a cell whose
      target is now reshaped (valley, feature ramp or seam) has its earlier armour piece refit.
    - **Mirror:** the left half takes the true mirror of each piece. The hand-set inverted-corner
      convention applies only where it gives the same shape, as it does for the III's own pieces.
    - **Tips point only forward or backward.** The fitter takes a tip piece only in a pose whose
      per-axis face profile matches one the III itself uses (`skin.allowed`). Mirroring that pose
      along x, y or z is allowed; turning the tooth onto another axis is not.
  - **2:1 along the length** (the owner, 2026-09-29; not built yet):
    1. A transition running front to back or back to front always uses the 2:1 angle blocks, as
       the III does at its bow and stern, both for the ramp and for the pointed end.
    2. It always uses both blocks of the 2:1 pair, the large and the small (Slope2Base with
       Slope2Tip, Corner2Base with Corner2Tip). This doesn't override other rules, such as those
       that cut the tip block off some placements: either the ship grows or reshapes to make room
       for both blocks, or the pointed block is skipped.
    3. **III poses only** (the owner, 2026-09-29): a new or reshaped armour piece in a variant
       may only use a shape and pose profile the III itself uses (mirrors allowed; the tip rule
       extended to all armour, `skin.allowed`). Anything else falls back to the plain outline
       piece.
    - Found in the round-5 research: the III pairs its 2:1 pieces cleanly (55 pairs along the
      length, 13 across, 3 lone at the nose beside the canopy). The variants have 17 to 38 lone
      2:1 pieces each, and 10 to 16 pieces in poses the III never uses: sideways 2:1 bases on the
      bay's edge chamfers, square inverted corners, and forward-facing 1:1 slopes at row ends.
      These are the likely "random 1:1 angled armour at weird rotations" the owner saw.
  - **Tip flags** (`TIPS`, `--tips iii,bay_seams,row_ends` or `none`; default all on; recorded in
    the manifest):
    - `iii`: the III's toothy flange ends (the flange cap, deck cap and root facets). Off, a
      variant's flange ends are flat. The IIIa always keeps them.
    - `bay_seams`: at a bay's first and last cell, the top and bottom edge chamfer rises into a
      1:2 point toward the seam.
    - `row_ends`: the row-end tapers above.
- **Widening** (the owner, 2026-09-28): a variant widens only when its rooms or dead-space rules
  run out of space. The whole flange moves out and the ship mirrors the change: the side
  thrusters, docking pistons and connectors, and the blocks shaping the profile move the same
  distance. The Passage2Wall stays (it shapes the fore and aft profile); armour plates close its
  airtight gap where needed. No variant needs widening yet.

`variant_check.py` checks all of these (categories zones, gravity, walk, conveyors, and shape: the bow tool pistons and nose, the straight flange walls, longer than wide; and skin: tips along the length only, both sides' armour mirror images in shape where both are armour, no hole in the hull's skin, full cubes on the top and bottom decks wherever the III's section has them).

**Windows** (the owner, 2026-09-29; not built yet):
- A window on the III belongs to the room beside it, so growth moves the window with its room.
  Today the III's two roof windows keep the III's cells while the rooms under them change: in
  IIIb to IIId the starboard one is over the captain's desk, in IIIe over a catwalk.
- A window takes the angle of the skin armour it sits in: an angled window in angled armour, a
  flat window flat against flat armour.
- Windows are grouped into zones:
  - civilian: the base game's glass windows (Window1x1, 1x2, 2x3, 3x3, Round), glass only;
  - armoured, for engineering and military rooms: the Warfare HalfWindow set and the decorative
    WindowWall, with as much steel plate as glass;
  - large command bridges only: the Signal ExtendedWindow set (glass bays and domes);
  - corridor windows, matching their corridor's style: CorridorWindow, CorridorWindowRoof and
    CorridorDoubleWindow (Signal); PassageSciFiWindow (SciFi).
- **The III series:**
  - A bridge window (BridgeWindow1x1Slope, as the III uses) goes in the angled roof armour over
    an upper-deck room, where spots are free. Only the upper deck may have these windows, whatever
    its zone. Rooms here are the enclosed rooms, the free-space rooms and the hall.
  - The rule never forces a window into a room. Where free angled-armour spots exist, one or more
    windows go between armoured blocks, at most the room's wall length minus 2 cells. A window
    never takes the whole row of armour, only replaces angled armour (the 1:1 slope a
    BridgeWindow1x1Slope matches), and never takes another shape's cell.
  - A corridor next to space may use a window corridor if the view is unobstructed and it
    doesn't conflict with pathing (where a T or corner is needed). None of today's walkable
    corridors borders space.

**Respawn export** (`--respawn`, `tools/respawn.py`): the build writes `bp.sbc` in white and gold as
always, and with `--respawn` also writes a local mod `%APPDATA%\SpaceEngineers\Mods\OFSV III<v> (respawn)`
in the format of the owner's `OFSV III (random paint)`:
- the grids as a prefab, with every block in the III's gold (0.122, -0.1, 0.26) repainted to the
  game's randomize mask (1, 0.2, 0.55), so the accent takes a random encounter colour when the
  ship spawns;
- `RespawnShips.sbc` (900 s cooldown, space spawn), `metadata.mod` and the thumb.
The export reads the prefab back and checks the repaint touched only the gold. The IIIa export masks
144 blocks, as the owner's mod does. A world must list the mod to use it.

## Files

- `tools/build_ofsv3.py` the generator and its rules; `growth.py` sizing and placement; `routing.py`
  the feed router; `zones.py` ship areas; `interior.py` walking and access; `walkmodel.py` the
  shape-based walk model; `conveyors.py` conveyor
  economy; `dump_mountfaces.py` writes `reference/mountfaces.json` from the game's Content; `conventions.py` per-type field templates;
  `bpwriter.py` the serializer; `loadouts.py` inventory rules; `caches.py` conveyor lines and the
  saved oxygen rooms; `symmetry.py` the game's mirror; `armorfit.py` the armour fitter;
  `sebp.py` block geometry (shared with `ofsv-iv-vi`).
- `tools/catalogue.py` writes the block catalogue; `tools/rules_by_variant.py` writes
  `notes/rules-by-variant.md` (every rule, its variants, and its III precedent or owner decision).
- `tools/verify.py` the scorer; `tools/variant_check.py` the IIIb's checks against the IIIa;
  `bpdump.py`, `survey.py`, `hulldev.py` analysis of the III.
- `tools/dump_components.py` writes `reference/components.json` from the game's Content.
- `notes/iii-survey.md` the evidence the rules were written from; `notes/verify-exclusions.md`
  what the scorer leaves out and why.
