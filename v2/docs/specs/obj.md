# Private illustrated OBJ preview

This is an isolated source experiment. The target is the approved test-area illustration, rendered by the existing
viewer. The preview does not edit the live release, the ordinary scene or any check thresholds.

1. `v2/bakeoff/obj/source.py` indexes each material's byte range and the spherical longitude and latitude of
   its first point in one sequential pass. Reject a changed file length or timestamp. This export has one
   positive global position/UV index per vertex and triangular faces. Reject a different layout. Select a
   padded neighbourhood, transform longitude and latitude to LUREF, and project the textured surface from above
   at four cells per metre. Fail when more than 1% of the sample is missing.
2. `scene.py` aligns the vertical datum by the dominant difference to the existing terrain grid. Ground and
   streets come from the existing scene. All building outlines and heights are inferred from the OBJ.
   Find raised, predominantly non-green surfaces over 4.5 m, remove narrow noise, preserve courtyards, simplify
   the rings and triangulate the roofs with successive two-metre insets, sampling each
   inset at intervals of at most 2.5 m. Keep the outside to the right of each facade.
3. Render the mesh again in each wall's frame at 16 pixels per metre, within 2.5 m either side of the plane.
   `read.py` reads fronts 3–70 m long with at least 70% coverage. Keep the existing reader threshold.
   `preview.py` keeps the standard guessed layout on other fronts. Map a light wall percentile and median
   roof texture to the illustration palette. Compare adjacent two-metre strips of valid columns.
   Split the paint where the RGB distance peaks at 32 or higher, keeping four metres between cuts and at
   either end. Adjacent strips of identical palette colour are combined. This changes neither building IDs
   nor detected openings. The viewer computes light, glass, shadows and ink.
4. Redraw ground, transport, both tree sets, buildings, depth buffers, light, windows and both merged sets.
   Reuse the reference release's other layers and disable cutaways because their building IDs have changed. The stage markers in this experimental
   folder are for one fixed set of inputs. Use a fresh directory for a new experiment.

## Reproduce the square locally

Use the repository root, an existing square scene and release, and set MODEL to the folder containing model.obj,
textures and texture-map.csv. Keep the model and its derivatives private. The pipeline environment needs
ModernGL, NumPy, Pillow and pyproj. The v2 environment needs Shapely 2.1 or later with GEOS 3.10 or later.

```sh
d=data/v2/obj-review/square
idx=data/v2/obj-review/mesh.idx
mkdir -p "$d"
.venv/bin/python -m v2.bakeoff.obj.source index "$MODEL" "$idx"
pipeline/.venv/bin/python -m v2.bakeoff.obj.source sample "$MODEL" "$idx" "$d" 6.12984 49.61096 186
.venv/bin/python -m v2.bakeoff.obj.scene "$d" square
pipeline/.venv/bin/python -m v2.bakeoff.obj.source sample "$MODEL" "$idx" "$d" 6.12984 49.61096 186
.venv/bin/python -m v2.bakeoff.obj.read "$d"
.venv/bin/python -m v2.bakeoff.obj.preview "$d" square prepare
.venv/bin/python -m v2.bakeoff.obj.preview "$d" square
.venv/bin/python -m v2.bakeoff.obj.preview "$d" square check
V2_RELEASE="$PWD/$d/release" .venv/bin/python -m v2.view square --port 5193
```

## Limits before city use

A connected roof is a block, which may contain many houses. A wall may include multiple shops and buildings,
and eaves, towers and small dormers can be lost. Trees, bridges and sharp slopes need separate tests. The
existing reader was trained on other imagery, so confidence alone is not proof of accuracy. Existing terrain,
street furniture, events, labels and tree placement may reflect the earlier building boundaries. This preview
does not reconstruct entrances or shop fronts. Before scaling, split neighbouring houses, test seams across
overlapping neighbourhoods, validate openings and rerun the dependent layers and all gates. Never load the
whole commune as one sample.

## Earlier private city front view (superseded)
Use a 512 m LUREF grid and a 32 m overlap on every side. Stream one material at a time for the plan,
freeing its graphics resources after drawing. Keep a separate missing-data mask and check coverage inside
the commune. Commit each block with an atomic rename. Start near the square. No state buildings as fallback.

For the city use two samples per metre. Align heights with bare earth, join the core masks across sections
before fitting roofs and split connected terraces by a watershed of local roof peaks and distance to edges.
Reject very small slivers. Estimate eaves and ridges from height percentiles. Use the existing palette for
roof and wall samples, measuring walls between the ground and roof at their rolled edges. Select the longest
well-sampled wall per lot. Use the existing illustrated opening layout, with an estimated entrance on long
fronts. This does not claim surveyed windows. Reuse the non-building scene, including its legacy masks.
Exclude state building meshes, front captures, surveyed paint, cutaways and their identifiers.

The private preview uses the normal drawing stages and checks of heights, layers and seams. Full publication
gates, including source-specific scene checks, remain separate. This cannot promote a release to the live map.
The source remains private. The laptop needs rasterio, scikit-image and boto3 in addition to the v2 requirements.

```sh
d=data/v2/obj-review
pipeline/.venv/bin/python -m v2.bakeoff.obj.city "$MODEL" "$d/plans"
.venv/bin/python -m v2.bakeoff.obj.footprints "$d" commune
.venv/bin/python -m v2.bakeoff.obj.houses "$d" commune "$d/commune-front"
.venv/bin/python -m v2.bakeoff.obj.pack "$d/commune.tar" commune "$d/commune-front"
.venv/bin/python -m v2.bakeoff.obj.pack "$d/main-code.tgz"
```

The two pack commands upload and verify private objects. Run only with the intended bucket configured.
For an approved disposable worker use the provider's absolute stop time, terminate on exit and an earlier
PID 1 timeout covering installation, rendering and delivery. Keep account credentials off the worker.
Bootstrap checks both input hashes and starts without an SSH session. Each completed tile layer gets
a SHA-256 verified checkpoint. For an interrupted worker, start a fresh approved machine with the same
two keys, detail and heading. RESUME_POD and RESUME_LAYER select the last checkpoint (e.g. buildings).
The worker restores finished tile layers, regenerates metadata and runs the checks again. Partial layers
on a lost disk must be redrawn. A pending manifest is diagnostic only. Only complete.json is deliverable.

```sh
.venv/bin/python -m v2.bakeoff.obj.view POD_ID
.venv/bin/python -m v2.bakeoff.obj.view POD_ID --download NEW_DIRECTORY
```

The first command needs the viewer dependencies installed and serves on 127.0.0.1 port 5300. It loads a
compressed offset directory once, then requests individual byte ranges. Only the local process authenticates.
The second command verifies every archive part before extraction. It resumes on a subsequent invocation.

## Vegetation in shadow
The green mask misses shaded blue-grey crowns. A candidate containing an existing map tree can be
excluded as canopy when its median red byte is under 125 (under 90 with a single stem) and fewer than
24% of its samples lie on locally planar surfaces. Measure the norm of the second differences at one
metre along the two axes, with 0.25 m as the planar threshold. A dark flat or pitched roof stays.
A rough roof with no corroborating tree stays. No tree supplies a building outline or a height.

Exclude a candidate where more than 35% of the outline covers existing elevated transport decks.
Use the mapped road half-width plus 1.5 m, at least 2 m. Exclude dark or tree-occupied candidates
with their interior sample in mapped woodland. Reject wide sloped surfaces over 2,000 square metres
with more than 6 m between the low and high roof percentiles if at least ten trunks or a dark
texture (red below 95) corroborate them. These suppress broad interpolated forest surfaces at the
source margins. Existing non-building layers supply negative evidence only.

Run ground first to exercise shared terrain allocations early. Back up the auxiliary data stages
individually under aux/STAGE using the same read-back verification. RESTORE_AUX lists verified stage
names separated by commas when restoring from an identical job. The completion marker for the full
map remains separate from the auxiliary manifests.

## Per-tile recovery and live previews
On a city worker, patches.py watches only atomically committed tile receipts. Each batch of 256 (and the
final remainder) includes the tiles' original files and their receipts. Verify the archive before writing
its JSON record. RESTORE_PATCHES is a comma-separated list of incomplete stage names such as layer_ground.
Use with RESUME_POD and identical inputs. Restore complete layers with RESUME_LAYER and avoid overlapping
stage names. Check every channel and commit each receipt last. Always warm shared scene data before forking.
Pyramids and merged views can be rebuilt from the stored detailed layers. A live backup may trail rendering.

The independent live.py process samples completed colour layers at a quarter of full resolution. It composes
them with depth and the relief rule in blocks of eight tiles per side. These are unlit, illustrative progress
snapshots, separate from the verified release. Start the private monitor with
`python -m v2.bakeoff.obj.progress POD_ID` and open http://127.0.0.1:5304/. Check for changes every 30 seconds.

## Private V2 input pilot

The owner selected OBJ-only buildings outside the approved test area. Preserve the existing test
release and its original contents. Keep the two source experiments separate. The earlier preview
and its rendered checkpoints cannot establish that the standard V2 graph passes.

Run from the root with an existing mesh index and a fresh destination below data:

    .venv/bin/python -m v2.build.obj_pilot "$MODEL" data/new-obj-pilot

This copies the V2 code and shared fetch cache into an isolated workspace. Only the copy's
square outline changes, to a 188 m block at Saint-Joseph or the supplied --centre LON LAT.
The block must lie in the commune and clear of the test area. The script reuses the OBJ
index, camera projection and mask polygonization helpers. It takes no buildings, roof shapes,
facades, trees or processed terrain from the earlier experiment.

1. Survey ground from the raw LiDAR stage. Align the OBJ by the mode of the ground minus
   surface heights. Reject missing datum alignment and clipped outlines.
2. Extract raised non-green surfaces. Apply the vegetation rule above to interior samples
   at one metre spacing for second differences, with stems from the raw tree survey.
   Use oriented edges to project wall textures.
   Sample the roof interior at 1.5 m intervals. Start from the edges and refine the mesh at
   the largest height errors until no sample differs by more than 0.65 m. Fill the
   gaps in the constrained outline. Check that the triangles cover the roof and leave courtyards open.
3. Deliver those surfaces and their texture coordinates in the formats V2 expects. In the
   private copy only, the file at the legacy BATI path contains private-obj.gml and the
   projected photos. The paint triangle archive is built from the same surfaces. Do not copy
   either file into the primary data root or publish them.
4. Run the existing V2 graph through g0. Check detected openings, membership in places
   of worship, roof shapes, transport, ground cover and visual appearance before scaling.
   A single connected outline may still combine several houses. Entries keyed to individual
   ACT IDs need an identity match before they can apply to OBJ IDs.
5. For the city, split attached houses, validate vegetation and bridges, test shared edges,
   preserve the approved area in map coordinates, and verify combined depth and light at the
   boundary. Verify every patch against the same source and code versions before resuming.
   The pilot command does not launch a rental or produce a combined city release.

## Private hybrid comparison (27 December 2026)

Only the two private pilot squares are in scope. Keep the approved test release unchanged.
Use a fresh copy of the V2 code and shared fetch cache per square, as in obj_pilot.py.
For this experiment the raw and work directories refer to the normal ACT inputs. Each copy
has its own data/v2/square. The square outlines are 188 m blocks centred at 6.12102,
49.62065 and 6.1314061, 49.6044588 in longitude and latitude. Verify the approved test
polygon is disjoint. Use one worker and set V2_TORCH_PYTHON as in the private OBJ pilot.

1. In each copy run the ordinary build for square, targets g0 and layer_buildings. Keep
   all failures. The building-only output is for visual diagnostics. No release or city job.
2. Run python -m v2.build.hybrid_pilot MODEL INDEX LONGITUDE LATITUDE DZ from that copy.
   DZ is the exposed-pavement correction measured in the corresponding OBJ pilot (1.15 m
   in both trials). Use ACT geometry for walls, roofs and towers in both variants. Project
   the private OBJ into each open, nearly planar ACT wall frame 3 to 70 m long. Use only
   projections covering at least 90% of the wall and below the reader's tree limit.
   Compare the paired wall interiors, eroded by four pixels. Keep the projected photos,
   median RGB measurements, edge diagnostics and original reader predictions private.
3. Run python -m v2.build.hybrid_compare in the copy. Pin the state-only stage paths in
   candidate/baseline.json first. Keep the ordinary V2 graph and its thresholds. The pilot
   supplies alternate inputs only to scene_openings and scene_photo_paint. Require a unique
   matching wall and an unsure state reading before accepting an OBJ reading at the existing
   confidence limit. Surveyed openings and the worship rules retain priority.
4. For a blue shaded surface (mean of channel medians below 125, blue over red by more
   than 10), try the OBJ only if it is brighter by more than 50, warmer than blue and
   under 235 in every median channel. This heuristic is experimental. Only wall triangles
   within 2 cm of the plane and contained by the outline within 2 cm receive new UVs.
   Use the same V2 paint program, direction check, facade rules and illustration layers.
   Inspect both images and rerun facade, opening and sense checks. A colour change can
   propagate to other surfaces of a building through V2's original colour rules.

The pilot comparisons are building layers without ground, lighting or animation. The
state-only and hybrid cases both failed checks. Neither is approved for the city. Both
sites lack the landmark and surveyed-wall controls of the ordinary test area. The Gare
site has no recorded mapped doors in its facade check, and Saint-Joseph has no rail edges.
Saint-Joseph also exceeds the ground-cover vegetation limit. Keep the control checks and
the ground-cover limit in force. Validate against representative controls before rollout.

### Residential control, 27 December 2026

Use the approved historic area read-only for positive controls. Measure F14, F28, O4 and G4
on its saved inputs. Retain the failed gates for isolated pilots with no corresponding
records. A patch with no surveyed walls says nothing about reader accuracy.

Belair trials use squares of 188 and 360 m centred on 6.1046 E, 49.6118 N with OBJ sample
radii of 190 and 290 m respectively. The measured height correction was 1.15 m in both.
Neither trial had eligible paint replacements. Local photo colour failed the direction
check at both scales. Preserve those results. To isolate the opening reader, link the
checked commune scene_photo_paint folder d2aec89946a0 as city-paint inside the isolated
pilot. Run `python -m v2.build.pilot_control` after hybrid_pilot. This compares two runs
of the original V2 graph using identical city paint, first with the ordinary openings
and then with the OBJ reader candidates. Check the snapshot key, inputs, files and
direction statistics. The reviewed painter predates the explicit texture archive
argument and used the same ACT archive. Save both layer locations and exit statuses
in control.json. A diagnostic layer can exist with failed gates. Do not release it.

### Whole-city wall evidence

Run V2_WORKERS=1 .venv/bin/python -m v2.build.city_wall_review data/server-prep-v2/city-wall-review MODEL.
Stream the current façade file into 320 m neighbourhoods using each segment's
midpoint. Record all non-party walls at least 3 m wide and 2.5 m high regardless
of building priority. Include the approved area for comparison only. Render
at 16 pixels per metre. In evidence-only mode no plan is produced and coverage
is evaluated per wall. Never use this mode to validate a terrain plan.
Write a complete report per patch atomically. Resume from intact reports.
An incomplete wall, an opening pattern, or a colour flag never authorizes a
change by itself. Retain the identity and base of the measured wall.

Use v2.build.city_wall_report with the queue directory to compare model
colour samples to the baseline z0 building-class RGB sums. Normalize exposure,
exclude very dark and saturated samples, require at least two agreeing walls
and 500 rendered wall pixels. Flag a chromatic difference of at least 24 only
for finished buildings. Keep earlier flags, protected status and missing
evidence visible. This screens the initial render and never certifies a repair.

Group finished, unprotected IDs by tile and height (40 m separates towers
from street buildings). Queue conflicts for comparison, missing or minority
coverage for further evidence, and all remaining buildings for verification.
Keep source patch references for locating individual wall records. A queue
entry never implies a confirmed defect or approval.

Use v2.build.upper_walls on the private inventory directory to screen the
baseline for partial opening layouts. For walls at least 10 m long with some
windows, flag at least two floors and 7 m above the highest opening when the
actual outline above it covers at least 100 m² and 20% of the wall. Exclude
party walls and dormers. Keep protected records for diagnosis only. Blank
areas can be intentional and require comparison to the owner's source.

Use `v2.build.upper_survey` after the upper-wall screen. Join by building,
wall and millimetre-rounded length. Reject ambiguous source matches. Skip
protected segments, existing profiles and coverage below 70%. Keep the full
photo for inspection, measuring rows only above the last drawn opening at
16 pixels per metre with at least 112 pixels of height. Prefer framed grids,
then more repeats. Verification requires matching ordered source records,
photo presence and all ranked evidence, allowing ties in either order.
See the [private front guide](../PRIVATE_FRONT.md) for commands.
