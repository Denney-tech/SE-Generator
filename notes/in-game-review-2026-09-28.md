# In-game review of OFSV IIIb–IIIe (2026-09-28, from game chat)

Screenshots were taken with SeMcp; the notes are the owner's, restated. Owner decisions from the planning round: valley slopes beside the farms, a fore bay for the flipped O2 farms, the IIIe office one row aft and fully enclosed, the freed IIIe quarters cells as bedroom floor (2 cells), and dead space always referred to the owner.

## IIIb
1. (shot iiib_1.jpg: above the stern, looking forward) The newly added white armour blocks beside the
   algae farms (between the angled yellow flange blocks and the farm), top and bottom, are full cubes.
   They should be angled to complement the ship's profile and be more interesting. Full-size cubes
   only on flat sides (like the top/bottom of the ship, and other flat areas); that spot does not
   count as flat.
2. (shot iiib_2.jpg: crew walkway looking aft) The bay's half stairs are on the wrong side: they take the
   starboard half, so the stairwell blocks stepping right from the walkway into the farm-room row.
   The stairs go on the opposite (port) half and the half catwalk on the starboard half, keeping
   the path into the side row clear. (General rule to consider: the catwalk half faces the side a
   path leaves from.)
3. (shot iiib_3.jpg: from the farm row looking forward at the galley) The bar counter (right, at
   (2,1,8), placed Backward/Up) shows its BACK to the kitchen area, so it can't be used from there
   (my mount-face reading of its front was wrong: the game's "Front" is not its serving side).
   Rotate it 90 or 270 degrees: its front is then usable from the kitchen area at either angle.
   180 degrees would block the path to the programmable block (only wanted when sectioning the
   area off).
4. (shot iiib_4.jpg: the captain's desk at (1,1,7), from the hall doorway) The owner says this one is
   their own layout's error: it looks roomy, but a character can't get past the desk's chair to
   reach the programmable block behind it. The galley swap (desk into the bar counter's cell,
   turned 180) blocks the programmable block. Needs a new desk/PB arrangement for IIIb/IIIc (and a
   look at whether the walk check should treat the chair as blocking).
5. Resolution for #4 (overrides the earlier galley instruction on placement): swap the captain's desk
   and the programmable block. The PB takes the hall-side cell (1,1,7), the desk goes to (2,1,7);
   a character walks past the PB to the desk, the way the old layout walked past the bar counter
   first. (Desk orientation to settle in planning: its seat reachable along that path.)
6. (shot iiib_5.jpg: the bay's keel walkway, looking aft) Consider storage crates down here, like the
   forward engineering deck's (the III's freight crate/barrel decor on its keel deck). Keep the path
   clear, especially beside the stairs.

## IIIc
7. (shot iiic_1.jpg: above the bow, looking aft) The O2 farms have the same defect as IIIb #1 (full
   white cubes beside them where the profile is angled).
8. CRITICAL design blocker: the O2 farms' feed conveyor (the deck junction at the farm's fore end,
   where the hull is angled) cannot be replaced by angled armour. Fix: flip the O2 farms so their
   conveyor end points amidships (aft). Lengthen the ship if necessary so the feed conveyor sits
   next to the thrusters' current position. That should also enlarge the forward engineering
   bay; if enough room opens up, connect the fore and aft below-deck areas (engineering decks).

## IIId
9. (shot iiid_1.jpg: from the hall through the open bedroom door) A character can't get to the
   captain's desk to sit in its chair, let alone reach the programmable block behind it. The desk at
   (2,1,7), placed Backward/Up with its seat supposedly toward the quarters' corridor (3,1,7), is
   unreachable; the walk check passed it. The desk's seat side and the corridor-stowage's open
   sides need checking against the real models (not only mount points), and the walk check must
   model seats and narrow blocks as they really are.

## IIIe
10. (shot iiie_1.jpg: inside the bay office) The armour block in the office's corner (the seal armour
    at (3,1,12), over the thruster nozzle, beside the desk) breaks up the office's flow.
11. The office must not open to the kitchen/farm room through the farm plot. Offices are fully
    enclosed rooms (the one exception: the captain's office may be integrated with the captain's
    bed quarters, as in IIId).
12. The desk's and programmable block's old cells in the quarters, (1,1,7) and (2,1,7), were filled
    with armour. The owner had said before: don't just fill dead space with armour. STANDING RULE:
    when a layout leaves dead space, consult the owner on what to do with it (don't armour it or
    fill it on my own; that includes treating the III's own hull cells as "armour again").
13. (shot iiie_2.jpg: a Corridor Narrow Stowage, its closed stowage face toward the camera) The
    owner: all corridors are walkable, this one included (its channel runs its length, open at both
    ends); this particular one was oriented so that neither entrance could be reached (the farm
    stores: one end against a conveyor, the other against armour), and there may have been nothing
    beyond to reach anyway. The walk model had listed the block as passable from every side; it
    must model each corridor block's real entrances. The IIId quarters corridor (3,1,7) is walled
    on the desk's side, the root cause of #9.
