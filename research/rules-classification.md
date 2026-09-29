# Rules from both branches, by how widely they apply

This sorts every design rule from the III branch (`research/from-ofsv-iii/design-rules.md`, the III's
`CLAUDE.md`) and the IV–VI branch (`research/from-ofsv-iv-vi/design-rules.md`) by how widely it
applies. The new generator applies them to space stations, space ships, ground bases and wheeled
vehicles, on large and small grids, of every class and category.

**Levels**
- **Universal:** true of any buildable grid. The generator's engine enforces these for every design.
- **Class:** true of a category (ship, station, base, rover) or a size class. Class definitions
  switch them on.
- **Style knob:** a choice a designer makes. It becomes a knob with a range and a default. A style
  profile (hand-set, or read from a blueprint) sets these.
- **III-specific:** true of the OFSV III (and its series) only. It becomes data in the III's
  profile or anchors, never engine code.

The two branches mostly disagree at the style level (octagonal and ribbed vs chamfered and
toothy), which is exactly where knobs belong. Splicing them as code is what went wrong. As
profiles they sit side by side.

## Universal (engine)

| Rule | Source | Notes |
|---|---|---|
| Blocks orient by their working face, from the model's interaction detectors (then mount points) | III, IV | `orientation.py`, `interior.access_dirs` |
| Inset blocks act as walls: room faces toward the room, backs as wall; never floor facing up | III, IV | Placement roles in the catalogue |
| Interior walls serve as wall, floor and ceiling; decorative ones align with their transition pieces | III | |
| Aligned sets: pieces of one style line up (face to face, or end to end like conveyors) | III | Use the game's BlockVariantGroups (143 groups) rather than name matching |
| Corridors are walkable tunnels connecting distinct points, never filler; neighbours share one style | III | The stowage exception belongs to the hallway zone |
| The pathing network: every walkway, corridor, stair, landing, ladder and door is reachable, as one network | III | Walk model: 1.0 m × 1.8 m character, lanes in passages |
| Every room has a floor; stairs are never obstructed; doors pass along their axis | III | |
| Dead space inside a hull is reachable or deliberately filled (by zone); never silently sealed | III | Machinery may move into unreachable pockets |
| Rooms that should hold air are airtight (the game's own gas rules, doors closed) | III, IV | `sebp.leaks` |
| Hull armour is never dead space; full cubes in the hull are attachment points and seals | III | |
| Nothing is barely attached; every block touches the grid | IV | |
| The conveyor network connects every user; routes stay inside the hull; no light pieces in armour | III, IV | `routing.py`, `conveyors.py` |
| Thruster flames stay clear (of blocks, windows, rooms, exhausts) | III, IV | `growth.thruster_fits`, IV exhaust rules |
| Mirror symmetry is exact where the design is symmetric (true mirrors, with the game's mirror table) | III | `symmetry.py`; the corpus: 0.85–0.98 is typical |
| Mixed grid sizes join only through rotors or hinges with the opposite head; never pistons | III | |
| DLC availability filter; excluded block families by category (e.g. no Prototech) | III, IV | Per-user setting, not a design rule |
| Blueprint validity: the game's deserializer loads it (check-bp); no NumPy reprs in XML | III, IV | OfflineBaker `check-bp` |
| Tips point only along the ship's length | III | Engine support; whether a design uses tips is a knob |

## Class (category and size)

| Rule | Classes | Notes |
|---|---|---|
| Thrust-to-weight targets per direction (at a stated load and inventory multiplier) | Ships; rovers use wheels, stations none | III: the III's ratios; IV: 1 g main, 0.5 lift and reverse, 0.3 sides |
| Power: batteries for peak, reactors or engines as rechargers off by default, solar as a bonus | Ships, bases | Ratios are knobs; the structure is class-level |
| Life support: O2 farms and food for the crew, farms need sky, plots in airtight rooms | Crewed ships, bases | IV game data: 0.0378 L/s per person, 0.03 L/s per O2 farm |
| Crew roster: a bed, cryo, station and seat per crew member | Crewed classes | IV |
| Airlocks, gravity coverage over the pathing network | Crewed classes | III: the field reaches the stern gangway; IV: 0.5 g overlap |
| A helm facing forward with a view; the nose stays the nose | Ships, rovers | III |
| Landing gear or magnetic plates; wheels with suspension sub-grids | Ships; rovers | |
| Hangars inside the hull, one-ship-wide doors, reached through an airlock | Carriers | IV VI |
| Large hydrogen tanks beyond their blast radius from crew cells | Ships with large H2 tanks | IV V |
| Grounded vs spaceborne: gravity, atmospheric thrusters, voxel contact (bases) | Bases, rovers, atmospheric ships | New for this generator |

## Style knobs

| Knob | III value | IV–VI value | Corpus range |
|---|---|---|---|
| Palette: primary, accent, trim, glass; which colour is the respawn mask | white primary, gold accent (the mask colour) | same, plus a gold side band | 2–6 dominant colours; primary 40–70 %, accent 10–40 % |
| Armour shape mix: cubes, 1:1, 2:1, tips, panels, round | 28 % cube, 19 % 1:1, 20 % 2:1, 32 % tips | octagonal, ribbed | cube 20–70 %, tips and 2:1 10–50 % |
| Heavy armour share | 0 | heavy near H2 tanks | 0 to 1 |
| Hull section: box with 45° chamfers; octagon; round | chamfered box, flat top and bottom | octagonal | |
| Transitions: 2:1 along the length (both halves); 45° elsewhere; toothy tips (III, bay seams, row ends) | yes | 2:1 nose taper | |
| Ribs at stations | none | yes | |
| Growth order: lengthen first, then widen; longer than wide | yes | lengthen, widen, heighten | |
| Window zones: civilian, armoured, bridge; windows in angled roof armour, per room | bridge windows in the roof chamfer | windows facing space only, tower on four sides | |
| Open vs sectioned interiors | sectioned, one hall | sectioned; open bridge, engineering, tower | |
| Greebles and clutter density (corner crates, barrels, lights) | keel freight, sparse | `fill_nooks` | |
| Placement bias: far from entrances (furnishing), inboard machinery | yes | | |

## III-specific (profile data and anchors)

- The lines plan (the core box, flanges, facets) and the station z coordinates.
- The bow tool rig: drill, welder and grinder pistons, magnetic plate pistons and their dig order
  (the IV–VI front rig is a different rig of the same kind: a module definition).
- The flange walls (Passage2Wall columns), the flange solar and farms.
- The layout: bridge, cryo, hall, quarters, bathroom and medbay, airlock, stern gangway, the keel
  spine, and the galley, office and suite variants.
- The III's two roof windows and its paint table.
- The variant rules (bays, the fore bay, food and oxygen, growth to the III's ratios): they are
  III-profile growth steps. In the new generator they become profile edits plus the engine's
  growth, not rules.

## The OFSV IV–VI specifics (profile data)

- Octagonal hull, ribs at fixed stations, the gold band, the command tower with four-sided
  windows, the dish on a rotor and hinge, the sensor array, pods and keel modules, the crew
  rosters of 6 to 8, the hangar designs.
- These become the IV–VI profile, with its modules (tower, dish, pods, hangars, front rig) as
  module definitions.
