# Transport graph

**Purpose.** The one network vehicles, trams and trains move on, drawn by layer 4 and depth-tested by layer 12:
3D polylines with width, lanes and a height profile per segment, joined at junctions, with bridges, tunnels and
portals (PLAN_V2 section 6). Code: `v2/data/scene/transport.py`, `profile.py`, `transit.py`.

## Edges
- **Ways:** OSM highway (not area=yes, not proposed/abandoned/razed/platform), railway rail, light_rail, subway,
  narrow_gauge, preserved, disused, tram, funicular. Unwarped: positions are OSM's, in LUREF.
- **A street with rails:** a way that is both (highway=* with railway=tram: trams and buses on one bed) gives a road
  edge and a track edge on the same line; the track has none of the street's width or lanes, and a one-way street's
  trams run its way (25 Dec 2026: six such ways in the commune had lost their rails, and Line T1 its northbound track).
- **Splitting:** at every node shared with another way (a junction) and at way ends; ways are cut where they leave
  the terrain grid (those ends are *boundary* nodes, as are nodes whose other edges lie outside the selection).
  Edges are kept when they touch the area + half its margin.
- **Point lifts.** Split pedestrian ways at OSM highway=elevator nodes. For a lift
  with one short link (≤12 m) to a separate bridge edge and lower ground or passage approaches, retain
  the OSM node on the ground, use its negative ID for the upper landing and join them
  vertically. Carry the bridge level across the landing and keep its raw survey readings.
  Append extra split segments after existing edges to preserve the IDs of unrelated ways.
  At a pedestrian bridge with at least three lifts whose raw rises are under 1 m,
  estimate a common concourse level only if at least three distinct counted 0–1
  stairs agree within 1 m on the deck height (terrain at the far end plus the existing
  0.17 m riser estimate per step). Require all rises between 2 and 12 m and no
  non-pedestrian or ground path connections at deck level. Keep the contributing
  way IDs in height_from_steps, preserve survey readings and join stairs to the
  median estimate. Draw the shaft with the layer 6 elevator mesh. Check both landings and the rise (P16).
- **Attributes:** mode (road, path, steps, rail, tram, funicular, elevator), class, name, ref, width (OSM width,
  else lanes × 3.25 m for roads with a lanes tag, else a per-class default), lanes (OSM lanes or tracks, else a
  default), oneway, OSM layer, structure: *ground*, *bridge* (bridge=* other than no), *tunnel* (tunnel=yes,
  culvert, avalanche_protector), *passage* (tunnel=building_passage, covered=yes: at ground level), *indoor*
  (corridors), *elevator*.
- **Samples:** every ≤ 2 m along the edge (both ends kept), with the ground (median of the LiDAR terrain at the
  centre and ±¼ width) and, on bridges, the deck observation (median of the LiDAR surface at the centre and ±(½ width
  − 0.35 m)).

## Height profile
The profile of an edge is the lowest-cost height path through its observations with the grade capped
(`profile.solve`: dynamic programming over height bins, L1 cost, so a lorry on a deck or a wall beside a road is
ignored; Pixel Singapore's method, OTHERS 6 P4). Caps (`params.json` transport): road 24%, path 60%, steps 120%,
rail 4.5%, tram 8%, funicular 80%; on decks road 10%, rail 3.5%, tram 7%. The step between two samples is a whole
number of bins, so the cap is exact.

0. **What the surface model cannot see.** A deck sample (each of the three across the deck) is not an observation
   where something stands over it: a building footprint, a tree crown of the LiDAR survey (half its widest crown +
   0.5 m) or a bridge of a higher OSM layer; nor anywhere on a covered bridge (`bridge=covered`: car-park decks,
   galleries, where the surface model shows the roof); nor a reading more than a vehicle's clearance above the rest
   of the deck (something over it that the 3D model lacks). ACT also cuts a bridge out of the terrain model past where OSM ends the
   bridge tag: from an abutment, while the surface model continues the deck's level (within 1 m at the abutment, then
   smoothly within the grade cap), stands > 1 m over the terrain and nothing covers it, the approach road follows the
   surface model.
   **A span OSM does not tag** (`transport.untagged_span`; the owner, 1 Dec 2026, of the Montée de Clausen below
   the Bock: "not good"). ACT cuts every bridge out of the terrain model, tagged in OSM or not: the road there
   followed the terrain 5 m down into a 45 m gap and up again. A stretch of a ground road or track, 8 m or more,
   where the surface model stands > 1 m over the terrain, nothing covers it, the surface runs on within the grade
   cap from sample to sample, and the terrain one sample before and after is at the surface's level: the road is
   the surface model there (`span_m` on the edge). Layer 4 then draws it as it draws a raised approach. One in the
   test area.
   **A bridge OSM tags where there is none** (`transport.bridge_on_ground`; the owner, 1 Dec 2026, of a footway
   at the Bock: "this is floating bridge?"). A bridge (its edges that share nodes, as one line) is a way on the
   ground when the straight line between the ground at its two ends stands nowhere more than 1 m over the ground
   under it and is no steeper than a way of its kind may be, the surface model stands nowhere more than 1 m over
   the terrain where it sees the way (half its samples at the least), and nothing passes under it (no water, no
   other way in the open). Its edges become `ground` and keep `tagged_bridge`. One of the test area's 70 bridges;
   the footbridges the surface model does not see, over a ditch or off a face, stay bridges by the first two tests.
1. **Pass 1, free ends.** Ground-level edges against the terrain, bridges against the deck observation (kept ≥ 0.3 m
   over the ground). Ground samples within 6 m of an abutment or a portal carry no weight (ACT cuts bridges out of
   the terrain and the cut and the OSM node rarely agree; above a portal the terrain is the cliff); there the
   profile holds the approach's level.
   For a tram bridge missing from the survey, retain the original observations and record
   the source ways in `parallel_deck` if an adjacent surveyed track supplies the profile.
   Require at least half the target samples visible, 90% of these within 0.5 m of ground,
   a matching layer, gauge and operator, axis alignment above 0.99 and a track 2–5 m away
   for the entire segment. At least half the reference samples (at least three) must be
   observed over 1 m above ground. Never use an inferred track as the reference. Require
   median clearance at least 2 m, no point below ground by over 0.5 m and the tram grade cap.
2. **Node heights.** Each node takes the median of its incident edges' free ends — vehicle ways only when the node
   has any (a footpath leaving a bridge down a stair must not pull the road with it). Abutments (ground + bridge)
   take the deck's level wherever the surface model sees the deck's end (an observed sample within 6 m of it),
   else the approach's. At a lone footbridge with neither estimate, use the far half of
   a short path if its variation is under 0.2 m, the first three raw span heights agree
   within 0.25 m and the correction raises the bank by under 1 m. Portal nodes take the approach's level. Tunnel nodes have no observation: they are interpolated along the tunnel graph
   (harmonic, by length). Finally every node is projected into the band its vehicle edges' grade caps allow
   (with 10% headroom).
   Tunnel nodes are then held under their cover by their tunnels' clearance + 1 m (+ 0.5 m margin), ramped in over
   40 m from the portals, and projected back within the grade caps.
3. **Pass 2, pinned.** Each edge's profile is solved again between its two node heights, so edges meeting at a node
   share its height exactly. Where every ground observation is ignored, use the straight line between
   those pins as a weak prior, including when a grade is relaxed. This prevents artificial dips on short
   approaches without moving the junctions or changing the grade limits. Tunnels have no observation: they run as straight as the cap allows, softly held below
   their *cover* by the edge's clearance + 1 m (+ 0.5 m margin), ramped in
   over the first 40 m from a portal. The cover is the terrain, or the surface model where a building or a bridge
   deck stands over the tunnel. Elevators run straight between their landings. If the pins and the cap cannot be
   met, the cap is doubled until they can and the edge is flagged (`solved` = "…+grade_x2"; check P4).
4. **Portals.** From each portal node (a tunnel node touching an open edge), walking into the tunnel network (every
   branch, nearest first, up to 500 m), the first sample where the vehicle is a full clearance under its cover.

**Clearance per edge.** The OSM `maxheight` when tagged (1.5–7 m: the signed headroom); else, for service roads in a
tunnel (car-park aisles and ramps), a car park's 2.5 m; else the mode's (road 4.5 m, rail 5.5 m, tram 4.5 m: accepted
at G0). Stored per edge as `clearance_m`; P7–P9 use it.

**Marked crossings.** A way OSM maps as a crossing (`footway`, `cycleway` or `path` = crossing) carries
`crossing`: "zebra" unless OSM says it is unmarked: `crossing:markings` decides where it is given (anything but "no"
is a marking); else `crossing` = unmarked, no or informal is no marking; every other mapped crossing is marked, also
one OSM says no more about (the owner, 23 Nov 2026: "we have to fix crossings", after 71 of the test area's 96
crossing edges stayed plain). Why the rule holds, measured on the fetch's crossings that OSM does describe: over a
primary, secondary or tertiary road 288 of 290 are marked (99%), over a residential street 334 of 418 (80%); and on
the 2023 orthophoto the crossings OSM does not describe are as much brighter than the asphalt beside them as the
marked ones (24% at the median for both, 4% for the unmarked). So about one undescribed crossing in five on a
residential street is striped where there is none; the photo did not tell them apart well enough to decide each
one (81% right against 77% for the rule alone). Layer 4 draws the stripes (layer-04-transport.md rule 3; check
L4.7).

## Output
`graph.json`: nodes (OSM id, e, n, z, kind ground/abutment/deck/tunnel/mixed, degree, boundary), edges (as above,
plus `en`, `s`, `z`, `ground`, `deck_obs` on bridges, `cover`, `tunnel_d`, chain id and length on tunnels, and how
the profile was solved), portals (node, edge, found, distance from the tunnel end, position, cover).

## Transit (`scene_transit`)
GTFS (national feed, CC BY) trams, trains and buses for a weekday, a Saturday and a Sunday; each shape that
touches the area is matched with v1's HMM (`build_transit.py`, kept), trams and trains onto the rail edges, buses
onto the roads a bus may drive (v1's access rules, `access.py`: a one-way street as drawn, unless buses may come
the other way; a way many lines share is matched once): a sample
every 20 m, candidates within 40 m, emission = distance from the point moved 2 m to the running side (trams and
trains both run on the right here) plus a cost of 3 for a position on the wrong one of two tracks, transition =
|graph distance − straight distance| / 25 m. A run with an impossible step is not lost: it is cut, at that step or
at the earliest sample from which there is a way through to it, whichever keeps the longer stretch whole (a train
that came in on the only track the graph has at its edge is on the wrong line by the time the lines part).
A track has a direction where the data gives one: OSM `railway:preferred_direction`, or, for a tram track, the way
it is drawn when another tram track runs within 8 m drawn the other way. A position against a track's direction
is no candidate; between two positions a train may pass over a stretch against its direction (a crossover), its
length counting four times. A track without a direction is the wrong one when a parallel track lies 1.5 to 8 m to its running
side. Output `transit.json`: per shape its lines, trips per day type, matched edge
runs and coverage (a sample is covered when the matched path passes within 17 m, or it is part of a matched run).

## Checks
P1–P12 (profiles), G1–G6 (graph), TT1–TT8 (transit): see checks.md. Unit tests: `v2/data/tests/test_profile.py`,
`test_transport.py` (a synthetic valley with a bridge and a hill with a tunnel).
