# Lormar-class refinery station: a design brief for the SE Generator

Refined on 2026-11-04 from the Google AI plan (`Lormar-Refinery-Station-design-plan.md`, left unchanged). This
brief uses the generator's terms: classes, roles and knobs from `generator/data/*.json`, uses and circulation from
`research/terminology.md`, the kits from `research/kits.md`. Block keys are from the installed game's definitions.
The lore figures are the Google plan's and haven't been checked. The Action VI (`Action-VI-Freighter-generator-brief.md`)
is the freighter that docks here.

**Revised 2026-11-05 (the owner):**
- **Build order:** the Lormar is built **after the Action VI**, and carries over what the Action VI teaches about
  the mods.
- **Scales:** the Lormar is built at **several scales**. It starts small enough to generate quickly while the look
  is worked out, then is scaled up once the blueprint is good (§3).

## 1. The bar to beat: the Muse AI blueprint

`local:Lormar Refinery Station` has **no provenance**. It is not a source, its rooms and placements are not
evidence, and nothing is calibrated on it. It is only the bar a generated station must clear. As read on
2026-11-04:

- **Size:** 11,373 blocks saved, but the game loads 10,407. `check-bp` drops the overlapping ones and otherwise
  says "no problems found", since it doesn't check orientation or mount faces.
- **Extent:** 59 × 58 × 51 cells (about 148 × 145 × 128 m): a quarter of the plan's height, and nearly a cube.
- **Grid:** a dynamic grid, not a station, with 41 small thrusters.
- **Blocks:** 55 kinds. 8,252 are armour cubes and 2,144 armour slopes. It has 747 conveyors but only 4 basic
  refineries, 4 assemblers, 2 large reactors, 5 beds and 6 oxygen farms.
- **What's wrong:** blocks face the wrong way and are mounted on faces that don't mount.

So the new station beats it when it passes the checks in §11. That includes a **mount-face check**, which doesn't
exist yet (§10).

## 2. How the generator could build it

**Decided (2026-11-05): a sketched shell**, as for the Action VI. The hull's outline is sketched as the source
(`envelope.section` "from source"), and the generator fills in the rooms, systems and skin. A tall lathe-turned
body plus a ring on spokes is beyond today's envelope primitives anyway (§10). Each scale gets its own shell, or
one shell scaled (§3).

## 3. The design

| Knob | Value | Note |
|---|---|---|
| `design.class` | a **mobile station** | **Decided (2026-11-05):** it works as a station but is a **ship grid, so it can move**: it travels from one mining colony to the next. `classes.json` has stations only as static grids, so it needs a station sub-class that isn't static, or a `ship` sub-class with a station's roles (data only, §10). |
| `design.sub_class` | none fits | `refinery_station` is 500–8,000 blocks with a crew of 1–8. `trade_hub` and `command_station` reach a crew of 100. This is 300 residents and 200 cells tall: add a sub-class, e.g. "refinery colony" (data only). |
| `design.roles` | `{refinement: 1, habitat: 1, trade: 0.5, hangar: 0.5, command: 0.25, relay: 0.25}` | A city that processes the colonies' ore: refinement and trade are the work, habitat is the city. |
| `design.grid` | `Large` | |

**Scales (the owner, 2026-11-05):** start small for quick generation until the look is right, then scale up. It
must stay **larger than the Action VI (125 m) and the CR90 (150 m)**, the two ships at true scale beside it.

| Scale | Height | Cells | Use |
|---|---|---|---|
| 1:16 | 125 m | 50 | **Too small:** the same length as the Action VI, which docks at it. Usable only if the true height is well over 2 km. |
| **1:8** | **250 m** | **100** | **The working scale:** quick to generate, about twice the CR90. |
| 1:4 | 500 m | 200 | The scale-up, likely 100,000+ blocks. |

The heights assume the Google plan's figure (500 m at 1:4, so 2 km true), which hasn't been checked
(Wookieepedia can't be read from here).

**For size:** the largest blueprint in the corpus is the **USS Enterprise, Odyssey class (110,499 blocks)**,
followed by the LIM Bengal Fleet Carrier (75,361) and the Venator and Resolute Star Destroyers (62,295 each). The
viewer has drawn the 99,334-block Imperial Star Destroyer.

**At 1:8** the ring holds about half the 1:4 rooms (§5). The population and room counts scale with the station:
the full counts are for 1:4. The working scale takes as many as fit, in the same proportions.

## 4. Envelope and sections (top to bottom)

The long axis is vertical. The generator's frame calls the long axis "forward", so here sections run from the
spire down: "bow" is the top.

| Section | Shape | Uses |
|---|---|---|
| **1. Spire and dome** (command) | a spire tapering into a disc, capped by a dome | bridge; comms at the apex; farm under the dome; solar wings |
| **2. Upper ring** (habitat) | a hollow ring joined to the neck by spokes | quarters, bathrooms, the arcade (hall); upper docking |
| **3. Neck** (machinery) | a narrow column | the power banks; vertical circulation |
| **4. Lower disc** (logistics) | a thick disc with recessed openings | hangars, the cargo vault, the 4 docking arms |
| **5. Bottom spindle** (industry) | a ribbed spindle with fins | refinery hall, production, its power |

`envelope.section` `round`, mirrored on two planes (`envelope.symmetry` ≥ 0.95). The radius changes from section to
section: a lathe profile. The ring stands apart from the neck, linked by spokes. Both are **gaps** today (§10).

## 5. Uses (rooms) by section

### 1. Spire and dome
- **Comms** (relay role): at the apex, a laser antenna (`LaserAntenna/LargeBlockLaserAntenna`), an antenna
  (`RadioAntenna/LargeBlockRadioAntenna`) and a beacon (`Beacon/LargeBlockBeacon`).
- **Bridge**, below the surface (the plan's "bridge vault"): flight seats, remote control
  (`RemoteControl/LargeBlockRemoteControl`) and programmable blocks, which are decor and filler in command areas.
  Its walls are heavy armour (§8).
- **Farm** under the dome:
  - **Oxygen farms make oxygen only, not food** (the plan's mistake). Food comes from algae farms
    (`FunctionalBlock/LargeBlockAlgaeFarm`), farm plots over irrigation (`OxygenGenerator/IrrigationSystem`) and a
    food processor (`Assembler/FoodProcessor`).
  - The dome is windows: the Signal `ExtendedWindow` set has a dome piece (`CubeBlock/ExtendedWindowDome`).
  - **To check:** whether a farm under glass gets the sun. Panels and farms need an open view of the sun, and glass
    may block it. If it does, the farms stand on the dome's outside or on the wings.
- **Solar (decided 2026-11-05):** **fixed arrays on the hull's surface**, which has plenty of area, and no wings
  needed (sun rows on the hull; the solar stat: |cos| of the angle, shaded by its 8 pivots).
  - If wings are added, they're **rotating**: solar wings on rotors (a module), to follow the sun.
  - Outside oxygen farms go with the fixed arrays.
  - "Glows green" is a light colour, which no knob covers (§10).

### 2. Upper ring (residential deck, 1 cell high: `zoning.ceiling` quarters 1)

**The city (the owner, 2026-11-05):** the Lormar is a city in space that refines ore from the mining colonies it
travels between. The people who work there live there, and the city provides the goods and services they need, so
it needs workers beyond the station's infrastructure and machinery: restaurants, stores, entertainment. Housing
runs **from studio apartments to luxury homes**.

**Housing** (the mix is a knob; the counts are for 1:4, and the working scale takes as many as fit in the same
proportions):

| Use | Size | Contents | Where |
|---|---|---|---|
| **quarters**: studio | 1 × 2 | an inset bed (with its storage), a kitchenette (`InteriorLight/LargeBlockInsetKitchen`), a bathroom block | inner rim |
| **quarters**: apartment | 2 × 2 | bed, kitchen, bathroom, a couch | |
| **quarters**: family home | 2 × 3, 2 cells tall in the children's room | beds; stacked beds as bunks; kitchen, bathroom, table | |
| **quarters**: luxury home | 3 × 3 or more, windowed, possibly two levels | bed, desk, couches, corner LCDs (`TextPanel/LargeBlockCorner_LCD_1`), its own bathroom and kitchen; civilian glass windows | outer rim, the best views |

**Services and amenities** (city uses):

| Use | Contents | Note |
|---|---|---|
| **hall**: the promenade (arcade) | the ring's inner street; shops and restaurants open onto it | circulation |
| **galley**: restaurants and cafés | kitchens, tables, food dispensers (`VendingMachine/FoodDispenser`), counters | public, not a crew mess |
| **stores** | store blocks (`StoreBlock/StoreBlock`), vending machines, counters as decor | a new use (data) |
| **lounge**: entertainment | couches, screens, a bar; whatever the catalogue offers for leisure | |
| **medbay**: a clinic | medical room, beds | |
| **bathroom**: public restrooms | toilets, showers | on the promenade |
| **office**: city services | the crew's posts (§6): security office, administration | |
| **armory**: security | weapon racks (`CargoContainer/LargeBlockWeaponRack`) | security's |

- **Bed count:** 300 citizens at 1:4, one bed each (no hot bunking in a city: `research/berthing.md`). The mix of
  homes sets the count; the Google plan's 300 is a target, not a fixed split.
  - **The game has no bunk bed:** every bed fills a cell, and a bunk is two beds stacked in a room 2 cells tall
    (`research/berthing.md`).
  - So a family home's children's room is 2 cells tall, with **vanilla beds only** (base game and DLC). The owner
    turned down the bunk bed mod on style (2026-11-05).
  - Inset beds (`LargeBlockInsetBed`) carry their own storage, so they replace the plan's lockers at the foot of
    each bed.
- **Floor space:** homes from 2 to 9+ cells, plus the services and the promenade. At 1:4 a ring 6 cells wide at a
  radius of 30 cells is about 1,100 cells. The homes may need a second ring deck or space in the disc. At 1:8 the
  working scale takes fewer homes.
- **Store blocks** (and contract and ATM blocks) are uncatalogued in the generator, so the catalogue needs entries
  (the trade role: "store and contract blocks where allowed").
- **Spokes** are circulation (corridors) from the ring to the neck.
- **Upper docking:** 2 docking points on the transit corridors, connectors (a docking connector purpose) or
  magnetic plates.
  - A connector doesn't seal, so passengers land through an **airlock** (a system) at each dock.
  - **AQD Airlock Connectors** (`3437815208`, as on the CR90) make an airtight, conveyored joint between grids:
    `AQD_LG_AirlockConnector_Large` (3 × 3 × 2). Both sides need the same type, so the Action VI carries the
    matching one.
  - That replaces the experimental sealed merge-block docking ring.

### 3. Neck
- **Engineering** (the power backbone): a power bank of 4 large reactors (`Reactor/LargeBlockLargeGenerator`,
  3 × 3 × 3) with a battery bank beside it. The stats give the reactors' uranium endurance.
- **Vertical circulation:**
  - "Automated passage blocks" don't exist: a passage block (`Passage/`) is a static walk-through piece. The
    choices are ladders (`Ladder2/`, `Ladder2/LadderShaft`), stairs, a ladder trunk, or a lift (a platform on
    pistons or hinges).
  - The analysis recognises lifts but can't generate them yet.
  - The double layer of heavy armour round the column is blast plating.

### 4. Lower disc
- **Hangars** for small-grid mining craft and drones:
  - hangar doors (`AirtightHangarDoor/`, 1 × 3 × 1 panels);
  - headroom for craft: at least 4.5 m over a quarter of the floor, the hangar rule's clearance;
  - **pressurised, with force-field mouths (decided 2026-11-05):**
    - **GFA Hangar Force Fields** (`3680348514`, 2026-05, 6,137 subscribers, by the CR90's author) keep a hangar
      airtight with its mouth open, so craft fly in and out without a door cycle.
    - Each hangar is still a compartment with a vent.
    - Check in game that the field holds air as described, and what it needs (power, its frame).
- **Docking arms** (4): rigid pylons, each a module carrying a large-grid connector on pistons.
  - These pistons dock other grids, so the mixed-grid rule doesn't apply.
  - The Action VI docks here (the docked craft, §8).
- **Cargo hold** (the vault): the disc's deep volume, filled with `CargoContainer/LargeBlockLargeContainer`
  (3 × 3 × 3) in a mirrored grid, not pressurised.

### 5. Bottom spindle
- **Refinery hall** (the refinement role's use) and **production**:
  - **Refineries:** rows of `Refinery/LargeRefineryIndustrial` (Heavy Industry, 2 × 4 × 2). By default they are
    `placement.access` pathable and `placement.visibility` face~visible, seen whole: give them a tall ceiling
    (`zoning.ceiling` refinery hall ≥ 2).
  - **Yield modules:** the game's yield module is `UpgradeModule/LargeEffectivenessModule` (1 × 1 × 2).
    "4 a refinery" holds for the basic refinery's 4 upgrade ports. **Read the industrial refinery's port count
    from its model** before fixing the number.
- **Its own power:**
  - The game shares power over the whole grid, so "dedicated" power is extra capacity (`systems.power_margin`),
    not a separate circuit.
  - Hydrogen engines (`HydrogenEngine/LargeHydrogenEngine`) burn hydrogen from O2/H2 generators fed with ice,
    or extra reactors.
- **Radiator fins** are decor (armour fins). The base game has no functional radiator.

## 6. Population: citizens and crew (decided 2026-11-05)

Residents are **citizens or crew, never passengers**. The owner calls this a lore distinction:
- **Crew** are the city's **public services**: security, infrastructure, engineering, and the bridge that moves
  the city. They run the station.
- **Citizens** are everyone else who lives and works there:
  - the refinery and cargo bay workers (**the refinery and the cargo bay are run by citizens**);
  - the staff of the restaurants, stores and entertainment;
  - their families.
- **Passengers** are only those passing through (docked crews, travellers).

The generator has only a crew and a passenger complement, so this needs a third, **citizens** (a gap, §10):
- a count;
- homes by tier (studio to luxury), 1 bed each;
- amenities scaled per citizen: restaurants, stores, entertainment, clinic, restrooms;
- workplaces (the refinery hall, the cargo bay, the shops) that the citizens staff.

The crew complement keeps its own facilities: posts, quarters by the berthing scheme (`research/berthing.md`:
shared or private), and the cryo rule as logout points.

**Import and export checks:** trade goods for the city pass through the same checks as the raw and processed
materials (§8).

## 7. Systems

- **Thrust (a mobile station):** it travels between colonies, so it needs thrust, carried over from the Action VI.
  - **Repulsors** (GFA Repulsorlift Engines) for station-keeping and every non-forward direction. They stop adding
    speed past 25 m/s, which suits a city that drifts into place.
  - **Main thrust** forward for the run between colonies. The Action VI's CR90 drives, or larger, are sized by
    `systems.twr_main`, set low: a city accelerates gently.
  - **Jump drives** for the long legs, sized by the Stats tab's jump range at its mass.
  - **Gyros:** large gyros (AQD Upgradeable Gyroscopes), for a slow turn.
- **Power:**
  - the neck's reactor bank, sized by the stats' power budget against the refineries' and assemblers' load;
  - the battery bank carries the peaks;
  - the spindle adds its margin.
- **Life support:**
  - oxygen from the oxygen farms (sections 1 and 2), and O2/H2 generators on ice;
  - oxygen tanks hidden in the neck and the disc;
  - vents in every pressurised compartment: the bridge, the ring's rooms, the hangars.
- **Gravity:** gravity generators so the ring, neck and disc decks have gravity (a station has no planet).

## 8. Networks, skin, finish, docked craft, stock

- **Conveyors:**
  - A **redundancy** knob is a gap. `networks.conveyor_networks` counts isolated networks, not parallel lines.
    The router takes the cheapest runs and prunes what isn't needed, so it would fold the plan's "4 parallel
    redundant lines" into one.
  - Until that knob exists, the trunk is one network with large conveyors (`Conveyor/LargeBlockConveyor`) up the
    neck.
- **Customs: import and export checks** (the owner, 2026-11-05). Everything crossing the city's border passes one
  checkpoint:
  - ore coming in, ingots going out, and trade goods for the city's stores and restaurants alike;
  - in conveyor terms, every dock's line meets at a **customs node**: a sorter bank in a customs hall, with cargo
    terminals for inspection, before anything reaches the vault or the city's stores;
  - people from the dock airlocks pass through the same hall into the city;
  - a **customs** use (data) and a network rule that every dock line runs through one node: a **gap**.
- **The ore chain** (`networks.auto_sort` on):
  1. the docking connectors receive ore;
  2. through customs, a sorter whitelists ore into the vault's ore containers;
  3. the refineries pull ore over the conveyors themselves;
  4. they push ingots back to the network;
  5. a sorter takes ingots to the vault's ingot containers.
- **"Slag":** the game makes **gravel** from stone, and gravel is an ingot type, so "ingots only" would let it
  through. Filter gravel apart: a sorter sends it to an ejector (`ShipConnector/ConnectorSmall`; confirm the
  display name) or a connector set to throw out.
- **Hangars:** force fields hold the air (§5), so there's **no door cycle**.
  - The Google plan's sensor → depressurise → open sequence isn't needed.
  - Hangar doors may still close the mouth for storage or lockdown, as manual doors.
  - The generator has to treat a force-field mouth as **sealed** in its air analysis. Today it would read an open
    mouth as a leak: a **gap**.
- **Skin:**
  - The heavy armour applies only to the neck's blast plating, the bridge and the spindle's ribs.
  - `skin.heavy_share` is one value for the whole design, so a per-section heavy share is a **gap**.
  - Vanilla has no structural stress (structural integrity is off), so heavy armour protects and looks; it
    manages no stress.
- **Finish:**
  - **Lights:** warm yellow and white lights in the ring, low-radius orange and red hazard lights in the spindle.
    Light colour and radius are block settings (the generator's light conventions), not palette, and there's no
    per-use light knob: a **gap**. The viewer doesn't draw lights yet either.
  - **Palette:** from the reference art (`finish.palette_layers` by section or use).
- **Docked craft:**
  - `docked.docked_count` covers the Action VI on the docking arms (`docked.docked_place` external clamps and
    pads, `docked.docked_method` connector).
  - Small-grid mining craft and drones go in the hangars (`docked.docked_grid` small, `docked.docked_place`
    hangar).
  - The Action VI is its own design (its brief), so a matching style is `docked.docked_style`. A fleet of the two
    is aim 5.
- **Stock:** ore and ingots in the vault, uranium in the reactors, ice for the gas generators (`stock.contents` by
  use).

## 9. Open decisions (the owner)

All decided on 2026-11-05:
- **The way in:** a sketched shell.
- **Scales:** several, starting at 1:8.
- **Order:** the Action VI first.
- **Berthing:** to be reworked (`research/berthing.md`).
- **A mobile station:** it works as a station on a ship grid, moving between colonies (§3, §7).
- **Population:** citizens and crew, never passengers. Crew are the public services; citizens run the refinery,
  the cargo bay and the city's businesses (§6).
- **Solar:** fixed arrays on the hull; rotating wings only if wings are added (§5).
- **Hangars:** GFA Hangar Force Fields (§5).
- **Beds:** vanilla beds only.
- **Bulk containers:** may fill the vault (the owner owns Economy2).

None are open.

## 10. What the generator needs for this (gaps)

- A lathe-profile envelope: the radius by station along the length.
- A detached ring joined by spokes.
- Room generation at scale, with repeated rooms (homes in four tiers, the city's services).
- A **mount-face check**.
- A **citizens** complement beside crew and passengers: homes by tier, amenities per citizen, the workplaces they
  staff.
- New uses: **stores** and **customs**. A network rule: every dock line runs through the customs node.
- A **mobile station** class (a station on a ship grid), with thrust rules for a slow city.
- Force-field hangar mouths read as **sealed** by the air analysis.
- A conveyor redundancy knob.
- Per-section `skin.heavy_share`.
- Light colour and radius by use.
- Catalogue entries for store and contract blocks.
- A "refinery colony" sub-class.
- Lifts, if the neck is to have one.

## 11. Done means

- `SEOffline check-bp` is clean, with no overlapping blocks.
- The mount-face check passes.
- Every compartment holds its air.
- The walk reaches every use from each dock's airlock, through customs.
- Every dock's conveyor line passes the customs node.
- Every conveyor user is on its network, and the ore chain sorts as above.
- The power budget holds at full refining load.
- The design is mirror-symmetric.
- The owner checks it in the viewer and in game.
