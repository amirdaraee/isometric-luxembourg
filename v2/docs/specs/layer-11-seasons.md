# Layer 11: Seasons and weather

**Purpose.** Spring, summer, autumn and winter; snow, rain and fog. **Made by:** code in the viewer.

**Inputs.** Layers 7 (crown mask, tree types), 8 (normals, depth), 1 (ground classes), the date (season), live or
test weather.

**Output.** Colour transforms of layer 7 and layer 1's green classes per season; a snow pass on up-facing
surfaces; rain and fog as screen effects with depth.

**Rules.**
1. Seasons change only trees and green ground: spring fresh green and blossom, autumn colours by tree type
   (deciduous_red redder), winter bare — positions never change. From 15 November to 31 March the broadleaved
   trees are drawn from their own leafless tiles (trunk, boughs and branches: layer 7), and no crown casts a shadow
   then; so in those months a season also changes what the trees shade.
2. Snow on surfaces whose normal is within 40° of up, not under crowns or decks (depth). **Snow lies as the weather
   has it** (rule 4): where the live weather says snow lies or falls, where a snowy weather is picked, and in a
   winter chosen by hand; the snow switch (`?snow`, `?snow=0`) has the last word. (From 2 to 3 Dec 2026 it lay by
   the date, December to February; asked, the owner: "no I want live weather with the ability to switch".) A
   leafless crown is no cover: snow lies under the
   bare trees and on their boughs. It does not lie on a vehicle, nor on water. On a thing that stands for a season
   (layer 9: a chalet, a ride) 0.45 of it lies (`seasons.snow_on_models`), so a roof keeps its colour under it; on
   the ways (layer 4: streets, paths, rails) 0.3 of it (`seasons.snow_on_ways`): they are cleared, and a street
   stays a street. (Seen on the first build with snow by the day: the river white, the boulevards gone.)
   A conifer keeps its green the year round: the season's tint is the broadleaved crowns' (it had turned the
   conifers gold in autumn with the rest).
3. Fog (rule 4): a haze over everything, and thick where the ground is low.
4. **The weather** (`weather.ts`; the owner, 3 Dec 2026: "live weather with the ability to switch"). Live: the
   city's weather now, from Open-Meteo (free for non-commercial use, data CC BY 4.0, credited in the panel), asked
   on load and every 15 minutes, kept in the browser for 15 minutes; on today's map only (a date picked is drawn
   clear), and never in a test's browser or with `?nosim`. Or picked: `?weather=` and the panel's switch, clear,
   cloudy, fog, drizzle, rain, snow or storm. What each does (`light.json` weather):
   - clouds take 80% of the sun's direct light and 85% of its shadows' depth; the sky's light rises by 22% and the
     colours lose 30% of their saturation at full cloud;
   - rain wets the ground that lies and has no roof over it (darker, a little cooler), and falls in thin streaks
     slanting with the wind, three depths of them, in the art's pixels; a storm flashes now and then;
   - snow falls in flakes that sway, and lies (rule 2);
   - fog is a quarter of its strength everywhere and the full strength where the ground lies below `fog_low_m`
     (250 m), thinning to `fog_high_m` (300 m): the Alzette's and the Pétrusse's valleys fill first. It covers the
     outlines too (the first trial fogged the colours under them: black lines on a grey haze).
   Unit tests `weather.test.ts`: the WMO codes, a reading of 3 Dec 2026, a weather picked, the store and a
   failed request (nothing shown).

**Checks.**
- L11.1 (gate) For every season, pixels outside the tree, green-ground and snow masks are identical to summer
  (diff = 0). Checked in three parts (V5, V5b): the map without its trees, in every season; summer against
  autumn with the trees in leaf; and winter with the trees bare, where beside the trees (past the 2 px that the
  scaling of the tiles to the screen blends) the frame is the frame without trees.
- L11.2 (gate) Canopy hue and saturation stay within the per-season bounds (spring ≤ +10% saturation over summer:
  v1's "acid green").
- L11.3 (gate) No snow on walls (normal > 40° from up) or under decks.
- The season checks (V5, V5b) and the low sun's (V5c, V5d) are taken with `?snow=0`: each tests its own rule.
