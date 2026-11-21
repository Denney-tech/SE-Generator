# Describing a ship's layout: terms from ships, buildings and vehicles

Written 2026-10-09 for the analysis's layout and the generator, from the owner's description of the OFSV IIIc 2
(their in-progress III variant). The terms come from standard naval architecture, architectural and vehicle usage,
as I know them; they weren't looked up for this note, so treat the definitions as working ones.

## The owner's description of the IIIc 2 (2026-10-09)
"There is a catwalk that spans the production/engineering section from the inner airlock door to another door
that connects to what I would call the crew deck. The crew deck includes the quarters, bathroom, galley, farm and
bridge on the top level. The maintenance deck is below that where the irrigation, gyros, and small cargo area is.
The maintenance deck has another door that connects back out to the production/engineering section."
Terms used loosely, of the finished ship.

## What real practice calls these things

### Ships (naval architecture)
| Term | Meaning | In SE terms |
|---|---|---|
| fore / aft, forward / after | towards the bow / the stern | along the design's forward |
| amidships | the middle of the length | |
| port / starboard, centreline | left / right looking forward; the middle plane | the left-right mirror plane |
| frame, station | numbered positions along the length (frames from the bow) | our stations along forward |
| deck | a full horizontal level people stand on, running much of the length | a walk level with a floor |
| platform, flat | a partial deck: a level over part of a space only | a level in one section only |
| tween deck | a deck between the main deck and the hold | |
| weather deck | the uppermost deck open to the weather | an exterior deck on top |
| superstructure, deckhouse | structure built up above the main deck (bridge, accommodation) | |
| bulkhead | a wall across the hull (transverse) or along it (longitudinal) | the walls that part sections |
| compartment (watertight) | a volume closed by bulkheads and decks | an air room (sealed volume) |
| main vertical zone | a length of the ship bounded by fire-rated transverse bulkheads, all decks included | a section |
| space | a named area by use: machinery space, accommodation space, cargo space | |
| machinery space, engine room | where propulsion and plant stand; often tall, with gratings and catwalks | |
| catwalk, gangway, grating | a narrow walkway, often over or along a tall space | a gallery |
| ladder, companionway, trunk | a stair or ladder between decks; a vertical shaft | |
| accommodation | crew quarters, mess, galley, heads (bathrooms), wardroom | the crew deck's zones |
| bridge, wheelhouse | the command station | |
| fantail, stern platform | a working platform at the stern | the IIIc 2's aft exterior deck |
| keel, bilge | the bottom structure; the lowest inside space | |
| general arrangement (GA) | the drawing set: a profile (side view), a plan a deck, cross-sections | what the analysis should produce |

### Buildings (architecture)
| Term | Meaning |
|---|---|
| floor, storey | a level of a building |
| mezzanine | an intermediate floor open to the space below it, often over part of it |
| split level | levels offset by part of a storey, joined by a few steps |
| double-height space, atrium | a space two storeys or more tall |
| gallery | a walkway or balcony along or across a tall space |
| wing | a part of a building off the main body, usually by use |
| core | the shared vertical services: stairs, lifts, risers |
| plant room, mechanical room | where building services stand |
| service floor, interstitial floor | a level given to services between occupied floors (low, for maintenance) |
| zoning | parts of a plan given to uses (public, private, service) |

### Vehicles
| Term | Meaning |
|---|---|
| compartment, bay | a part of the body by use: crew compartment, cargo bay, engine bay |
| cab, cockpit | the driver's or pilot's station |
| deck (buses, aircraft) | the levels of a double-decker; the flight deck of an aircraft |

## The IIIc 2 in those terms (as the walk shows it, 2026-10-09)
Stations along forward: 0 near the bow, -23 at the stern. Levels: -2.5, 0 and 2.5 m.

| Part | Stations | Levels | Owner's words | Practice |
|---|---|---|---|---|
| crew section | -2 to -8 (and the bridge at 0 to -1) | 2.5 m above, -2.5/0 m below, joined by a ladder | crew deck (quarters, bathroom, galley, farm, bridge on the top level); maintenance deck below (irrigation, gyros, small cargo) | an accommodation section of two decks: an accommodation deck over a service (interstitial) deck |
| production / engineering section | -8 to -17 | a floor at -2.5 m, a catwalk at 2.5 m above it, not joined | the production/engineering section, spanned by a catwalk | a machinery space: a double-height space with a gallery (catwalk) across it |
| stern | -18 to -23 | 2.5 m | (airlock, then outside) | the airlock and a stern platform (fantail) |
| doors | the catwalk's ends; the maintenance deck to the machinery floor | | inner airlock door; door to the crew deck; door back out | bulkhead doors between sections |

Measured: walking without opening a door, the walk falls into a crew space of 48 cells over stations -2 to -8 on
three levels (ladder-joined), a machinery floor of 43 cells (stations -8 to -17 at -2.5 m), a catwalk of 33 cells
(stations -10 to -17 at 2.5 m) and the stern platform of 11 cells. Blocks along the length agree: beds, farms,
the galley, the bathroom forward; refineries, assemblers and the reactors aft; the catwalk blocks over the
production floor.

## What the analysis should say, and how (the proposal this note leads to)
The analysis has had one word for every walkable level (deck) and one for every air volume (room). Real practice
splits those further, and the owner's description uses the split:

1. **Space:** the walk's cells reachable without opening a door (stairs and ladders included). A space can be on
   one level or several; it's what a person can roam. Rooms (air volumes) stay; a space can cross rooms that
   aren't sealed apart, and a room can hold several spaces (a floor and the catwalk over it).
2. **Section:** a length of the hull, bounded by transverse bulkheads with doors, all its levels together (the
   naval main vertical zone; a building's wing). Sections are found from the spaces: spaces that share most of
   their length are one section; a small space joins the section its door opens into.
3. **Decks within a section,** not across the whole ship: each section has its own levels (the crew section has
   two decks; the machinery section has a floor and a gallery).
4. **Gallery (catwalk):** an upper level in a section that stands over a lower space, isn't joined to it, and is
   narrow (a walkway): a mezzanine or catwalk over a tall space.
5. **Names by role,** from what stands there:
   - sections: crew (accommodation), machinery (production, engineering, power), command (the bridge), cargo,
     hangar, stern or exterior;
   - decks: crew deck (quarters, galley, heads, farms, the bridge), maintenance deck (service: irrigation,
     gyros, air, small cargo, conveyors), machinery floor, gallery, weather deck (open on top).
   The owner's names stay theirs to correct: a correction names a section or a deck.
6. **Numbering:** decks numbered from the bottom in each section, with the ship's deck levels shared (deck 2 of
   the crew section is at the same height as the machinery section's gallery: the same level).

## What it means for generation
- **Stretch by section:** a stretch lengthens a section (the crew section, the machinery space), cutting at its
  bulkheads rather than at a station chosen by the hull alone.
- **Zones by deck role:** layout rules as "accommodation on the crew deck, services on the maintenance deck,
  machinery in the machinery space" rather than deck numbers; a new zone goes to the deck whose role fits.
- **Growing a level:** the owner's point that a lower level grown big enough becomes a deck of its own (the III's
  variants with an expanded lower level are two decks) fits sections: a section's level becomes a deck when its
  space covers most of the section's length.
- **The panel's words:** "Add zone on the maintenance deck of the crew section", "stretch the machinery space by
  4", not stations and levels.

## Circulation (the owner, 2026-10-09)
The owner asked for the collective term for hallways, stairwells, stairs and elevators: the connecting areas
between rooms. Architecture calls it **circulation** (circulation space, circulation areas):
- **horizontal circulation:** corridors, hallways, lobbies, landings, galleries, catwalks;
- **vertical circulation:** stairs, stairwells, ladders, ramps, elevators, lift shafts; a building stacks them in a
  **core**.

Ships name the same parts: **passageway** (a corridor), **ladder** or **companionway** (stairs; aboard, steep stairs
are still ladders), **trunk** (a vertical shaft for a ladder or a lift), **flat** or **lobby** (where passageways and
ladders meet), **access route** and **escape route** (circulation as a way in or out). Near terms that are narrower:
**means of egress** (building codes: the routes out to an exit) and **common areas** (shared spaces generally, the
lounge and galley included).

**The owner's definition for the analysis:** circulation is the navigable part of a grid, inside and out. It covers
every walkable area, each tagged precisely (vertical or horizontal; passageway, hallway, corridor; ladder,
companionway, trunk; routes). It includes the routes to doors reached only through a room (an airlock's exit from
the interior circulation). Circulation overlaps the other readings. The other readings then focus on what makes
them their own, not claiming circulation unless it really is part of them; a reading that overlaps circulation can
shape the walkable area. Circulation defines the layout's structure and helps the top-level classification of
the grid.

**Built tags** (`analyze/passes/circulation.py`), one a walked cell:

| Tag | Axis | What it is |
|---|---|---|
| ladder | vertical | on a ladder or in its column |
| trunk | vertical | a ladder in a shaft walled in on every side |
| stairs | vertical | stairs or a ramp (a companionway between decks) |
| gallery | horizontal | a gallery level: a catwalk over a tall space |
| exterior walkway | horizontal | outside the hull's envelope: a weather deck, walkways round the top |
| corridor | horizontal | in a circulation room (hall, passage) and no more than 2 cells across: a passageway |
| hall | horizontal | in a circulation room and wider: a hub, a lobby |
| route | horizontal | in a room of another use, on a way between its doors |
| walkway | horizontal | inside the hull but in no room: open-frame decks, an unsealed hangar's floor |
| maintenance access | (by the run) | air ducts a character crawls through: the only way to the rooms behind them (the towship's cargo rooms) |
| doorway | (either) | a door's own cell |
| room floor | (not circulation) | walkable in a room of another use, off its routes: where you go to use the room; also a use's part of a hall (an open galley), off the hall's ways between its doors |

**Block names: corridor blocks and passage blocks** (the owner, 2026-11-21: "Not passage, corridor blocks were what
I meant"). In the owner's words a **corridor block** is the square one-cell corridor set from the Signal pack
(`CubeBlock/Corridor`, `CorridorCorner`, `CorridorT`, `CorridorX`, walled on four sides, open at its ends).
**Passage blocks** are the game's `Passage` and the Warfare 1 `Passage 3` family. The round corridor pieces are
Fieldwork's (`CorridorRound*`). "Square passage blocks" in a request means the corridor blocks.

## Names for what each reading covers (the owner asked whether "zone" still fits; proposal, 2026-10-09)
"Zone" has covered three different things. Architecture and ship practice give each a name of its own:

| What the analysis finds | Called so far | Proposed | From |
|---|---|---|---|
| a sealed air volume | room | **compartment** | naval: a volume closed by bulkheads and decks |
| a bounded area of one purpose | room (its label) | **room** | architecture |
| what an area is used for: quarters, engineering, galley | zone | **use** (a use area) | architecture's programme, codes' occupancy |
| the parts serving one purpose wherever they stand: an airlock and its timers and tank | scheme zone | **system** | buildings' MEP and life-safety systems; ship systems |
| the walkable network | hall, passage, walk | **circulation** | architecture |
| the walk between doors | space | **space** | naval spaces |
| a length of the hull with all its levels | section | **section** | the main vertical zone; a building's wing |
| the levels | deck, gallery | **deck, gallery, platform** | naval and architectural |
| all of one use or system | group | **group** | |

With this, the readings stack: the **envelope** holds **sections**; sections hold **decks** and **galleries**;
**circulation** runs through them; **compartments** close air; **rooms** and **uses** say what areas are for;
**systems** cross them.

**Decided (the owner, 2026-10-09: "Lets retire zone and continue"):** "zone" is retired.
- On screen and in the text report: what each room is used as is its **use**, and the plan's list is **Uses,
  systems, circulation and banks**, each row typed (use, system, circulation, bank; groups gather one kind).
- **Rooms and compartments apart** (the owner, 2026-10-09, the Gallant's hangar and lift room behind a Gate): a
  compartment is an air volume; a room is a compartment, or a part of one people can't walk out of to the rest (the
  air leaks round a door through a block nobody passes). The Analysis tab lists rooms ("Room 17: hangar"); a room
  sharing its compartment says so.
- In the plan's data each area carries `type`: `use` (the old chain's labelled areas: a room's uses, machinery
  outside rooms, sub-grids, craft spaces), `system` (a scheme's areas such as an airlock with its works and
  controls, `<kind> controls`, automation) or `circulation`.
- Kept for now: the code's names (`zones`, `level: "zone"`, `#zone-table`, `data/zone_schemes.json`, the URL's
  `zones=`), so saved views, links and settings keep working; they follow gradually. The generator's own "Add
  room" (a compartment of a use, bolted on or cut into the hull) is the same request as before.
