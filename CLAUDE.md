# OFSV IIIa and IIIb: the OFSV III built from rules

Branch `reverse-engineer-ofsv_iii`. The generator `tools/build_ofsv3.py` builds two variants from
one set of design rules:

- **OFSV IIIa** (`a`): a replica of the owner's OFSV III (Workshop 3360816659, copied unchanged to
  `reference/OFSV_III/`). The only intended difference is the name: every "OFSV III" reads "OFSV IIIa".
- **OFSV IIIb** (`b`): the III with food production (4 algae farms, an irrigated farm plot, a food
  processor), stretched 3 cells amidships to make room. It keeps every function of the III and its
  shape and style.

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
     must pass every check: every IIIa block with its settings, toolbars and groups; sub-grids and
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

## Variant rules (both variants; the IIIa has `bay = 0`, `food = False`)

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
- **Food (IIIb).** Four algae farms lie lengthwise on the flange decks aft of the solar panels,
  top and bottom on both sides, panels to the sky, ports forward; each feeds through a deck
  junction and a flange-wall junction into the hull (top ones down beside the farm room to the
  keel deck, bottom ones along the lower deck) and on to the bay bridges. The farm room is the
  bay's starboard crew deck, open to the hall walkway: food processor by the walkway, farm plot
  over the irrigation system on the keel deck, farm stores on the outer wall. The helm's
  production page adds slot 47, Food On/Off; the `[OFSV IIIb] Food` group holds all food blocks.
  Loadouts: an ice charge in the irrigation system, seeds in the farm stores.

## Files

- `tools/build_ofsv3.py` the generator and its rules; `conventions.py` per-type field templates;
  `bpwriter.py` the serializer; `loadouts.py` inventory rules; `caches.py` conveyor lines and the
  saved oxygen rooms; `symmetry.py` the game's mirror; `armorfit.py` the armour fitter;
  `sebp.py` block geometry (shared with `ofsv-iv-vi`).
- `tools/verify.py` the scorer; `tools/variant_check.py` the IIIb's checks against the IIIa;
  `bpdump.py`, `survey.py`, `hulldev.py` analysis of the III.
- `tools/dump_components.py` writes `reference/components.json` from the game's Content.
- `notes/iii-survey.md` the evidence the rules were written from; `notes/verify-exclusions.md`
  what the scorer leaves out and why.
