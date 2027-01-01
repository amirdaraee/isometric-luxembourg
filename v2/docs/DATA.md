# v2 data: sources, licences, dates

The data is open, except two of the city's lists that state no licence (the tree register and the road works, marked
below; to be settled before launch). Nothing here is in git except the small config files named below; downloads and outputs live in
`<data>/raw` (v1's, reused, read only) and `<data>/v2` (v2's). Every fetch is a stage of the build graph, so its
query, URL and snapshot label are in its manifest. Credits for the published map: ACT (Administration du cadastre
et de la topographie), data.public.lu, Administration des transports publics, © OpenStreetMap contributors.

## Reused from v1 (`data/raw`, `data/work`, `web/public/data`)

| Data | Where | Source, licence | Date | Size | Used for |
|---|---|---|---|---|---|
| 3D buildings, LoD2.2, the commune (CityGML + textures) | `raw/bati3d/act2023v2-bati3d-luxembourg.zip` | ACT "Bâtiments 3D" (bati3d) 2023 v2, data.public.lu, **CC0** | file 17 Mar 2026; buildings created 29 Apr 2024 | 6.4 GB zip (1.1 GB GML) | `scene_buildings` (23,373 buildings); its photos: `scene_wall_photos`, `scene_fronts`, `scene_openings`, `scene_photo_paint` |
| 3D buildings of the six neighbours (Sandweiler, Niederanven, Hesperange, Strassen, Bertrange, Walferdange) | `raw/bati3d/act2023v2-bati3d-<commune>.zip`; as one archive in `v2/ring/data/raw/bati3d/` | the same: ACT "Bâtiments 3D" 2023 v2, data.public.lu, **CC0** | fetched 31 Dec 2026 | 3.5 GB as one | what lies round the city (`v2/data/neighbours.py`, `specs/neighbours.md`): 16,485 buildings |
| National GTFS timetable | `raw/gtfs/20261104/` | Administration des transports publics / data.public.lu, **CC BY** (as v1 credits it) | feed of 4 Nov 2026 | 85 MB | `scene_transit` |
| Landmark cards (129) and places (1,035) | `web/public/data/landmarks.json`, `places.json` (in git) | v1's research (`research/`, licences per file) and OSM | v1 | 0.3 MB | `scene_places` |
| v1 terrain (LiDAR 2019 2 m, fitted) | `work/terrain.npz` | ACT LiDAR 2019 MNT, CC0 (via v1) | 2019 | 22 MB | only to turn v1 pixels back into metres exactly |
| Orthophoto 2023 tiles (pilot box) | `raw/ortho2023` | ACT / geoportail, CC0 | 2023 | 73 MB | `scene_groundcover`, `scene_roofs` (classes only). The city's missing tiles are fetched by `v2/data/fetch/ortho.py`, or `ortho_open.py` from the open-data file when the map service is down |

Not reused: v1's OSM extracts (`raw/osm/*.json`: pilot box only and without node ids, which junctions need), v1's
2 m LiDAR terrain (replaced by LiDAR 2024 at 0.5/1 m), v1's tree cut for block b00 (replaced by the commune cut),
v1's painted art and warp outputs (reference only; PLAN_V2 section 11).

## Fetched by the build (`data/v2`)

| Data | Stage | Source, licence | Date | Download | Stored |
|---|---|---|---|---|---|
| Commune boundary (relation 407489) and its 24 quarters (admin_level 9) | `python -m v2.data.fetch.boundary` → `v2/config/areas/*.geojson` (in git) | OpenStreetMap, **ODbL** | OSM of 9 Nov 2026 07:26 UTC | < 1 MB | 0.4 MB in git |
| Car parks, ways, fields and meadows for the extras (`land-*.json`) | `python -m v2.three.extras <area>` (`v2/three/extras/osm.py` LAND) | OpenStreetMap, **ODbL** | OSM of 1 Jan 2027 | 0.5 to 20 MB an area | not in git |
| How much of each crop is grown (shares only, no outlines) | typed into `v2/three/extras/farms.py` | Ministry of agriculture, [our agriculture in figures](https://agriculture.public.lu/dam-assets/veroeffentlichungen/infografiken/unsere-landwirtschaft-in-zahlen-en-20251112.pdf): figures, quoted with their source | November 2025 | | |
| OSM transport: highways, railways, aerialways, bridges and bridge outlines, tunnels, with node ids | `fetch_osm_transport` (shared) | Overpass API, **ODbL** | OSM of 9 Nov 2026 07:34 UTC | 12.7 MB | 12.7 MB |
| OSM ground: land use, leisure, natural, water, walls, cliffs, squares, pedestrian areas, street lamps | `fetch_osm_ground` (shared) | Overpass API, **ODbL** | same | 13.8 MB | 13.8 MB |
| LiDAR 2024 terrain (MNT) and surface (MNS) | `fetch_lidar` (per area) | ACT "Lidar 2024 – Relevé 3D", COGs `MNT_Lidar2024.tif`, `MNS_Lidar2024.tif`, data.public.lu, **CC0** | survey 2024, published 23 Dec 2024 | test: 96 MB (0.5 m, full resolution); commune: 2.3 GB (the 0.5 m tiles, reduced to 1 m as they arrive: terrain by mean, surface by max) | test 46 MB, commune 541 MB (compressed float32) |
| OSM entrances, shops, crafts and amenities (for doors and shop fronts) | `fetch_osm_pois` (shared) | Overpass API, **ODbL** | OSM of 9 Nov 2026 | ~ 3 MB | ~ 3 MB |
| OSM places of worship with their outlines: ways and relations tagged `building=church`, `cathedral` or `chapel`, or `amenity=place_of_worship` (for church facades) | `fetch_osm_worship` (shared) | Overpass API, **ODbL** | OSM of 13 Nov 2026 | 0.07 MB | 0.07 MB |
| Places of worship that are not drawn as one: OSM outlines with the reason, the date and the owner's words | `v2/data/structures/worship_exceptions.json` (in git) | the owner's decisions | 13 Nov 2026 | 1 entry | - |
| LiDAR 2024 tree survey (crown centroids, height, crown widths, type) | `fetch_trees` (shared) | ACT "LiDAR 2024 – Arbres", GeoPackage points, data.public.lu, **CC0** | resource of 1 Oct 2026 | 3.9 GB streamed (not stored): the SQLite pages are decoded on the fly and only the commune's 1,119,104 trees kept | 61 MB |
| The city's tree register: species, cultivar, height and crown of 23,940 trees (for the trees' species) | `fetch_city_trees` (shared) | Ville de Luxembourg, Service Parcs: the public map service behind the city's tree map. Published for consultation, **no licence stated**; used by the owner's decision of 25 Nov 2026 | the register of Nov 2026 | - | - |
| The city's road works and digs in progress: each work's outline, streets, firm and dates; each dig's address, purpose and dates (for the road works of layer 13) | `fetch_city_works` (shared) | Ville de Luxembourg, Service Topographie et géomatique: the public map service "Trafic info" behind the city's map of works (layers "Chantiers en cours", "Fouilles"). Published for consultation, **no licence stated**; used by the owner's decision of 2 Dec 2026 | the list of 2 Dec 2026 (21 works, 22 digs in the city) | 0.1 MB | 0.02 MB |
| OSM statues, memorials, monuments, artworks and obelisks, each with its middle (for the monuments of layer 13) | `fetch_osm_monuments` (shared) | Overpass API, **ODbL** | OSM of 3 Dec 2026 | 0.04 MB | 0.04 MB |
| OSM platforms, open roofs, stairs, water towers, public places, gardens, fountains, flagpoles and shops (for the extras beside the 3D city: `v2/docs/specs/extras.md`) | `python -m v2.three.extras <area> --fetch` → `data/v2/<area>/extras-raw/` | Overpass API, **ODbL** | the file's name has its date | see the file | see the file |
| Aircraft landing at Findel and leaving it, live | nothing is kept: asked while somebody looks (`v2/web/src/planes/findel.ts`) | adsb.lol, **ODbL** (read on its own page, 1 Jan 2027); credited in the panel | now | a few KB an answer | the planes (`v2/docs/specs/extras.md` rule 10) |
| The typeface Gabarito, Latin (the visitor's page) | `v2/web/src/visitor/gabarito.woff2` (in git) | The Gabarito Project Authors, by way of Fontsource, **SIL Open Font License 1.1** | 1 Jan 2027 | 33 KB | 33 KB |
| Recordings for the city's sound: trams, a train, planes, bells, birds, water, rain, wind, people | `python -m v2.data.sounds fetch` → `data/v2/sounds/raw`; `make` → `v2/web/src/sounds/*.mp3` (in git) | Wikimedia Commons; each file's page, maker and licence in `v2/data/sounds.json` and on the page under its sources: public domain, CC0, **CC BY**, **CC BY-SA** (the cut files stay under their own) | 1 Jan 2027 | about 150 MB | under 5 MB |

Downloads ran one at a time (the whole set in about 7 minutes at ~40 MB/s); the LiDAR COGs are read by HTTP ranges
(only the tiles of the window, one request per tile row). Total stored: ~0.9 GB of fetches, ~2 GB with the
commune's scene outputs.

## Notes and limits

- **Heights.** ACT 3D buildings and LiDAR use the same national heights; buildings sit on the LiDAR ground with a
  median difference of ~1 m (check TR4).
- **CityGML axis order.** The bati3d file stores northing, easting, height (the envelope confirms it).
- **Tree survey.** Automated detection: positions are crown centroids, not trunks; a few spikes (cranes, masts)
  are dropped by the 50 m cap. Only `crown_*`, `tree_height`, `tree_type`, `terrain`, `luref_x/y`, `tree_uuid` are
  kept.
- **Commune terrain at 1 m** (kept at 1 m, owner G0). It is built from the 0.5 m tiles, not from ACT's 1 m
  overviews: those of the terrain and the surface model are not made the same way (at 1 m the surface lay below the
  terrain on 0.6% of the commune, never at 0.5 m; check TR3). Terrain = mean of each 2 × 2 block, surface = max.
- **Bridges.** ACT removes bridges from the terrain model (MNT) and keeps them in the surface model (MNS): decks come
  from the MNS (transport-graph.md).

## Private OBJ experiment, 27 December 2026

Owner-supplied level-20 textured OBJ, with permission stated for noncommercial use. No publisher or open
redistribution licence documented. Keep the model, textures, extracted photos and private profiles outside Git.
The [private comparison](PRIVATE_FRONT.md) in R2 includes illustrated corrections informed
by this source. Exclude these from public builds and hosted releases pending rights review. See [the experiment](specs/obj.md).

### Street details, private pilot (27 December 2026)

© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0, via Overpass.
Run `python -m v2.data.fetch.details` to cache the commune bounding box plus 100 m in
`data/raw/osm/v2-street-details.json`. The initial snapshot contains 6,113 records. The query
in the snapshot covers artwork, memorials, street furniture, hedges and fences. Counts include
ways, relations and points outside the city boundary. These are mapped features, with uneven
coverage. Tags give no permission to reproduce mural images. Keep private model files and
pilot output out of the public release.

### Pedestrian lifts

The transport query includes highway=elevator nodes from © OpenStreetMap contributors
(ODbL 1.0). The 29 December 2026 pilot supplemented the cached ways with
[the two lift nodes](https://api.openstreetmap.org/api/0.6/nodes.json?nodes=6070788308,6071633634)
from the OSM API. Both node versions predate the cached ways snapshot.
