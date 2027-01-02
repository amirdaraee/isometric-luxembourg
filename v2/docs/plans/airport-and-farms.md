# The airport and the farms: seven steps

Asked by the owner on 1 January 2027, on seeing the airport trial:

> 1- the buildings at the airpoirts is nothing like the actual building, specially the buidling near it
> 2- airpoirt is cut to tightly, include some surronding environments
> 3- add some cars and airplanes and cargo bays to the airpoirt
> 4- car parkings has cars in it
> 5- airport and city should be in one view
> 6- the farms should be like actual farms, make it better (crops, heavy machinary, season based behavior and so on)

The steps are done in this order. A step is finished when its goal is met and checked; only then does the next one start.

**What was found.** The state's 3D model (2023) pulls every roof straight down to the ground. So Terminal A, a thin roof reaching far out over a glass hall,
became a blue box. The Skypark beside it was a building site in 2023 and is not in the model at all. The state's own wall photos show the hangars white
and the cargo centre pale with dark docks. The state also publishes every field's outline (FLIK parcels, CC0).

| # | Step | What is done | The goal, and how it is checked | Wish |
|---|---|---|---|---|
| 1 | Terminal A and its pier | The roof as a thin pale plate with its turquoise skylights, on slender columns; the glass hall set back under it; the low pier with blue roof lights, jet bridges, the link to Terminal B | Beside the state's photos from three sides, roof, hall, columns and pier can each be pointed out. No window outline shows through the glass. Width, length and height within 1 m of the survey | 1 |
| 2 | The Skypark | Built from its architects' figures: two zigzag bars 17 m wide and about 370 m long, one turned over the other, 30.5 m high, copper-coloured bands, terraces and roof gardens | Length, width and height within 3 % of those published; it stands on its mapped plot and touches no road or other building | 1 |
| 3 | The airport's other buildings | White hangars with their large doors, the L-shaped cargo centre with ribbed roof and dock doors, the offices, tower and fire station, coloured and given openings by the state's photos; concrete walls where the sunken roads now show rock | The twelve largest are each looked at beside their photo, and the main colour is the photo's. No rock face is left within the airport | 1 |
| 4 | Life on the aprons | Parked planes on mapped stands (Cargolux 747s by the cargo centre, Luxair's planes by the terminals, small ones to the west); loaders, tugs, stairs, tankers, container stacks; trailers at the cargo docks | Every plane stands on a mapped stand that is large enough for it, none touches another or a building. A live plane is never drawn over a parked one: the parked one makes way | 3 |
| 5 | Cars in the car parks | Cars in every mapped open car park of the city and the ring, in rows with lanes between; fuller by day at offices and shops, by night at homes, always at the airport | No car overlaps another, a building, a tree or a road. At least nine in ten car parks over 300 m² have cars. The speed in the owner's window is not worse than before by more than 5 % | 4 |
| 6 | Real farms | The real field outlines; each field has one crop, shared out as the country really grows them; rows along the field; the colour and height follow the calendar: ploughed, green, rape in flower, ripe, stubble with bales, snow. Tractors, combines, balers and ploughs at work in the right weeks, cattle on the pastures from spring to autumn | Crop shares within 3 points of the national figures. The twelve months are looked at side by side, and a stranger could order them. A machine only stands in a field whose crop needs it that month | 6 |
| 7 | One map | The seven parts joined to the city: airport, fields, villages and city in one view, with no edge between them; the page opens as before, and zooms out far enough to see both | The borders are looked at on all sides at three times their size. From one view both the Kirchberg and the runway can be seen. Everything that worked in the city still does | 2, 5 |

**What is known and what is shown as likely.** Outlines, heights, stands, car parks and fields are real data. Which crop grows in which field is not published;
it is shared out by the national figures, and stays the same from visit to visit. The parked planes and cars are scenery: an earlier decision, that only real
planes are shown, now holds for those that move.

**What it costs.** Nothing beyond the $10 already approved: steps 1 to 6 are small files made on the laptop, step 7 uses tonight's run.

**For every step:** unit tests and the viewer's checks pass; the picture is looked at at three times its size, by day and by night; the speed is measured; the
step is committed.

**Where it stands (2 January 2027).** All seven steps are done.

- Step 7: the city and seven parts are one map of 135 km2 without a hole. The seventh part, Gruenewald and a piece of Niederanven, was added because the
  six left a gap between Kirchberg and the airport. Where the national map has the Alzette and the Mamer only as a line, they now have a surface.
- Checked: every border looked at, no seam found; the 76 browser checks pass on the joined map; the view opens in about 1 s and the cars come after about 10 s,
  as in the city alone; a picture takes 26.4 ms against 27.2 ms for the city alone (medians at the station, side by side).
- Cost of the gap and the rivers: about $2.25 of the $4.40 approved.
- Left as it is: the steep bank beside the motorway's slip road north of the airport is drawn as bare rock, not yet compared with a photo; about 2 km2 in the
  north-west lie outside the map.
