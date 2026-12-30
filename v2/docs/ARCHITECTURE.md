# How version 2 works

The technical guide: from open data to the map in the browser, and which file does what. It takes the place of the
READMEs that stood in `v2/layers` and `v2/web`. How to run things is in [v2/README.md](../README.md); the exact rules
and numbered checks of each part are in the [specs](specs/README.md).

1. [In short](#in-short)
2. [Technologies](#technologies)
3. [The build graph](#the-build-graph)
4. [The scene: what is where](#the-scene-what-is-where)
5. [The buildings' fronts and paint](#the-buildings-fronts-and-paint)
6. [The layers: how it is drawn](#the-layers-how-it-is-drawn)
7. [The release: what the browser loads](#the-release-what-the-browser-loads)
8. [The viewer](#the-viewer)
9. [The checks](#the-checks)
10. [Other machines](#other-machines)
11. [What the whole city still needs](#what-the-whole-city-still-needs)

## In short

```
open data ──> scene ──> layers ──> release ──> viewer
 (fetch_*)   (scene_*)  (layer_*)   (release)   (v2/web)
                 │          │           │
                 └──── checks: a failed one stops the build ────┘
```

- **The data is the truth.** Buildings, ground, roads and trees stand where the state's surveys and OpenStreetMap put
  them. Nothing is moved to fit a picture.
- **No image model draws the map.** Every tile is drawn by our own code. Small vision models only *read* the state's
  photos: which openings a wall has, what its colour is.
- **Light is not in the tiles.** Sun, shadows, dusk, night, seasons, snow and weather are computed in the browser.
- **Every layer knows its depth,** so a tram goes behind a house and into a tunnel by itself.

## Technologies

| Part | With | For |
|---|---|---|
| Build | Python 3.12, a build graph of our own (no framework) | stages keyed by their inputs, versions, gates |
| Geometry | numpy, scipy, shapely, pyproj, lxml, mapbox-earcut | CityGML, terrain, the road and rail graph, meshes |
| Pictures | numpy ray casting of our own, Pillow, tifffile, imagecodecs, matplotlib | tiles, LiDAR and aerial rasters, previews |
| The buildings' paint | moderngl (OpenGL) and OpenCV, in version 1's Python environment | the state's wall photos seen by the map's camera |
| Reading the photos | PyTorch and transformers (OWLv2), and a small network of our own run in numpy | windows and doors on the wall photos; cars that must not be there |
| Viewer | TypeScript, WebGL2, Vite; no UI or map library | the map in the browser |
| Its data | WebP for colour; delta-coded, deflated binary for depth, normals and ids, unpacked in web workers | small and exact tiles |
| Tests | pytest, Node's own test runner, headless Chromium through Playwright | code, viewer logic, the drawn frame |
| CI | GitHub Actions | the unit tests and type checks of both versions |
| Rented machines | RunPod: a graphics card for reading walls, processors for drawing | what is too slow or too large for a laptop |
| Private archive | Cloudflare R2 | City tiles, correction layers and recovery receipts |

## The build graph

`v2/build/graph.py`, stages in `v2/build/stages.py`. `python -m v2.build <area> [stage ...]` builds the stages named and
all they need.

A stage's result lies in `<data>/v2/<area>/<stage>/<key>/`. The key is made from the stage's code, its parameters
(`config/params.json`), the keys of what it depends on, the raw files it reads and the area's outline. So:

- **A changed input makes a new folder.** Old results stay until they are cleaned, and nothing is out of date unseen.
- **What is finished is skipped.** Work happens in `<key>.part`, renamed when it is complete. On the remote runner,
  interrupted colour and buffer layers can reuse verified full-resolution tiles (specs/away.md).
- **A failed check stops everything after it,** and the command ends with 1.
- **The code counts.** Editing a module of `v2/layers`, even a comment, gives the drawing stages new keys, and they are
  drawn again. Finish the drawing's code before a long run.
- **Raw files are named by their place:** in the repository by the path in it, in the data folder by the full path. So
  a worktree and the main checkout share what was built; a data folder that is *moved* does not.

`python -m v2.build <area> --list` shows every stage and whether it is built.

## The scene: what is where

One description of the area in metres (LUREF, EPSG:2169), made once and read by every layer. Spec:
[scene.md](specs/scene.md), [transport-graph.md](specs/transport-graph.md), [structures.md](specs/structures.md).

| Stage | Module (`v2/data/scene/`) | What |
|---|---|---|
| `scene_terrain` | `terrain.py`, `grid.py` | LiDAR ground and surface; cliffs and walls; the ground gives way to the buildings |
| `scene_water` | `water.py` | OSM's water areas and rivers |
| `scene_buildings` | `buildings.py` | the state's 3D buildings: shapes, heights, footprints, meshes |
| `scene_transport` | `transport.py`, `profile.py`, `access.py` | roads, paths, rails and trams as one graph, each with a height profile over bridges and through tunnels |
| `scene_transit` | `transit.py` | the timetable's trams, trains and buses matched to that graph |
| `scene_structures` | `structures.py` | viaducts with piers and arches, the other bridges' supports |
| `scene_trees` | `trees.py`, `tree_species.py` | the LiDAR tree survey, each tree with a species from the city's register or by rule |
| `scene_groundcover`, `scene_roofs` | `groundcover.py`, `roofs.py` | from the aerial photo: green ground OSM does not know, and each roof's covering |
| `scene_places` | `places.py` | version 1's landmark cards and places |
| `scene_wall_photos` … `scene_photo_paint` | below | the buildings' fronts |
| `scene` | `scene.py` | the index of all parts |

Downloads are stages too (`v2/data/fetch/`). Sources and licences: [DATA.md](DATA.md).

## The buildings' fronts and paint

The state's 3D model has a photo for most walls. They are the source of what a house looks like, in this order:

1. **Straightened** (`wallphotos.py`): each wall's photo as if one stood right before it.
2. **Read** ([fronts.md](specs/fronts.md), [front-reader.md](specs/front-reader.md)): OWLv2 marks windows and doors
   (`wall_detect.py`). The front reader (`front_reader_net.py`, `front_reader.py`), a small network taught on fronts
   surveyed by hand, gives every opening it finds and how sure it is. Only what it is sure of is drawn.
3. **Drawn** (`drawn.py`, `facades.py`; [photo-paint.md](specs/photo-paint.md)): a surveyed wall first, then the readings,
   then typical openings. Those are marked as guesses: right in kind, not in place or number.
4. **Painted** (`photopaint.py`, `photo_paint_gl.py`): walls and roofs take their colour from their own photo, cleaned
   of haze, shade and trees, one flat colour a surface, drawn towards the city's palette.

Measured on buildings the reader was not taught, of the openings in view it finds 80 % and is right on 82 %; on the
fronts it is sure of, about 90 % both ways. Many walls have no photo that shows them, and no reader helps those.

`check_sense` ([sense.md](specs/sense.md)) then looks at the whole: a way in the air, a house sunk into the ground, a
large blank front.

## The layers: how it is drawn

One module per layer in `v2/layers/`, registered in `v2/config/layers.json`. The camera looks north-west from 30° up;
a map pixel is 0.125 m and the art has two pixels for each (0.0625 m; [camera.md](specs/camera.md)). `V2_HEADING=1..3` draws
the three turned views, each a release of its own.

**Rules for every layer:** draw from the scene only, never from another layer's pixels; the surface's own colour, no
light or shade; colours from `config/palette.json`; nothing that moves. A failing check is fixed in the layer that made it.

| # | Layer | Module | Spec |
|---|---|---|---|
| 1 | Ground | `render.py`, `detail.py` | [layer-01](specs/layer-01-ground.md) |
| 2 | Relief, cliffs, walls | `render.py`, `cliffs.py` | [layer-02](specs/layer-02-relief.md) |
| 3 | Water, and which way it flows | `render.py`, `flow.py` | [layer-03](specs/layer-03-water.md) |
| 4 | Roads, paths, rails | `render.py` | [layer-04](specs/layer-04-transport.md) |
| 5 | Buildings | `art_a.py`, `geometry.py`, `render.py` | [layer-05](specs/layer-05-buildings.md) |
| 6 | Bridges and structures | `geometry.py`, `art_a.py` | [layer-06](specs/layer-06-structures.md) |
| 7 | Trees; without leaves from mid November to the end of March | `tree_forms.py`, `bare.py` | [layer-07](specs/layer-07-trees.md) |
| 8 | Depth, normals, heights, ids | `render.py` | [layer-08](specs/layer-08-buffers.md) |
| 9 | Light: the shadow height map | `light.py` | [layer-09](specs/layer-09-light.md) |
| 10 | Night: windows, street lamps | `data.py`, `lamps.py` | [layer-10](specs/layer-10-night.md) |
| 11 | Seasons, snow, weather | in the viewer | [layer-11](specs/layer-11-seasons.md) |
| 12 | Vehicles | `data.py`, `models.py` | [layer-12](specs/layer-12-vehicles.md) |
| 13 | Events, building sites, monuments, terraces and awnings | `events.py`, `works.py`, `monuments.py`, `streetlife.py` | [layer-13](specs/layer-13-events.md) |
| 14 | The final look and the art style | in the viewer | [layer-14](specs/layer-14-look.md), [art-style](specs/art-style.md) |
| 15 | Labels, pins, landmark boxes | `data.py` | [layer-15](specs/layer-15-labels.md) |
| | Tunnel view | `tunnels.py` | [tunnel-view](specs/tunnel-view.md) |
| | Landmarks cut open | `cutaways.py`, `interiors.py` | [landmark-cutaways](specs/landmark-cutaways.md) |

Shared by all: `common.py` (the camera's frame in tiles, tile codings, the scene's loader), `raster.py` (terrain,
triangles and tree crowns seen through the camera with a depth buffer), `tiles.py` (tiles in parallel, then the zoom
levels; geometry comes from the nearest surface and is never averaged) and `stages.py`.

`bakeoff.py` here and `v2/bakeoff/` hold the art methods that were tried and set aside ([HISTORY.md](HISTORY.md)).

## The release: what the browser loads

`release` puts everything the viewer reads behind one `index.json` ([tiles-hosting.md](specs/tiles-hosting.md),
[conventions.md](specs/conventions.md)):

- **The merged set** (`far`): layers 1 to 7 as one tile set, at every zoom. A normal view loads only this.
- **Each layer's own tiles,** for when a layer is switched off, a cutaway is open or a check runs.
- **Buffers** (layer 8), the **shadow height map**, windows, lamps, water flow, vehicles and timetable, models, events,
  labels, landmark boxes, tunnels and cutaways.

A release is never changed after it is made; a fix is a new release.

## The viewer

`v2/web`, plain TypeScript on WebGL2. `python -m v2.view <area>` serves the area's newest release with it. Spec:
[compositor.md](specs/compositor.md).

**A frame,** in `src/gl/compositor.ts` with the shaders of `shaders.ts` and `style.ts`:

1. The visible tiles, nearest surface first by depth; then vehicles, events' objects and monuments into the same buffers.
2. Cast shadows: a march through the shadow height map towards the sun. They are kept from frame to frame while the
   map is panned.
3. Light: the sun at its real place (`sun.ts`), the sky, dusk and night (`grade.ts`), snow and rain, moving water.
4. Night: lit windows, street lamps and headlights that light what is round them (`lights.ts`).
5. The style: a sunny comic by day, the blue hour at night. `?off=style` shows the plain look.

| File in `src/` | What |
|---|---|
| `main.ts` | navigation, the clock, the panel, labels and hover; test hooks on `window.__v2` |
| `data.ts`, `loadq.ts`, `delta.ts`, `unpack.worker.ts` | the release's index; the queue of loads (32 at a time, failed ones again); unpacking off the page's thread |
| `heading.ts` | the four views and the turn between them |
| `heightmap.ts` | the shadow map's coarse tops, so that the march can skip |
| `vehicles.ts`, `sim/traffic.ts`, `sim/transit.ts` | version 1's traffic simulation and the timetable, on the graph and at its heights; parked cars |
| `calendar.ts`, `events.ts` | which events are on, and their objects |
| `weather.ts` | the city's weather now (Open-Meteo), or one picked |
| `labels.ts`, `infobox.ts` | names by importance and zoom; a landmark's box |
| `tunnels.ts`, `cutaways.ts` | the tunnel view; landmarks cut open |
| `birds.ts`, `sound.ts` | a few flocks; the city's sound, made in the browser |
| `notes.ts` | review notes on a place (`?review`) |
| `params.ts` | the parameters in the address |
| `bakeoff.ts` | several releases side by side |
| `three/` | the three.js viewer (below): its camera, its G-pass and its page's start |

| Script in `scripts/` | What |
|---|---|
| `shot.mjs` | one screenshot: `node scripts/shot.mjs "?hour=13" out.png` |
| `viewer_checks.mjs`, `xray_checks.mjs`, `cutaway_checks.mjs` | the gates' checks in headless Chromium |
| `audit.ts`, `xray_audit.ts` | the traffic over a simulated day, without a browser |
| `three_checks.mjs`, `three_agree.mjs`, `three_speed.mjs`, `three_compare.mjs`, `three_probe.mjs` | the three.js viewer: its controls driven, its picture against the tiles', its speed, many pictures at once, one state |
| `firstview.mjs`, `compare_viewers.mjs`, `previews.mjs` | first-view timing; two viewers pixel for pixel; the reports' pictures |

**The three.js viewer,** on the square, the test area and Kirchberg, the city to follow ([three-viewer.md](specs/three-viewer.md)). The same map
as geometry, to be turned and tilted freely: `three.html`, over a world made from a finished scene by
`python -m v2.three.export <area>` (`v2/three/`). three.js draws the map into the G-buffer; every pass after it is
`compositor.ts`'s own. To look at it: `V2_AREA=square npx vite` in `v2/web`, then `/three.html`.
The city takes 128 GB of memory: `paints.py` makes its paint's colours here, and `rented.py` packs, rents, runs and reports the rest (rule 15).

**Parameters in the address:**

| Parameter | What |
|---|---|
| `?hour=13.5&date=2026-06-21` | the clock |
| `?season=winter`, `?snow`, `?weather=rain` | season, snow, weather |
| `?x=&y=&z=` | the view, in map pixels and scale; `?v1x=&v1y=` for a version 1 link |
| `?heading=1` | a turned view, if it is built; in `three.html` any number of quarter turns, with `?tilt=60` |
| `?off=trees,vehicles,...` | anything off by its switch; also `style`, `merged` (draw the layers one by one), `cutlight`, `casemates` |
| `?xray`, `?cutaway`, `?cutaway=cathedral,palace` | the tunnel view; landmarks cut open |
| `?event=` | an event whatever the date |
| `?review` | right-click a place to write a note |
| `?nosim`, `?seed=`, `?simtime=3600`, `?noui` | vehicles at rest; the traffic's seed; seconds of traffic before the first frame; no panel |
| `?debug=albedo\|layer\|shadow\|depth\|normal` | what the frame is made of |

## The checks

Every check is a stage and a gate; its number stands in the spec, its limit in `config/params.json`
([checks.md](specs/checks.md)).

| Gate | Target | What must hold |
|---|---|---|
| G0 | `g0` | the scene: ground, buildings, fronts, trees, roads, bridges, timetable, sense |
| G1 | `g1` | the drawing and the viewer: no baked shadows, straight lines, vehicles on their roads and hidden by what stands before them, no painted car, no seams, speed |
| G3 | `g3` | G1 again, the tunnel view and the cutaways |

Measured limits are not loosened to make a build pass. An exception for one thing goes into `v2/data/exceptions.json`
with its reason.

## Other machines

`v2/build/away.py` packs stages into a job, another machine runs them, and the results are checked file by file before
they count here ([away.md](specs/away.md)). `away_pod.sh` prepares the machine. Every paid run has a price agreed
first, a cap, and a deadline at which the machine deletes itself.

Drawing workers are forked on Linux and share one copy of the scene. On macOS each loads its own, so a large area is
built with `V2_WORKERS=1`.

## What the whole city still needs

The [private front](PRIVATE_FRONT.md) streams from R2. `build/resume_preview.py` restores
the ordered overlays, `build/private_view.py` serves them and `build/front_download.py`
materializes a verified copy. The survey runs separately. `build/city_wall_review.py`
samples OBJ walls, `build/city_wall_report.py` indexes evidence and `build/upper_walls.py`
with `build/upper_survey.py` checks missing upper floors. `build/skyline.py` applies
measured profiles in private trials. Public release still requires the following work.

- **Check paging on real hardware.** Large areas stream shadow pages and window lists (specs/layer-09-light.md,
  layer-10-night.md). The reference height map is still built whole offline. Compare coarse shadows, parking and
  distant windows against the reference at several scales and on phones.
- **Reduce the data still loaded whole.** The road network, timetable, simulation and tile index still grow with
  the city. Time first load, pan, memory and frame times over a real network.
- **Rehearse delivery.** Run the detached worker, interrupt and resume a layer, restore its private archive and
  verify the deletion deadline independently (specs/away.md). The local tests simulate storage and deletion.
- **Review the building source.** The private OBJ experiment uses the existing illustration renderer (specs/obj.md).
  Its geometry, openings and redistribution rights need separate review before public release.
- **The scene does not fit a laptop's memory:** loading it passed 14 GB. It needs a machine with 64 GB.

The order of this work is in [ROADMAP.md](../../ROADMAP.md).
