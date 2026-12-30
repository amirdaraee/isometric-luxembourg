# Isometric Luxembourg

Luxembourg City as an explorable isometric map, seen from the south-east.

- **Version 1** is live at **[isometric.lu](https://isometric.lu)**: the centre, painted as an inked illustration.
- **Version 2** has a private whole-city front view on the `v2-city-prep` work branch.
  The [recovery guide](v2/docs/PRIVATE_FRONT.md) explains how to open the map from private R2.
  GitHub stores the code and documentation. The rendered map stays in R2.

![Version 2 by day: the old town, the Bock and the Grund](docs/screenshots/v2-day.jpg)

| Version 2, close up | Version 2 at night |
|---|---|
| ![Place Guillaume II and the cathedral's spires](docs/screenshots/v2-square.jpg) | ![The same valley at the blue hour, windows and lamps lit](docs/screenshots/v2-night.jpg) |

| Version 1 by day | Version 1, a landmark's card |
|---|---|
| ![Version 1: the old town by day](docs/screenshots/old-town-day.jpg) | ![Version 1: the Grand Ducal Palace card](docs/screenshots/landmark-card.jpg) |

## Where it stands (30 December 2026)

| | Version 1 | Version 2 |
|---|---|---|
| Area | the centre | whole commune (51.7 km²), front view |
| Drawn by | an image model, over a render of the 3D city | our own code, from the 3D city; no image model draws the map |
| Light | painted: day, golden hour, night | computed in the browser from the sun's real place |
| State | live, summer by day | approved test area preserved, private city front under validation |

What comes next: [ROADMAP.md](ROADMAP.md).

## What version 2 does

- **Real places:** buildings, ground, roads, bridges and trees from the state's surveys and OpenStreetMap; the houses'
  colours and many of their windows from the state's own photos.
- **Time and weather:** the sun, its shadows, dusk and a night with lit windows; seasons, snow, and the city's weather now.
- **Life:** cars, buses, trams and trains on their real ways and timetable, hidden rightly by bridges, houses and
  tunnels; parked cars, birds, moving water, sound.
- **Events and places:** Christmas markets and other events on their days, building sites, statues, café terraces,
  landmark boxes.
- **Looking inside:** a tunnel view, and landmarks cut open where they stand.
- **Four views:** the map turns by quarters, where the views are built.

## Run it

**Version 2** needs Python 3.12 with [uv](https://docs.astral.sh/uv/), and Node 22.18 or newer:

```sh
uv venv .venv -p 3.12 && uv pip install -p .venv/bin/python -r v2/requirements.txt
.venv/bin/python -m v2.build test release     # draw the test area (hours the first time; needs the raw data)
.venv/bin/python -m v2.view test              # http://localhost:5174/
```

The raw data and everything built from it are not in git. Setup, commands and areas: [v2/README.md](v2/README.md).

**Version 1:**

```sh
cd web && npm install && npm run dev          # http://localhost:3000
```

It needs its map tiles, which are not in git either. Setup, publishing and the painting pipeline: [docs/V1.md](docs/V1.md).

## How version 2 works

1. **Data:** the 3D buildings, LiDAR terrain and trees, aerial photo, OpenStreetMap and the timetable are fetched.
2. **Scene:** they become one description of the city in metres, with a graph of roads and rails at their true heights.
3. **Fronts:** small vision models read the windows on the state's wall photos; walls and roofs take their colours from them.
4. **Layers:** code draws each part of the map as tiles, without light, and with the depth of every pixel.
5. **Viewer:** the browser puts the layers together, lights them, and adds what moves.

Every step has numbered checks, and a failed one stops the build. The full account, with the technologies used:
[v2/docs/ARCHITECTURE.md](v2/docs/ARCHITECTURE.md).

## Documents

| To | Read |
|---|---|
| run or build version 2 | [v2/README.md](v2/README.md) |
| understand version 2: technologies, stages, layers, viewer | [v2/docs/ARCHITECTURE.md](v2/docs/ARCHITECTURE.md) |
| look up a part's exact rules and checks | [v2/docs/specs](v2/docs/specs/README.md) |
| see what comes next | [ROADMAP.md](ROADMAP.md) |
| know why it is as it is | [PLAN_V2.md](PLAN_V2.md), [history](v2/docs/HISTORY.md), [the owner's decisions](research/v2/DECISIONS.md) |
| run, publish or repaint version 1 | [docs/V1.md](docs/V1.md) |
| know the data's sources and licences | [v2/docs/DATA.md](v2/docs/DATA.md) |
| read about the city: landmarks, tunnels, events, history | [research](research/README.md) |
| contribute | [CONTRIBUTING.md](CONTRIBUTING.md), [AGENTS.md](AGENTS.md) |

## Data and credits

| What | Source | Licence | Used by |
|---|---|---|---|
| 3D buildings 2023 with their photos (LOD 2.2) | Administration du Cadastre et de la Topographie (ACT) | CC0 | 1, 2 |
| Aerial photo 2023 | ACT | CC0 | 1, 2 |
| LiDAR terrain | ACT: 2019 (version 1), 2024 (version 2) | CC0 | 1, 2 |
| LiDAR tree survey 2024 | ACT | CC0 | 2 |
| Places, streets, addresses, rail, water, land use | © OpenStreetMap contributors | ODbL | 1, 2 |
| Timetables (GTFS) | data.public.lu | CC BY 4.0 | 1, 2 |
| Tree register; road works and digs | Ville de Luxembourg | none stated, see [DATA.md](v2/docs/DATA.md) | 2 |
| Live weather | [Open-Meteo](https://open-meteo.com) | CC BY 4.0 | 1, 2 |
| Landmark photos | Wikimedia Commons, credited on each card | per photo | 1, 2 |

## Acknowledgements

This map stands on other people's work:

- **[isometric-nyc](https://github.com/cannoneyed/isometric-nyc)** by Andy Coenen: the viewer started as a fork of
  it (MIT, see `web/LICENSE.isometric-nyc`), and its idea of a whole city painted as one isometric illustration
  started this project.
- **[Pixel Singapore](https://www.yadongxie.com/blog/how-pixel-singapore-was-made)** by Yadong Xie: the painting
  method (the whole canvas painted in shifted windows), the foreground layer that hides vehicles behind buildings,
  and the ideas for traffic, water and trees.
- **isometricsf.com**: the quality we aim for.
- **Luxembourg's open data:** the Administration du Cadastre et de la Topographie (3D buildings, orthophoto,
  served through [geoportail.lu](https://www.geoportail.lu)) and [data.public.lu](https://data.public.lu)
  (LiDAR terrain, public transport timetables), with the surroundings' terrain from the
  [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) on AWS Open Data.
- **[OpenStreetMap](https://www.openstreetmap.org/copyright) contributors**, read through the
  [Overpass API](https://overpass-api.de): places, streets, rail, water and parking.
- **[Open-Meteo](https://open-meteo.com):** the live weather.
- **[Wikimedia Commons](https://commons.wikimedia.org)** photographers, credited on each landmark card.
- **Painting (version 1):** [Qwen-Image-Edit-2511](https://huggingface.co/Qwen/Qwen-Image-Edit-2511) by the Qwen team, with
  our own style and light LoRAs trained with [ostris/ai-toolkit](https://github.com/ostris/ai-toolkit), and the
  [Lightning](https://huggingface.co/lightx2v/Qwen-Image-Edit-2511-Lightning) distillation by lightx2v for faster
  repaints; the GPUs are rented from [RunPod](https://www.runpod.io). The drawings the style was trained on, and the
  statues, were made with OpenAI's image API.
- **Reading the wall photos (version 2):** [OWLv2](https://huggingface.co/docs/transformers/model_doc/owlv2) by Google
  Research, run with [PyTorch](https://pytorch.org) and [transformers](https://github.com/huggingface/transformers).
- **Viewers:** version 1 uses [OpenSeadragon](https://openseadragon.github.io) for the map, [three.js](https://threejs.org)
  for the 3D models and [React](https://react.dev); version 2 is plain TypeScript on WebGL2. Both are built with
  [Vite](https://vite.dev).

## Licence

Code: [MIT](LICENSE). Art (the painted map and drawings): [CC BY-NC 4.0](LICENSE-ART.md). Data and photos keep
their own licences, listed above.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).
