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

**Not drawn yet.** What moves or flares: National Day's fireworks and torchlight procession, the marathon's
runners, New Year's sparkles (v1 had them as effects over the map). Light strung across lanes and in trees.

**Checks.**
- L13.1 (gate) The tiles are the same with an event on or off: an event is objects only (rule 1).
- L13.2 (gate) Every placed object is inside the area, off the buildings, the trunks and the water, and on level
  ground (rule 2); every event of the list has at least one object.
- L13.3 (gate) With `?off=events` no pixel of an object is left; with an event on, its objects are in the frame.
