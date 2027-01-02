# What lies round the city

The owner, 31 Dec 2026: "I want to exapand the map untill airport and surrounding cities" and "untill the cloche dor and howald also";
of four outlines they chose the ring of neighbours: the airport, Sandweiler, Hesperange with Howald, Strassen, Bertrange and
Walferdange. `v2/config/areas/neighbours.geojson`: 73.7 km², the city (52 km²) not in it. `findel.geojson` is a part of it for trials.
The ring's box is 18 by 14 km, a billion cells of terrain, more than a laptop holds. So it is built in six parts, each an area of its own:
`north` (Walferdange), `east` (the airport, Sandweiler), `south` and `southeast` (Hesperange with Howald), `west` (Bertrange), `northwest`
(Strassen). Where a town is cut in two, the cut winds between the buildings, 10 m from any. The parts have no gap and no overlap.

1. **The city is not built again.** Its stages keep their keys and its world its files. What lies round it is an area of its own, with a
   world of its own, and the two are joined (rule 4).
2. **A data root of its own** (`v2/data/neighbours.py`, `data/v2/ring/data`). The state's 3D buildings come a commune a file; the six are
   written as one archive under the name the stages know. Settings that differ are in `v2/config/neighbours.json` and are laid over
   `params.json` from outside: `v2.config` is part of every key. The aerial photo's tiles are kept apart for the same reason.
3. **The same stages, the same rules.** `python -m v2.data.neighbours build <area> <stage>` is `python -m v2.build` with that root.
4. **Joined** (`v2/three/join.py`). Blocks, ground tiles and pictures are the same files; each part has a mark, a letter, behind the
   names of its own. Along a border both worlds have tiles; each shows nothing outside its own outline, so they are drawn one over the
   other. The terrain, the shadow map, the water's flow and the night windows are put together anew: on a world's own ground its word
   counts, the city's first of all. Buildings are numbered on from world to world. Extras' numbers start at 40,000, over all of them.
5. **Ways go over the border.** Both networks carry OpenStreetMap's numbers of ways and nodes, but each numbers the pieces of a way
   for itself: a piece is known by its way and its two ends, and one both have is the city's. Where a network of another day cuts a
   way elsewhere, only the stretches not there yet are added, from the other's node on; a way that lies on one of the same kind and
   level is that one, whatever its number. No street is there twice: doubled, all its points were crossings, whole streets became
   one junction, and the cars' network was never finished. Traffic and timetable are made from the one network, so a train to
   Bettembourg or a bus to Sandweiler does not end at the border.
6. **The airport** has its own ground and paint (extras.md rule 13), for the stages know no runway.
7. **Made on rented machines**, for the owner's laptop must stay free (1 Jan 2027: "computer is unusable"): the scenes on a graphics card's
   (`v2/three/rented_read.py`), the worlds on 32 processors (`v2/three/rented_worlds.py`), by the rules of away.md. Each part is sent when it
   is done, and a world that fails does not stop the others. The card first reads the airport's walls, which the laptop has read too, and stops if it reads them otherwise.
8. **A river is a river all the way** (`v2/data/rivers.py`). OpenStreetMap has the Alzette above Hesperange and the Mamer as a line
   only, and they ended dead in a field. What of a river has no surface gets one along its line, as wide as the way says or as the
   river is where it is drawn, and is one shape with what it meets. Streams, ditches and culverts stay lines.
9. **A seventh part, `northeast`** (2 Jan 2027): Gruenewald and the piece of Niederanven between Kirchberg and the airport. The six
   follow the communes' borders, and between two of them lay a hole, in the one view the owner had asked for. Its outer edge is
   drawn clear of every building. What only one part has for settings stands under `apart` in `neighbours.json` (V2_PART), for a
   name more in a common list would change every part's keys.

Checks: `v2/three/tests/test_join.py`, `test_airport.py`, `test_rented_read.py`, `test_rented_worlds.py`, `v2/data/tests/test_rivers.py`; `v2.build commune g0 --list` shows the city's stages under their old keys.
