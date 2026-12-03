# Layer 12: Vehicles, trams, trains, planes

**Purpose.** Moving traffic, trams and trains on the real network and timetable, hidden in tunnels and under decks
and trees exactly. **Made by:** code (v1's simulation, kept: IDM following, signals, access rules; GTFS timetable
with v1's HMM matching, now on the unwarped graph).

**Inputs.** The transport graph (edges with profiles, lanes, oneway, access), the matched transit
(`transit.json`: shapes as runs over graph edges, trips per day type), layer 8 depth.

**Output.** Models drawn by the viewer per frame, each at its edge's profile height, depth-tested per pixel against
layer 8.

**Models** (owner, 30 Nov 2026, of v2's plain boxes: "add the car, bus, train, trams to the test area (the good
ones)"). A vehicle is v1's model (`pipeline/build_sprites.py` on the main branch: body, glass band, roof, wheels,
lamps, a handful of boxes), kept as a mesh (`v2/layers/models.py`, stage `layer_models`: `models.bin`, ten floats
a vertex, and `models.json`) and not drawn into sprites: v1 painted a shadow and a shading into each of 32
headings; here a face carries its paint, its normal and its part's class, and the light pass lights it as it
lights a house. One mesh serves every colour of a car, a van or a bus (a tinted part's paint is the instance's
colour times the vertex's). A model is stretched along its length to the size the simulation moves it by
(`vehicles.ts` SIZES); the viewer reports a release whose models differ. Head and tail lamps, blue lamps and the
lit windows of trams and trains shine by their own paint once the sun is under 6 degrees (parts of class head,
tail, blue, lit_glass). A vehicle casts no shadow: the shadow height map is the map's, without what moves.

**No vehicle in another** (owner, 1 Dec 2026: "I saw cars going into each other"). v1's traffic was written for
OSM ways laid over a painting; on the v2 graph, in a simulated rush hour, the boxes of the vehicles drawn in the
test area overlapped for 339 seconds in all. By cause, and what `sim/traffic.ts` and the matching do now (each
marked "v2:" in the code):
- *Streets in pieces.* The graph ends an edge at every node of the map, so a street came as lanes of a metre or
  two, shorter than a car, and the car behind could not see the car ahead. Pieces that meet end to end and are the
  same road are one line (`joinRoads`; a car still names the piece it is on); a car's way is planned 60 m ahead,
  not three moves; and no car moves into a tail that lies back over the lanes ahead of it (`tailAhead`).
- *Trams and trains through each other.* The timetable matching put both directions on one track
  (`transport-graph.md`, "Transit"): each now takes its own.
- *Level crossings.* Trams run by the clock and cannot wait. A car stops before rails a tram reaches within seven
  seconds, and never drives onto rails it could not drive clear of (`setCrossings`, `railStop`).
- *Lines closer than lanes are wide.* A lane is at least 2.9 m from any rail and from any lane of another street
  that runs beside it; all the lanes one way on a street move over together (`spread`). A two-way street under
  4.2 m is driven one way, the way it is drawn. Beside means on the same level (within 2.5 m): a street over a
  tunnel is not beside it (a boulevard over a road tunnel was driven 2 m off its carriageway). And a lane stays on
  its own carriageway: it moves over no further than its edge, so where a street is too narrow for a lane and the
  rail beside it as the map has them, the lane stays on the street.
- *A bus lane against a one-way street.* The lanes one way and the bus lane the other way share the street's
  width evenly (`laneOffset`). Laid as the lanes one way alone with the bus lane put beside them, the Pont
  Viaduc's four lanes lay 2.2 m, 3.2 m and 2.2 m apart.
- *Making way for a siren.* In a simulated morning 272 of the 385 seconds of overlap left were on the Pont
  Viaduc: a car in the middle lane of three made way "to the kerb", through the cars on its right. A vehicle
  moves over no further than the lane beside it leaves free with a bus on it (`room`). A corridor between the
  first two lanes is made only where every vehicle on them can leave the siren its width; where one cannot, there
  is none and the siren drives with the traffic. A car stays aside while a siren is beside it on the next lane.
  And a siren pulls out onto the oncoming lane only when that lane is clear beside its whole length, not only
  ahead of it. The same morning after: 63 seconds.
- *Lanes.* The simulation was given each street's layer for its number of lanes. It has the tagged lanes now, up
  to four one way, and where the number changes at a junction the lanes go on from left to right, lane for lane.
- *Long vehicles.* A vehicle is drawn from its rear axle to its front axle, both on its way, not as a box turned
  about its middle; round a hairpin a car keeps half a width more room for every radian between it and the car
  ahead.
What is left: a bus turning in a junction of 4 m still sweeps the corner (its turn is tighter than a real bus's);
a siren that has pulled out to overtake can still meet a vehicle standing beyond the stretch it looked along.

**A vehicle lies along its way.** Drawn level, a bus on a ramp of one in ten stood 0.6 m into the road at one end
and as far over it at the other, and the funicular's cabin (14 m) went through the roof of its tunnel. Every
vehicle has the rise of its way along its heading (`Vehicles.tilt`, m per m: its road's or track's profile over
the vehicle's own length, so it does not nod at every kink), and the viewer draws each point of it that much
higher or lower by how far along the vehicle it is: its uprights stay upright, as a funicular's cabin is built.
The lamps are on the vehicle and tilt with it. The checks' boxes are built the same way (`box_tris`).

**Timetables** (owner, 1 Dec 2026: "do the actual timetables of trams, buses, and trains"). Trams and trains were
on the national timetable already (GTFS, by day type: a weekday, a Saturday, a Sunday or holiday), placed by the
clock on their matched track. Now also:
- *Buses.* Every bus line through the area (200 ways of about 80 lines, 3,550 weekday trips) is matched onto the
  roads a bus may drive (`transport-graph.md`), and a bus of the timetable is a vehicle of the traffic
  (`Traffic.addService`): it comes onto the streets where and when the timetable has it reach the map, drives its
  line's way among the cars and by their rules (lights, level crossings, the car ahead), draws up at its stops and
  leaves each no earlier than its time, eight seconds after stopping at the least. It can be late, as a bus can;
  when the clock is moved the buses are put where the timetable has them at the new time. There are no buses by
  chance any more (v1: one vehicle in twenty). City buses and the country's wear their two liveries.
- *Who may drive where.* v1's access rules (`v2/data/scene/access.py`): private and destination-only streets,
  bus-only roads, bus lanes against a one-way street. The v2 data had left them out, and every street was a
  through road.
  **Where normal cars cannot go (the owner, 2 Dec 2026: "some parts of the city, normal cars cannot go").** Two
  changes. A living street (a zone de rencontre: walkers first, 20 km/h) is no way through: a car is on it only
  to reach a place on it, as on a street tagged for its residents. The Montée du Grund, the Rue Sigefroi and the
  Boulevard de l'Alzette carry no such tag in the map's data and had through traffic (1.7 km of the area's
  streets). And a street only its residents and their callers may drive has a quarter of its kind's cars
  (`traffic.ts` DEST_SHARE; v1: a half), so the old town and the valley quarters are quiet beside the streets
  round them. Not known to the data, and not done: a street closed by a bollard (the map's data here holds ways,
  not the barriers on them), and hours (the Bisserweg, a walkers' street by night; the Rives de Clausen, closed
  on four evenings a week: both only in a note's words).
- *The funicular* is in no timetable ("automatic and runs independently of train or tram timetables",
  transports.public.lu). Its published rhythm is written out as each cabin's day: a run of 63 seconds, 140 seconds
  of waiting, two cabins on one rope passing in the loop, the second line at peak hours. Its hours are not
  published: it runs while trains call at the station at its foot; the peak hours are an assumption (params
  `transit.funicular`).
- *The edge of the map.* A lane that leaves the area's outline is a way out: traffic leaves there and does not
  turn back where the data's roads stop.

**Lights** (owner, 1 Dec 2026: "cars and other vehicle have lights"). A model's lamps shone by their own paint
at dusk and lit nothing. From the sun at 5 degrees down to -1 a vehicle's lamps now light what is round them
(`lights.ts`, `LIGHTS_VS`; settings `light.json` night.lights): its headlamps a cone of 20 degrees either side,
24 m ahead of its front, on the road, on walls and on the vehicle ahead, in each surface's own colour; its tail
lamps a red glow of 3.5 m; a vehicle on a call a blue lamp that is on for a quarter of a second and off for a
quarter. A tram and a train have theirs at their two ends, and a bus's windows are lit from inside as a tram's
are. A lamp casts no shadow (its light is short), and a vehicle in a tunnel past its portal gives none.

**Rules.**
1. Vehicles move only on graph edges; position (e, n, z) comes from the edge's polyline and profile, never from the
   art.
2. Per-pixel depth test of every sprite pixel against layer 8 (a car under the Red Bridge is hidden by the deck;
   one on the deck is not).
3. In a tunnel past its portal, a vehicle is not drawn.

**Checks.**
- L12.1 (gate) Headless audit over a simulated day: 0 vehicle pixels drawn over a nearer surface; 0 vehicles drawn
  inside a tunnel beyond its portal (brief 8).
- L12.2 (gate) Smooth height on viaducts: no jump > 0.5 m between frames for any vehicle (brief 8; data side: P3).
- L12.3 (gate) The fade guard of v1 is not needed (< 0.1% of samples).
- L12.4 (gate) Vehicles on drawn road ≥ 99.5% (L4.2); trams and trains on drawn track ≥ 99.5%.
- L12.5 (gate) No vehicle in another: over the audit's simulated weekday, the seconds two drawn vehicles' boxes
  overlap (each taken 0.15 m smaller all round, on the same level), per vehicle-hour: at most 0.25 (before: 1.7 in
  the rush hour).
- L12.6 (gate) At most 1% of the timetable's buses find no room to come onto the streets.
- L12.7 (gate) No bus leaves a stop before its time; nine in ten leave no more than a minute late.
- L12.8 (gate) Stuck vehicles taken off the streets in the area: at most 10 an hour over the day (v1's valve against
  gridlock; a vehicle that vanishes in view is a defect too).
- Data checks P1–P9, G1–G5, TT1–TT3 (checks.md) gate the graph and the matching.
