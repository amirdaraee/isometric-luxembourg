# Photo paint: the buildings painted from the state model's own photos

**Purpose.** The owner, 23 Dec 2026: "I want to redo a sample part of the map to make it close to reality as possible."
Until then the photos of the state's 3D model were used to class and to count, and a building was drawn of a rule's
parts. Seen beside the photos from the map's own camera, the drawing had lost what makes a place that place: the great
arched windows of the Cercle, a brick front, a sandstone one, zinc and glass roofs, rooflights, terraces. Every house
had one cream, one window and one slate.

**Principle.** The photo is the paint, the drawing is the line. It takes back "never as a colour or a picture"
(`fronts.md`, Principle) for the areas in params `photo_paint.areas`. What that rule guarded against is met one by one:
shade, trees and haze are taken out of the paint, and windows stay straight because they are drawn, not photographed.

**The paint** (`v2/data/scene/photopaint.py`, `photo_paint_gl.py`; stage `scene_photo_paint`, one per heading):
1. Every wall and roof polygon with its place on a photo sheet is seen by the art camera, at the art's pixels.
2. *Haze*: each channel is stretched from the haze's level; a warm colour gets back what the haze washed out, a cool one
   (mostly sky) is held back.
3. *Surfaces*: the triangles of one flat surface are one, measured from the building's own middle. A roof and a wall are never one surface.
4. *A surface's colour* is the most common one of the pixels the map sees of it, a lit pixel counting for more. A
   surface bluer than its building's lit ones stood in shade, and is brought to their colour within bounds. One as warm
   as they are is another material and stays.
   A building's colours are taken from the pixels of all four views, so they are the same from every side. The photos
   were taken on a sunny morning (`photo_sun`, as the walls' own brightness shows): a surface turned from that sun
   (`photo_shade`) is given back what the shade took, the median over all buildings of the sunny side's colour over the
   shaded one's, and is then the sunny side's colour unless clearly warmer (another material). The model does not say
   which way a wall faces: it faces the side it is seen from.
   *Shade that is not the wall's own* (the test area, 23 Dec 2026: whole streets came out dark). The sun had been taken
   to stand south-east; by the walls' own brightness it stood nearly south (165 degrees), and is set so. A neighbour, a
   tree or the valley shades walls that face it too, so: a wall darker than its building's lit colour and of the same
   tint (`same_tint`) is the same wall in shade; a building dark all round is lifted (`shade_lift_to`), without the blue
   or green the shade held, unless two walls towards different sides of the sun are dark (`dark_wall`): then it is a
   dark house. A wall whose photo is mostly leaves, sunlit or olive in shade, has no colour of its own and takes its
   building's.
   *Guard rail*: the median lightness of the walls may not differ by more than `even_most` between the eight ways they
   face (those with `even_least_walls`), or the build stops.
   *A city at a time* (25 Dec 2026): the commune's picture is 12 billion pixels, so it is never held whole. The photos
   are looked at in groups of neighbours (`group_m`), with all that stands before them; what is read of each surface is
   kept, the colours are settled over all buildings at once, and the picture is written in squares of 1024 px, only
   those with a building. The four views lie on one grid of pixels, so a house has the same colour in any area. Checked
   on `square`: with the old alignment every pixel is as before; with the common grid 1.4% of them, a few houses on the
   border between two of the art's colours, fall to the other one.
5. *Clean surfaces* (`settle`; the owner, 24 Dec 2026: "the patch of colours in the roof should not happen, roofs are
   mostly single colour"): a surface is one flat colour, a building's walls that are nearly one colour are one, and its roof is one
   colour a material (`material`: tile, copper, a paved terrace, or grey: slate, zinc, glass). A second grey stays only
   where it covers `second_share` of the roof, or where it is much paler than the rest and large (`pale`: a glass
   roof; shade and stains darken); not where the two are slopes pitched alike that face different ways: that is
   one roof in sun and shade, and it takes their mean (`one_roof_in_two_lights`). A wall far yellower than its house
   whose photo is partly leaves is sun on a tree, and takes the house's colour (`leafy`). Until then a large odd patch was kept as a shape: most were stains and shade.
   *Grey is not blue* (the whole city, 25 Dec 2026: one house in five came out pale blue, one in nine in the test
   area). `wall_tone` is a cool tone, and a grey or white wall with it on was nearest the palette's dove blue. A wall is
   that blue only where its own photo is, before the tone (`blue_from`: houses that are blue
   read 0.17 and more, white ones in the haze up to 0.12); else a grey is light stone, not anthracite either.
6. *What the model calls a roof is one*, however steep: a spire's sides are slate, not a wall (they had come out blue,
   beige and green). A steep part paler or browner than the house's other roofs takes their colour (`spires`).
7. *A stray wall* (`strays`): dark (`stray_dark`) in a light house, or blue or green on one that is neither, is a photo
   of a shade, a tree or a reflection, and takes the house's colour; not brick or sandstone, not a house dark towards two
   sides of the sun, and not where such walls are more than `stray_most` of it.
8. *The art's colours* (`settle.art`; the owner, 24 Dec 2026: "can the colour of the buildings be more vivid? we lack a
   certain art style"): a wall's own hue is made fuller, the more so the more colour it has (`fuller`: stone and white
   render stay pale), and drawn towards the nearest of a palette chosen for the city (creams, ochres, roses, brick,
   sandstone), and so is how light it is (`pull_light`). A pale wall next to no colour is white render under the photo's
   haze, or cream the more colour it has, never grey stone (`render`). A grey roof's hue on the photo is the sky's and the haze's, so its
   lightness alone places it (`greys_at`) on one ramp from dark slate over zinc to pale glass (`greys`, darker than the
   photo; `grey_roof`). The trees' greens in a painted area are deeper and less yellow (`palette`).

**The layer** (`render._painted`): a building's pixel takes the paint where the photo's surface is the one drawn
(within `same_m`), else the drawn material. On a
plain roof the drawn courses of the slates show (`slates`). Ink inside a building is lighter (`ink`).

**The openings** (`v2/data/scene/drawn.py`): 1. a surveyed wall (`v2/data/structures/fronts_drawn.json`: rows of windows,
arches, shops and doors, plain fields such as cornices and corner stones, and flights of steps before the doors, read by eye off the straightened photo);
2. else the detector's boxes on that wall's photo, a row set straight, none filled in; 3. else typical openings, each
marked `guess` (the owner, 23 Dec 2026, of walls whose photo shows a roof, a tree or the road: "typical windows, marked"):
`reader`, the front reader's own boxes from a sureness of 0.60 up; `house`, the rows and window size of the building's
known walls; `rule`, the facade rule's. A known opening is never mixed with a guessed window (check O9; O10 counts
them), a party wall stays bare, and the rule's doors and shop fronts stay as guesses where nothing known is in the way.
4. A house the facade rule gave a door has one (check F8): where known openings took its place, the opening seen down to
the ground is the door, else a clear place gets one, a guessed window or part of a guessed shop front giving way; with
no room at all, the lowest opening read is it, or an end of glass seen over the whole front, or a window over a high
foot, which the door then reaches up to. All are marked `guess`. Openings read only where the drawn ground covers them
do not make a wall known: it gets typical ones above the ground. Dormers, churches and described landmarks keep theirs. An entry
says under `unseen` what no photo shows and is drawn plain. A wall in several flat pieces has an entry a piece,
known by length, height and where it starts (`at`).

**Look** (light.json `painted`, params `photo_paint.palette`): a thinner, softer outline, lighter shadows, and the
squares in the pale stone they are laid in. Each release carries its own light and palette, so other areas keep theirs.

**Limits.**
- A front with neither a survey nor a sure reading has guessed windows: right in kind, not in place or number.
- A small second material on a roof (a zinc strip on slate) takes the roof's colour.
- Where no camera saw (a narrow street's foot, behind trees), the paint is the wall's plain colour.
- The paint is one per heading; the survey of a wall serves the headings that see it.
- Polished sheet metal mirrors: a part listed under `clad` in `landmark_styles.json` keeps its drawn colour, not the paint's.

The paint subprocess opens the texture archive named by the V2 stage in its input spec.
It must match the stage's fingerprinted archive, including in an isolated private data root.
