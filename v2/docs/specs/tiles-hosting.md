# Tiles and hosting (Cloudflare R2)

**Why R2.** The commune at 0.125 m/px is 121 856 × 66 048 px per layer (8 Gpx); with several layers, buffers and
seasons that is far over GitHub Pages' 1 GB. v1's viewer already reads tiles from a configurable URL.

**Tile sets.** One per layer and channel group (`config/layers.json` "tiles"): 512 × 512 px, zoom 0 = the art's
full resolution (0.0625 m in a fine build, 0.125 m in a draft: camera.md "Art pixels"), each level halves, down to
one tile for the commune. The index holds the map's camera (0.125 m per map pixel) and `detail`; a tile at zoom z
covers `512 · 2^z / detail` map pixels (`levelScale` in the viewer). Measured on the test area (29 Nov 2026): a
fine release is about 3 times a draft's bytes. Paths:

    <bucket>/<release>/<layer>[/<variant>]/<z>/<x>_<y>.webp
    <bucket>/<release>/index.json        layers, variants, zoom range, frame (camera.json), per-tile depth offsets

`variant` is a season or an hour band where a layer has them (trees per season). Formats: conventions.md.

**The merged set** (`far` in a release: it began as the far zooms' only). Layers 1 to 7 merged into one tile set
by depth: per pixel the nearest surface's colour, depth, normal and class (k = layer x 16 + class), ties to the
later layer, the relief multiplied onto the ground under it. It is made at every zoom, and the viewer draws it
while every colour layer is on and no cutaway is (compositor.md 9), so a view loads one set of tiles instead of
seven. Its colour is lossless nearer than 4 map pixels per tile pixel: there it stands in for layers that are
lossless themselves or nearly, and the frame has to be theirs (check C9). From 4 map pixels per tile pixel out it
is lossy (q90), as it has been since gate G1: those few tiles are what a view loads first. The layers' own tiles
stay in the release: a layer switched off, a cutaway and the layer checks are drawn from them.
Measured on the test area's fine build (30 Nov 2026): the set is 564 MB, a third as much again as the release
without it.

**Releases are immutable.** A release folder is never rewritten; a fix is a new release that copies the unchanged
tiles server-side and ships the changed ones (OTHERS 7.4: London's patch-as-layer). The viewer's `index.json` URL
picks the release; v1 stays at `/v1`.

**Cost.** R2 storage ≈ $0.015/GB-month, no egress fees; Class A writes ≈ $4.50 per million. Estimated at G1 from the
test area's real tile sizes, quoted in the ledger (`phase5_launch`), capped.

**Checks.**
- T1 (gate) Every tile of the release's index exists and decodes; no tile outside the area's frame + 1 tile.
- T2 (gate) The share of the commune polygon covered by the release's tiles at zoom 0 = 100% for a "whole city"
  release (V1_RETRO P8).
- T3 (gate) Seams across tile borders (conventions) at every zoom.
- T4 (gate) First view under 0.5 s on a mid phone from R2 (PLAN_V2 section 8, Speed).
