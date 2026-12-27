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
Rallye's stage on the abbey's forecourt, the abbey's Halloween weekend. Since 2 Dec 2026 the area holds Place
d'Armes and Place de la Constitution (the owner: "do it"), and the Christmas market stands on them too.

**Not drawn yet.** Light strung across lanes. The marathon's runners and New Year's sparkles are not drawn (see
"What flares and moves" below).

**What flares and moves, and the Knuedler's Christmas (the owner, 1 Dec 2026: "do all the not done"; of the first
Christmas market: "this is not like the actuall christmas market in this place").**
- *Winterkids.* The city's page for the season (vdl.lu, 20 Nov 2026 to 3 Jan 2027) names what stands on Place
  Guillaume II: a ride of flying reindeer, a giant slide ridden on a tube, trampolines, and the advent-calendar
  house; from 19 December a village of chalets. Those are the models now (`slide`, `reindeer_ride`, `trampolines`,
  `advent_house`), in place of the rows of chalets round a fir that were drawn from photographs of other years.
  The page does not say how they are arranged, nor how many chalets the village has: both are the map's.
- *The other squares.* By the same pages. On Place d'Armes the Lëtzebuerger Chrëschtmaart, "de nombreux chalets"
  round the bandstand: two rings of chalets round it and a row before the Cercle. The square is planted, and a
  chalet stands on no trunk: the rings hold what the trees leave room for. On Place de la Constitution the
  Wantermaart: the big wheel of 32 m, the golden fir of 13 m, the giant pyramid, three rides (of kinds the page
  does not name: drawn as roundabouts) and chalets along the terrace's two walls, all clear of the monument and
  of the terrace's service road (keep-out circles along it: an event's object stands on no way a vehicle
  drives). The arrangement is the map's. The Kinnekswiss lies outside the test area: what stands there is
  recorded with the event (`elsewhere`); a layout is written when the area holds it.
- *A livelier market, and what turns (the owner, 2 Dec 2026: "christmas markets are so dull, make them better
  also add animations").*
  - *The chalet* was all dark boards. It is honey boards on a dark plinth, a roof in the chalet's own colour (red,
    green, blue or gold in turn along a row) with white boards along its eaves, a striped awning over the counter
    with its goods, a fir garland with red bows, coloured bulbs along the awning and up the gables, a lit star.
  - *More on the squares:* strings of coloured bulbs between posts (`light_string`), small firs with their lights,
    an arch at the way in (Place d'Armes, Place de la Constitution), a fir before the Cercle. The tall fir has
    gold garlands and coloured lights. 64 objects on the three squares (39 before).
  - *The Gëlle Fra's market has its stalls, and the advent-calendar house its size and place (the owner, 3 Dec
    2026: "the christmas markets at gella ferra has stalls, also the advent calendar thing in place guilmmui is in
    the wrong place and it's bigger").* The city's page for the Wantermaart: 40 chalets round the Gëlle Fra, two
    children's rides and trampolines. Rows of chalets along both walls and back to back behind them, a row along
    the north side and two rings round the monument: the terrace's trees leave room for 30 (10 before). The
    advent-calendar house is 12 m high by the city's word: a house of three storeys, 8 m by 12 m, with a wide
    roof (6 m by 8.4 m and 9 m high before). Asked where it stands, the owner: "kind of in the middle and it's
    left is facing the church". It stands west of the horseman with its front to the east along the square, the
    cathedral's side on the left of one who looks at it; the reindeer ride west of it, the slide along the
    north-east side, chalets along the north side. 94 objects on the three squares.
  - *What turns* (`models.py`, "What turns"; `MODEL_VS`). A model may have turning parts, each a pivot, an axis
    and a speed; a vertex's code says which it is of. The roundabout and the reindeer ride go round their mast
    (0.5 and 0.42 radians a second); the big wheel's two rims, twelve spokes and lamps turn on its axle (0.1: a
    turn a minute) and its twelve cabins are carried round hanging level (a part with an anchor goes round and
    does not turn); the pyramid's sails turn, and its storeys' figures go round, the middle storey's the other
    way. Each thing of a kind starts where its own place puts it: two roundabouts do not turn as one.
  - *What twinkles.* A festive bulb is a class of its own (`twinkle`): once the sun is low it glows as a lamp
    does, between 0.45 and 1 of its light, each bulb by its own place (`night.lights.twinkle`). A bulb and a
    lamp's glass are not inked (layer 14 rule 2).
  - The clock is the page's own, as the water's; with `?nosim` everything stands. While an event's objects are
    on, the map is drawn frame after frame.
  - Checks: C18 (two frames 1.5 s apart on Place de la Constitution in December differ, by day: the rides turn),
    C18a (the same at 18:30: the bulbs twinkle), C18b (with `?nosim` both are the same frame twice); unit test
    `test_events.py` (a quarter turn of the roundabout; the wheel's rim keeps its distance from the axle and a
    cabin is carried, not turned; no cabin goes through the ground).
- *Points of light* (`events.py`, `events.ts` eventSparks, `SPARK_VS`). An event may have lights in the trees
  within 60 m of its places (Winterlights: 2,841 on the trees of its three squares; 488 on the Knuedler's alone), from dusk; a procession's torches, one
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
  graph's rule), and works neither the map nor the city's list knows.
- The test area has 3 sites (206, 1,004 and 1,133 m²: a small one, a miniature golf and a footway being built);
  the commune's data 59.
- Checks: L13.5 (every object of a site stands where it is, on or in its site), L13.5a (every site has its fence),
  L13.5b (numbers); unit test `test_works.py`.

**Road works and digs** (`v2/layers/works.py`, `v2/data/fetch/city_works.py`, `params.json` works.road; the owner,
2 Dec 2026: "do it"). The city publishes its works in progress (the service "Trafic info" behind its map:
"Chantiers en cours", each work's outline over its streets with its firm and dates; "Fouilles", each dig's address,
purpose and dates). The list does not say where on a street a work is, nor which lanes stay open, and its notices
say so only in words ("route barrée: à la rue du Nord, entre la côte d'Eich et l'immeuble 17B"). So one rule,
simple on purpose:
- **A closed stretch.** A stretch of street (an edge of the graph) is closed for a work when 80% of it or more
  lies in the work's outline, it lies on the ground, it is no main road (primary, secondary, tertiary and their
  links: a main road is kept open through its works), no line of the timetable runs on it and no rail lies within
  4 m of it. No vehicle drives a closed stretch: its access flags are 0 in `vehicles.json`, as a footpath's, so the
  simulation's own rule keeps every car, bus and siren off it. The two streets of the area the city's notices
  call barred (Rue du Nord, Rue Mohrfels) are closed by this rule; that it holds for every other street is an
  assumption.
- **Barriers.** Across each end of a closed stretch that meets a street still open stands a row of road barriers
  (`road_barrier`, 2 m each, as many as the street is wide), 2 m in from the edge of the widest open street
  there, or as much further in (30 m at most) as the row needs where the two meet at a sharp angle. A stretch
  with an end inside the area that can hold no barrier is opened again: a street is closed only where it is seen
  to be.
- **Machines.** Along the closed stretches, on their centre line, one excavator, one heap of earth (at half its
  size) and one stack of pallets for every 150 m of them (at least one of each), each along its street, at places
  tried in an order that is a hash of the work's id, by the rules any site's pieces stand by and 0.6 m clear of
  every way that stays open.
- **A work on streets that all stay open** (a main road's) is listed and not drawn: the list does not say where
  on the road it is.
- **A dig** is one pen of barriers (`dig_pen`, 3 m by 2 m, the hole and its earth in it) at its address, its long
  side along the nearest street or path, on the nearest place within 10 m where it can stand, off every way that
  stays open. One with no such place is left out and counted.
- **Of the list's day.** Only what is in progress on the day the list was fetched (`fetch.city_works.snapshot`,
  2 Dec 2026) is taken, and it stands on every date, as the sites do and as the map's own data is of its day. The
  dates are kept in `events.json` (`works.roads`, `works.digs`, `works.closed`).
- Checks: L13.5 (as the sites': every object stands where it is, on its closed stretch or at its address), L13.6
  (none stands on a way that stays open or nearer one than it may), L13.6a (no closed stretch may be driven),
  L13.6b (every end of a closed stretch that meets an open street has a barrier near it), L13.6c (numbers); unit
  tests `test_works.py`.

**Monuments** (`v2/layers/monuments.py`, `v2/data/fetch/monuments.py`, `v2/data/structures/monuments.json`; the
owner, 3 Dec 2026: "the golden lady is missing", "the statues in luxembourg city are missing"). The map's data held
ways, buildings and shops; of what stands in a square it had nothing. OSM maps the statues, memorials and obelisks
(a new shared fetch: 183 in the city, 59 in the test area): a place, a kind, often a name. Nothing says what one
looks like, nor which way it faces, so each is drawn by its kind, one rule:
- a statue (`memorial=statue`, `artwork_type=statue` or `bust`): a stone plinth and a bronze figure, 3.9 m;
- a work of art that stands (`artwork_type=sculpture`, or none given): a form on a low base;
- an obelisk (`memorial=obelisk`, `man_made=obelisk`): an obelisk of 8 m;
- any other memorial or monument (a war memorial, a stone): a slab of pale stone on a base, a bronze plate on it.
- **The named monuments are drawn as they stand** (the owner, 3 Dec 2026, of the first, a plinth and three blocks
  for a figure: "make the statues more real to reality"). Each has a model of its own, drawn from photographs of it
  (`monuments.json`, `models.py`); a body is round limbs between points, not blocks, and what it is made of has its
  colour in the palette (`monuments`: green bronze, dark bronze, granite, pale stone, gilding):
  - the **Gëlle Fra**: three granite steps and a block, an obelisk of 21 m, the gilded lady in her long dress with
    both arms raised, holding a laurel wreath over her head; two bronze soldiers at the obelisk's foot, one fallen,
    one sitting by him. She is lit by night;
  - **William II on his horse** (Place Guillaume II): green with age, the horse striding with a fore leg lifted,
    the king's hat held out in his right hand, on a tall plinth of grey granite with a bronze coat of arms on each
    side;
  - **Grand Duchess Charlotte** (Place de Clairefontaine): a slender figure of 2.75 m in dark bronze, in a long
    dress and a cape, her right hand held out, on two wide round steps;
  - the monument to **Dicks and Lentz** (Place d'Armes): a round basin, a pedestal with figures of pale stone, a
    slim column, a dark lion sitting on it with a shield;
  - the **Hämmelsmarsch**: the fair's players in their hats, with accordion, horn and drum, and their sheep, green
    with age, over a six-sided basin of red stone;
  - the monument to **Michel Rodange**: a tapering pillar of pale stone, a basin at its foot, his medallion, and
    Renert the fox sitting on top;
  - **Melusina** by the Alzette: the magenta mermaid, all flat faces, on her white block, her tail to the ground;
  - the **two lions** before the town hall: green bronze, maned, on their plinths;
  - the **Monument national de la Solidarité** (Kanounenhiwwel): three tall curved walls of pale concrete, the
    tallest 8 m, three masts before them, and down three wide steps the flame that always burns, in its dish of
    bronze gone turquoise. The map has the flame; the walls stand 10 to 17 m behind it, where the aerial photograph
    has them;
  - the **Kaddish** (Boulevard Roosevelt): a figure of pink granite rising like a flame, on its block;
  - the **Saltimbanques** (Place du Théâtre): five players in dark bronze about a white block with a bronze cloth;
  - the **Fontaine aux colombes** (Plateau du Saint-Esprit): a long basin, a raised bowl running over, a flight
    of bronze doves rising from it
    (these four: the owner, 3 Dec 2026, "yes" to drawing them as they stand).
  The others are drawn by their kind as above, the figure of a statue now a body of limbs too.
- **Which way a monument faces** (the owner, 3 Dec 2026: "orientation of the statues are not correct"; they had
  faced the map's eye, or stood side on to it where that showed them best). Nothing in the data says it, and no
  description found does. A named one faces as `monuments.json` says, each facing read from the state's aerial
  photograph of 2023 (the monument's own axis, its forecourt, its shadow) and from photographs with a known
  building behind it: the Gëlle Fra's front, its soldiers and the lady above them, is to the Boulevard Roosevelt,
  a little east of north; William II rides east, towards the palace; Grand Duchess Charlotte looks north by east,
  the cathedral behind her; the Renert's medallion and fox, and the lions, look north onto the square; Dicks and
  Lentz have the houses at their back; Melusina looks over the Alzette. So the map's eye, in the south-east, sees
  the back of some, as one standing there does. Any other monument has its back to the nearest wall within 12 m (a
  statue before a house looks out from it), and in the open faces the map's eye (`monuments.facing`).
  - L13.7d (gate, `check_events`) Monuments that do not face as the list says, or (the others) with their back not
    to the nearest wall: 0. Unit tests `test_monuments.py`.
- Not drawn: what hangs on a wall or lies in the ground (a plaque, a mural, a Stolperstein), and an installation.
  Two entries of one monument (the same Wikidata item, or the same model within 8 m) are one.
- A monument stands where the map has it, facing the map's eye unless the list says otherwise. One that would
  stand in a building (a museum's piece) or in water is left out and counted. A model that tapers to a point casts
  a cone's shadow, not its box's.
- Nothing of an event stands on a monument (its outline is taken before a layout is placed).
- They are models, written to `events.json` as `monuments`, always on the map; `?off=monuments` takes them off. The
  colours are the palette's as it is: the sites' concrete grey and the fair's cream for stone, the lamp posts'
  dark for bronze, the fair's gold.
- In the test area: 40 stand (the eight named, with two lions; 3 statues, 18 sculptures, 9 memorials and an obelisk
  of the common kinds); 7 are inside buildings, 8 are flat, 4 are second entries. Three of the named stand where
  the map's eye does not reach them (the Hämmelsmarsch in its lane, the lions and Melusina behind a building).
- A monument on a bank stands where only its edge is over the water (Melusina).
- Checks: L13.7 (every monument stands in the area, off the buildings and the water, on its ground), L13.7a (the
  two with a model of their own are on the map), L13.7b (no object of an event stands on one), L13.7c (numbers);
  unit test `test_monuments.py`.

**Checks.**
- L13.1 (gate) The tiles are the same with an event on or off: an event is objects only (rule 1).
- L13.2 (gate) Every placed object is inside the area, off the buildings, the trunks and the water, and on level
  ground (rule 2); every event of the list has at least one object, or something that flares or moves.
- L13.3 (gate) With `?off=events` no pixel of an object is left; with an event on, its objects are in the frame.
- L13.4 (gate) An event's lights in trees hang inside the area; a procession has at least 100 m of way.
- L13.5 (gate) Every object of a construction site, a road work or a dig stands where it is, on or in its site;
  L13.5a every site of the area has its fence.
- L13.6 (gate) No object of a road work or a dig stands on a way that stays open; L13.6a no vehicle may drive a
  stretch closed for works; L13.6b every end of a closed stretch that meets an open street has its barrier.

For placement, retain only the building and structure top bytes. A positive encoded height and its
decoded height have identical occupancy. Do not retain a citywide decoded shadow volume for this lookup.

### Private street furniture trial

Run `python -m v2.build.detail_pilot data/detail-study/view1` with a fresh destination.
The pilot extends a separate copy of the current test release's event and model files and
links its unchanged assets. Serve with `V2_RELEASE="$PWD/data/detail-study/view1" python -m v2.view test --port 5186`.
Never point the approved release at the trial.

1. Only place mapped ground-level outdoor nodes within the area, skipping private and
   no-access records. Use numeric bearings where supplied, otherwise face a nearby path
   or use the default angle. Distinguish seats with and without backs.
2. Reject conflicts with buffered transport, existing objects and the normal standing-object
   exclusions. Reject a ground range above 18 cm. Report accepted points and refusal counts.
3. Append meshes and optional `street.furniture` instances, visible year-round under the street
   switch. Keep all existing objects, including authored monuments, unchanged. Both packed and
   unpacked files must agree. Releases without furniture retain their previous behaviour.
4. Record mural candidates for review only. A point within one metre of a building boundary
   still needs verified imagery and wall identification before drawing.
