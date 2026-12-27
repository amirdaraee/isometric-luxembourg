# Facade layout

**Purpose.** Windows as known positions, straight by construction (PLAN_V2 section 6; brief 6): they drive the
drawn windows (A), the material windows (B), the line score of painted windows (C) and the night windows (layer 10).

**Inputs.** Every LoD2 wall polygon of the scene's buildings. Parameters: `params.json` facades.

**Rule** (code: `v2/data/scene/facades.py`):
1. **Wall frame.** u runs along the wall's base (left to right seen from outside), v up from the wall's lowest
   point; the outward normal points to the side outside the footprint, and only where
   that does not tell, away from its centre (by the centre alone, 773 of the test area's walls, those of wings and inner
   corners, had their windows drawn inside the house; check Z3). The wall's outline in (u, v) is its polygon.
2. **No windows** on walls shorter than 2.2 m, lower than 2.4 m, not planar (> 0.5 m off their plane), or **party
   walls**: another building's wall within 0.4 m, facing the other way, overlapping ≥ 50% of the shorter one.
3. **Floors.** Eave height H = the lowest top of the outline along the wall (a gable rises above it).
   floors = 1 + ⌊(H − 3.6) / 3.0 + 0.35⌋ for H ≥ 3.6 m, else 1 (ground floor 3.6 m, upper floors 3.0 m, capped at
   40). Floor k's floor line: v = 0, then 3.6 + 3.0 (k − 1).
4. **Bays.** n = ⌊(L − 2 × 0.6) / 2.7⌋ (one bay if the wall fits a single window); bays are centred on the wall,
   pitch (L − 1.2) / n.
5. **Windows.** 1.1 × 1.45 m, sill 0.9 m above the floor line, centred in each bay, on every floor; kept only if
   the rectangle grown by 0.2 m lies inside the wall outline (so gables, stepped walls and arcades lose the windows
   that do not fit).

## Doors and shop fronts (owner's decision at the G0 review, 9 Nov 2026)

Code: `v2/data/scene/entrances.py`; inputs: the walls above, the transport graph (streets) and OSM entrances, shops,
crafts and commercial amenities (`fetch_osm_pois`). Parameters: `params.json` facades.

6. **Street-facing walls.** Not a party wall, ≥ 2.2 m long, ≥ 2.4 m high, able to take a door somewhere along its
   bottom, with its middle within 15 m of a street a person can walk from (any road but motorways and trunks;
   pedestrian streets, footways, living streets, steps) and its outward normal pointing at it (cosine ≥ 0.5).
7. **OSM doors.** Every `entrance=*` (or `door=*`) node within 3 m of a building's outline is a door on that
   building's nearest wall (the next nearest when that is a party wall), at the node's position along it:
   1.2 m wide (1.6 m for `entrance=main`), 2.3 m high; `entrance=garage` a 2.6 m garage door.
8. **OSM shops.** A `shop=*`, `craft=*` or commercial `amenity` (restaurant, café, bar, bank, pharmacy, …) inside a
   building or within 5 m of it makes a shop front on the building's street-facing wall nearest it: the ground-floor
   bays within 4 m of it along the wall (at least one bay), merged into one front.
9. **Rule shop fronts.** A *commercial street* is a named road or pedestrian street at least 50 m long with at least
   3 such POIs within 20 m and at least 15 per km. Every street-facing wall onto it, ≥ 4 m long, gets a shop front
   across its ground-floor bays.
10. **Rule doors.** A building (≥ 2.4 m high, ≥ 15 m²) with a street-facing wall but no door on one gets a door on its
    longest street-facing wall, in the bay nearest the wall's middle. A building with no street-facing wall gets one
    on its longest outside wall (counted in the summary).
11. **At ground level, by construction.** A door or shop front stands on the bottom of the wall outline at its
    position (LoD2 walls follow the ground); a shop front is at most 3.0 m high, below the first floor line. Both
    must fit inside the outline. A door inside a shop front is the shop's door.
12. **Windows give way.** Ground-floor windows a door or shop front overlaps (with a 0.2 m gap) are removed.
13. **Dormers** (owner, 22 Nov 2026: "Model's details, painted surfaces"; before that: later). ACT gives a dormer
    as a BuildingInstallation: a front, two cheeks and a little roof, with no back. Among the installations on a
    roof (base no more than `dormer_under_eave_m` under the building's eave), the largest upright face is a dormer's
    front when no upright face of `dormer_back_share` of its size looks the other way (a chimney has four sides), it
    is `dormer_min_w_m` to `dormer_max_w_m` wide, at least `dormer_min_h_m` high to its own eave and at most
    `dormer_max_h_m` in all. It gets one window: centred, `dormer_window_w_share` of the front's width (at most a
    house window's), `dormer_window_h_share` of its height to its eave, its sill at `dormer_sill_share` of that
    height; kept only when the window, grown by `dormer_inset_m`, lies inside the front's outline. No shutters.
    Each front is a wall record of its own after every other wall (`"dormer": true`), so every other opening keeps
    its number (its glass tone, its night seed). Checks: F1, F2, F5 as for any wall; F3 asks a dormer for exactly one
    window, its sill its own; **F26** a front is on its building's roof, inside the rule's sizes, with one window and
    nothing else; F27 how many (report). A dormer's window is a rectangle whatever the dormer's shape; round and
    arched dormers are not told apart.

## Fronts as the photos show them (owner, 6 Dec 2026: "I want a true to reality design")

Code: `v2/data/scene/fronts.py` (the reading, spec [`fronts.md`](fronts.md)) and `facades.layout`. A building whose
front was read off the state model's wall photos brings its own numbers to rules 3 to 5:

- **Storeys.** `ground_m` and `floor_m` in place of 3.6 and 3.0 m: the storeys counted on one wall, fitted into that
  wall's eave height (the ground floor as high as the rule's, or as the other storeys where those are higher).
- **Bays.** `bay_m`, the counted wall's length over its windows in one storey: a wall L long gets round(L / bay_m)
  windows, centred as before.
- **Windows.** The size of the form read: small 0.9 × 1.2, tall 1.1 × 1.8, wide 1.8 × 1.45, band 2.6 × 1.5 m (a band
  runs from bay to bay). A tall window grows with a high storey (0.5 × the storey − 0.3 m). A window never stands
  higher than its storey holds. A glazed front's glass runs from post to post and from a 0.55 m sill to 1 m under
  the next floor.
- **No windows** on a front read as blank (a shed, a garage, a bare wall).
- **No rule shop fronts** (rule 9) on a front read as historic: a town hall on a shopping street has no shops. OSM's
  own shops (rule 8) stay.

Each wall's record names the storey heights it was laid out with (`ground_m`, `floor_m`), which the art's floor
cornices follow.

## Places of worship (owner's decision, 13 Nov 2026: "Fix facades first")

Code: `v2/data/scene/worship.py` (which buildings), `v2/data/scene/facades.py` (`join_walls`, `church_layout`),
`v2/data/fetch/worship.py` (stage `fetch_osm_worship`). Parameters: `params.json` facades, keys `worship_*` and
`church_*`. How they are drawn: layer-05-buildings.md; by night: layer-10-night.md rule 5.

14. **Which buildings.** From the data, never from a place in the picture, so it carries to the whole city:
    - OSM outlines: a way or a multipolygon relation tagged `building=church|cathedral|chapel`, or
      `amenity=place_of_worship`. A scene building belongs to it when the outline covers at least half its
      footprint, or the building holds at least half the outline (ACT often models a church and the convent,
      abbey or hospital it is part of as one building).
    - The landmark list: a landmark card of category "church"; the building that holds its point, or the nearest
      within 10 m.
    - `v2/data/structures/landmark_styles.json`: a building entered with `"kind": "place_of_worship"` (for a church
      OSM maps only as a point, as it does the cathedral).
    - Not enough: an OSM node `amenity=place_of_worship` alone (prayer rooms in ordinary houses are mapped so), and
      a site relation (a list of buildings, not an outline).
    - **Exceptions** (owner, 13 Nov 2026): an OSM outline listed in `v2/data/structures/worship_exceptions.json`
      (its id, the reason, the date, the owner's words) makes no building a church; its buildings keep the house
      rule. One entry: relation 11371126, the building beside St Michael's, tagged `building=church` with the
      note "transformation into flats?" (the owner: "Back to a house").
15. **Which walls.** With an OSM outline that covers less than half the building's footprint, the walls whose
    middle stands in the outline grown by 1.5 m: the church part of a larger building. The rest of that building
    keeps the house rule. Without an outline, or where the outline covers half the footprint or more
    (`worship_whole_share`), every wall: a church's tower or porch often stands outside the mapped outline (St
    Michael's tower did, and had house windows).
16. **Walls are joined first.** ACT gives many church walls in pieces (triangles), and no tall window fits a
    triangle. The church's walls that lie in one plane (normals within 2 degrees, 0.15 m apart at most) and touch
    are joined into one wall: a record of its own after every other wall, with `merged`, the walls it is made
    of. Party walls and walls that are not planar stay out. The pieces keep their records, without windows.
17. **The church rule**, on each joined wall, in place of rules 4 and 5: one row of windows, laid out by rules 23
    and 24 (round two). One row per wall: every sill on one line, every top on one line. A window is kept only if
    its rectangle grown by 0.2 m lies inside the wall's outline, and gives way to a door.
18. **The head.** The rectangle is the whole window; its head is round, or pointed where the building's entry in
    `landmark_styles.json` says `"windows": "pointed"` (the cathedral). A round head rises half the window's
    width above its springing line, a pointed one 0.866 of it.
19. **No shop fronts** on a church's walls. **Doors** stay where rules 7 and 10 put them. No shutters and no
    balconies are drawn (layer 5).
20. **What the house rule had given** each church wall is kept as a count (`house_rule`: its windows, doors and
    shop fronts). A window's glass tone (layer 5) and a night window's seed (layer 10) go by the opening's place
    in the order of all openings; the count keeps every other building's windows exactly as they were.

## Places of worship, round two (owner's decision, 13 Nov 2026: "One more round")

Code: `v2/data/scene/church.py` (the layout), `v2/data/scene/facades.py` (`build`, which calls it). Parameters:
`params.json` facades, keys `church_*`. Everything follows from the walls' outlines, their heights and the
church's footprint; nothing is placed by hand, so it carries to the whole city.

21. **The outward side of a church wall** is the side that lies outside the building's footprint (tested 0.4 m
    either side of the wall at three points). Where that does not tell (both sides inside, as for a nave wall
    over its aisle), it points away from the centre of the church part (the footprint inside the mapped outline),
    not of the whole building. A wall whose frame pointed inward is turned round; its doors keep their place.
    (Rule 1's centre of the whole footprint had St Jean du Grund's nave wall facing into the abbey.)
22. **A church wall is free where no other building's wall stands against it.** The outlines of other buildings'
    walls on its line (within 0.4 m, parallel, sharing 0.5 m or more) are cut out of its outline, grown by 0.3 m;
    what is left (parts of 4 m² or more) takes part in rule 16. So a nave wall that rises over a lower neighbour
    keeps its upper part, and a long wall with a short neighbour keeps the rest of its length. This replaces
    rule 2's party-wall test for church walls only. The piece keeps `party` and gets `party_free`, the share of
    it that is free.
23. **The row is sized to the wall.** The wall's bottom is the bottom of its outline that gives the row the most
    windows (a nave wall above its aisle starts on the aisle's roof). The free height Hf runs from there to the
    eave. The sill is 0.3 Hf above the bottom, at least 1.2 m and at most 2.6 m; the top is 1.0 m under the eave;
    a window is at most 12 m tall.
    - **A tall window** where that leaves 2.6 m or more: 0.26 of its height wide, at least 1.0 m, at most 2.6 m
      and at most 0.35 of the wall's length. Bays of 4.5 m, or the window's width plus 2.8 m if that is more,
      centred in each clear span, one window each. It is **traceried** (a mullion, two lights, a top light) from
      1.5 m wide and 4.5 m tall; narrower or lower it is a **lancet**.
    - **A round window** (oculus, 1.1 m across, its centre at 0.6 Hf) where the wall is too low for that but its
      free height is 3.4 m or more.
    - **None** on a lower wall. No small arches.
24. **Towers.** The church's main eave is the median height of its walls' tops, weighted by their length. A wall
    is a tower's when its top stands 8 m or more above that, it is at most 14 m long, and it is slender (twice as
    high as long) or stands on the roofs (its bottom no more than 2 m under the main eave) and is at least as
    high as long. A tower wall gets **belfry openings** near its top: 0.2 of the wall wide (0.7 to 1.5 m), 0.8
    of the wall's length tall (1.8 to 4.5 m), their top 1.2 m under the eave, never starting less than 0.5 m
    above the main eave; one, or a pair 0.7 m apart on a wall 5 m long or more. The wall's row stays 1.5 m under
    them. No clock.
25. **The entrance front**, one per church, told from the data in this order:
    1. the wall that holds an OSM door tagged `entrance=main`;
    2. the end of the footprint's long axis where a tower stands, if only one end has one;
    3. the end opposite the apse: the end where the footprint narrows (its width at 90 to 98% of the half
       length against its greatest width), if one end narrows by 0.15 more than the other;
    4. the end with a wall onto a street, if only one end has one;
    5. the largest wall that holds any door.
    At an end (2 to 4) it is the outermost wall that faces out along the axis (cosine 0.7 or more), lies in the
    outer 30% of the length, and can hold the portal. `facades.json` records how it was told for each church.
26. **The portal** stands on the ground in the middle of the entrance front (on the door's place for rule 25.1):
    0.28 of the wall wide, 1.6 to 3.4 m, and no wider than lets it be half the wall's height; 1.8 times as
    high as wide; it must fit the outline and stand no more than 3 m above the church's lowest wall bottom. It is
    a door of kind `portal` on the joined wall. A door it covers is dropped: the portal is that door and keeps its
    source (an OSM entrance stays placed). Windows within 0.5 m give way.
    A chapel none of whose walls can hold it gets a small one (`church_small_portal`); one that other houses stand
    against on every side has none (F21b lists them).
27. **The rose** stands over the portal, on its axis: the largest circle from 5.0 m across (and 0.4 of the wall)
    down to 2.2 m whose square fits the outline 1.0 m or more above the portal and 0.6 m under the top; placed
    in the middle of where it fits. No rose where none of 2.2 m fits.
28. **Buttresses** stand between the bays of a row of three tall windows or more, and half a bay outside its end
    windows, on a wall that is not a tower and is 6 m high or more: strips 0.9 m wide from the wall's bottom to
    three quarters up the windows, kept only where the strip lies in the outline, 0.4 m clear of every opening.
    Where ACT models the buttresses itself, each gap is a span of one bay and none is added.
29. **String course.** Every wall with tall windows has one 0.35 m under their sills; a wall without, 5 m high or
    more, has one where the sills would be.
30. **Windows carry their kind**: `[u0, v0, u1, v1, kind]`, kind one of lancet, traceried, oculus, rose, belfry.
    A round window's rectangle is the square round its circle.

## Landmarks as they are (owner's decision, 23 Nov 2026: "look for images and aerial photos and figure it out")

Code: `v2/data/scene/landmarks.py`, called by `facades.build` after the church rule. Data:
`v2/data/structures/landmark_facades.json`. The church rule is a layout, not a survey: on the cathedral it put
windows where there are none and left out the ones there are (the owner's faults of 22 Nov 2026). A well-known
building can be entered wall by wall, as its sources show it. This is the one place where openings are placed by
hand; every other building, and every wall of a landmark that is not described, keeps the rules above.

31. **A description names its wall by where it stands**, never by a number in a list: a point on the wall's foot
    (`at`: its left end as seen from outside, LUREF east and north) and the compass bearing its outside looks to
    (`facing`). It is put on the joined wall (rule 16) of that building whose plane it is: the wall's normal
    within 20 degrees of the bearing, either way round, and the point within 0.75 m of its base line. Where two
    joined walls stand in one plane (a tower's wall over a nave wall), it is the one that holds more of the
    openings, then the one whose left end is nearer the point.
32. **Openings are given as a visitor sees them**: `[kind, x0, x1, z0, z1, head]`, x in metres from `at` to the
    right as seen from outside, z in metres above the building's `datum` (the altitude of its ground in the
    model), kind one of rule 30's, head `pointed`, `round` or `flat` (a lintel: the crypt's and the sacristies'
    windows). A joined wall whose normal points the other way is turned round first (base, normal, outline and
    doors): rule 21 tells the outside by the footprint, which does not tell for a tower's wall over the roofs,
    and `facing` is what a source shows.
33. **They replace the rule's** on that wall: its windows, its string courses and its drawn buttresses (rules 23,
    24, 28, 29). A description gives its own courses (`courses`, heights above the datum). Doors, the portal
    and the rose of the entrance front stay. A described wall with no opening is a blank wall. In
    `facades.json` the wall carries `landmark` (the description's name) and `measured`, and each of its windows
    its head: `[u0, v0, u1, v1, kind, head]`.
34. **Only what a source shows is entered.** Every building names its sources, and every wall how it was
    measured: `capture` (read off v1's aerial capture of the area, flattened onto the wall: 0.125 m a pixel, about
    half a metre sure), `photo` (counted and placed by eye from the photographs named: about a metre sure) or
    `mirror` (not seen in any source; set as the mirror of the other side, which the photographs show to be
    alike). A part of a wall that no source shows gets no opening. Walls the map's camera does not see (it
    looks north-west: walls that face north or west) are described only where a photograph shows them plainly.
35. **What does not fit is not drawn, and fails the build.** An opening is kept only where it lies inside its
    wall's outline (within 2 cm) and overlaps no other opening and no door. A description that names no wall, or
    the wall of another description, and every opening that is not kept, is listed in `facades.json`
    (`landmarks`), and check F28 fails on any of them. Only apply descriptions to buildings
    represented in the local layout. F28 independently checks the building inventory for
    described buildings missing from the layout, including ones with no joined walls.

**The cathedral** (ACT_e92ec91a…, datum 296.0 m; 21 walls, 52 openings). Sources: v1's aerial capture, and
eight photographs from Wikimedia Commons, named with their authors and licences in the data file (two drone
views from the south-west, two views of the apse from the south, one of the apse and the south-west block, one
of the choir and the west tower, one of a tower's openings, one aerial view of the towers).

| Part | Before (the rule) | Now (as the sources show) | Measured |
|---|---|---|---|
| Apse, five sides | one window from 2.6 to 14.6 m, 1.6 m wide | one two-light window from 11.5 to 22.0 m, 2.0 m wide; a flat crypt window at the foot; a course at 4.8 m | capture; the west-south-west side as the mirror |
| Choir, straight bay, each side | one window | two two-light windows, 11.6 to 22.0 m | capture (east), photo (west) |
| Choir, east clerestory | four single lancets | four pairs of small lights, 21.1 to 23.2 m | capture |
| Nave, east wall | six windows from 2.6 to 14.6 m, with drawn buttresses | six windows from 9.8 to 16.5 m, one in each bay between the model's own buttresses; nothing below them | capture |
| Towers | a pair of belfry openings and a round window on each face | one round-headed belfry opening on each face, 31.0 to 34.5 m, and small round-headed windows below it | capture (east tower), photo (west tower) |
| East side block | three tall windows from the ground | two arched windows on the upper floor (the third stands behind the stair turret: not entered) | capture |
| The low blocks beside the apse | tall church windows | small flat-headed windows on two floors | capture (south-east), photo (south-west) |
| One short wall of the choir | a lancet | blank | capture |

The west tower's east face over the nave roof was turned round (rule 32): its normal pointed west.

**Three more churches** (owner, 23 Nov 2026, asked whether the other landmarks should be done the same way: "do
it"). Each was laid over v1's aerial capture wall by wall, and looked up in photographs from Wikimedia Commons
(named with authors and licences in the data file). Only the walls where the rule was wrong are described; a wall
the rule had right keeps the rule.

| Church | Wall | Before (the rule) | Now (as the sources show) | Measured |
|---|---|---|---|---|
| Saint-Michel (ACT_4df67993…, datum 291.6 m; 4 walls, 13 openings) | south-east wall of the low block along the nave | three tall windows from 2.6 to 8.1 m, with drawn buttresses | five round-headed windows in a row under the eave, three small flat-headed windows under them | capture |
| | south-east wall east of it | one two-light window 9 m tall | four small flat-headed windows on three levels | capture (approximate) |
| | tower, south-east face | a pair of belfry openings and a round window | one round-headed belfry opening, 30.3 to 32.7 m | photo |
| | the short east wall over the roofs | a round window | blank | capture |
| Saint-Jean du Grund, the abbey's church (ACT_221c9194…, datum 244.5 m; 2 walls, 4 openings) | tower, south-east and north-east faces | a pair of belfry openings and two lancets on each | one round-headed belfry opening, 25.6 to 28.2 m, and a small square window under it | photo |
| Sainte-Cunégonde (ACT_f168f482…, datum 244.4 m; 7 walls, 22 openings) | nave, south-east wall | five two-light windows 1.9 m wide, 2.6 to 9.9 m | five plain lancets 1.3 m wide, 3.6 to 9.4 m, one in each bay | capture |
| | tower, front | a rose and a pair of belfry openings over the portal | a tall lancet (7.2 to 13.6 m), a pair of small lights, a pair of belfry openings (19.6 to 22.8 m) over the portal | photo |
| | tower, south-east face | a lancet and a pair of belfry openings | a pair of small lights and a pair of belfry openings | capture |
| | the stair turrets, four faces | blank | two floors of small pointed windows | photo |

Saint-Michel's row of five is set 1.3 m lower than the capture shows it: the model's eave there slopes down to the
left and the real one is level, and an opening must lie inside the model's wall (rule 35). Saint-Jean's south wall
onto the cloister (four tall round-headed windows) and Sainte-Cunégonde's east end were laid over the capture and
keep the rule: it had them right.

**Not described: the Grand Ducal Palace and the abbey's wings** (house rule). The palace's known front looks
north-west onto the rue du Marché-aux-Herbes, away from the map's camera. What the camera sees of it is turret
faces and short walls 3 to 6 m wide between its neighbours, where the capture is too soft to read a window, and
the house rule's stacked windows agree with what little shows. The abbey's long east wing is seen at a grazing
angle, with the same result. Rules 31 to 35 therefore still take a church's joined walls only; a house-rule wall
cannot be described yet, and nothing in the test area needs it for this camera.

**Output.** `facades.json`: the rule's parameters and per wall: building id, wall id, base (two 3D points), normal,
length, eave height, outline, floors, bays, party flag, reason for no windows, window rectangles (u0, v0, u1, v1),
the street it faces (or none), doors (u0, v0, u1, v1, source "osm:node/…" or "rule:…", kind door/garage) and shop
fronts (u0, v0, u1, v1, source); a church's walls also `worship` (round or pointed), `house_rule` and, on a joined
wall, `merged`, `tower`, `front`, `buttresses` (u0, v0, u1, v1) and `courses` (heights), a described wall
also `landmark` and `measured` (rule 33); plus the OSM entrances that could not be placed, with the reason, the commercial streets, and
`worship`: the places of worship by building id (source, name, the share of the footprint that is church, walls,
windows by kind, tower walls, buttresses, the main eave, and `front`: how the entrance front was told, portal,
rose); `worship_exceptions`, the list of rule 14; and `landmarks`, per described building what was set and what
did not fit (rule 35). `facades.window_world()` turns any rectangle into its four world corners.

**Checks.** F1 windows inside the outline · F2 gaps ≥ 0.3 m · F3 every window row on a floor line (straight rows,
still true with doors) · F4 no windows on party walls · F5 floor count fits the eave · F6 ≥ 90% of buildings ≥ 5 m
tall and ≥ 40 m² have a window · F7 counts (report) ·
(F3 on a church's wall: one row, every sill on one line and every top on one line) ·
**F8** every building with a street-facing wall has a door on one · **F9** no door or shop front on a party (shared)
wall · **F10** shop fronts only on the ground floor (≤ 3.2 m above the wall's bottom) · **F11** doors and shop fronts
inside their wall outline · **F12** doors and shop fronts stand on the bottom of their wall (the ground) · **F13** no
window overlaps a door or a shop front · **F14** ≥ 90% of the OSM entrances at a building are placed as doors (the
rest listed with their reason) · F15 doors and shop fronts by source (report) · **F16** every window on a church
wall is the church rule's (its kind's width for its height and wall) · **F17** none lower than its kind's least
height, none reaching into the eave ·
**F18** no shop front on a church wall · **F19** every church wall belongs to a listed place of worship, and every
listed place has a church wall · F20 places of worship by source, church walls and windows, house windows replaced
(report) · **F21** one entrance front per church, the rose only over its portal · **F22** belfry openings only on
tower walls, above the main eave · **F23** buttresses upright, one width, one top line, inside the outline, clear
of openings, never on a tower · **F24** no church wall's normal points into the footprint · F25 per church: how
the front was told, windows by kind, towers, buttresses, exceptions (report) · **F26**, F27 dormers (rule 13) ·
**F28** every landmark description for a building in the area is on one wall, every opening inside its wall and clear of the others, and a
described wall carries none of the rule's buttresses · F29 per described building: walls set, openings by kind,
how they were measured, blank walls, walls turned round (report). F2, F3, F16 and F17 pass over a described
wall: its paired lights stand closer than the rule's gap, and its rows and sizes are its sources', not the rule's.
On layer 5: **L5.7**, **L5.8** (layer-05-buildings.md).

**Known limits** (bake-off): irregular historic rows, shop signs. Dormer windows: rule 13, since 22 Nov 2026. Churches: the rule is a layout, not a survey. It knows no nave, aisle or choir: a wall is a tower's or not,
and every other wall is laid out by its own height and length. The entrance front is told from an OSM main
entrance where there is one, else guessed from the tower, the apse and the street; a church whose door is in its
side is given a portal at an end. The rose, the tracery and the buttresses are one pattern for every church. A
buttress is drawn on the wall, not built: it has no depth and casts no shadow. Short facets of a round apse
(under 2.2 m) get no window. A church OSM does not map as a building, and that no list names, stays a house. The
rule gives straight, plausible openings; the owner judges the look. A landmark described wall by wall (rules 31 to 35)
has the openings its sources show, in the rule's own kinds: a two-light window is the rule's two-light window,
whatever its real tracery; a triple window is three lights side by side. The cathedral's north front, its west
side and its west portal are not described: the map's camera does not see them. Its green copper spire over the
crossing is still drawn in slate and stone: materials are per building (landmark_styles.json), not per part.

## Openings stand on ground (owner, 28 Nov 2026: a door opening onto a cliff)

36. **No opening without its ground** (`facades.on_ground`, `params.json` facades.on_ground). The rule lays a
    wall out from the building's base up; on a slope or a cliff side the ground covers part of the wall or falls
    away before it.
    - a window is left out, after every other rule, where the ground at its wall (0.6 m outside it) covers more
      than half its height: a sliver of a window over the ground line. One the ground covers less of stays, cut
      by the ground;
    - a door or a shop front has ground (`facades.stands`) where the ground at the wall is no more than 1 m
      under its foot (else it hangs: a door laid out on the wall of an upper storey) and the ground 2 m before
      it no more than 1.5 m under it (else it opens onto a drop). One the ground partly covers has (a street
      door on a sloping street). The house rule places none without ground (`entrances.place`, its rule 8), so
      the ground-floor windows it would have replaced stay: an OSM door goes to the building's next nearest
      wall, a rule door to the next bay, the next street-facing wall, and last any other outside wall of the
      building; a shop front is not made. (The second full build left the door or shop front out after the
      windows had made way for it: blank walls on upper storeys and along a sloping street.) What the church
      and landmark rules add later is tested after every other rule, and one of a house's that still has no
      ground is left out;
    - the doors of a place of worship and of a described landmark stay as described; dormer windows are on
      roofs and are not touched.
    A wall records what it lost or did not get (`left_out_for_the_ground`), so a building whose street-facing
    wall took no door for want of ground is not counted as missing its door (F8). Checks F30, F30b.
37. **A way through a building has a gateway** (`facades.gateways`, `params.json` facades.gateway; the owner, 1 Dec
    2026, of the gate tower over the Rue du Rham: "building on the road"). The 3D model's buildings are whole
    blocks; OSM says where a street or a path runs through one at ground level (`tunnel=building_passage`,
    `covered=yes`). Each wall of that building the way's line crosses gets a gate where it crosses: as wide as
    the way, 0.4 m from the wall's ends at the least; its foot at the way's level; as high as the way's clearance,
    1 m under the wall's top at the most; none where there is no room for one 1.5 m wide and 2 m high. The wall's
    openings within 0.3 m of the gate are left out (so are windows across a tunnel's mouth up to 3 m before a
    wall, of any kind of way whose mouth is drawn, those read off the photos too: check F37c), and the gate is the building's way in for rule 8. Layer 5
    draws it as a tunnel's mouth is drawn (`geometry.portal_mesh`), on the walls that face the camera. Places of
    worship and landmarks keep their walls as described. 42 gates on 23 buildings in the test area. Check F37.

38. **No wall is left bare without a reason** (`facades.from_the_ground`; the owner, 25 Dec 2026: "fix blank fronts
    first"). A wall the rules left without a window (the rows seen on the building are another wing's, or the storeys
    counted from its foot are under the ground) gets typical ones counted from where it comes out of the ground, or
    from its own foot where it begins higher. Where a street front of `whole_m2` or more is notched (a porch, a neighbour's roof) and no row fits
    its whole width, they go in the largest whole rectangle of it (`whole_rectangle`). They are guesses and marked so. A party wall, a wall blank in its
    photos and a fortification stay bare. Check Z6 stops the build on a large street front that is still blank.
39. **A long shared wall has windows over a lower house** (`facades.over_the_neighbour`; the owner, 25 Dec 2026: "fix
    bare walls first"). A party wall at least `least_len_m` long, of which `least_m2` or more shows over the neighbour's
    wall and the ground, gets windows on that part only: the ones seen there, else the house's own rows, else the
    rule's storeys, else (a gable's tip) one in its middle, else those of its largest whole rectangle. Typical ones are guesses and marked so. A narrower wall is
    a gable end and stays bare, as most in the old town are. Check Z7 stops the build on one that is still blank.

## Openings as the photos show them (rule 11)

Where the detector found a wall's windows on its photo (`fronts.md`, rules 6 to 10), the wall has those windows,
row by row, in place of the floors, bays and window size of the rule, also where the party-wall or short-wall
rule had left it without. `heads`: the rows whose windows have a stone head over them, and its height. A wall of
such a building that was not seen gets the building's rows at their altitudes, as many windows as the building's
bay gives it, of the building's window size (`layout_rows`). The storey lines lie under the rows' sills
(`ground_m`, `floor_m` per wall). A door placed by rule moves under the nearest seen column within
`door_snap_m`, and the windows it had taken at its old place come back.
