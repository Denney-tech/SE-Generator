# Lormar sketch 17: plan (not built)

The owner's list of 2026-11-10, after sketch 16. **Don't build until the owner says build.** Each item gives the
owner's words, the decisions taken (cards), and the work. Counts are sketch 16 at 1:8 unless noted.

## Decisions (cards, 2026-11-10)

| Question | Decision |
|---|---|
| Colour of non-armour blocks | A **zone fixture shade**: a new palette role per zone, machines a darker shade of the zone's wall grey; doors and hangar doors take the zone's accent (KDY red by default) |
| Battery banks | **Racks with aisles, sized by a power budget.** Not every battery needs an aisle face. The power budget waits for the engineering blocks (repulsors, gyros, jump drive) |
| Lockers and weapon racks outside the drum | **Furniture stays.** Only cargo containers (small, large, industrial, bulk) are drum-only. Weapon racks only in security work areas, and security a small share of the station (80 racks today is too many) |
| H2 tank array | **Vertical columns in a ring** under the lower section |
| Command tower | **On a diagonal, halfway out** to the saucer's rim; the green-room dome opposite (as in the drawing) |
| Gyros and jump drive | **Neck engineering**, with the reactors and battery banks |
| Propulsion | **Repulsors plus a jump drive**; no forward main thrust (repulsors stop adding speed past 25 m/s; jumps cover travel) |
| Gyros | **AQD Upgradeable Gyroscopes** (mod `2621169600`, the brief's choice) |
| Shelf stock levels | **40% full, 40% partly stocked, 20% empty**, never the bare frame; per shelf, fuller on the low rows (item 13) |

## 1. DLC variants for the vanilla functional blocks placed

The owner owns every DLC (memory `se-blueprint-process`). The rule (memory `se-prefer-dlc-variants`): the DLC
variant first, unless it doesn't fit (size, airtightness, another constraint) or a mod block is meant.

| Placed (sketch 16) | Count | DLC replacement | Notes |
|---|---:|---|---|
| `BatteryBlock/LargeBlockBatteryBlock` | 1,020 | `LargeBlockBatteryBlockWarfare2` (Warfare Battery) | 1x1x1; count set by the power budget (item E) |
| `InteriorLight/SmallLight` | 891 | per zone: `LargeLightPanel` (Warfare 2) in corridors and rooms, `LargeBlockTrofferLight` (CoreSystems) over desks, `LargeBlockConduitLight` (Apex Survival) in maintenance | ceiling-hung; mesh check for which face mounts (the button lesson, item 7) |
| `Door/` | 503 | **by the room's theme** (below); `LargeBlockCentredDoor` (CoreSystems) where no theme fits | odd-width and centred (the owner's door rule) |
| `TimerBlock/TimerBlockLarge` | 214 | `TimerBlockReskinLarge` (Automatons) | check airtightness: the arms' shells hold timers |
| `EventControllerBlock/EventControllerLarge` | 104 | none | stays |
| `Refinery/LargeRefinery` | 64 | `LargeRefineryIndustrial` (HeavyIndustry) | same 2x4x2 |
| `Cockpit/PassengerSeatLarge` | 40 | `LargeBlockCouch` / `LargeBlockCouchCorner` (DecorativeBlocks) in waiting rooms | a couch seats one: same function |
| `OxygenTank/` (small O2) | 40 | `LargeBlockOxygenTankLab` (Fieldwork, 2x1x1) | life support re-laid for its shape |
| `ButtonPanel/ButtonPanelLarge` | 30 | `LargeSciFiButtonPanel` (Sparks of the Future) | the console on its model's Forward face: Forward into the wall (item 7) |
| `SensorBlock/LargeBlockSensor` | 24 | `LargeBlockSensorReskin` (Automatons) | |
| `Assembler/LargeAssembler` | 24 | `LargeAssemblerIndustrial` (HeavyIndustry, 1x2x2) | bigger: production levels grow (item 3) |
| `OxygenGenerator/` | 20 | `LargeBlockOxygenGeneratorLab` (Fieldwork, 1x2x2) | |
| `Cockpit/OpenCockpitLarge` | 16 | `LargeBlockStandingCockpit` (Helm, Warfare 2) or `LargeBlockModularBridgeCockpit` (Contact) at the bridge | |
| `ExtendedPistonBase/LargePistonBase`, `PistonTop/LargePistonTop` | 10 + 10 | `LargePistonBaseReskin` / `LargePistonTopReskin` (Contact) | the elevators |
| `TextPanel/LargeTextPanel` | 8 | `LargeFullBlockLCDPanel` (Inset LCD, DecorativeBlocks3) | |
| `Reactor/LargeBlockLargeGenerator` (1:4) | 120 | `LargeBlockLargeGeneratorWarfare2` | count set by the power budget |
| `CargoContainer/LargeBlockSmallContainer`, `LargeBlockLargeContainer` | 1,144 + 13 | the drum's storage (item 5) | |
| `Ladder2/LadderShaft` | 352 | stays (`TrussLadder` is scaffolding, not a match) | |
| new: jump drive | | `LargeJumpDriveReskin` (Type II, CoreSystems, 3x2x3) | |

- **Doors by theme (the owner's correction, 2026-11-10):** every DLC door, the larger ones included, is a candidate
  wherever its theme matches the room; the theme wins over a generic variant.
  - `LargeBlockNarrowDoor` / `Half` (Signal) matches the Signal corridor blocks and lines up with
    `CorridorNarrowStowage` (the storage corridor). It is reserved for corridor passages, and for secure rooms
    without a better security door.
  - **Studio apartments:** narrow door + storage corridor + `LargeBlockInsetBed` (DecorativeBlocks3). Never the
    narrow door or corridor blocks in larger homes.
  - The candidates, large grid:

    | DLC | Doors |
    |---|---|
    | CoreSystems | `LargeBlockCentredDoor`, `…Glass`, `LargeBlockHalfCentredDoor`, `…Glass` (1x1) |
    | Economy2 | `LargeBlockAngledDoorA`, `B` (1x1) |
    | Fieldwork | `LargeBlockLabDoor`, `Inv` (1x1); `CorridorRoundDoor`, `Inv` (2x1, with the round corridors) |
    | Frostbite | `LargeBlockOffsetDoor` (1x1); `LargeBlockGate` (5x2) |
    | Signal | `LargeBlockNarrowDoor`, `Half` (1x1) |
    | Warfare 2 | `SlidingHatchDoor`, `Half` (2x1) |
    | Contact | `LargeBlockEvenWideDoor` (4x1, even: only where an opening is even); `LargeBlockSmallGate` (2x2, rejected for the arms) |

  - **Decided (cards, 2026-11-10, after the contact sheet):**

    | Rooms | Door |
    |---|---|
    | Medical and science (clinic) | Fieldwork lab door |
    | Farm | CoreSystems centred glass |
    | Industrial (refinery hall, power, batteries, workshop, life support, cargo bay and vault, hangar crew) | A wide gate where it fits (the Frostbite 5x2), the Frostbite offset door elsewhere |
    | Shops (store, restaurant) | Economy angled doors, with angled armour (2:1 slope bases) either side to match |
    | Offices (lounge, city office, customs) | CoreSystems centred glass |
    | Secure (security office, bridge, comms) | CoreSystems centred, the narrow door where it opens onto a corridor passage |
    | Homes | Studio: the narrow door; apartment and family home: centred; luxury: centred glass |
    | Docking arms | Unchanged: centred at 1:8, the 5x2 gate at 1:4 (the arms aren't corridor blocks) |
- **Work:** a key table, `generator/variants.py`: base-game key to DLC key, with the reason when a spot rules it out.
- Every placer looks keys up there.
- The survey gains a **DLC audit**: placed base-game blocks that have a DLC variant, so nothing slips back.

## 2. The palette on non-armour blocks

- **Today:** every non-armour block keeps the game's default mask (`(0, -0.8, 0.4)`). Only floors, walls, the
  warehouse floor paint and the lintels are painted.
- **Palette roles, per zone (`palette.default` and `palette.sections`):**
  - `fixture`: a darker shade of the zone's wall, with its skin;
  - `door`: the zone's accent, KDY red by default;
  - exits stay red, and lights keep their light colours.
- **Work:** a palette pass at the end of `interior.fill`. Every non-armour block placed without a colour takes its
  zone's role. The dock, hangar and warehouse placers go through the same pass.
- **Exempt:**
  - windows (glass keeps the default);
  - LCD faces;
  - blocks given an explicit colour (logos, signs, lintels).

## 3. Production: levels as tall as their machines, nothing in floors or walls

- **The lower section:** pitch 6 today, refinery halls only, with 2 refineries and 2 small containers each.
  - Its deck pitch becomes "as tall as the tallest machine plus clearance".
  - The Industrial Refinery is 4 tall; upgrade modules sit on its sides or top.
- **The rule, for every placer:** no functional block's cells in a floor row, a wall cell or between decks.
  - A validation in the survey reports any that are.
- **Assemblers:** they move to the production levels as Industrial Assemblers, beside the refineries. The workshops
  in the drum keep a small one, or a desk only, because they lose their containers (item 4).

## 4. Storage only in the drum

- **Remove:** the 96 small containers in the lower section, and the refinery hall's 2 containers.
- **Cargo containers live only in the drum:** small, large, industrial and bulk.
- **Cargo terminals and other conveyor-networked blocks may sit anywhere** for access.
- **Weapon racks:** only in security work areas.
  - The security office's share drops: today it's 0.1 of the drum's rooms and 0.3 on level 47.
  - Racks are capped per office.

## 5. The drum's storage: bulk containers in the mix

- **Bulk containers:** add `LargeBlockBulkContainerA`, `B` and `C` (Economy2, 6x3x3) to the warehouse yard's keys.
  - They're two large containers side by side, with their conveyor ports in different places.
  - The yard's clusters choose poses so the ports of neighbouring containers meet. That uses each variant's port
    positions from its definition; the ports aren't the same across A, B and C.
- **The cargo vault** (drum rooms, filled solid with small containers today: 702 of the drum's cargo blocks
  buried) becomes large, industrial and bulk containers with an aisle to every container's face.
- **1:4:** large containers in the drum's corners, even if only one fits without crowding the shelves.

## 6. No beams on the warehouse ceiling

- Drop the gantries (`LargeGridBeamBlock` rows, `gantries.every`): the knob goes to 0 and the template's notes are
  updated.
- The lights that hung from the gantries move to the ceiling.

## 7. Buttons against walls

- **The cause:** `ButtonPanelLarge`'s console is on its model's Forward face (`z -1.25..-0.9`). The pods faced it
  into the aisle, so it stood in the chamber's walkway.
- **The general rule:** a wall-mounted block's back is read from its mesh, and it's posed with that side against the
  nearest wall.
  - It never blocks a walking line. The chamber and the room keep a clear line from door to door.
  - This covers button panels, LCDs, sensors and wall lights.
- `fitout.wall_backed` already does this for blocks that mount on Forward; it's widened to read the mesh.

## 8. Upgrade modules on the refineries and assemblers

- **The modules:** Speed, Yield and Power Efficiency, each 1x1x2.
- **Where they go:** on each machine's upgrade mount points, read from the definition. A wall cell is never replaced.
  - A machine is placed with room for its modules (the production levels are sized for it).
  - Otherwise the module is skipped, with a warning.
- **The mix per machine:** a refinery gets Yield, Speed and Power Efficiency; an assembler gets Speed and Power
  Efficiency.

## 9. Functional blocks reachable or visible

- **The audit:** the survey adds a reachability check. It flood-fills the open interior from the walkable cells,
  jetpack included (any open cell reachable from a walkway). It counts functional blocks with no face on that space,
  by type and section.
- **Today:** 755 of 1,020 batteries (the neck's banks) and 702 cargo blocks (the drum vault) are buried. Small
  clusters of elevator timers and controllers are too.
- **Fixes:** racks with aisles for batteries (item E), the vault re-laid (item 5), and the elevator machinery
  clustered so that at least some blocks face an open space. The owner's exception is dense timer and controller
  packs, as long as some are visible.

## 10. The H2 tank ring under the lower section

- **1:8:** 8 columns in a ring around the spindle, below the lower section. Each column is a regular hydrogen tank
  (3x3x3) capped by an Industrial Hydrogen Tank (HeavyIndustry) at its lower end.
- **Small tanks:** small hydrogen tanks (1x2x1) between the large ones on the same layers. They're placed only
  where they bring the ring closer to a circle; the gaps aren't filled.
- **1:4:** the ring grows in rings outward and in tanks per column downward.
- **Conveyors and mounting:** the tanks join the hull's conveyor network at the lower section's floor (a
  conveyor-networked block, allowed outside the drum). They mount to the lower section's underside, so they don't
  float.
- **The hull:** the spindle's profile may need a flat ring under the lower section for the columns to hang from.

## 11. Oxygen and algae farms on the drum's top, between the arms

- **The blocks:**
  - Oxygen Farm and Algae Farm, as greebles, in the Apex Survival half versions where they fit (DLC first);
  - Lab Small Oxygen Tanks (Fieldwork) beside them.
- **Where:** on the drum's top surface on the four diagonals, between the lower docking arms.
- **Caveat:** the saucer (radius 35) overhangs the drum's top (radius about 31). The farms will be shaded from
  above and lit only from the side, so they'll produce less. They're mainly for looks, as greebles.

## 12. The tower moves; a glass dome for a green room

- **The tower:** the command tower and the administration building under it move off the axis, onto a diagonal
  about halfway to the saucer's rim (about r = 17 at 1:8), as in the drawing.
  - The hub and mast stop being part of the lathe. They become a turned shape of their own at that point.
  - The city's buildings re-lay around the new spot.
  - The hull symmetry rule doesn't cover the tower; the owner asked for it.
- **The dome:** a glass dome opposite, over a "green room", with farm plots (Farm Plot) and planters (DLC).
  - It supplements the algae farms for food, and gets lights.
- **New capability: glass on a curved surface.** A dome's cells fitted with window pieces, the pose of each from its
  mesh, like the arms' rounded windows: `WindowRound`, `BridgeWindow` pieces, Signal's `ExtendedWindowDome` at the
  crown. Support ribs are armour.
- **Air:** the green room is pressurised, with a vent.

## 13. Shelves at mixed stock levels (added 2026-11-10)

The owner: the warehouse's shelves have build stages that show different amounts of stock; randomise them so they
aren't all 100% built.

- **The stages** (`CubeBlocks_ScrapRacePack.sbc`, models checked in a contact sheet). Every `StorageShelf1/2/3`
  shows one of four models, picked by its build ratio (`MySlimBlock.CalculateCurrentModel`):

  | Build | Model | Looks like |
  |---|---|---|
  | up to 10% | `Shelf_1Construction_1` (shared) | Bare frame, no shelf boards |
  | up to 60% (50% for shelf 3) | `Shelf_1Construction_2` (shared) | Empty shelves |
  | below 100% | `Shelf_<n>Construction_3` | About half stocked, per shelf type |
  | 100% | `Shelf_<n>` | Fully stocked |

- **The game keeps it:** a blueprint's `BuildPercent` and `IntegrityPercent` go straight into the block's component
  stack on load (`MyComponentStack(def, integrity, build)`); pasting doesn't reset them. The viewer already draws
  construction stages (`appearance.py`).
- **Decisions (card):**
  - **Mix:** 40% full, 40% partly stocked, 20% empty. The bare frame is never used.
  - **Pattern:** per shelf, but fuller low. Bottom rows lean full and top rows lean empty, about 55/35/10 at the
    bottom, 40/40/20 in the middle and 25/45/30 on top, averaging the mix above.
- **The work:**
  - Both placements in `warehouse.py` (floor racks, mezzanine wall shelves) pick a stage from a hash of the cell and
    row (`_h`), so rebuilds are stable.
  - They write `BuildPercent` and `IntegrityPercent` together: 0.3 for empty and 0.8 for partly stocked (both
    inside every shelf's band); full writes neither (the default is 1).
  - The weights are knobs in `racks`/`mezzanine` (`stock`), the defaults above.
  - The survey counts shelves by stage.
- **Side effects, accepted:** a part-built shelf holds fewer components (less back when ground), has less integrity,
  and a welder or projector nearby would finish it to full stock.

## E. Engineering and the power budget (from the battery card)

- **The blocks:**
  - Repulsors (GFA Repulsorlift Engines, mod `3015328630`, `Thrust/GFA_LG_RepulsorSmall` 1x1x2, a full box).
    **Inside engineering, not on the hull** (the owner, 2026-11-10): they don't damage armour (the game makes
    flames, and flame damage, only from `thruster_flame` dummies; the repulsor's model has none).
    - **Fact check (the mod's definition, its script, the game code):** a plain thruster pushing along its Forward
      axis, so each direction needs its own set. Effectiveness 0.667 at zero planetary influence and 1.0 at full,
      the influence being the air density at the grid (`MyEntityThrustComponent`, `GetAirDensity`): 12 MN in
      space or on an airless moon, 18 MN at sea level. The mod's script cuts it to 1% past 25 m/s along its axis.
    - **Estimate (empty mass, per direction):** 1:8 (38,100 t) 2 for 0.5 m/s² in space, 4 for 1 m/s², 21 to
      hover in 1 g at sea level, 32 on an airless 1 g moon. 1:4 (277,500 t) 12, 24, 152, 227. 2.5 MW each. When the neck runs out of room, an **auxiliary engineering zone** goes in the
    lower production area: production needn't scale nearly as much as thrust and power.
  - AQD Upgradeable Gyroscopes (mod `2621169600`) in the neck's engineering.
  - At least one jump drive (Type II, CoreSystems) in the neck.
- **The power budget** (a new report, beside the survey): the load against supply.
  - Load: refineries, assemblers, modules, O2/H2 generators, vents, lights, the jump drive's charge, repulsors and
    gyros at their working rate.
  - Supply: reactors (Warfare 2 large reactors) carry the steady load. Batteries carry the peaks and the jump
    drive's charge, sized in hours of reserve.
  - The battery count comes from the budget, in racks with aisles. Not every battery needs an aisle face.
- **Mods to fetch:** the repulsor and gyroscope mods, downloaded without subscribing, for their definitions.

## Order of work

1. **The survey's audits:** DLC, storage by section, functional blocks in floors or walls, reachability, and the power
   budget. Every later step is then measured.
2. **The variants table and the palette pass** (items 1, 2).
3. **Storage:** drum only, bulk containers, the vault, the 1:4 corners, weapon racks, the beams, shelf stock levels
   (items 4, 5, 6, 13).
4. **Production:** level heights, industrial machines, upgrade modules, nothing in floors or walls (items 3, 8).
5. **Engineering:** repulsors, gyros and jump drive, then the power budget, then the battery racks (item E, item 9).
6. **Buttons and wall-mounted blocks** (item 7).
7. **The exterior:** the H2 ring, the drum-top farms, then the tower and the dome (items 10, 11, 12). The dome's
   glass is the largest new piece.

Each step is checked with the survey and screenshots, and nothing is built for the owner until they say build.

## Build status (2026-11-10, in progress)

The owner said "build". Done in code:
- **Items 1 and 2:**
  - `generator/variants.py`: same-pose DLC swaps applied to every grid after the fill, doors by room theme, and
    the slope beside an angled shop door matched to the door's mesh.
  - The palette pass: fixture and door shades by zone.
- **Items 4, 5, 6 and 13:**
  - Bulk containers paired in the warehouse yard, and corner containers at 1:4.
  - No ceiling beams; shelves at mixed stock levels.
  - The vault's fill keeps an aisle to every container (fitout: nothing placed loses its last free side).
  - Weapon racks: 1 an office, and security is 5% of the drum and 15% of level 47.
- **Items 3 and 8:**
  - Industrial refineries and assemblers with upgrade modules on their own mount points (fitout).
  - A machine with no room for its modules goes in without them, with a warning.
  - **The cargo vault stays small containers** in racks: its rooms are 2 cells tall, too low for 3 x 3 x 3
    containers.
- **Item E:**
  - `generator/power.py`: the budget, mass and repulsor counts.
  - Reactors, batteries and repulsors are fitted from the budget, after everything else.
  - Engineering in the neck, and an auxiliary engineering zone in the lower section.
- **Item 7:** the pods' buttons, departures LCD and room-door sensor turned so the face their model sits on goes
  against the wall.
- **Item 9:** the survey's audits (DLC, shelves by stock, storage by section, reachability).
- **Items 10 and 11:** `generator/underside.py`: the H2 ring and the engines (research/lormar-thrusters.md), and the
  drum-top farms.
- **Item 12 (the tower's move and the glass dome) is not in sketch 17.**
  - The lathe has no off-axis body, and the hub's programme and the city both assume the tower is on the axis
    (the administration building, the crossing corridors).
  - It is the next sketch's work: an off-axis turned body, an off-centre hub programme, the city laid round the
    new administration site so it still reaches the tower (the owner, 2026-11-10), and windows fitted to the
    dome's curve.
