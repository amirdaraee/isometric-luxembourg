# Layer 13: Events

**Purpose.** The city's events as objects that stand on its squares for the days of the event and are gone on any
other day: the Christmas market's chalets, the Octave fair's stalls, a concert's stage. **Made by:** code (gate G2,
method A): models of boxes (`v2/layers/models.py`), placed by hand-written layouts that the build checks against
the ground (`v2/layers/events.py`, stage `layer_events`).

**Inputs.** v1's event research (`research/05-events` on the main branch: 24 events, their rules and places),
photographs of each event at its place (the owner, 30 Nov 2026: "look at the picture of the same day on that
location"), the scene (terrain, buildings, trees, water), `v2/data/events/events.json` (which events, their rule,
their layouts).

**Output.** `events.json` in the release: per event its id, name, rule, season and hour, its places, and its
objects as rows of model, place (LUREF), height, heading, colour and scale. The models are in `models.bin` with
the vehicles' (layer 12).

**Rules.**
1. Events are objects keyed to the ground (positions in LUREF), never patches of the map's pixels (V1_RETRO P7):
   the tiles under them are the same on every day.
2. An object stands on open, level ground: not in or against a building, not on a tree's trunk, not in water, not
   on a slope, not in a keep-out circle (a statue), not in another object. One that cannot stand is left out and
   counted (`events.place`).
3. The viewer draws the day's objects into the same buffers as the tiles, before the shadows are taken: they are
   depth-tested per pixel, lit by the hour's light, shadowed by the buildings, and snowed on in winter. Nothing of
   the light is in a model. Its lamps (parts of class glow) shine by their own paint once the sun is under 6
   degrees. An object casts no shadow of its own: the shadow height map is the map's.
4. No cars and no people in a model (the brief). A crowd is not drawn.
5. An event is on by its rule (`v2/web/src/calendar.ts`, v1's rules: Easter, Advent, a weekday of a month) on the
   map's day, or because it was picked (the panel's Event, `?event=`); `?off=events` shows none.

**The events of the test area** (30 Nov 2026): the Christmas market (Winterlights) and the Octave fair on Place
Guillaume II, the Eimaischen on the Marche-aux-Poissons, the Fete de la Musique's stages, the Blues'n Jazz
Rallye's stage on the abbey's forecourt, the abbey's Halloween weekend. Place d'Armes and Place de la Constitution
lie across the test area's western edge; their markets come with the whole city.

**Not drawn yet.** Light strung across lanes. The marathon's runners and New Year's sparkles are not drawn (see
"What flares and moves" below).

**What flares and moves, and the Knuedler's Christmas (the owner, 1 Dec 2026: "do all the not done"; of the first
Christmas market: "this is not like the actuall christmas market in this place").**
- *Winterkids.* The city's page for the season (vdl.lu, 20 Nov 2026 to 3 Jan 2027) names what stands on Place
  Guillaume II: a ride of flying reindeer, a giant slide ridden on a tube, trampolines, and the advent-calendar
  house; from 19 December a village of chalets. Those are the models now (`slide`, `reindeer_ride`, `trampolines`,
  `advent_house`), in place of the rows of chalets round a fir that were drawn from photographs of other years.
  The page does not say how they are arranged, nor how many chalets the village has: both are the map's.
- *The other squares.* Place d'Armes, Place de la Constitution and the Kinnekswiss lie outside the test area. What
  stands there by the same pages is recorded with the event (`elsewhere`), and the big wheel and the pyramid are
  made as models; a layout is written when the area holds the square.
- *Points of light* (`events.py`, `events.ts` eventSparks, `SPARK_VS`). An event may have lights in the trees
  within 60 m of its places (Winterlights: 488 on the Knuedler's trees), from dusk; a procession's torches, one
  every 1.3 m, walking the named streets from their far end and on to the given places (National Day's eve, 22
  June from 21:30: Côte d'Eich, Rue du Fossé, Place Guillaume II, Place Clairefontaine; no marchers, by the
  brief); and fireworks: a shell every 1.7 s that climbs 2.2 s and bursts into 56 sparks (22 June at 23:00 for 17
  minutes from the Pont Adolphe, whose place beyond the area is approximate; the Schueberfouer's last evening at
  22:00 from the Red Bridge). Every spark's place is a hash of its number and the second: the same sky at the same
  time. They are laid over the frame and hidden behind what is nearer.
- *Not drawn, by what is known.* New Year: the city has no display and bans private fireworks (v1's research).
  The marathon's runners: people.
- Checks: L13.2a (an event has objects or lights), L13.4 (tree lights in the area, a procession has 100 m of way);
  unit tests `events.test.ts`, `calendar.test.ts`.

**Construction sites** (`v2/layers/works.py`, `params.json` works; the owner, 1 Dec 2026: "construction sites and
work, can we add that?"). OSM maps a site as an area (`landuse=construction`) and says what is built on it
(`construction=*`). Nothing says what stands on it, so every site is drawn by one rule, simple on purpose:
- a fence of site-fence panels along its outline, one every 2.5 m;
- inside, 1.2 m from the outline: a cabin on sites of 150 m² or more; an excavator, a heap of earth and pallets on
  sites of 300 m² or more; a tower crane on sites of 800 m² or more where a building is built (the `construction`
  value is a building's kind, or not given). A crane stands on its foot; its jib may hang over what is round it.
- Each piece is put on a point of a 2 m grid inside the site, tried in an order that is a hash of the site's id (the
  same site, the same layout in every build), where it can stand by rule 2: off the buildings, the trunks and the
  water, on level ground, clear of the others. A piece with no place is left out and counted.
- The objects are models (`site_fence`, `site_cabin`, `excavator`, `earth_heap`, `pallets`, `tower_crane`), written
  to `events.json` as `works` (the sites with their outlines, and the objects' rows) and always on the map; the
  viewer's `?off=works` takes them off. The tiles do not change: the ground inside a site is what layer 1 draws.
- Not drawn: a way under construction (`highway=construction`: the map draws no way there, by the transport
  graph's rule), and works the map does not know. The city's list of road works is not in the data.
- The test area has 3 sites (206, 1,004 and 1,133 m²: a small one, a miniature golf and a footway being built);
  the commune's data 59.
- Checks: L13.5 (every object of a site stands where it is, on or in its site), L13.5a (every site has its fence),
  L13.5b (numbers); unit test `test_works.py`.

**Checks.**
- L13.1 (gate) The tiles are the same with an event on or off: an event is objects only (rule 1).
- L13.2 (gate) Every placed object is inside the area, off the buildings, the trunks and the water, and on level
  ground (rule 2); every event of the list has at least one object, or something that flares or moves.
- L13.3 (gate) With `?off=events` no pixel of an object is left; with an event on, its objects are in the frame.
- L13.4 (gate) An event's lights in trees hang inside the area; a procession has at least 100 m of way.
- L13.5 (gate) Every object of a construction site stands where it is, on or in its site; L13.5a every site of
  the area has its fence.
