# Repository Guidelines

## Project Structure

- `main` contains the v1 site. For v2 work, use a checkout containing `PLAN_V2.md` and follow `v2/README.md`. The commands below target v1.
- `web/src/` holds the React and OpenSeadragon viewer. Look in `components/` for UI and map layers, `sim/` for traffic, and `sky/` for weather and flights.
- `web/public/` contains viewer data, events, and landmark assets. The map needs locally generated tiles in `web/public/tiles/`.
- `pipeline/` renders, paints, checks, and tiles the city. `research/` holds source notes and credits. Keep `data/`, tiles, renders, and model weights out of Git.

## Build and Development

From `web/`, use Node 22.18+ and run these commands.

- `npm ci` installs locked dependencies.
- `npm run dev` starts Vite at `http://localhost:3000`.
- `npm run build` type-checks and builds `dist/` using `.env.production`.
- `npm run preview` serves the build. Verify that disabled features disappear from the UI.

From `pipeline/`, run `uv venv && uv pip install -r pyproject.toml` with Python 3.11+.

## Coding Style and Viewer Conventions

Use two spaces for TypeScript and four for Python. Name React components in PascalCase, TypeScript functions in camelCase, and Python modules and functions in snake_case. Match nearby formatting. No formatter or lint script is configured.

Register optional features in `web/src/features.ts` and test with `?off=yourFeature`. Load public assets through `asset()` and subscribe to the shared clock in `frame.ts` for animation.

## Testing

From `web/`, run `npx tsc --noEmit` and `npm run build` to match CI. Place `*.test.ts` scripts beside the code and run them directly, for example `node src/scene.test.ts`. See `CONTRIBUTING.md` for the full list. With road masks available, check alignment using `node src/sim/roadfit.test.ts 5 0.75 --min 95`.

## Commits and Pull Requests

Use short, descriptive subjects with an optional topic prefix, such as `Viewer: fix zoom over labels`. Open an issue before major pipeline changes, new layers, or events. Keep each PR focused on one topic, link any related issue, describe the change and checks performed, and include screenshots for visible changes.
