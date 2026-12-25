# SE Generator

A generator for Space Engineers grids: ships, stations, ground bases and rovers. It reads a blueprint, works out how it
is laid out, and rebuilds, stretches or changes it by turning knobs, with a live 3D viewer to see the result.

- **Needs:** Space Engineers, installed, and Space Engineers Offline (`~/Projects/SE-Offline`), which runs the game's
  own code headless. The game's data, models, textures and shaders are read from the install. None of them are in this
  repository.
- **Set up:** `uv sync`, then `python -m generator doctor`.
- **Run the viewer:** `python -m generator serve`
- **In C#:** the generator is being moved to C#, on the game's own classes. Build Space Engineers Offline, then
  `dotnet build -c Release src/SEGenerator`; the program is `src/SEGenerator/bin/Release/SEGenerator.exe`. Run without
  arguments it lists its commands: `serve` runs the same viewer. New features go there; the Python gets fixes only.
- **Tests:** `python research/tools/run_tests.py`. Some need blueprints that are only on the owner's computer (`local/`,
  the Workshop folder); blueprints are never committed.
- **Aims, design notes and the research:** `research/README.md`. The plan and every decision: `research/plan.md`.

## License

Apache License 2.0 (`LICENSE`, `NOTICE`). Space Engineers and everything in it are Keen Software House's: none of its
code, models or textures are in this repository, and running this needs your own copy of the game. The Workshop designs the
research measures are their creators' work: only the figures are here.
