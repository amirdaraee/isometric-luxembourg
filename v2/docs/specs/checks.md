# Checks

Every check is a stage of the build graph with `kind="check"`; it returns numbered entries and the build fails
(exit 1) when a *gate* entry fails, after running the stages that do not depend on it (nothing downstream of a failed
check runs; `g0` needs every check). Framework: `v2/checks/framework.py`. Data checks: `v2/checks/data_checks.py`.
Build checks: `v2/checks/repo_checks.py`. Thresholds: `v2/config/params.json` "checks" and the section of the part.

## G0 data checks (built, run on the test area and the commune)

| Id | Gate | Rule |
|---|---|---|
| **Scope** | | |
| S1 | yes | No building whose footprint lies outside the area (representative point, 1 m tolerance) |
| S2 | yes | No tree outside the area |
| S3 | yes | No place outside the area |
| S4 | yes | Every transport edge touches the area + its margin |
| S5 | yes | The terrain grid covers the area and 90% of its margin |
| S6 | yes | The area (z 180–450 m, with its margin) lies inside the v2 pixel frame |
| **Terrain** | | |
| TR1 | yes | ≤ 0.1% of terrain cells had no data |
| TR2 | yes | No missing terrain after filling |
| TR3 | yes | Surface below ground by > 0.5 m on ≤ 0.1% of cells |
| TR4 | yes | Buildings sit on the terrain: median \|ACT ground − LiDAR ground\| ≤ 1.5 m |
| TR5–7 | report | 90th percentile of TR4; steep and cliff area; OSM walls measured |
| TR8 | yes | No small deep pit left in a paved square (filling the pits again fills nothing) |
| TR8b | report | Paved squares, pits filled in them, cells filled |
| TR9 | yes | No terrain cell inside a building's outline stands through its roof (over the lowest point of the roof surface over it less 0.5 m; the roofs read again from the ACT file), not counting paved squares, the casemates' galleries, the ground of roads, rails, tunnels and passages, a path's ground under cover, and ground that is itself the top over 1,000 m² or more |
| TR9b | report | Buildings with ground lowered in them, such cells, the most; crust cells taken down beside buildings, the tallest crust; cells beside a wall taken down to the roof's lowest point, the most |
| TR9c | report | Ground kept inside outlines: cells of ways' ground; wide open tops and their area; cells standing through a roof for each reason |
| TR10 | yes | No cell under the line of a road or a rail under the sky was lowered by the buildings' rule (more than 0.1 m) |
| **Buildings** | | |
| B1 | yes | Every footprint ring closed |
| B2 | yes | No invalid or empty footprint |
| B3 | yes | ≤ 1% of buildings without a roof or with fewer than 3 walls (closed shells) |
| B4 | yes | No two buildings overlapping by > 1 m² and > 2% of the smaller |
| B5 | yes | Heights possible: 0 < h ≤ 150 m, ground ≤ eave ≤ ridge |
| B6 | yes | Ids unique |
| B7 | report | Roof shapes |
| B8 | report | ACT footprints repaired (self-touching rings after storing at 1 mm), with their reason |
| **Facades** | | |
| F1 | yes | Every window inside its wall outline |
| F2 | yes | Windows in a row ≥ 0.3 m apart |
| F3 | yes | Every window row on a floor line (straight rows); on a church's wall, the windows of one kind (the row, the belfry openings, the rose) have every sill on one line and every top on one line |
| F4 | yes | No windows on party walls |
| F5 | yes | Floor count fits the eave height |
| F6 | yes | ≥ 90% of buildings ≥ 5 m tall and ≥ 40 m² have a window |
| F7 | report | Walls, with windows, party walls, windows |
| F8 | yes | Every building with a street-facing wall has a door on one (a street-facing wall that took none for want of ground counts; a front surveyed by eye has what was seen, F8c lists those without a door) |
| F9 | yes | No door or shop front on a party (shared) wall |
| F10 | yes | Shop fronts only on the ground floor |
| F11 | yes | Doors and shop fronts inside their wall outline |
| F12 | yes | Doors and shop fronts stand on the bottom of their wall (the ground) |
| F13 | yes | No window overlaps a door or a shop front (rows stay straight: F3) |
| F14 | yes | ≥ 90% of OSM entrances at a building placed as doors |
| F15 | report | Doors and shop fronts by source (OSM or rule) |
| F16 | yes | Every window on a church wall is the church rule's: its kind's width for its height and its wall (a tall window 0.26 of its height, a round window its diameter, a belfry opening 0.2 of the wall) |
| F17 | yes | No church window lower than its kind's least height, none reaching into the eave |
| F18 | yes | No shop front on a church wall |
| F19 | yes | Every church wall belongs to a listed place of worship; every listed place of worship has a church wall |
| F20 | report | Places of worship by source; church walls, church windows, house windows they replaced |
| F21 | yes | One entrance front per church: exactly one wall with a portal on a building that is a church all over, at most one on a church part; a rose only over the portal, on its axis |
| F22 | yes | Belfry openings only on tower walls (top at least 8 m over the church's main eave), and starting above that eave |
| F23 | yes | Buttresses are upright strips of the rule's width with one top line per wall, inside the outline, 0.4 m clear of every opening, never on a tower |
| F24 | yes | No church wall's normal points into the building's footprint (where the footprint tells the side) |
| F25 | report | Per place of worship: how the entrance front was told, portal, rose, windows by kind, tower walls, buttresses; the exceptions list |
| F30 | yes | No window the ground mostly covers, no door or shop front hanging or opening onto a drop (facades.md rule 36); on a front surveyed by eye it is reported as F30c |
| F37 | yes | A gateway lies within its wall and no opening of the wall touches it (facades.md rule 37); F37b reports their number |
| F30b | report | Openings left out or not placed for the ground (windows, doors, shop fronts) |
| **Trees** | | |
| GC1 | yes | The orthophoto covers ≥ 99% of the area's cells |
| GC2 | yes | Of OSM's squares, car parks and rail ground (outside buildings), ≤ 15% of the cells come out vegetated (the classing measured on land it is not used for) |
| GC3 | yes | Of OSM's gardens, ≥ 70% of the cells come out vegetated |
| GC4, GC5 | no | Share vegetated by OSM class; the land OSM does not class and the share of it vegetated |
| TE1 | yes | No tree standing inside a building |
| TE2 | yes | No tree standing in water |
| TE3 | yes | No crown more than 30% (+2%) over buildings, unless held at its least width (TE3b, report: how many) |
| TE3c | yes | No crown narrower than half its shaped radius (a pole) |
| TE3d | yes | No trunk nearer than 1.5 m to a building's outline |
| TE4 | yes | Measured heights within 2–50 m |
| TE6 | yes | No crown wider than its species' and age's shape allows (layer-07 rule 1), or than the survey's width where that is wider |
| TE7 | yes | Thinning only narrows a crown |
| TE8 | info | Median drawn height over crown width |
| TE9 | yes | Every tree is drawn at the stated share (0.7) of its measured height, within 1 cm |
| TE10 | yes | Every tree has one of the drawn species, of its type's kind (no conifer drawn as a broadleaf, no red-leaved tree as a green one) |
| TE11 | info | Trees by what set their species (register, osm, named: known; type, water, street, wood, park: by rule), and the share known |
| TE12 | info | Trees by species |
| TE13 | yes | No trunk on what is drawn as a rock face (the cliff cells, the steep cells beside them, the small gaps between them) or on a cell that touches it; TE13b (info): the trunks put on the nearest ground off a face, never lower than their point |
| TE14 | yes | No trunk on a carriageway, a track, a path or a stair (scene.md, Trees); TE14b reports the trunks put beside their way |
| **Transport profiles** | | |
| P1 | yes | Every sample has a height |
| P2 | yes | Edge ends at their node's height (≤ 0.3 m): continuous across junctions |
| P3 | yes | Vehicle edges: no step between samples beyond the grade cap × spacing + 0.25 m (or 0.5 m) |
| P4 | yes | No vehicle edge needed its grade cap relaxed |
| P5 | yes | Vehicle bridge decks never below the ground (0.5 m) |
| P6 | yes | Vehicle bridge decks on the LiDAR surface (median ≤ 0.5 m, edges ≥ 10 m) |
| P7 | yes | Vehicle tunnels (in the area) a clearance + 1 m under their cover beyond 40 m from a portal |
| P8 | yes | Vehicle tunnels (in the area, past the 6 m portal mouth) never > 1 m above their cover |
| P9 | yes | Each portal of a vehicle tunnel ≥ 80 m long (ends in the area) found within 40 m of the tunnel end |
| P16 | yes | Point lifts join a ground path and a level upper landing at the same plan position, with at least 1 m rise |
| P10–12 | report | Paths/steps with jumps or relaxed grade (stairs mapped as paths); median deck error; portals found |
| P13–15 | report | Bridges excepted (exceptions.json); approaches found on a structure past the OSM bridge tag; share of deck samples not observed |
| **Transport graph** | | |
| G1 | yes | Every edge's nodes exist |
| G2 | yes | No vehicle dead end within 0.5 m of another edge end (an unjoined junction) |
| G3 | yes | ≥ 97% of road length connected (to the main network or out of the area) |
| G4 | yes | ≥ 97% of rail and tram length connected |
| G5 | yes | No vehicle bridge or tunnel with a dead end (garage driveways, class service, excepted: G5b report) |
| G5c | report | Dead ends excepted (exceptions.json) |
| G6 | report | Length by mode |
| **Structures** | | V1–V7 (the viaducts) and V8–V13 (the other bridges' arches, the Red Bridge's legs), see structures.md |
| **Transit** | | |
| TT1 | yes | ≥ 99% of GTFS tram and train track in the area matched onto the rail graph |
| TT2 | yes | ≥ 90% of GTFS samples within 17 m of their matched path (GTFS shapes are coarse) |
| TT3 | yes | Every shape in the area has a matched run |
| TT5 | yes | No stretch of track in the area is matched in both directions (trams or trains through each other); tracks tagged for both directions are listed (TT5a), so are crossovers and rails of at most `transit.points_m` between two sets of points, which a station's routes share (TT5b); a one-line tunnel is a named exception |
| TT6 | yes | No tram or train run is cut inside the area (a train would jump from one piece to the next) |
| TT7 | yes | ≥ 97% of the GTFS bus lines' way in the area matched onto roads a bus may drive |
| **Places** | | |
| PL1 | yes | 95th percentile round trip to v1 pixels ≤ 0.75 px |
| PL2a | yes | Largest round trip ≤ 4 px (v1 stored whole pixels; on cliff edges half a pixel moves a ray off a cell) |
| **Sense** ([sense.md](sense.md)) | | |
| Z1 | yes | No road, track or path in the air |
| Z2 | yes | No viaduct through a house |
| Z3 | yes | No wall facing into its own house |
| Z4-Z5 | report | Houses sunk, ways under the ground: the review list |
| Z6 | gate | No street front is blank without a reason (specs/sense.md) |
| Z7 | gate | No long shared wall is bare over a lower house without a reason (specs/sense.md) |
| **Build** | | |
| N1, N2 | yes | No stage, stage function or module named like a fix on finished art (warp, repaint, fit_to_art, despeckle, …): brief 1 |
| L1–L3 | yes | Ledger valid; total within the owner's cap; Phase 0 spend = 0 |

## Exceptions

`v2/data/exceptions.json` lists per-feature exceptions to a check, each with its place and reason (owner's rule, G0
review: fix causes, never loosen a threshold; the list stays short). A check skips only the listed OSM ways and
reports them (P13, G5c). Today: one structure at Howald that the LiDAR 2024 surface model does not contain (P5, P6),
and two yard sidings that end at buffer stops inside tunnels (G5).

## Brief checks (PLAN_V2 section 8), and where they live
| Brief | Check | Spec |
|---|---|---|
| 1 No patching | N1, N2 (built); every check reruns its own layer only | here |
| 4 Layers | layer-off pixel diff L1.3 (and in each layer) | layers 1–7 |
| 5 No baked shadows | L5.1, L9.1, L9.2, L1.2, L2.3 | layers 5, 9 |
| 6 Straight lines and windows | F1–F5 (built), L5.2, L4.5 | facades, layer 5 |
| 7 Roads and rails match | P1–P9, G1–G5, TT1–TT3 (built), L4.1, L4.2, L4.6, L4.7 | transport graph, layer 4 |
| 8 Tunnels and bridges | P5–P9 (built), L6.2, L12.1, L12.2 | layers 6, 12 |
| 9 No painted cars | L1.5 and every layer's no-cars check (v1's OWLv2 detector) | layers 1–7 |
| Seams | seam check in every tiled layer | conventions |
| Speed | L9.3, L14.3 and the viewer's budget | compositor |

## Unit tests
`python -m pytest v2` (31 tests, under a second, no downloads): build graph, profile solver, transport graph on a
synthetic valley, facades, camera and sun, ledger, check framework, the streaming SQLite reader.

## G1 checks (built in phase 1, run on the test area)

**Pixels in these checks** (camera.md "Art pixels"). A check of the tiles themselves (lines, seams, layers,
independence, vehicles in the art) reads zoom 0 and measures in art pixels. A check of what the viewer shows at
`?z=1` (the viewer's layers and shadows, the tunnel view, the cutaway view) reads the zoom with one pixel per map
pixel (`MAP_Z`) and measures in map pixels (`layer_checks.project_map`, `unproject_map`), and so do the shadow
detector and the vehicle detector, which then see the same pixel scale at either detail. Both gates pass at either
detail; a fine build's gate is the one that counts for a release.

Stages of the build graph (`python -m v2.build test g1`), each a gate; thresholds in `params.json` "g1".

| Stage | Checks | Brief |
|---|---|---|
| `check_layers` (`v2/checks/layer_checks.py`) | L1.1, L1.2, L2.1, L2.2, L3.1, L4.1, L4.3, L4.6, L4.7, L8.1-L8.3, P-1 | 7 |
| `check_independence` (`g1_checks.py`) | C1a every layer re-rendered without each other layer's own inputs is identical; C1b/C1c the tiles are the renderer's | 4 |
| `check_shadows` | L5.1/L9.2 shadow detector (median luminance of a material in the 3D shadow of the photo's sun vs lit next to it, inside surfaces: not within 2 px of a change of object, class, depth or, off the ground layer, direction; on a building whose walls are of two colours by design, a church that is a part of it or a part left in bare stone, and on a railway (ballast and sleepers), with the lit pixels of the nearer colour; tones are read at one pixel per map pixel, zoom `MAP_Z`), L9.0, L9.1 (08, 13, 19 h), L2.3 | 5 |
| `check_heightmap` (`light_checks.py`) | L9.7-L9.9 the shadow height map against the faces it is drawn from: no building or structure stands over the highest corner of the faces over its cell by more than the map's unit and 1 cm, no structure's underside hangs under the lowest; L9.10 no height at the most the map can store | 5; L9.11 every cell with a building or a structure has its cover stored, and no other (L9.11a info: cells partly covered, cells of a crown's rim) |
| `check_events` (`event_checks.py`) | M1-M3 the models are sound meshes (numbers, unit normals, known classes), a vehicle's as long as the simulation moves it, none under the ground (M4 info: models, vertices); L13.2 every event's objects stand where an object may (off the buildings and anything else the map draws standing, the trunks, the water and slopes, apart from each other, inside the area); L13.2a every event of the list has an object; L13.2b none floats; L13.2c, d (info) objects by event, and those of the layouts left out |
| `check_seams` | v1's seam rule per colour layer at the tiles' scale; L8.4 depth across borders against the tiles' middle lines | seams |
| `check_vehicles` | L4.2, L12.4 on drawn road/track over a simulated day; L12.1a none drawn in a tunnel past its portal; C4 probes at every portal, bridge and way under a deck vs the exact geometry; L12.2 heights between frames; L12.3 | 7, 8 |
| `check_no_cars` (`owl_detect.py`) | OWLv2 (v1's detector, local cache, offline) on every colour layer tile: 0 vehicles >= 0.1. The water layer is also asked for boats, and is looked at over the ground layer: a gap a bank cuts in it is the land's shape, and alone on black it read as a boat (26 Nov 2026) | 9 |
| `check_viewer` (`v2/web/scripts/viewer_checks.mjs`) | V1 layer off leaves no pixel; V2 no shadow of a layer that is off; V3 viewer shadows = Python reference at 10, 13, 16 h and they move; V4 no light by day; V5 seasons only on their masks; V6 labels never overlap; V7 look pass idempotent; C2 speed; C5 a large window's first view loses no file (every tile and the shadow map loaded); C6 review notes stand on their place and are kept, the address follows the view; on a laptop's screen: C7 kept shadows are the march's own, C8 a frame within a sixtieth of a second, C9 the merged set draws the layers' own frame, C10 the first view's files and megabytes | 4, 5, speed; C11 vehicles are drawn as their models; C12 a picked event's objects are in the frame; C13 `?off=events` leaves no pixel of them, and the frame is then the frame of a day of no event (C13b: an event is objects, never a change to the map); C14 no event on a day of none, an event by the date alone on a day of its rule |

Exceptions: none were needed for G1 (`v2/data/exceptions.json` is unchanged).

## G3 checks (phase 3, run on the test area)

Thresholds in `params.json` "g3".

| Stage | Checks |
|---|---|
| `check_tunnel_view` (`v2/checks/tunnel_checks.py`, `v2/web/scripts/xray_checks.mjs`, `xray_audit.ts`) | X1-X8 of [tunnel-view.md](tunnel-view.md): tubes in place and at depth against the graph, vehicles in tunnels only, the fade, the layer toggles, portals, casemates, speed |

## Phase 3 checks: landmark cutaways (built, run on the test area)

`python -m v2.build test check_cutaways` (`v2/checks/cutaway_checks.py`; thresholds in `params.json` "g3",
`cutaway_*`). K0-K6 of landmark-cutaways.md: the cut against the 3D model's section (K1), the interior inside its
mask and the mask against the model (K2), flat light (K3), no cars or people (K4), depth (K5), a layer of its own
(K6). The table with what each measures is in that spec. The painted parts come later.

`python -m v2.build test check_cutaways_view` (`v2/checks/cutaway_view_checks.py`, `v2/web/scripts/cutaway_checks.mjs`;
thresholds `cutview_*`): the cutaways in the viewer. Off means off (0 pixels differ, day and night, with the tunnel
view, at the far zoom); the frame is the tiles' with the cutaway in place (layer, class and colour, every pixel);
probe vehicles and label points against the cut building's depth. The opening's light (K3v-sky, the owner's decision
of 13 Nov 2026): every opening pixel is its unlit colour times the one sky light, at 13:00, golden hour and night,
and the rule changes 0 pixels outside the opening; the interior's lit level beside the outside stone's is reported.

`check_lines` also holds L5.7 (layer-05-buildings.md): no shutter, shop front or house window glass pixel on a
building that is a church all over; and L5.8: the mullions of traceried church windows are straight lines (the
line score, the same 95%). And L5.9: no building's base stands over the ground at its outline without its walls
reaching that ground. And L6.4 (layer-06-structures.md): every arch, pier and leg the scene gives a bridge is in
layer 6's mesh.

### Private commune source preflight

After caching street details, run `python -m v2.build.ready MODEL_FOLDER REPORT.json` offline.
Use the level-20 folder containing model.obj and the corresponding local mesh index.
Check the nine fetch manifests and their cached outputs, resolve build input keys, check
archive CRCs and the extracted transit inputs, decode aerial tiles with an 80 m margin,
and load the local reader and paint context. Check OBJ identity by size and modification time,
index bounds and gaps, material names and texture lengths. This does not decode every texture.
A passing report covers local inputs only. Derived scene and drawing checks still apply,
and a remote worker needs its own staged inputs and environment.

### Parallel independence diagnostics

The private validation worker may split C1 by output layer. Rank the original z0 buffer
tiles by distinct positive layer codes, number of finite depth pixels and tile name.
Use the same descending sort, top three times the sample count and evenly spaced
indices as the serial check. The packed empty depth code is the sole nonfinite code.

Each job renders its output with all inputs, then uses a fresh renderer and scene for
each other layer omitted. Within a job, reuse only read-only terrain arrays, including
the height fields, their gradients and the common water mask. Never reuse any
layer-specific input, tile cache or drawing between omissions. Compare colour, depth, normals, class and IDs on the full
tile including the apron. Compare built geometry and colour over the crop with the
same limits as C1b and C1c. Require all output layers, identical ordered samples and
the full comparison count. Preserve failures and examples. C1d stays a viewer check.
These private diagnostics do not write passing build manifests or replace G1.

For corrected-front diagnostics pin the original index, correction receipt and
revised transport graph. Apply geometry, transport, architecture and structure
buffers in order before ranking. Read only the sample's present colour-layer
files from the same corrected view. The seasonal composite and night list do
not enter C1. Use the revised transport inputs in every render. Compare against
the standard renderer and retain any differences from private landmark trials.

When a receipt contains later architectural revisions, follow every pinned
revision in viewer order including intermediate index changes. Collect the
union of affected z0 buffers and take each buffer from the final view before
ranking. A missing or partial revision fails validation.
