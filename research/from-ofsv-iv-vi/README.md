# OFSV IV

The OFSV IV is a larger mining and salvage ship built on the OFSV III's design: an octagonal white hull with gold chamfers, a gold mid-side band and side pods. It is set up for Spectral Ore Mapping surveys from a raised command tower. The blueprints are built from Python, so a design change is an edit and a rebuild.

```
py = ~/Projects/space-engineers-ai-spaceship-generator/.venv/Scripts/python.exe   (has numpy)
$py tools/build_ofsv4.py [a b c d e f] [--render] [--dry-run]   # OFSV IVa-IVf -> "build/OFSV IV<x>/bp.sbc", prints the checks
$py tools/build_ofsv5.py [a b c d e f] [--render] [--dry-run]   # OFSV Va-Vf
$py tools/bpview.py "build/OFSV IVa/bp.sbc" out.png [--ppm 9] [--clip ZMIN ZMAX]
$py tools/glass_survey.py reference/glass_blocks.md   # every glass/bridge/window block
~/Projects/SE-World-Tools/offline-baker/bin/Release/OfflineBaker.exe check-bp "build/OFSV IVa/bp.sbc" -v
```

**Variants:** six per ship, a–f, regenerated in place each design iteration. There are no new letters per iteration. a–c keep the established layouts; d–f take the more ambitious ideas. Builders for earlier generations are in `tools/archive/`.

| | IV: command tower | IV: sensor array | V: modules | V: sensor array |
|---|---|---|---|---|
| **a** | amidships | roof, aft of the tower | keel | roof, aft of the tower |
| **b** | aft | roof, behind the tower | pods | roof, aft |
| **c** | forward, behind the bridge | roof, aft | cabin pods | roof, aft |
| **d** | amidships | on the tower's roof | keel and cabin pods | on the tower's roof |
| **e** | amidships | under the belly | keel and cabin pods | left flank |
| **f** | forward | left flank | keel and cabin pods | under the belly |

**Common to all variants:**
- **Hull:** lengthened ahead of the engines (IV +12 cells, V +14), with an open upper engineering bay inside the new section.
- **Command tower:** raised one cell, with windows on all four sides and a pilot helm and captain's desk.
- **Farms:** sized for the crew. IV: 6 crew, 10 O2 + 13 algae farms. V: 7 crew, 12 + 15 farms, with pod canopies.
- **Power:** reactors and 2 hydrogen engines start off and are switched by event controllers.
- **Build report checks:** crew line, farms, power budget, tower forward view, dish sweep, drill spin sweep and nose clearance.

The sections below record how the design got here: the generations and playtest fixes, newest first.

**Installed for testing:** `%APPDATA%\SpaceEngineers\Blueprints\local\OFSV IVa` to `IVf` and `OFSV Va` to `Vf` (bp.sbc + thumb.png).

**Naming:** as on the III, every blueprint's main grid carries the variant name ("OFSV IVh"), and its sub-grids use it as a prefix. One antenna broadcasts the name as its HUD text at 5 km: "Antenna 1" in generations 1–2, the tower's "Antenna Mast" in generation 3. `sebp.Blueprint.name_ship()` does this, and `check-bp -v` prints each antenna's HUD text.

**DLC rule:** the owner has every DLC except the two newest, Prosperity and Economy2. The build report flags any block from those two.

## Outfitting (IVh–IVj and Va–Vc, regenerated before their first test)

Both builders add outfitting from `tools/outfit.py`. Add `--dry-run` to build and check without writing anything.

- **Gravity generators:** fields are boxes centred on the block, pulling toward its Down face, and overlapping fields add up. Power is 0.0003 MW × g × volume^0.35, so two generators at 0.25 g over one box cost the same as one at 0.5 g, and 0.25 g remains if one is lost.
  - **Hull pair** on the engineering deck at (0, −1, 11..12). The field runs to the hull skin: crew deck, engineering and airlocks.
  - **Tower pair** in the tower's corners, clear of the hatch. The field covers the glass to the outer airlock door.
  - **One per pod cabin** in Vf, covering its corridor.
  - The build report checks every pressurised section: all are exactly 0.5 g, with no gaps and no double overlap.
- **Engineering corners:** dead-end cells (at most one open neighbour on the level) are filled, never the aisles, the crawl space, under the ladder or in exhaust:
  - 4 more gyroscopes (12 in all; 403 MN·m against 269);
  - 6 small cargo containers, where a conveyor already meets the corner;
  - then the III's kind of props: crates, barrel clusters and stacks, storage bins and shelves.
  - The IV gets 23 props; the V gets 7–9, because its engineering deck is more open.
- **The V also gets:** a second large reactor (852 MW against 552) and two more O2/H2 generators where the tanks used to be. Each pod cabin in Vf gets a crate and a storage bin.

## Playtest fixes (Va–Vd regenerated and installed; the IV builder has them too, but IVh–IVj are not rebuilt)

Details are in `notes/playtest-2026-09-26.md`.

- **Nose:** tapers 2:1 to match the Bridge Corner 2x1 Base canopy ends.
- **Inset blocks:** button panels face with their button side (local Right). Inset lights sit in the ceiling, lamp (local Backward) down. Beds and the EVA refill station are in interior walls. The report flags any inset block left in room air.
- **Command tower:** a Flight Seat and console modules instead of the enclosed cockpit.
- **Sensor array:**
  - The parabolic antennas are mounted by their backs.
  - A Turret Controller aims the dish (azimuth rotor, elevation hinge ±90°, camera on the dish head), with a 2-cell mast so the tipped dish clears the deck.
  - `tools/sweep.py` tests the dish mesh through every azimuth and elevation. The build narrows the hinge limits if anything comes into reach.
- **Catwalks:** tiled by neighbour count: crossing, T, straight, corner or end.
- **Pods:**
  - The industrial refinery stands upright, its walkway platform in line with the pod catwalk.
  - The conveyor spine drops to y=−2.
  - An outboard walkway carries the solar wings.
  - The gangway crosses the pod.
- **Keel:** uses the vanilla refinery lying flat.
- **Vd:** keel plus cabin pods (4 tanks, 60,000 kL of H2).
- **Safety:** `sebp` refuses NumPy reprs in block properties. NumPy 2 writes `np.float64(…)`, which the game's deserializer rejects.
- **Checker:** `check-bp -v` checks turret controller links.

## OFSV V (Va, Vb, Vc)

`tools/build_ofsv5.py [a b c] [--render]` builds a bigger civilian sibling. The core is the IVh: bridge, crew deck, command tower amidships, sensor array aft, four airlocks, and the ship name broadcast on the tower mast. The two large H2 tanks, two cargo containers and two refineries leave the pressure hull and are mounted outside it, where they give the ship its character and a tank explosion spares the crew.

| | Layout | Size (W x H x L) |
|---|---|---|
| **Va** | **Keel.** Refineries lie flat on the forward belly and containers hang on the aft belly, as on the III. The HeavyIndustry H2 tanks (spheres) hang fore and aft under a keel of conveyor tube and truss, with the belly turret between them. | 43 x 60 x 68 m |
| **Vb** | **Outrigger pods** on truss pylons at x = ±(10..14): H2 tank forward, refinery amidships, container aft carrying the docking connector. Each pod has a catwalk along its inboard edge, solar wings and ion thrusters, and a catwalk gangway from each flank airlock. | 83 x 50 x 68 m |
| **Vc** | As Vb, plus a **pressurised pod cabin** each side. The cabin has a cargo terminal, a vent, a light, a hydrogen LCD and buttons (connectors, refineries, close doors). It is reached from medical or operations through a windowed Signal corridor with auto-closing doors. | 83 x 50 x 68 m |

**Tank safety** (reported by the build):
- A full large H2 tank explodes with a radius of 19.0 m. The formula is MyGasTank.CalculateGasExplosionRadius, with max 20 m and needed volume 15,000,000 L.
- Every tank sits farther than that from every crew-section cell:
  - Va: 23.8 m.
  - Vb and Vc: 21.9 m.
- The tanks are well clear of each other: 35 m apart in Va and 65 m apart in the pods.
- No thruster flame passes within one cell of a tank.
- Hull armour inside a blast radius is built as heavy armour: 208 pieces on Va's belly and 82 on the pods' side of the hull.

**Other changes:** exposed conveyor runs outside the hull are drawn as conveyor tubes (straight, curved or T) instead of junction blocks. The router also keeps conveyors out of thruster exhaust.

## Generation 3 (IVh, IVi, IVj)

| | Command tower | Sensor array |
|---|---|---|
| **IVh** | amidships | aft (z=21) |
| **IVi** | aft, over the engines | amidships (z=12) |
| **IVj** | forward, behind the bridge | aft (z=21) |

Generation 3 is generation 2 plus the owner's first-flight notes:

- **Entrances: four airlocks.** Each has an inner Narrow Door, an outer Slide Door, its own Air Vent and lab O2 tank on a separate conveyor loop (no O2 generation), and three inset button panels: inside, outside, and a call panel by the inner door. Cycling goes through two timers: close both doors, set the vent, then open the far door 10 s later.
  - **Rear:** the corridor runs aft to a vestibule and a 2-cell chamber between the engines. It has two weapon racks, as on the III.
  - **Left and right:** beside the docking connectors, entered from medical and operations.
  - **Command tower:** out through its back wall onto the roof.
- **Engines** spread to x = ±(2..4) around the rear airlock. The manifold runs round them.
- **Nose:** a 2:1 tip row in front of the canopy: Corner2Tip, three Slope2Tips, Corner2Tip, like the III's row.
- **Small armour pieces** are now placed wherever one fits the hull better than an empty cell, which closes the corner gaps around the engines.
- **Rear camera:** the vanilla Camera, outside the hull at z=24.
- **Sensor array apparatus**, after DSN az/el dishes and tracking-ship pedestals:
  - girder legs and a structural-frame deck;
  - an advanced rotor (azimuth), then a hinge (elevation, limited to ±60°), carrying the Frostbite Antenna Dish;
  - fixed Parabolic Antennas facing outboard, and compact antennas at the rear corners.
  - The build checks that nothing on the main grid stands in the dish's sweep.
  - The tower keeps a 1x6x2 radio mast.
- **Ion thrusters** (Warfare2 modular):
  - a 3x2 cluster at the rear centre;
  - two per side;
  - two on the belly.
- **Power:** 8 extra batteries on the service floor. Colourable solar fins on the flanks at z=11, above and below.

## Generation 2 (IVe, IVf, IVg, frozen)

| | Command tower |
|---|---|
| **IVe** | amidships |
| **IVf** | aft, over the engines |
| **IVg** | forward, behind the bridge |

The three variants share everything below.

- **Front cockpit:** the Contact bridge-helm set, 5 wide instead of the III's 3.
  - **Canopy row:** Corner 2x1 Base Left, Bridge Button Panel, Bridge Helm (main cockpit), Bridge Button Panel, Corner 2x1 Base Right.
  - **Nose:** the upper nose narrows at 45° in plan down to the canopy, as on the III.
  - **Bridge room:** raised, behind the canopy. It holds Console Module LCDs, wall LCDs (artificial horizon, energy), the captain desk and the programmable block.
  - **Back wall utilities:** an inset refill station, two inset button panels (doors and airlock; lights, turrets and antennas, each with three info screens) and a medical station.
  - **Stairs:** lead down into the crew corridor.
- **Crew deck:** a spine of Signal corridor blocks with corridor lights. Doors lead into sections:
  - quarters (cryo, beds, bathroom, shower, lockers);
  - galley and hydroponics (kitchen, food dispenser, food processor, 6 farm plots);
  - medical;
  - operations (timers, event controllers, beacon, hatch down to engineering, ladder and hatch up to the tower; IVg's tower ladder rises from the galley);
  - EVA room (armory, refill station) with the airlock.
- **Open areas:** the bridge (joined with the corridor), the engineering deck and the command tower. The engineering deck has aisles along both sides and a crawl space under the spine.
- **Windows:** they only face space.
  - Skylights sit in the upper chamfer over the quarters and galley.
  - Eye-level windows sit in the medical and operations hull walls.
  - The tower front is a vertical glass face with glass 45° chamfers at its top and bottom, matching the ship's nose.
  - The armored eye-level windows for the tower are waiting on the owner identifying that block in game.
- **Air:** every section has its own air vent, and each section is sealed from the others. The builder checks this with doors and hatches closed.
- **Door automation:** a Door Controller event controller (event: door opened, covering every door and hatch) starts a Door Close Timer. That timer closes all doors 5 s later.
- **Airlock:** a one-cell airlock off the EVA room, with its own vent and its own Fieldwork lab O2 tank on a separate conveyor loop (no O2 generation). The tank starts empty and fills from the first *Cycle Out*.
  - **Cycle Out:** closes both doors, pumps the air into the tank, and opens the outer door 10 s later.
  - **Cycle In:** closes both doors, refills from the tank, and opens the inner door 10 s later.
  - **Buttons:** inside the airlock (In/Out), in the EVA room (In/Out), outside by the hatch (Open Airlock), on the bridge back wall, and on the cockpit toolbar page 6.
- **Side thrusters:** they moved to the rig lip and beside the engines, so no thruster sits in a room wall.

## Generation 1 (IVa–IVd, frozen)

### Variants

| | Command tower | Also |
|---|---|---|
| **IVa** | amidships | turret on the front roof, antenna masts aft |
| **IVb** | aft, over the engines | turret and antenna masts mid-roof |
| **IVc** | forward, rising out of the glass bridge | garden and turret aft |
| **IVd** | IVa's layout | plus Fieldwork pipe greebles along the flanks and up the tower's back (Fieldwork DLC) |

**What changes between them:** the variants differ only in where the tower sits and in what that displaces:
- the garden rows;
- the top turret;
- the radio antenna masts;
- the upward-firing thrusters, which must not fire into the tower.

## The ship (all variants)

| | |
|---|---|
| Size | 42.6 x 35 x 68 m (W x H x L); main grid plus 10 sub-grids |
| Dry mass | about 1,150 t |
| Thrust | 4 large industrial H2 thrusters forward (28.8 MN) and 2 in side pods facing forward for braking (14.4 MN); 16 small industrial H2 thrusters, 4 per side axis |
| Power | 1 large reactor, 4 small reactors and 8 batteries (456 MW, 24 MWh) |
| Other systems | 8 gyroscopes; 2 large H2 tanks (30,000 kL) |
| Cargo | 2 large containers |
| Industry | 2 refineries, 2 assemblers, 2 O2/H2 generators, 2 oxygen tanks |
| Life support | oxygen and algae farms on the roof (they need sun); a hydroponics bay with 6 farm plots inside the pressurized crew deck (plots only grow in an airtight room); irrigation system, food processor, kitchen, food dispenser |
| Crew | glass bridge (the III's modular bridge, main cockpit), captain desk, medical room, 2 cryo rooms, 2 beds, bathroom, shower, lockers |
| Survey | command tower; 4 laser antennas; 4 radio antennas on girder masts; 2 ore detectors; survey camera |
| Weapons | gatling turrets on the top and bottom |
| Docking | 2 side connectors on pistons |
| Shape | three raised gold rib frames (z = 2, 10, 19) with the hull's own 45° chamfers |

**DLC:** Automatons, Contact, DecorativeBlocks 1–3, HeavyIndustry and Warfare2, all of which the III already uses. IVd adds Fieldwork.

### Command tower (Spectral Ore Mapping)

- **Structure:** a two-level superstructure with a sloped glass front and chamfered roof edges. A ladder comes up from the crew deck.
- **Console block:** it stands in the middle of the deck. Its table screen is preset to the mod's LCD app (`SpectralOreMapper`), and the mod draws its hologram above it.
- **Command seat:** it sits behind the Console, facing forward through the glass. It has the same toolbar as the bridge cockpit, plus a survey page:
  - radio antennas;
  - laser antennas;
  - survey camera;
  - second ore detector.
- **LCDs:** nine panels on the walls (six single and three on the back wall, two of them wide), all preset to the mod's app. Choose each panel's board or technique in its own settings.
- **Roof:** four laser antennas at the corners (survey lasers, with the sky clear above them) and a survey camera.
- **Scan power:** the mod scores each radio antenna by its 50 km broadcast radius, so four compact antennas count as much as four big masts. Reach grows with √power.
- **Power for lasers:** a laser lasing at long range can draw up to about 90 MW, so the large reactor carries the lasers.

### Front rig

- **Drill:** a piston carries an advanced rotor with three drills side by side. The middle drill sits on the rotor axis and the sweep radius is about 4 m.
- **Grinder and welder:** each sits on its own piston, at x = -3 and +3.
- **Landing gear:** four pistons at the corners carry landing gear that is 3 cells wide.
- **Retracted positions:** the drill head is 5.2 m ahead of the gear faces and the tool heads are 2.5 m ahead. Fully retracting the gear pistons therefore pulls the spinning drills about 5 m into the rock before the drill piston extends.
- **Speeds:** the drill piston and gear pistons move at 0.1 m/s, the tool pistons at 0.2 m/s and the rotor at 3 RPM.

### Dig cycle (timers and event controllers)

**Toolbar page 2, slot 1: `Dig 1 Deploy`.** The gear pistons extend at 1 m/s and arm the event *Gear Ready*.

1. **Fly the ship onto the rock.** When any gear is ready to lock, *Dig 2 Engage* runs:
   - locks the gears;
   - turns on the drills and the rotor;
   - retracts the gear pistons at 0.1 m/s, which pulls the ship and the drills into the rock.
2. **All four gear pistons are in.** *Dig 3 Bore* extends the drill piston at 0.1 m/s.
3. **Drill piston fully out.** *Dig 4 Withdraw* retracts the drill piston at 1 m/s, and *Dig 5 Stop* turns off the drills 15 s later.

**Page 2, slot 2: `Dig 0 Abort`.** Turns everything off, pulls the drill in, unlocks the gears and retracts the gear pistons.

**Safety:**
- Every event controller starts switched off. Each stage arms the next one, so parking on the gear or loading the world never starts a cycle.
- Gear auto-lock is off; the cycle locks the gears itself.

## How the builder checks the design

- **Hull:** a shape function defines the hull (octagon section, bridge notch, 1:2 nose and tail tapers, pods, tower, ribs).
  - `armorfit.py` picks the best armor piece and orientation for each edge cell. It measures every armor shape's solid volume from the real game mesh.
  - Bridge and tower windows use the III's orientation for BridgeWindow1x1Slope, which is the armor slope turned 180° about Up.
- **Thruster exhaust:** each thruster keeps its exhaust path clear (3 cells for small thrusters, 6 for large). Armor, ribs and greebles stay out of it, and the report lists anything that blocks it.
- **Conveyors:** a union-find over the real port positions from `blocks_ext.json` confirms one network.
  - Pistons and advanced rotors pass the network through to their tops.
  - A router lays junctions for anything not yet connected. It prefers the service floor and lower deck over crew space.
  - Only the landing-gear pistons stand alone; landing gear has no ports.
- **Airtightness:** a flood fill uses each block's per-face pressurization map (`MyCubeBlockDefinition.IsCubePressurized`, dumped by OfflineBaker) and the rules in `MyCubeGridGasContext`.
  - The auto-seal step fills the cell where air enters a leaky block.
  - The report confirms that the farm plots, the Console and the command seat are all inside the pressurized room.
- **Sub-grid collisions:** every sub-grid block box is tested against the other grids. A top may overlap the chain of bases that carries it, because pistons and stators reserve those cells.
- **Budgets:** mass, thrust per axis, power, gyro force and H2 capacity. The report also lists the DLCs used and flags any the III does not use.
- **Game load:** `OfflineBaker check-bp` loads the file with the game's own deserializer and checks definitions, mechanical links, and toolbar and event references. With `-v` it prints the settings as the game reads them:
  - pistons, rotors, timers and events;
  - LCD and Console scripts.

## Mechanical placement (measured, not guessed)

- **Piston top (reskin):** its centre is at the base box centre + Up × (0.157 + CurrentPosition) m.
  - This held on 20+ working pistons in the III and in saves.
  - At rest, the top sits in the base's middle cell. The first block on the top sits in the base's reserved third cell.
- **Rotor:** its centre is at the stator box centre + R × (ModelOffset + electric_motor dummy + Up × displacement), as in `MyMotorBase.DummyPosition`.
  - For the advanced stator this is -1.05 m, which matches a real save.
- **Top grid orientation:** a top grid takes its base block's orientation, with the top block at cell (0,0,0).

## Still to verify in game

- The dig cycle end to end, including whether any-gear-ready plus retracting all gear pistons seats the ship cleanly on uneven rock.
- Whether 0.1 m/s is slow enough for the rotor-mounted drills.
- Whether the pod braking thrusters' flames clear the gear plates.
- The ladder, the bridge stairs, and whether the cockpit and command seat can be reached.
- The Spectral Ore Mapping panels: the Console table, the hologram, and the laser antennas' view of the sky.
- Sunlight on the roof farms around the tower and turret.

## OFSV VI (hangars and landing pads)

Built by `tools/build_ofsv6.py` (derived from the V builder). The VI adds hangars for small ships, landing pads, and an eighth crew member: a second pilot who works at the Hangar Control desk in operations. Sizing uses the owner's subscribed small ships (envelope 3.4 x 2.4 x 7.0 cells).

- **Bays:** every main hangar has two parking bays and every pod hangar has one. Bay floors are painted grey (the ceiling, in a belly hangar). Each bay has its own small-ship connectors (`LargeBlockInsetConnectorSmall`) on pistons, from two directions.
- **Openings:** each opening passes one ship at a time. Wall and stern doors are 5 x 3 cells. The roof opening is 6 x 8 cells and the belly opening 5 x 8. Ships move from the opening into their bays inside. An opening is either fully open or uses hangar doors only.
- **Hull:** main-ship hangars are part of the hull itself, never bolted on. The hull grows where needed (VIb's stern widens, VIc/VIh's aft belly deepens, VIe's bow rises), and the grown parts follow the V's own section with the same chamfers, ribs and paint. Side doors sit between the ribs at z 26 and 33. The one pod hangar (VIf) is chamfered and ribbed like the pod cabins.
- **Access:** hangars are unpressurised. Crew reach them through an airlock. Each hangar has crates and barrels in its corners, lights, and a camera.

| Variant | Modules | Hangar (bays) / pads | What moved |
|---|---|---|---|
| VIa | keel | aft-bay hangar with doors on both flanks (drive-through). Bays F and A lie across the hull; bay A's wall connector comes out of the stern bulkhead | H2 engines to the aft engineering deck; rear airlock to the hangar slab |
| VIb | cabin pods | rear hangar through the tapered stern. Bays L and R | aft hull widened at 45 degrees; main engines in its flanks |
| VIc | cabin pods | open belly hangar, belly deepened 1 cell. Bays L and R; ceiling and wall connectors; railed gallery | aft bay becomes crew circulation |
| VId | keel + cabin pods | roof hangar under clamshell hangar doors. Bays L and R | roof farms to the pods; turret aft |
| VIe | keel + cabin pods | raised bow: front-entry hangar above the cockpit (hangar doors). Bays L and R; wall and ceiling connectors; hangar control room with windows behind it | hull raised 6 cells over z 3..18 with a 45-degree ramp aft; tower and farms on the raised roof; quarters/galley skylights become side windows |
| VIf | keel + right cabin pod | ribbed hangar pod for one ship, replacing the left outrigger (open aft); pad over the right pod | left pod's industry dropped |
| VIg | keel + cabin pods | right-flank hangar (doors), bays F and A; two-ship landing deck on the roof | top turret under the aft belly |
| VIh | open pods | pads with guardrails over both pods (catwalk and ladder from the flank airlocks); open belly hangar, bays L and R | pod farms aft of the pads |

The report checks each hangar's bays and opening against the ship envelope. The tower section's check seed was fixed in both the V and VI builders; it had been sitting in the deck plating. The V's tower re-checks sealed, so the V blueprints did not change.

## Thrust refit, IV–VI (2026-09-27)

`tools/propulsion.py` is shared by all three builders. The targets are set for the owner's world, which uses a x3 inventory multiplier, with the ship 10% loaded (fuel and basic supplies):

| Vector | Target | What counts toward it |
|---|---|---|
| Lift (thrust up) | 0.5 g | hydrogen only |
| Down, left, right | 0.3 g each | small thrusters; ions count |
| Main | 1 g | large hydrogen |
| Reverse | 0.5 g | large hydrogen |

Every vector also carries at least one ion per three hydrogen thrusters, so the ship can still manoeuvre with dry tanks.

- **Large thrusters** face only fore or aft, in octagonal nacelles like the V's reverse pods:
  - a lower reverse nacelle pair under the reverse pods;
  - one or two stacked main pairs on the stern flanks, set aft of the side doors;
  - in VIb, a lower inner main pair in the widened stern.
- **Small hydrogen thrusters and ions** are placed automatically after the farms. Each placement must meet these rules:
  - the exhaust is clear of every other exhaust, window, pad airspace, hangar approach, hydrogen tank and the tower's sightline;
  - the thruster is backed by solid hull, or by a conveyor junction on an open deck;
  - pairs are mirrored and balanced about the centre of mass;
  - the thruster is conveyor-routed as it is placed, and removed if it can't be.
- **Ion mounting:** ions sit flush where the hull is two cells thick, and are surface-mounted elsewhere.
- **Reports:** each build prints the design-load mass and every vector against its target.
- **Tools:** `tools/twr.py` reports thrust-to-weight for any inventory multiplier. `tools/run_builds.py` runs builders in parallel with time limits.
- **New variant:** VIi is the extreme redesign. It is a rear hangar with all main engines moved into three stacked nacelle pairs on the stern flanks.
- **Open item:** hydrogen tank capacity was not resized for the extra thrusters.
