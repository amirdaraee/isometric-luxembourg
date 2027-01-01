# Extras: what is added to a finished world

**Status:** begun 31 December 2026 (`v2/docs/plans/city-life.md`). **Made by:** `python -m v2.three.extras <area>` (`v2/three/extras/`), code only.

**Purpose.** The city is one world of 10 GB, made on a rented machine. New things are made beside it on a laptop, in minutes, and drawn as if they were part
of it. A larger world is made with the same code.

**Inputs.** The world (its ground's heights and its blocks, only read), the scene's buildings and transport graph, OpenStreetMap (ODbL; fetched once
to `data/v2/<area>/extras-raw/`, with its date).

**Output.** `data/v2/<area>/three/extras/<key>/` and `extras/current.json`: `index.json` with `add` (new blocks), `far` (those also drawn from afar) and `replace` (blocks
of the world with something taken out: only their vertices are new, their pictures stay the world's). The page asks for `x/index.json`; without it the world is drawn as it is.

**Rules.**
1. **Nothing of the world is changed.** Without the extras' folder the map is what it was.
2. **A roof on columns has no walls.** The official model gives every roof walls to the ground. A wall is none where its inner side is a mapped platform and it is under
   9.5 m high (a glazed footbridge over the platforms keeps its walls), or where OpenStreetMap has a building that is only a roof. The roof gets a rim of 0.55 m, an
   underside, and columns: one row under a narrow roof, two or three under a wide one, every 9 m, each from the platform to the roof over it.
3. **A platform** is mapped, never guessed: 0.55 m over the rails (a tram's 0.3 m), one slope along its length, a pale edge and a line to stand behind.
4. **A water tower has its own shape** (`towers.py`): Belair, Cessange (Zéisseng), Limpertsberg, Kirchberg, Gasperich and the old reservoir on the Rham. Place, outline and height are
   the official model's (its plain body is taken out, from afar too); the shape is drawn from photographs and, at Kirchberg, the city's section drawing. Its top is within 2 m of the
   published or measured height, masts not counted. Bonnevoie's, in Howald, and Senningerberg's come with the larger map.
5. **A place is told by its own things** (`places.py`, `kit.py`). What and where is OpenStreetMap's; walls, heights and roofs stay the official model's. A petrol station has pumps under its
   canopy, a band and a price mast in its brand's colours; police a blue sign, a lamp and cars; a fire station red doors and an engine; a hospital its name, an H by the street, an ambulance and its
   helipads; a shopping centre its name, a glazed entrance and banners; a ground its lamps; European houses the twelve stars and flags; embassies their country's flag; public houses a stone with
   their name; gardens beds of flowers; fountains water. The Stade de Luxembourg is drawn whole (its plain body is taken out): outline and height are the model's, the skin of diamonds,
   the stands and their colours are drawn from what is known of it, not measured.
   A sign is on the side that looks on the nearest street and has no neighbour before it. Nothing stands on a carriageway or in a building. The number of doors, pumps, cars and beds is
   the drawing's, not a count. `places.json` says what is where and which way it looks, for checking pictures.
6. **Colour.** An added thing's material number is 2: the art style leaves its level faces in their own colour (those of the world's structures become slate roofs). 3 shines at night as well: signs, shop windows, lamps.
7. **Shopping streets** (`shops.py`). Every mapped shop, café, bank and pharmacy at street level gets a front on the piece of wall by its place: a frame in its trade's colour, glass that is lit at night,
   its name, an awning for some trades. Fronts share a wall and never overlap. What the world has already (its terraces, awnings, monuments and works) is kept clear of. A café gets tables under
   parasols where OpenStreetMap says it has them outside, or it is on a street for walking. A shopping street has six shops and more than five to 100 m (or 14 and more than two; and by
   name Avenue de la Gare and Avenue de la Liberté): pennants and lamps across it where both walls are near, tubs of flowers, people. Nothing stands in a house, on a carriageway or a track, on a
   trunk or before a door. How a front looks goes by its trade, not by a photograph. **People** (the flag 4) are there from 8 to 23 h, not in rain or on snow (`extras.ts placesOpen`); tables outside (8) from April to October, as the world's own.
8. **Lines on the streets** (`lines.py`). Main roads (motorway to tertiary, and their slip roads) have edge lines; every street of two lanes its dashes, on those of the world's plan. Lines to wait at:
   at mapped lights and stop signs, over the half that drives up to them, behind the walkers' crossing; teeth where one gives way. Arrows, bus and cycle lanes and the marks between parked cars are only where
   OpenStreetMap has them; a way it says has no lane markings gets none. No line runs over a junction, a crossing, another street or the map's edge. Side streets get no edge lines. The paint lies 3 cm
   over the ground's own heights (on a bridge: over its deck's) and is drawn a quarter of a metre nearer, so it never sinks in.
9. **Trains at rest** (`trains.py`). On yard tracks and sidings only (OpenStreetMap `service`), never within 3.2 m of a track the timetable's trains use, nor within 3.7 m of another track (so clear of every switch), a way
   across, a shed or another train, and none past the map's edge; about two fifths of a yard stay empty. Double-deck sets are the map's own models in CFL's colours, some in those of its neighbours (SNCF's TER, DB, SNCB), and strings of container, hopper
   and tank wagons. Which train stands where is made up; it does not change with the day.
10. **The planes of Findel, live** (`planes.py` the models; `v2/web/src/planes/` the rest). Only real ones: nothing flies here when nothing flies there.
    - *Where from*: adsb.lol (ODbL), all within 20 nautical miles of the field. The page never asks it: a service does (`scripts/phone.mjs` on the laptop, `v2/planes/worker.ts` for the published map), only while
      somebody looks, and all who look share its answer. Without a key it may ask 500 times a day, with a free one 1,000. So it asks every ten seconds while a plane lands or leaves, every minute under an
      empty sky, and more slowly where what is left would not last (`wait`).
    - *Which* (`ofFindel`): what comes down towards the field or climbs away from it, within 32 km and under the height a plane bound for it can have there. Not what passes over, stands, or is light (category A1),
      a glider or a helicopter.
    - *How*: between two answers a plane goes on by its own speed, course, bend and climb; an answer that differs is met over three seconds. Unheard for 75 s, it is gone. Its height is the satellites' less 47.5 m.
    - *Picture*: a Cargolux 747, and Luxair's 737, E195 and Dash 8 in their colours by their calls (CLX, ICV, LGL), without letters; all others in the plain shape most like their type. The depth has no room so high:
      a plane is moved along the look to its near end, which changes nothing on the screen. Its shadow falls where the sun puts it. Cabin and wing tips are lit at night.
    - The planes are shown on any picked hour too: they are where they are now, in the picked hour's light. `?planes` asks even in a test's browser; `off=planes` hides them.
11. **Traffic lights that work** (`signals.py` the masts; `v2/web/src/signals.ts`, `sim/traffic.ts`). Lights are where OpenStreetMap has them, and nowhere else: a mast stands beside each line to wait at (rule 8), on the
    right of those who drive, on no street; at a bridge on the road's own edge. It shows what the cars of its lane obey (two phases in 70 seconds: 31 green, 3 amber, 1 all red), and the walkers' light under it the
    opposite. Cars stop at the painted line, each looking at the light itself. Lights that lead to no junction of the traffic's (walkers' own) stay green. The junctions' turns are the drawing's, not the city's own
    programme. *Measured* (1 Jan 2027, ten minutes in the centre and at Kirchberg): 290 junctions, 14,070 passes, none through a standing red; 41 were over the line as it changed. Traffic flows as before.
12. **Buildings of glass** (`v2/data/glass.py` finds them, `glass.py` lists them, `v2/web/src/three/glass.ts` draws them). Which they are is read from
    the state model's own wall photos: 542 walls were read by eye, a linear rule on what the detector holds of each wall ranks the
    rest, and every likely building of the city over 250 m² was looked at. Left to itself the rule is right 72 times of 100 and finds
    44 of 100, so a new area's likely walls are read too. A side whose photo shows no glass keeps its windows. The shader lays storeys
    of about 3.7 m and posts 1.5 m apart on the wall, and a drawn sky in the panes, in the photo's own tone (dark, blue, green, bronze,
    silver). The posts, the storeys and the reflections are drawn, not measured. At night the lit windows are those the house had.
13. **The airport** (`airport.py`). Runway, taxiways, aprons, stands, lines to hold at, jet bridges, windsocks and every lamp are where
    OpenStreetMap has them. The paint is that of ICAO Annex 14 for a runway this wide: bars at the threshold, aiming points, touchdown
    zone, a middle line of 30 m and 20 m. The runway's number is drawn 1.6 times its size, to be read from above. No aircraft stands
    here that is not really there (rule 10).
14. **Terminal A and the Skypark** (`findel.py`). The official model pulls Terminal A's roof, which reaches 12 m over its front, straight down to the ground; and it
    has no Skypark, which was being built when it was flown over (2023). The terminal's roof and pier are where that model has them; glass, columns, roof lights
    and colours are those of the state's own photos. The Skypark has its architects' measures (two zigzag bars 17 m wide, 372 m long, 30.5 m high in all:
    [BIG](https://big.dk/projects/skypark-business-center-3716), [Divisare](https://divisare.com/projects/549399-metaform-big-bjarke-ingels-group-jim-clemes-architectes-simon-menges-nino-tugushi-skypark-business-centre)),
    laid on the walls the aerial photo shows rising. Checked: within 1 m and 3 % of these; nothing of it stands on a road or in another building.
15. **An airport's halls** (`halls.py`). Within 900 m of the terminal steep ground is drawn as concrete walls, not as natural rock (`concrete` in the extras' index). Within 140 m of an apron, a building of over 1,400 m² and under 31 m that is no office is a hall: it keeps the official walls and
    roofs, but not the house windows. A wall that looks on an apron gets sliding doors for planes, one on a yard, and every outer wall of a cargo centre, docks for
    lorries; the others a band of windows. Terminal buildings on the map are walkways: glass between metal, on stilts where the ground is lower. The control tower is a
    shaft with a wider glass head. Colours are those of the state's wall photos; the number of doors and docks is what fits, not counted from life. A hangar over 31 m (Cargolux's) has its doors in its foremost
    wall as the wall photo shows them: two, red, with six strips of light each; its other high walls are pale glazing. A mapped hangar the model has not yet
    (Luxair's, built since 2023) stands on its mapped outline, 18 m high where the map gives no height.
16. **Life on the aprons** (`stands.py`). Planes are parked on mapped stands: Cargolux's 747s by the cargo centre, Luxair's and others at the terminals, small jets elsewhere. The largest that
    fits is taken: 3 m clear of the next, off the taxiways and buildings, a jet bridge may just reach it. Round each stand a tug, a loader, dollies with containers, a tanker, stairs where there is room; along
    the cargo centre stacks of containers, at its docks lorries. All of this is scenery, the same at every visit: which stand is really taken is not known. What moves is real only (rule 10), and
    that rule shows nothing that taxis or stands, so a live plane never meets a parked one.
17. **Cars in the car parks** (`carparks.py`, `v2/web/src/parked.ts`). Every open car park on the map (`amenity=parking`, not under ground, not in a house) has bays of 2.6 by 5 m on both sides of its
    mapped lanes; where none are mapped, rows with lanes between, or one row along a kerb. A bay is left out where it would touch a building, a tree, a way, a parked plane or another bay. How many are taken goes by
    the hour and by what is round it: homes at night, work and shops by day and less on days of rest, the airport always. The cars are scenery: none is a real one. They stay out of the blocks: twelve bytes a car
    (`parked.bin`), drawn as copies of one small model, only round the view and from 0.45 screen pixels to a metre on. `off=parked` hides them.
18. **The fields** (`farms.py`, `farm_models.py`; `v2/web/src/crops.ts`, `farm.ts`). Every mapped field has one crop; areas over 6.5 ha are cut into the fields they are farmed in. The crops have the shares the country grows
    them in (ministry of agriculture, November 2025), within three points; which field has which is not published, so that is invented, as is how the cereals divide and which meadows are grazed. A field is a
    face on the ground with an edge; the viewer colours it in rows along its long side and raises it by what grows there on that day of the year, each field up to a week early or late.
    - *The year*: winter cereals green, gold in July (barley in June), cut, stubble with bales, ploughed, sown; rape in flower in late April and May; maize over two metres in August, cut at the end of September; grass
      mown two or three times; snow lies on all of it.
    - *Who is there*: machines in the weeks their work is done, by day and not in rain or snow, three in four of those fields; bales after the harvest; cattle out from mid-April to early November. They go by
      the day and the field's number, so all who look see the same. `off=farm` hides them.
    - *Checks*: nothing is cut that did not stand, no bale lies in a standing crop (`farm.test.ts`); shares, faces on the ground within 0.6 m (`test_farms.py`).
