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
