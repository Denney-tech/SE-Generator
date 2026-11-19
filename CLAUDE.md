# SE generator (branch `se-generator`)

One engine for Space Engineers grids: ships, stations, ground bases and rovers, large and small grid, with
sub-grids as modules. It runs on knobs, reverse-engineers a loaded blueprint into those knobs, reproduces it at a
chosen fidelity, and shows it all in a live 3D viewer.

- **Aims, dependencies and the research index:** `research/README.md`.
- **The plan and every owner decision since 2026-09-29:** `research/plan.md`. It is over 5,000 lines, so grep it
  for the topic and read only the matching sections; never read it whole.
- **The OFSV rules are research data here, not rules.** The III branch's former CLAUDE.md is
  `research/from-ofsv-iii/design-rules.md`, the IV–VI branch's rules are in `research/from-ofsv-iv-vi/`, and
  `research/rules-classification.md` sorts both into universal, class, style knob and III-specific. The two OFSV
  branches (`reverse-engineer-ofsv_iii`, `ofsv-iv-vi`) stay isolated from each other.
- **Current design briefs:** `research/ofsv-fleet-spec.md` (OFSV IV–VI from the generator),
  `Action-VI-Freighter-generator-brief.md` and `Lormar-Refinery-Station-generator-brief.md` (the Google AI plans
  beside them stay unchanged).

## Before designing a feature

Grep `research/*.md` (and `plan.md`'s queued and decision sections) for earlier research and the owner's decisions
on the topic. Cite what you find, build on it, and ask only what is still open.

## Commands (`python -m generator <cmd> --help` for each)

- `doctor`: checks the game install, Space Engineers Offline (`~/Projects/SE-Offline`) and the Workshop folder.
- `serve --port 8765 --shared-instance --host 0.0.0.0`: the owner's shared viewer on the LAN (no sign-in).
  `serve` refuses to start when port 8765 already answers.
- `shared show <SOURCE | file:<abs path>> [--room N]`: loads a design in every open page.
- `reproduce <src> --fidelity F [--target k=x1.5] [--stage s=F] [--auto ...]`: exit code 3 means a target
  paused, with a report. Every `reproduce` publishes to the shared instance.
- `analyse <src> | --corpus`, `calibrate --write`, `gamedata refresh | check`, `replay [FILE]`, `shot`,
  `validate`, `sketch`, `catalogue`.
- Tests: `research/tools/*_test.py`; the viewer's build-mode tests are `research/tools/bm_*.py`.
- Before new work, run the III regression: `reproduce corpus:3360816659 --fidelity 1` must match every block.

## The owner's working rules

- **Features before testing.** Keep building down the plan and commit finished pieces. Don't pause for the owner's
  in-game testing, but say plainly what is untested in game.
- **Batch to-do items.** Spec every open item in one combined request and one test, then fix until all pass
  together. Push the current build to the shared viewer whenever there is something to look at.
- **Preferences are knobs.** An objection about one design becomes a knob with a class default, never a hard
  engine rule.
- **Fallbacks warn.** A placement that can't take its preferred place still places, and calls `Site.warn_off(...)`
  naming only knobs that would really help. Growing the hull to fit is opt-in (`--stretch ...:moulded:fit`).
- **Show, then ask.** When a question rests on corpus statistics, load one or two of the least clear examples on
  the shared instance first and name them. After any `reproduce`, re-show what the owner was reviewing.
- **Regenerated sketches** needn't be byte-identical when the diff is an improvement. Report the diff, and never
  overwrite an installed sketch without asking (it may hold hand edits).
- **Viewer problem reports:** read the end of `build/generator/viewer/builds.jsonl` and `last-request.json` first,
  then reproduce with `replay`.
- **Standalone app later:** the host should eventually need no Python, Node or browser, and server mode stays.
  Flag any choice that makes bundling harder. Game and mod definitions are read from the install, and caches refresh
  when the game or the blueprint's mods change.
- **Others' content stays out of git.** Corpus blueprints and the game's grids are read in place or cached in
  `build/`, never committed.
- **Clean up processes.** Headless browser runs use `shot.close_browser(proc, profile)` with their own
  `--user-data-dir`; afterwards, count the leftover browser processes and confirm none remain. Stop only this
  project's own servers and scripts (match the command line), never every `python.exe`.
