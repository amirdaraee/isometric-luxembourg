# Layer 9: Light — sun shading, cast shadows, sky grade

**Purpose.** Daylight that moves: shading from the surface direction, cast shadows from the 3D model for the sun's
real position, and the colour of the hour. **Made by:** code, in the viewer (WebGL), from layer 8.

**Inputs.** Layer 8 (depth, normal, height), the sun model (`v2/config/sun.py`: NOAA position for Luxembourg,
`direction_screen()` in the camera frame), shadow-map tiles (pre-rendered depth from the sun's direction for a set
of sun positions per season, or rendered in the viewer from the depth buffer for the visible area), palette
(`light.*`).

**Output.** A multiply/screen pass in the compositor; optional pre-baked shadow-map tiles per sun position.

**Rules.**
1. Lambert shading of albedo from the normal and sun direction, softened (wrap lighting), **in steps, as a
   cartoon's** (owner, 26 Nov 2026: v1's look): a face is lit by the sun (its term above `sun.toon.bands[1]`),
   half lit (`toon.mid`, above `bands[0]`) or not. The moon's light and the golden hour's fill are not stepped.
   **Not on ground that lies** (owner, 2 Dec 2026, of winter's midday: "fix it"). A face has one tilt, so a step of
   the light is the face's edge. The ground has a tilt of its own at every pixel, and a step there is a contour
   round every hollow: blotches on paving and grass whenever the sun stands near a step. Level ground passes from
   half lit to lit at 19°, where the sun stands all day from late November to late January, and for half an hour
   on any other day. On layers 1 to 4 each step is spread `toon.ground_edge` (0.2) either side of it, wholly where
   the normal's upward part is `toon.ground_lying[1]` (0.8) or more, not at all under `ground_lying[0]` (0.5): a
   cliff is a face and keeps its steps. With the sun high nothing changes (the reference view at 13:30 on 24 June:
   no pixel).
2. Cast shadows: a pixel is in shadow when the shadow map from the sun sees a nearer surface; shadows are tinted,
   never black. Where the sun does not reach, the sky's light is multiplied by `sun.shade` (v1's deep blue shadow)
   on the ground, on roofs and on trees, and by `sun.wall_shade` on an upright face of a building or a structure:
   light off the ground reaches a wall, so it stays light and its windows readable. A roof or a tree's crown never
   gets less than `toon.floor` of the sun, so it keeps its colour inside a shadow.
   The shadow height map (0.5 m cells) is read between its cells' centres (owner, 25 Nov 2026: shadows are not
   smooth, a weird pattern on some buildings): the terrain bilinear; a building, a tree or a structure where more
   than half of the four cells around the point have one, at those cells' mean heights. So the edge of what casts
   a shadow is a line and not steps of half a metre. The march starts 0.5 m off the surface along its normal's
   level part (`march.normal_m`), so a sunlit wall is not shadowed by its own cells (that drew dotted lines down
   walls). The viewer's shader (`hmAt`, `marchTo`) and the reference (`light.py` `hm_at`, `shadow_ref`) do the same.
   **Smooth edges** (owner, 30 Nov 2026: "shadows are not smooth", of a roof's shadow with teeth along it and a
   comb at its corner). Two causes, two rules:
   - *Cover.* A cell was all building or none, so a wall askew to the grid was stored as steps and read as a
     wavy line. The map now stores the share of each cell that a building or a structure covers
     (`heightmap.cover_steps`, counted on 4 x 4 points a cell), and a building or a structure is where the four
     cells around the point are more than half covered, their covers by their weights. A wall's edge is then
     read where the wall is, to about 6 cm. A tree's crown has a rim instead: the cells just past the crown hold
     its top and bottom carried on outwards, the bottom over the top, so the crown ends where the two meet and
     not at a cell's border.
   - *The march.* Its steps grow with the distance (5.5% a step), and a ray could pass through the top of a wall
     or the edge of a crown between two of them: the shadow's far edge came and went with the distance to what
     cast it. An interval between two steps is now read at `march.refine` points when the column at either end
     holds something between the ray's two heights there. The first interval, from the surface itself, is not:
     the surface's own cells are in it.
   A building's top is stored above its own cell's ground. Where the ground steps up at a wall (higher outside
   than under the building), the ground read near the wall is part of the way up the step, and the top added to
   it stands over the roof: false shadows along the eaves (28 Nov 2026, in a build whose ground had pits under
   the buildings; in the survey's own ground the step is 9 m at the worst wall). Nobody sees the ground under a
   building, so in the map's cells under a building that touch a cell without one, the ground is stored as high
   as the highest ground among those, never over the building's top (`light.level_at_walls`). The map's ground
   is read by the shadow march only.
   A building's, a tree's and a structure's heights are stored in units of `light.json` "heightmap" (0.3, 0.25 and
   0.25 m), at most 254 of them. Where an area holds something taller, that kind's unit is as much coarser as it
   needs, in steps of 0.05 m (`light.HeightMap.fit_units`), and the map's own `light.json` "encoding" says which:
   the viewer and the checks read the units from there. (29 Nov 2026: the Red Bridge's deck is 75.2 m over the
   Alzette and was stored at 63.75 m, top and underside alike: a deck with no thickness, and 449 of 10,400 points
   of the valley floor around it had no shadow from it at 13:00. The test area's structures now have 0.3 m.)
   The viewer keeps, for blocks of 4 x 4 cells, a height nothing in the block reaches and whether the block has a
   tree or a structure (`heightmap.ts`); it reads the cells only where a ray is below that height, and their
   second texture only where the block has one: the same shadows with far fewer reads (C2b).
3. Sky grade by sun elevation: golden hour 0–14°, blue hour −6–0°, night below −6° (sun.json presets). The numbers
   are `v2/config/light.json` "grade"; the viewer turns them into the light pass's inputs in
   `v2/web/src/gl/grade.ts`. Nothing of this is in any layer's tiles: layers 1–7 stay evenly lit (L5.1, L9.2).
4. **Day** with the sun high (above 30°) is one constant: `sun.ambient` 0.58 of white sky light, `sun.direct` 0.62 of the sun's
   tint (`grade.day_tint`, a little warm: lit, a white surface is 1.20, 1.17, 1.10; in a cast shadow on the ground 0.17,
   0.20, 0.34), hard cast shadows. The golden hour and the night change nothing here. A colour lit past the
   screen's white keeps its hue: it is scaled back to white's level and mixed towards white by `sun.toon.pale`
   (1.8) times how far over it was. Cut off channel by channel, a sunlit cream wall (red over first, then
   green) turned lemon, 247, 247, 178; now it is 247, 231, 183, and v1's sunlit walls are 246, 216, 166 to
   251, 230, 187.
   The sun was yellower in the first cartoon build (a white surface 1.18, 1.12, 0.97): it turned asphalt beige,
   slate grey and the river pale, where v1 keeps each surface's own colour. Since the owner's "other colors can be
   more cartoonish" (26 Nov 2026) the warmth of a wall is in the wall's colour and the sun is nearly white. An
   upright wall out of the sun is `sun.wall_shade` 1.2, 1.17, 1.12 of the ambient (0.70, 0.68, 0.65 of white):
   light and nearly without a tint, so a wall keeps its own colour in shade. Until 7 Dec 2026 it was 1.15, 1.07,
   0.96, a warm light: once the walls had their colours from the wall photos (fronts.md), a white front out of
   the sun (247, 243, 233) came out at 163, 149, 128, the beige of its beige neighbours; it is 172, 165, 151 now.
5. **Golden hour** (owner, 10 Nov 2026: brighter and warmer, long soft shadows, buildings readable). Full from 6°
   down to the horizon, easing into day between 6° and 14° (the owner, 26 Nov 2026, of three samples at 20:30 on
   24 June, the sun 10° up: until then it began at 6° and was full from 3.5°, and the long shadows before it were
   as dark as noon's, the valley floor nearly black. On 24 June it now begins at about 20:00, not 21:00):
   - the sun is orange (`golden_tint`) and 1.3 times as strong;
   - the sky light is warm (`golden_amb_tint`) and 1.5 times day's, so the shaded side of the valley is not murky;
   - a fill light (`golden_fill`, 0.28) comes from the sky opposite the sun, 35° up, so faces turned away from the
     sun still show their shape (most walls the camera sees at sunset are turned away from it);
   - cast shadows keep the sun's real direction and length, and fade with the distance to what casts them: full
     within 6 m, down to 15% of their strength from 70 m (`golden_shadow_soft`, `shadow_soft_m`). Without this a
     3° sun puts the whole valley in one shadow. The shadow mask the checks compare (V2, V3) is the unfaded one.
   **A low sun before the golden hour** (owner, 2 Dec 2026; `grade.low_deg`, `low_share`). A low sun's long
   shadows are not noon's, at any hour: what the golden hour does for them (the sky's light lifted, the fill from
   the sky opposite the sun, a shadow fading with the distance to what casts it) begins at 30° and has grown to
   half its full measure at 14°, where the golden hour begins. The golden hour takes it on from where its own is
   more (under 10°), so the hour approved on 26 Nov is as it was. The colours stay day's: the sun's tint and a
   white sky. On 21 December the sun is 17° up at 12:30: the sky gives 1.2 times day's light, the fill is 0.11,
   a shadow fades by up to 0.35. Measured on Place Guillaume II at that hour: the ground in shadow has 0.31 of
   the sunlit ground's light (0.23 before), and the sunlit ground's light differs by 8% between its 5th and 95th
   percentile (34% before, the two tones of a step).
6. **Blue hour** (0° to −6°): the sun's own light is gone at the horizon; the warm sky cools to `blue_tint` by −3°
   and deepens to the night's by −6°. No value steps anywhere between day and night (unit test `grade.test.ts`).
7. **Night** (owner, 10 Nov 2026: readable, a deep blue and not black, moonlit): see layer 10 rule 4.

8. **A landmark cutaway's opening** (owner, 13 Nov 2026) is lit by the sky only: the hour's sky light at one
   level on every face, no cast shadow, no sun, fill or moon by direction (landmark-cutaways.md rule 3 and "In the
   viewer"; `light.json` "cutaway"). Only while a cutaway is on, and only on the opening's own pixels.

**Checks.**
- L9.1 (gate) Shadows move with `?hour`: the shadow direction measured from building edges matches the sun azimuth
  within 10° at 08:00, 13:00 and 19:00 (brief 5).
- L9.2 (gate) No ghost shadows: on the albedo layers, the mean brightness inside the 3D shadow mask for the
  orthophoto's sun is within 5% of the lit ground next to it.
- L9.3 (gate) Speed: lighting pass ≤ 4 ms per frame on a mid phone at the reference view.
- L9.4 (owner) Golden hour by code vs an AI-painted golden hour of the same view (G3).
- L9.5 (unit test, `v2/web/src/grade.test.ts`) Day with the sun high is untouched by the golden-hour and night settings; golden hour
  is brighter and warmer than day's sky light; no value jumps by more than 0.012 per 0.01° from 32° to −9°. A
  cutaway's opening: 0.85 by day, about 0.84 and warm at golden hour, about 0.31 and blue at night, always the
  sky's own colour.
- L9.6 (gate, V8 of the viewer check) What the sun lights to the screen's white keeps its hue: of the coloured
  pixels at the top at 13:00 (at least 1,000 in the reference view), at most 0.1% are more than 6° of hue from the
  surface's own colour.
- L9.7, L9.8, L9.9 (gate, `check_heightmap`) The shadow height map against the faces it is drawn from: no cell of a
  building (L9.7) or a structure (L9.8) stands more than the map's unit and 1 cm over the highest corner of the
  faces over it, and no structure's underside (L9.9) hangs as much under the lowest. A face is over a cell when
  its bounding box in plan, grown by a cell, holds the cell's centre. (L9.0 only asks that the released map is
  the one the same code draws again: on 29 Nov 2026 a margin at the faces' edges put 1,698 cells along walls more
  than 3 m over their roofs, streaks of shadow across the roofs, and every check passed.)
- L9.10 (gate, `check_heightmap`) No height in the map sits at the most it can store (255 units).
- L9.11 (gate, V5c of the viewer check) A step of the light is not a contour on the ground: on Place Guillaume II at
  12:30 on 21 December, the light on sunlit level ground (the frame over the ground's own colour) is at most 1.12
  times as much at its 95th percentile as at its 5th.
- L9.12 (gate, V5d) A low sun's long shadows are not noon's: there and then, the light on the ground in shadow is
  at least 0.28 of the light on it in the sun (by their medians). Unit test `grade.test.ts`: the low sun's values
  grow as it sinks, are half the golden hour's where that begins, and the golden hour under 10° is unchanged.
- C15 (gate, `check_viewer`) What the height map does not hold casts a shadow too: the vehicles, which move, and
  an event's objects, which come and go (the owner, 1 Dec 2026: "shadows should cast on everything"). Each casts
  its box's shadow (a fir a cone's), at most 40 m long, on whatever lies behind it from the sun: a pixel is in it
  when the way from the surface it shows to the sun passes through the box (`CAST_FS`; settings `light.json`
  march.cast). The light pass takes it with the map's own shadow: one shadow. With an event's objects in the
  frame at 10:00, at least 200 pixels are darker than with `?off=cast`, and none is brighter. (Vehicles and
  objects took the map's shadows before: a vehicle's pixels are marched, an object's are in the shadow pass.)
  - **What moves casts a lighter and a shorter shadow** (the owner, 3 Dec 2026: "the shadows of cars and other
    moving things are too much"). Every car dragged its box's shadow, as dark as a house's and up to 40 m long:
    under a low sun a black bar across the street and up the walls, moving. A vehicle's shadow is 0.45 of a full
    one, at most 2 of its own heights long along the ground, and fades out over the last 55% of that (`light.json`
    moving). What stands keeps its full shadow; where two meet, the darker is seen.
  - **A thing of rods and air lets the light through.** The big wheel's box is 32 m wide and 33 m high, and its
    shadow was that slab's, over the whole market; a tower crane's box is 34 m long. Such a thing (the wheel, a
    crane's mast, the trampolines' frames) casts 0.3 of a shadow (`light.json` airy; `models.py` CASTS, shape 3).
  - **A model of several things apart casts each thing's shadow**, not the shadow of the box round them all: a
    string of bulbs its two posts' (it cast a wall's), an arch its two posts', the Monument de la Solidarité its
    three walls' (`models.py` CASTS: each thing's middle, size and shape; in the release with the model).

## Large areas

Above 4096 cells on either axis, keep the full pair for the offline reference checks and write 512-cell pages for
the viewer. Each overview takes both channels of every second cell together. The first retained centre stays
fixed. Load up to four pages per axis around the camera, with 240 m on either side for height and rays. Replace
the pair and coarse tops together when all pages arrive, discard stale requests and invalidate kept shadows.
A city view uses at most 32 MiB for the two RGBA textures and 2 MiB for coarse tops. Distant views approximate
thin casters. Test fine and overview shadows on real data before publication.

## Whole-city working memory
Render large height maps in horizontal strips with one extra row on both sides for ground levelling.
Calculate units from maxima across the complete map before encoding any strip. Reassemble the same two
RGBA arrays and the same building IDs in row order. The shell mesh is shared with the artist. Openings
are absent from the shadow geometry. Check height bounds by strips with the original limits.
