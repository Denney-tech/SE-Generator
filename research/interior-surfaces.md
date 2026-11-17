# Interior surfaces beyond armour (2026-11-11)

The owner: interior armour is a fallback or filler. Start using non-armour blocks for floors, ceilings and walls
where it makes sense: interior walls, floor blocks, corridors, inset blocks, blast doors. GFA Imperial
Construction may have good candidates, especially for rooms with tall ceilings. Not 100% of the interior. Open
cells are fine as long as they don't leak air.

## Candidates (contact sheets in the scratchpad: interior_blocks.png, gfa_walls.png)

| Family | Blocks | Notes |
|---|---|---|
| Signal inset walls | `LargeBlockInsetWall`, `...Corner`, `...CornerInverted`, `...Slope`, `...Pillar`, `InteriorLight/LargeBlockInsetWallLight` | Wall blocks with a **handrail**: the walking row only (the owner). Corner, inverted-corner and slope (45 degree) pieces for plan corners. |
| GFA Imperial Construction `3440043209` | `GFA_LG_IMP_InteriorWall`, `...Mirror`, `...InteriorWall2`, `...2_Mirror`, `..._Half`, `..._Half_Inv` (emissive), `...HangarFloor`, `...CorridorArc` (3x1) | Imperial walls with emissive strips (a light switch block sets their colour). They suit tall rooms over a base row. Full walls airtight; half walls not stated. Current (2026-08). |
| Vanilla / DLC walls | `LargeBlockInteriorWall`, `LargeBlockSciFiWall` (Sparks), `AngledInteriorWallA/B` (Automatons), `PassageSciFiWall` (Warfare 1), `Passage2Wall` | |
| Floors | Fieldwork `LargeBlockFloorCenter`, `...Edge`, `...Passage`, `...Decal` (each mirrored too), `LargeBlockFloorSlab` 3x3 | Airtight full cubes with floor detail on top. |
| Corridors | Signal `Corridor`, `CorridorCorner`/`T`/`X`, `CorridorNarrow`(+`Stowage`); Fieldwork `CorridorRound` set; Warfare 1 `PassageSciFi` set | One-cell passages. Signal narrow door with the storage corridor for studios. |
| Inset blocks | `LargeBlockInsetLight` (Automatons, lit on its Backward face), `LargeBlockInsetKitchen`, `LargeBlockInsetAquarium`, `LargeInsetPlanter`, terrariums | |
| Blast doors | None found among the large-grid definitions. | Check what the owner means. |

Airtightness: each block's per-face airtightness has to be checked before it bounds a pressurised room.

## Rules from the same review

- **Air vents** go in the ceiling or at the top of a wall; at floor level only where there's no other room (an
  airlock, a maintenance passage).
- **Studio apartments** (when furnished): a T-shaped 1x1x1 block with three open faces between the bed, the
  storage corridor and the narrow passage door. The vent sits against the T's third side, so the studio is
  pressurised.
- **The Signal inset wall light (and its family) carries a handrail:** floor level only. The exit lights over
  stairwell openings use Automatons' inset light instead.

## Floor markings (research, 2026-11-11)

The owner: floors section areas by purpose and mark safety boundaries. Star Wars first, the real world after;
colour rules only within what the decals offer.

- **Star Wars:** the local Wookieepedia mirror has next to nothing on floor marking. Kamino's Tipoca City has
  "electromagnetic floor markings", ships carry landing lights. No colour code, so the real-world practice fills in.
- **Real world:** OSHA (1910.22, 1910.176) requires permanent aisles to be marked but leaves the colour open
  (yellow = caution, 1910.144; red = fire equipment). Common practice (Brady, J.J. Keller, Creative Safety Supply):
  yellow for traffic lanes and aisles; white for storage and equipment boundaries; black/yellow stripes for physical
  hazards; red/white to keep areas in front of fire equipment clear; corner marks for pallet spots. Hangars: a yellow
  tow or lead-in line, red/white by fire equipment (no consolidated standard: FSB, IATA).
- **Mapped onto the decals:**

  | Purpose | Face |
  |---|---|
  | Traffic lane edge | GFA Hangar Floor -X: yellow + white line, **yellow on the outside** of both edges (mirrored) |
  | Direction of travel | GFA Hangar Floor +Z: chevrons; two-way lanes point opposite ways (one in, one out) |
  | Lane divider, keep clear | GFA Hangar Floor -Z: white hazard bands |
  | Physical hazard, sills, mouths | Fieldwork Floor Decal +Y: hatched stripe |
  | Storage section edge | the yellow line, or the Fieldwork decal stripe |
  | Pallet spot | GFA Hangar Floor +X: corner marks |
  | Inside a sectioned area | Interior Wall 2's top (grating), Fieldwork centre grille |
  | Labs only | the Sci-Fi wall's top (floor), its bottom (dim ceiling light) |
