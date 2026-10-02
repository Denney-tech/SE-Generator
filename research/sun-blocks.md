# Sun blocks: how builders place them (calibration survey)

`research/tools/sun_survey.py` over the analysed blueprints (corpus, sample, game set; never the owner's
local blueprints). 574 sun blocks in 121 designs.

- **by kind:** {"solar panel": 458, "oxygen farm": 91, "algae farm": 25}
- **by grid:** {"sub-grid (rotor)": 19, "main": 466, "docked": 53, "sub-grid (hinge)": 20, "sub-grid (piston)": 16}
- **main: facing:** {"down": 114, "up": 130, "forward": 67, "back": 62, "right": 53, "left": 40}
- **main: surface:** {"top": 160, "inset": 86, "bottom": 50, "end": 100, "side": 70}
- **main: backing:** {"nothing": 206, "light armour": 99, "thrusters": 37, "conveyors": 28, "heavy armour": 10, "trusses, pipes and beams": 9, "cargo": 8, "gas": 8, "windows": 8, "catwalks": 7}
- **main: in a row:** 0.39
- **main: facing by surface:** {"top": {"down": 57, "up": 103}, "inset": {"up": 12, "forward": 8, "back": 19, "down": 29, "left": 7, "right": 11}, "bottom": {"down": 28, "left": 3, "up": 15, "right": 4}, "end": {"forward": 58, "back": 42}, "side": {"right": 38, "left": 30, "back": 1, "forward": 1}}
- **designs: facings used:** {"down": 23, "up": 31, "back+forward": 1, "down+up": 6, "down+forward+up": 2, "left+right+up": 1, "down+left+right+up": 1, "forward+up": 1, "back+forward+left+up": 1, "right": 13, "forward": 4, "back": 9, "left+up": 1, "down+left": 1, "left": 10, "down+left+right": 1, "down+right": 2, "back+left": 1, "right+up": 1, "left+right": 2, "back+up": 1}
- **designs with trackers:** ["corpus:1941591042", "corpus:3607699942", "corpus:3608265210", "sample:3631049268", "sample:3689082536", "sample:3729890206", "sample:3766685311"]
- **by kind: facing:** {"solar panel": {"down": 78, "up": 99, "forward": 59, "back": 59, "right": 34, "left": 23}, "oxygen farm": {"up": 18, "forward": 4, "down": 29, "right": 18, "left": 17, "back": 3}, "algae farm": {"up": 13, "down": 7, "forward": 4, "right": 1}}

## What it says (2026-10-02)
- **Facing is style, not a rule:**
  - Sun blocks face any way. Builders lay them flush on a surface, facing out of it.
  - On the roof they face up or down (two-sided, so the sign is taste: 103 up, 57 down).
  - On the bow or stern they face forward or back; on the sides, left or right.
  - The III's flat up and down panels are its style.
- **One surface per design, mostly:** most designs use one facing for all their sun blocks
  (31 up, 23 down, 13 right, 10 left, 9 back, 4 forward); a few mix.
- **Where:** 81 % on the main grid, 9.6 % on sub-grids, 9 % on docked craft.
  - 39 on rotors and hinges: sun trackers in 7 designs, the Stellar Horizon among them. That's a
    module, Phase 5.
  - 16 on pistons.
- **Hanging is common:** 44 % have nothing solid behind them; arrays hang off edges and frames.
  - Rows: 39 % share an edge with one of their own.
  - Arrays often end in the triangular corner panels (the C22 merchant: a 2 × 4 array capped at
    both ends).

## How the generator uses it (`stages/furnish.py add_sun`)
- **Any outer surface:** a sun block may lie flush on top, bottom, sides, bow or stern.
  - Its panel lies along the surface's normal, the sign as the design has it on that surface,
    else outward.
- **Preference:**
  1. continuing a row of the same block;
  2. the surfaces the design's own sun blocks use;
  3. their plane;
  4. the corpus order: up, down, forward, back, right, left.
- **Support:**
  - Half its cells must sit on solid faces. That's the owner's rule: nothing may look detached.
  - **Except when the design hangs its own:** when most of the source's sun blocks hang, a new
    one may hang too, but only edge to edge with its own row.
- **Not yet:**
  - growing a capped array (moving the corner panels outward);
  - sun trackers on sub-grids (Phase 5 modules).
