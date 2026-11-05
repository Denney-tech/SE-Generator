# Berthing: how real ships sleep their crews, and what it means for the generator

The owner asked on 2026-11-05 how real ships lay out crew sleeping quarters ("berthing"), so the generator's crew and
passenger counts can follow real practice. The current rule says that cryo pods set the crew minimum. The owner
says it keeps its provenance but needs tweaking. This note is **from my own knowledge, not looked up**. Check it
before relying on any figure.

## What real ships do

- **Warships (surface):**
  - **Junior enlisted** sleep in berthing compartments of 20 to 100+ racks: bunks stacked three high, often called
    coffin racks. Each sailor usually has a rack of their own, with a locker in the "rack pan" under the mattress.
    The bed and the personal storage are one fixture.
  - **Senior enlisted** sleep in smaller berthing spaces.
  - **Officers** sleep in staterooms: junior officers 2 to 4 to a room, department heads 1 or 2.
  - **The commanding officer and the second in command** have private cabins, the captain's with an office.
- **Submarines:** junior enlisted **hot-rack**: sailors on different watches share racks in turn, typically 3
  sailors to 2 racks. Some sleep in the torpedo room. Officers and chiefs get racks of their own.
- **Merchant ships, modern:** crews of about 20 to 25, each with a private cabin (often with its own bathroom).
  Officers' cabins are larger, and the master has a day room. Older or smaller vessels use 2-person cabins.
- **Small working vessels** (fishing, tugs, small freighters): shared cabins with bunks, and hot bunking where
  watches allow.
- **Passenger ships:** passengers in cabins by class, the crew in shared cabins on the lower decks.
- **Watches:** merchant ships keep 3 watches (4 hours on, 8 off), navies 1-in-3 or 1-in-4. Hot bunking works
  because the sleepers on a bed are never on the same watch. With 3 watches a bed can in theory take 3 sleepers;
  in practice it's 1.5 to 2.

The pattern: **rank decides privacy, size decides the scheme.** The captain always gets a room of their own.
Officers share by twos or have their own. The crew sleep in shared rooms, or in hot bunks when space is tight.

## In Space Engineers

- **Beds:** every vanilla bed fills a whole cell, one sleeper each.
  - The half beds (`LargeBlockHalfBed`, `LargeBlockHalfBedOffset`) take half a cell. That leaves walking room
    beside the bed, but nothing can be placed in the other half.
  - So the only vanilla bunk is **two beds stacked**, which makes the room at least 2 cells tall (the owner,
    2026-11-05).
- **The inset bed is the rack pan:** `CryoChamber/LargeBlockInsetBed` (Decorative Pack 3) **has an inventory** and
  serves as a wall. `LargeBlockBed` has no inventory. Inset beds give the bed and the locker in one block, and
  save the wall cell: the "foot lockers" of the Google plans become the bed's own storage.
- **Bunk bed mods** (vetted by update date and popularity, as the owner allows; the owner judges quality and style
  before final design):

  | Mod | Updated | Subscribers | Notes |
  |---|---|---|---|
  | `3821710671` Bunk Bed 2026 | 2026-11-03 | 192 | Industrial double bunk, 1 × 2 × 2 large grid, plus stackable single versions. The only up-to-date candidate. **Turned down by the owner on style (2026-11-05): vanilla beds only (base game and DLC).** |
  | `297348674` (DX11) Bunk Bed | 2017 | 138,000 | Out of date (last update 2017). Fails the working-mod rule. |
  | `2351569207` Small Block Crew Bed (DNSK) | 2021 | 2,238 | Small grid, "hot-bunking" style. Out of date. |

- **The CR90** (`3686217395`) sleeps its crew in 18 half beds and 8 lockers.

## What it could mean for the generator (a proposal, not built)

A **berthing scheme**, set per rank with a class default, under the crew complement:

| Scheme | Sleepers a bed | Where | Typical of |
|---|---|---|---|
| private | 1 | a room of one's own | captains, officers on large ships, modern merchant crews |
| shared | 1 | 2 to 4 beds a room | officers, small-ship crews |
| racks | 1 | a berthing compartment, beds stacked (rooms 2+ cells tall) | warship crews, large crews |
| hot bunk | 1.5 to 3 (by watches) | shared or racks | submarines, small freighters |

- **Beds per crew member** follows from it (1 ÷ sleepers a bed), instead of being a free ratio.
- **The cryo rule keeps its provenance as a separate need:** a cryo pod is where a player logs out safely in
  multiplayer.
  - The analysis can keep reading pods as the crew minimum where a design has them for its crew.
  - A hot-bunk design reads its crew as **beds × sleepers a bed**, its pods counting passengers or logout points.
  - Which way a design goes is the owner's to confirm per design, like the crew count.
- **Passengers** take their own scheme: pods, cabins or a berthing compartment.
