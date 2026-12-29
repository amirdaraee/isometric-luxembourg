# Layer 5: Building colour (albedo)

**Purpose.** The buildings' colour, evenly lit, with no cast shadows, cut to the exact 3D outline.
**Made by:** the bake-off winner (A all code, B code + AI materials and landmark portraits, C AI-painted buildings).
Chosen by `params.json` art.method (or `V2_ART`); each method builds into its own stage folders.
- **A (built, phase 2, `v2/layers/art_a.py`):** per building a facade colour (palette `buildings.facade_*`, or
  sandstone), a roof (slate, dark slate, tile, old tile; flat roofs gravel); walls with a sandstone plinth, a cornice
  line at each floor line of the facade layout, an eave cornice and, on some buildings, quoins; roofs with courses
  parallel to the eave and staggered joints; windows with a white frame, glazing bars and a sill line, shutters on
  some buildings where they fit the wall; doors with panels and a fanlight; garage doors; shop fronts with glazing
  bars and a striped awning band. All of it computed per pixel from the pixel's place on its surface, so it is fixed
  to the 3D model; ink outlines where surfaces meet.
- **A, fronts as the photos show them (6 Dec 2026, the owner of the first build of the centre: "most of the
  buildings are the same", "I want a true to reality design"; spec [`fronts.md`](fronts.md)):** a building whose
  front was read off the state model's wall photos has that facade colour (six more palette facades for what the
  photos show and the cartoon's thirteen lacked: ivory, beige, concrete, slate, dark, brick). A modern or a glazed
  front is drawn plain: glazing in a thin dark frame (`frame_modern`) with one upright bar where the pane is wide,
  no stone surround, sill, cornice lines, quoins, banded ground floor or shutters, and a thin coping for an eave
  cornice. A historic front in yellow sandstone is ashlar. Shutters as seen; where the photos cannot tell (most
  houses), the old rule's 45% of houses. The floor cornices follow each wall's own storey heights. A building of
  `landmark_styles.json` and every place of worship keep their own entries.
- **A, the dressings as the photos show them (7 Dec 2026, the owner with a photograph of the Hôtel de Ville:
  "your hotel de ville is nothing like this", "do everything right, color, windows, doors, roofs"; spec
  [`fronts.md`](fronts.md) rules 6 to 12):** a window whose row has a stone head in its wall's photo gets wide
  jambs (0.3 m), a frieze and a cornice slab wider than the frame; on a building entered with `pediments`, a
  pediment over the slab of a wall's lowest row. A *grand* front (the reading's "historic", a building's own entry,
  or one read with sandstone frames and corner stones) has its dressings in sandstone (`trim_stone`): corner
  stones long and short in turn with their joints, window frames 0.22 m wide, storey bands 0.26 m high, a
  cornice with a row of dentils under it; no shutters unless its own entry says so. Where a building's dressings
  were read (or told by the reader on the laptop, `fronts.md` rule 13: then frames only), its trim is the read
  one (`trim_stone`, `trim_grey`, `trim_white`, `trim_red`, or none), frames,
  bands and corner stones are as read, and nothing is by the building's id; shutters are those seen, in their
  colour (`shutter_white` and `shutter_brown` are new), and none where none could be told. A base storey read as
  stone, or entered so, is sandstone ashlar under the building's first storey line.
- **A, the rule as often as the readings (7 Dec 2026):** where nothing was read of a house, the rule gave it
  frames and storey bands always, corner stones on 35% and shutters on 45%. The readings of the test area found,
  on 275 houses: frames on 75%, bands on 20%, corner stones on 6%, shutters on 1%. The rule now gives each as
  often as that (`art_a.RULE_SHARES`), by the building's id. A well-known building, a church and a grand front
  keep their frames and bands.
- **A, richer (phase 3, after gate G2 chose A):** every building in its own tone of its colour; 13 facade colours
  and 7 roof colours; coursed ashlar on stone buildings, a banded ground floor on some rendered ones, a faint mottle
  on render; a stone surround with a lintel, keystone and sill round every window and a surround and lintel round
  every door; windows with a cross or six panes, each window's glass its own tone; gravel on flat roofs. All of it
  per pixel from the pixel's place on its wall, straight by construction.
- **A, v1's cartoon look (owner, 26 Nov 2026: "can't we move toward the cartoonish style of v1?", and of four
  samples of the cathedral the one closest to v1).** This replaces the colours and the surface texture of the two
  entries above; the drawing (plinths, cornices, surrounds, windows, doors) stays.
  - A house's colour (owner, 26 Nov 2026, seeing the area all in v1's cream: "bring back diffrent bulding colors
    as well", "other colors can be more cartoonish", "but the art style remains"): one of the 13 facade colours by
    the building's id, as before the cartoon look, each stronger (`buildings.facade_*`), in the building's own
    tone. No data says what colour a house is (the photo is from above), so this stays a rule. A well-known
    building keeps the colour its entry in `landmark_styles.json` names. The first cartoon build's family of seven
    creams (`FACADE_SHARES`) is gone.
  - A roof's covering is the one the orthophoto shows (owner, 26 Nov 2026, asked why all roofs were grey: "Real,
    from the photo"; scene.md, "Roofs"): slate in four shades, bright or brown tile, a flat roof grey, under gravel
    or planted. A flat roof is not one plain colour (owner, 27 Nov 2026: "top of flat buildings look dull"; of
    three samples: the rim and a surface). Its surface is drawn by what covers it: gravel flecked stone by stone
    (one in every 0.35 m), a grey membrane in sheets with a seam every 1.5 m, a planted roof in tufts (one in every
    0.7 m). A stone or a tuft is a round dot, lighter or darker than the roof, that covers 40% of its cell: the
    roof's own colour stays the larger part of any patch of it, so the middle tone of even a small roof is the
    roof's own (the shadow detector, L5.1; with whole cells toned, a planted roof of 150 pixels read 16% apart in
    and out of the photo's shadow by the luck of its few tufts). Round every level part of it runs a pale parapet
    rim 0.45 m wide (`buildings.roof_rim`) with a dark line inside it, where the roof's mean width is 2.5 m or more
    (on a narrower roof the rim would be most of it). The rim is a material of its own (class trim, as a wall's
    stone trim), and the top of a part (a dormer, a chimney) has none. The rim follows the roof's own mesh, so a
    step between two levels has a rim on both. Nothing is invented: no roof lights, no plant.
    A roof the photo does not read is slate by rule; a well-known building's own roof wins over the
    photo. In the test area 3 of 999 pitched roofs read are tile: the real roofs are slate. Slate is v1's, measured
    in v1's art (106, 115, 129 lit): darker and bluer than the first cartoon build's (owner: "Darker and bluer, as
    v1").
  - Roofs carry v1's lines: a light stroke down the slope every 0.9 m (`ROOF_STROKE`), drawn by coverage as the
    courses are and fading out on a face too small to hold them, so no face of a roof differs in tone from another
    (L5.1); the courses parallel to the eave stay, fainter; the staggered joints are gone.
  - Fills are clean (`GRAIN` 0): no paper grain, no mottle on render, no stone-to-stone or slate-to-slate tone, on
    buildings and on structures' stone. Ashlar keeps its joints, fainter.
  - Window glass is v1's dark blue (`buildings.window`); frames, cornices and quoins a warm white (`trim`).
- **A, places of worship (owner, 13 Nov 2026):** the walls the facade layout marks as a church's (facades.md rules
  14-20) are drawn as a church, not as a house. Walls: stone (the kind "place_of_worship" of
  `v2/data/structures/landmark_styles.json`; a building's own entry there goes first), coursed ashlar, no cornice
  at floor lines, no banded ground floor. Windows: the layout's rectangle drawn by its kind, its outline the
  arch itself (round or pointed) or a circle, with a stone frame along it. No shutters. Doors: planks under a
  round arch, in stone, no fanlight. No light in any of it. A building that is mostly church (half its footprint
  or more) is stone all over; where the church is a smaller part of a building, only its walls are.
- **A, a part in sheet metal (owner, 23 Nov 2026: the cathedral's central spire is copper gone green, "do it"):**
  a well-known building's entry in `landmark_styles.json` may list `clad` parts: a name, the centre and radius of
  an upright cylinder, the altitude it starts at, and a palette colour (`roof_copper`). Whatever the model has of
  that building inside the cylinder, walls and roofs alike, is that one colour with the paper's grain: no slate
  courses, no ashlar. It is a material of its own (class trim), so the shadow detector compares it with itself and
  a painting's colours do not reach it. The cathedral's central spire and its lantern are one entry; its two
  tower spires are slate, as they are. **A rounded shell** (owner, 23 Dec 2026: "this roof does not seem right"): the
  metal roof behind the Cercle Cite is some four hundred small flats in the model, and its photo is what it mirrors. A
  part with a `shell` is a box (`half`, from the centre) instead of a cylinder, one metal in even bands from foot to top
  (`levels`, `tones`) with a light line along its `shoulder` and the sheets' seams (`seam_m`) running up to it.
- **A, a rendered church (owner, 23 Nov 2026: the three churches' real wall colours, "yes"):** a church whose
  own entry in `landmark_styles.json` gives a `facade` colour is rendered in that colour with a faint mottle,
  not stone: Saint-Michel cream, Sainte-Cunégonde white, Neumünster Abbey with Saint-Jean du Grund ochre (the
  whole building, wings and church alike, as it is). An entry may name `stone_parts`: each a name and its outline
  on the ground; the building's walls that stand in it stay coursed sandstone (Sainte-Cunégonde's tower). It may
  set `quoins` true or false where the photographs show corner stones or none (Saint-Michel: true). Chosen by
  hand from the photographs named in `landmark_facades.json`; nothing else about the walls changes.
- **A, places of worship, round two (owner, 13 Nov 2026, "One more round"):** what the layout's rules 21 to 30
  place is drawn so (`church_rgb` and `walls_rgb` in `v2/layers/art_a.py`):
  - *lancet:* a sill, leaded glass, a lead line up the middle;
  - *traceried window:* a stone mullion 0.2 m wide, two lights with their own heads springing where the window's
    does, and a round top light that touches them and the arch;
  - *rose:* a wheel: a hub, 8 spokes (12 from 3.4 m across) to a stone ring, and as many between them from the
    ring to the frame; *oculus:* a round window with a cross of stone bars;
  - *belfry opening:* wooden louvres in a stone frame, a stone mullion from 1.2 m wide; no glass;
  - *portal:* two orders of stone round the arch, a tympanum over a lintel, two plank leaves;
  - *walls:* a string course under the sills, a corbel table under the eave of a wall 5 m high or more, and the
    buttresses: the wall's own stone a little lighter, between dark upright lines, with a set-off at 55% of their
    height and a narrower upper stage. A buttress is drawn, not built: it casts no shadow.
  - *stained glass by day:* seven panes in ten are stained, in the palette's four colours at 85% strength, and
    every pane is scaled to the plain glass's brightness. Colour varies, brightness does not, so L5.1 measures
    one glass whichever way a wall faces. The gate and its limit are as they were.
- **A, landmarks as they are (owner, 23 Nov 2026):** an opening of a described wall (facades.md rules 31 to 35)
  says its own head, where a rule's opening has its church's: pointed, round, or flat. A flat head is a lintel:
  the opening is its rectangle, with the same stone frame, sill, leaded glass and lead line as a lancet. Nothing
  else is drawn differently: a described two-light window is the traceried window above.
- **B, C (stopped at G2, 10 Nov 2026):** `v2/layers/bakeoff.py`, `v2/bakeoff/` (kept as the bake-off's record).

**Inputs.** Scene buildings (ACT LoD2: footprint, walls, roof planes, roof shape, installations; `mesh.npz`),
the facade layout (`facades.json`), the palette (`buildings.*`). For B and C: unlit renders of the mesh (flat
material colours, ambient light only, no orthophoto drape).

**Output.** RGBA tiles; alpha = the mesh's coverage; depth = the mesh's depth per pixel; an id tile set (building
index) for hover.

**Rules.**
1. Albedo only: no sun shading, no cast or contact shadows painted or rendered in (layer 9 lights it).
2. Every pixel is inside the building's projected 3D outline grown by ≤ 2 px (the POC cut rule); anything outside
   is removed by the cut, never by a later patch.
3. Windows sit at the facade layout's positions (A: drawn; B: material windows placed there; C: painted, then
   held to them by the line score).
4. AI layers are painted on unshadowed input at ≤ 0.125 m per model px so a window covers ≥ 2 latent cells.

- **Walls down to the ground (owner, 27 Nov 2026: "building is floating").** ACT's walls end at the model's own
  ground surface, one height per building. Where the LiDAR ground at the outline lies lower, the building stood in
  the air (in the test area 91 buildings by more than 0.5 m, 16 by more than 2 m). For every outline edge whose
  ground (sampled every 0.5 m along the edge and 0.5 m outside it) is more than 0.1 m under the base, the wall is
  continued by one face from the base to 0.5 m under the lowest ground along that edge
  (`geometry.wall_skirts`, params `buildings.skirt`). The face lies in its wall's plane, so it is drawn as that
  wall's base course (the plinth's stone).

**Checks.**
- L5.1 (gate) No baked shadows: on each building the mean luminance of the same material on sunlit and shadow
  sides (for the photo's sun) differs by ≤ 5%; the shadow detector finds nothing (brief 5). A material is
  one building's surfaces of one class. Where a building's walls are of two colours by design (a church that is a
  part of it, a part left in bare stone: four buildings in the test area), the shadow is compared with the lit
  pixels of the nearer colour (28 Nov 2026: a strip of cast shadow on Neumünster Abbey's rendered wing was
  compared with the lit stone wall of its church beside it, 13% apart; comparing face by face was tried and did
  not part them, the two walls are parallel).
- L5.2 (gate) Line score: building edges and window rows within 1 px of the 3D model's lines over 95% of their
  length (brief 6). Measured (`check_lines`, phase 2): every crease (surfaces meeting at 20° or more, or of
  different classes) and outline of the model, and the top and bottom of every window (of an arched church window,
  which has no straight top, the sill; of a round one, nothing), sampled every 0.25 m where
  layer 5 shows that building; the drawn line is the luminance step (>= 12/255) across the projected line nearest
  to it, within 3 px; it must lie within 1 px. Building edges and window rows are scored separately, each >= 95%.
- L5.3 (gate) 0 pixels outside the outline + 2 px (cut rule); 0 building pixels missing inside it (> 99.5%).
- L5.4 (gate) No cars (vehicle detector on every input and output; brief 9).
- L5.5 (gate) Seams and layer-off checks.
- L5.6 (owner) The bake-off comparison at fixed views (G2).
- L5.7 (gate, `check_lines`) Places of worship: on the buildings that are a church all over (every wall), 0 shutter
  pixels, 0 shop front pixels, and 0 window glass pixels in a house window's colour.
- L5.8 (gate, `check_lines`) Church tracery is straight: the mullion of every traceried window (its centre line
  from over the sill to under the springing), sampled every 0.25 m and scored as L5.2's lines are, >= 95% (the
  same limit, `line_score_share`).
- L5.9 (gate, `check_lines`) No building stands in the air: 0 buildings whose base is more than 0.1 m over the
  lowest ground at their outline and whose walls do not reach that ground.

For private OBJ previews (obj.md), an optional wall `paint_rgb` supplies the flat colour before the same trim,
shutters and openings as other method A walls. The viewer uses the painted area's light and ink settings.
A preview wall may have ordered `paint_bands` pairs giving the start in metres along its base and the
palette colour from there up to the next start. The first strip begins at zero.

### Private architecture comparison

The isolated architecture_pilot renderer tests material profiles in model space before
the V2 outline pass. Resolve the profile by stable building ID in architecture_pilot.json.
Use the building's base and wall tangent to align the glazing grid. Distinguish a podium
from the tower above by height, and fit individual columns around the high walls of a curved colonnade.
Each profile replaces generic window decals on a fresh in-memory scene. Retain the source
doors, gates and shopfronts, including estimates. Their positions and exact column
locations still need verification. Use only in private comparisons. Do not mix the trial with production checkpoints.

The [concert hall](https://www.philharmonie.lu/en/architecture) has 823 columns.
The [engineering reference](https://www.spannverbund.com/en/philharmonie-luxembourg-luxembourg/)
specifies 323 mm diameter and the [hall brochure](https://www.philharmonie.lu/media/j4uhngkb/brochure_bleue_web.pdf#page=19)
describes three or four rows. Three staggered rows are an approximation. The trial uses
measured glazing periods from the private OBJ, with no photo pixels in the renderer.
It remains private pending source and visual review.

The study fits a continuous ring canopy to the post tops and the skylight to the
measured long axis. It is an approximation for comparison with the private model.

### Private covered walkway trial

Use the span audit and the owner's mesh to distinguish a raised walkway from a
solid block. Test only matching sides of the same building over the same path,
with aligned endpoints, a consistent floor level and a width of 2 to 6 m.
Retain the surveyed roof, both ends and all unrelated triangles. Replace the
two full-height walls and their generic openings with a raised floor, rails
and truss members. Spacing and member dimensions are estimates. Check the
clear space under the new geometry. This trial does not change the release.

When drawing a private subset, retain the original citywide tone numbers.
Stream the walls in source order. Count drawn records, shutters, church openings
and reserved house numbers with the same rules as the full opening builder.
Record the original indices before filtering. Keep surviving openings at their
original numbers and fail on an unmatched opening. Before testing any design,
compare the control against the saved city in RGB, depth, normal and ID channels.

For the private framed tower trial use measured periods and offsets per wall
segment. Match by building, source wall and length. Preserve entrances, podium,
roofs and unmeasured surfaces. Exclude party walls, surveyed walls, worship and
ambiguous keys. Wide recessed areas interrupt vertical bars only. Compare the
unmodified crop to every saved tile first. Do not mix a daytime trial into the
viewer without the corresponding night, depth and seasonal passes.

### Private skyline comparison

Match the exact building and source segment, including length. Use the user's
rectified OBJ views to distinguish vertical fins, dark curtain walls, light
frames, bronze screens and arcades within one building. For fins, measure the
relative contrast in each bay and store only opening occupancy. Use the same
grid and occupancy for both geometry shading and night panes. Preserve doors,
shops, surveyed and party walls. Treat dimensions, colours and coverage beyond
the visible reference as estimates. The private comparison remains separate
from the public release.

For measured revisions with stacked or stepped fronts, resolve wall triangles
within their building in both distance along the wall and height. Require all
vertices within 6 cm of the facade plane and the triangle centre inside the
actual outline. Reject overlapping measured assignments. Keep the original
mode available for replaying earlier receipts. Use the surveyed extent for
the grid on stepped elevations. Coloured cladding occupies whole bays and
excludes those bays from the night list. A surveyed glass canopy may have
ribs and folded panels within its measured span and above its spring line.
Its surface remains a roof and casts no baked shadows.
