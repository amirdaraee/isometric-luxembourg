

## 51. Winter trees in snow, a livelier Christmas market, streets normal cars keep off (2 and 3 December, $0)

Shown section 50's result, the owner answered on 2 December 2026: "christmas markets are so dull, make them better
also add animations"; pull request #42 merged ("yes"); "some parts of the city, normal cars cannot go"; the
superseded builds and the bake-off's folders deleted ("do it"); and, while that was being done: "also trees without
leaves are so ugly, what can we do?", with a picture of the wood at Fort Thüngen. To questions 73 and 74 the answer
was "do it", read as the recommended of each: the one rule for closed streets stays, the works stand on every date.
All on the laptop, at $0, with no download.

### 51.1 Winter trees

**Why they were ugly.** The picture showed a thicket of black sticks on dark green. The trees' own colours were
their bark's, brown, grey and white: the look's black outline is as wide as a thin limb, and inked every limb
black.

**Eight looks, three sheets.** Asked "what can we do?", the owner was shown, on the same wood and on Place
Guillaume II:

| Sheet | Looks | The owner |
|---|---|---|
| 1 | A brown branches (the outline in bark, not black); B branches in a soft haze; C frosted crowns | "don't like any of them, other options?" |
| 2 | D stout brown trees; E stout trees with clumps of last leaves; F golden crowns | "still bad, do some research" |
| 3 | G stout bare trees in snow; H snow-capped crowns | G |

The research, between sheets 2 and 3: how illustrated winter towns and isometric games draw winter trees. Almost
none shows a bare tree on green ground. They stand against snow, or keep a full crown under snow; a painter of ski
maps lays the shadows on the snow first and draws a thin wood as its trunks. What was missing was the setting, not
the tree.

**What is built** (`layer-07-trees.md`, "A cartoon's tree, in snow"; `layer-11-seasons.md` rule 2; `layer-14-look.md`
rule 2):

- A leafless tree is a cartoon's, few limbs and stout: the trunk 1.5 times its species' width, four or five boughs
  (five to seven before), three branches a bough, no twigs, no limb thinner than 0.24 m.
- In the leafless months a trunk's or a limb's outline is a darker tone of its own bark, not the ink's black.
- Snow lies by the day, from December to the end of February, and in a winter chosen by hand; the snow switch has
  the last word. It lies under the bare trees (a leafless crown is no cover) and on their boughs. From 15 to 30
  November and in March the same trees stand on the ground as it is.

**Found looking over the first build with snow by the day, and fixed by rule:** the river was white and the
boulevards were gone. Snow does not lie on water; on the ways it lies thinly (0.3 of it: they are cleared), and
on what stands for a season, a chalet or a ride, 0.45 of it, so a roof keeps its colour. And the conifers had been
turning gold in autumn with the rest: a conifer keeps its green the year round.

![The wood at Fort Thüngen on 21 December: before, and now](img/test_a_g1_winter_wood.jpg)

![The Grund on 21 December at 14:00](img/test_a_g1_winter_grund.jpg)

### 51.2 The Christmas market

- **The chalet** was all dark boards. It is honey boards on a dark plinth, a roof in the chalet's own colour (red,
  green, blue or gold in turn along a row) with white boards along its eaves, a striped awning over a counter with
  its goods, a fir garland with red bows, coloured bulbs, a lit star.
- **More on the squares:** strings of coloured bulbs between posts, small firs with their lights, an arch at the
  way in to Place d'Armes and to Place de la Constitution, a fir before the Cercle; gold garlands and coloured
  lights on the tall fir. 64 objects on the three squares (39 before).
- **What turns.** A model may now have turning parts, each a pivot, an axis and a speed. The roundabouts and the
  reindeer ride go round their mast; the big wheel's rims and spokes turn on its axle, a turn a minute, and its
  twelve cabins are carried round hanging level; the pyramid's sails turn and its figures go round, the middle
  storey's the other way. Two rides of a kind do not turn as one.
- **What twinkles.** A festive bulb glows from dusk, each between 0.45 and 1 of its light by its own place.
- **Lit bulbs were black dots.** The look's outline covered every small bulb, by day and by night. A lamp's glass
  and a festive bulb are light, not things with an outline: they are not inked.
- With the simulation off everything stands. While an event's objects are on, the map is drawn frame after frame.

Measured on Place de la Constitution on 5 December, two frames 1.5 seconds apart: 21,622 pixels differ by day
(the rides), 26,338 at 18:30 (the bulbs too), none with the simulation off (checks C18, C18a, C18b).

![Place de la Constitution on 5 December: by day and at dusk](img/test_a_g1_market_constitution.jpg)

![Place Guillaume II at dusk](img/test_a_g1_market_knuedler.jpg)

### 51.3 Streets normal cars keep off

The map's data already said which streets are for their residents (4.6 km in the area), and the simulation kept
through traffic off them, at half their kind's cars. Two changes (`layer-12-vehicles.md`, "Where normal cars cannot
go"):

- A living street (walkers first, 20 km/h) is no way through. The Montée du Grund, the Rue Sigefroi and the
  Boulevard de l'Alzette carry no residents' tag in the data and had through traffic: 1.7 km of the area's streets.
- A street for its residents has a quarter of its kind's cars, not a half.

Not in the data, and not done: a street closed by a bollard (the data here holds ways, not the barriers on them),
and hours of the day. Where a car still drives where it cannot, a note on the map at the place names it.

### 51.4 The gate

The fine build and the whole gate, on the laptop: 72 of 72 stages, 268 checks passed, none failed (168 minutes).
The draft build passed the same gate first (282 checks, on its first run). Tests: 279 in Python, 64 in the viewer.

| Check | Result | Limit |
|---|---|---|
| C18 the rides turn: pixels that differ between two frames 1.5 s apart, by day | 21,622 | at least 200 |
| C18a the bulbs twinkle: the same at 18:30 | 26,338 | at least 200 |
| C18b the same two with the simulation off | 0 | 0 |
| TB1 crown pixels of broadleaved trees in the leafless tiles | 0 | 0 |
| TB2 trunk and bough pixels in the leafless tiles over the trunks' in leaf | 9.8 | at least 1.5 |
| V5, V5b pixels a season changes outside the trees and the green ground (without snow) | 0 | 0 |
| V5c, V5d a low sun: the sunlit ground's spread; the shade over the sun | 1.073; 0.317 | at most 1.12; at least 0.28 |
| L13.2 events with an object that cannot stand where it is | 0 | 0 |
| C13 an event's objects left with events off | 0 | 0 |
| L12.5 seconds two drawn vehicles overlap, per vehicle-hour (a simulated weekday) | 0.119 | at most 0.25 |
| L12.8 stuck vehicles taken off the streets, per hour | 2.96 | at most 10 |
| L4.2 car samples on drawn road | 0.9993 | at least 0.995 |
| L12.6 timetable buses with no room to be put on the streets (of 5,278) | 0.0 | at most 0.01 |
| L12.7a buses that left a stop early (of 5,619 departures) | 0 | 0 |
| L12.7b seconds late leaving a stop, nine buses in ten | 19.9 | at most 60 |
| C16 pixels the street lamps light (23:00); vehicles with lamps at night | 159,127; 54 of 54 | at least 200; 48 |
| C2b panning, frames per second | 111.0 | at least 60 |
| C8 a frame at rest or of a drag (ms) | 7.8 | at most 16.7 |

With the living streets closed to through traffic and the residents' streets quieter, a simulated weekday has 2,747
vehicle-hours in the area (3,218 in section 50) and 71 stuck vehicles taken off (160). The release is 2.9 GB at the
fine detail (3.0 GB in section 50: the stout trees' tiles are smaller).

### 51.5 Known limits

- Snow is the map's winter, not Luxembourg's weather: it lies every day from December to February.
- In the leafless months no crown casts a shadow, a conifer's neither, and snow lies under the conifers too.
- A ride's shadow is its box's at rest: the wheel's shadow does not turn.
- What stands in a market is the map's arrangement; the page of the city names the things, not their places.
- Bollards and hours are not in the data (51.3).
- The map is drawn frame after frame while an event's objects are on, also with the vehicles off.

### 51.6 Looked over before showing

The three squares on 5 December by day and at dusk; the big wheel at two moments; the wood at Fort Thüngen and
the Grund on 21 December; the same wood on 20 November (bare, no snow); Place Guillaume II at dusk in snow.

### 51.7 Housekeeping

Pull request #42 merged into `v2` (the owner's word). Deleted (the owner's word): the builds that section 50's
work superseded, 137 folders and 5.7 GB, and of the bake-off's folders everything that can be made again, 2.3 GB.
Kept: the paintings paid for on the GPU (0.6 GB), which cannot be made again for nothing. The test data went from
12 GB to 4.0 GB.

### 51.8 Open questions

44, 46, 65, 66, 67 and 69 stand; 73 and 74 are closed (the one rule; every date); 75 is done but for the paid
paintings. New:

76. The paid paintings of the bake-off (0.6 GB): delete too?
77. Snow from December to February by default: right, or only with the switch?
