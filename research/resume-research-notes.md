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
- The viewer's panel (the owner, 2026-10-03: "growing and becoming more confusing and cluttered ... read-only
  knobs feel confusing"): researched from the page's markup and the schema. Proposals only, no mock-ups.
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

## The viewer's panel: less clutter (the owner, 2026-10-03)

### What the panel is today (verified in `web/index.html`, `web/app.js`, `/api/schema`)
One scrolling side panel, in this order: Source and recent builds, Render (3 controls), Analysis, Cutaway, Knobs,
Build. Counted in the static markup alone: 27 inputs, 14 selects, 8 buttons, 31 explanatory notes, 9 collapsible
groups; the targets table, thruster table, zone lists and rule lists are added on top when a design loads.

**Why the read-only knobs confuse.** There are two knob systems side by side:
- **"Knobs"** lists the schema's 59 knobs in 12 groups (Design, Hull, Zones, Systems, Placement, Networks,
  Armour, Finish, Modules, Docked craft, Inventory, Block style). Every one is rendered disabled. Its note still
  says "in phase 0 the viewer shows loaded blueprints". It is a phase 0 placeholder that was never retired.
- **"Build"** holds the controls that actually work (fidelity, targets, stretch, sun decks, thrusters, mirroring,
  machinery, block style, ceilings, placement rules), added one request at a time, in the order they were asked
  for rather than by what they do.
- Some schema knobs are duplicated by a working Build control (block style and DLCs, placement rules: the Knobs
  row just says "(Build panel)"). Most have no working control at all. Nothing tells the two apart except that
  one set is greyed out.

**Other sources of clutter.**
- Viewing controls (Render, Analysis, Cutaway) and generating controls (Build) share one column, so reaching the
  build knobs means scrolling past the view ones.
- Each control carries its explanation inline as a note, on top of its hover text.
- The Build group mixes three different things: what to build from (source, seed, fidelity), what to change
  (targets, stretch, zones), and how the engine may behave (mirroring, conveyor policy, machinery rooms, block
  style, placement rules).
- Controls that only apply in some states stay visible (moulded-only stretch options, the airlock options).
- The generate buttons, view list, build mode bar and message popup sit over the view, each added separately.

### Proposals, smallest first
1. **Retire the read-only Knobs list from the main panel.** Three options:
   - remove it, and show a knob only once it works;
   - move it to a "Planned knobs" reference page or a collapsed group at the very bottom, labelled as not yet
     wired, with the corpus ranges it already carries;
   - (recommended) merge: one knob list driven by the schema, where a knob the engine reads is editable and one it
     doesn't yet is hidden unless "Show planned knobs" is ticked. This makes the schema the single source for the
     panel, which the plan intended from phase 0.
2. **Split the panel into tabs or modes** by what the user is doing, so only one set shows at a time:
   - **View:** render, cutaway, analysis and its overlay.
   - **Generate:** source, fidelity, targets, structure (stretch, zones), then engine behaviour.
   - **Build mode** already hides the panel and has its own bar; it stays the third mode.
   Build mode's movable View panel shows the approach works: the same controls, shown where they're needed.
3. **Order the Generate tab by the pipeline,** as the plan's stages run: Design (source, seed, fidelity) → Hull
   (stretch, bay, sides, floor) → Zones (add zone, ceilings, rooms) → Systems (targets, thrusters) → Placement
   (machinery, placement rules, mirroring) → Networks (conveyor policy) → Armour and Finish (block style, DLCs).
   The schema already groups its knobs this way, and per-stage fidelity uses the same names. Each stage's
   fidelity slider would sit in its own group rather than in a separate list.
4. **Basic and advanced.** Each group shows its two or three most used controls; "More" opens the rest. Candidates
   for basic: fidelity, targets, stretch, Add zone. Everything else starts collapsed.
5. **Show what's changed.** A group whose controls differ from the source's values gets a marker and a count in
   its heading, with a per-group reset. Collapsed groups then still say whether they matter to the next build.
   The targets table already marks changed rows; several groups already have a summary note in their heading.
6. **Hide what doesn't apply,** rather than disabling it: moulded-only options when the stretch isn't moulded,
   sun-deck options when the design has no sun blocks, hydrogen rows when it has no hydrogen.
7. **Move explanations out of the flow.** Keep one short line a group; put the rest in the hover text or behind an
   "i" toggle. The 31 inline notes are a large share of the panel's height.
8. **A knob search box** over the Generate tab (as the build menu's block search): type "conveyor" and see the
   three controls that mention it. Cheap once the knobs come from one list.
9. **Presets.** Export and import of settings exist. Named presets ("IIIc-style sun decks", "aft stretch with
   farms") would let a common set of knobs be applied in one click instead of found one by one.
10. **One home for actions over the view.** A single toolbar for generate, view list, build mode and validate,
    instead of separate floating groups. This is the app shell's menu bar (phase 8) arriving early.

### Suggested order
1, then 5 and 6 (small, and they cut the noise most), then 2 and 3 together (the real restructuring), then 4, 7, 8.
9 and 10 can wait for the app shell. Proposals 2 and 3 would change where every control lives, so they are best
done in one pass with the owner choosing the grouping first.

### Risks and open questions
- **Session, recents and exports name controls by id.** A restructure must keep the ids or migrate saved settings.
- **Live mode** watches the Build group for changes; moving controls between containers needs that listener moved
  too.
- **Open questions for the owner:** tabs or one long panel with stronger grouping? Should planned knobs be visible
  at all? Which controls count as basic? Not asked yet.

---

## Not researched (usage ran low)
- `layout.py`'s functions read in full, and which thresholds each calibration round set.
- The corpus reports: how often each hard call is near its threshold (where confidences would matter most).
- The viewer's overlay and legend code, for the zone painter's immediate recolouring.
- The game's skin list and how skins are named in a blueprint.
- Timings of each analysis stage on the large corpus designs.

---

## Step 1.1 done: `layout.py` read in full (2026-10-08)
All 881 lines read. This replaces the guesses in "What exists today" above where they differ.

### The order the judgements run in (`layout.analyse`)
1. `rooms()`: each air room gets a label; big rooms are split into zones (`_split`); then the main bridge is
   chosen among bridge zones (`_main_bridge`).
2. `craft_spaces()`: open pads, side ports, clamps, then sheltered floods; relabels exterior-deck cells it takes.
3. Room rows are patched for the relabelled cells.
4. `placement()`: per-block statistics, using the zones so far.
5. Zones are cut into connected parts (one a zone, one a docked craft's bay).
6. `subgrid_zones()`, then `connectors()` (needs craft spaces and the rig grids), then `machinery_zones()`.
7. Rigs absorb nearby mechanisms and tool-rig machinery zones (a loop until nothing joins).

So there are three real dependencies, and everything else could run in any order:
- craft spaces need the rooms' exterior decks;
- connectors need craft spaces, room zones and the rig sub-grids;
- the rig merge needs sub-grid zones and machinery zones.

### Every hard call, with what decides it
**Room label (`rooms`), a first-match chain. Order matters: an earlier rule hides the later ones.**

| # | Label | Rule | Thresholds |
|---|---|---|---|
| 1 | hangar | big room with a hangar door in its walls, or a docked craft in it and a craft door | `SPLIT_M3` (24 cells), `CRAFT_DOOR_M` 5.0 |
| 2 | exterior: a zone, `docking bay` or `exterior deck` | leaky and enough cells beside open space; then inside votes of 4 or more name a zone | `EXTERIOR_SHARE` 0.35; the 4 is unnamed |
| 3 | airlock | a door out and a door in, small, weak top vote, no helm seat | `AIRLOCK_M3` (8 cells), `STRONG` 6 |
| 4 | hall | three or more doors, and half walked or sparse votes inside | 3 unnamed; `WALKWAY` 0.5, `HALL_DENSITY` 0.15 |
| 5 | top vote, else `passage` | blocks in the room 2 votes, on its walls 1 | the 2 and 1 are unnamed |

**Zone split (`_split`), for big rooms and rooms holding a "solo" block.**
- Claim radius `REACH_M` 5.0 m with linear fall-off; a helm seat counts `HELM_CLAIM` 3 times.
- A walked cell needs `WALK_CLAIM` 3.0 to join a zone, any other cell 1.0 (unnamed).
- `SOLO` kinds (medbay, bathroom, galley) keep the cells beside their block whatever the weights say.
- Parts under `MIN_ZONE_M3` (2 cells) join the neighbour they touch most, in at most 3 rounds (unnamed).
- Which rooms split at all: big, or a solo block in a hall, passage, engineering, cargo hold, quarters or office
  (an unnamed list in the code).
- The "rest" label for unclaimed cells is itself a chain: hangar, the exterior label, hall (two or more doors),
  else the room's label.

**Main bridge (`_main_bridge`).** Helm seat facing the bow 2, facing aside 1, other command block 1; the highest
score is the bridge, ties broken by size. All four numbers unnamed.

**Craft spaces (`craft_spaces`), four seed kinds in a fixed order, each claiming cells the later ones can't.**
- Open pad: an up-facing connector with `HEADROOM` 10 clear cells above; the deck floods on its own layer.
- Side port: a sideways connector with `BAY_APPROACH` 10 clear cells ahead, not sheltered, no craft docked.
- Clamp: a landing gear or magnetic plate whose pad doesn't face down.
- Sheltered flood: from connector fronts and docked craft cells, through cells with hull within `SHELTER_REACH` 10
  on `SHELTER_SIDES` 4 of 6 sides.
- Label: pad, else clamp is a docking bay, else dropped when mostly open above with no craft, else `open hangar`
  when roofed and at least `MIN_BAY` 32 cells, else `docking bay`. `OPEN_ABOVE` 0.5, `MIN_SPACE` 4.

**Connectors (`connectors`), a first-match chain:** craft, docking, link, apparatus, port (`APPROACH` 3),
unexplained.

**Machinery zones (`machinery_zones`).** Blocks of one zone within 2 cells of each other (unnamed) cluster;
`MACHINE_MIN` 2; command blocks out there count only with a helm seat.

**Sub-grid zones.** The top vote of the joint's subtree, no threshold at all: one voting block decides.

**Rig merge.** Mechanisms within 2 cells (`_near`'s default, unnamed) join, repeated until nothing does.

### What this changes in the proposal
- **25 named thresholds, and about 12 unnamed ones** (the vote weights 2 and 1, the exterior vote of 4, the hub's
  3 doors, the bridge scores, the cluster gaps of 2, the split's room list). The unnamed ones are as much
  judgement as the named ones and should become weights too.
- **The first-match chains are where confidence is lost.** A room that's 34 % beside open space and has three
  doors is never asked whether it's an exterior deck: rule 2 fails outright and rule 4 takes it. Each chain
  becomes "every rule scores, the best wins, and the runner-up and the margin are kept". A small margin is exactly
  where a correction from the owner, or the overview's prior, should decide.
- **The split is the hardest to soften.** It's a field computation over cells, not a rule. Proposed: leave it as a
  fact provider (the claim weights a cell and zone), and make the choices around it into hypotheses: whether the
  room splits at all, what the rest label is, whether a small part joins its neighbour.
- **Craft spaces claim cells in seed order.** The order is a judgement in disguise (a pad beats a sheltered
  flood). Proposed: every seed kind proposes its space, overlaps are resolved by score, not by who ran first.
- **Three parts are really measurements and can be ported unchanged:** placement statistics, the connected-part
  cut, `_craft_cells`.
- **Nothing here reads the walk beyond its cells.** The walk's main line (which rooms a route passes through)
  would be new evidence for halls and passages, and for the layout's relationships.

### Passes, revised from the read
| Pass | From | Produces | Reads |
|---|---|---|---|
| overview | new | class, kind, craft and door counts as priors | roles, counts, `_craft_cells` |
| mirroring | new | mirror planes by axis, exterior and interior apart, wall and floor blocks as armour | frame, air, shell |
| room kinds | `rooms` rules 1-5 | a scored label a room, with runner-up | air, networks (airlocks), walk, votes |
| zone split | `_split` and its choices | zones in a room | room kinds, votes, walk |
| bridges | `_main_bridge` | main bridge and auxiliary controls | zone split, frame |
| craft spaces | `craft_spaces` | pads, bays, open hangars | room kinds (exterior decks), frame |
| connectors | `connectors` | each connector's purpose | craft spaces, zones, rigs |
| machinery | `machinery_zones`, `subgrid_zones`, the rig merge | zones outside rooms | zones, modules |
| banks | new (the owner, 2026-10-08) | groups of like blocks with their arrangement | zones, frame, mirroring |
| placement | `placement` | the statistics | everything above; runs once, last |
| refinement | new | winners, reruns | all hypotheses, overview |

### Corrections from the owner (2026-10-08: at any pass, and used for tuning)
- A correction is a hypothesis with confidence 1 from the pass "owner", stored with the design (a sidecar beside
  the blueprint, as `grow.json` and `edits.json` are), keyed by what it's about: a room (its cells), a zone, a
  connector, a bank, the overview.
- Because every rule keeps its score and runner-up, a correction can be compared with what the pass said: "said
  hall by 0.08 over passage; corrected to passage". The set of these over the corpus is the tuning data.
- Tuning (`calibrate.py` already fits the analysis against the designs' titles): fit the weights so the passes
  agree with the corrections, and report what else moves. A correction must never be silently unlearned: after a
  fit, every stored correction is re-checked and the ones the passes still get wrong are listed.

### Banks as a pass (the owner, 2026-10-08; sketch only)
- Candidates: blocks of one family (or the bank kind's allowed families) on one grid, grouped by adjacency or a
  small gap, as `machinery_zones` groups voting blocks today.
- Described by: members and their types (mixed or not), the direction they serve (thrusters), the deck or zone
  they're in, and their arrangement: the extents of the group along forward, up and across give row (one long
  axis), flat cluster (two) or 3D cluster (three); the fill ratio and outline tell rectangle from oval.
- Mirroring decides the count: a group and its mirror twin are one bank with two halves or two banks. That is a
  knob, which is why the pass reads the mirroring pass.
- `adjust.py`'s thruster rows and `furnish.add_sun`'s rows would read these instead of working the rows out
  again on every build.

### Still not researched
- How often each rule is near its threshold over the corpus (needs the scores, so it falls out of the port).
- Stage timings on the large designs.
- `roles.py`'s judgements (class, role mix, sub-class): the overview pass wraps them, unread so far.
