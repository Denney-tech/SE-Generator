# What `verify.py` does not compare, and why

Everything else in the blueprint is compared field by field (numbers to a relative 1e-5).

| Left out | Why |
|---|---|
| Entity IDs | The game gives every block and grid a fresh ID on paste. IDs are replaced by stable keys (grid label and block min), so references between blocks (toolbars, event blocks, piston tops) are still compared. |
| `Owner`, `BuiltBy` | The player's identity; pasting reassigns ownership. Their *presence* follows the block type and is still written by the conventions. |
| `NumberInGrid` | The game's per-type placement counter. |
| Main grid world position and orientation | Where the ship was when saved. Sub-grid poses are compared relative to the main grid. |
| Blueprint author metadata | `DisplayName`, `WorkshopId`, `OwnerSteamId`: the author, not the ship. |
| Default sub-grid names | A grid the owner never named is called "Large Grid <n>" with a number the game picks; any such name matches. |
| Inventory contents and `nextItemId` | Checked against the loadout rules instead (the owner allowed stock to vary within rules); the III must pass the same rules. `nextItemId` counts every item ever stowed, so it goes with the contents. |
| Conveyor line direction | A line and its reverse are the same line. Which end the game calls the start depends only on the order the blocks were built in. |
| Owner-added supplies in the III's inventories | The owner asked for radiation kits as basic supplies in every variant (loadouts.ADDED). The IIIa must carry them; the III, saved before, is checked with `reference=True` and may lack them. |
| Owner-approved changes (`verify.APPROVED`) | Fields the owner changed on purpose: the gravity field reaches the stern catwalks (50 m deep, the III 30 m). verify.py lists them as approved changes rather than failing them. |
