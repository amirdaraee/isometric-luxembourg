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
3. *The photo's own light*: a plane bluer than its building's lit planes stood in shade, and is brought to their colour
   within bounds. One as warm as they are is another material and stays.
4. *What stood in front*: green on a wall takes the wall's own colour, and so does a wide dark blue patch on a roof (a
   shadow; a rooflight is narrower).
5. *Brush*: what is near the plane's own colour becomes it, the rest is smoothed inside its edges and sharpened.

**The layer** (`render._painted`): a building's pixel takes the paint where the photo's surface is the one drawn
(within `same_m`), else the drawn material. Ink inside a building is lighter (`ink`).

**The openings** (`v2/data/scene/drawn.py`): 1. a surveyed wall (`v2/data/structures/fronts_drawn.json`: rows of windows,
arches, shops and doors, and plain fields such as cornices and corner stones, read by eye off the straightened photo);
2. else the detector's boxes on that wall's photo, a row set straight, none filled in; 3. else nothing drawn over the
paint. The rule's windows, doors and shop fronts go. Dormers, churches and described landmarks keep theirs. An entry
says under `unseen` what no photo shows and is drawn plain.

**Look** (light.json `painted`, params `photo_paint.palette`): a thinner, softer outline, lighter shadows, and the
squares in the pale stone they are laid in. Each release carries its own light and palette, so other areas keep theirs.

**Limits.**
- The photos hold about 10 cm a pixel: without a drawn opening a front is soft close up.
- Where no camera saw (a narrow street's foot, behind trees), the paint is the wall's plain colour.
- The paint is one per heading; the survey of a wall serves the headings that see it.
