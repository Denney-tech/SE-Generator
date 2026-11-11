# Lormar main thrusters: research (2026-11-10)

The owner overturned the "no main thrust" decision: main thrusters go on the station's **bottom only, mixed in around
the H2 tanks**. Placement waits until the thruster is chosen. Repulsors stay inside engineering.

## Decisions (cards, 2026-11-10)

- **Centre:** one large engine inside the H2 ring, the Gladiator M (KDY, 9x9x8) at 1:8, where an 11x11 one would
  stick past the cone's tip, and the Procursator (11x11x10) at 1:4.
- **Outer:** smaller engines outside the H2 ring, in groups of 8 (symmetric about x, z and the diagonals), of mixed
  KDY sizes. They're never buried or hidden by the tanks; flush is fine.
- **Target:** 1 g, with the downward repulsors, at the station's **actual cargo capacity** (its containers full of
  ore at the 1x inventory setting). The owner: the cargo capacity may shrink if that lets the thrusters fit, but
  **appearance wins over function**. If the minimum thrust doesn't fit nicely, build for looks and report the
  thrust-to-weight reached.
- **Effective thrust:** the NiteOwl engines' influence window (3.5-3.8 to 5.5-5.8) is above any air density, so the
  game always applies their EffectivenessAtMinInfluence, 4.0-4.8, in space and in air alike. That is 4-4.8x the
  listed force (a Vigil makes 146 MN, not 36.6).
- **The mass (sketch 16, and the 1:4 test build of sketch 15):**

  | Scale | Cargo | Ore when full | Loaded | 1 g needs |
  |---|---:|---:|---:|---:|
  | 1:8 | 27,300 m³ | 73,800 t | 112,000 t | 1,100 MN |
  | 1:4 | 323,000 m³ | 872,000 t | 1.15 Mt | 11,300 MN |

  At 1:8 the Gladiator M and 8 Raider V2s (3x3x5) give about 1,580 MN. At 1:4, 24 large engines give about
  4,600 MN: about 0.4 g fully loaded, or 1 g with about 35% of the cargo.

## Lore (local Wookieepedia mirror; text CC BY-SA 3.0, Wookieepedia)

- **Lormar-class Refinery Station:** Kuat Drive Yards, 2,000 m. A Class 10 hyperdrive with a Class 20 backup,
  shields, and 1 million metric tons of cargo. It is "painfully slow" and moved only a handful of times. No
  sublight engine is named.
- **KDY's own ion engines:**
  - Destroyer-I (the Imperial-class Star Destroyer's three main engines), with four Gemon-4 secondaries;
  - Galaxy-15 (seven on the Nebulon-B frigate);
  - Gemon-15 (the MC75).

  No Workshop mod models any of these by name.
- **Builders of the NiteOwl pack's classes:**

  | Builder | Classes |
  |---|---|
  | Kuat Drive Yards | Vigil, Lancer, Gladiator, Raider, Arquitens |
  | Rothana Heavy Engineering, a KDY subsidiary | Acclamator |
  | No builder named (Star Destroyer family, three aft sublight drives) | Procursator |
  | Not KDY | Interdictor, Vindicator (Sienar); Gozanti (Corellian, Girodyne Ter58) |

## Workshop candidates

| Mod | Notes |
|---|---|
| NiteOwl Imperial Thruster Pack `2979073692` | The best lore fit. It needs the NiteOwl Naval Prop Pack `2494017078`. Both were downloaded without subscribing. |
| GFA CR90 Block Kit `3686225596` | The Ter58 is Girodyne's engine for the Corellian CR90, not KDY. 5x3x10 cells. Current. |
| GFA Imperial Construction `3440043209` | No thrusters. It has an Imperial hydrogen tank and oxygen tank (1x4x1), a battery, bridge windows, hangar floor and frames, interior walls, crates and a 3x1 container. Nothing in it is named KDY. The bridge windows ("capital ship bridges") and hangar pieces are the closest. |
| Star Wars Engines `2820203658`, Star Wars Repulsors `2461634681` | Discontinued, or last updated in 2021 |
| Sparks of the Future sci-fi ion thrusters (DLC) | The fallback, with no lore tie |

## Vetting the NiteOwl pack (offline)

- **SE Offline `check-bp`:** a blueprint with all 28 large-grid thrusters loads with "no problems found".
- **Models:** all 44 load through SE Offline's dump-models, with 0 failures. All 35 textures they use exist.
- **Thrusters:** every large one is an Ion thruster at about 35-45 MN, 25-50 MW. The author raised force and
  "atmospheric influence".
- **KDY-lineage sizes:**

  | Thruster | Size | Thrust | Power |
  |---|---|---:|---:|
  | Vigil | 3x3x5 | 36.6 MN | 38 MW |
  | Raider V2 | 3x3x5 | 38.5 MN | 40 MW |
  | Raider V1 | 7x7x5 | 42.4 MN | 38 MW |
  | Gladiator S | 5x5x4 | 39.5 MN | 40 MW |
  | Gladiator M | 9x9x8 | 42.4 MN | 44 MW |
  | Arquitens M | 5x5x10 | 38 MN | 48 MW |
  | Arquitens MB | 5x5x2 | 35 MN | 24 MW |
  | Lancer | 1x1x1 | 35 MN | 25 MW |
  | Acclamator 3 | 3x3x4 | 16 MN | 35 MW |

  The Gladiator M and Procursator models overhang their blocks by about 0.3-0.4 cells.
- **Comments (69; the newest, 2 Jan 2026, by the author):**
  - The author's projects are on hold with no return date. On 22 Jun 2025 the author mentioned an update in the
    works.
  - No visible comment reports a crash, a broken block or missing textures. The latest "works well" reports are from
    2023.
  - Players found the pack overpowered next to vanilla, the Lancer especially, and the thrusters "can't take much of
    a hit".
- **Unclear:** the fetched comments page carried a "removed ... violates guidelines" banner and an "incompatible
  with Space Engineers" banner. The Steam client's API reports the item as not banned, and the download worked. The
  banners may be hidden page templates. This isn't settled.

- **The whole pack:** 28 large-grid and 16 small-grid thrusters.
  - The small-grid set is Sienar's TIE, Lambda and Sentinel engines, at 0.18-0.75 MN each. They're fighter and
    shuttle engines, so they would only serve as greebles, on small-grid sub-grids.
  - The smaller large-grid thrusters:

    | Thruster | Size | Thrust |
    |---|---|---:|
    | Lancer (KDY) | 1x1x1 | 35 MN |
    | Acclamator 3 (Rothana/KDY) | 3x3x4 | 16 MN |
    | Vigil (KDY) | 3x3x5 | 36.6 MN |
    | Raider V2 (KDY) | 3x3x5 | 38.5 MN |
    | Arquitens MB (KDY) | 5x5x2 | 35 MN |
    | Gozanti Center (Corellian) | 3x3x12 | 37 MN |

Contact sheets (scratchpad, not committed): `niteowl_large.png`, `niteowl_small.png`, `gfa_imperial.png`, `niteowl_kdy.png`, `doors.png`.
