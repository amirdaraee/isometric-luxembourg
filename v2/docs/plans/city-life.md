# City life: fourteen steps

Asked by the owner on 31 December 2026, after the 3D city became light enough to use. The steps are done in this order. A step is
finished when its goal is met and checked, and only then does the next one start.

**Decided with the owner:** the map grows to the ring of neighbours; visitors get time of day, weather and season (with search, zoom, turn and
sound always there); sound comes from real, openly licensed recordings; only real planes are shown.

**How things are added.** The city is one finished build of 10 GB that a laptop cannot make again. New things go into an *extras* layer beside it: small
files made on the laptop from open data and the city's own ground heights, drawn by the viewer with the same light, shadow and lines. The build
of the larger map then takes the same code along.

| # | Step | What is done | The goal, and how it is checked |
|---|---|---|---|
| 1 | Station platforms | Platforms from OpenStreetMap at their real height, with edges, a safety line, stairs, signs, benches and lamps; the platforms' roofs stand on columns only: the walls the official model gives them are taken away (the footbridge and the station's halls keep theirs) | At Gare Centrale no roof hangs over bare ground: every mapped platform is there and its roof is only a roof, open on all sides. Seen from four sides |
| 2 | Water towers | The known towers by their own shapes and colours, from photos and published heights; a plain good tower for the others | Each named tower in the area can be recognised beside its photo; height within 2 m of the published or measured one |
| 3 | The map to the airport and the neighbours | Outline of the ring (about 130 km²: Findel, Sandweiler, Hesperange, Strassen, Bertrange, Walferdange), its open data, a trial piece at the airport with runway, terminal, tower and hangars; then an exact price | The airport piece looks right on the laptop. Then one paid run, after a yes to its price, cap and end time. No seam at the old border |
| 4 | Cloche d'Or and Howald | Cloche d'Or is on today's map, but plain: its stadium, shopping centre and offices get their details. Howald comes with step 3 | Both can be visited, with their shopping centre, stadium, station and offices |
| 5 | Public places in detail | Petrol stations, police, hospitals, fire stations, stadiums, shopping centres, known gardens, public and European buildings: each kind gets its own details (canopy and pumps, signs, flags, helipad, engine doors, stands and pitch, beds and fountains) | Every place of these kinds in OpenStreetMap is marked, and its kind can be told without reading the name; the 20 best known are checked against photos |
| 6 | Shopping streets | Grand-Rue, Rue Philippe II, Avenue de la Gare, Avenue de la Liberté and others: awnings, shop signs, window displays, terraces, planters, benches, people | Each street is told from an ordinary one at a glance; no thing stands in a doorway or on the road |
| 7 | Trees in the wind | Each tree has its own rhythm, strength and direction by its place, size and kind; gusts pass over the city | Two neighbouring trees never move together: measured on the pictures. Not slower |
| 8 | Lines on the streets | Centre and edge lines, stop lines, arrows, bus and cycle lanes, parking bays, by the kind of road; sharp at every zoom | Every main road has its lines, side streets none they do not have in life; none crosses a junction or a zebra crossing |
| 9 | Standing trains | Trains at rest on the yards' sidings, in the liveries of CFL and its neighbours | The yards at Gare and Bonnevoie are filled in part; no train stands on a line the timetable uses, or in another |
| 10 | Live planes | Real positions round Findel, through a small service of our own that asks an open source; only what lands or takes off there; Cargolux 747s and Luxair planes by shape and livery, with shadow and lights | A plane landing in life is seen landing here within 15 seconds, on the real path and height. Nothing is shown when nothing flies |
| 11 | Traffic lights | Masts with lamps at the mapped lights, in step with what the cars already obey; walkers' lights too | Red, amber and green are seen changing, and no car passes at red |
| 12 | Soft focus | What is far from the middle of the screen, in depth, is slightly soft; more from close by, none from afar | It is noticed, but does not disturb: names and the middle stay sharp. At most 2 ms a picture. Off on weak devices |
| 13 | A design for visitors | A quiet page: search, zoom, turn, sound, time of day, weather and season. All other switches move to a hidden mode | A newcomer finds a place and changes the time without help, on phone and computer; works by keyboard; nothing technical in sight |
| 14 | New sound | Recordings of trams, trains, bells, birds, water, rain, crowds and planes, played from where they happen | Each sound can be named by ear; nothing repeats within a minute; under 5 MB, loaded only when sound is on; every licence recorded |

**For every step:** unit tests and the viewer's checks pass; the picture is looked at three times its size, by day and night; the speed in the owner's window
is measured and is not worse; the step is committed.
