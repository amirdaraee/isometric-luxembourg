# Fronts: the buildings as their photos show them

**Purpose.** A building's walls drawn as that building has them: its colour, its kind, its storeys and the spacing
and form of its windows (the owner, 6 Dec 2026, of the first build of the centre: "most of the buildings are the
same", "I want a true to reality design"). Until then every wall was drawn by one rule: a colour by the building's
id out of thirteen, storeys of 3.6 and 3.0 m, a window every 2.7 m.

**Inputs.** The appearance of ACT's 3D buildings (`data/raw/bati3d`, the same download as the shapes): 29,554 sheets
of aerial photos and, for every wall polygon, its place on a sheet (CityGML `ParameterizedTexture`, theme "Aerial").
About 10 cm a pixel. v1 painted over a render of them. The readings in
`v2/data/structures/fronts_read.json`. Parameters: `params.json` fronts.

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
5. **Decision.** A building's front is its reading where that is sure, else its measure, else none: then the art's
   rule decides as before. From a sure reading come also the storey heights (the rule's ground floor, the rest of
   the eave height shared by the other storeys; a count the height cannot hold is not believed), the bay (the named
   wall's length over its windows) and the window's size by its form.

**What follows from it.**
- Layout (`facades.md` rule 10): storeys, bay and window size per building; a glazed front's glass from post to
  post; no windows on a front read as blank.
- Art (`layer-05-buildings.md`): the facade colour; modern and glazed fronts with plain glazing in thin dark frames
  and no stone surrounds, cornices, quoins or shutters; ashlar on a historic front in yellow sandstone; shutters as
  seen, and by the old rule (45% of houses) where the photos cannot tell.
- A building entered in `landmark_styles.json`, and every place of worship, keeps its own entry: those were set
  from better sources.

**Limits.** The photos are from the air and small: an ordinary house front is 60 to 100 pixels wide. They tell a
wall's colour roughly (white, cream, grey, sandstone, brick, a strong paint), its storeys and its windows across;
they do not tell shutters, doors, shop signs or ornament. Ground floors are often hidden. Of the test area's 1,241
buildings, 1,089 were put on sheets.

**Output.** `fronts.json`: `{"buildings": {id: {"front", "source": "read" | "measured", "kind", "floors",
"ground_m", "floor_m", "bay_m", "window", "form", "shutters", "rgb", "true", "dark", "walls"}}, "counts"}`.
