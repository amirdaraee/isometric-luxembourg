# v2 specs

New here? [ARCHITECTURE.md](../ARCHITECTURE.md) explains how the parts fit together.

One short spec per part, each with numbered pass/fail checks. A check is a gate: the build stage that runs it fails
(non-zero exit) when it fails. Check ids are stable; a spec change that alters a check is a decision for the owner
at the next gate. Thresholds live in `v2/config/params.json`, not in the specs, so they are changed in one place.

Status of each check: **built** (implemented and run in Phase 0), **phase N** (written now, built with its layer).

| Spec | What |
|---|---|
| [obj.md](obj.md) | Private OBJ building source experiment |
| [conventions.md](conventions.md) | Words, units, tile format and the check numbering used by every spec |
| [camera.md](camera.md) | Projection and map-pixel coordinates (kept from v1) |
| [scene.md](scene.md) | The scene: terrain, water, buildings, trees, places |
| [sense.md](sense.md) | The anomaly rules: does the scene make sense, and the list for a person to look at |
| [photo-paint.md](photo-paint.md) | Buildings painted from the state model's photos, openings drawn over them (sample area) |
| [art-style.md](art-style.md) | The art style: a sunny comic by day, the blue hour at night; terraces and awnings |
| [fronts.md](fronts.md) | The buildings as their photos show them: the wall photos, what is read off them, the reader on the laptop |
| [front-reader.md](front-reader.md) | The network that reads every wall's openings, how sure it is, and its guard rails |
| [facades.md](facades.md) | Facade layout: floors and windows per wall |
| [transport-graph.md](transport-graph.md) | Roads, rail and tram graph with height profiles; transit matching |
| [structures.md](structures.md) | Bridges and the modelled viaducts |
| [checks.md](checks.md) | The checks framework and every G0 data check |
| [away.md](away.md) | Running stages on a rented machine: the job, its checks, the graphics card, the rules of a run |
| [palette.md](palette.md) | The one palette |
| [tiles-hosting.md](tiles-hosting.md) | Tile sets, versions and R2 hosting |
| [compositor.md](compositor.md) | The viewer's WebGL layer compositor |
| [three-viewer.md](three-viewer.md) | A trial: the map as geometry in three.js, turned and tilted freely |
| [ledger.md](ledger.md) | The spend ledger |
| [tunnel-view.md](tunnel-view.md) | Phase 3: the tunnel view (x-ray), code only |
| [landmark-cutaways.md](landmark-cutaways.md) | Phase 3: landmarks cut open in place ("slice of cake") |
| [layer-01-ground.md](layer-01-ground.md) … [layer-15-labels.md](layer-15-labels.md) | The 15 layers of PLAN_V2 section 5 |
