# The OFSV IV, V and VI from the III: the spec (Phase 4; draft, 2026-11-17)

The long-term goal (plan, Phase 4): the OFSV IV, V and VI generated from the III (corpus 3360816659) by this
generator, no a–z sub-variants. What sets each apart from the III is written here as specs (class, size and
sub-class, role mix, crew, and the zones and modules that define it); the rest is style transfer of the III. The
bar: they look like the same fleet as the III, in other ship classes.

**Status:** a draft for the owner. Every line marked *proposed* is open until the owner decides it; *decided* lines
carry the owner's word and date. The first branch's rules (`~/Projects/OFSV-IV/CLAUDE.md`) are input to this,
not code to port; its blueprints (IVa–VIi) aren't the desired state and calibrate nothing.

## What every ship keeps from the III (style transfer)
- *decided (plan):* the palette (white hull, gold accent where the III's gold is), the armour poses and detailing
  (the III's 2:1 tips at bow and stern, flat top and bottom), the III's block families first.
- *decided (plan):* large block variants are allowed on IV–VI (not on the III); light conveyor pieces on their
  exteriors; accessible generators (DLC versions where they fit); diverse catwalks; the programmable block as
  decor in command and technical areas.
- *decided (plan, 2026-10-01):* the tower is the main bridge; the bow cockpit is an auxiliary flight station for
  aligning the front tools.
- *decided (plan):* the bow pistons anchor to the voxel for mining (plates out, lock, retract while drilling, then
  the drill out); the steerable antenna array on a rotor and a hinge, worked from a seat through a turret controller.

## The owner's decisions, round 1 (2026-11-17)
- **Roles: a mix.** The first branch's progression (IV the III grown with industry inside, V industry outside on
  a keel or outriggers, VI hangars for small craft), with berthing upgrades layered on.
- **Crews: 6, 7 and 8 for now,** set per ship when each ship is specced in detail.
- **Berthing:** standard, but the captain and the officers get cabins on every ship; on the VI everyone gets a
  cabin, and the captain's and the officers' are larger and nicer.
- **Size: grow to fit.** Length, width and height grow keeping roughly the III's hull proportions. Extensions that
  change the hull's shape (a command bridge on top) don't count against that. Any exterior add-on matches the
  hull's finer details, such as how the angled armour is used around the front and rear of the ship.

## The owner's decisions, round 2 (2026-11-17)
- **Officers: by the generator's ratio** (research/berthing.md, `berthing.crew_plan`): one officer per 5 crew from
  crew 6, so one officer on each of the three ships beside the captain.
- **Cabins:** the captain's cabin has an office or day room; an officer's has its own bathroom and a desk; a crew
  cabin is a bed and a locker.
- **None of the first branch's specific numbers carry over** (its thrust load and ion ratio, nacelle-only large
  thrusters, 0.5 g gravity, its hangar envelope and unpressurised hangars, the V's tank blast radius).
- **The IV is built first.**

## The owner's decisions, round 3 (2026-11-17)
- **Height grows by whole new decks** (a floor, stairs or a ladder up, walled rooms) when the proportions call for
  one, built after length and width (a plain cut up through the III splits its decks' rooms).

## The IV in detail, round 4 (the owner, 2026-11-17)
- **Stations, one each:** the captain and the pilot at the tower helm; the pilot also at the bow auxiliary cockpit;
  the rig operator at a bow rig console; the survey officer at the antenna's seat (its turret controller) in the
  tower; the engineer in engineering; the medic in the medbay.
- **Industry: a production room** with the industrial assembler and refinery blocks (their own catwalks give the
  way up), 3 to 4 cells tall, grated catwalks on the upper deck(s) joining the assemblers, refineries and other
  furnishings. At least one large cargo container, which may share the room (as its hull or a wall).
- **Decks: as the proportions call** (the III's two to start; a whole deck added when the grown hull would be too
  low for the III's proportions).
- **The tower bridge: amidships on the roof,** over the crew deck, one deck tall, windows on four sides, its forward
  view kept clear.

## New decks, round 5 (the owner, 2026-11-17)
- **The production room needs a new deck first** (the III's decks are one cell tall; the industrial refinery is
  four): it spans the engineering deck, the crew deck and the new deck, grated catwalks at the upper levels.
- **Where:** on top, under the roof: the roof (and the tower on it) moves up; engineering and the keel stay.
- **The way up:** stairs on the walkway; ladder shaft blocks (not plain ladders) where another way up is needed.
- **The floor layer:** armour where rooms meet, left open (grated catwalks) over a tall room.
- **Height:** two cells a deck, a floor layer and one cell of room, as the III's.

## The production room, round 6 (the owner, 2026-11-18)
- **It replaces the old production:** the III has 2 refineries and 2 assemblers (vanilla, under the engineering
  deck); the IV has the same, one for one, swapped to the industrial (DLC) blocks, and the old ones taken out.
- **Where:** amidships, in the stretched section's open space, from the engineering deck up through the new deck
  (4 cells), the new deck's floor left open over it, grated catwalks joining the machines at the upper levels.
- **Upgrade modules** on the refineries and assemblers, their upgrade ports properly aligned, as conveyor ports are
  (the game's model dummies `detector_upgrade_*`: a module's pair faces a machine's pair across touching faces).
- **The large cargo container** is a wall of the room, between production and engineering, doubling as a conveyor
  route between the two rooms.
- **The walkway crosses the room as a mezzanine** (the owner, 2026-11-18): a grated catwalk bridge at the crew deck's
  level over the production floor; the section widened so the industrial refineries stand beside the bridge.
- **Circulation through the machines** (the owner, 2026-11-18, after viewing the test builds):
  - the industrial refinery's own catwalk stairs join its bottom three cells: use them;
  - the industrial assembler's integrated catwalk platform on its upper cell lines up with the refinery's catwalk/stairs
    in its second cell from the bottom: they pair well when positioned so;
  - refinery/assembler pairs stand across from each other (rotated, not perfectly mirrored), joined by a central
    catwalk path;
  - the circulation may change a half-width catwalk to a full-width one where it makes sense;
  - this replaces the dedicated stairwell from the lowest deck to the highest.
- **The pairing, as the owner set it on the test plate** (`local/blueprints/pairing/`, not in git: the owner's build-mode edit of
  `research/tools/pairing_test.py`'s plate, and the owner's marked-up view `pairing-alignment.png`; pairs 1 and 2):
  - the refinery upright (Forward, Up), footprint x 0..1, z 0..1; the assembler upright on its right (+x) side: facing
    Forward at x 2, z 0..1 (pair 1), or turned Right at x 2..3, z 1 (pair 2, moved one cell back by the owner);
  - **ground floor** (green): the refinery's stairs start there, between it and the assembler;
  - **one cell up** (red): the stairs' landing, where the assembler's upper-cell catwalk meets it; that catwalk is also
    open toward and away from the front (z), like an integrated corner catwalk;
  - **two cells up, the top level** (blue): it connects at one corner to the left and toward the front, and at the
    opposite corner out to the right from a half-width catwalk (which doesn't restrict the catwalks joining it to half
    width);
  - **terminations:** where circulation should end on a side rather than connect, guard rails stand in place of
    catwalk; a half-width catwalk ends in a wall, a half-width guard rail or a half-width door, but may otherwise join
    any width of flooring.
- **The layout: refineries inward** (the owner's pick, 2026-11-18, of `research/tools/production_plate.py`'s variants):
  [assembler, refinery] aisle [refinery, assembler], the second pair the first turned 180 degrees (rotated, not
  mirrored), a full-width grated catwalk one cell up along the aisle and across the pairs' fronts and backs.
- **Vertical growth keeps the flank features centred** (the owner, 2026-11-18): the side thrusters and the docking
  pistons with their connectors stay centred on the hull's side as it grows taller; the solar wings move up or down to
  stay near the top and bottom edges.
- **A cryo room in place of the cryo pods** (the owner, 2026-11-18): a room of its own, walled beside the walkway
  with its own door; built (`reproduce.cryo_room`).
- **Mix the cryo pod styles** (the owner, 2026-11-18): the Cryo Room (Decorative Pack 3) and the vanilla Cryo Chamber,
  dealt in turn (the generator's mix knob, `--mix "cryo pods=CryoChamber/LargeBlockCryoChamber+CryoChamber/LargeBlockCryoRoom"`).
- **The machines' circulation up to the new deck** (the owner, 2026-11-18): the refineries' stairs reach the deck's
  floor layer (their top level, about 5.25 m), a cell below the deck's walk (7.5 m): half stairs up from there, and a
  ladder shaft elsewhere joining the decks (depending on its orientation it can share the hull wall, to make room), in
  place of the deck's own stairwell.
## Round 8: the IV's interior is loose (the owner, 2026-11-18)
- **In tandem:** farm plots (2) and an irrigation system in the production room; rooms for crew quarters, a galley and
  a mess hall (the new deck); guard rails and terminations on the production room's circulation; the bulge as the
  hull's way of growing generally (not only the production section; the rear transition reworked).
- **The old rooms may relocate:** the old beds, the bathroom, the office and the medbay, and the lower cargo area.
  As long as the exterior looks like an OFSV III fleet variant and the interior is navigable, most of the interior can
  change or relocate. **Fixed:** the cockpit and the rear airlock.
- **Later:** more airlocks in other areas as the IV-VI grow; **airlock cycling automation**, taking lessons from the
  Lormar project (research/plan.md, the docking arms: each space's vent sets a flag timer through its own toolbar at
  full pressure and clears it under 1 %; each door's event controller watches both sides' flags, both on: the door
  on, else closed and switched off by a lock timer once shut; timers and event controllers airtight in the shell,
  sensors, buttons and LCDs inside the rooms; a cycle-out button: the inner door shut, then a timer starts the vent
  drawing the air out).
- **Order of work:** the production farm plots and guard rails; the new deck's rooms (quarters, galley, mess hall)
  with the old rooms relocating; the bulge everywhere; the airlock cycling.
- **Refineries face each other** (the owner, 2026-11-18, after viewing layout B): the refineries' fronts face across
  the aisle, their rears (the upgrade ports) outboard toward the hull's sides; the assemblers move accordingly; upgrade
  ports where modules are specced are never blocked by catwalks or other blocks. After that, a catwalk bridge joins
  the top deck's fore and aft sections across the production room.
- **Height: 1 up + 1 down, centred** (the owner's card, 2026-11-18, replacing round 5's two-cell deck on top): the hull
  grows a cell at the roof and a cell at the keel (the bulge, in height as in width: "1 cell in both directions"); the
  extra height goes into taller rooms (the production room, 4 cells for the industrial refineries), not a new walkable
  deck.
- **The flanges move with their solar** (the owner, 2026-11-18): as the hull grows in Y, each flange's Passage2Walls
  and its solar panels move together to the top and bottom edges (the top flange up, the bottom one down), one wing.
  The deck build moved the solar but left the flange walls: wrong for the OFSV variants.
- **The height bulge as built is not bad from the exterior** (the owner, 2026-11-18, viewing the 1 up + 1 down
  production section with the refineries facing each other and the bridge): keep it a section bulge. Next:
  - **algae and oxygen farms**, and **more solar on the solar wings**;
  - **the other rooms** (crew quarters, galley, mess hall, the relocated old rooms), which will likely need the bulge in
    other areas of the ship too;
  - **better angled armour on the exterior**: take the Lormar's practice for 1:2 armour placement (it had modded
    blocks too); **no mods** here, vanilla and DLC blocks only.
- **The IV batch** (the owner, 2026-11-18: "spec all of the todo items at once, and fix until they all pass", since
  each item may need fixes to earlier ones). One request, one test (`research/tools/ofsv_iv_test.py`), rebuilt and
  rerun after every fix, the current build on the shared viewer:
  1. **The production section** as built: zone production, bulge 1 a side, 1 up + 1 down, the refineries facing each
     other, modules on the ports, the bridge (kept passing).
  2. **The cockpit 5 cells wide inside** (measured from the old OFSV IVa-f, interior width only, no styling): room for
     crew stations beside the pilot's. The landing-gear (magnetic-plate) pistons and the 2 side tool pistons (welder,
     grinder) move further out to the side to make room; the drill stays centred.
  3. **Algae and oxygen farms** (counts a knob; the batch's setting: 4 of each).
  4. **More solar on the solar wings** (a knob; the batch's setting: twice the III's panels).
  5. **The other rooms:** crew quarters, galley and mess hall (the mess hall a lounge: corner-desk tables, desks at
     windows, couches), the old beds relocated; the bulge grows in other areas of the ship as they need room.
  6. **Better angled armour** (the Lormar's 1:2 practice, vanilla and DLC blocks only, no mods).
  7. Later: airlock cycling automation, more airlocks.

  Items 1 to 5 pass together (2026-11-19, `ofsv_iv_test.py`): two stretches, production at station 4 (6 cells) and
  the living rooms at station 9 (9 cells, the interior opened to the hull's skin), each bulged a cell a side and
  1 up + 1 down, the flanges moved out with their halves (the owner's card: the living section 1 up + 1 down, so the
  mess hall's windows look out clear of the flange). Item 6 is next.
- **The IV's exterior, round 9** (the owner's notes on the build, 2026-11-19, and the card that followed). One batch,
  one request, all generator input (no build-mode corrections: growing the neck later must not break them):
  1. **Fittings move with the skin:** thrusters (the rear ones too), lights and cameras mounted on the hull move out
     with the face that holds them when it grows, never sunk into the hull (station 9's lights and cameras).
  2. **Added thrusters may reclaim freed places** where nothing is in the way and they aren't sunk into the hull.
  3. **Stations 9-12 grow** with the living section (a station-range bulge, a generic token: the card's pick), the
     angled corners pushed out by the default smoothing.
  4. **Solar wings:** the panels on the flanges, spreading outward from them as wings as their number rises (the
     card: outward from the flanges, a row at a time, mirrored), the generator's solar wings style.
  5. **Algae and oxygen farms on the neck first** (the card), then the hull's sides, facing outward like the solar
     wings. The neck: the stations between two grown sections where the hull is narrower than both (on the IV, the
     III's flange section between production and the living rooms).
  The request (2026-11-19, `ofsv_iv_test.py`, all pass): the living section's stretch adds
  `bulge=1@9..12:bulgeh=1@9..12`; `--sun-wings 6`; `--sun-surfaces algae=sides oxygen=sides`;
  `--sun-place algae=neck+sides oxygen=neck+sides`. The neck's sides here are the flange passages' outer walls, which
  hold no sun block, so the farms face outward on the hull's sides and the build warns (plan.md, round 9).
- **Round 10** (the owner's notes on round 9, 2026-11-19, and the card): the stern grows in width only, +1 a side at
  stations 9-12 through the middle (the rear ion thrusters move out with the hydrogen ones); no block may join
  nothing; the farms stand on the neck's flanges pointing outward, 10 of each kind, fed to the neck turrets' conveyor
  line without crossing the interior; the solar panels go on the fore and aft flanges. The request
  (`ofsv_iv_test.py`): the living stretch ends `bulge=1:bulgeh=1:bulge=1@9..12:smooth=2`; `relocate:solar panels`;
  `--sun-wings 6`; `--sun-surfaces algae=top+bottom oxygen=top+bottom`;
  `--sun-place algae=neck oxygen=neck solar=flanges+not-neck`; `--sun-point algae=out oxygen=out solar=along`. The
  neck takes 16 farms (4 stations x 4 flanges): 10 oxygen and 6 algae there, the other 4 algae on the sections' roofs
  and keels, warned (plan.md, round 10).
- **Round 11** (the owner's card and notes, 2026-11-20): the 4 farms left over go at station -5 like their
  neighbours (over the production section's end chamfer), oxygen on top and algae underneath; the feeds' junctions
  become reinforced conveyor tubes where they don't need a junction's ports; no thruster sunk into the armour. The
  request adds `--sun-surfaces oxygen=top algae=bottom`, `--sun-edges algae=take oxygen=take` and
  `--conveyor-pieces reinforced` (plan.md, round 11).
- **Round 12** (the owner's cards, 2026-11-20): the grown corners and edges faired (`--stretch ...:fair`); the
  nose's top and bottom searchlights taken out and the hull run through them (`:drop=Searchlight@top+bottom`); the
  armour beside the aft camera continues its row's 1:2 tips (plan.md, round 12). Otherwise the fairing stays as it
  is.
- **Conveyors for the IV-VI** (the owner, 2026-11-20; plan.md, round 14): the Industrial conveyor pipes wherever
  the reinforced and base junctions aren't needed; reinforced tubes through the hull. The request's
  `--conveyor-pieces reinforced` becomes `--conveyor-pieces hull=reinforced inside=industrial outside=industrial`.
  Routes needn't mirror (asymmetry is fine, above all where it makes room inside). Every block that needs the
  conveyors on the main network (plan.md, round 15); the cuts keep their fill floor, and the production room's
  Industrial assemblers turn to meet their refineries, the machines placed in one pass (a refinery moves along the
  room to make way; the pairs needn't stand opposite: interior symmetry matters far less than the exterior's).
- **Round 17** (the owner, 2026-11-21; plan.md, round 17): the port assembler on stations -8..-7, its modules
  outboard on buttock -3, the port refinery on -11..-10 (`--production-rows`); the side searchlights at station -12
  dropped (`:drop=Searchlight@top+bottom+sides`); every small cargo container out, two bulk cargo containers at
  stations 1..6, waterlines -3..-1, buttocks -3..-1 and 1..3, the cargo room's aisle between them at buttock 0
  reached from the production room by a tunnel of corridor blocks at waterline -2 and a ladder (manual steps:
  `research/tools/ofsv_iv_cargo_spec.py`); the irrigation in the production room in view, the 2 farm plots on it
  (`--irrigation visible`).
- **Thruster banks** (the owner, 2026-11-20; plan.md, round 13): the rear as 4 banks by type, mirrored; 6 ion
  thrusters more for a 2x3 ion bank a side, 4 hydrogen more for a 1x3 hydrogen bank a side just outboard of it, the
  hull grown to shroud them as the III's are. The request adds `--target thrusters.forward.ion=+6
  thrusters.forward.hydrogen=+4 --bank forward.ion:size=2x3:grow=out --bank forward.hydrogen:size=1x3:beside=ion@out
  --bank forward:cover:mirror=yes`.
- **The deck's rooms** (the owner, 2026-11-18):
  - **Mess hall:** SE has no dining table; four corner desks with chairs (LargeBlockDeskCorner) set in a circle make a
    2x2 table seating 4, in the middle of the room; the regular desks with chairs (LargeBlockDesk) stand against
    the windows, facing out for the view. A lounge: couches too.
  - **Galley and mess hall:** one open room, the galley opening onto the tables (no wall or door between).
  - **The old beds move up** into the new crew quarters; their old room is freed for the generator to give to other
    rooms (the office, the medbay).

- **The upper deck** can take crew quarters, the galley and a mess hall.
- **The hull's shape when it grows** (the owner, 2026-11-18, after viewing the test builds): more of a "bulge" for
  the growth than purely straight-extruded hull walls. The front (the bow's transition) reads better than the rear.
- **The production room** could also take 2 farm plots and an irrigation system.
- **Modules: every upgrade port filled, a mix:** refineries yield (effectiveness) and speed (productivity) modules,
  assemblers speed and power efficiency. These numbers are the OFSV series' spec, not a generator rule: the generator
  takes the mix as a knob (which modules, in what share, per machine family), tunable at will; its only rule is that
  upgrade ports align.

## The three ships (the progression decided; the table's other lines proposed)
| | IV | V | VI |
|---|---|---|---|
| **Role** | a mining ship: the III grown, industry inside | an industrial miner: industry outside the pressure hull | a mining carrier: hangars for small craft |
| **Size** | *decided:* grown to fit, the III's proportions kept | *decided:* as the IV | *decided:* as the IV (hangars inside the grown hull) |
| **Crew** | *decided for now:* 6: captain, pilot, rig operator, survey officer, engineer, medic/steward | *decided for now:* 7: + a cargo/refinery tech | *decided for now:* 8: + a second pilot at hangar control |
| **Berthing** | *decided:* standard; the captain and officers in cabins | *decided:* as the IV | *decided:* everyone in a cabin; the captain's and officers' larger and nicer |
| **Defining zones and modules** | tower bridge over the roof farms, bow aux cockpit, the anchor-and-drill rig, the steerable antenna, galley and farm room, engineering with refineries, tanks and containers inside | as the IV, plus industry modules outside: a keel under the belly and/or outrigger pods, linked by catwalk gangways or windowed corridors; large H2 tanks beyond their blast radius from crew cells | as the V, plus hangars inside the hull (two parking bays each), landing pads, a hangar control desk; its docked craft as the ship complement |

## The first branch's rules, sorted (input)
- **Kept as intent (proposed):** the crew rule (a bed, a cryo pod and a station each; our berthing tiers now
  generalise it), sections joined by corridors or ladders with doors, every section vented and doors closing by
  themselves, exterior airlocks on their own air loop, gravity overlapping from two or more generators.
- **Already the generator's own:** airlocks with their own tank, vents by room, the berthing tiers, docked craft
  with a way out and the carrier making room, hull growth by moulded stretch.
- **Specific numbers: dropped** (the owner, round 2): thrust design load, the ion ratio, nacelle-only large
  thrusters, 0.5 g gravity, the hangar bay envelope, unpressurised hangars, the tank blast radius.

## What the generator still needs for them (from the plan)
- Growing and reshaping the hull beyond a stretch: the envelope stage regenerating (a tower, a keel, pods).
- Modules and apparatus (Phase 5): the anchor-and-drill rig, the steerable antenna, outrigger pods, hangars.
- Style transfer of the III's profile onto a bigger hull.
- The crew complement (built) and the selected grid's targets (built) feed them.

## Open questions (asked on cards, one round at a time)
1. ~~Roles~~, ~~crews~~, ~~berthing~~, ~~size~~: round 1, above.
2. ~~Officers~~, ~~cabins~~, ~~the first branch's numbers~~, ~~the first ship~~: round 2, above.
3. ~~The IV in detail~~: round 4, above. Next: build its production room, decks and tower.
