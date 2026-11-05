# Action VI transport: a design brief for the SE Generator

Revised on 2026-11-05. The first version was refined from the Google AI plan (`Action-VI-Freighter-design-plan.md`,
left unchanged). This version follows **the deckplan**, which the owner put first.

**Sources, in order of weight:**
1. **The deckplan**: Frank V. Bonura and Ross Hedvicek, "Action VI Transport", http://deckplans.00sf.com/CEC/Action6.html.
   - Its exterior views and 9 deck plans are kept in this session's scratchpad (not committed).
   - Only decks 1 and 2 are written up; decks 3 to 9 are drawn but unlabelled ("still under construction"). **The
     readings of decks 3 to 9 below are mine**, from the drawings.
2. **The deckplan's own sources**, in its order:
   - the Rebel Alliance Sourcebook (2nd ed.) p. 136, side view by Rob Caswell;
   - the Thrawn Trilogy Sourcebook p. 213;
   - the Essential Guide to Vehicles and Vessels pp. 190–191;
   - the Pirates & Privateers stats, p. 69;
   - Zahn's Thrawn trilogy and its Dark Horse comics.
3. **Wookieepedia:** not readable from here (HTTP 402). Its figures count only where they add to or fill gaps in
   the deckplan.
4. **The Google AI plan:** only where nothing above speaks.

It pairs with `Lormar-Refinery-Station-generator-brief.md`: the Action VI docks at the Lormar, and is built first.

## 1. The ship (deckplan)

| | Deckplan | Cells (2.5 m) |
|---|---|---|
| Length | 125 m | 50 |
| Beam | about 17–18 m main hull, about 20–21 m over the landing gear housings (my measure from the drawings) | 7 (8 over the housings) |
| Height | about 31–32 m to the keel, about 34 m on its gear (my measure) | 13 |
| Crew | **10** (not the Google plan's 20) | |
| Passengers | not given. The Google plan's 5 are kept as optional berths | |
| Cargo | 90,000 metric tons; consumables 3 months | |
| Hyperdrive | ×3; no nav computer | |
| Armament | none. Talon Karrde's ship carries a "force cylinder" (Zahn), a cargo tractor field | |

## 2. The way in (decided 2026-11-05)

**A sketched shell.** The owner or a session sketches the hull's outline as the source (`envelope.section`
"from source"). The generator fills in the rooms, systems and skin. This needs room generation inside a given hull
(Phase 3, step 3, not built yet). The CR90 (§7) is a scale and style reference, not a source to vary.

## 3. The design

| Knob | Value | Note |
|---|---|---|
| `design.class` | `ship` | |
| `design.sub_class` | `freighter` | 335–9,378 blocks and a crew of 2–8 in `classes.json`. A crew of 10 is just above that; accept the review note. |
| `design.roles` | `{trade: 1, transport: 0.15}` | Unarmed; the passengers are a small transport share. |
| `design.grid` | `Large` | |
| `envelope.length` | 50 | |
| `envelope.width`, `envelope.height` | 7 (8), 13 | From the sketched shell. |
| `envelope.symmetry` | ≥ 0.95, port to starboard | |

## 4. Sections and decks (bow to stern)

The deckplan has **9 decks over about 32 m** (about 3.5 m apart). The game needs a walking cell and usually a floor
cell per deck, so **13 cells hold about 6 game levels**, and the shell merges decks. Decks 3 to 5 are already one
tall cargo hold in the drawings, so that's where most of the merging happens.

| Section | From the deckplan | Uses (generator) |
|---|---|---|
| **Bow** | **Deck 2:** the bow sensor dome (hanging under the nose), then the **reactor room**. A large oval chamber with the reactor on dampers, a 1 m crawlspace, little gravity. It rises into deck 3. | sensor bay (camera, antenna); **engineering** (the reactor) |
| **Fore block** (under the dorsal domes) | **Deck 2:** forward repulsor room; the forward turbolift. **Deck 6:** engineering (machines and racks), a refresher. **Deck 7:** crew berthing (cabins round a lounge with the turbolift), and a mess with tables. **Deck 8:** refreshers, and a **conference room with a round table of 10 seats under the large dorsal dome**. | engineering; **quarters**; galley; bathroom; a lounge or office (the conference room: crew of 10, 10 seats) |
| **Waist** (the "handle" and the ribs) | **Deck 8:** the **handle**, a corridor about 36 m long joining the fore and aft blocks along the top, with a lift or stair section in it. **Decks 3–5:** the **cargo hold** runs through the whole waist; on deck 5 its walls show the ribs. **Deck 2:** the **force cylinder airlock** (port and starboard cargo doors) and the **cargo lift room**. | hall (the handle: circulation); **cargo hold**; **airlock** (a system) |
| **Aft block** | **Deck 2:** aft repulsor compartment (two decks high). **Decks 3–5:** the hold's aft end; the aft turbolift. **Decks 6 and 8:** machinery (racks and plant). **Deck 7:** a **galley and mess** (kitchen counters, tables) and work stations. **Deck 9 (the top):** **the bridge**: consoles round the turbolift, on top of the aft block, not at the bow as the Google plan has it. | **bridge**; galley; engineering |
| **Stern** | **Decks 4–7:** the **4 main engines**, two to a side, stacked in pairs. | thrust bank (or 4 banks, one an engine) |
| **Bilge** | **Deck 1:** the landing gear and ballast fuel tanks, in a forward and an aft compartment. The cargo lift reaches the ground from here (40 t). | the landing gear and lift modules (§6) |

**Vertical circulation:** two turbolifts (forward, aft) and the central **cargo lift**, a lift with a platform.
The analysis recognises lifts but can't generate them yet. Ladders and stairs serve in their place until then.

## 5. Uses (rooms): the crew of 10

**Berthing** follows the owner's scheme, scaled to the deckplan's crew of 10 (research: `research/berthing.md`):
- **Captain:** a private cabin (bed, desk, storage).
- **Two officers:** one shared cabin, a bed each.
- **Seven crew:** hot bunking on 2 watches, **4 beds** (decided 2026-11-05).
- **Passengers (optional):** 5 cryo pods (`CryoChamber/LargeBlockCryoChamber`) in a berth of their own.

That's 7 beds for 10 crew.

**Beds:**
- Inset beds (`CryoChamber/LargeBlockInsetBed`) are the bed and the storage in one block, and serve as wall. They
  replace the Google plan's foot lockers.
- Bunks are vanilla beds (base game or DLC) stacked in a room 2 cells tall. No bunk bed mod: the owner turned down
  the only up-to-date one on style (2026-11-05).

| Use | Where | Contents (block keys) |
|---|---|---|
| **bridge** | deck 9, aft top | flight seats (`Cockpit/LargeBlockCockpitSeat`), consoles, the windows forward |
| **quarters** (captain; officers; crew) | deck 7, fore block | as above |
| **office or lounge** (the conference room) | deck 8, under the large dorsal dome | a round table, 10 seats, the dome as windows |
| **galley** (mess) | deck 7, aft block; a second mess fore | kitchen (`Kitchen/LargeBlockKitchen`), tables, food dispenser |
| **bathroom** (refreshers) | deck 8 fore, deck 6 | `Cockpit/LargeBlockBathroom`, toilet, shower |
| **hall** (the handle) | deck 8 | the walkway joining fore and aft, 1 wide |
| **airlock**: crew | to be placed (the deckplan's crew access is by the turbolifts and the lift from the ground) | doors, vent, sensor (`networks.airlock`) |
| **airlock**: cargo (the force cylinder) | deck 2, port and starboard | large doors; see the mods (§7) |
| **cargo hold** | decks 3–5, the waist | §8 |
| **engineering** | bow (reactor), decks 6 and 8 | §6 |
| **sensor bay** | the bow dome, deck 2 | cameras, antenna |

## 6. Systems

- **Power:** the reactor sits **in the bow** (deck 2–3). A large reactor (`Reactor/LargeBlockLargeGenerator`, or
  its Warfare 2 style as the CR90 has it), with a battery bank in the machinery spaces.
- **Main thrust:** **4 engines at the stern**, two per side, stacked. Each engine is about 15 m long and 6 m across
  in the drawings, so 6 × 3 × 3 cells or so. See §7 for the engine blocks.
- **Repulsors** for every other direction. The deckplan puts the repulsor emitters on **deck 2** (forward,
  central, aft) and the repulsor generator aft. That's the GFA repulsor mod's purpose (§7).
- **Gyros:** "sluggish rotation". The Stats tab reads the turning rate, but no target exists yet (a gap). AQD
  Upgradeable Gyroscopes give a large 3 × 3 × 3 gyro for size.
- **Jump drive:** the ×3 hyperdrive is a large jump drive (`JumpDrive/LargeJumpDrive`). GFA Jump to Lightspeed
  (`3442090596`) gives it the look, if wanted.
- **Life support:** an O2/H2 generator and an oxygen tank in the machinery spaces, and vents in the crew
  compartments. The hold isn't pressurised.
- **Gravity:** gravity generators for the crew levels. The deckplan's reactor room has almost none.
- **Shield:** the bare minimum of Defense Shields (§7).
- **Landing gear** (retractable) and the **cargo lift**: modules on sub-grids (§9).

## 7. Mods

From the CR90 (`3686217395`, enenra's, 2026-03), each checked for its date and popularity:

| Mod | Use on the Action VI | Updated, subscribers |
|---|---|---|
| `3015328630` **GFA Repulsorlift Engines** | **Yes:** every non-forward direction. `Thrust/GFA_LG_RepulsorSmall` (1 × 1 × 2); the CR90 has 28. Strong, but they stop adding speed past 25 m/s in their direction, so the ship flies nose first. They work better in gravity. | 2025-10, 16,080 |
| `3154379105` **Defense Shields** | **Yes, the bare minimum:** a controller `UpgradeModule/DSControlLarge` (1 × 1 × 1) and one emitter `UpgradeModule/EmitterLA` (1 × 1 × 2), as the CR90 has it. No modulators or enhancers. **Note:** the mod says it doesn't work with the vanilla combat system; it's built for WeaponCore weapons. It draws a lot of power; size it in game. | 2025-11, 79,501 |
| `3686225596` GFA CR90 Block Kit | **The engines?** Its `Thrust/GFA_LG_CR90_Thruster` is **5 × 3 × 10 cells** (25 m long), bigger than the Action VI's engines (about 6 × 3 × 3), and CR90-specific. The kit also has a bridge window and a radar. The author plans no more blocks. | 2026-07, 850 |
| `3437815208` AQD Airlock Connectors | **Yes:** airtight, conveyored grid-to-grid docking (`AQD_LG_AirlockConnector_Large`, 3 × 3 × 2). It suits the force cylinder airlock and docking at the Lormar. | 2025-03, 39,464 |
| `2621169600` AQD Upgradeable Gyroscopes | Optional: a large 3 × 3 × 3 gyro and gyro boosters (the CR90 uses 16 gyros and 4 boosters). | 2026-07, 43,572 |
| `1939935505` AQD Armor Expansion | Optional: 3:1, 4:1 and 5:1 slopes for the long, shallow wedges of the hull. | 2026-06, 88,501 |
| `3440043209` GFA Imperial Construction | Probably not: Imperial styling, and the Action VI is a civilian Corellian ship. | 2026-08, 5,059 |
| `3452472766` GFA Rebel Turrets | **No** (unarmed). It also needs `3234577626`, which is no longer visible on the Workshop. | |

The author's other mods that might help:
- `3680348514` **GFA Hangar Force Fields** (2026-05, 6,137): an open door that holds air. That's the deckplan's
  force cylinder airlock: outer doors open while freight comes in.
- `3442090596` GFA Jump to Lightspeed.
- `3718267440` GFA Aurebesh Emissive Letters, for signage.

**Engines (decided 2026-11-05):** the CR90 Block Kit's thruster, four of them, with the stern adapted (§10).

## 8. Cargo: bulk containers under the handle (the owner's design)

- **Where:** the containers sit in the waist under the handle, **exposed to space, with the ribs around them**.
- **The block:** `CargoContainer/LargeBlockBulkContainerA/B/C` is **6 × 3 × 3 cells** (15 × 7.5 × 7.5 m).
  - Its conveyor ports are one at each 6-cell end and **two on its underside**, at cells 2 and 5 of its length.
    The underside ports are where the network connects from below.
  - It's from the Economy2 DLC, which the owner owns (2026-11-05).
- **Fit:** the waist is about 27–33 m long (11–13 cells, my measure) and 7 cells wide.
  - **Lengthwise, two rows side by side:** 3 + 1 + 3 = 7 cells across, an exact fit with the owner's 1-cell gap
    between rows. Along the length, 2 containers with a 1-cell gap need 13 cells, which fits only if the waist is
    13. With the 2-cell gap for the access panels it's 14 cells, one too many.
  - **Crosswise, one row:** containers 6 wide across the 7-cell beam, 3 cells along the length. 3 containers with
    1-cell gaps need 11 cells, which fits. With 2-cell gaps it's 13.
  - **Crosswise, two rows stacked:** 3 + 1 + 3 = 7 cells tall, if the waist's depth allows.
  - The shell decides. The 2-cell gaps (access panel doors over the ports) fit crosswise.
- **Windows** close the gaps between the containers and the ribs wherever there's an opening, not armour.
- **The conveyor network** runs under the containers to their underside ports. From there it continues to the
  cargo airlock (deck 2) and the docking connectors.
- **Unloading:** `networks.auto_sort` on, with two one-way sorters (hold to dock, dock to hold).

## 9. Landing gear and cargo lift (modules)

- **Landing gear (deckplan):**
  - The forward gear swings **outward**: the hull is narrow and would tip onto its side.
  - The aft gear folds out **rearward**: stops the ship tipping onto its tail.
  - Both stow in the bilge (deck 1).
  - **Each leg is a sub-grid** on a hinge or rotor, with landing gear or magnetic plates on its foot, and may lock
    to the main grid when retracted (a magnetic plate or landing gear on the hull, never fused).
  - **Reference:** the Red Team Exploration Frigate's retractable gear, **with care**. The owner found that parts
    of its mechanism seemed fused to the main grid, so they didn't work; the owner will retest.
  - The generator's mixed-grid rule (rotor or hinge heads only, never pistons for mixing sizes) applies if small
    grid parts are used.
- **Cargo lift:**
  - A platform sub-grid on pistons through the hold, from deck 5 to the ground, rated at 40 t in the deckplan.
  - The analysis recognises lifts; generating one isn't built.

**The owner, 2026-11-05 (sketch 2 review):**
- **Exposed mechanisms:** the mechanical landing gear and the cargo lift may be exposed to space; they needn't be
  airtight. The cargo lift needs an **airlock** into the ship's interior.
- **Wings:** flat armour panels only, all in one plane, the flat face mounted to the rotor, so the wing is thin
  from the front and rear as in the deckplan.
- **The skin:** once rooms and functional blocks go in, armour may be replaced or covered where fitting: windows,
  connectors, greebles. Functional blocks as greebles weigh slightly more than cosmetic-only ones.
- **The bulk containers:** windows, not armour, fill the openings between the containers and the ribs.

## 10. Decisions (the owner)

Decided on 2026-11-05:
- **Engines (revised 2026-11-05):** first the CR90 thruster, then, at the owner's word, a search for a better fit.
  - Neither the deckplan nor Wookieepedia (read through the archivum.wiki mirror) names the Action VI's engines.
  - No Star Wars thruster on the Workshop is both current and the right size: NiteOwl's Imperial Thruster Pack was
    last updated in 2023 with its author's projects paused; Star Wars Engines is discontinued; Star Wars
    Repulsors dates from 2021.
  - So the owner's fallback: four **Sparks of the Future large sci-fi ion thrusters** (`LargeBlockLargeThrustSciFi`,
    3 × 2 × 4), upright and two by two inside the stern's 7-cell width, **armoured round by the hull** as the
    deckplan's engines are (the owner: grow the hull round whatever thruster is used).
  - Wookieepedia adds what the deckplan lacks: shields rated 220 SBD, an acceleration compensator. Its other
    figures (110 m, crew 8, 80,000 t) differ from the deckplan's, which keeps precedence.
- **Bulk containers:** the owner **owns Economy2** (the III's old note that it's unowned is out of date for this
  design). The bulk containers stay.
- **Watches:** 2 watches, **4 beds** for the 7 crew. Berthing comes to 1 (captain) + 2 (officers) + 4 = 7 beds,
  and 5 passenger pods.
- **Shield:** the Defense Shields minimum (controller + one emitter) stays, knowing it acts only against
  WeaponCore weapons.

- **Bunks (2026-11-05):** **vanilla beds only** (base game and DLC). The owner turned down Bunk Bed 2026 on style.
  Bunks are beds stacked in a room 2 cells tall. Inset beds (with their storage) serve where a bed stands in a
  wall.

## 11. What the generator needs (gaps)

- Room generation inside a sketched hull.
- Merging the deckplan's 9 decks into game levels (a deck-pitch rule).
- Lifts and turbolifts: generating them.
- Landing gear modules that retract and lock.
- A turning target.
- **The mount-face check.**
- Mod blocks in placement: today the catalogue reads repulsors as thrusters and the shield blocks as "unknown
  (modded)". They need roles (repulsor: non-forward thrust; shield: controller and emitter), which the
  unknown-block identification (deferred) would give.

## 12. Done means

- `SEOffline check-bp` is clean **with its mods loaded**.
- The mount-face check passes.
- Every compartment holds its air.
- The walk reaches every use from the airlocks and the lift.
- Every conveyor user is on the network, the bulk containers included.
- The landing gear retracts and locks without fusing.
- The repulsors and main engines meet the thrust targets at full cargo.
- The shield comes up.
- The owner checks it in the viewer and in game.
