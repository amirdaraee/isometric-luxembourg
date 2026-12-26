# Art style: sunny comic by day, blue hour at night

The owner, 24 Dec 2026: "our version does not have an art style to it. if ours is not artistic what is the point?" Of
six directions drawn from the map's own layers (`data/v2/review/art-directions/`), the owner chose numbers 4 and 3: the sunny comic by day, the blue hour at
night. (The words "sunny poster" were first read as number 2, the travel poster, built and replaced the same day.) No image model draws any of it: it is code in the viewer, so it follows the real sun, the
seasons and the weather, at every zoom and heading.

Code: `v2/web/src/gl/style.ts` (inks, shaders), `compositor.ts` (`styleOn`, `windowMask`, `stylePass`).
`?off=style` or the switch "style" shows the plain look. The checks that measure the light run with `look` or the light
off or on a debug layer, where the style is never on.

## Rules

1. **Day: a sunny comic.** Every thing keeps its own real colour, made vivid. The sun is warm and the shade a soft
   blue violet; slate and metal roofs are blue, tiled roofs keep their red, window glass is sky blue. Corners and
   feet are darker (`closedIn`). A cliff takes a softer light, so it is stone and not a sheet with holes. The top and
   the foot of the screen are a little soft from close up.
2. **Night: the blue hour.** Every surface keeps its own colour under a violet and blue sky, darker where it is
   closed in; lit windows and street lamps are warm and glow; the top and the foot of the screen are soft (a
   miniature's lens), from close up only.
3. **Dusk** passes from one to the other between 9 degrees of sun and the horizon, with a rose sky.
4. **Windows** are found by the released list of windows, so a dark blue wall is never taken for glass. By night
   the plain night's share times `STYLE_LIT`.
5. **Names** are light on the dark once the blue hour shows.
6. **Lines** are one dark blue ink, bold round a thing by day, thinner within it, fainter from far off: silhouettes, folds, and where one thing ends on another.
7. **Seasons and weather** are the light pass's: autumn turns the crowns, snow is white with a violet shade, clouds take the cast shadows away.

## Street life (`v2/layers/streetlife.py`, params `streetlife`)

- **Terraces** stand only at places OSM maps as eating or drinking with seats outside, before the nearest front, off
  carriageways, trees, buildings, monuments and event grounds; from April to October. A place with no room has none.
- **Awnings** hang only over shop fronts the photo survey found, with a known shop or place to eat behind them.
- **Drawn by rule, not known:** the number of tables, the colours of the canvas, which shops have an awning.
- **Balconies are not added**: nothing we hold says which buildings have one.
- Check L13.8: no table stands where nothing may.
