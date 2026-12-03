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
2. Snow on surfaces whose normal is within 40° of up, not under crowns or decks (depth). **Snow lies by the day:**
   from December to the end of February (`params.ts` snowOf), and in a winter chosen by hand; the snow switch
   (`?snow`, `?snow=0`) has the last word (the owner, 2 Dec 2026: the leafless trees "in snow"; Luxembourg's
   winters are seldom white for long: it is the map's winter). A leafless crown is no cover: snow lies under the
   bare trees and on their boughs. It does not lie on a vehicle, nor on water. On a thing that stands for a season
   (layer 9: a chalet, a ride) 0.45 of it lies (`seasons.snow_on_models`), so a roof keeps its colour under it; on
   the ways (layer 4: streets, paths, rails) 0.3 of it (`seasons.snow_on_ways`): they are cleared, and a street
   stays a street. (Seen on the first build with snow by the day: the river white, the boulevards gone.)
   A conifer keeps its green the year round: the season's tint is the broadleaved crowns' (it had turned the
   conifers gold in autumn with the rest).
3. Fog by depth (nearer is clearer).

**Checks.**
- L11.1 (gate) For every season, pixels outside the tree, green-ground and snow masks are identical to summer
  (diff = 0). Checked in three parts (V5, V5b): the map without its trees, in every season; summer against
  autumn with the trees in leaf; and winter with the trees bare, where beside the trees (past the 2 px that the
  scaling of the tiles to the screen blends) the frame is the frame without trees.
- L11.2 (gate) Canopy hue and saturation stay within the per-season bounds (spring ≤ +10% saturation over summer:
  v1's "acid green").
- L11.3 (gate) No snow on walls (normal > 40° from up) or under decks.
- Unit test `calendar.test.ts`: snow from 1 December to the last day of February, and on no day with trees in leaf.
  The season checks (V5, V5b) and the low sun's (V5c, V5d) are taken with `?snow=0`: each tests its own rule.
