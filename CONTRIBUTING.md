# Contributing

Thanks for helping draw Luxembourg. Issues and pull requests are welcome. Small fixes can go straight to a pull
request. For bigger changes, such as a new layer, a new event or a pipeline change, please open an issue first so
we can agree on the approach.

## Two versions

**Version 2** (`v2/`, branch `v2`) is where the work is: send its pull requests to `v2`. **Version 1** (`web/`,
`pipeline/`, branch `main`) is live and gets fixes only: send those to `main`.

| Folder | What | In git |
|---|---|---|
| `v2/` | Version 2: build, scene, layers, checks, viewer ([v2/README.md](v2/README.md)) | yes |
| `web/` | Version 1's viewer: React, Vite, OpenSeadragon, three.js | yes |
| `web/public/data`, `events`, `landmarks` | Small data version 1 loads; version 2 uses its places and landmark cards | yes |
| `web/public/tiles/` | Version 1's map tiles: build output, hundreds of MB | no |
| `web/public/live`, `style-test` | Local work-in-progress pages, never published | no |
| `web/worker/`, `web/feedback-worker/` | Cloudflare Workers: tiles from R2; visitors' notes | yes |
| `pipeline/` | Version 1's Python: 3D render, guides, painting, tiles | code only |
| `research/` | Notes and sources about the city, and version 2's decisions | text only |
| `docs/` | Version 1's guide, screenshots, old plans | yes |
| `data/` | Raw downloads and everything built (many GB) | no |

## Working on version 2

Set it up as [v2/README.md](v2/README.md) says, and read the [spec](v2/docs/specs/README.md) of the part you change.

    .venv/bin/python -m pytest v2                      # unit tests, under a minute
    cd v2/web && npx tsc --noEmit && npm test          # the viewer
    .venv/bin/python -m v2.build square release        # try a change on the smallest area
    .venv/bin/python -m v2.build test g1               # the checks on real data, for a change to the drawing or the viewer

- **Mend a fault where it is made,** in the data or the layer that made it, with a rule that holds everywhere and a
  check for it. Finished tiles are never edited.
- **Tiles hold no light, no shadow and nothing that moves.** The viewer adds them.
- **Checks are gates.** A limit is not loosened to make a build pass; a true exception goes into
  `v2/data/exceptions.json` with its reason.
- **The spec changes with the code.** Check numbers stay the same.
- **Mind what an edit costs:** any change in `v2/layers/`, even to a comment, has the layers drawn again.
- **New things in the viewer** get a switch for `?off=`, and a test beside the code.

## Working on version 1's viewer

    cd web
    npm install
    npm run dev                 # http://localhost:3000, every feature switched on
    npm run build               # the public release in web/dist (switches from .env.production)
    npx vite preview --port 3001   # check that build: no buttons or rows for switched-off features

You need the tiles in `web/public/tiles/` to see the map. Build them with the pipeline (see [docs/V1.md](docs/V1.md)).

Before a pull request, run the checks (Node 22.18 or newer runs the TypeScript tests directly):

    npx tsc --noEmit -p .
    node src/scene.test.ts                      # time, season, Christmas and event controls
    node src/calendar.test.ts                   # event dates
    node src/sim/traffic.test.ts                # traffic simulation
    node src/components/transit.test.ts         # trams and trains
    node src/sky/weatherCore.test.ts            # weather
    node src/sky/flights.test.ts                # planes
    node src/sim/roadfit.test.ts 5 0.75 --min 95   # cars on the painted roads (needs the road masks)

Useful test parameters in the address (see `web/src/testParams.ts`): `?hour=21.5`, `?season=winter`,
`?date=2026-12-24`, `?weather=rain:0.8`, `?event=schueberfouer`, `?seed=42`, `?roaddebug`, and `?on=perfHud` for a
frame-time readout. `npm run perf` measures start-up and frame times on a desktop and a phone profile.

- **New optional features need a switch.** Add a key to `DEFAULTS` in `web/src/features.ts` with a one-line
  comment, and check it with `on("yourFeature")` where the feature is drawn. Test it with `?off=yourFeature`.
  A feature that is not ready for the public goes into `VITE_FEATURES_OFF` in `web/.env.production`.
- **Animate through the frame clock** (`web/src/frame.ts`, `subscribe`), not your own `requestAnimationFrame`
  loop, and don't put per-frame state in React state: the map moves sixty times a second.
- **Load public files through `asset()`** from `web/src/config.ts`, never as a bare `"/data/..."` path. That way
  the site also works under a sub-path such as `https://<user>.github.io/isometric-luxembourg/`.
- Map positions are in map pixels (the full mosaic). Convert to the screen through the base image, with
  `map.current.toScreen()`, not through the OpenSeadragon viewport. The viewport stops working once extra map
  versions are layered on.
- Keep the UI accessible: real buttons, `aria-pressed` on toggles, and labels on icon buttons.

## Working on version 1's pipeline

    cd pipeline
    uv venv && uv pip install -r pyproject.toml

- **GPU work runs on rented machines (RunPod).** Every pod script has a deadline watchdog that stops the pod.
  Keep that pattern. Painting and training scripts are in `pipeline/gpu_train/`, and `NOTES.md` there records
  what went wrong before and why.
- **Paid API calls** (the drawing service in `pipeline/style`, `night` and `events`) log their cost to
  `data/work/style/openai_spend.json` and take a spending cap as an argument. Keep the cap.
- **Base art rules:** nothing that moves is painted in (no cars, trams, trains, people or birds). Water is flat,
  trees are summer, and daytime shadows are baked in. Night and the seasons are separate painted versions, and
  moving things are live layers in the viewer.
- After painting, run `water_check.py` and look at the seams. Check bridges by eye: the Red Bridge's deck is grey
  and only its sides are red.

## Secrets

API keys live in `pipeline/.env` (OpenAI) and `~/.runpod/config.toml` (RunPod). Both are outside git. Never
paste a key into code, docs, logs or an issue. If one leaks, rotate it.

## Reporting a problem

Open an issue on [GitHub](https://github.com/amirdaraee/isometric-luxembourg/issues) with what you saw, what you
expected, and a link to the view: every view has its own address (`#x,y,zoom`), so the share button gives the
exact spot. Add the browser and device, and a screenshot for anything visible. On the site itself, "Mark a spot"
sends a private note about a place on the map.

## Licences and credits

Code is MIT. The art (the painted map, the drawings and the statues) is CC BY-NC 4.0 ([LICENSE-ART.md](LICENSE-ART.md)):
contributions to the art are accepted under the same licence, and the art may not be used commercially.

All map data must have an open licence that allows redistribution. Credit it in the README table, in
[v2/docs/DATA.md](v2/docs/DATA.md) for version 2, and in the viewer's "About and credits" panel. Landmark photos must come with author, licence and source, which the card
shows. Don't add photos without a clear licence.

## Commits and pull requests

- One topic per pull request, with a short description of what changed and how you checked it. Add a screenshot
  for anything visible.
- Don't commit tiles, renders, datasets, model weights or anything from `data/`.
