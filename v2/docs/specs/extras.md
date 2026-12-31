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
6. **Colour.** An added thing's material number is 2: the art style leaves its level faces in their own colour (those of the world's structures become slate roofs).
