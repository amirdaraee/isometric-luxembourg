# The three.js viewer

**Status:** the owner decided on 30 Dec 2026 to convert the whole map to three.js. Built so far: the square and the test
area (29 Dec 2026) and Kirchberg, cut from the city (30 Dec 2026). The whole city is exported (31 Dec 2026: 10 GB, world
`bde68f2e8cc7`, 50 of 50 of T2). Until the owner has approved it, today's viewer (`index.html`) stays the map's viewer, unchanged;
this one is a second page, `three.html`.

**Purpose.** The same map as real geometry: it can be turned to any heading and tilted from 15 to 89 degrees, with every
feature of today's viewer. From the first camera (heading 0, 30 degrees) it looks as today's does.

**Made by:** `python -m v2.three.export <area>` (`v2/three/`), from a finished scene, and the page `v2/web/three.html`
(`v2/web/src/three/`). No stage is built, and no tile of today's is read. The world is `data/v2/<area>/three/<key>/`;
its parts are kept in `three/parts/`, so that a change to one module makes only its own part again.

**Rules.**
1. **One camera.** Orthographic, as `camera.md`, with the heading any number of quarter turns and the elevation free.
   `heading.ts` holds both; at whole quarter turns and 30 degrees its numbers are today's to the last bit. The shaders'
   fixed 30 degrees are a uniform here (`world.ts`, `FREE`). Depths run over the whole world's box at a heading and tilt.
2. **Every side is drawn.** What the drawing code leaves out for its fixed camera is asked for as well (`allsides.py`).
3. **The drawing code gives the colours.** A building's walls, roofs and openings are coloured by
   `Renderer._shade_buildings_a`, at a texel's own place in the world. Its paint is found again by place (`planes.py`).
   A large building is coloured in slices (`world.SLICE`), to the same colours as in one call: what looks at the whole
   building (a roof the paint missed, a kind of drawn opening) is settled before, or kept in one slice.
   A triangle longer than a sheet (255 m) is halved first (`bake.shorten`).
4. **Charts and sheets.** A flat piece of a mesh is laid out at the art's own pixel (6.25 cm). One of one colour is
   plain triangles; the others share their block's sheets, whole, at half and at a quarter of the size, by the view's scale.
5. **Stone, walls and decks.** Stone is a pattern of the point's own place (`cliffs.py`, `detail.py`), so the shader draws
   it from there, sharp at any scale, in the tones the export drew with. A wall ends where a rock face begins. The
   casemates' openings are drawn from `cliffs.openings`' own numbers (`world.holes`; 32 at most).
6. **The ground** is the drawing code's plan from straight above, 32 m a tile, laid on the terrain's 0.5 m grid. Ground,
   relief, water and ways are put together in the shader only while one of them is off. A tile keeps the finished picture,
   the relief's shade, its classes, and what the picture hides (the ground under water and ways, the water under ways);
   the rest is worked out of the picture (`plan.lean`). Pictures are AVIF with colour at full size: a browser of 2023 or
   later (Safari 16.4). A face takes its stone by rule 5.
   A tile's mesh has 64 cells a side, and two to four times that where the ground is steep: coarser, a cliff has saw teeth.
7. **Trees** are the drawing code's leaf tufts, each an ellipsoid met by the pixel's own ray. From afar a share of them is drawn,
   each larger.
8. **Cutaways** are blocks of their own; while one is on, the buildings it replaces are left out by number.
9. **Lines.** What the tiles have drawn into their colours (edges of faces, tufts, crowns) is found in the G-buffer by a
   pass of its own, in the same inks and strengths.
10. **The rest is today's.** three.js draws the map into the G-buffer and nothing after it: shadows, light, night,
    weather, style, vehicles, events and the tunnel view are the compositor's own passes. The map is drawn again only
    when the view or what is loaded changes.
11. **Turning** keeps the place at the middle of the screen where it is, there and back. Q and E and the buttons turn a
    quarter; the right button or Shift turns and tilts; so do two fingers; R and F and the slider tilt; the compass
    goes back to the first view. The address and the review notes hold heading and tilt.
12. **The city in pieces.** The city's scene is too large for a laptop's memory. `v2/three/piece.py` cuts a box out of it as
   a scene of its own: grids by window, 200 m of terrain and ways kept round the box, a building in the piece its middle stands in. The
   piece keeps the city's name for its look and has its own outline. The city's scene is only read. The flat front view in R2 is no source.
   With `--cover` the ground cover is read from the photo anew, as it was for the front view. Of the city's events, works, monuments
   and street life a piece keeps what stands in it.
13. **The city's corrected buildings** (`fixes.py`) are coloured by the front view's own code (`architecture_pilot.py`,
   `skyline.py`), asked at each texel. The measured walls are private: they stay in the piece's `corrections.json`, not in Git.
   The shadow height map takes the buildings as they were before the corrections (`fixes.casting`): it is solid to the ground, and a
   colonnade would stand in its own roof's shadow all day.
14. **Shadows start a stored step up.** The map stores heights rounded up in steps, coarser where a tower stands (0.45 m on Kirchberg);
    the march starts at least one step over a surface (`export.lit`), or a flat roof shades itself. Of 60,000 places on Kirchberg's flat
    roofs, 4.6 % were falsely in shadow before and 0.4 % after.
15. **The whole city is one world,** not pieces put together: a machine with 128 GB holds its scene, so nothing is joined at an edge and a
    building has one number. The same exporter makes it, and these keep it workable (a small area can be made so too: `--paged`).
    - *Shared memory* (`crew.py`). On Linux the workers are forked from the process that holds the scene. macOS cannot do that safely:
      there each worker loads the scene. The files are the same either way. Where `V2_STOP_AT` is set, a pace that would not be done by
      then stops the run.
    - *Memory*. The ground is made first, with nothing else in memory. All that is made once is made before the workers are forked
      (`Plan.ready`). One worker is then tried on tiles from all over, and as many are started as the machine's own limit holds by the most
      it took. If the system still ends one, half as many go on from the tiles that are there. (Both runs of 30 Dec 2026 broke here: each
      worker made the city's built rock faces for itself, some 10 GB for a moment, as the tiles tried before the fork had no rock in them.)
    - *Pages* (`city.py`). The shadow height map (over 4,096 cells a side), the terrain and the night's windows are cut in pages, and the
      viewer loads those in view. A coarse box of the terrain's lowest and highest tells it what is in view before a page has come.
    - *The water's flow* is kept in cells of 2 m, not 1 m: a stream under 2 m wide may stand still in places.
    - *From afar*, under a scale of 0.13, buildings are blocks of 512 m without what is under a pixel. A front has one colour, with its windows'
      in it by their share. A tree is one ball; a leafless one an upright stroke of its bark. The night's windows still light the fronts, by the
      mask alone (`uPlain`), down to a scale of 0.05; under that the street lamps make the night.
    - *The paint's colours* (`paints.py`, `paint_parts.py`) need a graphics card and the photo archive, so they are made on the laptop. Photos are
      read in parts of whole 400 m squares, as they are read together anyway; what shade took from them is settled over the city at once.
    - *Traffic*. The streets' network is made a little at a time between frames (`Vehicles.making`): at once it stopped the page for ten
      seconds. A vehicle's place is held against the city's outline by squares of 64 m (`insideOf`). Moving vehicles are placed before
      the parked ones, as there is room for 4,096. An area
      wider than 4 km has traffic round the view alone (`Vehicles.step`, `look`), so its streets are as busy as a small area's under the
      same 900 cars; the timetable's buses are put in where they are due there, out of sight unless the view has just moved.
    - *The rented run* (`rented.py`; the money's rules are `away.md`'s). Code and private inputs go to the private bucket under their own hash. The
      machine's end is set with its provider when it is rented, and refused if it would pass the cap.
16. **The page rests** (`three/pace.ts`; the owner, 31 Dec 2026: "this is not runnable on peoples devices"). What the reader does is drawn at
    once. What moves by itself (traffic, water, rain, birds, lights) is drawn 20 times a second while the map is in use, 12 times after
    8 seconds without a touch, and not at all after 45: any touch, key or pointer over the map wakes it, and it goes on where it
    stopped. Under a scale of 0.03, where a car is smaller than a pixel, traffic and water stand. Today's viewer is unchanged.
17. **It opens once, and never shows a hole** (the owner, 31 Dec 2026: "user should not have to see layer by layer load"). For phones of about three
    years and office laptops, in 3D.
    - *Opening*. A cover (`three.html` `#curtain`) stays until the view is whole with its shadows and names, then fades once. After 6 s it is
      enough that every place has its stand-in, with the shadows and names there; after 25 s it opens anyway.
    - *Stand-ins* (`three/standin.ts`). A block that has not arrived is shown by its square of the far view (rule 15), so nothing is missing and
      nothing is drawn twice. `far_shares.json` says which vertices are whose. Stand-ins are fetched first, and for a view five times as wide
      (three on small devices); once the view is there, the finer blocks for one and a half times.
    - *Sharpness* (`three/quality.ts`). A picture has 3.6 million pixels at most, whatever the window (one of 2552 x 1321 on a dense screen asked for
      13.5). While the map moves it has fewer, three quarters each way at first and then what the device keeps up with (down to 0.45); at rest
      all of them. How fine things are goes by the still picture, so nothing changes its form with a move.
    - *Less to draw*. A ground square's mesh is twice as fine on steep ground, not four times (the ground was 19 to 29 million triangles). A
      leafless tree's triangles under half a pixel are left out. Up to a scale of 0.3 the far view is drawn too where more than 50 million
      map pixels are in the window (20 on small devices): a large window loses the fronts' windows a little sooner than a small one.
    - *What is looked at comes first*. The order of the loads (`three/world.ts` FAR_RANK and on): what stands in for the view, its ground, its blocks
      from the middle of the screen outwards, their pictures in full, then the land round it. The order follows the view, on the way to the GPU too.
      What the reader has left is dropped unasked, and asked for at once when they come back (it counted as failed, and waited up to 30 s).
      Workers fetch and unpack the files from start to end (`unpack.worker.ts`, `three/unblock.ts`). At rest a picture may take 25 ms of
      uploads, 4 while the map moves, and what arrives is drawn 20 times a second at most.
    - *Kept by the browser*. `blocks/` and `plan/` of a world never change: they are to be served with a long `max-age`.
    - *Only what is near*. The street lamps in and round the view are drawn, not the city's 15,000; the timetable's trips are looked up by the
      minute. Neither changes a pixel. A block's numbers are not kept once the GPU has them.
    - *Files* (`v2/three/light_files.py`). The index is deflated (7.2 to 1.3 MB); the bus lines' two million points are kept once each (16.3 to 2.8 MB),
      with no number changed. The export makes these; `python -m v2.three.light_files <area>` makes them for an older world.
    - *Traffic soon after the map* (2 Jan 2027; the joined map's cars came after a minute on an office laptop). Its files are asked for once
      the map is open, after what is in view. The streets' lines and heights are kept as how each step changes (`light_files.py` `streets`: 10.6 to
      2.4 MB, no number changed). How far lanes that lie over one another are moved apart is the longest sum and always the same: it is worked
      out when a world is made (`web/scripts/lanes.ts`, needs Node) and kept with the streets; the viewer does it itself where it is missing or was
      found for other streets. No step of making the network may hold the page long: each pauses on its way (`Traffic.making`).
      The joined map, before and after, until everything is there: this laptop 14.2 and 5.1 s, an office laptop 61.5 and 25 s, a phone 66 and 29 s;
      an office laptop's drag 17 and 38 pictures a second.
    - *A picture's own sums go by what is in view* (2 Jan 2027). What a whole area has is looked up, never walked through for a picture: the blocks' and
      ground tiles' places are in tables (`three/world.ts` `inBox`, `tilesAt`), and only the objects whose shadow can fall into the view are sent to the
      shadows' pass (`compositor.ts` `objectCasts`; it was 14,000 a picture). A clock's formatter is made once. With the page slowed four times, a drag went
      from 40 to 79 pictures a second; in eight views the pictures are the same but for the few pixels that differ from one run to the next anyway.
    - *A spot come back to is there* (the owner, 2 Jan 2027: "when we move to another spot and come back it has to be loaded again?"). One view of a
      large window took most of what was kept. A computer now keeps 1.4 GB, or 2.2 GB where it says it has 16 GB or more: two to four such views;
      small devices keep what they did (0.3 GB). Fetching ahead stays at its old limit: with more, dragging lost a quarter of its speed. What was only fetched ahead goes before what was looked at, then what is longest out of view. The heights and
      the shadows' map of the last four areas (two on small devices) are kept too. A page hidden for a minute gives back all but one view's worth.
    - *The opening asks for what it shows* (2 Jan 2027). The index is written short (`light_files.index`): blocks by column, the ground's tiles in strips, each season's
      trees in a file of their own, of which one is fetched; how high the ground goes in each box a byte a number, outwards. 5.4 MB became 1.7. Of the sixteen pages
      of heights and of the shadows' map only those under the view, and towards the sun as far as a shadow reaches, are there before the page opens; the others
      come right after. Held shut and compared with everything loaded, in eight lights and views: the same but for the cars that start once it is open.
      The six seconds the page waits for a finished picture stay: before, houses have no windows yet, and the owner does not want to see it load layer by layer.
    - *Measured* (`scripts/three_speed.mjs`; on the owner's laptop, others imitated by a slowed processor and line, not by a slower graphics chip):
      see `ROADMAP.md`. A real phone has not been tried.
    - *From others*: Cesium holds 512 MB of tiles and fetches where a flight will end; the three.js forum's "Adaptive pixel ratio on phones" is where the
      sharpness rule's window and undoing come from; an anatomy atlas of 29 million triangles found shader error checks stop the page, so
      they are off here (`?glsl=1` turns them on).

**Checks** (by script; not gates while this is a trial).
- **T1** Today's viewer is unchanged: 0 pixels differ from the commit before, over six states of light, weather and layers.
- **T2** `scripts/three_checks.mjs`: every control and feature answers, without an error of the page or of WebGL.
- **T3** From the first camera, the layer of a pixel and its depth (to 0.5 m) agree with today's tiles.
  29 Dec 2026: square 99.06 % and 97.20 % of 84,137 points; test area 98.27 % and 95.90 % of 133,415.
- **T4** Numbers of the sums in `camera.test.ts` and `heading.test.ts`; of the export in `v2/three/tests/`.

**Known differences** from today's viewer (29 Dec 2026).
- A first view downloads two to four times as much, and holds up to twelve times the tiles' memory on the GPU.
- The release was drawn from an older scene and code: a glass roof at the abbey is in it and not here.
- The abbey's cut-open back wall has two faces in one plane. They show through each other in both viewers, not alike.
- The Red Bridge looks greyer from afar: today's tiles let slivers of its red through between the kerbs.
- One casemate mouth on the Bock, all but hidden by the ground in today's tiles, is seen here.
- With buildings switched off more labels show, for what hides a label is what is drawn.
- Where rock meets grass on steep ground the border is slightly frilled close up.

## Wind in the trees

Each tree moves by itself (the owner, 31 December 2026): its beat, strength and way come from its own number (written beside its normal, `shaders.ts` TUFT_FS), its tufts lag behind each other, a
conifer is stiffer, and gusts cross the city at three paces in three ways, so no front of them is straight. A tree's pixel takes colour from its own tree only. Checked on pictures over ten
seconds on Place Guillaume: how alike squares of neighbouring crowns brighten and darken fell from 0.62 to 0.25 (the middle of all pairs; 0 is not alike, 1 is the same).

## Soft focus

(The owner, 1 Jan 2027: "I want boke effect to be visible for the parts that are not in foucus of user (not too strong)".) In this viewer, in place of the style's soft top and foot, which went by the screen's
height alone. What is looked at is the depth of the picture's middle (a grid of 25 pixels; a plane passing before it does not count). What lies nearer or further than that, from 0.38 of the way the ground runs off to
the picture's edge, is drawn as round spots up to 4.5 CSS px in radius (`gl/style.ts` FOCUS, FOCUS_FS, at half the size each way); by night bright spots weigh more, so a far lamp is a disc. What is sharp does not
run out into what is soft; names stay sharp; planes too. None from afar (under a scale of 0.35), whole from 1.1. A phone, or a device of 4 GB or less, keeps the old, cheaper lens instead. *Measured*: 1 to 2 ms a picture (1512 x 860 at two pixels a CSS pixel). `off=focus` switches it off.
