# OFSV IIIa to IIIe: the OFSV III built from rules

Branch `reverse-engineer-ofsv_iii`. The generator `tools/build_ofsv3.py` builds five variants from
one set of design rules:

- **OFSV IIIa** (`a`): a replica of the owner's OFSV III (Workshop 3360816659, copied unchanged to
  `reference/OFSV_III/`). The only intended difference is the name: every "OFSV III" reads "OFSV IIIa".
- **OFSV IIIb** (`b`): the III with food production (4 algae farms, an irrigated farm plot, a food
  processor), stretched amidships to make room. It keeps every function of the III and its
  shape and style.
- **OFSV IIIc** (`c`): the IIIb with 4 oxygen farms fore of the solar panels, on flanges extended
  3 cells forward.
- **OFSV IIId** (`d`): the IIIc with the captain's office inside the captain's quarters (desk and
  programmable block reached only through the bedroom door).
- **OFSV IIIe** (`e`): the IIIc with the captain's office as its own room, with its own door off the
  bay's walkway, aft of the farm room.

The food variants (IIIb on) share the galley layout: the inset kitchen faces the food processor, and
the captain's desk and bar counter trade places, so the office is closed off from the kitchen.

Every variant carries radiation kits as basic supplies (an owner-added supply: the III itself
predates them). Every variant runs the growth rules (below); the IIIa meets the III's ratios by
definition, so it grows by nothing and stays the replica.

**Block sizes (III series):** no large block variants of any kind (large thrusters, large
reactors, large tanks, ...). A rule that seems to need one asks the owner first. The IV–VI series
may use them; that is the other branch's rule.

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
- **Station rule.** A main-grid block whose min cell is at or aft of the station moves aft by the
  bay (`Ship.put`); `station=False` marks a cell already placed.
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
  panels, top and bottom on both sides, panels to the sky, ports forward. Each port's deck
  junction joins the network through the feed router (`routing.py`: the cheapest junction run,
  hidden hull cells first, the hull's skin next, open space last, never through a block), routed
  on the starboard side and mirrored to port. A junction in a hull cell wears that cell's paint.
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
  owner's preference, from an in-game review); machinery takes hidden hull cells (no open-room neighbours), the bay
  first, and joins the conveyor network through the router. Growth replaces armour only.
- **Out of space:** the bay grows a cell (or, for solar, the flanges widen) and the build reruns.

## Ship areas, navigation and economy (all variants; the IIIa passes them by construction)

From the owner's in-game review (2026-09-28):

- **Zones** (`tools/zones.py`): every block type has allowed ship areas, read from where the III
  places it. The areas are bridge, crew deck, engineering, stores, airlock, tail, bow, flange,
  skin, exterior and interior. They are measured at the III's stations, so the bay carries them
  along.
  - In the III series, production shares engineering (the keel and lower decks amidships).
  - Batteries go in engineering, or on the crew-deck outer wall behind armour.
  - Reactors, H2 engines, tanks and gravity generators only go in engineering.
  - A secondary engineering deck (joined by Jefferies tubes) is opened only when a gravity rule
    needs one; no variant does yet.
- **Gravity:** the field reaches from the bridge to the end of the stern gangway, whose catwalks
  get gravity too. The field is centred on the generator; its depth is rounded up to 5 m, and
  its width and height stay the III's 20 m and 9 m. That makes the IIIa 50 m (an owner-approved
  change from the III's 30 m, listed by verify.py) and the IIIb/IIIc 75 m. A further gravity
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
- **Walking and access** (`tools/interior.py`):
  - Rooms are reached on foot from the bridge and the airlock. Decks change only by stairs or a
    hatch.
  - Every open cell has a floor. Machinery that isn't floor (engines, tanks, generators, farms,
    thrusters ...) never is one; a catwalk is laid in a walkway cell that lacks a floor.
  - A block used in person has its access face on a reachable walkway. The access face is the
    side face its definition leaves open of mount points (`reference/mountfaces.json`): the food
    processor's working side, a reactor's service side.
  - Seats, beds and the medbay may also be reached from beside that face.
  - The bay's engineering deck has a walkway along the keel, down half stairs from the crew
    walkway, so reactors and engines can be serviced.
  - **Stairs are never obstructed.** The cell over stairs is empty. Over half stairs, the only
    thing allowed is a half catwalk with the same orientation, so it lies on the stairs' other
    half, as in the III's pair over its keel-deck stair. A walkway over half stairs gets that half
    catwalk, never a full one. The stairs' top opens onto a walkway. Their foot opens onto a
    walkway, or onto a block's open face: the III's freight crate sits in the corner at the foot
    of its stair, and a character steps past it on the stairs' free half.
- **Galley and captain's office** (the food variants; the owner's layout):
  - The inset kitchen turns its working and storage side to the food processor across the farm
    row, and its plain back to the office.
  - The desk and the bar counter trade places. The desk is turned about: its seat sits beside the
    programmable block and is entered from the hall doorway. The bar counter faces the farm row.
  - IIId: the desk takes the programmable block's cell in the quarters, its seat on the quarters'
    corridor. The programmable block moves behind it, and the bar counter keeps the III's place.
  - IIIe: the office is on the bay's starboard crew deck, aft of the farm room. A door off the
    walkway opens into an open cell, with the desk on its aft wall and the programmable block on
    its outer wall. The bay grows for it. The two cells it frees in the quarters become the III's
    hull (armour) again.
  - Neither the desk nor the programmable block is airtight, so neither may sit on an open
    thruster nozzle cell (the bay's side thrusters): the air would leak out through the nozzle.
    `seal_rooms` armours empty cells a leak crosses, and prints `PROBLEM leak` when the air
    escapes through blocks alone.
  - `variant_check.py` matches these moved blocks by `quarters_layout()`, and every other IIIa
    block by its cell. A door added by a variant joins the door automation and All Doors. The
    event controller may watch more blocks than the III's.
- **Conveyors** (`tools/conveyors.py`):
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
  - Where a room's air would still escape through an empty cell, that cell is armoured, repeated
    until every room holds.

`variant_check.py` checks all of these (categories zones, gravity, walk, conveyors).

## Files

- `tools/build_ofsv3.py` the generator and its rules; `growth.py` sizing and placement; `routing.py`
  the feed router; `zones.py` ship areas; `interior.py` walking and access; `conveyors.py` conveyor
  economy; `dump_mountfaces.py` writes `reference/mountfaces.json` from the game's Content; `conventions.py` per-type field templates;
  `bpwriter.py` the serializer; `loadouts.py` inventory rules; `caches.py` conveyor lines and the
  saved oxygen rooms; `symmetry.py` the game's mirror; `armorfit.py` the armour fitter;
  `sebp.py` block geometry (shared with `ofsv-iv-vi`).
- `tools/verify.py` the scorer; `tools/variant_check.py` the IIIb's checks against the IIIa;
  `bpdump.py`, `survey.py`, `hulldev.py` analysis of the III.
- `tools/dump_components.py` writes `reference/components.json` from the game's Content.
- `notes/iii-survey.md` the evidence the rules were written from; `notes/verify-exclusions.md`
  what the scorer leaves out and why.
