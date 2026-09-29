# Open issues after round 2 (owner's answers, 2026-09-28)

Nothing here is built yet. These are the owner's decisions, recorded before planning.

## Access sides (H2 engines, reactors)
- **H2 engines:** always lie lengthwise or sideways in the ship, never vertically. Where one is
  exposed to engineering, its panel must be accessible. Guardrails help if there is space.
- **Warfare reactors:** they have decorative value and need not be accessible.

## Flanks (Passage2Wall)
- The Passage2Wall shapes the ship's fore and aft profile, so keep it rather than replace it.
- To make room, widen the interior and push the Passage2Wall out.
- When the hull widens, every side thruster and the docking pistons and connectors move out by
  the same distance. So do the nearby blocks that shape the profile.
- Armour plates may seal the airtight gap between the top and bottom Passage2Wall blocks where
  needed.

## Unreached dead space
Go through each pocket with the owner, one at a time.

## Armour transitions (round 2 #5)
Deferred. The owner sees the thruster and valley transitions as one example of a broader rule
still to be written.

## Still to raise
- The fore/aft engineering link below deck (it would move III blocks).
- The catalogue zone and theme review.

### Pocket decisions
1. **Starboard lower deck** (y=-1 beside the starboard hull wall, under the irrigation, reactor and
   H2 engine; every variant): half stairs down from the keel walkway, mirroring the port annex,
   with the landing replacing the seal armour above. Where the machinery above leaves no landing
   (IIIb, IIIc), cross the keel spine instead: a passage piece whose top keeps the walkway floor,
   with the port conveyor column stepping aside one cell there.
2. **Crew deck behind the farm plot** (y=1 on the starboard outer wall; IIIb three cells, IIId and
   IIIe one): batteries, the III's precedent (batteries on the crew-deck outer wall behind armour).
   Growth counts them toward the power ratios.
3. **IIIb keel pit** (0,-1,11), a dead cell in the keel spine under the keel walkway, so the
   walkway had no floor there: restore the keel armour (it is the walkway's floor). The IIIb
   spine crossing (decision 1) goes at z=12.
4. **IIIc lower port deck** (y=-1, x=-3..-1, z=10..14, 15 cells): half stairs down from the keel
   walkway (the decision 1 rule), with the landing replacing the seal armour at (-1,0,11). The
   space becomes a seeded free-space room.
5. **Port engineering-deck cell** (-3,0,10) above the port annex (IIIe; IIIc the same cell):
   a battery (engineering zone; needs no walking access).

Renders of groups 1 and 2: `notes/pockets/`.

## Further answers
- **Armour: the broader rule is hull profile continuity.** Wherever a rule changes the hull (a
  new bay, a valley, a thruster row, a widened flank), the armour around it is refitted to one
  continuous surface with transition pieces, never per-cell patches. Deferred, but the rule stands.
- **Widening:** only where a variant runs out of space. The entire flange moves, and the ship
  mirrors the change on both sides.
- **Fore/aft engineering link and catalogue review:** plan both now.
- **Catalogue review page:** https://claude.ai/artifact/4dbDNnfrQRBeXmW1hM3D19 (private). The
  owner's per-block reviews are stored in its `reviews` collection and theme notes in `themes`;
  read them with ArtifactData before binding catalogue changes.
- **Fore/aft engineering link (found):** the keel walkway (y=0, x=0) is blocked by one III block,
  the keel conveyor between the docking-piston bases (IIIc z=7; the III's z=6). The platform
  conveyor is 5x5 and does not fit. Proposed: drop that conveyor in the variants (the pistons keep
  their conveyor through the lower deck, which the conveyor check confirms), and put a catwalk
  above it in the crew walkway's cell, whose floor the conveyor's top was.
