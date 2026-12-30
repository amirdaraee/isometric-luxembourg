# Isometric Luxembourg v2

The whole City of Luxembourg as a layered isometric map, drawn by code from open data: the state's 3D buildings,
terrain and LiDAR, and OpenStreetMap. Light, seasons and everything that moves are made in the browser.

**State (30 December 2026)** — The approved test area is preserved. The whole-city front view is archived
in private R2. [Restore the latest preview or download the map](docs/PRIVATE_FRONT.md).
Layer checks found faults. See the [roadmap](../ROADMAP.md) for validation and parallel corrections.
Version 1 stays live.

This page is how to run it. How it works: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Layout

```
v2/
  config/     areas, camera, sun, light, palette, layer registry, params.json (every setting and check limit)
  data/       fetch/ (downloads), scene/ (from raw data to one description of the city), structures/ (surveyed by hand)
  layers/     the drawing: one module or more per layer
  checks/     every check; all are build gates
  build/      the build graph, its stages, the command, reports, jobs for rented machines
  web/        the viewer (TypeScript, WebGL2)
  docs/       ARCHITECTURE.md, HISTORY.md, DATA.md, specs/, the phase reports, img/, results/
  ledger/     what was spent, and the caps
  bakeoff/    the art methods that were tried and set aside
```
Tests sit next to what they test (`*/tests/`, `*.test.ts`).

## Setting up

```sh
uv venv .venv -p 3.12 && uv pip install -p .venv/bin/python -r v2/requirements.txt
(cd pipeline && uv venv && uv pip install -r pyproject.toml)    # version 1's environment: the buildings' paint runs in it
```

- **Node 22.18+** for the viewer; its packages are installed the first time it is started.
- **Raw data** in `data/raw`: the 3D buildings and the timetable are version 1's downloads ([docs/DATA.md](docs/DATA.md)). The rest is
  fetched by the build. `ISOLUX_DATA` names another data folder; the default is `data/` in the repository.
- **PyTorch and transformers** for the stages that read the wall photos, in a Python of their own named by
  `V2_TORCH_PYTHON` ([docs/specs/front-reader.md](docs/specs/front-reader.md)).

## Running

```sh
.venv/bin/python -m v2.view test             # look at the newest drawing: http://localhost:5174/
.venv/bin/python -m v2.build test --list     # every stage, whether it is built, and its folder
.venv/bin/python -m v2.build test g0         # the scene and its checks
.venv/bin/python -m v2.build test release    # the drawing and the viewer's data
.venv/bin/python -m v2.build test g1         # every check of the drawing and the viewer
.venv/bin/python -m v2.build test g3         # g1, the tunnel view and the cutaways
.venv/bin/python -m v2.ledger.ledger status  # money spent and the caps
```

| Variable | What |
|---|---|
| `V2_WORKERS` | processes per stage (default: params.json `workers`, 2); 1 for a large area on macOS |
| `V2_HEADING` | 0 (default) to 3: which of the four views is drawn |
| `V2_DETAIL` | 1: a quick draft; the default, 2, is what is shown |
| `ISOLUX_DATA` | the data folder |
| `V2_TORCH_PYTHON` | the Python with PyTorch |

Before/after pictures of two releases: `python -m v2.build.sheets <before> <after>`. The parameters of the viewer's
address (`?hour=`, `?season=`, `?xray`, ...): [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#the-viewer).

## Testing

```sh
.venv/bin/python -m pytest v2                      # under a minute, no downloads
cd v2/web && npx tsc --noEmit && npm test          # the viewer
```
Both run on GitHub for every pull request. The checks on real data are stages of the build.

**Draft and fine builds** (`docs/specs/camera.md` "Art pixels"). `config/camera.json` "detail" is the number of art
pixels across one map pixel: 2 (fine, 0.0625 m a pixel) is the default and what is shown and published; `V2_DETAIL=1`
builds a draft at 0.125 m a pixel for day-to-day work. The drawing, its line weights, the viewer's addresses and
labels are the same at both; each keeps its own output folders. On the test area the fine layers take about three
times the draft's time and bytes.

## The build graph

`python -m v2.build <area> [stage ...]` builds the stages and everything they need, in order (default target:
`g0`). Each stage's output folder is `<data>/v2/<area>/<stage>/<key>/` (shared downloads: `<data>/v2/_shared/`),
where the key hashes the stage's code, its parameters (from `config/params.json`), its dependencies' keys, the
fingerprints of the raw files it reads and the outline of its area (redraw `config/areas/<area>.geojson` and the
area is built anew; the words in that file are no part of the key). A stage that draws tiles takes the palette
without the paints only the models use, and the light without the groups only the viewer reads
(`build/stages.py` MODEL_PAINTS, VIEWER_LIGHT): a statue's colour or a shadow's strength is a new release, not
165 minutes of tiles. So:
- **versioned:** a changed input makes a new folder; old versions stay until cleaned;
- **resumable:** a stage whose folder holds a manifest with status "ok" is skipped; work happens in a temporary
  folder renamed when complete;
- **manifests:** every folder has `manifest.json` (inputs hash, code hash and git version, params, deps, raw inputs,
  files, bytes, seconds, summary);
- **gates:** a check stage that fails is recorded as "failed", nothing downstream of it runs, and the command exits
  1. Fix the layer or data that made the failure; there is no stage that edits finished outputs (check N1–N2).

Heavy stages run one at a time and use at most `params.json` "workers" (or `V2_WORKERS`) cores.
On Linux the workers that draw tiles are forked from a process that has loaded the scene, so they share one copy of it
and a city fits in memory with any number of them. On macOS a forked process can crash in the system's maths library,
so there each worker loads its own (`V2_WORKERS=1` for a big area). A layer's zoom levels are made by the same number
of workers. Both ways write the same files (`layers/tests/test_tiles.py`).

## Areas

| Area | What | Drawn |
|---|---|---|
| `square` | Place Guillaume II, 190 x 230 m: for trying things | yes |
| `test` | the old town's edge, Grund, Pfaffenthal and the Bock: every hard case in one place | yes, approved 25 Dec 2026 |
| `centre` | the centre | once, on 7 Dec 2026, before the buildings' paint; no longer on disk |
| `commune` | the whole city, 51.7 km², 24 quarters | its data only |

The outlines are in `config/areas/*.geojson`.

## Where things are explained

| | |
|---|---|
| How it works, and which file does what | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Rules and checks of each part | [docs/specs/README.md](docs/specs/README.md) |
| Data sources and licences | [docs/DATA.md](docs/DATA.md) |
| What was tried, kept and dropped | [docs/HISTORY.md](docs/HISTORY.md) |
| Plan and principles | [PLAN_V2.md](../PLAN_V2.md) |
| The owner's decisions; version 1's lessons | [DECISIONS.md](../research/v2/DECISIONS.md), [V1_RETRO.md](../research/v2/V1_RETRO.md) |
