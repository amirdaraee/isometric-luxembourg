# What lies round the city

The owner, 31 Dec 2026: "I want to exapand the map untill airport and surrounding cities" and "untill the cloche dor and howald also";
of four outlines they chose the ring of neighbours: the airport, Sandweiler, Hesperange with Howald, Strassen, Bertrange and
Walferdange. `v2/config/areas/neighbours.geojson`: 73.7 km², the city (52 km²) not in it. `findel.geojson` is a part of it for trials.

1. **The city is not built again.** Its stages keep their keys and its world its files. What lies round it is an area of its own, with a
   world of its own, and the two are joined (rule 4).
2. **A data root of its own** (`v2/data/neighbours.py`, `data/v2/ring/data`). The state's 3D buildings come a commune a file; the six are
   written as one archive under the name the stages know. Settings that differ are in `v2/config/neighbours.json` and are laid over
   `params.json` from outside: `v2.config` is part of every key. The aerial photo's tiles are kept apart for the same reason.
3. **The same stages, the same rules.** `python -m v2.data.neighbours build <area> <stage>` is `python -m v2.build` with that root.
4. **Joined** (`v2/three/join.py`). Blocks, ground tiles and pictures are the same files, the neighbours' with an `n` behind their names.
   Along the border both worlds have tiles; each shows nothing outside its own outline, so they are drawn one over the other. The
   terrain, the shadow map, the water's flow and the night windows are put together anew: on the city's side they are the city's.
   A building of the neighbours is numbered on from the city's last. Extras' numbers start at 40,000, over both.
5. **Ways go over the border.** Both networks carry OpenStreetMap's numbers; a way both have is the city's. Traffic and timetable are
   made from the one network, so a train to Bettembourg or a bus to Sandweiler does not end at the border.
6. **The airport** has its own ground and paint (extras.md rule 13), for the stages know no runway.

Checks: `v2/three/tests/test_join.py`, `test_airport.py`; `v2.build commune g0 --list` shows the city's stages under their old keys.
