# Layer 10: Night lights

**Purpose.** Night: lit windows, street lamps, vehicle lights and a soft glow. **Made by:** code; a thin AI lights
layer only if the owner prefers it at G3 (PLAN_V2 section 9).

**Inputs.** The facade layout (window positions per wall, `facades.json`), OSM street lamps (`highway=street_lamp`
in `fetch_osm_ground`), layer 8, the sun model (night = elevation < −6°).

**Output.** Point and quad lists (tiled JSON or binary per tile): windows with a lit probability, lamps with
height and colour; the viewer draws them with glow.

**Rules.**
1. A window is lit with a probability by building use and hour (homes evening, offices day), seeded per window so
   it is stable; some windows always dark.
2. **Lamps** (owner, 1 Dec 2026: "street lights are not good"; before: a glow in the air 5 m over each of the 108
   lamps OSM has in the test area, no post, and nothing lit by it).
   - *Where* (`v2/layers/lamps.py`, params `lamps`). A lamp stands where the map has one, and along every lit
     street and path where it has none: one every 20 to 34 m by the way's kind, on alternate sides (both, from 9 m
     of width), 0.8 m beyond the carriageway; on the wall where a house stands at the kerb; at the deck's edge on a
     bridge. Lit: tagged lit=yes or the like; without the tag, a street of a kind that is lit in a town. Never in
     a tunnel, in a house, in water, on a carriageway, at a drop, under a deck lower than the lamp (LP6), or within 0.55 of its spacing of another. In the
     test area: 108 of the map and 860 by the rule.
   - *What.* A lamp is a thing (`models.py` furniture; `lamps.bin`: E, N, the ground at its foot, the way its arm
     points, its kind): a lantern on a post, a mast with an arm over a big street, a lantern on a bracket on a
     wall. It is drawn with the map by day and night and its post casts a thin shadow.
   - *Its light.* From the sun at 5 degrees down to -1 the lantern's glass glows and the lamp lights what is round
     it (`LIGHTS_VS`, `light.json` night.lights): the road, the walls, the trees, each in its own colour, as far
     as 9, 13 or 20 m by kind, falling off in soft steps. It casts no shadow. The soft glow round the lantern is
     depth-tested (a lamp behind a building is hidden).
   - Checks LP1 to LP6 (`check_lamps`): none outside the area, no post in a building, none in water (a bridge's
     stand on its deck), and at least 90% of the lit streets' length has a lamp within 1.5 spacings. C16
     (`check_viewer`): at 23:00 at least 200 pixels are brighter with the lamps' light than without, none darker.
3. Nothing is lit by day.
4. The night's own light (owner, 10 Nov 2026; `light.json` "grade" and "night"), all in the viewer's light pass:
   - the sky light is a deep blue (`night_tint` × `night_level`: about 0.20, 0.25, 0.43 of an evenly lit colour), so
     nothing is black and every material keeps its place in the picture;
   - a moon gives the shapes: one soft light from a fixed place in the sky (`moon_az_el_deg`: south-south-west, 40°
     up; a drawn moon, not the real one's position), `moon_direct` 0.40, with cast shadows from the same height map
     as the sun's that take away 78% of it. It comes in as the sun goes from 1° to 6° below the horizon;
   - colours lose 22% of their saturation (`night_desaturate`), as they do by moonlight;
   - lit windows glow: each has a warm halo on its wall (`window_halo`, the rectangle grown by 1.4 times its size,
     fading out); lamps are larger and stronger (`lamp_radius_px` 44, `lamp_gain` 1.5).

5. **Places of worship** (owner, 13 Nov 2026): a church's windows are not lit like a flat's. A church is lit or
   dark as a whole building, as often as a home's window at that hour. Lit, each window shows a glow of stained
   glass inside its stone (round two, "One more round": a clearer glow): the panes of the day's drawing in the
   palette's four stained colours (`buildings.stained_*`), each lifted by 22% of the warm light behind it
   (`night.church_warm`) and a little lighter or darker than the next; dark lead lines; the frame, the mullion,
   the tracery and a rose's spokes stay dark. The strength is `night.church_glow`, 0.8 of a house window's (0.42
   before), which with the glass's own colours leaves a church window dimmer than a house window. No halo on the
   wall. Dark, nothing is drawn. A church's doors and belfry openings are not lit. In `windows.bin` a church
   window has kind 8 or 9 (a lancet, round or pointed), 10 or 11 (a traceried window), 12 (a rose) or 13 (an
   oculus); a belfry opening has no row; kind 16 is a row that is never lit (it keeps the place of a window the
   house rule had on a church wall, so every other window's seed, its row number, stays the same).

**Checks.**
- L10.1 (gate) Every lit window lies on a window rectangle of the facade layout (straight rows by construction).
- L10.2 (gate) No light drawn at sun elevation > 0°.
- L10.3 (gate) Lamps hidden behind nearer surfaces per depth (0 lamp glow pixels over a nearer surface).
- L10.4 (owner) Code night vs AI-painted night of the same views (G3).
- L10.5 (unit test, `v2/web/src/grade.test.ts`) The night's sky light is blue (blue over 1.8 times red) and between
  0.2 and 0.45 of day's in luminance; the moon is up.

For more than 100,000 rows, group the window list by projected centre on a 4096 map-pixel grid. The ninth
float is the original row number, so moving between pages leaves a window's seed unchanged. The viewer keeps
pages meeting the view and a 512 map-pixel margin. Beyond four pages across either dimension the overview
uses the colour tiles alone for windows. The full list remains available to offline checks.

### Private architecture comparison

For the isolated architecture pilot, reserve the original night row numbers and
darken replaced generic windows. Preserve ordinary buildings and entrances. Append
complete panes only inside the profile's glazed bands, in world coordinates using
the same wall tangent, floor spacing, vertical offset and mullion pitch as the day
pass. Keep clear of stone, frames, entrances, shops and party walls. Preserve the shop flag on
new panes in buildings that contain a shop. The colonnade has no regular curtain grid and gets no generated night panes. This comparison
does not replace the night stage.

For the optional private night comparison, use the existing window pages and
their original row numbers. Disable obsolete openings under the covered span.
Check the full and compressed lists agree and each seed occurs exactly once
across the pages. Do not change any original row except to switch an ordinary
window to dark. Leave lamps and the static shadow inputs unchanged.

For the private glass comparison, a tower can rise inside a wider podium.
Use the matching source wall ring's winding to correct a reversed outward
normal before testing visibility. Require opposite directions on the same
plane (cosine below −0.999). Keep the original frame and original night rows.
