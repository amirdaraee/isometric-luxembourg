# The viewer's layer compositor

**Purpose.** Draw the 15 layers as one map in the browser: tiled colour layers with their depth, lit by code,
with vehicles and labels depth-tested, at 60 fps on desktop and ≥ 30 fps on a mid phone (PLAN_V2 section 8).
**Built in phase 1** in `v2/web/`, from v1's viewer shell (OpenSeadragon navigation, feature switches, frame clock,
test parameters `?hour`, `?season`, `?seed`, screenshot and speed harness).

**Design.**
1. One WebGL2 canvas over the navigation; for the visible tiles of each layer, colour and depth textures in an atlas.
2. Per pixel: the nearest of layers 1–7 by depth (ties by layer order), then light (layer 9) from layer 8's normal
   and the shadow map, night (10), seasons (11), the look (14).
3. Vehicles (12) and events (13): sprites with a depth per sprite pixel, tested against layer 8's depth in the same
   pass; labels and pins (15) as DOM/canvas over it, hidden when their ground point is behind a nearer surface.
4. Draw only on change (TOR); one frame clock (v1); nearest-neighbour above 1:1. What does not change with the
   frame is not made again with it: the shadows (8), the labels (placed when the view, the window, the labels,
   the depth tiles that hide them, what is switched off or the cutaways change; with vehicles moving every frame
   is drawn), and on the live clock the sun's place (taken every 10 s: it moves 0.04 degrees in that time).
5. Every layer can be switched off (`?off=trees` etc.), which is how the layer-off checks run.
6. Every file of the release is loaded through one queue (`src/loadq.ts`): at most 32 at a time; of those
   waiting, the highest rank first and those of one rank in the order asked. A tile's rank is its zoom, so the
   coarse come first (9); every other file's is 0. A tile whose turn comes when no frame has asked for it in 8 frames is not loaded (the view moved on). A
   request the network fails is made again (three times, 0.25 s and 0.5 s apart); a tile that still fails is asked
   for again by the next frame that needs it after 1 s, then 2 s, doubling to 30 s. Why: a 2552 x 1278 window at two
   device pixels a pixel asks for 1,947 files in its first view; asked all at once, Chrome refused 549 of them
   (`net::ERR_INSUFFICIENT_RESOURCES`), the tiles were never asked for again, and because the shadow map waits for
   the first whole view, the view also had no shadows (the owner's picture of the Corniche, 27 Nov 2026).
7. The address follows the view: once the view rests (0.3 s), `x`, `y` and `z` are written back to the address, and
   `hour` when it was set, so the view on screen can be opened again from its address. With `?review` a reader
   writes notes on places (`src/notes.ts`): a right-click (or Alt-click) on a place asks for a note; the note keeps
   the map pixel, the scale, the hour, the date and what the map has there; a numbered pin stands on the place.
   The notes are kept in the browser (`localStorage`), listed in the panel, and copied as text with a link to each
   place. The dev server keeps a copy (`POST /notes`, `vite.config.ts`) in
   `<ISOLUX_DATA>/v2/<area>/review_notes.json`, outside the repository. Why: the owner asked how to say where on
   the map something is wrong (27 Nov 2026); before, only a picture could.
8. **Shadows are kept.** A cast shadow belongs to a place and a light, not to a frame. A shadow pass
   (`SHADOW_FS`), run on the map before the vehicles are drawn, holds for every pixel how far the thing is that
   casts a shadow on it from the light in effect (the sun, or the moon at night), and the pixel's depth. A pixel
   that showed the same surface in the last frame keeps its value; only the others are marched through the height
   map. The light pass reads it; a vehicle's pixel is not in it and is marched there.
   - The view moved by whole screen pixels (a drag): a pixel keeps the value of the pixel it was, if the depth
     there is the same. It is the same point, so the value is the march's own.
   - The view changed scale, or moved by part of a pixel: a pixel takes the value of the nearest pixel of the last
     frame whose depth is within sixteen pixels' worth (the same surface or the one beside it). That is near, not
     exact; once the view has rested for 0.15 s the whole frame is marched again, once.
   - Nothing is kept across a change of the light, of what casts shadows (a layer switched off, the height map
     arriving) or of the window's size.
   - Without `EXT_color_buffer_float` (the pass writes floats) every pixel is marched every frame, as before.

   Why: the owner found the fine map slow and heavy (30 Nov 2026). Measured on a laptop's screen (2880 x 1800
   screen pixels, the fine build pixel for pixel): a frame cost 31 ms with the GPU's work counted, 26 of them the
   march of 110 steps for each of 5.2 million pixels, sixty times a second, for shadows that had not moved. Kept:
   a frame at rest costs 6 ms and a frame of a drag 5 ms, and no pixel differs from marching them all (C7, C8).
9. **One merged set, and a stand-in.** While every colour layer is on and no cutaway is, the frame is drawn from
   the merged set (tiles-hosting.md): one tile in place of seven. `?off=merged` draws the layers themselves.
   A view asks for its own tiles and, for each, the tile 3 zooms coarser (64 times fewer pixels: a few cover the
   view), which is loaded first and drawn in its place meanwhile. Zooms between and beyond are used if they are
   there, not asked for. The tiles' textures held beyond those a frame uses are let go, longest unused first, over
   384 MB (it was 900 tiles whatever their size: up to 2 GB). A frame that only the moving vehicles ask for is
   drawn at most sixty times a second.

   Why, measured on the same screen: from the layers the first view asked for 633 tile files and 49 MB, held
   484 MB of textures and was whole after 1.4 s on the build machine; from the merged set, 96 files and 17 MB,
   61 MB of textures, whole after 0.25 s, the stand-ins on screen after 0.1 s. The frame is the layers' own, pixel
   for pixel (C9).

10. **Models.** A vehicle (layer 12) and an event's object (layer 13) are meshes (`models.bin`, ten floats a
   vertex: place, normal, paint, part's class) drawn where their instances stand, into the same buffers as the
   tiles: paint, normal and class, depth-tested per pixel. Nothing of the light is in a model; the light pass
   lights it. The day's objects are drawn before the shadow pass (they are part of the map that day: the kept
   shadows fall on them, and what stands that day is part of the shadows' key); the vehicles after it, marched
   in the light pass as before. Lamps (classes head, tail, blue, glow) and the lit windows of trams and trains
   shine by their own paint once the sun is under 6 degrees. A model has an ink outline wherever its pixel's
   neighbour is of another layer and not nearer: a car is lower than the depth a silhouette asks for and would
   have none. Vehicles are drawn in runs of one model (the instances are sorted by model each frame, one draw a
   model); a release without `models` draws them as boxes, as before.

10. **Nothing that arrives stops a frame** (the owner, 3 Dec 2026: "you have to wait for a lot of things to load";
    "it stutters"; measured: panning over tiles already loaded drops no frame, while tiles arrive up to 26 frames
    in 10 s are late, the worst by 84 ms; the map's own draw takes under 2 ms). A data tile is unpacked (inflate,
    the row delta) in a pool of workers (`unpack.worker.ts`), as is the 16 MB shadow height map; a loaded tile goes
    to the GPU in a frame's own time, at most 4 ms of uploads a frame (at least two tiles), the coarse first; a
    tile's textures come from a pool and go back to it when it is evicted (`texStorage2D` once, `texSubImage2D`
    after). The traffic's ten-minute warm-up runs in slices of 8 ms a frame. The release keeps its big files
    deflated beside themselves (`<name>.z`, index.json `packed`): the first visit's download is 26 MB, not 35 MB.
    (A single upload still stalled for up to 60 ms in the measurements, taken while a build held the laptop: to be
    measured again on a quiet machine.)
**Checks.**
- C1 (gate) Switching any layer off leaves no trace of it (pixel diff against the composite rendered without it).
- C2 (gate) Speed: first view < 0.5 s on a mid phone; pan ≥ 60 fps desktop, ≥ 30 fps mid phone, all layers on.
- C3 (gate) Same pixels as an offline reference render of the same view (± rounding), so what is checked offline is
  what is seen.
- C4 (gate) Depth test at every portal and bridge of the test area (brief 8; with L12.1).
- C5 (gate) A large window's first view (2552 x 1278 at two device pixels a pixel, zoom 0.5 over the old town): no
  request refused or failed, every tile of the view loaded, the shadow map loaded.
- C7 (gate) Kept shadows are the march's own: on a laptop's screen (1440 x 900 at two device pixels a pixel), the
  frame after a drag in whole pixels, and the frame after a zoom once it has rested, against the same frames with
  every pixel marched: pixels that differ = 0.
- C8 (gate) The same screen: a frame at rest and a frame of a drag, the GPU's work counted, each within a
  sixtieth of a second on the build machine.
- C9 (gate) The merged set draws the layers' own frame: the same view from the merged set and from the layers,
  pixels that differ in the frame, its depth, normals, layers and classes, shadows and colours = 0.
- C10 (gate) That screen's first view: tile files asked for and their megabytes, within limits set from the
  measurement.
- C11 (gate) Vehicles are drawn as their models: the first view holds pixels of a model's glass or lamps.
- C12, C13 (gate) A picked event's objects are in the frame at its place; with `?off=events` none of their pixels
  is left, and that frame is the frame of a day of no event, pixel for pixel: an event is objects, never a change
  to the map.
- C14 (gate) No event shows on a day of none; on a day of its rule an event shows by the date alone.
- C6 (gate) Review notes and the address: a note's pin stands on the place clicked (within 1 px) and moves with
  the map; the note is kept over a reload; the address follows the view and, opened anew, gives the same view;
  without `?review` a right-click asks for no note and no pin or panel shows.
