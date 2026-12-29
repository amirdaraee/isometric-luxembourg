# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@AGENTS.md

# Working in this repository

- **One folder.** Work in the main checkout on `v2`. Do not start a new worktree unless asked.
- **After moving or renaming anything,** run `.venv/bin/python -m v2.build commune g0 --list` and look that the stages
  `g0` needs are still `ok`. A key that changes means hours of building again.
- **Before a long build:** finish the code, run the unit tests, try it on `square`, and say how long it will take.
- **Before showing a picture,** look at it at three times its size, and mend or name what is wrong.
- **A finished step** has its tests run, its spec changed with it, and an owner's decision recorded in
  `research/v2/DECISIONS.md`.
- **What is where, quickly:**
  - what comes next, and known faults: `ROADMAP.md`
  - technologies, stages, layers, viewer files, address parameters: `v2/docs/ARCHITECTURE.md`
  - what was tried and dropped: `v2/docs/HISTORY.md`
  - all limits and settings: `v2/config/params.json`

## How version 2 fits together

`fetch_*` -> `scene_*` -> `layer_*` -> `release` -> viewer (`v2/web`). Stages are declared in `v2/build/stages.py` and run
by `v2/build/graph.py`.

- **A stage's folder is its key:** `data/v2/<area>/<stage>/<key>/`, hashed from its code, parameters, dependencies' keys,
  raw files and the area's outline. A changed input makes a new folder; a finished one is skipped.
- **The scene is the only source for drawing.** It is one description of the area in metres (EPSG:2169). A layer draws
  from it, never from another layer's pixels, in colours from `v2/config/palette.json`.
- **Every layer writes depth as well as colour.** The viewer puts tiles and vehicles together by depth, then adds shadows,
  light, night, weather and the art style in shaders (`v2/web/src/gl/`).
- **Checks are stages too:** `g0` the scene, `g1` the drawing and the viewer, `g3` those with the tunnel view and cutaways.
  A failed one stops what depends on it. An exception for one thing goes into `v2/data/exceptions.json` with its reason.
- **A release is never changed.** A fix is a new release; `v2.view` serves the newest.

## One test, one stage

```sh
.venv/bin/python -m pytest v2/build/tests/test_graph.py -k <name>              # one Python file or test
(cd v2/web && node --experimental-strip-types --test src/calendar.test.ts)     # one viewer file
.venv/bin/python -m v2.build square <stage> --force <stage>                    # build a stage again
```

CI runs only `src/*.test.ts` of the viewer; `npm test` also runs `src/sim/*.test.ts`, so run it before a pull request.
