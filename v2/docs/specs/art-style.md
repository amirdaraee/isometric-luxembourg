# Art style: sunny poster by day, blue hour at night

The owner, 24 Dec 2026: "our version does not have an art style to it. if ours is not artistic what is the point?" Of
six directions drawn from the map's own layers (`data/v2/review/art-directions/`), the owner chose "sunny poster and
blue hour for the night". No image model draws any of it: it is code in the viewer, so it follows the real sun, the
seasons and the weather, at every zoom and heading.

Code: `v2/web/src/gl/style.ts` (inks, shaders), `compositor.ts` (`styleOn`, `windowMask`, `stylePass`).
`?off=style` or the switch "style" shows the plain look. The checks that measure the light run with `look` or the light
off or on a debug layer, where the style is never on.

## Rules

1. **Day: a poster in few inks.** Each surface takes one ink by what it is (wall, roof, tree, ground, green, water,
   snow, a thing) and by its lightness times its light: lit, or not. A wall takes one of eight pairs of inks (in the sun, out of
   it) by the family of its real colour (`WALLS`): white, cream, sandstone, ochre, brick, grey, dark, blue, so that
   neighbours stay different from every side; roofs teal, tiled roofs red; shadows are teal, never grey. A cliff has inks of its own, chosen by its beds and
   clefts and a softer light; faint beds are drawn by rule where the rock is even. A building's own colour chooses its
   ink; it is no longer shown as it is. `?off=style` shows it.
2. **Night: the blue hour.** Every surface keeps its own colour under a violet and blue sky, darker where it is
   closed in; lit windows and street lamps are warm and glow; the top and the foot of the screen are soft (a
   miniature's lens), from close up only.
3. **Dusk** passes from one to the other between 9 degrees of sun and the horizon, with a rose sky.
4. **Windows** are found by the released list of windows, so a dark blue wall is never taken for glass. By day some of
   those in the shade are lit; by night the plain night's share times `STYLE_LIT`.
5. **Names** are light on the dark once the blue hour shows.
6. **Lines** are one ink, thin, fainter from far off: silhouettes, folds, and where one thing ends on another.
7. **Seasons and weather** are the light pass's: autumn has its own row of inks for the crowns, snow prints pale and
   its shade blue, clouds take the cast shadows away.

## Street life (`v2/layers/streetlife.py`, params `streetlife`)

- **Terraces** stand only at places OSM maps as eating or drinking with seats outside, before the nearest front, off
  carriageways, trees, buildings, monuments and event grounds; from April to October. A place with no room has none.
- **Awnings** hang only over shop fronts the photo survey found, with a known shop or place to eat behind them.
- **Drawn by rule, not known:** the number of tables, the colours of the canvas, which shops have an awning.
- **Balconies are not added**: nothing we hold says which buildings have one.
- Check L13.8: no table stands where nothing may.
