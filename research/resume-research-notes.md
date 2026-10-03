# Research notes for the resume plan (started 2026-10-03)

> **Weekly usage was low when this was written.** These notes were updated as the research went, so the document
> may be incomplete: each section says how far it got. Nothing here changed any code. The plan is
> `research/plan.md` ("Resume plan (2026-10-03)" at its end); this file is the detail behind its steps.

## Status of these notes
- Step 1 (Phase 1b, analysis in passes, layouts): researched from the code's structure and docstrings. The stage
  bodies were not read line by line; the inventory step in the plan still has to do that.
- Step 2 (build mode tools): researched at the level of the edit model and the viewer's build mode state. No
  prototype.
- Step 3 (rooms that move, layout rules, Auto-sort): outline only, from what steps 1 and 2 showed. This is the
  least certain section.
- Not reached: reading `layout.py`'s functions in full, the corpus reports, the viewer's overlay code, timing.

What is verified below was read in the code on 2026-10-03. What is a proposal says so.

---

## Step 1. Phase 1b: analysis in passes

### What exists today (verified)
`generator/analyze/` is about 2,700 lines. `analyse(src)` in `__init__.py` runs a fixed chain; a stage that fails
records its error and the rest still run.

| Stage | File (lines) | Takes | Gives |
|---|---|---|---|
| frame | `frame.py` (225) | model | forward, up, mirror plane, thrust by direction |
| air | `air.py` (195) | model | envelope (hull volume), rooms, sealed flags, doors, pockets |
| shell | `shell.py` (121) | model, frame, air | hull profile, armour shape and pose mix |
| roles | `roles.py` (265) | model | class, role mix, sub-class, crew |
| modules | `modules.py` (193) | model, frame | sub-grids by kind, joint and place |
| walk | `walk.py` (168) | model, frame, air | walked cells, in-person access |
| style | `style.py` (122) | model, air | palette layers, skins, clutter |
| networks | `networks.py` (187) | model, air | conveyors, sorter sections, door automation, airlocks |
| stock | `stock.py` (67) | model, air | inventories by category, holder, room |
| layout | `layout.py` (881) | model, frame, air, networks, walk cells | room labels, zones, placement statistics |

`layout.py` is the monolith: a third of the package. It holds, in one file:
- the vote table (`VOTES`) and about 25 thresholds (`STRONG`, `EXTERIOR_SHARE`, `HALL_DENSITY`, `MIN_BAY`,
  `OPEN_ABOVE`, `BAY_APPROACH` ...), each tuned during a calibration round;
- room labelling (`rooms`), zone splitting (`_split`), the main bridge (`_main_bridge`);
- machinery zones (`machinery_zones`), sub-grid zones (`subgrid_zones`);
- craft spaces: hangar, open hangar, landing pad, docking bay (`craft_spaces`, 170 lines);
- connectors and their purposes (`connectors`);
- placement statistics (`placement`).

### Who depends on the analysis (verified by import search)
The rework must keep these working, so they define the contract:
- `design.extract` calls `analyze.analyse(path, keep_overlay=True)` and keeps in the design:
  `plan.frame`, `plan.rooms` (the overlay's rooms, less sub-grid, machinery and open zones), `plan.walk`,
  `plan.labels`, plus roles, measures, armour poses and palette in the profile.
- The engine's stages import the analysis's parts directly, not its report: `air` (adjust, furnish, placement,
  stretch, grow, validate), `walk` (furnish, stretch, grow, validate), `frame` (adjust, stretch, grow, validate,
  server), `networks` (validate), `layout` (`stages/space.py` for `SUBTYPES`; `grow.py` for `craft_spaces` and
  `_craft_cells`; `kits.py` for `STRUCTURE`), `shell.is_armour` (stretch, design), `roles` (calibrate).
- `verify.py`, `report.py`, `server.py` (`/api/analysis`) and `grow.suggest_zone` call `analyze.analyse`.
- The viewer draws `overlay(...)`: rooms or zones with labels, the walk, the frame.

So two things are public: the report's shape, and a handful of functions and constants other modules import.

### Proposal: how to restructure without breaking the generator
1. **Keep `analyse(src)` and the report's shape.** The passes run behind it. Old keys stay; new keys are added
   (`overview`, `hypotheses`, `layout_plan`). The generator and viewer change only when they want the new data.
2. **Keep the imported names importable.** `layout.SUBTYPES`, `layout.craft_spaces`, `layout._craft_cells`,
   `layout.STRUCTURE`, `air.*`, `walk.*` stay where they are, or `layout.py` re-exports them from the new modules.
3. **The geometry stages are not the problem.** frame, air, walk and networks compute facts, not judgements. They
   become fact providers the passes read, largely unchanged. The judgement calls are in `layout.py` and `roles.py`.
4. **Split `layout.py` by judgement**, each a pass in `generator/analyze/passes/`:
   - `rooms.py`: room labels and zone splitting (today's `rooms`, `_split`, `_voters`, `_main_bridge`);
   - `docking.py`: craft spaces and connectors (today's `craft_spaces`, `connectors`, `_craft_door`);
   - `machinery.py`: machinery and sub-grid zones;
   - `placement.py`: the placement statistics (a measurement, not a judgement; it can run last, once);
   - `overview.py`: new (below).
5. **Hypotheses.** Proposed record: `{kind, subject (room index, cells or block ids), value, confidence 0..1,
   evidence [text], by (pass name)}`. Today's hard thresholds become the confidence's inputs: a room 34 % beside
   open space isn't "interior" outright, it's "exterior, 0.45".
6. **The pass interface.** A module-level decorator, proposed:
   `@analysis_pass(name, reads=[...], produces=[...], rerun=True)`, on a function taking a context (the model, the
   facts, the overview, the hypotheses so far, the weights) and returning hypotheses. A registry orders passes by
   what they read. Adding a pass is one file.
7. **The overview pass.** Cheap and rough, from counts and gross geometry only:
   - class and kind from `roles` (already computed) and block counts;
   - docked craft: separate grids held by connectors, merge blocks or landing gear (`_craft_cells` already finds
     them);
   - rough pad and hangar counts: craft doors present or not, sheltered open space present or not.
   Its output is priors, for example "no craft door anywhere, so hangar prior 0.1".
8. **The refinement pass.** Combines each subject's competing hypotheses with the overview's priors, picks the
   winner, and reruns a pass only when a prior changed enough to flip one of its answers. Bound: proposed 3 rounds.
9. **Order of work, so the III never breaks:** add the framework and the overview beside the old chain; port one
   judgement at a time with a switch that runs old and new and diffs the reports over the corpus; delete the old
   path for that judgement once the diff is understood. The III's 100 % reproduction and its known zones are the
   gate after every port.

### Layouts (the owner, 2026-10-03)
A layout is the refined result, written as a plan of the design rather than a list of cells. Proposed content:
- **Decks:** levels along up, with the cells and rooms on each (the report already has `decks` a room).
- **Rooms:** each with its cells, open or closed (sealed by walls and doors, or an open zone in a bigger room:
  the III's medbay), its doors, its anchor, and the zones in it.
- **Zones:** each with its kind and subtype, the rooms it spans, and the blocks that make it.
- **Relationships:** which rooms adjoin, through which door or opening; which sit on the walk's main line; which
  share a conveyor network.
- **Conventions:** the placement statistics already gathered (what stands against which wall, facing which way).
- **Rules, read off the design:** which kinds sit on which deck (the III: engineering, production, cargo and farms
  low; bridge, midway, quarters, lounge high). Stored as knobs with the design's values as defaults.

Where it would live: `design.json`'s `plan` (today: frame, rooms, walk, labels) gains `layout`. Today's
`plan.rooms` is the overlay's rooms in world metres; the layout should hold grid cells, with the overlay derived
from it. That is a change to `design.extract`, and every cached design under `build/generator/designs` would be
rebuilt (the cache already compares against the code's modification time).

### Risks and open questions for Step 1
- **Thresholds as confidences.** Each of the roughly 25 thresholds was tuned to a calibration design. Turning one
  into a soft score can move a label the owner already approved. The corpus diff is the guard; expect to keep
  some thresholds hard at first.
- **Time.** The viewer analyses on load; `walk` and `air` dominate. Reruns in the refinement must not repeat them:
  only the judgement passes rerun.
- **Open question for the owner:** should the overview's reading be shown and correctable in the viewer ("this is
  a station with 6 pads")? A corrected overview would be the strongest prior. Not asked yet.

---

## Step 2. Build mode tools

### What exists today (verified)
- **Server:** `generator/edit.py` (260 lines). Edits are a list, applied in order to the base blueprint, each
  naming its block by grid index and Min cell:
  `move` (onto another block: the two swap, else refused), `rotate`, `set`, `remove`, `add`.
  `apply(src, edits)` writes a new blueprint and `edits.json` (the touched blocks as manual anchors).
- **Viewer:** `bm` holds `base`, `src`, `edits`, the grids and a cell-to-block map, one selected block (`sel`) and
  its highlight. Every edit posts the whole list to `/api/edit` and reloads the scene. Undo drops the last edit
  and re-applies the rest.
- **Confirmed gap:** `edits.json` is written, but nothing in `engine.py`, `reproduce.py` or `design.py` reads it.
  Hand edits are not replayed or protected at regeneration. The zone painter's "binding" answer needs this fixed
  first.

### 1. Multi-cell select
- **State:** `bm.sel` becomes a set of blocks (keyed by grid and Min) plus a set of empty cells (a painter needs
  cells with no block). One highlight mesh for the set: merged boxes.
- **Picking:** click toggles a block with a modifier (proposed Ctrl), replaces without. Drag: from the cell under
  the pointer at press to the one at release. A line when they share two coordinates, a plane when they share one,
  the box otherwise. The drag must not fight the orbit controls: proposed, a modifier (Shift) or a "Select" tool
  toggle in the build bar.
- **Group edits:** new server ops, so one action is one edit and one Undo:
  `{"op": "move_many", "grid", "at": [[...], ...], "by"}`, `rotate_many` (about the group's centre, in quarter
  turns), `remove_many`. A group move must be all-or-nothing: compute every target cell first, allow cells the
  group itself vacates, swap or refuse as a whole.
- **Rotation is the hard part:** a block's cells and its orientation both turn; multi-cell blocks need their Min
  recomputed. `edit._cells` and `_set_orient` already do this for one block.
- **Settings popup:** with several selected, show the count and the common actions only.

### 2. Cut, copy and paste
- **Clipboard:** the selected blocks' XML, with cells relative to an anchor cell. Client-side holding is enough if
  the server gets the source cells: `{"op": "paste", "grid", "from": [[...]], "to": [dx, dy, dz], "turn": ...,
  "cut": bool}`. Copying from one blueprint into another (a module later) needs the XML itself: keep that in mind
  for the op's shape, proposed `"blocks": [...]` as an alternative to `"from"`.
- **Ghost:** the group's boxes at the pointer, valid or invalid colour as today's single ghost.
- **Entity ids:** pasted blocks need fresh ids, and toolbars or event controllers inside the group that name
  other blocks in the group must be remapped to the new ids. Names outside the group are left. (The airlock
  automation is a ready test case.)
- **Paste over occupied cells: rearrange, else refuse** (the owner). What "the layout allows to move" means needs
  the layout from Step 1. Until then, proposed: only blocks that aren't anchored, structural or ported may be
  shifted, to the nearest free cell that keeps their wall and facing (the furnishing code's `options()` does this
  search for one piece). Otherwise refuse.

### 3. Zone painter
- **What it writes:** `{"op": "zone", "grid", "cells": [[...]], "zone": "galley"}`. Not a blueprint change: a
  sidecar. `grow.json` already carries zoned cells (compartments with a zone, and a stretch's zoned section), and
  furnishing already reads it through `furnish.grown_compartments`. Proposed: painted zones go in the same file
  as another entry kind, so the generator needs no new reader.
- **Binding and releasable:** needs an anchor record a zone, with a released flag, and the analysis must take a
  painted zone as certain (in Step 1's terms, a hypothesis with confidence 1 from the pass "owner").
- **Viewer:** the overlay colours cells by zone already; painting recolours cells at once, without re-analysis.
- **Dependency:** sidecars must follow a blueprint into chains and builds (`_carry_sidecars`, `chains.SIDECARS`
  already list `grow.json`, `stretch.json`, `edits.json`).

### 4. Palette painter and colour picker
- **What it writes:** `{"op": "paint", "grid", "cells" or "at": [...], "colour": [h, s, v], "skin": "..."}`: sets
  `ColorMaskHSV` and `SkinSubtypeId` on the blocks. A real blueprint edit, simpler than zones.
- **The palette:** the design's profile already holds `palette` (from `style.py`). The panel lists it; added
  colours and skins go into the design's palette so later generations offer them. Skin names: the scene already
  reports the skins in use; the full list comes from the game's definitions (not looked up yet).
- **Picker:** click a block, read its colour and skin from `/api/blocks` (colour is not in that payload today:
  it would be added).
- **Shared with the zone painter:** the tool (click, drag, apply to selection) and the cell picking.

### Order and dependencies for Step 2
1. Replay and protect hand edits at regeneration (the confirmed gap), since every tool below produces edits.
2. Multi-select, then group ops.
3. Cut, copy, paste (needs group ops and id remapping).
4. Palette painter (simple edit; proves the painter tool).
5. Zone painter (needs sidecar zones and the analysis taking them).

This order differs from the plan's (which has the zone painter before the palette painter). Reason: the palette
painter is the simpler use of the shared painter code. The owner's wording was that the palette painter uses
shared code *from* the zone painter, so this is a suggestion to raise, not a decision.

---

## Step 3. Rooms that move, layout rules, Auto-sort (outline only)

### What exists today (verified)
- Fidelity tiers by stage: keep, swap, shift, re-place, style only (`adjust.tier`). The zoning stage's re-place
  tier is named but not built: `stages/space.py` says raising a ceiling "is room generation, not built yet", and
  the plan says the same of moving room walls.
- Room-making that does exist: opening voids, growing a compartment (`grow.py`), a moulded stretch with zones and
  enclosure (`stretch._enclose` builds bulkheads with doors where the walk crosses), an airlock cut through the
  hull (`grow.hull_sites`). These are the pieces a room move would reuse.

### Proposal
- **A room as a unit:** its cells, its walls (the blocks sealing it that no other room needs), its doors, its
  furnishings, and the conveyor ports that cross its boundary. Step 1's layout provides this.
- **Moving a room** is then: lift the unit out (walls shared with a neighbour stay), find a place, set it down,
  and repair. The repairs are existing code: walls and doors (`_enclose`), air (the variant check and
  `validate.py`), conveyors (`routing`, `_rejoin`), the walk (`validate`).
- **Retailoring to fit** (the owner's answer): where the room won't fit whole, keep its zones and floor area,
  reuse existing walls, add a door where the walk needs one, and re-furnish with the room's own pieces
  (`furnish.add` with the pieces it had as the target). Fidelity decides how far: at swap, only furnishings move;
  at shift, walls may move a cell; at re-place, the room may be rebuilt elsewhere; the hull grows only when the
  room has nowhere inside.
- **Layout rules** check a candidate place before it's taken: deck, neighbours, distance from the walk's main
  line. Against a rule, the room still places and the build warns, with the knob that would allow it.
- **Auto-sort layout** is this engine run over every room whose anchor is released, biggest first, with one
  Validate at the end.

### Risks
- This is the largest piece of the three. Moving a room touches every stage. Proposed first version: a room moves
  only into space that is already free or dead, with no hull change, and only closed rooms.
- The III has little free interior. It is a poor first test; the frigate or a station from the corpus is better.

---

## Not researched (usage ran low)
- `layout.py`'s functions read in full, and which thresholds each calibration round set.
- The corpus reports: how often each hard call is near its threshold (where confidences would matter most).
- The viewer's overlay and legend code, for the zone painter's immediate recolouring.
- The game's skin list and how skins are named in a blueprint.
- Timings of each analysis stage on the large corpus designs.
