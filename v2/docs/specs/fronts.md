# Fronts: the buildings as their photos show them

**Purpose.** A building's walls drawn as that building has them: its colour, its kind, its storeys and the spacing
and form of its windows (the owner, 6 Dec 2026, of the first build of the centre: "most of the buildings are the
same", "I want a true to reality design"). Until then every wall was drawn by one rule: a colour by the building's
id out of thirteen, storeys of 3.6 and 3.0 m, a window every 2.7 m.

**Inputs.** The appearance of ACT's 3D buildings (`data/raw/bati3d`, the same download as the shapes): 29,554 sheets
of aerial photos and, for every wall polygon, its place on a sheet (CityGML `ParameterizedTexture`, theme "Aerial").
About 10 cm a pixel. v1 painted over a render of them. The readings in
`v2/data/structures/fronts_read.json`. Parameters: `params.json` fronts.

**Superseded in part.** An area listed in params `photo_paint.areas` is painted from these photos instead
(`photo-paint.md`, 23 Dec 2026); the principle below holds for the others.

**Principle.** As for the roofs (`scene.md`, "Roofs"): a photo is used to class and to count, never as a colour or a
picture. A wall gets one of the palette's facade colours and its windows are the layout's rectangles, so no shadow,
tree or car of a photo can reach a layer, and windows stay straight by construction (PLAN_V2 section 6).

**Rule** (code: `v2/data/scene/fronts.py`, stage `scene_fronts`):
1. **Straightening.** A wall's photo is brought into the wall's frame (facades rule 1) at 8 px a metre, by one affine
   fit of the polygon's corners to their places on the sheet. A wall whose corners miss the fit by more than 3 sheet
   pixels is not used.
2. **Open walls.** The camera was in the air: a wall with a building within 4 or 9 m in front of it was hidden, and
   its photo shows the roofs and yards that lay before it. A wall counts when at least half of six places in front of
   it lie in no footprint. In a narrow street the camera saw a wall's top and not its foot: a wall is measured in its
   upper 60%.
3. **Measure.** A wall of 3 by 3 m or more with less than 30% greenery: its body (the lighter part) gives its
   colour in the photo, what is darker than 0.72 of the body is glass. A building's colour is that of its better lit
   walls (the lighter half by area). With the photo's haze taken off, the nearest palette facade is its front *by
   measure*.
4. **Reading.** The best three walls of every building of 40 m² and 4 m or more go on sheets
   (`python -m v2.data.scene.fronts <area> <folder>`), six buildings a sheet. A vision model reads each building off
   its sheet into the same few words: front (a palette facade), kind (house, modern, glazed, historic, blank),
   storeys, the windows in one storey of one named wall, their form (small, tall, wide, band), shutters (true, false,
   or not to be told), and whether it is sure. The readings are kept in the repository; `by` says what read each
   area and when.
5. **Decision.** A building's front is its reading where that is sure, else its measure (since rule 13 the colour
   the reader on the laptop gives that measure), else none: then the art's rule decides as before. From a sure reading come also the storey heights (the rule's ground floor, the rest of
   the eave height shared by the other storeys; a count the height cannot hold is not believed), the bay (the named
   wall's length over its windows) and the window's size by its form.

**The wall photos and the detector** (code: `v2/data/scene/wallphotos.py`, `wall_detect.py`; stage
`scene_wall_photos`; the owner, 7 Dec 2026, with a photograph of the Hôtel de Ville beside the first result: "your
hotel de ville is nothing like this", "do everything right, color, windows, doors, roofs"). The reading's few words
gave a building its storeys and a count of windows; their size and place stayed a rule's, and so did every stone
dressing. The photos hold more than that:

6. **Photos.** The open walls of 4 by 4 m or more of every building of 40 m² and 4 m or more, the best six of
   each, are written as images at 12 px a metre.
7. **Detector.** OWLv2 (an open-vocabulary detector, from the local cache, in its own environment; nothing
   downloaded, nothing paid) is asked on each for "a window", "a door", "an arched window", "a shop window" and
   "a balcony". A wall is cut into square crops as high as itself, enlarged to the model's 960 px. A box counts
   under the query it scores highest as. The boxes are kept as they come, in metres in the wall's frame.
8. **Grid** (`fronts.grid`). The boxes of a window's size are gathered into rows by their height on the wall and
   their size. A row of one box on a long wall is a stray (a van, a sign) and goes; of two rows in one storey the
   one of more windows stays (lamps between windows). In a row every window gets the row's sill, head and width:
   their medians, so a row is straight by construction. The pitch is the usual distance between neighbours; a gap
   of whole pitches inside a row is filled, and a row with half the wall's columns or more gets the others (a
   window behind a flag or a tree).
9. **Heads.** A window in a stone frame with a head over it is boxed whole by some queries and by its glass by
   others. Where a row has both, its size is the glass's and what the whole boxes add above is the *head* (m); a
   row boxed whole throughout takes the wall's glass width.
10. **The building** (`fronts.as_seen`). Its main wall is the seen wall of most windows: its rows, as altitudes,
   are the building's storeys, its pitch the bay, its window the size. The colour of the wall *between* the
   windows of its best lit seen wall (lit: 170 or more of 255) decides between the plain renders (white, ivory,
   beige, grey, concrete): the reading tells a painted or a stone front from a plain one, the measure between the
   windows how light and how warm a plain one is.

11. **Reading the dressings** (`fronts.style_sheets`, `v2/data/structures/fronts_style.json`). The seen walls of
   every building whose windows were seen (up to two, enlarged three times) go on sheets, four buildings a sheet,
   and a vision model reads each into fixed words: the wall's colour between the windows, the kind, the trim
   (none, sandstone, grey, white, red), whether it frames the windows, runs up the corners (quoins) and in bands
   between the storeys, shutters and their colour, balconies, the ground storey (shop, arches, stone, plain,
   hidden), and for each wall whether its photo shows the building's own wall or what stood in front of it (a
   roof with dormers, the house across the yard).
12. **With the dressings** (`fronts.with_style`). A wall whose photo is not its own is not seen. A sure reading
   gives the record its `style`, its kind and its wall's colour (between two plain renders the measure of rule 10
   stays).

Measuring a frame's or a corner stone's colour beside the wall's from the same photo was tried and is not used:
the boxes are not sharp enough to tell a 25 cm frame from the wall beside it.

13. **The reader on the laptop** (`v2/data/scene/reader.py`, `fronts.with_reader`; the owner, 7 Dec 2026, of
    reading the centre as the test area was read, a million tokens and more for 1,241 buildings: "this is not
    efficient"). Rules 4 and 11 are readings by a vision model, paid for a building at a time. What they said of
    the test area is kept, and a small model learns it: the detector of rule 7 gives, from the same pass, what its
    vision tower holds of each wall photo (768 numbers, `vectors.npz`), and a ridge classifier on those answers
    three questions. Of a wall: is the photo the wall's own (rule 11's `own`). Of a building: its kind; whether a
    trim frames its windows. A fourth is asked of a building's measured colour (rules 1 to 3): which palette
    facade a reading would have given it. Each answer has a margin, and the margin from which the held-back fifth of the read
    buildings was answered rightly nine times in ten is kept with the model (`reader.sure_at`): an answer is
    *sure* from there, and some answers never are.
    A building with a reading of its own keeps it. Of the others: a seen wall the reader is sure is not its own
    is not seen; the kind is the reader's where it is sure and the first reading was not; where walls were seen,
    the windows have a frame where the reader says so (sure or not: a "yes" was right 83 times in 100), in
    sandstone on a white, cream or beige wall and in white paint on a coloured one (`reader.trim_by_front`: the
    commonest in the readings, right about six times in ten). The trim's colour, bands, corner stones, shutters,
    balconies and the ground storey the reader cannot tell (tried: no better than the commonest answer, or never
    sure); they are not drawn on such a building.
    The colour of a building that was never read is the reader's, of its measure (`front_by: reader`), in place
    of rule 5's nearest plain render: that rule took a wall in shade for concrete (on the test area's 869 read
    buildings right 21 times in 100, and far from the read colour 35 times; plain white everywhere would be right
    36 times). The reader is right 50 times in 100 and far off 13 times: white, ivory and beige are close, and it
    mistakes them for one another. A colour read on fewer than fifteen buildings is no answer of its own.
    The model is `v2/data/structures/fronts_reader.npz`, made by `python -m v2.data.scene.reader train test`
    after the test area's `scene_wall_photos`; it holds the test's figures (`about`).

**What follows from it.**
- Layout (`facades.md` rule 10): storeys, bay and window size per building; a glazed front's glass from post to
  post; no windows on a front read as blank.
- Art (`layer-05-buildings.md`): the facade colour; modern and glazed fronts with plain glazing in thin dark frames
  and no stone surrounds, cornices, quoins or shutters; ashlar on a historic front in yellow sandstone; shutters as
  seen, and by the rule where the photos cannot tell (1% of houses since rule 13: as often as the readings found
  them; 45% before).
- Layout (`facades.md` rule 11): a seen wall has its own windows, row by row; a wall of the same building that
  was not seen gets the building's rows at their altitudes; a door the rule placed moves under the nearest seen
  column.
- Art: over a window whose row has a head, a wide stone frame, a frieze and a cornice slab. A *grand* front (the
  reading's "historic", or a building's own entry) has its dressings in sandstone: corner stones long and short in
  turn, window frames, storey bands, a cornice on dentils.
- Art, where the dressings were read: the trim's colour, frames, bands and corner stones as read, and none by
  chance (no banded ground floor, no corner stones by the building's id); shutters where they were seen, in their
  colour, and none where none could be told; a base storey in bare stone where the ground storey was read as
  stone. A front with sandstone frames and corner stones is drawn as a grand one. Balconies are read and not yet
  drawn.
- Layout: no shop fronts by the shopping-street rule where the ground storey was read as plain, stone or arches.
- A building entered in `landmark_styles.json`, and every place of worship, keeps its own entry: those were set
  from better sources. An entry may now say `grand`, `pediments` (a pediment over the heads of a wall's lowest
  row) and `base: stone` (the base storey in bare sandstone). The Hôtel de Ville has one, from the owner's
  photograph.

**Limits.** The photos are from the air and small: an ordinary house front is 60 to 100 pixels wide. They tell a
wall's colour roughly (white, cream, grey, sandstone, brick, a strong paint), its storeys and its windows across;
they do not tell shutters, doors, shop signs or ornament. Ground floors are often hidden. Of the test area's 1,241
buildings, 1,089 were put on sheets.

**Output.** `scene_wall_photos`: `walls.json`, `walls/<name>.png`, `boxes.json`. `fronts.json`: `{"buildings":
{id: {"front", "source": "read" | "read, not sure" | "measured" | "seen", "kind", "floors", "ground_m", "floor_m",
"bay_m", "window", "form", "shutters", "rgb", "true", "dark", and where its windows were seen "rows_z" (sill and
head altitudes and the head over them), "lines_z", "body", "colour_by", "seen_walls", "wall_windows": {wall id:
{"windows", "heads"}}}}, "counts"}`.

The wall detector uses V2_TORCH_PYTHON when provided, like the front reader.
Otherwise it retains the offline uv command. Both use local model weights.

## Curtain wall audit (private, read only)

Run `python -m v2.build.glass_pilot` on the checked commune. Test modern walls at least
40 m high and 10 m wide with more than 70% open exposure. In the interior sample require
90% usable pixels, 60% cool pixels and repeated vertical edges at 0.9–1.9 m intervals.
The average normalised correlation at the first three multiples must reach 0.6. A second
wall on the building must support the spacing within 12 cm. Compare current window area
with the existing glazed layout, excluding surveyed, worship, party and blocked walls.
This flags candidates for review only. Never infer glass from height alone. The comparison
does not account for doors or ground clearance and cannot replace the final opening checks.
