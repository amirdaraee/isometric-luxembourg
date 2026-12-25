# Isometric Luxembourg v2

The whole City of Luxembourg as a layered isometric map, built from the data: ACT's 3D buildings, terrain and
LiDAR and OpenStreetMap are the truth, art is held to them, light comes from code (PLAN_V2.md). v1 keeps running
on `main` until v2 is better everywhere. This folder is Phase 0, "Foundation": the build graph, the data, the scene
and transport graph with their checks, the specs and the spend ledger. No GPU and no paid service is used.

## Layout (PLAN_V2 section 12)

```
v2/
  config/     areas (test, commune, the 24 quarters), camera, sun, palette, layer registry, params (every threshold)
  data/       fetch/ (downloads), scene/ (terrain, water, buildings, facades, trees, places, transport graph,
              transit, structures), structures/ (the hand-modelled viaducts, as data)  -> <data>/v2/ (gitignored)
  layers/     one module per layer (phase 1)
  checks/     the checks framework and every check; all are build gates
  build/      the build graph (graph.py), its stages (stages.py), the command (python -m v2.build), reports
  web/        the v2 viewer with the layer compositor (phase 1)
  docs/       specs/ (one per layer and part), DATA.md (sources and licences), PHASE0_REPORT.md, img/, results/
  ledger/     spend ledger: budget.json, spend.jsonl, ledger.py
```
Tests sit next to what they test (`*/tests/`); `pytest.ini` makes `python -m pytest v2` find them all.

## Running

```sh
uv venv .venv -p 3.12 && uv pip install -p .venv/bin/python -r v2/requirements.txt
export ISOLUX_DATA=/path/to/repo/data       # where data/raw (v1's downloads) lives; v2 writes data/v2
.venv/bin/python -m v2.build test           # build the test area to gate G0: fetch, scene, checks, previews
.venv/bin/python -m v2.build test --list    # every stage, its status and its output folder
.venv/bin/python -m v2.build commune scene_transport check_transport_profiles
.venv/bin/python -m pytest v2               # unit tests (no downloads, about a second)
.venv/bin/python -m v2.ledger.ledger status
.venv/bin/python -m v2.build test g1         # phase 1: the code layers, the viewer's data and every G1 check
.venv/bin/python -m v2.view test            # the viewer: http://localhost:5174/ (Node 22+; installs its packages once)
# phase 2, the bake-off (PLAN_V2 section 7; docs/PHASE2_REPORT.md, docs/PHASE2_QUOTE.md)
.venv/bin/python -m v2.build test g1         # method A (params.json art.method = "a"), with every G1 check and L5.2
.venv/bin/python -m v2.bakeoff register a     # put the release into the bake-off viewer
.venv/bin/python -m v2.view test --bakeoff --port 5175   # A, B and C side by side at fixed views
.venv/bin/python -m v2.bakeoff status         # B and C's paid jobs, their quotes, and whether the owner approved them
```

Phase 3 (gate G2 chose method A; `docs/PHASE3_REPORT.md`):

```sh
.venv/bin/python -m v2.build test g3         # the richer code art with every G1 check, the tunnel view (X1-X8), the cutaways (K0-K6)
.venv/bin/python -m v2.view test             # add ?xray (tunnel view) or ?cutaway (landmark cutaways) to the address
                                             # ?review: right-click a place to write a note on it (compositor.md, design 7)
.venv/bin/python -m v2.build.sheets <before release folder> <after release folder>   # before/after sheets in docs/img
V2_DETAIL=1 .venv/bin/python -m v2.build test g3   # a quick draft: the art at one pixel per map pixel (the default is 2)
```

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

- `test`: Grund, Pfaffenthal and the Bock, 1.57 km² (PLAN_V2 section 4), drawn around every hard case:
  `config/areas/test.geojson`.
- `commune`: the City of Luxembourg's administrative boundary (OSM relation 407489, 51.7 km²) and its 24 quarters:
  `config/areas/commune.geojson`, `commune_quarters.geojson` (written by `python -m v2.data.fetch.boundary`).

## Where things are explained

- Plan and principles: `PLAN_V2.md`; owner decisions: `research/v2/DECISIONS.md`; v1's lessons: `research/v2/V1_RETRO.md`.
- Specs and checks: `docs/specs/README.md`. Data sources and licences: `docs/DATA.md`.
- What Phase 0 built and the gate G0 results: `docs/PHASE0_REPORT.md` and `docs/results/g0_<area>.json`.
