# OFSV IV–VI design rules (branch `ofsv-iv-vi` only)

These rules belong to this branch and this worktree (`~/Projects/OFSV-IV`). **Never apply them to
another branch**, in particular `reverse-engineer-ofsv_iii` (worktree `~/Projects/OFSV-III-RE`).
Designs and design rules do not cross branches until the owner explicitly says so. Tools may be
referenced from other branches.

The owner does all in-game testing. Every change a user asks for is recorded here as a rule.

## Workflow
- **Environment:** Python with numpy is `~/Projects/space-engineers-ai-spaceship-generator/.venv/Scripts/python.exe`.
- **Builders:** `tools/build_ofsv4.py`, `tools/build_ofsv5.py` and `tools/build_ofsv6.py`, each taking `[variants] [--render] [--dry-run]`.
  - To run several builds in parallel with time limits, use `tools/run_builds.py [--dry-run] [--render] 4:abcdef 5:abcdef 6:abcdefghi`. Logs go to `build/logs/`.
- **Variants:**
  - IV and V have six each, a–f: a–c keep the established layouts, d–f take the ambitious ideas. VI has a–i.
  - Variants are regenerated in place each iteration.
  - An extreme redesign gets a new letter rather than overwriting an existing variant.
- **Checks:** each build prints its checks, and any `PROBLEM` line must be fixed before installing.
- **Install:**
  - Run `OfflineBaker check-bp "build/<name>/bp.sbc" -v` (in `~/Projects/SE-World-Tools/offline-baker/bin/Release/`).
  - Copy `bp.sbc` to `%APPDATA%\SpaceEngineers\Blueprints\local\<name>\`.
  - Delete any `bp.sbcB5` there: the game prefers that stale binary cache over the XML.
- **XML safety:** never write NumPy reprs into XML (`np.float64(...)` breaks deserialisation; `sebp` raises on it).
- **Tools:**
  - `tools/twr.py [--mult N]` reports thrust-to-weight from the built blueprints.
  - `tools/bpview.py` renders a blueprint.
  - `tools/sweep.py` does the mesh sweeps.
- **Commit history:** keep blueprints and renders in the commits so the history shows each generation.
- **DLC:** the owner has every DLC except the two newest, Prosperity and Economy2. The build report flags any block from those two.

## Rules shared by IV, V and VI
**Identity**
- The main grid carries the variant name (e.g. "OFSV VIc"), and sub-grids use it as a prefix. The tower's "Antenna Mast" broadcasts the name as HUD text at 5 km (`sebp.Blueprint.name_ship()`).

**Shape and look**
- **The III's look:** white hull, gold chamfers, a gold band along the middle of each side, gold pods.
- **Nose:** the upper nose tapers 2:1 in plan to the bridge canopy ends. No stubby noses, and no gaps at armour corners.
- **Ribs:** raised frames at fixed z stations (2, 10, 19 + AFT/2, 19 + AFT). They never cross a window or a door opening.
- **Growing the hull:** lengthen first, then widen or heighten. Added volume follows the hull's own section, with 45° chamfers and ribs, never boxy.
- **Helm:** the helm row is full width under the bridge windows.

**Interior and crew**
- **Sections:** sections are joined by corridors or ladders with doors. Open areas are allowed only for the bridge, the engineering deck and the tower.
- **Windows:** only facing space.
- **Air:** every section has a vent, and doors close automatically after 5 s.
- **Airlocks:** exterior airlocks, each on its own vent and air-tank loop (never the ship's O2 network), with inside, outside and call buttons.
- **Crew:** each crew member gets one bed, one cryo pod and one station. A station without a seat gets a desk and chair. Captain and pilot each have a station in both the front cockpit and the tower. Ask the owner before changing the roster.
- **Inset blocks** (beds, cryo rooms, lights, button panels, refill stations) are wall, floor or ceiling blocks, never hanging in room air. Interior walls count.
- **Bridge seating:** flight seats (`Cockpit/CockpitOpen`) and console modules, never enclosed cockpits inside rooms.
- **Orientation:** orient blocks by their working face, taken from the model dummies:
  - inset button panel: buttons on local Right;
  - inset light: lamp on local Backward;
  - inset bed, cryo room and refill station: face Forward;
  - desk: seat on its Forward side.
- **Farm plots** sit in an airtight room.

**Tower and sensors**
- **Tower:** it stands above the roof farms, with windows on four sides and the best view forward. Nothing (array, turret, mast or protruding thruster) may block the forward view (`view_check`).
- **Dish:** it rides an azimuth rotor and an elevation hinge (±90°), aimed by a turret controller through a camera on the head. `dish_guard` sweeps the meshes and narrows the hinge if needed.
- **Parabolic antennas** mount by their back; the stub is on local Forward.

**Front rig**
- **Drill head:** a piston carries an advanced rotor with three drills, the middle drill on the axis. The V and VI also have a hinge, 0–30°, which pivots only while boring.
- **Mag plates:** 1×1×1 `LargeBlockSmallMagneticPlate`s on pistons, never landing gear.
  - Retracted, they are the front-most parts of the ship.
  - Extended, they reach just past the drill tips.
  - Nothing outside the drill bore passes the retracted plates (`drill_guard`).
- **Piston geometry:** a large piston base is 1×3×1, its retracted top rides in the front cell, and it extends 10 m (4 cells).
- **Dig order:** plates out, lock, retract while drilling, then drill piston out. Timers and event controllers only, slow piston speeds.

**Life support, power, gravity**
- **Farms:**
  - O2 farms keep the whole crew at equilibrium; algae (via Kelp Crisp) is half the diet and farm plots the other half.
  - Size for full sun plus 25%. Farms go anywhere with sky.
  - Game data: a person breathes 0.0378 L/s; an O2 farm makes 0.03 L/s; food decays 0.0372 points/s; an algae farm makes 1 algae per 180 s; Kelp Crisp is 4 algae for 8 points.
- **Power:**
  - Solar covers idle plus 25%, and batteries cover full demand.
  - Reactors and H2 engines start off.
  - Event controllers: any battery ≤20% turns the reactors on, all ≥95% turns them off; uranium low turns the H2 engines on.
- **Gravity:** 0.5 g throughout from two or more overlapping generators, each weakened so the overlap totals 0.5 g. The hull pair also covers the tower; no separate tower generators.
- **Redundancy:** extra gyroscopes, generators and so on.
- **Clutter:** engineering-deck corners get gyros, small containers, crates and barrels (`outfit.fill_nooks`), never blocking walkways.

**Thrust** (`tools/propulsion.py`)
- **Design load:** an x3-inventory world with the ship 10% full. At that mass each ship meets:

| Direction | Target | Thrusters |
|---|---|---|
| Lift | 0.5 g | hydrogen only |
| Down, left, right | 0.3 g each | small thrusters; ions count |
| Main | 1 g | large H2 |
| Reverse | 0.5 g | large H2 |

- **Ions:** at least one ion per three hydrogen thrusters on every vector.
- **Large thrusters:** fore and aft only, in octagonal nacelles like the reverse pods. Never on up, down, left or right, even on modules.
- **Rear engine group:** may reshape per variant, or disperse into rear modules.
- **Small thrusters:** placed after the farms, in mirrored pairs balanced about the centre of mass.
  - Each is backed by solid hull, or by a junction on an open deck.
  - Each is routed onto the conveyor network as it is placed.
  - Exhaust stays clear of windows, pad airspace, hangar approaches, H2 tanks, other exhausts and the tower's sightline.

**Construction**
- **Attachment:** nothing may be barely attached; every block touches the grid. Solar wings need structure along their edge.
- **Catwalks:** proper pieces (straight, corner, T, crossing, end) chosen from their neighbours (`catwalks()` / `railed()`).
- **Refineries:** the industrial refinery stands upright, open side to a walkway, its platform at walkway level. The vanilla refinery may lie flat.
- **H2 tanks:** industrial tanks mount by their bottom port.
- **Conveyors:** never routed through rooms, engineering aisles or airlock gas loops.

## IV (6 crew: captain, pilot, rig operator, survey officer, engineer, medic/steward)
- **Hull:** compact, lengthened 12 cells ahead of the engines, with the tanks, containers and refineries inside.
- **Engines:** four main engines and two reverse pods meet the thrust targets, so the IV adds only small thrusters and ions.

## V (7 crew: adds a cargo/refinery tech)
- **Hull:** lengthened 14 cells.
- **Industry outside:** H2 tanks, large containers and refineries sit outside the pressure hull. The modules are a keel under the belly, outrigger pods (open, or with pressurised cabins), or both, linked by catwalk gangways and windowed corridors.
- **Tank safety:** every large H2 tank sits beyond its 19 m full-tank blast radius from all crew cells. Hull armour inside that radius is heavy.
- **Thrust:** a second reverse nacelle under each reverse pod. Heavier variants add one or two stacked main nacelle pairs on the stern flanks.

## VI (8 crew: adds a second pilot at the Hangar Control desk)
- **Hangars inside the hull:** main-ship hangars are part of the hull, never bolted on (no dorsal tunnel, no sponsons). The hull widens, rises or deepens with its own section, and what the hangar displaces moves elsewhere. Hangars needn't span the ship's length.
- **Capacity:** main hangars have two parking bays and pod hangars one. Bays may be large; doors and openings are only one ship wide, and doors sit between ribs. The design envelope is 3.4 × 2.4 × 7.0 cells with 0.7-cell gaps.
- **Openings:** fully open, or hangar doors only, never mixed. Hangar doors are single-row and 3 cells tall; the panels fold toward the door's Up, so doors are never stacked.
- **Access:** hangars are unpressurised and reached through an airlock.
- **Connectors:** each bay has `LargeBlockInsetConnectorSmall` connectors on pistons from two directions. (`ConnectorSmall` is a small-grid block.)
- **Fittings:** corner crates and barrels, lights and a camera in each hangar.
- **Pod hangars:** allowed, chamfered and ribbed like the pod cabins.
- **Landing pads:** a fixed small-ship connector and catwalk guardrails. Pads away from the roof connect to an airlock by catwalk.
- **Rear engines:** VIb widens the stern for its engines. VIi moves every main engine into stacked stern-flank nacelles.

## Still open
- **Hydrogen tanks:** capacity not yet resized for the extra thrusters.
- **Pod-pad ladders:** which way they face, to confirm in game.
- **VIf:** the step at the hangar-pod doorway, to confirm in game.
- **Armoured window:** the owner will name the "armored window that opens and closes" block for the tower walkways.
