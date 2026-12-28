# The scene

One scene per area, built once from raw data and versioned by the build graph (`python -m v2.build <area> scene`).
`scene/<key>/scene.json` indexes the parts (each a stage output with its own manifest). Data sources: DATA.md.

## Terrain (`scene_terrain`)
- **Inputs:** LiDAR 2024 ground (MNT) and surface (MNS) models, read as windows of ACT's national COGs: 0.5 m on
  every area (`params.json` areas.*.terrain_step_m), over the area's bounding box + margin.
- **Rules:** cells without data are filled from their nearest neighbour and counted; slope in degrees;
  class 1 *steep* where slope ≥ 35°, class 2 *cliff* where slope ≥ 60° and the drop over 3 m ≥ 2.5 m. OSM
  retaining walls, city walls, walls, cliffs and embankments are kept as lines with their top and foot measured on
  the terrain 1.5 m either side (`walls.json`).
- **Pits in paved squares** (`terrain.square_pits`; owner, 27 Nov 2026: "what are the holes inside the yard
  for?"). The LiDAR ground has small deep pits in paved squares (light wells, stairs down to a car park, works
  open on the day of the flight); with nothing known to draw in them they showed as rock patches in the paving.
  Inside an OSM pedestrian area (`highway=pedestrian`, `area=yes`), a dip that goes more than 1 m under the
  square's level (the median ground within 20 m) and covers at most 150 m² is put at that level, out to where it
  is within 0.3 m of it; the filling is repeated until no such dip is left. Larger dips are kept: they are the
  square's own shape. The ground model is changed before slope and classes are computed, so every layer sees the
  filled ground.
- **The ground gives way to the buildings** (`terrain.free_buildings`; owner, 27 and 28 Nov 2026: "this is
  totally wrong", "building inside cliff", and of a first sample: "do you see these as acceptable?"). The surveys
  disagree at buildings: the building model is measured, the LiDAR ground under and beside a building is not (the
  survey sees the roof). On a cliff side the ground ran over roof terraces and up walls: 9 m over the base of a
  house built against the rock. One rule of precedence: the ground gives way to a building as far as the building
  needs to be seen, and no further.
  1. Beside a building: a crust of ground left between a building and lower ground, narrower than 5 m and more
     than 1 m high, is taken down to that lower ground (the ground's opening over a disc 5 m wide, with every
     building taken as a hole down to its base: the lowest point of its model's ground surfaces, read from the
     ACT file by the same code as the buildings stage; within 5 m of ground standing more than 0.5 m over a
     base). It showed as teeth of rock up the walls.
     Level ground is no crust. A piece of 8 m² or more that slopes less than 20° is a ledge a house stands on,
     with its paving and its trees, and it stays, with the cells within 1 m of it that do not stand over it (its
     rim, its foot at the wall). Level ground within 2 m of ground standing through a roof does not count: that
     is the roof's terrace going on a metre or two past the outline, and it goes. Measured in the test area on
     what a rule without this took down: the teeth are 0 to 16% level (2 m² at most), the ledges 31 to 89%
     (18 m² at least). Width does not tell them apart: the teeth are 1 to 2.2 m wide, but a paved terrace with
     five trees before a house is under 3 m in places. Without the test of level that terrace went, and jagged
     trenches ran along the walls of ordinary streets (the second full build).
     Wide ground beside a wall stays, whatever its height: a street uphill of a house is not dug out (a first
     rule that lowered a 1 m margin round every outline dug a trench along such walls).
  2. Inside a building's outline the ground is never above the ground just outside the nearest wall (so none
     laps over a wall) and never nearer than 0.5 m under the lowest point of the roof surface over it, or of one
     within a cell of it (so none shows through a roof). The ground outside the nearest wall is evened out over
     1 m: along a wall on a steep slope the nearest cell's height jumps from cell to cell, and in the third build
     the ground met such walls in a saw's edge. (Leaving the ground inside as surveyed wherever the ground
     outside was not taken down was tried on the real data: ground lapped up the walls again, in the owner's own
     crop.) The roof is taken surface by surface, from the ACT file: with one height for the whole building, a
     low annex made the street beside the main house count as ground standing through a roof.
  3. The step up to ground that stays lies outside the building and runs along its wall. The ground within
     1.5 m of an outline, next to ground that step 2 took down under a roof, goes down to that roof's lowest
     point at the wall and rises to its own height over those 1.5 m, by its exact distance from the outline. A
     house freed from a cliff that rises over its eave has that cliff as a steep face behind its wall. With the
     step at the outline itself, inside one cell, the shadows' height map threw needles of shadow up the rock
     behind the roof (second build). With the cells that touch the building taken down whole, the face followed
     the grid in stairs and showed as stripes when the sun stood beside it (third build, at 09:00). A slope cut
     back from the lowered ground at 2:1 was tried on the real data: behind a house at a cliff's foot it cut 24 m
     into the cliff. A road's, a tunnel's and a way's ground is not taken down this way.
  The ground inside an outline is not dug to the building's base. A first build did that. The pits under the
  buildings (28 m at the deepest) took down everything that reads the ground there: a steep lane's roadway, a
  passage through a house, two tunnels' mouths, the rock over a casemate, the height of 243 ways; the shadows'
  height map threw false shadows along the eaves (layer-09-light.md); and Fort Obergrünewald, which lies under
  its own earth, was drawn as a house with a flat roof. So what else stands on the ground keeps it:
  - *a way's ground*: cells within 2.5 m of a road's, path's or track's line and within 1 m of the way's own
    height. The way's own height is the ground under its line, as its lower quartile over 20 m (a line drawn a
    metre off a path at a cliff's foot runs over the cliff's top for a stretch) plus half of what that climbs
    over 5 m either side (a steep lane: the quartile alone lies a metre under it). It is never taken down as a
    crust, unless it is a patch under 6 m² that touches no ground that stays (needles of rock by a path's line).
    Inside an outline a path's ground stays where the building covers it (the surface model 2 m or more over it:
    a path under an arch); where it would stand over the roof, the building wins;
  - *a road's or a rail's ground*: within 2.5 m of its line it is never lowered, as a crust or inside an
    outline (a road's line is surveyed; a path's is drawn by hand). The same holds inside an outline for every
    way mapped as a tunnel or a passage;
  - *ground that is itself the top*: where the survey's ground lies on a building with nothing of the surface
    model over it (less than 2 m), in one piece of 1,000 m² or more, it is an earthwork or a deck, with its
    paths, and it stays (in the test area: Fort Obergrünewald, 3,512 m², and a court over a car park, 1,518 m²).
    A smaller piece is a house's terrace (the two of the owner's notes: 469 and 304 m²) and the house wins. No
    data says which is which; the size is the rule;
  - *paved squares* (a square's level wins over the base of what stands in it) and *the ground over the
    casemates' galleries* are left as they are.
  The rule never raises a cell, and runs before slope and classes are computed, so every stage and layer sees
  one ground.
- **Output:** `terrain.npz` (mnt, mns, slope, cls, e0, n0, step), `walls.json`.
- **Checks:** TR1–TR10.

## Water (`scene_water`)
OSM natural=water, waterway=riverbank, landuse=reservoir/basin and outdoor pools as polygons; rivers, streams and
canals as lines (culverts flagged). Output `water.json`. Used by trees (thinning) and checks.

## Buildings (`scene_buildings`)
- **Inputs:** ACT LoD2.2 3D buildings 2023 v2 (CityGML, CC0), streamed. The file stores northing, easting, height.
- **Kept:** buildings whose footprint (union of GroundSurfaces) has its representative point in the area and is
  ≥ 2 m².
- **Per building:** ACT id (gml:id), creation date, measured height, ground/eave/ridge heights, footprint rings,
  roof planes (slope, azimuth, area, z range), **roof shape**, walls (3D rings with their surface id), **parts**
  (the BuildingInstallations: dormers, chimneys, porches; the file has no BuildingPart elements), terrain height at
  the footprint.
- **Roof shape rule:** planes with slope ≤ 8° are flat. If sloped planes cover < 15% of the roof area: *flat*.
  Otherwise the sloped area is binned into 4 quadrants around the largest plane's azimuth (a quadrant counts when it
  holds > 8%): one quadrant *shed*, two opposite *gable*, three or four *hip* (*mansard* when four with both
  > 55° and < 45° slopes), else *complex*; prefixed *mixed:* when sloped planes cover < 80%.
- **Mesh:** every surface triangulated (earcut in its plane), vertices relative to the camera origin, with kind
  (0 ground, 1 roof, 2 wall, 3 installation) and building index (`mesh.npz`).
- **Checks:** B1–B7, TR4.

## Facades (`scene_facades`)
See facades.md. Checks F1–F7.

## Trees (`scene_trees`)
- **Input:** ACT LiDAR 2024 tree survey (CC0, crown centroids with height, crown widths and type), cut to the
  commune while streaming (`fetch_trees`).
- **Rules:** keep trees in the area 2–50 m tall (taller are survey spikes: cranes, masts); drop trees centred in a
  building footprint or in water; a trunk cannot stand on the face of a wall or a cliff (owner, 25 Nov 2026):
  the survey's point is the crown's top, which can hang over a face, so a tree whose point is on a face
  gets its trunk on the nearest ground that is not one and not lower, within its measured crown's radius plus 1 m
  (1.5 to 4 m); its top keeps its height above the sea, so its own height is its top above its new foot; a tree
  with no such ground in reach, or too low to be a tree there, is left out (`trees.off_faces`). A face is what is
  drawn as rock (`cliffs.rock_zone`: the cliff cells, the steep cells beside them, the small gaps between them)
  and the cells that touch it (`trees.face_zone`), and no tree is put at a face's foot: its trunk would stand up
  the rock (owner, 30 Nov 2026: "there are trees in places they should not be for example cliffs"; until then a
  face was the cliff cells only and a tree with no ground above went to the foot); a trunk nearer than 1.5 m to a building's outline is put straight out from the wall, 1.5 m from it, and left out where that place is nearer than 1.5 m to any building, in water or on a face (`trees.wall_clear`; owner, 27 Nov 2026: "tree in the building"); crown radius = 0.85 × crown_mean / 2 (the POC's "measured crowns read too big"),
  widened to the tree's shape by species and age (layer-07 rule 1, by the measured height), then
  reduced (bisection) until ≤ 30% of the crown disc lies over buildings, but never under half its shaped radius
  (`trees.min_thin_share`: a crown thinned to nothing is drawn as a pole). Water does not thin a crown: a tree on a
  bank hangs over the river (until 26 Nov 2026 it did, with no least width: 51 trees of the test area were poles,
  one in the Alzette by Neumünster Abbey; the owner, 25 Nov 2026: "the rivers are not good"); base height = LiDAR terrain;
  drawn height = 0.7 × the measured height (layer-07 rule 1; owner, 24 Nov 2026).
- **Output:** `trees.npz` (e, n, base_z, height as drawn, height_measured, crown_r, crown_r_shape,
  crown_r_measured, type, type_survey, uuid, species, species_names, species_rule, species_rules).
- **Checks:** TE1–TE13.

### Tree species (`v2/data/scene/tree_species.py`, `v2/config/tree_species.json`)

The survey says only green broadleaf, red-leaved, conifer or other for a tree. Each tree is given one of the 23
drawn species (layer-07, "Species"); the first of these that applies decides:

0. **register**: the city's tree register (`fetch_city_trees`: Ville de Luxembourg, Service Parcs, 23,940 trees
   with Latin name and cultivar). A register tree names the surveyed tree nearest to it, within 4 m (the register's
   point is the trunk, the survey's the crown's top); where several are near one surveyed tree, the nearest. Its
   species is drawn as the nearest of the 23 (`assign.cultivars`, then `assign.genus`: an alder as a hornbeam, a
   pear as a columnar hornbeam, a cedar as a pine). Such a tree takes its type from its species. The register
   states no licence; it is used by the owner's decision of 25 Nov 2026 (`DECISIONS.md`).
1. **osm**: an OpenStreetMap tree with a species or genus within 3 m.
2. **named**: a street or square whose trees are known (`assign.named`: Place d'Armes and Place Guillaume II
   planes, Montée du Grund limes, Montée de Pfaffenthal horse chestnuts, Boulevard Royal maples, and others).
3. **type**: a conifer is a pine, a spruce or a yew; a red-leaved tree a copper beech or a purple cherry plum.
4. **water**: within 9 m of a river or a pond: the riverside mix.
5. **street**: within 9 m of a street's centre line and not in a wood: one species per named street (drawn from
   the street mix), but for 15% of its trees.
6. **wood**: in an OSM wood or forest, or with 6 trees within 9 m: the wood mix, in patches of 28 m.
7. **park**: the rest: the park mix, in groups of 18 m.

A mix is weighted by the register's shares unless it gives its own weights; a species is only given to a tree
whose measured height is within the species' range. Every draw is a hash of the tree's place: the same tree gets
the same species in every build and in every area. **Rules 3 to 7 are plausible, not true tree by tree**; TE11
reports how many trees each rule set.
- **No trunk on a way** (`trees.way_clear`; the owner, 1 Dec 2026: a trunk through a footbridge at the Bock). The
  survey's point is the crown's top, and a street tree's crown hangs over the street: 167 of the test area's
  trunks stood on a carriageway or a track and 404 on a path or a stair. Such a tree is put straight out from the
  way's line to 0.4 m beyond its edge, on its own side; where that place is on another way, against a building,
  in water or on a face, it is left out (604 moved, 132 left out of 11,943). A tree whose top stays 1 m or more
  under a bridge's deck stands under the bridge and stays. Check TE14.

## Ground cover (`scene_groundcover`)

Vegetated ground where OSM classes nothing (owner, 23 Nov 2026: v1's ground; layer-01 rule 1). The orthophoto
(2023, the tiles v1 downloaded, about 0.39 m a pixel) classes the land; it is never a colour.

1. A grid of 0.5 m over the area. Sample the same grid centres in strips of up to 128 rows to bound memory. A cell is *readable* where the photo has a tile and shows ground that can be
   told: not under a building's footprint, not within 1.5 m of a surveyed tree's measured crown, not in deep
   shadow.
2. A readable cell is *green* where its excess green, (2g − r − b) / (r + g + b), is over 0.07.
3. Measure green and readable shares with a Gaussian of sigma 5 m. Count readable non-green straw
   (green at least 85% of red, over 110% of blue) as vegetation only with at least 35% straw and
   2.5% green in the full neighbourhood. Where the readable share D is below half, add a second
   Gaussian pass over both evidence and support, weighted by 1 − 2D. This gives obscured cells
   more context. With support over 5%, vegetation needs at least 35% of the support. Otherwise
   use the nearest decided cell. Compute the local filters in strips with eight sigma of overlap
   on each side, then fill gaps and remove small patches over the entire grid.
4. Patches and holes under 20 m² are dropped.

`groundcover.npz`: `veg`, `photo` (a tile there), `e0`, `n0`, `step`. `vegetated(grid, e, n)` reads a patch's
border as a smooth line between the cells (layer-01-ground.md rule 2), not cell by cell. Fully dry grass with no green evidence
remains ambiguous. GC1 checks photo coverage on each build.

## Roofs (`scene_roofs`)

Each building's roof covering, read from the orthophoto (`v2/data/scene/roofs.py`; the owner, 26 Nov 2026: the
real roofs, not a share by rule). The 3D buildings give a roof's shape, not what covers it. The photo classes the
roof and never colours it: a roof gets one of the palette's roof colours, so no shadow and nothing lying on a roof
can reach a layer.

1. The photo is read at a grid of 0.4 m inside the footprint drawn in by 1.2 m, not within 1 m of a surveyed
   tree's crown and not in deep shadow. A roof with fewer than 20 such points is not read; the art's rule decides.
2. A point's warmth is (r − b) / (r + g + b): fired clay is red over blue, slate and zinc blue over red.
3. A pitched roof is tile where its median warmth and half its points reach 0.07 (bright tile from 0.15, else
   brown); every other pitched roof is slate, in the shade the photo shows: dark under a median luminance of 117,
   else blue at −0.048 or less, warm grey at −0.022 or more, else plain.
4. A flat roof is planted where its median excess green is 0.07 or more, under gravel where its warmth is 0.03 or
   more, else grey.

The tile threshold lies in an empty stretch of the test area's roofs (three pitched roofs at 0.09 and over, the
next at 0.03); the slate shades' thresholds are the quartiles of what the photo shows there. Test area: of 1,135
buildings 1,111 are read; slate 996 (plain 407, warm 240, dark 233, blue 116), tile 3, flat grey 84, gravel 25,
planted 3.

Checks (`check_roofs`, in G0): RF0 every building has a record; RF1 the photo reads at least 85% of the roofs; RF2
a flat roof never gets slate or tile, a pitched one never a flat roof's covering; RF3 every covering is a palette
colour. Unit tests: `v2/data/tests/test_roofs.py`.

Not known: whether the photo's roofs are moved off their footprints by the building's height (the photo is not
stated to be a true orthophoto). The inset and the median guard against it; on the 40 warmest roofs looked at, the
footprint's centre lay on the roof.

## Fronts (`scene_fronts`)

Each building's walls as the state model's own photos show them: the facade colour, the kind of front, the storeys
and the spacing and form of the windows (the owner, 6 Dec 2026: "I want a true to reality design"). Spec:
[`fronts.md`](fronts.md). The layout (`scene_facades`) and the art read it; a building with no front here is drawn
by the rule, as every building was before.

`scene_wall_photos` comes before it: the open walls' photos, straightened, as images, and the boxes of a detector
asked for the windows and doors on each (`fronts.md` rules 6 and 7). It runs the detector once (about 27 minutes
for the test area's 3,511 walls on the laptop's GPU); what is made of the boxes is `scene_fronts`'s, so changing
those rules does not run it again. From the same pass it keeps what the detector's vision tower holds of each
wall (`vectors.npz`: 768 numbers a wall), which the reader on the laptop is asked from (`fronts.md` rule 13).

## Places (`scene_places`)
v1's 129 landmark cards and 1,035 places, streets and pins, from v1 pixels back to LUREF by the ray inversion on
v1's own terrain (camera.md), then given the LiDAR 2024 height and v2 pixels; v1 pixels are kept for links.
Card contents stay in v1's files (joined by slug). **Checks:** PL1, PL2a.

## Transport graph, transit, structures
See transport-graph.md and structures.md.

## Scope
Every part is cut to the area polygon (S1–S5); the area's extent in v2 pixels is in scene.json.
