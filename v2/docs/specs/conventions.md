# Conventions

- **Coordinates.** Scene geometry is in LUREF (EPSG:2169) metres, E and N, with z in metres above sea level (the
  national LiDAR heights). Map pixels exist only through `v2/config/camera.py` (see camera.md).
- **Resolution.** 0.125 m per map pixel (v1: 0.25 m). The art is drawn at `detail` art pixels across a map pixel
  (camera.md "Art pixels"): 0.0625 m per art pixel in a fine build, 0.125 m in a draft.
- **Tiles.** 512 × 512 art px, one tile set per layer and channel group, zoom 0 = the art's full resolution, each
  level halves. The zoom with one pixel per map pixel is `common.MAP_Z` (0 in a draft, 1 in a fine build): the
  viewer's `?z=1` shows it
  (tiles-hosting.md). Colour: WebP, lossy q≈90 for painted/code colour, lossless for masks and ids,
  and lossless for layers 5-7 (phase 2: their detail loses more than C1c's 3/255 at q90). Depth: 16-bit
  (two 8-bit channels of a lossless WebP), centimetres of view depth relative to the tile's minimum, with the minimum
  in the tile index. Normals: octahedral, two 8-bit channels, lossless.
- **Faces' edges.** A face holds the pixel centres inside it. Two faces that meet along an edge do not always
  hold the same numbers for it (a wall is raised from the footprint, the roof over it is the model's own polygon):
  a pixel centre between the two edges was on neither face, a pinhole through the building (101 in the test
  area's buildings before the rule). The rasteriser closes such a gap and changes nothing else (`raster.EDGE_PX`,
  0.01 px):
  - A gap is a centre inside no face with faces within 0.01 px on opposing sides of it. Faces on one side only
    are an outline, and an outline is not grown.
  - The gap's pixel goes to the face in front where the faces are (at the centre's mirror image inside them), and
    only if the pixel is empty or held by something clearly behind: by more than the two could differ over twice
    the margin. Past its edge a face's plane carries on, and a hidden face (a roof's far slope behind the ridge)
    would come out in front of the visible one.
  - A face thinner than a pixel is one side of a gap like any other but takes the pixel only within that share
    of the margin, so the depth written stays within 0.01 of the face's own range: a face seen edge-on has its
    whole depth inside a hairline, and a wall in the shadow height map's plan is a line as tall as the building.
  - A slit the model itself has, wider than the margin (a roof ending up to 10 cm short of the next face), is
    not a gap of this kind and is drawn as it is: 226 single pixels in the test area's buildings show what is
    behind one.
- **Depth.** "Depth" is `camera.depth(e, n, z)`: metres along the view ray, smaller is nearer the camera. Every
  layer that draws something ships its depth (principle 4).
- **Light.** No layer except 9 (light) and 10 (night) carries light: colour layers are albedo, evenly lit
  (principle 3).
- **Nothing that moves** is in any layer's input or output (principle 5): no vehicles, people, boats, birds.
- **Check ids.** `<part><n>` (for example P7, F3, L4.2). Severity "gate" fails the build; "report" is measured and
  shown only. Each check names its measurement, its threshold (from params.json) and up to eight failing examples.
- **Areas.** `test` (Grund, Pfaffenthal and the Bock) and `commune` (the City of Luxembourg, 24 quarters), as
  polygons in `v2/config/areas/`. Everything is built and approved on `test` first (principle 7).
