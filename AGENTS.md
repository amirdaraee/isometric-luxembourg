# Repository Guidelines

Two maps live here. **Version 2** (`v2/`, branch `v2`) is where the work is. **Version 1** (`web/`, `pipeline/`, branch
`main`) is live on isometric.lu and only kept running. Unless a task names version 1, it is about version 2.

## Project Structure

- `v2/` holds the build (`build/`), data and scene (`data/`), drawing (`layers/`), checks (`checks/`), settings
  (`config/`) and the WebGL2 viewer (`web/`). Start with `v2/README.md`; `v2/docs/ARCHITECTURE.md` says which file does what.
- `v2/docs/specs/` holds each part's rules and numbered checks. Read a part's spec before changing it, and change the
  spec with the code.
- `web/` is version 1's React and OpenSeadragon viewer, `pipeline/` its Python pipeline. See `docs/V1.md`.
- `research/` holds notes and sources; `research/v2/DECISIONS.md` the owner's decisions, dated and in their words.
- `data/` (raw downloads, everything built), tiles, renders and model weights stay out of Git.
- `docs/archive/` and the `PHASE*_REPORT.md` files are records: do not update them, and do not take them as current.

## Version 2: Commands

From the repository's root, with Python 3.12 and Node 22.18+:

- `uv venv .venv -p 3.12 && uv pip install -p .venv/bin/python -r v2/requirements.txt` installs.
- `.venv/bin/python -m v2.build <area> <stage>` builds a stage and what it needs. Areas: `square` (smallest), `test`,
  `centre`, `commune` (the city). Add `--list` to see what is built.
- `.venv/bin/python -m v2.view test` serves the map at `http://localhost:5174`.
- `.venv/bin/python -m pytest v2` runs the unit tests (under a minute).
- From `v2/web/`: `npx tsc --noEmit` and `npm test`. A screenshot: `node scripts/shot.mjs "?hour=13" out.png`.

## Version 2: Rules

- **Mend a fault where it is made,** in the data or the layer, by a general rule with a check. Never patch a picture.
- **No light, shadow or moving thing in a tile.** The viewer adds them.
- **Checks are gates.** Do not loosen a limit in `v2/config/params.json` to make a build pass.
- **Any edit to a module in `v2/layers/`, even a comment, redraws the layers:** hours for the test area. Finish the
  code first, then build.
- **The city is large.** Do not load the whole commune's scene on a laptop (over 14 GB). Use `V2_WORKERS=1` for large
  areas on macOS, and try things on `square` first.
- **Do not move or delete anything in `data/`** without asking: some of it took hours or money to make.
- **Paid runs** (rented machines, paid APIs) need the owner's yes to a stated price, a cap, and a deadline at which the
  machine deletes itself.
- **Data needs an open licence** that allows what the map does with it. Record it in `v2/docs/DATA.md`.

## Version 1: Commands and Rules

- From `web/`: `npm ci`, `npm run dev` (`http://localhost:3000`), `npm run build`, `npm run preview`. The map needs
  locally generated tiles in `web/public/tiles/`.
- From `pipeline/`: `uv venv && uv pip install -r pyproject.toml` with Python 3.11+. Version 2's buildings' paint runs in this
  environment too.
- Register optional features in `web/src/features.ts` and test them with `?off=yourFeature`. Load public files through
  `asset()`, and animate through the shared clock in `frame.ts`.
- Tests are `*.test.ts` files run directly, for example `node src/scene.test.ts`; `CONTRIBUTING.md` lists them.

## Coding Style

Two spaces for TypeScript, four for Python. camelCase for TypeScript functions, PascalCase for React components,
snake_case for Python. No formatter is set up: match the code nearby. In version 2, a module's docstring names its spec.

## Commits and Pull Requests

Short subjects with an optional topic, such as `Viewer: fix zoom over labels`. One topic per pull request, with what
changed, the checks run, and screenshots for visible changes. Version 2's go into `v2`, version 1's into `main`. Open an
issue before a large change.

## Secrets

Keys live in `pipeline/.env` and `~/.runpod/config.toml`. Never print one, or put one into code, documents or logs.
